#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E52 契约校验器维度健康度自检索引（KEEP，2026-12-26，纯解析零 AEDT）。

目的
----
把 BACKLOG E52「核查 check_contracts()/format_table() 是否接入全部已登记维度、
每维度硬校验数与证据 SHA 全量一致、无新维度漏接入聚合或 E36 16 级 counts 被污染」
固化为机器可读索引与三态护栏（PASS / MISSING / STALE）。

纪律
----
* 维度清单、聚合调用、返回键、overall 提升、format_table 访问、证据路径常量
  **全部从 `interface_contract_checker.py` 的 AST 实际反射**，不手写维度名单。
* 只读磁盘：不修改 `interface_contract_checker.py`、不修改任何既有证据 JSON、
  不改判据/声明带/共享 store、不启动 AEDT、不 `--freeze`。
* 证据 JSON 与图均只记仓库相对路径，禁机器绝对路径（12-25 CI 新规）。

用法
----
    python e52_contract_health_index.py            # 生成/刷新证据 JSON + dpi180 图
    python e52_contract_health_index.py --check    # 只做自检并打印摘要，不写盘
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
CHECKER_REL = "interface_contract_checker.py"
OUT_REL = "projects/results/ipm8p48s/e52_contract_health_2026-12-26.json"
FIG_REL = "projects/results/figures/2026-12-26/e52_contract_health.png"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"

# 基础设施函数（非独立维度）；维度清单由 AST 反射排除此集合后得到。
BASE_CHECKS = frozenset({
    "check_stage", "check_hard_checks", "check_doc_anchors", "check_contracts",
})
BASE_KEYS = frozenset({"contract", "overall", "counts", "stages", "hard_checks", "doc_anchors"})
COUNT_ALLOWED_NAMES = frozenset({"rows", "PASS", "MISSING", "STALE"})
EXPECTED_STAGE_COUNTS = {"PASS": 16, "MISSING": 0, "STALE": 0}

# 只匹配仓库相对证据路径常量或 glob，排除中文文档锚点（含 Markdown `*`）。
_PATH_RE = re.compile(
    r"^(?:projects/results/[A-Za-z0-9_./-]+\.json|"
    r"[A-Za-z0-9_.-]*e\d+[A-Za-z0-9_.-]*\*?\.json)$"
)
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def sha_eol_variants(data: bytes) -> set[str]:
    """Windows CRLF / CI LF 两种行尾下逐字节 SHA256 集合。"""
    return {
        hashlib.sha256(data).hexdigest(),
        hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest(),
        hashlib.sha256(data.replace(b"\n", b"\r\n")).hexdigest(),
    }


def _str_consts(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                val = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError):
                continue
            if isinstance(val, str):
                out[node.targets[0].id] = val
    return out


def _return_dict_keys(fn: ast.FunctionDef) -> set[str]:
    keys: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    keys.add(k.value)
                elif k is None and isinstance(v, ast.Name):  # dict shorthand: solve_duration,
                    keys.add(v.id)
    return keys


def _dim_local_vars(fn: ast.FunctionDef) -> dict[str, str]:
    """反射 check_contracts 中 `var = check_xxx(root)` 的局部变量→维度函数名映射。"""
    out: dict[str, str] = {}
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Name) \
                and node.value.func.id.startswith("check_"):
            out[node.targets[0].id] = node.value.func.id
    return out


def _overall_promoted_vars(fn: ast.FunctionDef) -> set[str]:
    """从 if 条件中 `var["verdict"]` 反射参与 overall 提升的局部变量。"""
    keys: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.If):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) \
                        and isinstance(sub.slice, ast.Constant) and sub.slice.value == "verdict":
                    keys.add(sub.value.id)
    return keys


def _report_keys(fn: ast.FunctionDef) -> set[str]:
    keys: set[str] = set()
    for node in ast.walk(fn):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get" and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "report" and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            keys.add(node.args[0].value)
        if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
                and node.value.id == "report" and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)):
            keys.add(node.slice.value)
    return keys


