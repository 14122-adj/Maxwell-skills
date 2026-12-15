#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一参数化建模入口 —— BACKLOG B3（用户 2026-12-03 19:19 点名）

设计约束（不得违反）
--------------------
1. **不走 AEDT 原生变量参数化**：梨形槽 11 点轮廓是 7 尺寸推导结果（含
   ``Rs = Bs2/2`` 相切约束），改成 ``$`` 变量会丢掉约束保证，出错时只知
   "模型无效"、不知哪条破了。本入口在 CPython 侧把 6 组参数装配成
   ``SPMConfig``，**8 项几何校验前置**，任一 FAIL 拒绝建模并逐项打印
   名称 / 实测 / 限值 / 判据，之后才调用冻结的 ``spm_build.build_script``。
2. **不改冻结资产**：``ipm_geom.py`` / ``spm_build.py`` / ``slot_profile.py``
   在 guard 白名单（45 文件）内。本文件只 import、不修改。
3. **8 项校验用实际尺寸**：``derive_slot`` 从 ``wire_diameter_mm`` /
   ``yoke_min`` 反推槽尺寸，会忽略 CLI 传入的 ``Bs2`` / ``Hs2``。因此校验
   函数在 ``cfg`` 上用用户实际给的槽尺寸独立重算，不调用 ``derive_slot``。
   ``build_script`` 内部的 ``derive_slot`` 只用于日志期望值，几何点由
   ``slot_only(cfg)`` 生成，二者口径差写入证据 JSON 的 ``derive_expect``。

6 组参数
--------
stator  定子：--stator-od / --stator-id / --airgap / --stack / --slots / --poles
slot    槽型 7 尺寸：--Bs0 --Hs0 --Bs1 --Hs1 --Bs2 --Rs --Hs2 --yoke-min
winding 绕组：--cps --coil-pitch --layers --wire-diam --wind-wire
rotor   转子工况：--tpm --pole-arc --glue-gap --rotor-id --init-deg
execute 执行：--imax --phi --freq --stop --dt --case --run
validate 校验/输出：--json --check-only --quiet

用法
----
    # 只校验 + 生成脚本（不碰 AEDT，CI 友好）
    python run_motor.py --case probe --json projects/results/ipm8p48s/param_probe.json
    # 端到端：校验 → 生成 → 建模 → 401 点求解 → 摘要
    python run_motor.py --Bs2 3.8 --tpm 0.65 --cps 8 --case bs38 --run

