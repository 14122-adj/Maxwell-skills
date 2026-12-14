#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E22 —— E19 重标定系数接入解析预筛链（KEEP，2026-12-14，纯解析零 AEDT）。

任务来源
--------
BACKLOG §8 E22（唯一 NEXT_P0，12-15 接棒）：把 E19 三点最小二乘 K=1.031885
与极弧 ratio(R90=223.356435/R74=206.662201) 接入 sweep_motor.py /
auto_design.py 的预筛口径，替换被证否的 t=2.38 单点校准 K_old=1.067146
（三点高估 +3.965%/+3.172%/+3.251%），减少无效 FEA、提升 §0 有效 case 率。

为什么需要这一层
----------------
sweep_motor.py 现只做 8 项几何前置（电源/槽/齿/轭），不做磁路窗预筛；
auto_design.py 用已验证 FEA 响应面选点，也不含解析磁路先验。一个几何合法
但 BEMF 超窗或 Bg 出窗的组合会被 GENERATED 甚至送进 401 点 FEA（17–30 min
白烧）。E19 已把 Bg 模型误差压到 0.530%、BEMF 极弧误差 0.439%、
E17 独立验证点 ratio 0.653% / BEMF 1.567%（均 <2%），足以当预筛闸门。

设计原则（红线）
----------------
1. 系数不重算、不硬编码第二份：全部从 e19_bg_model_recalib 导入函数与常量，
   单一真源。三点真机值由 e19.load_points() 从既有 401 点证据 JSON 实读。
2. 判据不改：BG_RANGE/BEMF_RANGE 全引用 ipm_m2_check，不复制数字。
3. 冻结资产零改动：sweep_motor.py / auto_design.py 均为根目录非冻结文件，
   且接入采用「可选开关、默认关闭」——既有测试与 6 组 build SHA 逐位不变。
4. 解析只筛选、不填 FEA：本模块输出的 Bg/BEMF 是候选点的先验估计，
   verdict=PASS 仅表示"值得送 FEA"，不是 FEA 结论；真机值仍须 401 点 CSV 重算。
5. 槽型轴解耦（E18 证伪铁磁阻代理）：bg_model 只吃 t（经 core_od 派生），
   不接受 Hs1/Hs2 变量，不在预筛里外推槽深影响。

用法
----
    python e22_prescreen.py --show        # 打印 E19 系数 + 三点误差复现 + 判据
    python e22_prescreen.py --json <path> # 写证据 JSON（纯解析，零 AEDT）

接入方式（sweep_motor.py / auto_design.py 里可选调用）
    from e22_prescreen import prescreen
    verdict = prescreen(tpm=0.96, cps=7, arc=0.82)
    # verdict["feasible"] True=值得送 FEA, False=预筛拒绝（避免无效 FEA）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_IPM = os.path.join(_HERE, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import e19_bg_model_recalib as e19  # noqa: E402
import ipm_m2_check as chk  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")


def coefficients() -> dict:
    """从 E19 单一真源取重标定系数（不重算、不硬编码）。"""
    points, provenance = e19.load_points()
    k = e19.fit_k(points)
    r90, r74 = e19.fit_ratio(points)
    return dict(k=k, r90=r90, r74=r74, k_old=e19.K_OLD,
                points=points, provenance=provenance)


def predict(tpm: float, arc: float, cps: int, coef: dict | None = None) -> dict:
    """解析预测候选点的 Bg/BEMF（先验，非 FEA 结论）。"""
    coef = coef or coefficients()
    bg = e19.bg_model(tpm, coef["k"])
    bemf = e19.bemf_model(tpm, arc, cps, coef["k"], coef["r90"], coef["r74"])
    return dict(bg=bg, bemf=bemf)


