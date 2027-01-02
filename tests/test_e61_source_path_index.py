#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E61 护栏：全仓 Python 源码机器绝对路径依赖巡检三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e60_evidence_hygiene_index as e60  # noqa: E402
import e61_source_path_index as e61  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / e61.OUT_REL
BS = chr(92)


@pytest.fixture(scope="module")
def audit() -> dict:
    return e61.build_audit(ROOT)


def test_audit_pass_twelve_hard_checks(audit):
    assert audit["verdict"] == e61.PASS
    assert audit["missing"] == []
    assert audit["stale"] == []
    assert len(audit["hard_checks"]) == 12
    assert all(h["verdict"] == e61.PASS for h in audit["hard_checks"])


def test_totals_verbatim(audit):
    """LF 归一唯一口径，提交前后与 CI 干净检出逐位一致。"""
    t = audit["totals"]
    assert t["files"] == 296
    assert t["parse_ok"] == 295
    assert t["parse_errors"] == 1
    assert t["files_with_abs_hits"] == 88
    assert t["abs_hits_total"] == 244
    assert t["role_counts"] == {
        "CODE_HOST_BOUND": 135, "DOC_MENTION": 31, "GUARD_FIXTURE": 35,
        "PATTERN_CONSTANT": 34, "REGEX_PATTERN": 8, "TEXT_MENTION": 1,
    }
    assert t["class_counts"] == {
        "ANSYS_INSTALL": 16, "MCP_SERVER": 6, "MOTORCAD_INSTALL": 2,
        "OTHER_ABS": 94, "REPO_ROOT": 5, "RUN_DIR": 121,
    }
    assert t["portability_counts"] == {"GUARD_ONLY": 13, "NON_PORTABLE": 66, "PORTABLE": 217}
    assert t["run_dir_assignment_files"] == 15
    assert t["code_host_bound_hits"] == 135
    assert t["guard_fixture_hits"] == 35
    assert t["skip_gate_calls"] == 24
    assert t["git_blob_lf_match"] == 296
    assert t["hard_checks_pass"] == 12


def test_index_on_disk_matches_live_audit(audit):
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    assert idx["verdict"] == e61.PASS
    assert idx["totals"] == audit["totals"]
    assert idx["hard_checks"] == audit["hard_checks"]
    assert idx["ci_root_cause"] == audit["ci_root_cause"]
    assert len(idx["files"]) == 296
    assert [r["path"] for r in idx["files"]] == [r["path"] for r in audit["files"]]


def test_index_contains_no_machine_absolute_paths():
    text = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in text and "D:" + BS not in text
    assert "ANSYS MaxWell_skill" not in text
    assert "ANSYS_Run" not in text
    assert e60.ABS_RE.search(text) is None


def test_redaction_all_six_classes():
    cases = {
        "RUN_DIR": "D:/ANSYS_Run/csv/tq.csv",
        "REPO_ROOT": "D:/桌面/ANSYS MaxWell_skill/src/a.py",
        "ANSYS_INSTALL": "D:/Program Files/AnsysEM/AnsysEM21.1/Win64/ansysedt.exe",
        "MCP_SERVER": "D:/mcp-maxwell/server.py",
        "MOTORCAD_INSTALL": "F:/ANSYS Motor CAD/AnsysMotorCAD/v252/Motor-CAD.exe",
        "OTHER_ABS": "/mnt/data/tq.csv",
    }
    for cls, value in cases.items():
        got_cls, placeholder = e61.redact_absolute(value)
        assert got_cls == cls
        assert placeholder == e61.CLASS_PLACEHOLDERS[cls]
        assert not e60.ABS_RE.search(placeholder)


def test_scope_and_advice_coverage():
    assert e61.scope_of("run_motor.py") == "root"
    assert e61.scope_of("tests/test_e61_source_path_index.py") == "tests"
    assert e61.scope_of("projects/IPM_8p48s/spm_build.py") == "projects"
    assert set(e61.CLASS_ADVICE) == set(e61.CLASS_PLACEHOLDERS)
    assert all("temp" in v or "相对路径" in v or "environ" in v for v in e61.CLASS_ADVICE.values())


def test_ast_parse_accounted_and_blob_match(audit):
    assert [e["path"] for e in audit["ast_parse_errors"]] == ["projects/e8e6/e6_demag_solver.py"]
    assert all(r["git_blob_lf_match"] for r in audit["files"])
    assert all(r["path"] not in e61.SELF_EXCLUDE for r in audit["files"])


def test_run_dir_host_binding_files_are_non_portable(audit):
    run_dir = [r for r in audit["files"] if r["run_dir_assignment_lines"]]
    assert len(run_dir) == 15
    assert all(r["ci_portability"] == "NON_PORTABLE" for r in run_dir)
    assert all(r["class_counts"].get("RUN_DIR", 0) >= 1 for r in run_dir)
    assert all(len(r["replacement_advice"]) == r["role_counts"].get("CODE_HOST_BOUND", 0) for r in audit["files"])


