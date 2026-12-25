#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""气隙磁密沿完整圆周展开图（Maxwell Calculator Expressions Plot 样式）。

用户 2026-12-23 给出两张参考图：横轴 Distance [mm]（0–350 mm 完整气隙圆周），
红色 Br、绿色 Bθ/Bt，第一张 Br+Bt 叠加、第二张 Br 单图。

本脚本读项目已导出的 181 点气隙弧 CSV（0–22.5° 半极距，3 片斜槽 0.75 逐点平均，
单位 m / T），按 8 极对称性延拓为完整 360° 机械圆周，横轴换算为沿弧距离
Distance [mm] = θ_mech[rad] × r_gap[mm]，出两张对照样式图 + 证据 JSON。

对称性（8 极，极轴 0°，一个电周期 = 90° 机械 = 4 个 22.5° 段）：
  Br: [half, -half[::-1], -half, +half[::-1]]   (偶于极轴，奇于极间)
  Bt: [half, +half[::-1], -half, -half[::-1]]   (奇于极轴，偶于极间)
完整圆周 = 上述电周期 × 4。

用法：
    python plot_gap_flux_circle.py --case e34_t096a083c7_skew075 [--date 2026-12-23]
纯解析零 AEDT，不改任何既有证据。
"""
from __future__ import annotations

import argparse
import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import plot_gap_flux as pg

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "projects", "results")
FIG_DIR = os.path.join(RESULTS, "figures")
POLES = 8


def rel_repo_path(p: str) -> str:
    """证据 JSON 只记仓库相对路径（POSIX），避免检出目录变化导致 SHA 漂移。"""
    abs_p = os.path.abspath(p)
    try:
        return os.path.relpath(abs_p, ROOT).replace("\\", "/")
    except ValueError:
        return abs_p.replace("\\", "/")
CIRCLE_REPEATS = POLES // 2  # 4 个电周期 = 360° 机械


def full_circle(case: dict) -> dict:
    """把 0–22.5° 半极距延拓为完整 360° 机械圆周，返回 distance_mm / Br / Bt / Bmag。"""
    br, bt, bm = case["br"], case["bt"], case["bmag"]
    br_cyc = np.concatenate([br, -br[::-1], -br, br[::-1]])
    bt_cyc = np.concatenate([bt, bt[::-1], -bt, -bt[::-1]])
    bm_cyc = np.concatenate([bm, bm[::-1], bm, bm[::-1]])
    br_full = np.tile(br_cyc, CIRCLE_REPEATS)
    bt_full = np.tile(bt_cyc, CIRCLE_REPEATS)
    bm_full = np.tile(bm_cyc, CIRCLE_REPEATS)
    r = float(np.mean(case["r_mm"]))
    # 角度 0..360°（去掉末端重复点 360°）
    theta = np.linspace(0.0, 360.0, len(br_full), endpoint=False)
    dist = np.radians(theta) * r
    return dict(distance_mm=dist, theta_deg=theta, br=br_full, bt=bt_full,
                bmag=bm_full, r_gap_mm=r, circumference_mm=2 * math.pi * r)


def style_ax(ax, title: str, ylabel: str, xlim: float):
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("Distance [mm]", fontsize=10)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_xlim(0, xlim)
    ax.grid(True, which="major", color="#c8d2dc", lw=0.6, alpha=0.8)
    ax.grid(True, which="minor", color="#e6ebf0", lw=0.35, alpha=0.6)
    ax.minorticks_on()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="e34_t096a083c7_skew075")
    ap.add_argument("--avg-dir", default=None)
    ap.add_argument("--date", default="2026-12-23")
    ap.add_argument("--xlim", type=float, default=300.0, help="横轴上限 mm（参考图 350）")
    args = ap.parse_args(argv)

    avg_dir = args.avg_dir or os.path.join(pg.RUN_DIR, "csv_spm_m2_" + args.case + "_avg")
    circle = full_circle(pg.load_case(avg_dir))
    outdir = os.path.join(FIG_DIR, args.date)
    os.makedirs(outdir, exist_ok=True)

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    curve_info = ("Br: Setup1: Transient\n3-slice skew 0.75 avg"
                  "\nBt: Setup1: Transient\n3-slice skew 0.75 avg")

    # ── 图 1：Br（红）+ Bt（绿）叠加，参考图 1 ─────────────────────
    fig, ax = plt.subplots(figsize=(12.2, 5.0))
    ax.plot(circle["distance_mm"], circle["br"], color="#e11d1d", lw=1.25, label="Br")
    ax.plot(circle["distance_mm"], circle["bt"], color="#00b400", lw=1.25, label="Bt")
    style_ax(ax, "Calculator Expressions Plot 1 — 气隙圆周展开 Br(红) + Bt(绿)"
             " | %s | r=%.4f mm" % (args.case, circle["r_gap_mm"]),
             "Br, Bt [T]", args.xlim)
    ax.legend(loc="upper right", fontsize=8.5, framealpha=0.92,
              title="Curve Info\n" + curve_info, title_fontsize=7.5)
    p1 = os.path.join(outdir, "gap_circle_br_bt_" + args.case + ".png")
    fig.tight_layout()
    fig.savefig(p1, dpi=180)
    plt.close(fig)

    # ── 图 2：Br 单图，参考图 2 ───────────────────────────────────
    fig, ax = plt.subplots(figsize=(12.2, 5.0))
    ax.plot(circle["distance_mm"], circle["br"], color="#e11d1d", lw=1.25, label="Br")
    style_ax(ax, "Calculator Expressions Plot 1 — 气隙圆周展开 Br"
             " | %s | r=%.4f mm" % (args.case, circle["r_gap_mm"]),
             "Br [T]", args.xlim)
    ax.legend(loc="upper right", fontsize=8.5, framealpha=0.92,
              title="Curve Info\nBr: Setup1: Transient\n3-slice skew 0.75 avg",
              title_fontsize=7.5)
    p2 = os.path.join(outdir, "gap_circle_br_" + args.case + ".png")
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)

    # ── 证据 JSON ────────────────────────────────────────────────
    ev = dict(
        case=args.case, source_avg_csvdir=pg.symbolic_avg_dir(avg_dir),
        r_gap_mm=round(circle["r_gap_mm"], 4),
        circumference_mm=round(circle["circumference_mm"], 4),
        pole_pitch_mm=round(circle["circumference_mm"] / POLES, 4),
        n_points_full_circle=len(circle["br"]),
        n_points_half_pole=181,
        Br_max_T=round(float(np.max(circle["br"])), 9),
        Br_min_T=round(float(np.min(circle["br"])), 9),
        Bt_max_T=round(float(np.max(np.abs(circle["bt"]))), 9),
        Bmag_max_T=round(float(np.max(circle["bmag"])), 9),
        png_br_bt=rel_repo_path(p1), png_br=rel_repo_path(p2),
        note="由 0–22.5° 半极距 181 点 3片斜槽逐点平均 CSV 按 8 极对称性延拓为完整"
             "360° 机械圆周（4 电周期）；Br=[half,-half[::-1],-half,half[::-1]]，"
             "Bt=[half,half[::-1],-half,-half[::-1]]；Distance=θ_mech[rad]×r_gap。"
             "纯解析零 AEDT，不生成新仿真值。",
    )
    jp = os.path.join(RESULTS, "ipm8p48s", "gap_circle_" + args.case + ".json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=2)

    print("图1 (Br+Bt): %s" % p1)
    print("图2 (Br):    %s" % p2)
    print("证据:        %s" % jp)
    print("周长 %.4f mm / 极距 %.4f mm / 点数 %d；Br [%.6f, %.6f] T / Bt_max %.6f T"
          % (ev["circumference_mm"], ev["pole_pitch_mm"], ev["n_points_full_circle"],
             ev["Br_min_T"], ev["Br_max_T"], ev["Bt_max_T"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
