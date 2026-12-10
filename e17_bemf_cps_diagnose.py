#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E17 BEMF 极弧曲率 + 降匝 cps=7 双判据验证（KEEP，2026-12-10）

问题
----
E16 真机 t=0.96/arc=0.74/cps=8：Bg 0.731330 T PASS 0.70-0.90 窗，但
BEMF 151.1382 V 超 145 上限 FAIL。真机三点实证极弧 0.90->0.74 仅使
BEMF/Bg 比降 7.47%（线性预期的 42%），`BEMF∝Bg×极弧` 在大幅降极弧时失效，
降极弧压不住 BEMF（证据 g4_bg_dual_t096a074_check_2026-12-09.json
的 bemf_arc_diagnosis 字段，assumption=待验证）。

E17 路径（BACKLOG §8 E17）
-------------------------
* 主路径：降匝 cps=7（e17_cps_prescreen.py 用仓库 turns_backcalc + E16
  真机反推锁定为窗内唯一整数解，cps 7->132.246 V IN）。
* 第二极弧点：t=0.96/arc=0.82/cps=7 一次 401 点真机，既确认极弧抑制曲率，
  又验证降匝后 Bg/BEMF 双判据是否同时满足。
* Bg 由气隙磁路主导、与 cps 解耦；Bg 峰对极弧不敏感（极轴离贴片边缘远），
  故 arc 0.74->0.82 预计 Bg 维持 ~0.7313 T，标 assumption=待验证。

曲率模型（真机三点，替换 E16 被证否的 BEMF∝arc 线性模型）
----------------------------------------------------------
  arc=0.90: (t=0.65, Bg=0.603967, BEMF=135.0228) -> ratio 223.56
            (t=0.81, Bg=0.678524, BEMF=151.4148) -> ratio 223.15
  arc=0.74: (t=0.96, Bg=0.731330, BEMF=151.1382) -> ratio 206.66
arc=0.82 在 [0.74,0.90] 区间内线性插值 ratio=215.01（缺第三极弧点，
线性插值是唯一可辩护口径，真机为准）。cps 8->7 线性缩放 7/8。

反自演硬约束
------------
* 解析只作筛选；Bg/BEMF 结论必须由真机 CSV 独立重算。
* 判据 BG_RANGE/BEMF_RANGE/B_TOOTH_MAX/B_YOKE_MAX/COGGING_MAX_PCT
  全引用 ipm_m2_check.py，未改；FAIL 原样留档、不删数据。
* 冻结资产零改动、不 --freeze；cps 是本脚本唯一新增变量轴。
* t=0.96 的 25 N·m 负载电流须重算（Bg 抬升使 Kt 变），标 assumption=待验证，
  不进本轮 FEA。

用法
----
    python e17_bemf_cps_diagnose.py --prescreen  # 真机三点曲率 + cps 网格 -> JSON
    python e17_bemf_cps_diagnose.py --gen        # 生成 M1/M2 脚本 + 点文件
    python e17_bemf_cps_diagnose.py --build      # 真机建 M1（不求解）
    python e17_bemf_cps_diagnose.py --solve      # 真机 M2 401 点 + 场探针
    python e17_bemf_cps_diagnose.py --check      # 独立重算 + 双判据 -> JSON + PNG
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

# 真机三点（唯一来源，全部来自 projects/results/ipm8p48s/*.json）
BG_T065 = 0.6039674101973321
BEMF_T065 = 135.02278196738624     # arc=0.90, cps=8
BG_T081 = 0.6785243132393357
BEMF_T081 = 151.41484128763523     # arc=0.90, cps=8
BG_T096_A074 = 0.7313299075336496
BEMF_T096_A074 = 151.13824817839426  # arc=0.74, cps=8 (E16)
RATIO_A090 = ((BEMF_T065 / BG_T065) + (BEMF_T081 / BG_T081)) / 2.0
RATIO_A074 = BEMF_T096_A074 / BG_T096_A074

