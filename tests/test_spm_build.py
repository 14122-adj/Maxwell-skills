#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SPM 贴片平行充磁建模护栏（2026-11-26）

钉住三件在 SPM_DESIGN.md 里写错会静默出错的事：
  1. 贴片外表面必须回到 rotor_od/2=45.825 ⇒ 气隙仍 0.675、Band 半径 45.825
     (=PM 外径半径，E70 口径 v2)、AirgapRing 吃满整气隙；
     若按 SPM_DESIGN.md §2 的 43.7825 会把 Band 切进磁钢。
  2. 8 块磁钢极性 NSNSNSNS；平行充磁矢量 = sign·u(k·45°)，不是辐射状。
  3. 定子/绕组/网格与 IPM 同源，只有转子段变化（sheet=109=5+8+96）。
"""
import math
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJ = os.path.join(_HERE, "projects", "IPM_8p48s")
if _PROJ not in sys.path:
    sys.path.insert(0, _PROJ)

import spm_build  # noqa: E402


def test_spm_geometry_selfconsistent():
    cfg = spm_build.SPMConfig()
    snap = spm_build.spm_snapshot(cfg)
    assert snap["core_od"] == pytest.approx(86.89, abs=1e-9)
    assert snap["pm_t"] == pytest.approx(2.38, abs=1e-9)
    # 磁钢外表面 + 铁芯半径 = 气隙内边界
    assert snap["pm_outer_r"] == pytest.approx(45.825, abs=1e-9)
    assert snap["pm_inner_r"] == pytest.approx(43.445, abs=1e-9)
    # I32：铁芯缩 0.02mm 装配胶缝，避免与贴片共面 intersect
    assert snap["iron_r"] == pytest.approx(43.425, abs=1e-9)
    assert snap["glue_gap"] == pytest.approx(0.02, abs=1e-9)
    assert snap["pm_inner_r"] - snap["iron_r"] == pytest.approx(0.02, abs=1e-9)
    assert snap["airgap"] == pytest.approx(0.675, abs=1e-9)
    # E70 口径 v2：Band 直径 = 永磁体外径；AirgapRing 吃满整气隙
    assert snap["band_r"] == pytest.approx(45.825, abs=1e-9)
    assert snap["ring_inner_r"] == pytest.approx(45.825, abs=1e-9)
    assert snap["band_diameter"] == pytest.approx(91.65, abs=1e-9)
    assert snap["ring_thickness"] == pytest.approx(0.675, abs=1e-9)
    assert snap["band_r"] == snap["ring_inner_r"] == snap["pm_outer_r"]
    assert snap["ring_area"] == pytest.approx(math.pi * (46.5 ** 2 - 45.825 ** 2), rel=1e-9)
    assert snap["n_sheets"] == 109


def test_spm_magnets_polarity_and_vectors():
    cfg = spm_build.SPMConfig()
    mags = spm_build.spm_magnets(cfg)
    assert len(mags) == 8
    assert "".join("N" if m["sign"] > 0 else "S" for m in mags) == "NSNSNSNS"
    for i, m in enumerate(mags):
        a = math.radians(i * 45.0)
        s = 1.0 if i % 2 == 0 else -1.0
        assert m["gx"] == pytest.approx(s * math.cos(a), abs=1e-9)
        assert m["gy"] == pytest.approx(s * math.sin(a), abs=1e-9)
        assert math.hypot(m["gx"], m["gy"]) == pytest.approx(1.0, abs=1e-9)
        # 极轴相邻差 45°，不是相邻矢量严格反号（后者是辐射状错误实现）
        assert m["center_deg"] == pytest.approx(i * 45.0, abs=1e-9)
    # 8 块面积一致（弧形瓦片，极弧 0.85）
    areas = [m["area"] for m in mags]
    assert max(areas) - min(areas) < 1e-6


def test_spm_magnet_radii_no_airgap_intrusion():
    cfg = spm_build.SPMConfig()
    r_core = cfg.spm_core_od / 2
    r_out = cfg.rotor_od / 2
    for m in spm_build.spm_magnets(cfg):
        rs = [math.hypot(x, y) for (x, y) in m["pts"]]
        assert min(rs) == pytest.approx(r_core, abs=1e-6)
        assert max(rs) == pytest.approx(r_out, abs=1e-6)
        # 任一磁钢点都不得越过气隙内边界
        assert max(rs) <= cfg.stator_id / 2 - cfg.airgap + 1e-6


def test_spm_build_script_has_required_blocks():
    cfg = spm_build.SPMConfig()
    text = spm_build.build_script(cfg, log_path="D:/ANSYS_Run/spm_m1.log")
    compile(text, "<spm>", "exec")
    assert text.count('oDefinitionManager.EditMaterial("NdFe35_') == 8
    assert '"DirComp1:=", "1", "DirComp2:=", "0"' in text
    assert '"DirComp1:=", "-0.707107", "DirComp2:=", "-0.707107"' in text
    assert 'Mesh_Airgap' in text and '"MaxLength:=", "0.15mm"' in text
    assert 'band_r = 91.65 / 2.0  # = 永磁体外径 r=45.8250 mm' in text
    assert text.count("CPS = 10") == 1
    assert "CURRENTS = " in text and '"A": "0A"' in text


def test_spm_core_od_single_variable_scan():
    """厚度单变量只改 core_od，气隙/Band/环自动保持。"""
    cfg = spm_build.SPMConfig()
    for core in (84.57, 86.89, 89.21):   # t = 3.54 / 2.38 / 1.22
        cfg.spm_core_od = core
        snap = spm_build.spm_snapshot(cfg)
        assert snap["airgap"] == pytest.approx(0.675, abs=1e-9)
        assert snap["band_r"] == pytest.approx(45.825, abs=1e-9)
        assert snap["ring_area"] == pytest.approx(195.782090676, rel=1e-9)


def test_spm_rotor_init_deg_identity():
    """rotor_init_deg=0 必须与默认几何逐位一致（D5 斜槽恒等护栏）。"""
    base = spm_build.SPMConfig()
    from dataclasses import replace
    rotated = replace(base, rotor_init_deg=0.0)
    a = spm_build.spm_magnets(base)
    b = spm_build.spm_magnets(rotated)
    for ma, mb in zip(a, b):
        assert ma["pts"] == mb["pts"]
        assert ma["gx"] == mb["gx"] and ma["gy"] == mb["gy"]
        assert ma["center_deg"] == mb["center_deg"]


def test_spm_rotor_init_deg_rotates_geometry_and_vectors():
    """旋转角 Δ_mech：极轴与平行充磁矢量同步转 Δ，极性/半径/气隙不变。"""
    import math as _m
    from dataclasses import replace
    cfg = spm_build.SPMConfig()
    delta = 2.8125   # 0.75 × 7.5° 槽距的一半
    rc = replace(cfg, rotor_init_deg=delta)
    for m0, m1 in zip(spm_build.spm_magnets(cfg), spm_build.spm_magnets(rc)):
        assert m1["center_deg"] == pytest.approx(m0["center_deg"] + delta, abs=1e-9)
        a0 = _m.radians(m0["center_deg"])
        a1 = _m.radians(m1["center_deg"])
        s = 1.0 if m0["sign"] > 0 else -1.0
        assert m1["gx"] == pytest.approx(s * _m.cos(a1), abs=1e-9)
        assert m1["gy"] == pytest.approx(s * _m.sin(a1), abs=1e-9)
        assert m1["sign"] == m0["sign"]
        assert math.hypot(m1["gx"], m1["gy"]) == pytest.approx(1.0, abs=1e-9)
        for (x0, y0), (x1, y1) in zip(m0["pts"], m1["pts"]):
            assert math.hypot(x1, y1) == pytest.approx(math.hypot(x0, y0), abs=1e-9)
    snap = spm_build.spm_snapshot(rc)
    assert snap["airgap"] == pytest.approx(0.675, abs=1e-9)
    assert snap["band_r"] == pytest.approx(45.825, abs=1e-9)


def test_spm_cps_knob_writes_conductor_number_only():
    """I35 降匝数单变量：cps 只改 Conductor number，几何/气隙/Band 逐字不变。"""
    from dataclasses import replace
    base = spm_build.SPMConfig()
    c8 = replace(base, spm_core_od=90.35, pm_pole_arc=0.90,
                 conductors_per_slot=8)
    text = spm_build.build_script(c8, log_path="D:/ANSYS_Run/spm_c8.log")
    compile(text, "<spm_c8>", "exec")
    assert "CPS = 8" in text
    assert "CPS = 10" not in text
    # 几何与气隙/Band 不受匝数影响
    snap = spm_build.spm_snapshot(c8)
    assert snap["pm_t"] == pytest.approx(0.65, abs=1e-9)
    assert snap["airgap"] == pytest.approx(0.675, abs=1e-9)
    assert snap["band_r"] == pytest.approx(45.825, abs=1e-9)
    # 与 cps=10 同几何对比：除 CPS 行外生成脚本逐字一致
    c10 = replace(c8, conductors_per_slot=10)
    text10 = spm_build.build_script(c10, log_path="D:/ANSYS_Run/spm_c8.log")
    a = [line for line in text.splitlines() if not line.startswith("CPS =")]
    b = [line for line in text10.splitlines() if not line.startswith("CPS =")]
    assert a == b


def test_spm_m4_cps_knob_meta_and_source(tmp_path, monkeypatch):
    """I35 新基线：M4 起动脉冲图的 --cps 必须落进 meta 几何+source。"""
    import spm_m4_start

    # 生成脚本把路径拼进双引号字面量，Windows 反斜杠会产生 \T 非法转义
    tmp_fwd = str(tmp_path).replace("\\", "/")
    monkeypatch.setattr(spm_m4_start, "RUN_DIR", tmp_fwd)
    monkeypatch.setattr(spm_m4_start, "RESULTS", tmp_fwd)
    rc = spm_m4_start.main([
        "--core-od", "90.35", "--pole-arc", "0.90", "--cps", "8",
        "--imax", "13.978", "--case", "cps8_guard",
    ])
    assert rc == 0
    import json

    meta = json.loads((tmp_path / "spm_m4_start_cps8_guard.json").read_text(encoding="utf-8"))
    assert meta["geometry"]["cps"] == 8
    assert meta["geometry"]["turns_per_phase"] == 128
    assert meta["geometry"]["core_od"] == pytest.approx(90.35)
    assert meta["excitation"]["current_A"] == pytest.approx(13.978)
    assert meta["excitation"]["source"] == "spm_t065c8_new_baseline_I35"
    build_py = tmp_path / "spm_m4_build_cps8_guard.py"
    assert "CPS = 8" in build_py.read_text(encoding="utf-8")


def test_spm_m2_field_probe_guard(tmp_path):
    """I35 遗留补验：ClearAll 必须 try/except（2021.1 无该方法，首跑全 FAIL）；坐标为米。"""
    import ipm_geom
    import ipm_m2_noload as m2n
    import spm_m2_field_probe as fp

    pts = m2n.write_point_files(ipm_geom.IPMConfig(), str(tmp_path / "pts"))
    assert set(pts) == {"gap", "tooth", "yoke"}
    assert pts["gap"][1] == 181
    gap_path = pts["gap"][0]
    with open(gap_path, encoding="ascii") as fh:
        first = fh.readline().split()
    # 点文件单位米：x≈0.046 m，若写成 mm 会是 46；判据用数量级避免写死极角
    assert 0.01 < abs(float(first[0])) < 0.05
    assert abs(float(first[1])) < 1e-9

    text = fp.build_script(pts, aedt_in="D:/ANSYS_Run/x.aedt",
                           csvdir="D:/ANSYS_Run/csv_x", log_path="D:/ANSYS_Run/x.log")
    compile(text, "<field_probe>", "exec")
    lines = text.splitlines()
    # ClearAll 前一行必须是 try:，后两行 except/pass（首跑因裸调用 AttributeError 全 FAIL）
    i = next(i for i, ln in enumerate(lines) if "ClearAll()" in ln)
    assert lines[i - 1].strip() == "try:"
    assert "except Exception:" in lines[i + 1]
    assert lines[i + 2].strip() == "pass"
    assert "'Setup1 : Transient'" in text


def test_od120_scaled_geometry_selfconsistent():
    """§9.2 OD120×L200 缩放：D×0.8 / g×0.8 / L×1.25 / t×0.8 / cps=8。

    t/g 与 OD150 严格相同（0.52/0.54 = 0.65/0.675），Kt∝N·D·L 抵消 ⇒
    电流口径应仍为 13.978 A（本测试只钉几何，不碰 FEA 性能）。
    """
    cfg = spm_build.od120_config(t_pm=0.52, cps=8)
    snap = spm_build.spm_snapshot(cfg)
    assert cfg.stator_od == pytest.approx(120.0, abs=1e-9)
    assert cfg.stator_id == pytest.approx(74.4, abs=1e-9)
    assert cfg.airgap == pytest.approx(0.54, abs=1e-9)
    assert cfg.stack_length == pytest.approx(200.0, abs=1e-9)
    assert cfg.rotor_id == pytest.approx(12.0 * 2, abs=1e-9)
    assert snap["pm_t"] == pytest.approx(0.52, abs=1e-9)
    assert snap["band_r"] == pytest.approx(36.66, abs=1e-9)
    assert snap["ring_inner_r"] == pytest.approx(36.66, abs=1e-9)
    assert snap["airgap"] == pytest.approx(0.54, abs=1e-9)
    assert snap["n_sheets"] == 109
    assert (0.52 / 0.54) == pytest.approx(0.65 / 0.675, rel=1e-12)


def test_aedt_stem_short_name_isolated_from_evidence_chain(monkeypatch, tmp_path):
    """2026-12-02 短名规则：短名只改 .aedt 工程文件名，证据链全不动。

    默认 None 必须逐位复现旧长名；传 stem 时 .aedt 名 ≤20 字符，但
    case / CSV 目录 / build+solve 脚本名 / JSON 证据名全部保持长名。
    """
    import spm_skew_slices as sk

    monkeypatch.setattr(sk, "RUN_DIR", str(tmp_path).replace("\\", "/"))
    cfg = sk.spm_build.SPMConfig()
    currents = {"A": "1*sin(1*Time)", "B": "1*sin(1*Time-2.094)",
                "C": "1*sin(1*Time+2.094)"}
    case = "spm_t065_cps10_skew075_ascheme"

    long = sk.gen_slice(cfg, -2.8125, 0, currents, case)
    short = sk.gen_slice(cfg, -2.8125, 0, currents, case, aedt_stem="t65c10")

    # 默认：旧长名逐位不变
    assert os.path.basename(long["aedt"]) == "SPM_8p48s_M3_%s_s0.aedt" % case
    # 短名：M3_<stem>_s<i>.aedt，去扩展名 ≤20 字符
    assert os.path.basename(short["aedt"]) == "M3_t65c10_s0.aedt"
    assert len(os.path.splitext(os.path.basename(short["aedt"]))[0]) <= 20
    # 证据链隔离：脚本名 / CSV 目录 / 返回路径全部一致
    for key in ("build_py", "solve_py", "csvdir"):
        assert long[key] == short[key], key
    assert short["csvdir"].endswith("csv_spm_m3_%s_s0" % case)
    # 生成脚本内：建模脚本 AEDT_OUT 与求解脚本 AEDT_IN 都写短名
    with open(short["build_py"], encoding="utf-8") as fh:
        build_text = fh.read()
    with open(short["solve_py"], encoding="utf-8") as fh:
        solve_text = fh.read()
    assert "M3_t65c10_s0.aedt" in build_text
    assert "M3_t65c10_s0.aedt" in solve_text
    # 求解脚本 CSVDIR 仍是长名（证据链不断）
    assert ("csv_spm_m3_%s_s0" % case) in solve_text


def test_skew_script_exposes_aedt_stem_cli():
    """CLI 必须暴露 --aedt-stem，否则每日自动化无法指定短名。"""
    import os as _os
    import subprocess
    env = dict(_os.environ)
    env["PYTHONIOENCODING"] = "utf-8"   # GBK 控制台下 --help 含中文会崩
    r = subprocess.run([sys.executable, _os.path.join(_PROJ, "spm_skew_slices.py"),
                        "--help"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    assert r.returncode == 0
    assert "--aedt-stem" in r.stdout


def test_od150_build_script_unchanged_by_od120_scaling():
    """OD120 参数化不得改 OD150 默认 build_script 一字节（缩放域只在 scale<1 生效）。

    哈希随槽型演进：2026-11-29 A 方案（Bs1 1.5→1.0 消台阶 / Hs2 13.5→16.5 /
    yoke 15→12、2026-12-04 y_pad 0.14→0.1248）→ 7078942b4f6fb8a1；
    E70 口径 v2（Band=PM 外径、AirgapRing 吃满气隙）→ b8b001b17e1335fb。
    本测试钉的是「OD120 缩放不得影响 OD150」，不是钉死槽型尺寸
    （槽型由 test_ipm_8p48s 钉）。
    """
    import hashlib
    cfg = spm_build.SPMConfig()
    text = spm_build.build_script(cfg)
    h = hashlib.sha256(text.encode()).hexdigest()[:16]
    assert h == "b8b001b17e1335fb"
    # 绕组扫描域 scale=1 与不传参逐位一致
    import ipm_geom
    a = ipm_geom.coil_layers(cfg, scale=1.0)
    b = ipm_geom.coil_layers(cfg)
    assert a == b


def test_od120_scaled_geometry_selfconsistent():
    """§9.2 OD120×L200 缩放：D×0.8 / g×0.8 / L×1.25 / t×0.8 / cps=8。

    t/g 与 OD150 严格相同（0.52/0.54 = 0.65/0.675），Kt∝N·D·L 抵消 ⇒
    电流口径应仍为 13.978 A（本测试只钉几何，不碰 FEA 性能）。
    """
    cfg = spm_build.od120_config(t_pm=0.52, cps=8)
    snap = spm_build.spm_snapshot(cfg)
    assert cfg.stator_od == pytest.approx(120.0, abs=1e-9)
    assert cfg.stator_id == pytest.approx(74.4, abs=1e-9)
    assert cfg.airgap == pytest.approx(0.54, abs=1e-9)
    assert cfg.stack_length == pytest.approx(200.0, abs=1e-9)
    assert cfg.rotor_id == pytest.approx(12.0 * 2, abs=1e-9)
    assert snap["pm_t"] == pytest.approx(0.52, abs=1e-9)
    assert snap["band_r"] == pytest.approx(36.66, abs=1e-9)
    assert snap["ring_inner_r"] == pytest.approx(36.66, abs=1e-9)
    assert snap["airgap"] == pytest.approx(0.54, abs=1e-9)
    assert snap["n_sheets"] == 109
    assert (0.52 / 0.54) == pytest.approx(0.65 / 0.675, rel=1e-12)


def test_od150_build_script_unchanged_by_od120_scaling():
    """OD120 参数化不得改 OD150 默认 build_script 一字节（缩放域只在 scale<1 生效）。

    哈希随槽型演进：2026-11-29 A 方案（Bs1 1.5→1.0 消台阶 / Hs2 13.5→16.5 /
    yoke 15→12、2026-12-04 y_pad 0.14→0.1248）→ 7078942b4f6fb8a1；
    E70 口径 v2（Band=PM 外径、AirgapRing 吃满气隙）→ b8b001b17e1335fb。
    本测试钉的是「OD120 缩放不得影响 OD150」，不是钉死槽型尺寸
    （槽型由 test_ipm_8p48s 钉）。
    """
    import hashlib
    cfg = spm_build.SPMConfig()
    text = spm_build.build_script(cfg)
    h = hashlib.sha256(text.encode()).hexdigest()[:16]
    assert h == "b8b001b17e1335fb"
    # 绕组扫描域 scale=1 与不传参逐位一致
    import ipm_geom
    a = ipm_geom.coil_layers(cfg, scale=1.0)
    b = ipm_geom.coil_layers(cfg)
    assert a == b
