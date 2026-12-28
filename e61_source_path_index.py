#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E61 全仓 Python 源码机器绝对路径依赖巡检索引（KEEP，2026-12-28，纯解析零 AEDT）。

目的
----
把 12-22 CI 第一根因（`RUN_DIR = "D:/ANSYS_Run"` 在 Linux 上变相对路径、
测试把 28 个 build 产物写进仓库工作树、22 vs 3 的 19 条外部 CSV 依赖 skip）
固化为机器可读的代码侧索引，作为 E60 证据 JSON 巡检的补集：
逐文件输出绝对路径字面量命中（脱敏）、角色分类、CI 可移植性判定、
临时目录替换建议与 AST 解析覆盖度。

纪律
----
* 只读磁盘：不修改任何既有源码、判据、冻结资产、证据 JSON 与共享 store；
  不启动 AEDT，不 `--freeze`，不 merge。
* 索引自身零机器绝对路径：所有命中一律脱敏为 `RUN_DIR/<...>` /
  `REPO_ROOT/<...>` / `ANSYS_INSTALL/<...>` 等类别占位符（12-25 路径新规）。
* 提交前后确定：排除本索引脚本、对应测试与证据 JSON，使本地未提交与
  CI 干净检出得到逐位一致的 totals / hard_checks。
* 三态护栏：PASS / MISSING / STALE；只读二次运行逐位一致。

用法
----
    python e61_source_path_index.py            # 生成/刷新证据 JSON + dpi180 图
    python e61_source_path_index.py --check    # 只做只读自检，不写盘
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

_HERE = Path(__file__).resolve().parent
SCRIPT_REL = "e61_source_path_index.py"
TEST_REL = "tests/test_e61_source_path_index.py"
OUT_REL = "projects/results/ipm8p48s/e61_source_path_2026-12-28.json"
FIG_REL = "projects/results/figures/2026-12-28/e61_source_path.png"
E60_INDEX_REL = "e60_evidence_hygiene_index.py"
E60_OUT_REL = "projects/results/ipm8p48s/e60_evidence_hygiene_2026-12-27.json"
CHECKER_REL = "interface_contract_checker.py"
LESSONS_REL = "docs/DAILY_LESSONS.md"
BACKLOG_REL = "docs/BACKLOG.md"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"

BS = chr(92)
NUL = chr(0)
TAB = chr(9)
ABS_PREFIXES = ("/mnt/", "/tmp/", "/home/", "/Users/")
ABS_RE = re.compile(r"(?:[A-Za-z]:[/" + BS + BS + r"]|/(?:mnt|tmp|home|Users)/)")
SHORT_PREFIX_RE = re.compile(
    r"^(?:[A-Za-z]:[/" + BS + BS + r"]|/(?:mnt|tmp|home|Users)/)$"
)
FROZEN_SCOPES = ("scripts/", "projects/IPM_8p48s/", "projects/25Nm_PMSM/")
SELF_EXCLUDE = {SCRIPT_REL, TEST_REL, OUT_REL}

# 12-22 CI 根因的已入库文档锚点（docs/DAILY_LESSONS.md 12-22 段，逐字核验）
CI_ANCHORS = (
    "28 个相对路径脚本",
    "timeout-minutes: 15",
    "1045 passed/22 skipped",
    "RUN_DIR",
)
CI_DIAGNOSIS = {
    "run_id": 50783152865,
    "run_number": 134,
    "head_sha": "ad1e7af0fbc72cdb73762004d4ec8c6478e9cbf0",
    "job_timeout_minutes": 15,
    "windows_skipped": 3,
    "linux_ci_skipped": 22,
    "ci_coverage_delta": 19,
    "worktree_polluted_files": 28,
    "tracked_anchor": LESSONS_REL + ":920",
    "delta_provenance": "本机未跟踪诊断 docs/CI_RED_PATCH_GUIDE_2026-12-22.md / "
                        "projects/results/ipm8p48s/ci_red_diagnosis_2026-12-22.json，"
                        "仅作历史登记，不作为 CI 当前实测声明",
    "delta_source_tracked": False,
}

