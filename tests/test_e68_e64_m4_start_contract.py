#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E68 护栏：E64 M4 起动四项 + 单片 FAIL 留档/单变量斜槽补救三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / icc.E68_INDEX_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_e64_m4_start_path(ROOT)


@pytest.fixture(scope="module")
def full() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _failed(report: dict) -> set[str]:
    return {h["id"] for h in report.get("hard_checks", []) if h["verdict"] != icc.PASS}


def _fake_root(tmp_path: Path, index_mutate=None, single_mutate=None,
               skew_mutate=None, frozen_mutate=None, doc_mutate=None,
               omit=None) -> Path:
    idx = _read_index()
    omit = set(omit or [])
    rels = {icc.E68_INDEX_JSON, icc.E68_BACKLOG, icc.E68_DAILY}
    rels |= {v["path"] for v in idx["source_evidence"].values()}
    for rel in sorted(rels):
        if rel in omit:
            continue
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not src.is_file():
            continue
        if rel == icc.E68_INDEX_JSON:
            if index_mutate:
                index_mutate(idx)
            dst.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                           encoding="utf-8", newline="\n")
            continue
        if rel in (icc.E68_BACKLOG, icc.E68_DAILY):
            text = src.read_text(encoding="utf-8")
            if doc_mutate:
                text = doc_mutate(text)
            dst.write_text(text, encoding="utf-8", newline="\n")
            continue
        if rel == icc.E68_FROZEN_IMAX_PY and frozen_mutate:
            dst.write_text(frozen_mutate(src.read_text(encoding="utf-8")),
                           encoding="utf-8", newline="\n")
            continue
        if not rel.endswith(".json"):
            dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        if rel == icc.E68_SINGLE_JSON and single_mutate:
            single_mutate(data)
        if rel == icc.E68_SKEW_JSON and skew_mutate:
            skew_mutate(data)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8", newline="\r\n" if b"\r\n" in src.read_bytes() else "\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_real_repo_e68_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == len(icc.E68_HARD_IDS) == 11
    assert not _failed(rep)


