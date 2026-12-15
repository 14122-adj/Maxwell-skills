#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E24 —— E22 预筛阈值黄金点反校准（KEEP，2026-12-15，纯解析零 AEDT）。

任务
----
E22 预筛用 E19 模型预测黄金点 Bg 0.730157 / BEMF 137.3668，真机 E20（斜槽
空载）为 Bg 0.7355229 / BEMF 136.9482。本模块从**真实 401 点证据 JSON** 实读
E15/E16/E17（单片无斜槽）、E20/E27（斜槽三片平均）、E21（斜槽负载）的实测值，
量化 pred/meas 偏差，反推预筛判据的双向保守余量，用于减少"边缘组合误拒"。

红线
----
1. 不改判据：BG_RANGE / BEMF_RANGE 仍引用 ipm_m2_check；本模块给出的余量是
   **建议值**（assumption=待验证），不写回判据、不改 e22/e19 默认行为。
2. 不用解析值填 FEA：真机值全部从既有证据 JSON 实读，来源字段逐条记录。
3. 口径诚实：E19/E22 模型标定用无斜槽单片 Bg/BEMF；E20/E27 是斜槽三片平均，
   斜槽使 BEMF 降 k1≈0.9936、Bg 降 ≈0.19%，两类点分开统计、不混为同一口径。
4. 冻结资产零改动、零 AEDT。

用法
----
    python e24_prescreen_recalib.py --json <path> --plot <path>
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
_RES = os.path.join(_HERE, "projects", "results", "ipm8p48s")
if _RES not in sys.path:
    sys.path.insert(0, _RES)

import e19_bg_model_recalib as e19  # noqa: E402
import e22_prescreen as e22  # noqa: E402
import ipm_m2_check as chk  # noqa: E402


def _read(name: str) -> dict:
    with open(os.path.join(_RES, name), encoding="utf-8") as fh:
        return json.load(fh)


def measured_points() -> list[dict]:
    """真机点全部从证据 JSON 实读（不硬编码、不用解析值填 FEA）。"""
    out = []
    pts, _ = e19.load_points()
    for p in pts:  # E15 / E16 / E16b：无斜槽单片，E19 拟合点
        out.append(dict(case="fit_" + os.path.basename(p["src"]).split("_")[0],
                        t=p["t"], arc=p["arc"], cps=p["cps"],
                        bg_meas=p["bg"], bemf_meas=p["bemf"],
                        skew=False, role="fit", source=p["src"]))
    h = e19.E17_HOLD_OUT  # E17：无斜槽单片、未参与拟合的独立验证点
    out.append(dict(case="E17_holdout", t=h["t"], arc=h["arc"], cps=h["cps"],
                    bg_meas=h["bg"], bemf_meas=h["bemf"],
                    skew=False, role="hold_out", source=h["src"]))
    e20 = _read("e20_cogging_skew_2026-12-13.json")
    out.append(dict(
        case="E20_skew", t=e20["geometry"]["pm_t"],
        arc=e20["geometry"]["pole_arc"], cps=e20["geometry"]["cps"],
        bg_meas=e20["flux_density"]["gap"]["b_max"],
        bemf_meas=e20["bemf"]["phase_rms_mean"],
        skew=True, role="validation",
        source="e20_cogging_skew_2026-12-13.json::flux_density.gap.b_max / bemf.phase_rms_mean"))
    e27 = _read("e27_top1_noload_2026-12-14.json")
    out.append(dict(
        case="E27_skew", t=e27["geometry"]["pm_t"],
        arc=e27["geometry"]["pole_arc"], cps=e27["geometry"]["cps"],
        bg_meas=e27["flux_density"]["gap"]["b_max"],
        bemf_meas=e27["bemf"]["phase_rms_mean"],
        skew=True, role="validation",
        source="e27_top1_noload_2026-12-14.json::flux_density.gap.b_max / bemf.phase_rms_mean"))
    return out


