#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E27 —— Top-1 验证汇总（空载 + 负载），对照 E26 内核预测。

输入
----
* `e27_top1_noload_2026-12-14.json`：3 片 ×401 点空载（E27 脚本 --check 产出）
* `spm_m3_skew_e27_top1_load.json`：3 片 ×401 点负载（spm_skew_slices.py --run 产出）

输出
----
* `e27_top1_validation_2026-12-14.json`：统一判定 + 内核误差 + 与 E20/E21 对照
* `figures/2026-12-14/e27_top1_validation.png`：双面板（空载三量 / 负载四判据）

纪律
----
不改判据、不删失败数据、不用解析值填 FEA；η 不在本轮验证范围（负载模板只导出
flux/torque，未导出 P_cu/P_fe，P_pm/P_stray 仍未建模）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import motor_kernel as mk  # noqa: E402

RESULTS = mk.RESULTS
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-14")
NOLOAD_JSON = os.path.join(RESULTS, "e27_top1_noload_2026-12-14.json")
LOAD_JSON = os.path.join(RESULTS, "spm_m3_skew_e27_top1_load.json")
OUT_JSON = os.path.join(RESULTS, "e27_top1_validation_2026-12-14.json")
FIG = os.path.join(FIG_DIR, "e27_top1_validation.png")

DESIGN = mk.Design(0.96, 0.87, 7, 0.75)
E20 = dict(bg_t=0.73552285256, bemf_v=136.9481897542156, cogging_nm=0.5283595635,
           b_tooth_t=1.1523200264, b_yoke_t=1.1734286514,
           source="e20_cogging_skew_2026-12-13.json")
