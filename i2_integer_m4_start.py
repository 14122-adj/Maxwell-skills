#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E59 I2 全整直径设计点 M4 — 稳态 1500 rpm + 电流软启动：转矩 0→25 N·m 曲线（401 点）。

设计点 = E59（2026-12-26 五项空载判据全 PASS，`i2_integer_noload_check_2026-12-26.json`）：
  stator_od=150 / stator_id=94 / airgap=1.0 / rotor_od=92 / spm_core_od=89 /
  t_pm=1.5 / cps=7 / arc=0.83；
  capsule 槽：Bs0=1.0, Hs0=0.5, Bs1=1.0, Hs1=1.0, Bs2=3.0, Rs=1.50, Hs2=16.0,
  r_step=48.5, yoke_min=12.0；扁线双边 12.52 × 1.0752 mm（x∈[48.75, 61.27]）。

为什么不走机械瞬态
------------------
沿用已固化正解（docs/DEMO_CASE_M4_TORQUE.md §3）：PMSM 无阻尼笼，固定 100 Hz 开环
机械瞬态起不来（11-24 真机证否）；Moving1.Position 位置反馈不进电流表达式（证否）。
「转矩 0→25 N·m 后稳定」唯一物理正确口径 = 恒转速 1500 rpm（Consider Mechanical
Transient=False）+ 固定 100 Hz + 电流软启动 min(Time/T_soft, 1)，T_soft=0.02 s
（典型伺服电流环建立时间）。只改建立过程，不改稳态。

