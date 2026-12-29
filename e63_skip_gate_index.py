#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E63 全仓 pytest skip 门与 CI 覆盖缺口索引（KEEP，2026-12-29，纯解析零 AEDT）。

目的
----
把 12-22 CI 第一根因的「Linux 22 skipped vs Windows 3 skipped = 19 条外部真机
产物 skip 差值」固化为机器可读逐门台账：逐项输出文件/行号/skip 类型/理由/
参数化倍数/外部产物依赖/CI 可达性，并与 E61 静态 skip 门、E60 证据路径规范、
E36 16 级契约 counts 联动，防「CI 绿 = 全检查过」误读。

纪律
----
* 只读磁盘：不修改任何既有源码、测试、判据、冻结资产、证据 JSON 与共享 store；
  不启动 AEDT，不 `--freeze`，不 merge。
* 索引自身零机器绝对路径：理由与依赖一律脱敏为 `RUN_DIR/<...>` 等占位符。
* 提交前后确定：排除本索引脚本、对应测试与证据 JSON，使本地未提交与
  CI 干净检出得到逐位一致的 totals / hard_checks。
* 19 条差值来源为未跟踪诊断 `docs/CI_RED_PATCH_GUIDE_2026-12-22.md` §1.6，
  如实登记 `delta_source_tracked=False`；只用已入库 `docs/DAILY_LESSONS.md`
  12-22 段的 1045 passed/22 skipped 作跟踪锚点，不冒充当前 CI 实测。
* 三态护栏：PASS / MISSING / STALE；只读二次运行逐位一致。

用法
----
    python e63_skip_gate_index.py            # 生成/刷新证据 JSON + dpi180 图
    python e63_skip_gate_index.py --check    # 只做只读自检，不写盘