E21 = dict(t_avg_nm=25.2261, imax_a=13.54554811376546,
           source="spm_m3_skew_e21_t096a082c7_i13546.json")


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build() -> dict:
    nl = _read(NOLOAD_JSON)
    ld = _read(LOAD_JSON)
    ld_imax = float(ld["imax"])
    p = mk.predict(DESIGN, imax=ld_imax)
    gap = nl["flux_density"]["gap"]
    bemf = nl["bemf"]
    cog = nl["cogging"]
    tooth = nl["flux_density"]["tooth"]
    yoke = nl["flux_density"]["yoke"]
    tq = ld["torque"]

    nl_checks = [
        dict(name="Bg ∈ 0.70–0.90 T", value=gap["b_max"], limit=list(mk.BG_RANGE),
             status=gap["verdict"]),
        dict(name="BEMF ∈ 118–145 V", value=bemf["phase_rms_mean"],
             limit=list(mk.BEMF_RANGE),
             status="PASS" if mk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= mk.BEMF_RANGE[1] else "FAIL"),
        dict(name="齿槽 ≤ 1.25 N·m", value=cog["pp_nm"], limit=1.25,
             status="PASS" if cog["pp_nm"] <= 1.25 else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"], limit=mk.B_TOOTH_MAX,
             status="PASS" if tooth["b_max"] <= mk.B_TOOTH_MAX else "FAIL"),
        dict(name="B_yoke ≤ 1.45 T", value=yoke["b_max"], limit=mk.B_YOKE_TARGET,
             status="PASS" if yoke["b_max"] <= mk.B_YOKE_TARGET else "FAIL"),
    ]
    load_checks = tq["checks"]
    errs = dict(
        bg_pct=(gap["b_max"] / p.bg_t - 1) * 100,
        bemf_pct=(bemf["phase_rms_mean"] / p.bemf_v - 1) * 100,
        b_tooth_pct=(tooth["b_max"] / p.b_tooth_t - 1) * 100,
        b_yoke_pct=(yoke["b_max"] / p.b_yoke_t - 1) * 100,
        torque_pct=(tq["t_avg_nm"] / p.torque_nm - 1) * 100,
    )
    kernel_checks = [
        dict(name="内核 Bg 误差 < 1%", value=abs(errs["bg_pct"]), limit=1.0,
             status="PASS" if abs(errs["bg_pct"]) < 1.0 else "FAIL"),
        dict(name="内核 BEMF 误差 < 2%", value=abs(errs["bemf_pct"]), limit=2.0,
             status="PASS" if abs(errs["bemf_pct"]) < 2.0 else "FAIL"),
        dict(name="内核 T_avg 误差 < 3%", value=abs(errs["torque_pct"]), limit=3.0,
             status="PASS" if abs(errs["torque_pct"]) < 3.0 else "FAIL"),
    ]
    nl_ok = all(c["status"] == "PASS" for c in nl_checks)
    ld_ok = all(c["status"] == "PASS" for c in load_checks)
    k_ok = all(c["status"] == "PASS" for c in kernel_checks)
    verdict = "PASS" if (nl_ok and ld_ok and k_ok) else "FAIL"

    out = dict(
        case="E27_top1_validation",
        date=date.today().isoformat(),
        stage=("E26 Top-1 t=0.96/arc=0.87/cps=7/skew=0.75：3 片 ×401 点空载 + "
               "3 片 ×401 点负载（Imax 13.4074 A），逐点平均 + 独立重算"),
        design=dict(t_pm=0.96, pole_arc=0.87, cps=7, skew_slot=0.75,
                    core_od=89.73, imax_a=ld_imax,
                    note="唯一变量 vs E20/E21：极弧 0.82→0.87"),
        no_load=dict(
            source=os.path.relpath(NOLOAD_JSON, _HERE),
            measured=dict(bg_t=gap["b_max"], bemf_v=bemf["phase_rms_mean"],
                          cogging_nm=cog["pp_nm"], b_tooth_t=tooth["b_max"],
                          b_yoke_t=yoke["b_max"]),
            checks=nl_checks, verdict="PASS" if nl_ok else "FAIL",
            vs_e20=dict(bg_pct=(gap["b_max"] / E20["bg_t"] - 1) * 100,
                        bemf_pct=(bemf["phase_rms_mean"] / E20["bemf_v"] - 1) * 100,
                        cogging_pct=(cog["pp_nm"] / E20["cogging_nm"] - 1) * 100,
                        b_tooth_pct=(tooth["b_max"] / E20["b_tooth_t"] - 1) * 100,
                        b_yoke_pct=(yoke["b_max"] / E20["b_yoke_t"] - 1) * 100),
        ),
        load=dict(
            source=os.path.relpath(LOAD_JSON, _HERE),
            imax_a=ld_imax,
            t_avg_nm=tq["t_avg_nm"], pp_pct=tq["pp_pct"],
            main_harmonic_order=tq["main_harmonic_order"],
            main_harmonic_pct=tq["main_harmonic_pct"],
            jump_max_pct=tq["jump_max_pct"],
            checks=load_checks, verdict="PASS" if ld_ok else "FAIL",
            vs_e21=dict(t_avg_pct=(tq["t_avg_nm"] / E21["t_avg_nm"] - 1) * 100,
                        imax_pct=(ld_imax / E21["imax_a"] - 1) * 100),
        ),
        kernel=dict(
            predicted=dict(bg_t=p.bg_t, bemf_v=p.bemf_v,
                           cogging_bound_nm=p.cogging_bound_nm,
                           b_tooth_t=p.b_tooth_t, b_yoke_t=p.b_yoke_t,
                           imax_a=p.imax_a, torque_nm=p.torque_nm,
                           eta_estimate=p.eta),
            errors_pct=errs, checks=kernel_checks,
            verdict="PASS" if k_ok else "FAIL",
            note=("η 估计 %.4f%% 不在本轮验证范围：负载模板只导出 flux/torque，"
                  "未导出 P_cu/P_fe，P_pm/P_stray 仍未建模。" % (p.eta * 100)),
        ),
        checks=nl_checks + load_checks + kernel_checks,
        verdict=verdict,
        note=("判据未改、失败留档。空载 Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照；"
              "三片逐点平均为 3 切片近似，非连续斜槽真解。负载与空载口径不混用；"
              "η 不在本轮验证范围。"),
    )
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    _plot(out)
    return out


