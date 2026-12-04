#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E8 损耗与转矩出图 —— 读 e8_fea.json + 原始 CSV，落 PNG 到 figures/<date>/。

图 1 `e8_loss_breakdown.png`：四项损耗横向柱状 + 饼图（带数值与占比），标注效率。
图 2 `e8_torque.png`：401 点转矩时程，标注末电周期均值。
"""
from __future__ import annotations

import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import rcParams  # noqa: E402

rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
rcParams["axes.unicode_minus"] = False
rcParams["figure.dpi"] = 100

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))

LABELS = {
    "P_cu": "定子铜耗 P_cu",
    "P_fe": "铁耗 P_fe (定+转)",
    "P_pm": "磁钢涡流 P_pm",
    "P_stray": "杂散 P_stray",
}


def load_series(path: str) -> tuple[list[float], list[float]]:
    xs, ys = [], []
    if not os.path.isfile(path):
        return xs, ys
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for raw in f:
            s = raw.strip()
            if not s or s.startswith('"'):
                continue
            cells = s.split(",")
            if len(cells) < 2:
                continue
            try:
                xs.append(float(cells[0]))
                ys.append(float(cells[1]))
            except ValueError:
                continue
    return xs, ys


def plot_breakdown(res: dict, out: str) -> str:
    losses = res["losses_w"]
    keys = ["P_cu", "P_fe", "P_pm", "P_stray"]
    vals = [losses.get(k, 0.0) for k in keys]
    total = sum(vals) if sum(vals) > 0 else 1.0
    pcts = [100.0 * v / total for v in vals]
    colors = ["#C0504D", "#4F81BD", "#9BBB59", "#7F7F7F"]

    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.6),
                             gridspec_kw={"width_ratios": [1.35, 1]})
    ax = axes[0]
    ypos = list(range(len(keys)))[::-1]
    bars = ax.barh(ypos, vals, color=colors, height=0.58,
                   edgecolor="black", linewidth=0.7)
    ax.set_yticks(ypos)
    ax.set_yticklabels([LABELS[k] for k in keys], fontsize=10)
    ax.set_xlabel("损耗 (W)", fontsize=10)
    ax.set_title("E8 损耗分项（401 点 FEA，末电周期 200 点均值）", fontsize=11)
    ax.grid(axis="x", linestyle=":", alpha=0.55)
    xmax = max(vals) if max(vals) > 0 else 1.0
    ax.set_xlim(0, xmax * 1.34)
    for b, v, p in zip(bars, vals, pcts):
        ax.text(b.get_width() + xmax * 0.02,
                b.get_y() + b.get_height() / 2,
                "%.2f W  (%.1f%%)" % (v, p),
                va="center", fontsize=9.5)

    ax2 = axes[1]
    nz = [(LABELS[k], v, c) for k, v, c in zip(keys, vals, colors) if v > 0]
    if nz:
        wedges, _txts, _autos = ax2.pie(
            [x[1] for x in nz], labels=None, colors=[x[2] for x in nz],
            autopct=lambda p: "%.1f%%" % p, startangle=100,
            wedgeprops={"edgecolor": "white", "linewidth": 1.2},
            textprops={"fontsize": 9.5})
        ax2.legend(wedges,
                   ["%s  %.2f W" % (x[0], x[1]) for x in nz],
                   loc="upper center", bbox_to_anchor=(0.5, -0.03),
                   fontsize=9, frameon=False, ncol=1)
    ax2.set_title("损耗占比", fontsize=11)

    eta = res["eta_pct"]
    verdict = res["efficiency"]["verdict"]
    crit = res["efficiency"]["criterion"]
    fig.suptitle(
        "E8 效率 FEA  ——  η = %.2f%%  (%s)   |   目标 ≥ %.1f%% / 下限 ≥ %.1f%%"
        % (eta, verdict, 100 * crit["target"], 100 * crit["min"]),
        fontsize=13, y=0.98)
    fig.text(0.5, 0.015,
             "P_mech = %.3f W (T_avg = %.3f N·m)，总损耗 %.2f W；"
             "P_pm/P_stray 未计入（磁钢涡流开关未开、杂散未建模），η 为上界；"
             "铁耗曲线源 JFE 35JN270（替代 M270-35A，assumption 待 Epstein 验证）"
             % (res["p_mech_w"], res["torque"]["t_avg_nm"], total),
             ha="center", fontsize=8.0, color="#444444")
    fig.tight_layout(rect=[0, 0.05, 1, 0.94])
    fig.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_torque(res: dict, out: str) -> str | None:
    path = res["csv_files"]["torque"]
    xs, ys = load_series(path)
    if not xs:
        return None
    fig, ax = plt.subplots(figsize=(10.0, 4.6))
    ax.plot(xs, ys, color="#2E5C8A", linewidth=1.1, label="Moving1.Torque")
    t_avg = res["torque"]["t_avg_nm"]
    ax.axhline(t_avg, color="#C0504D", linestyle="--", linewidth=1.2,
               label="T_avg = %.3f N·m（末周期 200 点）" % t_avg)
    ax.axvline(xs[-1] if xs else 0, color="none")
    ax.set_xlabel("时间 (ms)", fontsize=10)
    ax.set_ylabel("转矩 (N·m)", fontsize=10)
    ax.set_title("E8 负载转矩时程（401 点，0.02 s / 0.05 ms，含铁损重解）",
                 fontsize=11)
    ax.grid(linestyle=":", alpha=0.55)
    ax.legend(fontsize=9, loc="lower right")
    ax.text(0.012, 0.04,
            "min %.3f / max %.3f N·m；槽型 A、t_pm=0.65 mm、cps=8、I=13.978 A"
            % (res["torque"]["min_nm"], res["torque"]["max_nm"]),
            transform=ax.transAxes, fontsize=8.5, color="#444444")
    fig.tight_layout()
    fig.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_sensitivity(res: dict, out: str) -> str | None:
    """η 随 (P_pm + P_stray) 变化的边界曲线。"""
    sens = res.get("p_extra_sensitivity")
    if not sens:
        return None
    rows = sens["rows"]
    xs = [r["p_pm_plus_p_stray_w"] for r in rows]
    ys = [r["eta_pct"] for r in rows]
    fig, ax = plt.subplots(figsize=(9.6, 4.9))
    ax.plot(xs, ys, "-o", color="#2E5C8A", linewidth=1.6, markersize=4.5,
            label="η（P_cu + P_fe 实测，附加损耗为变量）")
    ax.axhline(93.8, color="#C0504D", linestyle="--", linewidth=1.2,
               label="工程目标 93.8%")
    ax.axhline(93.0, color="#9BBB59", linestyle="--", linewidth=1.2,
               label="验收下限 93.0%")
    be_t = sens["breakeven_extra_w_target_93_8"]
    be_m = sens["breakeven_extra_w_min_93_0"]
    ax.axvline(be_t, color="#C0504D", linestyle=":", linewidth=1.0)
    ax.axvline(be_m, color="#9BBB59", linestyle=":", linewidth=1.0)
    ax.annotate("额外损耗 ≤ %.1f W\n仍达 93.8%%" % be_t, xy=(be_t, 93.8),
                xytext=(be_t + 6, 94.45), fontsize=9, color="#C0504D")
    ax.annotate("≤ %.1f W\n仍达 93.0%%" % be_m, xy=(be_m, 93.0),
                xytext=(be_m + 6, 92.35), fontsize=9, color="#5B7A2E")
    ax.plot([0], [sens["eta_pct_extra0"]], "o", color="#C0504D", markersize=7)
    ax.annotate("实测点 %.2f%%（P_pm/P_stray 未计）" % sens["eta_pct_extra0"],
                xy=(0, sens["eta_pct_extra0"]), xytext=(14, 94.15),
                fontsize=9, color="#C0504D")
    ax.set_ylim(91.2, 95.3)
    ax.set_xlabel("未计入损耗 P_pm + P_stray (W)", fontsize=10)
    ax.set_ylabel("效率 η (%)", fontsize=10)
    ax.set_title("E8 效率对未建模损耗的灵敏度边界", fontsize=11)
    ax.grid(linestyle=":", alpha=0.55)
    ax.legend(fontsize=9, loc="lower left")
    fig.tight_layout()
    fig.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E8 损耗/转矩出图")
    ap.add_argument("--json",
                    default=os.path.join(_ROOT, "projects", "results", "e8e6",
                                         "e8_fea.json"))
    ap.add_argument("--figdir",
                    default=os.path.join(_ROOT, "projects", "results", "figures",
                                         "2026-12-03"))
    args = ap.parse_args(argv)
    with open(args.json, encoding="utf-8") as f:
        res = json.load(f)
    os.makedirs(args.figdir, exist_ok=True)
    p1 = plot_breakdown(res, os.path.join(args.figdir, "e8_loss_breakdown.png"))
    print("wrote", p1)
    p2 = plot_torque(res, os.path.join(args.figdir, "e8_torque.png"))
    print("wrote", p2 if p2 else "SKIP (torque csv missing)")
    p3 = plot_sensitivity(res, os.path.join(args.figdir, "e8_eta_sensitivity.png"))
    print("wrote", p3 if p3 else "SKIP (no sensitivity block)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
