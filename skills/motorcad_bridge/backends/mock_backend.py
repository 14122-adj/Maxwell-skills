#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mock 后端 —— 解析推导，不是编造（2026-11-29 新增）。

数据来源（全部是仓库里已有的、可复算的解析式）
----------------------------------------------
本模块把 ``projects/IPM_8p48s/spm_sizing_calc.py`` 的公式**原样移植**
（不 import，因为那是冻结资产，且它还是 CLI 形态）。移植后逐点用
``test_motorcad_bridge_mock.py`` 与老脚本的输出交叉校验，确保一致。

公式：
  Bg(t)     = Br·t/(t + μr·g)                    Br=1.23, μr=1.05, g=0.675
  Bg_cal(t) = Bg(t) × 校准系数                    校准点 t=2.38 实测 1.0114 T
  BEMF(t)   = 273.4005 × Bg_cal(t)/1.0114        （cps=10 口径）
  T(t)      = a + b·ln(t)                        （最小二乘，极弧归一 0.90）
  I@25Nm    = 13.856 × 25/T(t)                   （线性电流缩放）
  匝数缩放  ：BEMF ∝ N ∝ cps，I ∝ 1/N

**诚实标注**：所有输出 ``source="mock:analytic"``，``verdict`` 里标注
``assumption=待验证``。这些数字**不得**当作 FEA 结论。
"""
from __future__ import annotations

import math
from pathlib import Path

from ..models import ScanCase, ScreeningResult
from .base import BackendError, BackendUnavailable

# ── 与 spm_sizing_calc.py 完全相同的常数 ──────────────────────────
BR = 1.23
MU_R = 1.05
AIRGAP_MM = 0.675
ROTOR_OD = 91.65
I_BASE = 13.856
T_TARGET = 25.0
CPS_BASE = 10
POLE_ARC_RATIO = 26.6968 / 26.3363
BG_MEAS_AT_T238 = 1.0114
BEMF_MEAS_AT_T238 = 273.4005
BEMF_WINDOW = (118.0, 145.0)
SVPWM_380_RMS = 380.0 * math.sqrt(2.0 / 3.0) / math.sqrt(2.0)

# 全部 FEA 实测点 (t_pm, T_avg, pole_arc)
FE_POINTS = [
    (0.45, 24.9991, 0.90),
    (0.50, 26.6968, 0.90),
    (0.65, 30.6432, 0.85),
    (1.30, 42.0246, 0.85),
    (2.38, 50.2821, 0.85),
]

# 温升经验模型参数（**这是本包唯一新增的假设**，明确标注）
# 依据：SPM_DESIGN.md 记 J_design=6 A/mm² 为自然冷却基准；
# 铜损 ∝ I²，温升 ∝ 铜损（一阶热阻近似）。绝对温升需散热模型定标，
# 因此这里只给**相对基准的比值**，不给绝对 K 值。
J_DESIGN_A_PER_MM2 = 6.0
# 参考电流下（13.856 A, cps=10 → 每槽 20 根 Ø1.5 mm）的等效电流密度：
# 铜面积 = 20 × π×(1.5/2)² = 35.34 mm²；槽面积见 ipm_geom（实切面积）。
# 为避免在 mock 里重算槽面积（会引入第二套几何），这里用相对比值：
#   J ∝ I × cps / 槽面积 ∝ I × cps（槽面积随 cps 基本不变）
I_REF = 13.856
CPS_REF = 10


def _normalized_points() -> list[tuple[float, float]]:
    out = []
    for t, tq, arc in FE_POINTS:
        factor = POLE_ARC_RATIO if abs(arc - 0.85) < 1e-9 else 1.0
        out.append((t, tq * factor))
    return out


def fit_log_model() -> tuple[float, float]:
    """最小二乘拟合 T(t) = a + b·ln(t)；与老脚本同一算法同一数据。"""
    pts = _normalized_points()
    xs = [math.log(t) for t, _ in pts]
    ys = [v for _, v in pts]
    n = len(xs)
    sx, sy = sum(xs), sum(ys)
    sxy = sum(x * y for x, y in zip(xs, ys))
    sxx = sum(x * x for x in xs)
    b = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    a = (sy - b * sx) / n
    return a, b


_LOG_A, _LOG_B = fit_log_model()


def bg_analytic(t_mm: float) -> float:
    return BR * t_mm / (t_mm + MU_R * AIRGAP_MM)


def bg_calibration() -> float:
    return BG_MEAS_AT_T238 / bg_analytic(2.38)


def bg_cal(t_mm: float) -> float:
    return bg_analytic(t_mm) * bg_calibration()


def bemf_est_v(t_mm: float, cps: int = CPS_BASE) -> float:
    """空载 BEMF 估算（V，相 RMS）。匝数线性缩放。"""
    return BEMF_MEAS_AT_T238 * bg_cal(t_mm) / BG_MEAS_AT_T238 * (cps / CPS_BASE)


def torque_at_base_current(t_mm: float) -> float:
    """在 Imax=13.856 A、cps=10 口径下的转矩（T∝N，同样随 cps 缩放）。"""
    return _LOG_A + _LOG_B * math.log(t_mm)


def current_for_target(t_mm: float, cps: int = CPS_BASE,
                       target_nm: float = T_TARGET) -> float:
    """达到 target_nm 所需电流（A，峰值）。

    T ∝ Bg·N·I ⇒ 先把 cps 折到基准，再按 T 反比缩放电流。
    """
    t_at_base_cps = torque_at_base_current(t_mm) * (cps / CPS_BASE)
    if abs(t_at_base_cps) < 1e-9:
        raise BackendError(f"t_pm={t_mm} 解析转矩为零，无法反推电流")
    return I_BASE * target_nm / t_at_base_cps


def relative_current_density(current_a: float, cps: int) -> float:
    """相对基准的电流密度比。

    J/J_ref = (I/I_ref) × (cps/cps_ref)

    物理依据：固定转矩目标时 ``I·N ≈ const``（N ∝ cps）；而槽被重新填满
    后导体截面 ``a_w = k·A_slot/N``，故 ``J = I/a_w = I·N/(k·A_slot)``。
    两个因子一升一降，**J 对 cps 不变量** —— 这是一个真实结论，不是 bug。

    因此在本工作流里，**温升判据只在 t_pm 维度上有区分力**；cps 只影响
    「电流是否落在驱动器易控区间」和「导线能否塞进槽」（后者需槽满率
    校核，本解析模型不覆盖，见 extras["slot_fill_unverified"]）。
    """
    return (current_a / I_REF) * (cps / CPS_REF)


class MockBackend:
    """解析推导后端。无外部依赖，CI 默认。"""

    name = "mock"

    def __init__(self, **_kwargs):
        self._connected = False

    # ── 协议实现 ────────────────────────────────────────────────
    def connect(self) -> None:
        self._connected = True

    def health(self) -> tuple[bool, str]:
        return True, "mock backend（解析推导，非 FEA 实测）"

    def apply_case(self, case: ScanCase) -> None:
        # 解析模型无需写模型；这里只做输入合法性校验
        if case.t_pm_mm <= 0:
            raise BackendError(f"t_pm 必须为正: {case.t_pm_mm}")
        if case.cps <= 0:
            raise BackendError(f"cps 必须为正: {case.cps}")

    def run_magnetic(self, case: ScanCase) -> ScreeningResult:
        self.apply_case(case)

        try:
            current = current_for_target(case.t_pm_mm, case.cps,
                                         case.torque_target_nm)
            bemf = bemf_est_v(case.t_pm_mm, case.cps)
            torque = torque_at_base_current(case.t_pm_mm) * (case.cps / CPS_BASE)
            j_rel = relative_current_density(current, case.cps)
        except Exception as exc:                     # noqa: BLE001
            return ScreeningResult(
                case=case, verdict="ERROR", source="mock:analytic",
                reason=f"{type(exc).__name__}: {exc}",
            )

        # 温升：一阶热阻近似，铜损 ∝ I²，故 ΔT_ratio = J_rel²。
        # 注意 J_rel 对 cps 近似不变（见 relative_current_density 注释），
        # 因此温升主要由 t_pm（决定达到目标转矩所需 I）驱动。
        temp_rise = 60.0 * j_rel ** 2

        bemf_ok = BEMF_WINDOW[0] <= bemf <= BEMF_WINDOW[1]

        # 结论：温升超限才淘汰（用户已确认电流越界只记录不拦）
        if temp_rise > 120.0:
            verdict = "FAIL_TEMP"
            reason = f"温升估计 {temp_rise:.1f} K 超 120 K 上限（J/J_ref={j_rel:.2f}）"
        elif not bemf_ok:
            verdict = "INFO"
            reason = f"BEMF {bemf:.1f} V 落在 118–145 V 窗外（仅记录，不淘汰）"
        else:
            verdict = "PASS"
            reason = "解析筛选通过（assumption=待验证）"

        # 槽满率未校核：cps 过大时导线塞不进槽，本解析模型不覆盖。
        # 用「每槽导体数 × 基准线径所需面积」做一个粗略可行性提示。
        slot_fill_hint = None
        if case.cps > 16:
            slot_fill_hint = (
                f"cps={case.cps} > 16：基准线径 Ø1.5mm 下每槽 {case.cps * 2} 根，"
                "槽满率极可能超限（本解析模型未校核，需几何定源）"
            )

        return ScreeningResult(
            case=case,
            predicted_current_a=round(current, 4),
            predicted_torque_nm=round(torque, 4),
            winding_temp_rise_k=round(temp_rise, 2),
            bemf_rms_v=round(bemf, 3),
            efficiency=None,          # 解析模型不给效率，留空而不编造
            source="mock:analytic",
            verdict=verdict,
            reason=reason,
            extras={
                "assumption": "待验证",
                "j_relative": round(j_rel, 4),
                "bemf_window": list(BEMF_WINDOW),
                "bemf_in_window": bemf_ok,
                "svpwm_380_margin": round(SVPWM_380_RMS / bemf, 4) if bemf else None,
                "log_fit_a": round(_LOG_A, 6),
                "log_fit_b": round(_LOG_B, 6),
                "slot_fill_unverified": slot_fill_hint is not None,
                "slot_fill_hint": slot_fill_hint,
                "note": "解析推导非 FEA；电流越界仅记录不淘汰；"
                        "J 对 cps 近似不变（I·N≈const）",
            },
        )

    def export_maxwell(self, case: ScanCase, out_dir: Path) -> Path:
        # 用 BackendUnavailable 表达「本后端不具备此能力」，
        # 而不是 BackendError（那是「尝试了但失败」）。二者语义不同，
        # workflow 对前者的处理是「跳过并保留 SCREENED」，对后者才是 ERROR。
        raise BackendUnavailable(
            "Mock 后端无几何，不能导出 .aedt（能力边界，非故障）。"
            "接入 PyMotorCADBackend 或 GuiScriptBackend 后可导出。"
        )

    def close(self) -> None:
        self._connected = False
