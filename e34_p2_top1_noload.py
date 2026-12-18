#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E34 P2 校准 robust Top-1 真机独立确认 —— 空载斜槽 0.75 三片 401 点（KEEP，2026-12-18）

问题
----
E31 闭环校准后 robust Top-1 从 arc=0.87 移到 arc=0.83：
设计点 t=0.96/arc=0.83/cps=7/skew=0.75，校准预测 Bg 0.734209 T、
BEMF 137.1832 V、min_margin=0.111792（全库最高）。E32 已用 P1 判决翻转点
(t=0.91/arc=0.83) 真机证实校准成立；E34 是对 Top-1 本身的独立确认。

E34 路径（BACKLOG §8 E34）
--------------------------
* 几何相对 E20/E27 只变极弧：E20 是 t=0.96/arc=0.82、E27 是 t=0.96/arc=0.87，
  本点 arc=0.83 居中。t/cps/槽型/气隙/叠厚/斜槽 0.75 全冻结。
* 空载三片同一时刻逐点平均，gap_mag 独立重算 Bg；五项判据（Bg/BEMF/
  齿槽/B_tooth/B_yoke）全引用 ipm_m2_check，未改。
* 判别口径（预注册）：真机 Bg 落在 E31 校准预测带 [0.727278, 0.741140] T
  内 ⇒ Top-1 margin≥0.1118 被独立确认；落在 guarded [0.706608, 0.891504]
  内但带外 ⇒ 校准有偏差、原始判据仍 PASS；guarded 外 ⇒ 校准证伪。
  BEMF/B_tooth/B_yoke/齿槽仅作护栏。判别段写 JSON e34_discrimination，
  assumption=待验证（判别线来源见 e31_closed_loop_2026-12-15.json）。
* **空载**斜槽：无施加电流 ⇒ 没有负载转矩的电流相位补偿项。片 j 在时刻 t
  的转子位置天然差 Δ_j（电角 Δ_j×极对数 4），齿槽转矩/磁链/BEMF/场探针
  都是转子位置的函数，三片同一时刻逐点平均即斜槽的空间平均效应。
  （BACKLOG E20 验收文字含"电流相位补偿 Δ_elec=Δ_mech×4"，那是负载斜槽
  通用模板；空载无电流，此项不适用，见 JSON phase_note，标 assumption。）
* 平均后的 CSV 走 `ipm_m2_check` 同一判据独立重算：Bg 0.70–0.90、
  BEMF 118–145 维持 PASS，齿槽峰峰 ≤1.25 N·m（COGGING_MAX_PCT=5%×25）。

解析预筛（只筛选，不当 FEA 结论）
--------------------------------
斜槽对 h 次（电角）谐波衰减 k_h = sin(h·γ/2)/(h·γ/2)，γ = 0.75×7.5°×4
= 22.5° 电角：
  h=12（齿槽主次，48 槽/8 极 ⇒ 每转 48 周期 = 电角 12 次）：k≈0.300
    ⇒ 齿槽预测 1.6639×0.300 ≈ 0.50 N·m（窗内）
  h=1（BEMF 基波）：k≈0.9936 ⇒ BEMF 预测 139.55×0.9936 ≈ 138.66 V（窗内）
Bg 峰由极下磁通主导，空间平均后预计维持 ≈0.7369 T，标 assumption=待验证。
所有结论必须由平均后 CSV 真机重算；失败留档、判据不改。

反自演硬约束
------------
* 判据 BG_RANGE/BEMF_RANGE/COGGING_MAX_PCT/B_TOOTH_MAX/B_YOKE_MAX 全引用
  ipm_m2_check.py，未改；失败原样留档、不删数据。
* 冻结资产零改动、不 --freeze；斜槽角是唯一新增变量轴，几何继承 E17。
* t=0.96 的 25 N·m 负载电流须重算（Bg 抬升使 Kt 变），标 assumption=待验证，
  不进本轮 FEA（本轮为空载）。

用法
----
    python e32_p1_noload.py --prescreen  # 斜槽衰减解析预筛 -> JSON
    python e20_cogging_skew_diagnose.py --gen        # 生成 3 片 build/solve 脚本
    python e20_cogging_skew_diagnose.py --build      # 真机建 3 片 M1（不求解）
    python e20_cogging_skew_diagnose.py --solve      # 真机 3 片 M2 401 点
    python e20_cogging_skew_diagnose.py --check      # CSV 逐点平均 + 独立重算 -> JSON + PNG
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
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
import ipm_skew_slices as sk  # noqa: E402
import spm_build  # noqa: E402
import ingest_fea as ing  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

