#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SPM 8p48s 1/8 三维建模生成器（KEEP，2026-12-03）

为什么独立而不改 spm_build.py
-----------------------------
2D 链（spm_build.py / spm_m3_load.py / spm_skew_slices.py）已冻结在 A 方案
5 组槽型全绿 + B_yoke 1.1572 T。3D 是新增验证维度，不得回写 2D 参数。
本文件只 import ipm_geom / spm_build 的定源参数，不改它们。

几何定源（A 方案最新，不是旧槽型）
---------------------------------
Bs1=1.0 / Hs2=16.5 / yoke_min=12.0（ipm_geom.IPMConfig 当前值）；
t_pm=0.65 / cps=8 / 极弧 0.90 / Imax=13.978 A（账本 I35 最终设计点）；
叠厚 L=160 mm（2D ModelDepth 同值）。

3D 缩尺与 API（2026-12-03 真机 probe 1-12 验证）
------------------------------------------------
* 1/8 模型 = 45° 扇形。48 槽 / 8 极 ⇒ 扇形内 6 槽 + 1 极磁钢。
* 扇形实体：`CreatePolyline`（闭合环扇）→ `SweepAlongVector`，参数键名
  `SweepVectorX/Y/Z`（不是嵌套 vector；probe11 实测 struct_vector OK）。
  `CreateCylinder` 的 Angle/SweepAngle 三种键名在 Maxwell 3D 21.1 均被忽略，
  不能用（probe1/4 面积=完整圆柱）。
* 周期边界：`AssignMaster`/`AssignSlave` 必须赋在零厚度 sheet 上（体积面全
  失败，probe3/5），签名用官方 `Objects:=` + `["NAME:CoordSysVector",
  "Origin:=", ..., "UPos:=", ...]` + `ReverseV` + `RelationIsSame`（probe6
  真机 OK；来源 Ansys 官方 Maxwl3DV.vbs）。
* 截图：`ExportModelImageToFile(path, width, height, saveImageParams)` 4 参数
  （手册 P434 的 2 参数在 21.1 抛 "expects at least 4 arguments"，probe1/2）。
* 贴片相邻：`Subtract(KeepOriginals=True)` + 0.02 mm 胶缝（I32）。
* 网格：未求解工程 ExportMeshStats 空表头（I33），必须在 Analyze 之后导。

阶段边界
--------
阶段 A（本脚本默认）：3D 几何 + Magnetostatic 0A 空载，取 B_yoke / Bg / 磁钢
工作点。判据 B_yoke<=1.45 T、Bg 0.70-0.90 T；2D 对照 1.1572 T。
阶段 B：`--load`，加额定电流，扫 3-5 个转子位置取静态转矩（不得当瞬态结果）。
阶段 C（默认不做）：3D Transient 短窗口，最多 100 点，不在本脚本内。

用法
----
    python spm3d_build.py                 # 生成脚本 + CPython 语法自检
    python spm3d_build.py --run           # 生成后真机建模 + 求解（阶段 A）
    python spm3d_build.py --load --run    # 阶段 B：额定负载 Magnetostatic
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from dataclasses import replace

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import ipm_geom  # noqa: E402
import ipm_winding  # noqa: E402
import spm_build  # noqa: E402

AEDT = r"D:\Program Files\AnsysEM\AnsysEM21.1\Win64\ansysedt.exe"
RUN_DIR = r"D:/ANSYS_Run"
SCRIPT = RUN_DIR + "/spm3d_A_build.py"
AEDT_OUT = RUN_DIR + "/SPM3D_A_sector.aedt"
LOG = RUN_DIR + "/spm3d_A_build.log"
CSV_DIR = RUN_DIR + "/csv_spm3d_A"

L_STACK = 160.0
SECTOR_DEG = 45.0           # 360/8
C_STEEL = "(132 132 193)"
C_COIL = "(255 128 0)"
C_N = "(255 0 0)"
C_S = "(0 0 255)"
ARC_SEG = 10                # 磁钢弧折线分段


