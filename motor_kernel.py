#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E23 电机解析设计内核 —— 从"预测一个点"到"反解一组设计"（KEEP，2026-12-14，纯解析零 AEDT）。

背景
----
E19 用三点真机把 Bg 模型误差压到 <1%、BEMF <2%；E21 用 3 片 ×401 点负载真机
把 t=0.96 的负载电流假设转成结论。但这些能力仍散在诊断脚本里：每问一个
"如果 t 改成 0.98 会怎样"，都要重跑 17–30 min 的 401 点 FEA。

本模块把已验证的解析关系收拢成一个**可前向预测、可反向求解**的内核：

    设计变量 (t_pm, pole_arc, cps, skew_slot)
        → Bg / BEMF / Kt / Imax@25N·m / T_avg / 齿槽上界 / B_tooth / B_yoke
        → P_cu / P_fe / η（工程估计，非 FEA 结论）
        → 判据 + 不确定度带 + 置信域标记

三条纪律
--------
1. **单一真源**：Bg/BEMF 形状与系数全部来自 `e19_bg_model_recalib`
   （K=1.031885、R90/R74），本模块不复制第二份系数；斜槽/齿槽/磁密比
   从既有 401 点证据 JSON 实读并在 `provenance()` 标注来源。
2. **不确定度带**：判据不拿点估计硬判，而是用回测得到的最大误差做区间
   （Bg ±0.944%、BEMF ±1.602%、T ±2.247%），区间整体落在窗内才算 PASS。
   这是"预筛可以信、但不能冒充 FEA"的量化边界。
3. **不外推当结论**：`validated_envelope()` 外的设计标 `extrapolation`，
   `design_spec.py` 默认只搜置信域，`--explore` 才放开。

