#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E45 护栏：E34 空载五项 + E38 负载四项合一证据链（纯解析零 AEDT）。"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e45_top1_unified as e45  # noqa: E402


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@pytest.fixture(scope="module")
def out() -> dict:
    return e45.build()


def _docs():
    return e45._read(e45.E34_JSON), e45._read(e45.E38_JSON)


def test_unified_verdict_and_design(out):
    assert out["verdict"] == "PASS"
    assert out["design"] == {"t_pm": 0.96, "pole_arc": 0.83,
                             "cps": 7, "skew_slot": 0.75}


def test_noload_five_verbatim(out):
    assert out["noload"]["checks"] == {
        "Bg ∈ 0.70–0.90 T (未改)": pytest.approx(0.73717077523, abs=1e-11),
        "BEMF RMS ∈ 118–145 V (未改)": pytest.approx(137.61519375449498, abs=1e-9),
        "齿槽峰峰 ≤ 1.25 N·m (5%)": pytest.approx(0.47415645442, abs=1e-11),
        "B_tooth ≤ 1.65 T": pytest.approx(1.150697838, abs=1e-9),
        "B_yoke ≤ 1.50 T": pytest.approx(1.1831531177, abs=1e-9),
    }
    assert out["noload"]["discrimination"]["verdict"] == "CONFIRMED"
    assert out["noload"]["csv_rows"]["tq_noload.csv"] == 401
    assert out["noload"]["csv_rows"]["gap_mag.csv"] == 181


def test_load_four_verbatim(out):
    assert out["load"]["checks"] == {
        "T_avg ∈ 22.5–27.5": pytest.approx(25.214, abs=1e-9),
        "pp ≤ 10% T_avg": pytest.approx(3.3428, abs=1e-9),
        "主谐波 ≤ 5% T_avg": pytest.approx(0.6993, abs=1e-9),
        "跳变 ≤ 15% T_avg": pytest.approx(1.3638, abs=1e-9),
    }
    assert out["load"]["csv_rows"] == [401, 401, 401]
    assert out["load"]["imax_a"] == pytest.approx(13.481053957738446, abs=1e-12)


def test_geometry_alignment_10_of_10(out):
    al = out["geometry_alignment"]
    assert al["aligned"] is True
    assert al["n_checked"] == 10 and al["n_aligned"] == 10
    assert all(r["aligned"] for r in al["rows"])


def test_geometry_alignment_guard_drift():
    e34, e38 = _docs()
    e38_bad = json.loads(json.dumps(e38))
    e38_bad["geometry"]["pole_arc"] = 0.82
    al = e45.e45_geometry_align(e34, e38_bad)
    assert al["aligned"] is False
    assert not all(r["aligned"] for r in al["rows"])


def test_geometry_alignment_guard_skew_drift():
    e34, e38 = _docs()
    e38_bad = json.loads(json.dumps(e38))
    e38_bad["skew"]["gamma_elec_deg"] = 20.0
    assert e45.e45_geometry_align(e34, e38_bad)["aligned"] is False


def test_checks_extractor_missing_and_fail_state():
    e34, e38 = _docs()
    assert e45.e45_checks_from(e34, ("不存在的判据",)) is None
    bad = json.loads(json.dumps(e38))
    bad["checks"][0]["status"] = "FAIL"
    assert e45.e45_checks_from(bad, tuple(e45.e45_orthogonal(e34, e38)["load_checks"])) is None


def test_orthogonality_guard(out):
    assert out["orthogonality"]["ok"] is True
    e34, e38 = _docs()
    # E34 混入负载转矩字段 -> 口径污染
    e34_bad = json.loads(json.dumps(e34))
    e34_bad["t_avg_nm"] = 25.214
    assert e45.e45_orthogonal(e34_bad, e38)["ok"] is False
    # E38 checks 混入空载判据 -> 口径污染
    e38_bad = json.loads(json.dumps(e38))
    e38_bad["checks"].append({"name": "Bg ∈ 0.70–0.90 T", "value": 0.737, "status": "PASS"})
    assert e45.e45_orthogonal(e34, e38_bad)["ok"] is False


def test_readonly_sha(out):
    assert out["noload"]["sha256"] == _sha(e45.E34_JSON)
    assert out["load"]["sha256"] == _sha(e45.E38_JSON)
    e45.build()
    assert _sha(e45.E34_JSON) == out["noload"]["sha256"]
    assert _sha(e45.E38_JSON) == out["load"]["sha256"]


def test_boundaries_and_no_fake_eta(out):
    assert len(out["boundaries"]) == 5
    assert any("口径正交" in b for b in out["boundaries"])
    assert any("上界" in b for b in out["boundaries"])
    assert "eta" not in out["load"] and "eta_pct" not in out["load"]
