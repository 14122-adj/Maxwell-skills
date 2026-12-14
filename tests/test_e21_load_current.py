#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E21 负载电流重算的护栏测试（KEEP，2026-12-14）。

验证：E20 BEMF 真机溯源、Imax 仓库函数反推（非凑数）、几何继承 E20 冻结、
负载斜槽电流相位补偿、判据引用未改、真机证据 JSON 一致性。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import e21_load_current_rediagnose as e21  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402


def test_e20_bemf_source():
    """Imax 反推基准唯一来源 = E20 三片斜槽空载 401 点实测 BEMF。"""
    with open(os.path.join(e21.RESULTS, e21.E20_JSON), encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["bemf"]["phase_rms_mean"] == pytest.approx(e21.E20_BEMF_V, abs=1e-9)
    assert d["verdict"] == "PASS"
    with open(e21.PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    assert pre["bemf_source"]["source"] == e21.E20_JSON
    assert pre["bemf_source"]["value_v"] == pytest.approx(e21.E20_BEMF_V)


def test_imax_from_repo_function_not_handpicked():
    """Imax 由仓库 imax_from_bemf 反推，公式交叉校验，与旧基线不同。"""
    assert e21.IMAX == pytest.approx(m3load.imax_from_bemf(e21.E20_BEMF_V), abs=1e-9)
    assert e21.IMAX_FORMULA == pytest.approx(m3load.imax_formula(e21.E20_BEMF_V),
                                             abs=1e-9)
    diff = 100.0 * abs(e21.IMAX - e21.IMAX_FORMULA) / e21.IMAX_FORMULA
    assert diff < 0.5
    assert abs(e21.IMAX - e21.OLD_IMAX) > 0.2  # 确实重算，不复用 t=0.65 基线
    with open(e21.PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    assert pre["imax"]["imax_interp_a"] == pytest.approx(e21.IMAX, abs=1e-5)
    assert "assumption=待验证" in pre["honesty"]


def test_geometry_inherits_e20_frozen():
    """E20 几何逐位冻结：t=0.96/arc=0.82/cps=7/core_od=89.73/斜槽 0.75。"""
    assert e21.T_TRIAL == 0.96
    assert e21.ARC_TRIAL == 0.82
    assert e21.CPS_TRIAL == 7
    assert e21.CORE_OD == 89.73
    assert e21.SKEW_SLOT == 0.75
    assert e21.ANGLES == pytest.approx([-2.8125, 0.0, 2.8125])
    assert sk.slice_angles(0.75) == e21.ANGLES
    cfg = e21.trial_cfg()
    snap = e21.spm_build.spm_snapshot(cfg)
    assert cfg.spm_core_od == 89.73
    assert cfg.pm_pole_arc == 0.82
    assert cfg.conductors_per_slot == 7
    assert round(snap["pm_t"], 4) == 0.96
    assert round(snap["airgap"], 4) == 0.675


def test_load_skew_phase_compensation():
    """负载斜槽电流相位按 Δ_elec=Δ_mech×4 补偿（相对 E20 空载正交新变量）。"""
    expect = [m3load.BEMF_OFFSET_DEG + a * e21.POLE_PAIRS for a in e21.ANGLES]
    assert expect == pytest.approx([78.75, 90.0, 101.25])
    with open(e21.PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    assert pre["phase"]["per_slice_abs_deg"] == pytest.approx(expect)
    assert "Δ_elec=Δ_mech×4" in pre["phase"]["note"]


def test_criteria_referenced_not_redefined():
    """判据全引用 ipm_skew_slices.check_wave（源于 ipm_m3_check），未改。"""
    wave = [25.0] * 401
    v = sk.check_wave(wave)
    assert v["t_avg_nm"] == 25.0
    assert v["status"] == "PASS"
    names = [c["name"] for c in v["checks"]]
    assert any("T_avg" in n for n in names)
    assert any("pp" in n for n in names)
    with open(e21.PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    assert pre["criteria"]["t_avg_range"] == [22.5, 27.5]
    assert pre["criteria"]["pp_max_pct"] == 10.0
    assert "ipm_skew_slices.check_wave" in pre["criteria"]["source"]


def test_check_json_consistency_if_available():
    """真机证据存在时：verdict 与逐项判据一致、assumption 状态可追溯。"""
    if not os.path.isfile(e21.CHECK_JSON):
        pytest.skip("真机 3 片 ×401 点尚未完成")
    with open(e21.CHECK_JSON, encoding="utf-8") as fh:
        d = json.load(fh)
    checks = d["checks"]
    expect = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    assert d["verdict"] == expect
    assert d["excitation"]["imax_a"] == pytest.approx(e21.IMAX, abs=1e-5)
    assert d["geometry"]["unchanged_vs_e20"] is True
    if expect == "PASS":
        assert d["assumption_status"] == "resolved_by_fea"
    else:
        assert d["assumption_status"] == "failed_documented"
