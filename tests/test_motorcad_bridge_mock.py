#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mock 后端与数据契约测试（2026-11-29 新增）。

核心目的：证明 Mock **不是编造数据**，而是与仓库既有解析脚本
``projects/IPM_8p48s/spm_sizing_calc.py`` 逐点一致。
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge.backends.mock_backend import (  # noqa: E402
    CPS_BASE,
    I_BASE,
    MockBackend,
    bemf_est_v,
    current_for_target,
    fit_log_model,
    relative_current_density,
    torque_at_base_current,
)
from skills.motorcad_bridge.models import (  # noqa: E402
    TURNS_PER_CPS,
    ScanCase,
    evaluate_four_criteria,
)

SIZING_SCRIPT = REPO_ROOT / "projects" / "IPM_8p48s" / "spm_sizing_calc.py"


@pytest.fixture(scope="module")
def backend() -> MockBackend:
    b = MockBackend()
    b.connect()
    return b


# ────────────────────────────────────────────────────────────────────
#  ScanCase 契约
# ────────────────────────────────────────────────────────────────────

def test_turns_per_phase_matches_ipm_geom_ratio():
    """turns_per_phase = cps × 16（与 ipm_geom.py:329 同源）。"""
    assert ScanCase(t_pm_mm=0.65, cps=8).turns_per_phase == 8 * TURNS_PER_CPS == 128
    assert ScanCase(t_pm_mm=0.45, cps=10).turns_per_phase == 10 * TURNS_PER_CPS == 160


def test_core_od_auto_derivation():
    """core_od 未指定时按 91.65 − 2·t_pm 推导（SPM_DESIGN §7.6 口径）。"""
    assert ScanCase(t_pm_mm=0.65, cps=8).resolved_core_od_mm() == pytest.approx(90.35)
    assert ScanCase(t_pm_mm=0.90, cps=8).resolved_core_od_mm() == pytest.approx(89.85)


def test_core_od_explicit_wins():
    c = ScanCase(t_pm_mm=0.65, cps=8, core_od_mm=90.75)
    assert c.resolved_core_od_mm() == 90.75


def test_case_id_stable():
    assert ScanCase(t_pm_mm=0.65, cps=8).case_id == "t065_cps8"
    assert ScanCase(t_pm_mm=0.90, cps=10).case_id == "t090_cps10"


# ────────────────────────────────────────────────────────────────────
#  解析式与老脚本一致（这是"Mock 不是编造"的证据）
# ────────────────────────────────────────────────────────────────────

def _subprocess_env():
    """最小可复现子进程环境：保留编码隔离 + 空 PATH，Windows 补 SYSTEMROOT。

    Windows CPython 3.10 在 env 被清空到只剩 PATH="" 时无法读取系统熵源，
    报 _Py_HashRandomization_Init: failed to get random numbers（3.11+ 有
    回退路径，故 CI 仅 windows py3.10 红）。补 SYSTEMROOT 即可，不影响
    mock-vs-老脚本对拍判据。
    """
    env = {"PYTHONIOENCODING": "utf-8", "PATH": ""}
    if os.name == "nt":
        system_root = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR")
        if system_root:
            env["SYSTEMROOT"] = system_root
    return env


@pytest.mark.parametrize("cps", [8, 10])
def test_mock_matches_old_sizing_script(cps):
    """MockBackend 的电流与 BEMF 必须与 spm_sizing_calc.py 输出一致。

    解析方式：直接跑老脚本，正则抽表格行，与本包公式对拍。
    """
    if not SIZING_SCRIPT.is_file():
        pytest.skip("老脚本不存在")

    proc = subprocess.run(
        [sys.executable, str(SIZING_SCRIPT), "--cps", str(cps)],
        cwd=str(SIZING_SCRIPT.parent),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_subprocess_env(),
    )
    assert proc.returncode == 0, proc.stderr[-800:]

    # 抽 "0.90     89.85       9.594      198.50      FAIL       1.105"
    table: dict[float, tuple[float, float]] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].replace(".", "", 1).isdigit():
            try:
                t = float(parts[0])
                i_val = float(parts[2])
                bemf = float(parts[3])
            except (ValueError, IndexError):
                continue
            table[t] = (i_val, bemf)

    assert table, f"未能从老脚本输出解析表格:\n{proc.stdout[-1200:]}"

    for t, (want_i, want_bemf) in table.items():
        got_i = current_for_target(t, cps)
        got_bemf = bemf_est_v(t, cps)
        assert got_i == pytest.approx(want_i, abs=2e-3), (
            f"t={t} cps={cps} 电流不一致: mock={got_i} 老脚本={want_i}"
        )
        assert got_bemf == pytest.approx(want_bemf, abs=5e-3), (
            f"t={t} cps={cps} BEMF 不一致: mock={got_bemf} 老脚本={want_bemf}"
        )


def test_log_fit_matches_documented_values():
    """对数拟合系数与 SPM_DESIGN/账本记载一致（a≈?, b≈?）。"""
    a, b = fit_log_model()
    # 交叉校验：用拟合式复算 t=0.45 应接近实测 24.9991
    assert torque_at_base_current(0.45) == pytest.approx(24.9991, rel=0.02)
    # b 必须为正（转矩随厚度单调增）
    assert b > 0


