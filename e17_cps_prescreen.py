#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E17 降匝预筛（KEEP，2026-12-09 追加）—— 用 E16 真机 BEMF 反推唯一可行 cps。

为什么值得做
------------
E16 真机 BEMF 151.1382 V 超 145 上限，但 Bg 0.7313 T 已 PASS。
E17 目标是在不破坏 Bg 的前提下把 BEMF 压回 118–145 V。
E16 实证降极弧压不住 BEMF（极弧降 17.78% 只换来 BEMF/Bg 降 7.47%），
故唯一路径是降匝数 cps。本脚本把 cps 从"预计 7"锁定为**唯一整数解**。

依据（全部来自仓库真实函数与真机数据，非编造）
-----------------------------------------------
* `ipm_m2_check.turns_backcalc(bemf, cps)`：BEMF ∝ N_ph，N_ph = 16·cps，
  线性反推 cps_exact 与整数 cps_int。这是仓库自带的反推口径，不是新造公式。
* E16 真机 BEMF 151.13824817839426 V，来自
  `projects/results/ipm8p48s/g4_bg_dual_t096a074_check_2026-12-09.json`。
* 判据 BEMF_RANGE=(118,145)、BG_RANGE=(0.70,0.90) 全引用 ipm_m2_check，**未改**。
* Bg 由气隙磁路主导、与匝数无关：cps 8→7 不改磁钢/气隙/槽型，故 Bg 预计维持
  0.7313 T；标 assumption=待验证，明日 E17 真机确认。

反自演条款
----------
本脚本**不写 FEA 结论**，只做降匝预筛；cps 7 的 BEMF/Bg 必须由明日 E17
真机 CSV 重算后判据对照。本轮不跑 AEDT、不改判据、不删失败数据。

用法
----
    python e17_cps_prescreen.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.join(_HERE, "projects", "IPM_8p48s")
if _PROJ not in sys.path:
    sys.path.insert(0, _PROJ)

import ipm_m2_check as chk  # noqa: E402

# E16 真机 E16 双变量 case 的实测 BEMF（唯一来源）
E16_CHECK = os.path.join(_HERE, "projects", "results", "ipm8p48s",
                         "g4_bg_dual_t096a074_check_2026-12-09.json")
OUT_JSON = os.path.join(_HERE, "projects", "results", "ipm8p48s",
                        "e17_cps_prescreen_2026-12-09.json")
E16_BG = 0.7313299075336496


def main(argv=None) -> int:
    with open(E16_CHECK, encoding="utf-8") as fh:
        d = json.load(fh)
    bemf = d["bemf"]["phase_rms_mean"]
    bg = d["flux_density"]["gap"]["b_max"]

    # 用仓库自带 turns_backcalc 反推（cps_model=8 = E16 实际匝数）
    r = chk.turns_backcalc(bemf, cps_model=8)
    per_turn = r["bemf_per_turn_v"]

    # 枚举 cps 5..10，算线性缩放 BEMF 与是否落窗
    table = []
    for cps in range(5, 11):
        est = per_turn * chk.COILS_PER_PHASE * cps
        in_window = chk.BEMF_RANGE[0] <= est <= chk.BEMF_RANGE[1]
        table.append(dict(cps=cps, turns_per_phase=chk.COILS_PER_PHASE * cps,
                          bemf_est_v=round(est, 4), in_bemf_window=in_window))
    feasible = [row["cps"] for row in table if row["in_bemf_window"]]

    # 唯一整数解判定：窗内 cps 若唯一，直接锁定；多个则取离窗中心最近者
    chosen = None
    if len(feasible) == 1:
        chosen = feasible[0]
    elif feasible:
        center = (chk.BEMF_RANGE[0] + chk.BEMF_RANGE[1]) / 2
        chosen = min(feasible,
                     key=lambda c: abs(per_turn * chk.COILS_PER_PHASE * c - center))
    chosen_row = next((row for row in table if row["cps"] == chosen), None)

    out = dict(
        case="E17_cps_prescreen", date="2026-12-09",
        purpose="用 E16 真机 BEMF 反推唯一可行 cps，供明日 E17 真机验证",
        evidence=dict(
            E16_BEMF_v=bemf, E16_Bg_T=bg,
            source="projects/results/ipm8p48s/"
                   "g4_bg_dual_t096a074_check_2026-12-09.json",
            function="ipm_m2_check.turns_backcalc (BEMF ∝ N_ph, N_ph=16·cps)",
            coils_per_phase=chk.COILS_PER_PHASE,
            bemf_per_turn_v=round(per_turn, 6)),
        criteria=dict(BEMF_range=list(chk.BEMF_RANGE), Bg_range=list(chk.BG_RANGE),
                      source="ipm_m2_check.py（未改）"),
        table=table,
        feasible_cps=feasible,
        chosen_cps=chosen,
        chosen=chosen_row,
        bg_estimate=dict(value=E16_BG, assumption=(
            "待验证：Bg 由气隙磁路主导、与匝数无关；cps 8→7 不改磁钢/气隙/槽型，"
            "预计维持 0.7313 T。须明日 E17 真机 gap_mag.csv 重算确认。")),
        honesty=("本脚本只做降匝预筛，不写 FEA 结论；cps 7 的 BEMF/Bg 必须由"
                 "明日 E17 真机 CSV 重算后判据对照，失败留档、判据不改。"
                 "纠正昨日 DAILY_LESSONS 中'BEMF∝N 严格线性，12-04 I3 已证'的"
                 "过度引用——I3 账本只证 cps=10 定源，本轮依据是仓库"
                 "turns_backcalc 函数 + E16 真机反推。"),
    )
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print("E16 real: BEMF=%.4f V, Bg=%.6f T" % (bemf, bg))
    print("BEMF per turn = %.6f V (COILS_PER_PHASE=%d)" %
          (per_turn, chk.COILS_PER_PHASE))
    for row in table:
        mark = "<== CHOSEN" if row["cps"] == chosen else ""
        print("  cps=%d  N_ph=%3d  BEMF=%8.3f V  %s %s" %
              (row["cps"], row["turns_per_phase"], row["bemf_est_v"],
               "IN" if row["in_bemf_window"] else "OUT", mark))
    print("unique feasible cps = %s -> JSON %s" % (feasible, OUT_JSON))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