CLASS_PLACEHOLDERS = {
    "RUN_DIR": "RUN_DIR/<basename>",
    "REPO_ROOT": "REPO_ROOT/<rel>",
    "ANSYS_INSTALL": "ANSYS_INSTALL/<rel>",
    "MCP_SERVER": "MCP_SERVER/<rel>",
    "MOTORCAD_INSTALL": "MOTORCAD_INSTALL/<rel>",
    "OTHER_ABS": "OTHER_ABS/<redacted>",
}
CLASS_ADVICE = {
    "RUN_DIR": "改用 os.environ.get('MAXWELL_RUN_DIR', tempfile.gettempdir())；测试中优先 tmp_path + monkeypatch.setattr(mod, 'RUN_DIR', str(tmp_path))",
    "REPO_ROOT": "改用 Path(__file__).resolve().parents[N] 或仓库相对路径，不写盘符根目录",
    "ANSYS_INSTALL": "改用 os.environ.get('ANSYS_INSTALL') 并允许缺失时跳过，不写死安装目录",
    "MCP_SERVER": "改用 os.environ.get('MAXWELL_MCP_SERVER', 'mcp-maxwell/server.py')",
    "MOTORCAD_INSTALL": "改用 os.environ.get('MOTORCAD_INSTALL') 并允许缺失时跳过",
    "OTHER_ABS": "改用 tmp_path / tempfile.mkdtemp() 或仓库相对路径",
}
ROLES = ("CODE_HOST_BOUND", "DOC_MENTION", "TEXT_MENTION", "REGEX_PATTERN",
         "PATTERN_CONSTANT", "GUARD_FIXTURE")
PORTABILITY = ("NON_PORTABLE", "GUARD_ONLY", "PORTABLE")


def redact_absolute(value: str) -> tuple[str, str]:
    """把机器绝对路径脱敏为类别与占位符，杜绝机器路径进入索引。"""
    if value.startswith("D:/ANSYS_Run") or value.startswith("D:" + BS + "ANSYS_Run"):
        cls = "RUN_DIR"
    elif value.startswith("D:/桌面/ANSYS MaxWell_skill") or value.startswith("D:" + BS + "桌面" + BS + "ANSYS MaxWell_skill"):
        cls = "REPO_ROOT"
    elif "Program Files/AnsysEM" in value or "Program Files" + BS + "AnsysEM" in value:
        cls = "ANSYS_INSTALL"
    elif "mcp-maxwell" in value:
        cls = "MCP_SERVER"
    elif "Motor-CAD" in value or "ANSYS Motor CAD" in value:
        cls = "MOTORCAD_INSTALL"
    else:
        cls = "OTHER_ABS"
    return cls, CLASS_PLACEHOLDERS[cls]


def scope_of(rel: str) -> str:
    top = rel.split("/", 1)[0]
    return top if "/" in rel else "root"


def git_blob_sha(lf_bytes: bytes) -> str:
    """计算 LF 归一化内容对应的 git blob SHA1（等价于 CI 干净检出后的内容哈希）。"""
    return hashlib.sha1(b"blob " + str(len(lf_bytes)).encode("ascii") + NUL.encode("ascii") + lf_bytes).hexdigest()


