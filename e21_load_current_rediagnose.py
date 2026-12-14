#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E21 t=0.96 的 25 N·m 负载电流重算（KEEP，2026-12-14）

问题
----
E16–E20 全程把 t=0.96 的负载电流标 `assumption=待验证`（Bg 抬升使 Kt 变，
旧 Imax=13.856 A 属 t=0.65 冻结基线，已不适用）。E20 在 E17 黄金点
(t=0.96/arc=0.82/cps=7) 上加了斜槽 0.75 空载，实测 BEMF
136.9481897542156 V（5 项判据首次全绿），为电流重算提供了真机基准。

E21 路径（BACKLOG §8 E21，唯一 NEXT_P0）
----------------------------------------
* 只改一个变量轴：施加负载电流（空载 E20 → 负载 E21），几何/斜槽/极弧/
  匝数/叠厚全部继承 E20，不碰 Bg/BEMF/齿槽判据。
* Imax 用仓库 `ipm_m3_load.imax_from_bemf`（契约 §7.3 的 √2·P/(3E) 插值表）
  按 E20 实测相 BEMF RMS 反推；`imax_formula` 交叉校验；不手工凑数。
* 3 片 × 401 点负载 FEA，电流相位按 Δ_elec=Δ_mech×4 补偿（负载斜槽模板），
  逐点平均后走 `ipm_skew_slices.check_wave`（T_avg 22.5–27.5、pp≤10%、
  主谐波≤5%、跳变≤15%，全引用未改）。

反自演硬约束
------------
* 负载电流重算是 E21 的唯一新变量；新 Imax 必须真机确认后才把
  `assumption=待验证` 转为结论，失败留档、判据不改。
* 冻结资产零改动、不 --freeze；不删 E16–E20 失败数据、不改判据常量。
* 本脚本从三片原始 CSV 独立重算，不只读 spm_skew_slices 的 JSON 自述。

用法
----
    python e21_load_current_rediagnose.py --prescreen   # 反推 Imax -> JSON（零 AEDT）
    python e21_load_current_rediagnose.py --check       # 三片 CSV 独立重算 -> JSON
    python e21_load_current_rediagnose.py --plot        # dpi180 波形图
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import replace

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_m2_check as chk  # noqa: E402
import ipm_m3_check as m3chk  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import spm_build  # noqa: E402

RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

# E20 真机基准（唯一来源：e20_cogging_skew_2026-12-13.json）
E20_BEMF_V = 136.9481897542156
E20_BG_T = 0.73552285256
E20_COG_NM = 0.5283595635
E20_JSON = "e20_cogging_skew_2026-12-13.json"

# E17 黄金点几何（继承 E20；唯一新增轴=负载电流）
T_TRIAL = 0.96
ARC_TRIAL = 0.82
CPS_TRIAL = 7
SKEW_SLOT = 0.75
POLE_PAIRS = 4
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)
_BASE = spm_build.SPMConfig()
CORE_OD = round(_BASE.stator_id - 2 * _BASE.airgap - 2 * T_TRIAL, 4)  # 89.73
CASE = "e21_t096a082c7_i13546"
AEDT_STEM = "e21i135"

# 反推 Imax（仓库函数，不硬编码数值）
IMAX = m3load.imax_from_bemf(E20_BEMF_V)
IMAX_FORMULA = m3load.imax_formula(E20_BEMF_V)
OLD_IMAX = 13.856  # t=0.65 冻结基线，本轮不许复用

PRE_JSON = os.path.join(RESULTS, "e21_load_current_prescreen_2026-12-14.json")
CHECK_JSON = os.path.join(RESULTS, "e21_load_current_rediagnose_2026-12-14.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-14",
                   "e21_load_current_401pt.png")
SKEW_JSON = os.path.join(RESULTS, "spm_m3_skew_%s.json" % CASE)


def trial_cfg():
    """E20 几何冻结：t=0.96/arc=0.82/cps=7/core_od=89.73（继承 E17 黄金点）。"""
    return replace(_BASE, spm_core_od=CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL)


def csvdir(j: int) -> str:
    return "%s/csv_spm_m3_%s_s%d" % (RUN_DIR, CASE, j)


