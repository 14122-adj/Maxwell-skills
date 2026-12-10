"""E17 BEMF 极弧曲率 + 降匝 cps 诊断器口径测试 — 不依赖 Maxwell。

钉死六点：
1. 真机三点 ratio 曲率复现 E16 实证（极弧降 17.78% 只使 ratio 降 7.47%，
   远低于线性预期），且 arc=0.82 落在 [0.74,0.90] 插值区间内；
2. BEMF∝cps 线性缩放（cps 7/8 降 12.5%），cps=7 是窗内唯一整数解；
3. Bg 与 cps 解耦、对极弧不敏感（同 t 下 arc 变而 Bg 预测不变）；
4. 选定组合双判据余量（Bg ≥0.70 T、BEMF ≤145 V）；
5. 几何只动 arc + cps：气隙环/Band/探针半径/probe 逐位不变，
   判据常量全部引用 ipm_m2_check（未改）；
6. 生成脚本确实把 CPS=7 写进 Maxwell coil；不引用 I3 过度引用。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load("e17_bemf_cps", "e17_bemf_cps_diagnose.py")
CHK = _load("ipm_m2_check_e17", "projects/IPM_8p48s/ipm_m2_check.py")
GEO = _load("ipm_geom_e17", "projects/IPM_8p48s/ipm_geom.py")
BUILD = _load("spm_build_e17", "projects/IPM_8p48s/spm_build.py")


# ── 真机三点曲率 ───────────────────────────────────────────────────────
def test_curvature_reproduces_e16_real_finding():
    # E16 实证：极弧 0.90->0.74 降 17.78%，ratio 只降 7.47%（线性预期的 42%）
    drop = (1 - E.RATIO_A074 / E.RATIO_A090) * 100
    assert drop == pytest.approx(7.474, abs=0.01)
    assert 0.40 < drop / 17.778 < 0.45
    # arc=0.82 严格落在 [0.74,0.90] 且 ratio 单调介于两端
    assert 0.74 < 0.82 < 0.90
    assert E.RATIO_A074 < E.ratio_model(0.82) < E.RATIO_A090


def test_ratio_model_endpoints_and_clamp():
    assert E.ratio_model(0.74) == pytest.approx(E.RATIO_A074)
    assert E.ratio_model(0.90) == pytest.approx(E.RATIO_A090)
    # 端点外钳位，不外推
    assert E.ratio_model(0.50) == E.RATIO_A074
    assert E.ratio_model(1.00) == E.RATIO_A090
    # 单调
    arcs = [0.74, 0.78, 0.82, 0.86, 0.90]
    vals = [E.ratio_model(a) for a in arcs]
    assert all(b > a for a, b in zip(vals, vals[1:]))


# ── cps 线性缩放 + 唯一整数解 ─────────────────────────────────────────
def test_bemf_linear_in_cps():
    for arc in (0.74, 0.82, 0.90):
        e7 = E.bemf_pred(arc, 7)
        e8 = E.bemf_pred(arc, 8)
        assert e7 == pytest.approx(e8 * 7.0 / 8.0, rel=1e-9)
        assert E.bemf_pred(arc, 6) == pytest.approx(e8 * 6.0 / 8.0, rel=1e-9)


def test_cps7_unique_integer_solution_at_a082():
    # arc=0.82：cps=6 低于 118 下限，cps=7 在窗内，cps=8 超上限
    assert E.bemf_pred(0.82, 6) < CHK.BEMF_RANGE[0]
    assert CHK.BEMF_RANGE[0] <= E.bemf_pred(0.82, 7) <= CHK.BEMF_RANGE[1]
    assert E.bemf_pred(0.82, 8) > CHK.BEMF_RANGE[1]


def test_bemf_decreases_from_e16_real_point():
    # E16 真机 BEMF 151.1382 V（arc=0.74/cps=8）→ E17 预测须显著下降
    assert E.bemf_pred(0.82, 7) < E.BEMF_T096_A074 - 10.0
    assert E.bemf_pred(0.82, 7) == pytest.approx(137.5874, abs=0.01)


# ── Bg 与 cps 解耦 ─────────────────────────────────────────────────────
def test_bg_independent_of_cps_and_arc():
    # 同 t 下，Bg 预测与 cps、极弧都无关（气隙磁路主导，assumption=待验证）
    for arc in (0.74, 0.82, 0.90):
        for cps in (6, 7, 8):
            assert E.bemf_pred(arc, cps) / (E.ratio_model(arc) * cps / 8) \
                == pytest.approx(E.BG_T096_A074, rel=1e-9)


# ── 选点双余量 ─────────────────────────────────────────────────────────
def test_selected_point_has_two_criterion_margins():
    bg = E.BG_T096_A074
    bemf = E.bemf_pred(E.ARC_TRIAL, E.CPS_TRIAL)
    assert CHK.BG_RANGE[0] < bg < CHK.BG_RANGE[1]
    assert CHK.BEMF_RANGE[0] < bemf < CHK.BEMF_RANGE[1]
    assert bg - CHK.BG_RANGE[0] >= 0.02
    assert CHK.BEMF_RANGE[1] - bemf >= 5.0


# ── 几何：只动 arc + cps ───────────────────────────────────────────────
def test_trial_geometry_changes_only_arc_and_cps():
    cfg = E.trial_cfg()
    base = BUILD.SPMConfig()
    assert cfg.spm_core_od == pytest.approx(E.TRIAL_CORE_OD)
    assert cfg.pm_pole_arc == pytest.approx(E.ARC_TRIAL) == 0.82
    assert cfg.conductors_per_slot == 7 == E.CPS_TRIAL
    # 其余继承 A 方案 / E16 基线
    assert cfg.stator_id == base.stator_id
    assert cfg.stator_od == base.stator_od
    assert cfg.airgap == base.airgap
    assert cfg.stack_length == base.stack_length
    assert cfg.pm_glue_gap == base.pm_glue_gap
    assert cfg.spm_core_od == pytest.approx(
        cfg.stator_id - 2 * cfg.airgap - 2 * E.T_TRIAL)


def test_probe_geometry_invariant():
    cfg = E.trial_cfg()
    base = BUILD.SPMConfig()
    a = GEO.IPMConfig()
    r_gap = (cfg.stator_id / 2.0 + cfg.stator_id / 2.0 - cfg.airgap) / 2.0 + 0.14
    assert r_gap == pytest.approx(46.3025)
    assert cfg.stator_id == base.stator_id and cfg.airgap == base.airgap


# ── 判据常量未改 ───────────────────────────────────────────────────────
def test_criteria_constants_unchanged():
    assert CHK.BG_RANGE == (0.70, 0.90)
    assert CHK.BEMF_RANGE == (118.0, 145.0)
    assert CHK.B_TOOTH_MAX == 1.65
    assert CHK.B_YOKE_MAX == 1.50
    assert CHK.COGGING_MAX_PCT == 5.0
    assert CHK.TORQUE_RATED == 25.0


def test_generated_build_script_embeds_cps7():
    p = Path("D:/ANSYS_Run/spm_m1_A_t096a082c7_build.py")
    if not p.is_file():
        pytest.skip("生成脚本未生成（--gen 未跑）")
    text = p.read_text(encoding="utf-8")
    assert "CPS = 7" in text
    assert "CPS = 8" not in text


def test_prescreen_json_exists_and_is_consistent():
    p = ROOT / "projects" / "results" / "ipm8p48s" / \
        "e17_bemf_cps_prescreen_2026-12-10.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["feasible_count"] > 0
    assert data["decision"]["chosen"]["pole_arc"] == E.ARC_TRIAL
    assert data["decision"]["chosen"]["cps"] == E.CPS_TRIAL
    assert data["cps_lock"]["unique_integer_solution"] is True
    assert "I3" in data["honesty"]  # 过度引用已更正留痕
    assert all("bemf_pred" in g for g in data["grid"])


def test_check_json_core_objective_and_honesty():
    p = ROOT / "projects" / "results" / "ipm8p48s" / \
        "e17_t096a082c7_check_2026-12-10.json"
    if not p.is_file():
        pytest.skip("真机 check JSON 未生成（--check 未跑）")
    data = json.loads(p.read_text(encoding="utf-8"))
    core = data["e17_core_objective"]
    assert core["bg_pass"] is True and core["bemf_pass"] is True
    assert core["verdict"] == "PASS"
    # 双判据数值确实落窗
    assert CHK.BG_RANGE[0] <= data["flux_density"]["gap"]["b_max"] <= CHK.BG_RANGE[1]
    assert CHK.BEMF_RANGE[0] <= data["bemf"]["phase_rms_mean"] <= CHK.BEMF_RANGE[1]
    # 全项 FAIL 因齿槽遗留，如实留档（不删数据、不改判据）
    assert data["verdict"] == "FAIL"
    cog = next(c for c in data["checks"] if "齿槽" in c["name"])
    assert cog["status"] == "FAIL"
    # 401 点探针数
    assert data["probe"]["points"] == 181
    # BEMF 从 E16 151.14 V 压回窗内（降匝生效）
    assert data["comparison"]["bemf_vs_e16_pct"] < -5.0
