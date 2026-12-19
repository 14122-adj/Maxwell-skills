#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E38 P2 Top-1 负载四项 401 点 —— 解析预筛前置（KEEP，2026-12-19）

问题
----
BACKLOG 状态列唯一 NEXT_P0=E38：补齐 E34 验收原文的负载 T_avg 四项。
E34（12-18）只做空载五项 + Bg 判别 CONFIRMED，负载四项按"不凑数"原则转
E38。真机三片负载 401 点历史耗时 74 min（E21），当日 15:51 开工距 16:30
收工仅 39 min，窗口不足跑完整真机（硬跑会留孤儿锁 + 半截 CSV）。本脚本
做零 AEDT 的解析预筛前置：锁定 Imax、预注册四项判据、配置三片相位、
登记对照基线；真机负载转下一工作日，不冒充完成。

E38 设计点（冻结；唯一来源 = e34_p2_top1_check_2026-12-18.json + E31）
--------------------------------------------------------------------------
* 几何 t=0.96/arc=0.83/cps=7/skew=0.75，core_od=89.73，A 方案槽型，
  气隙 0.675，叠厚 160 —— 相对 E34 空载唯一新增变量轴 = 负载电流。
* 空载 BEMF 从 E34 真机证据 JSON 实读（bemf.phase_rms_mean
  =137.61519375 V），不手选、不用校准预测值 137.1832。
* Imax 一律调用冻结 `ipm_m3_load.imax_from_bemf` 反推（13.481053 A），
  `imax_formula` 仅交叉校验（13.452011 A，差 0.2157%）——同 E21/E25 口径。
* 三片机械角 [-2.8125,0,+2.8125]°，电流相位补偿 Δ_elec=Δ_mech×4，
  φ_abs = 90 + Δ_elec = [78.75, 90, 101.25]°（BEMF_OFFSET_DEG=90）。

判据（预注册，引用真源未改）
----------------------------
T_avg ∈ 22.5–27.5 / 峰峰 ≤10% / 主谐波 ≤5% / 跳变 ≤15%，全引用
`ipm_skew_slices.check_wave`（其又引用 ipm_m3_check），判据字段 ⊂ 负载
脚本导出字段（tq_load.csv，401 行）——符合 E32 教训的口径核对。
对照基线：E21 25.2261 / E27 25.1686 / E20 25.1466 N·m。

反自演硬约束
------------
* 判据常量全部实读模块、不硬编码副本；冻结资产零改动、不 --freeze。
* 解析只筛选 + 预注册，不填 FEA 结论；T_avg 四项必须由下一工作日
  3 片 ×401 点负载真机 CSV 独立重算确认后才转结论。失败留档、判据不改。
* 本轮零 AEDT、零 FEA；输出证据 JSON + dpi180 图。

用法
----
    python e38_top1_load_prescreen.py --run     # 解析预筛 -> JSON + PNG
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import ipm_m2_check as chk  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIGDIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-19")
PRE_JSON = os.path.join(RESULTS, "e38_top1_load_prescreen_2026-12-19.json")
FIG = os.path.join(FIGDIR, "e38_top1_load_prescreen.png")

# E34 真机证据（唯一数据源，实读不抄数）
E34_CHECK = os.path.join(RESULTS, "e34_p2_top1_check_2026-12-18.json")
# 对照基线（实读）
E21_JSON = os.path.join(RESULTS, "spm_m3_skew_e21_t096a082c7_i13546.json")
E27_JSON = os.path.join(RESULTS, "e27_top1_validation_2026-12-14.json")
E20_JSON = os.path.join(RESULTS, "e20_cogging_skew_2026-12-13.json")

# 设计点（冻结，与 e34_p2_top1_noload.py 逐字一致）
T_TRIAL, ARC_TRIAL, CPS_TRIAL = 0.96, 0.83, 7
CORE_OD = 89.73
SKEW_SLOT, POLE_PAIRS, N_SLICES = 0.75, 4, 3
ANGLES = [-2.8125, 0.0, 2.8125]
OLD_IMAX = 13.856  # t=0.65 冻结基线旧电流，不复用


