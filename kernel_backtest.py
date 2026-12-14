#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E26 内核回测 —— 用仓库全部 401 点真机证据检验解析内核（KEEP，纯解析零 AEDT）。

为什么必须回测
--------------
解析模型最容易犯的错是"在自己的标定点上很准"。本脚本把仓库里**所有**可用的
401 点证据（6 组空载 + 3 组负载）逐点喂给 `motor_kernel`，输出每个量的误差、
齿槽上界是否成立、以及是否落在声明的容差内。回测不通过，内核不得用于预筛。

口径
----
* 空载：Bg / BEMF / B_tooth / B_yoke / 齿槽上界；真机值从既有证据 JSON 实读。
* 负载：T_avg；真机值从 `spm_m3_skew_*.json` 实读，电流用该 case 的实际 Imax。
* E18 改过槽深（Hs2 −10%），只用于**槽型轴敏感性留档**，不参与 B_yoke 比值
  拟合，也不计入 B_yoke 容差（内核声明槽型轴解耦，见 E19 `SLOT_AXIS_NOTE`）。
* 不用解析值填 FEA、不改判据、不删失败数据；本脚本只读证据、只写回测 JSON/图。

用法
----
    python kernel_backtest.py --show          # 打印回测表
    python kernel_backtest.py --run           # 写 JSON + 图
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import motor_kernel as mk  # noqa: E402

RESULTS = mk.RESULTS
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-14")
JSON_PATH = os.path.join(RESULTS, "e26_kernel_backtest_2026-12-14.json")
FIG_PATH = os.path.join(FIG_DIR, "e26_kernel_backtest.png")

# 空载证据：(name, file, t, arc, cps, skew, slot_axis)
NO_LOAD_CASES = [
    ("baseline_t065c8", "m2_noload_spm_A_t065c8_fields.json", 0.65, 0.90, 8, 0.0, False),
    ("E15_t081", "g4_bg_t081_check_2026-12-08.json", 0.81, 0.90, 8, 0.0, False),
    ("E16_t096a074", "g4_bg_dual_t096a074_check_2026-12-09.json", 0.96, 0.74, 8, 0.0, False),
    ("E17_t096a082c7", "e17_t096a082c7_check_2026-12-10.json", 0.96, 0.82, 7, 0.0, False),
    ("E18_hs1485", "e18_hs1485_check_2026-12-11.json", 0.96, 0.82, 7, 0.0, True),
    ("E20_skew075", "e20_cogging_skew_2026-12-13.json", 0.96, 0.82, 7, 0.75, False),
]

# 负载证据：(name, file, t, arc, cps, skew)
LOAD_CASES = [
    ("t045_skew075", "spm_m3_skew_spm_t045_skew075.json", 0.45, 0.90, 10, 0.75),
    ("t065c8_skew075", "spm_m3_skew_spm_t065c8_skew075_ascheme.json", 0.65, 0.90, 8, 0.75),
    ("E21_t096a082c7", "spm_m3_skew_e21_t096a082c7_i13546.json", 0.96, 0.82, 7, 0.75),
]

TOL = dict(bg_pct=1.0, bemf_pct=2.0, torque_pct=3.0, b_tooth_pct=2.0, b_yoke_pct=1.0)


def _read(name: str) -> dict:
    with open(os.path.join(RESULTS, name), encoding="utf-8") as fh:
        return json.load(fh)


def _pct(pred: float, real: float) -> float:
    return (pred / real - 1.0) * 100.0 if real else float("nan")


