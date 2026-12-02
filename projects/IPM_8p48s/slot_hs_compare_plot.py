#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型联动扫描对比图（KEEP，2026-12-01）

左：v1 锁死 Bs2/OD/线径/cps → ±5% 全 FAIL
中：v2 放开联动 → Hs1=1.0 固定时的可行域（OD/Bs2 轴）
右：绕组增长（cps vs fill）与判据余量

只用 slot_hs_sweep_v2.json 的已算结果 + evaluate 现算少量点，不重跑 848 万组合。
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
sys.path.insert(0, _HERE)
import slot_hs_sweep_v2 as v2  # noqa: E402

RESULTS = os.path.join(_ROOT, "projects", "results", "ipm8p48s")
j = json.load(open(os.path.join(RESULTS, "slot_hs_sweep_v2.json"), encoding="utf-8"))

fig, axes = plt.subplots(1, 3, figsize=(17, 5.2))
fig.suptitle("Hs1=1.0 slot redesign: locked vs coupled parameters",
             fontsize=14, fontweight="bold")

# ---- Panel 1: v1 locked (all fail)
ax = axes[0]
h1 = np.linspace(0.95, 1.05, 50)
h2 = np.linspace(20.425, 22.575, 50)
Z = np.zeros((50, 50))
for i, a in enumerate(h1):
    for k, b in enumerate(h2):
        Z[i, k] = 1 if v2.evaluate(a, b, 150.0, 3.5, 1.35, 10)["hard_ok"] else 0
ax.contourf(h1, h2, Z, levels=[-0.5, 0.5, 1.5], colors=["#d62728", "#2ca02c"])
ax.plot(1.0, 21.5, "k*", ms=16)
ax.set_xlabel("Hs1 (mm)"); ax.set_ylabel("Hs2 (mm)")
ax.set_title("v1: OD=150, Bs2=3.5 locked\n0 feasible (all red)")
ax.text(0.5, 0.05, "baseline Hs1=1.0 / Hs2=21.5", transform=ax.transAxes,
        ha="center", fontsize=9)

# ---- Panel 2: v2 coupled feasible region at Hs1=1.0, Hs2=21.5
ax = axes[1]
ods = np.arange(150, 171, 1.0)
bs2s = np.round(np.arange(2.0, 3.51, 0.1), 3)
G = np.zeros((len(ods), len(bs2s)))
for i, od in enumerate(ods):
    for k, bs2 in enumerate(bs2s):
        r = v2.evaluate(1.0, 21.5, od, bs2, (bs2 - 0.5) / 2.0, 10)
        G[i, k] = 1 if r["hard_ok"] else 0
ax.contourf(ods, bs2s, G.T, levels=[-0.5, 0.5, 1.5], colors=["#d62728", "#2ca02c"])
rec = j.get("recommended", {})
if rec:
    ax.plot(rec["stator_od"], rec["bs2"], "k*", ms=18, label="recommended")
ax.set_xlabel("stator_od (mm)"); ax.set_ylabel("Bs2 (mm)")
ax.set_title("v2: Hs1=1.0, Hs2=21.5\nfeasible (green) after coupling")
ax.legend(loc="lower right")

# ---- Panel 3: winding growth vs fill
ax = axes[2]
rec_bs2 = rec.get("bs2", 2.9)
rec_wire = rec.get("wire", 1.2)
cps_list = list(range(8, 25))
fills = [v2.evaluate(1.0, 21.5, 160.0, rec_bs2, rec_wire, c)["fill"] for c in cps_list]
ax.plot(cps_list, fills, "o-", color="#1f77b4", label="fill vs cps")
ax.axhline(0.78, color="#d62728", ls="--", label="fill limit 0.78")
ax.axhline(0.70, color="#ff7f0e", ls=":", label="suggested 0.70")
wg = j.get("winding_growth")
if wg:
    ax.plot(wg["cps"], wg["fill"], "r*", ms=18, label="suggested cps")
    ax.annotate("cps=%d" % wg["cps"], (wg["cps"], wg["fill"]),
                textcoords="offset points", xytext=(8, 8), fontsize=10)
ax.set_xlabel("cps (conductors per slot)"); ax.set_ylabel("slot fill")
ax.set_title("Winding growth (OD=160, Bs2=%.2f)" % rec_bs2)
ax.legend()

plt.tight_layout(rect=[0, 0, 1, 0.93])
ppath = os.path.join(RESULTS, "slot_hs_compare.png")
fig.savefig(ppath, dpi=130)
plt.close(fig)
print("PNG -> %s" % ppath)