def test_ci_root_cause_anchors_verbatim(audit):
    assert all(audit["ci_root_cause_anchors"].values())
    assert audit["ci_root_cause"]["ci_coverage_delta"] == 19
    assert audit["ci_root_cause"]["delta_source_tracked"] is False
    assert audit["ci_root_cause"]["worktree_polluted_files"] == 28
    assert audit["ci_root_cause"]["job_timeout_minutes"] == 15


def test_role_classification_docstring_vs_code(tmp_path):
    src = (
        '"""模块文档含 D:/ANSYS_Run/a.csv 仅说明。"""\n'
        'import re\n'
        'RUN_DIR = "D:/ANSYS_Run"\n'
        'PAT = re.compile(r"D:/")\n'
        'PREFIX = "D:/"\n'
        'def test_abs_forbidden():\n'
        '    with pytest.raises(ValueError):\n'
        '        check("D:/ANSYS_Run/legacy_forbidden")\n'
    )
    row = e61.scan_source("tests/test_sample.py", src.encode("utf-8"))
    roles = {h["role"] for h in row["abs_hits"]}
    assert {"DOC_MENTION", "CODE_HOST_BOUND", "REGEX_PATTERN", "PATTERN_CONSTANT", "GUARD_FIXTURE"} <= roles
    assert row["run_dir_assignment_lines"] == [3]
    assert row["ci_portability"] == "NON_PORTABLE"
    assert row["ast_parse_ok"] is True


def test_enclosing_functions_keeps_outer_test_name():
    src = (
        "def test_absolute_path_guard():\n"
        "    def mut():\n"
        '        return "D:/ANSYS_Run/forbidden"\n'
        "    return mut\n"
    )
    tree = ast.parse(src)
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    const = next(n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    assert e61.enclosing_functions(const, parents) == ("mut", "test_absolute_path_guard")
    row = e61.scan_source("tests/test_guard_synth.py", src.encode("utf-8"))
    assert row["abs_hits"][0]["role"] == "GUARD_FIXTURE"
    assert row["ci_portability"] == "GUARD_ONLY"


def test_scan_source_wrapped_run_dir_and_skip_gates():
    src = (
        "from pathlib import Path\n"
        'RUN_DIR = Path(r"D:\\ANSYS_Run")\n'
        "import pytest\n"
        '@pytest.mark.skipif(not True, reason="外部 CSV 不在 CI")\n'
        "def test_ext():\n"
        '    pytest.skip("真机产物未生成")\n'
    )
    row = e61.scan_source("probe.py", src.encode("utf-8"))
    assert row["run_dir_assignment_lines"] == [2]
    assert row["skip_gates"] == 2
    assert row["ci_portability"] == "NON_PORTABLE"


def test_syntax_error_does_not_silently_drop_file():
    row = e61.scan_source("broken.py", b"def f(:\n    pass\n")
    assert row["ast_parse_ok"] is False
    assert "SyntaxError" in row["ast_parse_error"]
    assert row["abs_hits"] == []


def test_three_state_missing_when_required_anchors_absent(tmp_path):
    d = e61.build_audit(tmp_path)
    assert d["verdict"] == e61.MISSING
    assert e61.CHECKER_REL in d["missing"]
    assert e61.PASS != e61.MISSING != e61.STALE


def test_stale_when_host_bound_absolute_path_injected(tmp_path):
    """合成新源码含宿主绝对路径赋值 ⇒ STALE（护住 12-22 CI 第一根因）。"""
    for rel in (e61.CHECKER_REL, e61.E60_INDEX_REL, e61.E60_OUT_REL, e61.LESSONS_REL, e61.BACKLOG_REL):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}\n", encoding="utf-8")
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_synth.py").write_text(
        'RUN_DIR = "D:/ANSYS_Run"\n', encoding="utf-8"
    )
    d = e61.build_audit(tmp_path)
    assert d["verdict"] == e61.STALE
    hc = {h["id"]: h for h in d["hard_checks"]}
    assert hc["RUN_DIR_HOST_BINDING_ACCOUNTED"]["verdict"] == e61.PASS
    assert "LF_NORMALIZED_GIT_BLOB_MATCH" in hc


def test_stale_when_lessons_anchor_drift(tmp_path):
    """12-22 根因文档锚点漂移 ⇒ CI_ROOT_CAUSE_TEMPLATE_VERBATIM 报 STALE。"""
    for rel in (e61.CHECKER_REL, e61.E60_INDEX_REL, e61.E60_OUT_REL, e61.LESSONS_REL, e61.BACKLOG_REL):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}\n", encoding="utf-8")
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "a.py").write_text(
        'RUN_DIR = "D:/ANSYS_Run"\n', encoding="utf-8"
    )
    d = e61.build_audit(tmp_path)
    hc = {h["id"]: h for h in d["hard_checks"]}
    assert hc["CI_ROOT_CAUSE_TEMPLATE_VERBATIM"]["verdict"] == e61.STALE
    assert d["verdict"] == e61.STALE


def test_e36_counts_unpolluted_and_readonly_idempotent(audit):
    assert icc.check_contracts(root=ROOT)["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    again = e61.build_audit(ROOT)
    assert again["totals"] == audit["totals"]
    assert again["hard_checks"] == audit["hard_checks"]
    assert [r["path"] for r in again["files"]] == [r["path"] for r in audit["files"]]
