#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E36 三链接口契约一致性校验器（KEEP，2026-12-17，纯解析零 AEDT）。

职责
----
读 ``projects/results/ipm8p48s/e36_interface_contracts_YYYY-MM-DD.json`` 机器可读契约
索引 + 磁盘实际证据文件，逐条核对：

1. **字段存在性** —— 契约 required_fields[].path 在指定证据 JSON 中可 dig 到；
2. **401 行** —— row_count_field 声明的 n_points == expected_rows；external_csv_401
   若本机可读则去表头计数校验，CI 不可达记 external_unavailable 不判违例；
3. **单位标注** —— unit_path / unit_expect / scale_path / scale_expect 与证据一致；
4. **热输入口径硬校验** —— THERMAL_INPUT_TRUE_MACHINE_ONLY：C2 真机损耗
   157.0004 + 50.8380 W 必须匹配；256.52 W 只能以 LPTN 解析基线身份存在于
   thermal_summary.json，禁冒充 FEA 输入。

三态输出
--------
* PASS    —— 声明状态与证据一致，字段/行数/单位/口径全通过；
* MISSING —— 声明 OK/BLOCKED 但证据文件不存在，或必需字段 dig 不到；
* STALE   —— 证据存在但值漂移、单位不符、行数不符、或口径护栏被破坏。

纪律
----
* **只读**：不写、不删、不改任何既有证据 JSON；本模块只 print + 返回 report dict。
* 零 AEDT、零新依赖（标准库 json/pathlib/argparse）。
* 不 import 主线冻结脚本，不改判据、不 --freeze。
* 契约级 status=MISSING 的链 B/C 缺口（B3/B4/B5/C3）按"正确点名缺口"判 PASS，
  除非其上游证据被偷偷补齐（此时报 STALE 提示需人工更新契约）。

用法
----
    python interface_contract_checker.py                    # 默认 latest 契约
    python interface_contract_checker.py --contract <path>  # 指定契约
    python interface_contract_checker.py --json             # JSON 输出
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

DEFAULT_CONTRACT_DIR = _HERE / "projects" / "results" / "ipm8p48s"
CONTRACT_GLOB = "e36_interface_contracts_*.json"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"


def latest_contract(contract_dir: Path = DEFAULT_CONTRACT_DIR) -> Path:
    """按文件名排序取最新契约索引（同日多份取字典序末位）。"""
    candidates = sorted(contract_dir.glob(CONTRACT_GLOB))
    if not candidates:
        raise FileNotFoundError(f"未找到契约索引 {CONTRACT_GLOB} @ {contract_dir}")
    return candidates[-1]


