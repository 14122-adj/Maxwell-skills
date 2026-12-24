#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""磁密云图（Mag_B 场探针极坐标网格）+ 径向力波空间阶次谱（可行性验证）。

云图来源：Maxwell FieldsReporter.ExportToFile 在已求解 E34 中间片
`SPM_8p48s_M2_e34_t096a083c7_skew075_s1.aedt` 上导出 0–45° 扇区
121 半径 × 181 角度 = 21901 点 Mag(<Bx,By,0>)（t=0.02 s，不重解），
按 8 极对称延拓为完整 360° 机械圆周，matplotlib contourf 渲染云图。

径向力波空间阶次：由 E34 三片斜槽平均气隙弧 Br(θ) 按
  p_r(θ) = Br(θ)^2 / (2 μ0)   [N/m²]
算单时刻空间分布，对 1 个电周期（90° 机械）做 rFFT，得到机械空间阶次
m = 4 × h_elec（8 极 ⇒ 4 个电周期/360°）。**只有空间阶次，没有频率维度**，
频率维度需要多时刻气隙场 FEA（B8/G6 仍 NEED-DECISION，本脚本不越界）。

用法：
    python plot_field_cloud.py --tag e34_t096a083c7_skew075_s1 [--date 2026-12-23]
纯解析后处理，零新 AEDT、不生成新仿真值、不改既有证据。
"""
from __future__ import annotations

import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import plot_gap_flux as pg

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "results")
FIG_DIR = os.path.join(RESULTS, "figures")
POLES = 8
NR = 121
NT = 181
R_MAX_MM = 76.0
MU0 = 4.0 * np.pi * 1e-7


def load_cloud(csv_path: str) -> dict:
    """读 0–45° 扇区极坐标网格 CSV，返回 (nr,nt) 的 R_mm / TH_deg / B_T。"""
    d = pg.read_gap(csv_path)
    if len(d) != NR * NT:
        raise ValueError("点数不符: %d != %d" % (len(d), NR * NT))
    r = np.hypot(d[:, 0], d[:, 1]) * 1000.0
    th = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    b = d[:, 3]
    # 原点 181 个重复点取均值，避免 contourf 奇异
    b0 = float(np.mean(b[:NT]))
    r_grid = np.linspace(0.0, R_MAX_MM, NR)
    th_grid = np.linspace(0.0, 45.0, NT)
    b_grid = np.empty((NR, NT), dtype=float)
    b_grid[0, :] = b0
    b_grid[1:, :] = b[NT:].reshape(NR - 1, NT)
    return dict(r=r_grid, th=th_grid, b=b_grid, r_raw=r, th_raw=th, b_raw=b,
                origin_mean_T=b0,
                r_monotone=bool(np.all(np.diff(r_grid) > 0)),
                th_monotone=bool(np.all(np.diff(th_grid) > 0)))


def tile_full_circle(grid: dict) -> dict:
    """0–45° 扇区按 8 极对称延拓为 360°（每极扇区 B 相同，符号由 B 模值恒正）。"""
    # 45° 扇区含 [0,45] 两端，延拓时去掉每段末端重复列，8 段共 8*(NT-1)+1 = 1441 角点
    th = np.linspace(0.0, 360.0, POLES * (NT - 1) + 1)
    b = np.tile(grid["b"][:, :-1], (1, POLES))
    b = np.concatenate([b, grid["b"][:, -1:]], axis=1)
    r = grid["r"]
    TH, R = np.meshgrid(np.radians(th), r)
    return dict(x=R * np.cos(TH), y=R * np.sin(TH), b=b,
                th=th, r=r, n_theta=len(th), n_radial=len(r))


def force_wave_spectrum(bx_csv: str, by_csv: str, r_gap_mm: float = 46.3025) -> dict:
    """由 0–45° 整极距真实 Bx/By 场导出 Br(θ)，Tile 8 极算 p_r=Br²/(2μ0) 空间阶次谱。

    用整极距真机场而非半极距对称延拓，避免 Br 峰偏离 0° 时产生 m=4 伪阶次。
    仍为单时刻 t=0.02s 单片 s1，**无频率维度**。
    """
    gx = load_cloud(bx_csv)
    gy = load_cloud(by_csv)
    r = gx["r"]
    th = np.radians(gx["th"])

    def interp_at_r(grid_b: np.ndarray) -> np.ndarray:
        j = int(np.searchsorted(r, r_gap_mm) - 1)
        j = max(0, min(j, len(r) - 2))
        w = (r_gap_mm - r[j]) / (r[j + 1] - r[j])
        return (1.0 - w) * grid_b[j, :] + w * grid_b[j + 1, :]

    bx = interp_at_r(gx["b"])
    by = interp_at_r(gy["b"])
    br_sector = bx * np.cos(th) + by * np.sin(th)
    # 0–45° 整极距 × 8 极 = 360° 机械圆周（去每段末端重复）
    br = np.tile(br_sector[:-1], POLES)
    pr = br ** 2 / (2.0 * MU0)
    n = len(pr)
    # 整极距 × 8 极 = 严格 45° 周期信号，1440 点含 8 个完整周期：
    # 用矩形窗（精确 DFT bin），避免 Hanning 主瓣把 DC 泄漏到 m=1、m=8 泄漏到 m=7/9。
    spec = np.abs(np.fft.rfft(pr)) * 2.0 / n
    spec[0] = float(np.mean(pr))
    orders = {str(int(hi)): round(float(spec[hi]), 2)
              for hi in range(0, min(25, len(spec)))}
    dc = float(np.mean(pr))
    top = sorted([(int(hi), float(spec[hi])) for hi in range(1, min(25, len(spec)))],
                 key=lambda kv: -kv[1])[:5]
    return dict(orders_Pa=orders, dc_mean_Pa=round(dc, 2),
                top_orders=[[m, round(v, 2)] for m, v in top],
                pr_max_Pa=round(float(np.max(pr)), 2),
                Br_max_T=round(float(np.max(np.abs(br))), 9),
                r_interp_mm=r_gap_mm, n_points_full_circle=n,
                source="0–45° 整极距真机 Bx/By 场导出（单片 s1，非半极距对称延拓）",
                note="单时刻 t=0.02s 单片 s1 的 Br²/(2μ0) 空间阶次谱（机械阶次 m）。"
                     "仅有空间维度，无力波频率维度；B8/G6 频率维度与模态仍需多时刻场 FEA + 结构模态 FEA。")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="e34_t096a083c7_skew075_s1")
    ap.add_argument("--csv", default="D:/ANSYS_Run/cloud_mag_b_e34_s1.csv")
    ap.add_argument("--bx", default="D:/ANSYS_Run/cloud_bx_e34_s1.csv")
    ap.add_argument("--by", default="D:/ANSYS_Run/cloud_by_e34_s1.csv")
    ap.add_argument("--date", default="2026-12-23")
    args = ap.parse_args(argv)

    grid = load_cloud(args.csv)
    full = tile_full_circle(grid)
    fw = force_wave_spectrum(args.bx, args.by)
    outdir = os.path.join(FIG_DIR, args.date)
    os.makedirs(outdir, exist_ok=True)

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    # ── 图 1：Mag_B 完整圆周云图 ────────────────────────────────
    fig, ax = plt.subplots(figsize=(8.8, 7.6))
    levels = np.linspace(0.0, 1.30, 27)
    cf = ax.contourf(full["x"], full["y"], full["b"], levels=levels,
                     cmap="turbo", extend="max")
    for rr, ls, col in ((45.825, "-", "#ffffff"), (46.5, "-", "#ffffff"),
                        (75.0, "--", "#222222")):
        th = np.linspace(0, 2 * np.pi, 721)
        ax.plot(rr * np.cos(th), rr * np.sin(th), ls=ls, lw=0.8,
                color=col, alpha=0.75)
    ax.set_aspect("equal")
    ax.set_xlim(-78, 78)
    ax.set_ylim(-78, 78)
    ax.set_xlabel("X [mm]")
    ax.set_ylabel("Y [mm]")
    ax.set_title("Mag_B 场云图 — E34 中间片 s1，t=0.02 s（8 极对称延拓，%d 点导出）"
                 % (NR * NT), fontsize=11)
    cb = fig.colorbar(cf, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("Mag_B [T]")
    p1 = os.path.join(outdir, "feas_mag_b_cloud_" + args.tag + ".png")
    fig.savefig(p1, dpi=180)
    plt.close(fig)

    # ── 图 2：径向力波空间阶次谱（去掉静态均值 m=0，只画交变力波） ──
    fig, ax = plt.subplots(figsize=(10.5, 4.6))
    ks = sorted(int(k) for k in fw["orders_Pa"] if int(k) > 0)
    vals = [fw["orders_Pa"][str(k)] for k in ks]
    bars = ax.bar(ks, vals, color="#2563eb", alpha=0.85)
    for m in (8, 16, 24):
        if m in ks:
            bars[ks.index(m)].set_color("#dc2626")
    ax.set_xticks([k for k in ks if k % 4 == 0])
    ax.set_xlabel("机械空间阶次 m（整极距 0–45° 真机 Bx/By 导出）")
    ax.set_ylabel("径向力密度幅值 [Pa]")
    ax.set_title("单时刻径向力波空间阶次谱 p_r=Br²/(2μ0)（已去静态均值 %.0f Pa）"
                 " — 仅空间维度，无频率维度（B8/G6 未解封）" % fw["dc_mean_Pa"])
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(["m=8,16,24（2p 倍次）", "其他阶次"], fontsize=9)
    p2 = os.path.join(outdir, "feas_force_wave_spectrum_" + args.tag + ".png")
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)

    ev = dict(
        tag=args.tag, source_csv=args.csv, bx_csv=args.bx, by_csv=args.by,
        t_s=0.02, slice="s1 (middle slice, single slice, no skew average)",
        n_export_points=NR * NT, n_radial=NR, n_theta_sector=NT,
        r_range_mm=[0.0, R_MAX_MM], theta_sector_deg=[0.0, 45.0],
        r_monotone=grid["r_monotone"], th_monotone=grid["th_monotone"],
        origin_mean_T=round(grid["origin_mean_T"], 9),
        Mag_B_max_T=round(float(np.max(grid["b_raw"])), 9),
        gap_band_max_T=round(float(np.max(
            grid["b_raw"][(grid["r_raw"] > 46.2) & (grid["r_raw"] < 46.4)])), 9),
        force_wave=fw,
        png_cloud=p1.replace("\\", "/"), png_spectrum=p2.replace("\\", "/"),
        note="可行性验证：FieldsReporter.ExportToFile 在已求解工程上 4.7s 导出 21901 点"
             "单时刻 Mag_B 场，按 8 极对称延拓渲染云图；力波谱只有空间阶次、无频率维度。"
             "不改判据、不改 B8/G6 状态、不生成新仿真值、零新 AEDT 求解。",
    )
    jp = os.path.join(RESULTS, "ipm8p48s", "feas_field_cloud_" + args.tag + ".json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=2)

    print("云图: %s" % p1)
    print("力波谱: %s" % p2)
    print("证据: %s" % jp)
    print("Mag_B_max=%.6f T / gap_band=%.6f T / p_r_max=%.2f Pa / top=%s"
          % (ev["Mag_B_max_T"], ev["gap_band_max_T"], fw["pr_max_Pa"], fw["top_orders"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
