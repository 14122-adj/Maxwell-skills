#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E8 效率 FEA 损耗分析 —— 从 Maxwell 导出 CSV 算四项损耗与效率。

与项目既有口径一致（`projects/IPM_8p48s/ipm_skew_slices.py`）：
401 点 = 2 个电周期，**末电周期 200 点**取均值，不混用全样本。

损耗分项：
    P_cu    = StrandedLoss（三相绕组铜耗，设计级合计）
    P_fe    = CoreLoss(StatorOuter) + CoreLoss(RotorOuter)
    P_pm    = SolidLoss（磁钢/实体导体涡流）
    P_stray = 0（未单独建模，如实记 0 并注明）

单位：Maxwell 导出表头带单位（W / mW / fW 等），本模块按表头换算，不假定 W。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
sys.path.insert(0, _HERE)

from e8e6_bridge import E8E6Bridge  # noqa: E402

# 电频率 100 Hz / 4 对极 ⇒ 机械 25 Hz。与 spm_m3_load_t065c8.json 的
# excitation.frequency_hz=100、p_mech_w=3926.99（=25 N·m × ω）一致。
F_ELEC_HZ = 100.0
POLE_PAIRS = 4
OMEGA_MECH = 2.0 * math.pi * (F_ELEC_HZ / POLE_PAIRS)

WINDOW_POINTS = 200  # 末电周期

_UNIT_SCALE = {
    "W": 1.0, "mW": 1e-3, "uW": 1e-6, "nW": 1e-9, "pW": 1e-12,
    "fW": 1e-15, "kW": 1e3, "MW": 1e6, "": 1.0,
}


def _parse_header(line: str) -> tuple[str, str]:
    """从 ``"Time [ms]","CoreLoss [W]"`` 取 (x单位, y单位)。"""
    parts = [p.strip().strip('"') for p in line.strip().split(",")]
    units = []
    for p in parts[:2]:
        u = ""
        if "[" in p and "]" in p:
            u = p[p.index("[") + 1:p.rindex("]")].strip()
        units.append(u)
    while len(units) < 2:
        units.append("")
    return units[0], units[1]


def read_series(path: str) -> dict:
    """读两列 CSV，返回 {'x': [...], 'y': [...], 'x_unit', 'y_unit'}。"""
    if not os.path.isfile(path):
        return {"x": [], "y": [], "x_unit": "", "y_unit": "", "missing": True}
    xs, ys = [], []
    x_unit, y_unit = "", ""
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for raw in f:
            s = raw.strip()
            if not s:
                continue
            if s.startswith('"') and "[" in s:
                x_unit, y_unit = _parse_header(s)
                continue
            cells = s.split(",")
            if len(cells) < 2:
                continue
            try:
                x = float(cells[0].strip().strip('"'))
                y = float(cells[1].strip().strip('"'))
            except ValueError:
                continue
            xs.append(x)
            ys.append(y)
    return {"x": xs, "y": ys, "x_unit": x_unit, "y_unit": y_unit, "missing": False}


def time_average(path: str, window: int = WINDOW_POINTS) -> dict:
    """末 window 点均值，按表头单位换算到 SI。"""
    d = read_series(path)
    if d["missing"] or not d["y"]:
        return {"path": path, "n_points": 0, "mean": None, "unit": None,
                "missing": True}
    y = d["y"]
    tail = y[-window:] if len(y) >= window else y
    unit = d["y_unit"]
    scale = _UNIT_SCALE.get(unit, 1.0)
    mean_raw = sum(tail) / len(tail)
    return {
        "path": path,
        "n_points": len(y),
        "n_window": len(tail),
        "y_unit": unit,
        "mean_in_header_unit": mean_raw,
        "mean": mean_raw * scale,
        "min": min(tail) * scale,
        "max": max(tail) * scale,
    }


def analyse(csvdir: str, window: int = WINDOW_POINTS) -> dict:
    files = {
        "torque": "tq_load.csv",
        "p_cu": "stranded_loss.csv",
        "p_pm": "solid_loss.csv",
        "p_fe_total_designlevel": "core_loss_total.csv",
        "p_fe_stator": "core_loss_stator.csv",
        "p_fe_rotor": "core_loss_rotor.csv",
    }
    out = {}
    for key, fname in files.items():
        out[key] = time_average(os.path.join(csvdir, fname), window)
    return out