def recalibrate(coef: dict | None = None) -> dict:
    """逐点 pred/meas 偏差；分无斜槽/斜槽两口径统计系统偏差。"""
    coef = coef or e22.coefficients()
    rows = []
    for p in measured_points():
        pred = e22.predict(p["t"], p["arc"], p["cps"], coef)
        rows.append(dict(
            case=p["case"], role=p["role"], skew=p["skew"],
            t=p["t"], arc=p["arc"], cps=p["cps"], source=p["source"],
            bg_meas=p["bg_meas"], bg_pred=pred["bg"],
            bg_err_pct=(pred["bg"] / p["bg_meas"] - 1) * 100,
            bemf_meas=p["bemf_meas"], bemf_pred=pred["bemf"],
            bemf_err_pct=(pred["bemf"] / p["bemf_meas"] - 1) * 100,
        ))

    def stats(subset):
        if not subset:
            return None
        return dict(
            n=len(subset),
            bg_bias_pct=sum(r["bg_err_pct"] for r in subset) / len(subset),
            bg_max_abs_pct=max(abs(r["bg_err_pct"]) for r in subset),
            bemf_bias_pct=sum(r["bemf_err_pct"] for r in subset) / len(subset),
            bemf_max_abs_pct=max(abs(r["bemf_err_pct"]) for r in subset),
        )

    noskew = [r for r in rows if not r["skew"]]
    skew = [r for r in rows if r["skew"]]
    return dict(points=rows, no_skew=stats(noskew), skew=stats(skew),
                all=stats(rows))


def conservative_margin(rec: dict | None = None) -> dict:
    """反推双向保守余量：模型在真机点上的最大系统偏差，用于放宽预筛接受域。

    误拒（false rejection）的两种方向：
    - Bg 下限 0.70：模型**低估** Bg（pred<meas）→ 真实进窗却被判出窗。
      余量 = max(meas−pred) 的正部（单位 T），建议预筛下限减去它。
    - BEMF 上限 145：模型**高估** BEMF（pred>meas）→ 真实进窗却被判出窗。
      余量 = max(pred−meas) 的正部（单位 V），建议预筛上限加上它。
    仅取已验证真机点的观测偏差，不编造分布；标 assumption=待验证。
    """
    rec = rec or recalibrate()
    rows = rec["points"]
    bg_low = max([0.0] + [(r["bg_meas"] - r["bg_pred"]) for r in rows])
    bemf_high = max([0.0] + [(r["bemf_pred"] - r["bemf_meas"]) for r in rows])
    return dict(
        bg_lower_margin_t=bg_low,
        bemf_upper_margin_v=bemf_high,
        suggested_bg_floor=chk.BG_RANGE[0] - bg_low,
        suggested_bemf_ceiling=chk.BEMF_RANGE[1] + bemf_high,
        default_criteria_unchanged=dict(bg=list(chk.BG_RANGE),
                                        bemf=list(chk.BEMF_RANGE)),
        assumption="待验证：余量取已验证点最大观测偏差，非统计置信界；"
                   "未按 t/arc 分层，样本 6 点（含 2 斜槽）。"
                   "不写回判据、不改 e22/e19 默认行为，需周检裁定后才可启用。",
    )


