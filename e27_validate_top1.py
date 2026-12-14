#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E27 —— E26 Top-1 空载真机验证（t=0.96 / arc=0.87 / cps=7 / skew=0.75）。

验证什么
--------
E26 反向设计的 Top-1 相对 E20 金标准只改一个变量：**极弧 0.82 → 0.87**。
内核预测：Bg 0.7288 T、BEMF 138.07 V、齿槽上界 0.6505 N·m、B_tooth 1.142、
B_yoke 1.194；预计 Imax@25N·m 13.407 A（E21 为 13.5455 A）。
本轮用与 E20 **逐位相同**的 3 片 ×401 点空载管线（复用
`e20_cogging_skew_diagnose` 的 gen/build/solve/check），只把 `ARC_TRIAL`
改成 0.87，验证：
1. Bg 是否仍在 0.70–0.90 T；
2. BEMF 是否如预测落在 138 V 附近、且不超 145 V；
3. 齿槽是否仍 ≤1.25 N·m（斜槽 0.75 应维持）；
4. B_tooth ≤1.65 / B_yoke ≤1.45；
5. 内核预测误差是否仍 <1%（Bg）/ <2%（BEMF）。

诚实边界
--------
* 本脚本只跑空载；负载 T_avg 由 `spm_skew_slices.py` 单独跑（E27-L）。
* 不改判据、不删失败数据、冻结资产零改动；解析只做预筛，真值以 CSV 重算为准。
* E20 的 `check()` 会按 E20 标签写 JSON；本脚本在其后重写为 E27 标签，
  并保留 E20 原始字段（`e20_raw`）以便溯源。

