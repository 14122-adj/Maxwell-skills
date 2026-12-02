#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据契约 —— Motor-CAD 筛选与 Maxwell 验证之间的唯一交换格式。

这些 dataclass 是「接口定义草图」的代码化。两侧（Motor-CAD 后端 /
Maxwell 验证器）只认这里的类型，不直接传裸 dict，避免字段漂移。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# ─── 常量：与既有 Maxwell 资产同源，禁止在本包内重新发明 ───────────────
# turns_per_phase = cps × 16 出自 projects/IPM_8p48s/ipm_geom.py:329
TURNS_PER_CPS = 16
# 极对数（8 极电机），出自 spm_skew_slices.py:52
POLE_PAIRS = 4
# 判定窗口，出自 ipm_skew_slices.check_wave
T_AVG_WINDOW = (22.5, 27.5)
PP_PCT_LIMIT = 10.0
MAIN_HARMONIC_PCT_LIMIT = 5.0
JUMP_PCT_LIMIT = 15.0


@dataclass(frozen=True)
class ScanCase:
    """一个待扫描的设计点。

    Attributes
    ----------
    t_pm_mm : 磁钢厚度（mm）
    cps : 每槽导体数；匝数 = cps × 16
    core_od_mm : 转子铁芯外径。默认值随 t_pm 变：0.65→90.35，0.90→89.85，
                 口径见 SPM_DESIGN.md §7.6（磁钢外表面固定在 45.825）。
    """

    t_pm_mm: float
    cps: int
    core_od_mm: float = 0.0          # 0 表示按 91.65 - 2·t_pm 自动推导
    pole_arc: float = 0.90
    speed_rpm: float = 1500.0
    torque_target_nm: float = 25.0

    @property
    def turns_per_phase(self) -> int:
        """每相总匝数 = cps × 16（与 ipm_geom.py 完全同源）。"""
        return self.cps * TURNS_PER_CPS

    @property
    def case_id(self) -> str:
        """稳定标识，用于文件名 / 状态键，形如 ``t065_cps8``。"""
        return f"t{round(self.t_pm_mm * 100):03d}_cps{self.cps}"

    def resolved_core_od_mm(self) -> float:
        """显式给出 core_od 时用它，否则按磁钢外表面固定口径推导。"""
        if self.core_od_mm:
            return self.core_od_mm
        return round(91.65 - 2.0 * self.t_pm_mm, 4)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["turns_per_phase"] = self.turns_per_phase
        d["case_id"] = self.case_id
        d["resolved_core_od_mm"] = self.resolved_core_od_mm()
        return d


@dataclass
class ScreeningResult:
    """Motor-CAD Phase 1 的宏观筛选输出。

    ``verdict`` 语义（2026-11-29 用户确认：电流**不再**作为硬淘汰条件，
    只记录不拦，因此不会出现 ``FAIL_CURRENT``）：
      * ``PASS``     —— 可进入 Phase 2 导出
      * ``FAIL_TEMP``—— 温升超限（唯一保留的硬淘汰）
      * ``ERROR``    —— 计算失败，原因见 ``reason``
      * ``INFO``     —— 仅记录，不参与淘汰（如电流越界样例）
    """

    case: ScanCase
    predicted_current_a: float | None = None
    predicted_torque_nm: float | None = None
    winding_temp_rise_k: float | None = None
    efficiency: float | None = None
    bemf_rms_v: float | None = None
    source: str = "unknown"          # "mock:analytic" | "motorcad:rpc"
    verdict: str = "ERROR"
    reason: str = ""
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["case"] = self.case.to_dict()
        return d


@dataclass
class ValidationResult:
    """Maxwell Phase 3 的高保真终验输出（四项硬指标）。"""

    case_id: str
    t_avg_nm: float | None = None
    pp_pct: float | None = None
    main_harmonic_pct: float | None = None
    main_harmonic_order: int | None = None
    jump_pct: float | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    verdict: str = "ERROR"
    source: str = "unknown"          # "maxwell:offline-post" | "maxwell:fresh-run"
    evidence_paths: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_four_criteria(
    t_avg_nm: float,
    pp_pct: float,
    main_harmonic_pct: float,
    jump_pct: float,
) -> list[dict[str, Any]]:
    """四项硬指标的**独立**判定（与 ipm_skew_slices.check_wave 同阈值）。

    这里刻意重写判定而不 import 老模块：老模块的 ``check_wave`` 接收的是
    401 点波形，而本函数接收的是已算好的标量。阈值常量在上面统一定义，
    改判据时必须两边同步 —— ``test_motorcad_bridge_trackB.py`` 会交叉校验
    两边对同一基线给出一致的 PASS/FAIL。
    """
    checks: list[dict[str, Any]] = []
    in_window = T_AVG_WINDOW[0] <= t_avg_nm <= T_AVG_WINDOW[1]
    checks.append({
        "name": f"T_avg ∈ {T_AVG_WINDOW[0]}–{T_AVG_WINDOW[1]}",
        "value": round(t_avg_nm, 4),
        "status": "PASS" if in_window else "FAIL",
    })
    checks.append({
        "name": f"pp ≤ {PP_PCT_LIMIT}% T_avg",
        "value": round(pp_pct, 4),
        "status": "PASS" if pp_pct <= PP_PCT_LIMIT else "FAIL",
    })
    checks.append({
        "name": f"主谐波 ≤ {MAIN_HARMONIC_PCT_LIMIT}% T_avg",
        "value": round(main_harmonic_pct, 4),
        "status": "PASS" if main_harmonic_pct <= MAIN_HARMONIC_PCT_LIMIT else "FAIL",
    })
    checks.append({
        "name": f"跳变 ≤ {JUMP_PCT_LIMIT}% T_avg",
        "value": round(jump_pct, 4),
        "status": "PASS" if jump_pct <= JUMP_PCT_LIMIT else "FAIL",
    })
    return checks
