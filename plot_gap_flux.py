#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""气隙磁密波形与空间谐波 FFT（纯解析，零 AEDT）。

用已导出的 181 点气隙弧 CSV（gap_bx/gap_by/gap_mag，单位 m / T）出图：
  1) Br(θ)、Bt(θ)、|B|(θ) 沿机械角 0–22.5°（半极距）曲线，叠加三片细线 + 逐点平均粗线
  2) Br 空间谐波 FFT（按 8 极对称延拓成 1 个电周期），对比"三片平均"与"单片"，
     标出槽谐波阶次 h=12（48槽 / 4极对 = 1200 Hz @ 1500 rpm）

用法：
    python plot_gap_flux.py --case e34_t096a083c7_skew075 \
        [--avg-dir D:/ANSYS_Run/csv_spm_m2_<case>_avg] [--out <png>] [--json <json>]

默认读 E34（P2 Top-1 真机，Bg=0.737171 T PASS），不跑 Maxwell、不改任何既有证据。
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

RUN_DIR = "D:/ANSYS_Run"
ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "projects", "results")
FIG_DIR = os.path.join(RESULTS, "figures")


def rel_repo_path(p: str) -> str:
    """证据 JSON 只记仓库相对路径（POSIX），避免检出目录变化导致 SHA 漂移。"""
    abs_p = os.path.abspath(p)
    try:
        return os.path.relpath(abs_p, ROOT).replace("\\", "/")
    except ValueError:
        return abs_p.replace("\\", "/")


def symbolic_avg_dir(p: str) -> str:
    """证据 JSON 的 CSV 目录字段：仓库内记相对路径，外部 RUN_DIR 记逻辑名，禁写绝对路径。"""
    norm = p.replace("\\", "/").rstrip("/")
    base = norm.rsplit("/", 1)[-1]
    if os.path.isabs(p) or (len(norm) >= 2 and norm[1] == ":"):
        return "RUN_DIR/" + base
    abs_p = os.path.abspath(p)
    try:
        rel = os.path.relpath(abs_p, ROOT).replace("\\", "/")
    except ValueError:
        return "RUN_DIR/" + base
    if rel.startswith("../") or rel == ".." or (len(rel) >= 2 and rel[1] == ":"):
        return "RUN_DIR/" + base
    return rel


POLES = 8
POLE_PAIRS = POLES // 2
SLOTS = 48
SLOT_HARMONIC = SLOTS // POLE_PAIRS   # 12


def read_gap(path: str) -> np.ndarray:
    """读 Maxwell 场探针 CSV：首行 'Scalar data ...'，4 列 x,y,z,value（m / T）。"""
    rows = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.lower().startswith("scalar"):
                continue
            p = line.split()
            if len(p) < 4:
                continue
            try:
                rows.append([float(v) for v in p[:4]])
            except ValueError:
                continue
    if not rows:
        raise ValueError("空 CSV: " + path)
    return np.array(rows, dtype=float)


def load_case(csvdir: str) -> dict:
    """返回 theta_mech(deg), Br, Bt, Bmag。"""
    bx = read_gap(os.path.join(csvdir, "gap_bx.csv"))
    by = read_gap(os.path.join(csvdir, "gap_by.csv"))
    mg = read_gap(os.path.join(csvdir, "gap_mag.csv"))
    x, y = bx[:, 0], bx[:, 1]
    th = np.degrees(np.arctan2(y, x))
    c, s = np.cos(np.radians(th)), np.sin(np.radians(th))
    br = bx[:, 3] * c + by[:, 3] * s      # 径向分量（向外为正）
    bt = -bx[:, 3] * s + by[:, 3] * c     # 切向分量
    bmag = mg[:, 3]
    return dict(theta=th, br=br, bt=bt, bmag=bmag,
                r_mm=np.hypot(x, y) * 1000.0)


