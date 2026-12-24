#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""平衡点 A 圆顶直槽 + 扁线：几何/铜线核验 + 三片斜槽 0.75 空载 401 点真机。

用户 2026-12-24 选定 B 方案平衡点 A：
  slot_type="capsule", Bs0=1.0, Hs0=0.5, Bs2=2.9, Rs=1.45(=Bs2/2),
  r_step=48.17 mm, Hs2=16.5, yoke_min=12.0；
  t_pm=0.96 / pole_arc=0.83 / cps=7 / skew=0.75（继承 E34/E38/E49 Top-1）。
扁线双边（矩形）：x∈[48.40, 61.32] mm（径向长 12.92），y∈[0.2, 1.2252]
与镜像（切向宽 1.0252），单条 13.246 mm²，双边 26.492 mm²，槽壁净距 0.2248 mm。
判据全引用 ipm_m2_check.py（未改）；失败留档、不删数据。

用法：
    python capsule_a_noload.py --check-only   # 9 项几何 + 铜线 + 电/热估算（零 AEDT）
    python capsule_a_noload.py --gen          # 生成 3 片 M1/M2 IronPython 脚本
    python capsule_a_noload.py --build        # 真机建 3 片 M1
    python capsule_a_noload.py --solve        # 真机 3 片 M2 401 点
    python capsule_a_noload.py --check        # CSV 逐点平均 + 五项判据独立重算
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import replace

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import ipm_m2_noload as m2n  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import spm_build  # noqa: E402
import ingest_fea as ing  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

T_TRIAL = 0.96
ARC_TRIAL = 0.83
CPS_TRIAL = 7
SKEW_SLOT = 0.75
POLE_PAIRS = 4
SLOTS = 48
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)
IMAX_REF = 13.481053957738446
P_CU_REF = 113.7860          # E49 同设计点全损耗真机 P_cu
WIN_REF = 20.7261            # 当前梨形双边矩形铜窗

CASE = "capsule_a_t096a083c7_skew075"
PTS_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_pts"
AVG_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_avg"
GEOM_JSON = os.path.join(RESULTS, "capsule_a_geom_2026-12-24.json")
CHECK_JSON = os.path.join(RESULTS, "capsule_a_noload_check.json")

CSV_NAMES = ("flux_a.csv", "flux_b.csv", "flux_c.csv", "tq_noload.csv",
             "gap_mag.csv", "gap_bx.csv", "gap_by.csv",
             "tooth_mag.csv", "yoke_mag.csv")

_base = spm_build.SPMConfig()
TRIAL_CORE_OD = round(_base.stator_id - 2 * _base.airgap - 2 * T_TRIAL, 4)


def trial_cfg():
    """平衡点 A 配置：继承 Top-1 转子/绕组，唯一变更=槽型拓扑与扁线尺寸。"""
    return replace(_base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL,
                   slot_type="capsule",
                   slot_Bs2=2.9,
                   slot_Rs=1.45,
                   slot_r_step=48.17)


def slice_paths(j: int) -> dict:
    return dict(
        idx=j, angle_deg=ANGLES[j],
        aedt_m1="%s/SPM_8p48s_M1_%s_s%d.aedt" % (RUN_DIR, CASE, j),
        aedt_m2="%s/SPM_8p48s_M2_%s_s%d.aedt" % (RUN_DIR, CASE, j),
        csvdir="%s/csv_spm_m2_%s_s%d" % (RUN_DIR, CASE, j),
        build_py="%s/spm_m1_%s_s%d_build.py" % (RUN_DIR, CASE, j),
        build_log="%s/spm_m1_%s_s%d.log" % (RUN_DIR, CASE, j),
        solve_py="%s/spm_m2_%s_s%d_solve.py" % (RUN_DIR, CASE, j),
        solve_log="%s/spm_m2_%s_s%d.log" % (RUN_DIR, CASE, j),
    )