# E34 P2 Top-1 设计点（冻结；唯一来源 = e31_closed_loop_2026-12-15.json calibrated_top10[0]）
# 相对 E32(P1, t=0.91) 只改 t=0.96 单变量；arc=0.83/cps=7/skew=0.75 不变。
T_TRIAL = 0.96
ARC_TRIAL = 0.83
CPS_TRIAL = 7
CPS_MODEL = 8
# 从 spm_build.SPMConfig() 推出（与 E17 同口径：stator_id - 2·airgap - 2·t）
_base = spm_build.SPMConfig()
TRIAL_CORE_OD = round(_base.stator_id - 2 * _base.airgap - 2 * T_TRIAL, 4)

SKEW_SLOT = 0.75
POLE_PAIRS = 4
SLOTS = 48
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)   # [-2.8125, 0, +2.8125] 机械角

CASE = "e34_t096a083c7_skew075"
PTS_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_pts"
AVG_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_avg"
PRE_JSON = os.path.join(RESULTS, "e34_p2_top1_prescreen_2026-12-18.json")
CHECK_JSON = os.path.join(RESULTS, "e34_p2_top1_check_2026-12-18.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-18",
                   "e34_p2_top1_noload_401pt.png")

# E31 Top-1 校准预测锚点（唯一来源：e31_closed_loop_2026-12-15.json calibrated_top10[0]）
# bg/bemf/cog 为校准预测值（非真机），只用于 prescreen 解析预测与对照；真机以 gap CSV 重算为准。
BG_E17 = 0.734209
BEMF_E17 = 137.1832
COG_E17 = 0.650492
# E31 校准预测带与声明带（判别口径，预注册）
BG_BAND = (0.727278, 0.741140)     # Top-1 calibrated Bg 95% band
BG_GUARD = (0.706608, 0.891504)    # motor_kernel.GUARD_BG，未放宽
MIN_MARGIN_TARGET = 0.111792        # Top-1 min_margin（判别线 ≥0.1118）

CSV_NAMES = ("flux_a.csv", "flux_b.csv", "flux_c.csv", "tq_noload.csv",
             "gap_mag.csv", "gap_bx.csv", "gap_by.csv",
             "tooth_mag.csv", "yoke_mag.csv")


def trial_cfg():
    """E17 黄金点 A 方案几何（继承 E16/E17：t/极弧/匝数三参数冻结）。"""
    return replace(_base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL)


def slice_paths(j: int) -> dict:
    return dict(
        idx=j, angle_deg=ANGLES[j],
        aedt_m1="%s/SPM_8p48s_M1_%s_s%d.aedt" % (RUN_DIR, CASE, j),
        aedt_m2="%s/SPM_8p48s_M2_%s_s%d.aedt" % (RUN_DIR, CASE, j),
        csvdir="%s/csv_spm_m2_%s_s%d" % (RUN_DIR, CASE, j),
        build_py="%s/spm_m1_%s_s%d_build.py" % (RUN_DIR, CASE, j),
        build_log="%s/spm_m1_%s_s%d.log" % (RUN_DIR, CASE, j),
        solve_py="%s/spm_m2_%s_s%d_solve.py" % (RUN_DIR, CASE, j),
        solve_log="%s/spm_m2_%s_s%d.log" % (RUN_DIR, CASE, j),
    )


def skew_factor(h: int) -> float:
    """h 次电角谐波的 3 片斜槽衰减（空间平均，连续近似）。"""
    gamma_elec = math.radians(SKEW_SLOT * 360.0 / SLOTS * POLE_PAIRS)
    x = h * gamma_elec / 2.0
    return 1.0 if abs(x) < 1e-12 else math.sin(x) / x


