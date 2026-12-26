#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E59 I2 全整直径 + Hs1=1 mm 圆顶直槽：几何/扁线对账 + 三片斜槽 0.75 空载 401 点真机。

用户 2026-12-25 03:02 确认的定源（全整毫米，避免加工难度）：
  定子 OD150 / ID94 / 气隙 1.0 / 转子 OD92 / 磁钢内径 89 / t_pm=1.5 /
  cps=7 / 极弧 0.83 / 斜槽 0.75（3 片 ±2.8125°, 0°）/ yoke_min=12.0；
  槽 capsule：Bs0=1.0, Hs0=0.5, Bs1=1.0, Hs1=1.0, Bs2=3.0,
              Rs=1.50(=Bs2/2), Hs2=16.0, r_step=48.5；
  扁线双边矩形：x∈[48.75, 61.27]（径向 12.52），y_outer=1.2752
              （切向 1.0752，槽侧壁净距 0.2248），单条 13.4615 mm²，
              双边 26.923 mm²，占槽 60.86%，顶部半圆留空。

为什么不改 ipm_geom.py / spm_build.py
-----------------------------------
两者在 guard 冻结名单内。本脚本以 opt-in 定源新建 SPMConfig 并在生成的 M1
IronPython 文本中把线圈 x_lo 48.70→48.75（96 边 × 4 点，逐点断言），
冻结资产逐位不变、梨形基线路径逐位不变、平衡点 A 证据不被覆盖。
判据全引用 ipm_m2_check.py（未改）；失败留档、不删数据、证据只记仓库相对路径。

用法：
    python i2_integer_noload.py --check-only   # 9 项几何 + 扁线对账（零 AEDT）
    python i2_integer_noload.py --gen          # 生成 3 片 M1/M2 IronPython 脚本
    python i2_integer_noload.py --build        # 真机建 3 片 M1
    python i2_integer_noload.py --solve        # 真机 3 片 M2 401 点
    python i2_integer_noload.py --check        # CSV 逐点平均 + 五项判据独立重算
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

T_TRIAL = 1.5
ARC_TRIAL = 0.83
CPS_TRIAL = 7
SKEW_SLOT = 0.75
POLE_PAIRS = 4
SLOTS = 48
N_SLICES = 3
ANGLES = sk.slice_angles(SKEW_SLOT)
IMAX_REF = 13.365          # E19 域外推预测，assumption=待验证（非真机）
P_CU_REF = 113.7860        # E49 同设计点全损耗真机 P_cu
WIN_REF = 20.7261          # 当前梨形双边矩形铜窗
P_CU_E19_EST = 111.8       # E19 域外推预测，assumption=待验证

# 定源扁线尺寸
WIRE_X_LO = 48.75
WIRE_X_HI = 61.27
WIRE_Y_OUTER = 1.2752
WIRE_GAP = 0.4
WIRE_SIDE_WALL = 0.2248
AUTO_X_LO = 48.7           # ipm_geom.coil_layers 自动扫描下界

CASE = "i2_integer_t15a083c7_skew075"
PTS_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_pts"
AVG_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_avg"
GEOM_JSON = os.path.join(RESULTS, "i2_integer_geom_2026-12-26.json")
CHECK_JSON = os.path.join(RESULTS, "i2_integer_noload_check_2026-12-26.json")

CSV_NAMES = ("flux_a.csv", "flux_b.csv", "flux_c.csv", "tq_noload.csv",
             "gap_mag.csv", "gap_bx.csv", "gap_by.csv",
             "tooth_mag.csv", "yoke_mag.csv")

_base = spm_build.SPMConfig()
TRIAL_CORE_OD = 89.0       # 定源：rotor_od 92 - 2×t_pm 1.5