def test_e36_16_level_counts_not_polluted(full):
    assert full["overall"] == icc.PASS
    assert full["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert full["e64_m4_start"]["verdict"] == icc.PASS
    assert len(full) == 19


def test_four_criteria_and_remedy_delta_recomputed(rep):
    v = rep["values_recomputed"]
    assert v["single_slice_fail_pp_pct"] == 10.9573
    assert v["skew075_pass_pp_pct"] == 2.6926
    assert v["delta_pp_percentage_points"] == -8.2647
    assert v["delta_pp_relative_pct"] == -75.4264
    assert v["four_criteria_recomputed"] == {
        "start_near_zero": True, "t_avg_in_band_22p5_27p5": True,
        "settle_at_soft_start_15_30ms": True, "plateau_pp_le_10pct": True,
    }


def test_four_criteria_independent_recompute():
    fail = json.loads((ROOT / icc.E68_SINGLE_JSON).read_text(encoding="utf-8"))
    ok = json.loads((ROOT / icc.E68_SKEW_JSON).read_text(encoding="utf-8"))
    assert icc.e68_four_criteria(fail["torque"]) == fail["criteria"]
    assert icc.e68_four_criteria(ok["torque"]) == ok["criteria"]
    assert icc.e68_four_criteria({**ok["torque"], "plateau_pp_pct": 10.5})["plateau_pp_le_10pct"] is False


def test_imax_recomputed_from_frozen_table(rep):
    assert abs(icc.e65_imax_from_bemf(icc.E68_BEMF_V) - icc.E68_IMAX_A) <= 1e-12
    assert abs(rep["values_recomputed"]["imax_a"] - icc.E68_IMAX_A) <= 1e-12


def test_sha_verbatim_eol_variants(rep):
    src = _read_index()["source_evidence"]
    for k, rec in src.items():
        raw = (ROOT / rec["path"]).read_bytes()
        assert rep["sha256_disk"][rec["path"]] in icc._sha256_eol_variants(raw)
        assert rec["sha256_raw"] in icc._sha256_eol_variants(raw)
        assert rec["sha256_lf"] == hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def test_evidence_paths_relative_only():
    raw = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in raw and "D:\\" not in raw
    for rel in (icc.E68_SINGLE_JSON, icc.E68_SKEW_JSON):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "D:/" not in text and "D:\\" not in text


def test_readonly_idempotent(rep):
    assert icc.check_e64_m4_start_path(ROOT) == rep


# ── MISSING 三态 ──────────────────────────────────────────────────────────────

def test_missing_index(tmp_path):
    r = icc.check_e64_m4_start_path(tmp_path)
    assert r["verdict"] == icc.MISSING
    assert r["hard_checks"] == []


def test_missing_single_slice_fail_archive(tmp_path):
    fake = _fake_root(tmp_path, omit={icc.E68_SINGLE_JSON})
    r = icc.check_e64_m4_start_path(fake)
    assert r["verdict"] == icc.MISSING
    assert any(icc.E68_SINGLE_JSON in s for s in r["issues"])


def test_missing_skew075_evidence(tmp_path):
    fake = _fake_root(tmp_path, omit={icc.E68_SKEW_JSON})
    assert icc.check_e64_m4_start_path(fake)["verdict"] == icc.MISSING


def test_missing_required_index_block(tmp_path):
    def mutate(idx):
        del idx["four_criteria_skew075_pass"]
    fake = _fake_root(tmp_path, index_mutate=mutate)
    r = icc.check_e64_m4_start_path(fake)
    assert r["verdict"] == icc.STALE or r["verdict"] == icc.MISSING
    assert "FOUR_CRITERIA_VERBATIM_AND_RECOMPUTED" in _failed(r)


# ── STALE 护栏 ────────────────────────────────────────────────────────────────

def test_stale_sha_tamper(tmp_path):
    def mutate(idx):
        idx["source_evidence"]["skew075_pass"]["sha256_raw"] = "0" * 64
    fake = _fake_root(tmp_path, index_mutate=mutate)
    assert "EVIDENCE_SHA_AND_RELATIVE_PATHS" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_delete_fail_evidence_verdict(tmp_path):
    def mutate(data):
        data["verdict"] = "PASS"
        data["criteria"]["plateau_pp_le_10pct"] = True
        data["torque"]["plateau_pp_pct"] = 2.6926
    fake = _fake_root(tmp_path, single_mutate=mutate)
    assert "SINGLE_SLICE_FAIL_ARCHIVED_UNDELETED" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_single_slice_as_remedy_impersonation(tmp_path):
    def mutate(data):
        data["verdict"] = "PASS"
        data["criteria"]["plateau_pp_le_10pct"] = True
    fake = _fake_root(tmp_path, single_mutate=mutate)
    r = icc.check_e64_m4_start_path(fake)
    assert "SINGLE_SLICE_FAIL_ARCHIVED_UNDELETED" in _failed(r)
    assert "NO_SINGLE_SLICE_REMEDY_IMPERSONATION" in _failed(r)


def test_stale_criteria_drift(tmp_path):
    def mutate(data):
        data["criteria_source"] = "docs/DAILY_LESSONS.md 放宽判据（峰峰 ≤15%）"
    fake = _fake_root(tmp_path, skew_mutate=mutate)
    assert "CRITERIA_SOURCE_2026_12_05_UNCHANGED" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_four_values_drift(tmp_path):
    def mutate(data):
        data["torque"]["plateau_pp_pct"] = 9.9999
    fake = _fake_root(tmp_path, skew_mutate=mutate)
    assert "FOUR_CRITERIA_VERBATIM_AND_RECOMPUTED" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_401_padding(tmp_path):
    def mutate(data):
        data["torque"]["n_points"] = 5
        data["timing"]["n_points"] = 5
    fake = _fake_root(tmp_path, skew_mutate=mutate)
    assert "SKEW_3SLICE_401_SAMPLES_AND_SINGLE_401" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_single_variable_broken(tmp_path):
    def mutate(data):
        data["design_point"]["t_pm"] = 1.05
    fake = _fake_root(tmp_path, skew_mutate=mutate)
    assert "SINGLE_VARIABLE_SKEW_ONLY" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_imax_handpicked(tmp_path):
    def mutate(data):
        data["excitation"]["imax_a"] = 14.0
    fake = _fake_root(tmp_path, skew_mutate=mutate)
    assert "IMAX_FROM_FROZEN_BEMF_TABLE" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_absolute_path_injection(tmp_path):
    def mutate(idx):
        idx["note"] = "外部 RUN_DIR 见 D:/ANSYS_Run/e64"
    fake = _fake_root(tmp_path, index_mutate=mutate)
    assert "EVIDENCE_SHA_AND_RELATIVE_PATHS" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_doc_anchor_drift(tmp_path):
    def mutate(text):
        return text.replace("较单片 −8.2647 pt", "较单片 −9.0000 pt")
    fake = _fake_root(tmp_path, doc_mutate=mutate)
    assert "E36_16_LEVEL_COUNTS_UNPOLLUTED_AND_ANCHORS" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_reference_baseline_misused(tmp_path):
    def mutate(idx):
        idx["baseline_reference_boundary"]["not_a_criterion"] = False
    fake = _fake_root(tmp_path, index_mutate=mutate)
    assert "REFERENCE_BASELINE_NOT_A_CRITERION" in _failed(icc.check_e64_m4_start_path(fake))


def test_stale_dimension_promotes_overall_without_polluting_counts(monkeypatch):
    def stale_dimension(root=ROOT):
        return {"verdict": icc.STALE, "index": icc.E68_INDEX_JSON,
                "issues": ["E68 维度人工注入 STALE"], "hard_checks": []}
    monkeypatch.setattr(icc, "check_e64_m4_start_path", stale_dimension)
    r = icc.check_contracts(root=ROOT)
    assert r["overall"] == icc.STALE
    assert r["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
