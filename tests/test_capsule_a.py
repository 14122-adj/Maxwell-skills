#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""平衡点 A 圆顶直槽 + 扁线护栏（纯解析，零 AEDT）。"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "projects" / "IPM_8p48s", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import capsule_a_noload as ca  # noqa: E402
import ipm_geom  # noqa: E402
import run_motor  # noqa: E402
import slot_profile  # noqa: E402
import spm_build  # noqa: E402
from skills.motorcad_bridge import guard  # noqa: E402


def test_pear_baseline_is_default():
    """opt-in 设计：默认配置必须仍是梨形。"""
    cfg = spm_build.SPMConfig()
    assert cfg.slot_type == "pear"
    assert cfg.slot_r_step is None
    assert cfg.slot_Bs2 == 3.5
    assert cfg.slot_Rs == 1.75
    assert cfg.slot_Hs2 == 16.5


def test_run_motor_specs_still_34():
    """E50 逐参覆盖度索引契约：6 组 34 参数不得被 capsule 扩展破坏。"""
    assert len(run_motor.SPECS) == 34


def test_frozen_guard_pass():
    ok, problems = guard.verify()
    assert ok, problems


def test_capsule_a_cfg():
    cfg = ca.trial_cfg()
    assert cfg.slot_type == "capsule"
    assert cfg.slot_Bs2 == 2.9
    assert cfg.slot_Rs == 1.45
    assert cfg.slot_r_step == 48.17
    assert cfg.conductors_per_slot == 7
    assert cfg.slot_Hs2 == 16.5
    assert cfg.yoke_min == 12.0


def test_capsule_tangency_and_key_points():
    cfg = ca.trial_cfg()
    pts = slot_profile.capsule_key_points(cfg)
    assert len(pts) == 11
    assert slot_profile.capsule_segments() == slot_profile.pear_segments()
    r = slot_profile.capsule_radii(cfg)
    assert abs(r["rs"] - cfg.slot_Bs2 / 2.0) < 1e-12
    assert abs(r["x4"] - (r["x3"] + r["rs"])) < 1e-12
    # 窄颈 1.0 mm → 台阶 2.9 mm
    assert abs(pts[2][1] - (-0.5)) < 1e-12
    assert abs(pts[3][1] - (-1.45)) < 1e-12
    # 2027-01-02 B 方案 45° 斜肩：r_a=47.22（斜肩起点），斜率 45°
    assert abs(r["h_taper"] - 0.95) < 1e-12
    assert abs(r["r_a"] - 47.22) < 1e-9
    assert abs((pts[3][0] - pts[2][0]) - (abs(pts[3][1]) - abs(pts[2][1]))) < 1e-9


def test_capsule_outline_monotone():
    cfg = ca.trial_cfg()
    pts = slot_profile.capsule_outline(cfg)
    assert len(pts) == 4 + (slot_profile.ARC_SEGMENTS + 1) + 4
    ys = [p[1] for p in pts]
    assert abs(max(ys) - 1.45) < 1e-9
    assert abs(min(ys) + 1.45) < 1e-9


def test_capsule_area_and_nine_checks():
    cfg = ca.trial_cfg()
    area = ipm_geom.slot_area_analytic(ipm_geom.slot_only(cfg))
    assert abs(area - 44.87709927708626) < 1e-6
    g = ca.validate_capsule(cfg)
    assert g["status"] == "PASS"
    assert len(g["checks"]) == 9
    assert all(c["status"] == "PASS" for c in g["checks"])
    bt = next(c for c in g["checks"] if "齿部磁密" in c["name"])
    assert bt["value"] <= 1.65
    assert bt["value"] >= 1.59


def test_flat_wire_dims_and_heat():
    cfg = ca.trial_cfg()
    w = ca.wire_summary(cfg)
    assert abs(w["radial_length_mm"] - 12.92) < 1e-6
    assert abs(w["tangential_width_mm"] - 1.0252) < 1e-6
    assert abs(w["area_one_side_mm2"] - 13.246) < 1e-3
    assert abs(w["copper_window_two_sides_mm2"] - 26.492) < 1e-3
    assert w["wall_mm"] >= 0.20
    assert w["J_peak_A_per_mm2"] < w["J_peak_baseline"]
    assert w["P_cu_est_W"] < w["P_cu_baseline_W"]


def test_build_script_emits_capsule_arc():
    cfg = ca.trial_cfg()
    text = spm_build.build_script(cfg, aedt_out="D:/ANSYS_Run/test_capsule.aedt",
                                  case_tag="TEST_CAPSULE")
    compile(text, "test_capsule.py", "exec")
    assert '"SegmentType:=", "Arc"' in text
    assert "expect 8734.053961" in text


def test_illegal_capsule_step_rejected():
    """台阶过靠内（B_tooth > 1.65）必须被 9 项校验拒绝。"""
    cfg = ca.trial_cfg()
    import dataclasses
    bad = dataclasses.replace(cfg, slot_r_step=47.2)
    g = ca.validate_capsule(bad)
    assert g["status"] == "FAIL"
    assert any(c["status"] == "FAIL" and "齿" in c["name"] for c in g["checks"])