"""
from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

import e60_evidence_hygiene_index as e60
import e61_source_path_index as e61

_HERE = Path(__file__).resolve().parent
SCRIPT_REL = "e63_skip_gate_index.py"
TEST_REL = "tests/test_e63_skip_gate_index.py"
OUT_REL = "projects/results/ipm8p48s/e63_skip_gate_index_2026-12-29.json"
FIG_REL = "projects/results/figures/2026-12-29/e63_skip_gate_index.png"
E60_INDEX_REL = "e60_evidence_hygiene_index.py"
E60_OUT_REL = e60.OUT_REL
E61_INDEX_REL = e61.SCRIPT_REL
E61_OUT_REL = e61.OUT_REL
CHECKER_REL = e61.CHECKER_REL
LESSONS_REL = e61.LESSONS_REL
BACKLOG_REL = e61.BACKLOG_REL
CI_DIAG_REL = "docs/CI_RED_PATCH_GUIDE_2026-12-22.md"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"
SELF_EXCLUDE = {SCRIPT_REL, TEST_REL, OUT_REL}
BS = chr(92)

GATE_TYPES = ("CALL_SKIP", "MARK_SKIPIF", "MARK_SKIP")
DEPENDENCY_CLASSES = ("RUN_DIR_CSV", "GENERATED_SCRIPT", "GENERATED_EVIDENCE",
                      "HOST_AEDT", "LEGACY_SCRIPT")
CI_REACHABILITY = ("CI_SKIPPED_EXTERNAL", "CI_CONDITIONAL", "CI_GENERATED_OR_LOCAL")
PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/" + BS + BS + r"][^\s\"'，。；）)]*"
    r"|/(?:mnt|tmp|home|Users)/[^\s\"'，。；）)]*)"
)

# 12-22 未跟踪诊断 §1.6 点名的 8 条外部真机产物 skip 门（逐行 AST 核验）
DELTA_ANCHORS = (
    ("tests/test_e17_bemf_cps.py", 143),
    ("tests/test_e18_slot_axis.py", 134),
    ("tests/test_e20_cogging_skew.py", 120),
    ("tests/test_e38_top1_load_rediagnose.py", 105),
    ("tests/test_motorcad_bridge_dual_track.py", 36),
    ("tests/test_motorcad_bridge_evidence.py", 49),
    ("tests/test_motorcad_bridge_evidence.py", 63),
    ("tests/test_motorcad_bridge_matrix.py", 189),
)

CI_DIAGNOSIS = {
    "run_id": 50783152865,
    "head_sha": "ad1e7af0fbc72cdb73762004d4ec8c6478e9cbf0",
    "windows_skipped": 3,
    "linux_ci_skipped": 22,
    "ci_coverage_delta": 19,
    "delta_provenance": "未跟踪诊断 docs/CI_RED_PATCH_GUIDE_2026-12-22.md §1.6（逐行锚点实读 AST 复算），"
                        "仅作历史登记，不冒充当前 CI 实测",
    "delta_source": CI_DIAG_REL + ":133-152",
    "delta_source_tracked": False,
    "tracked_anchor": LESSONS_REL + ":920",
    "conclusion": "CI 绿 != 全检查过：19 条依赖 RUN_DIR 外部真机产物的用例在 CI 不执行",
}

CI_ANCHORS = (
    "1045 passed/22 skipped",
    "28 个相对路径脚本",
    "RUN_DIR",
    "timeout-minutes: 15",
)


def redact_reason(text: str) -> str:
    """理由文本中若出现机器绝对路径，按 E60/E61 同一规则脱敏。"""
    if not PATH_RE.search(text):
        return text
    out: list[str] = []
    last = 0
    for m in PATH_RE.finditer(text):
        out.append(text[last:m.start()])
        _, placeholder = e61.redact_absolute(m.group(0))
        out.append(placeholder)
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def reason_from_call(call: ast.Call) -> tuple[str, str]:
    """提取 skip 理由；f-string 保存模板并记录 JoinedStr 类型。"""
    node = None
    for arg in call.args:
        if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)) or isinstance(arg, ast.JoinedStr):
            node = arg
            break
    if node is None:
        for kw in call.keywords:
            if kw.arg == "reason":
                node = kw.value
                break
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value, "CONSTANT"
    if isinstance(node, ast.JoinedStr):
        chunks: list[str] = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                chunks.append(v.value)
            elif isinstance(v, ast.FormattedValue):
                chunks.append("{expr}")
        return "".join(chunks), "F_STRING_TEMPLATE"
    return "", "NONE"


def module_list_constants(tree: ast.AST) -> dict[str, int]:
    """收集模块级列表/元组常量长度（如 REAL_CASES / MATRIX），供参数化倍数静态推算。"""
    consts: dict[str, int] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple)):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    consts[target.id] = len(node.value.elts)
    return consts


def parametrize_multiplier(
    fn: ast.FunctionDef | ast.AsyncFunctionDef, const_lists: dict[str, int] | None = None
) -> tuple[int, list[str]]:
    """从函数装饰器静态推算 pytest.mark.parametrize 的用例倍数与参数名。"""
    const_lists = const_lists or {}
    multiplier = 1
    names: list[str] = []
    for dec in fn.decorator_list:
        if not isinstance(dec, ast.Call):
            continue
        func = dec.func
        if not (isinstance(func, ast.Attribute) and func.attr == "parametrize"):
            continue
        if not (isinstance(func.value, ast.Attribute) and func.value.attr == "mark"
                and isinstance(func.value.value, ast.Name) and func.value.value.id == "pytest"):
            continue
        if len(dec.args) >= 2:
            arg = dec.args[1]
            if isinstance(arg, (ast.List, ast.Tuple)):
                multiplier *= len(arg.elts)
            elif isinstance(arg, ast.Name) and arg.id in const_lists:
                multiplier *= const_lists[arg.id]
        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
            names.append(dec.args[0].value)
    return multiplier, names


def classify_dependency(reason: str, rel: str) -> str:
    """按理由文本判定外部产物依赖类别（仅静态分类，不推断未验证事实）。"""
    r = reason.lower()
    if "老脚本" in reason:
        return "LEGACY_SCRIPT"
    if "ansysedt" in r or "dsh_motorcad_live" in r or "ansys maxwell" in r:
        return "HOST_AEDT"
    if "csv" in r or "temp" in r or "run_dir" in r:
        return "RUN_DIR_CSV"
    if "--gen" in r or "生成脚本" in r or "真机脚本" in r:
        return "GENERATED_SCRIPT"
    if ("json" in r or "证据" in r or "check" in r):
        return "GENERATED_EVIDENCE"
    return "GENERATED_EVIDENCE"


def external_artifact_ref(dep: str, rel: str) -> str:
    """输出脱敏外部产物引用；无外部产物依赖时空串。"""
    if dep == "RUN_DIR_CSV":
        return "RUN_DIR/<external_csv>"
    if dep == "GENERATED_SCRIPT":
        return "RUN_DIR/<generated_script>"
    if dep == "GENERATED_EVIDENCE":
        return "RUN_DIR/<generated_evidence_json>"
    return ""


def gate_type_of(call: ast.Call) -> tuple[str, str] | None:
    """识别 pytest.skip / pytest.mark.skipif / pytest.mark.skip 三类门。"""
    func = call.func
    if not isinstance(func, ast.Attribute):
        return None
    if isinstance(func.value, ast.Name) and func.value.id == "pytest" and func.attr == "skip":
        return "CALL_SKIP", "pytest.skip"
    if (isinstance(func.value, ast.Attribute) and func.value.attr == "mark"
            and isinstance(func.value.value, ast.Name) and func.value.value.id == "pytest"):
        if func.attr in ("skipif", "skip"):
            return ("MARK_SKIPIF" if func.attr == "skipif" else "MARK_SKIP"), f"pytest.mark.{func.attr}"
    return None


def scan_gates(rel: str, lf_bytes: bytes) -> tuple[list[dict], dict]:
    """AST 只读解析单个 .py：输出逐门台账与 requires_maxwell 别名统计。"""
    text = lf_bytes.decode("utf-8-sig")
    result: dict = {"path": rel, "ast_parse_ok": False, "ast_parse_error": "",
                    "gate_count": 0, "case_count": 0, "alias_definitions": 0, "alias_usages": 0}
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        result["ast_parse_error"] = f"SyntaxError line {exc.lineno}: {exc.msg}"
        return [], result
    result["ast_parse_ok"] = True
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    const_lists = module_list_constants(tree)

    gates: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "requires_maxwell" for t in node.targets
        ):
            result["alias_definitions"] += 1
        if isinstance(node, ast.Name) and node.id == "requires_maxwell" and not (
            isinstance(parents.get(id(node)), ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "requires_maxwell" for t in parents[id(node)].targets)
        ):
            result["alias_usages"] += 1
        if not isinstance(node, ast.Call):
            continue
        hit = gate_type_of(node)
        if hit is None:
            continue
        gate_type, api = hit
        reason, reason_kind = reason_from_call(node)
        reason = redact_reason(reason)
        cur = parents.get(id(node))
        fn = None
        while cur is not None:
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn = cur
                break
            cur = parents.get(id(cur))
        mult, params = parametrize_multiplier(fn, const_lists) if fn is not None else (1, [])
        dep = classify_dependency(reason, rel)
        anchor = (rel, getattr(node, "lineno", 0))
        reach = ("CI_SKIPPED_EXTERNAL" if anchor in DELTA_ANCHORS else
                 ("CI_CONDITIONAL" if dep == "HOST_AEDT" else "CI_GENERATED_OR_LOCAL"))
        gates.append({
            "path": rel,
            "line": getattr(node, "lineno", 0),
            "gate_type": gate_type,
            "api": api,
            "enclosing_test": fn.name if fn is not None else "<module>",
            "reason": reason,
            "reason_kind": reason_kind,
            "parametrize_params": params,
            "parametrize_count": mult,
            "case_count": mult,
            "dependency_class": dep,
            "external_artifact_ref": external_artifact_ref(dep, rel),
            "ci_reachability": reach,
            "in_ci_delta_19": anchor in DELTA_ANCHORS,
        })
    gates.sort(key=lambda g: (g["path"], g["line"], g["gate_type"]))
    result["gate_count"] = len(gates)
    result["case_count"] = sum(g["case_count"] for g in gates)
    return gates, result


def build_audit(root: Path = _HERE) -> dict:
    """只读构建 E63 skip 门与 CI 覆盖缺口索引；不写盘。"""
    required = (CHECKER_REL, E60_INDEX_REL, E60_OUT_REL, E61_INDEX_REL, E61_OUT_REL,
                LESSONS_REL, BACKLOG_REL)
    missing = [rel for rel in required if not (root / rel).is_file()]
    if not root.is_dir() or missing:
        return {"date": "2026-12-29", "verdict": MISSING, "missing": missing, "stale": [],
                "gates": [], "ci_delta_recomputed": [], "hard_checks": [], "totals": {},
                "ci_coverage_gap": CI_DIAGNOSIS}

    files, git_ok = e61.tracked_py_files(root)
    files = sorted(f for f in files if f not in SELF_EXCLUDE)
    if not files:
        return {"date": "2026-12-29", "verdict": MISSING,
                "missing": ["git 跟踪 Python 列表为空"], "stale": [], "gates": [],
                "ci_delta_recomputed": [], "hard_checks": [], "totals": {},
                "ci_coverage_gap": CI_DIAGNOSIS}

    blobs = e61.git_blob_map(root)
    stale: list[str] = []
    gates: list[dict] = []
    file_rows: list[dict] = []
    parse_errors: list[dict] = []
    blob_matched = 0
    for rel in files:
        p = root / rel
        if not p.is_file():
            missing.append(f"跟踪 Python 缺失: {rel}")
            continue
        lf = p.read_bytes().replace(b"\r\n", b"\n")
        row_gates, summary = scan_gates(rel, lf)
        summary["git_blob_lf_match"] = bool(blobs and blobs.get(rel) == e61.git_blob_sha(lf))
        if summary["git_blob_lf_match"]:
            blob_matched += 1
        elif blobs:
            stale.append(f"LF 归一化内容与 git blob 不一致: {rel}")
        file_rows.append(summary)
        if not summary["ast_parse_ok"]:
            parse_errors.append({"path": rel, "error": summary["ast_parse_error"]})
        gates.extend(row_gates)
        for g in row_gates:
            if g["gate_type"] not in GATE_TYPES:
                stale.append(f"未知 skip 类型: {rel}:{g['line']}")
            if g["dependency_class"] not in DEPENDENCY_CLASSES:
                stale.append(f"未知依赖类别: {rel}:{g['line']}")
            if g["ci_reachability"] not in CI_REACHABILITY:
                stale.append(f"未知 CI 可达性: {rel}:{g['line']}")
            if not g["reason"]:
                stale.append(f"skip 理由为空: {rel}:{g['line']}")
            if PATH_RE.search(g["reason"]) or PATH_RE.search(g["external_artifact_ref"]):
                stale.append(f"skip 理由/外部产物引用未脱敏: {rel}:{g['line']}")

    gate_index = {(g["path"], g["line"]): g for g in gates}
    delta_rows = []
    for path, line in DELTA_ANCHORS:
        g = gate_index.get((path, line))
        if g is None:
            missing.append(f"12-22 skip 差值锚点未命中: {path}:{line}")
        else:
            delta_rows.append({
                "path": path, "line": line, "reason": g["reason"],
                "parametrize_count": g["parametrize_count"],
                "case_count": g["case_count"],
                "dependency_class": g["dependency_class"],
                "ci_reachability": g["ci_reachability"],
            })
    delta_cases = sum(r["case_count"] for r in delta_rows)
    delta_external_gates = sum(g["in_ci_delta_19"] for g in gates)
    if delta_cases != CI_DIAGNOSIS["ci_coverage_delta"]:
        stale.append(f"19 条 skip 差值复算不符: {delta_cases} != {CI_DIAGNOSIS['ci_coverage_delta']}")
    if delta_external_gates != len(DELTA_ANCHORS):
        stale.append(f"外部 skip 门行数不符: {delta_external_gates} != {len(DELTA_ANCHORS)}")

    lessons = (root / LESSONS_REL).read_text(encoding="utf-8-sig")
    anchor_hits = {a: (a in lessons) for a in CI_ANCHORS}

    # 只读联动 E61 / E60 / E36（不写死对方文件数，避免互锁）
    e61_audit = e61.build_audit(root)
    e60_audit = e60.build_audit(root)
    import importlib.util
    spec = importlib.util.spec_from_file_location("e63_link_icc", root / CHECKER_REL)
    icc = importlib.util.module_from_spec(spec) if spec else None
    if icc is not None and spec.loader is not None:
        spec.loader.exec_module(icc)
    contract = icc.check_contracts(root=root) if icc is not None else {}
    counts = contract.get("counts")
    overall = contract.get("overall")
    e61_gates = e61_audit.get("totals", {}).get("skip_gate_calls")
    e60_post = e60_audit.get("totals", {}).get("post_cutover_abs_hits")
    if e61_audit.get("verdict") != PASS:
        stale.append(f"E61 源码绝对路径巡检非 PASS: {e61_audit.get('verdict')}")
    if e61_gates != len(gates):
        stale.append(f"E61 skip 门数与 E63 台账不符: {e61_gates} != {len(gates)}")
    if e60_audit.get("verdict") != PASS:
        stale.append(f"E60 证据 JSON 巡检非 PASS: {e60_audit.get('verdict')}")
    if e60_post != 0:
        stale.append(f"E60 新规后绝对路径非零: {e60_post}")
    if counts != {"PASS": 16, "MISSING": 0, "STALE": 0} or overall != PASS:
        stale.append(f"E36 16 级 counts 漂移: {counts} / overall={overall}")

    preview = json.dumps({"gates": gates, "ci_delta_recomputed": delta_rows,
                          "ci_coverage_gap": CI_DIAGNOSIS}, ensure_ascii=False)
    self_abs = bool(PATH_RE.search(preview) or e60.ABS_RE.search(preview))
    if self_abs:
        stale.append("巡检索引出现未脱敏机器绝对路径")

    type_counts: dict[str, int] = {}
    dep_counts: dict[str, int] = {}
    reach_counts: dict[str, int] = {}
    for g in gates:
        type_counts[g["gate_type"]] = type_counts.get(g["gate_type"], 0) + 1
        dep_counts[g["dependency_class"]] = dep_counts.get(g["dependency_class"], 0) + 1
        reach_counts[g["ci_reachability"]] = reach_counts.get(g["ci_reachability"], 0) + 1
    case_total = sum(g["case_count"] for g in gates)
    param_cases = sum(g["case_count"] for g in gates if g["parametrize_count"] > 1)
    param_delta_cases = sum(g["case_count"] for g in gates
                            if g["parametrize_count"] > 1 and g["in_ci_delta_19"])
    param_other_cases = param_cases - param_delta_cases
    alias_defs = sum(r["alias_definitions"] for r in file_rows)
    alias_uses = sum(r["alias_usages"] for r in file_rows)

    hard_checks = [
        {"id": "TRACKED_PY_ENUMERATED", "verdict": PASS if (len(files) > 0 and not missing) else MISSING,
         "detail": f"git 跟踪 Python {len(files)} 份（排除本索引自身/测试/证据 {len(SELF_EXCLUDE)} 份），git_ok={git_ok}"},
        {"id": "LF_NORMALIZED_GIT_BLOB_MATCH", "verdict": PASS if (blobs and blob_matched == len(files)) else STALE,
         "detail": f"LF 归一化内容 git blob SHA1 与 HEAD 一致 {blob_matched}/{len(files)}"},
        {"id": "AST_PARSE_ACCOUNTED", "verdict": PASS if (sum(r["ast_parse_ok"] for r in file_rows)
                                                          + len(parse_errors) == len(files)) else STALE,
         "detail": f"AST 解析成功 {sum(r['ast_parse_ok'] for r in file_rows)}/{len(files)}，"
                   f"失败 {len(parse_errors)} 份逐条登记不静默跳过："
                   + ("；".join(f"{e['path']} ({e['error']})" for e in parse_errors) or "无")},
        {"id": "SKIP_GATE_LEDGER_COMPLETE", "verdict": PASS if len(gates) == e61_gates and len(gates) > 0 else STALE,
         "detail": f"逐门台账 {len(gates)} 门 / {case_total} 静态用例，与 E61 skip_gate_calls={e61_gates} 逐位一致"},
        {"id": "GATE_TAXONOMY_COMPLETE", "verdict": PASS if not any("未知" in s or "理由为空" in s for s in stale) else STALE,
         "detail": f"类型 {dict(sorted(type_counts.items()))}；依赖 {dict(sorted(dep_counts.items()))}"},
        {"id": "CI_REACHABILITY_CLASSIFIED", "verdict": PASS if sum(reach_counts.values()) == len(gates) else STALE,
         "detail": f"CI 可达性 {dict(sorted(reach_counts.items()))}"},
        {"id": "PARAMETRIZE_MULTIPLIER_VERBATIM", "verdict": PASS if (param_delta_cases == 14
                                                                       and param_other_cases == 2) else STALE,
         "detail": f"参数化门静态展开 {param_cases} 例 = 12-22 差值 {param_delta_cases} 例"
                   f"（REAL_CASES 5×2 + MATRIX 4）+ 非差值 {param_other_cases} 例"
                   "（test_motorcad_bridge_mock.py:101 @cps[8,10]）"},
        {"id": "CI_DELTA_19_RECOMPUTED", "verdict": PASS if (delta_cases == 19
                                                             and len(delta_rows) == len(DELTA_ANCHORS)) else STALE,
         "detail": f"12-22 差值 8 门逐行命中，参数化复算 {delta_cases} 例 = Linux 22 − Windows 3（占 Linux skip {delta_cases / CI_DIAGNOSIS['linux_ci_skipped'] * 100:.2f}%）"},
        {"id": "CI_DELTA_PROVENANCE_HONEST", "verdict": PASS if (not CI_DIAGNOSIS["delta_source_tracked"]
                                                                 and CI_DIAGNOSIS["tracked_anchor"] == LESSONS_REL + ":920") else STALE,
         "detail": "19 条差值来源为未跟踪诊断 §1.6，已入库锚点仅 docs/DAILY_LESSONS.md:920，不冒充当前 CI 实测"},
        {"id": "DAILY_LESSONS_1222_ANCHORS_VERBATIM", "verdict": PASS if all(anchor_hits.values()) else STALE,
         "detail": f"{LESSONS_REL} 12-22 段锚点命中 {sum(anchor_hits.values())}/{len(CI_ANCHORS)}"},
        {"id": "E61_SKIP_GATE_LINKAGE", "verdict": PASS if (e61_audit.get("verdict") == PASS
                                                             and e61_gates == len(gates)) else STALE,
         "detail": f"E61 verdict={e61_audit.get('verdict')}，静态 skip 门 {e61_gates} 处"},
        {"id": "E60_PATH_HYGIENE_LINKAGE", "verdict": PASS if (e60_audit.get("verdict") == PASS
                                                                 and e60_post == 0) else STALE,
         "detail": f"E60 verdict={e60_audit.get('verdict')}，新规后绝对路径 {e60_post} 处"},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED", "verdict": PASS if (counts == {"PASS": 16, "MISSING": 0, "STALE": 0}
                                                                     and overall == PASS) else STALE,
         "detail": f"只读契约聚合 overall={overall}，counts={counts}"},
        {"id": "INDEX_SELF_RELATIVE_ONLY", "verdict": PASS if not self_abs else STALE,
         "detail": "巡检索引逐字段脱敏，自身零机器绝对路径"},
    ]

    verdict = MISSING if missing else (STALE if stale else PASS)
    return {
        "date": "2026-12-29",
        "verdict": verdict,
        "git_ok": git_ok,
        "self_excluded": sorted(SELF_EXCLUDE),
        "ci_coverage_gap": CI_DIAGNOSIS,
        "ci_root_cause_anchors": anchor_hits,
        "ci_delta_recomputed": delta_rows,
        "ast_parse_errors": parse_errors,
        "totals": {
            "files": len(file_rows),
            "parse_ok": sum(r["ast_parse_ok"] for r in file_rows),
            "parse_errors": len(parse_errors),
            "gates_total": len(gates),
            "static_case_count": case_total,
            "parametrized_case_count": param_cases,
            "gate_type_counts": dict(sorted(type_counts.items())),
            "dependency_counts": dict(sorted(dep_counts.items())),
            "ci_reachability_counts": dict(sorted(reach_counts.items())),
            "files_with_gates": sum(r["gate_count"] > 0 for r in file_rows),
            "ci_delta_gate_lines": delta_external_gates,
            "ci_delta_cases": delta_cases,
            "requires_maxwell_definitions": alias_defs,
            "requires_maxwell_usages": alias_uses,
            "git_blob_lf_match": blob_matched,
            "hard_checks_total": len(hard_checks),
            "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        },
        "hard_checks": hard_checks,
        "gates": gates,
        "files": file_rows,
        "missing": missing,
        "stale": stale,
    }


def classify_snapshot(live: dict, snapshot: dict) -> tuple[str, list[str]]:
    """三态纯函数：对已生成快照与实时审计做逐字段对账，供护栏测试注入变体。"""
    required_keys = ("verdict", "totals", "hard_checks", "ci_delta_recomputed",
                     "gates", "ci_coverage_gap")
    absent = [k for k in required_keys if k not in snapshot]
    if absent:
        return MISSING, [f"快照缺字段: {k}" for k in absent]
    reasons: list[str] = []
    if snapshot["verdict"] != PASS:
        reasons.append("快照 verdict 非 PASS")
    for key in ("gates_total", "static_case_count", "ci_delta_gate_lines",
                "ci_delta_cases", "hard_checks_total", "hard_checks_pass"):
        if snapshot["totals"].get(key) != live["totals"].get(key):
            reasons.append(f"totals.{key} 漂移")
    if snapshot["ci_delta_recomputed"] != live["ci_delta_recomputed"]:
        reasons.append("19 条 skip 差值逐门台账漂移")
    if snapshot["gates"] != live["gates"]:
        reasons.append("skip 门台账漂移")
    if snapshot["hard_checks"] != live["hard_checks"]:
        reasons.append("硬校验清单漂移")
    if snapshot["ci_coverage_gap"] != live["ci_coverage_gap"]:
        reasons.append("CI 覆盖缺口口径漂移")
    return (STALE if reasons else PASS), reasons


def write_plot(data: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    t = data["totals"]
    fig, axes = plt.subplots(1, 3, figsize=(18.0, 6.2), dpi=180)

    ax = axes[0]
    deps = t["dependency_counts"]
    keys = list(DEPENDENCY_CLASSES)
    vals = [deps.get(k, 0) for k in keys]
    y = np.arange(len(keys))
    ax.barh(y, vals, color=["#1565c0", "#f9a825", "#2e7d32", "#c62828", "#757575"])
    for i, v in enumerate(vals):
        ax.text(v + 0.2, i, str(v), va="center", fontsize=9)
    ax.set_yticks(y, keys, fontsize=9)
    ax.set_xlabel("静态 skip 门数（门）")
    ax.set_title(f"外部产物依赖分类（总计 {t['gates_total']} 门 / {t['static_case_count']} 例）", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[1]
    rows = data["ci_delta_recomputed"]
    labels = [f"{r['path'].split('/')[-1]}:{r['line']}" for r in rows]
    counts = [r["case_count"] for r in rows]
    y = np.arange(len(rows))
    ax.barh(y, counts, color="#c62828")
    for i, v in enumerate(counts):
        ax.text(v + 0.1, i, str(v), va="center", fontsize=9)
    ax.set_yticks(y, labels, fontsize=8)
    ax.set_xlabel("CI 跳过的静态用例数（例）")
    ax.set_title(f"12-22 19 条差值逐门复算（8 门 / {t['ci_delta_cases']} 例）", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[2]
    reach = t["ci_reachability_counts"]
    rk = list(CI_REACHABILITY)
    rn = ["CI 外部产物跳过", "宿主条件跳过", "生成/本地产物跳过"]
    rv = [reach.get(k, 0) for k in rk]
    ax.bar(rn, rv, color=["#c62828", "#f9a825", "#1565c0"])
    for i, v in enumerate(rv):
        ax.text(i, v + 0.2, str(v), ha="center", fontsize=9)
    ax.set_ylabel("静态 skip 门数（门）")
    ax.set_title(f"CI 可达性（参数化展开 {t['parametrized_case_count']} 例）", fontsize=11)
    ax.grid(axis="y", alpha=0.3)

    fig.suptitle(f"E63 pytest skip 门与 CI 覆盖缺口 — verdict={data['verdict']} / 硬校验 "
                 f"{t['hard_checks_pass']}/{t['hard_checks_total']}", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只做只读自检，不写盘")
    args = ap.parse_args(argv)
    data = build_audit(_HERE)
    t = data["totals"]
    print(f"verdict={data['verdict']} files={t.get('files')} gates={t.get('gates_total')} "
          f"cases={t.get('static_case_count')} delta={t.get('ci_delta_cases')} "
          f"hard_checks={t.get('hard_checks_pass')}/{t.get('hard_checks_total')}")
    for h in data["hard_checks"]:
        print(f"  {h['id']:<38}{h['verdict']:<8}{h['detail']}")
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
