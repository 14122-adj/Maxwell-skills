"""E18 槽型轴（Hs1/Hs2 ±10%）诊断器口径测试 — 不依赖 Maxwell。

钉死六点：
1. E17 黄金点继承正确（t=0.96/arc=0.82/cps=7，Bg/BEMF 真机对照值）；
2. 一阶 Carter 路径对槽深/肩高不敏感（Bs0/g 不变 ⇒ kCarter 逐位不变）；
3. Hs2+10% 因 yoke<yoke_min 机械不可行被拒，Hs2−10% 是唯一可行方向；
4. 真机点只改 Hs2 一个参数：转子侧（core_od/Band/PM 面积/极弧）逐位不变；
5. 判据常量全部引用 ipm_m2_check（未改），E18 B_yoke≤1.45 严于脚本 1.50；
6. 真机槽深侧副产品（槽面积/线圈面积下降）如实进 JSON，不冒充性能。
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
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


E = _load("e18_slot_axis", "e18_slot_axis_diagnose.py")
CHK = _load("ipm_m2_check_e18", "projects/IPM_8p48s/ipm_m2_check.py")
GEO = _load("ipm_geom_e18", "projects/IPM_8p48s/ipm_geom.py")
BUILD = _load("spm_build_e18", "projects/IPM_8p48s/spm_build.py")


# ── E17 基线继承 ────────────────────────────────────────────────────────
def test_e17_baseline_point_inherited():
    assert E.T_TRIAL == 0.96
    assert E.ARC_TRIAL == 0.82
    assert E.CPS_TRIAL == 7
    assert E.TRIAL_CORE_OD == pytest.approx(89.73, abs=1e-6)
    assert E.E17_BG == pytest.approx(0.736933, abs=1e-6)
    assert E.E17_BEMF == pytest.approx(139.5534, abs=1e-4)
    assert CHK.BG_RANGE[0] <= E.E17_BG <= CHK.BG_RANGE[1]
    assert CHK.BEMF_RANGE[0] <= E.E17_BEMF <= CHK.BEMF_RANGE[1]


def test_hs2_trial_is_only_feasible_hs2_direction():
    assert E.HS2_BASE == 16.5
    assert E.HS2_TRIAL == 14.85
    assert E.HS2_TRIAL == pytest.approx(E.HS2_BASE * 0.9, abs=1e-9)
    base = E.base_cfg()
    for hs2, expect_ok, expect_yoke in ((18.15, False, 10.35),
                                        (14.85, True, 13.65)):
        cfg = replace(base, slot_Hs2=hs2)
        m = E.geometry_metrics(cfg)
        assert m["yoke_ok"] == expect_ok
        assert m["yoke_mm"] == pytest.approx(expect_yoke, abs=0.001)
        assert m["coil_ok"] and m["fill_ok"]


# ── 一阶 Carter 与二阶上界 ───────────────────────────────────────────────
def test_carter_invariant_to_slot_depth_and_shoulder():
    base = E.base_cfg()
    k0 = E.carter_k(base.slot_Bs0, base.airgap)
    for key, val in (("slot_Hs1", 6.6), ("slot_Hs1", 5.4),
                     ("slot_Hs2", 18.15), ("slot_Hs2", 14.85)):
        cfg = replace(base, **{key: val})
        assert E.carter_k(cfg.slot_Bs0, cfg.airgap) == pytest.approx(k0, abs=1e-12)


def test_second_order_bound_monotone_with_coil_area():
    # 线圈面积增大（槽加深）=> R_fe 增大 => ΔBg 上界更负
    base = E.base_cfg()
    m0 = E.geometry_metrics(base)
    shallow = E.geometry_metrics(replace(base, slot_Hs2=14.85))
    deep = E.geometry_metrics(replace(base, slot_Hs2=18.15))
    assert deep["coil_area_mm2"] > m0["coil_area_mm2"] > shallow["coil_area_mm2"]
    rfe0 = E.magnetic_upper_bound(base, m0)
    rfe_shallow = rfe0 * (shallow["coil_area_mm2"] / m0["coil_area_mm2"])
    rfe_deep = rfe0 * (deep["coil_area_mm2"] / m0["coil_area_mm2"])
    assert rfe_deep > rfe0 > rfe_shallow


# ── 单变量纯净性 ────────────────────────────────────────────────────────
def test_only_hs2_changes_rotor_side_identical():
    b = E.base_cfg()
    t = E.trial_cfg()
    assert b.slot_Hs2 == 16.5 and t.slot_Hs2 == 14.85
    for field in ("spm_core_od", "pm_pole_arc", "conductors_per_slot",
                  "airgap", "stator_od", "stator_id", "slot_Bs0", "slot_Hs0",
                  "slot_Bs1", "slot_Hs1", "slot_Bs2", "slot_Rs", "yoke_min"):
        assert getattr(b, field) == getattr(t, field), field
    sb, st = BUILD.spm_snapshot(b), BUILD.spm_snapshot(t)
    for k in ("core_od", "band_r", "pm_t", "airgap"):
        assert sb[k] == st[k], k
    mb, mt = BUILD.spm_magnets(b), BUILD.spm_magnets(t)
    assert len(mb) == len(mt) == 8
    for x, y in zip(mb, mt):
        assert x["area"] == y["area"] and x["pts"] == y["pts"]
    assert t.pm_pole_arc == 0.82 and t.conductors_per_slot == 7


def test_prescreen_json_four_variants_and_one_reject():
    import json
    with open(E.PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    assert len(pre["variants"]) == 4
    assert pre["total"] == 4 and pre["feasible_count"] == 3
    rejected = [v for v in pre["variants"] if v["verdict"] == "REJECTED"]
    assert len(rejected) == 1
    assert rejected[0]["axis"] == "Hs2" and rejected[0]["value_mm"] == 18.15
    assert "yoke < yoke_min" in rejected[0]["reject_reason"]
    assert pre["decision"]["chosen_axis"] == "Hs2"
    assert pre["decision"]["chosen_value_mm"] == 14.85


# ── 判据与口径 ──────────────────────────────────────────────────────────
def test_criteria_referenced_not_modified():
    assert CHK.BG_RANGE == (0.70, 0.90)
    assert CHK.BEMF_RANGE == (118.0, 145.0)
    assert CHK.B_TOOTH_MAX == 1.65
    assert CHK.B_YOKE_MAX == 1.50
    assert E.Yoke_LIMIT_E18 == 1.45 < CHK.B_YOKE_MAX
    assert CHK.COGGING_MAX_PCT == 5.0


def test_generated_script_contains_hs2_and_frozen_rotor():
    # 生成的 M1 脚本须把新槽深写进 SLOT_PTS、并保持转子侧参数
    p = Path(E.BUILD_SCRIPT)
    if not p.exists():
        pytest.skip("未生成真机脚本（--gen 未跑）")
    text = p.read_text(encoding="utf-8")
    assert "SLOT_PTS" in text
    assert "61.35" in text  # Hs2=14.85 ⇒ 槽底 x4 = 46.5 + 14.85
    assert "(61.35, 0)" in text  # Hs2=14.85 ⇒ 槽底 x4 = 46.5 + 14.85
    assert "(59.6, -1.75)" in text  # Rs=1.75 相切点随槽深下移
    assert "5611.117036" in text  # 转子铁芯面积与 E17 逐位一致（转子侧零动）
    assert "195.782091" in text  # E70 口径 v2：气隙环吃满整气隙，面积逐位一致
    assert "CPS = 7" in text
