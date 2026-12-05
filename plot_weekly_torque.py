#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从三片 401 点 tq_load.csv 绘制斜槽平均转矩曲线（dpi≥150，SI 单位标注）。

用法（仓库根目录执行）：
    python scripts/plot_weekly_torque.py --stem csv_spm_m3_spm_t065c8_skew075_ascheme \
        --out projects/results/figures/2026-12-05/torque_a_t065c8_skew075.png

数据来自 D:/ANSYS_Run/<stem>_s{0,1,2}/tq_load.csv；只读取，不修改 FEA 结果。
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RUN_ROOT = Path("D:/ANSYS_Run")


def read_tq(path: Path) -> tuple[list[float], list[float]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    header, body = rows[0], rows[1:]
    t_idx = next(i for i, h in enumerate(header) if "Time" in h)
    q_idx = next(i for i, h in enumerate(header) if "Torque" in h)
    h_txt = header[q_idx]
    scale = 1.0
    if "mNewtonMeter" in h_txt:
        scale = 1e-3
    elif "uNewtonMeter" in h_txt or "MicronewtonMeter" in h_txt:
        scale = 1e-6
    return ([float(r[t_idx]) for r in body],
            [float(r[q_idx]) * scale for r in body])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stem", required=True, help="D:/ANSYS_Run 下三片 CSV 目录共同前缀")
    ap.add_argument("--out", required=True, help="输出 PNG 路径")
    ap.add_argument("--label", default="SPM A 方案 8p48s / 斜槽 0.75 槽距 / t_pm=0.65 mm / cps=8")
    args = ap.parse_args()

    times, series = [], []
    for i in range(3):
        t, q = read_tq(RUN_ROOT / f"{args.stem}_s{i}" / "tq_load.csv")
        times.append(t)
        series.append(q)
    if len({len(t) for t in times}) != 1:
        raise ValueError("三片采样点数量不一致")
    n = len(times[0])
    for t in times[1:]:
        if [round(x, 6) for x in t] != [round(x, 6) for x in times[0]]:
            raise ValueError("三片时间轴未逐点对齐")

    avg = [sum(s[i] for s in series) / 3 for i in range(n)]
    t_avg = sum(avg) / n
    pp = max(avg) - min(avg)

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=180)
    colors = ["#1f77b4", "#2ca02c", "#ff7f0e"]
    for i, q in enumerate(series):
        ax.plot(times[0], q, lw=0.7, alpha=0.45, color=colors[i],
                label=f"切片 s{i}（转子初角 ±2.8125°/0°）")
    ax.plot(times[0], avg, lw=2.0, color="#d62728",
            label=f"三片逐点平均：T_avg={t_avg:.4f} N·m，峰峰={pp:.4f} N·m（{pp / t_avg * 100:.4f}%）")
    ax.axhline(t_avg, color="#d62728", ls="--", lw=0.8, alpha=0.6)
    ax.axhline(22.5, color="#7f7f7f", ls=":", lw=1.0, label="T_avg 下限 22.5 N·m")
    ax.axhline(27.5, color="#7f7f7f", ls=":", lw=1.0, label="T_avg 上限 27.5 N·m")
    ax.set_xlabel("时间 t / ms（1500 rpm，401 点，步长 0.05 ms）")
    ax.set_ylabel("电磁转矩 T / N·m")
    ax.set_title(args.label)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper right", fontsize=8, framealpha=0.9)
    fig.tight_layout()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)
    print(f"WROTE {args.out}  points={n}  T_avg={t_avg:.4f} N.m  pp={pp:.4f} N.m "
          f"({pp / t_avg * 100:.4f}%)")


if __name__ == "__main__":
    main()
