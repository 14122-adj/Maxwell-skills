#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E65 护栏：E57 负载四项 + 全损耗 P_cu 接入契约校验器三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / icc.E65_INDEX_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_e57_capsule_a_full_loss(ROOT)


@pytest.fixture(scope="module")
def full() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _failed(report: dict) -> set[str]:
    return {h["id"] for h in report.get("hard_checks", []) if h["verdict"] != icc.PASS}


def _fake_root(tmp_path: Path, index_mutate=None, e57_mutate=None,
               e49_mutate=None, noload_mutate=None, doc_mutate=None) -> Path:
    idx = _read_index()
    paths = [icc.E65_INDEX_JSON]
    paths += [a["path"] for a in idx.get("doc_anchors", [])]
    paths += [v["path"] for v in idx["source_evidence"].values()]
    for rel in sorted(set(paths)):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not src.is_file():
            continue
        if rel == icc.E65_INDEX_JSON:
            if index_mutate:
                index_mutate(idx)
            dst.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                           encoding="utf-8", newline="\n")
            continue
        if rel in (icc.E65_BACKLOG, icc.E65_DAILY):
            text = src.read_text(encoding="utf-8")
            if doc_mutate:
                text = doc_mutate(text)
            dst.write_text(text, encoding="utf-8", newline="\n")
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        if rel == icc.E65_E57_JSON and e57_mutate:
            e57_mutate(data)
        if rel == icc.E65_E49_JSON and e49_mutate:
            e49_mutate(data)
        if rel == icc.E65_NOLOAD_JSON and noload_mutate:
            noload_mutate(data)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8", newline="\r\n" if b"\r\n" in src.read_bytes() else "\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_real_repo_e65_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == len(icc.E65_HARD_IDS) == 11
    assert not _failed(rep)


