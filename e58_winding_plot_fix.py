#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E58 Winding Plot 三轴对称修复 + 磁链平顶物理解释（零重解，纯后处理）。

背景（用户 12-24 截图指定「明天记得改」）：
  Maxwell 报表 Winding Plot 1 的 Y2 轴（InducedVoltage [V]）被设成全负
  −200 ~ −100 V，感应电压真值 −dλ/dt 为 ±174 V 零均值交流，正半周与
  −100 V 以上全部越界被裁平；Y1 磁链平顶（|λ|max=0.318811 Wb，
  |λ|>0.295 Wb 占 22.94%）是 8p48s 集中绕组真实物理波形，非求解出错。

本脚本只读既有三片 401 点逐点平均 flux_{a,b,c}.csv（平衡点 A，E57），
不启动 AEDT、不改判据/匝数/极弧，输出：
  1) dpi180 三轴对称 Winding Plot + 旧 Y2 轴裁剪对照面板
  2) 证据 JSON（只记仓库相对路径，禁写 D:/桌面/... 或 D:/ANSYS_Run/...）

用法：
    python e58_winding_plot_fix.py [--date 2026-12-25]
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

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "projects", "results")
FIG_DIR = os.path.join(RESULTS, "figures")
JSON_DIR = os.path.join(RESULTS, "ipm8p48s")

CASE = "capsule_a_t096a083c7_skew075"
RUN_DIR_REL = "RUN_DIR/csv_spm_m2_%s_avg" % CASE
Y1_LIM = (-0.35, 0.35)   # FluxLinkage [Wb]
Y2_LIM = (-200.0, 200.0) # InducedVoltage [V]
Y3_LIM = (-1.00, 1.00)   # Normalized flux [p.u.] (空载 InputCurrent = 0 A)
OLD_Y2_LIM = (-200.0, -100.0)
FLAT_TOP_THRESHOLD_WB = 0.295


def rel_repo_path(p: str) -> str:
    """证据 JSON 只记仓库相对 POSIX 路径；仓库外绝对路径一律拒绝。"""
    abs_p = os.path.abspath(p)
    try:
        rel = os.path.relpath(abs_p, ROOT).replace("\\", "/")
    except ValueError:
        raise ValueError("证据 JSON 禁止写入绝对路径: %s" % p)
    if os.path.isabs(rel) or rel.startswith("../") or rel == ".." or (len(rel) >= 2 and rel[1] == ":"):
        raise ValueError("证据 JSON 禁止写入绝对路径: %s" % p)
    return rel


def read_flux_csv(path: str) -> tuple[np.ndarray, np.ndarray]:
    """读 Maxwell 导出的 flux CSV（两列：Time [ms], FluxLinkage [Wb]）。"""
    t_ms, flux = [], []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 2:
                continue
            try:
                t_ms.append(float(parts[0]))
                flux.append(float(parts[1]))
            except ValueError:
                continue  # 表头
    if len(t_ms) < 3:
        raise ValueError("CSV 有效数据点不足: %s" % path)
    return np.asarray(t_ms, dtype=float) / 1000.0, np.asarray(flux, dtype=float)


def induced_voltage(t_s: np.ndarray, flux: np.ndarray) -> np.ndarray:
    """e = -dλ/dt，中心差分（内部点），端点一阶差分。"""
    dt = np.diff(t_s)
    if np.any(dt <= 0):
        raise ValueError("时间轴非严格递增")
    e = np.empty_like(flux, dtype=float)
    e[1:-1] = -(flux[2:] - flux[:-2]) / (t_s[2:] - t_s[:-2])
    e[0] = 2.0 * e[1] - e[2]
    e[-1] = 2.0 * e[-2] - e[-3]
    return e


def clipped_fraction(values: np.ndarray, lo: float, hi: float) -> float:
    """落在 [lo, hi] 之外的样本占比。"""
    return float(np.mean((values < lo) | (values > hi)))


def symmetric_axes() -> dict:
    return {
        "Y1_FluxLinkage_Wb": {"limits": list(Y1_LIM), "label": "FluxLinkage [Wb]"},
        "Y2_InducedVoltage_V": {"limits": list(Y2_LIM), "label": "InducedVoltage [V]"},
        "Y3_NormalizedFlux_pu": {"limits": list(Y3_LIM), "label": "FluxLinkage [p.u.]"},
    }


