#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型 Hs1/Hs2 基准±5% 参数扫描（KEEP，2026-12-01）

基准 Hs1=1.0 mm / Hs2=21.5 mm（用户 12-01 给定），各取 ±5% 50 点，
2500 组合全解析评估。判据来自 docs/ENGINEERING_ACCEPTANCE.md §2 与
ipm_geom.derive_slot 的 checks（未改判据）。

解析只作筛选，不填 FEA 结论（反自演硬规则）：
  * B_tooth/B_yoke 解析按 derive_slot 口径（Bg_assumed=0.85, K_FE=0.95）；
  * 同时给实测校准比（P0 实测 1.1572 / 解析 1.3615 = 0.8501）作参考列，
    但不拿校准值当 FEA 实测；
  * 选出候选后必须真机 FEA 复核才算结论。

用法
----
    python slot_hs_sweep.py            # 扫描 + 写 JSON/PNG
"""
from __future__ import annotations

import json
import math
import os
import sys


def _json_default(o):
    """numpy 标量（int64/float64）→ Python 原生，供 json.dump 序列化。"""
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(repr(o) + " is not JSON serializable")

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
for _p in (_HERE, os.path.join(_ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import slot_profile  # noqa: E402

N = 50
HS1_BASE, HS2_BASE = 1.0, 21.5
SPREAD = 0.05
RESULTS = os.path.join(_ROOT, "projects", "results", "ipm8p48s")
CALIB = 1.1572 / 1.3615          # P0 实测/解析 B_yoke 比，仅参考


def evaluate(hs1: float, hs2: float) -> dict:
    """解析评估单组 (Hs1, Hs2)，其余几何取 IPMConfig 定源值。"""
    cfg = ipm_geom.IPMConfig()
    r_bore = cfg.stator_id / 2.0            # 46.5
    r_out = cfg.stator_od / 2.0             # 75.0
    tau_bore = math.pi * cfg.stator_id / cfg.slots
    b_tooth_min = cfg.Bg_assumed * tau_bore / (cfg.B_tooth_limit * ipm_geom.K_FE)
    bs0, hs0, bs1 = cfg.slot_Bs0, cfg.slot_Hs0, cfg.slot_Bs1
    bs2, rs = cfg.slot_Bs2, cfg.slot_Rs

    # 关键点径向（与 slot_profile.pear_radii 同源，Hs1/Hs2 换成扫描值）
    x1 = r_bore + hs0
    x2 = x1 + hs1                            # 斜肩末 / 直身起点
    x3 = r_bore + hs2 - rs                   # 槽底圆心
    x4 = r_bore + hs2                        # 槽底最底端
    h_yoke = r_out - x4

    # 齿宽：沿斜肩 x1→x2 线性 Bs1→Bs2；直身段齿宽恒定(最窄通常在 x2)
    def tooth_width(x, bw):
        return 2.0 * math.pi * x / cfg.slots - bw

    t_x2 = tooth_width(x2, bs2)
    t_slot = tooth_width(x1, bs0)
    t_min = min(t_x2, t_slot)
    b_tooth_x2 = cfg.Bg_assumed * tau_bore / (t_x2 * ipm_geom.K_FE) if t_x2 > 0 else float("inf")

    # 轭部磁密（derive_slot 口径）
    tau_pole = math.pi * cfg.stator_id / cfg.poles
    phi_pole = cfg.Bg_assumed * tau_pole * cfg.stack_length * 1e-6
    b_yoke = (phi_pole / (2.0 * h_yoke * 1e-3 * cfg.stack_length * 1e-3 * ipm_geom.K_FE)
              if h_yoke > 0 else float("inf"))

    # 槽面积：直接调 slot_profile 解析式（用扫描值构造 _SlotOnly）
    sc = ipm_geom._SlotOnly(cfg, bs0, hs0, bs1, hs1, bs2, rs, hs2)
    area = slot_profile.pear_area_analytic(sc)
    eff = slot_profile.slot_effective_area(sc, area)
    fill = (2 * cfg.conductors_per_slot * math.pi * (cfg.wind_wire_mm / 2.0) ** 2) / eff

    gap = 2.0 * math.pi * (r_bore + hs2 - rs) / cfg.slots - bs2   # 相邻槽底净距

    checks = {
        "t_slot_ge_min": t_slot >= b_tooth_min,
        "tx2_ge_min": t_x2 >= b_tooth_min,
        "B_tooth_le_165": b_tooth_x2 <= 1.65,
        "B_yoke_le_145": b_yoke <= 1.45,
        "h_yoke_ge_12": h_yoke >= cfg.yoke_min - 1e-9,
        "fill_le_078": fill <= 0.78,
        "gap_ge_1": gap >= 1.0,
        "Rs_eq_bs2_2": abs(rs - bs2 / 2.0) < 1e-9,
    }
    n_pass = sum(checks.values())
    hard = all([checks["t_slot_ge_min"], checks["tx2_ge_min"],
                checks["B_tooth_le_165"], checks["B_yoke_le_145"],
                checks["h_yoke_ge_12"], checks["fill_le_078"], checks["gap_ge_1"]])
    return dict(Hs1=round(hs1, 4), Hs2=round(hs2, 4),
                x2=round(x2, 4), x4=round(x4, 4), h_yoke=round(h_yoke, 4),
                t_x2=round(t_x2, 4), t_min=round(t_min, 4),
                b_tooth_min=round(b_tooth_min, 4), B_tooth=round(b_tooth_x2, 4),
                B_yoke=round(b_yoke, 4), B_yoke_calib=round(b_yoke * CALIB, 4),
                area=round(area, 3), eff=round(eff, 3), fill=round(fill, 4),
                gap=round(gap, 4), n_pass=n_pass, hard_ok=hard, checks=checks)


def main():
    hs1_grid = np.linspace(HS1_BASE * (1 - SPREAD), HS1_BASE * (1 + SPREAD), N)
    hs2_grid = np.linspace(HS2_BASE * (1 - SPREAD), HS2_BASE * (1 + SPREAD), N)
    rows = [evaluate(a, b) for a in hs1_grid for b in hs2_grid]

    hard_ok = [r for r in rows if r["hard_ok"]]
    best_pass = max(r["n_pass"] for r in rows)
    near = [r for r in rows if r["n_pass"] == best_pass]

    # 打分：硬判据优先，其次 maximize 槽面积、minimize B_yoke 越界、靠近基准
    def score(r):
        pen = 0.0
        pen += max(0.0, r["B_tooth"] - 1.65) * 100
        pen += max(0.0, r["B_yoke"] - 1.45) * 100
        pen += max(0.0, 12.0 - r["h_yoke"]) * 10
        pen += max(0.0, r["b_tooth_min"] - r["t_x2"]) * 20
        pen += max(0.0, r["fill"] - 0.78) * 10
        pen += max(0.0, 1.0 - r["gap"]) * 10
        pen += 0.01 * abs(r["Hs1"] - HS1_BASE) + 0.01 * abs(r["Hs2"] - HS2_BASE)
        return pen

    ranked = sorted(rows, key=score)
    top = ranked[:5]

    # 扩展扫描：判据不变，扩大范围找硬判据可行域，作为超出 ±5% 的对照建议
    h1_ext = np.linspace(1.0, 8.0, 141)
    h2_ext = np.linspace(10.0, 22.0, 241)
    feasible = []
    for a in h1_ext:
        for b in h2_ext:
            r = evaluate(a, b)
            if r["hard_ok"]:
                feasible.append(r)
    ext = dict(n_feasible=len(feasible), n_total=len(h1_ext) * len(h2_ext),
               hs1_range=[1.0, 8.0], hs2_range=[10.0, 22.0])
    if feasible:
        ext["min_B_yoke"] = min(feasible, key=lambda r: r["B_yoke"])
        ext["max_area"] = max(feasible, key=lambda r: r["area"])
        ext["nearest_baseline"] = min(
            feasible, key=lambda r: abs(r["Hs1"] - HS1_BASE) + abs(r["Hs2"] - HS2_BASE))
        ext["recommended"] = ext["nearest_baseline"]   # 最接近用户意图且全判据 PASS

    out = dict(basis=dict(Hs1=HS1_BASE, Hs2=HS2_BASE, spread_pct=SPREAD * 100,
                          n_per_axis=N, total=len(rows)),
               source="docs/ENGINEERING_ACCEPTANCE.md §2 + ipm_geom.derive_slot checks",
               calib_ratio=round(CALIB, 4),
               calib_note="P0 实测 B_yoke/解析=1.1572/1.3615，仅参考，不填 FEA",
               hard_ok_count=len(hard_ok),
               best_n_pass=best_pass, near_best_count=len(near),
               top5_by_score=top,
               extended_feasible=ext,
               best_by_score=ranked[0],
               caveat="解析筛选，最终须 401 点 FEA 真机复核；反自演：解析不填 FEA 结论")
    os.makedirs(RESULTS, exist_ok=True)
    jpath = os.path.join(RESULTS, "slot_hs_sweep.json")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False, default=_json_default)
        fh.write("\n")

    # 图表：4 面板
    H1, H2 = np.meshgrid(hs1_grid, hs2_grid, indexing="ij")
    Z = np.array([[r["n_pass"] for r in rows[i * N:(i + 1) * N]] for i in range(N)])
    HB = np.array([[1 if r["hard_ok"] else 0 for r in rows[i * N:(i + 1) * N]] for i in range(N)])

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.suptitle("Slot Hs1/Hs2 sweep (baseline 1.0 / 21.5, +/-5%, 50x50)",
                 fontsize=13, fontweight="bold")

    ax = axes[0, 0]
    c = ax.contourf(H1, H2, Z, levels=list(range(0, 9)), cmap="RdYlGn")
    ax.plot(HS1_BASE, HS2_BASE, "k*", ms=16, label="baseline")
    ax.set_xlabel("Hs1 (mm)"); ax.set_ylabel("Hs2 (mm)"); ax.set_title("n_pass / 8 (green=more)")
    fig.colorbar(c, ax=ax); ax.legend(loc="best")

    ax = axes[0, 1]
    c2 = ax.contourf(H1, H2, HB, levels=[-0.5, 0.5, 1.5], colors=["#d62728", "#2ca02c"])
    ax.plot(HS1_BASE, HS2_BASE, "k*", ms=16)
    ax.set_xlabel("Hs1 (mm)"); ax.set_ylabel("Hs2 (mm)"); ax.set_title("hard_ok region (green=feasible)")

    ax = axes[1, 0]
    ax.plot(hs1_grid, [evaluate(a, HS2_BASE)["B_tooth"] for a in hs1_grid],
            color="#1f77b4", label="B_tooth analytic")
    ax.axhline(1.65, color="#d62728", ls="--", label="limit 1.65 T")
    ax.set_xlabel("Hs1 (mm)"); ax.set_ylabel("B_tooth (T)")
    ax.set_title("B_tooth vs Hs1 @ Hs2=21.5"); ax.legend()

    ax = axes[1, 1]
    ax.plot(hs2_grid, [evaluate(HS1_BASE, b)["B_yoke"] for b in hs2_grid],
            color="#1f77b4", label="B_yoke analytic")
    ax.plot(hs2_grid, [evaluate(HS1_BASE, b)["B_yoke_calib"] for b in hs2_grid],
            color="#ff7f0e", ls=":", label="B_yoke P0-calibrated")
    ax.axhline(1.45, color="#d62728", ls="--", label="limit 1.45 T")
    ax.set_xlabel("Hs2 (mm)"); ax.set_ylabel("B_yoke (T)")
    ax.set_title("B_yoke vs Hs2 @ Hs1=1.0"); ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    ppath = os.path.join(RESULTS, "slot_hs_sweep.png")
    fig.savefig(ppath, dpi=130)
    plt.close(fig)

    print("baseline: Hs1=%.1f Hs2=%.1f  total=%d" % (HS1_BASE, HS2_BASE, len(rows)))
    print("hard_ok count=%d  best_n_pass=%d/8 near=%d" %
          (len(hard_ok), best_pass, len(near)))
    b = ranked[0]
    print("best_by_score: Hs1=%.4f Hs2=%.4f  h_yoke=%.4f B_tooth=%.4f B_yoke=%.4f "
          "t_x2=%.4f fill=%.4f n_pass=%d hard_ok=%s" %
          (b["Hs1"], b["Hs2"], b["h_yoke"], b["B_tooth"], b["B_yoke"],
           b["t_x2"], b["fill"], b["n_pass"], b["hard_ok"]))
    print("top5:")
    for r in top:
        print("  Hs1=%.4f Hs2=%.4f h_yoke=%.3f B_t=%.3f B_y=%.3f t_x2=%.3f fill=%.3f n_pass=%d hard=%s" %
              (r["Hs1"], r["Hs2"], r["h_yoke"], r["B_tooth"], r["B_yoke"],
               r["t_x2"], r["fill"], r["n_pass"], r["hard_ok"]))
    print("extended feasible: %d/%d" % (ext["n_feasible"], ext["n_total"]))
    if feasible:
        rec = ext["recommended"]
        print("recommended (all hard PASS, nearest baseline): "
              "Hs1=%.4f Hs2=%.4f h_yoke=%.4f B_tooth=%.4f B_yoke=%.4f "
              "t_x2=%.4f fill=%.4f area=%.3f" %
              (rec["Hs1"], rec["Hs2"], rec["h_yoke"], rec["B_tooth"],
               rec["B_yoke"], rec["t_x2"], rec["fill"], rec["area"]))
    print("JSON -> %s" % jpath)
    print("PNG  -> %s" % ppath)


if __name__ == "__main__":
    main()