def test_e36_16_level_counts_not_polluted(full):
    assert full["overall"] == icc.PASS
    assert full["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert full["e57_full_loss"]["verdict"] == icc.PASS


def test_four_values_and_delta_recomputed(rep):
    v = rep["values_recomputed"]
    assert v["t_avg_nm"] == 25.0029
    assert v["pp_pct"] == 3.4193
    assert v["main_harmonic_pct"] == 0.6884
    assert v["jump_max_pct"] == 1.3598
    assert v["P_cu"] == 88.97307
    assert v["P_fe"] == 52.93733
    assert v["eta_pct"] == 96.5127
    assert v["delta_p_cu_vs_e49_w"] == -24.81293
    assert v["delta_p_cu_vs_e49_pct"] == -21.8067
    assert abs(v["delta_eta_vs_e49_pt"] - 0.5975) <= 1e-9


def test_eta_formula_independently_recomputed(rep):
    e57 = json.loads((ROOT / icc.E65_E57_JSON).read_text(encoding="utf-8"))
    eta = icc.e65_eta_recompute(e57["torque_four"]["t_avg_nm"], e57["losses_w"])
    assert abs(eta - 96.51271) <= 1e-5
    assert abs(rep["values_recomputed"]["eta_recomputed_pct"] - eta) <= 1e-9


def test_imax_recomputed_from_frozen_table(rep):
    assert abs(icc.e65_imax_from_bemf(137.65490044384856) - 13.477214626314026) <= 1e-12
    assert abs(rep["values_recomputed"]["imax_a"] - 13.477214626314026) <= 1e-12


def test_sha_verbatim_eol_variants(rep):
    src = _read_index()["source_evidence"]
    for k, rec in src.items():
        raw = (ROOT / rec["path"]).read_bytes()
        assert rep["sha256_disk"][k] in icc._sha256_eol_variants(raw)
        assert rec["sha256_raw"] in icc._sha256_eol_variants(raw)
        assert rec["sha256_lf"] == __import__("hashlib").sha256(
            raw.replace(b"\r\n", b"\n")).hexdigest()


def test_rows_3x6_401_transient(rep):
    e57 = json.loads((ROOT / icc.E65_E57_JSON).read_text(encoding="utf-8"))
    assert icc.e65_rows_ok(e57)
    assert "EXPORTS_3X6_401_TRANSIENT" not in _failed(rep)
    assert "NO_5PT_PADDING" not in _failed(rep)


def test_index_has_no_machine_absolute_paths():
    text = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in text and "D:\\" not in text
    assert "ANSYS_Run" not in text


# ── 三态护栏：MISSING ─────────────────────────────────────────────────────────

def test_missing_index_returns_missing(tmp_path):
    r = icc.check_e57_capsule_a_full_loss(tmp_path)
    assert r["verdict"] == icc.MISSING
    assert r["hard_checks"] == []


def test_missing_source_evidence_returns_missing(tmp_path):
    root = _fake_root(tmp_path)
    (root / icc.E65_E57_JSON).unlink()
    r = icc.check_e57_capsule_a_full_loss(root)
    assert r["verdict"] == icc.MISSING


def test_missing_required_index_block_returns_missing(tmp_path):
    root = _fake_root(tmp_path, index_mutate=lambda d: d.pop("torque_four"))
    assert icc.check_e57_capsule_a_full_loss(root)["verdict"] == icc.MISSING


# ── 三态护栏：STALE ───────────────────────────────────────────────────────────

def test_torque_number_drift_is_stale(tmp_path):
    def mut(d):
        d["torque_four"]["t_avg_nm"] = 26.5
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "TORQUE_FOUR_VERBATIM_AND_CRITERIA" in _failed(r)


def test_p_cu_over_e49_limit_is_stale(tmp_path):
    def mut(d):
        d["losses_w"]["P_cu"] = 115.0
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "LOSSES_VERBATIM_AND_PCU_LIMIT" in _failed(r)


def test_eta_upper_bound_removed_is_stale(tmp_path):
    def mut(d):
        d["efficiency"]["upper_bound"] = False
        d["efficiency"]["reason"] = "实测总效率"
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "ETA_UPPER_BOUND_FORMULA_RECOMPUTED" in _failed(r)
    assert "NO_ANALYTIC_PRESCREEN_AS_FEA" in _failed(r)


def test_hand_picked_imax_is_stale(tmp_path):
    def mut(d):
        d["design"]["imax_a"] = 14.0
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "IMAX_FROM_NOLOAD_BEMF" in _failed(r)


def test_frozen_table_drift_is_stale(tmp_path):
    def mut(d):
        d["frozen_imax_source"]["table"][0][1] = 99.0
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, index_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "IMAX_FROM_NOLOAD_BEMF" in _failed(r)


def test_e49_number_masquerade_is_stale(tmp_path):
    def mut(d):
        d["losses_w"]["P_cu"] = 113.786
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "LOSSES_VERBATIM_AND_PCU_LIMIT" in _failed(r)
    assert "E49_DESIGN_POINT_NOT_MIXED" in _failed(r)


def test_analytic_estimate_masquerade_is_stale(tmp_path):
    def mut(d):
        d["copper_estimate_crosscheck"]["boundary"] = "可直接作为真机结果"
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, index_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "COPPER_ESTIMATE_CROSSCHECK_BOUNDARY" in _failed(r)


def test_5pt_padding_is_stale(tmp_path):
    def mut(d):
        for e in d["exports"]:
            e["rows"] = [5] * 6
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, e57_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "NO_5PT_PADDING" in _failed(r)
    assert "EXPORTS_3X6_401_TRANSIENT" in _failed(r)


def test_absolute_path_injection_is_stale(tmp_path):
    def mut(d):
        d["note"] = "D:/ANSYS_Run/csv_e57ca_avg"
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, index_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "E36_16_LEVEL_COUNTS_UNPOLLUTED" in _failed(r)


def test_hard_checks_expected_drift_is_stale(tmp_path):
    def mut(d):
        d["hard_checks_expected"] = d["hard_checks_expected"][:-1]
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, index_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "E36_16_LEVEL_COUNTS_UNPOLLUTED" in _failed(r)


def test_doc_anchor_drift_is_stale(tmp_path):
    def mut(text):
        return text.replace("P_cu 88.9731 W ≤ E49 113.7860 W", "P_cu 88.9731 W > E49 113.7860 W")
    r = icc.check_e57_capsule_a_full_loss(_fake_root(tmp_path, doc_mutate=mut))
    assert r["verdict"] == icc.STALE
    assert "E36_16_LEVEL_COUNTS_UNPOLLUTED" in _failed(r)


def test_stale_dimension_promotes_overall(tmp_path):
    root = _fake_root(tmp_path, e57_mutate=lambda d: d["losses_w"].update({"P_cu": 115.0}))
    r = icc.check_contracts(contract_path=icc.latest_contract(ROOT / "projects/results/ipm8p48s"),
                            root=root)
    assert r["e57_full_loss"]["verdict"] == icc.STALE
    assert r["overall"] == icc.STALE
