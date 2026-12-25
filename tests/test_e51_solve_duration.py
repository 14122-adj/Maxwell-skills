#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E51 护栏：单实例 401 点求解时长台账与 §0 case/天上限口径三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e51_solve_duration_index as idx_mod  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX_REL = icc.E51_INDEX_JSON
INDEX = ROOT / INDEX_REL


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_solve_duration_ledger(ROOT)


@pytest.fixture(scope="module")
def full() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _failed(report: dict) -> set[str]:
    return {h["id"] for h in report.get("hard_checks", []) if h["verdict"] != icc.PASS}


def _fake_root(tmp_path: Path, index_mutate=None, doc_mutate=None) -> Path:
    """构造只读测试副本：索引 + 所有被引证据 + 两个锚点文档。"""
    idx = _read_index()
    refs = {icc.E51_BACKLOG, icc.E51_DAILY, INDEX_REL}
    for e in idx["entries"]:
        for key in ("evidence_path", "secondary_evidence"):
            if e.get(key):
                refs.add(e[key])
    for rel in sorted(refs):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_file():
            text = src.read_text(encoding="utf-8")
            if rel in (icc.E51_BACKLOG, icc.E51_DAILY) and doc_mutate:
                text = doc_mutate(rel, text)
            dst.write_text(text, encoding="utf-8", newline="\n")
    if index_mutate:
        index_mutate(idx)
    (tmp_path / INDEX_REL).write_text(
        json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_real_repo_e51_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == len(icc.E51_HARD_IDS)
    assert not _failed(rep)


def test_e36_counts_not_polluted(full):
    assert full["overall"] == icc.PASS
    assert full["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert full["solve_duration"]["verdict"] == icc.PASS


def test_section0_self_consistency_recomputed(rep):
    s0 = rep["section0"]
    assert s0["band_range_per_day"] == [48.0, 84.7059]
    assert s0["theory_39_implied_minutes"] == 36.9231
    assert s0["theory_in_band"] is False
    assert s0["theory_is_measured"] is False
    assert s0["verdict"] == "SELF_INCONSISTENT_DENOMINATOR_MIX"


def test_entry_phases_and_summary_recomputed(rep):
    rc = rep["recomputed_summary"]
    assert (rc["n_entries"], rc["n_solve_401"], rc["n_failure_excluded"]) == (26, 16, 1)
    assert rc["n_by_phase"] == {"SOLVE_401": 16, "BUILD_VALIDATE": 9, "ANALYZE_FAIL": 1}
    assert (rc["analyze_ok_min_s"], rc["analyze_ok_max_s"]) == (943.5, 2115.9)
    assert (rc["n_within_17_30_min"], rc["n_over_30_min"], rc["n_under_17_min"]) == (9, 3, 4)


def test_denominator_slice_vs_design_case(rep):
    d = rep["denominators"]
    assert d["slices_per_design_case"] == 3
    assert d["theoretical_39_slices_to_design_cases"] == 13.0
    assert "3 次 401 点 FEA 求解/天" in d["e46_claim"]


def test_e34_total_mislabel_correction(rep):
    e34 = [e for e in _read_index()["entries"] if e["entry_id"].startswith("E34_noload_s")]
    assert [(e["analyze_ok_s"], e["total_s"]) for e in e34] == [
        (1064.7, 1082.1), (1024.6, 1041.0), (994.6, 1010.7)]
    assert all("TOTAL" in e["note"] for e in e34)
    assert rep["recomputed_summary"]["n_doc_label_mismatch"] == 3


def test_over_band_and_failure_excluded(rep):
    idx = _read_index()
    over = [e for e in idx["entries"]
            if e["phase"] == "SOLVE_401" and e["analyze_ok_s"] > 1800.0]
    assert [e["entry_id"] for e in over] == [
        "E49_full_loss_s0", "E49_full_loss_s1", "E49_full_loss_s2"]
    fail = [e for e in idx["entries"] if e["phase"] == "ANALYZE_FAIL"]
    assert len(fail) == 1 and fail[0]["analyze_ok_s"] is None


def test_generator_matches_committed_index():
    built = idx_mod.build_index()
    disk = _read_index()
    assert built["summary"] == disk["summary"]
    assert built["entries"] == disk["entries"]
    assert idx_mod.verify_repo_links(built["entries"]) == []


# ── 三态护栏：MISSING / STALE ─────────────────────────────────────────────────

def test_missing_index_returns_missing(tmp_path):
    r = icc.check_solve_duration_ledger(tmp_path)
    assert r["verdict"] == icc.MISSING


def test_missing_entries_returns_missing(tmp_path):
    root = _fake_root(tmp_path, index_mutate=lambda d: d.pop("entries"))
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.MISSING


def test_missing_evidence_file_returns_stale(tmp_path):
    def mut(d):
        d["entries"][0]["evidence_path"] = "docs/NOT_EXIST_2026_12_25.md"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "ALL_ENTRIES_EVIDENCE_LINKED" in _failed(r)


def test_section0_doc_anchor_drift_returns_stale(tmp_path):
    root = _fake_root(tmp_path, doc_mutate=lambda rel, t: t.replace(
        icc.E51_S0_ANCHOR, "AEDT 单实例，单次 5–8 min；24h 连续理论 200"))
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE


def test_duration_value_tamper_returns_stale(tmp_path):
    def mut(d):
        d["entries"][0]["analyze_ok_s"] = 500.0
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "SUMMARY_RECOMPUTED" in _failed(r)


def test_relax_theory_39_returns_stale(tmp_path):
    def mut(d):
        d["section0_claim"]["declared_theoretical_cases_per_day"] = 48
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "S0_39_VS_BAND_RECOMPUTED" in _failed(r)


def test_claim_theory_as_measured_returns_stale(tmp_path):
    def mut(d):
        d["section0_claim"]["theory_is_measured_achievement"] = True
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "THEORY_NOT_CLAIMED_AS_MEASURED" in _failed(r)


def test_denominator_ratio_tamper_returns_stale(tmp_path):
    def mut(d):
        d["denominators"]["slices_per_design_case"] = 1
        d["denominators"]["theoretical_39_slices_to_design_cases"] = 39.0
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "DENOMINATOR_SEPARATED" in _failed(r)


def test_machine_absolute_path_injected_returns_stale(tmp_path):
    def mut(d):
        d["entries"][0]["log_ref"] = "D:/ANSYS_Run/spm_m2_e34_t096a083c7_skew075_s0.log"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert {"ALL_ENTRIES_EVIDENCE_LINKED", "NO_MACHINE_ABSOLUTE_PATHS"} <= _failed(r)


def test_e34_correction_erased_returns_stale(tmp_path):
    def mut(d):
        for e in d["entries"]:
            if e["entry_id"].startswith("E34_noload_s"):
                e["note"] = "正常求解"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "E34_TOTAL_VS_ANALYZE_OK_CORRECTED" in _failed(r)


def test_over_band_hidden_returns_stale(tmp_path):
    def mut(d):
        for e in d["entries"]:
            if e["entry_id"].startswith("E49_full_loss_s"):
                e["analyze_ok_s"] = 1500.0
                e["within_17_30_min"] = True
        d["summary"] = icc.e51_recompute_summary(d["entries"])
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "OVER_BAND_NOT_HIDDEN" in _failed(r)


def test_failure_counted_as_measured_returns_stale(tmp_path):
    def mut(d):
        for e in d["entries"]:
            if e["phase"] == "ANALYZE_FAIL":
                e["analyze_ok_s"] = 1000.0
        d["summary"] = icc.e51_recompute_summary(d["entries"])
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_solve_duration_ledger(root)
    assert r["verdict"] == icc.STALE
    assert "FAILURE_EXCLUDED_FROM_MEASURED" in _failed(r)
