#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型 A 方案 vs 旧基线 —— 视觉对比图（KEEP，证据交付）。

用户 2026-12-03 15:41 反馈「槽型怎么还是没有改变？」：
实际代码与真机 3D 几何都已是 A 方案（Bs1=1.0 / Hs2=16.5 / yoke_min=12.0，
见账本 I45），但 3D 导出图是侧视拉长图（电机呈细棍状），根本看不到槽形，
造成"看起来没变"的错觉。本脚本画 XY 剖面正视图作对照证据。

用法：
    python plots_slot_compare.py [--out <png>]
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import ipm_geom  # noqa: E402

RESULTS = os.path.abspath(os.path.join(_HERE, "..", "results", "figures", "2026-12-03"))
DEFAULT_OUT = os.path.join(RESULTS, "slot_A_vs_baseline.png")


def slot_polygon(cfg) -> list[tuple[float, float]]:
    """取一个槽的 11 点梨形轮廓（本地坐标，x 径向 / y 切向）。"""
    sc = ipm_geom.slot_only(cfg)
    return ipm_geom.slot_profile.pear_key_points(sc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args(argv)

    new = ipm_geom.IPMConfig()
    old = replace(new, slot_Bs1=1.5, slot_Hs2=13.5, yoke_min=15.0)

    s_new = ipm_geom.derive_slot(new)
    s_old = ipm_geom.derive_slot(old)
    r_new, r_old = s_new["radii"], s_old["radii"]

    fig, axes = plt.subplots(1, 2, figsize=(13, 7.2))
    cases = [
        (axes[0], old, s_old, r_old, "OLD baseline", "#6b7280"),
        (axes[1], new, s_new, r_new, "NEW  A-plan", "#dc2626"),
    ]

    for ax, cfg, s, r, title, color in cases:
        pts = slot_polygon(cfg)
        # 镜像出完整槽（轮廓是半槽，关于 y=0 对称）
        full = [(x, y) for (x, y) in pts] + [(x, -y) for (x, y) in reversed(pts)]
        ax.add_patch(
            Polygon(
                full,
                closed=True,
                facecolor="#fde68a" if color == "#dc2626" else "#e5e7eb",
                edgecolor=color,
                linewidth=2.0,
                label="slot (copper area %.1f mm2)" % s["areas"]["slot_analytic"],
            )
        )
        # 轭部边界（外径）
        r_out = cfg.stator_od / 2.0
        r_bore = cfg.stator_id / 2.0
        ax.axhline(r_bore, color="#2563eb", lw=1.2, ls="--", label="stator bore R=%.2f" % r_bore)
        ax.axhline(r_out, color="#111827", lw=1.4, label="stator OD R=%.2f" % r_out)
        # 轭内边界 = 定子外半径 − 轭厚（不是 bore + 轭厚，2026-12-03 首版画错已修）
        yoke_inner = r_out - r["h_yoke"]
        ax.axhline(
            yoke_inner, color="#059669", lw=1.2, ls=":", label="yoke inner R=%.2f" % yoke_inner
        )

        # 关键尺寸标注
        y_txt = cfg.slot_Bs2 / 2.0 + 1.2
        ax.annotate(
            "Bs1 = %.2f" % cfg.slot_Bs1,
            xy=(r["x1"], cfg.slot_Bs1 / 2.0),
            xytext=(r["x1"] + 0.6, y_txt),
            fontsize=10,
            color=color,
            arrowprops=dict(arrowstyle="->", color=color, lw=1.0),
        )
        ax.annotate(
            "Hs2 = %.2f" % cfg.slot_Hs2,
            xy=(r["x3"], -cfg.slot_Bs2 / 2.0),
            xytext=(r["x3"] - 1.0, -cfg.slot_Bs2 / 2.0 - 3.2),
            fontsize=10,
            color=color,
            arrowprops=dict(arrowstyle="->", color=color, lw=1.0),
        )
        ax.annotate(
            "yoke = %.1f" % r["h_yoke"],
            xy=(r_out - r["h_yoke"] / 2.0, r_out - 1.0),
            xytext=(r_out - 12.0, r_out - 4.0),
            fontsize=10,
            color="#059669",
            arrowprops=dict(arrowstyle="->", color="#059669", lw=1.0),
        )

        ax.set_title(
            "%s\nslot area %.2f mm2 | depth %.2f mm | B_yoke %.4f T"
            % (title, s["areas"]["slot_analytic"], r["x4"] - r["x0"], s["flux"]["B_yoke"]),
            fontsize=11,
        )
        ax.set_xlabel("radial x [mm]")
        ax.set_ylabel("tangential y [mm]")
        ax.set_aspect("equal")
        ax.set_xlim(44.0, 76.0)
        ax.set_ylim(-12.0, 12.0)
        ax.grid(alpha=0.25, lw=0.5)
        ax.legend(loc="lower right", fontsize=8)

    fig.suptitle(
        "Stator slot: OLD vs A-plan (same stator OD 150 / bore R46.5). "
        "A-plan removes shoulder step (Bs1=Bs0) and deepens slot (+3mm)",
        fontsize=11.5,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fig.savefig(args.out, dpi=150)
    print("图：%s" % args.out)
    print("OLD: area %.3f, depth %.2f, yoke %.2f, B_yoke %.4f" % (
        s_old["areas"]["slot_analytic"], r_old["x4"] - r_old["x0"], r_old["h_yoke"], s_old["flux"]["B_yoke"]))
    print("NEW: area %.3f, depth %.2f, yoke %.2f, B_yoke %.4f" % (
        s_new["areas"]["slot_analytic"], r_new["x4"] - r_new["x0"], r_new["h_yoke"], s_new["flux"]["B_yoke"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
