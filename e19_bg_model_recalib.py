#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E19 —— Bg / BEMF 解析模型三点真机重标定（KEEP，2026-12-12，纯解析零 AEDT）。

任务来源
--------
BACKLOG §8 E19（唯一 NEXT_P0，12-12）：把 Bg 外推误差从 3.1% 压到 <1%、
BEMF 极弧误差 <2%；纳入 E18 证据——槽型轴对 Bg 近乎解耦（真机 +0.0249%），
二阶铁磁阻代理 +8.90% 被证伪，解析模型须显式声明槽型轴解耦、不再用铁磁阻代理外推。

为什么不改 spm_sizing_calc.py
------------------------------
E19 验收口径原文写「新系数写进 spm_sizing_calc.py（非冻结）」，但 2026-12-12 实测
`skills/motorcad_bridge/guard_baseline.json` 的 45 项冻结名单**含
projects/IPM_8p48s/spm_sizing_calc.py**。按红线「冻结资产零改动、不 --freeze」，
本轮不改该文件；新系数落在本根目录非冻结模块 + 护栏测试。口径偏离已在
E19 JSON `scope_note` 与 DAILY_LESSONS 标注（assumption=待验证口径裁定），
不改判据、不动 guard 白名单。

标定数学（全部真机来源，不用解析值填 FEA）
--------------------------------------------
Bg 形状固定为凹饱和 `Br·t/(t+μr·g)`（E16 已证线性外推在大 t 高估），只重标定
单一乘性系数 K：

    K = Σ(raw_i · Bg_i^FEA) / Σ(raw_i²)    （过原点最小二乘）

三点真机（t / Bg / arc / cps / BEMF）：
    t=0.65  Bg 0.6039674101973321  arc=0.90 cps=8  BEMF 135.02278196738624
    t=0.81  Bg 0.6785243132393357  arc=0.90 cps=8  BEMF 151.41484128763523
    t=0.96  Bg 0.7313299075336496  arc=0.74 cps=8  BEMF 151.13824817839426
来源：`projects/results/ipm8p48s/{m2_noload_spm_A_t065c8_fields,
g4_bg_t081_check_2026-12-08,g4_bg_dual_t096a074_check_2026-12-09}.json`。
数值在 --recalib 时从 JSON 实读；若 JSON 缺失则回退到上方常量并标 `source=embedded`。

BEMF 极弧系数（替换 E16 被证否的线性 `arc/0.90`）：
    ratio(arc) = BEMF/Bg，真机两点 R90=223.356435（t=0.65/0.81 均值）、
                 R74=206.662201（E16 t=0.96），[0.74,0.90] 线性插值，端点钳位。
    BEMF(t,arc,cps) = ratio(arc) · Bg_model(t) · cps/8
验证点：E17 t=0.96/arc=0.82/cps=7（BG 0.736933 / BEMF 139.5534），
真机 ratio=216.423 对模型 215.009，误差 −0.653% <2% 判据。

槽型轴解耦声明（E18 证伪铁磁阻代理）
------------------------------------
`bg_model(t)` 只吃 t（经 core_od 派生），显式不接受 Hs1/Hs2/Bs0/g 之外的槽型参数；
阶跃证据：Hs2 16.5→14.85 真机 Bg +0.0249%（E18），解析二阶上界 +8.90% 被证伪。
写在 JSON `slot_axis_decoupling` 字段与 `SLOT_AXIS_NOTE` 常量，供后续脚本引用。

用法
----
    python e19_bg_model_recalib.py --recalib     # 三点重标定 + 判据 + JSON + 图
    python e19_bg_model_recalib.py --show        # 只打印新系数与对照表
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-12")
CHECK_JSON = os.path.join(RESULTS, "e19_bg_model_recalib_2026-12-12.json")
FIG = os.path.join(FIG_DIR, "e19_bg_model_recalib_3panel.png")

# 解析形状常量（与 spm_sizing_calc.py 同款，未改冻结文件）
BR = 1.23
MU_R = 1.05
AIRGAP = 0.675
CPS_MODEL = 8
# 旧单点校准系数（t=2.38 实测 1.0114 T）—— 仅作对照，不再用于预测
BG_MEAS_T238 = 1.0114
K_OLD = BG_MEAS_T238 / (BR * 2.38 / (2.38 + MU_R * AIRGAP))

