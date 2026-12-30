# -*- coding: utf-8 -*-
"""E64 平衡点 A 0→25 N·m 起动曲线护栏：定源、单变量生成与四项判据（零 AEDT）。"""
from __future__ import annotations

import json
import os

import pytest

import capsule_a_m4_start as m4e64
import ipm_m3_load as m3load


def test_frozen_design_constants():
    assert m4e64.CASE == "e64_capsule_a_m4_start"
    assert m4e64.DATE == "2026-12-30"
    assert m4e64.SOFT_START_S == 0.02
    assert m4e64.STOP_TIME == "0.2s"
    assert m4e64.TIME_STEP == "0.0005s"
    assert m4e64.N_POINTS_EXPECT == 401
    assert m4e64.F_ELEC == 100.0
    assert m4e64.PHI_ABS == m3load.BEMF_OFFSET_DEG == 90.0


def test_imax_from_e57_bemf_frozen_function():
    bemf, imax = m4e64.load_bemf_imax()
    assert abs(bemf - 137.65490044384856) < 1e-8
    assert abs(imax - float(m3load.imax_from_bemf(bemf))) < 1e-12
    assert 13.47 < imax < 13.49
    # 公式值仅交叉校验，不进 FEA
    assert abs(imax - m3load.imax_formula(bemf)) / imax < 0.01


def test_evaluate_criteria_four_gates():
    good = dict(t_start_nm=-0.009657, t_avg_nm=25.2297,
                t_settle_90pct_ms=18.5, plateau_pp_pct=2.1165)
    assert m4e64.evaluate_criteria(good) == {
        "start_near_zero": True,
        "t_avg_in_band_22p5_27p5": True,
        "settle_at_soft_start_15_30ms": True,
        "plateau_pp_le_10pct": True,
    }
    for key, bad in (
        ("start_near_zero", {**good, "t_start_nm": 0.2}),
        ("t_avg_in_band_22p5_27p5", {**good, "t_avg_nm": 21.0}),
        ("settle_at_soft_start_15_30ms", {**good, "t_settle_90pct_ms": None}),
        ("settle_at_soft_start_15_30ms", {**good, "t_settle_90pct_ms": 40.0}),
        ("plateau_pp_le_10pct", {**good, "plateau_pp_pct": 12.0}),
    ):
        assert m4e64.evaluate_criteria(bad)[key] is False


def test_rel_repo_path_only():
    assert m4e64._rel(os.path.join(m4e64._HERE, "docs", "BACKLOG.md")) == "docs/BACKLOG.md"
    assert m4e64._rel(os.path.join(m4e64.RUN_DIR, "tq_start.csv")) == "RUN_DIR/tq_start.csv"
    with pytest.raises(RuntimeError):
        m4e64._rel("E:/foreign/path.csv")


def _synthetic_source() -> str:
    g = m4e64.GEOM_CASE
    case = m4e64.CASE
    return "\n".join([
        'LOG = r"RUN_DIR/spm_m1_%s_s1.log"' % g,
        'log("=== SPM 8p48s M1_SPM_%s_s1 build start ===")' % g,
        'CURRENTS = {"A": "0A", "B": "0A", "C": "0A"}',
        '"Consider Mechanical Transient:=", False, "Angular Velocity:=", "1500rpm",',
        '"StopTime:=", "0.02s", "TimeStep:=", "0.00005s",',
        '"SaveFieldsType:=", "Every N Steps", "UseAdaptiveTimeStep:=", False,',
        'oProject.SaveAs(r"RUN_DIR/SPM_8p48s_M1_%s_s1.aedt", True)' % g,
        'log("SAVED_OK RUN_DIR/SPM_8p48s_M1_%s_s1.aedt")' % g,
        "# build tag %s" % case,
    ]) + "\n"


def test_gen_single_variable_proof(tmp_path, monkeypatch):
    src = tmp_path / ("spm_m1_%s_s1_build.py" % m4e64.GEOM_CASE)
    src.write_text(_synthetic_source(), encoding="utf-8")
    monkeypatch.setattr(m4e64, "SRC_BUILD", str(src))
    monkeypatch.setattr(m4e64, "RUN_DIR", str(tmp_path))
    assert m4e64.gen() == 0
    with open(m4e64.proof_path(), encoding="utf-8") as fh:
        proof = json.load(fh)
    assert proof["verdict"] == "PASS"
    assert abs(proof["imax_a"] - 13.477214626) < 1e-6
    assert proof["n_slices"] == 1
    assert "min(Time/0.020000,1)" in proof["slices"][0]["currents"]["A"]
    assert proof["save_fields_type"] == "None"
    assert proof["n_points"] == 401
    with open(tmp_path / proof["slices"][0]["build_py"].replace("RUN_DIR/", ""),
              encoding="utf-8") as fh:
        built = fh.read()
    assert 'CURRENTS = {"A": "-13.477215' in built
    assert '"SaveFieldsType:=", "None"' in built
    assert 'CURRENTS = {"A": "0A"' not in built
    # 单变量：几何/材料/网格/稳态口未动
    assert built.count('"Consider Mechanical Transient:=", False') == 1
    assert built.count('"Angular Velocity:=", "1500rpm"') == 1
    assert '"StopTime:=", "0.2s"' in built
    assert '"TimeStep:=", "0.0005s"' in built


def test_gen_skew_three_slice_phase_compensation(tmp_path, monkeypatch):
    """三片斜槽 0.75：机械角 [-2.8125,0,+2.8125]° → 电流相位 [78.75,90,101.25]°。"""
    old_skew = m4e64.SKEW
    monkeypatch.setattr(m4e64, "SKEW", True)
    monkeypatch.setattr(m4e64, "RUN_DIR", str(tmp_path))
    for j in range(3):
        src = tmp_path / ("spm_m1_%s_s%d_build.py" % (m4e64.GEOM_CASE, j))
        src.write_text(_synthetic_source().replace("_s1", "_s%d" % j), encoding="utf-8")
    try:
        assert m4e64.gen() == 0
        with open(m4e64.proof_path(), encoding="utf-8") as fh:
            proof = json.load(fh)
        assert proof["n_slices"] == 3
        assert proof["skew_slot"] == 0.75
        assert [s["angle_deg"] for s in proof["slices"]] == [-2.8125, 0.0, 2.8125]
        assert [round(s["phase_abs_deg"], 4) for s in proof["slices"]] == [
            78.75, 90.0, 101.25]
        assert all("min(Time/0.020000,1)" in s["currents"]["A"]
                   for s in proof["slices"])
    finally:
        monkeypatch.setattr(m4e64, "SKEW", old_skew)