def git_blob_map(root: Path) -> dict[str, str]:
    """只读读取 HEAD 树中全部 .py 的 blob SHA1。"""
    try:
        out = subprocess.check_output(
            ["git", "ls-tree", "-r", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
    except (OSError, subprocess.CalledProcessError):
        return {}
    result: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split(TAB, 1)
        if len(parts) != 2 or not parts[1].endswith(".py"):
            continue
        result[parts[1].replace(BS, "/")] = parts[0].split()[2]
    return result


def tracked_py_files(root: Path) -> tuple[list[str], bool]:
    """只读枚举 git 跟踪的 .py；排除本索引自身/测试/证据以保证提交前后确定。"""
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "*.py"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
        git_ok = True
        files = [line.strip().replace(BS, "/") for line in out.splitlines() if line.strip()]
    except (OSError, subprocess.CalledProcessError):
        git_ok = False
        files = [p.relative_to(root).as_posix() for p in root.glob("*.py")]
        for sub in ("tests", "scripts", "projects", "archive", "skills", "debug", "mcp-maxwell"):
            base = root / sub
            if base.is_dir():
                files += [p.relative_to(root).as_posix() for p in base.rglob("*.py")]
    return sorted({f for f in files if f not in SELF_EXCLUDE}), git_ok


def docstring_node_ids(tree: ast.AST) -> set[int]:
    """收集模块/类/函数的 docstring 常量节点 id，仅文档提及不作运行时依赖。"""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                val = node.body[0].value
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    ids.add(id(val))
    return ids


def enclosing_functions(node: ast.AST, parents: dict[int, ast.AST]) -> tuple[str, ...]:
    """沿父链收集全部外层函数名（含嵌套函数），用于识别护栏负例夹具。"""
    names: list[str] = []
    cur: ast.AST | None = parents.get(id(node))
    while cur is not None:
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(cur.name.lower())
        cur = parents.get(id(cur))
    return tuple(names)


def classify_role(
    rel: str,
    value: str,
    node: ast.AST,
    parents: dict[int, ast.AST],
    doc_ids: set[int],
    enclosing_tests: tuple[str, ...],
) -> str:
    """按 AST 结构判定绝对路径字面量的角色（与机器路径真伪无关，纯静态）。"""
    if id(node) in doc_ids:
        return "DOC_MENTION"
    parent = parents.get(id(node))
    if isinstance(parent, ast.Call):
        func = parent.func
        if isinstance(func, ast.Attribute) and func.attr in ("compile", "sub", "match", "search", "fullmatch", "findall"):
            if isinstance(func.value, ast.Name) and func.value.id == "re":
                return "REGEX_PATTERN"
        if isinstance(func, ast.Attribute) and func.attr in ("raises", "warns"):
            return "GUARD_FIXTURE"
    if SHORT_PREFIX_RE.match(value):
        return "PATTERN_CONSTANT"
    if len(value) > 200 and not ABS_RE.search(value.splitlines()[0] if value.splitlines() else value):
        return "TEXT_MENTION"
    if rel.startswith("tests/") and any(
        "abs" in name or "hygiene" in name or "forbidden" in name
        or "reject" in name or "path" in name
        for name in enclosing_tests
    ):
        return "GUARD_FIXTURE"
    return "CODE_HOST_BOUND"


def scan_source(rel: str, data: bytes) -> dict:
    """AST 只读解析单个 .py：输出脱敏命中、角色、RUN_DIR 赋值与 skip 门统计。"""
    text = data.decode("utf-8-sig")
    row: dict = {
        "path": rel,
        "scope": scope_of(rel),
        "frozen_scope": rel.startswith(FROZEN_SCOPES),
        "size_bytes": len(data.replace(b"\r\n", b"\n")),
        "ast_parse_ok": False,
        "ast_parse_error": "",
        "abs_hits": [],
        "role_counts": {},
        "class_counts": {},
        "run_dir_assignment_lines": [],
        "ci_portability": "PORTABLE",
        "replacement_advice": [],
        "skip_gates": 0,
        "skip_reasons": [],
    }
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        row["ast_parse_error"] = f"SyntaxError line {exc.lineno}: {exc.msg}"
        return row

    row["ast_parse_ok"] = True
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    doc_ids = docstring_node_ids(tree)

    code_hits = 0
    guard_hits = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and ABS_RE.search(node.value):
            value = node.value
            cls, placeholder = redact_absolute(value)
            role = classify_role(rel, value, node, parents, doc_ids, enclosing_functions(node, parents))
            hit = {
                "line": getattr(node, "lineno", 0),
                "class": cls,
                "redacted": placeholder,
                "role": role,
                "advice": CLASS_ADVICE[cls] if role == "CODE_HOST_BOUND" else "无需替换（仅文档/模式常量/护栏负例）",
            }
            row["abs_hits"].append(hit)
            row["role_counts"][role] = row["role_counts"].get(role, 0) + 1
            row["class_counts"][cls] = row["class_counts"].get(cls, 0) + 1
            if role == "CODE_HOST_BOUND":
                code_hits += 1
                row["replacement_advice"].append({"line": hit["line"], "class": cls, "advice": hit["advice"]})
            elif role == "GUARD_FIXTURE":
                guard_hits += 1
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "RUN_DIR" for t in node.targets
        ):
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and ABS_RE.search(sub.value):
                    row["run_dir_assignment_lines"].append(getattr(sub, "lineno", 0))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            fv = node.func.value
            is_pytest_call = isinstance(fv, ast.Name) and fv.id == "pytest"
            is_pytest_mark = (isinstance(fv, ast.Attribute) and fv.attr == "mark"
                              and isinstance(fv.value, ast.Name) and fv.value.id == "pytest")
            if node.func.attr in ("skip", "skipif") and (is_pytest_call or is_pytest_mark):
                row["skip_gates"] += 1
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    row["skip_reasons"].append(node.args[0].value[:120])
                for kw in node.keywords:
                    if kw.arg == "reason" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        row["skip_reasons"].append(kw.value.value[:120])

    row["abs_hits"].sort(key=lambda h: (h["line"], h["class"], h["role"]))
    row["role_counts"] = dict(sorted(row["role_counts"].items()))
    row["class_counts"] = dict(sorted(row["class_counts"].items()))
    row["run_dir_assignment_lines"] = sorted(set(row["run_dir_assignment_lines"]))
    row["ci_portability"] = "NON_PORTABLE" if code_hits else ("GUARD_ONLY" if guard_hits else "PORTABLE")
    return row


def build_audit(root: Path = _HERE) -> dict:
    """只读构建 E61 代码侧绝对路径依赖巡检索引；不写盘。"""
    required = (CHECKER_REL, E60_INDEX_REL, E60_OUT_REL, LESSONS_REL, BACKLOG_REL)
    missing = [rel for rel in required if not (root / rel).is_file()]
    if not root.is_dir() or missing:
        return {"date": "2026-12-28", "verdict": MISSING, "missing": missing, "stale": [],
                "files": [], "hard_checks": [], "totals": {}, "ci_root_cause": {}}

    files, git_ok = tracked_py_files(root)
    if not files:
        return {"date": "2026-12-28", "verdict": MISSING, "missing": ["git 跟踪 Python 列表为空"],
                "stale": [], "files": [], "hard_checks": [], "totals": {}, "ci_root_cause": {}}

    blobs = git_blob_map(root)
    rows: list[dict] = []
    stale: list[str] = []
    for rel in files:
        p = root / rel
        if not p.is_file():
            missing.append(f"跟踪 Python 缺失: {rel}")
            continue
        raw = p.read_bytes()
        lf = raw.replace(b"\r\n", b"\n")
        row = scan_source(rel, lf)
        row["git_blob_lf_match"] = bool(blobs and blobs.get(rel) == git_blob_sha(lf))
        if blobs and not row["git_blob_lf_match"]:
            stale.append(f"LF 归一化内容与 git blob 不一致: {rel}")
        for hit in row["abs_hits"]:
            if hit["class"] not in CLASS_PLACEHOLDERS:
                stale.append(f"未知脱敏类别: {rel}:{hit['line']}")
            if hit["role"] not in ROLES:
                stale.append(f"未知角色分类: {rel}:{hit['line']}")
            if ABS_RE.search(hit["redacted"]):
                stale.append(f"命中未脱敏: {rel}:{hit['line']}")
            if hit["role"] == "CODE_HOST_BOUND" and not hit["advice"]:
                stale.append(f"缺少临时目录替换建议: {rel}:{hit['line']}")
        if (row["ci_portability"] == "NON_PORTABLE") != any(
            h["role"] == "CODE_HOST_BOUND" for h in row["abs_hits"]
        ):
            stale.append(f"CI 可移植性与运行时命中不一致: {rel}")
        rows.append(row)

    # 已入库 12-22 根因锚点逐字核验
    lessons = (root / LESSONS_REL).read_text(encoding="utf-8-sig")
    anchor_hits = {a: (a in lessons) for a in CI_ANCHORS}

    # 只读联动 E60 证据 JSON 巡检与契约校验器 E36 16 级 counts
    import importlib.util
    def load(name: str, rel: str):
        spec = importlib.util.spec_from_file_location(name, root / rel)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    e60 = load("e61_link_e60", E60_INDEX_REL)
    icc = load("e61_link_icc", CHECKER_REL)
    e60_audit = e60.build_audit(root) if (e60 is not None and hasattr(e60, "build_audit")) else {}
    contract = icc.check_contracts(root=root) if (icc is not None and hasattr(icc, "check_contracts")) else {}
    counts = contract.get("counts")
    overall = contract.get("overall")
    if e60_audit.get("verdict") != PASS:
        stale.append(f"E60 证据 JSON 巡检非 PASS: {e60_audit.get('verdict')}")
    if counts != {"PASS": 16, "MISSING": 0, "STALE": 0} or overall != PASS:
        stale.append(f"E36 16 级 counts 漂移: {counts} / overall={overall}")

    # 索引自身零机器绝对路径
    preview = json.dumps({"files": rows, "ci_root_cause": CI_DIAGNOSIS}, ensure_ascii=False)
    self_abs = bool(ABS_RE.search(preview))
    if self_abs:
        stale.append("巡检索引出现未脱敏机器绝对路径")

    n = len(rows)
    parse_ok = sum(r["ast_parse_ok"] for r in rows)
    parse_errors = [{"path": r["path"], "error": r["ast_parse_error"]}
                    for r in rows if not r["ast_parse_ok"]]
    role_totals: dict[str, int] = {}
    class_totals: dict[str, int] = {}
    portability_counts: dict[str, int] = {}
    for r in rows:
        for k, v in r["role_counts"].items():
            role_totals[k] = role_totals.get(k, 0) + v
        for k, v in r["class_counts"].items():
            class_totals[k] = class_totals.get(k, 0) + v
        portability_counts[r["ci_portability"]] = portability_counts.get(r["ci_portability"], 0) + 1

    all_hits = sum(sum(r["role_counts"].values()) for r in rows)
    host_bound = role_totals.get("CODE_HOST_BOUND", 0)
    run_dir_files = [r["path"] for r in rows if r["run_dir_assignment_lines"]]
    skip_gate_total = sum(r["skip_gates"] for r in rows)
    blob_matched = sum(r["git_blob_lf_match"] for r in rows)
    e60_totals = e60_audit.get("totals", {})

    hard_checks = [
        {"id": "TRACKED_PY_ENUMERATED", "verdict": PASS if (n > 0 and len(missing) == 0) else MISSING,
         "detail": f"git 跟踪 Python {n} 份（排除本索引自身/测试/证据 {len(SELF_EXCLUDE)} 份），git_ok={git_ok}"},
        {"id": "AST_PARSE_ACCOUNTED", "verdict": PASS if (parse_ok + len(parse_errors) == n) else STALE,
         "detail": f"AST 解析成功 {parse_ok}/{n}，解析失败 {len(parse_errors)} 份逐项登记："
                   + ("；".join(f"{e['path']} ({e['error']})" for e in parse_errors) or "无")},
        {"id": "LF_NORMALIZED_GIT_BLOB_MATCH", "verdict": PASS if (blobs and blob_matched == n) else STALE,
         "detail": f"LF 归一化内容 git blob SHA1 与 HEAD 一致 {blob_matched}/{n}（CI 检出内容确定）"},
        {"id": "ABS_HITS_REDACTED_AND_TAXONOMIZED", "verdict": PASS if (not any("命中未脱敏" in s or "未知" in s for s in stale)
                                                                          and all_hits > 0) else STALE,
         "detail": f"绝对路径字面量 {all_hits} 处，角色/类别全登记，命中脱敏 {sum(class_totals.values())}/{all_hits}"},
        {"id": "CI_PORTABILITY_CLASSIFIED", "verdict": PASS if sum(portability_counts.values()) == n else STALE,
         "detail": f"逐文件 CI 可移植性：NON_PORTABLE={portability_counts.get('NON_PORTABLE', 0)} / "
                   f"GUARD_ONLY={portability_counts.get('GUARD_ONLY', 0)} / PORTABLE={portability_counts.get('PORTABLE', 0)}"},
        {"id": "RUN_DIR_HOST_BINDING_ACCOUNTED", "verdict": PASS if len(run_dir_files) > 0 else STALE,
         "detail": f"RUN_DIR 宿主绝对路径赋值文件 {len(run_dir_files)} 份（12-22 Linux 相对路径污染根因）"},
        {"id": "REPLACEMENT_ADVICE_COMPLETE", "verdict": PASS if (host_bound > 0
                                                                  and sum(len(r['replacement_advice']) for r in rows) == host_bound) else STALE,
         "detail": f"CODE_HOST_BOUND {host_bound} 处均给出临时目录/环境变量替换建议"},
        {"id": "CI_ROOT_CAUSE_TEMPLATE_VERBATIM", "verdict": PASS if all(anchor_hits.values()) else STALE,
         "detail": f"{LESSONS_REL} 12-22 段锚点命中 {sum(anchor_hits.values())}/{len(CI_ANCHORS)}（28 文件 / 15 min / 1045+22 / RUN_DIR）"},
        {"id": "CI_DELTA_19_PROVENANCE_HONEST", "verdict": PASS if (CI_DIAGNOSIS["ci_coverage_delta"] == 19
                                                                    and not CI_DIAGNOSIS["delta_source_tracked"]) else STALE,
         "detail": "19 条 skip 差值登记为未跟踪诊断，不冒充 CI 当前实测"},
        {"id": "E60_COMPLEMENT_LINKAGE", "verdict": PASS if (e60_audit.get("verdict") == PASS
                                                             and e60_totals.get("post_cutover_abs_hits") == 0) else STALE,
         "detail": f"E60 证据 JSON 巡检 verdict={e60_audit.get('verdict')}，"
                   f"新规后绝对路径 {e60_totals.get('post_cutover_abs_hits')} 处"},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED", "verdict": PASS if (counts == {"PASS": 16, "MISSING": 0, "STALE": 0}
                                                                     and overall == PASS) else STALE,
         "detail": f"只读契约聚合 overall={overall}，counts={counts}"},
        {"id": "INDEX_SELF_RELATIVE_ONLY", "verdict": PASS if not self_abs else STALE,
         "detail": "巡检索引逐字段脱敏，自身零机器绝对路径"},
    ]

    verdict = MISSING if missing else (STALE if stale else PASS)
    return {
        "date": "2026-12-28",
        "verdict": verdict,
        "git_ok": git_ok,
        "self_excluded": sorted(SELF_EXCLUDE),
        "ci_root_cause": CI_DIAGNOSIS,
        "ci_root_cause_anchors": anchor_hits,
        "ast_parse_errors": parse_errors,
        "totals": {
            "files": n,
            "parse_ok": parse_ok,
            "parse_errors": len(parse_errors),
            "files_with_abs_hits": sum(bool(r["abs_hits"]) for r in rows),
            "abs_hits_total": all_hits,
            "role_counts": dict(sorted(role_totals.items())),
            "class_counts": dict(sorted(class_totals.items())),
            "portability_counts": dict(sorted(portability_counts.items())),
            "run_dir_assignment_files": len(run_dir_files),
            "code_host_bound_hits": host_bound,
            "guard_fixture_hits": role_totals.get("GUARD_FIXTURE", 0),
            "skip_gate_calls": skip_gate_total,
            "git_blob_lf_match": blob_matched,
            "hard_checks_total": len(hard_checks),
            "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        },
        "hard_checks": hard_checks,
        "files": rows,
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
    t = data["totals"]
    fig, axes = plt.subplots(1, 3, figsize=(18.0, 6.2), dpi=180)

    ax = axes[0]
    roles = t["role_counts"]
    keys = ["CODE_HOST_BOUND", "GUARD_FIXTURE", "DOC_MENTION", "TEXT_MENTION", "REGEX_PATTERN", "PATTERN_CONSTANT"]
    labels = ["宿主绑定代码", "护栏负例", "文档字符串", "长文本", "正则模式", "短前缀常量"]
    vals = [roles.get(k, 0) for k in keys]
    y = np.arange(len(keys))
    ax.barh(y, vals, color=["#c62828", "#6a1b9a", "#2e7d32", "#00838f", "#f9a825", "#757575"])
    for i, v in enumerate(vals):
        ax.text(v + 1, i, str(v), va="center", fontsize=9)
    ax.set_yticks(y, labels, fontsize=9)
    ax.set_xlabel("绝对路径字面量命中数（处）")
    ax.set_title(f"角色分类（总计 {t['abs_hits_total']} 处 / {t['files_with_abs_hits']} 文件）", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[1]
    cls = t["class_counts"]
    ck = sorted(cls, key=lambda k: -cls[k])
    ax.barh(ck, [cls[k] for k in ck], color="#1565c0")
    for i, k in enumerate(ck):
        ax.text(cls[k] + 1, i, str(cls[k]), va="center", fontsize=9)
    ax.set_xlabel("命中数（处，已脱敏）")
    ax.set_title(f"脱敏类别（RUN_DIR 赋值文件 {t['run_dir_assignment_files']} 份）", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[2]
    port = t["portability_counts"]
    pk = ["NON_PORTABLE", "GUARD_ONLY", "PORTABLE"]
    pn = ["非可移植（宿主绑定）", "仅护栏负例", "可移植"]
    pv = [port.get(k, 0) for k in pk]
    ax.bar(pn, pv, color=["#c62828", "#6a1b9a", "#2e7d32"])
    for i, v in enumerate(pv):
        ax.text(i, v + 1, str(v), ha="center", fontsize=9)
    ax.set_ylabel("Python 文件数（份）")
    ax.set_title(f"CI 可移植性（skip 门 {t['skip_gate_calls']} 处）", fontsize=11)
    ax.grid(axis="y", alpha=0.3)

    fig.suptitle(f"E61 源码绝对路径依赖巡检 — verdict={data['verdict']} / 硬校验 "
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
    print(f"verdict={data['verdict']} files={t.get('files')} hits={t.get('abs_hits_total')} "
          f"host_bound={t.get('code_host_bound_hits')} run_dir_files={t.get('run_dir_assignment_files')} "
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