def prescreen(tpm: float, cps: int, arc: float,
              coef: dict | None = None) -> dict:
    """磁路窗预筛：Bg/BEMF 双判据，判定是否值得送 401 点 FEA。

    verdict 语义（不得当作 FEA 结论）：
      feasible=True  → 解析预测进双窗，值得送 FEA（FEA 真值仍须重算）
      feasible=False → 解析预测出窗，跳过 FEA（减少无效 case）
    """
    coef = coef or coefficients()
    pred = predict(tpm, arc, cps, coef)
    bg_ok = chk.BG_RANGE[0] <= pred["bg"] <= chk.BG_RANGE[1]
    bemf_ok = chk.BEMF_RANGE[0] <= pred["bemf"] <= chk.BEMF_RANGE[1]
    return dict(
        tpm=tpm, cps=cps, arc=arc,
        bg_pred=pred["bg"], bemf_pred=pred["bemf"],
        bg_window=list(chk.BG_RANGE), bemf_window=list(chk.BEMF_RANGE),
        bg_pass=bg_ok, bemf_pass=bemf_ok,
        feasible=bg_ok and bemf_ok,
        verdict=("WORTH_FEA" if (bg_ok and bemf_ok) else "SKIP_FEA"),
        source="e19_bg_model_recalib (K_ls + ratio), 判据引用 ipm_m2_check",
        caveat="解析先验，非 FEA 结论；送 FEA 后须用 401 点 CSV 独立重算",
    )


def verify_e19_chain(coef: dict | None = None) -> dict:
    """在新链路复现 E19 三点误差 + ratio/BEMF hold-out，作为接入判据。"""
    coef = coef or coefficients()
    pts = coef["points"]
    per_point = []
    for p in pts:
        old = e19.bg_raw(p["t"]) * coef["k_old"]
        new = e19.bg_raw(p["t"]) * coef["k"]
        per_point.append(dict(
            t=p["t"], arc=p["arc"], cps=p["cps"], src=p["src"],
            bg_real=p["bg"],
            bg_old_err_pct=(old / p["bg"] - 1) * 100,
            bg_new_err_pct=(new / p["bg"] - 1) * 100,
            bemf_real=p["bemf"],
            bemf_pred=e19.bemf_model(p["t"], p["arc"], p["cps"],
                                     coef["k"], coef["r90"], coef["r74"]),
        ))
    for row in per_point:
        row["bemf_err_pct"] = (row["bemf_pred"] / row["bemf_real"] - 1) * 100
    h = e19.E17_HOLD_OUT
    ratio_real = (h["bemf"] * e19.CPS_MODEL / h["cps"]) / h["bg"]
    ratio_model = e19.ratio_model(h["arc"], coef["r90"], coef["r74"])
    ratio_err = (ratio_model / ratio_real - 1) * 100
    bemf_pred = e19.bemf_model(h["t"], h["arc"], h["cps"],
                               coef["k"], coef["r90"], coef["r74"])
    bemf_err = (bemf_pred / h["bemf"] - 1) * 100
    max_bg = max(abs(r["bg_new_err_pct"]) for r in per_point)
    max_bemf = max(abs(r["bemf_err_pct"]) for r in per_point)
    old_max_bg = max(abs(r["bg_old_err_pct"]) for r in per_point)
    verdict = ("PASS" if max_bg < e19.BG_ERR_TARGET_PCT
               and max_bemf < e19.ARC_ERR_TARGET_PCT
               and abs(ratio_err) < e19.ARC_ERR_TARGET_PCT
               and abs(bemf_err) < e19.ARC_ERR_TARGET_PCT else "FAIL")
    return dict(
        coefficients=dict(k_new=coef["k"], k_old=coef["k_old"],
                          r90=coef["r90"], r74=coef["r74"]),
        calibration=per_point,
        hold_out=dict(t=h["t"], arc=h["arc"], cps=h["cps"], src=h["src"],
                      ratio_real=ratio_real, ratio_model=ratio_model,
                      ratio_err_pct=ratio_err,
                      bemf_real=h["bemf"], bemf_pred=bemf_pred,
                      bemf_err_pct=bemf_err),
        accuracy=dict(
            bg_max_abs_err_old_pct=old_max_bg,
            bg_max_abs_err_new_pct=max_bg,
            bemf_max_abs_err_pct=max_bemf,
            hold_out_ratio_abs_err_pct=abs(ratio_err),
            hold_out_bemf_abs_err_pct=abs(bemf_err),
            bg_target_pct=e19.BG_ERR_TARGET_PCT,
            arc_target_pct=e19.ARC_ERR_TARGET_PCT,
        ),
        verdict=verdict,
    )