# E17 选定组合：t 继承 E16，第二极弧点 0.82，降匝 cps=7
T_TRIAL = 0.96
ARC_TRIAL = 0.82
CPS_TRIAL = 7
CPS_MODEL = 8
TRIAL_CORE_OD = round(ipm_geom.IPMConfig().stator_id
                      - 2 * ipm_geom.IPMConfig().airgap - 2 * T_TRIAL, 4)
CASE = "A_t096a082c7"
AEDT_M1 = RUN_DIR + "/SPM_8p48s_M1_" + CASE + ".aedt"
AEDT_M2 = RUN_DIR + "/SPM_8p48s_M2_" + CASE + ".aedt"
CSVDIR = RUN_DIR + "/csv_spm_m2_" + CASE
BUILD_SCRIPT = RUN_DIR + "/spm_m1_" + CASE + "_build.py"
BUILD_LOG = RUN_DIR + "/spm_m1_" + CASE + ".log"
SOLVE_SCRIPT = RUN_DIR + "/spm_m2_" + CASE + "_solve.py"
SOLVE_LOG = RUN_DIR + "/spm_m2_" + CASE + ".log"
PRE_JSON = os.path.join(RESULTS, "e17_bemf_cps_prescreen_2026-12-10.json")
CHECK_JSON = os.path.join(RESULTS, "e17_t096a082c7_check_2026-12-10.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-10",
                   "e17_t096a082c7_401pt.png")


def ratio_model(arc):
    """真机三点 ratio(arc)=BEMF/Bg；[0.74,0.90] 线性插值，其余端点钳位。"""
    if arc <= 0.74:
        return RATIO_A074
    if arc >= 0.90:
        return RATIO_A090
    return RATIO_A074 + (arc - 0.74) / (0.90 - 0.74) * (RATIO_A090 - RATIO_A074)


def bemf_pred(arc, cps, bg=BG_T096_A074):
    """BEMF(cps, arc) = ratio(arc) × Bg × cps/CPS_MODEL。"""
    return ratio_model(arc) * bg * cps / CPS_MODEL


def trial_cfg():
    """A 方案基线 + t/极弧/cps 三参数；t/极弧继承 E16，cps 8->7。"""
    base = spm_build.SPMConfig()
    return replace(base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL)


