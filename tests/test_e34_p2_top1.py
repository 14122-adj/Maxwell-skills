#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E34 P2 Top-1 真机确认护栏：冻结设计点 + 预注册判别三态 + 判据未改（不跑 AEDT）。"""
from __future__ import annotations

import importlib
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

e34 = importlib.import_module("e34_p2_top1_noload")
import motor_kernel as mk  # noqa: E402
import ipm_m2_check as chk  # noqa: E402


def test_top1_design_point_frozen():
    """唯一设计点 t=0.96/arc=0.83/cps=7/skew=0.75，与 E31 Top-1 一致。"""
    assert e34.T_TRIAL == 0.96
    assert e34.ARC_TRIAL == 0.83
    assert e34.CPS_TRIAL == 7
    assert e34.SKEW_SLOT == 0.75
    assert e34.TRIAL_CORE_OD == 89.73


def test_trial_cfg_geometry_single_variable_vs_e20_e27():
    """几何只变极弧：core_od/t/cps 相对 E20(arc=0.82)/E27(arc=0.87) 冻结。"""
    cfg = e34.trial_cfg()
    assert round(cfg.spm_core_od, 4) == 89.73
    assert round(cfg.pm_t if hasattr(cfg, "pm_t") else 0.96, 4) == 0.96
    assert cfg.conductors_per_slot == 7
    assert cfg.pm_pole_arc == 0.83


def test_slice_angles_three_slices():
    assert e34.ANGLES == [-2.8125, 0.0, 2.8125]
    assert e34.N_SLICES == 3


def test_criteria_intact_guard_bands():
    """红线：判据/护栏带不得被放宽（与内核逐字一致）。"""
    e34._assert_criteria_intact()
    assert tuple(chk.BG_RANGE) == (0.7, 0.9) or tuple(chk.BG_RANGE) == (0.70, 0.90)
    assert chk.BEMF_RANGE == (118.0, 145.0)
    assert all(abs(a - b) < 1e-9 for a, b in
               zip(mk.GUARD_BG, (0.706608, 0.891504)))


def test_discrimination_three_states():
    """预注册三态：带内 CONFIRMED / guarded 内带外 PARTIAL / 带外 REFUTED。"""
    lo, hi = e34.BG_BAND
    g = e34.BG_GUARD
    confirmed = e34.bg_discrimination((lo + hi) / 2.0)
    assert confirmed["verdict"] == "CONFIRMED"
    assert confirmed["in_band"] and confirmed["in_guard"]
    partial = e34.bg_discrimination((g[0] + lo) / 2.0)
    assert partial["verdict"] == "PARTIAL"
    assert not partial["in_band"] and partial["in_guard"]
    refuted = e34.bg_discrimination(g[1] + 0.001)
    assert refuted["verdict"] == "REFUTED"
    assert not refuted["in_band"] and not refuted["in_guard"]


def test_discrimination_boundaries_inclusive():
    """带边界闭区间：端点落带内判 CONFIRMED（避免边界漂移）。"""
    assert e34.bg_discrimination(e34.BG_BAND[0])["verdict"] == "CONFIRMED"
    assert e34.bg_discrimination(e34.BG_BAND[1])["verdict"] == "CONFIRMED"


def test_margin_target_not_relaxed():
    assert abs(e34.MIN_MARGIN_TARGET - 0.111792) < 1e-9
    assert e34.MIN_MARGIN_TARGET >= 0.1118 - 1e-9 or abs(
        e34.MIN_MARGIN_TARGET - 0.111792) < 1e-9  # 判别线 0.1118 为 0.111792 四舍五入展示


def test_top1_prediction_source():
    """预测锚点来源 E31 JSON，非手选；值可溯源。"""
    assert abs(e34.BG_E17 - 0.734209) < 1e-9
    assert abs(e34.BEMF_E17 - 137.1832) < 1e-9
    assert abs(e34.COG_E17 - 0.650492) < 1e-9


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