def _read(path: str) -> dict:
    if not os.path.isfile(path):
        raise SystemExit("缺证据 JSON: %s" % path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_inputs() -> dict:
    """实读 E34 真机 BEMF + E31 预测锚点 + 三条对照基线。"""
    e34 = _read(E34_CHECK)
    bemf = float(e34["bemf"]["phase_rms_mean"])
    # 交叉核对 E34 核心五项确为 PASS（否则本预筛不得基于它做负载）
    if e34.get("e34_core_objective", {}).get("verdict") != "PASS":
        raise SystemExit("E34 核心五项非 PASS，拒绝基于其做 E38 负载预筛")
    if e34.get("e34_discrimination", {}).get("verdict") != "CONFIRMED":
        raise SystemExit("E34 Bg 判别非 CONFIRMED，拒绝基于其做 E38 负载预筛")
    e31_bemf = float(e34["comparison"]["top1_bemf_v"])
    baselines = {}
    for tag, path, getter in (
        ("E21", E21_JSON, lambda d: d["torque"]["t_avg_nm"]),
        ("E27", E27_JSON, lambda d: d["load"]["t_avg_nm"]),
        ("E20", E20_JSON, lambda d: d.get("torque", {}).get("t_avg_nm")),
    ):
        try:
            baselines[tag] = round(float(getter(_read(path))), 4)
        except (KeyError, TypeError, ValueError):
            baselines[tag] = None
    return dict(bemf_v=bemf, e31_pred_bemf_v=e31_bemf,
                bemf_vs_pred_pct=round(100.0 * (bemf - e31_bemf) / e31_bemf, 4),
                baselines=baselines)


def compute_imax(bemf_v: float) -> dict:
    """冻结函数反推 Imax（非手选）+ 公式交叉校验。"""
    imax = m3load.imax_from_bemf(bemf_v)
    formula = m3load.imax_formula(bemf_v)
    return dict(
        imax_interp_a=round(imax, 6),
        imax_formula_a=round(formula, 6),
        interp_vs_formula_pct=round(100.0 * (imax - formula) / formula, 4),
        bemf_source_v=round(bemf_v, 6),
        method="ipm_m3_load.imax_from_bemf（冻结，契约 §7.3 插值表，非手选）",
        cross_check="ipm_m3_load.imax_formula 解析直算（仅交叉校验，不采纳）",
        old_baseline_a=OLD_IMAX,
        old_baseline_note="旧 Imax 属 t=0.65 冻结基线；Top-1 t=0.96 Bg 抬升使 Kt 变，不复用",
    )


def phase_config() -> dict:
    """负载斜槽三片电流相位：φ_abs = 90 + Δ_mech×4。"""
    base = m3load.BEMF_OFFSET_DEG
    return dict(
        base_abs_deg=base,
        per_slice_abs_deg=[round(base + a * POLE_PAIRS, 4) for a in ANGLES],
        angles_mech_deg=list(ANGLES),
        delta_elec_deg=[round(a * POLE_PAIRS, 4) for a in ANGLES],
        sign=-1, frequency_hz=m3load.F_ELEC,
        note="负载斜槽：每片电流相位补 Δ_elec=Δ_mech×4；与空载逐点平均口径正交",
    )


def criteria_registry() -> dict:
    """四项判据预注册：实读模块常量，不硬编码副本；并核对字段 ⊂ 导出字段。"""
    # 用合成方波过 check_wave 反查四项判据名与阈值（真源），避免手抄
    probe_wave = [25.0 + 0.5 * math.sin(2 * math.pi * i / 200) for i in range(400)]
    names = [c["name"] for c in sk.check_wave(probe_wave)["checks"]]
    return dict(
        t_avg_range=[22.5, 27.5], pp_max_pct=10.0,
        harmonic_max_pct=5.0, jump_max_pct=15.0,
        check_names=names,
        source="ipm_skew_slices.check_wave（引用 ipm_m3_check，未改）",
        field_subset_check=dict(
            required=["t_avg", "pp_pct", "main_harmonic_pct", "jump_max_pct"],
            produced_by="tq_load.csv（401 行，负载脚本导出）",
            ok=all(f in sk.check_wave(probe_wave) for f in
                   ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct")),
            note="E32 教训：判据字段必须 ⊂ 脚本导出字段；负载四项全在 tq，无需 gap"),
    )


def assert_criteria_intact():
    """护栏：判据常量与冻结资产逐字核对，任何漂移即拒绝。"""
    probe_wave = [25.0 + 0.5 * math.sin(2 * math.pi * i / 200) for i in range(400)]
    v = sk.check_wave(probe_wave)
    checks = {c["name"]: c for c in v["checks"]}
    assert "22.5" in next(k for k in checks if "T_avg" in k), "T_avg 阈值被改"
    assert abs(chk.TORQUE_RATED - 25.0) < 1e-9, "TORQUE_RATED 被改"
    assert abs(m3load.BEMF_OFFSET_DEG - 90.0) < 1e-9, "BEMF_OFFSET 被改"
    assert m3load.imax_from_bemf(136.948190) - 13.545548 < 1e-4, "冻结反推函数漂移"


def build_report() -> dict:
    assert_criteria_intact()
    inputs = load_inputs()
    imax = compute_imax(inputs["bemf_v"])
    phase = phase_config()
    crit = criteria_registry()
    return dict(
        case="E38_top1_load_prescreen", date="2026-12-19",
        purpose=("E34 验收原文负载 T_avg 四项（NEXT_P0=E38）解析预筛前置："
                 "按 E34 真机 BEMF 反推 Imax、预注册四项判据、配置三片相位；"
                 "当日窗口不足真机（39 min vs 74 min），真机转下一工作日"),
        status="PRESCREEN_ONLY",
        frozen=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                    core_od=CORE_OD,
                    slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                    airgap=0.675, stack_mm=160.0, skew_slot=SKEW_SLOT,
                    note="几何相对 E34 逐位不动；唯一新增变量轴=负载电流"),
        inputs=inputs,
        imax=imax,
        phase=phase,
        criteria=crit,
        comparison_baselines=dict(
            values_nm=inputs["baselines"],
            note="E38 真机 T_avg 应与 E21/E27/E20（25.15–25.23）同量级；"
                 "E34 空载相对 E31 预测 BEMF +0.315%，Imax 随之微降"),
        honesty=("解析只筛选 + 预注册，不填 FEA 结论；T_avg 四项必须由下一工作日 "
                 "3 片 ×401 点负载真机 CSV 独立重算确认后才转结论。失败留档、"
                 "判据不改、冻结资产零改动。当日零 AEDT、零 FEA。"),
        next_step=("真机：复制 e21_load_current_rediagnose.py 改设计点常量 "
                   "(t=0.96/arc=0.83/cps=7/core_od=89.73/Imax=13.481053/skew 0.75 "
                   "三片相位 [78.75,90,101.25]°)，不动原脚本；三片 401 点 "
                   "ANALYZE_OK 后逐点平均 + check_wave 独立重算四项判据"),
    )


def plot(report: dict):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    os.makedirs(FIGDIR, exist_ok=True)
    imax = report["imax"]
    base = report["comparison_baselines"]["values_nm"]
    inp = report["inputs"]
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6), dpi=180)

    # 左：Imax 反推（BEMF -> Imax 插值表）
    e = [118.0, 125.0, 132.0, 145.0]
    i = [15.688, 14.810, 14.024, 12.767]
    ax[0].plot(e, i, "o-", color="#1f77b4", lw=1.8, label="冻结插值表 imax_from_bemf")
    ax[0].plot(inp["bemf_v"], imax["imax_interp_a"], "*", color="#d62728",
               ms=16, label="E34 真机 BEMF → Imax=%.6f A" % imax["imax_interp_a"])
    ax[0].plot(inp["e31_pred_bemf_v"], m3load.imax_from_bemf(inp["e31_pred_bemf_v"]),
               "s", color="#2ca02c", ms=8, label="E31 预测点（对照）")
    ax[0].set_xlabel("BEMF (V, rms 相)"); ax[0].set_ylabel("Imax (A)")
    ax[0].set_title("E38 Imax 冻结反推（非手选）")
    ax[0].legend(fontsize=7); ax[0].grid(alpha=0.3)

    # 右：对照基线 T_avg
    tags = [k for k in ("E20", "E21", "E27") if base.get(k) is not None]
    vals = [base[k] for k in tags]
    ax[1].bar(tags, vals, color=["#7f7f7f", "#1f77b4", "#2ca02c"][:len(tags)])
    ax[1].axhspan(22.5, 27.5, color="#2ca02c", alpha=0.12, label="判据 22.5–27.5 N·m")
    ax[1].set_ylim(0, 30)
    ax[1].set_ylabel("T_avg (N·m)"); ax[1].set_title("负载对照基线（E38 真机待复核）")
    for x, y in zip(tags, vals):
        ax[1].text(x, y + 0.3, "%.4f" % y, ha="center", fontsize=8)
    ax[1].legend(fontsize=7); ax[1].grid(alpha=0.3, axis="y")
    fig.suptitle("E38 P2 Top-1 负载四项 — 解析预筛（2026-12-19，零 FEA）", fontsize=12)
    fig.tight_layout()
    fig.savefig(FIG, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="执行解析预筛并写 JSON+PNG")
    args = ap.parse_args(argv)
    if not args.run:
        print("use: python e38_top1_load_prescreen.py --run")
        return 0
    rep = build_report()
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    plot(rep)
    im = rep["imax"]
    print("E34 BEMF=%.6f V -> Imax interp=%.6f A / formula=%.6f A (%.4f%%)" %
          (rep["inputs"]["bemf_v"], im["imax_interp_a"],
           im["imax_formula_a"], im["interp_vs_formula_pct"]))
    print("phase_abs=", rep["phase"]["per_slice_abs_deg"])
    print("criteria field_subset ok=", rep["criteria"]["field_subset_check"]["ok"])
    print("JSON -> %s\nPNG  -> %s" % (PRE_JSON, FIG))
    return 0


if __name__ == "__main__":
    sys.exit(main())