def _counts_expr_refs(fn: ast.FunctionDef) -> dict:
    """反射 counts 字典的每个值表达式是否只基于 rows 三态计数。"""
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "counts" for t in node.targets):
            if isinstance(node.value, ast.Dict):
                refs: set[str] = set()
                rows_only = True
                for val in node.value.values:
                    refs |= {x.id for x in ast.walk(val) if isinstance(x, ast.Name)}
                    ok = (isinstance(val, ast.Call) and isinstance(val.func, ast.Name)
                          and val.func.id == "sum" and len(val.args) == 1
                          and isinstance(val.args[0], ast.GeneratorExp)
                          and len(val.args[0].generators) == 1
                          and isinstance(val.args[0].generators[0].iter, ast.Name)
                          and val.args[0].generators[0].iter.id == "rows")
                    rows_only = rows_only and ok
                return {"names": sorted(refs), "rows_only": rows_only}
    return {"names": [], "rows_only": False}


def reflect_checker(source: str) -> dict:
    """AST 反射：维度清单、聚合接入、format_table 呈现、证据路径常量。"""
    tree = ast.parse(source)
    consts = _str_consts(tree)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    dimensions = sorted(n for n in funcs if n.startswith("check_") and n not in BASE_CHECKS)
    agg = funcs.get("check_contracts")
    tbl = funcs.get("format_table")
    if agg is None or tbl is None:
        return {"dimensions": [], "error": "check_contracts/format_table 缺失"}
    called = {n.func.id for n in ast.walk(agg)
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    ret_keys = _return_dict_keys(agg)
    local_vars = _dim_local_vars(agg)
    overall_vars = _overall_promoted_vars(agg)
    table_keys = _report_keys(tbl)
    rows = []
    for dim in dimensions:
        key = dim[len("check_"):]
        var = next((v for v, f in local_vars.items() if f == dim), None)
        names = {n.id for n in ast.walk(funcs[dim]) if isinstance(n, ast.Name)}
        ev_paths = sorted(k for k in names if k in consts and _PATH_RE.match(consts[k]))
        helpers = sorted(n for n in names
                         if n.startswith("e") and n in funcs and n != dim)
        in_ret = key in ret_keys or bool(var and var in ret_keys)
        in_tbl = key in table_keys or bool(var and var in table_keys)
        report_key = key if key in ret_keys else (var if (var and var in ret_keys) else key)
        rows.append({
            "function": dim,
            "aggregate_key": key,
            "aggregate_var": var or "",
            "report_key": report_key,
            "called_in_check_contracts": dim in called,
            "in_return_dict": in_ret,
            "in_overall_promotion": bool(var and var in overall_vars),
            "in_format_table": in_tbl,
            "evidence_constants": ev_paths,
            "evidence_paths": [consts[k] for k in ev_paths],
            "helper_functions": helpers,
        })
    return {
        "dimensions": rows,
        "base_checks_called": sorted(n for n in BASE_CHECKS - {"check_contracts"} if n in called),
        "base_keys_in_return": sorted(k for k in BASE_KEYS if k in ret_keys),
        "base_keys_in_table": sorted(k for k in BASE_KEYS if k in table_keys),
        "counts_expr": _counts_expr_refs(agg),
        "n_dimensions": len(dimensions),
    }


def e52_verdict(missing: list[str], stale: list[str]) -> str:
    """三态判定：缺证据/缺维度 → MISSING；漂移/漏接入/污染 → STALE；否则 PASS。"""
    if missing:
        return MISSING
    if stale:
        return STALE
    return PASS


def e52_counts_polluted(counts_expr: dict | set) -> bool:
    """counts 字典只能由 rows 三态计数构成；出现维度键即污染 E36 16 级 counts。"""
    if isinstance(counts_expr, dict):
        return not counts_expr.get("rows_only", False)
    return bool(set(counts_expr) - COUNT_ALLOWED_NAMES)


def e52_evidence_sha_ok(rel: str, claimed: str, root: Path) -> bool:
    """证据 SHA 与磁盘实测（CRLF/LF 变体一致）逐位对账。"""
    if not isinstance(claimed, str) or not _HEX64_RE.match(claimed):
        return False
    p = root / rel
    if not p.is_file():
        return False
    return claimed in sha_eol_variants(p.read_bytes())


def _scan_sha_claims(node: object, owner: str, out: list[dict],
                     paths_out: list[str] | None = None,
                     key_paths: dict[str, str] | None = None,
                     parent_key: str = "") -> None:
    """递归提取证据 JSON 中带 path 的 sha256_raw / sha256_lf 声明与路径引用。"""
    if isinstance(node, dict):
        rel = node.get("path") if isinstance(node.get("path"), str) else owner
        if paths_out is not None and isinstance(node.get("path"), str) \
                and node["path"].endswith(".json") and "*" not in node["path"]:
            paths_out.append(node["path"])
            if key_paths is not None and parent_key and \
                    any(k.startswith("sha256") for k in node):
                key_paths[parent_key] = node["path"]
        for field in ("sha256_raw", "sha256_lf"):
            val = node.get(field)
            if isinstance(val, str) and _HEX64_RE.match(val):
                out.append({"path": rel, "field": field, "claimed": val, "owner": owner})
        for k, val in node.items():
            _scan_sha_claims(val, owner, out, paths_out, key_paths, k)
    elif isinstance(node, list):
        for val in node:
            _scan_sha_claims(val, owner, out, paths_out, key_paths, parent_key)


def _dim_report_sha_claims(dim_rows: list[dict], report: dict,
                           key_paths: dict[str, str], root: Path) -> list[dict]:
    """实跑报告中 evidence_sha256 / *_sha256_disk 字段按反射证据路径逐位对账。"""
    out: list[dict] = []
    for row in dim_rows:
        key = row["report_key"]
        d = report.get(key)
        if not isinstance(d, dict):
            continue
        for field, val in d.items():
            if not (field == "evidence_sha256" or field.endswith("_sha256_disk")):
                continue
            if not isinstance(val, str) or not _HEX64_RE.match(val):
                continue
            stem = field[:-len("_sha256_disk")] if field.endswith("_sha256_disk") else ""
            candidates = ([key_paths[stem]] if stem in key_paths else []) + row["evidence_paths"]
            matched = [p for p in candidates if p in key_paths.values() or p in row["evidence_paths"]]
            hit = next((p for p in matched if val in sha_eol_variants((root / p).read_bytes()
                                                                     if (root / p).is_file() else b"")), None)
            out.append({"path": hit or (matched[0] if len(matched) == 1 else ""),
                        "field": f"{key}.{field}", "claimed": val, "ok": bool(hit)})
    return out


def review_report(ref: dict, report: dict) -> tuple[list[str], list[str], list[dict], dict]:
    """纯函数：对照反射快照与实跑聚合报告，返回 (missing, stale, dim_summary, counts_expr)。"""
    missing: list[str] = []
    stale: list[str] = []
    dim_rows = ref.get("dimensions", [])
    if not dim_rows:
        missing.append("AST 反射维度清单为空")
    # 1) 接入检查
    for row in dim_rows:
        for k in ("called_in_check_contracts", "in_return_dict",
                  "in_overall_promotion", "in_format_table"):
            if not row[k]:
                stale.append(f"{row['function']} 未接入 {k}")
    if set(ref.get("base_checks_called", [])) != set(BASE_CHECKS - {"check_contracts"}):
        stale.append("基础 check_* 未全部接入 check_contracts")
    if set(ref.get("base_keys_in_return", [])) != set(BASE_KEYS):
        stale.append("基础键未全部出现在 check_contracts 返回 dict")
    if set(ref.get("base_keys_in_table", [])) != set(BASE_KEYS):
        stale.append("基础键未全部出现在 format_table")

    # 2) counts 纯净性
    counts_expr = ref.get("counts_expr", {"names": [], "rows_only": False})
    if e52_counts_polluted(counts_expr):
        stale.append(f"counts 表达式被污染: {counts_expr}")
    counts = report.get("counts") if isinstance(report, dict) else None
    if counts != EXPECTED_STAGE_COUNTS:
        stale.append(f"实跑 E36 16 级 counts 不符: {counts}")
    if report.get("overall") != PASS:
        stale.append(f"overall 非 PASS: {report.get('overall')}")

    # 3) 各维度实跑 verdict 与硬校验数（有 hard_checks 或无 hard_checks 但 anchors 非空均可）
    dim_summary = []
    for row in dim_rows:
        key = row["report_key"]
        d = report.get(key)
        if not isinstance(d, dict) or "verdict" not in d:
            missing.append(f"实跑报告缺维度 {key}")
            continue
        hc = d.get("hard_checks")
        hc_count = len(hc) if isinstance(hc, list) else 0
        hc_pass = (isinstance(hc, list) and all(
            isinstance(h, dict) and h.get("verdict") == PASS for h in hc))
        anchors_count = len(d["anchors"]) if isinstance(d.get("anchors"), (list, dict)) else 0
        if not isinstance(hc, list) and anchors_count == 0:
            stale.append(f"{key} 缺 hard_checks 列表与 anchors")
        if d["verdict"] != PASS:
            stale.append(f"{key} verdict={d['verdict']}")
        if isinstance(hc, list) and not hc_pass:
            stale.append(f"{key} 含非 PASS 硬校验")
        row_out = dict(row)
        row_out.update({
            "verdict": d["verdict"],
            "hard_checks_present": isinstance(hc, list),
            "anchors_count": anchors_count,
            "hard_checks_count": hc_count,
            "hard_checks_all_pass": hc_pass,
            "hard_check_ids": [h.get("id") for h in hc] if isinstance(hc, list) else [],
            "issues": d.get("issues", []),
        })
        dim_summary.append(row_out)
    return missing, stale, dim_summary, counts_expr


def build_health(root: Path = _HERE, checker_rel: str = CHECKER_REL) -> dict:
    """只读构建 E52 维度健康度索引；不写盘。"""
    checker_path = root / checker_rel
    missing: list[str] = []
    stale: list[str] = []
    if not checker_path.is_file():
        return {"verdict": MISSING, "missing": [checker_rel], "stale": [], "hard_checks": []}
    source = checker_path.read_text(encoding="utf-8")
    ref = reflect_checker(source)
    dim_rows = ref.get("dimensions", [])
    # 实跑聚合（只读）
    import importlib.util
    spec = importlib.util.spec_from_file_location("icc_e52", checker_path)
    if spec is None or spec.loader is None:
        missing.append("契约校验器模块加载失败")
        report = {}
    else:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        report = mod.check_contracts(root=root)

    r_missing, r_stale, dim_summary, counts_expr = review_report(ref, report)
    missing.extend(r_missing)
    stale.extend(r_stale)
    counts = report.get("counts")
    # 4) 证据路径存在性、相对路径、JSON 可解析、SHA 声明逐位核对
    all_ev = sorted({p for row in dim_rows for p in row["evidence_paths"]})
    ev_audit = []
    sha_claims: list[dict] = []
    known_paths: list[str] = []
    key_paths: dict[str, str] = {}
    for rel in all_ev:
        if re.match(r"^[A-Za-z]:[\\/]", rel) or rel.startswith("/"):
            stale.append(f"证据路径含机器绝对路径: {rel}")
        p = root / rel
        if "*" in rel:
            matches = sorted((root / "projects/results/ipm8p48s").glob(Path(rel).name))
            if not matches:
                missing.append(f"glob 无匹配: {rel}")
            ev_audit.append({"path": rel, "kind": "glob", "n_matches": len(matches),
                             "matches": [m.relative_to(root).as_posix() for m in matches]})
            continue
        if not p.is_file():
            missing.append(f"证据文件缺失: {rel}")
            continue
        data_bytes = p.read_bytes()
        entry: dict = {
            "path": rel,
            "kind": "json",
            "size_bytes": len(data_bytes),
            "sha256_raw": hashlib.sha256(data_bytes).hexdigest(),
            "sha256_lf": hashlib.sha256(data_bytes.replace(b"\r\n", b"\n")).hexdigest(),
        }
        try:
            obj = json.loads(data_bytes.decode("utf-8-sig"))
            entry["json_valid"] = True
            _scan_sha_claims(obj, rel, sha_claims, known_paths, key_paths)
        except (UnicodeDecodeError, json.JSONDecodeError):
            entry["json_valid"] = False
            stale.append(f"证据 JSON 不可解析: {rel}")
        ev_audit.append(entry)
    sha_claims.extend(_dim_report_sha_claims(dim_rows, report, key_paths, root))
    sha_audit = []
    for c in sha_claims:
        ok = e52_evidence_sha_ok(c["path"], c["claimed"], root)
        sha_audit.append({**c, "ok": ok})
        if not ok:
            stale.append(f"证据 SHA 漂移: {c.get('field', '')} @ {c['path']}")

    hc_total = sum(r["hard_checks_count"] for r in dim_summary)
    hard_checks = [
        {"id": "DIMENSIONS_REFLECTED_NONEMPTY", "verdict": PASS if dim_rows else MISSING,
         "detail": f"AST 反射独立维度 {len(dim_rows)} 个（排除 4 个基础设施 check_*）"},
        {"id": "ALL_DIMENSIONS_CALLED_IN_AGGREGATE",
         "verdict": PASS if all(r["called_in_check_contracts"] for r in dim_rows) else STALE,
         "detail": f"check_contracts() 调用 {sum(r['called_in_check_contracts'] for r in dim_rows)}/{len(dim_rows)}"},
        {"id": "ALL_DIMENSIONS_IN_RETURN_DICT",
         "verdict": PASS if all(r["in_return_dict"] for r in dim_rows) else STALE,
         "detail": f"返回字典含 {sum(r['in_return_dict'] for r in dim_rows)}/{len(dim_rows)} 维度键"},
        {"id": "ALL_DIMENSIONS_PROMOTE_OVERALL",
         "verdict": PASS if all(r["in_overall_promotion"] for r in dim_rows) else STALE,
         "detail": f"overall 提升逻辑覆盖 {sum(r['in_overall_promotion'] for r in dim_rows)}/{len(dim_rows)}"},
        {"id": "ALL_DIMENSIONS_IN_FORMAT_TABLE",
         "verdict": PASS if all(r["in_format_table"] for r in dim_rows) else STALE,
         "detail": f"format_table() 呈现 {sum(r['in_format_table'] for r in dim_rows)}/{len(dim_rows)}"},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED",
         "verdict": PASS if (not e52_counts_polluted(counts_expr) and counts == EXPECTED_STAGE_COUNTS) else STALE,
         "detail": f"counts 表达式 rows_only={counts_expr.get('rows_only')}；实跑 {counts}"},
        {"id": "ALL_DIMENSIONS_VERDICT_PASS",
         "verdict": PASS if (all(r["verdict"] == PASS for r in dim_summary)
                             and report.get("overall") == PASS) else STALE,
         "detail": f"overall={report.get('overall')}；{sum(r['verdict'] == PASS for r in dim_summary)}/{len(dim_summary)} 维度 PASS"},
        {"id": "HARD_CHECKS_COUNTS_VERBATIM",
         "verdict": PASS if all(
             (r["hard_checks_present"] and r["hard_checks_count"] > 0 and r["hard_checks_all_pass"])
             or (not r["hard_checks_present"] and r["anchors_count"] > 0)
             for r in dim_summary) else STALE,
         "detail": f"独立维度硬校验合计 {hc_total} 项（10 维度 hard_checks + E37 geometry_linkage anchors {len(report.get('geometry_linkage', {}).get('anchors', []))} 项）"},
        {"id": "EVIDENCE_PATHS_ALL_RELATIVE_AND_PRESENT",
         "verdict": PASS if (not any("证据路径含机器绝对路径" in m or "证据文件缺失" in m
                                     or "glob 无匹配" in m for m in missing)) else STALE,
         "detail": f"反射证据引用 {len(all_ev)} 项，磁盘逐项存在且无机器绝对路径"},
        {"id": "EVIDENCE_SHA_CLAIMS_VERBATIM",
         "verdict": PASS if (sha_audit and all(c["ok"] for c in sha_audit)) else STALE,
         "detail": f"证据 SHA 声明核对 {sum(c['ok'] for c in sha_audit)}/{len(sha_audit)} 项（CRLF/LF 行尾变体）"},
    ]
    verdict = e52_verdict(missing, stale)
    return {
        "date": "2026-12-26",
        "checker": checker_rel,
        "verdict": verdict,
        "overall": report.get("overall"),
        "counts": counts,
        "reflected": {
            "n_dimensions": len(dim_rows),
            "base_checks_called": ref.get("base_checks_called", []),
            "base_keys_in_return": ref.get("base_keys_in_return", []),
            "base_keys_in_table": ref.get("base_keys_in_table", []),
            "counts_expr": counts_expr,
            "dimensions": dim_summary,
        },
        "totals": {
            "dimensions": len(dim_summary),
            "hard_checks_total": hc_total,
            "geometry_linkage_anchors": len(report.get("geometry_linkage", {}).get("anchors", [])),
            "evidence_refs": len(all_ev),
            "sha_claims_checked": len(sha_audit),
            "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        },
        "hard_checks": hard_checks,
        "evidence_audit": ev_audit,
        "sha_audit": sha_audit,
        "missing": missing,
        "stale": stale,
    }


def write_plot(data: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    dims = data["reflected"]["dimensions"]
    labels = [d["aggregate_key"] for d in dims]
    fig, axes = plt.subplots(1, 3, figsize=(18.0, 6.2), dpi=180)

    ax = axes[0]
    flags = np.array([[int(d["called_in_check_contracts"]),
                       int(d["in_return_dict"]),
                       int(d["in_overall_promotion"]),
                       int(d["in_format_table"])] for d in dims], dtype=float)
    im = ax.imshow(flags, cmap="Greens", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(4), ["调用", "返回键", "overall", "表格"])
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    ax.set_title("E52 维度接入矩阵（AST 反射）", fontsize=11)
    for i in range(len(labels)):
        for j in range(4):
            ax.text(j, i, str(int(flags[i, j])), ha="center", va="center",
                    fontsize=7, color="white" if flags[i, j] else "black")
    ax.grid(False)

    ax = axes[1]
    counts = [d["hard_checks_count"] for d in dims]
    ax.barh(labels, counts, color="#2e7d32")
    for i, v in enumerate(counts):
        ax.text(v + 0.15, i, str(v), va="center", fontsize=8)
    ax.set_xlabel("硬校验数（项）")
    ax.set_title(f"各维度硬校验数（合计 {data['totals']['hard_checks_total']} 项）", fontsize=11)
    ax.set_xlim(0, max(counts) + 2)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[2]
    hcs = data["hard_checks"]
    y = np.arange(len(hcs))
    ok = [1 if h["verdict"] == PASS else 0 for h in hcs]
    ax.barh(y, ok, color="#1b5e20", height=0.55)
    ax.set_yticks(y, [h["id"] for h in hcs], fontsize=7)
    ax.set_xlim(0, 1.25)
    ax.set_xticks([0, 1], ["FAIL", "PASS"])
    ax.set_xlabel("硬校验状态")
    ax.set_title(f"10 项硬校验 + SHA {data['totals']['sha_claims_checked']} 项全量对账", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    fig.suptitle(f"E52 契约校验器维度健康度自检 — verdict={data['verdict']} / E36 counts 16/0/0",
                 fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只做只读自检，不写盘")
    args = ap.parse_args(argv)
    data = build_health(_HERE)
    print(f"verdict={data['verdict']} overall={data.get('overall')} "
          f"counts={data.get('counts')} dimensions={data['totals']['dimensions']} "
          f"hard_checks={data['totals']['hard_checks_total']} "
          f"sha_claims={data['totals']['sha_claims_checked']}")
    for h in data["hard_checks"]:
        print(f"  {h['id']:<42}{h['verdict']:<8}{h['detail']}")
    for m in data["missing"]:
        print(f"  MISSING: {m}")
    for s in data["stale"]:
        print(f"  STALE: {s}")
    if args.check:
        return 0 if data["verdict"] == PASS else 1
    out = _HERE / OUT_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    write_plot(data, _HERE / FIG_REL)
    print(f"written: {OUT_REL}, {FIG_REL}")
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
