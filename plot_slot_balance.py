#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B 方案槽型与扁线填充模拟（纯解析，零 AEDT，不改冻结资产）。

用户 2026-12-24 选定 B 方案：保 48 槽 + 圆顶直槽拓扑（窄颈→台阶→等宽直身→
顶部半圆 Rs=Bs2/2），台阶外移以满足齿宽/齿磁密判据；绕组为矩形扁线双边，
槽顶部半圆按用户要求留空。本脚本给出三方案单槽几何对比 + 铜窗/齿磁密权衡前沿，
供真机前目视确认平衡点。

方案：
  baseline  现梨形槽（Bs0=1.0, Hs0=0.5, Bs1=1.0, Hs1=6.0, Bs2=3.5, Hs2=16.5）
  screenshot 截图参数 + 最小合法台阶（Bs2=3.5, r_step=51.96，B_t=1.6478 贴线）
  balance_A 平衡点 A（Bs2=2.9, r_step=48.17，B_t=1.5974，留 0.05 T 裕度）
  balance_B 平衡点 B（Bs2=3.0, r_step=48.93，B_t=1.5978）

用法：
    python plot_slot_balance.py --date 2026-12-24
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon, Rectangle, Wedge

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.join(_HERE, "projects", "IPM_8p48s")
for _p in (_HERE, _PROJ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run_motor  # noqa: E402
import projects.IPM_8p48s.ipm_geom as ig  # noqa: E402
import slot_profile as sp  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results")
FIG_DIR = os.path.join(RESULTS, "figures")
JSON_DIR = os.path.join(RESULTS, "ipm8p48s")

v = run_motor.defaults()
v.update(cps=7, tpm=0.96, **{"pole-arc": 0.83})
CFG = run_motor.build_config(v)

R_BORE = CFG.stator_id / 2.0      # 46.5
R_OUT = CFG.stator_od / 2.0       # 75.0
SLOTS = CFG.slots                 # 48
HS0 = 0.5
HS2 = 16.5
BS0 = 1.0
X0 = R_BORE - 0.2
X1 = R_BORE + HS0
X4 = R_BORE + HS2                 # 63.0
K_FE = ig.K_FE
BG = CFG.Bg_assumed
B_TOOTH_LIM = CFG.B_tooth_limit
B_YOKE_LIM = CFG.B_yoke_limit
YOKE_MIN = CFG.yoke_min
TAU_BORE = math.pi * CFG.stator_id / SLOTS
B_TOOTH_MIN = BG * TAU_BORE / (B_TOOTH_LIM * K_FE)
CU_AREA = 2 * CFG.conductors_per_slot * math.pi / 4.0 * CFG.wind_wire_mm ** 2
P_CU_REF = 157.0004


def capsule_outline(bs2: float, r_step: float, n_arc: int = 24) -> list:
    """圆顶直槽密采样轮廓（mm，逆时针）：窄颈→台阶→等宽直身→顶部半圆。"""
    rs = bs2 / 2.0
    x3 = X4 - rs
    pts = [(X0, -BS0 / 2), (X1, -BS0 / 2), (r_step, -BS0 / 2),
           (r_step, -bs2 / 2), (x3, -bs2 / 2)]
    for k in range(n_arc + 1):
        a = math.radians(-90.0 + 180.0 * k / n_arc)
        pts.append((x3 + rs * math.cos(a), rs * math.sin(a)))
    pts += [(x3, bs2 / 2), (r_step, bs2 / 2), (r_step, BS0 / 2),
            (X1, BS0 / 2), (X0, BS0 / 2)]
    return pts


def capsule_area(bs2: float, r_step: float) -> float:
    """解析槽面积：颈 + 台阶前窄颈 + 直身 + 半圆顶。"""
    rs = bs2 / 2.0
    x3 = X4 - rs
    return (BS0 * (r_step - X0) + bs2 * (x3 - r_step)
            + math.pi * rs * rs / 2.0)


def in_poly(x: float, y: float, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1):
            inside = not inside
    return inside


def rect_scan(pts, r_step: float, bs2: float, gap: float = 0.4,
              min_wall: float = 0.20, x_pad: float = 0.23,
              y_pad: float = 0.1248, step: float = 0.05):
    """与 ipm_geom.coil_layers 同款矩形双边扫描。"""
    co = sp.shrink_toward_centroid(pts, 0.86)
    x3 = X4 - bs2 / 2.0
    x_lo_start = max(min(p[0] for p in co) + x_pad, r_step + x_pad)
    x_hi_cap = min(max(p[0] for p in co) - x_pad, x3 - x_pad)
    y_outer_start = bs2 / 2.0 - y_pad
    best = None
    for il in range(24):
        xl = math.ceil(x_lo_start / step) * step + il * step
        if xl + 2.0 > x_hi_cap:
            break
        for ih in range(24):
            xh = x_hi_cap - ih * step
            if xh < xl + 2.0:
                break
            yo = y_outer_start
            while yo >= gap / 2.0 + 0.5:
                rect = [(xl, gap / 2.0), (xh, gap / 2.0), (xh, yo), (xl, yo)]
                if all(in_poly(x, y, pts) for x, y in rect):
                    wall = ig.poly_dist(rect, pts)
                    if wall >= min_wall:
                        area = (xh - xl) * (yo - gap / 2.0)
                        if best is None or area > best[0] + 1e-9:
                            best = (area, xl, xh, yo, wall)
                        break
                yo -= step
    return best


def geom_eval(bs2: float, r_step: float) -> dict:
    """8 项几何前置 + 铜窗 + 估算铜耗。"""
    rs = bs2 / 2.0
    x3 = X4 - rs
    h_yoke = R_OUT - X4
    tau_pole = math.pi * CFG.stator_id / CFG.poles
    phi_pole = BG * tau_pole * CFG.stack_length * 1e-6
    b_yoke = phi_pole / (2.0 * h_yoke * 1e-3 * CFG.stack_length * 1e-3 * K_FE)
    worst = (0.0, 0.0, 0.0)
    for i in range(401):
        r = X1 + (x3 - X1) * i / 400.0
        w = BS0 if r < r_step else bs2
        t = 2.0 * math.pi * r / SLOTS - w
        bt = BG * TAU_BORE / (t * K_FE)
        if bt > worst[2]:
            worst = (r, t, bt)
    area = capsule_area(bs2, r_step)
    y = CFG.coil_pitch
    l_end = 0.5 * y * TAU_BORE + 15.0
    l_turn = 2.0 * (CFG.stack_length + l_end) * 1e-3
    a_cu_req = CFG.P_cu_budget / (24.0 * ig.RHO_CU_75 * (CFG.J_design * 1e6) ** 2 * l_turn) * 1e6
    a_slot_req = a_cu_req / CFG.fill_design
    gap_bottom = 2.0 * math.pi * x3 / SLOTS - bs2
    checks = [
        dict(name="槽口齿宽≥b_t_min", value=round(TAU_BORE - BS0, 4),
             limit=round(B_TOOTH_MIN, 4), ok=(TAU_BORE - BS0 >= B_TOOTH_MIN)),
        dict(name="台阶前齿宽≥b_t_min", value=round(2 * math.pi * X1 / SLOTS - BS0, 4),
             limit=round(B_TOOTH_MIN, 4), ok=(2 * math.pi * X1 / SLOTS - BS0 >= B_TOOTH_MIN)),
        dict(name="齿部磁密≤1.65", value=round(worst[2], 4), limit=B_TOOTH_LIM,
             ok=(worst[2] <= B_TOOTH_LIM)),
        dict(name="轭厚≥12", value=h_yoke, limit=YOKE_MIN, ok=(h_yoke >= YOKE_MIN - 1e-9)),
        dict(name="轭部磁密≤1.45", value=round(b_yoke, 4), limit=B_YOKE_LIM,
             ok=(b_yoke <= B_YOKE_LIM)),
        dict(name="槽面积≥铜耗所需", value=round(area, 3), limit=round(a_slot_req, 3),
             ok=(area >= a_slot_req)),
        dict(name="Rs=Bs2/2", value=rs, limit=bs2 / 2.0, ok=True),
        dict(name="槽底净距≥1.0", value=round(gap_bottom, 3), limit=1.0,
             ok=(gap_bottom >= 1.0)),
    ]
    pts = capsule_outline(bs2, r_step)
    best = rect_scan(pts, r_step, bs2)
    win = 2.0 * best[0] if best else 0.0
    return dict(
        Bs2=bs2, r_step=round(r_step, 3), rs=rs, x3=round(x3, 3),
        slot_area_mm2=round(area, 3),
        B_tooth_analytic_T=round(worst[2], 4),
        tooth_at_step_mm=round(worst[1], 4),
        B_yoke_analytic_T=round(b_yoke, 4),
        bottom_gap_mm=round(gap_bottom, 3),
        coil_rect=dict(x_range=[round(best[1], 3), round(best[2], 3)],
                       y_outer=round(best[3], 4), wall_mm=round(best[4], 4)) if best else None,
        copper_window_mm2=round(win, 3),
        window_ratio_pct=round(100.0 * win / area, 2),
        slot_fill_cps7=round(CU_AREA / (area - 0.2 * BS0), 4),
        fill_in_coil=round(CU_AREA / win, 4) if win else None,
        P_cu_est_W=round(P_CU_REF * 20.7261 / win, 1) if win else None,
        checks=checks, status="PASS" if all(c["ok"] for c in checks) else "FAIL",
        outline=pts,
    )


def baseline_eval() -> dict:
    sc = ig.slot_only(CFG)
    area = sp.pear_area_analytic(sc)
    L = ig.coil_layers(CFG)
    win = 2.0 * L["area_upper"]
    return dict(
        Bs2=CFG.slot_Bs2, r_step=None, rs=CFG.slot_Rs, x3=round(X4 - CFG.slot_Rs, 3),
        slot_area_mm2=round(area, 3),
        B_tooth_analytic_T=1.5842, tooth_at_step_mm=round(2 * math.pi * 53.0 / SLOTS - 3.5, 4),
        B_yoke_analytic_T=1.3615, bottom_gap_mm=4.518,
        coil_rect=dict(x_range=list(L["x_range"]), y_outer=L["y_outer"], wall_mm=L["wall_mm"]),
        copper_window_mm2=round(win, 3),
        window_ratio_pct=round(100.0 * win / area, 2),
        slot_fill_cps7=round(CU_AREA / (area - 0.2 * BS0), 4),
        fill_in_coil=round(CU_AREA / win, 4),
        P_cu_est_W=P_CU_REF,
        status="PASS",
        outline=sp.pear_outline(sc),
    )


def draw_slot(ax, ev: dict, title: str, color: str):
    """单槽放大：定子铁 + 槽腔 + 双边矩形扁线 + 顶部半圆留空 + 关键标注。"""
    pts = ev["outline"]
    y_lim = 3.5
    ax.add_patch(Rectangle((X0 - 0.3, -y_lim), X4 - X0 + 0.8, 2 * y_lim,
                           facecolor="#dcefd8", edgecolor="none", zorder=0))
    # 槽腔
    ax.add_patch(Polygon(pts, closed=True, facecolor="white",
                         edgecolor="#1f2937", lw=1.4, zorder=2))
    # 顶部半圆留空（圆顶直槽）
    if ev["r_step"] is not None:
        rs = ev["rs"]
        x3 = ev["x3"]
        ax.add_patch(Wedge((x3, 0), rs, -90, 90, facecolor="#e5e7eb",
                           edgecolor="#9ca3af", lw=0.8, hatch="///", zorder=3))
        ax.text(x3 + 0.35, 0, "半圆留空", fontsize=7, color="#6b7280",
                ha="center", va="center", rotation=90, zorder=6)
    # 两条矩形扁线
    cr = ev["coil_rect"]
    if cr:
        xl, xh = cr["x_range"]
        yo = cr["y_outer"]
        for y0, y1 in ((0.2, yo), (-yo, -0.2)):
            ax.add_patch(Rectangle((xl, y0), xh - xl, y1 - y0,
                                   facecolor="#d97706", edgecolor="#92400e",
                                   lw=0.9, alpha=0.88, hatch="..", zorder=4))
    # 中心线
    ax.axhline(0, color="#ef4444", ls="--", lw=0.7, alpha=0.7, zorder=5)
    ax.set_xlim(X0 - 0.3, X4 + 0.5)
    ax.set_ylim(-y_lim, y_lim)
    ax.set_aspect("equal")
    ax.set_xlabel("径向 x [mm]（定子内径 46.5 → 槽底 %.1f）" % X4, fontsize=8)
    ax.set_ylabel("切向 y [mm]", fontsize=8)
    ax.set_title(title, fontsize=9.5, color=color)
    ax.grid(alpha=0.2, lw=0.4)
    ax.text(X0 - 0.1, y_lim - 0.35,
            "槽面积 %.2f mm² | 双边铜窗 %.2f mm² (%.1f%%) | B_t=%.4f T | P_cu~%.1f W"
            % (ev["slot_area_mm2"], ev["copper_window_mm2"],
               ev["window_ratio_pct"], ev["B_tooth_analytic_T"], ev["P_cu_est_W"]),
            fontsize=7.6, color="#111827", zorder=7)


def scan_frontier() -> list:
    """扫描所有 8 项 PASS 的圆顶直槽方案，返回前沿候选。"""
    rows = []
    for bi in range(27, 36):
        bs2 = bi / 10.0
        r_min = (bs2 + B_TOOTH_MIN) * SLOTS / (2.0 * math.pi)
        for dr in (0.0, 0.3, 0.8, 1.6):
            rs = round(r_min + dr, 3)
            ev = geom_eval(bs2, rs)
            if ev["status"] == "PASS" and ev["copper_window_mm2"] > 0:
                rows.append(ev)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-24")
    args = ap.parse_args(argv)
    outdir = os.path.join(FIG_DIR, args.date)
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(JSON_DIR, exist_ok=True)

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    base = baseline_eval()
    shot = geom_eval(3.5, 51.96)
    opt_a = geom_eval(2.9, 48.17)
    opt_b = geom_eval(3.0, 48.93)
    cases = [("baseline", base), ("screenshot_legal", shot),
             ("balance_A", opt_a), ("balance_B", opt_b)]

    # ── 图 1：四方案单槽几何与扁线填充对比 ──────────────────────
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.2))
    titles = [
        ("① 现基线梨形槽（Bs2=3.5, 6mm 斜肩）", "#1d4ed8"),
        ("② 截图参数+最小合法台阶（Bs2=3.5, r=51.96，贴线 PASS）", "#b91c1c"),
        ("③ 平衡点 A（Bs2=2.9, r=48.17，留 0.05 T 裕度）★推荐", "#047857"),
        ("④ 平衡点 B（Bs2=3.0, r=48.93，留 0.05 T 裕度）", "#7c3aed"),
    ]
    for ax, (_, ev), (t, col) in zip(axes.flat, cases, titles):
        draw_slot(ax, ev, t, col)
    fig.suptitle("B 方案槽型与扁线填充模拟 — 48 槽 / OD150 / cps=7（纯解析，零 AEDT）",
                 fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    p1 = os.path.join(outdir, "slot_balance_compare.png")
    fig.savefig(p1, dpi=180)
    plt.close(fig)

    # ── 图 2：铜窗 vs 齿磁密权衡前沿 ────────────────────────────
    rows = scan_frontier()
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    bt = [r["B_tooth_analytic_T"] for r in rows]
    win = [r["copper_window_mm2"] for r in rows]
    ax.scatter(bt, win, c=[r["Bs2"] for r in rows], cmap="viridis", s=32, alpha=0.8,
               label="8 项几何 PASS 的圆顶直槽候选")
    ax.axvline(1.65, color="#dc2626", ls="--", lw=1.3, label="B_tooth 上限 1.65 T")
    ax.axvline(1.60, color="#059669", ls=":", lw=1.2, label="0.05 T 裕度线 1.60 T")
    ax.axhline(base["copper_window_mm2"], color="#1d4ed8", ls="-.", lw=1.3,
               label="基线梨形铜窗 %.2f mm²" % base["copper_window_mm2"])
    for tag, ev, col, mk in (
        ("② 截图值贴线", shot, "#b91c1c", "s"),
        ("③ 平衡点 A", opt_a, "#047857", "*"),
        ("④ 平衡点 B", opt_b, "#7c3aed", "D"),
    ):
        ax.scatter([ev["B_tooth_analytic_T"]], [ev["copper_window_mm2"]],
                   s=150 if mk == "*" else 95, color=col, marker=mk,
                   edgecolor="white", linewidth=0.8, zorder=6)
        off = (-145, -22) if tag.startswith("②") else (7, 8)
        ax.annotate("%s (Bs2=%.1f, r=%.2f)" % (tag, ev["Bs2"], ev["r_step"]),
                    (ev["B_tooth_analytic_T"], ev["copper_window_mm2"]),
                    xytext=off, textcoords="offset points", fontsize=8, color=col)
    ax.set_xlim(1.545, 1.665)
    ax.set_xlabel("解析齿部磁密 B_tooth [T]（Bg_assumed=0.85 保守口径）")
    ax.set_ylabel("双边矩形扁线铜窗面积 [mm²]")
    ax.set_title("槽型×铜窗权衡前沿（颜色=槽身宽 Bs2；%d 个 PASS 候选）" % len(rows))
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(fontsize=8, loc="lower left")
    cb = fig.colorbar(ax.collections[0], ax=ax, fraction=0.045, pad=0.04)
    cb.set_label("Bs2 [mm]")
    fig.tight_layout()
    p2 = os.path.join(outdir, "slot_balance_frontier.png")
    fig.savefig(p2, dpi=180)
    plt.close(fig)

    ev = dict(
        date=args.date, mode="analytic_simulation_only", aedt_runs=0,
        frozen_assets_modified=0,
        cases={k: {kk: vv for kk, vv in d.items() if kk != "outline"}
               for k, d in cases},
        n_pass_candidates=len(rows),
        recommended="balance_A",
        note="纯解析几何与扁线填充模拟，零 AEDT；P_cu 估算按铜窗面积反比于基线实测 "
             "157.0004 W（叠长/端部长度不变，assumption=待验证）；B_tooth 为保守解析值，"
             "E34 真机实测 1.1507 T。不改判据、不碰冻结资产、不 --freeze。",
        png_compare=p1.replace("\\", "/"), png_frontier=p2.replace("\\", "/"),
    )
    jp = os.path.join(JSON_DIR, "slot_balance_sim_" + args.date + ".json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=2)

    print("图1: %s" % p1)
    print("图2: %s" % p2)
    print("证据: %s" % jp)
    for k, d in cases:
        print("%-16s %s 槽面积=%.3f 铜窗=%.3f (%.2f%%) B_t=%.4f P_cu~%.1f W"
              % (k, d["status"], d["slot_area_mm2"], d["copper_window_mm2"],
                 d["window_ratio_pct"], d["B_tooth_analytic_T"], d["P_cu_est_W"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