def trial_cfg():
    """I2 全整直径配置：继承 Top-1 极弧/匝数/斜槽，唯一变更=全整直径与槽型定源。"""
    return replace(_base, stator_od=150.0, stator_id=94.0, airgap=1.0,
                   spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL,
                   slot_type="capsule",
                   slot_Bs0=1.0, slot_Hs0=0.5, slot_Bs1=1.0, slot_Hs1=1.0,
                   slot_Bs2=3.0, slot_Rs=1.50, slot_Hs2=16.0,
                   slot_r_step=48.5, yoke_min=12.0)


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
    """9 项几何前置（含 capsule 台阶齿宽），与 capsule_a_noload 同口径。"""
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
                checks=items, dims=dict(Bs0=b0, Hs0=cfg.slot_Hs0, Bs1=cfg.slot_Bs1,
                                        Hs1=cfg.slot_Hs1, Bs2=b2, Rs=rs,
                                        Hs2=cfg.slot_Hs2, r_step=r_step),
                areas=dict(slot_analytic=round(area, 3), slot_effective=round(eff, 3)))


def wire_summary(cfg) -> dict:
    """定源扁线双边对账 + 铜耗估算（反比于 E49 真机 P_cu，不冒充真机）。"""
    L = ipm_geom.coil_layers(cfg)
    auto = dict(x_range=list(L["x_range"]), y_outer=L["y_outer"],
                area_one_side_mm2=L["area_upper"])
    radial = WIRE_X_HI - WIRE_X_LO
    tang = WIRE_Y_OUTER - WIRE_GAP / 2.0
    a_one = round(radial * tang, 4)
    win = round(2.0 * a_one, 4)
    j_peak = IMAX_REF / a_one
    p_cu_est = P_CU_REF * WIN_REF / win
    return dict(
        shape="矩形扁线双边（关于 y=0 对称，顶部半圆留空）",
        radial_length_mm=round(radial, 4), tangential_width_mm=round(tang, 4),
        x_range=[WIRE_X_LO, WIRE_X_HI], y_outer=WIRE_Y_OUTER,
        gap_mm=WIRE_GAP, wall_mm=WIRE_SIDE_WALL,
        area_one_side_mm2=a_one, copper_window_two_sides_mm2=win,
        window_ratio_pct=round(100.0 * win / ipm_geom.slot_area_analytic(
            ipm_geom.slot_only(cfg)), 2),
        auto_coil_layers=auto,
        x_lo_patch=dict(from_mm=auto["x_range"][0], to_mm=WIRE_X_LO,
                        delta_mm=round(WIRE_X_LO - auto["x_range"][0], 4),
                        reason="定源 12.52 mm 径向长度；不改冻结的 ipm_geom.coil_layers"),
        imax_a=IMAX_REF, cps=CPS_TRIAL,
        J_peak_A_per_mm2=round(j_peak, 4),
        P_cu_baseline_W=P_CU_REF, P_cu_inv_area_est_W=round(p_cu_est, 2),
        P_cu_E19_extrap_W=P_CU_E19_EST,
        assumption="P_cu 两种估算均为 assumption=待验证（铜窗反比与 E19 域外推，"
                   "t_pm=1.5/g=1.0 超 E19 标定域 [0.65,0.96]），须 401 点真机确认；"
                   "扁线绝缘/BOM 待验证。",
    )


def probe_audit(cfg) -> dict:
    """核对 StatorOuter 解析期望与 ipm_m2_noload.probe_geometry 探针半径。"""
    gap_r, tooth_deg, r_lo, r_hi, yoke_r = m2n.probe_geometry(cfg)
    snap = spm_build.spm_snapshot(cfg)
    ring = math.pi * ((cfg.stator_od / 2.0) ** 2 - (cfg.stator_id / 2.0) ** 2)
    stator_outer = ring - cfg.slots * ipm_geom.slot_area_analytic(ipm_geom.slot_only(cfg))
    return dict(
        gap_r_mm=gap_r, tooth_angle_deg=tooth_deg, tooth_r_lo_mm=r_lo,
        tooth_r_hi_mm=r_hi, yoke_r_mm=yoke_r,
        band_r_mm=snap["band_r"], airgap_ring_inner_r_mm=snap["ring_inner_r"],
        airgap_ring_area_mm2=snap["ring_area"],
        StatorOuter_expect_mm2=round(stator_outer, 4),
        rotor_area_expect_mm2=snap["rotor_area"],
        n_sheets_expect=snap["n_sheets"],
        matches_brief=(abs(gap_r - 46.64) < 1e-9 and abs(yoke_r - 64.0) < 1e-9
                       and abs(snap["band_r"] - 46.5) < 1e-9),
    )


