"""E33 护栏 —— Imax 预判接入 auto_design 收敛本体（零 AEDT）。

验收口径
--------
- 把 E25 反推 Imax 纳入候选生成（电流轴），Imax 由冻结函数反推非手选；
- 默认关逐字不变、6 组 build SHA 不变、判据未改、冻结资产零改动；
- 判据仍取真机 T_avg/pp，Imax 只作候选生成不填 FEA 真值。
"""
from __future__ import annotations

import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import auto_design as ad  # noqa: E402
import e25_imax_target as e25  # noqa: E402
import e33_imax_converge as e33  # noqa: E402
import run_motor  # noqa: E402
from tests.test_run_motor import LOCKED_BUILD_SHA, GROUP_OVERRIDES, _v  # noqa: E402


def test_target_imax_from_evidence_not_handpicked():
    t = e33.target_imax_objective()
    assert t["verdict"] == "PASS"
    assert t["target_imax_a"] == 13.545548
    assert abs(t["bemf_v"] - 136.9481897542156) < 1e-9
    assert t["method"].startswith("ipm_m3_load.imax_from_bemf")
    assert t["err_pct"] < 1e-4


def test_target_imax_uses_frozen_function(monkeypatch):
    ipm_dir = os.path.join(ROOT, "projects", "IPM_8p48s")
    if ipm_dir not in sys.path:
        sys.path.insert(0, ipm_dir)
    import ipm_m3_load as m3
    sentinel = 77.432109
    monkeypatch.setattr(m3, "imax_from_bemf", lambda e: sentinel)
    got = ad.e21_target_imax()
    assert got["imax_a"] == round(sentinel, 6)


def test_current_axis_candidates_all_frozen_and_unclamped():
    pool = e33.current_axis_pool()
    assert pool["n"] >= 3
    assert pool["all_from_frozen_function"] is True
    assert pool["all_unclamped"] is True
    assert "待验证" in pool["assumption"]
    for c in pool["candidates"]:
        assert c["imax_a"] == round(ad.imax_prediction(
            c["pm_t"], c["cps"], c["pole_arc"])["imax_a"], 6)
        assert c["clamped"] is False
        assert c["magnetic_verdict"] in ("WORTH_FEA", "SKIP_FEA")
        assert c["bg_pred"] > 0 and c["bemf_pred"] > 0


def test_candidates_sorted_by_imax_error():
    cands = ad.current_axis_candidates()
    errs = [c["imax_err_pct"] for c in cands]
    assert errs == sorted(errs)


def test_default_off_byte_identical_and_hook_off():
    off = ad.converge(start_tpm=0.50, cps=8, arc=0.90)
    assert off["status"] == "CONVERGED"
    assert off["converged_design"]["pm_t"] == 0.65
    assert all("current_axis" not in s for s in off["steps"])
    assert off["response_surface"]["current_axis_hook"]["enabled"] is False


def test_axis_on_each_step_has_field_and_same_hit():
    off = ad.converge(start_tpm=0.50, cps=8, arc=0.90)
    on = ad.converge(start_tpm=0.50, cps=8, arc=0.90, current_axis=True)
    assert all("current_axis" in s for s in on["steps"])
    assert on["response_surface"]["current_axis_hook"]["enabled"] is True
    for s in on["steps"]:
        ca = s["current_axis"]
        assert ca["target_imax_a"] == 13.545548
        assert ca["n_candidates"] >= 3
        assert "判据仍取真机" in ca["note"]
    # 判据不变：同一收敛设计
    assert off["converged_design"]["case"] == on["converged_design"]["case"]
    assert off["converged_design"]["t_avg"] == on["converged_design"]["t_avg"]


def test_current_axis_changes_landing_in_narrow_band():
    nb = e33.convergence_impact()["narrow_band"]
    assert nb["off_status"] == "NOT_CONVERGED"
    assert nb["on_status"] == "NOT_CONVERGED"
    assert nb["off_steps"] == 12
    assert nb["on_steps"] < nb["off_steps"]
    assert nb["current_axis_changes_landing"] is True
    assert 0.65 < min(x for x in nb["on_landings"] if x is not None) < 0.90


def test_criteria_unchanged_not_imax_as_hit():
    """hit 判定只看 T_avg/pp；电流轴开/关不改变 in_target 结果。"""
    p = dict(t_avg=25.1, pp_pct=3.2)
    assert ad.in_target(p) is True
    assert ad.in_target(dict(t_avg=25.9, pp_pct=3.2)) is False
    assert ad.in_target(dict(t_avg=25.1, pp_pct=12.0)) is False
    ci = e33.convergence_impact()
    assert "T_avg/pp" in ci["criteria_note"]


def test_six_group_build_sha_unchanged():
    rep = e33.six_group_sha()
    assert len(rep) == len(LOCKED_BUILD_SHA)
    assert all(v["match"] is True for v in rep.values())


def test_report_verdict_pass_and_frozen_assets():
    rep = e33.build_report()
    assert rep["verdict"] == "PASS"
    assert rep["frozen_assets"]["ipm_m3_load"].endswith("零改动")
    assert "未 --freeze" in rep["frozen_assets"]["guard"]
    assert rep["convergence_impact"]["off_default_clean"] is True
    assert rep["convergence_impact"]["same_converged_design"] is True
    assert all(v["match"] for v in rep["six_group_sha"].values())