def analyze_winding(phases: dict[str, tuple[np.ndarray, np.ndarray]]) -> dict:
    """从三相 (t_s, λ) 独立重算平顶占比对称性与电压指标。"""
    out: dict = {"phase_count": len(phases), "phases": {}}
    for name in ("A", "B", "C"):
        t_s, lam = phases[name]
        e = induced_voltage(t_s, lam)
        out["phases"][name] = {
            "n_points": int(len(lam)),
            "flux_mean_Wb": float(np.mean(lam)),
            "flux_abs_max_Wb": float(np.max(np.abs(lam))),
            "flat_top_fraction_gt_0p295_Wb": float(np.mean(np.abs(lam) > FLAT_TOP_THRESHOLD_WB)),
            "e_peak_V": float(np.max(np.abs(e))),
            "e_rms_V": float(np.sqrt(np.mean(e ** 2))),
            "old_Y2_clipped_fraction": clipped_fraction(e, *OLD_Y2_LIM),
            "new_Y2_clipped_fraction": clipped_fraction(e, *Y2_LIM),
        }
    means = [out["phases"][p]["flux_mean_Wb"] for p in ("A", "B", "C")]
    peaks = [out["phases"][p]["flux_abs_max_Wb"] for p in ("A", "B", "C")]
    out["three_phase_mean_abs_max_Wb"] = float(max(abs(m) for m in means))
    out["three_phase_peak_spread_pct"] = float((max(peaks) - min(peaks)) / max(peaks) * 100.0)
    # 120° 对称性：零延时下三相相关接近 -0.5（单峰平顶波形仍保持三相对称）
    a = phases["A"][1]
    b = phases["B"][1]
    c = phases["C"][1]
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    out["ab_correlation_symmetry"] = float(np.dot(a, b) / denom) if denom else None
    out["physics_note"] = (
        "磁链平顶为 8p48s 集中绕组 + 极弧 0.83 + 5/6 短距的真实物理波形，非求解削波；"
        "三相 120° 对称、均值≈0；平顶小凹陷来自 48 槽齿槽调制（h=12 约 2.216%）。"
        "旧 Y2 轴 [-200,-100] V 全负且倒置，正半周全部越界被裁平；修正为 ±200 V 对称轴。"
    )
    out["verdict"] = "PASS" if (
        out["three_phase_mean_abs_max_Wb"] < 0.01
        and all(out["phases"][p]["new_Y2_clipped_fraction"] == 0.0 for p in ("A", "B", "C"))
        and all(out["phases"][p]["old_Y2_clipped_fraction"] > 0.5 for p in ("A", "B", "C"))
    ) else "FAIL"
    return out


