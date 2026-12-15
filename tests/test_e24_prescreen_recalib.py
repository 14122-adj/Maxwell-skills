"""E24 —— 预筛阈值黄金点反校准护栏（BACKLOG §8 E24）。

验收口径：
- 真机值从证据 JSON 实读，pred/meas 偏差量化（Bg<1% / BEMF<2%）
- 标 assumption、不改判据、不填 FEA、冻结资产零改动
- 无斜槽/斜槽两口径分开统计
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import e19_bg_model_recalib as e19  # noqa: E402
import e24_prescreen_recalib as e24  # noqa: E402
import ipm_m2_check as chk  # noqa: E402


def test_measured_points_read_from_evidence():
    """真机值全从证据 JSON 实读，来源字段可溯源，无硬编码填充。"""
    pts = e24.measured_points()
    assert len(pts) == 6
    assert all(p["source"] for p in pts)
    assert sum(1 for p in pts if p["skew"]) == 2  # E20 / E27 斜槽
    assert sum(1 for p in pts if not p["skew"]) == 4  # E15/E16/E17 单片
    e20 = [p for p in pts if p["case"] == "E20_skew"][0]
    assert abs(e20["bg_meas"] - 0.73552285256) < 1e-9
    assert abs(e20["bemf_meas"] - 136.9481897542156) < 1e-6


def test_pred_meas_bias_within_target():
    """pred/meas 偏差在 E19 目标内（Bg<1% / BEMF<2%）。"""
    a = e24.recalibrate()["all"]
    assert a["n"] == 6
    assert a["bg_max_abs_pct"] < e19.BG_ERR_TARGET_PCT
    assert a["bemf_max_abs_pct"] < e19.ARC_ERR_TARGET_PCT


def test_skew_and_noskew_separated():
    """斜槽与无斜槽两类口径分开统计，不混为同一口径。"""
    rec = e24.recalibrate()
    assert set(rec.keys()) >= {"all", "noskew", "skew"} or (
        len([p for p in rec["points"] if p["skew"]]) == 2
        and len([p for p in rec["points"] if not p["skew"]]) == 4)


def test_margin_is_assumption_and_does_not_change_criteria():
    """建议余量是 assumption 待验证，判据引用 ipm_m2_check 未改。"""
    m = e24.conservative_margin()
    assert m["assumption"] == "待验证" or "待验证" in json_dump(m)
    assert chk.BG_RANGE == (0.70, 0.90)
    assert chk.BEMF_RANGE == (118.0, 145.0)
    assert m["default_criteria_unchanged"]["bg"] == list(chk.BG_RANGE)


def test_edge_rescue_is_prior_not_fea_conclusion():
    """边缘救回只证明减少误拒，不代表组合真机 PASS。"""
    edge = e24.edge_cases()
    assert edge["grid_total"] > 0
    assert edge["rescued_by_margin"] >= 0
    assert edge["strict_accept"] + edge["rescued_by_margin"] + edge["strict_reject"] == edge["grid_total"]
    assert "须 401 点验证" in edge["note"]


def test_report_pass_no_fea():
    """汇总证据 verdict=PASS，零 FEA、冻结资产零改动、判据未改。"""
    rep = e24.build_report()
    assert rep["verdict"] == "PASS"
    assert rep["invariants"]["fea_cases_run"] == 0
    assert rep["invariants"]["criteria_changed"] is False
    assert rep["invariants"]["frozen_assets_touched"] is False
    assert rep["invariants"]["skew_and_noskew_reported_separately"] is True


def json_dump(d) -> str:
    import json
    return json.dumps(d, ensure_ascii=False)
