#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E14 回归：6 份 401 点 CSV 逐条校验 + 效率独立复算 + dpi180 曲线存档。

用法：
    python e14_regression_check.py

判据（BACKLOG §8 E14）：
    1. 6 份 CSV 各 ≥400 数据行，表头表达式与 run_motor.FULL_LOSS_EXPORTS 逐字一致；
    2. 用 12-06 E13 实测 CSV 独立重算 η 仍为 94.9265 %（不得因模板改动漂移）；
    3. 出 2026-12-07 转矩 + 5 项损耗图（dpi180，SI 单位标注）。

本脚本不跑 AEDT，不覆盖 e8_post_b1_pad1248.json，不改判据。
"""
from __future__ import annotations

import json
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "projects", "e8e6"))

from e8_loss_analysis import build_result, read_series  # noqa: E402
import run_motor  # noqa: E402

CSVDIR = "D:/ANSYS_Run/csv_e8_post_b1_pad1248"
REF_JSON = os.path.join(_ROOT, "projects", "results", "e8e6",
                        "e8_post_b1_pad1248.json")
OUT_JSON = os.path.join(_ROOT, "projects", "results", "e8e6",
                        "e14_regression_2026-12-07.json")
FIG_PATH = os.path.join(_ROOT, "projects", "results", "figures",
                        "2026-12-07", "e14_full_loss_regression.png")
EXPECTED_ETA = 94.9265

_UNIT_TO_W = {"W": 1.0, "fW": 1e-15, "mW": 1e-3, "kW": 1e3}


def _data_rows(path: str) -> int:
    """按 E14 solve 模板同口径数行：跳过空行与引号开头表头。"""
    n = 0
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            s = ln.strip()
            if not s or s.startswith('"'):
                continue
            try:
                float(s.split(",")[0].strip().strip('"'))
                n += 1
            except ValueError:
                pass
    return n


def _header_expr(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().strip()
    parts = head.split(",")
    if len(parts) < 2:
        return ""
    return parts[1].strip().strip('"').split(" [")[0]


def csv_checks() -> list[dict]:
    checks = []
    for _name, expr, fname in run_motor.FULL_LOSS_EXPORTS:
        path = os.path.join(CSVDIR, fname)
        rows = _data_rows(path) if os.path.isfile(path) else -1
        header = _header_expr(path) if os.path.isfile(path) else ""
        checks.append({
            "file": fname,
            "expression": expr,
            "header_expression": header,
            "data_rows": rows,
            "min_rows": run_motor.MIN_EXPORT_ROWS,
            "status": ("PASS" if rows >= run_motor.MIN_EXPORT_ROWS
                       and header == expr else "FAIL"),
        })
    return checks


def plot(checks: list[dict]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tq = read_series(os.path.join(CSVDIR, "tq_load.csv"))
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))

    ax = axes[0]
    ax.plot(tq["x"], tq["y"], lw=1.4, color="#1f77b4")
    ax.set_xlabel("时间 t / ms")
    ax.set_ylabel("转矩 T / %s" % (tq["y_unit"] or "N·m"))
    ax.set_title("E14 回归：401 点转矩（单片无斜槽）")
    ax.grid(alpha=0.3)

    ax = axes[1]
    labels = (
        ("stranded_loss.csv", "P_cu StrandedLoss", "#d62728"),
        ("core_loss_total.csv", "P_fe CoreLoss 合计", "#2ca02c"),
        ("core_loss_stator.csv", "P_fe StatorOuter", "#9467bd"),
        ("core_loss_rotor.csv", "P_fe RotorOuter", "#8c564b"),
        ("solid_loss.csv", "P_pm SolidLoss (fW→W)", "#7f7f7f"),
    )
    for fname, label, color in labels:
        s = read_series(os.path.join(CSVDIR, fname))
        if not s["x"]:
            continue
        scale = _UNIT_TO_W.get((s["y_unit"] or "W").strip(), 1.0)
        ax.plot(s["x"], [v * scale for v in s["y"]], lw=1.2,
                color=color, label=label)
    ax.set_xlabel("时间 t / ms")
    ax.set_ylabel("损耗 P / W")
    ax.set_title("E14 回归：一次求解的 5 项损耗")
    ax.legend(fontsize=7.5, loc="upper right")
    ax.grid(alpha=0.3)

    fig.tight_layout()
    os.makedirs(os.path.dirname(FIG_PATH), exist_ok=True)
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main() -> int:
    checks = csv_checks()
    bad = [c for c in checks if c["status"] != "PASS"]
    res = build_result(CSVDIR, solve_seconds=None,
                       coreloss_objects=["StatorOuter", "RotorOuter"], window=200)
    with open(REF_JSON, encoding="utf-8") as fh:
        ref = json.load(fh)
    eta = round(res["eta_pct"], 4)
    eta_ok = abs(eta - EXPECTED_ETA) < 5e-5
    plot(checks)

    payload = {
        "date": "2026-12-07",
        "task": "E14 solve 模板全损耗导出回归",
        "template": {
            "source": "run_motor.build_full_loss_solve_script",
            "report_category": "Transient",
            "min_rows": run_motor.MIN_EXPORT_ROWS,
            "coreloss_prerequisite": "BoundarySetup.SetCoreLoss(['StatorOuter','RotorOuter'], True)",
            "no_standard_fallback": True,
        },
        "csv_checks": checks,
        "overall_csv_status": "PASS" if not bad else "FAIL",
        "recompute": {
            "t_avg_nm": res["torque"]["t_avg_nm"],
            "P_cu_w": res["losses_w"]["P_cu"],
            "P_fe_w": res["losses_w"]["P_fe"],
            "eta_pct": eta,
            "expected_eta_pct": EXPECTED_ETA,
            "status": "PASS" if eta_ok else "FAIL",
        },
        "reference_json": REF_JSON,
        "reference_eta_pct": ref["eta_pct"],
        "figure": FIG_PATH,
        "verdict": ("PASS" if not bad and eta_ok else "FAIL"),
        "scope": "单片无斜槽 E13 修后几何；与三片斜槽 0.75 冻结基线不可直接比较",
        "note": "本脚本只复用 12-06 已求解 CSV，未跑 AEDT、未改判据、未覆盖 e8_post_b1_pad1248.json",
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    for c in checks:
        print("  [%s] %-22s %-24s rows=%d" %
              (c["status"], c["file"], c["expression"], c["data_rows"]))
    print("eta = %.4f %% (expected %.4f) -> %s" %
          (eta, EXPECTED_ETA, payload["recompute"]["status"]))
    print("verdict = %s" % payload["verdict"])
    print("figure  = %s" % FIG_PATH)
    print("json    = %s" % OUT_JSON)
    return 0 if payload["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
