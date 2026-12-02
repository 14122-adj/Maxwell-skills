#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Track B 黄金回归 —— 双轨门禁的 B 轨（2026-11-29 新增）。

这是整个 Motor-CAD 接入工程的**安全阀**：任何改动若让老架构跑不出
25.0004 N·m / 四项 PASS，这里立即红。

设计要点
--------
1. **只读**：绝不重算覆盖 ``projects/results/ipm8p48s/spm_m3_skew_*.json``。
   冻结资产的哈希另行由 ``test_motorcad_bridge_guard.py`` 守护。
2. **快**：读已归档 JSON，单次毫秒级，可进每次 CI。
3. **独立判定**：``evaluate_four_criteria`` 与老模块 ``check_wave`` 是两套
   代码，这里交叉校验两者对同一基线给出一致结论 —— 防止判据漂移。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge.maxwell_validator import (  # noqa: E402
    GOLDEN,
    GOLDEN_CASE,
    GOLDEN_TOL_ABS,
    GOLDEN_TOL_REL_PCT,
    RESULTS_DIR,
    MaxwellValidator,
)
from skills.motorcad_bridge.models import (  # noqa: E402
    evaluate_four_criteria,
)

BASELINE_JSON = RESULTS_DIR / f"spm_m3_skew_{GOLDEN_CASE}.json"


@pytest.fixture(scope="module")
def validator() -> MaxwellValidator:
    return MaxwellValidator()


@pytest.fixture(scope="module")
def trackB(validator: MaxwellValidator):
    return validator.validate_trackB_golden()


# ────────────────────────────────────────────────────────────────────
#  存在性 / 可读性
# ────────────────────────────────────────────────────────────────────

def test_golden_baseline_json_exists():
    """冻结基线 JSON 必须在库中且可解析。"""
    assert BASELINE_JSON.is_file(), f"基线证据缺失: {BASELINE_JSON}"
    with open(BASELINE_JSON, encoding="utf-8") as fh:
        data = json.load(fh)
    assert data["case"] == GOLDEN_CASE
    assert "torque" in data


def test_golden_baseline_is_tracked_by_git():
    """基线证据必须是 git 跟踪文件（不是本地临时产物）。"""
    import subprocess

    rel = BASELINE_JSON.relative_to(REPO_ROOT).as_posix()
    proc = subprocess.run(
        ["git", "ls-files", "--error-unmatch", rel],
        cwd=str(REPO_ROOT), capture_output=True, text=True,
    )
    assert proc.returncode == 0, f"未被 git 跟踪: {rel}"


# ────────────────────────────────────────────────────────────────────
#  核心：数值与判据
# ────────────────────────────────────────────────────────────────────

def test_trackB_verdict_is_pass(trackB):
    """B 轨四项判据必须全 PASS。"""
    assert trackB.verdict == "PASS", (
        f"Track B 未通过: verdict={trackB.verdict} reason={trackB.reason} "
        f"checks={trackB.checks}"
    )
    assert all(c["status"] == "PASS" for c in trackB.checks)


def test_trackB_t_avg_matches_golden(trackB):
    """T_avg 与冻结值 25.0004 N·m 的偏差必须 ≤ ±0.1 N·m。"""
    assert trackB.t_avg_nm is not None
    delta = abs(trackB.t_avg_nm - GOLDEN["t_avg_nm"])
    assert delta <= GOLDEN_TOL_ABS, (
        f"T_avg={trackB.t_avg_nm} 偏离黄金值 {GOLDEN['t_avg_nm']} 达 {delta:.4f} "
        f"(上限 ±{GOLDEN_TOL_ABS})"
    )


@pytest.mark.parametrize(
    ("attr", "key"),
    [
        ("pp_pct", "pp_pct"),
        ("main_harmonic_pct", "main_harmonic_pct"),
        ("jump_pct", "jump_pct"),
    ],
)
def test_trackB_other_metrics_match_golden(trackB, attr, key):
    """峰峰 / 主谐波 / 跳变与冻结值的相对偏差必须 ≤ 0.1%。"""
    got = getattr(trackB, attr)
    want = GOLDEN[key]
    assert got is not None
    rel = abs(got - want) / abs(want) * 100.0
    assert rel <= GOLDEN_TOL_REL_PCT, (
        f"{attr}={got} 偏离黄金值 {want} 达 {rel:.4f}% (上限 {GOLDEN_TOL_REL_PCT}%)"
    )


def test_trackB_assert_golden_reports_no_problems(validator, trackB):
    """validator.assert_golden 必须返回空问题列表。"""
    problems = validator.assert_golden(trackB)
    assert problems == [], "黄金值校验报警: " + "; ".join(problems)


# ────────────────────────────────────────────────────────────────────
#  交叉校验：两套独立实现的判据必须一致
# ────────────────────────────────────────────────────────────────────

def test_independent_criteria_agrees_with_frozen_json():
    """本包 evaluate_four_criteria 与冻结 JSON 内老模块算出的 checks 一致。

    这是在守"判据不能漂移"：老模块写进 JSON 的 checks 是历史真值，
    本包的独立实现必须对同一组数值给出完全相同的 PASS/FAIL 序列。
    """
    with open(BASELINE_JSON, encoding="utf-8") as fh:
        frozen = json.load(fh)
    tq = frozen["torque"]

    frozen_status = [c["status"] for c in tq["checks"]]
    own = evaluate_four_criteria(
        tq["t_avg_nm"], tq["pp_pct"], tq["main_harmonic_pct"], tq["jump_max_pct"]
    )
    own_status = [c["status"] for c in own]

    assert own_status == frozen_status, (
        f"判据漂移！本包={own_status} 冻结={frozen_status}"
    )
    assert own_status == ["PASS"] * 4


def test_thresholds_match_frozen_module():
    """本包阈值常量必须与老模块 check_wave 的字面阈值一致。

    老模块的阈值硬编码在 ipm_skew_slices.check_wave 里。这里以源码
    文本做粗校验：若有人改了老模块判据，本测试立即红（提示同步）。
    """
    src = (REPO_ROOT / "projects" / "IPM_8p48s" / "ipm_skew_slices.py").read_text(
        encoding="utf-8", errors="replace"
    )
    # 老模块里的四个阈值字面量
    assert "22.5 <= tavg <= 27.5" in src, "T_avg 窗口与老模块不一致"
    assert "pp_pct <= 10.0" in src, "峰峰阈值与老模块不一致"
    assert "h_pct <= 5.0" in src, "主谐波阈值与老模块不一致"
    assert "j_pct <= 15.0" in src, "跳变阈值与老模块不一致"


# ────────────────────────────────────────────────────────────────────
#  只读性：跑完不得污染冻结资产
# ────────────────────────────────────────────────────────────────────

def test_trackB_does_not_modify_baseline_file(trackB):
    """跑完 Track B 后，基线 JSON 的 mtime 与内容都不得变化。

    这是"不写模式"的核心断言：validate_existing_case 在目标已存在时
    直接读，不触发子进程重算。
    """
    import hashlib

    def digest() -> str:
        h = hashlib.sha256()
        with open(BASELINE_JSON, "rb") as fh:
            h.update(fh.read())
        return h.hexdigest()

    before = digest()
    MaxwellValidator().validate_trackB_golden()
    after = digest()
    assert before == after, "Track B 修改了冻结基线文件！"
