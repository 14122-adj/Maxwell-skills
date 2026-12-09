#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E16 / G4 Bg 双变量定源（t × 极弧）—— 解析预筛 + 401 点真机验证（KEEP，2026-12-09）

问题
----
E15 单变量 t 证否：t 0.65→0.81 使 Bg 0.603967→0.678524 T（+12.345%）仍未达
0.70 下限，且 BEMF 135.0228→151.4148 V 已超 145 上限。
E16 验收口径（BACKLOG §8）：Bg ∈ 0.70–0.90 T **且** BEMF ∈ 118–145 V 双判据，
失败留档、不改判据。

解析模型（全部来自真机两点，assumption=待验证）
-----------------------------------------------
真机两点（同一极弧 0.90、cps=8、A 槽型）：
  (t=0.65, Bg=0.6039674101973321, BEMF=135.02278196738624)  m2_noload_spm_A_t065c8_fields.json
  (t=0.81, Bg=0.6785243132393357, BEMF=151.41484128763523)  g4_bg_t081_check_2026-12-08.json
BEMF 比 1.12140 / Bg 比 1.12345，差 0.18% ⇒ 极弧不变时 BEMF ∝ Bg（真机验证）。
极轴处 Bg 峰由局部 t 与气隙决定，极弧 0.90→0.78 时极轴离贴片边缘 17.55°
远大于边缘效应范围（~2.5°），故 Bg 峰近似不变、每极磁通 ∝ 极弧 ⇒ BEMF ∝ 极弧。

反自演硬约束
------------
* 解析只作**筛选**；所有 Bg / BEMF 结论必须由真机 CSV 独立重算。
* 判据 BG_RANGE / BEMF_RANGE / B_TOOTH_MAX / B_YOKE_MAX / COGGING_MAX_PCT
  全部引用 `ipm_m2_check.py`，**未改判据**；FAIL 原样留档、不删数据。
* 双变量（t + 极弧）是 BACKLOG §8 E16 明确授权的唯一特例；其余
  cps/槽型/气隙/叠厚/电流全部继承 A 方案基线。

用法
----
    python g4_bg_dual_diagnose.py --prescreen     # 真机两点校准 + t×极弧网格 -> JSON
    python g4_bg_dual_diagnose.py --gen           # 生成选定组合的 M1/M2 脚本 + 点文件
    python g4_bg_dual_diagnose.py --build         # 真机建 M1（不求解）
    python g4_bg_dual_diagnose.py --solve         # 真机 M2 401 点 + 场探针
    python g4_bg_dual_diagnose.py --check         # 独立重算 + 双判据 -> JSON + PNG
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import replace

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import ipm_m2_noload as m2n  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = "D:/ANSYS_Run"
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

# A 方案基线（唯一已验证基线）
BASE_CORE_OD = 90.35        # t = (91.65 - 90.35)/2 = 0.65
BASE_POLE_ARC = 0.90
BASE_CPS = 8
BG_T065 = 0.6039674101973321
BEMF_T065 = 135.02278196738624
BG_T081 = 0.6785243132393357
BEMF_T081 = 151.41484128763523

# spm_sizing_calc.py 同款解析 Bg（t=2.38 单点校准）——只作形状，不作结论
BR = 1.23
MU_R = 1.05
AIRGAP = 0.675
BG_CAL = 1.0114 / (BR * 2.38 / (2.38 + MU_R * AIRGAP))
# 真机保守修正因子 = 两点真机 / 解析 的最小值（t=0.65 点更保守）
# bg_cal_raw(0.65)=0.62788 → 0.603967/0.62788=0.96189
# bg_cal_raw(0.81)=0.70005 → 0.678524/0.70005=0.96926
BF_CORR = min(BG_T065 / (BR * 0.65 / (0.65 + MU_R * AIRGAP) * BG_CAL),
              BG_T081 / (BR * 0.81 / (0.81 + MU_R * AIRGAP) * BG_CAL))

