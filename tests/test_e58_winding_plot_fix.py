# -*- coding: utf-8 -*-
"""E58 Winding Plot 三轴对称修复护栏（纯合成数据，零 AEDT，CI 异路径可跑）。"""
from __future__ import annotations

import json
import os

import numpy as np
import pytest

import e58_winding_plot_fix as e58


def _synth_three_phase(n: int = 401, t_end: float = 0.02) -> dict:
    """合成三相平顶磁链（含 120° 相移），用于纯函数验证。"""
    t = np.linspace(0.0, t_end, n)
    th = 2.0 * np.pi * 50.0 * t
    out = {}
    for name, shift in (("A", 0.0), ("B", 2.0 * np.pi / 3.0), ("C", 4.0 * np.pi / 3.0)):
        lam = 0.318811 * np.tanh(1.7 * np.sin(th + shift)) / np.tanh(1.7)
        out[name] = (t, lam)
    return out


def test_symmetric_axes_are_zero_centered():
    axes = e58.symmetric_axes()
    assert axes["Y1_FluxLinkage_Wb"]["limits"] == [-0.35, 0.35]
    assert axes["Y2_InducedVoltage_V"]["limits"] == [-200.0, 200.0]
    assert axes["Y3_NormalizedFlux_pu"]["limits"] == [-1.00, 1.00]
    for v in axes.values():
        lo, hi = v["limits"]
        assert lo == -hi


def test_clipped_fraction_detects_old_y2_axis():
    e = np.linspace(-200.0, 200.0, 401)
    assert e58.clipped_fraction(e, *e58.Y2_LIM) == 0.0
    assert e58.clipped_fraction(e, *e58.OLD_Y2_LIM) == pytest.approx(0.75, abs=0.01)


def test_induced_voltage_sign_and_scale():
    t = np.linspace(0.0, 0.02, 400, endpoint=False)  # 不含重复端点（E2 教训）
    lam = 0.3 * np.sin(2.0 * np.pi * 50.0 * t)
    e = e58.induced_voltage(t, lam)
    assert float(np.max(np.abs(e))) == pytest.approx(0.3 * 2.0 * np.pi * 50.0, rel=0.005)
    assert abs(float(np.mean(e))) < 1e-3  # 端点线性外推残差 < 1.2e-6 相对峰值


def test_analyze_winding_flat_top_and_verdict():
    m = e58.analyze_winding(_synth_three_phase())
    assert m["verdict"] == "PASS"
    assert m["phases"]["A"]["new_Y2_clipped_fraction"] == 0.0
    assert m["phases"]["A"]["old_Y2_clipped_fraction"] > 0.5
    assert m["phases"]["A"]["flat_top_fraction_gt_0p295_Wb"] > 0.1
    assert m["three_phase_mean_abs_max_Wb"] < 0.01
    assert m["ab_correlation_symmetry"] == pytest.approx(-0.5, abs=0.05)
    assert "非求解削波" in m["physics_note"]


def test_rel_repo_path_rejects_absolute():
    assert e58.rel_repo_path(os.path.join(e58.ROOT, "docs", "x.json")) == "docs/x.json"
    with pytest.raises(ValueError):
        e58.rel_repo_path("D:/ANSYS_Run/docs/x.json")
    with pytest.raises(ValueError):
        e58.rel_repo_path("/tmp/ci_clone/docs/x.json")


def test_committed_evidence_has_only_repo_relative_paths():
    p = os.path.join(e58.ROOT, "projects", "results", "ipm8p48s",
                     "e58_winding_plot_fix_2026-12-25.json")
    if not os.path.isfile(p):
        pytest.skip("当日证据尚未生成")
    with open(p, encoding="utf-8") as fh:
        ev = json.load(fh)
    for key in ("figure", "baseline_evidence"):
        val = ev[key]
        assert not os.path.isabs(val)
        assert not (len(val) >= 2 and val[1] == ":")
        assert os.path.isfile(os.path.join(e58.ROOT, val))
    assert ev["verdict"] == "PASS"
    assert ev["input_current_check"]["CURRENTS"] == '{"A": "0A", "B": "0A", "C": "0A"}'