def check_only() -> int:
    cfg = trial_cfg()
    g = validate_capsule(cfg)
    w = wire_summary(cfg)
    p = probe_audit(cfg)
    out = dict(case="i2_integer_geom", date="2026-12-26",
               design=dict(stator_od=cfg.stator_od, stator_id=cfg.stator_id,
                           airgap=cfg.airgap, rotor_od=cfg.rotor_od,
                           spm_core_od=cfg.spm_core_od, t_pm=cfg.spm_pm_t,
                           pole_arc=cfg.pm_pole_arc, cps=cfg.conductors_per_slot,
                           skew=SKEW_SLOT, yoke_min=cfg.yoke_min),
               geometry=g, flat_wire=w, probe=p,
               note="opt-in I2 定源；冻结资产/梨形基线/平衡点 A 证据零改动；"
                    "判据未改、未 --freeze；解析预筛非 FEA 性能结论。")
    with open(GEOM_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("几何 %s（%d 项）" % (g["status"], len(g["checks"])))
    for c in g["checks"]:
        print("  [%s] %-24s %s %s %s" % (c["status"], c["name"], c["value"],
                                        c["op"], c["limit"]))
    print("扁线: %.4f × %.4f mm, 单条 %.4f mm², 双边 %.4f mm², 占槽 %.2f%%"
          % (w["radial_length_mm"], w["tangential_width_mm"],
             w["area_one_side_mm2"], w["copper_window_two_sides_mm2"],
             w["window_ratio_pct"]))
    print("探针: gap_r=%.4f yoke_r=%.4f band_r=%.4f StatorOuter=%.4f mm2"
          % (p["gap_r_mm"], p["yoke_r_mm"], p["band_r_mm"],
             p["StatorOuter_expect_mm2"]))
    print("JSON -> %s" % GEOM_JSON)
    return 0 if g["status"] == "PASS" and p["matches_brief"] else 1


_ORIG_COIL_LAYERS = ipm_geom.coil_layers


def _i2_coil_layers(cfg, shrink=0.86, gap=0.4, x_pad=0.23, y_pad=0.1248,
                    scale=1.0) -> dict:
    """临时替换 ipm_geom.coil_layers：仅把 x_lo 从自动扫描值改为定源 48.75。

    冻结的 ipm_geom.py 一字不改；其余 x_hi/y_outer/旋转/校验逻辑全部沿用原函数。
    """
    L = _ORIG_COIL_LAYERS(cfg, shrink=shrink, gap=gap, x_pad=x_pad,
                          y_pad=y_pad, scale=scale)
    xl, xh = L["x_range"]
    if abs(xl - AUTO_X_LO) > 1e-6 or abs(xh - WIRE_X_HI) > 1e-6:
        raise RuntimeError("coil_layers 自动结果与预期不符：%s" % (L["x_range"],))
    upper = [(WIRE_X_LO if abs(x - xl) < 1e-9 else x, y) for (x, y) in L["upper"]]
    lower = [(WIRE_X_LO if abs(x - xl) < 1e-9 else x, y) for (x, y) in L["lower"]]
    return dict(L, x_range=(WIRE_X_LO, xh), upper=upper, lower=lower,
                area_upper=ipm_geom.polygon_area(upper),
                area_lower=ipm_geom.polygon_area(lower))


def _audit_generated_coils(text: str) -> dict:
    """反旋转核验生成脚本中 96 条线圈边全部落在定源矩形内。"""
    block = text.split("COILS = [", 1)[1].split("\n]", 1)[0]
    rows = re.findall(r'\("(Coil_[TB]\d+)", "[TB]", \[(.*?)\]\)', block)
    if len(rows) != SLOTS * 2:
        raise RuntimeError("线圈边计数异常：%d（期望 %d）" % (len(rows), SLOTS * 2))
    angle = 360.0 / SLOTS
    max_err = 0.0
    for idx, (name, pts_src) in enumerate(rows):
        pts = [(float(a), float(b)) for a, b in re.findall(
            r"\(([-0-9.eE+]+), ([-0-9.eE+]+)\)", pts_src)]
        if len(pts) != 4:
            raise RuntimeError("%s 角点数异常：%d" % (name, len(pts)))
        slot = idx // 2
        a = math.radians(-slot * angle)
        ca, sa = math.cos(a), math.sin(a)
        xs = [x * ca - y * sa for x, y in pts]
        ys = [x * sa + y * ca for x, y in pts]
        max_err = max(max_err, abs(min(xs) - WIRE_X_LO), abs(max(xs) - WIRE_X_HI),
                      abs(max(abs(v) for v in ys) - WIRE_Y_OUTER))
    if max_err > 2e-5:
        raise RuntimeError("线圈定源反旋转核验失败：max_err=%.6g mm" % max_err)
    return dict(n_coils=len(rows), max_err_mm=round(max_err, 8),
                x_range=[WIRE_X_LO, WIRE_X_HI], y_outer=WIRE_Y_OUTER)


def gen() -> int:
    cfg = trial_cfg()
    os.makedirs(PTS_DIR, exist_ok=True)
    points = m2n.write_point_files(cfg, PTS_DIR)
    orig = ipm_geom.coil_layers
    ipm_geom.coil_layers = _i2_coil_layers
    try:
        for j in range(N_SLICES):
            p = slice_paths(j)
            cfg_j = replace(cfg, rotor_init_deg=p["angle_deg"])
            t1 = spm_build.build_script(cfg_j, aedt_out=p["aedt_m1"],
                                        case_tag="M1_SPM_%s_s%d" % (CASE, j),
                                        log_path=p["build_log"])
            audit = _audit_generated_coils(t1)
            with open(p["build_py"], "w", encoding="utf-8") as fh:
                fh.write(t1)
            compile(t1, p["build_py"], "exec")
            t2 = m2n.build_script(cfg_j, points, p["aedt_m1"], p["aedt_m2"],
                                  p["csvdir"], p["solve_log"])
            with open(p["solve_py"], "w", encoding="utf-8") as fh:
                fh.write(t2)
            compile(t2, p["solve_py"], "exec")
            print("slice%d %+7.4f° build %d lines / solve %d lines / "
                  "coils %d max_err=%.2g mm" %
                  (j, p["angle_deg"], t1.count("\n"), t2.count("\n"),
                   audit["n_coils"], audit["max_err_mm"]))
    finally:
        ipm_geom.coil_layers = orig
    print("compile OK; coil x_lo=%.2f mm; AEDT not started" % WIRE_X_LO)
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
    out = dict(case=CASE, date="2026-12-26",
               stage="E59 I2 全整直径 + Hs1=1 mm 三片斜槽 0.75 空载 401 点",
               geometry=validate_capsule(cfg), flat_wire=wire_summary(cfg),
               probe=probe_audit(cfg), csv_rows=info,
               checks=checks, verdict=verdict,
               criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                             cogging_max_nm=1.25, B_tooth_max=chk.B_TOOTH_MAX,
                             B_yoke_max=chk.B_YOKE_MAX, source="ipm_m2_check.py 未改"),
               evidence_paths=dict(
                   geom_json="projects/results/ipm8p48s/i2_integer_geom_2026-12-26.json",
                   check_json="projects/results/ipm8p48s/i2_integer_noload_check_2026-12-26.json",
                   source_csvdir="RUN_DIR/csv_spm_m2_" + CASE + "_avg",
                   source_slices=["RUN_DIR/csv_spm_m2_" + CASE + "_s%d" % j
                                  for j in range(N_SLICES)]),
               note="判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照；"
                    "无机器绝对路径。")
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
