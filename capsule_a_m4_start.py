#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E64 平衡点 A 0→25 N·m 起动曲线真机（M4 稳态 1500 rpm + 电流软启动，401 点）。

设计点 = E57 平衡点 A（圆顶直槽 capsule + 扁线，三片斜槽 0.75 空载五项/负载四项/
全损耗 P_cu 全 PASS）：
  slot_type="capsule", Bs0=1.0, Hs0=0.5, Bs2=2.9, Rs=1.45, r_step=48.17,
  Hs2=16.5, yoke_min=12.0；t_pm=0.96 / pole_arc=0.83 / cps=7；
  扁线双边 12.92 × 1.0252 mm（x∈[48.40, 61.32]）。

本轮唯一新增变量轴 = 电流软启动 min(t/T_soft,1)，T_soft=20 ms：
  - 几何/材料/BH/网格/斜槽角全部逐字复用已验证 M1 单片 s1（Δ_mech=0°）建模脚本
    `RUN_DIR/spm_m1_capsule_a_t096a083c7_skew075_s1_build.py`；
  - 稳态口径（Consider Mechanical Transient=False，1500 rpm 恒转速，f=100 Hz），
    沿用 docs/DEMO_CASE_M4_TORQUE.md §3 已固化正解；
  - Imax 一律调冻结 `ipm_m3_load.imax_from_bemf`，输入取 E57 真机空载 BEMF
    137.65490044 V → 13.477215 A（非手选）。