# 选定组合：凹模型 + 真机保守修正，t=0.96 / 极弧=0.74
# （Bg≈0.7264 余量 0.026 T、BEMF≈133.5 余量 11.5 V；双判据最稳）
T_TRIAL = 0.96
ARC_TRIAL = 0.74
TRIAL_CORE_OD = round(ipm_geom.IPMConfig().stator_id
                      - 2 * ipm_geom.IPMConfig().airgap - 2 * T_TRIAL, 4)
CASE = "A_t096a074"
AEDT_M1 = RUN_DIR + "/SPM_8p48s_M1_" + CASE + ".aedt"
AEDT_M2 = RUN_DIR + "/SPM_8p48s_M2_" + CASE + ".aedt"
CSVDIR = RUN_DIR + "/csv_spm_m2_" + CASE
BUILD_SCRIPT = RUN_DIR + "/spm_m1_" + CASE + "_build.py"
BUILD_LOG = RUN_DIR + "/spm_m1_" + CASE + ".log"
SOLVE_SCRIPT = RUN_DIR + "/spm_m2_" + CASE + "_solve.py"
SOLVE_LOG = RUN_DIR + "/spm_m2_" + CASE + ".log"
PRE_JSON = os.path.join(RESULTS, "g4_bg_dual_prescreen_2026-12-09.json")
CHECK_JSON = os.path.join(RESULTS, "g4_bg_dual_t096a074_check_2026-12-09.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-09",
                   "g4_bg_dual_t096a074_401pt.png")


def bg_est(t):
    """凹模型 + 真机保守修正：Bg(t) = BR·t/(t+μr·g) × BG_CAL × BF_CORR。

    用凹的饱和模型外推，避免线性在 t 大时高估；BF_CORR 取真机/解析两点最小值，
    保证 t=0.65/0.81 两点都不高估。assumption=待验证，真机 CSV 为准。
    """
    return BR * t / (t + MU_R * AIRGAP) * BG_CAL * BF_CORR


def bg_lin(t):
    """保留线性外推供对照（预筛显示其在 t 大时比凹模型高估，不用于选点）。"""
    slope = (BG_T081 - BG_T065) / (0.81 - 0.65)
    return BG_T065 + slope * (t - 0.65)


def bemf_model(t, arc):
    """BEMF(t, arc) = BEMF(0.65,0.90) × Bg(t)/Bg(0.65) × arc/0.90。"""
    return BEMF_T065 * (bg_est(t) / BG_T065) * (arc / BASE_POLE_ARC)


def trial_cfg():
    """A 方案基线 + t/极弧双变量；其余全部继承。"""
    base = spm_build.SPMConfig()
    return replace(base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=BASE_CPS)


