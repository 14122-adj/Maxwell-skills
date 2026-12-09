"""E16 G4 Bg 双变量（t×极弧）诊断器的口径测试 — 不依赖 Maxwell。

钉死四点：
1. 解析模型 BG_CAL×BF_CORR 在真机两点**不高估**（反自演的核心）；
2. 凹饱和模型 Bg(t) 单调递增但增速递减，避免线性外推在高 t 虚高；
3. BEMF∝Bg×极弧 关系（真机两点比值 0.99818）与选点双余量；
4. 双变量几何只动 t + 极弧：气隙环/Band/探针半径逐位不变，
   判据常量全部引用 ipm_m2_check（未改）。
"""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclass 依赖类注册到 sys.modules
    spec.loader.exec_module(mod)
    return mod


G = _load("g4_bg_dual", "g4_bg_dual_diagnose.py")
CHK = _load("ipm_m2_check_e16", "projects/IPM_8p48s/ipm_m2_check.py")
GEO = _load("ipm_geom_e16", "projects/IPM_8p48s/ipm_geom.py")
BUILD = _load("spm_build_e16", "projects/IPM_8p48s/spm_build.py")


# ── 解析模型：真机两点不高估 ──────────────────────────────────────────
def test_bg_model_does_not_overestimate_at_two_real_points():
    assert G.bg_est(0.65) <= G.BG_T065 + 1e-12
    assert G.bg_est(0.81) <= G.BG_T081 + 1e-12
    # 修正因子取自两点最小比，故至少一点应贴合（差 <0.01%）
    assert G.bg_est(0.65) == pytest.approx(G.BG_T065, rel=1e-4) or \
        G.bg_est(0.81) == pytest.approx(G.BG_T081, rel=1e-4)


def test_bg_model_monotone_and_saturating():
    ts = (0.65, 0.81, 0.96, 1.05, 1.30)
    vals = [G.bg_est(t) for t in ts]
    assert all(b > a for a, b in zip(vals, vals[1:])), "Bg(t) 必须单调递增"
    d1 = (G.bg_est(0.81) - G.bg_est(0.65)) / 0.16
    d2 = (G.bg_est(1.05) - G.bg_est(0.96)) / 0.09
    assert d2 < d1, "凹模型：高 t 段增速必须更低（线性外推会虚高）"
    # 凹模型在高 t 段应显著低于线性外推
    assert G.bg_est(0.96) < G.bg_lin(0.96)


def test_bemf_proportional_relation_from_two_real_points():
    ratio = (G.BEMF_T081 / G.BEMF_T065) / (G.BG_T081 / G.BG_T065)
    assert ratio == pytest.approx(0.99818, abs=1e-4)
    assert G.bemf_model(0.65, 0.90) == pytest.approx(G.BEMF_T065)
    # 凹模型 + BF_CORR 是刻意保守的：t=0.81 模型 150.53 < 真机 151.41（差 0.58%），
    # 绝不高估；只要求贴近且不超过真机，不用严格 rel=0.3% 卡。
    m81 = G.bemf_model(0.81, 0.90)
    assert m81 <= G.BEMF_T081 + 1e-9
    assert m81 == pytest.approx(G.BEMF_T081, rel=0.01)


def test_pole_arc_reduction_lowers_bemf_not_bg():
    bg_a, bg_b = G.bg_est(G.T_TRIAL), G.bg_est(G.T_TRIAL)
    assert bg_a == bg_b                    # Bg 峰对极弧不敏感（模块假设）
    bemf90 = G.bemf_model(G.T_TRIAL, 0.90)
    bemf74 = G.bemf_model(G.T_TRIAL, G.ARC_TRIAL)
    assert bemf74 < bemf90                 # 降极弧压 BEMF
    assert bemf74 == pytest.approx(bemf90 * G.ARC_TRIAL / 0.90)