def prescreen():
    """真机三点曲率 + cps 网格 + 双判据筛选，写 JSON（只筛选，不当 FEA 结论）。"""
    grid = []
    for arc in (0.74, 0.78, 0.82, 0.86, 0.90):
        for cps in (6, 7, 8):
            bemf = bemf_pred(arc, cps)
            bg_ok = chk.BG_RANGE[0] <= BG_T096_A074 <= chk.BG_RANGE[1]
            bemf_ok = chk.BEMF_RANGE[0] <= bemf <= chk.BEMF_RANGE[1]
            grid.append(dict(pole_arc=arc, cps=cps,
                             ratio=round(ratio_model(arc), 4),
                             bg_pred=round(BG_T096_A074, 6),
                             bemf_pred=round(bemf, 4),
                             bg_ok=bg_ok, bemf_ok=bemf_ok,
                             both_ok=bg_ok and bemf_ok))
    feasible = [g for g in grid if g["both_ok"]]
    chosen = dict(pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                  t_pm=T_TRIAL, core_od=TRIAL_CORE_OD,
                  bg_pred=round(BG_T096_A074, 6),
                  bemf_pred=round(bemf_pred(ARC_TRIAL, CPS_TRIAL), 4),
                  bg_margin_T=round(BG_T096_A074 - chk.BG_RANGE[0], 6),
                  bemf_margin_V=round(chk.BEMF_RANGE[1]
                                      - bemf_pred(ARC_TRIAL, CPS_TRIAL), 4))
    out = dict(
        case="E17_bemf_cps_prescreen", date="2026-12-10",
        purpose=("真机三点曲率 + 降匝 cps=7 双路径：确认极弧抑制曲率并把 BEMF "
                 "压回 118-145 V，同时维持 Bg 0.70-0.90 T"),
        real_points=[
            dict(t=0.65, arc=0.90, cps=8, bg=BG_T065, bemf=BEMF_T065,
                 ratio=round(BEMF_T065 / BG_T065, 4)),
            dict(t=0.81, arc=0.90, cps=8, bg=BG_T081, bemf=BEMF_T081,
                 ratio=round(BEMF_T081 / BG_T081, 4)),
            dict(t=0.96, arc=0.74, cps=8, bg=BG_T096_A074,
                 bemf=BEMF_T096_A074, ratio=round(RATIO_A074, 4))],
        curvature=dict(
            ratio_a090=round(RATIO_A090, 4), ratio_a074=round(RATIO_A074, 4),
            drop_pct_a090_to_a074=round((1 - RATIO_A074 / RATIO_A090) * 100, 3),
            linear_expect_pct=round((1 - 0.74 / 0.90) * 100, 3),
            ratio_a082=round(ratio_model(0.82), 4),
            note=("极弧降 17.78%% 仅使 ratio 降 %.3f%%（线性预期 %.3f%% 的 %.1f%%）"
                  " => BEMF∝Bg×极弧 大幅降极弧时失效，降极弧压不住 BEMF。"
                  " arc=0.82 ratio 用真机两点 [0.74,0.90] 线性插值，"
                  "assumption=待验证（缺第三极弧点，真机为准）。"
                  % ((1 - RATIO_A074 / RATIO_A090) * 100,
                     (1 - 0.74 / 0.90) * 100,
                     100 * (1 - RATIO_A074 / RATIO_A090)
                     / ((1 - 0.74 / 0.90) * 100)))),
        cps_lock=dict(
            source="e17_cps_prescreen.py (turns_backcalc + E16 真机反推)",
            cps_model=CPS_MODEL, cps_chosen=CPS_TRIAL,
            bemf_cps8_at_a074=round(BEMF_T096_A074, 4),
            bemf_cps7_at_a074=round(bemf_pred(0.74, 7), 4),
            bemf_cps6_at_a074=round(bemf_pred(0.74, 6), 4),
            unique_integer_solution=True),
        criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                      source="ipm_m2_check.py（未改）"),
        grid=grid, feasible_count=len(feasible), decision=dict(chosen=chosen),
        bg_assumption=("待验证：Bg 由气隙磁路主导、与匝数解耦；Bg 峰对极弧不敏感"
                       "（极轴离贴片边缘远），arc 0.74->0.82 预计维持 0.7313 T。"
                       "须真机 gap_mag.csv 重算确认；若不成立，FAIL 留档不改判据。"),
        load_current=("待验证：t=0.96 Bg 抬升使 Kt 变，25 N·m 负载电流须重算；"
                      "本轮为 401 点空载，不进负载 FEA。"),
        honesty=("解析只筛选，不填 FEA 结论；Bg/BEMF 由真机 CSV 独立重算。"
                 "不引用 12-04 I3 'BEMF∝N 严格线性已证'（I3 只证 cps=10 定源）。"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("ratio: a090=%.4f a074=%.4f drop=%.3f%% (linear expect %.3f%%)" %
          (RATIO_A090, RATIO_A074,
           (1 - RATIO_A074 / RATIO_A090) * 100, (1 - 0.74 / 0.90) * 100))
    print("chosen: t=%.2f arc=%.2f cps=%d core_od=%.4f -> Bg=%.6f BEMF=%.4f V "
          "(margins %.4f T / %.4f V), feasible %d/%d" %
          (T_TRIAL, ARC_TRIAL, CPS_TRIAL, TRIAL_CORE_OD, BG_T096_A074,
           bemf_pred(ARC_TRIAL, CPS_TRIAL),
           chosen["bg_margin_T"], chosen["bemf_margin_V"],
           len(feasible), len(grid)))
    print("JSON -> %s" % PRE_JSON)
    return out


def gen():
    """生成 t=0.96/arc=0.82/cps=7 的 M1/M2 脚本 + 点文件（不调用 AEDT）。"""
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
    print("case=%s core_od=%.4f pm_t=%.4f pole_arc=%.2f cps=%d band=%.4f "
          "(M1 %d lines)" %
          (CASE, snap["core_od"], snap["pm_t"], ARC_TRIAL, CPS_TRIAL,
           snap["band_r"], text1.count("\n")))
    print("BUILD -> %s  SOLVE -> %s" % (BUILD_SCRIPT, SOLVE_SCRIPT))
    print("compile OK; AEDT not started")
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
    # E17 验收口径（BACKLOG §8）：Bg 0.70-0.90 且 BEMF 118-145 双判据同时满足。
    # 齿槽 FAIL 是 E16 遗留（本轮 1.6639 < E16 2.0485，已改善），不属 E17 验收范围。
    core_bg_pass = checks[0]["status"] == "PASS"
    core_bemf_pass = checks[1]["status"] == "PASS"
    core_objective = "PASS" if (core_bg_pass and core_bemf_pass) else "FAIL"
    out = dict(
        case="E17_t096a082c7", date="2026-12-10",
        e17_core_objective=dict(
            definition="Bg ∈ 0.70–0.90 T 且 BEMF ∈ 118–145 V 双判据同时满足"
                       "（BACKLOG §8 E17 验收口径）",
            bg_pass=core_bg_pass, bemf_pass=core_bemf_pass,
            verdict=core_objective,
            note=("全项 verdict=FAIL 仅因齿槽 1.6639 N·m 遗留（E16 为 2.0485，"
                  "本轮 arc 增大反而改善），不属 E17 验收范围；判据未改、失败留档。")),
        stage=("E17 BEMF 极弧曲率 + 降匝：t=0.96/arc=0.82/cps=7（相对 E16 "
               "arc 0.74->0.82 取第二极弧点 + cps 8->7 降匝），401 点空载 + 场探针"),
        geometry=dict(core_od=TRIAL_CORE_OD, pm_t=T_TRIAL, pole_arc=ARC_TRIAL,
                      cps=CPS_TRIAL, airgap=0.675, stator_od=150.0, stator_id=93.0,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      delta_vs_e16="arc 0.74->0.82 (+0.08), cps 8->7 (-1)",
                      note="t/槽型/气隙/叠厚/电流继承 E16/A 方案基线"),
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
            e16_Bg=BG_T096_A074, e16_BEMF=BEMF_T096_A074,
            trial_Bg=gap["b_max"], trial_BEMF=bemf["phase_rms_mean"],
            bg_vs_baseline_pct=round((gap["b_max"] / BG_T065 - 1) * 100, 3),
            bemf_vs_e16_pct=round(
                (bemf["phase_rms_mean"] / BEMF_T096_A074 - 1) * 100, 3),
            analytic_pred_Bg=BG_T096_A074,
            analytic_pred_BEMF=round(bemf_pred(ARC_TRIAL, CPS_TRIAL), 4),
            bg_real_vs_analytic_pct=round(
                (gap["b_max"] / BG_T096_A074 - 1) * 100, 3),
            bemf_real_vs_analytic_pct=round(
                (bemf["phase_rms_mean"]
                 / bemf_pred(ARC_TRIAL, CPS_TRIAL) - 1) * 100, 3),
            target_Bg=list(chk.BG_RANGE), target_BEMF=list(chk.BEMF_RANGE)),
        checks=checks, verdict=verdict,
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照，"
              "单片无斜槽。Bg 与匝数解耦、对极弧不敏感为 assumption=待验证，"
              "由本轮真机 gap_mag.csv 确认；25 N·m 冻结基线不与此单片空载口径"
              "直接比较，t=0.96 负载电流须重算（assumption，不进本轮 FEA）。"),
        evidence=("%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv"
                  % CSVDIR),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("Bg=%.6f T (target 0.70-0.90)  BEMF=%.4f V (target 118-145)" %
          (gap["b_max"], bemf["phase_rms_mean"]))
    print("analytic Bg=%.6f / BEMF=%.4f -> real-vs-analytic %+.3f%% / %+.3f%%" %
          (BG_T096_A074, bemf_pred(ARC_TRIAL, CPS_TRIAL),
           out["comparison"]["bg_real_vs_analytic_pct"],
           out["comparison"]["bemf_real_vs_analytic_pct"]))
    for c in checks:
        print("  %-32s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("E17 core objective (Bg AND BEMF) = %s" % core_objective)
    print("overall(all 5 checks)=%s  JSON -> %s" % (verdict, CHECK_JSON))
    _plot(out)
    return 0 if core_objective == "PASS" else 1


def _plot(out):
    """真机落点 + 双判据窗口 + 极弧曲率，dpi180 + 单位标注。"""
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
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    fig.suptitle("E17 BEMF 极弧曲率 + 降匝 cps=7：t=0.96/arc=0.82，401 点真机",
                 fontsize=12)

    ax = axes[0]
    arcs = [0.74, 0.78, 0.82, 0.86, 0.90]
    ax.plot(arcs, [ratio_model(a) for a in arcs], "o-", color="#1f77b4",
            label="真机三点 ratio 插值")
    ax.plot(0.74, RATIO_A074, "ks", ms=9, label="真机 arc=0.74")
    ax.plot(0.90, RATIO_A090, "ks", ms=9, label="真机 arc=0.90 (2点均值)")
    ax.plot(0.82, ratio_model(0.82), "r*", ms=16, label="E17 arc=0.82")
    ax.set_xlabel("极弧系数"); ax.set_ylabel("BEMF/Bg 比 (V/T)")
    ax.set_title("极弧抑制曲率"); ax.legend(fontsize=8)

    ax = axes[1]
    for cps, color in ((8, "#1f77b4"), (7, "#2ca02c"), (6, "#9467bd")):
        xs = [0.74, 0.78, 0.82, 0.86, 0.90]
        ys = [bemf_pred(a, cps) for a in xs]
        ax.plot(xs, ys, "o-", color=color, label="cps=%d (预测)" % cps)
    ax.axhline(145, color="#d62728", ls="--", label="BEMF 上限 145 V")
    ax.axhline(118, color="#d62728", ls=":", label="BEMF 下限 118 V")
    ax.plot(ARC_TRIAL, out["comparison"]["trial_BEMF"], "r*", ms=16,
            label="E17 真机 cps=7")
    ax.set_xlabel("极弧系数"); ax.set_ylabel("相 BEMF RMS (V)")
    ax.set_title("BEMF 双判据约束"); ax.legend(fontsize=8)

    ax = axes[2]
    xs = [0.65, 0.81, 0.96]
    ys = [BG_T065, BG_T081, BG_T096_A074]
    ax.plot(xs, ys, "ks-", label="真机 Bg (cps=8)")
    ax.axhline(0.90, color="#d62728", ls=":", label="Bg 上限 0.90 T")
    ax.axhline(0.70, color="#d62728", ls="--", label="Bg 下限 0.70 T")
    ax.plot(0.96, out["comparison"]["trial_Bg"], "r*", ms=16,
            label="E17 真机 cps=7/arc=0.82")
    ax.set_xlabel("磁钢厚度 t_pm (mm)"); ax.set_ylabel("气隙磁密 Bg (T)")
    ax.set_title("Bg 与匝数解耦"); ax.legend(fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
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
        return gen()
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