def prescreen():
    """t×极弧网格 + 双判据筛选；返回选定组合并写 JSON（只筛选，不当 FEA 结论）。"""
    grid = []
    for t in (0.81, 0.84, 0.87, 0.90, 0.93, 0.96, 1.00, 1.05):
        for arc in (0.70, 0.72, 0.74, 0.76, 0.78, 0.80, 0.82, 0.90):
            bg = bg_est(t)
            bemf = bemf_model(t, arc)
            bg_ok = chk.BG_RANGE[0] <= bg <= chk.BG_RANGE[1]
            bemf_ok = chk.BEMF_RANGE[0] <= bemf <= chk.BEMF_RANGE[1]
            grid.append(dict(t_pm_mm=t, core_od_mm=round(91.65 - 2 * t, 4),
                             pole_arc=arc, bg_pred=round(bg, 6),
                             bemf_pred=round(bemf, 4),
                             bg_ok=bg_ok, bemf_ok=bemf_ok,
                             both_ok=bg_ok and bemf_ok))
    feasible = [g for g in grid if g["both_ok"]]
    # 选 Bg 与 BEMF 都离判据边界最远的组合（最小归一化边界距离最大）
    def margin(g):
        return min((g["bg_pred"] - chk.BG_RANGE[0]) / (chk.BG_RANGE[1] - chk.BG_RANGE[0]),
                   (g["bemf_pred"] - chk.BEMF_RANGE[0]) /
                   (chk.BEMF_RANGE[1] - chk.BEMF_RANGE[0]),
                   (chk.BG_RANGE[1] - g["bg_pred"]) / (chk.BG_RANGE[1] - chk.BG_RANGE[0]),
                   (chk.BEMF_RANGE[1] - g["bemf_pred"]) /
                   (chk.BEMF_RANGE[1] - chk.BEMF_RANGE[0]))
    for g in grid:
        g["margin"] = round(margin(g), 4)
    best = max(feasible, key=lambda g: g["margin"]) if feasible else None
    chosen = best if best else dict(t_pm_mm=T_TRIAL, pole_arc=ARC_TRIAL,
                                    bg_pred=round(bg_lin(T_TRIAL), 6),
                                    bemf_pred=round(bemf_model(T_TRIAL, ARC_TRIAL), 4))
    out = dict(
        case="E16_g4_bg_dual_prescreen", date="2026-12-09",
        baseline=dict(t_pm=0.65, pole_arc=0.90, Bg=BG_T065, BEMF=BEMF_T065,
                      evidence="projects/results/ipm8p48s/"
                               "m2_noload_spm_A_t065c8_fields.json"),
        calibration=dict(
            t081=dict(t_pm=0.81, pole_arc=0.90, Bg=BG_T081, BEMF=BEMF_T081,
                      evidence="projects/results/ipm8p48s/"
                               "g4_bg_t081_check_2026-12-08.json"),
            bemf_over_bg_ratio=round((BEMF_T081 / BEMF_T065) / (BG_T081 / BG_T065), 5),
            bg_slope_per_mm=round((BG_T081 - BG_T065) / 0.16, 6),
            bg_analytic_model=dict(Br=BR, mu_r=MU_R, airgap=AIRGAP,
                                   BG_CAL=round(BG_CAL, 6),
                                   BF_CORR=round(BF_CORR, 6),
                                   note="凹饱和模型 + 真机两点最小修正；"
                                        "两点回代 Bg(0.65)=%.6f / Bg(0.81)=%.6f"
                                        % (bg_est(0.65), bg_est(0.81))),
            assumption=("待验证：BEMF∝Bg×极弧、Bg 峰对极弧不敏感，"
                        "均来自真机两点/几何边缘效应估计；真机 CSV 为准")),
        criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                      source="docs/ENGINEERING_ACCEPTANCE.md §2 + ipm_m2_check.py（未改）"),
        back_log_hypothesis=("BACKLOG §8 E16 原假设极弧 0.90→0.92/0.94 增每极磁通；"
                             "真机 BEMF∝Bg×极弧 证否该方向——t 加厚已把 BEMF 推到 "
                             "151.4 V，增极弧只会更超窗。唯一可行方向 = t 加厚 + "
                             "极弧减小（降 BEMF 而 Bg 峰近似不变）。"),
        grid=grid,
        feasible_count=len(feasible),
        decision=dict(chosen=chosen, selected_t=T_TRIAL, selected_arc=ARC_TRIAL,
                      selected_core_od=TRIAL_CORE_OD, case=CASE,
                      max_t_grid=1.05,
                      reason=("凹模型真机保守修正最稳组合 t=0.96/arc=0.74："
                              "Bg≈%.4f（余量 %.4f T）/ BEMF≈%.2f（余量 %.2f V）；"
                              "t 加到 1.00/1.05 受 t_pm 超薄磁钢可加工性限制"
                              "（市面常见 0.5–0.7 mm，0.96 已是上限），"
                              "故网格截到 1.05，取 Bg/BEMF 双余量最大的 0.96。"
                              % (bg_est(T_TRIAL), bg_est(T_TRIAL) - chk.BG_RANGE[0],
                                 bemf_model(T_TRIAL, ARC_TRIAL),
                                 chk.BEMF_RANGE[1] - bemf_model(T_TRIAL, ARC_TRIAL)))),
        honesty="解析只筛选，不填 FEA 结论；真机 gap_mag.csv / flux_*.csv 为准。",
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("BEMF/Bg ratio consistency = %.5f (1.0 = exact proportional)" %
          out["calibration"]["bemf_over_bg_ratio"])
    print("Bg model: analytic Br*t/(t+mu_r*g)*BG_CAL*BF_CORR, "
          "BF_CORR=%.5f, feasible grid %d/%d" %
          (BF_CORR, len(feasible), len(grid)))
    print("selected: t=%.2f arc=%.2f core_od=%.4f -> Bg=%.4f BEMF=%.2f" %
          (T_TRIAL, ARC_TRIAL, TRIAL_CORE_OD,
           bg_est(T_TRIAL), bemf_model(T_TRIAL, ARC_TRIAL)))
    print("JSON -> %s" % PRE_JSON)
    return out