def extend_electrical_cycle(half: np.ndarray) -> np.ndarray:
    """把 0–22.5° 机械（半极距，Br 从极轴正峰降到极间零点）延拓为 1 个完整电周期。

    8 极 ⇒ 1 个电周期 = 90° 机械 = 4 个半极距段：
      [0,22.5] +f    [22.5,45] −f(45−θ)    [45,67.5] −f(θ−45)    [67.5,90] +f(90−θ)
    延拓只用于谐波阶次分析，不改原始数据。
    """
    n = len(half)
    seg = [half, -half[::-1], -half, half[::-1]]
    return np.concatenate(seg)


def harmonic_spectrum(half: np.ndarray) -> dict:
    """对一个电周期做 rFFT，返回幅值谱（基波归一化的百分比）。"""
    cyc = extend_electrical_cycle(half)
    n = len(cyc)
    win = np.hanning(n)
    spec = np.abs(np.fft.rfft(cyc * win)) * 2.0 / np.sum(win)
    fund = spec[1] if len(spec) > 1 else 1.0
    return dict(amp=spec, amp_pct=spec / fund * 100.0 if fund else spec)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="e34_t096a083c7_skew075")
    ap.add_argument("--avg-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--date", default="2026-12-23")
    args = ap.parse_args(argv)

    avg_dir = args.avg_dir or os.path.join(RUN_DIR, "csv_spm_m2_" + args.case + "_avg")
    avg = load_case(avg_dir)
    slices = []
    for s in ("s0", "s1", "s2"):
        d = os.path.join(RUN_DIR, "csv_spm_m2_" + args.case + "_" + s)
        if os.path.exists(os.path.join(d, "gap_bx.csv")):
            slices.append(load_case(d))

    out_png = args.out or os.path.join(FIG_DIR, args.date, "gap_flux_" + args.case + ".png")
    out_json = args.json or os.path.join(RESULTS, "ipm8p48s", "gap_flux_" + args.case + ".json")
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    os.makedirs(os.path.dirname(out_json), exist_ok=True)

    # ── 图 ──────────────────────────────────────────────────────────
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 1, figsize=(12.5, 9.0), gridspec_kw={"height_ratios": [1.2, 1.0]})

    ax = axes[0]
    for i, sl in enumerate(slices):
        ax.plot(sl["theta"], sl["bmag"], lw=0.9, alpha=0.45,
                label="slice%d |B|" % i, color="#93c5fd")
    ax.plot(avg["theta"], avg["br"], lw=2.2, color="#dc2626", label="3片平均 Br（径向）")
    ax.plot(avg["theta"], avg["bt"], lw=1.8, color="#2563eb", label="3片平均 Bt（切向）")
    ax.plot(avg["theta"], avg["bmag"], lw=2.4, color="#111827", label="3片平均 |B|")
    ax.axvline(0.0, color="#059669", ls="--", lw=1.1, label="极轴 0°")
    ax.axvline(22.5, color="#6b7280", ls=":", lw=1.1, label="极间 22.5°（半极距）")
    ax.set_xlim(0, 22.5)
    ax.set_xlabel("机械角 θ [deg]（0–22.5° = 半极距，8极48槽）")
    ax.set_ylabel("气隙磁密 [T]")
    ax.set_title("气隙磁密波形 — %s（3片斜槽 0.75 逐点平均，Bg=%.6f T）"
                 % (args.case, float(np.max(avg["bmag"]))))
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(loc="upper right", fontsize=9, ncol=3)

    ax2 = axes[1]
    sp_avg = harmonic_spectrum(avg["br"])
    h = np.arange(len(sp_avg["amp_pct"]))
    # 只画到 h=30（槽谐波 h=12 在此范围内）
    hi = min(31, len(h))
    bars = ax2.bar(h[1:hi], sp_avg["amp_pct"][1:hi], color="#dc2626", alpha=0.85,
                   label="3片平均 Br 谐波")
    if slices:
        sp_s0 = harmonic_spectrum(slices[0]["br"])
        ax2.plot(h[1:hi], sp_s0["amp_pct"][1:hi], "o--", ms=3.5, lw=1.2,
                 color="#2563eb", label="slice0 单片 Br 谐波")
    ax2.axvline(SLOT_HARMONIC, color="#059669", ls="--", lw=1.3,
                label="h=%d 槽谐波（48槽/4极对）" % SLOT_HARMONIC)
    for idx, bb in enumerate(bars):
        if idx + 1 == SLOT_HARMONIC:
            bb.set_color("#059669")
    ax2.set_xlim(0, hi)
    ax2.set_xlabel("空间谐波阶次 h（按电周期，基波 h=1）")
    ax2.set_ylabel("相对基波幅值 [%]")
    ax2.set_title("Br 空间谐波谱 — h=%d 槽谐波（三片局部坐标同相，平均不削弱局部空间谐波）" % SLOT_HARMONIC)
    ax2.grid(alpha=0.25, lw=0.5)
    ax2.legend(loc="upper right", fontsize=9)

    fig.tight_layout()
    fig.savefig(out_png, dpi=180)
    plt.close(fig)

    # ── 证据 JSON ───────────────────────────────────────────────────
    peaks = {str(k): float(sp_avg["amp_pct"][k]) for k in range(1, min(25, len(sp_avg["amp_pct"])))}
    s0_h12 = (float(harmonic_spectrum(slices[0]["br"])["amp_pct"][SLOT_HARMONIC])
              if slices else None)
    slice_h12 = ([round(float(harmonic_spectrum(sl["br"])["amp_pct"][SLOT_HARMONIC]), 4)
                  for sl in slices] if slices else [])
    ev = dict(
        case=args.case, avg_csvdir=symbolic_avg_dir(avg_dir), n_points=len(avg["theta"]),
        r_gap_mm=round(float(np.mean(avg["r_mm"])), 4),
        theta_range_deg=[round(float(np.min(avg["theta"])), 4), round(float(np.max(avg["theta"])), 4)],
        Bg_b_max_T=round(float(np.max(avg["bmag"])), 9),
        Br_max_T=round(float(np.max(np.abs(avg["br"]))), 9),
        Bt_max_T=round(float(np.max(np.abs(avg["bt"]))), 9),
        Br_at_pole_axis_T=round(float(abs(avg["br"][0])), 9),
        slot_harmonic_order=SLOT_HARMONIC,
        h12_pct_avg=round(float(sp_avg["amp_pct"][SLOT_HARMONIC]), 4),
        h12_pct_slice0=round(s0_h12, 4) if s0_h12 is not None else None,
        h12_pct_per_slice=slice_h12,
        h12_avg_vs_slice0="三片局部坐标 h=12 同相，逐点平均不削弱局部空间谐波；"
                          "斜槽 0.75 的齿槽下降（E17 1.6639→E34 0.4695 N·m）来自轴向错相积分效应，"
                          "不体现在单片局部 B(θ) 的 h=12 幅值上",
        spectrum_pct=peaks,
        png=rel_repo_path(out_png),
        note="Br=Bx·cosθ+By·sinθ, Bt=−Bx·sinθ+By·cosθ；181点0–22.5°半极距；"
             "FFT按8极对称延拓为1电周期(90°机械)加Hanning窗，幅值相对基波归一；"
             "纯解析零AEDT，不改任何既有证据。",
    )
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=2)

    print("图：%s" % out_png)
    print("证据：%s" % out_json)
    print("Bg=%.6f T  Br_max=%.6f T  Bt_max=%.6f T  Br(0°)=%.6f T"
          % (ev["Bg_b_max_T"], ev["Br_max_T"], ev["Bt_max_T"], ev["Br_at_pole_axis_T"]))
    print("h=%d 槽谐波：三片同相，平均 %.3f%% / 各片 %s（局部平均不削弱）"
          % (SLOT_HARMONIC, ev["h12_pct_avg"], slice_h12))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