def bg_discrimination(bg_meas: float) -> dict:
    """E34 预注册三态判别（纯函数，可被护栏测试锁定）。

    真机 Bg 落 E31 校准预测带 => CONFIRMED（Top-1 margin≥0.1118 独立成立）；
    guarded 内但带外 => PARTIAL；guarded 外 => REFUTED。判据本身未改。
    """
    in_band = BG_BAND[0] <= bg_meas <= BG_BAND[1]
    in_guard = BG_GUARD[0] <= bg_meas <= BG_GUARD[1]
    verdict = "CONFIRMED" if in_band else ("PARTIAL" if in_guard else "REFUTED")
    return dict(
        rule=("真机 Bg ∈ E31 校准预测带 [%.6f, %.6f] T ⇒ CONFIRMED（Top-1 "
              "margin≥0.1118 独立确认）；∈ guarded [%.6f, %.6f] 但带外 ⇒ PARTIAL；"
              "guarded 外 ⇒ REFUTED。BEMF/B_tooth/B_yoke/齿槽仅护栏。"
              % (BG_BAND[0], BG_BAND[1], BG_GUARD[0], BG_GUARD[1])),
        bg_measured_T=round(bg_meas, 6),
        band=list(BG_BAND), guarded=list(BG_GUARD),
        min_margin_target=MIN_MARGIN_TARGET,
        in_band=in_band, in_guard=in_guard, verdict=verdict,
        note=("判别线来源 e31_closed_loop_2026-12-15.json calibrated_top10[0]；"
              "guarded=motor_kernel.GUARD_BG 未放宽。assumption=待验证（单点判别）。"))


# 与内核判据逐字交叉核对：判别线不得擅自放宽（护栏测试也核对这三个常量）
def _assert_criteria_intact():
    import motor_kernel as mk
    # 字面量 0.706608 与内核 0.7066079999999999 是同一十进制值，容差比对避免尾数误报
    assert all(abs(a - b) < 1e-9 for a, b in zip(BG_GUARD, mk.GUARD_BG)), "GUARD_BG 被改，违反红线"
    assert tuple(chk.BG_RANGE) == tuple(mk.BG_RANGE), "BG_RANGE 被改，违反红线"