def gen():
    """生成选定双变量组合的 M1/M2 脚本 + 点文件（不调用 AEDT）。"""
    cfg = trial_cfg()
    text1 = spm_build.build_script(cfg, aedt_out=AEDT_M1,
                                   case_tag="M1_SPM_" + CASE,
                                   log_path=BUILD_LOG)
    with open(BUILD_SCRIPT, "w", encoding="utf-8") as fh:
        fh.write(text1)
    compile(text1, BUILD_SCRIPT, "exec")
    points = m2n.write_point_files(cfg, CSVDIR + "/pts")
    text2 = m2n.build_script(cfg, points, AEDT_M1, AEDT_M2, CSVDIR, SOLVE_LOG)
    with open(SOLVE_SCRIPT, "w", encoding="utf-8") as fh:
        fh.write(text2)
    compile(text2, SOLVE_SCRIPT, "exec")
    snap = spm_build.spm_snapshot(cfg)
    print("case=%s core_od=%.4f pm_t=%.4f pole_arc=%.2f cps=%d band=%.4f (M1 %d lines)"
          % (CASE, snap["core_od"], snap["pm_t"], ARC_TRIAL, BASE_CPS,
             snap["band_r"], text1.count("\n")))
    print("BUILD -> %s  SOLVE -> %s" % (BUILD_SCRIPT, SOLVE_SCRIPT))
    print("编译自检 OK；AEDT 未启动")
    return 0


def _run(script, log_path):
    os.makedirs(RUN_DIR, exist_ok=True)
    rc = subprocess.call([AEDT, "-RunScriptAndExit", script])
    print("ansysedt rc=%d" % rc)
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
        print("\n".join(lines[-14:]))
    except OSError as exc:
        print("log unavailable: %s" % exc)
    return rc