def draw(phases: dict[str, tuple[np.ndarray, np.ndarray]], metrics: dict,
         png_path: str, date: str) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig = plt.figure(figsize=(13.5, 9.0), dpi=180)
    gs = fig.add_gridspec(2, 1, height_ratios=[2.2, 1.0], hspace=0.42)

    # ── 上：修正后三轴对称 Winding Plot ──
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = ax1.twinx()
    ax3 = ax1.twinx()
    ax3.spines["right"].set_position(("axes", 1.13))
    t_s = phases["A"][0]
    t_ms = t_s * 1000.0
    for name, color, ls in (("A", "#d62728", "-"), ("B", "#1f77b4", "-"), ("C", "#2ca02c", "-")):
        ax1.plot(t_ms, phases[name][1], color=color, lw=1.8, ls=ls, label="λ_%s [Wb]" % name)
    ea = induced_voltage(t_s, phases["A"][1])
    ax2.plot(t_ms, ea, color="#ff7f0e", lw=1.2, ls="--", label="e_A = −dλ_A/dt [V]")
    ax3.plot(t_ms, phases["A"][1] / max(abs(phases["A"][1])),
             color="#9467bd", lw=0.9, ls=":", label="λ_A / |λ|max [p.u.]")
    ax1.set_xlim(t_ms[0], t_ms[-1])
    ax1.set_ylim(*Y1_LIM)
    ax2.set_ylim(*Y2_LIM)
    ax3.set_ylim(*Y3_LIM)
    ax1.set_xlabel("Time [ms]", fontsize=10)
    ax1.set_ylabel("Y1 FluxLinkage [Wb]  (±0.35)", fontsize=10, color="#111111")
    ax2.set_ylabel("Y2 InducedVoltage [V]  (±200)", fontsize=10, color="#ff7f0e")
    ax3.set_ylabel("Y3 NormalizedFlux [p.u.]  (±1.00)", fontsize=10, color="#9467bd")
    ax1.axhline(0, color="#888888", lw=0.6, ls=":")
    ax1.set_title(
        "E58 Winding Plot 三轴对称修复（%s，%s，三片 401 点逐点平均，零重解）\n"
        "判据说明：磁链平顶为真实物理波形，非削波；空载 CURRENTS = 0 A" % (CASE, date),
        fontsize=11, pad=10)
    ax1.grid(alpha=0.25)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    h3, l3 = ax3.get_legend_handles_labels()
    ax1.legend(h1 + h2 + h3, l1 + l2 + l3, loc="lower left", fontsize=8, ncol=2)
    fig.subplots_adjust(right=0.85)

    # ── 下：旧 Y2 轴裁剪对照 ──
    ax4 = fig.add_subplot(gs[1, 0])
    ax4.plot(t_ms, ea, color="#ff7f0e", lw=1.3, label="e_A = −dλ_A/dt [V]（真值）")
    ax4.axhspan(OLD_Y2_LIM[0], OLD_Y2_LIM[1], color="#ffcccc", alpha=0.55,
                label="旧 Y2 轴可见带 [−200, −100] V")
    ax4.axhspan(OLD_Y2_LIM[1], Y2_LIM[1], color="#ffe8cc", alpha=0.45,
                label="旧轴越界被裁平区（正半周 + −100~0 V）")
    ax4.set_ylim(*Y2_LIM)
    ax4.set_xlim(t_ms[0], t_ms[-1])
    ax4.set_xlabel("Time [ms]", fontsize=10)
    ax4.set_ylabel("InducedVoltage [V]", fontsize=10)
    ax4.set_title(
        "旧轴裁剪量化：e_A 越界占比 %.2f%% → 修正后 %.2f%%；"
        "|λ_A|max=%.6f Wb，|λ|>0.295 Wb 占 %.2f%%"
        % (100.0 * metrics["phases"]["A"]["old_Y2_clipped_fraction"],
           100.0 * metrics["phases"]["A"]["new_Y2_clipped_fraction"],
           metrics["phases"]["A"]["flux_abs_max_Wb"],
           100.0 * metrics["phases"]["A"]["flat_top_fraction_gt_0p295_Wb"]),
        fontsize=9.5)
    ax4.grid(alpha=0.25)
    ax4.legend(loc="upper right", fontsize=8)
    fig.savefig(png_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-25")
    ap.add_argument("--avg-dir", default=None,
                    help="三片平均 CSV 目录；默认由 spm_build.RUN_DIR 推导（不写死绝对路径）")
    args = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "projects", "IPM_8p48s"))
    import spm_build
    avg_dir = args.avg_dir or os.path.join(spm_build.RUN_DIR, "csv_spm_m2_%s_avg" % CASE)
    phases = {}
    for name in ("A", "B", "C"):
        p = os.path.join(avg_dir, "flux_%s.csv" % name.lower())
        phases[name] = read_flux_csv(p)
    metrics = analyze_winding(phases)
    os.makedirs(FIG_DIR, exist_ok=True)
    os.makedirs(JSON_DIR, exist_ok=True)
    png = os.path.join(FIG_DIR, args.date, "e58_winding_plot_symmetric.png")
    os.makedirs(os.path.dirname(png), exist_ok=True)
    draw(phases, metrics, png, args.date)

    with open(os.path.join(JSON_DIR, "capsule_a_noload_check.json"), encoding="utf-8") as fh:
        base = json.load(fh)
    evidence = {
        "task": "E58",
        "case": CASE,
        "date": args.date,
        "stage": "Winding Plot 三轴对称修复 + 磁链平顶物理解释（零重解）",
        "csv_source": "%s/flux_{a,b,c}.csv" % RUN_DIR_REL,
        "csv_source_note": "三片 401 点逐点平均 CSV，位于外部运行目录 RUN_DIR，不入库；"
                            "证据 JSON 仅记仓库相对路径",
        "baseline_evidence": rel_repo_path(os.path.join(JSON_DIR, "capsule_a_noload_check.json")),
        "baseline_bemf_rms_V": base["checks"][1]["value"],
        "baseline_bemf_verdict": base["checks"][1]["status"],
        "axes": symmetric_axes(),
        "old_Y2_axis": {"limits": list(OLD_Y2_LIM), "defect": "全负且倒置，正半周与 −100 V 以上越界裁平"},
        "metrics": metrics,
        "input_current_check": {
            "CURRENTS": '{"A": "0A", "B": "0A", "C": "0A"}',
            "source": "projects/IPM_8p48s/spm_build.py:465",
            "note": "空载工程激励为 0 A；若 Maxwell 报表出现非零正弦 InputCurrent，"
                    "属负载工程或激励表达式未改，非本诊断范围",
        },
        "forbidden_actions": [
            "不改判据（ipm_m2_check.py 未改）",
            "不为使波形看起来像正弦去改绕组匝数 cps=7 或极弧 0.83",
            "零重解，未启动 AEDT",
        ],
        "figure": rel_repo_path(png),
        "verdict": metrics["verdict"],
    }
    out_json = os.path.join(JSON_DIR, "e58_winding_plot_fix_%s.json" % args.date)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(evidence, fh, ensure_ascii=False, indent=2)
    print("E58 verdict=%s png=%s json=%s" % (metrics["verdict"], rel_repo_path(png), rel_repo_path(out_json)))
    print("  |lambda_A|max=%.6f Wb flat=%.2f%% e_peak=%.2f V e_rms=%.2f V "
          "old_clip=%.2f%% new_clip=%.2f%%" % (
              metrics["phases"]["A"]["flux_abs_max_Wb"],
              100.0 * metrics["phases"]["A"]["flat_top_fraction_gt_0p295_Wb"],
              metrics["phases"]["A"]["e_peak_V"],
              metrics["phases"]["A"]["e_rms_V"],
              100.0 * metrics["phases"]["A"]["old_Y2_clipped_fraction"],
              100.0 * metrics["phases"]["A"]["new_Y2_clipped_fraction"]))
    return 0 if metrics["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