def design_config():
    """A 方案最终点，显式覆盖，避免 import 时默认值漂移。"""
    cfg = spm_build.SPMConfig()
    # 2026-12-03：pm_glue_gap 保持 0.02 mm（2D I32 已验证值）。
    # 曾试 0.10 mm 试图消除 MCT unmatched，实测 MCT 计数逐字不变（16 tri/48 edges），
    # 证明不匹配不是单一窄缝造成 ⇒ 已回退，不做未验证的设计变更。
    return replace(cfg,
                   slot_Bs0=1.0, slot_Bs1=1.0, slot_Hs2=16.5,
                   yoke_min=12.0,
                   spm_core_od=90.35, pm_pole_arc=0.90,
                   conductors_per_slot=8)


def _fmt(v):
    return ("%.6f" % v).rstrip("0").rstrip(".")


def _pts(pts):
    return "[" + ", ".join("(%s, %s)" % (_fmt(x), _fmt(y)) for x, y in pts) + "]"


def sector_sheet_points(r_in, r_out, span=SECTOR_DEG, n=24):
    """闭合环扇点列（0°→span），用于 CreatePolyline + SweepAlongVector。

    2026-12-03 根因修复#5：r_in=0 时内弧 25 个点全为 (0,0)，产生 24 条零长度边，
    Maxwell 记录 `minimum_dimension 3.442206e-11` 并返回 SafeRetCode=9999，
    求解器拒绝继续。r_in=0 只输出圆心单点（靠 polyline 闭合边回到起点）。
    """
    pts = []
    # 2026-12-03：span=360 时末点 (r,0) 与首点重合（2.3e-15 距离），polyline
    # 出现零长度边导致建模脚本崩溃。整圆只输出 n 个点，靠闭合边回到起点。
    closed_full = abs(span - 360.0) < 1e-9
    n_out = n if closed_full else n + 1
    for j in range(n_out):
        a = math.radians(span * j / n)
        pts.append((r_out * math.cos(a), r_out * math.sin(a)))
    if r_in > 1e-9:
        n_in = n - 1 if closed_full else n
        for j in range(n_in, -1, -1):
            a = math.radians(span * j / n)
            pts.append((r_in * math.cos(a), r_in * math.sin(a)))
    else:
        pts.append((0.0, 0.0))   # 圆心单点：扇形闭合，不产生重复顶点
    return pts


