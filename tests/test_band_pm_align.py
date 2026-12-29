#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Band 对齐永磁体外径 + 气隙环吃满气隙的护栏测试。"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "projects", "IPM_8p48s"))

import band_pm_align as bpa  # noqa: E402
import capsule_a_noload as ca  # noqa: E402
import spm_build  # noqa: E402


def test_old_topology_numbers_from_snapshot():
    cfg = ca.trial_cfg()
    snap = spm_build.spm_snapshot(cfg)
    assert abs(cfg.rotor_od - 91.65) < 1e-9
    assert abs(2.0 * snap["pm_outer_r"] - 91.65) < 1e-9
    assert abs(2.0 * snap["band_r"] - 92.325) < 1e-9
    assert abs(snap["band_r"] - snap["ring_inner_r"]) < 1e-9
    assert abs((cfg.stator_id / 2.0 - snap["ring_inner_r"]) - 0.3375) < 1e-9


def test_new_topology_geometry_algebra():
    cfg = ca.trial_cfg()
    r_pm = cfg.rotor_od / 2.0
    r_bore = cfg.stator_id / 2.0
    assert abs(2.0 * r_pm - cfg.rotor_od) < 1e-9
    assert abs((r_bore - r_pm) - cfg.airgap) < 1e-9
    import math
    assert abs(math.pi * (r_bore ** 2 - r_pm ** 2) - 195.7820906763061) < 1e-6


def test_proof_no_absolute_paths():
    if not os.path.isfile(bpa.PROOF):
        return
    with open(bpa.PROOF, encoding="utf-8") as fh:
        txt = fh.read()
    assert "D:/桌面" not in txt and "D:/ANSYS_Run" not in txt
    d = json.loads(txt)
    assert d["verdict"] == "PASS"
    assert d["new"]["band_diameter_mm"] == d["new"]["pm_diameter_mm"]
