# -*- coding: utf-8 -*-
"""E26 电机解析设计内核 —— 护栏测试。

验收口径：内核必须用仓库既有 401 点证据回测通过，才允许给 design_spec 用；
任何"解析值当 FEA 结论"的路径都必须被测试挡住。
"""
from __future__ import annotations

import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import e19_bg_model_recalib as e19  # noqa: E402
import motor_kernel as mk  # noqa: E402

# 真机锚点（全部来自既有 401 点证据 JSON，测试不重跑 AEDT）
NO_LOAD = [
    ("baseline", 0.65, 0.90, 8, 0.0, 0.6039674101973321, 135.02278196738624, 1.610940575360368),
    ("E15", 0.81, 0.90, 8, 0.0, 0.6785243132393357, 151.41484128763523, 1.8963250215120881),
    ("E16", 0.96, 0.74, 8, 0.0, 0.7313299075336496, 151.13824817839426, 2.0484828876644903),
    ("E17", 0.96, 0.82, 7, 0.0, 0.7369334422353472, 139.5534059809195, 1.6638714905473861),
    ("E18", 0.96, 0.82, 7, 0.0, 0.7371165868290945, 139.6039339431339, 1.6678361253548681),
    ("E20", 0.96, 0.82, 7, 0.75, 0.73552285256, 136.9481897542156, 0.5283595635),
]
LOAD = [
    ("t045", 0.45, 0.90, 10, 0.75, 13.856, 25.0004),
    ("t065c8", 0.65, 0.90, 8, 0.75, 13.978, 25.1466),
    ("E21", 0.96, 0.82, 7, 0.75, 13.54554811376546, 25.2261),
]


def test_bg_backtest_within_1pct():
    for name, t, arc, cps, skew, bg_real, _, _ in NO_LOAD:
        pred = mk.bg_model(t, skew)
        assert abs(pred / bg_real - 1) < 0.01, name


def test_bemf_backtest_within_2pct():
    for name, t, arc, cps, skew, _, bemf_real, _ in NO_LOAD:
        pred = mk.bemf_model(t, arc, cps, skew)
        assert abs(pred / bemf_real - 1) < 0.02, name


def test_torque_backtest_within_3pct():
    for name, t, arc, cps, skew, imax, t_real in LOAD:
        pred = mk.predict(mk.Design(t, arc, cps, skew), imax=imax)
        assert abs(pred.torque_nm / t_real - 1) < 0.03, name


def test_cogging_bound_holds_for_all_evidence():
    for name, t, arc, cps, skew, _, _, cog_real in NO_LOAD:
        bound = mk.cogging_bound(skew)
        assert bound >= cog_real - 1e-9, name


def test_e21_imax_recovery_within_2p5pct():
    imax = mk.imax_for_torque(25.0, 0.96, 0.82, 7, 0.75)
    assert abs(imax / 13.54554811376546 - 1) < 0.025


def test_e21_prediction_matches_measured_bands():
    p = mk.predict(mk.Design(0.96, 0.82, 7, 0.75), imax=13.54554811376546)
    assert p.bg_band[0] <= 0.73552285256 <= p.bg_band[1]
    assert p.bemf_band[0] <= 136.9481897542156 <= p.bemf_band[1]
    assert p.verdict == "PASS"
    assert p.validated is True
    assert p.min_margin > 0


def test_skew_zero_is_identity():
    c = mk.coefficients()
    assert math.isclose(mk.bg_model(0.96, 0.0),
                        e19.bg_model(0.96, c["K"]), rel_tol=0, abs_tol=1e-12)
    assert math.isclose(mk.bemf_model(0.96, 0.82, 7, 0.0),
                        e19.bemf_model(0.96, 0.82, 7, c["K"], c["R90"], c["R74"]),
                        rel_tol=0, abs_tol=1e-12)
    assert mk.cogging_bound(0.0) == c["cogging_noskew"]


def test_validated_envelope_flags():
    ok, flags = mk.validated_envelope(mk.Design(0.96, 0.82, 7, 0.75))
    assert ok and flags == []
    ok, flags = mk.validated_envelope(mk.Design(1.02, 0.82, 7, 0.75))
    assert not ok and "t_above_validated" in flags
    ok, flags = mk.validated_envelope(mk.Design(0.96, 0.82, 9, 0.75))
    assert not ok and "cps_outside_validated" in flags
    ok, flags = mk.validated_envelope(mk.Design(0.96, 0.82, 7, 0.50))
    assert not ok and "skew_unvalidated" in flags


def test_guard_band_can_reject_point_inside_raw_window():
    """t=0.90 的 Bg 点估计在 0.70–0.90 内，但不确定度带下沿跌破护栏 → FAIL。"""
    p = mk.predict(mk.Design(0.90, 0.82, 7, 0.75))
    assert 0.70 <= p.bg_t <= 0.90
    bg_check = [c for c in p.checks if c["name"].startswith("Bg")][0]
    assert bg_check["status"] == "FAIL"
    assert p.verdict == "FAIL"


def test_checks_are_self_consistent():
    p = mk.predict(mk.Design(0.96, 0.82, 7, 0.75))
    for c in p.checks:
        assert c["status"] in ("PASS", "FAIL")
        assert c["band"][0] <= c["band"][1]
        if c["status"] == "PASS":
            assert c["margin"] >= -1e-9
    assert p.min_margin == min(c["margin"] for c in p.checks)


def test_provenance_is_traceable():
    p = mk.provenance()
    assert p["no_fea"] is True
    assert p["model"]["K"] == pytest.approx(1.0318851127244033, rel=1e-12)
    assert p["model_error"]["bg_pct"] == pytest.approx(0.944, abs=1e-6)
    assert any("e17_t096a082c7_check" in s and "source=json" in s
               for s in p["sources"])
    assert any("e20_cogging_skew" in s and "source=json" in s
               for s in p["sources"])


def test_prediction_json_serializable():
    p = mk.predict(mk.Design(0.96, 0.82, 7, 0.75))
    text = json.dumps(p.to_dict(), ensure_ascii=False)
    assert "min_margin" in text and "checks" in text


def test_invalid_design_rejected():
    with pytest.raises(ValueError):
        mk.Design(0.1, 0.82, 7)
    with pytest.raises(ValueError):
        mk.Design(0.96, 1.2, 7)
    with pytest.raises(ValueError):
        mk.Design(0.96, 0.82, 0)
    with pytest.raises(ValueError):
        mk.Design(0.96, 0.82, 7, 2.0)


def test_p_cu_is_cps_invariant_at_same_torque():
    """同一 BEMF 下 I∝1/cps、R∝cps² ⇒ P_cu 近似不随 cps 变（±5%）。"""
    p7 = mk.predict(mk.Design(0.96, 0.82, 7, 0.75))
    p8 = mk.predict(mk.Design(0.96, 0.82, 8, 0.75))
    assert abs(p8.p_cu_w / p7.p_cu_w - 1) < 0.05