def validate_capsule(cfg) -> dict:
    """9 项几何前置（含 capsule 台阶齿宽），与 run_motor.validate_geometry 同口径。"""
    r_bore = cfg.stator_id / 2.0
    r_out = cfg.stator_od / 2.0
    tau_bore = math.pi * cfg.stator_id / cfg.slots
    b_tooth_min = cfg.Bg_assumed * tau_bore / (cfg.B_tooth_limit * ipm_geom.K_FE)
    sc = ipm_geom.slot_only(cfg)
    r = ipm_geom.slot_radii(sc)
    b0, b2, rs = cfg.slot_Bs0, cfg.slot_Bs2, cfg.slot_Rs
    r_step = r["r_step"]
    x3 = r["x3"]
    h_yoke = r_out - r["x4"]
    tau_pole = math.pi * cfg.stator_id / cfg.poles
    phi_pole = cfg.Bg_assumed * tau_pole * cfg.stack_length * 1e-6
    b_yoke = phi_pole / (2.0 * h_yoke * 1e-3 * cfg.stack_length * 1e-3 * ipm_geom.K_FE)
    area = ipm_geom.slot_area_analytic(sc)
    eff = ipm_geom.slot_profile.slot_effective_area(sc, area)
    y = cfg.coil_pitch
    l_end = 0.5 * y * tau_bore + 15.0
    l_turn = 2.0 * (cfg.stack_length + l_end) * 1e-3
    a_cu_req = cfg.P_cu_budget / (
        24.0 * ipm_geom.RHO_CU_75 * (cfg.J_design * 1e6) ** 2 * l_turn) * 1e6
    a_slot_req = a_cu_req / cfg.fill_design
    tooth_bore = tau_bore - b0
    tooth_x1 = 2.0 * math.pi * r["x1"] / cfg.slots - b0
    tooth_step = 2.0 * math.pi * r_step / cfg.slots - b2
    b_tooth_step = cfg.Bg_assumed * tau_bore / (tooth_step * ipm_geom.K_FE)
    gap_bottom = 2.0 * math.pi * x3 / cfg.slots - b2
    checks = [
        ("槽口齿宽 ≥ b_t_min", round(tooth_bore, 4), round(b_tooth_min, 4), ">=",
         tooth_bore >= b_tooth_min),
        ("x1 齿宽 ≥ b_t_min", round(tooth_x1, 4), round(b_tooth_min, 4), ">=",
         tooth_x1 >= b_tooth_min),
        ("台阶处齿宽 ≥ b_t_min", round(tooth_step, 4), round(b_tooth_min, 4), ">=",
         tooth_step >= b_tooth_min),
        ("齿部磁密 B_t ≤ 1.65", round(b_tooth_step, 4), cfg.B_tooth_limit, "<=",
         b_tooth_step <= cfg.B_tooth_limit),
        ("轭厚 ≥ yoke_min", round(h_yoke, 4), cfg.yoke_min, ">=",
         h_yoke >= cfg.yoke_min - 1e-9),
        ("轭部 B_yoke ≤ 1.45", round(b_yoke, 4), cfg.B_yoke_limit, "<=",
         b_yoke <= cfg.B_yoke_limit),
        ("槽面积 ≥ 铜耗所需", round(area, 3), round(a_slot_req, 3), ">=",
         area >= a_slot_req),
        ("Rs = Bs2/2 相切", round(rs, 6), round(b2 / 2.0, 6), "==",
         abs(rs - b2 / 2.0) < 1e-9),
        ("相邻槽底净距 ≥ 1.0 mm", round(gap_bottom, 3), 1.0, ">=",
         gap_bottom >= 1.0),
    ]
    items = [dict(name=n, value=v, limit=lim, op=op,
                  status="PASS" if ok else "FAIL")
             for n, v, lim, op, ok in checks]
    return dict(status="PASS" if all(c["status"] == "PASS" for c in items) else "FAIL",
                checks=items, dims=dict(Bs0=b0, Hs0=cfg.slot_Hs0, Bs2=b2,
                                        Rs=rs, Hs2=cfg.slot_Hs2, r_step=r_step),
                areas=dict(slot_analytic=round(area, 3), slot_effective=round(eff, 3)))


def wire_summary(cfg) -> dict:
    """扁线双边几何 + 电流密度 + 铜耗估算（电阻 ∝ 1/截面积，叠长/端部不变）。"""
    L = ipm_geom.coil_layers(cfg)
    xl, xh = L["x_range"]
    yo = L["y_outer"]
    a_one = L["area_upper"]
    win = 2.0 * a_one
    j_peak = IMAX_REF / a_one
    p_cu_est = P_CU_REF * WIN_REF / win
    return dict(
        shape="矩形扁线双边（关于 y=0 对称，顶部半圆留空）",
        radial_length_mm=round(xh - xl, 4),
        tangential_width_mm=round(yo - L["gap"] / 2.0, 4),
        x_range=list(L["x_range"]), y_outer=yo,
        wall_mm=L["wall_mm"], gap_mm=L["gap"],
        area_one_side_mm2=a_one, copper_window_two_sides_mm2=round(win, 4),
        window_ratio_pct=round(100.0 * win / ipm_geom.slot_area_analytic(
            ipm_geom.slot_only(cfg)), 2),
        imax_a=IMAX_REF, cps=CPS_TRIAL,
        J_peak_A_per_mm2=round(j_peak, 4),
        J_peak_baseline=round(IMAX_REF / (WIN_REF / 2.0), 4),
        P_cu_baseline_W=P_CU_REF, P_cu_est_W=round(p_cu_est, 2),
        P_cu_delta_W=round(p_cu_est - P_CU_REF, 2),
        assumption="P_cu 估算按铜窗面积反比于 E49 实测 113.7860 W；"
                   "叠长/端部长度不变，须 401 点真机确认；扁线绝缘/BOM 待验证。",
    )