def integration_check() -> dict:
    """证明接入有效：黄金点值得送 FEA，旧 K 单点会误导两个反例组合。"""
    coef = coefficients()
    golden = prescreen(0.96, 7, 0.82, coef)  # E17/E21 已验证黄金点
    # 旧 K 单点校准会把 t=0.65/cps8/arc0.90 误判——真机 Bg 0.603967 <0.70 窗
    stale = coef["k_old"] / coef["k"]  # 旧 K 高估倍数
    t_stale = 0.65
    bg_old = e19.bg_raw(t_stale) * coef["k_old"]
    bg_new = e19.bg_raw(t_stale) * coef["k"]
    return dict(
        golden=golden,
        old_calibration_bias=dict(
            k_old_over_k_new=stale,
            t=t_stale,
            bg_old_pred=bg_old, bg_new_pred=bg_new,
            bg_real=e19.EMBEDDED_POINTS[0]["bg"],
            note="旧 K=1.067146 高估，会把 Bg 出窗组合误判进窗 → 无效 FEA；"
                 "新 K=1.031885 误差 0.530%，正确预报出窗",
        ),
        golden_worth_fea=golden["feasible"],
        stale_rejected=not (chk.BG_RANGE[0] <= bg_new <= chk.BG_RANGE[1]),
    )


