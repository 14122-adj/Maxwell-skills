#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E56 护栏：E49 vs E13 效率上界口径对照台账三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / icc.E56_INDEX_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_efficiency_bound(ROOT)


@pytest.fixture(scope="module")
def full() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _failed(report: dict) -> set[str]:
    return {h["id"] for h in report.get("hard_checks", []) if h["verdict"] != icc.PASS}


def _fake_root(tmp_path: Path, index_mutate=None, e49_mutate=None,
               e13_mutate=None, doc_mutate=None) -> Path:
    idx = _read_index()
    paths = [icc.E56_INDEX_JSON, icc.E56_BACKLOG, icc.E56_MULTI_DOC,
             idx["e49"]["path"], idx["e13"]["path"]]
    for rel in sorted(set(paths)):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel == icc.E56_INDEX_JSON:
            if index_mutate:
                index_mutate(idx)
            dst.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                           encoding="utf-8", newline="\n")
            continue
        if rel in (icc.E56_BACKLOG, icc.E56_MULTI_DOC):
            text = src.read_text(encoding="utf-8")
            if doc_mutate:
                text = doc_mutate(rel, text)
            dst.write_text(text, encoding="utf-8", newline="\n")
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        if rel == icc.E56_E49_JSON and e49_mutate:
            e49_mutate(data)
        if rel == icc.E56_E13_JSON and e13_mutate:
            e13_mutate(data)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8", newline="\r\n" if b"\r\n" in src.read_bytes() else "\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_real_repo_e56_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == len(icc.E56_HARD_IDS)
    assert not _failed(rep)


def test_e36_counts_not_polluted(full):
    assert full["overall"] == icc.PASS
    assert full["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert full["efficiency_bound"]["verdict"] == icc.PASS


def test_eta_formula_independently_recomputed(rep):
    er = rep["eta_recomputed"]
    assert er["e49_pct"] == 95.91518
    assert er["e13_pct"] == 94.92653


def test_delta_independently_recomputed(rep):
    d = rep["delta_recomputed"]
    assert d["eta_percentage_points"] == 0.9887
    assert d["P_cu_w"] == -43.2144
    assert d["P_fe_w"] == 2.54977
    assert d["t_avg_nm"] == 0.23335


def test_two_sha_verbatim(rep):
    idx = _read_index()
    import hashlib
    for k in ("e49", "e13"):
        b = (ROOT / idx[k]["path"]).read_bytes()
        # EOL 变体：CI 为 LF、Windows 工作树可为 CRLF；内容篡改会同时破坏两者
        assert idx[k]["sha256_raw"] in icc._sha256_eol_variants(b)
        assert hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest() == idx[k]["sha256_lf"]


def test_unmodelled_and_material_boundaries(rep):
    idx = _read_index()
    assert idx["eta_upper_bound_caliber"]["p_stray_status"] == "NOT_MODELLED"
    assert "NOT_MEASURED" in idx["eta_upper_bound_caliber"]["p_pm_status_e13"]
    assert idx["material_substitution"]["library_curve_used"] == "JFE 35JN270 (JFE_Steel.amat)"
    assert "待验证" in idx["material_substitution"]["status"]


# ── 三态护栏：MISSING / STALE ─────────────────────────────────────────────────

def test_missing_index_returns_missing(tmp_path):
    assert icc.check_efficiency_bound(tmp_path)["verdict"] == icc.MISSING


def test_missing_evidence_returns_missing(tmp_path):
    def mut(d):
        d["e13"]["path"] = "projects/results/e8e6/NOT_EXIST.json"
    root = _fake_root(tmp_path, index_mutate=mut)
    assert icc.check_efficiency_bound(root)["verdict"] == icc.MISSING


def test_e49_eta_tamper_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["efficiency"].update(eta_pct=94.9265))
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert {"ETA_UPPER_BOUND_FORMULA_RECOMPUTED", "NO_OLD_NUMBER_AS_NEW_PERFORMANCE"} <= _failed(r)


def test_e13_pcu_tamper_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e13_mutate=lambda d: d["losses_w"].update(P_cu=113.786))
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "NO_OLD_NUMBER_AS_NEW_PERFORMANCE" in _failed(r)


def test_design_point_tamper_returns_stale(tmp_path):
    def mut(d):
        d["e13"]["design"]["cps"] = 7
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "TWO_DIFFERENT_DESIGN_POINTS" in _failed(r)


def test_pstray_boundary_erased_returns_stale(tmp_path):
    def mut(d):
        d["eta_upper_bound_caliber"]["p_stray_status"] = "MODELLED_ZERO"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "P_STRAY_NOT_MODELLED_BOUNDARY" in _failed(r)


def test_ppm_boundary_erased_returns_stale(tmp_path):
    def mut(d):
        d["eta_upper_bound_caliber"]["p_pm_status_e13"] = "MEASURED_ZERO"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "P_PM_NOT_MEASURED_BOUNDARY" in _failed(r)


def test_material_substitution_erased_returns_stale(tmp_path):
    def mut(d):
        d["material_substitution"]["library_curve_used"] = "M270-35A"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "MATERIAL_SUBSTITUTION_DECLARED" in _failed(r)


def test_delta_drift_returns_stale(tmp_path):
    def mut(d):
        d["delta_e49_minus_e13"]["eta_percentage_points"] = 5.0
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "DELTA_INDEPENDENTLY_RECOMPUTED" in _failed(r)


def test_thermal_caliber_tamper_returns_stale(tmp_path):
    def mut(d):
        d["thermal_input_boundary"]["lptn_forbidden"] = "256.52 W 可作 FEA 输入"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "THERMAL_INPUT_CALIBER_SEPARATED" in _failed(r)


def test_doc_anchor_drift_returns_stale(tmp_path):
    root = _fake_root(tmp_path, doc_mutate=lambda rel, t: t.replace(
        icc.E56_E13_ANCHOR, "相同设计点") if rel == icc.E56_BACKLOG else t)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "DOC_ANCHORS_VERBATIM" in _failed(r)


def test_absolute_path_in_index_returns_stale(tmp_path):
    def mut(d):
        d["note"] = "D:/桌面/ANSYS MaxWell_skill 禁止绝对路径"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_efficiency_bound(root)
    assert r["verdict"] == icc.STALE
    assert "DOC_ANCHORS_VERBATIM" in _failed(r)
