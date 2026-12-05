#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SPM 8p48s M4 斜槽 0.75 三片起动转矩曲线（稳态口径 + 电流软启动）。

与既有资产的关系
----------------
* 电流软启动、求解脚本、摘要函数：复用 `ipm_m4_start.py`（已真机验证的 0→25 曲线）。
* 三片几何/相位补偿：复用 `ipm_skew_slices.slice_angles`（机械角 [-2.8125, 0, +2.8125]°，
  电流相位补 Δ_mech × 极对数 4 = [-11.25, 0, +11.25]°电角），与 M3 斜槽 0.75
  冻结 baseline（T_avg 25.1466 N·m / 峰峰 3.2266 %）同一口径。
* 几何取 A 方案 t065c8 达标点：core_od=90.35 / t_pm=0.65 / 极弧 0.90 / cps=8 / Imax=13.978 A。
* 稳态段（t>20 ms）三片逐点平均的 T_avg 必须与 M3 斜槽 baseline 对照，不相等即报差异。

三条已证否路线禁止重试（docs/DEMO_CASE_M4_TORQUE.md §2）：
① 机械瞬态 + 固定 100 Hz 开环（转子起不来）；② Moving1.Position 位置反馈（不进表达式）；
③ 为压振荡改 J。本脚本只走稳态 + 软启动。

时间预算：3 片 × 401 点（0.2 s / 0.5 ms），单片历史 1217.2 s，合计约 60 分钟；
AEDT 单实例串行，禁止并发。时间口径：CSV 第一列 ms，本脚本所有时间在证据中显式标 ms。

