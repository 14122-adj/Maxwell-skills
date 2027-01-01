#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E69 护栏：E64 401 点时长与 E51 台账覆盖缺口只读核对（纯解析零 AEDT）。"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e51_solve_duration_index as e51  # noqa: E402
import e69_duration_coverage_index as e69  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / e69.OUT_REL
FIG = ROOT / e69.FIG_REL
BS = chr(92)
FAKE_CHECKER = (
    "def check_contracts(root=None):\n"
    "    return {'counts': {'PASS': 16, 'MISSING': 0, 'STALE': 0}, 'overall': 'PASS'}\n"
)


def _make_root(tmp_path: Path, *, mutate=None) -> Path:
    """构造最小可控 root：复制 E51/E64 证据与文档，注入可控的 checker 桩。"""
    for rel in (e69.E51_OUT_REL, e69.E64_FAIL_REL, e69.E64_PASS_REL,
                e69.BACKLOG_REL, e69.LESSONS_REL):
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)
    (tmp_path / e69.CHECKER_REL).write_text(FAKE_CHECKER, encoding="utf-8")
    if mutate is not None:
        mutate(tmp_path)
    return tmp_path


@pytest.fixture(scope="module")
def audit() -> dict:
    return e69.build_audit(ROOT)


def test_audit_pass_twelve_hard_checks(audit):
    assert audit["verdict"] == e69.PASS
    assert audit["missing"] == []
    assert audit["stale"] == []
    assert audit["hard_checks_total"] == 12
    assert audit["hard_checks_pass"] == 12
    assert all(h["verdict"] == e69.PASS for h in audit["hard_checks"])


def test_pool_numbers_recomputed_verbatim(audit):
    p = audit["pool"]
    assert p["e51"]["n_entries"] == 26
    assert audit["e51_snapshot_recomputed"]["phase_counts"] == {
        "SOLVE_401": 16, "BUILD_VALIDATE": 9, "ANALYZE_FAIL": 1}
    assert p["e51"]["analyze_ok_mean_s"] == 1331.1562
    cov = p["coverage"]
    assert (cov["solve_401_e51"], cov["solve_401_e64_gap"], cov["solve_401_union"]) == (16, 4, 20)
    assert cov["solve_401_e51_share"] == 0.8
    assert cov["build_validate_e51_share"] == 0.692308
    assert cov["all_e51_share"] == 0.764706
    uni = p["union_solve_401"]
    assert (uni["min_s"], uni["max_s"], uni["mean_s"]) == (943.5, 2115.9, 1283.45)
    assert (uni["n_within_17_30_min"], uni["n_under_17_min"], uni["n_over_30_min"]) == (12, 5, 3)
    assert (p["e64_gap"]["n_within_17_30_min"], p["e64_gap"]["n_under_17_min"]) == (3, 1)


def test_e64_design_case_split_and_section0_impact(audit):
    dc = audit["pool"]["e64_design_cases"]
    single = dc["single_slice_failed_diagnosis"]
    skew = dc["skew075_three_slice_pass"]
    assert single["design_case_s"] == 1160.1 and single["countable_design_case"] is False
    assert skew["solve_sum_s"] == 3248.6 and skew["build_sum_s"] == 119.4
    assert skew["design_case_s"] == 3368.0 and skew["design_case_min"] == 56.1333
    assert skew["theoretical_24h_design_cases"] == 25.6532
    assert dc["day_total"]["n_solve_401"] == 4 and dc["day_total"]["countable_design_cases"] == 1
    assert dc["day_total"]["total_s"] == 4528.1
    s0 = audit["pool"]["section0_impact"]
    assert s0["implied_minutes_per_case"] == 36.9231
    assert s0["implied_outside_band"] is True
    assert s0["e64_skew_design_case_exceeds_30_min"] is True
    assert s0["theory_not_measured_achievement"] is True
    assert s0["verdict"] == "DENOMINATOR_MIX_PERSISTS_AFTER_E64_INGEST"


def test_gap_entries_eight_verbatim_and_doc_anchor_only(audit):
    gap = audit["gap_entries"]
    assert len(gap) == 8
    assert [(g["entry_id"], g["duration_s"]) for g in gap] == [
        ("E64_single_build_s1", 38.2), ("E64_single_solve_s0", 1121.9),
        ("E64_skew075_build_s0", 36.2), ("E64_skew075_build_s1", 39.9),
        ("E64_skew075_build_s2", 43.3), ("E64_skew075_solve_s0", 1147.4),
        ("E64_skew075_solve_s1", 1013.3), ("E64_skew075_solve_s2", 1087.9),
    ]
    assert all(g["duration_source"] == "DOC_ANCHOR_ONLY" for g in gap)
    assert all(g["log_ref"] is None and g["log_ref_verified"] is False for g in gap)
    assert all(g["evidence_path"] in audit["e64_evidence_checks"] for g in gap)


def test_e51_snapshot_untouched_and_index_on_disk_matches_live(audit):
    e51_live = e51.build_index()
    assert e51_live["summary"]["n_entries"] == 26
    assert e51_live["summary"]["n_solve_401"] == 16
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    assert idx["verdict"] == e69.PASS
    assert idx["pool"] == audit["pool"]
    assert idx["gap_entries"] == audit["gap_entries"]
    assert idx["hard_checks"] == audit["hard_checks"]
    assert idx["lf_sha256"] == audit["lf_sha256"]
    assert FIG.is_file() and FIG.stat().st_size > 10000