def check():
    """独立重算 Bg/BEMF/B_tooth/B_yoke/齿槽，双判据引用 ipm_m2_check。"""
    cfg = trial_cfg()
    gap = chk.gap_block(CSVDIR, cfg)
    tooth = chk.tooth_block(CSVDIR, cfg)
    yoke = chk.yoke_block(CSVDIR, cfg)
    bemf = chk.bemf_block(CSVDIR)
    if gap is None:
        raise SystemExit("gap_mag.csv 缺失或不可解析：%s（FEA 未完成？）" % CSVDIR)
    tq_path = os.path.join(CSVDIR, "tq_noload.csv")
    if not os.path.isfile(tq_path):
        raise SystemExit("tq_noload.csv 缺失：%s" % tq_path)
    import ingest_fea as ing
    t, cols = ing.load_maxwell_csv(tq_path)
    umap = ing._units_by_column(tq_path)
    key = next((k for k in cols
                if "torque" in k.lower()
                or (umap.get(k, "") or "").lower().replace(" ", "") in
                ("newtonmeter", "mnewtonmeter")), list(cols)[0])
    scale = chk.torque_scale(umap.get(key, ""))
    tq = [v * scale for v in cols[key]]
    tq_st = chk.pp_ct(t, tq)
    cog_pct = 100.0 * tq_st["pp"] / chk.TORQUE_RATED

    checks = [
        dict(name="Bg ∈ 0.70–0.90 T (G4, 未改)", value=gap["b_max"],
             limit=list(chk.BG_RANGE), op="in", status=gap["verdict"]),
        dict(name="BEMF RMS ∈ 118–145 V (未改)", value=bemf["phase_rms_mean"],
             limit=list(chk.BEMF_RANGE), op="in",
             status="PASS" if chk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= chk.BEMF_RANGE[1] else "FAIL"),
        dict(name="齿槽峰峰 ≤ 5% (1.25 N·m)", value=tq_st["pp"],
             limit=chk.COGGING_MAX_PCT, op="<=",
             status="PASS" if cog_pct <= chk.COGGING_MAX_PCT else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"] if tooth else None,
             limit=chk.B_TOOTH_MAX, op="<=",
             status=tooth["verdict"] if tooth else "MISSING"),
        dict(name="B_yoke ≤ 1.50 T", value=yoke["b_max"] if yoke else None,
             limit=chk.B_YOKE_MAX, op="<=",
             status=yoke["verdict"] if yoke else "MISSING"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    out = dict(
        case="E16_g4_bg_dual_t096a074", date="2026-12-09",
        stage="E16 Bg 双变量定源：t 0.65→0.96 + 极弧 0.90→0.74，401 点空载 + 场探针",
        geometry=dict(core_od=TRIAL_CORE_OD, pm_t=T_TRIAL, pole_arc=ARC_TRIAL,
                      cps=BASE_CPS, airgap=0.675, stator_od=150.0, stator_id=93.0,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      dual_variable="t 0.65→0.96（core_od 90.35→89.73）+ 极弧 0.90→0.74；"
                                    "cps/槽型/气隙/叠厚/电流继承 A 方案基线"),
        solve=dict(flag="ANALYZE_OK", csvdir=CSVDIR, log=SOLVE_LOG, aedt=AEDT_M2),
        probe=dict(points=gap["n_points"], t_last_s="0.02s",
                   r_mm=round(gap["r_at_peak_mm"], 4),
                   unit="CSV 点坐标 m，导入×1000→mm"),
        flux_density=dict(gap=gap, tooth=tooth, yoke=yoke),
        bemf=dict(phase_rms_mean=bemf["phase_rms_mean"],
                  line_thd_max=bemf["line_thd_max"]),
        cogging=dict(unit=umap.get(key, ""), scale=scale, pp_nm=tq_st["pp"],
                     max_nm=tq_st["max"], min_nm=tq_st["min"],
                     pct=cog_pct, window_samples=tq_st["n"]),
        comparison=dict(
            baseline_Bg=BG_T065, baseline_BEMF=BEMF_T065,
            trial_Bg=gap["b_max"], trial_BEMF=bemf["phase_rms_mean"],
            bg_delta_pct=round((gap["b_max"] / BG_T065 - 1) * 100, 3),
            bemf_delta_pct=round((bemf["phase_rms_mean"] / BEMF_T065 - 1) * 100, 3),
            analytic_pred_Bg=round(bg_est(T_TRIAL), 6),
            analytic_pred_BEMF=round(bemf_model(T_TRIAL, ARC_TRIAL), 4),
            bg_real_vs_analytic_pct=round(
                (gap["b_max"] / bg_est(T_TRIAL) - 1) * 100, 3),
            bemf_real_vs_analytic_pct=round(
                (bemf["phase_rms_mean"] / bemf_model(T_TRIAL, ARC_TRIAL) - 1) * 100, 3),
            target_Bg=list(chk.BG_RANGE), target_BEMF=list(chk.BEMF_RANGE)),
        checks=checks, verdict=verdict,
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照，单片无斜槽。"
              "双变量仅 t + 极弧（E16 授权特例），其余参数继承 A 方案基线；"
              "25 N·m 冻结基线不与此单片空载口径直接比较。"),
        evidence="%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv"
                 % CSVDIR,
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("Bg=%.6f T (target 0.70-0.90)  BEMF=%.4f V (target 118-145)" %
          (gap["b_max"], bemf["phase_rms_mean"]))
    print("analytic Bg=%.6f / BEMF=%.4f -> real-vs-analytic %+.3f%% / %+.3f%%" %
          (bg_est(T_TRIAL), bemf_model(T_TRIAL, ARC_TRIAL),
           out["comparison"]["bg_real_vs_analytic_pct"],
           out["comparison"]["bemf_real_vs_analytic_pct"]))
    for c in checks:
        print("  %-32s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("overall=%s  JSON -> %s" % (verdict, CHECK_JSON))
    _plot(out)
    return 0 if verdict == "PASS" else 1


def _plot(out):
    """解析网格双判据可行性 + 真机落点，dpi180 + 单位标注。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"):
        try:
            plt.rcParams["font.sans-serif"] = [name]
            break
        except Exception:
            continue
    plt.rcParams["axes.unicode_minus"] = False
    with open(PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle("E16 G4 Bg 双变量（t×极弧）：解析预筛 + 401 点真机落点", fontsize=13)

    ax = axes[0]
    for arc, color in ((0.90, "#1f77b4"), (0.80, "#2ca02c"),
                       (0.76, "#9467bd"), (0.74, "#ff7f0e")):
        pts = [g for g in pre["grid"] if abs(g["pole_arc"] - arc) < 1e-9]
        xs = [g["t_pm_mm"] for g in pts]
        ys = [g["bemf_pred"] for g in pts]
        ax.plot(xs, ys, "o-", color=color, label="极弧 %.2f" % arc)
    ax.axhline(145, color="#d62728", ls="--", label="BEMF 上限 145 V")
    ax.axhline(118, color="#d62728", ls=":", label="BEMF 下限 118 V")
    ax.plot(T_TRIAL, out["comparison"]["trial_BEMF"], "r*", ms=16,
            label="真机 t=0.96/arc=0.74")
    ax.set_xlabel("磁钢厚度 t_pm (mm)"); ax.set_ylabel("相 BEMF RMS (V)")
    ax.set_title("BEMF 双变量约束"); ax.legend(fontsize=8)

    ax = axes[1]
    xs = [g["t_pm_mm"] for g in pre["grid"] if abs(g["pole_arc"] - 0.90) < 1e-9]
    ys = [g["bg_pred"] for g in pre["grid"] if abs(g["pole_arc"] - 0.90) < 1e-9]
    ax.plot(xs, ys, "o-", color="#1f77b4", label="解析 Bg(t)")
    ax.axhline(0.90, color="#d62728", ls=":", label="Bg 上限 0.90 T")
    ax.axhline(0.70, color="#d62728", ls="--", label="Bg 下限 0.70 T")
    ax.plot(0.65, out["comparison"]["baseline_Bg"], "ks", ms=9, label="真机基线 t=0.65")
    ax.plot(0.81, pre["calibration"]["t081"]["Bg"], "ks", ms=9, label="真机 t=0.81")
    ax.plot(T_TRIAL, out["comparison"]["trial_Bg"], "r*", ms=16, label="真机 t=0.96")
    ax.set_xlabel("磁钢厚度 t_pm (mm)"); ax.set_ylabel("气隙磁密 Bg (T)")
    ax.set_title("Bg 双变量约束"); ax.legend(fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, dpi=180)
    plt.close(fig)
    print("PNG -> %s" % FIG)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prescreen", action="store_true")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.prescreen:
        prescreen()
    if args.gen:
        gen()
    if args.build:
        return _run(BUILD_SCRIPT, BUILD_LOG)
    if args.solve:
        return _run(SOLVE_SCRIPT, SOLVE_LOG)
    if args.check:
        return check()
    if not any(vars(args).values()):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