口径边界
--------
单片、无斜槽（与历史 M4 稳态 `ipm_m4_start --steady` / `spm_m4_start` 同口径）；
斜槽 0.75 三片负载口径属 E38/E49（步长 0.05 ms 的 M3 稳态），二者不可混比。
本脚本不碰冻结资产（projects/IPM_8p48s/*.py / scripts/*.py），不改判据。

电流定源（非手选）
------------------
Imax 一律调冻结 `ipm_m3_load.imax_from_bemf`，输入取 E59 三片空载真机 BEMF
142.65871460 V（从 E59 证据 JSON 实读）→ 12.993384 A；φ_abs = BEMF_OFFSET_DEG = 90°，
sign = -1。E19 域外推 13.365 A 是解析预测，仅作对照记录、不进 FEA。

用法：
    python i2_integer_m4_start.py --gen     # 生成 M1 建模 + 求解 IronPython（零 AEDT）
    python i2_integer_m4_start.py --build   # 真机 M1（约 40 s，VALIDATE_OK）
    python i2_integer_m4_start.py --solve   # 真机 401 点（约 16–22 min，ANALYZE_OK）
    python i2_integer_m4_start.py --check   # 后处理 + 判据 + dpi180 图 + 证据 JSON（零 AEDT）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import i2_integer_noload as i2  # noqa: E402
import ipm_geom  # noqa: E402
import ipm_m3_load as m3  # noqa: E402
import ipm_m4_start as m4  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIGURES = os.path.join(_HERE, "projects", "results", "figures")

CASE = "i2_integer_m4_steady_soft"
DATE = "2026-12-27"
SOFT_START_S = 0.02
STOP_TIME = "0.2s"
TIME_STEP = "0.0005s"
N_POINTS_EXPECT = 401
F_ELEC = m4.F_ELEC                 # 100 Hz = 4 对极 × 1500 rpm
PHI_ABS = m3.BEMF_OFFSET_DEG       # 90°，与 E21/E38/E49 同一相位口径

E59_JSON = os.path.join(RESULTS, "i2_integer_noload_check_2026-12-26.json")
EVIDENCE_JSON = os.path.join(RESULTS, "i2_integer_m4_steady_soft_%s.json" % DATE)
FIG_PATH = os.path.join(FIGURES, DATE, "i2_integer_m4_steady_soft_401pt.png")

# 参考对照（不同几何，不作为判据）：E49 Top-1 全损耗三片负载 T_avg
E49_T_AVG = 24.9898


def load_bemf_imax() -> tuple[float, float]:
    """从 E59 真机证据 JSON 实读 BEMF，并用冻结 imax_from_bemf 反推 Imax。"""
    with open(E59_JSON, encoding="utf-8") as fh:
        d = json.load(fh)
    bemf = None
    for c in d["checks"]:
        if c["name"].startswith("BEMF"):
            bemf = float(c["value"])
            break
    if bemf is None:
        raise RuntimeError("E59 证据缺 BEMF 判据：%s" % E59_JSON)
    return bemf, m3.imax_from_bemf(bemf)


def paths() -> dict:
    return dict(
        aedt="%s/SPM_8p48s_M4_%s.aedt" % (RUN_DIR, CASE),
        build_py="%s/spm_m4_%s_build.py" % (RUN_DIR, CASE),
        solve_py="%s/spm_m4_%s_solve.py" % (RUN_DIR, CASE),
        build_log="%s/spm_m4_%s_build.log" % (RUN_DIR, CASE),
        solve_log="%s/spm_m4_%s_solve.log" % (RUN_DIR, CASE),
        csvdir="%s/csv_spm_m4_%s" % (RUN_DIR, CASE),
    )


def cfg_i2():
    """I2 定源配置（单片 0°，无斜槽）。"""
    return i2.trial_cfg()


def gen() -> int:
    """生成 M1 建模脚本（I2 几何 + 稳态 1500 rpm + 软启动电流）与求解脚本。"""
    p = paths()
    os.makedirs(RUN_DIR, exist_ok=True)
    bemf, imax = load_bemf_imax()
    cfg = cfg_i2()
    currents = m4.compute_currents_fixed(imax, PHI_ABS, F_ELEC, t_soft=SOFT_START_S)

    orig = ipm_geom.coil_layers
    ipm_geom.coil_layers = i2._i2_coil_layers
    try:
        build_text = spm_build.build_script(
            cfg, p["aedt"], currents=currents,
            case_tag="M4_I2_" + CASE, stop_time=STOP_TIME,
            time_step=TIME_STEP, log_path=p["build_log"])
    finally:
        ipm_geom.coil_layers = orig
    audit = i2._audit_generated_coils(build_text)
    old = '"SaveFieldsType:=", "Every N Steps"'
    if old not in build_text:
        raise RuntimeError("spm_build 模板未找到 SaveFieldsType 字面量，无法关闭场保存")
    build_text = build_text.replace(old, '"SaveFieldsType:=", "None"')
    if '"Consider Mechanical Transient:=", False' not in build_text:
        raise RuntimeError("稳态口径缺失：Consider Mechanical Transient 未固定为 False")
    if '"Angular Velocity:=", "1500rpm"' not in build_text:
        raise RuntimeError("转速未钉死 1500rpm")
    if "min(Time/%.6f,1)" % SOFT_START_S not in build_text:
        raise RuntimeError("软启动因子缺失")
    with open(p["build_py"], "w", encoding="utf-8") as fh:
        fh.write(build_text)
    compile(build_text, p["build_py"], "exec")

    solve_text = m4.build_solve_script(p["aedt"], p["csvdir"], p["solve_log"])
    with open(p["solve_py"], "w", encoding="utf-8") as fh:
        fh.write(solve_text)
    compile(solve_text, p["solve_py"], "exec")

    n_steps = int(round(m4._sec(STOP_TIME) / m4._sec(TIME_STEP)))
    print("I2 M4 稳态+软启动 生成完成（零 AEDT）")
    print("  BEMF(E59 真机)=%.8f V -> Imax=%.6f A (冻结 imax_from_bemf, 非手选)"
          % (bemf, imax))
    print("  φ_abs=%.1f° sign=-1 f=%.1f Hz T_soft=%.3f s" % (PHI_ABS, F_ELEC, SOFT_START_S))
    print("  电流表达式 A: %s" % currents["A"])
    print("  t_pm=%.2f core_od=%.2f airgap=%.2f cps=%d arc=%.2f 槽=%s"
          % (cfg.spm_pm_t, cfg.spm_core_od, cfg.airgap, cfg.conductors_per_slot,
             cfg.pm_pole_arc, cfg.slot_type))
    print("  线圈审计: %d 边 max_err=%.2g mm x∈[%.2f, %.2f]"
          % (audit["n_coils"], audit["max_err_mm"], audit["x_range"][0],
             audit["x_range"][1]))
    print("  时间: %s / %s → %d 步 = %d 点 SaveFieldsType=None"
          % (STOP_TIME, TIME_STEP, n_steps, n_steps + 1))
    print("  build: %s" % p["build_py"])
    print("  solve: %s" % p["solve_py"])
    return 0


def _run(script: str, log: str, label: str) -> int:
    if not os.path.isfile(script):
        print("缺脚本：%s（先 --gen）" % script)
        return 2
    rc = subprocess.call([AEDT, "-RunScriptAndExit", script])
    print("ansysedt %s rc=%d" % (label, rc))
    if os.path.isfile(log):
        with open(log, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
        for ln in lines[-14:]:
            print("  | " + ln)
    return rc


def read_two_col(path: str):
    """读 Maxwell 两列 CSV → (header, rows)；表头行原样保留。"""
    header = ""
    rows = []
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        for ln in fh:
            s = ln.strip()
            if not s:
                continue
            parts = s.replace('"', "").split(",")
            if len(parts) < 2:
                continue
            try:
                rows.append((float(parts[0]), float(parts[1])))
            except ValueError:
                if not header:
                    header = s
    return header, rows


def _unit_scale(header: str, kind: str) -> float:
    """按表头单位换算：时间→ms，转矩→N·m，转速→rpm。"""
    h = header.lower()
    if "[" in header and "]" in header:
        u = header[header.rindex("[") + 1:header.rindex("]")].strip().lower()
    else:
        u = ""
    if kind == "time":
        if u in ("s", "sec"):
            return 1e3
        return 1.0                      # 默认 ms（实测 "Time [ms]"）
    if kind == "torque":
        if u in ("micronewtonmeter", "unewtonmeter", "µn m", "unm"):
            return 1e-6
        if u in ("millinewtonmeter", "mnewtonmeter", "mnm"):
            return 1e-3
        return 1.0
    return 1.0


def analyze_curve(rows_ms, rows_rpm=None) -> dict:
    """独立重算起动曲线摘要（时间列 ms，转矩列 N·m）。"""
    if len(rows_ms) != N_POINTS_EXPECT:
        raise RuntimeError("点数不足 %d（实际 %d），不凑数" %
                           (N_POINTS_EXPECT, len(rows_ms)))
    ts = [t for t, _ in rows_ms]
    ys = [v for _, v in rows_ms]
    if abs(ts[-1] - 200.0) > 1.0:
        raise RuntimeError("时间轴不是 0–200 ms：末点 %s" % ts[-1])
    # 稳态窗：末 80 点（t = 160.5–200 ms，40 ms = 4 个 10 ms 电周期）
    tail = ys[-80:]
    t_tail = ts[-80:]
    t_avg = sum(tail) / len(tail)
    pp = max(tail) - min(tail)
    pp_pct = pp / t_avg * 100.0 if t_avg else float("inf")
    # 起点：t=0 第一点
    t_start = ys[0]
    # 整个平台段（t ≥ T_soft=20 ms）的平均，作交叉核对
    plat = [v for t, v in rows_ms if t >= SOFT_START_S * 1e3 - 1e-9]
    t_avg_plat = sum(plat) / len(plat)
    # t_settle：首次进入并保持在 90–110% × T_avg 带内
    band_lo, band_hi = 0.90 * t_avg, 1.10 * t_avg
    t_settle = None
    for i in range(len(ys)):
        if all(band_lo <= v <= band_hi for v in ys[i:]):
            t_settle = ts[i]
            break
    # 95% 稳态带（ipm_m4_start.summarize 口径尾段）
    y_ss_95 = sum(ys[-80:]) / 80.0
    band95 = abs(y_ss_95) * 0.05 + 1e-9
    t_settle_95 = None
    for i in range(len(ys)):
        if all(abs(v - y_ss_95) <= band95 for v in ys[i:]):
            t_settle_95 = ts[i]
            break
    out = dict(
        n_points=len(ys), t_span_ms=[ts[0], ts[-1]],
        t_start_nm=round(t_start, 6),
        t_peak_nm=round(max(ys), 4), t_peak_ms=round(ts[ys.index(max(ys))], 2),
        t_min_nm=round(min(ys), 6),
        t_avg_nm=round(t_avg, 4),
        t_avg_plateau_nm=round(t_avg_plat, 4),
        plateau_window_ms=[round(t_tail[0], 2), round(t_tail[-1], 2)],
        plateau_n_points=len(tail),
        plateau_pp_nm=round(pp, 4),
        plateau_pp_pct=round(pp_pct, 4),
        t_settle_90pct_ms=round(t_settle, 2) if t_settle is not None else None,
        t_settle_95pct_ms=round(t_settle_95, 2) if t_settle_95 is not None else None,
        overshoot_pct=round((max(ys) - t_avg) / t_avg * 100.0, 4),
    )
    if rows_rpm:
        sp = [v for _, v in rows_rpm]
        out["speed_rpm"] = dict(n=len(sp), mean=round(sum(sp) / len(sp), 4),
                                min=round(min(sp), 4), max=round(max(sp), 4),
                                pp=round(max(sp) - min(sp), 6))
    return out


def plot_curve(rows_ms, summary: dict, out_path: str):
    """dpi180 双面板：0–200 ms 全景 + 0–30 ms 起动段放大，含单位。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    installed = {f.name for f in font_manager.fontManager.ttflist}
    font = next((n for n in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
                             "DejaVu Sans") if n in installed), "DejaVu Sans")
    plt.rcParams["font.sans-serif"] = [font]
    plt.rcParams["axes.unicode_minus"] = False

    ts = [t for t, _ in rows_ms]
    ys = [v for _, v in rows_ms]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7.4), dpi=180)
    ax1.plot(ts, ys, lw=1.4, color="#c0392b", label="电磁转矩 Moving1.Torque")
    ax1.axhline(summary["t_avg_nm"], color="#2c3e50", ls="--", lw=1.0,
                label="平台均值 %.4f N·m（末 80 点）" % summary["t_avg_nm"])
    ax1.axhline(22.5, color="#888888", ls=":", lw=0.9, label="判据下限 22.5 N·m")
    ax1.axhline(27.5, color="#888888", ls=":", lw=0.9, label="判据上限 27.5 N·m")
    ax1.set_xlim(0, 200)
    ax1.set_ylim(0, max(30.0, max(ys) * 1.15))
    ax1.set_xlabel("时间 t / ms（0–200 ms，401 点，步长 0.5 ms）")
    ax1.set_ylabel("电磁转矩 T / N·m")
    ax1.set_title("E59 I2 全整直径设计点 — M4 稳态 1500 rpm + 电流软启动（T_soft = 20 ms）",
                  fontsize=11)
    ax1.grid(alpha=0.25, lw=0.5)
    ax1.legend(loc="lower right", fontsize=8, framealpha=0.9)

    tz = [t for t in ts if t <= 32.0]
    yz = [v for t, v in rows_ms if t <= 32.0]
    ax2.plot(tz, yz, lw=1.6, color="#c0392b")
    ax2.axvline(SOFT_START_S * 1e3, color="#1f77b4", ls="--", lw=1.0,
                label="T_soft = 20 ms")
    if summary.get("t_settle_90pct_ms") is not None:
        ax2.axvline(summary["t_settle_90pct_ms"], color="#27ae60", ls=":", lw=1.1,
                    label="t_settle(±10%%) = %.1f ms" % summary["t_settle_90pct_ms"])
    ax2.axhline(summary["t_avg_nm"], color="#2c3e50", ls="--", lw=1.0)
    ax2.set_xlim(0, 32)
    ax2.set_xlabel("时间 t / ms")
    ax2.set_ylabel("电磁转矩 T / N·m")
    ax2.set_title("起动段放大（0–32 ms）：T(0)=%.5f N·m → 平台 %.4f N·m"
                  % (summary["t_start_nm"], summary["t_avg_nm"]), fontsize=10)
    ax2.grid(alpha=0.25, lw=0.5)
    ax2.legend(loc="lower right", fontsize=8, framealpha=0.9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def check() -> int:
    """读 CSV → 独立重算 → 五项固化判据 → dpi180 图 + 仓库相对路径证据 JSON。"""
    p = paths()
    tq_path = os.path.join(p["csvdir"], "tq_start.csv")
    sp_path = os.path.join(p["csvdir"], "speed.csv")
    if not os.path.isfile(tq_path):
        print("缺 CSV：%s" % tq_path)
        return 2
    tq_h, tq_raw = read_two_col(tq_path)
    ts_scale = _unit_scale(tq_h, "time")
    tq_scale = _unit_scale(tq_h, "torque")
    rows_ms = [(t * ts_scale, v * tq_scale) for t, v in tq_raw]
    sp_h, sp_raw = "", []
    if os.path.isfile(sp_path):
        sp_h, sp_raw = read_two_col(sp_path)
    summary = analyze_curve(rows_ms, sp_raw if sp_raw else None)
    bemf, imax = load_bemf_imax()
    cfg = cfg_i2()

    criteria = {
        "start_near_zero": abs(summary["t_start_nm"]) <= 0.05,
        "t_avg_in_band_22p5_27p5": 22.5 <= summary["t_avg_nm"] <= 27.5,
        "settle_at_soft_start_15_30ms": (
            summary["t_settle_90pct_ms"] is not None
            and 15.0 <= summary["t_settle_90pct_ms"] <= 30.0),
        "plateau_pp_le_10pct": summary["plateau_pp_pct"] <= 10.0,
    }
    verdict = "PASS" if all(criteria.values()) else "FAIL"

    plot_curve(rows_ms, summary, FIG_PATH)

    delta_e49 = round(summary["t_avg_nm"] - E49_T_AVG, 4)
    out = dict(
        case=CASE, date=DATE,
        stage="E59 I2 全整直径设计点 M4 稳态 1500 rpm + 电流软启动：转矩 0→25 N·m 曲线（401 点）",
        design_point=dict(stator_od=cfg.stator_od, stator_id=cfg.stator_id,
                          airgap=cfg.airgap, rotor_od=cfg.rotor_od,
                          spm_core_od=cfg.spm_core_od, t_pm=cfg.spm_pm_t,
                          pole_arc=cfg.pm_pole_arc, cps=cfg.conductors_per_slot,
                          slot_type=cfg.slot_type, slot_Bs2=cfg.slot_Bs2,
                          slot_Rs=cfg.slot_Rs, slot_Hs2=cfg.slot_Hs2,
                          slot_Hs1=cfg.slot_Hs1, slot_r_step=cfg.slot_r_step,
                          yoke_min=cfg.yoke_min, skew_slices=1,
                          note="单片 0°（M4 稳态口径）；斜槽 0.75 三片负载口径属 E38/E49，禁混比"),
        excitation=dict(
            imax_a=round(imax, 9), source="E59 真机 BEMF -> 冻结 ipm_m3_load.imax_from_bemf",
            bemf_rms_v=bemf, phase_abs_deg=PHI_ABS, sign=-1, f_hz=F_ELEC,
            soft_start_s=SOFT_START_S,
            formula="i(t) = -Imax * min(t/T_soft,1) * sin(2*pi*100*t + phi_abs)",
            e19_extrap_imax_a=13.365,
            note="13.365 A 为 E19 域外推预测(assumption=待验证)，未用于 FEA；"
                 "本曲线电流由 E59 真机 BEMF 经冻结函数反推"),
        motion=dict(consider_mechanical_transient=False, rpm=1500,
                    note="恒转速稳态口径（转速钉死 1500 rpm）；曲线描述电流环建立导致的转矩 0→25"),
        timing=dict(stop_time=STOP_TIME, time_step=TIME_STEP,
                    n_steps=400, n_points=N_POINTS_EXPECT,
                    time_unit="ms", save_fields_type="None"),
        torque=summary,
        criteria=criteria,
        criteria_source="docs/DAILY_LESSONS.md 2026-12-05 M4 起动判据固化（四项，未改）；"
                        "第五项「与冻结 baseline 对照 ≤0.5 N·m」因 I2 无同设计点负载基线"
                        "→ not_applicable，仅记 E49 参考差",
        baseline_reference=dict(
            case="e49_top1_full_loss(不同几何 t=0.96/airgap=0.675/梨形槽)",
            t_avg_nm=E49_T_AVG, delta_reference_nm=delta_e49,
            note="不同设计点，仅记录不作判据；不宣称 I2 负载四项已验"),
        verdict=verdict,
        figure="projects/results/figures/%s/%s" % (DATE, os.path.basename(FIG_PATH)),
        evidence_paths=dict(
            source_csvdir="RUN_DIR/csv_spm_m4_" + CASE,
            tq_csv="RUN_DIR/csv_spm_m4_%s/tq_start.csv" % CASE,
            speed_csv="RUN_DIR/csv_spm_m4_%s/speed.csv" % CASE,
            m1_aedt="RUN_DIR/SPM_8p48s_M4_%s.aedt" % CASE,
            e59_noload_json="projects/results/ipm8p48s/i2_integer_noload_check_2026-12-26.json"),
        assumptions=[
            "T_soft=20 ms 取伺服驱动器电流环建立时间典型值（assumption=待验证）",
            "单片无斜槽（M4 稳态口径），不与三片斜槽 0.75 负载 T_avg 混比",
            "I2 设计点负载四项、全损耗 P_cu 与 η 上界尚未真机（assumption=待验证）",
        ],
        note="证据 JSON 只记仓库相对路径；判据未改、失败留档、未删数据；"
             "建模图未在本轮新出（I2 几何与 E59 相同）",
    )
    with open(EVIDENCE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("verdict=%s" % verdict)
    for k, v in criteria.items():
        print("  [%s] %s" % ("PASS" if v else "FAIL", k))
    print("  T_start=%.6f N·m  T_avg(末80点)=%.4f N·m  峰峰=%.4f%%  t_settle=%.1f ms"
          % (summary["t_start_nm"], summary["t_avg_nm"],
             summary["plateau_pp_pct"], summary["t_settle_90pct_ms"] or -1))
    print("  图：%s" % FIG_PATH)
    print("  证据：%s" % EVIDENCE_JSON)
    return 0 if verdict == "PASS" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.gen:
        return gen()
    if args.build:
        p = paths()
        return _run(p["build_py"], p["build_log"], "build")
    if args.solve:
        p = paths()
        return _run(p["solve_py"], p["solve_log"], "solve")
    if args.check:
        return check()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