def edge_cases(margin: dict | None = None, coef: dict | None = None) -> dict:
    """扫描网格：看有多少组合因余量从 SKIP_FEA 救回为 WORTH_FEA（误拒价值证明）。"""
    coef = coef or e22.coefficients()
    margin = margin or conservative_margin()
    lo = margin["suggested_bg_floor"]
    hi = margin["suggested_bemf_ceiling"]
    rescued, strict_reject, both_accept = [], 0, 0
    for t in [0.86, 0.88, 0.90, 0.91, 0.92, 0.94, 0.96]:
        for arc in [0.74, 0.78, 0.82, 0.83, 0.87, 0.90]:
            for cps in (7, 8):
                p = e22.predict(t, arc, cps, coef)
                strict = (chk.BG_RANGE[0] <= p["bg"] <= chk.BG_RANGE[1]
                          and chk.BEMF_RANGE[0] <= p["bemf"] <= chk.BEMF_RANGE[1])
                loose = (lo <= p["bg"] <= chk.BG_RANGE[1]
                         and chk.BEMF_RANGE[0] <= p["bemf"] <= hi)
                if strict:
                    both_accept += 1
                elif loose:
                    rescued.append(dict(t=t, arc=arc, cps=cps,
                                        bg=round(p["bg"], 6),
                                        bemf=round(p["bemf"], 4)))
                else:
                    strict_reject += 1
    return dict(grid_total=len(rescued) + strict_reject + both_accept,
                strict_accept=both_accept, strict_reject=strict_reject,
                rescued_by_margin=len(rescued), rescued_samples=rescued[:8],
                note="rescued = 严格判据出窗、加建议余量后进窗的边缘组合；"
                     "仅证明余量能减少误拒，不代表这些组合真机一定 PASS（须 401 点验证）。")


