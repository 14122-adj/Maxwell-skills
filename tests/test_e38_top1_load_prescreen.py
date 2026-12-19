#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E38 解析预筛护栏：设计点冻结 / 真机溯源 / Imax 非手选 / 判据未改 / 零 FEA。"""
from __future__ import annotations

import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import e38_top1_load_prescreen as e38  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import ipm_m2_check as chk  # noqa: E402

PRE = os.path.join(_HERE, "projects", "results", "ipm8p48s",
                   "e38_top1_load_prescreen_2026-12-19.json")


@pytest.fixture(scope="module")
def rep():
    return e38.build_report()


def test_design_point_frozen(rep):
    f = rep["frozen"]
    assert f["t_pm"] == 0.96 and f["pole_arc"] == 0.83 and f["cps"] == 7
    assert f["core_od"] == 89.73 and f["skew_slot"] == 0.75
    assert f["airgap"] == 0.675 and f["stack_mm"] == 160.0
    assert "唯一新增变量轴=负载电流" in f["note"]


def test_bemf_from_e34_true_machine(rep):
    """BEMF 实读 E34 真机 JSON，不手选、不用 E31 校准预测值。"""
    with open(e38.E34_CHECK, encoding="utf-8") as fh:
        e34 = json.load(fh)
    assert rep["inputs"]["bemf_v"] == e34["bemf"]["phase_rms_mean"]
    assert abs(rep["inputs"]["bemf_v"] - 137.61519375449498) < 1e-9
    assert rep["inputs"]["e31_pred_bemf_v"] == 137.1832
    assert rep["inputs"]["bemf_v"] != rep["inputs"]["e31_pred_bemf_v"]


def test_gate_requires_e34_confirmed():
    """E34 核心五项非 PASS 或 Bg 判别非 CONFIRMED 时拒绝预筛。"""
    orig = e38._read
    with open(e38.E34_CHECK, encoding="utf-8") as fh:
        bad = json.load(fh)
    bad["e34_discrimination"]["verdict"] = "REFUTED"
    e38._read = lambda p: bad
    try:
        with pytest.raises(SystemExit):
            e38.load_inputs()
    finally:
        e38._read = orig


def test_imax_not_handpicked(rep):
    """Imax 用冻结函数反推非手选；公式只交叉校验。"""
    im = rep["imax"]
    assert im["imax_interp_a"] == round(m3load.imax_from_bemf(137.61519375449498), 6)
    assert abs(im["imax_interp_a"] - 13.481053) < 1e-5
    assert im["imax_formula_a"] == round(m3load.imax_formula(137.61519375449498), 6)
    assert 0.1 < im["interp_vs_formula_pct"] < 0.3
    assert im["old_baseline_a"] == 13.856
    assert "非手选" in im["method"]


def test_phase_compensation(rep):
    ph = rep["phase"]
    assert ph["base_abs_deg"] == 90.0
    assert ph["per_slice_abs_deg"] == [78.75, 90.0, 101.25]
    assert ph["delta_elec_deg"] == [-11.25, 0.0, 11.25]
    assert ph["angles_mech_deg"] == [-2.8125, 0.0, 2.8125]
    assert ph["frequency_hz"] == m3load.F_ELEC


def test_criteria_intact_and_field_subset(rep):
    """四项判据实读真源未改；判据字段 ⊂ 负载脚本导出字段。"""
    c = rep["criteria"]
    assert c["t_avg_range"] == [22.5, 27.5]
    assert c["pp_max_pct"] == 10.0 and c["harmonic_max_pct"] == 5.0
    assert c["jump_max_pct"] == 15.0
    assert c["field_subset_check"]["ok"] is True
    assert "tq_load.csv" in c["field_subset_check"]["produced_by"]
    assert chk.TORQUE_RATED == 25.0


def test_baselines_read_from_evidence(rep):
    b = rep["comparison_baselines"]["values_nm"]
    assert b["E21"] == 25.2261 and b["E27"] == 25.1686
    # E20 是空载诊断证据（无 torque.t_avg_nm），诚实留 None，不参与负载基线
    assert b["E20"] is None
    for k in ("E21", "E27"):
        assert 25.0 < b[k] < 25.5


def test_status_prescreen_only_no_fea(rep):
    """零 FEA：只预注册不填结论；真机转下一工作日。"""
    assert rep["status"] == "PRESCREEN_ONLY"
    assert "零 AEDT" in rep["honesty"] and "零 FEA" in rep["honesty"]
    assert "401 点" in rep["next_step"]
    assert not any(k in rep for k in ("t_avg_nm", "verdict", "torque"))


def test_persisted_json_matches(rep):
    with open(PRE, encoding="utf-8") as fh:
        disk = json.load(fh)
    assert disk["case"] == "E38_top1_load_prescreen"
    assert disk["imax"]["imax_interp_a"] == rep["imax"]["imax_interp_a"]
    assert disk["status"] == "PRESCREEN_ONLY"


def test_criteria_intact_assertion():
    """护栏函数本身不误报（真源未改时应通过）。"""
    e38.assert_criteria_intact()
