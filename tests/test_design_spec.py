# -*- coding: utf-8 -*-
"""E26 反向设计 —— 护栏测试。

验收口径：默认只搜置信域、E21 金标准点必须可复现、Top 候选必须全部过
不确定度带判据、Pareto 前沿必须非支配、FEA 计划必须给出可复制命令。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import design_spec as ds  # noqa: E402
import motor_kernel as mk  # noqa: E402


@pytest.fixture(scope="module")
def default_out():
    return ds.build(ds.Spec(top_n=10, plan_n=3))


def test_default_build_pass_and_counts(default_out):
    assert default_out["verdict"] == "PASS"
    g = default_out["grid"]
    assert g["n_total"] > 1000
    assert g["n_feasible"] > 0
    assert g["n_validated"] == g["n_feasible"]  # 默认只搜置信域
    assert g["explore"] is False


def test_e21_recovered_in_feasible_set(default_out):
    rec = default_out["e21_recovery"]
    assert rec["found"] is True
    assert rec["verdict"] == "PASS"
    assert rec["rank_robust"] <= 10
    assert abs(rec["errors_pct"]["bg_pct"]) < 1.0
    assert abs(rec["errors_pct"]["bemf_pct"]) < 2.0
    assert abs(rec["errors_pct"]["imax_pct"]) < 2.5
    assert abs(rec["errors_pct"]["torque_pct"]) < 3.0


def test_top_candidates_all_pass(default_out):
    assert len(default_out["top"]) == 10
    for r in default_out["top"]:
        assert r["verdict"] == "PASS"
        assert r["validated"] is True
        assert r["min_margin"] >= 0
        for c in r["checks"]:
            assert c["status"] == "PASS"


def test_top_obeys_guarded_windows(default_out):
    for r in default_out["top"]:
        assert mk.GUARD_BG[0] <= r["bg_t"] * (1 - mk.BG_REL_ERR)
        assert r["bg_t"] * (1 + mk.BG_REL_ERR) <= mk.GUARD_BG[1]
        assert mk.GUARD_BEMF[0] <= r["bemf_v"] * (1 - mk.BEMF_REL_ERR)
        assert r["bemf_v"] * (1 + mk.BEMF_REL_ERR) <= mk.GUARD_BEMF[1]


def test_pareto_is_nondominated(default_out):
    rows = default_out["pareto"]["rows"]
    assert rows
    for a in rows:
        for b in rows:
            if a is b:
                continue
            dominated = (b["eta"] >= a["eta"] and b["imax_a"] <= a["imax_a"]
                         and b["cogging_bound_nm"] <= a["cogging_bound_nm"]
                         and b["min_margin"] >= a["min_margin"]
                         and (b["eta"] > a["eta"] or b["imax_a"] < a["imax_a"]
                              or b["cogging_bound_nm"] < a["cogging_bound_nm"]
                              or b["min_margin"] > a["min_margin"]))
            assert not dominated, (a["design"], b["design"])


def test_fea_plan_starts_from_top_and_is_distinct(default_out):
    plan = default_out["fea_plan"]
    assert len(plan) == 3
    assert plan[0]["design"] == default_out["top"][0]["design"]
    keys = {(r["design"]["t_pm"], r["design"]["pole_arc"],
             r["design"]["cps"], r["design"]["skew_slot"]) for r in plan}
    assert len(keys) == 3


def test_fea_command_has_all_required_flags(default_out):
    cmd = default_out["top"][0]["fea_command"]
    for flag in ("spm_skew_slices.py", "--core-od", "--pole-arc", "--cps",
                 "--imax", "--skew", "--case", "--run"):
        assert flag in cmd


def test_explore_flags_extrapolation():
    out = ds.build(ds.Spec(explore=True, top_n=5, plan_n=2))
    assert out["verdict"] == "PASS"
    assert out["grid"]["explore"] is True
    assert any(not r["validated"] for r in out["top"])
    assert any("extrapolation" in r["flags"] for r in out["top"] if not r["validated"])


def test_objective_variants_change_order(default_out):
    preds = [mk.predict(mk.Design(r["design"]["t_pm"], r["design"]["pole_arc"],
                                  r["design"]["cps"], r["design"]["skew_slot"]))
             for r in default_out["points"]]
    eff = ds.rank(preds, "efficient")
    cur = ds.rank(preds, "current")
    quiet = ds.rank(preds, "quiet")
    assert eff[0].eta >= eff[-1].eta
    assert cur[0].imax_a <= cur[-1].imax_a
    assert quiet[0].cogging_bound_nm <= quiet[-1].cogging_bound_nm


def test_unknown_objective_raises(default_out):
    preds = [mk.predict(mk.Design(0.96, 0.82, 7, 0.75))]
    with pytest.raises(ValueError):
        ds.rank(preds, "nope")


def test_frange_includes_endpoints():
    assert ds._frange(0.65, 0.96, 0.01)[0] == 0.65
    assert ds._frange(0.65, 0.96, 0.01)[-1] == 0.96
    assert len(ds._frange(0.65, 0.96, 0.01)) == 32


def test_output_json_serializable(default_out):
    text = json.dumps(default_out, ensure_ascii=False)
    back = json.loads(text)
    assert back["verdict"] == "PASS"
    assert back["e21_recovery"]["found"] is True
    assert "points" in back and len(back["points"]) == back["grid"]["n_feasible"]