def test_index_and_evidence_relative_only_lf():
    idx = INDEX.read_bytes()
    assert b"\r\n" not in idx
    text = idx.decode("utf-8")
    assert "D:/" not in text and "D:" + BS not in text
    assert "ANSYS MaxWell_skill" not in text and "ANSYS_Run" not in text
    assert e69.PATH_RE.search(text) is None
    assert icc.check_contracts(root=ROOT)["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}


def test_e64_evidence_json_has_no_duration_fields(audit):
    for rel, chk in audit["e64_evidence_checks"].items():
        assert chk["timing_n_points"] == 401
        assert chk["torque_n_points"] == 401
        assert chk["has_duration_tokens"] == []
    assert audit["e64_evidence_checks"][e69.E64_FAIL_REL]["verdict"] == "FAIL"
    assert audit["e64_evidence_checks"][e69.E64_PASS_REL]["verdict"] == "PASS"


def test_anchor_hits_all_ten(audit):
    assert len(audit["anchor_hits"]) == 10
    assert all(audit["anchor_hits"].values())


def test_classify_snapshot_three_states(audit):
    verdict, reasons = e69.classify_snapshot(audit, copy.deepcopy(audit))
    assert (verdict, reasons) == (e69.PASS, [])
    verdict, reasons = e69.classify_snapshot(audit, {})
    assert verdict == e69.MISSING and len(reasons) == 8
    bad = copy.deepcopy(audit)
    bad["pool"]["coverage"]["solve_401_e51_share"] = 0.9
    verdict, reasons = e69.classify_snapshot(audit, bad)
    assert verdict == e69.STALE and "字段漂移: pool" in reasons
    bad = copy.deepcopy(audit)
    bad["hard_checks_pass"] = 11
    verdict, reasons = e69.classify_snapshot(audit, bad)
    assert verdict == e69.STALE and "计数漂移: hard_checks_pass" in reasons


def test_missing_when_required_files_absent(tmp_path):
    data = e69.build_audit(tmp_path)
    assert data["verdict"] == e69.MISSING
    assert any(e69.E51_OUT_REL in m for m in data["missing"])
    assert any(e69.E64_FAIL_REL in m for m in data["missing"])
    assert any(e69.E64_PASS_REL in m for m in data["missing"])


def test_stale_when_e51_snapshot_tampered(tmp_path):
    def mutate(d: Path):
        p = d / e69.E51_OUT_REL
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["entries"].pop()
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("E51 条目数漂移" in s for s in data["stale"])


def test_stale_when_e64_entry_injected_into_e51(tmp_path):
    def mutate(d: Path):
        p = d / e69.E51_OUT_REL
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["entries"].append({
            "entry_id": "E64_single_solve_s0", "case_id": "E64_single_failed",
            "phase": "SOLVE_401", "analyze_ok_s": 1121.9,
        })
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("已混入 E51 快照" in s for s in data["stale"])


def test_stale_when_doc_duration_anchor_drift(tmp_path):
    def mutate(d: Path):
        p = d / e69.BACKLOG_REL
        p.write_text(p.read_text(encoding="utf-8").replace("1121.9 s", "1999.9 s"), encoding="utf-8")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("时长文本锚点漂移" in s for s in data["stale"])


def test_stale_when_e64_evidence_injects_duration(tmp_path):
    def mutate(d: Path):
        p = d / e69.E64_FAIL_REL
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["injected_solve_s"] = 1121.9
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8", newline="\n")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("出现时长字段" in s for s in data["stale"])


def test_stale_when_e64_verdict_tampered(tmp_path):
    def mutate(d: Path):
        p = d / e69.E64_FAIL_REL
        p.write_text(p.read_text(encoding="utf-8").replace('"verdict": "FAIL"', '"verdict": "PASS"'),
                     encoding="utf-8")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("FAIL 留档 verdict 漂移" in s for s in data["stale"])


def test_stale_when_e36_counts_polluted(tmp_path):
    def mutate(d: Path):
        (d / e69.CHECKER_REL).write_text(
            "def check_contracts(root=None):\n"
            "    return {'counts': {'PASS': 15, 'MISSING': 1, 'STALE': 0}, 'overall': 'MISSING'}\n",
            encoding="utf-8")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("E36 16 级 counts 漂移" in s for s in data["stale"])


def test_stale_when_absolute_path_injected(tmp_path):
    def mutate(d: Path):
        p = d / e69.E64_FAIL_REL
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["injected_path"] = "D:/ANSYS_Run/secret.log"
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data = e69.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e69.STALE
    assert any("机器绝对路径" in s for s in data["stale"])


def test_readonly_idempotent(audit):
    again = e69.build_audit(ROOT)
    assert again["pool"] == audit["pool"]
    assert again["gap_entries"] == audit["gap_entries"]
    assert again["hard_checks"] == audit["hard_checks"]
    assert again["lf_sha256"] == audit["lf_sha256"]
