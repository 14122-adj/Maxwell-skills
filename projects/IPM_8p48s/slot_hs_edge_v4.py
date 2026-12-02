#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型边缘精调 v4（KEEP，2026-12-01）

以 v3 终值为基准，±3% 范围、0.1% 步长（61 点/参数）逐参数边缘扫描，
判据不变（ENGINEERING_ACCEPTANCE §2 + derive_slot checks，7 项）。
cps 为整数，0.1% 网格无物理意义 → 枚举 v3±3% 覆盖的整数。

反自演：解析筛选，落地须重建 M1 + 401 点 FEA；解析不填 FEA 结论。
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


def _json_default(o):
    """numpy 标量 → Python 原生。"""
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(repr(o) + " is not JSON serializable")


# v3 终值（4 位小数）
BASE = dict(hs1=1.0500, hs2=21.4781, od=160.1633, bs2=2.9799, wire=1.2400, cps=18)
PCT = 3.0
STEP = 0.1


def evaluate(**kw):
    p = dict(BASE)
    p.update(kw)
    return v2.evaluate(p["hs1"], p["hs2"], p["od"], p["bs2"], p["wire"], p["cps"])


def main():
    offsets = np.round(np.arange(-PCT, PCT + STEP / 2.0, STEP), 4)   # -3..+3, 61 点
    sweeps = {}
    for key, base in (("hs1", BASE["hs1"]), ("hs2", BASE["hs2"]),
                      ("od", BASE["od"]), ("bs2", BASE["bs2"]),
                      ("wire", BASE["wire"])):
        pts = []
        for off in offsets:
            v = round(base * (1.0 + off / 100.0), 4)
            r = evaluate(**{key: v})
            pts.append(dict(offset_pct=float(off), value=v, hard_ok=r["hard_ok"],
                            n_pass=r["n_pass"], B_tooth=r["B_tooth"], B_yoke=r["B_yoke"],
                            h_yoke=r["h_yoke"], fill=r["fill"], area=r["area"],
                            t_x2=r["t_x2"]))
        sweeps[key] = dict(base=base, points=pts,
                           feasible=[p for p in pts if p["hard_ok"]])

    # cps: ±3% of 18 = ±0.54 → 整数 18（无变体）；列出 17/18/19 供核对
    cps_pts = []
    for cps in (17, 18, 19):
        r = evaluate(cps=cps)
        cps_pts.append(dict(offset_pct=round((cps / BASE["cps"] - 1) * 100, 4),
                            value=cps, hard_ok=r["hard_ok"], n_pass=r["n_pass"],
                            fill=r["fill"], area=r["area"], B_tooth=r["B_tooth"],
                            B_yoke=r["B_yoke"], h_yoke=r["h_yoke"], t_x2=r["t_x2"]))
    sweeps["cps"] = dict(base=BASE["cps"], points=cps_pts,
                         feasible=[p for p in cps_pts if p["hard_ok"]])

    # 选值：每个参数在 feasible 内取"最合理"——保住 v3 意图
    #   hs1/hs2/bs2 取可行上沿；od 取可行下沿（改动最小）；wire 随 bs2 定标；cps 取 fill≈0.70
    pick = {}
    for key in ("hs1", "hs2", "bs2"):
        fs = sweeps[key]["feasible"]
        pick[key] = max(fs, key=lambda p: p["value"])["value"] if fs else BASE[key]
    fs_cps = sweeps["cps"]["feasible"]
    pick["cps"] = (min(fs_cps, key=lambda p: abs(p["fill"] - 0.70))["value"]
                   if fs_cps else BASE["cps"])
    pick["wire"] = round((pick["bs2"] - 0.5) / 2.0, 4)
    # od 与 hs2 耦合（h_yoke = od/2 − r_bore − hs2）：
    # 不能单独取 od 下沿，必须在已选 hs1/hs2/bs2/wire/cps 下校验组合可行性，
    # 取满足全判据的最小 od（改动最小）。
    pick["od"] = BASE["od"]
    for cand in sorted((p["value"] for p in sweeps["od"]["feasible"])):
        trial = dict(pick)
        trial["od"] = cand
        if evaluate(**trial)["hard_ok"]:
            pick["od"] = cand
            break

    f = evaluate(**pick)
    out = dict(basis=BASE, pct=PCT, step_pct=STEP, n_per_axis=len(offsets),
               judge="ENGINEERING_ACCEPTANCE §2 + derive_slot checks（判据未改）",
               caveat="解析边缘筛选；落地须重建 M1 + 401 点 FEA；反自演不填 FEA 结论",
               picks={k: round(float(v), 4) for k, v in pick.items()},
               final=dict(hs1=f["hs1"], hs2=f["hs2"], od=f["stator_od"], bs2=f["bs2"],
                          wire=f["wire"], cps=f["cps"], h_yoke=f["h_yoke"],
                          B_tooth=f["B_tooth"], B_yoke=f["B_yoke"], fill=f["fill"],
                          area=f["area"], t_x2=f["t_x2"], hard_ok=f["hard_ok"],
                          n_pass=f["n_pass"]),
               sweeps={k: dict(base=v["base"], n_feasible=len(v["feasible"]),
                               n_total=len(v["points"]),
                               feasible_range=[min(p["value"] for p in v["feasible"]),
                                               max(p["value"] for p in v["feasible"])]
                               if v["feasible"] else None)
                       for k, v in sweeps.items()})
    os.makedirs(RESULTS, exist_ok=True)
    jpath = os.path.join(RESULTS, "slot_hs_edge_v4.json")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False, default=_json_default)
        fh.write("\n")

    fig, axes = plt.subplots(2, 3, figsize=(16, 8))
    fig.suptitle("Edge fine tune v3 +/-3% @ 0.1% step (61 pts/param)",
                 fontsize=13, fontweight="bold")
    for ax, (key, sw) in zip(axes.ravel(), sweeps.items()):
        xs = [p["offset_pct"] for p in sw["points"]]
        ys = [1 if p["hard_ok"] else 0 for p in sw["points"]]
        ax.step(xs, ys, where="post", color="#2ca02c", lw=2, label="hard_ok")
        ax2 = ax.twinx()
        ax2.plot(xs, [p["B_yoke"] for p in sw["points"]], color="#1f77b4",
                 lw=1.2, alpha=0.7)
        ax2.axhline(1.45, color="#d62728", ls="--", lw=1)
        ax.axvline(0, color="gray", ls=":", lw=1)
        pick_off = (pick[key] / sw["base"] - 1) * 100
        ax.axvline(pick_off, color="orange", ls="-", lw=1.5)
        ax.set_xlabel("offset (%)"); ax.set_ylabel("feasible (1/0)", color="#2ca02c")
        ax2.set_ylabel("B_yoke (T)", color="#1f77b4")
        ax.set_title("%s base=%.4f pick=%.4f feasible=%d/%d" %
                     (key, sw["base"], pick[key], len(sw["feasible"]), len(sw["points"])))
        ax.set_ylim(-0.1, 1.2)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    ppath = os.path.join(RESULTS, "slot_hs_edge_v4.png")
    fig.savefig(ppath, dpi=130)
    plt.close(fig)

    print("baseline(v3):", BASE)
    for key in ("hs1", "hs2", "od", "bs2", "wire", "cps"):
        sw = sweeps[key]
        rng = ("[%.4f,%.4f]" % (min(p["value"] for p in sw["feasible"]),
                                 max(p["value"] for p in sw["feasible"])))
        print("  %-5s feasible %d/%d range=%s pick=%.4f" %
              (key, len(sw["feasible"]), len(sw["points"]), rng, pick[key]))
    print("FINAL: Hs1=%.4f Hs2=%.4f OD=%.4f Bs2=%.4f d=%.4f cps=%d | "
          "h_yoke=%.4f B_tooth=%.4f B_yoke=%.4f fill=%.4f area=%.3f hard_ok=%s" %
          (f["hs1"], f["hs2"], f["stator_od"], f["bs2"], f["wire"], f["cps"],
           f["h_yoke"], f["B_tooth"], f["B_yoke"], f["fill"], f["area"], f["hard_ok"]))
    print("JSON -> %s" % jpath)
    print("PNG  -> %s" % ppath)


if __name__ == "__main__":
    main()
