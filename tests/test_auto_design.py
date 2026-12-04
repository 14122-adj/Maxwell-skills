"""auto_design.py 护栏测试 —— BACKLOG B5 自动设计闭环。

验收口径：无人介入下从初始点收敛到目标区间，全程有 JSON 证据。
诚实口径：只用已验证 FEA 证据，不外推当收敛、不编造数据。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import auto_design  # noqa: E402


def test_load_evidence_only_verified_ascheme():
    pts = auto_design.load_evidence()
    assert len(pts) >= 5
    for p in pts:
        assert p["case"].endswith("_ascheme")
        assert os.path.isfile(os.path.join(ROOT, p["path"]))
        assert 20 < p["t_avg"] < 30
        assert p["pp_pct"] <= 10.0


def test_in_target_and_pp_limit():
    p = dict(t_avg=25.1, pp_pct=3.2)
    assert auto_design.in_target(p)
    assert not auto_design.in_target(dict(t_avg=25.9, pp_pct=3.2))
    assert not auto_design.in_target(dict(t_avg=25.1, pp_pct=12.0))


def test_nearest_honors_cps_as_hard_constraint():
    pts = auto_design.load_evidence()
    n8 = auto_design.nearest(0.50, 8, 0.90, pts)
    n10 = auto_design.nearest(0.50, 10, 0.90, pts)
    assert n8["cps"] == 8
    assert n10["cps"] == 10


def test_converge_cps8_to_frozen_baseline():
    res = auto_design.converge(start_tpm=0.50, cps=8, arc=0.90)
    assert res["status"] == "CONVERGED"
    assert res["steps"][0]["status"] == "CONVERGED"  # 1 步即收敛
    c = res["converged_design"]
    assert c["pm_t"] == 0.65
    assert c["cps"] == 8
    assert abs(c["t_avg"] - 25.0) <= 0.5
    assert c["pp_pct"] <= 10.0
    assert res["response_surface"]["n_points"] >= 5
    assert res["response_surface"]["dT_dpm_t"] is not None


def test_converge_cps10():
    res = auto_design.converge(start_tpm=0.50, cps=10, arc=0.90)
    assert res["status"] == "CONVERGED"
    assert res["converged_design"]["cps"] == 10
    assert abs(res["converged_design"]["t_avg"] - 25.0) <= 0.5


def test_unreachable_target_stalls_without_fabrication():
    res = auto_design.converge(start_tpm=0.50, cps=8, arc=0.90,
                               target=30.0, tol=0.1)
    assert res["status"] == "NOT_CONVERGED"
    assert res["converged_design"] is None
    assert res["steps"][-1]["status"] == "STALLED"
    assert all(s["within_verified_domain"] for s in res["steps"])


def test_no_evidence_returns_blocked(monkeypatch, tmp_path):
    monkeypatch.setattr(auto_design, "RESULTS", str(tmp_path))
    res = auto_design.converge()
    assert res["status"] == "BLOCKED"
    assert "拒绝编造" in res["reason"]


def test_main_writes_json_evidence(tmp_path):
    jp = str(tmp_path / "ad.json")
    rc = auto_design.main(["--json", jp])
    assert rc == 0
    with open(jp, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["status"] == "CONVERGED"
    assert d["steps"] and d["evidence_pool"]
    assert d["entry"] == "auto_design.py"
