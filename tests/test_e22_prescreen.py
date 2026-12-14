"""E22 —— E19 系数接入解析预筛链的护栏测试（BACKLOG §8 E22）。

验收口径：
- 6 组参数脚本 build SHA 逐位不变（默认行为不变）
- E19 三点误差 <1% / ratio <2% 在新链路复现
- 判据引用 ipm_m2_check 未改、冻结资产零改动
- 磁路预筛开关默认关、开启时窗外组合 MAG_SKIPPED 不生成脚本
"""
from __future__ import annotations

import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
_IPM = os.path.join(ROOT, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import e19_bg_model_recalib as e19  # noqa: E402
import e22_prescreen as e22  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import run_motor  # noqa: E402
import sweep_motor  # noqa: E402
import auto_design  # noqa: E402
from tests.test_run_motor import LOCKED_BUILD_SHA, GROUP_OVERRIDES  # noqa: E402


def test_single_source_coefficients():
    """系数从 E19 单一真源取，不硬编码第二份。"""
    coef = e22.coefficients()
    assert abs(coef["k"] - 1.031885) < 1e-5
    assert abs(coef["k_old"] - 1.067146) < 1e-5
    assert abs(coef["r90"] - 223.356435) < 1e-4
    assert abs(coef["r74"] - 206.662201) < 1e-4
    # 与 e19 直接调用逐位一致
    pts, _ = e19.load_points()
    assert coef["k"] == e19.fit_k(pts)
    r90, r74 = e19.fit_ratio(pts)
    assert (coef["r90"], coef["r74"]) == (r90, r74)


def test_e19_chain_accuracy_reproduced():
    """新链路复现 E19 三点误差 <1% / ratio <2% / BEMF <2%。"""
    rep = e22.verify_e19_chain()
    a = rep["accuracy"]
    assert a["bg_max_abs_err_new_pct"] < e19.BG_ERR_TARGET_PCT  # 0.530%
    assert a["bg_max_abs_err_old_pct"] > 3.0  # 旧 K 高估 >3%
    assert a["bemf_max_abs_err_pct"] < e19.ARC_ERR_TARGET_PCT
    assert a["hold_out_ratio_abs_err_pct"] < e19.ARC_ERR_TARGET_PCT
    assert a["hold_out_bemf_abs_err_pct"] < e19.ARC_ERR_TARGET_PCT
    assert rep["verdict"] == "PASS"


def test_criteria_referenced_not_copied():
    """预筛判据直接引用 ipm_m2_check，未复制数字、未改判据。"""
    g = e22.prescreen(0.96, 7, 0.82)
    assert g["bg_window"] == list(chk.BG_RANGE)
    assert g["bemf_window"] == list(chk.BEMF_RANGE)
    assert chk.BG_RANGE == (0.70, 0.90)
    assert chk.BEMF_RANGE == (118.0, 145.0)


def test_golden_point_worth_fea_stale_rejected():
    """黄金点值得送 FEA；旧 K 单点会把出窗组合误判（接入价值证明）。"""
    integ = e22.integration_check()
    assert integ["golden_worth_fea"] is True
    assert integ["golden"]["bg_pass"] and integ["golden"]["bemf_pass"]
    assert integ["stale_rejected"] is True
    assert integ["old_calibration_bias"]["k_old_over_k_new"] > 1.03


def test_prescreen_verdict_semantics():
    """verdict 是解析先验：feasible 与双判据一致，附 caveat 非 FEA 结论。"""
    g = e22.prescreen(0.96, 7, 0.82)
    assert g["verdict"] == "WORTH_FEA"
    assert g["feasible"] == (g["bg_pass"] and g["bemf_pass"])
    assert "非 FEA" in g["caveat"]
    # 明显出窗点：t 太小 Bg 必然 <0.70
    bad = e22.prescreen(0.30, 7, 0.82)
    assert bad["feasible"] is False
    assert bad["verdict"] == "SKIP_FEA"


def test_default_sweep_behavior_unchanged():
    """默认 sweep 行为不变：8 组合全 GENERATED，无 magnetic_prescreen 字段。"""
    rows = sweep_motor.sweep([0.50, 0.65], [8, 10], [0.85, 0.90],
                             "t22default", do_run=False)
    assert len(rows) == 8
    assert all(r["status"] == "GENERATED" for r in rows)
    assert all("magnetic_prescreen" not in r for r in rows)


def test_sweep_magnetic_prescreen_skips_out_of_window():
    """开启磁路预筛：t=0.30 组合 Bg 出窗被 MAG_SKIPPED，不生成脚本。"""
    rows = sweep_motor.sweep([0.30], [7], [0.82], "t22mag",
                             do_run=False, magnetic_prescreen=True)
    assert len(rows) == 1
    assert rows[0]["status"] == "MAG_SKIPPED"
    assert rows[0]["script"] is None
    assert "Bg 出窗" in rows[0]["failures"]
    s = sweep_motor.summarize(rows)
    assert s["magnetic_skipped"] == 1
    assert s["effective_case_rate"] == 0.0


def test_default_build_sha_unchanged_after_hook():
    """6 组参数脚本 build SHA 逐位不变（sweep/auto_design 改动未触及 generate）。"""
    from tests.test_run_motor import _v

    for group, overrides in GROUP_OVERRIDES.items():
        v = _v(**overrides)
        v["case"] = "guard_" + group  # 与 LOCKED_BUILD_SHA 基准同源命名
        cfg = run_motor.build_config(v)
        geom = run_motor.validate_geometry(cfg, v)
        ev = run_motor.generate(cfg, v, geom)
        with open(ev["outputs"]["script"], encoding="utf-8") as fh:
            digest = hashlib.sha256(fh.read().encode("utf-8")).hexdigest()
        assert digest == LOCKED_BUILD_SHA[group], group


def test_auto_design_default_unchanged_and_hook_default_off():
    """auto_design 默认收敛行为不变，magnetic_prescreen_hook 默认 disabled。"""
    res = auto_design.converge(0.50, 8, 0.90, 25.0, 0.5, 10.0)
    assert res["status"] in ("CONVERGED", "NOT_CONVERGED")
    hook = res["response_surface"]["magnetic_prescreen_hook"]
    assert hook["enabled"] is False
    assert all("magnetic_prescreen" not in s for s in res["steps"])


def test_auto_design_hook_records_prescreen_when_on():
    """开启 hook：每步记录解析预筛，但收敛判据与默认一致。"""
    res = auto_design.converge(0.65, 8, 0.90, 25.0, 0.5, 10.0,
                               magnetic_prescreen=True)
    assert res["response_surface"]["magnetic_prescreen_hook"]["enabled"] is True
    assert res["steps"]
    assert all("magnetic_prescreen" in s for s in res["steps"])
    assert all("verdict" in s["magnetic_prescreen"] for s in res["steps"])


def test_build_report_pass_no_fea():
    """汇总证据 verdict=PASS，纯解析零 FEA，冻结资产零改动标注。"""
    rep = e22.build_report()
    assert rep["verdict"] == "PASS"
    assert rep["design"]["frozen_assets_touched"] is False
    assert rep["design"]["criteria_changed"] is False
    assert rep["design"]["default_behavior_unchanged"] is True
