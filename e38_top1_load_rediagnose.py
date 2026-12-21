#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E38 P2 Top-1 负载四项 401 点真机独立重算（KEEP，2026-12-21）

问题
----
BACKLOG 状态列唯一 NEXT_P0=E38：补齐 E34 验收原文的负载 T_avg 四项。
E34（12-18）只做空载五项 + Bg 判别 CONFIRMED，负载四项按"不凑数"原则
转 E38；E38（12-19）做了零 AEDT 解析预筛前置，真机顺延本日。

E38 设计点（冻结；唯一来源 = e34_p2_top1_check_2026-12-18.json）
-------------------------------------------------------------------
* 几何 t=0.96/arc=0.83/cps=7/skew=0.75，core_od=89.73，A 方案槽型，
  气隙 0.675，叠厚 160 —— 相对 E34 空载唯一新增变量轴 = 负载电流。
* E34 空载 BEMF 真机 137.61519375449498 V（非 E31 预测 137.1832），
  冻结 `ipm_m3_load.imax_from_bemf` 反推 Imax=13.481054 A（非手选；
  imax_formula 仅交叉校验），三片相位 [78.75,90,101.25]°。
* build = E34 arc=0.83 磁钢几何 + E21 负载电流链路（diff 证明除磁钢
  坐标/电流/路径外逐字一致，单变量纯净）；solve = E21 负载导出模板。

判据（预注册，引用真源未改）
----------------------------
T_avg ∈ 22.5–27.5 / 峰峰 ≤10% / 主谐波 ≤5% / 跳变 ≤15%，全引用
`ipm_skew_slices.check_wave`（其又引用 ipm_m3_check），判据字段 ⊂
tq_load.csv 导出字段（E32 教训口径核对）。对照基线 E21 25.2261 /
E27 25.1686 / E20 25.1466 N·m。

反自演硬约束
------------
* 本脚本从三片原始 tq_load.csv 独立重算，不读 JSON 自述当结论。
* 失败留档、判据不改、冻结资产零改动、不 --freeze、不删失败数据。
* E38 负载四项与 E34 空载五项/Bg 判别口径正交、不混用。

用法
----
    python e38_top1_load_rediagnose.py --check   # 三片 CSV 独立重算 -> JSON
    python e38_top1_load_rediagnose.py --plot    # dpi180 波形图