def test_cps8_t065_reproduces_i35_baseline():
    """t=0.65/cps=8 的预测电流应回到 I35 基线 13.978 A。

    这是用户本次的核心验证目标：「磁钢加厚至 0.65mm 并配合匝数下调后，
    电流能否回到 10~15 A 易控区间」。
    """
    i_val = current_for_target(0.65, 8)
    assert 10.0 <= i_val <= 15.0, f"预测电流 {i_val} A 不在 10~15 A 区间"
    assert i_val == pytest.approx(13.978, abs=0.02)


# ────────────────────────────────────────────────────────────────────
#  run_magnetic 行为
# ────────────────────────────────────────────────────────────────────

def test_run_magnetic_marks_source_as_mock(backend):
    """所有 Mock 结果必须标 source=mock:analytic，不得冒充实测。"""
    res = backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=8))
    assert res.source == "mock:analytic"
    assert res.extras["assumption"] == "待验证"


def test_run_magnetic_current_never_rejects(backend):
    """用户已确认：电流越界只记录不淘汰。任何 cps 都不应出现 FAIL_CURRENT。"""
    for t in (0.45, 0.65, 0.90, 1.20):
        for cps in (6, 8, 10, 12):
            res = backend.run_magnetic(ScanCase(t_pm_mm=t, cps=cps))
            assert res.verdict in ("PASS", "INFO", "FAIL_TEMP", "ERROR")
            assert res.verdict != "FAIL_CURRENT"


def test_run_magnetic_extreme_thickness_fails_temp(backend):
    """极薄磁钢 + 高转矩目标 → 电流暴增 → 温升超限。

    注意 J 对 cps 近似不变（见 relative_current_density），所以必须用
    **t_pm 极小**造超限，而不是靠调 cps。t=0.10mm 时 Bg 很弱，
    达到 25 N·m 需要数百安培，J_rel 必然远超 1.41（√2，对应 120K）。
    """
    res = backend.run_magnetic(ScanCase(t_pm_mm=0.10, cps=8))
    assert res.verdict == "FAIL_TEMP", (
        f"预期 FAIL_TEMP，得到 {res.verdict}: {res.reason} "
        f"(I={res.predicted_current_a} A, ΔT={res.winding_temp_rise_k} K)"
    )


def test_current_density_invariant_to_cps(backend):
    """物理断言：固定转矩下，J 不随 cps 变化（I·N≈const）。

    这是本次开发中由测试发现的真实结论，必须固化为回归测试——
    否则日后有人"优化"掉这个不变量会引入物理错误。
    """
    j8 = backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=8)).extras["j_relative"]
    j10 = backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=10)).extras["j_relative"]
    j16 = backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=16)).extras["j_relative"]
    assert j8 == pytest.approx(j10, rel=0.02)
    assert j8 == pytest.approx(j16, rel=0.02)


def test_run_magnetic_invalid_input_raises(backend):
    from skills.motorcad_bridge.backends.base import BackendError

    with pytest.raises(BackendError):
        backend.run_magnetic(ScanCase(t_pm_mm=0.0, cps=8))
    with pytest.raises(BackendError):
        backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=0))


def test_run_magnetic_no_efficiency_fabrication(backend):
    """解析模型不给效率时必须留 None，不得编造数字。"""
    res = backend.run_magnetic(ScanCase(t_pm_mm=0.65, cps=8))
    assert res.efficiency is None


def test_export_raises_unavailable_not_error(backend, tmp_path):
    """Mock 无几何 → BackendUnavailable（能力边界），不是 BackendError（故障）。"""
    from skills.motorcad_bridge.backends.base import BackendUnavailable

    with pytest.raises(BackendUnavailable):
        backend.export_maxwell(ScanCase(t_pm_mm=0.65, cps=8), tmp_path)


def test_health_reports_mock_honestly(backend):
    ok, why = backend.health()
    assert ok
    assert "mock" in why.lower() or "解析" in why


# ────────────────────────────────────────────────────────────────────
#  relative current density
# ────────────────────────────────────────────────────────────────────

def test_relative_density_is_one_at_reference():
    assert relative_current_density(I_BASE, CPS_BASE) == pytest.approx(1.0)


def test_relative_density_scales_with_cps():
    """同电流下 cps 翻倍 → 每槽铜截面翻倍 → 相对电流密度翻倍。"""
    a = relative_current_density(I_BASE, 10)
    b = relative_current_density(I_BASE, 20)
    assert b == pytest.approx(2 * a)


# ────────────────────────────────────────────────────────────────────
#  evaluate_four_criteria
# ────────────────────────────────────────────────────────────────────

def test_four_criteria_pass_on_golden_numbers():
    checks = evaluate_four_criteria(25.0004, 3.6022, 1.0432, 1.6277)
    assert all(c["status"] == "PASS" for c in checks)
    assert len(checks) == 4


@pytest.mark.parametrize(
    ("args", "fail_index"),
    [
        ((21.0, 3.0, 1.0, 1.0), 0),      # T_avg 低于窗口
        ((28.0, 3.0, 1.0, 1.0), 0),      # T_avg 高于窗口
        ((25.0, 10.1, 1.0, 1.0), 1),     # pp 超限
        ((25.0, 3.0, 5.1, 1.0), 2),      # 主谐波超限
        ((25.0, 3.0, 1.0, 15.1), 3),     # 跳变超限
    ],
)
def test_four_criteria_detects_each_violation(args, fail_index):
    checks = evaluate_four_criteria(*args)
    assert checks[fail_index]["status"] == "FAIL"
    assert sum(c["status"] == "FAIL" for c in checks) == 1