基线（12-03 27 冻结，证据 m2_noload_spm_A_t065c8_fields.json）
---------------------------------------------------------------
core_od 90.35 / t_pm 0.65 / 极弧 0.90 / cps 8 / Bs1 1.0 / Hs2 16.5 / yoke 12.0
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, replace

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.join(_HERE, "projects", "IPM_8p48s")
_SCRIPTS = os.path.join(_HERE, "scripts")
for _p in (_PROJ, _SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ipm_geom  # noqa: E402
import slot_profile  # noqa: E402
import spm_build  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
RUN_DIR = spm_build.RUN_DIR
AEDT = spm_build.AEDT

# 与 ipm_geom 同源的物理常数（不复制第二份数值，直接引用）
RHO_CU_75 = ipm_geom.RHO_CU_75
K_FE = ipm_geom.K_FE

GROUPS = ("stator", "slot", "winding", "rotor", "execute", "validate")


@dataclass(frozen=True)
class ParamSpec:
    """一条 CLI 参数的规格：组 / 默认值 / 合法区间 / 含义。"""

    group: str
    default: object
    typ: type
    unit: str
    lo: float | None
    hi: float | None
    help: str

    def check_range(self, value):
        """返回 None 表示合法，否则返回越界描述。"""
        if self.lo is None and self.hi is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "非数值"
        if self.lo is not None and value < self.lo:
            return "低于下限 %s" % self.lo
        if self.hi is not None and value > self.hi:
            return "高于上限 %s" % self.hi
        return None


# 6 组参数全量规格。默认值为 12-03 §7.6 冻结基线（cps=8 / t_pm=0.65 / ap=0.90）。
SPECS: dict[str, ParamSpec] = {
    # ---- stator ----
    "stator-od": ParamSpec("stator", 150.0, float, "mm", 50.0, 500.0, "定子外径"),
    "stator-id": ParamSpec("stator", 93.0, float, "mm", 30.0, 400.0, "定子内径"),
    "airgap": ParamSpec("stator", 0.675, float, "mm", 0.2, 3.0, "气隙"),
    "stack": ParamSpec("stator", 160.0, float, "mm", 20.0, 500.0, "叠长"),
    "slots": ParamSpec("stator", 48, int, "个", 6, 144, "槽数"),
    "poles": ParamSpec("stator", 8, int, "个", 2, 48, "极数（须偶数）"),
    # ---- slot（槽型 7 尺寸 + 轭厚）----
    "Bs0": ParamSpec("slot", 1.0, float, "mm", 0.2, 6.0, "槽口宽"),
    "Hs0": ParamSpec("slot", 0.5, float, "mm", 0.0, 3.0, "颈高"),
    "Bs1": ParamSpec("slot", 1.0, float, "mm", 0.2, 8.0, "肩宽"),
    "Hs1": ParamSpec("slot", 6.0, float, "mm", 0.5, 20.0, "斜肩高"),
    "Bs2": ParamSpec("slot", 3.5, float, "mm", 0.5, 12.0, "槽身宽"),
    "Rs": ParamSpec("slot", None, float, "mm", 0.1, 6.0,
                    "槽底半径；None=自动取 Bs2/2（相切恒等式）"),
    "Hs2": ParamSpec("slot", 16.5, float, "mm", 2.0, 40.0, "槽深"),
    "yoke-min": ParamSpec("slot", 12.0, float, "mm", 4.0, 40.0, "轭厚下限"),
    # ---- winding ----
    "cps": ParamSpec("winding", 8, int, "根/槽", 2, 40, "每槽导体数（每相匝数=极数×2×cps/2）"),
    "coil-pitch": ParamSpec("winding", 5, int, "槽距", 1, 24, "线圈节距"),
    "layers": ParamSpec("winding", 2, int, "层", 1, 2, "绕组层数"),
    "wire-diam": ParamSpec("winding", 1.5, float, "mm", 0.3, 4.0, "槽定标线径"),
    "wind-wire": ParamSpec("winding", 1.35, float, "mm", 0.3, 4.0, "制造绕线线径（不进 FEA）"),
    # ---- rotor / 工况 ----
    "tpm": ParamSpec("rotor", 0.65, float, "mm", 0.1, 5.0, "贴片厚度（反算 spm_core_od）"),
    "pole-arc": ParamSpec("rotor", 0.90, float, "系数", 0.5, 0.98, "极弧系数"),
    "glue-gap": ParamSpec("rotor", 0.02, float, "mm", 0.0, 0.2, "贴片装配胶缝"),
    "rotor-id": ParamSpec("rotor", 30.0, float, "mm", 5.0, 100.0, "轴孔直径"),
    "init-deg": ParamSpec("rotor", 0.0, float, "deg", -15.0, 15.0, "转子初始机械角（斜槽切片）"),
    "imax": ParamSpec("execute", 13.856, float, "A", 0.1, 100.0, "峰值相电流"),
    "phi": ParamSpec("execute", 0.0, float, "deg", -180.0, 180.0, "电流相对反相点偏移"),
    "freq": ParamSpec("execute", 100.0, float, "Hz", 1.0, 1000.0, "电频率"),
    "stop": ParamSpec("execute", "0.02s", str, "s", None, None, "求解停止时间"),
    "dt": ParamSpec("execute", "0.00005s", str, "s", None, None, "求解时间步"),
    "case": ParamSpec("execute", "default", str, "-", None, None, "case 名（CSV/JSON/AEDT 后缀）"),
    "run": ParamSpec("execute", False, bool, "-", None, None, "真机建模+401 点求解"),
    "check-only": ParamSpec("validate", False, bool, "-", None, None, "只校验不生成脚本"),
    "json": ParamSpec("validate", None, str, "path", None, None, "证据 JSON 输出路径"),
    "quiet": ParamSpec("validate", False, bool, "-", None, None, "静默模式"),
}


def defaults() -> dict:
    return {k: s.default for k, s in SPECS.items()}


def build_config(v: dict):
    """把 6 组参数装配成 SPMConfig。t_pm → spm_core_od 反算，单一来源。"""
    stator_id = v["stator-id"]
    airgap = v["airgap"]
    rotor_od = stator_id - 2.0 * airgap
    core_od = rotor_od - 2.0 * v["tpm"]
    rs = v["Rs"] if v["Rs"] is not None else v["Bs2"] / 2.0
    return replace(
        spm_build.SPMConfig(),
        poles=v["poles"],
        slots=v["slots"],
        stator_od=v["stator-od"],
        stator_id=stator_id,
        airgap=airgap,
        stack_length=v["stack"],
        slot_Bs0=v["Bs0"],
        slot_Hs0=v["Hs0"],
        slot_Bs1=v["Bs1"],
        slot_Hs1=v["Hs1"],
        slot_Bs2=v["Bs2"],
        slot_Rs=rs,
        slot_Hs2=v["Hs2"],
        yoke_min=v["yoke-min"],
        coil_pitch=v["coil-pitch"],
        layers=v["layers"],
        conductors_per_slot=v["cps"],
        wire_diameter_mm=v["wire-diam"],
        wind_wire_mm=v["wind-wire"],
        rotor_id=v["rotor-id"],
        spm_core_od=core_od,
        pm_pole_arc=v["pole-arc"],
        pm_glue_gap=v["glue-gap"],
        rotor_init_deg=v["init-deg"],
    )


def validate_geometry(cfg, values: dict | None = None) -> dict:
    """8 项几何校验前置 —— 用 cfg 上的**实际尺寸**重算，不调用 derive_slot。

    对应 BACKLOG B3 验收口径："非法组合被拒并打印哪一项/实测/限值"。
    8 项与 ipm_geom.derive_slot 的 8 条 checks 同口径，但取值来自用户
    传入的槽尺寸，避免 derive_slot 的反推把 Bs2/Hs2 覆盖掉。
    """
    r_bore = cfg.stator_id / 2.0
    r_out = cfg.stator_od / 2.0
    tau_bore = math.pi * cfg.stator_id / cfg.slots
    b_tooth_min = cfg.Bg_assumed * tau_bore / (cfg.B_tooth_limit * K_FE)

    b0, h0, b1, h1, b2, rs, h2 = (
        cfg.slot_Bs0, cfg.slot_Hs0, cfg.slot_Bs1, cfg.slot_Hs1,
        cfg.slot_Bs2, cfg.slot_Rs, cfg.slot_Hs2,
    )

    # 槽口 / x1 处齿宽
    tooth_bore = tau_bore - b0
    tau_x1 = 2.0 * math.pi * (r_bore + h0) / cfg.slots
    tooth_x1 = tau_x1 - b1

    # 沿槽深扫齿宽与齿磁密（与 derive_slot 同一 201 点网格）
    r_x2 = r_bore + h0 + h1
    tooth = []
    for i in range(201):
        r = (r_bore + h0) + (r_x2 - r_bore - h0) * i / 200.0
        w = b1 + (b2 - b1) * i / 200.0
        t = 2.0 * math.pi * r / cfg.slots - w
        tooth.append((r, t, cfg.Bg_assumed * tau_bore / (t * K_FE)))
    t_min = min(tooth, key=lambda x: x[1])

    # 轭厚 / 轭磁密（用实际 Hs2）
    h_yoke = r_out - (r_bore + h2)
    tau_pole = math.pi * cfg.stator_id / cfg.poles
    phi_pole = cfg.Bg_assumed * tau_pole * cfg.stack_length * 1e-6
    b_yoke = phi_pole / (2.0 * h_yoke * 1e-3 * cfg.stack_length * 1e-3 * K_FE)

    # 槽面积（实际轮廓，唯一顶点源 slot_profile）
    sc = ipm_geom.slot_only(cfg)
    area = slot_profile.pear_area_analytic(sc)
    eff_area = slot_profile.slot_effective_area(sc, area)

    # 铜耗预算反算所需槽面积
    y = cfg.coil_pitch
    l_end = 0.5 * y * tau_bore + 15.0
    l_turn = 2.0 * (cfg.stack_length + l_end) * 1e-3
    a_cu_req = cfg.P_cu_budget / (24.0 * RHO_CU_75 * (cfg.J_design * 1e6) ** 2 * l_turn) * 1e6
    a_slot_req = a_cu_req / cfg.fill_design

    # 相邻槽底净距
    gap_bottom = 2.0 * math.pi * (r_bore + h2 - rs) / cfg.slots - b2

    checks = [
        ("槽口齿宽 ≥ b_t_min", round(tooth_bore, 4), round(b_tooth_min, 4), ">=",
         tooth_bore >= b_tooth_min),
        ("x1 齿宽 ≥ b_t_min", round(tooth_x1, 4), round(b_tooth_min, 4), ">=",
         tooth_x1 >= b_tooth_min),
        ("齿宽最小处 B_t ≤ 上限", round(t_min[2], 4), cfg.B_tooth_limit, "<=",
         t_min[2] <= cfg.B_tooth_limit),
        ("轭厚 ≥ yoke_min", round(h_yoke, 3), cfg.yoke_min, ">=",
         h_yoke >= cfg.yoke_min - 1e-9),
        ("轭部 B_yoke ≤ 上限", round(b_yoke, 4), cfg.B_yoke_limit, "<=",
         b_yoke <= cfg.B_yoke_limit),
        ("槽面积 ≥ 铜耗所需", round(area, 3), round(a_slot_req, 3), ">=",
         area >= a_slot_req),
        ("Rs = Bs2/2 相切", round(rs, 6), round(b2 / 2.0, 6), "==",
         abs(rs - b2 / 2.0) < 1e-9),
        ("相邻槽底净距 ≥ 1.0 mm", round(gap_bottom, 3), 1.0, ">=",
         gap_bottom >= 1.0),
    ]
    items = [dict(name=n, value=v, limit=lim, op=op, status="PASS" if ok else "FAIL")
             for n, v, lim, op, ok in checks]
    return {
        "status": "PASS" if all(c["status"] == "PASS" for c in items) else "FAIL",
        "checks": items,
        "dims": dict(Bs0=b0, Hs0=h0, Bs1=b1, Hs1=h1, Bs2=b2, Rs=rs, Hs2=h2),
        "derived": dict(
            tau_bore=round(tau_bore, 4), b_tooth_min=round(b_tooth_min, 4),
            tooth_at_x1=round(tooth_x1, 4),
            B_tooth_min=round(t_min[2], 4), B_tooth_at_r=round(t_min[0], 3),
            h_yoke=round(h_yoke, 4), B_yoke=round(b_yoke, 4),
            slot_area_mm2=round(area, 3), slot_effective_mm2=round(eff_area, 3),
            a_slot_req_mm2=round(a_slot_req, 3), gap_bottom_mm=round(gap_bottom, 3),
        ),
        "rs_source": "auto=Bs2/2" if (values is None or values.get("Rs") is None) else "explicit",
    }


def print_checks(geom: dict, quiet: bool = False) -> None:
    if quiet:
        return
    print("=" * 74)
    print("几何前置校验 status=%s（用实际尺寸，非 derive_slot 反推）" % geom["status"])
    print("=" * 74)
    for c in geom["checks"]:
        print("  [%s] %-28s 实测=%-12s %s 限值=%s" %
              (c["status"], c["name"], c["value"], c["op"], c["limit"]))
    if geom["status"] == "FAIL":
        bad = [c["name"] for c in geom["checks"] if c["status"] == "FAIL"]
        print("拒绝建模：以下 %d 项越界 → %s" % (len(bad), ", ".join(bad)))


def _range_check(v: dict) -> list[str]:
    """逐参数区间检查，返回问题描述列表。"""
    problems = []
    for name, spec in SPECS.items():
        val = v.get(name)
        if val is None:
            continue
        msg = spec.check_range(val)
        if msg:
            problems.append("%s=%s %s (%s)" % (name, val, msg, spec.unit))
    if v["poles"] % 2:
        problems.append("poles=%d 非偶数" % v["poles"])
    if v["slots"] % v["poles"] == 0 and v["slots"] // v["poles"] < 2:
        problems.append("slots/poles<2：不是分布绕组")
    if v["layers"] not in (1, 2):
        problems.append("layers=%d 仅支持 1/2" % v["layers"])
    return problems


def _script_points(text: str):
    """从生成脚本反解 SLOT_PTS 关键点（11 点），证明几何确实用了传入尺寸。

    脚本写的是 11 关键点 + Arc 段；折线面积（46.137）与解析面积（47.886）
    差 3.65% 是轮廓离散化口径差，不能当"参数化失效"。真正的证据是
    关键点坐标与 ``pear_key_points(slot_only(cfg))`` 逐位一致。
    """
    m = re.search(r"SLOT_PTS = (\[.*\])", text)
    if not m:
        return None
    pts = re.findall(r"\(([-\d.eE+]+), ([-\d.eE+]+)\)", m.group(1))
    if len(pts) < 3:
        return None
    return [(round(float(a), 6), round(float(b), 6)) for a, b in pts]


def generate(cfg, v: dict, geom: dict, prescreen: dict | None = None) -> dict:
    """生成建模脚本 + CPython 语法自检，写证据 JSON。

    E23（2026-12-15）：``prescreen`` 为可选的 E22 磁路窗解析预筛结果，仅在
    调用方显式传入时写入证据 JSON；不传时返回结构与逐字内容与旧版完全一致，
    故 6 组 build SHA 与既有测试不受影响。
    """
    case = v["case"]
    aedt = "%s/SPM_8p48s_M1_%s.aedt" % (RUN_DIR, case)
    script = "%s/spm_param_%s_build.py" % (RUN_DIR, case)
    log = "%s/spm_param_%s_build.log" % (RUN_DIR, case)
    snap = spm_build.spm_snapshot(cfg)

    text = spm_build.build_script(cfg, aedt, case_tag="M1_PARAM_" + case, log_path=log)
    os.makedirs(RUN_DIR, exist_ok=True)
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(text)
    compile(text, script, "exec")  # 语法自检

    # derive_slot 内部日志期望值（只用于日志，几何点来自 slot_only(cfg)）
    derive = ipm_geom.derive_slot(cfg)
    script_pts = _script_points(text)
    expect_pts = [(round(x, 6), round(y, 6))
                  for x, y in slot_profile.pear_key_points(ipm_geom.slot_only(cfg))]
    pts_match = script_pts is not None and script_pts == expect_pts
    evidence = {
        "case": case,
        "topology": "SPM_8p48s",
        "entry": "run_motor.py",
        "param_groups": {g: {k: v[k] for k, s in SPECS.items() if s.group == g}
                         for g in GROUPS},
        "geometry": dict(
            stator_od=cfg.stator_od, stator_id=cfg.stator_id, airgap=cfg.airgap,
            stack_length=cfg.stack_length, slots=cfg.slots, poles=cfg.poles,
            core_od=cfg.spm_core_od, pm_t=round(snap["pm_t"], 4),
            pole_arc=cfg.pm_pole_arc, cps=cfg.conductors_per_slot,
            turns_per_phase=cfg.poles * cfg.conductors_per_slot,
            slot_dims=geom["dims"], band_r=snap["band_r"],
            n_sheets=snap["n_sheets"],
        ),
        "geometry_check": geom,
        "derive_expect": {
            "note": "build_script 内部 derive_slot 仅用于日志 expect；几何点由 "
                    "slot_only(cfg) 用实际尺寸生成。参数化生效判据 = 脚本 SLOT_PTS "
                    "与 pear_key_points(slot_only(cfg)) 逐位一致（11 点）；"
                    "脚本折线面积与解析面积差 3.65% 是圆弧离散化口径差，不作失效判据。",
            "derive_slot_area_mm2": derive["areas"]["slot_analytic"],
            "script_polyline_area_mm2": (
                slot_profile.polygon_area(script_pts) if script_pts else None),
            "actual_check_area_mm2": geom["derived"]["slot_area_mm2"],
            "script_points": len(script_pts) if script_pts else 0,
            "expect_points": len(expect_pts),
            "points_match": pts_match,
            "consistent": pts_match,
        },
        "outputs": dict(script=script, aedt=aedt, log=log),
        "status": "PASS",
    }
    if prescreen is not None:
        # E23：磁路窗解析预筛作为先验写在证据里，明确非 FEA 结论。
        evidence["magnetic_prescreen"] = dict(
            enabled=True,
            verdict=prescreen.get("verdict"),
            feasible=prescreen.get("feasible"),
            bg_pred=prescreen.get("bg_pred"),
            bemf_pred=prescreen.get("bemf_pred"),
            bg_window=prescreen.get("bg_window"),
            bemf_window=prescreen.get("bemf_window"),
            source=prescreen.get("source"),
            caveat=prescreen.get("caveat"),
        )
    return evidence


# E23（2026-12-15）：把 E22 的 Bg/BEMF 解析预筛接成单次建模入口的前置闸门。
# 判据单一真源 e22_prescreen.prescreen（其内部引用 e19 / ipm_m2_check），
# 本函数不复制任何判据数字、不改冻结资产、默认关闭时逐字保持旧行为。
def magnetic_window_prescreen(v: dict) -> dict | None:
    """按 CLI 值做磁路窗解析预筛；开关关闭返回 None（不引入任何行为变化）。

    入参取自 run_motor 的 6 组 v（连字符键），映射到 e22 的 tpm/cps/arc。
    verdict 仅为解析先验：feasible=False 表示出窗，应在 401 点 FEA 前拒绝，
    避免白烧一次 17–30 min 的无效 case；真值仍须 CSV 独立重算。
    """
    if not v.get("magnetic_prescreen", False):
        return None
    from e22_prescreen import prescreen as _prescreen  # 延迟导入：默认关时零依赖
    return _prescreen(tpm=v["tpm"], cps=v["cps"], arc=v["pole-arc"])


# E14（2026-12-07）：solve 模板的一次求解导出集合。
# 12-06 E13 已在真机逐条实测：带运动设计必须用 "Transient" 报告类别，
# 用 "Standard" 只导 1 点转矩；"Standard" 回退分支在 E14 起删除（不再静默降级）。
FULL_LOSS_EXPORTS = (
    ("TqPost", "Moving1.Torque", "tq_load.csv"),
    ("SCuPost", "StrandedLoss", "stranded_loss.csv"),
    ("SPmPost", "SolidLoss", "solid_loss.csv"),
    ("SFeTotPost", "CoreLoss", "core_loss_total.csv"),
    ("SFeStePost", "CoreLoss(StatorOuter)", "core_loss_stator.csv"),
    ("SFeRtrPost", "CoreLoss(RotorOuter)", "core_loss_rotor.csv"),
)
CORELOSS_OBJECTS = ("StatorOuter", "RotorOuter")
MIN_EXPORT_ROWS = 400
EXPORT_JSON_NAME = "full_loss_export.json"


def build_full_loss_solve_script(aedt: str, csvdir: str, log_path: str) -> str:
    """E14 solve 模板：一次 401 点求解拿全转矩 + 5 项损耗。

    与 E13 实测脚本 `D:/ANSYS_Run/e8_post_b1_solve.py` 同口径，落地三点硬约束：
      1. 6 条导出表达式全部用 ``"Transient"`` 报告类别（不做 ``"Standard"`` 回退）；
      2. 每条导出后校验数据行 ≥ ``MIN_EXPORT_ROWS``，不足即该条 FAIL；
      3. 求解前 ``BoundarySetup.SetCoreLoss(StatorOuter/RotorOuter, True)``。
         ``oDesign.SetCoreLoss`` 不存在（AttributeError: ADispatchWrapper）。
         该调用把 ``ConsiderCoreLossEffectOnField`` 置 true，属预期副作用，非 bug。

    导出结果写入 ``<csvdir>/full_loss_export.json``，solve() 读它判 ANALYZE_DONE /
    EXPORT_FAIL；不再靠"进程 rc=0"冒充导出成功。生成的脚本为 IronPython 2.7
    语法（不用 f-string / 类型注解），与 AEDT 2021.1 实测一致。
    """
    L = []
    A = L.append
    A("# -*- coding: utf-8 -*-")
    A("# E14 full-loss solve — generated by run_motor.py, do not edit.")
    A("import os")
    A("import time")
    A("import traceback")
    A("import json")
    A("")
    A('LOG = r"' + log_path + '"')
    A('AEDT_IN = r"' + aedt + '"')
    A('CSVDIR = r"' + csvdir + '"')
    A('EXPORT_JSON = CSVDIR + "/" + ' + repr(EXPORT_JSON_NAME))
    A("_lines = []")
    A("")
    A("")
    A("def log(s):")
    A("    _lines.append(str(s))")
    A("    try:")
    A('        f = open(LOG, "w")')
    A('        f.write("\\n".join(_lines) + "\\n")')
    A("        f.close()")
    A("    except Exception:")
    A("        pass")
    A("")
    A("")
    A("def csv_rows(path):")
    A("    n = 0")
    A("    try:")
    A("        f = open(path)")
    A("        for ln in f:")
    A("            s = ln.strip()")
    A('            if not s or s.startswith(\'"\'):')
    A("                continue")
    A("            try:")
    A('                float(s.split(",")[0].strip().strip(\'"\'))')
    A("                n += 1")
    A("            except ValueError:")
    A("                pass")
    A("        f.close()")
    A("    except Exception:")
    A("        return -1")
    A("    return n")
    A("")
    A("")
    A("def write_export(status, analyze_ok, exports, reason):")
    A('    payload = {"status": status, "analyze_ok": analyze_ok,')
    A('               "exports": exports, "reason": reason,')
    A('               "coreloss_objects": ' + repr(list(CORELOSS_OBJECTS)) + ',')
    A('               "min_rows": ' + str(MIN_EXPORT_ROWS) + ',')
    A('               "report_category": "Transient"}')
    A("    try:")
    A('        f = open(EXPORT_JSON, "w")')
    A("        json.dump(payload, f)")
    A("        f.close()")
    A("    except Exception:")
    A('        log("EXPORT_JSON_WRITE_FAIL " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    A('log("=== E14 full-loss solve start ===")')
    A("t_all = time.time()")
    A("try:")
    A("    os.makedirs(CSVDIR)")
    A("except Exception:")
    A("    pass")
    A("")
    A("oProject = oDesktop.OpenProject(AEDT_IN)")
    A('oDesign = oProject.SetActiveDesign("Motor_Design")')
    A('oB = oDesign.GetModule("BoundarySetup")')
    A('IRON = ' + repr(list(CORELOSS_OBJECTS)))
    A("")
    A("for name in IRON:")
    A("    try:")
    A('        log("BEFORE_CORELOSS " + name + " = " + str(oB.GetCoreLossEffect(name)))')
    A("    except Exception:")
    A('        log("BEFORE_CORELOSS_READ_FAIL " + name)')
    A("try:")
    A('    log("BEFORE_EFFECT_ON_FIELD = " + str(oB.GetCoreLossEffectOnField()))')
    A("except Exception:")
    A("    pass")
    A("")
    A("try:")
    A("    oB.SetCoreLoss(IRON, True)")
    A('    log("SETCORELOSS_OK " + str(IRON))')
    A("except Exception:")
    A('    log("SETCORELOSS_FAIL " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    A("for name in IRON:")
    A("    try:")
    A('        log("AFTER_CORELOSS " + name + " = " + str(oB.GetCoreLossEffect(name)))')
    A("    except Exception:")
    A('        log("AFTER_CORELOSS_READ_FAIL " + name)')
    A("try:")
    A('    log("AFTER_EFFECT_ON_FIELD = " + str(oB.GetCoreLossEffectOnField()))')
    A("except Exception:")
    A("    pass")
    A("")
    A("try:")
    A("    oProject.Save()")
    A('    log("CONFIG_SAVE_OK")')
    A("except Exception:")
    A('    log("CONFIG_SAVE_FAIL " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    A("ok = True")
    A("t0 = time.time()")
    A("try:")
    A('    oDesign.Analyze("Setup1")')
    A('    log("ANALYZE_OK " + str(round(time.time() - t0, 1)) + "s")')
    A("except Exception:")
    A("    ok = False")
    A('    log("ANALYZE_FAIL " + str(round(time.time() - t0, 1)) + "s " +')
    A('        repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    A("if not ok:")
    A('    write_export("FAIL", False, [], "analyze_failed")')
    A("else:")
    A('    rep = oDesign.GetModule("ReportSetup")')
    A('    CTX = ["NAME:Context", "SimValueContext:=", [1, 0, 2, 0, False, False,')
    A('           -1, 1, 0, 1, 1, "", 0, 0]]')
    A("")
    A("    def export(name, expr, fname):")
    A("        try:")
    A('            rep.CreateReport(name, "Transient", "Rectangular Plot",')
    A('                             "Setup1 : Transient", CTX,')
    A('                             ["Time:=", ["All"]],')
    A('                             ["X Component:=", "Time", "Y Component:=", [expr]], [])')
    A("        except Exception:")
    A('            log("CREATE_REPORT_EXC " + name + " " +')
    A('                repr(traceback.format_exc().splitlines()[-1]))')
    A('        path = CSVDIR + "/" + fname')
    A("        try:")
    A("            rep.ExportToFile(name, path)")
    A("        except Exception:")
    A("            try:")
    A("                rep.ExportToFile(name, path, True)")
    A("            except Exception:")
    A('                return {"expr": expr, "file": fname, "status": "FAIL",')
    A('                        "rows": -1, "category": "Transient",')
    A('                        "reason": "export_failed"}')
    A("        n = csv_rows(path)")
    A('        st = "PASS" if n >= ' + str(MIN_EXPORT_ROWS) + ' else "FAIL"')
    A('        return {"expr": expr, "file": fname, "status": st, "rows": n,')
    A('                "category": "Transient",')
    A('                "reason": "" if st == "PASS" else "rows<400"}')
    A("")
    A("    targets = [")
    for _n, _e, _f in FULL_LOSS_EXPORTS:
        A("        (" + repr(_n) + ", " + repr(_e) + ", " + repr(_f) + "),")
    A("    ]")
    A("    exports = []")
    A("    for (_n, _e, _f) in targets:")
    A("        try:")
    A("            r = export(_n, _e, _f)")
    A("        except Exception:")
    A('            r = {"expr": _e, "file": _f, "status": "FAIL", "rows": -1,')
    A('                 "category": "Transient",')
    A('                 "reason": repr(traceback.format_exc().splitlines()[-1])}')
    A("        exports.append(r)")
    A('        log("RESULT " + _e + " :: " + r["status"] + " rows=" + str(r["rows"]))')
    A('    all_ok = all(r["status"] == "PASS" for r in exports)')
    A('    write_export("PASS" if all_ok else "FAIL", True, exports,')
    A('                 "" if all_ok else "export_rows_or_write_failed")')
    A("")
    A("try:")
    A("    oProject.Save()")
    A('    log("FINAL_SAVE_OK")')
    A("except Exception:")
    A('    log("FINAL_SAVE_FAIL " + repr(traceback.format_exc().splitlines()[-1]))')
    A('log("TOTAL " + str(round(time.time() - t_all, 1)) + "s")')
    A('log("=== end ===")')
    return "\n".join(L) + "\n"


def solve(cfg, v: dict, evidence: dict) -> dict:
    """端到端：建模 → 401 点求解 → 全损耗导出 → 摘要。失败留档、不改判据、不中断后续。"""
    import ipm_m3_load
    import spm_m3_load

    case = v["case"]
    aedt = evidence["outputs"]["aedt"]
    build_py = evidence["outputs"]["script"]
    build_log = evidence["outputs"]["log"]
    solve_py = "%s/spm_param_%s_solve.py" % (RUN_DIR, case)
    solve_log = "%s/spm_param_%s_solve.log" % (RUN_DIR, case)
    csvdir = "%s/csv_param_%s" % (RUN_DIR, case)
    summary = os.path.join(RESULTS, "param_%s_summary.json" % case)

    phi_abs = ipm_m3_load.BEMF_OFFSET_DEG + v["phi"]
    currents = ipm_m3_load.compute_currents(v["imax"], phi_abs, -1)
    # 建模脚本要带电流激励（build_script 的 currents 参数）
    os.makedirs(RUN_DIR, exist_ok=True)
    text = spm_build.build_script(cfg, aedt, currents=currents,
                                  case_tag="M3_PARAM_" + case, log_path=build_log,
                                  stop_time=v["stop"], time_step=v["dt"])
    with open(build_py, "w", encoding="utf-8") as fh:
        fh.write(text)
    compile(text, build_py, "exec")

    solve_text = build_full_loss_solve_script(aedt, csvdir, solve_log)
    with open(solve_py, "w", encoding="utf-8") as fh:
        fh.write(solve_text)
    compile(solve_text, solve_py, "exec")

    result = dict(case=case, build_script=build_py, solve_script=solve_py,
                  csvdir=csvdir, aedt=aedt,
                  solve_template="build_full_loss_solve_script (E14)",
                  excitation=dict(imax=v["imax"], phi=v["phi"], phi_abs=phi_abs,
                                  freq=v["freq"]),
                  solve_status="NOT_RUN")
    for label, script in (("build", build_py), ("solve", solve_py)):
        rc = subprocess.call([AEDT, "-RunScriptAndExit", script])
        result[label + "_rc"] = rc
        if rc != 0:
            result["solve_status"] = "FAIL"
            result["failed_stage"] = label
            with open(summary, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2)
            return result

    # E14：进程 rc=0 只证明脚本跑完，不证明 6 条导出都 ≥400 行；
    # 以求解脚本自己写的 full_loss_export.json 为唯一判据。
    export_path = os.path.join(csvdir, EXPORT_JSON_NAME)
    result["export_json"] = export_path
    if not os.path.isfile(export_path):
        export = {"status": "FAIL", "analyze_ok": None, "exports": [],
                  "reason": "missing export JSON"}
    else:
        try:
            with open(export_path, encoding="utf-8") as fh:
                export = json.load(fh)
        except Exception as exc:
            export = {"status": "FAIL", "analyze_ok": None, "exports": [],
                      "reason": "export_json_parse_error: %s" % exc}
    result["export"] = export
    expected = {fname for _n, _e, fname in FULL_LOSS_EXPORTS}
    passed = {r.get("file") for r in export.get("exports", [])
              if isinstance(r, dict) and r.get("status") == "PASS"}
    result["export_pass_files"] = sorted(passed)
    if export.get("status") == "PASS" and expected <= passed:
        result["solve_status"] = "ANALYZE_DONE"
    else:
        result["solve_status"] = "EXPORT_FAIL"
        result["failed_stage"] = "export"
        result["missing_exports"] = sorted(expected - passed)
    with open(summary, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    return result


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="统一参数化建模入口（B3，6 组参数 + 8 项几何校验）")
    for group in GROUPS:
        gp = ap.add_argument_group(group)
        for name, spec in SPECS.items():
            if spec.group != group:
                continue
            flag = "--" + name
            if spec.typ is bool:
                gp.add_argument(flag, dest=name.replace("-", "_"), action="store_true",
                                default=spec.default, help=spec.help)
            elif spec.typ is str:
                gp.add_argument(flag, dest=name.replace("-", "_"), default=spec.default,
                                help=spec.help)
            else:
                gp.add_argument(flag, dest=name.replace("-", "_"), type=spec.typ,
                                default=spec.default, help="%s (%s)" % (spec.help, spec.unit))
    # E23：磁路窗解析预筛闸门。刻意不进 SPECS——SPECS 是「34 项参数」护栏的
    # 单一真源，加入会破坏 test_six_groups_cover_all_params 的计数契约；
    # 该开关是校验前置，不是几何/工况参数，故作为独立 flag 挂在 validate 组。
    ap.add_argument_group("validate").add_argument(
        "--magnetic-prescreen", dest="magnetic_prescreen", action="store_true",
        help="E23：几何校验通过后再过 E19 Bg/BEMF 解析磁路窗预筛，"
             "出窗组合在 401 点 FEA 前被拒（默认关，既有行为逐字不变）")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    ns = ap.parse_args(argv)
    # argparse 把 "--stator-id" 的 dest 存成 "stator_id"；统一回连字符 key，
    # 使 SPECS / build_config / validate_geometry / generate 全部共用一套命名。
    v = {name: getattr(ns, name.replace("-", "_")) for name in SPECS}
    # E23：独立 flag，不进 SPECS（保持 34 项参数契约与各组逐字不变）
    v["magnetic_prescreen"] = bool(getattr(ns, "magnetic_prescreen", False))

    problems = _range_check(v)
    if problems:
        print("参数区间检查 FAIL：")
        for p in problems:
            print("  - " + p)
        return 2

    cfg = build_config(v)
    geom = validate_geometry(cfg, v)
    print_checks(geom, v["quiet"])
    if geom["status"] != "PASS":
        return 2

    # E23：磁路窗解析预筛作为第 9 项前置闸门（可选，默认关）。
    # 出窗组合在生成脚本 / 401 点 FEA 前被拒，避免白烧一次无效 case；
    # 开关关闭时 prescreen=None，generate 证据结构逐字不变。
    prescreen = magnetic_window_prescreen(v)
    if prescreen is not None:
        if not v["quiet"]:
            print("磁路窗预筛：Bg=%.6f (%s) BEMF=%.4f (%s) → %s" %
                  (prescreen["bg_pred"],
                   "IN" if prescreen["bg_pass"] else "OUT",
                   prescreen["bemf_pred"],
                   "IN" if prescreen["bemf_pass"] else "OUT",
                   prescreen["verdict"]))
        if not prescreen["feasible"]:
            bad = [k for k, ok in (("Bg", prescreen["bg_pass"]),
                                   ("BEMF", prescreen["bemf_pass"])) if not ok]
            print("拒绝建模：磁路窗预筛出窗（%s），解析先验非 FEA 结论；"
                  "判据引用 ipm_m2_check 未改" % ", ".join(bad))
            return 2

    if v["check-only"]:
        print("check-only：校验通过，未生成脚本")
        return 0

    evidence = generate(cfg, v, geom, prescreen=prescreen)
    if not evidence["derive_expect"]["consistent"]:
        print("[警告] 脚本槽面积与校验面积不一致，见证据 derive_expect")
    json_path = v["json"] or os.path.join(RESULTS, "param_%s.json" % v["case"])
    os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(evidence, fh, ensure_ascii=False, indent=2)

    if not v["quiet"]:
        print("几何：core_od=%.3f pm_t=%.3f 极弧=%.2f cps=%d sheet=%d" %
              (cfg.spm_core_od, spm_build.spm_snapshot(cfg)["pm_t"],
               cfg.pm_pole_arc, cfg.conductors_per_slot, evidence["geometry"]["n_sheets"]))
        print("脚本：%s" % evidence["outputs"]["script"])
        print("证据：%s" % json_path)

    if v["run"]:
        res = solve(cfg, v, evidence)
        if not v["quiet"]:
            print("求解：%s (build rc=%s, solve rc=%s)" %
                  (res["solve_status"], res.get("build_rc"), res.get("solve_rc")))
        return 0 if res["solve_status"] == "ANALYZE_DONE" else 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