def run_backtest() -> dict:
    no_load = []
    for name, fname, t, arc, cps, skew, slot_axis in NO_LOAD_CASES:
        d = _read(fname)
        real_bg = d["flux_density"]["gap"]["b_max"]
        real_bemf = d["bemf"]["phase_rms_mean"]
        real_cog = d["cogging"]["pp_nm"]
        real_bt = d["flux_density"]["tooth"]["b_max"]
        real_by = d["flux_density"]["yoke"]["b_max"]
        p = mk.predict(mk.Design(t, arc, cps, skew), imax=1.0)
        no_load.append(dict(
            name=name, source=os.path.relpath(os.path.join(RESULTS, fname), _HERE),
            design=dict(t_pm=t, pole_arc=arc, cps=cps, skew_slot=skew),
            slot_axis_changed=slot_axis,
            measured=dict(bg_t=real_bg, bemf_v=real_bemf, cogging_nm=real_cog,
                          b_tooth_t=real_bt, b_yoke_t=real_by),
            predicted=dict(bg_t=p.bg_t, bemf_v=p.bemf_v,
                           cogging_bound_nm=p.cogging_bound_nm,
                           b_tooth_t=p.b_tooth_t, b_yoke_t=p.b_yoke_t),
            errors_pct=dict(bg=_pct(p.bg_t, real_bg),
                            bemf=_pct(p.bemf_v, real_bemf),
                            b_tooth=_pct(p.b_tooth_t, real_bt),
                            b_yoke=_pct(p.b_yoke_t, real_by)),
            cogging_bound_holds=p.cogging_bound_nm >= real_cog - 1e-9,
            cogging_margin_nm=p.cogging_bound_nm - real_cog,
        ))

    load = []
    for name, fname, t, arc, cps, skew in LOAD_CASES:
        d = _read(fname)
        real_t = d["torque"]["t_avg_nm"]
        imax = d["imax"]
        p = mk.predict(mk.Design(t, arc, cps, skew), imax=imax)
        load.append(dict(
            name=name, source=os.path.relpath(os.path.join(RESULTS, fname), _HERE),
            design=dict(t_pm=t, pole_arc=arc, cps=cps, skew_slot=skew),
            imax_a=imax, measured_t_avg_nm=real_t,
            predicted_t_avg_nm=p.torque_nm,
            error_pct=_pct(p.torque_nm, real_t),
            predicted_bemf_v=p.bemf_v,
            predicted_imax_at_25_a=mk.imax_for_torque(25.0, t, arc, cps, skew),
        ))

    bg_err = max(abs(c["errors_pct"]["bg"]) for c in no_load)
    bemf_err = max(abs(c["errors_pct"]["bemf"]) for c in no_load)
    bt_err = max(abs(c["errors_pct"]["b_tooth"]) for c in no_load)
    by_err_excl = max(abs(c["errors_pct"]["b_yoke"]) for c in no_load
                      if not c["slot_axis_changed"])
    by_err_e18 = max((abs(c["errors_pct"]["b_yoke"]) for c in no_load
                      if c["slot_axis_changed"]), default=0.0)
    tq_err = max(abs(c["error_pct"]) for c in load)
    cog_violations = [c["name"] for c in no_load if not c["cogging_bound_holds"]]

    checks = [
        dict(name="Bg 最大绝对误差 < 1%", value=bg_err, limit=TOL["bg_pct"],
             status="PASS" if bg_err < TOL["bg_pct"] else "FAIL"),
        dict(name="BEMF 最大绝对误差 < 2%", value=bemf_err, limit=TOL["bemf_pct"],
             status="PASS" if bemf_err < TOL["bemf_pct"] else "FAIL"),
        dict(name="T_avg 最大绝对误差 < 3%", value=tq_err, limit=TOL["torque_pct"],
             status="PASS" if tq_err < TOL["torque_pct"] else "FAIL"),
        dict(name="B_tooth 最大绝对误差 < 2%", value=bt_err, limit=TOL["b_tooth_pct"],
             status="PASS" if bt_err < TOL["b_tooth_pct"] else "FAIL"),
        dict(name="B_yoke 最大绝对误差 < 1%（不含 E18 槽型轴）", value=by_err_excl,
             limit=TOL["b_yoke_pct"],
             status="PASS" if by_err_excl < TOL["b_yoke_pct"] else "FAIL"),
        dict(name="齿槽上界全部成立", value=len(cog_violations), limit=0,
             status="PASS" if not cog_violations else "FAIL"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"

    return dict(
        case="E26_kernel_backtest",
        date=date.today().isoformat(),
        stage="全量 401 点证据回测（6 空载 + 3 负载，纯解析零 AEDT）",
        kernel=mk.provenance(),
        tolerance=TOL,
        no_load=no_load,
        load=load,
        accuracy=dict(
            bg_max_abs_err_pct=bg_err,
            bemf_max_abs_err_pct=bemf_err,
            torque_max_abs_err_pct=tq_err,
            b_tooth_max_abs_err_pct=bt_err,
            b_yoke_max_abs_err_pct_excl_slot_axis=by_err_excl,
            b_yoke_e18_slot_axis_pct=by_err_e18,
            cogging_bound_violations=cog_violations,
            n_no_load=len(no_load), n_load=len(load),
        ),
        checks=checks,
        verdict=verdict,
        note=(
            "回测只读既有 401 点证据，未跑新 AEDT、未用解析值填 FEA、未改判据。"
            "E18 改过槽深（Hs2 −10%），仅作槽型轴敏感性留档，不计入 B_yoke 容差；"
            "B_yoke/Bg 比值由 4 个无斜槽点三参数拟合，槽型轴解耦域内误差 <0.4%。"
            "P_cu/P_fe/η 是工程估计（P_pm/P_stray 未建模），不参与本回测判据。"
        ),
    )


def print_table(out: dict) -> None:
    print("%-18s %9s %9s %9s %9s %9s" %
          ("case", "Bg_err%", "BEMF%", "Btooth%", "Byoke%", "齿槽上界"))
    for c in out["no_load"]:
        e = c["errors_pct"]
        print("%-18s %+9.3f %+9.3f %+9.3f %+9.3f %9s" %
              (c["name"], e["bg"], e["bemf"], e["b_tooth"], e["b_yoke"],
               "OK" if c["cogging_bound_holds"] else "VIOLATED"))
    print("\n%-18s %12s %12s %9s" % ("load case", "T_real", "T_pred", "err%"))
    for c in out["load"]:
        print("%-18s %12.4f %12.4f %+9.3f" %
              (c["name"], c["measured_t_avg_nm"], c["predicted_t_avg_nm"],
               c["error_pct"]))
    print("\n判据：")
    for c in out["checks"]:
        print("  [%s] %-44s 实测=%.4f 限值=%s" %
              (c["status"], c["name"], c["value"], c["limit"]))
    print("verdict = %s" % out["verdict"])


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

    fig, axes = plt.subplots(2, 2, figsize=(12.5, 10))
    fig.suptitle("E26 解析设计内核回测 — 6 组空载 + 3 组负载 401 点证据（2026-12-14）",
                 fontsize=13)

    def parity(ax, pairs, title, tol, unit):
        xs = [p[1] for p in pairs]
        ys = [p[0] for p in pairs]
        lo, hi = min(xs + ys) * 0.97, max(xs + ys) * 1.03
        ax.plot([lo, hi], [lo, hi], "-", color="#333333", lw=1.0, label="y=x")
        ax.fill_between([lo, hi], [lo * (1 - tol), hi * (1 - tol)],
                        [lo * (1 + tol), hi * (1 + tol)], color="#1f77b4",
                        alpha=0.12, label="±%.0f%% 带" % (tol * 100))
        ax.scatter(xs, ys, s=55, color="#d62728", zorder=5)
        for i, (y, x, name) in enumerate(pairs):
            ax.annotate(name, (x, y), textcoords="offset points",
                        xytext=(6, -12 - 10 * (i % 3)), fontsize=7)
        ax.set_xlabel("真机 %s" % unit); ax.set_ylabel("内核预测 %s" % unit)
        ax.set_title(title); ax.grid(alpha=0.3); ax.legend(fontsize=7)
        ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)

    parity(axes[0][0],
           [(c["predicted"]["bg_t"], c["measured"]["bg_t"], c["name"])
            for c in out["no_load"]],
           "Bg 一致性（max %.3f%% < 1%%）" % out["accuracy"]["bg_max_abs_err_pct"],
           0.01, "Bg (T)")
    parity(axes[0][1],
           [(c["predicted"]["bemf_v"], c["measured"]["bemf_v"], c["name"])
            for c in out["no_load"]],
           "BEMF 一致性（max %.3f%% < 2%%）" % out["accuracy"]["bemf_max_abs_err_pct"],
           0.02, "BEMF (V)")
    parity(axes[1][0],
           [(c["predicted_t_avg_nm"], c["measured_t_avg_nm"], c["name"])
            for c in out["load"]],
           "负载转矩一致性（max %.3f%% < 3%%）" % out["accuracy"]["torque_max_abs_err_pct"],
           0.03, "T_avg (N·m)")

    ax = axes[1][1]
    names = [c["name"] for c in out["no_load"]]
    width = 0.2
    series = [("Bg", "bg", "#1f77b4"), ("BEMF", "bemf", "#ff7f0e"),
              ("B_tooth", "b_tooth", "#2ca02c"), ("B_yoke", "b_yoke", "#d62728")]
    for i, (label, key, color) in enumerate(series):
        vals = [abs(c["errors_pct"][key]) for c in out["no_load"]]
        ax.bar([j + (i - 1.5) * width for j in range(len(names))], vals,
               width=width, label=label, color=color, alpha=0.85)
    ax.axhline(1.0, ls="--", color="#1f77b4", lw=1.2, label="Bg/B_yoke 1% 限")
    ax.axhline(2.0, ls=":", color="#ff7f0e", lw=1.2, label="BEMF/B_tooth 2% 限")
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, rotation=25, ha="right", fontsize=7)
    ax.set_ylabel("绝对误差 (%)"); ax.set_title("逐 case 误差与容差（E18 为槽型轴留档，不计入 B_yoke 容差）")
    ax.grid(alpha=0.3, axis="y"); ax.legend(fontsize=7)

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E26 内核全量回测")
    ap.add_argument("--run", action="store_true", help="写 JSON + 图")
    ap.add_argument("--show", action="store_true", help="只打印回测表")
    args = ap.parse_args(argv)
    out = run_backtest()
    print_table(out)
    if args.run:
        with open(JSON_PATH, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        _plot(out)
        print("\n证据: %s" % JSON_PATH)
        print("图  : %s" % FIG_PATH)
    return 0 if out["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
