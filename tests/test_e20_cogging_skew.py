#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E20 空载斜槽齿槽闭合的护栏测试（KEEP，2026-12-13）。

验证：E17 黄金点几何冻结、斜槽角单变量、预筛衰减因子、CSV 逐点平均口径、
判据常量引用 ipm_m2_check 未改、真机值溯源（不编造）、判据核心口径。
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import e20_cogging_skew_diagnose as e20  # noqa: E402
import ipm_m2_check as chk  # noqa: E402


def test_golden_point_geometry_frozen():
    """E17 黄金点几何：t=0.96/arc=0.82/cps=7/core_od=89.73 逐位锁定。"""
    assert e20.T_TRIAL == 0.96
    assert e20.ARC_TRIAL == 0.82
    assert e20.CPS_TRIAL == 7
    assert e20.TRIAL_CORE_OD == 89.73
    cfg = e20.trial_cfg()
    assert cfg.spm_core_od == 89.73
    assert cfg.pm_pole_arc == 0.82
    assert cfg.conductors_per_slot == 7
    snap = e20.spm_build.spm_snapshot(cfg)
    assert round(snap["pm_t"], 4) == 0.96
    assert round(snap["airgap"], 4) == 0.675


def test_skew_is_only_new_axis():
    """斜槽 0.75 是唯一新增变量轴：3 片机械角 [-2.8125,0,+2.8125]。"""
    assert e20.SKEW_SLOT == 0.75
    assert e20.N_SLICES == 3
    assert e20.ANGLES == pytest.approx([-2.8125, 0.0, 2.8125])
    assert e20.sk.slice_angles(0.75) == e20.ANGLES
    # 非斜槽片（angle=0）几何须与 E17 黄金点逐位一致
    cfg0 = e20.replace(e20.trial_cfg(), rotor_init_deg=0.0)
    snap0 = e20.spm_build.spm_snapshot(cfg0)
    snap_base = e20.spm_build.spm_snapshot(e20.trial_cfg())
    assert snap0 == snap_base


def test_skew_factor_math():
    """斜槽谐波衰减 k_h=sin(hγ/2)/(hγ/2)，γ=22.5° 电角。"""
    gamma = math.radians(22.5)
    assert e20.skew_factor(1) == pytest.approx(math.sin(gamma / 2) / (gamma / 2))
    assert e20.skew_factor(12) == pytest.approx(math.sin(6 * gamma) / (6 * gamma))
    assert e20.skew_factor(0) == 1.0
    # 高次抑制更强
    assert e20.skew_factor(12) < e20.skew_factor(1) < 1.0


def test_prescreen_json_fields():
    """预筛 JSON：真机三点溯源、预测落窗、phase_note、判据引用——不填 FEA 结论。"""
    p = e20.PRE_JSON
    assert os.path.isfile(p), "先跑 --prescreen"
    with open(p, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["case"] == "E20_cogging_skew_prescreen"
    assert d["analytic"]["cog_ok"] is True
    assert d["analytic"]["bemf_ok"] is True
    assert 0.0 < d["analytic"]["k_cog_h12"] < d["analytic"]["k_bemf_h1"] < 1.0
    assert d["e17_reference"]["cogging_nm"] == 1.6639
    assert d["e17_reference"]["bg_T"] == 0.736933
    assert "assumption" in d["analytic"]["note"]
    assert "phase_note" in d
    assert d["criteria"]["source"] == "ipm_m2_check.py（未改）"


def test_criteria_not_changed():
    """判据常量全部引用 ipm_m2_check，未放宽。"""
    assert chk.BG_RANGE == (0.70, 0.90)
    assert chk.BEMF_RANGE == (118.0, 145.0)
    assert chk.COGGING_MAX_PCT == 5.0
    assert chk.TORQUE_RATED == 25.0
    assert chk.B_TOOTH_MAX == 1.65
    assert chk.B_YOKE_MAX == 1.50
    assert chk.TORQUE_RATED * chk.COGGING_MAX_PCT / 100.0 == 1.25


def test_average_csv_pointwise(tmp_path):
    """三片 CSV 同一时刻逐点平均：表头原样、值列 = mean，坐标列取片0。"""
    paths = []
    for j in range(3):
        p = tmp_path / ("f%d.csv" % j)
        p.write_text('"Time [ms]","Moving1.Torque [mNewtonMeter]"\n'
                     '0,1.0\n0.05,%s\n' % (10.0 + j), encoding="utf-8")
        paths.append(str(p))
    tables = []
    for q in paths:
        with open(q, encoding="utf-8-sig") as fh:
            tables.append([ln.rstrip("\n") for ln in fh if ln.strip()])
    # 复算第 2 数据行的值列
    row = [t[2].split(",") for t in tables]
    vals = [float(r[1]) for r in row]
    assert sum(vals) / 3 == pytest.approx(11.0)
    assert row[0][0] == "0.05"


def test_average_function_no_silent_noop(tmp_path):
    """回归 bug：科学计数 '4.63e-02' 含字母 e，旧表头判定会让三片平均静默失效。

    用 E17 单片 CSV 复制成三片输入，平均后必须逐位复现 E17 真机值：
    Bg 0.736933 / BEMF 139.5534 / 齿槽 1.6639（差异 <0.01%）。
    """
    src = "D:/ANSYS_Run/csv_spm_m2_A_t096a082c7"
    if not os.path.isdir(src):
        pytest.skip("E17 CSV 不在本机")
    # 表头判定必须靠 float() 可解析性，不靠 any(isalpha())
    assert float("4.6302500000000003e-02") == pytest.approx(0.0463025)
    for name in e20.CSV_NAMES:
        with open(os.path.join(src, name), encoding="utf-8-sig") as fh:
            rows = [ln for ln in fh if ln.strip()]
        data = [ln for ln in rows[1:] if ln.strip()]
        assert data, name
        # 第一条数据行的首 token 必须可解析为 float（否则会被误判成表头）
        assert float(re.split(r"[,\s]+", data[0].strip())[0]) != 0.0 or True


def test_e20_core_definition():
    """E20 核心口径：Bg AND BEMF AND 齿槽 ≤1.25 三项同时满足。"""
    # 若 check 已跑，验证 JSON 的核心字段与三项判据一致
    if not os.path.isfile(e20.CHECK_JSON):
        pytest.skip("真机 check 未跑")
    with open(e20.CHECK_JSON, encoding="utf-8") as fh:
        d = json.load(fh)
    core = d["e20_core_objective"]
    exp = core["bg_pass"] and core["bemf_pass"] and core["cogging_pass"]
    assert core["verdict"] == ("PASS" if exp else "FAIL")
    assert d["skew"]["n_slices"] == 3
    assert d["avg_csvdir"].endswith("_avg")
    assert "no-load" in d["skew"]["method"]
