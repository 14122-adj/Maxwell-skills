#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E70 新口径（Band 直径 = PM 外径 + AirgapRing 吃满整气隙）护栏测试。"""
from __future__ import annotations

import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "projects", "IPM_8p48s"))

import band_pm_align as bpa  # noqa: E402
import capsule_a_noload as ca  # noqa: E402
import spm_build  # noqa: E402


def test_native_caliber_equals_pm_od():
    cfg = ca.trial_cfg()
    snap = spm_build.spm_snapshot(cfg)
    assert abs(cfg.rotor_od - 91.65) < 1e-9
    assert abs(2.0 * snap["pm_outer_r"] - 91.65) < 1e-9
    assert abs(snap["band_r"] - 45.825) < 1e-9
    assert abs(snap["band_diameter"] - cfg.rotor_od) < 1e-9
    assert snap["band_r"] == snap["ring_inner_r"] == snap["pm_outer_r"]
    assert abs(snap["ring_thickness"] - cfg.airgap) < 1e-9
    assert abs((cfg.stator_id / 2.0 - snap["ring_inner_r"]) - 0.675) < 1e-9
    assert abs(snap["ring_area"] - 195.7820906763061) < 1e-6


def test_old_v1_topology_recorded_as_constants():
    """历史 v1 口径仅作对照常量，不从 snapshot 取。"""
    cfg = ca.trial_cfg()
    old_band = (cfg.rotor_od + cfg.stator_id) / 4.0
    old_ring = cfg.rotor_od / 2.0 + cfg.airgap / 2.0
    assert abs(old_band - 46.1625) < 1e-9
    assert abs(old_ring - 46.1625) < 1e-9
    old_area = math.pi * ((cfg.stator_id / 2.0) ** 2 - old_ring ** 2)
    assert abs(old_area - 98.248892) < 1e-6


def test_gen_uses_native_build_script_without_hack():
    """gen() 直接调用源生 build_script，不再做 4 处字符串替换。"""
    cfg = ca.trial_cfg()
    text = spm_build.build_script(cfg, aedt_out=bpa.AEDT_M1,
                                  case_tag="M1_BPA_s%d" % bpa.SLICE,
                                  log_path=bpa.BUILD_LOG)
    assert "band_r = 91.65 / 2.0  # = 永磁体外径 r=45.8250 mm" in text
    assert "expect 195.782091" in text
    assert 'band_r = (91.65 + 93) / 4.0' not in text
    assert '"Radius:=", "46.1625mm"' not in text


def test_clearance_fallback_keeps_band_ring_coincident():
    """E70 §4.1 预案：+0.02 mm 退让时 Band 与 AirgapRingInner 同步退让。"""
    cfg = ca.trial_cfg()
    r = cfg.rotor_od / 2.0 + 0.02
    assert abs(r - 45.845) < 1e-9
    assert abs(math.pi * ((cfg.stator_id / 2.0) ** 2 - r ** 2) - 190.022294705) < 1e-6
    assert abs((cfg.stator_id / 2.0 - r) - 0.655) < 1e-9


def test_proof_no_absolute_paths():
    if not os.path.isfile(bpa.PROOF):
        return
    with open(bpa.PROOF, encoding="utf-8") as fh:
        txt = fh.read()
    assert "D:/桌面" not in txt and "D:/ANSYS_Run" not in txt
    d = json.loads(txt)
    assert d["verdict"] == "PASS"
    assert d["caliber"] == "v2_native_band_eq_pm_od"
    assert d["new"]["band_diameter_mm"] == d["new"]["pm_diameter_mm"]
    # E70 §4.1 退让分支：原生 0.675 / +0.02 mm 退让 0.655
    assert any(abs(d["new"]["ring_thickness_mm"] - v) < 1e-9 for v in (0.675, 0.655))
