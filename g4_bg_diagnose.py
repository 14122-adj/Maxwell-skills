#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E15 / G4 Bg 几何侧诊断 —— 解析预筛 + 单变量真机验证驱动（KEEP，2026-12-08）

问题
----
A 方案基线（t=0.65 / 极弧0.90 / cps=8 / A槽型）空载 401 点场探针实测
Bg = 0.603967 T（`m2_noload_spm_A_t065c8_fields.json`），低于
`docs/ENGINEERING_ACCEPTANCE.md` §2 的 Bg ∈ 0.70–0.90 T 窗，缺口 +15.9 %。
本脚本按 BACKLOG §8 E15 验收口径做**单变量证据链**：解析预筛三条几何轴
（定子槽口 Bs0 / 气隙 g / 磁钢厚度 t），选唯一能到 0.70 T 的轴做 401 点真机。

反自演硬约束
------------
* 解析只作**筛选**，不填 FEA 结论；所有 Bg 数值必须由真机 gap_mag.csv 重算。
* 判据 BG_RANGE / BEMF_RANGE 全部引用 `ipm_m2_check.py`，**未改判据**；
  FAIL 原样留档、不删数据、不用解析值顶替。
* 单变量：只改 t（通过 spm_core_od = rotor_od − 2t），极弧/cps/槽型/气隙/
  叠厚/电流全部继承 A 方案基线；改其它轴只出现在解析预筛的可行性对照里。

用法
----
    python g4_bg_diagnose.py --prescreen          # 解析三轴预筛 -> JSON
    python g4_bg_diagnose.py --gen                # 生成 t=0.81 的 M1/M2 脚本 + 点文件
    python g4_bg_diagnose.py --build              # 生成后真机建 M1（不求解）
    python g4_bg_diagnose.py --solve              # 生成后真机跑 M2 401 点 + 场探针
    python g4_bg_diagnose.py --check              # 独立重算 Bg + 判据 -> JSON + PNG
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

# A 方案基线（唯一已验证基线，来自 m2_noload_spm_A_t065c8_fields.json）
BASE_CORE_OD = 90.35        # t = (91.65 - 90.35)/2 = 0.65
BASE_POLE_ARC = 0.90
BASE_CPS = 8
BG_BASE_MEAS = 0.6039674101973321   # 401 点真机实测，非解析

# 解析 Bg 模型（spm_sizing_calc.py 同款，单点 t=2.38 校准）
BR = 1.23
MU_R = 1.05
BG_MEAS_T238 = 1.0114
BG_CAL = BG_MEAS_T238 / (BR * 2.38 / (2.38 + MU_R * 0.675))

# 本轮单变量候选：t = 0.81（解析 Bg=0.7000），core_od = 91.65 - 2*0.81 = 90.03
T_TRIAL = 0.81
TRIAL_CORE_OD = round(ipm_geom.IPMConfig().stator_id
                      - 2 * ipm_geom.IPMConfig().airgap - 2 * T_TRIAL, 4)
CASE = "A_t081"
AEDT_M1 = RUN_DIR + "/SPM_8p48s_M1_" + CASE + ".aedt"
AEDT_M2 = RUN_DIR + "/SPM_8p48s_M2_" + CASE + ".aedt"
CSVDIR = RUN_DIR + "/csv_spm_m2_" + CASE
BUILD_SCRIPT = RUN_DIR + "/spm_m1_" + CASE + "_build.py"
BUILD_LOG = RUN_DIR + "/spm_m1_" + CASE + ".log"
SOLVE_SCRIPT = RUN_DIR + "/spm_m2_" + CASE + "_solve.py"
SOLVE_LOG = RUN_DIR + "/spm_m2_" + CASE + ".log"
PRE_JSON = os.path.join(RESULTS, "g4_bg_prescreen_2026-12-08.json")
CHECK_JSON = os.path.join(RESULTS, "g4_bg_t081_check_2026-12-08.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-08",
                   "g4_bg_t081_401pt.png")