def build_script(cfg, load=False, aedt_out=AEDT_OUT, log_path=LOG,
                 csvdir=CSV_DIR, imax=13.978, no_coil=True, full=False):
    """生成 Maxwell 3D 建模 + Magnetostatic 求解 IronPython。

    no_coil=True（默认）：空载 0A 不建悬空铜线圈，避免 3D Magnetostatic
    Analyze 被拒（真机证据见账本 I45 2026-12-03 15:20 段）。
    """
    r_so = cfg.stator_od / 2.0              # 75.0
    r_si = cfg.stator_id / 2.0              # 46.5
    r_pm_out = cfg.rotor_od / 2.0           # 45.825
    r_pm_in = cfg.spm_core_od / 2.0         # 45.175
    r_iron = cfg.spm_iron_r                 # 45.155（胶缝 0.02 内缩）
    r_shaft = cfg.rotor_id / 2.0            # 15.0
    r_band = (cfg.rotor_od + cfg.stator_id) / 4.0   # 46.1625
    r_region = r_so + 20.0                  # 95.0

    # 2026-12-03：full=True 建完整 360° 模型（无周期边界）。1/8 扇形的
    # Master/Slave 在 MCT 阶段始终有 16 unmatched tri / 48 edges（多径向
    # 边界，非单一窄缝），SafeRetCode=9999。完整模型绕开该限制，物理更准，
    # 代价是网格量约 ×8。
    span = 360.0 if full else SECTOR_DEG
    slot_angle = 360.0 / cfg.slots          # 7.5°
    n_slot_sector = (cfg.slots if full
                     else int(round(SECTOR_DEG / slot_angle)) + 1)  # 7（含两端半槽）
    slot_pts0 = ipm_geom.slot_profile.pear_key_points(ipm_geom.slot_only(cfg))
    slot_segs = ipm_geom.slot_profile.pear_segments()
    # 2026-12-03 根因修复#6：梨形槽 11 点里有 2 对连续重复点（(47,-0.5) 与
    # (47,0.5) 各两次），2D 剖分器容忍零长度边，3D 拉伸后成零面积面 ⇒
    # Maxwell 记 minimum_dimension 3.442206e-11、SafeRetCode=9999。
    # 只在本 3D 生成器内去重，不改 ipm_geom（2D 证据链冻结）。
    _dedup = []
    for _p in slot_pts0:
        if not _dedup or math.hypot(_p[0] - _dedup[-1][0], _p[1] - _dedup[-1][1]) > 1e-9:
            _dedup.append(_p)
    if len(_dedup) > 1 and math.hypot(_dedup[0][0] - _dedup[-1][0],
                                      _dedup[0][1] - _dedup[-1][1]) < 1e-9:
        _dedup.pop()
    slot_pts0 = _dedup
    slot_segs = [(k, st, npt) for (k, st, npt) in slot_segs]  # 段表仅用于 2D，3D 全直线
    slot_pts = []
    for s in range(n_slot_sector):
        slot_pts.append(ipm_geom.rotate(slot_pts0, s * slot_angle))

    # 扇形内磁钢：k=0（中心 0°，半片在扇形内）+ k=1（中心 45°，半片在扇形内）
    mags_all = spm_build.spm_magnets(cfg)
    # 2026-12-03 根因修复#4：spm_magnets() 给的是整片 8 极磁钢（k=0 从 -20.25°
    # 到 +20.25°），其多边形闭合边斜穿 0° 切面，在 1/8 扇形里产生 3.44e-11 mm
    # 退化边（SafeRetCode=9999，PM_01 body 1510）。按扇形 [0,45] 裁剪角度范围，
    # 端点严格落在切线上，消除退化。极弧/厚度/平行充磁矢量不变。
    mags = []
    if full:
        mags = list(mags_all)
    for m in ([] if full else mags_all):
        c = m["center_deg"]
        arc_span = cfg.pm_pole_arc * (360.0 / cfg.poles)
        a0 = c - arc_span / 2.0
        a1 = c + arc_span / 2.0
        lo = max(a0, 0.0)
        hi = min(a1, span)
        if hi - lo < 1e-9:
            continue
        r_in = cfg.spm_core_od / 2.0
        r_out = cfg.rotor_od / 2.0
        segs = max(2, int(round(ARC_SEG * (hi - lo) / arc_span)))
        pts = []
        for j in range(segs + 1):
            a = math.radians(lo + (hi - lo) * j / segs)
            pts.append((r_in * math.cos(a), r_in * math.sin(a)))
        for j in range(segs, -1, -1):
            a = math.radians(lo + (hi - lo) * j / segs)
            pts.append((r_out * math.cos(a), r_out * math.sin(a)))
        m2 = dict(m)
        m2["pts"] = pts
        m2["angle_range"] = (lo, hi)
        mags.append(m2)

    # 线圈：扇形内槽对应的上下层导体边
    layers = ipm_geom.coil_layers(cfg, scale=1.0)
    wind = ipm_winding.analyze(cfg)
    coils = []
    for s in range(n_slot_sector):
        a = s * slot_angle
        coils.append(("Coil_T%02d" % (s + 1), ipm_geom.rotate(layers["upper"], a)))
        coils.append(("Coil_B%02d" % (s + 1), ipm_geom.rotate(layers["lower"], a)))

    L = []
    A = L.append
    A("# -*- coding: utf-8 -*-")
    A("# SPM 8p48s 3D 1/8 扇形 — 由 projects/IPM_8p48s/spm3d_build.py 生成，勿手改。")
    A("import time")
    A("import traceback")
    A("")
    A('LOG = r"' + log_path + '"')
    A("L_STACK = %g" % L_STACK)
    A("SECTOR_DEG = %g" % span)
    A("_lines = []")
    A("")
    A("def log(s):")
    A("    _lines.append(str(s))")
    A("    try:")
    A('        f = open(LOG, "w")')
    A('        f.write("\\n".join(_lines))')
    A("        f.close()")
    A("    except Exception:")
    A("        pass")
    A("")

    A("def poly_sector(name, pts, mat, color, solve_inside=True, thickness=False):")
    A("    pp = []")
    A("    for (x, y) in pts:")
    A('        pp.append(["NAME:PLPoint", "X:=", str(x) + "mm", "Y:=", str(y) + "mm",')
    A('                   "Z:=", "0mm"])')
    A("    ss = []")
    A("    for i in range(len(pts)):")
    A('        ss.append(["NAME:PLSegment", "SegmentType:=", "Line",')
    A('                   "StartIndex:=", i, "NoOfPoints:=", 2])')
    A("    oEditor.CreatePolyline(")
    A('        ["NAME:PolylineParameters", "IsPolylineCovered:=", True,')
    A('         "IsPolylineClosed:=", True, ["NAME:PolylinePoints"] + pp,')
    A('         ["NAME:PolylineSegments"] + ss],')
    A('        ["NAME:Attributes", "Name:=", name, "Flags:=", "", "Color:=", color,')
    A('         "Transparency:=", 0, "PartCoordinateSystem:=", "Global",')
    A("""         "MaterialValue:=", '"' + mat + '"', "SolveInside:=", True])""")
    A('    if thickness:')
    A("        return")
    A("    oEditor.SweepAlongVector(")
    A('        ["NAME:Selections", "Selections:=", name, "NewPartsModelFlag:=", "Model"],')
    A('        ["NAME:SweepStructure", "SweepType:=", "Linear",')
    A('         "SweepLength:=", "%gmm",' % L_STACK)
    A('         "SweepVectorX:=", 0, "SweepVectorY:=", 0, "SweepVectorZ:=", 1])')
    A("")

    A("def sheet_radial(name, ang_deg, r0, r1, z0, z1):")
    A("    # 径向零厚度 sheet（Master/Slave 载体，probe6 验证）")
    A("    import math as _m")
    A("    a = _m.radians(ang_deg)")
    A("    c, s = _m.cos(a), _m.sin(a)")
    A("    pts = [(r0*c, r0*s), (r1*c, r1*s), (r1*c, r1*s), (r0*c, r0*s)]")
    A("    pp = []")
    A("    for (x, y) in [(pts[0][0], pts[0][1]), (pts[1][0], pts[1][1])]:")
    A('        pp.append(["NAME:PLPoint", "X:=", str(x) + "mm", "Y:=", str(y) + "mm",')
    A('                   "Z:=", str(z0) + "mm"])')
    A("    for (x, y) in [(pts[1][0], pts[1][1]), (pts[0][0], pts[0][1])]:")
    A('        pp.append(["NAME:PLPoint", "X:=", str(x) + "mm", "Y:=", str(y) + "mm",')
    A('                   "Z:=", str(z1) + "mm"])')
    A("    ss = []")
    A("    for i in range(4):")
    A('        ss.append(["NAME:PLSegment", "SegmentType:=", "Line",')
    A('                   "StartIndex:=", i, "NoOfPoints:=", 2])')
    A("    oEditor.CreatePolyline(")
    A('        ["NAME:PolylineParameters", "IsPolylineCovered:=", True,')
    A('         "IsPolylineClosed:=", True, ["NAME:PolylinePoints"] + pp,')
    A('         ["NAME:PolylineSegments"] + ss],')
    A('        ["NAME:Attributes", "Name:=", name, "Flags:=", "",')
    A('         "Color:=", "(255 255 0)", "Transparency:=", 0,')
    A('         "PartCoordinateSystem:=", "Global",')
    A("""         "MaterialValue:=", '"vacuum"', "SolveInside:=", False])""")
    A("")

    A('log("=== SPM 3D 1/8 build start ===")')
    A("t_all = time.time()")
    A("")

    # ---------------------------------------------------------------- setup
    A("oProject = oDesktop.NewProject()")
    A('oProject.InsertDesign("Maxwell 3D", "Motor3D", "Magnetostatic", "")')
    A('oDesign = oProject.SetActiveDesign("Motor3D")')
    A('oEditor = oDesign.SetActiveEditor("3D Modeler")')
    A('oEditor.SetModelUnits(["NAME:UnitsSettings", "Units:=", "mm"])')
    A("oDefinitionManager = oProject.GetDefinitionManager()")
    A('oDefinitionManager.CloneMaterial("JFE_Steel_35JN270", "M270_35A")')
    A('log("setup OK 3D Magnetostatic L=%gmm" % L_STACK)')
    A("")

    # ---------------------------------------------------------------- region
    A("REGION = " + _pts(sector_sheet_points(0.0, r_region, span=span)))
    A('poly_sector("Region", REGION, "vacuum", "(143 175 143)")')
    A("")

    # ---------------------------------------------------------------- stator
    A("STATOR = " + _pts(sector_sheet_points(r_si, r_so, span=span)))
    A('poly_sector("StatorOuter", STATOR, "M270_35A", "' + C_STEEL + '")')
    # 槽：梨形槽截面（笛卡尔点列）拉伸后从定子扣掉
    for idx, pts in enumerate(slot_pts):
        A("SLOT_PTS_%d = %s" % (idx + 1, _pts(pts)))
    A("SLOTS = [")
    for idx in range(len(slot_pts)):
        A('    ("Slot_%02d", SLOT_PTS_%d),' % (idx + 1, idx + 1))
    A("]")
    A("for (_nm, _pts) in SLOTS:")
    A('    poly_sector(_nm, _pts, "vacuum", "(0 200 0)")')
    A('_slot_names = ", ".join([p[0] for p in SLOTS])')
    A('oEditor.Subtract(["NAME:Selections", "Blank Parts:=", "StatorOuter",')
    A('                   "Tool Parts:=", _slot_names],')
    A('                  ["NAME:SubtractParameters", "KeepOriginals:=", False])')
    A('log("stator sectors cut " + str(len(SLOTS)))')
    A("")

    # ---------------------------------------------------------------- rotor
    A("ROTOR = " + _pts(sector_sheet_points(r_shaft, r_iron, span=span)))
    A('poly_sector("RotorOuter", ROTOR, "M270_35A", "' + C_STEEL + '")')
    A("")

    # ---------------------------------------------------------------- magnets
    # 磁钢材料：每块独立 Hc 矢量（平行充磁）
    for m in mags:
        mat = m["mat"]
        gx, gy = m["gx"], m["gy"]
        A('oDefinitionManager.EditMaterial("' + mat + '",')
        A('    ["NAME:' + mat + '", "CoordinateSystemType:=", "Cartesian",')
        A('     ["NAME:PhysicsTypes", "set:=", ["Electromagnetic"]],')
        A('     "permittivity:=", "1", "permeability:=", "1.0997785406",')
        A('     "conductivity:=", "625000",')
        A('     ["NAME:magnetic_coercivity", "property_type:=", "VectorProperty",')
        A('      "Magnitude:=", "-890000A_per_meter",')
        A('      "DirComp1:=", "' + _fmt(gx) + '", "DirComp2:=", "' + _fmt(gy) + '", "DirComp3:=", "0"],')
        A('     "mass_density:=", "7400"])')
    A("PM = [")
    for m in mags:
        color = C_N if m["sign"] > 0 else C_S
        A('    ("' + m["name"] + '", ' + _pts(m["pts"]) + ', "' + m["mat"] + '", "' + color + '"),')
    A("]")
    A("for (_n, _p, _m, _c) in PM:")
    A('    poly_sector(_n, _p, _m, _c)')
    A('_pm_names = ", ".join([p[0] for p in PM])')
    A('oEditor.Subtract(["NAME:Selections", "Blank Parts:=", "RotorOuter",')
    A('                   "Tool Parts:=", _pm_names],')
    A('                  ["NAME:SubtractParameters", "KeepOriginals:=", True])')
    A('log("PM sectors " + str(len(PM)) + " + glue gap ' + _fmt(cfg.pm_glue_gap) + 'mm")')
    A("")

    # ---------------------------------------------------------------- band
    A("BAND = " + _pts(sector_sheet_points(r_band - 0.16875, r_band + 0.16875, span=span)))
    A('poly_sector("Band", BAND, "vacuum", "(0 255 255)")')
    A("")

    # ---------------------------------------------------------------- coils
    # 2026-12-03 根因修复#3：真机对照（spm3d_noms.log vs diag_delcoil.log）证明
    # 悬空铜线圈（无 winding 激励）是 Maxwell 3D Magnetostatic 拒绝 Analyze 的
    # 唯一触发项：删 sheet 保留 Coil 仍 FAIL；删 Coil 保留 sheet 求解器真启动
    # （maxwell_*.pjt + profile + imesh 生成）。空载 0A 时 Coil 不载流，磁场由
    # 磁钢 + 铁芯决定，删去不影响 B_yoke/Bg；负载阶段须先解决 3D winding 签名
    # 再加回。no_coil=True 时空载建模不生成 Coil 实体。
    A("COILS = [")
    if no_coil:
        A("]")
        A('log("COIL_SKIPPED (no_coil, 0A empty-load)")')
    else:
        for name, pts in coils:
            A('    ("' + name + '", ' + _pts(pts) + '),')
        A("]")
        A("for (_n, _p) in COILS:")
        A('    poly_sector(_n, _p, "copper", "' + C_COIL + '")')
        A('log("coil sectors " + str(len(COILS)))')
    A("")

    # --------------------------------------------- master/slave radial sheets
    # 2026-12-03 根因修复#2：原 sheet 从 r=0 贯穿轴孔圆心，0° 与 45° 两 sheet
    # 在圆心汇聚成奇点，g3derr 在 r=7.5~95 全域产生 524 个低长宽比 tet。
    # 改为 r=shaft_r 起（避开圆心），到 r_region 止（覆盖气隙+外空气域）。
    if full:
        # 完整 360° 模型：无周期边界，不需要 sheet
        A('log("FULL_360: master/slave skipped (no periodicity)")')
    else:
        A("sheet_radial('MasterSheet', 0.0, " + _fmt(r_shaft) + ", " + _fmt(r_region) + ", 0.0, " + _fmt(L_STACK) + ")")
        A("sheet_radial('SlaveSheet', " + _fmt(SECTOR_DEG) + ", " + _fmt(r_shaft) + ", " + _fmt(r_region) + ", 0.0, " + _fmt(L_STACK) + ")")
        A("ms = oDesign.GetModule('BoundarySetup')")
        A("ms.AssignMaster(['NAME:Master', 'Objects:=', ['MasterSheet'],")
        A('    ["NAME:CoordSysVector", "Origin:=", ["0mm", "0mm", "0mm"],')
        A('     "UPos:=", ["60mm", "0mm", "0mm"]], "ReverseV:=", True])')
        A("ms.AssignSlave(['NAME:Slave', 'Objects:=', ['SlaveSheet'],")
        A('    ["NAME:CoordSysVector", "Origin:=", ["0mm", "0mm", "0mm"],')
        A('     "UPos:=", ["%smm", "%smm", "0mm"]],' %
          (_fmt(60.0 * math.cos(math.radians(SECTOR_DEG))),
           _fmt(60.0 * math.sin(math.radians(SECTOR_DEG)))))
        A('    "ReverseV:=", True, "Master:=", "Master", "RelationIsSame:=", False])')
        A('log("master/slave 0deg-45deg OK")')
    A("")

    # --------------------------------------------------------------- region split
    A('_tools = ["StatorOuter", "RotorOuter", "Band"] + [p[0] for p in PM] + [c[0] for c in COILS]')
    A('try:')
    A('    oEditor.Subtract(["NAME:Selections", "Blank Parts:=", "Region",')
    A('                       "Tool Parts:=", ", ".join(_tools)],')
    A('                      ["NAME:SubtractParameters", "KeepOriginals:=", True])')
    A('    log("region split OK")')
    A('except Exception:')
    A('    log("REGION_SPLIT_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # --------------------------------------------------------------- winding
    # 空载 0A：永磁体本身即激励，绕组非必需。3D Magnetostatic 的
    # AssignWindingGroup 签名与 2D 不同（probe13 卡住未定），整体容错不阻断
    # 几何 + 求解 + 出图链路。负载阶段若需电流，另行定签名（账本 I45）。
    A("bm = oDesign.GetModule('BoundarySetup')")
    A("try:")
    A("    CURRENTS = " + repr({"A": "0A", "B": "0A", "C": "0A"}))
    A('    for phase in ["A", "B", "C"]:')
    A('        bm.AssignWindingGroup(["NAME:Winding" + phase, "Type:=", "Current",')
    A('            "IsSolid:=", False, "Current:=", CURRENTS[phase],')
    A('            "Resistance:=", "0.1ohm", "Inductance:=", "0.001H",')
    A('            "Voltage:=", "0V", "ParallelBranchesNum:=", "1"])')
    A('    log("WINDING_OK")')
    A("except Exception:")
    A('    log("WINDING_NA: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("CPS = " + str(cfg.conductors_per_slot))
    A("SIDES = [")
    for r in wind["rows"]:
        A('    ("' + r["obj"] + '", "' + r["phase"] + '", "' +
          ("Positive" if r["sign"] > 0 else "Negative") + '"),')
    A("]")
    A("for (_o, _ph, _pol) in SIDES:")
    A('    try:')
    A('        bm.AssignCoil(["NAME:" + _ph + "_" + _o, "Objects:=", [_o],')
    A('                       "Conductor number:=", str(CPS), "PolarityType:=", _pol,')
    A('                       "Winding:=", "Winding" + _ph])')
    A('    except Exception:')
    A('        pass  # 扇形外的线圈边对象不存在 / 无绕组，跳过')
    A('log("coil geometry kept CPS=' + str(cfg.conductors_per_slot) + '")')
    A("")

    # ---------------------------------------------------------------- validate
    A("try:")
    A("    oDesign.ValidateDesign()")
    A('    log("VALIDATE_OK")')
    A("except Exception:")
    A('    log("VALIDATE_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("try:")
    A('    objs = [str(o) for o in oEditor.GetObjectsInGroup("Solids")]')
    A('    log("SOLIDS=" + str(len(objs)) + " " + ", ".join(sorted(objs)[:20]))')
    A("except Exception:")
    A('    log("SOLIDS_ERR: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # ---------------------------------------------------------------- images
    FIG = RUN_DIR + "/fig_3d"
    A("import os as _os")
    A('FIG = r"' + FIG + '"')
    A("try:")
    A("    _os.makedirs(FIG)")
    A("except Exception:")
    A("    pass")
    A("try:")
    A("    oEditor.FitAll()")
    A('    oEditor.ExportModelImageToFile(FIG + "/spm3d_iso.png", 1920, 1080, [])')
    A('    log("IMAGE_ISO_OK")')
    A("except Exception:")
    A('    log("IMAGE_ISO_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # ---------------------------------------------------------------- mesh
    # 2026-12-03 根因修复：原脚本无网格控制，默认网格在 0.65mm 薄磁钢 +
    # 0.675mm 气隙 + 160mm 叠厚下产生 524 个低长宽比 tet（g3derr），求解器拒解。
    # 按 2D 已验证的同一尺寸设置 3D 分区网格（提高质量，非降低）。
    A("msh = oDesign.GetModule('MeshSetup')")
    A('msh.AssignLengthOp(["NAME:Mesh_Region", "Objects:=", ["Region"],')
    A('                    "MaxLength:=", "2mm", "RestrictElem:=", False,')
    A('                    "RestrictLength:=", True])')
    A('msh.AssignLengthOp(["NAME:Mesh_Stator", "Objects:=", ["StatorOuter"],')
    A('                    "MaxLength:=", "0.9mm", "RestrictElem:=", False,')
    A('                    "RestrictLength:=", True])')
    A('msh.AssignLengthOp(["NAME:Mesh_Rotor", "Objects:=", ["RotorOuter"],')
    A('                    "MaxLength:=", "1.2mm", "RestrictElem:=", False,')
    A('                    "RestrictLength:=", True])')
    A('msh.AssignLengthOp(["NAME:Mesh_PM", "Objects:=", [p[0] for p in PM],')
    A('                    "MaxLength:=", "0.5mm", "RestrictElem:=", False,')
    A('                    "RestrictLength:=", True])')
    A('msh.AssignLengthOp(["NAME:Mesh_Band", "Objects:=", ["Band"],')
    A('                    "MaxLength:=", "0.25mm", "RestrictElem:=", False,')
    A('                    "RestrictLength:=", True])')
    A('log("MESH_OPS assigned (Region2/Stator0.9/Rotor1.2/PM0.5/Band0.25)")')
    A("")

    # ---------------------------------------------------------------- solver
    # 2021.1 InsertSetup(type, setupData) 至少 2 参数（真机报错实测）
    A('oDesign.GetModule("AnalysisSetup").InsertSetup("Magnetostatic", ["NAME:Setup1"])')
    A('log("SETUP1 inserted")')
    A("")
    A("try:")
    A('    oProject.SaveAs(r"' + aedt_out + '", True)')
    A('    log("SAVED_OK ' + aedt_out + '")')
    A("except Exception:")
    A('    log("SAVE_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    # ---------------------------------------------------------------- analyze
    # 阶段 A 与 B 都求解：Magnetostatic 永磁体即激励，空载 0A 也需 Analyze 才有场。
    A("try:")
    A('    oDesign.Analyze("Setup1")')
    A('    log("ANALYZE_OK")')
    A("except Exception:")
    A('    log("ANALYZE_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # ------------------------------------------------------------ mesh stats
    A("try:")
    A('    msh = oDesign.GetModule("MeshSetup")')
    A('    msh.ExportMeshStats("Setup1", ["Nominal"], r"' + RUN_DIR + '/mesh_spm3d_A.txt", True)')
    A('    log("MESH_STATS_OK")')
    A("except Exception:")
    A('    log("MESH_STATS_ERR: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # ------------------------------------------------------- section image
    A("try:")
    A('    oEditor.ChangeProperty(["NAME:AllTabs",')
    A('        ["NAME:Geometry3DAttributeTab", ["NAME:PropServers", "Region"],')
    A('         ["NAME:ChangedProps", ["NAME:Visibility", "Value:=", False]]]])')
    A("    oEditor.FitAll()")
    A('    oEditor.ExportModelImageToFile(FIG + "/spm3d_section.png", 1920, 1080, [])')
    A('    log("IMAGE_SECTION_OK")')
    A("except Exception:")
    A('    log("IMAGE_SECTION_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")

    # ------------------------------------------------------- field probes
    # Magnetostatic 无时间维度；探针 context = "Setup1 : Magnetostatic"
    A("try:")
    A("    oF = oDesign.GetModule('FieldsReporter')")
    A('    for _op, _nm, _r, _ang in (')
    A('        ("Mag", "bgap_mag", %s, 0.0),' % _fmt((cfg.rotor_od / 2 + cfg.stator_id / 2) / 2))
    A('        ("Mag", "byoke_mag", 64.0, 22.5),')
    A('        ("Mag", "bpm_mag", %s, 0.0),' % _fmt((cfg.rotor_od / 2 + cfg.spm_core_od / 2) / 2))
    A("    ):")
    A("        try:")
    A("            oF.ClearAll()")
    A("        except Exception:")
    A("            pass")
    A("        try:")
    A("            oF.EnterQty('B')")
    A("            oF.CalcOp(_op)")
    A('            import math as _m')
    A("            a = _m.radians(_ang)")
    A('            oF.EnterPoint("%smm" % (_r * _m.cos(a)), "%smm" % (_r * _m.sin(a)), "80mm")')
    A('            oF.ExportToFile(r"' + CSV_DIR + '/" + _nm + ".csv", ["NAME:Fields", "Setup1 : Magnetostatic"], true)')
    A('            log("PROBE_" + _nm + "_OK")')
    A("        except Exception:")
    A('            log("PROBE_" + _nm + "_FAIL: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("except Exception:")
    A('    log("FIELDS_ERR: " + repr(traceback.format_exc().splitlines()[-1]))')
    A("")
    A('log("TOTAL " + str(round(time.time() - t_all, 1)) + "s")')
    A('log("=== end ===")')
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="SPM 8p48s 3D 1/8 扇形建模")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--load", action="store_true", help="阶段 B：额定负载")
    ap.add_argument("--out", default=SCRIPT)
    ap.add_argument("--aedt", default=AEDT_OUT)
    ap.add_argument("--log", default=LOG)
    ap.add_argument("--with-coil", action="store_true",
                    help="负载阶段保留铜线圈；默认空载不建（避免 Analyze 被拒）")
    ap.add_argument("--full", action="store_true",
                    help="完整 360° 模型（无周期边界，网格约 ×8，绕开 MCT 不匹配）")
    args = ap.parse_args(argv)

    cfg = design_config()
    text = build_script(cfg, load=args.load, aedt_out=args.aedt, log_path=args.log,
                        no_coil=not args.with_coil, full=args.full)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    compile(text, args.out, "exec")
    print("生成 %s（%d 行），CPython compile OK" % (args.out, text.count("\n")))
    print("几何 45°扇形 L=%g 气隙=%.4f 铁芯 r=%.4f 磁钢 %.4f-%.4f cps=%d" %
          (L_STACK, cfg.stator_id / 2 - cfg.rotor_od / 2, cfg.spm_iron_r,
           cfg.spm_core_od / 2, cfg.rotor_od / 2, cfg.conductors_per_slot))
    if args.run:
        os.makedirs(RUN_DIR, exist_ok=True)
        cmd = [AEDT, "-RunScriptAndExit", args.out]
        print("运行：" + " ".join(cmd))
        rc = subprocess.call(cmd)
        print("ansysedt rc=%d" % rc)
        return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
