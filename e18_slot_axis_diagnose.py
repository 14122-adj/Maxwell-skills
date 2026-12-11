#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E18 Bg 槽型轴复核（Hs1/Hs2 ±10% 解析预筛 + 1 次 401 点真机，KEEP，2026-12-11）

问题
----
E15 只算过槽口 Bs0 的 Carter 上限（+9.86% 不足），A 方案槽型
Bs1=1.0 / Hs2=16.5 / yoke_min=12.0 中**肩高 Hs1 与槽深 Hs2 对 Bg 的
单变量敏感度从未量化**。E16/E17 把 t 推到 0.96、极弧 0.82、cps=7 后
Bg=0.736933 T / BEMF=139.5534 V 双判据首次同窗（E17），但槽型轴仍为
"继承基线"的未验证假设。E18 验收口径（BACKLOG §8）：给出槽深/肩高对
Bg 的单变量敏感度；B_tooth ≤1.65 / B_yoke ≤1.45；失败留档、不改判据。

解析模型（一阶 Carter + 二阶铁磁阻上界，assumption=待验证）
-----------------------------------------------------------
一阶：Bg ∝ 1/kCarter(Bs0, g)。Hs1/Hs2 **不改槽口 Bs0，也不改气隙 g**，
故一阶 Carter 预测 Bg 变化 = 0 —— 这不是"无影响"，而是"一阶路径不经过
槽深/肩高"，二阶饱和效应只能由真机判定。
二阶：磁路比 R_fe/R_gap ~ g·μr·A_fe/(L_fe·A_gap)，用 μr=1000 保守估计
给出 ΔBg/Bg 上界；只作排序，不当结论。

机械可行性前置
--------------
* yoke = stator_od/2 − (stator_id/2 + Hs2) 必须 ≥ yoke_min=12.0。
  Hs2+10%=18.15 ⇒ yoke=10.35 < 12.0 → **排除，不做真机**。
* 线圈矩形边距 wall ≥0.20 mm；槽满率 fill ≤0.78（ipm_geom.slot_fill_factor）。

真机选点
--------
唯一机械可行的 Hs2 方向 = Hs2−10%（16.5→14.85，yoke 增厚 13.65）。
在 E17 黄金点 t=0.96 / arc=0.82 / cps=7 上只改这一个参数，其余冻结。

反自演硬约束
------------
* 解析只筛选；Bg/BEMF/B_tooth/B_yoke 一律由真机 CSV 独立重算。
* 判据 BG_RANGE / BEMF_RANGE / B_TOOTH_MAX / B_YOKE_MAX / COGGING_MAX_PCT
  全引用 ipm_m2_check.py，未改；FAIL 原样留档、不删数据。
* E18 验收口径 B_yoke ≤1.45 严于脚本 B_YOKE_MAX=1.50，两者都判定，
  验收以 1.45 为准（不改脚本常量）。
* 冻结资产零改动、不 --freeze；槽型轴是本脚本唯一新增变量轴。
* Hs2−10% 副作用（线圈面积 20.73→16.35 mm²）如实记录，本轮为空载磁路
  诊断、BEMF 由 cps 决定，铜耗不进本轮判据，标 assumption=待验证。

用法
----
    python e18_slot_axis_diagnose.py --prescreen  # Hs1/Hs2 ±10% 敏感度 -> JSON
    python e18_slot_axis_diagnose.py --gen        # 生成 M1/M2 脚本 + 点文件
    python e18_slot_axis_diagnose.py --build      # 真机建 M1（不求解）
    python e18_slot_axis_diagnose.py --solve      # 真机 M2 401 点 + 场探针
    python e18_slot_axis_diagnose.py --check      # 独立重算 + 判据 -> JSON + PNG