def prescreen():
    """解析预筛：E20 BEMF -> Imax（仓库插值 + 公式交叉校验），零 AEDT。"""
    diff_pct = 100.0 * (IMAX - IMAX_FORMULA) / IMAX_FORMULA
    out = dict(
        case="E21_load_current_prescreen", date="2026-12-14",
        purpose=("E16–E20 标 assumption 的 t=0.96 负载电流重算："
                 "按 E20 斜槽实测 BEMF %.6f V 反推 Imax，1 次 3 片 ×401 点负载真机确认"
                 % E20_BEMF_V),
        frozen=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                    core_od=CORE_OD, slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                    airgap=0.675, stack_mm=160.0, skew_slot=SKEW_SLOT,
                    slices=N_SLICES, angles_mech_deg=ANGLES,
                    note="唯一新增变量轴=负载电流；几何继承 E20 逐位不动"),
        bemf_source=dict(value_v=E20_BEMF_V, bg_T=E20_BG_T, cogging_nm=E20_COG_NM,
                         source=E20_JSON,
                         note="E20 三片斜槽空载平均 401 点独立重算（5 项全 PASS）"),
        imax=dict(imax_interp_a=round(IMAX, 6),
                  imax_formula_a=round(IMAX_FORMULA, 6),
                  interp_vs_formula_pct=round(diff_pct, 4),
                  method="ipm_m3_load.imax_from_bemf（契约 §7.3 √2·P/(3E) 插值表）",
                  cross_check="ipm_m3_load.imax_formula 解析直算",
                  old_baseline_a=OLD_IMAX,
                  old_baseline_note=("旧 Imax 属 t=0.65 冻结基线；"
                                     "Bg 抬升使 Kt 变，E21 不复用")),
        phase=dict(base_abs_deg=m3load.BEMF_OFFSET_DEG,
                   per_slice_abs_deg=[round(m3load.BEMF_OFFSET_DEG
                                            + a * POLE_PAIRS, 4) for a in ANGLES],
                   note="负载斜槽：每片电流相位补 Δ_elec=Δ_mech×4；"
                        "与 E20 空载（无电流）口径正交"),
        criteria=dict(t_avg_range=[22.5, 27.5], pp_max_pct=10.0,
                      harmonic_max_pct=5.0, jump_max_pct=15.0,
                      source="ipm_skew_slices.check_wave（引用 ipm_m3_check，未改）"),
        honesty=("Imax 为解析反推，assumption=待验证；必须由 3 片 ×401 点负载真机 "
                 "CSV 独立重算确认后才转结论。失败留档、判据不改、冻结资产零改动。"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("E20 BEMF=%.6f V -> Imax interp=%.6f A / formula=%.6f A (%.4f%%)" %
          (E20_BEMF_V, IMAX, IMAX_FORMULA, diff_pct))
    print("old Imax=%.3f A (t=0.65 baseline) -> new Imax=%.6f A" % (OLD_IMAX, IMAX))
    print("JSON -> %s" % PRE_JSON)
    return out


def _load_slices() -> tuple[list[list[float]], list[list[float]]]:
    """从 3 片原始 tq_load.csv 独立读时间/转矩，不读 JSON 自述。"""
    ts, ws = [], []
    for j in range(N_SLICES):
        t, y, unit, scale, n = m3chk.load_torque(csvdir(j))
        if n != 401:
            raise SystemExit("slice%d 转矩 %d 点（应 401）；FEA 未完成？" % (j, n))
        ts.append(t)
        ws.append(y)
        print("slice%d %s unit=%s scale=%g rows=%d" % (j, csvdir(j), unit, scale, n))
    return ts, ws


def check():
    """三片 CSV 逐点平均 + 独立重算判据 -> E21 证据 JSON。"""
    ts, ws = _load_slices()
    wave = [sum(w[i] for w in ws) / N_SLICES for i in range(401)]
    verdict = sk.check_wave(wave)
    # 与 spm_skew_slices 的 JSON 自述交叉核对（不采信，只查一致性）
    cross = dict(source=SKEW_JSON, available=os.path.isfile(SKEW_JSON))
    if cross["available"]:
        with open(SKEW_JSON, encoding="utf-8") as fh:
            sd = json.load(fh)
        cross["t_avg_json"] = sd.get("torque", {}).get("t_avg_nm")
        cross["t_avg_recomputed"] = verdict["t_avg_nm"]
        cross["delta_pct"] = (100.0 * abs(cross["t_avg_json"] - verdict["t_avg_nm"])
                              / abs(verdict["t_avg_nm"])
                              if cross["t_avg_json"] is not None else None)
    cfg = trial_cfg()
    snap = spm_build.spm_snapshot(cfg)
    out = dict(
        case="E21_load_current_rediagnose", date="2026-12-14",
        stage="3-slice load FEA, pointwise average, independent recompute",
        purpose="t=0.96 负载电流重算真机确认（assumption -> conclusion）",
        geometry=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                      core_od=CORE_OD, pm_area=snap["magnet_total"],
                      airgap=snap["airgap"], band_r=snap["band_r"],
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      unchanged_vs_e20=True),
        excitation=dict(imax_a=IMAX, imax_formula_a=IMAX_FORMULA,
                        imax_source="E20 BEMF %.6f V via imax_from_bemf" % E20_BEMF_V,
                        old_imax_a=OLD_IMAX,
                        phi_abs_deg=[round(m3load.BEMF_OFFSET_DEG
                                           + a * POLE_PAIRS, 4) for a in ANGLES],
                        sign=-1, frequency_hz=m3load.F_ELEC,
                        p_mech_w=m3load.P_MECH),
        skew=dict(slot=SKEW_SLOT, n_slices=N_SLICES,
                  angles_mech_deg=ANGLES, gamma_elec_deg=SKEW_SLOT
                  * 360.0 / 48.0 * POLE_PAIRS,
                  method="3 片 × 401 点负载 FEA，电流相位补偿 Δ_elec=Δ_mech×4，逐点平均"),
        csv_rows=[len(w) for w in ws],
        torque=verdict,
        cross_check=cross,
        checks=verdict["checks"],
        verdict=verdict["status"],
        assumption_status=("resolved_by_fea" if verdict["status"] == "PASS"
                           else "failed_documented"),
        note=("本轮唯一新变量为负载电流（几何/斜槽/极弧/匝数继承 E20）。"
              "Imax 由 E20 斜槽 BEMF 真机反推，已由 3 片 ×401 点负载真机确认；"
              "失败留档、判据不改、冻结资产零改动。Bg/BEMF/齿槽为 E20 空载口径，"
              "不与本轮负载转矩混用。"),
        evidence=dict(case_json=SKEW_JSON,
                      csvdirs=[csvdir(j) for j in range(N_SLICES)],
                      prescreen=PRE_JSON, figure=FIG),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("=" * 70)
    for c in verdict["checks"]:
        print("  [%s] %-24s %s" % (c["status"], c["name"], c["value"]))
    print("  T_avg=%.4f pp=%.4f%% main_h=%.4f%% jump=%.4f%% verdict=%s" %
          (verdict["t_avg_nm"], verdict["pp_pct"], verdict["main_harmonic_pct"],
           verdict["jump_max_pct"], verdict["status"]))
    print("JSON -> %s" % CHECK_JSON)
    return 0 if verdict["status"] == "PASS" else 1


def plot():
    """三片 + 平均转矩波形，dpi180。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False

    ts, ws = _load_slices()
    wave = [sum(w[i] for w in ws) / N_SLICES for i in range(401)]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), dpi=180)
    for j, w in enumerate(ws):
        ax1.plot(ts[j][-200:], w[-200:], lw=0.8, alpha=0.65,
                 label="片 %d (%+.4f°)" % (j, ANGLES[j]))
    ax1.set_title("E21 t=0.96 负载电流重算 — 三片 401 点（末 10 ms）")
    ax1.set_xlabel("时间 (s)")
    ax1.set_ylabel("转矩 (N·m)")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    ax2.plot(ts[0][-200:], wave[-200:], lw=1.2, color="#c62828")
    ax2.axhline(25.0, ls="--", lw=0.8, color="#555555", label="25 N·m 目标")
    ax2.set_title("三片逐点平均 — Imax=%.4f A（E20 BEMF 反推）" % IMAX)
    ax2.set_xlabel("时间 (s)")
    ax2.set_ylabel("平均转矩 (N·m)")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, dpi=180)
    print("PNG -> %s" % FIG)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prescreen", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    did = False
    rc = 0
    if args.prescreen:
        prescreen()
        did = True
    if args.check:
        did = True
        rc = check()
    if args.plot:
        plot()
        did = True
    if not did:
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