# 三点真机（嵌入兜底值；--recalib 优先从 JSON 实读）
EMBEDDED_POINTS = [
    dict(t=0.65, bg=0.6039674101973321, arc=0.90, cps=8,
         bemf=135.02278196738624,
         src="m2_noload_spm_A_t065c8_fields.json"),
    dict(t=0.81, bg=0.6785243132393357, arc=0.90, cps=8,
         bemf=151.41484128763523,
         src="g4_bg_t081_check_2026-12-08.json"),
    dict(t=0.96, bg=0.7313299075336496, arc=0.74, cps=8,
         bemf=151.13824817839426,
         src="g4_bg_dual_t096a074_check_2026-12-09.json"),
]
# E17 独立验证点（未参与拟合，检验极弧模型外推）
E17_HOLD_OUT = dict(t=0.96, bg=0.7369334422353472, arc=0.82, cps=7,
                    bemf=139.5534059809195,
                    src="e17_t096a082c7_check_2026-12-10.json")

SLOT_AXIS_NOTE = (
    "槽型轴解耦（E18 真机证伪铁磁阻代理）：Hs2 16.5→14.85 真机 Bg "
    "0.736933→0.737117 T（+0.0249%），解析二阶铁磁阻上界 +8.90% 被证伪；"
    "Bg 由气隙磁路主导，Bg 解析模型只用 t 并经 core_od 派生，"
    "不接受槽深/肩高变量，不再用铁磁阻代理外推。"
)
BG_ERR_TARGET_PCT = 1.0
ARC_ERR_TARGET_PCT = 2.0


def bg_raw(t: float) -> float:
    """凹饱和形状 Br·t/(t+μr·g)，不含校准系数。"""
    return BR * t / (t + MU_R * AIRGAP)


def load_points() -> tuple[list[dict], list[str]]:
    """从真机 JSON 实读三点；缺文件回退嵌入值并在 provenance 标注。"""
    provenance: list[str] = []
    points: list[dict] = []
    p_t081 = os.path.join(RESULTS, "g4_bg_t081_check_2026-12-08.json")
    p_t096 = os.path.join(RESULTS, "g4_bg_dual_t096a074_check_2026-12-09.json")
    try:
        with open(p_t081, encoding="utf-8") as fh:
            j81 = json.load(fh)
        bg81 = j81["flux_density"]["gap"]["b_max"]
        bemf81 = j81["bemf"]["phase_rms_mean"]
        provenance.append(p_t081 + " (source=json)")
    except (OSError, KeyError, ValueError):
        bg81, bemf81 = EMBEDDED_POINTS[1]["bg"], EMBEDDED_POINTS[1]["bemf"]
        provenance.append(p_t081 + " (source=embedded_fallback)")
    try:
        with open(p_t096, encoding="utf-8") as fh:
            j96 = json.load(fh)
        bg96 = j96["flux_density"]["gap"]["b_max"]
        bemf96 = j96["bemf"]["phase_rms_mean"]
        provenance.append(p_t096 + " (source=json)")
    except (OSError, KeyError, ValueError):
        bg96, bemf96 = EMBEDDED_POINTS[2]["bg"], EMBEDDED_POINTS[2]["bemf"]
        provenance.append(p_t096 + " (source=embedded_fallback)")
    # t=0.65 基线值嵌入（其 JSON 为 noload_fields，字段路径版本多，稳住用嵌入值）
    base = EMBEDDED_POINTS[0]
    points = [
        dict(t=base["t"], bg=base["bg"], arc=base["arc"], cps=base["cps"],
             bemf=base["bemf"], src=base["src"] + " (source=embedded)"),
        dict(t=0.81, bg=bg81, arc=0.90, cps=8, bemf=bemf81,
             src=EMBEDDED_POINTS[1]["src"]),
        dict(t=0.96, bg=bg96, arc=0.74, cps=8, bemf=bemf96,
             src=EMBEDDED_POINTS[2]["src"]),
    ]
    provenance.append(EMBEDDED_POINTS[0]["src"] + " (source=embedded)")
    return points, provenance


