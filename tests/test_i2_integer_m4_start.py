#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E59 I2 设计点 M4 稳态+软启动（转矩 0→25 N·m 曲线）护栏测试（零 AEDT）。

覆盖：
1. Imax 由 E59 真机 BEMF 经冻结 imax_from_bemf 反推（12.993384 A，非手选）；
2. --gen 产出建模/求解脚本：稳态 1500 rpm、Time=0.2 s/0.5 ms、软启动 20 ms、
   SaveFieldsType=None、96 线圈边审计通过、Setup1 求解导出；
3. analyze_curve 独立重算（401 点、起点/平台/峰峰/t_settle）+ 点数不足拒绝；
4. CSV 单位换算（ms/s、mN·m/µN·m 表头）。
"""
from __future__ import annotations

import math
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import i2_integer_m4_start as m4i  # noqa: E402


def test_imax_from_e59_bemf():
    bemf, imax = m4i.load_bemf_imax()
    assert abs(bemf - 142.65871460367157) < 1e-6
    assert abs(imax - 12.993384288292308) < 1e-9
    assert imax < 13.481054          # 高于 E34 BEMF → 25 N·m 需更小电流
    assert abs(imax - 13.365) > 0.1  # 不用 E19 域外推预测冒充真机


def test_gen_scripts(tmp_path, monkeypatch):
    monkeypatch.setattr(m4i, "RUN_DIR", tmp_path.as_posix())
    rc = m4i.gen()
    assert rc == 0
    b = (tmp_path / "spm_m4_i2_integer_m4_steady_soft_build.py").read_text(
        encoding="utf-8")
    s = (tmp_path / "spm_m4_i2_integer_m4_steady_soft_solve.py").read_text(
        encoding="utf-8")
    assert '"Consider Mechanical Transient:=", False' in b
    assert '"Angular Velocity:=", "1500rpm"' in b
    assert '"StopTime:=", "0.2s"' in b and '"TimeStep:=", "0.0005s"' in b
    assert '"SaveFieldsType:=", "None"' in b
    assert "min(Time/0.020000,1)" in b
    assert "-12.993384*min(Time/0.020000,1)*sin(628.318531*Time" in b
    assert b.count("Coil_T") + b.count("Coil_B") >= 96
    assert 'oDesign.Analyze("Setup1")' in s
    assert "tq_start.csv" in s and "speed.csv" in s
    assert m4i.N_POINTS_EXPECT == 401


def test_analyze_curve_synthetic():
    rows = []
    for i in range(401):
        t = i * 0.5                                     # ms
        ramp = min(t / 20.0, 1.0)
        tq = 25.0 * ramp + 0.25 * math.sin(2 * math.pi * 0.1 * t) * ramp
        rows.append((t, tq))
    out = m4i.analyze_curve(rows, [(t, 1500.0) for t, _ in rows])
    assert out["n_points"] == 401
    assert abs(out["t_start_nm"]) < 1e-9
    assert 24.4 < out["t_avg_nm"] < 25.6
    assert out["plateau_pp_pct"] <= 10.0
    assert 15.0 <= out["t_settle_90pct_ms"] <= 30.0
    assert out["speed_rpm"]["pp"] == 0.0
    assert out["speed_rpm"]["mean"] == 1500.0


def test_analyze_curve_rejects_short():
    rows = [(i * 0.5, 25.0) for i in range(400)]
    with pytest.raises(RuntimeError):
        m4i.analyze_curve(rows)


def test_unit_scale():
    assert m4i._unit_scale('"Time [ms]"', "time") == 1.0
    assert m4i._unit_scale('"Time [s]"', "time") == 1e3
    assert m4i._unit_scale('"Moving1.Torque [NewtonMeter]"', "torque") == 1.0
    assert m4i._unit_scale('"Moving1.Torque [mNewtonMeter]"', "torque") == 1e-3
    assert m4i._unit_scale('"Moving1.Torque [uNewtonMeter]"', "torque") == 1e-6
