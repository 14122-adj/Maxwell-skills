"""E17 降匝预筛的口径测试（2026-12-09 追加）—— 不依赖 Maxwell。

钉死三点：
1. BEMF∝N_ph 用仓库自带 turns_backcalc，N_ph=16·cps，不新造公式；
2. E16 真机 BEMF 反推 cps 7 是窗内唯一整数解（6 低 / 8 高）；
3. 拒绝编造证据：脚本 honesty 字段必须声明"I3 未做 cps 对照"的引用更正。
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


S = _load("e17_cps", "e17_cps_prescreen.py")
CHK = _load("ipm_m2_check_e17", "projects/IPM_8p48s/ipm_m2_check.py")


def _run():
    S.main([])
    p = ROOT / "projects" / "results" / "ipm8p48s" / \
        "e17_cps_prescreen_2026-12-09.json"
    return json.loads(p.read_text(encoding="utf-8"))


def test_turns_backcalc_uses_coils_per_phase_16():
    assert CHK.COILS_PER_PHASE == 16
    r = CHK.turns_backcalc(151.13824817839426, cps_model=8)
    assert r["turns_per_phase_model"] == 128
    assert r["bemf_per_turn_v"] == pytest.approx(1.180768, abs=1e-5)


def test_cps7_is_unique_feasible_integer():
    d = _run()
    assert d["feasible_cps"] == [7]
    assert d["chosen_cps"] == 7
    by_cps = {row["cps"]: row for row in d["table"]}
    assert by_cps[6]["bemf_est_v"] < CHK.BEMF_RANGE[0]   # 113.35 低
    assert by_cps[7]["bemf_est_v"] == pytest.approx(132.246, abs=0.01)
    assert CHK.BEMF_RANGE[0] < by_cps[7]["bemf_est_v"] < CHK.BEMF_RANGE[1]
    assert by_cps[8]["bemf_est_v"] > CHK.BEMF_RANGE[1]   # 151.14 高


def test_bemf_from_e16_real_not_fabricated():
    d = _run()
    check = ROOT / "projects" / "results" / "ipm8p48s" / \
        "g4_bg_dual_t096a074_check_2026-12-09.json"
    real = json.loads(check.read_text(encoding="utf-8"))
    assert d["evidence"]["E16_BEMF_v"] == real["bemf"]["phase_rms_mean"]
    assert d["evidence"]["E16_Bg_T"] == real["flux_density"]["gap"]["b_max"]


def test_bg_estimate_flagged_as_assumption():
    d = _run()
    assert "待验证" in d["bg_estimate"]["assumption"]
    assert d["chosen_cps"] == 7  # 不因 Bg 未验证而改判


def test_honesty_corrects_i3_overclaim():
    d = _run()
    assert "I3" in d["honesty"]
    assert "过度引用" in d["honesty"]
    assert "真机" in d["honesty"]


def test_criteria_unchanged():
    assert CHK.BEMF_RANGE == (118.0, 145.0)
    assert CHK.BG_RANGE == (0.70, 0.90)
