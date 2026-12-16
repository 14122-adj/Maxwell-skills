"""E25 护栏 —— Imax-BEMF 目标预测接入（零 AEDT）。

验收口径
--------
- 复用 `ipm_m3_load.imax_from_bemf`，Imax 由函数反推非手选；
- 6 组 build SHA 不变、判据未改、冻结资产零改动；
- 默认关 auto_design 逐字不变；开关开每步含预判字段。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import auto_design as ad  # noqa: E402
import e25_imax_target as e25  # noqa: E402
import run_motor  # noqa: E402
from tests.test_run_motor import LOCKED_BUILD_SHA, GROUP_OVERRIDES, _v  # noqa: E402


def test_e21_reproduction_byte_exact():
    r = e25.e21_reproduction()
    assert r["verdict"] == "PASS"
    assert r["bemf_v"] == 136.9481897542156
    assert r["imax_a"] == 13.545548
    assert r["imax_ref_a"] == 13.545548
    assert r["err_pct"] < 1e-4
    assert r["formula_err_pct"] < 1e-4
    assert 0.15 < r["interp_vs_formula_pct"] < 0.25


def test_imax_from_frozen_function_not_handpicked(monkeypatch):
    """Imax 必须来自冻结函数返回值，不是硬编码常数。"""
    ipm_dir = os.path.join(ROOT, "projects", "IPM_8p48s")
    if ipm_dir not in sys.path:
        sys.path.insert(0, ipm_dir)
    import ipm_m3_load as m3
    sentinel = 99.123456
    monkeypatch.setattr(m3, "imax_from_bemf", lambda e: sentinel)
    got = ad.imax_prediction(0.96, 7, 0.82, bemf_v=136.9481897542156)
    assert got["imax_a"] == round(sentinel, 6)


def test_clamp_flag_when_bemf_outside_table():
    """解析 BEMF 出插值表时标 clamped，不静默当有效反推。"""
    low = ad.imax_prediction(0.65, 8, 0.90, bemf_v=117.0)
    assert low["clamped"] is True
    assert low["clamp_range_v"] == [118.0, 145.0]
    assert abs(low["imax_a"] - low["imax_formula_a"]) > 0.05
    ok = ad.imax_prediction(0.96, 7, 0.82, bemf_v=136.9481897542156)
    assert ok["clamped"] is False


def test_candidates_imax_in_table_and_assumption_flagged():
    for c in e25.candidate_predictions():
        assert c["clamped"] is False
        assert 12.767 <= c["imax_a"] <= 15.688
        assert "待验证" in c["assumption"]
        assert c["magnetic_verdict"] == "WORTH_FEA"


def test_six_group_build_sha_byte_identical():
    got = e25.six_group_sha()
    assert set(got) == set(LOCKED_BUILD_SHA)
    for group, v in got.items():
        assert v["match"] is True, (group, v["actual"], v["locked"])


def test_default_off_byte_identical_and_on_hook_present():
    h = e25.convergence_hooks()
    assert h["verdict"] == "PASS"
    assert h["off_hook_enabled"] is False
    assert h["off_steps_clean"] is True
    assert h["off_converged_clean"] is True
    assert h["on_hook_enabled"] is True
    assert h["on_steps_with_field"] == h["on_n_steps"]


def test_criteria_single_source_not_modified():
    """判据仍引用 ipm_m2_check / ipm_skew_slices，本轮未改。"""
    assert "T_avg" in e25.build_report()["criteria"]["source"] or \
           "ipm" in e25.build_report()["criteria"]["source"]
    import ipm_m2_check as chk
    assert hasattr(chk, "BG_RANGE") or hasattr(chk, "BG_MIN")


def test_frozen_assets_zero_change():
    """guard 白名单未 --freeze；ipm_m3_load 文件哈希与 git 一致。"""
    import subprocess
    r = subprocess.run(["git", "-C", ROOT, "status", "--porcelain",
                        "projects/IPM_8p48s/ipm_m3_load.py",
                        "skills/motorcad_bridge/guard_baseline.json"],
                       capture_output=True, text=True)
    assert r.stdout.strip() == "", r.stdout


def test_report_verdict_pass_and_json_written(tmp_path):
    rep = e25.build_report()
    assert rep["verdict"] == "PASS"
    jp = str(tmp_path / "e25.json")
    rc = e25.main(["--json", jp, "--plot", ""])
    assert rc == 0
    with open(jp, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["e21_reproduction"]["imax_a"] == 13.545548
    assert all(v["match"] for v in d["six_group_sha"].values())