def check_only() -> int:
    cfg = trial_cfg()
    g = validate_capsule(cfg)
    w = wire_summary(cfg)
    out = dict(case="capsule_a_geom", date="2026-12-24",
               slot_type="capsule", design=dict(t_pm=T_TRIAL, pole_arc=ARC_TRIAL,
                                                cps=CPS_TRIAL, skew=SKEW_SLOT,
                                                core_od=TRIAL_CORE_OD),
               geometry=g, flat_wire=w,
               note="opt-in capsule 槽型；梨形基线路径逐位不变；判据未改、未 --freeze。")
    with open(GEOM_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("几何 %s（%d 项）" % (g["status"], len(g["checks"])))
    for c in g["checks"]:
        print("  [%s] %-24s %s %s %s" % (c["status"], c["name"], c["value"],
                                        c["op"], c["limit"]))
    print("扁线: %.4f × %.4f mm, 单条 %.4f mm², 双边 %.4f mm², 边距 %.4f mm"
          % (w["radial_length_mm"], w["tangential_width_mm"],
             w["area_one_side_mm2"], w["copper_window_two_sides_mm2"], w["wall_mm"]))
    print("J_peak %.4f→%.4f A/mm², P_cu %.2f→%.2f W (%.2f W)"
          % (w["J_peak_baseline"], w["J_peak_A_per_mm2"],
             w["P_cu_baseline_W"], w["P_cu_est_W"], w["P_cu_delta_W"]))
    print("JSON -> %s" % GEOM_JSON)
    return 0 if g["status"] == "PASS" else 1


def gen() -> int:
    cfg = trial_cfg()
    os.makedirs(PTS_DIR, exist_ok=True)
    points = m2n.write_point_files(cfg, PTS_DIR)
    for j in range(N_SLICES):
        p = slice_paths(j)
        cfg_j = replace(cfg, rotor_init_deg=p["angle_deg"])
        t1 = spm_build.build_script(cfg_j, aedt_out=p["aedt_m1"],
                                    case_tag="M1_SPM_%s_s%d" % (CASE, j),
                                    log_path=p["build_log"])
        with open(p["build_py"], "w", encoding="utf-8") as fh:
            fh.write(t1)
        compile(t1, p["build_py"], "exec")
        t2 = m2n.build_script(cfg_j, points, p["aedt_m1"], p["aedt_m2"],
                              p["csvdir"], p["solve_log"])
        with open(p["solve_py"], "w", encoding="utf-8") as fh:
            fh.write(t2)
        compile(t2, p["solve_py"], "exec")
        print("slice%d %+7.4f° build %d lines / solve %d lines" %
              (j, p["angle_deg"], t1.count("\n"), t2.count("\n")))
    print("compile OK; AEDT not started")
    return 0


def _run_stage(stage: str) -> int:
    os.makedirs(RUN_DIR, exist_ok=True)
    for j in range(N_SLICES):
        p = slice_paths(j)
        key = "build_py" if stage == "build" else "solve_py"
        log = "build_log" if stage == "build" else "solve_log"
        rc = subprocess.call([AEDT, "-RunScriptAndExit", p[key]])
        print("slice%d %s rc=%d" % (j, stage, rc))
        try:
            with open(p[log], encoding="utf-8", errors="replace") as fh:
                print("\n".join(fh.read().splitlines()[-12:]))
        except OSError as exc:
            print("log unavailable: %s" % exc)
        if rc != 0:
            return rc
    return 0


def average_slice_csvs() -> dict:
    os.makedirs(AVG_DIR, exist_ok=True)
    info = {}
    for name in CSV_NAMES:
        paths = [os.path.join(slice_paths(j)["csvdir"], name) for j in range(N_SLICES)]
        missing = [p for p in paths if not os.path.isfile(p)]
        if missing:
            raise SystemExit("缺 CSV：%s（FEA 未完成？）" % missing)
        tables = []
        for p in paths:
            with open(p, encoding="utf-8-sig") as fh:
                tables.append([ln.rstrip("\n") for ln in fh if ln.strip()])
        if not tables or len({len(t) for t in tables}) != 1:
            raise SystemExit("CSV 行数不一致：%s" % name)
        out_lines = []
        for i in range(len(tables[0])):
            line0 = tables[0][i]
            first = re.split(r"[,\s]+", line0.strip())[0]
            try:
                float(first)
                is_data = True
            except ValueError:
                is_data = False
            if not is_data:
                out_lines.append(line0)
                continue
            rows = [re.split(r"[,\s]+", t[i].strip()) for t in tables]
            if len({len(r) for r in rows}) != 1:
                raise SystemExit("CSV 列数不一致：%s line %d" % (name, i))
            ncol = len(rows[0])
            vals = [float(rows[0][c]) for c in range(ncol - 1)]
            vals.append(sum(float(r[ncol - 1]) for r in rows) / N_SLICES)
            sep = "," if "," in line0 else "  "
            out_lines.append(sep.join("%.10e" % v for v in vals))
        with open(os.path.join(AVG_DIR, name), "w", encoding="utf-8") as fh:
            fh.write("\n".join(out_lines) + "\n")
        n_data = 0
        for ln in out_lines:
            first = re.split(r"[,\s]+", ln.strip())[0]
            try:
                float(first)
                n_data += 1
            except ValueError:
                pass
        info[name] = n_data
    return info


def check() -> int:
    cfg = trial_cfg()
    info = average_slice_csvs()
    gap = chk.gap_block(AVG_DIR, cfg)
    tooth = chk.tooth_block(AVG_DIR, cfg)
    yoke = chk.yoke_block(AVG_DIR, cfg)
    bemf = chk.bemf_block(AVG_DIR)
    if gap is None:
        raise SystemExit("gap_mag.csv 不可解析：%s" % AVG_DIR)
    tq_path = os.path.join(AVG_DIR, "tq_noload.csv")
    t, cols = ing.load_maxwell_csv(tq_path)
    umap = ing._units_by_column(tq_path)
    key = next((k for k in cols if "torque" in k.lower()
                or (umap.get(k, "") or "").lower().replace(" ", "") in
                ("newtonmeter", "mnewtonmeter", "unewtonmeter")), list(cols)[0])
    scale = chk.torque_scale(umap.get(key, ""))
    tq = [v * scale for v in cols[key]]
    tq_st = chk.pp_ct(t, tq)
    checks = [
        dict(name="Bg ∈ 0.70–0.90 T (未改)", value=gap["b_max"],
             limit=list(chk.BG_RANGE), op="in", status=gap["verdict"]),
        dict(name="BEMF RMS ∈ 118–145 V (未改)", value=bemf["phase_rms_mean"],
             limit=list(chk.BEMF_RANGE), op="in",
             status="PASS" if chk.BEMF_RANGE[0] <= bemf["phase_rms_mean"]
             <= chk.BEMF_RANGE[1] else "FAIL"),
        dict(name="齿槽峰峰 ≤ 1.25 N·m (5%)", value=tq_st["pp"],
             limit=1.25, op="<=", status="PASS" if tq_st["pp"] <= 1.25 else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T", value=tooth["b_max"] if tooth else None,
             limit=chk.B_TOOTH_MAX, op="<=",
             status=tooth["verdict"] if tooth else "MISSING"),
        dict(name="B_yoke ≤ 1.50 T", value=yoke["b_max"] if yoke else None,
             limit=chk.B_YOKE_MAX, op="<=",
             status=yoke["verdict"] if yoke else "MISSING"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    out = dict(case=CASE, date="2026-12-24", stage="平衡点 A 三片斜槽 0.75 空载 401 点",
               geometry=validate_capsule(cfg), flat_wire=wire_summary(cfg),
               csv_rows=info, checks=checks, verdict=verdict,
               criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                             cogging_max_nm=1.25, B_tooth_max=chk.B_TOOTH_MAX,
                             B_yoke_max=chk.B_YOKE_MAX, source="ipm_m2_check.py 未改"),
               note="判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照。")
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("verdict=%s" % verdict)
    for c in checks:
        print("  %-32s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("JSON -> %s" % CHECK_JSON)
    return 0 if verdict == "PASS" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.check_only:
        return check_only()
    if args.gen:
        return gen()
    if args.build:
        return _run_stage("build")
    if args.solve:
        return _run_stage("solve")
    if args.check:
        return check()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
