#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E59 I2 全整直径 + Hs1=1 mm 定源与扁线对账护栏（纯解析，零 AEDT）。"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import i2_integer_noload as i2  # noqa: E402
import ipm_geom  # noqa: E402
import spm_build  # noqa: E402


def test_i2_config_exact_integer_dimensions():
    cfg = i2.trial_cfg()
    assert cfg.stator_od == 150.0
    assert cfg.stator_id == 94.0
    assert cfg.airgap == 1.0
    assert cfg.rotor_od == 92.0
    assert cfg.spm_core_od == 89.0
    assert cfg.spm_pm_t == 1.5
    assert cfg.pm_pole_arc == 0.83
    assert cfg.conductors_per_slot == 7
    assert cfg.slot_type == "capsule"
    assert (cfg.slot_Bs0, cfg.slot_Hs0, cfg.slot_Bs1, cfg.slot_Hs1) == (1.0, 0.5, 1.0, 1.0)
    assert (cfg.slot_Bs2, cfg.slot_Rs, cfg.slot_Hs2, cfg.slot_r_step) == (3.0, 1.5, 16.0, 48.5)
    assert cfg.yoke_min == 12.0


def test_i2_nine_geometry_checks_pass():
    g = i2.validate_capsule(i2.trial_cfg())
    assert g["status"] == "PASS"
    assert len(g["checks"]) == 9
    assert all(c["status"] == "PASS" for c in g["checks"])
    by_name = {c["name"]: c for c in g["checks"]}
    assert by_name["槽面积 ≥ 铜耗所需"]["value"] == 44.234
    assert by_name["齿部磁密 B_t ≤ 1.65"]["value"] <= 1.65
    assert by_name["相邻槽底净距 ≥ 1.0 mm"]["value"] == 5.05


def test_i2_flat_wire_exact_window():
    w = i2.wire_summary(i2.trial_cfg())
    assert (w["radial_length_mm"], w["tangential_width_mm"]) == (12.52, 1.0752)
    assert w["x_range"] == [48.75, 61.27]
    assert w["y_outer"] == 1.2752
    assert w["wall_mm"] == 0.2248
    assert w["area_one_side_mm2"] == 13.4615
    assert w["copper_window_two_sides_mm2"] == 26.923
    assert w["window_ratio_pct"] == 60.86
    assert "assumption=待验证" in w["assumption"]


def test_i2_probe_matches_brief():
    p = i2.probe_audit(i2.trial_cfg())
    assert p["matches_brief"] is True
    assert p["gap_r_mm"] == 46.64
    assert p["yoke_r_mm"] == 64.0
    assert p["band_r_mm"] == 46.5
    assert p["n_sheets_expect"] == 109


def test_i2_coil_patch_and_build_script_audit():
    orig = ipm_geom.coil_layers
    ipm_geom.coil_layers = i2._i2_coil_layers
    try:
        text = spm_build.build_script(i2.trial_cfg(), aedt_out="D:/ANSYS_Run/test_i2.aedt")
    finally:
        ipm_geom.coil_layers = orig
    audit = i2._audit_generated_coils(text)
    assert audit["n_coils"] == 96
    assert audit["max_err_mm"] <= 2e-5
    assert audit["x_range"] == [48.75, 61.27]
    assert ipm_geom.coil_layers is orig


def test_i2_audit_rejects_unpatched_coils():
    orig = ipm_geom.coil_layers
    text = spm_build.build_script(i2.trial_cfg(), aedt_out="D:/ANSYS_Run/test_i2.aedt")
    assert ipm_geom.coil_layers is orig
    with pytest.raises(RuntimeError, match="线圈定源反旋转核验失败"):
        i2._audit_generated_coils(text)


def test_i2_geom_json_no_machine_absolute_paths():
    with open(i2.GEOM_JSON, encoding="utf-8") as fh:
        raw = fh.read()
    for forbidden in ("D:/桌面", "D:\\桌面", "D:/ANSYS_Run", "D:\\ANSYS_Run"):
        assert forbidden not in raw
    d = json.loads(raw)
    assert d["geometry"]["status"] == "PASS"
    assert d["probe"]["matches_brief"] is True
