"""E19 Bg/BEMF 解析模型三点真机重标定口径测试 — 纯解析，不依赖 Maxwell。

钉死七点：
1. 三点真机来源（Bg/BEMF 数值逐位来自既有 401 点证据 JSON/账本，不用解析值填 FEA）；
2. Bg 单点校准 K_old 在三点均高估 >3%，重标定 K_LS 使最大误差 <1%（E19 验收口径）；
3. K_LS 是过原点最小二乘闭式解 Σ(raw·bg)/Σ(raw²)，可被独立复算逐位对齐；
4. BEMF 极弧 ratio 真机两点插值（R90/R74），E17 arc=0.82 独立点外推误差 <2%；
5. 槽型轴解耦声明存在：铁磁阻代理 +8.90% 被真机 +0.0249% 证伪，不再外推；
6. 冻结资产零改动：spm_sizing_calc.py 在 guard 白名单内，本模块不 import/不改它；
7. 判据常量（<1% / <2%）独立可查，verdict=PASS 且 no_fea=True 如实标注。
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


E = _load("e19_recalib", "e19_bg_model_recalib.py")
GUARD = _load("guard_e19", "skills/motorcad_bridge/guard.py")


def test_three_real_points_traceable():
    pts = E.EMBEDDED_POINTS
    assert [p["t"] for p in pts] == [0.65, 0.81, 0.96]
    assert pts[0]["bg"] == pytest.approx(0.6039674101973321, abs=1e-12)
    assert pts[0]["bemf"] == pytest.approx(135.02278196738624, abs=1e-9)
    assert pts[1]["bg"] == pytest.approx(0.6785243132393357, abs=1e-12)
    assert pts[1]["bemf"] == pytest.approx(151.41484128763523, abs=1e-9)
    assert pts[2]["bg"] == pytest.approx(0.7313299075336496, abs=1e-12)
    assert pts[2]["bemf"] == pytest.approx(151.13824817839426, abs=1e-9)
    assert [p["arc"] for p in pts] == [0.90, 0.90, 0.74]
    assert all(p["cps"] == 8 for p in pts)
    # 每一真机点都带证据文件溯源
    assert all(p["src"].endswith(".json") for p in pts)


def test_old_single_point_calibration_overestimates_all():
    for p in E.EMBEDDED_POINTS:
        old = E.bg_raw(p["t"]) * E.K_OLD
        err = (old / p["bg"] - 1) * 100
        assert err > 3.0, (p["t"], err)


def test_k_least_squares_is_closed_form():
    pts = E.EMBEDDED_POINTS
    num = sum(E.bg_raw(p["t"]) * p["bg"] for p in pts)
    den = sum(E.bg_raw(p["t"]) ** 2 for p in pts)
    assert E.fit_k(pts) == pytest.approx(num / den, abs=1e-12)
    k = E.fit_k(pts)
    assert k == pytest.approx(1.031885, abs=1e-5)
    assert k < E.K_OLD
    assert E.K_OLD == pytest.approx(1.067146, abs=1e-5)


def test_bg_new_max_error_under_one_percent():
    k = E.fit_k(E.EMBEDDED_POINTS)
    errs = [(E.bg_raw(p["t"]) * k / p["bg"] - 1) * 100
            for p in E.EMBEDDED_POINTS]
    assert max(abs(x) for x in errs) < E.BG_ERR_TARGET_PCT
    assert max(abs(x) for x in errs) == pytest.approx(0.530, abs=0.01)


def test_bemf_ratio_two_point_interpolation_and_holdout():
    pts = E.EMBEDDED_POINTS
    r90, r74 = E.fit_ratio(pts)
    assert r90 == pytest.approx(223.356435, abs=1e-5)
    assert r74 == pytest.approx(206.662201, abs=1e-5)
    assert E.ratio_model(0.74, r90, r74) == pytest.approx(r74, abs=1e-12)
    assert E.ratio_model(0.90, r90, r74) == pytest.approx(r90, abs=1e-12)
    # 端点钳位
    assert E.ratio_model(0.60, r90, r74) == pytest.approx(r74, abs=1e-12)
    assert E.ratio_model(0.95, r90, r74) == pytest.approx(r90, abs=1e-12)
    h = E.E17_HOLD_OUT
    r_real = (h["bemf"] * E.CPS_MODEL / h["cps"]) / h["bg"]
    err = (E.ratio_model(h["arc"], r90, r74) / r_real - 1) * 100
    assert abs(err) < E.ARC_ERR_TARGET_PCT
    assert abs(err) == pytest.approx(0.653, abs=0.01)


def test_bemf_full_model_holds_cps_scaling():
    pts = E.EMBEDDED_POINTS
    k = E.fit_k(pts)
    r90, r74 = E.fit_ratio(pts)
    for p in pts:
        pred = E.bemf_model(p["t"], p["arc"], p["cps"], k, r90, r74)
        assert abs(pred / p["bemf"] - 1) * 100 < E.ARC_ERR_TARGET_PCT
    # BEMF ∝ cps 严格线性（ratio/Bg 与 cps 无关）
    a = E.bemf_model(0.96, 0.82, 7, k, r90, r74)
    b = E.bemf_model(0.96, 0.82, 8, k, r90, r74)
    assert b / a == pytest.approx(8.0 / 7.0, abs=1e-12)


def test_slot_axis_decoupling_declared():
    assert E.SLOT_AXIS_NOTE
    assert "解耦" in E.SLOT_AXIS_NOTE
    assert "铁磁阻代理" in E.SLOT_AXIS_NOTE
    assert "0.0249%" in E.SLOT_AXIS_NOTE
    assert "8.90%" in E.SLOT_AXIS_NOTE
    # bg_model 签名只吃 t 与 k，不接受槽深/肩高
    import inspect
    params = list(inspect.signature(E.bg_model).parameters)
    assert params == ["t", "k"]


def test_frozen_sizing_calc_untouched_and_not_imported():
    payload = json.loads((ROOT / "skills/motorcad_bridge/guard_baseline.json").read_text(
        encoding="utf-8"))
    assert "projects/IPM_8p48s/spm_sizing_calc.py" in payload["files"]
    ok, problems = GUARD.verify(GUARD.BASELINE_PATH)
    assert ok, "冻结资产被改动: " + "\n".join(problems)
    # 本模块源码不得引用冻结的 spm_sizing_calc
    src = (ROOT / "e19_bg_model_recalib.py").read_text(encoding="utf-8")
    assert "import spm_sizing_calc" not in src


def test_recalibration_json_pass_and_no_fea():
    out = E.recalibrate()
    assert out["verdict"] == "PASS"
    assert out["no_fea"] is True
    assert out["slot_axis_decoupling"]["declared"] is True
    assert out["slot_axis_decoupling"]["iron_reluctance_proxy_rejected"] is True
    a = out["accuracy"]
    assert a["bg_max_abs_err_new_pct"] < 1.0
    assert a["bg_max_abs_err_old_pct"] > 3.0
    assert a["bemf_max_abs_err_pct"] < 2.0
    assert a["hold_out_ratio_abs_err_pct"] < 2.0
    assert a["hold_out_bemf_abs_err_pct"] < 2.0
    assert "assumption=待验证" in out["scope_note"]
