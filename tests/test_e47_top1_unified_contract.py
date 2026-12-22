#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E47 护栏：Top-1 合一证据链契约维度（纯解析零 AEDT，三态判定 + 不污染）。"""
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

E45 = ROOT / icc.E47_E45_JSON
E34 = ROOT / icc.E47_E34_JSON
E38 = ROOT / icc.E47_E38_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_top1_unified(ROOT)


def _fake_root(tmp_path: Path, mutate=None, e45_mutate=None, e38_mutate=None) -> Path:
    e34 = json.loads(E34.read_text(encoding="utf-8"))
    e38 = json.loads(E38.read_text(encoding="utf-8"))
    e45 = json.loads(E45.read_text(encoding="utf-8"))
    if mutate:
        mutate(e34)
    if e38_mutate:
        e38_mutate(e38)
    if e45_mutate:
        e45_mutate(e45)
    for rel, doc in ((icc.E47_E34_JSON, e34), (icc.E47_E38_JSON, e38),
                     (icc.E47_E45_JSON, e45)):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8", newline="\n")
    return tmp_path


def test_real_pass_and_hard_checks(rep):
    assert rep["verdict"] == icc.PASS and not rep["issues"]
    assert len(rep["hard_checks"]) == 8
    assert all(h["verdict"] == icc.PASS for h in rep["hard_checks"])
    assert rep["design"] == [0.96, 0.83, 7, 0.75]
    assert rep["bg_discrimination"] == "CONFIRMED"


def test_noload_five_and_load_four_verbatim(rep):
    assert rep["noload_five"] == {
        "Bg ∈ 0.70–0.90 T (未改)": pytest.approx(0.73717077523, abs=1e-9),
        "BEMF RMS ∈ 118–145 V (未改)": pytest.approx(137.61519375449498, abs=1e-6),
        "齿槽峰峰 ≤ 1.25 N·m (5%)": pytest.approx(0.47415645442, abs=1e-9),
        "B_tooth ≤ 1.65 T": pytest.approx(1.150697838, abs=1e-6),
        "B_yoke ≤ 1.50 T": pytest.approx(1.1831531177, abs=1e-6),
    }
    assert rep["load_four"] == {
        "T_avg ∈ 22.5–27.5": pytest.approx(25.214, abs=1e-6),
        "pp ≤ 10% T_avg": pytest.approx(3.3428, abs=1e-6),
        "主谐波 ≤ 5% T_avg": pytest.approx(0.6993, abs=1e-6),
        "跳变 ≤ 15% T_avg": pytest.approx(1.3638, abs=1e-6),
    }


def test_geom_align_pure_function():
    e34, e38 = json.loads(E34.read_text(encoding="utf-8")), \
        json.loads(E38.read_text(encoding="utf-8"))
    assert icc.e47_geom_align_ok(e34, e38) is True
    assert icc.e47_geom_align_ok(None, e38) is False
    bad = json.loads(json.dumps(e38))
    bad["geometry"]["t_pm"] = 0.95
    assert icc.e47_geom_align_ok(e34, bad) is False
    bad2 = json.loads(json.dumps(e38))
    bad2["skew"]["angles_mech_deg"] = [-3.0, 0.0, 3.0]
    assert icc.e47_geom_align_ok(e34, bad2) is False


def test_checks_extractor_rejects_fail_and_missing():
    e38 = json.loads(E38.read_text(encoding="utf-8"))
    assert icc.e47_checks_from(e38, icc.E47_LOAD_FOUR) is not None
    assert icc.e47_checks_from(e38, ("不存在的判据",)) is None
    bad = json.loads(json.dumps(e38))
    bad["checks"][0]["status"] = icc.STALE
    assert icc.e47_checks_from(bad, icc.E47_LOAD_FOUR) is None


def test_geometry_drift_stale(tmp_path):
    r = _fake_root(tmp_path, e38_mutate=lambda d: d["geometry"].__setitem__("pole_arc", 0.82))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_checks_status_drift_stale(tmp_path):
    r = _fake_root(tmp_path, mutate=lambda d: d["checks"][0].__setitem__("status", icc.STALE))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_discrimination_rejudged_stale(tmp_path):
    r = _fake_root(tmp_path,
                   mutate=lambda d: d["e34_discrimination"].__setitem__("verdict", "PARTIAL"))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_orthogonality_pollution_stale(tmp_path):
    r = _fake_root(tmp_path, mutate=lambda d: d.__setitem__("t_avg_nm", 25.214))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE
    r2 = _fake_root(tmp_path, e38_mutate=lambda d: d["checks"].append(
        {"name": "Bg ∈ 0.70–0.90 T", "value": 0.737, "status": icc.PASS}))
    assert icc.check_top1_unified(r2)["verdict"] == icc.STALE


def test_5pt_padding_stale(tmp_path):
    r = _fake_root(tmp_path, e38_mutate=lambda d: d.__setitem__("csv_rows", [5, 5, 5]))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_e45_claim_drift_stale(tmp_path):
    r = _fake_root(tmp_path, e45_mutate=lambda d: d["load"]["checks"].__setitem__(
        "T_avg ∈ 22.5–27.5", 99.0))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_e45_design_drift_stale(tmp_path):
    r = _fake_root(tmp_path, e45_mutate=lambda d: d["design"].__setitem__("pole_arc", 0.82))
    assert icc.check_top1_unified(r)["verdict"] == icc.STALE


def test_missing_evidence(tmp_path):
    assert icc.check_top1_unified(tmp_path)["verdict"] == icc.MISSING


def test_other_dims_not_polluted():
    rep = icc.check_contracts()
    assert rep["counts"] == {icc.PASS: 16, icc.MISSING: 0, icc.STALE: 0}
    assert rep["overall"] == icc.PASS
    assert rep["geometry_linkage"]["verdict"] == icc.PASS
    assert rep["bg_discrimination"]["verdict"] == icc.PASS
    assert rep["pareto_linkage"]["verdict"] == icc.PASS
    assert rep["ingest_migration"]["verdict"] == icc.PASS
    assert rep["load_four"]["verdict"] == icc.PASS
    assert rep["top1_unified"]["verdict"] == icc.PASS


def test_readonly_sha():
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (E45, E34, E38)}
    icc.check_top1_unified(ROOT)
    icc.check_contracts()
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (E45, E34, E38)} == before