用法（仓库根目录执行）：
    python spm_m4_skew_start.py --run          # 生成 3 组脚本 + 串行求解 + 后处理 + 出图
    python spm_m4_skew_start.py --post         # 只对已有 CSV 后处理、出图（不跑 FEA）
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
for _p in (ROOT / "projects" / "IPM_8p48s",
           ROOT / "projects" / "25Nm_PMSM", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ipm_m3_load  # noqa: E402
import ipm_m4_start  # noqa: E402
import ipm_skew_slices  # noqa: E402
import spm_build  # noqa: E402

AEDT = ipm_m4_start.AEDT
RUN_DIR = Path(ipm_m4_start.RUN_DIR)
RESULTS = ROOT / "projects" / "results" / "ipm8p48s"
FIGURES = ROOT / "projects" / "results" / "figures"
POLE_PAIRS = 4
N_SLICES = 3
F_ELEC = ipm_m4_start.F_ELEC
BASE_ABS_DEG = ipm_m3_load.BEMF_OFFSET_DEG

# 冻结达标基线（A 方案 t065c8 斜槽 0.75），仅用于对照，不参与求解
BASELINE_T_AVG = 25.1466
BASELINE_PP_PCT = 3.2266


def make_slices(args) -> list[dict]:
    """生成 3 片建模/求解脚本（IronPython 2.7 语法由既有生成器保证）。"""
    cfg = replace(spm_build.SPMConfig(), spm_core_od=args.core_od,
                  pm_pole_arc=args.pole_arc, conductors_per_slot=args.cps)
    snap = spm_build.spm_snapshot(cfg)
    angles = ipm_skew_slices.slice_angles(args.skew)
    slices = []
    for i, ang in enumerate(angles):
        phi_abs = BASE_ABS_DEG + args.phi + ang * POLE_PAIRS
        currents = ipm_m4_start.compute_currents_fixed(
            args.imax, phi_abs, F_ELEC, t_soft=args.soft_start)
        tag = "%s_s%d" % (args.case, i)
        aedt_out = str(RUN_DIR / ("SPM_8p48s_M4_%s.aedt" % tag))
        build_py = str(RUN_DIR / ("spm_m4_build_%s.py" % tag))
        solve_py = str(RUN_DIR / ("spm_m4_solve_%s.py" % tag))
        build_log = str(RUN_DIR / ("spm_m4_build_%s.log" % tag))
        solve_log = str(RUN_DIR / ("spm_m4_solve_%s.log" % tag))
        csvdir = str(RUN_DIR / ("csv_spm_m4_%s" % tag))

        text = spm_build.build_script(
            cfg, aedt_out, currents=currents, case_tag="M4_SPM_" + tag,
            stop_time=args.stop, time_step=args.dt, log_path=build_log)
        # M4 只要转矩/转速/位置，SaveFields=None 省 IO（与 spm_m4_start.py 同）
        text = text.replace('"SaveFieldsType:=", "Every N Steps"',
                            '"SaveFieldsType:=", "None"')
        compile(text, build_py, "exec")
        Path(build_py).write_text(text, encoding="utf-8")

        solve_text = ipm_m4_start.build_solve_script(aedt_out, csvdir, solve_log)
        compile(solve_text, solve_py, "exec")
        Path(solve_py).write_text(solve_text, encoding="utf-8")

        slices.append(dict(idx=i, angle_deg=round(ang, 6), phi_abs_deg=round(phi_abs, 6),
                           build_py=build_py, solve_py=solve_py, aedt=aedt_out,
                           csvdir=csvdir, build_log=build_log, solve_log=solve_log,
                           currents=currents))
    return slices, snap


def pointwise_mean(waves: list[list[tuple[float, float]]]) -> list[tuple[float, float]]:
    """按时间列逐点对齐后平均（与 M3 斜槽相位补偿口径一致）。"""
    n = min(len(w) for w in waves)
    ref = [round(t, 6) for t, _ in waves[0][:n]]
    for w in waves[1:]:
        if [round(t, 6) for t, _ in w[:n]] != ref:
            raise ValueError("三片时间轴未逐点对齐，不能逐点平均")
    return [(waves[0][i][0], sum(w[i][1] for w in waves) / N_SLICES)
            for i in range(n)]


def plot_start(waves: list[list[tuple[float, float]]], avg: list[tuple[float, float]],
               summary: dict, out: Path, label: str) -> None:
    """双面板：0–200 ms 全景 + 0–30 ms 起动段放大，dpi180，SI 单位。"""
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7.2), dpi=180)
    colors = ["#1f77b4", "#2ca02c", "#ff7f0e"]
    for i, w in enumerate(waves):
        ax1.plot([t for t, _ in w], [v for _, v in w], lw=0.6, alpha=0.4,
                 color=colors[i], label="切片 s%d (%+.4f°)" % (i, (-2.8125 if i == 0 else 0 if i == 1 else 2.8125)))
        ax2.plot([t for t, _ in w if t <= 30], [v for t, v in w if t <= 30],
                 lw=0.7, alpha=0.45, color=colors[i])
    ax1.plot([t for t, _ in avg], [v for _, v in avg], lw=2.0, color="#d62728",
             label="三片逐点平均")
    ax2.plot([t for t, _ in avg if t <= 30], [v for t, v in avg if t <= 30],
             lw=2.2, color="#d62728", label="三片逐点平均")
    ax1.axhline(summary["y_ss_nm"], color="#7f7f7f", ls="--", lw=1.0,
                label="稳态 T_avg=%.4f N·m" % summary["y_ss_nm"])
    ax1.axhline(22.5, color="#999999", ls=":", lw=1.0, label="22.5 N·m 下限")
    ax1.axhline(27.5, color="#999999", ls=":", lw=1.0, label="27.5 N·m 上限")
    ax1.set_title(label)
    ax1.set_ylabel("电磁转矩 T / N·m")
    ax1.set_xlabel("时间 t / ms（0–200 ms，401 点，步长 0.5 ms）")
    ax1.grid(alpha=0.25)
    ax1.legend(loc="upper right", fontsize=8, framealpha=0.9)
    ax2.axhline(summary["y_ss_nm"], color="#7f7f7f", ls="--", lw=1.0)
    ax2.axvline(summary["t_settle_ms"], color="#d62728", ls=":", lw=1.0,
                label="t_settle=%.1f ms" % summary["t_settle_ms"])
    ax2.set_title("起动段放大（0–30 ms）：0 → %.4f N·m" % summary["y_ss_nm"])
    ax2.set_ylabel("电磁转矩 T / N·m")
    ax2.set_xlabel("时间 t / ms")
    ax2.grid(alpha=0.25)
    ax2.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default="spm_t065c8_skew075_start")
    ap.add_argument("--core-od", type=float, default=90.35)
    ap.add_argument("--pole-arc", type=float, default=0.90)
    ap.add_argument("--cps", type=int, default=8)
    ap.add_argument("--imax", type=float, default=13.978)
    ap.add_argument("--phi", type=float, default=0.0)
    ap.add_argument("--skew", type=float, default=0.75)
    ap.add_argument("--soft-start", type=float, default=0.02, dest="soft_start")
    ap.add_argument("--stop", default="0.2s")
    ap.add_argument("--dt", default="0.0005s")
    ap.add_argument("--run", action="store_true", help="生成脚本并串行跑 AEDT 三片")
    ap.add_argument("--post", action="store_true", help="只对已有 CSV 后处理")
    args = ap.parse_args(argv)

    slices, snap = make_slices(args)
    print("SPM M4 斜槽 %.2f 起动曲线：core_od=%.3f t_pm=%.4f cps=%d Imax=%.3f A T_soft=%.3f s"
          % (args.skew, args.core_od, snap["pm_t"], args.cps, args.imax, args.soft_start))
    for s in slices:
        print("  s%d 机械角=%+7.4f° 电角=%+7.4f° build=%s" %
              (s["idx"], s["angle_deg"], s["phi_abs_deg"], s["build_py"]))

    if args.run:
        for s in slices:
            for key, label in (("build_py", "BUILD"), ("solve_py", "SOLVE")):
                cmd = [AEDT, "-RunScriptAndExit", s[key]]
                print("s%d %s: %s" % (s["idx"], label, " ".join(cmd)))
                rc = subprocess.call(cmd)
                print("s%d %s rc=%d" % (s["idx"], label, rc))
                if rc != 0:
                    print("ABORT: s%d %s rc=%d" % (s["idx"], label, rc))
                    return rc

    if not (args.run or args.post):
        print("仅生成脚本；加 --run 求解，加 --post 后处理。")
        return 0

    waves = []
    for s in slices:
        p = Path(s["csvdir"]) / "tq_start.csv"
        rows = ipm_m4_start.read_csv(str(p))
        if len(rows) != 401:
            raise FileNotFoundError("%s 不足 401 点（实际 %d），不凑数" % (p, len(rows)))
        waves.append(rows)
        s["points"] = len(rows)
    avg = pointwise_mean(waves)
    summ = ipm_m4_start.summarize(avg)
    if summ["status"] != "OK":
        raise RuntimeError("摘要生成失败: %s" % summ)

    # 稳态窗：末 80 点（t=121–200 ms）逐点峰峰；与 M3 斜槽 baseline 对照
    tail = [v for _, v in avg[-80:]]
    ss_tavg = sum(tail) / len(tail)
    ss_pp = max(tail) - min(tail)
    ss_pp_pct = ss_pp / ss_tavg * 100.0
    summary = dict(
        status=summ["status"], n=summ["n"],
        y_start_nm=round(summ["y_start"], 6),
        y_peak_nm=round(summ["y_peak"], 4),
        t_peak_ms=round(summ["t_peak_s"], 3),
        y_min_nm=round(summ["y_min"], 6),
        y_ss_nm=round(summ["y_ss"], 4),
        t_settle_ms=round(summ["t_settle_s"], 3),
        ss_window_tavg_nm=round(ss_tavg, 4),
        ss_window_pp_nm=round(ss_pp, 4),
        ss_window_pp_pct=round(ss_pp_pct, 4),
    )

    criteria = {
        "start_near_zero": abs(summary["y_start_nm"]) <= 0.05,
        "t_avg_in_band": 22.5 <= summary["y_ss_nm"] <= 27.5,
        "settle_at_soft_start": 15.0 <= summary["t_settle_ms"] <= 30.0,
        "ss_pp_le_10pct": summary["ss_window_pp_pct"] <= 10.0,
    }
    delta = round(abs(ss_tavg - BASELINE_T_AVG), 4)
    criteria["matches_frozen_baseline"] = delta <= 0.5

    day = __import__("datetime").date.today().isoformat()
    fig_dir = FIGURES / day
    fig_path = fig_dir / ("m4_skew_start_%s.png" % args.case)
    label = ("SPM A 方案 8p48s 斜槽 0.75 起动（3 片相位补偿）— %s / %.3f A / T_soft %.0f ms"
             % (args.case, args.imax, args.soft_start * 1000))
    plot_start(waves, avg, summary, fig_path, label)

    out = dict(
        case=args.case, stage="SPM M4 斜槽 0.75 起动转矩曲线（稳态口径 + 电流软启动）",
        topology="SPM_8p48s_surface_pm_parallel_mag",
        method="3-slice FEA, phase-compensated pointwise average, soft-start current",
        geometry=dict(core_od=args.core_od, pm_t_mm=round(snap["pm_t"], 4),
                      pole_arc=args.pole_arc, airgap=round(snap["airgap"], 4),
                      cps=args.cps, turns_per_phase=8 * 2 * args.cps,
                      skew_slot=args.skew),
        excitation=dict(imax_A=args.imax, base_abs_deg=BASE_ABS_DEG + args.phi,
                        phase_abs_deg=[s["phi_abs_deg"] for s in slices],
                        rotor_init_deg_mech=[s["angle_deg"] for s in slices],
                        f_hz=F_ELEC, soft_start_s=args.soft_start,
                        mode="steady_soft_start", sign=-1),
        motion=dict(consider_mechanical_transient=False, rpm=1500,
                    note="恒转速 1500 rpm；转速非 0→1500，本曲线描述电流环建立导致的转矩 0→25"),
        timing=dict(stop_time=args.stop, time_step=args.dt, n_points=401,
                    time_unit="ms", save_fields_type="None"),
        slices=[dict(idx=s["idx"], angle_deg=s["angle_deg"], csvdir=s["csvdir"],
                     aedt=s["aedt"], points=s["points"]) for s in slices],
        torque=summary, criteria=criteria,
        baseline_crosscheck=dict(case="spm_t065c8_skew075_ascheme",
                                 t_avg_nm=BASELINE_T_AVG, pp_pct=BASELINE_PP_PCT,
                                 delta_t_avg_nm=delta, note="稳态窗逐点平均对照，非重新求解 M3"),
        figure=str(fig_path.relative_to(ROOT)).replace("\\", "/"),
        assumption="待验证：电流环上升时间 20 ms 取伺服驱动器典型值；"
                   "稳态窗与 M3 baseline 对照只验证同一设计点，不替代 401 点 M3 复算",
    )
    RESULTS.mkdir(parents=True, exist_ok=True)
    jpath = RESULTS / ("m4_skew_start_%s.json" % args.case)
    jpath.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    print("=" * 70)
    for k, v in criteria.items():
        print("  [%s] %s" % ("PASS" if v else "FAIL", k))
    print("  T_start=%.6f N·m  T_ss=%.4f N·m  t_settle=%.1f ms  稳态峰峰=%.4f%%"
          % (summary["y_start_nm"], summary["y_ss_nm"], summary["t_settle_ms"],
             summary["ss_window_pp_pct"]))
    print("  baseline delta T_avg=%.4f N·m" % delta)
    print("  ✔ %s" % jpath)
    print("  ✔ %s" % fig_path)
    return 0 if all(criteria.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