判据沿用 12-05 固化四项（abs(T_start)≤0.05、T_avg∈[22.5,27.5]、
t_settle(90%)∈15–30 ms、稳态峰峰≤10%），未改判据、不删失败数据、
不碰冻结资产（projects/IPM_8p48s/*.py、scripts/*.py）、证据只记仓库相对路径。

用法：
    python capsule_a_m4_start.py --gen     # 生成 M1 建模 + M4 求解脚本（零 AEDT）
    python capsule_a_m4_start.py --build   # 真机 M1（约 40 s，VALIDATE_OK）
    python capsule_a_m4_start.py --solve   # 真机 M4 401 点（单实例，约 25 min）
    python capsule_a_m4_start.py --check   # CSV 独立重算 + 四项判据 + dpi180 图 + 证据 JSON
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import i2_integer_m4_start as m4ref  # noqa: E402  (纯函数复用，含四项判据口径)
import ipm_m3_load as m3load  # noqa: E402
import ipm_m4_start as m4  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIGURES = os.path.join(_HERE, "projects", "results", "figures")

CASE = "e64_capsule_a_m4_start"
CASE_SKEW = "e64_capsule_a_m4_start_skew075"
DATE = "2026-12-30"
SOFT_START_S = 0.02
STOP_TIME = "0.2s"
TIME_STEP = "0.0005s"
N_POINTS_EXPECT = 401
F_ELEC = m4.F_ELEC                 # 100 Hz = 4 对极 × 1500 rpm
PHI_ABS = m3load.BEMF_OFFSET_DEG   # 90°，与 E57 / E59 同一相位口径
SKEW_SLOT = 0.75
POLE_PAIRS = 4
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)
SKEW = False                       # --skew 置 True，opt-in 不改单片基线路径

GEOM_CASE = "capsule_a_t096a083c7_skew075"
SRC_BUILD = os.path.join(RUN_DIR, "spm_m1_%s_s1_build.py" % GEOM_CASE)
E57_NOLOAD = os.path.join(RESULTS, "capsule_a_noload_check.json")
E57_FULL_LOSS = os.path.join(RESULTS, "e57_capsule_a_full_loss_2026-12-29.json")
E62_I2_M4 = os.path.join(RESULTS, "i2_integer_m4_steady_soft_2026-12-27.json")


def case_name() -> str:
    return CASE_SKEW if SKEW else CASE


def evidence_path() -> str:
    return os.path.join(RESULTS, "%s_%s.json" % (case_name(), DATE))


def figure_path() -> str:
    return os.path.join(FIGURES, DATE, "%s_401pt.png" % case_name())


def proof_path() -> str:
    return os.path.join(RUN_DIR, "%s_gen_proof.json" % case_name())


def paths(j: int | None = None) -> dict:
    c = case_name()
    suf = "_s%d" % j if j is not None else ""
    return dict(
        aedt="%s/SPM_8p48s_M4_%s%s.aedt" % (RUN_DIR, c, suf),
        build_py="%s/spm_m4_%s%s_build.py" % (RUN_DIR, c, suf),
        solve_py="%s/spm_m4_%s%s_solve.py" % (RUN_DIR, c, suf),
        build_log="%s/spm_m4_%s%s_build.log" % (RUN_DIR, c, suf),
        solve_log="%s/spm_m4_%s%s_solve.log" % (RUN_DIR, c, suf),
        csvdir="%s/csv_spm_m4_%s%s" % (RUN_DIR, c, suf),
    )


def src_build(j: int | None = None) -> str:
    if not SKEW:
        return SRC_BUILD
    return os.path.join(RUN_DIR, "spm_m1_%s_s%d_build.py" % (GEOM_CASE, j))


def load_bemf_imax() -> tuple[float, float]:
    """从 E57 真机空载证据 JSON 实读 BEMF，并用冻结 imax_from_bemf 反推 Imax。"""
    with open(E57_NOLOAD, encoding="utf-8") as fh:
        d = json.load(fh)
    if d.get("verdict") != "PASS":
        raise RuntimeError("E57 空载五项非 PASS，拒绝以其 BEMF 定源")
    bemf = None
    for c in d["checks"]:
        if "BEMF" in c["name"]:
            bemf = float(c["value"])
            break
    if bemf is None:
        raise RuntimeError("E57 证据缺 BEMF 判据：%s" % E57_NOLOAD)
    return bemf, float(m3load.imax_from_bemf(bemf))


def _rel(path: str) -> str:
    """证据 JSON 只写仓库相对路径或 RUN_DIR 逻辑名，禁写本机绝对路径。"""
    norm = path.replace("\\", "/")
    root = _HERE.replace("\\", "/")
    if norm.startswith(root + "/"):
        return norm[len(root) + 1:]
    run = RUN_DIR.replace("\\", "/")
    if norm.startswith(run + "/"):
        return "RUN_DIR/" + norm[len(run) + 1:]
    raise RuntimeError("非预期路径，拒绝写入证据：%s" % path)


def _sha256(path: str) -> str:
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _gen_one(j: int | None, imax: float, bemf: float) -> dict:
    """从已验证平衡点 A M1 源脚本生成单片或某一切片的 M4 软启动脚本。"""
    src_p = src_build(j)
    if not os.path.isfile(src_p):
        raise RuntimeError("缺平衡点 A M1 建模源脚本：%s" % src_p)
    p = paths(j)
    # 三片斜槽负载电流相位补偿 Δ_elec = Δ_mech × 极对数 4（与 E57/E38 同口径）
    angle_deg = ANGLES[j] if (SKEW and j is not None) else 0.0
    phi_abs = PHI_ABS + angle_deg * POLE_PAIRS
    currents = m4.compute_currents_fixed(imax, phi_abs, F_ELEC, t_soft=SOFT_START_S)
    c_line = 'CURRENTS = {"A": "%s", "B": "%s", "C": "%s"}' % (
        currents["A"], currents["B"], currents["C"])

    with open(src_p, encoding="utf-8") as fh:
        src = fh.read()
    b = src
    b, n = re.subn(r"^CURRENTS = .*$", lambda _m: c_line, b, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError("CURRENTS 替换失败 %s" % src_p)
    src_suf = ("_s%d" % j) if (SKEW and j is not None) else "_s1"
    dst_suf = ("_s%d" % j) if (SKEW and j is not None) else ""
    c = case_name()
    reps = [
        ('"StopTime:=", "0.02s"', '"StopTime:=", "0.2s"'),
        ('"TimeStep:=", "0.00005s"', '"TimeStep:=", "0.0005s"'),
        ('"SaveFieldsType:=", "Every N Steps"', '"SaveFieldsType:=", "None"'),
        ("spm_m1_%s%s.log" % (GEOM_CASE, src_suf),
         "spm_m4_%s%s_build.log" % (c, dst_suf)),
        ("M1_SPM_%s%s" % (GEOM_CASE, src_suf), "M4_SPM_%s%s" % (c, dst_suf)),
        ("SPM_8p48s_M1_%s%s.aedt" % (GEOM_CASE, src_suf),
         "SPM_8p48s_M4_%s%s.aedt" % (c, dst_suf)),
    ]
    for old, new in reps:
        if old not in b:
            raise RuntimeError("建模脚本锚点缺失：%s (%s)" % (old, src_p))
        b = b.replace(old, new)
    if '"Consider Mechanical Transient:=", False' not in b:
        raise RuntimeError("稳态口径缺失：Consider Mechanical Transient 未固定为 False")
    if '"Angular Velocity:=", "1500rpm"' not in b:
        raise RuntimeError("转速未钉死 1500rpm")
    if "min(Time/%.6f,1)" % SOFT_START_S not in c_line:
        raise RuntimeError("软启动因子缺失")
    if '"SaveFieldsType:=", "None"' not in b:
        raise RuntimeError("SaveFieldsType 未关闭场保存")

    def _norm(txt: str) -> str:
        t = re.sub(r"^CURRENTS = .*$", "CURRENTS = <EXC>", txt, flags=re.M)
        for old, new in reps:
            t = t.replace(new, old)
        return t

    if _norm(b) != _norm(src):
        raise RuntimeError("单变量证明失败：几何/材料/网格/边界被改动 %s" % src_p)
    with open(p["build_py"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(b)
    compile(b, p["build_py"], "exec")
    solve_text = m4.build_solve_script(p["aedt"], p["csvdir"], p["solve_log"])
    with open(p["solve_py"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(solve_text)
    compile(solve_text, p["solve_py"], "exec")
    return dict(
        slice=j, angle_deg=angle_deg, phase_abs_deg=phi_abs,
        src_build=_rel(src_p), src_build_sha256=_sha256(src_p),
        build_py=_rel(p["build_py"]), build_sha256=_sha256(p["build_py"]),
        solve_py=_rel(p["solve_py"]), solve_sha256=_sha256(p["solve_py"]),
        aedt=_rel(p["aedt"]), csvdir=_rel(p["csvdir"]),
        currents=currents,
        single_variable_diff_only="CURRENTS + 瞬态时间窗/场保存 + 命名锚点",
    )


def gen() -> int:
    """从已验证平衡点 A M1 生成 M4 软启动建模 + 求解脚本，附单变量证明。"""
    os.makedirs(RUN_DIR, exist_ok=True)
    bemf, imax = load_bemf_imax()
    slices = [_gen_one(j if SKEW else None, imax, bemf)
              for j in (range(N_SLICES) if SKEW else [None])]
    proof = dict(
        case=case_name(), date=DATE,
        noload_evidence=_rel(E57_NOLOAD),
        bemf_rms_v=bemf, imax_a=imax,
        imax_source="E57 真机 BEMF -> 冻结 ipm_m3_load.imax_from_bemf",
        imax_formula_crosscheck_a=float(m3load.imax_formula(bemf)),
        phase_abs_deg=PHI_ABS, sign=-1, f_hz=F_ELEC,
        soft_start_s=SOFT_START_S, stop_time=STOP_TIME, time_step=TIME_STEP,
        n_points=N_POINTS_EXPECT, save_fields_type="None",
        skew_slot=SKEW_SLOT if SKEW else 0.0, n_slices=len(slices),
        phase_compensation="Δ_elec = Δ_mech × 4 (与 E57/E38 同口径)" if SKEW else "单片 0°",
        single_variable_proof="仅 CURRENTS 行 + 瞬态时间窗/场保存 + 命名锚点不同；"
                              "几何/材料/BH/网格/斜槽角逐字复用 E57 M1",
        slices=slices, verdict="PASS",
    )
    with open(proof_path(), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("E64%s 生成完成（零 AEDT，%d 片）" % (" 三片斜槽 0.75" if SKEW else "", len(slices)))
    print("  BEMF(E57 真机)=%.8f V -> Imax=%.9f A（冻结反推，非手选）" % (bemf, imax))
    print("  φ_abs=%.1f° sign=-1 f=%.1f Hz T_soft=%.3f s" % (PHI_ABS, F_ELEC, SOFT_START_S))
    print("  时间: %s / %s -> %d 点 SaveFieldsType=None" %
          (STOP_TIME, TIME_STEP, N_POINTS_EXPECT))
    print("  PROOF -> %s" % proof_path())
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


def plot_curve(rows_ms, summary: dict, out_path: str):
    """dpi180 双面板：0–200 ms 全景 + 0–32 ms 起动段放大，带单位。"""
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
    ax1.set_title("E64%s 平衡点 A 圆顶直槽 + 扁线 — M4 稳态 1500 rpm + 电流软启动（T_soft=20 ms）"
                  % (" 斜槽 0.75 三片平均" if SKEW else " 单片 0°"), fontsize=11)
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


def evaluate_criteria(summary: dict) -> dict:
    """12-05 固化四项 M4 起动判据（未改），与 E62/E59 同口径。"""
    return {
        "start_near_zero": abs(summary["t_start_nm"]) <= 0.05,
        "t_avg_in_band_22p5_27p5": 22.5 <= summary["t_avg_nm"] <= 27.5,
        "settle_at_soft_start_15_30ms": (
            summary["t_settle_90pct_ms"] is not None
            and 15.0 <= summary["t_settle_90pct_ms"] <= 30.0),
        "plateau_pp_le_10pct": summary["plateau_pp_pct"] <= 10.0,
    }


def _read_slice_curve(j: int | None):
    p = paths(j)
    tq_path = os.path.join(p["csvdir"], "tq_start.csv")
    sp_path = os.path.join(p["csvdir"], "speed.csv")
    if not os.path.isfile(tq_path):
        raise RuntimeError("缺 CSV：%s" % tq_path)
    tq_h, tq_raw = m4ref.read_two_col(tq_path)
    ts_scale = m4ref._unit_scale(tq_h, "time")
    tq_scale = m4ref._unit_scale(tq_h, "torque")
    rows_ms = [(t * ts_scale, v * tq_scale) for t, v in tq_raw]
    sp_raw = m4ref.read_two_col(sp_path)[1] if os.path.isfile(sp_path) else []
    return tq_h, rows_ms, sp_raw


def check() -> int:
    """读 CSV（三片则逐点平均）→ 独立重算 → 四项固化判据 → dpi180 图 + 相对路径证据。"""
    tq_h, rows_ms, sp_raw = _read_slice_curve(0 if SKEW else None)
    per_slice = None
    if SKEW:
        all_rows = [rows_ms]
        for j in range(1, N_SLICES):
            hj, rj, _ = _read_slice_curve(j)
            if hj != tq_h or len(rj) != len(rows_ms):
                raise RuntimeError("切片%d 表头/点数不一致，拒绝平均" % j)
            if any(abs(a[0] - b[0]) > 1e-9 for a, b in zip(rows_ms, rj)):
                raise RuntimeError("切片%d 时间轴不一致，拒绝平均" % j)
            all_rows.append(rj)
        per_slice = []
        for j, r in enumerate(all_rows):
            tail_j = [v for t, v in r if t >= 160.5 - 1e-9]
            avg_j = sum(tail_j) / len(tail_j)
            per_slice.append(dict(
                slice=j, angle_deg=ANGLES[j],
                t_avg_full_nm=round(sum(v for _, v in r) / len(r), 4),
                t_avg_plateau_nm=round(avg_j, 4),
                plateau_pp_pct=round((max(tail_j) - min(tail_j)) / avg_j * 100.0, 4)))
        rows_ms = [(ts, sum(r[i][1] for r in all_rows) / N_SLICES)
                   for i, (ts, _) in enumerate(rows_ms)]
    summary = m4ref.analyze_curve(rows_ms, sp_raw if sp_raw else None)
    bemf, imax = load_bemf_imax()
    with open(proof_path(), encoding="utf-8") as fh:
        proof = json.load(fh)

    criteria = evaluate_criteria(summary)
    verdict = "PASS" if all(criteria.values()) else "FAIL"
    plot_curve(rows_ms, summary, figure_path())

    e57_ref = None
    if os.path.isfile(E57_FULL_LOSS):
        with open(E57_FULL_LOSS, encoding="utf-8") as fh:
            d = json.load(fh)
        t57 = d.get("torque", {}).get("t_avg_nm") or d.get("torque", {}).get("mean_nm")
        if t57 is not None:
            e57_ref = dict(case="E57 平衡点 A 三片斜槽负载（不同口径，仅参考）",
                           t_avg_nm=float(t57),
                           delta_nm=round(summary["t_avg_nm"] - float(t57), 4),
                           evidence=_rel(E57_FULL_LOSS))
    e62_ref = None
    if os.path.isfile(E62_I2_M4):
        with open(E62_I2_M4, encoding="utf-8") as fh:
            d = json.load(fh)
        e62_ref = dict(case="E62 I2 设计点 M4（不同几何，仅参考）",
                       t_avg_nm=d.get("torque", {}).get("t_avg_nm"),
                       evidence=_rel(E62_I2_M4))

    c = case_name()
    ev_paths = dict(
        gen_proof="RUN_DIR/%s_gen_proof.json" % c,
        e57_noload_json=_rel(E57_NOLOAD),
        source_build=_rel(SRC_BUILD),
    )
    if SKEW:
        for j in range(N_SLICES):
            pj = paths(j)
            ev_paths["slice%d_csvdir" % j] = _rel(pj["csvdir"])
            ev_paths["slice%d_tq_csv" % j] = _rel(os.path.join(pj["csvdir"], "tq_start.csv"))
            ev_paths["slice%d_aedt" % j] = _rel(pj["aedt"])
    else:
        p0 = paths()
        ev_paths.update(source_csvdir=_rel(p0["csvdir"]),
                        tq_csv=_rel(os.path.join(p0["csvdir"], "tq_start.csv")),
                        speed_csv=_rel(os.path.join(p0["csvdir"], "speed.csv")),
                        m1_aedt=_rel(p0["aedt"]))

    precursor = None
    if SKEW and os.path.isfile(os.path.join(RESULTS, "%s_%s.json" % (CASE, DATE))):
        with open(os.path.join(RESULTS, "%s_%s.json" % (CASE, DATE)), encoding="utf-8") as fh:
            d0 = json.load(fh)
        precursor = dict(
            case=CASE, verdict=d0.get("verdict"),
            plateau_pp_pct=d0.get("torque", {}).get("plateau_pp_pct"),
            evidence=_rel(os.path.join(RESULTS, "%s_%s.json" % (CASE, DATE))),
            note="单片无斜槽 48 槽齿谐波导致平台峰峰超限，失败留档未删、判据未改；"
                 "本轮唯一补救变量=斜槽 0.75（与 E57 设计点一致）",
        )

    out = dict(
        case=c, date=DATE,
        stage="E64 平衡点 A 0→25 N·m 起动曲线真机（M4 稳态 1500 rpm + 电流软启动，401 点）",
        design_point=dict(slot_type="capsule", slot_Bs2=2.9, slot_Rs=1.45,
                          slot_r_step=48.17, slot_Hs2=16.5, yoke_min=12.0,
                          t_pm=0.96, pole_arc=0.83, cps=7,
                          flat_wire_double_mm=[12.92, 1.0252],
                          skew_slot=SKEW_SLOT if SKEW else 0.0,
                          skew_slices=N_SLICES if SKEW else 1,
                          note="三片机械角 [-2.8125,0,+2.8125]°、电流 φ_abs 补偿 Δ_elec=Δ_mech×4、"
                               "逐点平均" if SKEW else
                               "单片 0°（M4 稳态口径），几何逐字复用 E57 M1 s1"),
        excitation=dict(
            imax_a=imax, source="E57 真机 BEMF -> 冻结 ipm_m3_load.imax_from_bemf",
            bemf_rms_v=bemf, phase_abs_deg=PHI_ABS, sign=-1, f_hz=F_ELEC,
            soft_start_s=SOFT_START_S,
            formula="i(t) = -Imax * min(t/T_soft,1) * sin(2*pi*100*t + phi_abs)",
            phase_compensation="Δ_elec = Δ_mech × 4" if SKEW else "单片 0°",
            imax_formula_crosscheck_a=proof["imax_formula_crosscheck_a"]),
        motion=dict(consider_mechanical_transient=False, rpm=1500,
                    note="恒转速稳态口径（1500 rpm 恒定）；曲线描述电流环建立导致的 0→25 N·m"),
        timing=dict(stop_time=STOP_TIME, time_step=TIME_STEP,
                    n_steps=400, n_points=N_POINTS_EXPECT,
                    time_unit="ms", save_fields_type="None"),
        per_slice=per_slice,
        torque=summary, criteria=criteria,
        criteria_source="docs/DAILY_LESSONS.md 2026-12-05 M4 起动判据固化（四项，未改）；"
                        "第五项「与冻结 baseline 对照 ≤0.5 N·m」因平衡点 A 无同口径"
                        "单片 M4 基线 → not_applicable，仅记 E57/E62 参考差",
        precursor_single_slice=precursor,
        baseline_reference=dict(e57_skew_three_slice=e57_ref,
                                e62_i2_m4_different_geom=e62_ref,
                                note="参考差不作判据"),
        verdict=verdict,
        figure="projects/results/figures/%s/%s" % (DATE, os.path.basename(figure_path())),
        evidence_paths=ev_paths,
        assumptions=[
            "T_soft=20 ms 取伺服驱动器电流环建立时间典型值（assumption=待验证）",
            "三片斜槽 0.75 逐点平均（与 E57 设计点一致）" if SKEW else
            "单片无斜槽（M4 稳态口径），不与三片斜槽 0.75 负载/全损耗混比",
            "本曲线描述三片斜槽 0° 设计点电流软启动响应" if SKEW else
            "平衡点 A 三片斜槽起动曲线未跑；本曲线仅描述单片 0° 电流软启动响应",
        ],
        note="证据 JSON 只记仓库相对路径；判据未改、冻结资产零改动、未删失败数据；"
             "建模图沿用 E57 同几何（projects/results/figures/2026-12-29/e57_capsule_a_geometry.png）",
    )
    with open(evidence_path(), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("verdict=%s" % verdict)
    for k, v in criteria.items():
        print("  [%s] %s" % ("PASS" if v else "FAIL", k))
    print("  T_start=%.6f N·m  T_avg(末80点)=%.4f N·m  峰峰=%.4f%%  t_settle=%.1f ms"
          % (summary["t_start_nm"], summary["t_avg_nm"],
             summary["plateau_pp_pct"], summary["t_settle_90pct_ms"] or -1))
    print("  图：%s" % figure_path())
    print("  证据：%s" % evidence_path())
    return 0 if verdict == "PASS" else 1


def main(argv=None) -> int:
    global SKEW
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skew", action="store_true",
                    help="opt-in：三片斜槽 0.75 逐点平均（E64 单片超限时的单变量补救）")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    SKEW = args.skew
    if args.gen:
        return gen()
    if args.build or args.solve:
        stages = range(N_SLICES) if SKEW else [None]
        for j in stages:
            p = paths(j)
            rc = _run(p["build_py"] if args.build else p["solve_py"],
                      p["build_log"] if args.build else p["solve_log"],
                      ("build" if args.build else "solve") + ("" if j is None else "_s%d" % j))
            if rc != 0:
                return rc
        return 0
    if args.check:
        return check()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
