# -*- coding: utf-8 -*-
"""E27 Top-1 验证脚本护栏：几何切换必须单变量、路径必须指向 E27 证据。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import e20_cogging_skew_diagnose as e20  # noqa: E402
import e27_validate_top1 as e27  # noqa: E402
import motor_kernel as mk  # noqa: E402


def test_core_od_derived_from_geometry():
    assert e27.CORE_OD == 89.73
    assert e27.T_TRIAL == 0.96
    assert e27.ARC_TRIAL == 0.87
    assert e27.CPS_TRIAL == 7
    assert e27.SKEW_SLOT == 0.75


def test_patch_switches_only_pole_arc():
    e27._patch_e20()
    cfg = e20.trial_cfg()
    assert cfg.pm_pole_arc == 0.87
    assert cfg.conductors_per_slot == 7
    assert round(cfg.spm_pm_t, 6) == 0.96
    assert e20.CASE == e27.CASE
    assert e20.AVG_DIR.endswith("e26_t096a087c07_skew075_avg")
    assert e20.CHECK_JSON.endswith("e27_top1_noload_2026-12-14.json")
    assert e20.COG_E17 == e27.E20_REF["cogging_nm"]


def test_kernel_top1_prediction_is_in_window():
    p = mk.predict(mk.Design(0.96, 0.87, 7, 0.75))
    assert 0.72 < p.bg_t < 0.74
    assert 136.0 < p.bemf_v < 140.0
    assert p.cogging_bound_nm <= 1.25
    assert p.b_yoke_t <= 1.45
    assert p.verdict == "PASS"
    assert p.validated is True


def test_evidence_paths_are_e27_specific():
    assert e27.PRE_JSON.endswith("e27_top1_prescreen_2026-12-14.json")
    assert e27.CHECK_JSON.endswith("e27_top1_noload_2026-12-14.json")
    assert e27.FIG.endswith("e27_top1_noload_401pt.png")