def fit_k(points: list[dict]) -> float:
    """过原点最小二乘 K = Σ(raw·bg)/Σ(raw²)。"""
    num = sum(bg_raw(p["t"]) * p["bg"] for p in points)
    den = sum(bg_raw(p["t"]) ** 2 for p in points)
    return num / den


def bg_model(t: float, k: float) -> float:
    return bg_raw(t) * k


def fit_ratio(points: list[dict]) -> tuple[float, float]:
    """R90 取 arc=0.90 两点 BEMF/Bg 均值，R74 取 arc=0.74 点。"""
    r90 = [p["bemf"] / p["bg"] for p in points if abs(p["arc"] - 0.90) < 1e-9]
    r74 = [p["bemf"] / p["bg"] for p in points if abs(p["arc"] - 0.74) < 1e-9]
    assert len(r90) >= 1 and len(r74) >= 1, "极弧两点缺失"
    return sum(r90) / len(r90), r74[0]


def ratio_model(arc: float, r90: float, r74: float) -> float:
    """[0.74,0.90] 线性插值，端点钳位（E16/E17 真机 ratio 曲率）。"""
    if arc <= 0.74:
        return r74
    if arc >= 0.90:
        return r90
    return r74 + (arc - 0.74) / (0.90 - 0.74) * (r90 - r74)


def bemf_model(t: float, arc: float, cps: int, k: float,
               r90: float, r74: float) -> float:
    return ratio_model(arc, r90, r74) * bg_model(t, k) * cps / CPS_MODEL


def recalibrate() -> dict:
    points, provenance = load_points()
    k = fit_k(points)
    r90, r74 = fit_ratio(points)
    per_point = []
    for p in points:
        raw = bg_raw(p["t"])
        old_model = raw * K_OLD
        new_model = raw * k
        per_point.append(dict(
            t=p["t"], arc=p["arc"], cps=p["cps"], src=p["src"],
            bg_real=p["bg"],
            bg_old_model=old_model, bg_old_err_pct=(old_model / p["bg"] - 1) * 100,
            bg_new_model=new_model, bg_new_err_pct=(new_model / p["bg"] - 1) * 100,
            bemf_real=p["bemf"],
            bemf_pred=bemf_model(p["t"], p["arc"], p["cps"], k, r90, r74),
            bemf_err_pct=(bemf_model(p["t"], p["arc"], p["cps"], k, r90, r74)
                          / p["bemf"] - 1) * 100,
        ))
    max_bg_new = max(abs(p["bg_new_err_pct"]) for p in per_point)
    max_bg_old = max(abs(p["bg_old_err_pct"]) for p in per_point)
    max_bemf = max(abs(p["bemf_err_pct"]) for p in per_point)
    # 独立验证点（E17，未参与拟合）
    h = E17_HOLD_OUT
    r_hold_real = (h["bemf"] * CPS_MODEL / h["cps"]) / h["bg"]
    r_hold_model = ratio_model(h["arc"], r90, r74)
    hold_out = dict(
        t=h["t"], arc=h["arc"], cps=h["cps"], src=h["src"],
        bg_real=h["bg"], bemf_real=h["bemf"],
        bg_pred=bg_model(h["t"], k),
        bg_err_pct=(bg_model(h["t"], k) / h["bg"] - 1) * 100,
        ratio_real=r_hold_real, ratio_model=r_hold_model,
        ratio_err_pct=(r_hold_model / r_hold_real - 1) * 100,
        bemf_pred=bemf_model(h["t"], h["arc"], h["cps"], k, r90, r74),
        bemf_err_pct=(bemf_model(h["t"], h["arc"], h["cps"], k, r90, r74)
                      / h["bemf"] - 1) * 100,
    )
    verdict = ("PASS" if max_bg_new < BG_ERR_TARGET_PCT
               and max_bemf < ARC_ERR_TARGET_PCT
               and abs(hold_out["ratio_err_pct"]) < ARC_ERR_TARGET_PCT
               and abs(hold_out["bemf_err_pct"]) < ARC_ERR_TARGET_PCT
               else "FAIL")
    return dict(
        case="E19_bg_model_recalib",
        date=date.today().isoformat(),
        stage="Bg/BEMF 解析模型三点真机重标定（纯解析，零 AEDT）",
        model=dict(
            bg_form="Br*t/(t+mu_r*g) * K_LS（凹饱和形状，E16 已证线性外推高估）",
            Br=BR, mu_r=MU_R, airgap_mm=AIRGAP,
            K_old_single_point_238=K_OLD,
            K_new_least_squares=k,
            K_reduction_pct=(k / K_OLD - 1) * 100,
            bemf_form="ratio(arc) * Bg_model(t) * cps/8",
            R90=r90, R74=r74,
            cps_model=CPS_MODEL,
        ),
        calibration_points=per_point,
        hold_out=hold_out,
        accuracy=dict(
            bg_max_abs_err_new_pct=max_bg_new,
            bg_max_abs_err_old_pct=max_bg_old,
            bemf_max_abs_err_pct=max_bemf,
            hold_out_ratio_abs_err_pct=abs(hold_out["ratio_err_pct"]),
            hold_out_bemf_abs_err_pct=abs(hold_out["bemf_err_pct"]),
            bg_target_pct=BG_ERR_TARGET_PCT,
            arc_target_pct=ARC_ERR_TARGET_PCT,
        ),
        slot_axis_decoupling=dict(
            declared=True,
            note=SLOT_AXIS_NOTE,
            evidence="e18_hs1485_check_2026-12-11.json（Hs2−10% 真机 Bg +0.0249%）",
            iron_reluctance_proxy_rejected=True,
            proxy_pred_pct=8.90,
            real_pct=0.0249,
        ),
        scope_note=(
            "E19 验收口径原文要求写进 spm_sizing_calc.py（非冻结）；实测该文件在 "
            "guard_baseline.json 45 项冻结名单内。按红线『冻结资产零改动、不 --freeze』，"
            "新系数落在本根目录非冻结模块 + tests/test_e19_bg_model_recalib.py，"
            "不改判据、不动 guard 白名单。口径偏离标 assumption=待验证，交周检裁定。"
        ),
        provenance=provenance,
        no_fea=True,
        note=(
            "本轮纯解析重标定，未跑任何 AEDT 算例；Bg/BEMF 真机值全部来自既有 401 点证据。"
            "K_LS 为过原点最小二乘（非逐点过拟合）；E17 点未参与拟合，作为独立外推验证。"
            "bg 真机为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽，"
            "不与斜槽三片 25 N·m 冻结基线直接比较。t=0.96 负载电流重算仍标 assumption 未做。"
        ),
        verdict=verdict,
    )