def load_contract(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dig(obj: object, dotted: str) -> tuple[bool, object]:
    """点路径下钻；支持 dict 数字字符串键与 list 索引。返回 (found, value)。"""
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            elif part.isdigit() and str(part) in cur:
                cur = cur[str(part)]
            else:
                return False, None
        elif isinstance(cur, list):
            if part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def _value_match(actual: object, field: dict) -> bool:
    """值匹配：数值走 tol，字符串走 prefix/exact，其余严格相等。"""
    if "expected" not in field:
        return True
    expected = field["expected"]
    if expected is None:
        return actual is None
    if isinstance(expected, bool) or isinstance(actual, bool):
        return actual is expected
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        tol = field.get("tol")
        if tol is not None:
            return abs(float(actual) - float(expected)) <= float(tol)
        return actual == expected
    if isinstance(expected, str) and isinstance(actual, str):
        if field.get("match") == "prefix":
            return actual.startswith(expected)
        return actual == expected
    return actual == expected


def _load_json(root: Path, rel: str) -> object | None:
    p = root / rel
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _count_data_rows(path: Path) -> int | None:
    """去空行计数；第一行按表头剔除。文件不存在返回 None。"""
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        rows = [line for line in fh if line.strip()]
    return max(0, len(rows) - 1)


def check_stage(stage: dict, root: Path) -> dict:
    """核对单个 stage，返回 {stage_id, chain, verdict, expected_status, issues[], checks}。"""
    stage_id = stage["stage_id"]
    declared = stage["status"]
    issues: list[str] = []
    checks: dict = {
        "fields_checked": 0,
        "fields_ok": 0,
        "row_check": "n/a",
        "unit_check": "n/a",
        "hard_check": "n/a",
    }
    evidence = stage.get("evidence_json")

    # 声明缺口级：证据本应不存在；若被补齐则 STALE 提示更新契约。
    if declared == MISSING:
        if evidence is None and not stage.get("required_fields"):
            return _row(stage_id, PASS, declared, ["缺口正确点名（无证据 JSON，符合 E30）"], checks)
        if evidence and (root / evidence).is_file():
            return _row(stage_id, STALE, declared,
                        [f"声明 MISSING 但证据文件已存在: {evidence} —— 需人工更新契约"], checks)
        return _load_ok_or_missing(root, stage, declared)

    if not evidence:
        return {
            "stage_id": stage_id, "verdict": MISSING, "declared_status": declared,
            "issues": ["声明非 MISSING 但无 evidence_json"], "checks": {},
        }

    primary = _load_json(root, evidence)
    if primary is None:
        return {
            "stage_id": stage_id, "verdict": MISSING,
            "declared_status": declared,
            "issues": [f"证据文件不存在: {evidence}"], "checks": {},
        }

    cache: dict[str, object] = {evidence: primary}
    verdict = PASS

    for field in stage.get("required_fields", []):
        src = field.get("file", evidence)
        if src not in cache:
            cache[src] = _load_json(root, src)
        obj = cache[src]
        checks["fields_checked"] += 1
        if obj is None:
            issues.append(f"字段源不存在: {src}")
            verdict = MISSING
            continue
        found, actual = dig(obj, field["path"])
        if not found:
            issues.append(f"缺字段: {src}::{field['path']}")
            verdict = MISSING
            continue
        if not _value_match(actual, field):
            issues.append(
                f"值漂移: {src}::{field['path']} 实际={actual!r} 期望={field.get('expected')!r}"
            )
            verdict = STALE
            continue
        # 单位标注核对（证据内显式 unit / scale 字段）
        unit_bad = []
        if "unit_expect" in field:
            up = field.get("unit_path")
            if not up:
                unit_bad.append("声明 unit_expect 但缺 unit_path")
            else:
                ufound, uactual = dig(obj, up)
                if not ufound or uactual != field["unit_expect"]:
                    unit_bad.append(f"{up}={uactual!r} != {field['unit_expect']!r}")
        if "scale_expect" in field:
            sp = field.get("scale_path")
            if not sp:
                unit_bad.append("声明 scale_expect 但缺 scale_path")
            else:
                sfound, sactual = dig(obj, sp)
                if not sfound or abs(float(sactual) - float(field["scale_expect"])) > 1e-12:
                    unit_bad.append(f"{sp}={sactual!r} != {field['scale_expect']!r}")
        if unit_bad:
            issues.append("单位标注不符: " + "; ".join(unit_bad))
            verdict = STALE
        else:
            checks["fields_ok"] += 1

    # 401 行：JSON 内声明的 n_points
    row_field = stage.get("row_count_field")
    if row_field:
        found, actual = dig(primary, row_field)
        expected_rows = stage.get("expected_rows")
        if not found or actual != expected_rows:
            issues.append(
                f"401 行不符: {evidence}::{row_field}={actual!r} != {expected_rows!r}"
            )
            verdict = STALE
            checks["row_check"] = f"FAIL actual={actual!r}"
        else:
            checks["row_check"] = f"OK {actual} 行"

    # 仓库外 CSV：本机可读则去表头计数；CI 不可达不判违例
    for key in ("external_csv_401", "external_csv_spatial"):
        ext = stage.get(key)
        if not ext:
            continue
        n = _count_data_rows(Path(ext["path"]))
        expect = ext.get("data_rows")
        if n is None:
            checks.setdefault("external_notes", []).append(f"external_unavailable: {ext['path']}")
        elif n != expect:
            issues.append(f"外部 CSV 行数不符: {ext['path']} data_rows={n} != {expect}")
            verdict = STALE
        else:
            checks.setdefault("external_notes", []).append(f"external_ok {key} {n} 行")

    return _row(stage_id, verdict, declared, issues, checks)


def _load_ok_or_missing(root: Path, stage: dict, declared: str) -> dict:
    """MISSING 级但 required_fields 非空时的兜底核对。"""
    evidence = stage.get("evidence_json")
    if not evidence or (root / evidence).is_file():
        return _row(stage["stage_id"], PASS, declared, ["缺口（证据不可读，符合声明）"], {})
    return _row(stage["stage_id"], MISSING, declared, [f"证据文件缺失: {evidence}"], {})


def _row(stage_id: str, verdict: str, declared: str, issues: list[str], checks: dict) -> dict:
    return {
        "stage_id": stage_id,
        "verdict": verdict,
        "declared_status": declared,
        "issues": issues,
        "checks": checks,
    }


def check_hard_checks(contract: dict, root: Path) -> list[dict]:
    """核对口径硬校验项（当前实现 THERMAL_INPUT_TRUE_MACHINE_ONLY）。"""
    out: list[dict] = []
    for hc in contract.get("hard_checks", []):
        issues: list[str] = []
        verdict = PASS
        src = hc.get("true_machine_source", {})
        obj = _load_json(root, src.get("json", "")) if src.get("json") else None
        if obj is None:
            issues.append(f"真机口径源不存在: {src.get('json')}")
            verdict = MISSING
        else:
            for f in src.get("fields", []):
                found, actual = dig(obj, f["path"])
                if not found:
                    issues.append(f"缺真机字段: {f['path']}")
                    verdict = MISSING
                elif not _value_match(actual, f):
                    issues.append(
                        f"真机口径漂移: {f['path']}={actual!r} != {f.get('expected')!r}"
                    )
                    verdict = STALE
        forb = hc.get("forbidden_as_fea", {})
        fobj = _load_json(root, forb.get("json", "")) if forb.get("json") else None
        if fobj is None:
            issues.append(f"解析口径源不存在: {forb.get('json')}")
            if verdict != STALE:
                verdict = MISSING
        else:
            found, val = dig(fobj, forb["value_field"])
            if not found or not _value_match(val, {"expected": forb["expected"]}):
                issues.append(
                    f"解析基线值漂移: {forb['value_field']}={val!r} != {forb['expected']!r}"
                )
                verdict = STALE
            mfound, method = dig(fobj, forb["method_field"])
            if not mfound or forb["method_must_contain"] not in str(method):
                issues.append(
                    f"解析基线口径丢失: {forb['method_field']}={method!r} "
                    f"不含 {forb['method_must_contain']!r}（不得被标为 FEA）"
                )
                verdict = STALE
        out.append({
            "id": hc.get("id"), "verdict": verdict, "issues": issues,
        })
    return out


def check_doc_anchors(contract: dict, root: Path) -> dict:
    """核对契约引用的 E30 文档锚点仍逐字存在，防文档与契约脱节。"""
    dc = contract.get("doc_consistency", {})
    rel = dc.get("source_doc")
    if not rel:
        return {"verdict": "SKIP", "missing_anchors": []}
    p = root / rel
    text = p.read_text(encoding="utf-8-sig") if p.is_file() else ""
    missing = [a for a in dc.get("required_anchors", []) if a not in text]
    return {"verdict": PASS if not missing and text else MISSING, "missing_anchors": missing}


def check_contracts(contract_path: Path | None = None, root: Path = _HERE) -> dict:
    """主入口：返回完整 report dict（不写盘）。"""
    cp = contract_path or latest_contract(root / "projects/results/ipm8p48s")
    contract = load_contract(cp)
    rows = [check_stage(s, root) for s in contract.get("stages", [])]
    hard = check_hard_checks(contract, root)
    doc = check_doc_anchors(contract, root)
    counts = {
        PASS: sum(r["verdict"] == PASS for r in rows),
        MISSING: sum(r["verdict"] == MISSING for r in rows),
        STALE: sum(r["verdict"] == STALE for r in rows),
    }
    overall = PASS
    if counts[MISSING] or counts[STALE]:
        overall = STALE if counts[STALE] else MISSING
    if any(h["verdict"] != PASS for h in hard):
        overall = STALE
    if doc["verdict"] != PASS:
        overall = STALE
    return {
        "contract": str(cp),
        "overall": overall,
        "counts": counts,
        "stages": rows,
        "hard_checks": hard,
        "doc_anchors": doc,
    }


def format_table(report: dict) -> str:
    lines = [
        f"# E36 接口契约一致性（{report['contract']}）",
        f"{'stage':<7}{'verdict':<9}{'declared':<10}issues",
        "-" * 78,
    ]
    for r in report["stages"]:
        issue = "; ".join(r["issues"]) if r["issues"] else "-"
        lines.append(f"{r['stage_id']:<7}{r['verdict']:<9}{r['declared_status']:<10}{issue}")
    lines.append("-" * 78)
    for h in report["hard_checks"]:
        issue = "; ".join(h["issues"]) if h["issues"] else "热口径 157.0004+50.8380 W / 256.52 W 仅解析"
        lines.append(f"{h['id']:<34}{h['verdict']:<9}{issue}")
    doc = report["doc_anchors"]
    lines.append(f"{'DOC_ANCHORS':<34}{doc['verdict']:<9}{doc['missing_anchors'] or '全部命中'}")
    c = report["counts"]
    lines.append(
        f"\n合计 {len(report['stages'])} 级：PASS={c[PASS]} MISSING={c[MISSING]} "
        f"STALE={c[STALE]}；overall={report['overall']}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="E36 三链接口契约一致性校验（只读）")
    ap.add_argument("--contract", type=Path, default=None, help="指定契约 JSON 路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = ap.parse_args(argv)
    report = check_contracts(args.contract)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_table(report))
    return 0 if report["overall"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