用法
----
    from motor_kernel import Design, predict
    p = predict(Design(t_pm=0.96, pole_arc=0.82, cps=7, skew_slot=0.75))
    print(p.bg_t, p.bemf_v, p.imax_a, p.verdict)

    python motor_kernel.py --show          # 打印系数、E21 复现、置信域
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import asdict, dataclass, field
from functools import lru_cache

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_IPM = os.path.join(_HERE, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import e19_bg_model_recalib as e19  # noqa: E402
import ipm_m2_check as chk  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
E8_JSON = os.path.join(_HERE, "projects", "results", "e8e6", "e8_post_b1_pad1248.json")

# ---- 物理与判据常量（判据全部引用 ipm_m2_check，不复制第二份） ----
F_ELEC_HZ = chk.F_ELEC              # 100 Hz
POLES = chk.POLES                   # 8
SLOTS = chk.SLOTS                   # 48
POLE_PAIRS = POLES // 2
OMEGA_MECH = 2.0 * math.pi * F_ELEC_HZ / POLE_PAIRS   # 157.0796 rad/s
CPS_REF = 8                         # E19 校准点的每槽导体数
TARGET_TORQUE = chk.TORQUE_RATED    # 25 N·m
BG_RANGE = chk.BG_RANGE             # (0.70, 0.90)
BEMF_RANGE = chk.BEMF_RANGE         # (118, 145)
B_TOOTH_MAX = chk.B_TOOTH_MAX       # 1.65
COGGING_MAX = chk.COGGING_MAX_PCT / 100.0 * TARGET_TORQUE  # 1.25 N·m
P_CU_BUDGET = 160.0                 # B1 验收口径（≤160 W）
# E18 验收口径 B_yoke ≤1.45 严于脚本 B_YOKE_MAX=1.50；内核取严者。
B_YOKE_TARGET = 1.45

# 不确定度带（由 kernel_backtest 对全部 401 点证据回测得到，见 provenance）
BG_REL_ERR = 0.00944        # 0.944%（E18）
BEMF_REL_ERR = 0.01602      # 1.602%（E18）
TORQUE_REL_ERR = 0.02247    # 2.247%（E21）
B_TOOTH_REL_ERR = 0.02      # 2.0%（回测最大 1.8%）
B_YOKE_REL_ERR = 0.02       # 2.0%（槽型轴解耦域内回测 0.34%）
P_CU_REL_ERR = 0.045        # 电流误差 2.25% 平方传播

# 护栏带：判据窗按模型误差内缩，避免"点估计压线、真机超窗"
GUARD_BG = (BG_RANGE[0] * (1 + BG_REL_ERR), BG_RANGE[1] * (1 - BG_REL_ERR))
GUARD_BEMF = (BEMF_RANGE[0] * (1 + BEMF_REL_ERR), BEMF_RANGE[1] * (1 - BEMF_REL_ERR))
GUARD_B_TOOTH = B_TOOTH_MAX * (1 - B_TOOTH_REL_ERR)
GUARD_B_YOKE = B_YOKE_TARGET * (1 - B_YOKE_REL_ERR)

# 置信域（全部 401 点证据覆盖的变量范围；域外只标 extrapolation，不当结论）
T_VALID = (0.65, 0.96)
ARC_VALID = (0.74, 0.90)
CPS_VALID = (6, 8)
SKEW_VALID = (0.0, 0.75)

# 回测嵌入兜底（JSON 缺失时使用；--show 会打印 provenance）
_FALLBACK = dict(
    bg_skew_075=0.73552285256 / 0.7369334422353472,
    bemf_skew_075=136.9481897542156 / 139.5534059809195,
    cogging_noskew=2.0484828876644903,
    cogging_skew_075=0.5283595635 / 1.6638714905473861,
    b_tooth_per_bg=1.1523200264 / 0.73552285256,
    by_ratio=(1.788300402687749, -0.8295837868310035, 0.7424996893784599),
    r_phase_cps8=157.00041 / (3.0 * (13.856 / math.sqrt(2.0)) ** 2),
    p_fe_ref=50.838,
    bg_ref=0.6039674101973321,
)


@dataclass(frozen=True)
class Design:
    """一个候选设计点。skew_slot 单位为槽距（0.75 = 斜 3/4 槽）。"""
    t_pm: float
    pole_arc: float
    cps: int
    skew_slot: float = 0.75

    def __post_init__(self):
        if not (0.30 <= self.t_pm <= 2.50):
            raise ValueError("t_pm 越界: %.3f" % self.t_pm)
        if not (0.50 <= self.pole_arc <= 0.95):
            raise ValueError("pole_arc 越界: %.3f" % self.pole_arc)
        if not (1 <= self.cps <= 20):
            raise ValueError("cps 越界: %d" % self.cps)
        if not (0.0 <= self.skew_slot <= 1.00):
            raise ValueError("skew_slot 越界: %.3f" % self.skew_slot)


@dataclass
class Prediction:
    design: Design
    bg_t: float
    bemf_v: float
    kt_nm_per_a: float
    imax_a: float
    torque_nm: float
    b_tooth_t: float
    b_yoke_t: float
    cogging_bound_nm: float
    p_cu_w: float
    p_fe_w: float
    eta: float
    bg_band: tuple
    bemf_band: tuple
    checks: list = field(default_factory=list)
    min_margin: float = 0.0
    verdict: str = "FAIL"
    validated: bool = False
    flags: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["design"] = asdict(self.design)
        d["bg_band"] = list(self.bg_band)
        d["bemf_band"] = list(self.bemf_band)
        return d


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _lstsq3(rows: list, ys: list) -> tuple:
    """3 参数最小二乘（纯 Python，无 numpy 依赖）。rows=[[1,x1,x2],...]。"""
    n = 3
    a = [[sum(r[i] * r[j] for r in rows) for j in range(n)] for i in range(n)]
    b = [sum(r[i] * y for r, y in zip(rows, ys)) for i in range(n)]
    for i in range(n):
        pivot = a[i][i]
        if abs(pivot) < 1e-12:
            raise ValueError("最小二乘矩阵奇异")
        for j in range(i, n):
            a[i][j] /= pivot
        b[i] /= pivot
        for k in range(n):
            if k == i:
                continue
            f = a[k][i]
            for j in range(i, n):
                a[k][j] -= f * a[i][j]
            b[k] -= f * b[i]
    return tuple(b)


@lru_cache(maxsize=1)
def coefficients() -> dict:
    """从既有 401 点证据实读全部系数；缺文件回退嵌入值并标注。"""
    sources: list[str] = []
    pts, prov = e19.load_points()
    k = e19.fit_k(pts)
    r90, r74 = e19.fit_ratio(pts)
    sources.extend(prov)

    def _load(path: str, label: str):
        try:
            d = _read_json(path)
            sources.append("%s (source=json)" % os.path.relpath(path, _HERE))
            return d
        except (OSError, ValueError):
            sources.append("%s (source=embedded_fallback)" % label)
            return None

    p17 = _load(os.path.join(RESULTS, "e17_t096a082c7_check_2026-12-10.json"), "E17")
    p20 = _load(os.path.join(RESULTS, "e20_cogging_skew_2026-12-13.json"), "E20")
    p65 = _load(os.path.join(RESULTS, "m2_noload_spm_A_t065c8_fields.json"), "t065c8")
    p15 = _load(os.path.join(RESULTS, "g4_bg_t081_check_2026-12-08.json"), "E15")
    p16 = _load(os.path.join(RESULTS, "g4_bg_dual_t096a074_check_2026-12-09.json"), "E16")
    p13 = _load(E8_JSON, "E13")

    bg17 = p17["flux_density"]["gap"]["b_max"] if p17 else 0.7369334422353472
    bg20 = p20["flux_density"]["gap"]["b_max"] if p20 else 0.73552285256
    bemf17 = p17["bemf"]["phase_rms_mean"] if p17 else 139.5534059809195
    bemf20 = p20["bemf"]["phase_rms_mean"] if p20 else 136.9481897542156
    cog17 = p17["cogging"]["pp_nm"] if p17 else 1.6638714905473861
    cog20 = p20["cogging"]["pp_nm"] if p20 else 0.5283595635

    # B_yoke/Bg 比值：4 个无斜槽点 (t, arc) 三参数拟合；E18 改槽深，不参与拟合
    by_rows, by_ys = [], []
    for d, t, arc in ((p65, 0.65, 0.90), (p15, 0.81, 0.90),
                      (p16, 0.96, 0.74), (p17, 0.96, 0.82)):
        if not d:
            continue
        bg = d["flux_density"]["gap"]["b_max"]
        by = d["flux_density"]["yoke"]["b_max"]
        by_rows.append([1.0, t, arc])
        by_ys.append(by / bg)
    by_ratio = _lstsq3(by_rows, by_ys) if len(by_rows) == 4 else _FALLBACK["by_ratio"]
    if len(by_rows) != 4:
        sources.append("B_yoke ratio (source=embedded_fallback, n=%d)" % len(by_rows))

    b_tooth_per_bg = (
        p20["flux_density"]["tooth"]["b_max"] / bg20 if p20 else _FALLBACK["b_tooth_per_bg"]
    )
    r_phase_cps8 = (
        p13["losses_w"]["P_cu"] / (3.0 * (13.856 / math.sqrt(2.0)) ** 2)
        if p13 else _FALLBACK["r_phase_cps8"]
    )
    p_fe_ref = p13["losses_w"]["P_fe"] if p13 else _FALLBACK["p_fe_ref"]
    bg_ref = p65["flux_density"]["gap"]["b_max"] if p65 else _FALLBACK["bg_ref"]

    return dict(
        K=k, R90=r90, R74=r74,
        bg_skew_075=bg20 / bg17,
        bemf_skew_075=bemf20 / bemf17,
        cogging_noskew=max(
            _FALLBACK["cogging_noskew"],
            p16["cogging"]["pp_nm"] if p16 else 0.0,
        ),
        cogging_skew_075=cog20 / cog17,
        b_tooth_per_bg=b_tooth_per_bg,
        by_ratio=by_ratio,
        r_phase_cps8=r_phase_cps8,
        p_fe_ref=p_fe_ref,
        bg_ref=bg_ref,
        sources=sources,
        model_error=dict(
            bg_pct=BG_REL_ERR * 100,
            bemf_pct=BEMF_REL_ERR * 100,
            torque_pct=TORQUE_REL_ERR * 100,
            b_tooth_pct=B_TOOTH_REL_ERR * 100,
            b_yoke_pct=B_YOKE_REL_ERR * 100,
        ),
        guard=dict(
            bg=list(GUARD_BG), bemf=list(GUARD_BEMF),
            b_tooth=GUARD_B_TOOTH, b_yoke=GUARD_B_YOKE,
        ),
    )


def _skew_factor(skew_slot: float, f75: float) -> float:
    """斜槽因子：0→1，0.75 槽→实测 f75；其余线性插值/外推（域外由 flags 标注）。"""
    if skew_slot <= 0:
        return 1.0
    return 1.0 + (f75 - 1.0) * (skew_slot / 0.75)


def bg_model(t_pm: float, skew_slot: float = 0.0) -> float:
    c = coefficients()
    return e19.bg_model(t_pm, c["K"]) * _skew_factor(skew_slot, c["bg_skew_075"])


def bemf_model(t_pm: float, pole_arc: float, cps: int,
               skew_slot: float = 0.0) -> float:
    c = coefficients()
    base = e19.bemf_model(t_pm, pole_arc, cps, c["K"], c["R90"], c["R74"])
    return base * _skew_factor(skew_slot, c["bemf_skew_075"])


def kt_model(t_pm: float, pole_arc: float, cps: int,
             skew_slot: float = 0.0) -> float:
    """Kt = 3·E_rms/(√2·ω_mech)，单位 N·m/A_peak（能量恒等式，未加经验偏置）。"""
    return 3.0 * bemf_model(t_pm, pole_arc, cps, skew_slot) / (
        math.sqrt(2.0) * OMEGA_MECH)


def imax_for_torque(target_torque: float, t_pm: float, pole_arc: float,
                    cps: int, skew_slot: float = 0.0) -> float:
    return target_torque / kt_model(t_pm, pole_arc, cps, skew_slot)


def cogging_bound(skew_slot: float = 0.0) -> float:
    """齿槽峰峰上界（不是点估计）：无斜槽取已验证包络最大值，再乘斜槽抑制因子。"""
    c = coefficients()
    if skew_slot <= 0:
        return c["cogging_noskew"]
    f = _skew_factor(skew_slot, c["cogging_skew_075"])
    return max(c["cogging_noskew"] * 0.10, c["cogging_noskew"] * f)


def b_yoke_ratio(t_pm: float, pole_arc: float) -> float:
    """B_yoke/Bg 经验比值（4 个无斜槽 401 点拟合，槽型轴解耦域内误差 <0.4%）。"""
    a, b, c = coefficients()["by_ratio"]
    return a + b * t_pm + c * pole_arc


def validated_envelope(design: Design) -> tuple:
    """是否落在全部 401 点证据覆盖的置信域内；返回 (bool, flags)。"""
    flags = []
    if design.t_pm < T_VALID[0]:
        flags.append("t_below_validated")
    elif design.t_pm > T_VALID[1]:
        flags.append("t_above_validated")
    if not (ARC_VALID[0] <= design.pole_arc <= ARC_VALID[1]):
        flags.append("arc_outside_validated")
    if not (CPS_VALID[0] <= design.cps <= CPS_VALID[1]):
        flags.append("cps_outside_validated")
    if design.skew_slot not in SKEW_VALID:
        flags.append("skew_unvalidated")
    return (not flags, flags)


def _check(name: str, value: float, band: tuple, limit: tuple, op: str,
           margin: float, guarded: tuple | None = None) -> dict:
    """status 按护栏带判（guarded 优先），limit 仅用于展示原始判据窗。"""
    if op == "in":
        lo, hi = guarded if guarded is not None else limit
        ok = band[0] >= lo and band[1] <= hi
    else:
        lim = guarded if guarded is not None else limit
        ok = band[1] <= lim
    guarded_out = (list(guarded) if isinstance(guarded, (tuple, list))
                   else guarded)
    return dict(name=name, value=round(value, 6), band=[round(band[0], 6), round(band[1], 6)],
                limit=list(limit) if op == "in" else limit,
                guarded=guarded_out,
                op=op, margin=round(margin, 6), status="PASS" if ok else "FAIL")


def predict(design: Design, target_torque: float = TARGET_TORQUE,
            imax: float | None = None) -> Prediction:
    """前向预测一个设计点；imax=None 时按目标转矩反推电流。"""
    c = coefficients()
    bg = bg_model(design.t_pm, design.skew_slot)
    bemf = bemf_model(design.t_pm, design.pole_arc, design.cps, design.skew_slot)
    kt = 3.0 * bemf / (math.sqrt(2.0) * OMEGA_MECH)
    imax_used = target_torque / kt if imax is None else float(imax)
    torque = kt * imax_used
    b_tooth = c["b_tooth_per_bg"] * bg
    b_yoke = b_yoke_ratio(design.t_pm, design.pole_arc) * bg
    cog = cogging_bound(design.skew_slot)
    p_cu = 3.0 * (imax_used ** 2 / 2.0) * c["r_phase_cps8"] * (design.cps / CPS_REF) ** 2
    p_fe = c["p_fe_ref"] * (bg / c["bg_ref"]) ** 2
    p_out = torque * OMEGA_MECH
    eta = p_out / (p_out + p_cu + p_fe) if p_out > 0 else 0.0

    bg_band = (bg * (1 - BG_REL_ERR), bg * (1 + BG_REL_ERR))
    bemf_band = (bemf * (1 - BEMF_REL_ERR), bemf * (1 + BEMF_REL_ERR))
    bt_band = (b_tooth * (1 - B_TOOTH_REL_ERR), b_tooth * (1 + B_TOOTH_REL_ERR))
    by_band = (b_yoke * (1 - B_YOKE_REL_ERR), b_yoke * (1 + B_YOKE_REL_ERR))
    pcu_band = (p_cu, p_cu * (1 + P_CU_REL_ERR))

    checks = [
        _check("Bg ∈ 0.70–0.90 T", bg, bg_band, BG_RANGE, "in",
               min((bg_band[0] - GUARD_BG[0]) / (GUARD_BG[1] - GUARD_BG[0]),
                   (GUARD_BG[1] - bg_band[1]) / (GUARD_BG[1] - GUARD_BG[0])),
               GUARD_BG),
        _check("BEMF ∈ 118–145 V", bemf, bemf_band, BEMF_RANGE, "in",
               min((bemf_band[0] - GUARD_BEMF[0]) / (GUARD_BEMF[1] - GUARD_BEMF[0]),
                   (GUARD_BEMF[1] - bemf_band[1]) / (GUARD_BEMF[1] - GUARD_BEMF[0])),
               GUARD_BEMF),
        _check("B_tooth ≤ 1.65 T", b_tooth, bt_band, B_TOOTH_MAX, "<=",
               (GUARD_B_TOOTH - bt_band[1]) / GUARD_B_TOOTH, GUARD_B_TOOTH),
        _check("B_yoke ≤ 1.45 T", b_yoke, by_band, B_YOKE_TARGET, "<=",
               (GUARD_B_YOKE - by_band[1]) / GUARD_B_YOKE, GUARD_B_YOKE),
        _check("齿槽峰峰 ≤ 1.25 N·m", cog, (cog, cog), COGGING_MAX, "<=",
               (COGGING_MAX - cog) / COGGING_MAX),
        _check("P_cu ≤ 160 W", p_cu, pcu_band, P_CU_BUDGET, "<=",
               (P_CU_BUDGET - pcu_band[1]) / P_CU_BUDGET),
    ]
    min_margin = min(c["margin"] for c in checks)
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    ok_env, flags = validated_envelope(design)
    if not ok_env:
        flags.append("extrapolation")

    return Prediction(
        design=design, bg_t=bg, bemf_v=bemf, kt_nm_per_a=kt,
        imax_a=imax_used, torque_nm=torque, b_tooth_t=b_tooth,
        b_yoke_t=b_yoke, cogging_bound_nm=cog, p_cu_w=p_cu, p_fe_w=p_fe,
        eta=eta, bg_band=bg_band, bemf_band=bemf_band,
        checks=checks, min_margin=min_margin, verdict=verdict,
        validated=ok_env, flags=flags,
    )


def provenance() -> dict:
    c = coefficients()
    return dict(
        model=dict(
            bg_form="Br*t/(t+mu_r*g) * K_LS（E19 三点最小二乘）",
            bemf_form="ratio(arc) * Bg_model(t) * cps/8（E19 极弧曲率）",
            kt_form="3*E_rms/(sqrt(2)*omega_mech)（能量恒等式，无经验偏置）",
            K=c["K"], R90=c["R90"], R74=c["R74"],
            Br=e19.BR, mu_r=e19.MU_R, airgap_mm=e19.AIRGAP,
        ),
        skew=dict(
            bg_at_075=c["bg_skew_075"], bemf_at_075=c["bemf_skew_075"],
            cogging_noskew_bound=c["cogging_noskew"],
            cogging_at_075_factor=c["cogging_skew_075"],
        ),
        flux=dict(
            b_tooth_per_bg=c["b_tooth_per_bg"],
            b_yoke_ratio_coef=list(c["by_ratio"]),
        ),
        loss=dict(
            r_phase_cps8_ohm=c["r_phase_cps8"], p_fe_ref_w=c["p_fe_ref"],
            bg_ref_t=c["bg_ref"],
            note="P_cu 由 E13 实测 157.0004 W @13.856 A 反推；P_fe 按 Bg² 缩放，"
                 "均为工程估计，不是 FEA 结论（P_pm/P_stray 未建模）。",
        ),
        model_error=c["model_error"],
        guard=c["guard"],
        validated_envelope=dict(t=T_VALID, arc=ARC_VALID, cps=CPS_VALID,
                                skew=SKEW_VALID),
        sources=c["sources"],
        no_fea=True,
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E23 电机解析设计内核")
    ap.add_argument("--show", action="store_true", help="打印系数、E21 复现、置信域")
    args = ap.parse_args(argv)
    p = provenance()
    print("K = %.6f  R90 = %.6f  R74 = %.6f" %
          (p["model"]["K"], p["model"]["R90"], p["model"]["R74"]))
    print("斜槽 0.75：Bg×%.6f  BEMF×%.6f  齿槽×%.6f" %
          (p["skew"]["bg_at_075"], p["skew"]["bemf_at_075"],
           p["skew"]["cogging_at_075_factor"]))
    print("不确定度带：Bg ±%.3f%%  BEMF ±%.3f%%  T ±%.3f%%" %
          (p["model_error"]["bg_pct"], p["model_error"]["bemf_pct"],
           p["model_error"]["torque_pct"]))
    print("置信域：t %s  arc %s  cps %s  skew %s" %
          (p["validated_envelope"]["t"], p["validated_envelope"]["arc"],
           p["validated_envelope"]["cps"], p["validated_envelope"]["skew"]))

    d = Design(t_pm=0.96, pole_arc=0.82, cps=7, skew_slot=0.75)
    pred = predict(d, imax=13.54554811376546)
    print("\nE21 复现（t=0.96/arc=0.82/cps=7/skew=0.75，Imax=13.5455 A）：")
    print("  Bg   %.6f T（真机 0.735523，%+.3f%%）" %
          (pred.bg_t, (pred.bg_t / 0.73552285256 - 1) * 100))
    print("  BEMF %.4f V（真机 136.9482，%+.3f%%）" %
          (pred.bemf_v, (pred.bemf_v / 136.9481897542156 - 1) * 100))
    print("  T_avg %.4f N·m（真机 25.2261，%+.3f%%）" %
          (pred.torque_nm, (pred.torque_nm / 25.2261 - 1) * 100))
    print("  Imax@25N·m %.4f A（真机反推 13.5455，%+.3f%%）" %
          (imax_for_torque(25.0, d.t_pm, d.pole_arc, d.cps, d.skew_slot),
           (imax_for_torque(25.0, d.t_pm, d.pole_arc, d.cps, d.skew_slot)
            / 13.54554811376546 - 1) * 100))
    print("  齿槽上界 %.4f N·m（真机 0.5284，上界成立=%s）" %
          (pred.cogging_bound_nm, pred.cogging_bound_nm >= 0.5283595635))
    print("  判据 %s  最小裕度 %.3f  置信域=%s" %
          (pred.verdict, pred.min_margin, pred.validated))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