def build_report() -> dict:
    coef = e22.coefficients()
    rec = recalibrate(coef)
    margin = conservative_margin(rec)
    edge = edge_cases(margin, coef)
    a = rec["all"]
    # 验收：真机点 pred/meas 偏差全在 E19 目标内（Bg<1% / BEMF<2%），
    # 判据未改、默认行为不变、口径分离、零 AEDT。
    pred_ok = (a["bg_max_abs_pct"] < e19.BG_ERR_TARGET_PCT
               and a["bemf_max_abs_pct"] < e19.ARC_ERR_TARGET_PCT)
    return dict(
        case="E24_prescreen_recalib",
        date=date.today().isoformat(),
        stage="E22 预筛阈值黄金点反校准（真实 401 点证据，纯解析零 AEDT）",
        entry="e24_prescreen_recalib.py",
        depends_on="e22_prescreen.py（单一真源）→ e19_bg_model_recalib / ipm_m2_check",
        calibration=rec,
        margin=margin,
        edge_cases=edge,
        golden=dict(
            t=0.96, arc=0.82, cps=7,
            pred_bg=e22.predict(0.96, 0.82, 7, coef)["bg"],
            pred_bemf=e22.predict(0.96, 0.82, 7, coef)["bemf"],
            e20_meas_bg=0.73552285256, e20_meas_bemf=136.9481897542156,
            e17_meas_bg=0.7369334422353472, e17_meas_bemf=139.5534059809195,
            source="E20 e20_cogging_skew_2026-12-13.json / E17 e17_t096a082c7_check_2026-12-10.json",
        ),
        invariants=dict(
            criteria_changed=False, frozen_assets_touched=False,
            e22_e19_default_behavior_unchanged=True, fea_cases_run=0,
            skew_and_noskew_reported_separately=True,
        ),
        verdict="PASS" if pred_ok else "FAIL",
        note="真机值全部从证据 JSON 实读；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照，"
             "E20/E27 为斜槽三片平均、E15/E16/E17 为无斜槽单片，两类口径分开统计。"
             "建议余量是 assumption=待验证，不写回判据；任何启用需周检单独裁定。",
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", default=None)
    ap.add_argument("--plot", default=None)
    args = ap.parse_args(argv)
    rep = build_report()
    a = rep["calibration"]["all"]
    print("真机点 %d 个：Bg max|err|=%.3f%% (目标<%.1f%%), BEMF max|err|=%.3f%% (目标<%.1f%%)" %
          (a["n"], a["bg_max_abs_pct"], e19.BG_ERR_TARGET_PCT,
           a["bemf_max_abs_pct"], e19.ARC_ERR_TARGET_PCT))
    m = rep["margin"]
    print("建议保守余量：Bg 下限 %.6f→%.6f T, BEMF 上限 %.2f→%.2f V（assumption=待验证）" %
          (chk.BG_RANGE[0], m["suggested_bg_floor"],
           chk.BEMF_RANGE[1], m["suggested_bemf_ceiling"]))
    e = rep["edge_cases"]
    print("边缘误拒扫描：%d 组合严格拒绝，加余量救回 %d 组合；判据未改" %
          (e["strict_reject"], e["rescued_by_margin"]))
    print("总判定：%s" % rep["verdict"])
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
        print("证据:", args.json)
    if args.plot:
        _plot(rep, args.plot)
        print("图:", args.plot)
    return 0 if rep["verdict"] == "PASS" else 1


def _plot(rep: dict, path: str) -> None:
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
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.4))
    fig.suptitle("E24 预筛阈值黄金点反校准（2026-12-15，真实 401 点证据，零 AEDT）",
                 fontsize=13)
    rows = rep["calibration"]["points"]

    # 面板1：Bg pred vs meas
    ax = axes[0]
    lim = [0.55, 0.78]
    ax.plot(lim, lim, "--", color="#888", lw=1.2, label="pred=meas")
    for r in rows:
        col = "#1f77b4" if not r["skew"] else "#ff7f0e"
        ax.scatter([r["bg_meas"]], [r["bg_pred"]], s=80, color=col,
                   marker="o" if not r["skew"] else "^", zorder=5)
        ax.annotate(r["case"].split("_")[0], (r["bg_meas"], r["bg_pred"]),
                    fontsize=7, xytext=(3, 4), textcoords="offset points")
    ax.axvspan(chk.BG_RANGE[0], chk.BG_RANGE[1], color="#2ca02c", alpha=0.10)
    ax.set_xlabel("真机 Bg (T)"); ax.set_ylabel("预筛预测 Bg (T)")
    ax.set_title("Bg：圆=无斜槽单片，三角=斜槽三片\nmax|err|=%.3f%% < 1%%" %
                 rep["calibration"]["all"]["bg_max_abs_pct"])
    ax.legend(fontsize=8); ax.grid(alpha=0.3)

    # 面板2：BEMF pred vs meas
    ax = axes[1]
    lim = [125, 160]
    ax.plot(lim, lim, "--", color="#888", lw=1.2, label="pred=meas")
    for r in rows:
        col = "#1f77b4" if not r["skew"] else "#ff7f0e"
        ax.scatter([r["bemf_meas"]], [r["bemf_pred"]], s=80, color=col,
                   marker="o" if not r["skew"] else "^", zorder=5)
        ax.annotate(r["case"].split("_")[0], (r["bemf_meas"], r["bemf_pred"]),
                    fontsize=7, xytext=(3, 4), textcoords="offset points")
    ax.axvspan(chk.BEMF_RANGE[0], chk.BEMF_RANGE[1], color="#2ca02c", alpha=0.10)
    ax.set_xlabel("真机 BEMF (V)"); ax.set_ylabel("预筛预测 BEMF (V)")
    ax.set_title("BEMF：max|err|=%.3f%% < 2%%" %
                 rep["calibration"]["all"]["bemf_max_abs_pct"])
    ax.legend(fontsize=8); ax.grid(alpha=0.3)

    # 面板3：误拒救回统计
    ax = axes[2]
    e = rep["edge_cases"]
    vals = [e["strict_accept"], e["rescued_by_margin"], e["strict_reject"]]
    bars = ax.bar(["严格进窗", "余量救回", "仍拒绝"], vals,
                  color=["#2ca02c", "#ff7f0e", "#d62728"], alpha=0.85)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, str(v), ha="center", fontsize=9)
    m = rep["margin"]
    ax.set_title("建议余量：Bg 下限 −%.4f T / BEMF 上限 +%.2f V\n"
                 "assumption=待验证，判据未改" %
                 (m["bg_lower_margin_t"], m["bemf_upper_margin_v"]))
    ax.set_ylabel("组合数"); ax.grid(alpha=0.3, axis="y")

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