"""
from __future__ import annotations

import argparse
import json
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

# E34 真机基准（唯一来源：e34_p2_top1_check_2026-12-18.json）
E34_BEMF_V = 137.61519375449498
E34_CHECK = os.path.join(RESULTS, "e34_p2_top1_check_2026-12-18.json")
E34_BG_T = 0.737171

# E38 设计点（冻结；唯一新增轴=负载电流）
T_TRIAL = 0.96
ARC_TRIAL = 0.83
CPS_TRIAL = 7
SKEW_SLOT = 0.75
POLE_PAIRS = 4
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)
_BASE = spm_build.SPMConfig()
CORE_OD = round(_BASE.stator_id - 2 * _BASE.airgap - 2 * T_TRIAL, 4)  # 89.73
CASE = "e38_t096a083c7_i13481"
AEDT_STEM = "e38i134"

# 冻结函数反推 Imax（非手选）
IMAX = m3load.imax_from_bemf(E34_BEMF_V)
IMAX_FORMULA = m3load.imax_formula(E34_BEMF_V)
OLD_IMAX = 13.856  # t=0.65 冻结基线，不复用

PRE_JSON = os.path.join(RESULTS, "e38_top1_load_prescreen_2026-12-19.json")
CHECK_JSON = os.path.join(RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-21",
                   "e38_top1_load_401pt.png")
SKEW_JSON = os.path.join(RESULTS, "spm_m3_skew_%s.json" % CASE)

# 对照基线（实读）
E21_JSON = os.path.join(RESULTS, "spm_m3_skew_e21_t096a082c7_i13546.json")
E27_JSON = os.path.join(RESULTS, "e27_top1_validation_2026-12-14.json")
E20_JSON = os.path.join(RESULTS, "e20_cogging_skew_2026-12-13.json")


def trial_cfg():
    """E38 几何冻结：t=0.96/arc=0.83/cps=7/core_od=89.73（Top-1）。"""
    return replace(_BASE, spm_core_od=CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL)


def csvdir(j: int) -> str:
    return "%s/csv_spm_m3_%s_s%d" % (RUN_DIR, CASE, j)


def _read(path: str) -> dict:
    if not os.path.isfile(path):
        raise SystemExit("缺证据 JSON: %s" % path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def baselines() -> dict:
    out = {}
    for tag, path, getter in (
        ("E21", E21_JSON, lambda d: d["torque"]["t_avg_nm"]),
        ("E27", E27_JSON, lambda d: d["load"]["t_avg_nm"]),
        ("E20", E20_JSON, lambda d: d.get("torque", {}).get("t_avg_nm")),
    ):
        try:
            out[tag] = round(float(getter(_read(path))), 4)
        except (KeyError, TypeError, ValueError):
            out[tag] = None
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


def check() -> int:
    """三片 CSV 逐点平均 + 独立重算四项判据 -> E38 证据 JSON。"""
    # 护栏：E34 核心五项 + 判别必须确为 PASS/CONFIRMED 才基于其做负载
    e34 = _read(E34_CHECK)
    if e34.get("e34_core_objective", {}).get("verdict") != "PASS":
        raise SystemExit("E34 核心五项非 PASS，拒绝基于其做 E38 负载")
    if e34.get("e34_discrimination", {}).get("verdict") != "CONFIRMED":
        raise SystemExit("E34 Bg 判别非 CONFIRMED，拒绝基于其做 E38 负载")
    if abs(float(e34["bemf"]["phase_rms_mean"]) - E34_BEMF_V) > 1e-6:
        raise SystemExit("E34 BEMF 证据值与脚本常量不一致")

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
        cross["delta_pct"] = (
            100.0 * abs(cross["t_avg_json"] - verdict["t_avg_nm"])
            / abs(verdict["t_avg_nm"])
            if cross["t_avg_json"] is not None else None)

    cfg = trial_cfg()
    snap = spm_build.spm_snapshot(cfg)
    bl = baselines()
    out = dict(
        case="E38_top1_load_rediagnose", date="2026-12-21",
        stage="3-slice load FEA, pointwise average, independent recompute",
        purpose="E34 验收原文负载 T_avg 四项：Top-1 t=0.96/arc=0.83/cps=7/skew=0.75 真机确认",
        geometry=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                      core_od=CORE_OD, pm_area=snap["magnet_total"],
                      airgap=snap["airgap"], band_r=snap["band_r"],
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      unchanged_vs_e34=True,
                      note="build=E34 arc=0.83 磁钢几何+E21 负载电流链路；"
                           "diff 证明除磁钢坐标/电流/路径外逐字一致"),
        excitation=dict(imax_a=IMAX, imax_formula_a=IMAX_FORMULA,
                        imax_source="E34 BEMF %.6f V via imax_from_bemf"
                                    % E34_BEMF_V,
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
        comparison_baselines_nm=bl,
        e34Core=dict(bg_T=E34_BG_T, bemf_v=E34_BEMF_V,
                     core_objective=e34.get("e34_core_objective", {}).get("verdict"),
                     discrimination=e34.get("e34_discrimination", {}).get("verdict"),
                     note="E34 空载五项/Bg 判别与 E38 负载四项口径正交，不混用"),
        note=("本轮唯一新变量为负载电流（几何/斜槽/极弧/匝数继承 E34 Top-1）。"
              "Imax 由 E34 斜槽 BEMF 真机反推，由 3 片 ×401 点负载真机 CSV 独立重算；"
              "失败留档、判据不改、冻结资产零改动。Bg/BEMF/齿槽为 E34 空载口径，"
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
    print("  baselines E21=%s E27=%s E20=%s" % (bl["E21"], bl["E27"], bl["E20"]))
    print("JSON -> %s" % CHECK_JSON)
    return 0 if verdict["status"] == "PASS" else 1


def plot() -> None:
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
    ax1.set_title("E38 Top-1 t=0.96/arc=0.83 负载四项 — 三片 401 点（末 10 ms）")
    ax1.set_xlabel("时间 (s)")
    ax1.set_ylabel("转矩 (N·m)")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    ax2.plot(ts[0][-200:], wave[-200:], lw=1.2, color="#c62828",
             label="三片逐点平均")
    ax2.axhline(25.0, ls="--", lw=0.8, color="#555555", label="25 N·m 目标")
    ax2.set_title("三片逐点平均 — Imax=%.6f A（E34 BEMF 反推）" % IMAX)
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
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    did = False
    rc = 0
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
