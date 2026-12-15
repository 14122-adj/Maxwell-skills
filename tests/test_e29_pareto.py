#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E29 护栏测试：相关性矩阵真机溯源、小样本、E18 证伪、三目标 Pareto、与 E26 互补。

全部只读既有证据 JSON，零 AEDT；不碰判据、不碰冻结资产。
"""
from __future__ import annotations

import json
import math
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e29_pareto as e29  # noqa: E402
import motor_kernel as mk  # noqa: E402

RESULTS = e29.RESULTS


def _read(name):
    with open(os.path.join(RESULTS, name), encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def out():
    return e29.build()


@pytest.fixture(scope="module")
def pts_load():
    return e29.load_true_points()


# ---- 1. 真机溯源：每个 r 独立重算，且与 401 点证据数值一致 ----
def test_pearson_matches_recomputed_from_evidence(pts_load):
    pts, _ = pts_load
    core = [p for p in pts if not p["name"].startswith("E18")]
    assert len(core) == 6
    built = e29.correlation_matrix(pts)
    for cell in built["cells"]:
        xs = [p["design"][cell["param"]] for p in core]
        ys = [p["measured"][cell["target_key"]] for p in core]
        expect = e29._pearson(xs, ys)
        assert cell["r"] == pytest.approx(round(expect, 6), abs=1e-9)


def test_physical_sign_consistency(pts_load):
    """t_pm 对 Bg 强正、skew 对齿槽强负——与电机物理一致，防列错位。"""
    built = e29.correlation_matrix(pts_load[0])
    def get(p, t):
        return next(c["r"] for c in built["cells"]
                    if c["param"] == p and c["target"] == t)
    assert get("t_pm", "Bg") > 0.95
    assert get("skew_slot", "齿槽") < -0.90
    assert math.isfinite(get("cps", "BEMF"))


def test_all_points_have_fea_source(pts_load):
    pts, load = pts_load
    assert len(pts) == 7
    for p in pts:
        assert p["with_fea"] is True
        assert p["source"], "每个真机点必须带证据路径"
        for k in ("bg_t", "bemf_v", "cogging_nm", "b_tooth_t", "b_yoke_t"):
            assert k in p["measured"] and p["measured"][k] > 0
    assert len(load) == 3
    for r in load:
        assert 22.5 <= r["t_avg_nm"] <= 27.5
        assert r["imax_a"] > 0 and r["source"]


# ---- 2. 小样本与口径隔离 ----
def test_small_sample_and_tavg_isolated(pts_load):
    built = e29.correlation_matrix(pts_load[0])
    assert built["n_core_points"] == 6
    assert built["excluded_points"] == ["E18_hs1485"]
    assert all(c["n"] == 6 for c in built["cells"])
    assert "n≤7" in built["small_sample_note"]
    assert "不得当定量系数外推" in built["small_sample_note"]
    # T_avg 只在 3 个负载点，skew 恒定 → r=None 不编造
    assert built["n_load_points"] == 3
    assert all(c["n"] == 3 for c in built["t_avg_cells"])
    skew_cell = next(c for c in built["t_avg_cells"] if c["param"] == "skew_slot")
    assert skew_cell["r"] is None and skew_cell["defined"] is False


# ---- 3. E18 证伪护栏 ----
def test_e18_guardrail_from_evidence(out):
    g = out["e18_guardrail"]
    assert g["analytic_second_order_bound_pct"] == pytest.approx(8.9027, abs=0.01)
    assert g["measured_bg_delta_pct"] == pytest.approx(0.0249, abs=0.001)
    assert g["overestimate_x"] > 300
    assert g["first_order_carter_pct"] == 0.0
    assert g["verdict"] == "ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION"
    assert "不可定量外推" in g["guardrail"]
    assert g["prescreen_source"].endswith(".json")
    assert g["check_source"].endswith(".json")


# ---- 4. 三目标 Pareto 非支配正确（独立验算） ----
def _dominates_ref(a, b):
    ge = (a["bg_t"] >= b["bg_t"] and a["bemf_v"] <= b["bemf_v"]
          and a["cogging_nm"] <= b["cogging_nm"])
    gt = (a["bg_t"] > b["bg_t"] or a["bemf_v"] < b["bemf_v"]
          or a["cogging_nm"] < b["cogging_nm"])
    return ge and gt


def test_pareto_front_independently_verified(out, pts_load):
    pts, _ = pts_load
    measured = {p["name"]: p["measured"] for p in pts}
    f = out["pareto"]
    assert f["objectives"] == ["Bg↑", "BEMF↓", "齿槽↓"]
    assert f["n_points"] == 7 and f["n_front"] == 5
    for row in f["front"]:
        m = measured[row["name"]]
        assert any(_dominates_ref(measured[q], m)
                   for q in measured if q != row["name"]) is False
    for row in f["dominated"]:
        assert any(_dominates_ref(measured[q], measured[row["name"]])
                   for q in measured if q != row["name"]) is True
    # E17 双判据 PASS 但齿槽 FAIL，不应被支配（它是关键冲突点）
    assert any(r["name"] == "E17_t096a082c7" for r in f["front"])


def test_pareto_judge_windows_reference_kernel(out):
    w = out["pareto"]["judge_windows"]
    assert tuple(w["bg"]) == mk.BG_RANGE
    assert tuple(w["bemf"]) == mk.BEMF_RANGE
    assert w["cogging_max"] == mk.COGGING_MAX


# ---- 5. 权衡量化：真机差分，非解析外推 ----
def test_tradeoff_from_real_machine_diff(out):
    t = out["tradeoff"]
    sk = t["skew_lever"]
    assert sk["d_cogging_pct"] == pytest.approx(-68.246, abs=0.01)
    assert abs(sk["d_bg_pct"]) < 0.25
    assert abs(sk["d_bemf_pct"]) < 2.5
    assert "槽型轴" not in sk["design_change"]
    cost = t["e16_to_e17"]["cogging_cost_nm_per_1pct_bg"]
    assert cost is not None and math.isfinite(cost)
    assert t["load_scope"]["n"] == 3
    assert "不与空载 5 目标混列" in t["load_scope"]["note"]


# ---- 6. 与 E26 互补：复用不重算、排序不改 ----
def test_reuse_e26_complement_not_conflict(out):
    r = out["reuse_e26"]
    assert r["kernel_backtest"]["n_no_load"] == 6
    assert r["kernel_backtest"]["n_load"] == 3
    assert r["kernel_backtest"]["verdict"] == "PASS"
    assert r["feasible"]["n"] == 85
    assert r["feasible"]["distinct_cogging_bound"] == [0.650492259]
    assert r["feasible"]["distinct_cps"] == [7]
    assert r["feasible"]["distinct_skew"] == [0.75]
    assert r["e26_pareto"]["objectives"] == ["η↑", "Imax↓", "齿槽上界↓", "min_margin↑"]
    assert "互补不冲突" in r["complement_note"]
    assert "排序不改" in r["complement_note"]


def test_verdict_and_note(out):
    assert out["case"] == "E29_correlation_pareto"
    assert out["verdict"] == "PASS"
    assert all(c["status"] == "PASS" for c in out["checks"])
    assert "未跑新 AEDT" in out["note"]
    assert "未改判据" in out["note"]


def test_zero_fea_and_no_frozen_assets_touched():
    """源码只做 JSON 解析 + 画图，不 import 任何求解脚本、不写冻结文件。"""
    with open(os.path.join(_HERE, "e29_pareto.py"), encoding="utf-8") as fh:
        src = fh.read()
    for banned in ("import run_motor", "import sweep_motor", "import auto_design",
                   "import scripts", "from scripts", "Dispatch", "oDesign",
                   "InsertSetup", "SolveSetup"):
        assert banned not in src