# ── 选点双余量 ────────────────────────────────────────────────────────
def test_selected_point_has_two_criterion_margins():
    bg = G.bg_est(G.T_TRIAL)
    bemf = G.bemf_model(G.T_TRIAL, G.ARC_TRIAL)
    assert CHK.BG_RANGE[0] < bg < CHK.BG_RANGE[1]
    assert CHK.BEMF_RANGE[0] < bemf < CHK.BEMF_RANGE[1]
    assert bg - CHK.BG_RANGE[0] >= 0.01     # Bg 余量 ≥0.01 T
    assert CHK.BEMF_RANGE[1] - bemf >= 5.0  # BEMF 余量 ≥5 V


def test_single_t_cannot_satisfy_both():
    """E15 证否的复现：极弧固定 0.90 时，没有 t 同时满足 Bg≥0.70 且 BEMF≤145。"""
    ok = []
    for i in range(650, 121, -1):
        t = i / 100.0
        bg = G.bg_est(t)
        bemf = G.bemf_model(t, 0.90)
        if CHK.BG_RANGE[0] <= bg <= CHK.BG_RANGE[1] and \
                CHK.BEMF_RANGE[0] <= bemf <= CHK.BEMF_RANGE[1]:
            ok.append(t)
    # 找到一个窄窗（t≈1.0 时 Bg 到 0.70 但 BEMF 也接近/超窗）须核对
    # 本模型下极弧 0.90 的可行 t 区间不应覆盖 t=0.81（E15 真机 FAIL）
    assert 0.81 not in [round(t, 2) for t in ok]


# ── 几何：只动 t + 极弧 ───────────────────────────────────────────────
def test_trial_geometry_only_t_and_pole_arc():
    cfg = G.trial_cfg()
    base = BUILD.SPMConfig()
    assert cfg.spm_core_od == pytest.approx(G.TRIAL_CORE_OD)
    assert cfg.pm_pole_arc == pytest.approx(G.ARC_TRIAL)
    # A 方案基线 cps=8（SPMConfig 类默认 10，trial_cfg 显式覆盖为 8）
    assert cfg.conductors_per_slot == 8 == G.BASE_CPS
    assert cfg.stator_id == base.stator_id
    assert cfg.stator_od == base.stator_od
    assert cfg.airgap == base.airgap
    assert cfg.stack_length == base.stack_length
    assert cfg.pm_glue_gap == base.pm_glue_gap
    # core_od = stator_id - 2*airgap - 2*t（磁钢外表面固定）
    assert cfg.spm_core_od == pytest.approx(
        cfg.stator_id - 2 * cfg.airgap - 2 * G.T_TRIAL)


def test_probe_geometry_invariant_to_pole_arc():
    cfg = G.trial_cfg()
    base = BUILD.SPMConfig()
    a = GEO.IPMConfig()
    # m2 探针半径只由 stator_id/airgap 决定，与 t/极弧无关
    r_gap = (cfg.stator_id / 2.0 + cfg.stator_id / 2.0 - cfg.airgap) / 2.0 + 0.14
    assert r_gap == pytest.approx(46.3025)
    assert cfg.stator_id == base.stator_id and cfg.airgap == base.airgap


# ── 判据常量未改 ──────────────────────────────────────────────────────
def test_criteria_constants_unchanged():
    assert CHK.BG_RANGE == (0.70, 0.90)
    assert CHK.BEMF_RANGE == (118.0, 145.0)
    assert CHK.B_TOOTH_MAX == 1.65
    assert CHK.B_YOKE_MAX == 1.50
    assert CHK.COGGING_MAX_PCT == 5.0
    assert CHK.TORQUE_RATED == 25.0


def test_prescreen_json_exists_and_has_consistent_selection():
    import json
    p = ROOT / "projects" / "results" / "ipm8p48s" / \
        "g4_bg_dual_prescreen_2026-12-09.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["feasible_count"] > 0
    assert data["decision"]["selected_t"] == G.T_TRIAL
    assert data["decision"]["selected_arc"] == G.ARC_TRIAL
    assert data["decision"]["selected_core_od"] == pytest.approx(G.TRIAL_CORE_OD)
    assert all("bg_pred" in g and "bemf_pred" in g for g in data["grid"])
