#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E13 修后效率独立复算 + 401 点转矩/损耗曲线存档。

用法：
    python e8_post_b1_check.py --post   # 从 CSV 重算 η，写新 JSON（不覆盖修前 e8_fea.json）
    python e8_post_b1_check.py --plot   # 出 dpi180 曲线图（单位齐全）

口径：复用 projects/e8e6/e8_loss_analysis.build_result，末电周期 200 点均值。
修前 e8_fea.json（P_cu 161.63 W / η94.8581%）只读作对照，不覆盖、不引用为新效率。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_ROOT, "projects", "e8e6"))

from e8_loss_analysis import build_result, read_series  # noqa: E402

CSVDIR = "D:/ANSYS_Run/csv_e8_post_b1_pad1248"
OUT_JSON = os.path.join(_ROOT, "projects", "results", "e8e6",
                        "e8_post_b1_pad1248.json")
PRE_JSON = os.path.join(_ROOT, "projects", "results", "e8e6", "e8_fea.json")
B1_JSON = os.path.join(_ROOT, "projects", "results", "ipm8p48s",
                       "b1_pad1248_run.json")
FIG_DIR = os.path.join(_ROOT, "projects", "results", "figures", "2026-12-06")

TARGET_ETA = 0.938
MIN_ETA = 0.93


def _verdict(eta: float) -> str:
    if eta >= TARGET_ETA:
        return "PASS_TARGET"
    if eta >= MIN_ETA:
        return "PASS_MIN"
    return "FAIL"


def do_post() -> int:
    res = build_result(CSVDIR, solve_seconds=None,
                       coreloss_objects=["StatorOuter", "RotorOuter"],
                       window=200)
    # 覆盖元数据为 B1 修后几何真值（build_result 模板写死修前 case 名）
    with open(B1_JSON, encoding="utf-8") as f:
        b1 = json.load(f)
    with open(PRE_JSON, encoding="utf-8") as f:
        pre = json.load(f)
    res["case"] = "e8_post_b1_pad1248"
    res["entry"] = "e8_post_b1_check.py --post"
    res["geometry"] = {
        "scheme": "A",
        "core_od_mm": b1["geometry"]["core_od"],
        "pm_t_mm": b1["geometry"]["pm_t"],
        "conductors_per_slot": b1["geometry"]["cps"],
        "y_pad_mm": 0.1248,
        "slot_dims": b1["geometry"]["slot_dims"],
        "pole_pairs": 4,
        "slice": "single-slice (no skew), same as E8 pre-fix",
    }
    res["change_from_pre"] = {
        "single_variable": "y_pad 0.14 -> 0.1248 (B1 coil clearance fix)",
        "coreloss_setup": "BoundarySetup.SetCoreLoss(['StatorOuter','RotorOuter'], True)",
        "unchanged": ["geometry(other than y_pad)", "materials", "current",
                      "Setup1(0.02s/5e-5s/401pts)", "window(200pts)"],
    }
    res["pre_fix_reference"] = {
        "case": pre["case"],
        "eta_pct": pre["eta_pct"],
        "P_cu_w": pre["losses_w"]["P_cu"],
        "P_fe_w": pre["losses_w"]["P_fe"],
        "t_avg_nm": pre["torque"]["t_avg_nm"],
        "note": "修前数据原样保留作对照，不覆盖、不引用为新效率",
    }
    res["geometry"]["turns_per_phase"] = b1["geometry"]["turns_per_phase"]

    eta = res["efficiency"]["efficiency"]
    res["criterion"] = {
        "target": TARGET_ETA,
        "min": MIN_ETA,
        "verdict": _verdict(eta),
        "source": "docs/ENGINEERING_ACCEPTANCE.md E8（未改判据）",
    }
    p_mech = res["p_mech_w"]
    known = sum(res["losses_w"].values())
    rows = []
    for extra in (0, 10, 20, 30, 40, 46.66, 60, 82.62, 100):
        e = p_mech / (p_mech + known + extra)
        rows.append({
            "p_pm_plus_p_stray_w": extra,
            "p_loss_total_w": round(known + extra, 3),
            "eta_pct": round(100.0 * e, 4),
            "verdict": _verdict(e),
        })
    res["p_extra_sensitivity"] = {
        "note": "与修前 e8_fea.json 同口径：P_pm/P_stray 未计入时的效率边界",
        "p_mech_w": p_mech,
        "known_loss_w": round(known, 4),
        "rows": rows,
    }
    res["unmodelled"] = pre["unmodelled"]  # 同口径继承，不编造新结论
    res["assumption"] = (
        "待验证：JFE 35JN270 库曲线替代 M270-35A（同修前）；"
        "铁损参与场反作用后 T_avg 与修前差异为单变量 y_pad 所致"
    )

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    pre_eta = pre["eta_pct"]
    print("T_avg      = %.5f N·m (pre %.5f)" %
          (res["torque"]["t_avg_nm"], pre["torque"]["t_avg_nm"]))
    print("P_cu       = %.4f W (pre %.4f)" %
          (res["losses_w"]["P_cu"], pre["losses_w"]["P_cu"]))
    print("P_fe       = %.4f W (pre %.4f)" %
          (res["losses_w"]["P_fe"], pre["losses_w"]["P_fe"]))
    print("eta        = %.4f %% (pre %.4f %%, delta %+.4f pt) -> %s" %
          (res["eta_pct"], pre_eta, res["eta_pct"] - pre_eta,
           res["criterion"]["verdict"]))
    print("out        = %s" % OUT_JSON)
    return 0


def do_plot() -> int:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tq = read_series(os.path.join(CSVDIR, "tq_load.csv"))
    cu = read_series(os.path.join(CSVDIR, "stranded_loss.csv"))
    fe_s = read_series(os.path.join(CSVDIR, "core_loss_stator.csv"))
    fe_r = read_series(os.path.join(CSVDIR, "core_loss_rotor.csv"))
    if not tq["x"]:
        raise RuntimeError("转矩 CSV 缺失，拒绝出图：%s" % CSVDIR)

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    ax = axes[0]
    ax.plot(tq["x"], tq["y"], lw=1.4, color="#1f77b4")
    ax.set_xlabel("时间 t / ms")
    ax.set_ylabel("转矩 T / %s" % (tq["y_unit"] or "N·m"))
    ax.set_title("E13 修后几何 401 点转矩（y_pad=0.1248）")
    ax.grid(alpha=0.3)

    ax = axes[1]
    if cu["x"]:
        ax.plot(cu["x"], cu["y"], lw=1.2, label="P_cu (StrandedLoss)")
    if fe_s["x"]:
        ax.plot(fe_s["x"], fe_s["y"], lw=1.2, label="P_fe StatorOuter")
    if fe_r["x"]:
        ax.plot(fe_r["x"], fe_r["y"], lw=1.2, label="P_fe RotorOuter")
    ax.set_xlabel("时间 t / ms")
    ax.set_ylabel("损耗 P / W")
    ax.set_title("修后几何分项损耗（末周期均值）")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    fig.tight_layout()
    os.makedirs(FIG_DIR, exist_ok=True)
    path = os.path.join(FIG_DIR, "e8_post_b1_torque_loss.png")
    fig.savefig(path, dpi=180)
    print("figure = %s" % path)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E13 修后效率复算与出图")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--post", action="store_true")
    g.add_argument("--plot", action="store_true")
    args = ap.parse_args(argv)
    return do_post() if args.post else do_plot()


if __name__ == "__main__":
    raise SystemExit(main())