def print_report(out: dict) -> None:
    print("=" * 78)
    print("E27 Top-1 验证：t=0.96 / arc=0.87 / cps=7 / skew=0.75")
    print("=" * 78)
    nl, ld, k = out["no_load"], out["load"], out["kernel"]
    print("空载：Bg %.6f T | BEMF %.4f V | 齿槽 %.4f N·m | B_tooth %.4f | B_yoke %.4f" %
          (nl["measured"]["bg_t"], nl["measured"]["bemf_v"],
           nl["measured"]["cogging_nm"], nl["measured"]["b_tooth_t"],
           nl["measured"]["b_yoke_t"]))
    print("  相对 E20：Bg %+.3f%% | BEMF %+.3f%% | 齿槽 %+.3f%% | B_yoke %+.3f%%" %
          (nl["vs_e20"]["bg_pct"], nl["vs_e20"]["bemf_pct"],
           nl["vs_e20"]["cogging_pct"], nl["vs_e20"]["b_yoke_pct"]))
    print("负载：T_avg %.4f N·m | 峰峰 %.4f%% | 主谐波 h=%d %.4f%% | 跳变 %.4f%%" %
          (ld["t_avg_nm"], ld["pp_pct"], ld["main_harmonic_order"],
           ld["main_harmonic_pct"], ld["jump_max_pct"]))
    print("  相对 E21：T_avg %+.3f%% | Imax %+.3f%%" %
          (ld["vs_e21"]["t_avg_pct"], ld["vs_e21"]["imax_pct"]))
    print("内核误差：Bg %+.3f%% | BEMF %+.3f%% | B_tooth %+.3f%% | B_yoke %+.3f%% | T %+.3f%%" %
          (k["errors_pct"]["bg_pct"], k["errors_pct"]["bemf_pct"],
           k["errors_pct"]["b_tooth_pct"], k["errors_pct"]["b_yoke_pct"],
           k["errors_pct"]["torque_pct"]))
    for c in out["checks"]:
        print("  [%s] %-30s %s" % (c["status"], c["name"], c["value"]))
    print("verdict = %s" % out["verdict"])
    print("JSON -> %s" % OUT_JSON)
    print("PNG  -> %s" % FIG)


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

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2))
    fig.suptitle("E27 Top-1 真机验证：t=0.96 / arc=0.87 / cps=7 / skew=0.75（3 片 ×401 点）",
                 fontsize=12)

    nl = out["no_load"]
    labels = ["Bg", "BEMF", "齿槽", "B_tooth", "B_yoke"]
    vals = [nl["measured"]["bg_t"], nl["measured"]["bemf_v"],
            nl["measured"]["cogging_nm"], nl["measured"]["b_tooth_t"],
            nl["measured"]["b_yoke_t"]]
    lims = [0.90, 145.0, 1.25, 1.65, 1.45]
    units = ["T", "V", "N·m", "T", "T"]
    pct = [v / lim * 100.0 for v, lim in zip(vals, lims)]
    axes[0].bar(range(len(labels)), pct,
                color=["#2ca02c" if p < 100 else "#d62728" for p in pct],
                alpha=0.85)
    for i, (v, u, p) in enumerate(zip(vals, units, pct)):
        axes[0].text(i, p + 2, "%.4g %s\n(%.1f%%)" % (v, u, p),
                     ha="center", va="bottom", fontsize=7)
    axes[0].axhline(100, color="#d62728", ls="--", lw=1.0, label="判据上限=100%")
    axes[0].set_ylim(0, 120)
    axes[0].set_xticks(range(len(labels)))
    axes[0].set_xticklabels(labels, rotation=15, fontsize=8)
    axes[0].set_ylabel("占判据上限 (%)")
    axes[0].set_title("空载五判据归一化")
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3, axis="y")

    ld = out["load"]
    names = ["T_avg", "峰峰", "主谐波", "跳变"]
    vals = [ld["t_avg_nm"], ld["pp_pct"], ld["main_harmonic_pct"], ld["jump_max_pct"]]
    lims = [27.5, 10.0, 5.0, 15.0]
    units = ["N·m", "%", "%", "%"]
    pct = [v / lim * 100.0 for v, lim in zip(vals, lims)]
    axes[1].bar(names, pct, color=["#2ca02c" if p < 100 else "#d62728" for p in pct],
                alpha=0.85)
    for i, (v, u, p) in enumerate(zip(vals, units, pct)):
        axes[1].text(i, p + 2, "%.4g %s\n(%.1f%%)" % (v, u, p),
                     ha="center", va="bottom", fontsize=7)
    axes[1].axhline(100, color="#d62728", ls="--", lw=1.0, label="判据上限=100%")
    axes[1].set_ylim(0, 120)
    axes[1].set_ylabel("占判据上限 (%)")
    axes[1].set_title("负载四项归一化（T_avg 上限取 27.5 N·m）")
    axes[1].legend(fontsize=7)
    axes[1].grid(alpha=0.3, axis="y")

    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E27 Top-1 验证汇总")
    ap.add_argument("--run", action="store_true", help="读输入并写 JSON/图")
    args = ap.parse_args(argv)
    if not (os.path.isfile(NOLOAD_JSON) and os.path.isfile(LOAD_JSON)):
        print("缺输入：\n  %s\n  %s" % (NOLOAD_JSON, LOAD_JSON))
        return 2
    out = build()
    print_report(out)
    return 0 if out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
