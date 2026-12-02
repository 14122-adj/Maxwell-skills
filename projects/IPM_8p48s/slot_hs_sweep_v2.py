#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""槽型 Hs1=1.0 联动参数扫描 v2（KEEP，2026-12-01）

用户 12-01 指出：绕组可增长、定子槽长可再调，Bs2/stator_od/线径/cps 不是定死的。
v1（slot_hs_sweep.py）把它们锁死导致 2500 组全 FAIL，属人为约束错误。
本版放开联动维度，判据保持不变（ENGINEERING_ACCEPTANCE §2 + derive_slot checks）：

可调维度
  * Hs1: 1.0 ±5%，50 点（用户基准）
  * Hs2: 用户基准 21.5 附近（含更小值，因用户允许槽长再减）
  * stator_od: 150→160+，保 h_yoke ≥ 12
  * Bs2: 3.5 以下，保 x2 齿宽 ≥ b_tooth_min（Hs1 缩小的连带约束）
  * cps / 线径: 随槽面积增长，fill ≤ 0.78

反自演：解析筛选，不改 FEA 结论；推荐值落地必须重建 + 401 点 FEA。
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
for _p in (_HERE, os.path.join(_ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import slot_profile  # noqa: E402

RESULTS = os.path.join(_ROOT, "projects", "results", "ipm8p48s")
CALIB = 1.1572 / 1.3615
BASE = ipm_geom.IPMConfig()


def _json_default(o):
    """numpy 标量 → Python 原生，供 json.dump 序列化。"""
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(repr(o) + " is not JSON serializable")


def evaluate(hs1, hs2, stator_od, bs2, wire_mm, cps) -> dict:
    """解析评估联动几何，判据不变。"""
    cps = int(cps)
    cfg = ipm_geom.IPMConfig()
    cfg.stator_od = stator_od
    cfg.slot_Hs1 = hs1
    cfg.slot_Hs2 = hs2
    cfg.slot_Bs2 = bs2
    cfg.slot_Rs = bs2 / 2.0
    cfg.wind_wire_mm = wire_mm
    cfg.conductors_per_slot = cps

    r_bore = cfg.stator_id / 2.0
    r_out = stator_od / 2.0
    tau_bore = math.pi * cfg.stator_id / cfg.slots
    b_tooth_min = cfg.Bg_assumed * tau_bore / (cfg.B_tooth_limit * ipm_geom.K_FE)
    bs0, hs0, bs1 = cfg.slot_Bs0, cfg.slot_Hs0, cfg.slot_Bs1

    x1 = r_bore + hs0
    x2 = x1 + hs1
    x4 = r_bore + hs2
    h_yoke = r_out - x4
    t_slot = 2.0 * math.pi * x1 / cfg.slots - bs0
    t_x2 = 2.0 * math.pi * x2 / cfg.slots - bs2
    b_tooth = cfg.Bg_assumed * tau_bore / (t_x2 * ipm_geom.K_FE) if t_x2 > 0 else float("inf")

    tau_pole = math.pi * cfg.stator_id / cfg.poles
    phi_pole = cfg.Bg_assumed * tau_pole * cfg.stack_length * 1e-6
    b_yoke = (phi_pole / (2.0 * h_yoke * 1e-3 * cfg.stack_length * 1e-3 * ipm_geom.K_FE)
              if h_yoke > 0 else float("inf"))

    sc = ipm_geom._SlotOnly(cfg, bs0, hs0, bs1, hs1, bs2, bs2 / 2.0, hs2)
    area = slot_profile.pear_area_analytic(sc)
    eff = slot_profile.slot_effective_area(sc, area)
    a_cu = 2 * cps * math.pi * (wire_mm / 2.0) ** 2
    fill = a_cu / eff
    gap = 2.0 * math.pi * (r_bore + hs2 - bs2 / 2.0) / cfg.slots - bs2

    checks = {
        "t_slot": t_slot >= b_tooth_min,
        "tx2": t_x2 >= b_tooth_min,
        "B_tooth": b_tooth <= 1.65,
        "B_yoke": b_yoke <= 1.45,
        "h_yoke": h_yoke >= cfg.yoke_min - 1e-9,
        "fill": fill <= 0.78,
        "gap": gap >= 1.0,
    }
    hard_ok = all(checks.values())
    return dict(hs1=round(hs1, 4), hs2=round(hs2, 4), stator_od=round(stator_od, 4),
                bs2=round(bs2, 4), wire=round(wire_mm, 4), cps=cps,
                h_yoke=round(h_yoke, 4), t_x2=round(t_x2, 4), b_tooth_min=round(b_tooth_min, 4),
                B_tooth=round(b_tooth, 4), B_yoke=round(b_yoke, 4),
                B_yoke_calib=round(b_yoke * CALIB, 4),
                area=round(area, 3), eff=round(eff, 3), fill=round(fill, 4),
                gap=round(gap, 4), n_pass=sum(checks.values()), hard_ok=hard_ok, checks=checks)


def main():
    hs1_grid = np.linspace(0.95, 1.05, 51)   # 51 点，1.0 恰为第 26 点（用户基准精确落网格）
    # Hs2 用户基准 21.5 ±5% + 向下扩展到 16.5（用户允许槽长再减）
    hs2_grid = sorted(set(np.round(np.concatenate([
        np.linspace(16.5, 21.5, 51),
        np.linspace(20.425, 22.575, 50)]), 4)))
    od_grid = np.arange(150.0, 170.1, 1.0)         # 150–170
    bs2_grid = np.round(np.arange(2.0, 3.51, 0.1), 4)  # 2.0–3.5（0.1 步长，控制组合数）

    rows = []
    for hs1 in hs1_grid:
        for hs2 in hs2_grid:
            for od in od_grid:
                for bs2 in bs2_grid:
                    wire = round((bs2 - 0.5) / 2.0, 4)   # Bs2 定标：2·d+0.5=Bs2
                    if wire <= 0.5:
                        continue
                    # cps 取 fill≤0.78 上限（绕组可增长）
                    for cps in (8, 10, 12, 14, 16):
                        rows.append(evaluate(hs1, hs2, od, bs2, wire, cps))

    feasible = [r for r in rows if r["hard_ok"]]
    out = dict(basis=dict(Hs1="1.0±5%×50", Hs2="16.5–21.5 + 21.5±5%",
                          stator_od="150–170", bs2="2.0–3.5",
                          wire="(Bs2-0.5)/2", cps="8/10/12/14/16"),
               total=len(rows), n_feasible=len(feasible),
               calib_ratio=round(CALIB, 4),
               caveat="解析筛选；落地需重建 M1 + 401 点 FEA；解析不填 FEA 结论",
               judge="docs/ENGINEERING_ACCEPTANCE.md §2 + derive_slot checks（判据未改）")

    if feasible:
        def rank(r):
            return (-r["area"], r["B_yoke"], abs(r["hs1"] - 1.0),
                    abs(r["stator_od"] - 150.0))
        out["top10_by_area"] = sorted(feasible, key=rank)[:10]
        out["min_B_yoke"] = min(feasible, key=lambda r: r["B_yoke"])
        out["nearest_user_baseline"] = min(
            feasible, key=lambda r: (r["hs1"] - 1.0) ** 2 + (r["hs2"] - 21.5) ** 2)
        # 推荐：锁定用户基准 Hs1=1.0/Hs2=21.5，OD 增量最小，
        # Bs2 取最大（槽面积/绕组容量最大），cps 按 fill≤0.78 增长到接近上限。
        locked = [r for r in feasible
                  if abs(r["hs1"] - 1.0) < 0.0021 and abs(r["hs2"] - 21.5) < 1e-9
                  and abs(r["stator_od"] - 160.0) < 1e-9]
        out["locked_baseline_candidates"] = sorted(
            locked, key=lambda r: (-r["bs2"], -r["cps"]))
        # 推荐几何：locked 中 Bs2 最大（槽面积/绕组容量最大）
        geom_bs2 = max((r["bs2"] for r in locked), default=2.9)
        same_geom = [r for r in locked if abs(r["bs2"] - geom_bs2) < 1e-9]
        # cps 取 fill 最接近 0.70（留 0.08 余量）；winding_growth 即推荐
        out["winding_growth"] = (min(same_geom, key=lambda r: abs(r["fill"] - 0.70))
                                 if same_geom else None)
        out["recommended"] = out["winding_growth"] or (
            out["top10_by_area"][0])
    else:
        out["top10_by_area"] = []
        out["recommended"] = None

    os.makedirs(RESULTS, exist_ok=True)
    jpath = os.path.join(RESULTS, "slot_hs_sweep_v2.json")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False, default=_json_default)
        fh.write("\n")

    print("total=%d feasible=%d" % (len(rows), len(feasible)))
    if feasible:
        for label in ("recommended", "min_B_yoke", "nearest_user_baseline"):
            r = out[label]
            print("%s: Hs1=%.4f Hs2=%.4f OD=%.1f Bs2=%.3f d=%.3f cps=%d "
                  "h_yoke=%.3f B_t=%.3f B_y=%.3f fill=%.3f area=%.2f" %
                  (label, r["hs1"], r["hs2"], r["stator_od"], r["bs2"], r["wire"],
                   r["cps"], r["h_yoke"], r["B_tooth"], r["B_yoke"], r["fill"], r["area"]))
    print("JSON -> %s" % jpath)


if __name__ == "__main__":
    main()