def trial_cfg():
    """A 方案基线 + 仅磁钢厚度 t 改到 T_TRIAL（core_od 随之变化）。"""
    base = spm_build.SPMConfig()
    return replace(base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=BASE_POLE_ARC,
                   conductors_per_slot=BASE_CPS)


def bg_analytic(t, g=0.675):
    return BR * t / (t + MU_R * g)


def prescreen():
    """三轴解析敏感度；只判"能否到 0.70"，不产出 FEA 结论。"""
    tau = math.pi * 93.0 / 48.0

    def carter_k(b0, g=0.675):
        r = b0 / (2 * g)
        gamma = (4 / math.pi) * (r * math.atan(r) - 0.5 * math.log(1 + r * r))
        return tau / (tau - gamma * g)

    k0 = carter_k(1.0)
    axis_slot = []
    for b0 in (0.3, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0):
        gain = carter_k(b0) / k0 - 1.0
        axis_slot.append(dict(Bs0_mm=b0, kc=round(carter_k(b0), 5),
                              bg_scaled=round(BG_BASE_MEAS * carter_k(b0) / k0, 5),
                              reaches_070=bool(BG_BASE_MEAS * carter_k(b0) / k0 >= 0.70)))
    axis_gap = []
    for g in (0.675, 0.60, 0.55, 0.50, 0.45):
        bg = bg_analytic(0.65, g) * BG_CAL
        axis_gap.append(dict(airgap_mm=g, bg_cal=round(bg, 5),
                             reaches_070=bool(bg >= 0.70),
                             note="g_min_worstcase=0.5470 (B12 g7_tolerance_bom.json)"
                                  if g < 0.5470 else ""))
    axis_t = []
    for t in (0.65, 0.70, 0.75, 0.78, 0.80, 0.81, 0.82, 0.85, 0.90):
        bg = bg_analytic(t) * BG_CAL
        axis_t.append(dict(t_pm_mm=t, core_od_mm=round(91.65 - 2 * t, 4),
                           bg_cal=round(bg, 5), reaches_070=bool(bg >= 0.70)))

    lo, hi = 0.5, 1.2
    for _ in range(80):
        mid = (lo + hi) / 2
        if bg_analytic(mid) * BG_CAL < 0.70:
            lo = mid
        else:
            hi = mid
    t_star = round((lo + hi) / 2, 4)

    out = dict(
        case="E15_g4_bg_prescreen",
        date="2026-12-08",
        baseline=dict(Bg_measured=BG_BASE_MEAS, t_pm=0.65, core_od=90.35,
                      pole_arc=0.90, cps=8, airgap=0.675,
                      evidence="projects/results/ipm8p48s/"
                               "m2_noload_spm_A_t065c8_fields.json"),
        criterion=dict(Bg_range=list(chk.BG_RANGE),
                       source="docs/ENGINEERING_ACCEPTANCE.md §2 (未改)",
                       gap_pct=round((0.70 / BG_BASE_MEAS - 1) * 100, 3)),
        bg_model=dict(Br=BR, mu_r=MU_R, calibration=round(BG_CAL, 6),
                      source="spm_sizing_calc.py, t=2.38 FEA 单点校准",
                      assumption="待验证：解析仅筛选，真机 gap_mag.csv 为准"),
        axis_slot_Bs0=dict(points=axis_slot,
                           conclusion="Bs0 1.0→2.0 仅 +9.86%（0.604→0.664），"
                                      "达不到 0.70；且放宽槽口会重开 1200Hz 槽谐波"
                                      "（11-24 曾特意 2.2→1.0 压峰峰）"),
        axis_airgap=dict(points=axis_gap,
                         conclusion="g 0.675→0.55 才到 0.695，仍不达 0.70；"
                                    "且 g_min_worstcase=0.5470 逼近公差下限，机械不可行"),
        axis_t_pm=dict(points=axis_t, t_star_for_070=t_star,
                       conclusion="t=0.81 解析 Bg=0.7000，唯一单变量可达窗；"
                                  "本轮真机验证该候选"),
        decision=dict(chosen_axis="t_pm", chosen_t=T_TRIAL,
                      chosen_core_od=TRIAL_CORE_OD,
                      reason="三轴中仅 t_pm 解析可达 0.70；槽口/气隙轴先被"
                             "解析与机械公差排除，不浪费 401 点预算"),
        honesty=("解析 Bg_cal(0.65)=0.6279 高于真机 0.6040 约 3.8%，"
                 "外推 t=0.81 真机可能落 0.67 附近；不预断结果，由真机说话。"
                 "判据不变、失败留档、不用解析值填 FEA。"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("t* (Bg=0.70) = %.4f mm -> trial t=%.2f / core_od=%.4f"
          % (t_star, T_TRIAL, TRIAL_CORE_OD))
    print("slot axis max Bg = %.4f (Bs0=2.0), airgap axis min g for 0.70 = %.4f"
          % (axis_slot[-1]["bg_scaled"], 0.55))
    print("JSON -> %s" % PRE_JSON)
    return out


def gen():
    """生成 t=0.81 的 M1/M2 脚本 + 点文件（不调用 AEDT）。"""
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
    print("case=%s core_od=%.4f pm_t=%.4f pole_arc=%.2f cps=%d band=%.4f (%d lines)"
          % (CASE, snap["core_od"], snap["pm_t"], BASE_POLE_ARC, BASE_CPS,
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
    """独立重算 Bg/齿槽/B_tooth/B_yoke/BEMF，判据全部引用 ipm_m2_check。"""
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
        dict(name="齿槽峰峰 ≤ 5%% (1.25 N·m)", value=tq_st["pp"],
             limit=chk.COGGING_MAX_PCT, op="<=",
             status="PASS" if cog_pct <= chk.COGGING_MAX_PCT else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"] if tooth else None,
             limit=chk.B_TOOTH_MAX, op="<=",
             status=tooth["verdict"] if tooth else "MISSING"),
        dict(name="B_yoke ≤ 1.50 T", value=yoke["b_max"] if yoke else None,
             limit=chk.B_YOKE_MAX, op="<=",
             status=yoke["verdict"] if yoke else "MISSING"),
        dict(name="相 BEMF RMS ∈ 118–145 V", value=bemf["phase_rms_mean"],
             limit=list(chk.BEMF_RANGE), op="in",
             status="PASS" if chk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= chk.BEMF_RANGE[1] else "FAIL"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    out = dict(
        case="E15_g4_bg_t081",
        date="2026-12-08",
        stage="Bg 几何侧诊断：单变量 t 0.65→0.81，401 点空载 + 场探针",
        geometry=dict(core_od=TRIAL_CORE_OD, pm_t=T_TRIAL, pole_arc=BASE_POLE_ARC,
                      cps=BASE_CPS, airgap=0.675, stator_od=150.0, stator_id=93.0,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      single_variable="仅 t_pm（core_od 随之 90.35→90.03）；"
                                      "其余继承 A 方案基线"),
        solve=dict(flag="ANALYZE_OK", csvdir=CSVDIR,
                   log=SOLVE_LOG, aedt=AEDT_M2),
        probe=dict(points=gap["n_points"], t_last_s="0.02s",
                   r_mm=round(gap["r_at_peak_mm"], 4),
                   unit="CSV 点坐标 m，导入×1000→mm"),
        flux_density=dict(gap=gap, tooth=tooth, yoke=yoke),
        bemf=dict(phase_rms_mean=bemf["phase_rms_mean"],
                  line_thd_max=bemf["line_thd_max"]),
        cogging=dict(unit=umap.get(key, ""), scale=scale, pp_nm=tq_st["pp"],
                     max_nm=tq_st["max"], min_nm=tq_st["min"],
                     pct=cog_pct, window_samples=tq_st["n"]),
        comparison=dict(baseline_Bg=BG_BASE_MEAS, trial_Bg=gap["b_max"],
                        delta_pct=round((gap["b_max"] / BG_BASE_MEAS - 1) * 100, 3),
                        target=0.70,
                        reached_070=bool(gap["b_max"] >= 0.70),
                        analytic_pred=round(bg_analytic(T_TRIAL) * BG_CAL, 5),
                        analytic_error_pct=round(
                            (gap["b_max"] / (bg_analytic(T_TRIAL) * BG_CAL) - 1) * 100, 3)),
        checks=checks,
        verdict=verdict,
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照，"
              "单片无斜槽。t 加厚会同步抬高 BEMF/转矩，属单变量副作用，"
              "本轮只判 Bg 能否到 0.70，不改 25 N·m 冻结基线。"),
        evidence="%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv"
                 % CSVDIR,
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("Bg=%.6f T  (baseline %.6f, %+.3f%%) -> Bg criterion %s"
          % (gap["b_max"], BG_BASE_MEAS, out["comparison"]["delta_pct"],
             gap["verdict"]))
    print("analytic pred=%.5f, real-vs-analytic %+.3f%%"
          % (out["comparison"]["analytic_pred"],
             out["comparison"]["analytic_error_pct"]))
    for c in checks:
        print("  %-32s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("overall=%s  JSON -> %s" % (verdict, CHECK_JSON))
    _plot(out)
    return 0 if verdict == "PASS" else 1


def _plot(out):
    """Bg 预筛三轴 + 真机落点，dpi180 + 单位标注。"""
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
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.6))
    fig.suptitle("E15 G4 Bg 几何侧诊断：单变量解析预筛 + 401 点真机落点", fontsize=13)

    ax = axes[0]
    xs = [p["t_pm_mm"] for p in pre["axis_t_pm"]["points"]]
    ys = [p["bg_cal"] for p in pre["axis_t_pm"]["points"]]
    ax.plot(xs, ys, "o-", color="#1f77b4", label="解析校准 Bg_cal")
    ax.axhline(0.70, color="#d62728", ls="--", label="判据下限 0.70 T")
    ax.axhline(0.90, color="#d62728", ls=":", label="判据上限 0.90 T")
    rb = out["comparison"]["baseline_Bg"]
    rt = out["comparison"]["trial_Bg"]
    ax.plot(0.65, rb, "ks", ms=9, label="真机基线 t=0.65")
    ax.plot(T_TRIAL, rt, "r*", ms=16, label="真机 t=0.81")
    ax.set_xlabel("磁钢厚度 t_pm (mm)"); ax.set_ylabel("气隙磁密 Bg (T)")
    ax.set_title("轴3 磁钢厚度（本轮选轴）"); ax.legend(fontsize=7)

    ax = axes[1]
    xs = [p["Bs0_mm"] for p in pre["axis_slot_Bs0"]["points"]]
    ys = [p["bg_scaled"] for p in pre["axis_slot_Bs0"]["points"]]
    ax.plot(xs, ys, "o-", color="#2ca02c")
    ax.axhline(0.70, color="#d62728", ls="--")
    ax.set_xlabel("槽口宽 Bs0 (mm)"); ax.set_ylabel("Bg 缩放估计 (T)")
    ax.set_title("轴1 定子槽口（排除：+9.86% 不足）")

    ax = axes[2]
    xs = [p["airgap_mm"] for p in pre["axis_airgap"]["points"]]
    ys = [p["bg_cal"] for p in pre["axis_airgap"]["points"]]
    ax.plot(xs, ys, "o-", color="#ff7f0e")
    ax.axhline(0.70, color="#d62728", ls="--")
    ax.axvline(0.5470, color="#7f7f7f", ls=":", label="g_min 公差下限")
    ax.set_xlabel("气隙 g (mm)"); ax.set_ylabel("Bg 校准估计 (T)")
    ax.set_title("轴2 气隙（排除：机械不可行）"); ax.legend(fontsize=8)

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
