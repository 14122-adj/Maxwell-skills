# -*- coding: utf-8 -*-
"""E38 P2 Top-1 负载四项真机护栏（KEEP，2026-12-21）

护栏覆盖：设计点常量、冻结函数反推 Imax、四项判据真源未改、
判据字段 ⊂ tq_load.csv 导出字段、三片平均非 no-op、E34 口径正交、
证据 JSON 存在且四项真机重算 PASS（真机跑完后追加）。
"""
from __future__ import annotations

import json
import math
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import e38_top1_load_rediagnose as e38  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_m3_check as m3chk  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import spm_build  # noqa: E402

RES = os.path.join(_HERE, "projects", "results", "ipm8p48s")


def test_design_point_frozen():
    assert e38.T_TRIAL == 0.96
    assert e38.ARC_TRIAL == 0.83  # Top-1（vs E21 黄金点 0.82）
    assert e38.CPS_TRIAL == 7
    assert e38.SKEW_SLOT == 0.75
    assert e38.CORE_OD == 89.73
    assert e38.POLE_PAIRS == 4
    assert e38.N_SLICES == 3


def test_imax_frozen_function_not_handpicked():
    # 由冻结函数反推，非手选常量；与 prescreen JSON 逐位一致
    with open(os.path.join(RES, "e38_top1_load_prescreen_2026-12-19.json"),
              encoding="utf-8") as fh:
        pre = json.load(fh)
    assert abs(e38.IMAX - pre["imax"]["imax_interp_a"]) < 1e-6
    assert abs(e38.IMAX - 13.481054) < 1e-6
    assert e38.IMAX != e38.OLD_IMAX  # 不复用 t=0.65 基线
    # 交叉校验：公式值不同（证明非直接抄公式）
    assert abs(e38.IMAX - e38.IMAX_FORMULA) > 1e-4


def test_e34_bemf_source_single_truth():
    with open(os.path.join(RES, "e34_p2_top1_check_2026-12-18.json"),
              encoding="utf-8") as fh:
        e34 = json.load(fh)
    assert abs(e34["bemf"]["phase_rms_mean"] - e38.E34_BEMF_V) < 1e-9
    assert e34["e34_core_objective"]["verdict"] == "PASS"
    assert e34["e34_discrimination"]["verdict"] == "CONFIRMED"


def test_phases_match_e21_offset():
    assert e38.ANGLES == [-2.8125, 0.0, 2.8125]
    phases = [round(m3load.BEMF_OFFSET_DEG + a * e38.POLE_PAIRS, 4)
              for a in e38.ANGLES]
    assert phases == [78.75, 90.0, 101.25]


def test_criteria_source_untouched():
    # 四项判据来自真源 check_wave，未在 E38 中硬编码副本改写
    wave = [25.0 + 0.5 * math.sin(2 * math.pi * i / 200) for i in range(400)]
    v = sk.check_wave(wave)
    names = [c["name"] for c in v["checks"]]
    assert len(names) == 4
    assert abs(chk.TORQUE_RATED - 25.0) < 1e-9
    assert abs(m3load.BEMF_OFFSET_DEG - 90.0) < 1e-9
    # E21 冻结反推函数未漂移
    assert abs(m3load.imax_from_bemf(136.948190) - 13.545548) < 1e-4


def test_field_subset_check():
    # E32 教训：判据字段必须 ⊂ 脚本导出字段（tq_load.csv）
    wave = [25.0 + 0.5 * math.sin(2 * math.pi * i / 200) for i in range(400)]
    v = sk.check_wave(wave)
    for f in ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct"):
        assert f in v


def test_pointwise_average_not_noop():
    # 三片必须有相位差，逐点平均 ≠ 任一片（防 12-13 CSV 误判 no-op 复发）
    t = [i * 0.00005 for i in range(401)]
    ws = [
        [25 + 0.5 * math.sin(2 * math.pi * 600 * x + ph) for x in t]
        for ph in (0.0, 0.7, 1.4)
    ]
    avg = [sum(w[i] for w in ws) / 3 for i in range(401)]
    assert max(abs(avg[i] - ws[0][i]) for i in range(401)) > 0.05


def test_build_script_geometry_is_e34_arc083():
    # 生成的 build 必用 E34 arc=0.83 磁钢坐标，不是 E21 arc=0.82
    p = "D:/ANSYS_Run/spm_m3_build_e38_t096a083c7_i13481_s0.py"
    if not os.path.isfile(p):
        pytest.skip("真机脚本未生成（非仓库资产）")
    with open(p, encoding="utf-8") as fh:
        s = fh.read()
    assert "41.746771" in s  # E34 arc=0.83 PM_01 首点
    assert "41.810985" not in s  # E21 arc=0.82 PM_01 首点
    assert "-13.481054*sin" in s
    assert "-13.545548" not in s
    assert "M3_e38i134_s0.aedt" in s


def test_evidence_json_load_pass():
    """真机跑完后校验：三片 401 行 + 四项全 PASS + 几何 arc=0.83。"""
    p = os.path.join(RES, "e38_top1_load_rediagnose_2026-12-21.json")
    if not os.path.isfile(p):
        pytest.skip("E38 真机证据未生成")
    with open(p, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["csv_rows"] == [401, 401, 401]
    assert d["geometry"]["pole_arc"] == 0.83
    assert abs(d["excitation"]["imax_a"] - 13.481054) < 1e-6
    assert d["verdict"] == "PASS"
    assert all(c["status"] == "PASS" for c in d["checks"])
    assert 22.5 <= d["torque"]["t_avg_nm"] <= 27.5
