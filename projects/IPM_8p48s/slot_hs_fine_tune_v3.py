#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型几何精调 v3（KEEP，2026-12-01）

以 v2 推荐解（Hs1=1.0/Hs2=21.5/OD=160/Bs2=2.9/线径1.2/cps16）为基准，
对 5 个连续参数各做 ±5% × 50 点逐参数扫描（one-at-a-time），
判据不变（ENGINEERING_ACCEPTANCE §2 + derive_slot checks，7 项），
找每个参数在"全判据 PASS 且目标最优"的最精细值（4 位小数）。

cps 是整数，单独枚举 8–24。每点复用 slot_hs_sweep_v2.evaluate（同源几何/判据）。

反自演：解析筛选，落地须重建 M1 + 401 点 FEA；解析不填 FEA 结论。

用法
----
    python slot_hs_fine_tune_v3.py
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
BASE = dict(hs1=1.0, hs2=21.5, od=160.0, bs2=2.9, wire=1.2, cps=16)
N = 50
SPREAD = 0.05


def evaluate(**kw):
    p = dict(BASE)
    p.update(kw)
    return v2.evaluate(p["hs1"], p["hs2"], p["od"], p["bs2"], p["wire"], p["cps"])


def main():
    sweeps = {}
    # 连续参数 ±5% × 50 点
    for key, base in (("hs1", BASE["hs1"]), ("hs2", BASE["hs2"]),
                      ("od", BASE["od"]), ("bs2", BASE["bs2"]),
                      ("wire", BASE["wire"])):
        grid = np.round(np.linspace(base * (1 - SPREAD), base * (1 + SPREAD), N), 4)
        pts = []
        for v in grid:
            r = evaluate(**{key: v})
            pts.append(dict(value=float(v), hard_ok=r["hard_ok"], n_pass=r["n_pass"],
                            B_tooth=r["B_tooth"], B_yoke=r["B_yoke"],
                            h_yoke=r["h_yoke"], fill=r["fill"], area=r["area"],
                            t_x2=r["t_x2"]))
        sweeps[key] = dict(base=base, points=pts,
                           feasible=[p for p in pts if p["hard_ok"]])

    # cps 整数枚举（绕组增长）
    cps_pts = []
    for cps in range(8, 25):
        r = evaluate(cps=cps)
        cps_pts.append(dict(value=cps, hard_ok=r["hard_ok"], n_pass=r["n_pass"],
                            fill=r["fill"], area=r["area"], B_tooth=r["B_tooth"],
                            B_yoke=r["B_yoke"], h_yoke=r["h_yoke"], t_x2=r["t_x2"]))
    sweeps["cps"] = dict(base=BASE["cps"], points=cps_pts,
                         feasible=[p for p in cps_pts if p["hard_ok"]])

    # 每个参数选"全判据 PASS 且最合理"的值：
    #   hs1 取最大（红线高度最小，但须保齿宽）→ 实际取可行域里最大 hs1
    #   hs2 取最大（槽长最大=绕组空间最大，但须保轭厚）
    #   od  取最小（改动最小）
    #   bs2 取最大（槽面积最大）
    #   wire 随 bs2 定标，取与推荐一致
    #   cps 取 fill 最接近 0.70（留 0.08 余量且绕组增长）
    pick = {}
    for key in ("hs1", "hs2", "bs2"):
        fs = sweeps[key]["feasible"]
        pick[key] = max(fs, key=lambda p: p["value"])["value"] if fs else BASE[key]
    fs_od = sweeps["od"]["feasible"]
    pick["od"] = min(fs_od, key=lambda p: p["value"])["value"] if fs_od else BASE["od"]
    fs_cps = sweeps["cps"]["feasible"]
    pick["cps"] = (min(fs_cps, key=lambda p: abs(p["fill"] - 0.70))["value"]
                   if fs_cps else BASE["cps"])
    # wire 取与 bs2 配套的定标值（2d+0.5=bs2），仍做 ±5% 扫描给图
    pick["wire"] = round((pick["bs2"] - 0.5) / 2.0, 4)

    final_r = evaluate(**pick)
    out = dict(basis=BASE, spread_pct=SPREAD * 100, n_per_axis=N,
               judge="ENGINEERING_ACCEPTANCE §2 + derive_slot checks（判据未改）",
               caveat="解析逐参数筛选；落地须重建 M1 + 401 点 FEA；反自演不填 FEA 结论",
               picks={k: round(float(v), 4) for k, v in pick.items()},
               final=dict(hs1=final_r["hs1"], hs2=final_r["hs2"], od=final_r["stator_od"],
                          bs2=final_r["bs2"], wire=final_r["wire"], cps=final_r["cps"],
                          h_yoke=final_r["h_yoke"], B_tooth=final_r["B_tooth"],
                          B_yoke=final_r["B_yoke"], fill=final_r["fill"],
                          area=final_r["area"], t_x2=final_r["t_x2"],
                          hard_ok=final_r["hard_ok"], n_pass=final_r["n_pass"]),
               sweeps={k: dict(base=v["base"], n_feasible=len(v["feasible"]),
                               n_total=len(v["points"]),
                               feasible_range=[min(p["value"] for p in v["feasible"]),
                                               max(p["value"] for p in v["feasible"])]
                               if v["feasible"] else None)
                       for k, v in sweeps.items()})
    os.makedirs(RESULTS, exist_ok=True)
    jpath = os.path.join(RESULTS, "slot_hs_fine_tune_v3.json")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    # 图表：6 面板（5 参数 + cps），横轴参数值、纵轴硬判据通过(1/0)与 B_yoke
    fig, axes = plt.subplots(2, 3, figsize=(16, 8))
    fig.suptitle("Fine tune +/-5% x 50 pts (baseline: Hs1=1.0 Hs2=21.5 OD=160 Bs2=2.9 d=1.2 cps=16)",
                 fontsize=12, fontweight="bold")
    for ax, (key, sw) in zip(axes.ravel(), sweeps.items()):
        xs = [p["value"] for p in sw["points"]]
        ys = [1 if p["hard_ok"] else 0 for p in sw["points"]]
        ax.step(xs, ys, where="post", color="#2ca02c", lw=2, label="hard_ok")
        ax2 = ax.twinx()
        ax2.plot(xs, [p["B_yoke"] for p in sw["points"]], color="#1f77b4",
                 lw=1.2, alpha=0.7, label="B_yoke")
        ax2.axhline(1.45, color="#d62728", ls="--", lw=1)
        ax.axvline(sw["base"], color="gray", ls=":", lw=1)
        ax.axvline(pick[key], color="orange", ls="-", lw=1.5)
        ax.set_xlabel(key); ax.set_ylabel("feasible (1/0)", color="#2ca02c")
        ax2.set_ylabel("B_yoke (T)", color="#1f77b4")
        ax.set_title("%s: base=%.4f pick=%.4f feasible=%d/%d" %
                     (key, sw["base"], pick[key], len(sw["feasible"]), len(sw["points"])))
        ax.set_ylim(-0.1, 1.2)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    ppath = os.path.join(RESULTS, "slot_hs_fine_tune_v3.png")
    fig.savefig(ppath, dpi=130)
    plt.close(fig)

    print("baseline:", BASE)
    for key in ("hs1", "hs2", "od", "bs2", "wire", "cps"):
        sw = sweeps[key]
        print("  %-5s base=%-7s feasible %d/%d range=%s pick=%.4f" %
              (key, sw["base"], len(sw["feasible"]), len(sw["points"]),
               ("[%.4f,%.4f]" % (min(p["value"] for p in sw["feasible"]),
                                   max(p["value"] for p in sw["feasible"])))
               if sw["feasible"] else "NONE", pick[key]))
    f = out["final"]
    print("FINAL: Hs1=%.4f Hs2=%.4f OD=%.4f Bs2=%.4f d=%.4f cps=%d | "
          "h_yoke=%.4f B_tooth=%.4f B_yoke=%.4f fill=%.4f area=%.3f hard_ok=%s" %
          (f["hs1"], f["hs2"], f["od"], f["bs2"], f["wire"], f["cps"],
           f["h_yoke"], f["B_tooth"], f["B_yoke"], f["fill"], f["area"], f["hard_ok"]))
    print("JSON -> %s" % jpath)
    print("PNG  -> %s" % ppath)


if __name__ == "__main__":
    main()