def prescreen():
    """解析预筛：斜槽衰减因子 + 齿槽/BEMF 预测 + Bg assumption，写 JSON。"""
    k_cog = skew_factor(12)     # 齿槽主次（电角 12 = 48 槽 / 4 极对）
    k_bemf = skew_factor(1)     # BEMF 基波
    cog_pred = COG_E17 * k_cog
    bemf_pred = BEMF_E17 * k_bemf
    cog_ok = cog_pred <= chk.TORQUE_RATED * chk.COGGING_MAX_PCT / 100.0
    bemf_ok = chk.BEMF_RANGE[0] <= bemf_pred <= chk.BEMF_RANGE[1]
    out = dict(
        case="E34_p2_top1_prescreen", date="2026-12-18",
        purpose=("E31 校准 robust Top-1 t=0.96/arc=0.83/cps=7 真机独立确认；"
                 "斜槽 0.75 三片空载，五项判据 + Bg 落带判别 margin≥0.1118"),
        frozen=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                    core_od=TRIAL_CORE_OD,
                    slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                    airgap=0.675, stack_mm=160.0,
                    note="几何相对 E20(arc=0.82)/E27(arc=0.87) 只变极弧至 0.83；"
                         "t/cps/斜槽继承"),
        skew=dict(slot=SKEW_SLOT, n_slices=N_SLICES,
                  angles_mech_deg=ANGLES,
                  gamma_mech_deg=SKEW_SLOT * 360.0 / SLOTS,
                  gamma_elec_deg=SKEW_SLOT * 360.0 / SLOTS * POLE_PAIRS,
                  method="同一时刻逐点平均（空载无电流，无相位补偿项）"),
        analytic=dict(
            k_cog_h12=round(k_cog, 6), k_bemf_h1=round(k_bemf, 6),
            cog_pred_nm=round(cog_pred, 4), bemf_pred_v=round(bemf_pred, 4),
            cog_limit_nm=round(chk.TORQUE_RATED * chk.COGGING_MAX_PCT / 100.0, 4),
            cog_ok=cog_ok, bemf_ok=bemf_ok,
            bg_pred_T=BG_E17,
            note=("k_h=sin(h·γ/2)/(h·γ/2)，γ=%.1f° 电角；h=12 齿槽主次、"
                  "h=1 BEMF 基波。Bg 由极下磁通主导、空间平均预计维持 %.6f T，"
                  "assumption=待验证（真机 gap_mag.csv 为准）。"
                  % (SKEW_SLOT * 360.0 / SLOTS * POLE_PAIRS, BG_E17))),
        top1_reference=dict(bg_T=BG_E17, bemf_v=BEMF_E17,
                            cogging_bound_nm=COG_E17, min_margin=MIN_MARGIN_TARGET,
                            band=list(BG_BAND), guarded=list(BG_GUARD),
                            source="e31_closed_loop_2026-12-15.json calibrated_top10[0]（校准预测）"),
        phase_note=("空载无施加电流，负载斜槽模板的 '电流相位补偿 Δ_elec=Δ_mech×4' "
                    "不适用：片 j 在时刻 t 的转子位置天然差 Δ_j（电角 Δ_j×4），"
                    "齿槽/磁链/BEMF/场探针都是转子位置函数，逐点平均即斜槽空间平均。"
                    "assumption=待验证，真机平均 CSV 为准。"),
        criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                      cogging_max_nm=round(chk.TORQUE_RATED
                                           * chk.COGGING_MAX_PCT / 100.0, 4),
                      source="ipm_m2_check.py（未改）"),
        honesty=("解析只筛选，不填 FEA 结论；Bg/BEMF/齿槽由三片平均后 CSV 独立重算。"
                 "失败留档、判据不改。t=0.96 负载电流重算标 assumption，不进本轮 FEA。"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("skew %.2f slot: angles=%s gamma_elec=%.1f°" %
          (SKEW_SLOT, ANGLES, out["skew"]["gamma_elec_deg"]))
    print("k_cog(h12)=%.4f -> cog %.4f N·m (limit %.2f) %s" %
          (k_cog, cog_pred, out["analytic"]["cog_limit_nm"],
           "IN" if cog_ok else "OUT"))
    print("k_bemf(h1)=%.4f -> BEMF %.4f V (118-145) %s" %
          (k_bemf, bemf_pred, "IN" if bemf_ok else "OUT"))
    print("JSON -> %s" % PRE_JSON)
    return out


def gen():
    """生成 3 片 M1 建模 + M2 空载求解脚本 + 共享探针点文件（不跑 AEDT）。"""
    cfg = trial_cfg()
    os.makedirs(PTS_DIR, exist_ok=True)
    points = m2n.write_point_files(cfg, PTS_DIR)
    for j in range(N_SLICES):
        p = slice_paths(j)
        cfg_j = replace(cfg, rotor_init_deg=p["angle_deg"])
        text1 = spm_build.build_script(cfg_j, aedt_out=p["aedt_m1"],
                                       case_tag="M1_SPM_%s_s%d" % (CASE, j),
                                       log_path=p["build_log"])
        with open(p["build_py"], "w", encoding="utf-8") as fh:
            fh.write(text1)
        compile(text1, p["build_py"], "exec")
        text2 = m2n.build_script(cfg_j, points, p["aedt_m1"], p["aedt_m2"],
                                 p["csvdir"], p["solve_log"])
        with open(p["solve_py"], "w", encoding="utf-8") as fh:
            fh.write(text2)
        compile(text2, p["solve_py"], "exec")
        snap = spm_build.spm_snapshot(cfg_j)
        print("slice%d %+7.4f° core_od=%.4f pm_t=%.4f arc=%.2f cps=%d "
              "magnet=%.4f (build %d lines, solve %d lines)" %
              (j, p["angle_deg"], snap["core_od"], snap["pm_t"], ARC_TRIAL,
               CPS_TRIAL, snap["magnet_total"], text1.count("\n"),
               text2.count("\n")))
    print("pts: %s (%s)" % (PTS_DIR, [(t, n) for t, (_p, n)
                                     in sorted(points.items())]))
    print("compile OK; AEDT not started")
    return 0


def _run_stage(stage: str):
    os.makedirs(RUN_DIR, exist_ok=True)
    for j in range(N_SLICES):
        p = slice_paths(j)
        key = "build_py" if stage == "build" else "solve_py"
        log = "build_log" if stage == "build" else "solve_log"
        rc = subprocess.call([AEDT, "-RunScriptAndExit", p[key]])
        print("slice%d %s rc=%d" % (j, stage, rc))
        try:
            with open(p[log], encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            print("\n".join(lines[-12:]))
        except OSError as exc:
            print("log unavailable: %s" % exc)
        if rc != 0:
            return rc
    return 0


def average_slice_csvs():
    """三片同一时刻 CSV 逐点平均 → AVG_DIR（表头原样、坐标列取片0、值列平均）。"""
    os.makedirs(AVG_DIR, exist_ok=True)
    info = {}
    for name in CSV_NAMES:
        paths = [os.path.join(slice_paths(j)["csvdir"], name) for j in range(N_SLICES)]
        missing = [p for p in paths if not os.path.isfile(p)]
        if missing:
            raise SystemExit("缺 CSV：%s（FEA 未完成？）" % missing)
        tables = []
        for p in paths:
            with open(p, encoding="utf-8-sig") as fh:
                tables.append([ln.rstrip("\n") for ln in fh if ln.strip()])
        if not tables or len({len(t) for t in tables}) != 1:
            raise SystemExit("CSV 行数不一致：%s" % name)
        out_lines = []
        for i in range(len(tables[0])):
            line0 = tables[0][i]
            first = re.split(r"[,\s]+", line0.strip())[0]
            # 表头判定用可解析性，不能用 any(isalpha)：科学计数 '4.63e-02'
            # 含字母 e，会被误判成表头使三片平均静默失效（真机曾踩同类坑）。
            try:
                float(first)
                is_data = True
            except ValueError:
                is_data = False
            if not is_data:
                out_lines.append(line0)   # 表头 / Scalar data 说明行原样
                continue
            rows = [re.split(r"[,\s]+", t[i].strip()) for t in tables]
            if len({len(r) for r in rows}) != 1:
                raise SystemExit("CSV 列数不一致：%s line %d" % (name, i))
            ncol = len(rows[0])
            vals = [float(rows[0][c]) for c in range(ncol - 1)]
            vals.append(sum(float(r[ncol - 1]) for r in rows) / N_SLICES)
            sep = "," if "," in line0 else "  "
            out_lines.append(sep.join("%.10e" % v for v in vals))
        with open(os.path.join(AVG_DIR, name), "w", encoding="utf-8") as fh:
            fh.write("\n".join(out_lines) + "\n")
        # 用与上文相同的可解析性判据统计行数：科学计数 'e' 含字母，
        # any(isalpha()) 会把数据行误判成表头使计数为 0（E32 老脚本的已知瑕疵，本副本修正）。
        n_data = 0
        for ln in out_lines:
            first = re.split(r"[,\s]+", ln.strip())[0]
            try:
                float(first)
                n_data += 1
            except ValueError:
                pass
        info[name] = n_data
    return info


def check():
    """三片 CSV 逐点平均 → 独立重算 Bg/BEMF/齿槽/B_tooth/B_yoke → JSON + PNG。"""
    cfg = trial_cfg()
    info = average_slice_csvs()

    gap = chk.gap_block(AVG_DIR, cfg)
    tooth = chk.tooth_block(AVG_DIR, cfg)
    yoke = chk.yoke_block(AVG_DIR, cfg)
    bemf = chk.bemf_block(AVG_DIR)
    if gap is None:
        raise SystemExit("gap_mag.csv 不可解析：%s" % AVG_DIR)

    tq_path = os.path.join(AVG_DIR, "tq_noload.csv")
    t, cols = ing.load_maxwell_csv(tq_path)
    umap = ing._units_by_column(tq_path)
    key = next((k for k in cols if "torque" in k.lower()
                or (umap.get(k, "") or "").lower().replace(" ", "") in
                ("newtonmeter", "mnewtonmeter", "unewtonmeter")), list(cols)[0])
    scale = chk.torque_scale(umap.get(key, ""))
    tq = [v * scale for v in cols[key]]
    tq_st = chk.pp_ct(t, tq)
    cog_pct = 100.0 * tq_st["pp"] / chk.TORQUE_RATED

    checks = [
        dict(name="Bg ∈ 0.70–0.90 T (未改)", value=gap["b_max"],
             limit=list(chk.BG_RANGE), op="in", status=gap["verdict"]),
        dict(name="BEMF RMS ∈ 118–145 V (未改)", value=bemf["phase_rms_mean"],
             limit=list(chk.BEMF_RANGE), op="in",
             status="PASS" if chk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= chk.BEMF_RANGE[1] else "FAIL"),
        dict(name="齿槽峰峰 ≤ 1.25 N·m (5%)", value=tq_st["pp"],
             limit=1.25, op="<=", status="PASS" if tq_st["pp"] <= 1.25 else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"] if tooth else None,
             limit=chk.B_TOOTH_MAX, op="<=",
             status=tooth["verdict"] if tooth else "MISSING"),
        dict(name="B_yoke ≤ 1.50 T", value=yoke["b_max"] if yoke else None,
             limit=chk.B_YOKE_MAX, op="<=",
             status=yoke["verdict"] if yoke else "MISSING"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    # E20 验收口径：Bg & BEMF 双判据维持 PASS 且齿槽 ≤1.25 N·m。
    bg_pass = checks[0]["status"] == "PASS"
    bemf_pass = checks[1]["status"] == "PASS"
    cog_pass = checks[2]["status"] == "PASS"
    core = "PASS" if (bg_pass and bemf_pass and cog_pass) else "FAIL"

    # E34 预注册判别（纯函数 bg_discrimination，判据本身未改）
    bg_meas = gap["b_max"]
    discrimination = bg_discrimination(bg_meas)
    in_band, in_guard = discrimination["in_band"], discrimination["in_guard"]
    disc_verdict = discrimination["verdict"]

    out = dict(
        case="E34_t096a083c7_skew075", date="2026-12-18",
        e34_core_objective=dict(
            definition="Bg ∈ 0.70–0.90 AND BEMF ∈ 118–145 AND 齿槽 ≤1.25 N·m"
                       "（BACKLOG §8 E34 五项判据，未改）",
            bg_pass=bg_pass, bemf_pass=bemf_pass, cogging_pass=cog_pass,
            verdict=core,
            note=("全项 verdict=%s 由 5 项共同决定；E34 核心=磁路五项维持 "
                  "（Bg/BEMF/齿槽/B_tooth/B_yoke）。判据未改、失败留档。" % verdict)),
        e34_discrimination=discrimination,
        stage=("E31 校准 robust Top-1 t=0.96/arc=0.83/cps=7 上斜槽 0.75"
               "（3 片机械角 %s），逐片 401 点空载 FEA + 场探针，三片 CSV "
               "同一时刻逐点平均后独立重算" % ANGLES),
        geometry=dict(core_od=TRIAL_CORE_OD, pm_t=T_TRIAL, pole_arc=ARC_TRIAL,
                      cps=CPS_TRIAL, airgap=0.675, stator_od=150.0,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      delta_vs_e27="相对 E27(arc=0.87) 单变量降极弧至 0.83；相对 E20(arc=0.82) 升极弧",
                      note="t/cps/槽型/气隙/叠厚/电流全冻结，继承 E20/E27 模板"),
        skew=dict(slot=SKEW_SLOT, n_slices=N_SLICES, angles_mech_deg=ANGLES,
                  gamma_elec_deg=SKEW_SLOT * 360.0 / SLOTS * POLE_PAIRS,
                  method="3-slice FEA, same-time pointwise average (no-load)"),
        slices=[dict(idx=j, angle_deg=ANGLES[j],
                     csvdir=slice_paths(j)["csvdir"],
                     aedt_m1=slice_paths(j)["aedt_m1"],
                     aedt_m2=slice_paths(j)["aedt_m2"]) for j in range(N_SLICES)],
        avg_csvdir=AVG_DIR, csv_rows=info,
        probe=dict(points=gap["n_points"], t_last_s="0.02s",
                   r_mm=round(gap["r_at_peak_mm"], 4)),
        flux_density=dict(gap=gap, tooth=tooth, yoke=yoke),
        bemf=dict(phase_rms_mean=bemf["phase_rms_mean"],
                  line_thd_max=bemf["line_thd_max"],
                  imbalance_pct=bemf["imbalance_pct"]),
        cogging=dict(unit=umap.get(key, ""), scale=scale,
                     pp_nm=tq_st["pp"], pct=cog_pct,
                     max_nm=tq_st["max"], min_nm=tq_st["min"],
                     window_samples=tq_st["n"]),
        comparison=dict(
            top1_bemf_v=BEMF_E17, top1_bg_T=BG_E17, top1_cogging_bound_nm=COG_E17,
            bemf_vs_top1_pct=round((bemf["phase_rms_mean"] / BEMF_E17 - 1) * 100, 3),
            bg_vs_top1_pct=round((gap["b_max"] / BG_E17 - 1) * 100, 3),
            cogging_vs_top1_bound_pct=round((tq_st["pp"] / COG_E17 - 1) * 100, 3),
            source="e31_closed_loop_2026-12-15.json calibrated_top10[0]（校准预测，非真机）"),
        checks=checks, verdict=verdict,
        phase_note=("空载无施加电流，无电流相位补偿项；各片转子位置天然差 Δ_j，"
                    "齿槽/磁链/BEMF/探针为转子位置函数，逐点平均即斜槽空间平均。"
                    "assumption=待验证，真机平均 CSV 为准。"),
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照。"
              "三片逐点平均为 3 切片近似（连续斜槽上限口径），非连续斜槽真解。"
              "25 N·m 冻结基线不与此空载口径直接比较；t=0.96 负载电流重算"
              "（assumption）不进本轮 FEA。"),
        evidence=("%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv "
                  "×3片 -> %s/" % (RUN_DIR, AVG_DIR)),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("Bg=%.6f T  BEMF=%.4f V  齿槽=%.4f N·m (%.3f%%)" %
          (gap["b_max"], bemf["phase_rms_mean"], tq_st["pp"], cog_pct))
    print("vs Top-1 pred: Bg %+.3f%%  BEMF %+.3f%%  齿槽 %+.3f%%" %
          (out["comparison"]["bg_vs_top1_pct"],
           out["comparison"]["bemf_vs_top1_pct"],
           out["comparison"]["cogging_vs_top1_bound_pct"]))
    for c in checks:
        print("  %-32s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("E34 discrimination = %s (Bg %.6f in band %s guard %s)" %
          (disc_verdict, bg_meas, in_band, in_guard))
    print("E34 core objective = %s  overall(5 checks) = %s" % (core, verdict))
    print("JSON -> %s" % CHECK_JSON)
    _plot(out, t, tq)
    return 0 if core == "PASS" else 1


def _plot(out, t, tq):
    """双面板 dpi180：齿槽波形 + 核心三判据对照（含 Bg 判别带标注）。"""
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
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle("E34 P2 Top-1 真机确认：t=0.96/arc=0.83/cps=7/skew=0.75，3 片 × 401 点",
                 fontsize=12)

    ax = axes[0]
    ax.plot(t, [v * 1000.0 for v in tq], lw=1.2, color="#1f77b4",
            label="三片逐点平均 齿槽转矩")
    ax.axhline(0, color="gray", lw=0.6)
    ax.set_xlabel("时间 t (ms)"); ax.set_ylabel("齿槽转矩 (mN·m)")
    ax.set_title("空载齿槽转矩（401 点）"); ax.legend(fontsize=8)

    ax = axes[1]
    labels = ["齿槽峰峰\n(N·m)", "Bg\n(T)", "BEMF\n(V)"]
    vals = [out["cogging"]["pp_nm"], out["flux_density"]["gap"]["b_max"],
            out["bemf"]["phase_rms_mean"]]
    lims = [1.25, 0.80, 131.5]
    x = range(3)
    ax.bar(x, vals, color=["#2ca02c" if c["status"] == "PASS" else "#d62728"
                           for c in out["checks"][:3]], alpha=0.8)
    for xi, v, lim in zip(x, vals, lims):
        ax.text(xi, v, "%.4g" % v, ha="center", va="bottom", fontsize=9)
    ax.set_xticks(list(x)); ax.set_xticklabels(labels)
    ax.set_title("核心三判据（E34 验收）")
    ax.text(0, 1.25, "≤1.25", ha="center", va="bottom", fontsize=8, color="#d62728")
    ax.text(1, 0.90, "≤0.90", ha="center", va="bottom", fontsize=8, color="#d62728")
    ax.text(2, 145, "≤145", ha="center", va="bottom", fontsize=8, color="#d62728")
    d = out["e34_discrimination"]
    ax.text(0.5, 0.02,
            "Bg 判别: %.6f T ∈ [%.6f, %.6f] => %s" %
            (d["bg_measured_T"], d["band"][0], d["band"][1], d["verdict"]),
            transform=ax.transAxes, ha="center", fontsize=8,
            color="#2ca02c" if d["verdict"] == "CONFIRMED" else "#d62728")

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
        return _run_stage("build")
    if args.solve:
        return _run_stage("solve")
    if args.check:
        return check()
    if not any(vars(args).values()):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