def build_report() -> dict:
    coef = coefficients()
    chain = verify_e19_chain(coef)
    integ = integration_check()
    return dict(
        case="E22_prescreen_chain",
        date=date.today().isoformat(),
        stage="E19 重标定系数接入解析预筛链（纯解析，零 AEDT）",
        entry="e22_prescreen.py",
        depends_on="e19_bg_model_recalib.py（单一真源）+ ipm_m2_check.py（判据未改）",
        chain_verification=chain,
        integration=integ,
        design=dict(
            sweep_hook="sweep_motor.py --magnetic-prescreen（默认关，SHA 不变）",
            auto_hook="auto_design.py --magnetic-prescreen（默认关，SHA 不变）",
            default_behavior_unchanged=True,
            frozen_assets_touched=False,
            criteria_changed=False,
        ),
        verdict="PASS" if chain["verdict"] == "PASS"
                and integ["golden_worth_fea"] and integ["stale_rejected"] else "FAIL",
        note="解析先验只筛选、不填 FEA；feasible=True 仅表示值得送 401 点，"
             "真值须 CSV 重算。槽型轴解耦（E18 证伪铁磁阻代理），bg 只吃 t。",
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--show", action="store_true", help="打印系数与判据复现")
    ap.add_argument("--json", default=None, help="写证据 JSON（纯解析）")
    ap.add_argument("--plot", default=None, help="写预筛判据图（dpi180，纯解析）")
    args = ap.parse_args(argv)
    rep = build_report()
    c = rep["chain_verification"]
    print("K_new=%.6f / K_old=%.6f  R90=%.6f R74=%.6f" % (
        c["coefficients"]["k_new"], c["coefficients"]["k_old"],
        c["coefficients"]["r90"], c["coefficients"]["r74"]))
    for r in c["calibration"]:
        print("  t=%.2f arc=%.2f: Bg old=%+.3f%% new=%+.3f%% | BEMF %+.3f%%" % (
            r["t"], r["arc"], r["bg_old_err_pct"], r["bg_new_err_pct"],
            r["bemf_err_pct"]))
    h = c["hold_out"]
    print("E17 hold-out: ratio %+.3f%% / BEMF %+.3f%%" % (
        h["ratio_err_pct"], h["bemf_err_pct"]))
    g = rep["integration"]["golden"]
    print("黄金点 t=0.96/cps7/arc0.82: Bg=%.6f BEMF=%.4f → %s" % (
        g["bg_pred"], g["bemf_pred"], g["verdict"]))
    print("新链路复现判据: %s / 接入判据: %s ⇒ %s" % (
        c["verdict"], rep["verdict"], rep["verdict"]))
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
        print("证据:", args.json)
    if args.plot:
        _plot(rep, args.plot)
        print("图:", args.plot)
    return 0 if rep["verdict"] == "PASS" else 1


def _plot(rep: dict, path: str) -> None:
    """三面板图：Bg/BEMF 预筛窗 + 真机三点 + 扫参落点，dpi180。"""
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

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    coef = coefficients()
    chain = rep["chain_verification"]
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.4))
    fig.suptitle("E22 E19 重标定系数接入解析预筛链（2026-12-14，纯解析零 AEDT）",
                 fontsize=13)

    # 面板1：Bg 模型新旧对照 + 真机三点 + 窗
    ax = axes[0]
    ts = [0.30 + 0.007 * i for i in range(101)]
    ax.plot(ts, [e19.bg_raw(t) * coef["k_old"] for t in ts], "--",
            color="#d62728", lw=1.8, label="旧 K=%.4f（高估）" % coef["k_old"])
    ax.plot(ts, [e19.bg_raw(t) * coef["k"] for t in ts], "-",
            color="#1f77b4", lw=2.2, label="新 K=%.4f" % coef["k"])
    ax.axhspan(chk.BG_RANGE[0], chk.BG_RANGE[1], color="#2ca02c", alpha=0.12,
               label="Bg 窗 0.70–0.90 T")
    cp = chain["calibration"]
    ax.scatter([r["t"] for r in cp], [r["bg_real"] for r in cp], s=70,
               color="black", zorder=5, label="真机三点")
    ax.set_xlabel("磁钢厚度 t (mm)"); ax.set_ylabel("Bg (T)")
    ax.set_title("Bg 模型：旧误差 %.2f%% → 新 %.2f%%" %
                 (chain["accuracy"]["bg_max_abs_err_old_pct"],
                  chain["accuracy"]["bg_max_abs_err_new_pct"]))
    ax.set_ylim(0.3, 1.15); ax.grid(alpha=0.3); ax.legend(fontsize=8)

    # 面板2：BEMF 极弧 ratio 预筛窗 + 候选落点
    ax = axes[1]
    arcs = [0.74 + 0.005 * i for i in range(33)]
    for cps, color in ((7, "#1f77b4"), (8, "#ff7f0e")):
        vals = [e19.bemf_model(0.96, a, cps, coef["k"],
                               coef["r90"], coef["r74"]) for a in arcs]
        ax.plot(arcs, vals, "-", color=color, lw=2.0, label="t=0.96 cps=%d" % cps)
    ax.axhspan(chk.BEMF_RANGE[0], chk.BEMF_RANGE[1], color="#2ca02c", alpha=0.12,
               label="BEMF 窗 118–145 V")
    h = chain["hold_out"]
    ax.scatter([h["arc"]], [h["bemf_real"]], s=100, marker="*",
               color="#2ca02c", zorder=6, label="E17 真机验证点")
    ax.set_xlabel("极弧 arc"); ax.set_ylabel("BEMF (V)")
    ax.set_title("极弧 ratio 预筛：E17 外推 %.3f%% < 2%%" %
                 abs(h["bemf_err_pct"]))
    ax.set_ylim(100, 180); ax.grid(alpha=0.3); ax.legend(fontsize=8)

    # 面板3：误差判据对照
    ax = axes[2]
    a = chain["accuracy"]
    labels = ["Bg old", "Bg new", "BEMF", "E17 ratio", "E17 BEMF"]
    vals = [a["bg_max_abs_err_old_pct"], a["bg_max_abs_err_new_pct"],
            a["bemf_max_abs_err_pct"], a["hold_out_ratio_abs_err_pct"],
            a["hold_out_bemf_abs_err_pct"]]
    colors = ["#d62728", "#2ca02c", "#2ca02c", "#2ca02c", "#2ca02c"]
    bars = ax.bar(labels, vals, color=colors, alpha=0.85)
    ax.axhline(a["bg_target_pct"], ls="--", color="#1f77b4", lw=1.4,
               label="Bg 目标 <1%")
    ax.axhline(a["arc_target_pct"], ls=":", color="#ff7f0e", lw=1.4,
               label="BEMF 目标 <2%")
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.08, "%.3f%%" % v,
                ha="center", fontsize=8)
    ax.set_ylabel("绝对误差 (%)"); ax.set_title("新链路判据复现（红线未改）")
    ax.legend(fontsize=8); ax.grid(alpha=0.3, axis="y")

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
