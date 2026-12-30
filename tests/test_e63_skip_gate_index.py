#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E63 护栏：全仓 pytest skip 门与 CI 覆盖缺口索引三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import ast
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e60_evidence_hygiene_index as e60  # noqa: E402
import e61_source_path_index as e61  # noqa: E402
import e63_skip_gate_index as e63  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / e63.OUT_REL
FIG = ROOT / e63.FIG_REL
BS = chr(92)


@pytest.fixture(scope="module")
def audit() -> dict:
    return e63.build_audit(ROOT)


def test_audit_pass_fourteen_hard_checks(audit):
    assert audit["verdict"] == e63.PASS
    assert audit["missing"] == []
    assert audit["stale"] == []
    assert len(audit["hard_checks"]) == 14
    assert all(h["verdict"] == e63.PASS for h in audit["hard_checks"])


def test_totals_verbatim(audit):
    """E61 skip 门 23 处与 19 条 CI 差值逐门对账，提交前后确定。"""
    t = audit["totals"]
    assert t["files"] == 288
    assert t["parse_ok"] == 287
    assert t["parse_errors"] == 1
    assert t["gates_total"] == 23
    assert t["files_with_gates"] == 13
    assert t["static_case_count"] == 35
    assert t["parametrized_case_count"] == 16
    assert t["gate_type_counts"] == {"CALL_SKIP": 16, "MARK_SKIPIF": 7}
    assert t["dependency_counts"] == {
        "GENERATED_EVIDENCE": 7, "GENERATED_SCRIPT": 3, "HOST_AEDT": 5,
        "LEGACY_SCRIPT": 3, "RUN_DIR_CSV": 5,
    }
    assert t["ci_reachability_counts"] == {
        "CI_CONDITIONAL": 5, "CI_GENERATED_OR_LOCAL": 10, "CI_SKIPPED_EXTERNAL": 8,
    }
    assert t["ci_delta_gate_lines"] == 8
    assert t["ci_delta_cases"] == 19
    assert t["requires_maxwell_definitions"] == 1
    assert t["requires_maxwell_usages"] == 0
    assert t["git_blob_lf_match"] == 288
    assert t["hard_checks_total"] == 14
    assert t["hard_checks_pass"] == 14
    assert [e["path"] for e in audit["ast_parse_errors"]] == ["projects/e8e6/e6_demag_solver.py"]


def test_index_on_disk_matches_live_audit(audit):
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    assert idx["verdict"] == e63.PASS
    assert idx["totals"] == audit["totals"]
    assert idx["hard_checks"] == audit["hard_checks"]
    assert idx["ci_coverage_gap"] == audit["ci_coverage_gap"]
    assert idx["ci_delta_recomputed"] == audit["ci_delta_recomputed"]
    assert idx["gates"] == audit["gates"]
    assert len(idx["files"]) == 288
    assert FIG.is_file() and FIG.stat().st_size > 0


def test_index_contains_no_machine_absolute_paths():
    text = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in text and "D:" + BS not in text
    assert "ANSYS MaxWell_skill" not in text
    assert "ANSYS_Run" not in text
    assert e60.ABS_RE.search(text) is None
    assert e63.PATH_RE.search(text) is None


def test_ci_delta_19_recomputed_from_eight_gate_lines(audit):
    rows = audit["ci_delta_recomputed"]
    assert [r["case_count"] for r in rows] == [1, 1, 1, 1, 1, 5, 5, 4]
    assert sum(r["case_count"] for r in rows) == 19
    assert [(r["path"], r["line"]) for r in rows] == list(e63.DELTA_ANCHORS)
    gap = audit["ci_coverage_gap"]
    assert gap["linux_ci_skipped"] - gap["windows_skipped"] == 19
    assert gap["delta_source_tracked"] is False
    assert gap["tracked_anchor"] == "docs/DAILY_LESSONS.md:920"
    assert all(r["ci_reachability"] == "CI_SKIPPED_EXTERNAL" for r in rows)


def test_gate_ledger_every_gate_field_populated(audit):
    for g in audit["gates"]:
        assert g["gate_type"] in e63.GATE_TYPES
        assert g["dependency_class"] in e63.DEPENDENCY_CLASSES
        assert g["ci_reachability"] in e63.CI_REACHABILITY
        assert g["reason"] and g["line"] > 0
        assert g["case_count"] == g["parametrize_count"] >= 1
        assert not e60.ABS_RE.search(g["reason"])
        assert not e60.ABS_RE.search(g["external_artifact_ref"])


def test_parametrize_multiplier_synthetic_and_module_constants():
    src = (
        "import pytest\n"
        "CASES = ['a', 'b', 'c']\n"
        "@pytest.mark.parametrize('case', CASES)\n"
        "def test_skip_gate():\n"
        "    pytest.skip('外部 CSV 不在本机')\n"
    )
    tree = ast.parse(src)
    consts = e63.module_list_constants(tree)
    assert consts == {"CASES": 3}
    fn = tree.body[-1]
    mult, params = e63.parametrize_multiplier(fn, consts)
    assert (mult, params) == (3, ["case"])
    gates, summary = e63.scan_gates("tests/test_synth.py", src.encode("utf-8"))
    assert summary["gate_count"] == 1 and summary["case_count"] == 3
    assert gates[0]["case_count"] == 3
    assert gates[0]["dependency_class"] == "RUN_DIR_CSV"


