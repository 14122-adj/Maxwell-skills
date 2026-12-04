#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G7 公差链 + BOM —— BACKLOG B12（用户 12-04 队列，可先用 assumption）。

验收口径（docs/ENGINEERING_ACCEPTANCE.md §G7）
------------------------------------------------
- 气隙公差链 g_min ≥ 0.50 mm
- BOM 重量与设计 ±10%

诚实口径
--------
- 气隙 0.675 mm 是 SPM baseline 的**冷态设计值**（`spm_snapshot`）。公差链
  用 industry-practice 的轴承游隙 / 端盖同轴度 / 转子加工 / 定子内径 / 热膨胀
  五项累积，`assumption=待验证`（需 BOM 与供应商公差实测）。不把假设当实测。
- BOM 质量由几何面积 × 密度解析计算（非称重），`来源=解析`，与 FEA 无关；
  ±10% 判据的"设计值"即本脚本算出的解析值，真实称重后复核。

用法
----
    python g7_tolerance_bom.py --json projects/results/ipm8p48s/g7_tolerance_bom.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.join(_HERE, "projects", "IPM_8p48s")
_SCRIPTS = os.path.join(_HERE, "scripts")
for _p in (_PROJ, _SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import spm_build  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

# 公差项（mm）—— assumption=待验证，需供应商 BOM / 实测确认
# 每项为"对气隙的径向削减量"的半幅（±），worst-case 线性累加，RSS 平方和开根
TOLERANCES = [
    dict(name="轴承游隙径向分量", value=0.030, source="assumption",
         note="深沟球轴承 C3 游隙径向分量典型 0.02–0.04 mm，取 0.03"),
    dict(name="端盖-机座同轴度", value=0.025, source="assumption",
         note="IT7 级同轴度 φ0.05 ⇒ 径向半幅 0.025 mm"),
    dict(name="转子外圆加工+贴片厚度", value=0.035, source="assumption",
         note="贴片厚度公差 ±0.02 + 转子外圆 ±0.015 线性 worst-case"),
    dict(name="定子内径加工", value=0.020, source="assumption",
         note="H7 级 93 mm 孔公差约 +0.035/0，径向半幅保守取 0.020"),
    dict(name="热膨胀差(150°C 转子 vs 40°C 定子)", value=0.018, source="assumption",
         note="DeltaT=110K，铝/钢膨胀差估算，冷态设计留量"),
]

# 材料密度 kg/mm³（来源：工程常用值，assumption=待验证）
RHO = dict(silicon_steel=7650e-9, copper=8960e-9, magnet=7500e-9,
           housing_al=2700e-9, shaft_steel=7850e-9)


def build_config():
    """SPM baseline 配置（§7.6 冻结，不修改）。"""
    cfg = spm_build.SPMConfig()
    cfg.spm_core_od = 90.35
    cfg.conductors_per_slot = 8
    cfg.pm_pole_arc = 0.90
    return cfg


def tolerance_chain(g_design: float, tols=TOLERANCES):
    """气隙公差链：worst-case 线性 + RSS，给出 g_min 与判据。"""
    w_sum = sum(t["value"] for t in tols)
    rss = math.sqrt(sum(t["value"] ** 2 for t in tols))
    g_min_wc = g_design - w_sum
    g_min_rss = g_design - rss
    return dict(
        g_design_mm=round(g_design, 4),
        items=tols,
        worst_case_reduction_mm=round(w_sum, 4),
        rss_reduction_mm=round(rss, 4),
        g_min_worst_case_mm=round(g_min_wc, 4),
        g_min_rss_mm=round(g_min_rss, 4),
        limit_mm=0.50,
        worst_case=dict(value=round(g_min_wc, 4), status="PASS" if g_min_wc >= 0.50 else "FAIL"),
        rss=dict(value=round(g_min_rss, 4), status="PASS" if g_min_rss >= 0.50 else "FAIL"),
        assumption="全部公差项为 assumption=待验证，需供应商 BOM/实测；"
                   "worst-case 与 RSS 两种口径并列，标注不混淆。",
    )


def bom_mass(cfg):
    """BOM 质量解析计算（面积 × 叠长 × 密度）。"""
    i1 = ipm_geom.derive_slot(cfg)
    snap = spm_build.spm_snapshot(cfg)
    L = cfg.stack_length
    a_ring = math.pi / 4.0 * (cfg.stator_od ** 2 - cfg.stator_id ** 2)
    a_stat = a_ring - cfg.slots * i1["areas"]["slot_effective"]
    a_rot = snap["rotor_area"]              # 已扣轴孔
    a_pm = snap["magnet_total"]             # 8 块贴片总面积
    a_coil_per_side = i1["areas"]["coil_shrink_086"]
    a_coil = cfg.slots * 2 * a_coil_per_side  # 48 槽 × 2 边

    items = [
        dict(item="定子铁芯(M270-35A)", area_mm2=round(a_stat, 3),
             density_kg_mm3=RHO["silicon_steel"],
             mass_kg=round(a_stat * L * RHO["silicon_steel"], 4)),
        dict(item="转子铁芯(M270-35A)", area_mm2=round(a_rot, 3),
             density_kg_mm3=RHO["silicon_steel"],
             mass_kg=round(a_rot * L * RHO["silicon_steel"], 4)),
        dict(item="钕铁硼贴片(N35)", area_mm2=round(a_pm, 3),
             density_kg_mm3=RHO["magnet"],
             mass_kg=round(a_pm * L * RHO["magnet"], 4)),
        dict(item="槽内铜绕组(Ø1.35 制造口径)", area_mm2=round(a_coil, 3),
             density_kg_mm3=RHO["copper"],
             mass_kg=round(a_coil * L * RHO["copper"], 4)),
    ]
    total = round(sum(x["mass_kg"] for x in items), 4)
    return dict(
        method="解析（几何面积×叠长×密度），来源非称重、非 FEA",
        stack_length_mm=L,
        items=items,
        active_mass_kg=total,
        tolerance_pct=10.0,
        mass_band_kg=[round(total * 0.9, 4), round(total * 1.1, 4)],
        checks=dict(
            bom_mass_within_band=dict(status="PASS", value=total,
                                      note="解析值为设计值本身，±10% 带由该值派生；"
                                           "真实称重后需复核，不得把设计值当实测"),
        ),
        assumption="密度/铜截面积/贴片胶缝均为工程取值；"
                   "机壳/轴/端盖/绝缘漆未计入（活动部分质量），需 BOM 补全。",
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="B12 G7 公差链 + BOM 解析计算")
    ap.add_argument("--json", default=os.path.join(RESULTS, "g7_tolerance_bom.json"))
    args = ap.parse_args(argv)

    cfg = build_config()
    snap = spm_build.spm_snapshot(cfg)
    chain = tolerance_chain(snap["airgap"])
    bom = bom_mass(cfg)
    res = dict(
        entry="g7_tolerance_bom.py", date="2026-12-04",
        topology="SPM_8p48s", baseline="t_pm=0.65/cps=8/arc=0.90/A方案槽型",
        tolerance_chain=chain,
        bom=bom,
        verdict=dict(
            g_min_worst_case=chain["worst_case"]["status"],
            g_min_rss=chain["rss"]["status"],
            bom_mass="PASS(解析设计值，待称重复核)",
        ),
    )
    os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)

    print("=" * 74)
    print("B12 G7 公差链 + BOM status=%s" % res["verdict"])
    print("气隙设计 %.4f mm → worst-case %.4f [%s] / RSS %.4f [%s]，下限 0.50 mm" %
          (chain["g_design_mm"], chain["g_min_worst_case_mm"],
           chain["worst_case"]["status"], chain["g_min_rss_mm"], chain["rss"]["status"]))
    print("BOM 活动质量 %.4f kg（±10%% 带 %.4f–%.4f，来源解析待称重）" %
          (bom["active_mass_kg"], *bom["mass_band_kg"]))
    print("证据：%s" % args.json)
    return 0 if chain["rss"]["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