"""
from __future__ import annotations

import argparse
import json
import math
import os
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
import slot_profile  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = "D:/ANSYS_Run"
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")

# E17 黄金点（Bg/BEMF 双判据同窗，唯一可继承的最优设计点）
T_TRIAL = 0.96
ARC_TRIAL = 0.82
CPS_TRIAL = 7
TRIAL_CORE_OD = round(ipm_geom.IPMConfig().stator_id
                      - 2 * ipm_geom.IPMConfig().airgap - 2 * T_TRIAL, 4)
# E18 真机单变量：Hs2 −10%
HS2_BASE = 16.5
HS2_TRIAL = 14.85
HS1_BASE = 6.0
CASE = "A_t096a082c7_hs1485"
AEDT_M1 = RUN_DIR + "/SPM_8p48s_M1_" + CASE + ".aedt"
AEDT_M2 = RUN_DIR + "/SPM_8p48s_M2_" + CASE + ".aedt"
CSVDIR = RUN_DIR + "/csv_spm_m2_" + CASE
BUILD_SCRIPT = RUN_DIR + "/spm_m1_" + CASE + "_build.py"
BUILD_LOG = RUN_DIR + "/spm_m1_" + CASE + ".log"
SOLVE_SCRIPT = RUN_DIR + "/spm_m2_" + CASE + "_solve.py"
SOLVE_LOG = RUN_DIR + "/spm_m2_" + CASE + ".log"
PRE_JSON = os.path.join(RESULTS, "e18_slot_axis_prescreen_2026-12-11.json")
CHECK_JSON = os.path.join(RESULTS, "e18_hs1485_check_2026-12-11.json")
FIG = os.path.join(_HERE, "projects", "results", "figures", "2026-12-11",
                   "e18_slot_axis_401pt.png")

# E17 真机基线（唯一对照点，来自 e17_t096a082c7_check_2026-12-10.json）
E17_BG = 0.736933
E17_BEMF = 139.5534
E17_B_TOOTH = 1.1519
E17_B_YOKE = 1.1775
E17_COGGING = 1.6639
Yoke_LIMIT_E18 = 1.45  # E18 验收口径（严于 ipm_m2_check.B_YOKE_MAX=1.50，常量未改）

# 解析磁阻上界用的保守相对磁导率（assumption=待验证，只排序不定结论）
MU_R_IRON = 1000.0


def base_cfg():
    """E17 黄金点：t=0.96 / arc=0.82 / cps=7，槽型为 A 方案基线。"""
    base = spm_build.SPMConfig()
    return replace(base, spm_core_od=TRIAL_CORE_OD,
                   pm_pole_arc=ARC_TRIAL,
                   conductors_per_slot=CPS_TRIAL)


def trial_cfg():
    """E17 黄金点 + 唯一新变量 Hs2 16.5→14.85。"""
    return replace(base_cfg(), slot_Hs2=HS2_TRIAL)


def geometry_metrics(cfg):
    """从实际槽型独立重算几何派生量（不调用 derive_slot 反推覆盖实参）。"""
    sc = ipm_geom.slot_only(cfg)
    pts = slot_profile.pear_key_points(sc)
    area = slot_profile.pear_area_analytic(sc)
    eff = slot_profile.slot_effective_area(sc, area)
    radii = slot_profile.pear_radii(sc)
    coil = ipm_geom.coil_layers(cfg)
    fill = ipm_geom.slot_fill_factor(cfg, cps=cfg.conductors_per_slot,
                                     slot_area_mm2=eff)
    r_bore = cfg.stator_id / 2.0
    x4 = r_bore + cfg.slot_Hs2
    yoke = cfg.stator_od / 2.0 - x4
    straight = radii["x3"] - radii["x2"]
    shoulder = radii["x2"] - (r_bore + cfg.slot_Hs0)
    coil_area = coil["area_upper"] + coil["area_lower"]
    return dict(
        Hs1=cfg.slot_Hs1, Hs2=cfg.slot_Hs2, Rs=cfg.slot_Rs, Bs2=cfg.slot_Bs2,
        slot_area_mm2=round(area, 4), slot_effective_mm2=round(eff, 4),
        yoke_mm=round(yoke, 4), straight_mm=round(straight, 4),
        shoulder_mm=round(shoulder, 4), coil_area_mm2=round(coil_area, 4),
        coil_wall_mm=round(coil["wall_mm"], 4),
        fill_factor=round(fill["fill"], 4),
        pts=pts,
        yoke_ok=bool(yoke >= cfg.yoke_min),
        coil_ok=bool(coil["wall_mm"] >= 0.20 - 1e-9),
        fill_ok=bool(fill["fill"] <= 0.78),
    )


def carter_k(b0, g=0.675, tau=6.0868):
    """E15 g4_bg_diagnose.py 同款 Carter 系数。槽口不变则 k 逐位不变。"""
    gamma = (2.0 / math.pi) * (
        math.atan(b0 / (2.0 * g))
        + (g / (2.0 * b0)) * math.log(1.0 + (b0 / (2.0 * g)) ** 2))
    return tau / (tau - b0 * gamma)


def magnetic_upper_bound(cfg, m_base):
    """二阶铁磁阻变化的 Bg 相对上界（只排序，assumption=待验证）。

    R_fe/R_gap ≈ g·μr·A_fe/(L_fe·A_gap)，A_fe 用线圈矩形面积代理，
    L_fe 用 (齿直身 + 肩高 + yoke) 代理；ΔBg/Bg ≈ −ΔR_fe/(R_gap+R_fe)。
    这是量级估计，不是 FEA 结论。
    """
    gap = cfg.airgap
    a_gap = math.pi * cfg.stator_id / cfg.poles * cfg.stack_length
    a_fe = m_base["coil_area_mm2"] * cfg.poles  # 粗略：每极一份等效导磁截面
    l_fe = m_base["straight_mm"] + m_base["shoulder_mm"] + m_base["yoke_mm"]
    r_fe_over_rg = gap * MU_R_IRON * a_fe / (l_fe * a_gap)
    return round(r_fe_over_rg, 5)


def prescreen():
    """Hs1/Hs2 各 ±10% 四点解析敏感度 + 机械可行性，写 JSON。"""
    base = base_cfg()
    m0 = geometry_metrics(base)
    k0 = carter_k(base.slot_Bs0, base.airgap)
    rfe0 = magnetic_upper_bound(base, m0)

    variants = []
    for axis, key, delta in (("Hs1", "slot_Hs1", 1.10),
                             ("Hs1", "slot_Hs1", 0.90),
                             ("Hs2", "slot_Hs2", 1.10),
                             ("Hs2", "slot_Hs2", 0.90)):
        val = round(getattr(base, key) * delta, 4)
        cfg = replace(base, **{key: val})
        m = geometry_metrics(cfg)
        k = carter_k(cfg.slot_Bs0, cfg.airgap)
        rfe = rfe0 * (m["coil_area_mm2"] / m0["coil_area_mm2"]) * (
            (m["straight_mm"] + m["shoulder_mm"] + m["yoke_mm"]) /
            (m0["straight_mm"] + m0["shoulder_mm"] + m0["yoke_mm"]))
        # 一阶 Carter 路径：槽口不变 -> ΔBg=0；二阶上界：ΔR_fe/(R_gap+R_fe)
        bg_first_order_pct = 100.0 * (k0 / k - 1.0)
        bg_second_bound_pct = -100.0 * (rfe - rfe0) / (1.0 + rfe0)
        mech_ok = m["yoke_ok"] and m["coil_ok"] and m["fill_ok"]
        variants.append(dict(
            axis=axis, value_mm=val, delta_pct=round((delta - 1) * 100, 2),
            geometry=m,
            carter_k=round(k, 6),
            bg_first_order_pct=round(bg_first_order_pct, 6),
            bg_second_order_bound_pct=round(bg_second_bound_pct, 4),
            bg_est_T=round(E17_BG * (1.0 + bg_second_bound_pct / 100.0), 6),
            r_fe_over_rgap=round(rfe, 5),
            mechanical_ok=bool(mech_ok),
            verdict=("FEASIBLE" if mech_ok else "REJECTED"),
            reject_reason=(
                None if mech_ok else
                "; ".join([n for n, ok in (("yoke < yoke_min", m["yoke_ok"]),
                                           ("coil wall < 0.20", m["coil_ok"]),
                                           ("fill > 0.78", m["fill_ok"]))
                           if not ok]))))

    feasible = [v for v in variants if v["verdict"] == "FEASIBLE"]
    # 真机选 Hs2−10%：唯一机械可行的 Hs2 方向，几何改动最大、B_yoke 更安全
    chosen = next(v for v in feasible if v["axis"] == "Hs2" and v["value_mm"] == HS2_TRIAL)
    out = dict(
        case="E18_slot_axis_prescreen", date="2026-12-11",
        purpose=("量化 A 方案槽型肩高 Hs1 / 槽深 Hs2 各 ±10% 对 Bg 的单变量敏感度；"
                 "E15 只算过槽口 Bs0 的 Carter 上限，槽深/肩高从未单独量化"),
        baseline=dict(point="E17 黄金点 t=0.96/arc=0.82/cps=7", core_od=TRIAL_CORE_OD,
                      Bg=E17_BG, BEMF=E17_BEMF, B_tooth=E17_B_TOOTH,
                      B_yoke=E17_B_YOKE, cogging=E17_COGGING,
                      evidence="projects/results/ipm8p48s/"
                               "e17_t096a082c7_check_2026-12-10.json"),
        model=dict(
            first_order="Bg ∝ 1/kCarter(Bs0,g)；Hs1/Hs2 不改 Bs0/g ⇒ 一阶 ΔBg=0",
            second_order=("R_fe/R_gap ≈ g·μr·A_fe/(L_fe·A_gap)，μr=%d 保守估计；"
                          "ΔBg/Bg ≈ −ΔR_fe/(1+R_fe/R_gap)，只排序不定结论"
                          % int(MU_R_IRON)),
            r_fe_over_rgap_baseline=rfe0,
            assumption=("待验证：一阶 Carter 不经槽深/肩高是几何事实，"
                        "二阶铁磁阻上界仅为量级；Bg 真值一律由 401 点 CSV 重算")),
        carter_baseline=round(k0, 6),
        variants=variants, feasible_count=len(feasible), total=len(variants),
        decision=dict(
            chosen_axis="Hs2", chosen_value_mm=HS2_TRIAL,
            chosen_delta_pct=-10.0, chosen_case=CASE,
            reason=("Hs2+10%(18.15) 使 yoke=10.35 < yoke_min=12.0 机械不可行，"
                    "唯一可行 Hs2 方向是 −10%；槽深改动幅度(1.65mm)大于肩高(0.6mm)，"
                    "信息量更高；yoke 增厚到 13.65 使 B_yoke 下降、不引入新 FAIL"),
            side_effect=("线圈面积 20.726→16.352 mm²(−21.1%)，槽面积 "
                         "47.886→42.111 mm²(−12.1%)；本轮为空载磁路诊断、"
                         "BEMF 由 cps=7 决定，铜耗不进判据，assumption=待验证")),
        criteria=dict(Bg_range=list(chk.BG_RANGE), BEMF_range=list(chk.BEMF_RANGE),
                      B_tooth_max=chk.B_TOOTH_MAX,
                      B_yoke_max_script=chk.B_YOKE_MAX, B_yoke_max_E18=Yoke_LIMIT_E18,
                      source="ipm_m2_check.py（未改）+ BACKLOG §8 E18 验收口径"),
        honesty=("解析只筛选、不填 FEA 结论；Bg/BEMF/B_tooth/B_yoke 由真机 "
                 "gap_mag/tooth_mag/yoke_mag/flux CSV 独立重算，失败留档不改判据"),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(PRE_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("carter_k baseline = %.6f; R_fe/R_gap baseline = %.5f" % (k0, rfe0))
    for v in variants:
        print("  %s %s=%-7.2f  yoke=%-6.2f coil=%-7.3f fill=%-6.4f "
              "d1st=%+7.4f%% d2nd_bound=%+7.4f%%  %s" %
              (v["axis"], v["axis"], v["value_mm"], v["geometry"]["yoke_mm"],
               v["geometry"]["coil_area_mm2"], v["geometry"]["fill_factor"],
               v["bg_first_order_pct"], v["bg_second_order_bound_pct"],
               v["verdict"]))
    print("chosen: Hs2 %.2f (case=%s), feasible %d/%d" %
          (HS2_TRIAL, CASE, len(feasible), len(variants)))
    print("JSON -> %s" % PRE_JSON)
    return out


def gen():
    """生成 E17 点 + Hs2−10% 的 M1/M2 脚本 + 点文件（不调用 AEDT）。"""
    cfg = trial_cfg()
    text1 = spm_build.build_script(cfg, aedt_out=AEDT_M1,
                                   case_tag="M1_SPM_" + CASE,
                                   log_path=BUILD_LOG)
    with open(BUILD_SCRIPT, "w", encoding="utf-8") as fh:
        fh.write(text1)
    compile(text1, BUILD_SCRIPT, "exec")
    points = m2n.write_point_files(cfg, CSVDIR + "/pts")
    text2 = m2n.build_script(cfg, points, AEDT_M1, AEDT_M2, CSVDIR, SOLVE_LOG)
    with open(SOLVE_SCRIPT, "w", encoding="utf-8") as fh:
        fh.write(text2)
    compile(text2, SOLVE_SCRIPT, "exec")
    snap = spm_build.spm_snapshot(cfg)
    geo = geometry_metrics(cfg)
    print("case=%s core=%.4f t=%.2f arc=%.2f cps=%d Hs2=%.2f yoke=%.2f "
          "band=%.4f (M1 %d lines)" %
          (CASE, snap["core_od"], T_TRIAL, ARC_TRIAL, CPS_TRIAL,
           geo["Hs2"], geo["yoke_mm"], snap["band_r"], text1.count("\n")))
    print("BUILD -> %s  SOLVE -> %s" % (BUILD_SCRIPT, SOLVE_SCRIPT))
    print("compile OK; AEDT not started")
    return 0


def _run(script, log_path):
    os.makedirs(RUN_DIR, exist_ok=True)
    rc = subprocess.call([AEDT, "-RunScriptAndExit", script])
    print("ansysedt rc=%d" % rc)
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
        print("\n".join(lines[-14:]))
    except OSError as exc:
        print("log unavailable: %s" % exc)
    return rc


def check():
    """独立重算 Bg/BEMF/B_tooth/B_yoke/齿槽 + 单变量敏感度 + 判据。"""
    cfg = trial_cfg()
    gap = chk.gap_block(CSVDIR, cfg)
    tooth = chk.tooth_block(CSVDIR, cfg)
    yoke = chk.yoke_block(CSVDIR, cfg)
    bemf = chk.bemf_block(CSVDIR)
    if gap is None:
        raise SystemExit("gap_mag.csv 缺失或不可解析：%s（FEA 未完成？）" % CSVDIR)
    tq_path = os.path.join(CSVDIR, "tq_noload.csv")
    if not os.path.isfile(tq_path):
        raise SystemExit("tq_noload.csv 缺失：%s" % tq_path)
    import ingest_fea as ing
    t, cols = ing.load_maxwell_csv(tq_path)
    umap = ing._units_by_column(tq_path)
    key = next((k for k in cols
                if "torque" in k.lower()
                or (umap.get(k, "") or "").lower().replace(" ", "") in
                ("newtonmeter", "mnewtonmeter")), list(cols)[0])
    scale = chk.torque_scale(umap.get(key, ""))
    tq = [v * scale for v in cols[key]]
    tq_st = chk.pp_ct(t, tq)
    cog_pct = 100.0 * tq_st["pp"] / chk.TORQUE_RATED

    bg = gap["b_max"]
    bemf_v = bemf["phase_rms_mean"]
    bt = tooth["b_max"] if tooth else None
    by = yoke["b_max"] if yoke else None
    checks = [
        dict(name="Bg ∈ 0.70–0.90 T (E18, 未改)", value=bg,
             limit=list(chk.BG_RANGE), op="in", status=gap["verdict"]),
        dict(name="BEMF RMS ∈ 118–145 V (未改)", value=bemf_v,
             limit=list(chk.BEMF_RANGE), op="in",
             status="PASS" if chk.BEMF_RANGE[0] <= bemf_v <= chk.BEMF_RANGE[1]
             else "FAIL"),
        dict(name="B_tooth ≤ 1.65 T (未改)", value=bt,
             limit=chk.B_TOOTH_MAX, op="<=",
             status=tooth["verdict"] if tooth else "MISSING"),
        dict(name="B_yoke ≤ 1.45 T (E18 验收口径)", value=by,
             limit=Yoke_LIMIT_E18, op="<=",
             status="PASS" if (by is not None and by <= Yoke_LIMIT_E18)
             else "MISSING" if by is None else "FAIL"),
        dict(name="B_yoke ≤ 1.50 T (脚本常量, 未改)", value=by,
             limit=chk.B_YOKE_MAX, op="<=",
             status=yoke["verdict"] if yoke else "MISSING"),
        dict(name="齿槽峰峰 ≤ 5% (1.25 N·m)", value=tq_st["pp"],
             limit=chk.COGGING_MAX_PCT, op="<=",
             status="PASS" if cog_pct <= chk.COGGING_MAX_PCT else "FAIL"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    # E18 核心目标：Hs2 −10% 单变量后 Bg 仍在窗 + B_tooth/B_yoke 两条磁密上限
    core_bg = checks[0]["status"] == "PASS"
    core_bt = checks[2]["status"] == "PASS"
    core_by = checks[3]["status"] == "PASS"
    core = "PASS" if (core_bg and core_bt and core_by) else "FAIL"

    m = geometry_metrics(cfg)
    with open(PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    chosen = next(v for v in pre["variants"]
                  if v["axis"] == "Hs2" and v["value_mm"] == HS2_TRIAL)
    bg_delta_pct = 100.0 * (bg / E17_BG - 1.0)
    out = dict(
        case="E18_hs1485", date="2026-12-11",
        e18_core_objective=dict(
            definition=("Hs2 −10% 单变量后 Bg∈0.70–0.90 且 B_tooth≤1.65 "
                        "且 B_yoke≤1.45（BACKLOG §8 E18 验收口径）"),
            bg_pass=core_bg, b_tooth_pass=core_bt, b_yoke_pass=core_by,
            verdict=core,
            note=("齿槽 %.4f N·m 为 E16/E17 遗留（E17 %.4f），不属 E18 验收范围；"
                  "全项 verdict=%s 如实留档、判据未改" % (tq_st["pp"], E17_COGGING, verdict))),
        stage=("E18 Bg 槽型轴复核：E17 黄金点 t=0.96/arc=0.82/cps=7 上"
               "只改 Hs2 16.5→14.85（−10%），401 点空载 + 场探针"),
        geometry=dict(core_od=TRIAL_CORE_OD, pm_t=T_TRIAL, pole_arc=ARC_TRIAL,
                      cps=CPS_TRIAL, airgap=cfg.airgap, stator_od=cfg.stator_od,
                      stator_id=cfg.stator_id, slot_Hs1=HS1_BASE, slot_Hs2=HS2_TRIAL,
                      yoke_mm=m["yoke_mm"], slot_area_mm2=m["slot_area_mm2"],
                      coil_area_mm2=m["coil_area_mm2"], fill_factor=m["fill_factor"],
                      delta_vs_e17="Hs2 16.5→14.85（−10%）；t/极弧/cps/气隙/叠厚全冻结"),
        solve=dict(flag="ANALYZE_OK", csvdir=CSVDIR, log=SOLVE_LOG, aedt=AEDT_M2),
        probe=dict(points=gap["n_points"], t_last_s="0.02s",
                   r_mm=round(gap["r_at_peak_mm"], 4),
                   tooth_points=tooth["n_points"] if tooth else None,
                   yoke_points=yoke["n_points"] if yoke else None,
                   unit="CSV 点坐标 m，导入×1000→mm"),
        flux_density=dict(gap=gap, tooth=tooth, yoke=yoke),
        bemf=dict(phase_rms_mean=bemf_v, line_thd_max=bemf["line_thd_max"]),
        cogging=dict(unit=umap.get(key, ""), scale=scale, pp_nm=tq_st["pp"],
                     max_nm=tq_st["max"], min_nm=tq_st["min"], pct=cog_pct,
                     window_samples=tq_st["n"]),
        sensitivity=dict(
            axis="Hs2 (槽深)", delta_pct=-10.0,
            e17_Bg=E17_BG, e18_Bg=bg, bg_delta_pct=round(bg_delta_pct, 4),
            analytic_first_order_pct=chosen["bg_first_order_pct"],
            analytic_second_bound_pct=chosen["bg_second_order_bound_pct"],
            analytic_bg_est_T=chosen["bg_est_T"],
            real_vs_analytic_pct=round(
                (bg / chosen["bg_est_T"] - 1) * 100, 4),
            interpretation=("一阶 Carter 不经槽深（Δ=0）；真机 ΔBg=%+.4f%% "
                            "是二阶齿/yoke 饱和的净效应。Bg 对槽深的单变量"
                            "敏感度由本值定量给出。" % bg_delta_pct),
            assumption=("待验证：单点样本（−10%）只给该方向的局部敏感度，"
                        "+10% 因 yoke<yoke_min 机械不可行，无法做对称差分")),
        comparison=dict(
            e17_Bg=E17_BG, e17_BEMF=E17_BEMF, e17_B_tooth=E17_B_TOOTH,
            e17_B_yoke=E17_B_YOKE,
            e18_Bg=bg, e18_BEMF=bemf_v, e18_B_tooth=bt, e18_B_yoke=by,
            bg_delta_pct=round(bg_delta_pct, 4),
            bemf_delta_pct=round((bemf_v / E17_BEMF - 1) * 100, 4),
            b_tooth_delta_pct=round((bt / E17_B_TOOTH - 1) * 100, 4) if bt else None,
            b_yoke_delta_pct=round((by / E17_B_YOKE - 1) * 100, 4) if by else None),
        checks=checks, verdict=verdict,
        note=("判据未改、失败留档；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽。"
              "Hs2−10% 使线圈面积 −21.1%，本轮空载磁路诊断不含铜耗判据，"
              "标 assumption=待验证。25 N·m 冻结基线不与此单片空载口径直接比较。"),
        evidence=("%s/{gap_mag,gap_bx,gap_by,tooth_mag,yoke_mag,tq_noload,flux_*}.csv"
                  % CSVDIR),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(CHECK_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("Bg=%.6f T (E17 %.6f, %+.4f%%)  BEMF=%.4f V" %
          (bg, E17_BG, bg_delta_pct, bemf_v))
    print("B_tooth=%s  B_yoke=%s (E18 limit 1.45)" % (bt, by))
    for c in checks:
        print("  %-34s %-12s %s" % (c["name"], str(c["value"]), c["status"]))
    print("E18 core objective = %s ; overall(all 6) = %s" % (core, verdict))
    print("JSON -> %s" % CHECK_JSON)
    _plot(out)
    return 0 if core == "PASS" else 1


def _plot(out):
    """槽型轴解析敏感度 + 真机落点 + 判据线，dpi180 + 单位标注。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"):
        try:
            plt.rcParams["font.sans-serif"] = [name]
            break
        except Exception:
            continue
    plt.rcParams["axes.unicode_minus"] = False
    with open(PRE_JSON, encoding="utf-8") as fh:
        pre = json.load(fh)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    fig.suptitle("E18 槽型轴单变量复核：Hs2 −10%，E17 黄金点 401 点真机", fontsize=12)

    ax = axes[0]
    axes_names = ["Hs1 +10%", "Hs1 −10%", "Hs2 +10%", "Hs2 −10%"]
    vals = [(v["bg_first_order_pct"], v["bg_second_order_bound_pct"])
            for v in pre["variants"]]
    xs = range(4)
    ax.bar([x - 0.18 for x in xs], [v[0] for v in vals], 0.36,
           label="一阶 Carter ΔBg%", color="#1f77b4")
    ax.bar([x + 0.18 for x in xs], [v[1] for v in vals], 0.36,
           label="二阶铁磁阻上界%", color="#9467bd")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(list(xs)); ax.set_xticklabels(axes_names, fontsize=8)
    ax.set_ylabel("Bg 变化 (%)"); ax.set_title("解析预筛：四方向敏感度")
    ax.legend(fontsize=7)

    ax = axes[1]
    ax.plot([-10], [out["sensitivity"]["e17_Bg"]], "ks", ms=10, label="E17 基线 Hs2=16.5")
    ax.plot([-10], [out["sensitivity"]["e18_Bg"]], "r*", ms=17,
            label="E18 真机 Hs2=14.85")
    ax.axhline(0.90, color="#d62728", ls=":", label="Bg 上限 0.90 T")
    ax.axhline(0.70, color="#d62728", ls="--", label="Bg 下限 0.70 T")
    ax.set_xlim(-12, -8); ax.set_xlabel("Hs2 相对基线变化 (%)")
    ax.set_ylabel("气隙磁密 Bg (T)"); ax.set_title("Bg 单变量敏感度")
    ax.legend(fontsize=7, loc="upper left")

    ax = axes[2]
    labels = ["Bg (T)", "B_tooth (T)", "B_yoke (T)", "BEMF (V)"]
    e17 = [out["comparison"]["e17_Bg"], out["comparison"]["e17_B_tooth"],
           out["comparison"]["e17_B_yoke"], out["comparison"]["e17_BEMF"]]
    e18 = [out["comparison"]["e18_Bg"], out["comparison"]["e18_B_tooth"],
           out["comparison"]["e18_B_yoke"], out["comparison"]["e18_BEMF"]]
    xs = range(4)
    ax.bar([x - 0.18 for x in xs], e17, 0.36, label="E17 基线", color="#1f77b4")
    ax.bar([x + 0.18 for x in xs], e18, 0.36, label="E18 Hs2−10%", color="#2ca02c")
    ax.set_xticks(list(xs)); ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("数值（各自单位见图例）"); ax.set_title("真机四量对照")
    ax.legend(fontsize=7)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, dpi=180)
    plt.close(fig)
    print("PNG -> %s" % FIG)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prescreen", action="store_true")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.prescreen:
        prescreen()
    if args.gen:
        return gen()
    if args.build:
        return _run(BUILD_SCRIPT, BUILD_LOG)
    if args.solve:
        return _run(SOLVE_SCRIPT, SOLVE_LOG)
    if args.check:
        return check()
    if not any(vars(args).values()):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