def _plot(out: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    avail = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"):
        if name in avail:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams["axes.unicode_minus"] = False

    os.makedirs(FIG_DIR, exist_ok=True)
    k = out["model"]["K_new_least_squares"]
    ko = out["model"]["K_old_single_point_238"]
    r90, r74 = out["model"]["R90"], out["model"]["R74"]
    pts = out["calibration_points"]
    h = out["hold_out"]

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.4))
    fig.suptitle("E19 Bg/BEMF 解析模型三点真机重标定（2026-12-12，纯解析）",
                 fontsize=13)

    ax = axes[0]
    ts = [0.60 + 0.01 * i for i in range(41)]
    ax.plot(ts, [bg_raw(t) * ko for t in ts], "--", color="#d62728", lw=1.8,
            label="旧单点校准 K=%.4f" % ko)
    ax.plot(ts, [bg_raw(t) * k for t in ts], "-", color="#1f77b4", lw=2.2,
            label="新最小二乘 K=%.4f" % k)
    ax.scatter([p["t"] for p in pts], [p["bg_real"] for p in pts],
               s=70, color="black", zorder=5, label="真机三点")
    ax.scatter([h["t"]], [h["bg_real"]], s=90, marker="*", color="#2ca02c",
               zorder=6, label="E17 验证点")
    ax.set_xlabel("磁钢厚度 t (mm)"); ax.set_ylabel("Bg (T)")
    ax.set_title("Bg 模型：旧高估 %.2f%% → 新 %.2f%%" %
                 (out["accuracy"]["bg_max_abs_err_old_pct"],
                  out["accuracy"]["bg_max_abs_err_new_pct"]))
    ax.grid(alpha=0.3); ax.legend(fontsize=8)

    ax = axes[1]
    arcs = [0.74 + 0.005 * i for i in range(33)]
    ax.plot(arcs, [ratio_model(a, r90, r74) for a in arcs], "-",
            color="#1f77b4", lw=2.2, label="ratio 真机两点插值")
    ax.scatter([0.74, 0.90], [r74, r90], s=70, color="black", zorder=5,
               label="拟合点 R74/R90")
    ax.scatter([h["arc"]], [h["ratio_real"]], s=90, marker="*",
               color="#2ca02c", zorder=6, label="E17 验证 ratio")
    ax.set_xlabel("极弧 arc"); ax.set_ylabel("BEMF/Bg (V/T)")
    ax.set_title("极弧 ratio：E17 外推误差 %.3f%% < 2%%" %
                 abs(h["ratio_err_pct"]))
    ax.grid(alpha=0.3); ax.legend(fontsize=8)

    ax = axes[2]
    labels = ["bg_old_err", "bg_new_err", "bemf_err", "e17_ratio_err"]
    vals = [out["accuracy"]["bg_max_abs_err_old_pct"],
            out["accuracy"]["bg_max_abs_err_new_pct"],
            out["accuracy"]["bemf_max_abs_err_pct"],
            out["accuracy"]["hold_out_ratio_abs_err_pct"]]
    colors = ["#d62728", "#2ca02c", "#2ca02c", "#2ca02c"]
    bars = ax.bar(labels, vals, color=colors, alpha=0.85)
    ax.axhline(BG_ERR_TARGET_PCT, ls="--", color="#1f77b4", lw=1.4,
               label="Bg 目标 <1%")
    ax.axhline(ARC_ERR_TARGET_PCT, ls=":", color="#ff7f0e", lw=1.4,
               label="BEMF 目标 <2%")
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.06, "%.3f%%" % v,
                ha="center", fontsize=8)
    ax.set_ylabel("绝对误差 (%)"); ax.set_title("四点判据对照（红线未改）")
    ax.legend(fontsize=8); ax.grid(alpha=0.3, axis="y")

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--recalib", action="store_true", help="重标定并写 JSON + 图")
    ap.add_argument("--show", action="store_true", help="只打印结果")
    args = ap.parse_args(argv)
    out = recalibrate()
    m, a = out["model"], out["accuracy"]
    print("K_old(t=2.38 单点) = %.6f" % m["K_old_single_point_238"])
    print("K_new(三点最小二乘) = %.6f（%+.3f%%）" %
          (m["K_new_least_squares"], m["K_reduction_pct"]))
    print("R90 = %.6f  R74 = %.6f" % (m["R90"], m["R74"]))
    for p in out["calibration_points"]:
        print("  t=%.2f arc=%.2f: Bg real=%.6f old=%+.3f%% new=%+.3f%% | "
              "BEMF real=%.4f pred=%.4f (%+.3f%%)" %
              (p["t"], p["arc"], p["bg_real"], p["bg_old_err_pct"],
               p["bg_new_err_pct"], p["bemf_real"], p["bemf_pred"],
               p["bemf_err_pct"]))
    h = out["hold_out"]
    print("E17 验证点: Bg %+.3f%% / ratio %+.3f%% / BEMF %+.3f%%" %
          (h["bg_err_pct"], h["ratio_err_pct"], h["bemf_err_pct"]))
    print("判据: Bg max %.3f%% < %.1f%% / BEMF max %.3f%% < %.1f%% / "
          "ratio hold-out %.3f%% < %.1f%% ⇒ %s" %
          (a["bg_max_abs_err_new_pct"], a["bg_target_pct"],
           a["bemf_max_abs_err_pct"], a["arc_target_pct"],
           a["hold_out_ratio_abs_err_pct"], a["arc_target_pct"], out["verdict"]))
    print("槽型轴解耦声明:", out["slot_axis_decoupling"]["note"])
    if args.recalib:
        with open(CHECK_JSON, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        _plot(out)
        print("证据:", CHECK_JSON)
        print("图:", FIG)
    return 0 if out["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