用法
----
    python e27_validate_top1.py --prescreen   # 解析预筛 + 内核对照
    python e27_validate_top1.py --gen         # 生成 3 片 M1/M2 脚本（不跑）
    python e27_validate_top1.py --build       # 3 片 M1 建模
    python e27_validate_top1.py --solve       # 3 片 M2 401 点空载（长）
    python e27_validate_top1.py --check       # 三片平均 + 独立重算 + JSON/图
    python e27_validate_top1.py --all         # 顺序执行 gen→build→solve→check
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import replace
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_IPM = os.path.join(_HERE, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import e20_cogging_skew_diagnose as e20  # noqa: E402
import motor_kernel as mk  # noqa: E402
import spm_build  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-14")

T_TRIAL = 0.96
ARC_TRIAL = 0.87
CPS_TRIAL = 7
SKEW_SLOT = 0.75
CASE = "e26_t096a087c07_skew075"
_base = spm_build.SPMConfig()
CORE_OD = round(_base.stator_id - 2.0 * _base.airgap - 2.0 * T_TRIAL, 4)

PRE_JSON = os.path.join(RESULTS, "e27_top1_prescreen_2026-12-14.json")
CHECK_JSON = os.path.join(RESULTS, "e27_top1_noload_2026-12-14.json")
FIG = os.path.join(FIG_DIR, "e27_top1_noload_401pt.png")

# E20 金标准（arc=0.82）真机值，作为唯一对照
E20_REF = dict(t_pm=0.96, pole_arc=0.82, cps=7, skew_slot=0.75,
               bg_t=0.73552285256, bemf_v=136.9481897542156,
               cogging_nm=0.5283595635, b_tooth_t=1.1523200264,
               b_yoke_t=1.1734286514,
               source="e20_cogging_skew_2026-12-13.json")


def _patch_e20() -> None:
    """把 E20 管线的几何/路径常量切到 E27 Top-1；其余（判据/脚本模板）逐位不动。"""
    e20.T_TRIAL = T_TRIAL
    e20.ARC_TRIAL = ARC_TRIAL
    e20.CPS_TRIAL = CPS_TRIAL
    e20.TRIAL_CORE_OD = CORE_OD
    e20.CASE = CASE
    e20.PTS_DIR = e20.RUN_DIR + "/csv_spm_m2_" + CASE + "_pts"
    e20.AVG_DIR = e20.RUN_DIR + "/csv_spm_m2_" + CASE + "_avg"
    e20.PRE_JSON = PRE_JSON
    e20.CHECK_JSON = CHECK_JSON
    e20.FIG = FIG
    # check() 的 comparison 字段按 E20 金标准对照（不是 E17）
    e20.BG_E17 = E20_REF["bg_t"]
    e20.BEMF_E17 = E20_REF["bemf_v"]
    e20.CO_G17 = E20_REF["cogging_nm"]
    # 修正 e20 模块里拼写为 COG_E17 的常量（若存在）
    if hasattr(e20, "COG_E17"):
        e20.COG_E17 = E20_REF["cogging_nm"]


def prescreen() -> dict:
    _patch_e20()
    d = mk.Design(T_TRIAL, ARC_TRIAL, CPS_TRIAL, SKEW_SLOT)
    p = mk.predict(d)
    out = dict(
        case="E27_top1_prescreen",
        date=date.today().isoformat(),
        purpose=("E26 Top-1 空载真机验证：相对 E20 只改极弧 0.82→0.87，"
                 "3 片 ×401 点空载，确认 Bg/BEMF/齿槽/磁密不越窗"),
        frozen=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL, cps=CPS_TRIAL,
                    core_od=CORE_OD, skew_slot=SKEW_SLOT,
                    slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                    airgap=0.675, stack_mm=160.0,
                    note="唯一变量=极弧 0.82→0.87；t/cps/斜槽/槽型/气隙/叠厚全冻结"),
        e20_reference=E20_REF,
        kernel=dict(
            bg_t=p.bg_t, bg_band=list(p.bg_band),
            bemf_v=p.bemf_v, bemf_band=list(p.bemf_band),
            imax_at_25_a=p.imax_a, cogging_bound_nm=p.cogging_bound_nm,
            b_tooth_t=p.b_tooth_t, b_yoke_t=p.b_yoke_t,
            min_margin=p.min_margin, validated=p.validated,
            source="motor_kernel.predict(E26 Top-1)",
        ),
        expected_delta_vs_e20=dict(
            bemf_pct=round((p.bemf_v / E20_REF["bemf_v"] - 1) * 100, 3),
            bg_pct=round((p.bg_t / E20_REF["bg_t"] - 1) * 100, 3),
            imax_pct=round((p.imax_a / 13.54554811376546 - 1) * 100, 3),
            note="内核认为 Bg 对极弧不敏感（E19 模型），BEMF 随 ratio(arc) 升约 0.8%；"
                 "真机若 Bg 也升，BEMF 会高于预测，须以 CSV 重算为准",
        ),
        criteria=dict(bg=list(mk.BG_RANGE), bemf=list(mk.BEMF_RANGE),
                      cogging_nm=mk.COGGING_MAX, b_tooth=mk.B_TOOTH_MAX,
                      b_yoke=mk.B_YOKE_TARGET),
        honesty=("解析只筛选，不填 FEA 结论；真值由三片平均 CSV 独立重算。"
                 "失败留档、判据不改、冻结资产零改动。"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("E27 prescreen -> %s" % PRE_JSON)
    print("  内核：Bg %.6f T / BEMF %.4f V / 齿槽上界 %.4f N·m / Imax %.4f A" %
          (p.bg_t, p.bemf_v, p.cogging_bound_nm, p.imax_a))
    print("  相对 E20：BEMF %+.3f%% / Bg %+.3f%% / Imax %+.3f%%" %
          (out["expected_delta_vs_e20"]["bemf_pct"],
           out["expected_delta_vs_e20"]["bg_pct"],
           out["expected_delta_vs_e20"]["imax_pct"]))
    return out


def gen() -> int:
    _patch_e20()
    return e20.gen()


def build() -> int:
    _patch_e20()
    return e20._run_stage("build")


def solve() -> int:
    _patch_e20()
    return e20._run_stage("solve")


def check() -> int:
    _patch_e20()
    rc = e20.check()
    # e20.check() 已写 CHECK_JSON；重写为 E27 标签，保留原始字段
    with open(CHECK_JSON, encoding="utf-8") as fh:
        raw = json.load(fh)
    gap = raw["flux_density"]["gap"]
    tooth = raw["flux_density"]["tooth"]
    yoke = raw["flux_density"]["yoke"]
    bemf = raw["bemf"]
    cog = raw["cogging"]

    d = mk.Design(T_TRIAL, ARC_TRIAL, CPS_TRIAL, SKEW_SLOT)
    p = mk.predict(d)
    errs = dict(
        bg_pct=(gap["b_max"] / p.bg_t - 1) * 100,
        bemf_pct=(bemf["phase_rms_mean"] / p.bemf_v - 1) * 100,
        b_tooth_pct=(tooth["b_max"] / p.b_tooth_t - 1) * 100,
        b_yoke_pct=(yoke["b_max"] / p.b_yoke_t - 1) * 100,
    )
    checks = [
        dict(name="Bg ∈ 0.70–0.90 T", value=gap["b_max"],
             limit=list(mk.BG_RANGE), op="in", status=gap["verdict"]),
        dict(name="BEMF ∈ 118–145 V", value=bemf["phase_rms_mean"],
             limit=list(mk.BEMF_RANGE), op="in",
             status="PASS" if mk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= mk.BEMF_RANGE[1] else "FAIL"),
        dict(name="齿槽峰峰 ≤ 1.25 N·m", value=cog["pp_nm"], limit=1.25,
             op="<=", status="PASS" if cog["pp_nm"] <= 1.25 else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"],
             limit=mk.B_TOOTH_MAX, op="<=",
             status="PASS" if tooth["b_max"] <= mk.B_TOOTH_MAX else "FAIL"),
        dict(name="B_yoke ≤ 1.45 T（E18 严口径）", value=yoke["b_max"],
             limit=mk.B_YOKE_TARGET, op="<=",
             status="PASS" if yoke["b_max"] <= mk.B_YOKE_TARGET else "FAIL"),
    ]
    kernel_checks = [
        dict(name="内核 Bg 误差 < 1%", value=abs(errs["bg_pct"]), limit=1.0,
             status="PASS" if abs(errs["bg_pct"]) < 1.0 else "FAIL"),
        dict(name="内核 BEMF 误差 < 2%", value=abs(errs["bemf_pct"]), limit=2.0,
             status="PASS" if abs(errs["bemf_pct"]) < 2.0 else "FAIL"),
    ]
    core = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    kernel_ok = "PASS" if all(c["status"] == "PASS" for c in kernel_checks) else "FAIL"
    out = dict(
        case="E27_top1_t096a087c07_skew075_noload",
        date=date.today().isoformat(),
        e27_core_objective=dict(
            definition="Bg ∈ 0.70–0.90 AND BEMF ∈ 118–145 AND 齿槽 ≤1.25 N·m "
                       "AND B_tooth ≤1.65 AND B_yoke ≤1.45（E27 验收口径）",
            verdict=core, kernel_verdict=kernel_ok,
            note="判据沿用 E17–E21 未改；B_yoke 取 E18 严口径 1.45。",
        ),
        stage=("E26 Top-1 t=0.96/arc=0.87/cps=7/skew=0.75 空载：3 片机械角 "
               "[-2.8125,0,+2.8125]° ×401 点，三片 CSV 同一时刻逐点平均后独立重算"),
        geometry=dict(core_od=CORE_OD, pm_t=T_TRIAL, pole_arc=ARC_TRIAL,
                      cps=CPS_TRIAL, skew_slot=SKEW_SLOT, airgap=0.675,
                      stator_od=150.0,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0",
                      delta_vs_e20="仅极弧 0.82→0.87（单变量）",
                      note="t/cps/斜槽/槽型/气隙/叠厚逐位继承 E20"),
        skew=raw["skew"],
        slices=raw["slices"],
        avg_csvdir=raw["avg_csvdir"], csv_rows=raw["csv_rows"],
        probe=raw["probe"],
        flux_density=raw["flux_density"],
        bemf=raw["bemf"],
        cogging=raw["cogging"],
        comparison=dict(
            e20_bg_t=E20_REF["bg_t"], e20_bemf_v=E20_REF["bemf_v"],
            e20_cogging_nm=E20_REF["cogging_nm"],
            bg_vs_e20_pct=round((gap["b_max"] / E20_REF["bg_t"] - 1) * 100, 3),
            bemf_vs_e20_pct=round((bemf["phase_rms_mean"] / E20_REF["bemf_v"] - 1) * 100, 3),
            cogging_vs_e20_pct=round((cog["pp_nm"] / E20_REF["cogging_nm"] - 1) * 100, 3),
            b_tooth_vs_e20_pct=round((tooth["b_max"] / E20_REF["b_tooth_t"] - 1) * 100, 3),
            b_yoke_vs_e20_pct=round((yoke["b_max"] / E20_REF["b_yoke_t"] - 1) * 100, 3),
            source="E20_REF（e20_cogging_skew_2026-12-13.json）",
        ),
        kernel=dict(
            predicted=dict(bg_t=p.bg_t, bemf_v=p.bemf_v,
                           b_tooth_t=p.b_tooth_t, b_yoke_t=p.b_yoke_t,
                           cogging_bound_nm=p.cogging_bound_nm,
                           imax_at_25_a=p.imax_a),
            measured=dict(bg_t=gap["b_max"], bemf_v=bemf["phase_rms_mean"],
                          b_tooth_t=tooth["b_max"], b_yoke_t=yoke["b_max"],
                          cogging_nm=cog["pp_nm"]),
            errors_pct=errs,
            checks=kernel_checks, verdict=kernel_ok,
            source="motor_kernel.predict(E26 Top-1)",
        ),
        checks=checks,
        verdict=core,
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照。"
              "三片逐点平均为 3 切片近似（连续斜槽上限口径），非连续斜槽真解。"
              "负载 T_avg 由 E27-L（spm_skew_slices.py）单独验证，不与空载混用。"),
        evidence=("%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv "
                  "×3片 -> %s/" % (e20.RUN_DIR, e20.AVG_DIR)),
        e20_raw=raw,
    )
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    _plot(out)
    print("\nE27 core = %s / kernel = %s" % (core, kernel_ok))
    for c in checks + kernel_checks:
        print("  [%s] %-34s %s" % (c["status"], c["name"], c["value"]))
    print("JSON -> %s" % CHECK_JSON)
    print("PNG  -> %s" % FIG)
    return 0 if core == "PASS" else 1


def _plot(out: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    avail = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"):
        if name in avail:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams["axes.unicode_minus"] = False
    os.makedirs(FIG_DIR, exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    fig.suptitle("E27 Top-1 空载验证：t=0.96 / arc=0.87 / cps=7 / skew=0.75（3 片 ×401 点）",
                 fontsize=12)
    labels = ["Bg", "BEMF", "齿槽", "B_tooth", "B_yoke"]
    lims = [0.90, 145.0, 1.25, 1.65, 1.45]
    units = ["T", "V", "N·m", "T", "T"]
    pred = [out["kernel"]["predicted"][k] for k in
            ("bg_t", "bemf_v", "cogging_bound_nm", "b_tooth_t", "b_yoke_t")]
    meas = [out["kernel"]["measured"][k] for k in
            ("bg_t", "bemf_v", "cogging_nm", "b_tooth_t", "b_yoke_t")]
    x = list(range(len(labels)))
    pct_m = [v / lim * 100.0 for v, lim in zip(meas, lims)]
    pct_p = [v / lim * 100.0 for v, lim in zip(pred, lims)]
    axes[0].bar(x, pct_m, color=["#2ca02c" if v < 100 else "#d62728" for v in pct_m],
                alpha=0.85, label="真机")
    axes[0].scatter(x, pct_p, marker="D", color="#1f77b4", zorder=5, label="内核预测")
    for i, (m, u) in enumerate(zip(meas, units)):
        axes[0].text(i, max(pct_m[i], pct_p[i]) + 2, "%.4g %s" % (m, u),
                     ha="center", va="bottom", fontsize=7)
    axes[0].axhline(100, color="#d62728", ls="--", lw=1.0, label="判据上限=100%")
    axes[0].set_ylim(0, 120)
    axes[0].set_xticks(x); axes[0].set_xticklabels(labels, rotation=15, fontsize=8)
    axes[0].set_ylabel("占判据上限 (%)")
    axes[0].set_title("五判据归一化（柱=真机 / 菱形=内核）")
    axes[0].legend(fontsize=7); axes[0].grid(alpha=0.3, axis="y")

    names = ["Bg", "BEMF", "B_tooth", "B_yoke"]
    vals = [abs(out["kernel"]["errors_pct"][k]) for k in
            ("bg_pct", "bemf_pct", "b_tooth_pct", "b_yoke_pct")]
    axes[1].bar(names, vals, color=["#2ca02c" if v < 2 else "#d62728" for v in vals])
    axes[1].axhline(1.0, ls="--", color="#1f77b4", lw=1.2, label="1%")
    axes[1].axhline(2.0, ls=":", color="#ff7f0e", lw=1.2, label="2%")
    for i, v in enumerate(vals):
        axes[1].text(i, v, "%.3f%%" % v, ha="center", va="bottom", fontsize=8)
    axes[1].set_title("内核误差"); axes[1].legend(fontsize=7); axes[1].grid(alpha=0.3, axis="y")

    comp = out["comparison"]
    keys = ["bg_vs_e20_pct", "bemf_vs_e20_pct", "cogging_vs_e20_pct",
            "b_tooth_vs_e20_pct", "b_yoke_vs_e20_pct"]
    axes[2].bar(range(len(keys)), [comp[k] for k in keys],
                color=["#2ca02c" if comp[k] >= 0 else "#d62728" for k in keys])
    axes[2].axhline(0, color="gray", lw=0.6)
    axes[2].set_xticks(range(len(keys)))
    axes[2].set_xticklabels(["Bg", "BEMF", "齿槽", "B_tooth", "B_yoke"],
                            rotation=20, fontsize=7)
    axes[2].set_title("相对 E20（arc 0.82）变化 (%)")
    axes[2].grid(alpha=0.3, axis="y")

    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E27 Top-1 空载真机验证")
    ap.add_argument("--prescreen", action="store_true")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)
    if args.prescreen or args.all:
        prescreen()
    if args.gen or args.all:
        rc = gen()
        if rc:
            return rc
    if args.build or args.all:
        rc = build()
        if rc:
            return rc
    if args.solve or args.all:
        rc = solve()
        if rc:
            return rc
    if args.check or args.all:
        return check()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