def test_fstring_reason_template_and_call_types():
    src = (
        "import pytest\n"
        "@pytest.mark.skipif(False, reason='ansysedt 未安装')\n"
        "def test_a():\n"
        "    pytest.skip(f'CSV 已被清理（TEMP 区）: {csv}')\n"
        "@pytest.mark.skip(reason='老脚本不存在')\n"
        "def test_b():\n"
        "    pass\n"
    )
    gates, _ = e63.scan_gates("tests/test_synth2.py", src.encode("utf-8"))
    by_line = {g["line"]: g for g in gates}
    assert len(gates) == 3
    assert by_line[2]["gate_type"] == "MARK_SKIPIF"
    assert by_line[2]["dependency_class"] == "HOST_AEDT"
    assert by_line[4]["gate_type"] == "CALL_SKIP"
    assert by_line[4]["reason_kind"] == "F_STRING_TEMPLATE"
    assert by_line[4]["reason"] == "CSV 已被清理（TEMP 区）: {expr}"
    assert by_line[5]["gate_type"] == "MARK_SKIP"
    assert by_line[5]["dependency_class"] == "LEGACY_SCRIPT"


def test_reason_redaction_uses_e61_placeholders():
    host = "D:" + "/ANSYS_Run/csv/tq.csv"
    got = e63.redact_reason("外部产物缺失: " + host)
    assert got == "外部产物缺失: RUN_DIR/<basename>"
    assert not e60.ABS_RE.search(got)


def test_external_artifact_ref_and_dependency_taxonomy():
    assert e63.classify_dependency("E17 CSV 不在本机", "tests/a.py") == "RUN_DIR_CSV"
    assert e63.classify_dependency("生成脚本未生成（--gen 未跑）", "tests/a.py") == "GENERATED_SCRIPT"
    assert e63.classify_dependency("真机 check JSON 未生成", "tests/a.py") == "GENERATED_EVIDENCE"
    assert e63.classify_dependency("ansysedt 未安装", "tests/a.py") == "HOST_AEDT"
    assert e63.classify_dependency("老脚本不存在", "tests/a.py") == "LEGACY_SCRIPT"
    assert e63.external_artifact_ref("RUN_DIR_CSV", "tests/a.py") == "RUN_DIR/<external_csv>"
    assert e63.external_artifact_ref("HOST_AEDT", "tests/a.py") == ""


def test_requires_maxwell_alias_declared_not_counted(audit):
    assert audit["totals"]["requires_maxwell_definitions"] == 1
    assert audit["totals"]["requires_maxwell_usages"] == 0
    conftest = next(r for r in audit["files"] if r["path"] == "tests/conftest.py")
    assert conftest["gate_count"] == 1 and conftest["alias_definitions"] == 1


def test_daily_lessons_1222_anchors_verbatim(audit):
    assert all(audit["ci_root_cause_anchors"].values())
    assert set(audit["ci_root_cause_anchors"]) == set(e63.CI_ANCHORS)


def test_e61_e60_e36_linkage_unpolluted(audit):
    e61_live = e61.build_audit(ROOT)
    e60_live = e60.build_audit(ROOT)
    assert e61_live["totals"]["skip_gate_calls"] == audit["totals"]["gates_total"]
    assert e61_live["verdict"] == e60_live["verdict"] == e63.PASS
    assert e60_live["totals"]["post_cutover_abs_hits"] == 0
    assert icc.check_contracts(root=ROOT)["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}


def test_classify_snapshot_three_states(audit):
    verdict, reasons = e63.classify_snapshot(audit, copy.deepcopy(audit))
    assert (verdict, reasons) == (e63.PASS, [])
    verdict, reasons = e63.classify_snapshot(audit, {})
    assert verdict == e63.MISSING and len(reasons) >= 6
    bad = copy.deepcopy(audit)
    bad["ci_delta_recomputed"][0]["case_count"] = 99
    verdict, reasons = e63.classify_snapshot(audit, bad)
    assert verdict == e63.STALE and "19 条 skip 差值逐门台账漂移" in reasons


def test_stale_when_anchor_line_drift(audit):
    bad = copy.deepcopy(audit)
    bad["gates"][0]["line"] += 1
    verdict, reasons = e63.classify_snapshot(audit, bad)
    assert verdict == e63.STALE and "skip 门台账漂移" in reasons


def test_stale_when_delta_total_or_verdict_tampered(audit):
    bad = copy.deepcopy(audit)
    bad["totals"]["ci_delta_cases"] = 18
    verdict, reasons = e63.classify_snapshot(audit, bad)
    assert verdict == e63.STALE and "totals.ci_delta_cases 漂移" in reasons
    bad = copy.deepcopy(audit)
    bad["verdict"] = e63.STALE
    verdict, _ = e63.classify_snapshot(audit, bad)
    assert verdict == e63.STALE


def test_missing_when_required_files_absent(tmp_path):
    d = e63.build_audit(tmp_path)
    assert d["verdict"] == e63.MISSING
    assert e63.CHECKER_REL in d["missing"]
    assert e63.E61_OUT_REL in d["missing"]
    assert e63.PASS != e63.MISSING != e63.STALE


def test_readonly_idempotent(audit):
    again = e63.build_audit(ROOT)
    assert again["totals"] == audit["totals"]
    assert again["hard_checks"] == audit["hard_checks"]
    assert again["ci_delta_recomputed"] == audit["ci_delta_recomputed"]
    assert [g["line"] for g in again["gates"]] == [g["line"] for g in audit["gates"]]