def build_result(csvdir: str, solve_seconds: float | None = None,
                 coreloss_objects: list[str] | None = None,
                 window: int = WINDOW_POINTS) -> dict:
    raw = analyse(csvdir, window)
    tq = raw["torque"]
    if tq["mean"] is None:
        raise RuntimeError("转矩 CSV 缺失，无法算效率：%s" % tq["path"])
    # 转矩单位换算（N·m / uN·m / mN·m）
    tq_unit = tq.get("y_unit") or ""
    tq_scale = {"N·m": 1.0, "NewtonMeter": 1.0, "N m": 1.0, "mN·m": 1e-3,
                "uN·m": 1e-6, "nN·m": 1e-9}.get(tq_unit, 1.0)
    t_avg = tq["mean"] * tq_scale

    def _get(key: str) -> float | None:
        v = raw[key]["mean"]
        return None if v is None else float(v)

    p_cu = _get("p_cu")
    p_pm = _get("p_pm")
    p_fe_s = _get("p_fe_stator")
    p_fe_r = _get("p_fe_rotor")
    p_fe_design = _get("p_fe_total_designlevel")

    if p_fe_s is None or p_fe_r is None:
        # 分对象导出失败时退化为设计级合计，并如实标注
        p_fe = p_fe_design
        fe_split = "UNAVAILABLE"
    else:
        p_fe = p_fe_s + p_fe_r
        fe_split = "PER_OBJECT"

    for name, v in (("P_cu", p_cu), ("P_fe", p_fe), ("P_pm", p_pm)):
        if v is None:
            raise RuntimeError("损耗 %s 未取到，拒绝用经验值填充" % name)

    p_stray = 0.0
    p_mech = t_avg * OMEGA_MECH
    # 注意：compute_efficiency 对 losses_w 全量求和，因此这里只允许放互斥的
    # 分项。铁损按对象拆分（P_fe_stator / P_fe_rotor）单独留档，**不得**与
    # 合计 P_fe 同时进 losses_w，否则铁损双计（2026-12-03 首版踩到，η 被压
    # 低 1.16 pt）。
    losses = {
        "P_cu": p_cu,
        "P_fe": p_fe,
        "P_pm": p_pm,
        "P_stray": p_stray,
    }
    fe_split_w = {
        "P_fe_stator": p_fe_s if p_fe_s is not None else 0.0,
        "P_fe_rotor": p_fe_r if p_fe_r is not None else 0.0,
    }
    eta = E8E6Bridge(dry_run=False).compute_efficiency(
        p_mech_w=p_mech, losses_w=losses, source="FEA",
    )
    total_loss = sum(losses.values())
    pct = {k: round(100.0 * v / total_loss, 3) if total_loss else None
           for k, v in losses.items() if v}

    return {
        "case": "e8_coreloss_t65c8",
        "topology": "SPM_8p48s_surface_pm_parallel_mag",
        "geometry": {
            "scheme": "A",
            "core_od_mm": 90.35,
            "pm_t_mm": 0.65,
            "conductors_per_slot": 8,
            "turns_per_phase": 128,
            "pole_pairs": POLE_PAIRS,
            "slice": "s1 (center, no skew offset) of skew075 3-slice split",
        },
        "coreloss_objects": coreloss_objects or ["StatorOuter", "RotorOuter"],
        "coreloss_flags": {
            "model": "CoreLossMultiCurveData (curve mode, 9 frequencies)",
            "curve_source_material": "JFE_Steel_35JN270",
            "library_file": "D:/Program Files/AnsysEM/AnsysEM21.1/Win64/syslib/JFE_Steel.amat",
            "unit": "w_per_kg",
            "has_100hz": True,
            "consider_core_loss_effect_on_field": True,
        },
        "solve": {
            "setup": "Setup1",
            "stop_time_s": 0.02,
            "time_step_s": 5e-05,
            "n_points": 401,
            "window_points": window,
            "window_note": "末电周期 200 点（2 电周期/401 点）",
            "solve_seconds": solve_seconds,
        },
        "torque": {
            "t_avg_nm": round(t_avg, 5),
            "y_unit_header": tq_unit,
            "min_nm": round(tq["min"] * tq_scale, 5),
            "max_nm": round(tq["max"] * tq_scale, 5),
            "n_points": tq["n_points"],
        },
        "p_mech_w": round(p_mech, 4),
        "omega_mech_rad_s": round(OMEGA_MECH, 6),
        "losses_w": {k: round(v, 5) for k, v in losses.items()},
        "p_fe_split_w": {k: round(v, 5) for k, v in fe_split_w.items()},
        "loss_share_pct": pct,
        "fe_split": fe_split,
        "fe_designlevel_crosscheck_w": (
            None if p_fe_design is None else round(p_fe_design, 5)
        ),
        "fe_split_delta_w": (
            None if p_fe_design is None else round(p_fe - p_fe_design, 5)
        ),
        "efficiency": eta,
        "eta_pct": round(100.0 * eta["efficiency"], 4),
        "csv_dir": csvdir.replace("\\", "/"),
        "csv_files": {
            "torque": raw["torque"]["path"].replace("\\", "/"),
            "p_cu": raw["p_cu"]["path"].replace("\\", "/"),
            "p_pm": raw["p_pm"]["path"].replace("\\", "/"),
            "p_fe_stator": raw["p_fe_stator"]["path"].replace("\\", "/"),
            "p_fe_rotor": raw["p_fe_rotor"]["path"].replace("\\", "/"),
            "p_fe_total_designlevel": raw["p_fe_total_designlevel"]["path"].replace("\\", "/"),
        },
        "source": "FEA",
        "assumption": (
            "待验证：以 JFE 35JN270 库曲线替代 M270-35A，需 Epstein 方圈实测确认"
        ),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E8 效率 FEA 损耗分析")
    ap.add_argument("--csvdir", default="D:/ANSYS_Run/csv_e8_coreloss_t65c8")
    ap.add_argument("--out",
                    default=os.path.join(_ROOT, "projects", "results", "e8e6",
                                         "e8_fea.json"))
    ap.add_argument("--solve-seconds", type=float, default=None)
    ap.add_argument("--window", type=int, default=WINDOW_POINTS)
    ap.add_argument("--objects", default="StatorOuter,RotorOuter")
    args = ap.parse_args(argv)

    res = build_result(args.csvdir, args.solve_seconds,
                       [s for s in args.objects.split(",") if s], args.window)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    print("T_avg      = %.5f N·m" % res["torque"]["t_avg_nm"])
    print("P_mech     = %.3f W" % res["p_mech_w"])
    for k in ("P_cu", "P_fe", "P_pm", "P_stray"):
        print("%-10s = %9.4f W  (%s%%)" % (k, res["losses_w"][k],
                                           res["loss_share_pct"].get(k)))
    print("P_loss_tot = %.4f W" % sum(res["losses_w"].values()))
    print("eta        = %.4f %%  -> %s" % (res["eta_pct"], res["efficiency"]["verdict"]))
    print("out        = %s" % args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
