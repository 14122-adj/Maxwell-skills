"""E23 —— 磁路窗预筛接入 run_motor.py --check-only 前置（BACKLOG §8 E23）。

验收口径：
- 6 组参数脚本 build SHA 逐位不变（默认关，generate 证据结构不变）
- --check-only baseline 仍 rc=0、出窗组合被拒（rc≠0）
- 判据引用 ipm_m2_check 未改、冻结资产零改动
- SPECS 仍是 34 项参数（磁路闸门是独立 flag，不破坏参数计数契约）
"""
from __future__ import annotations

import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import e22_prescreen as e22  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import run_motor  # noqa: E402
from tests.test_run_motor import LOCKED_BUILD_SHA, GROUP_OVERRIDES  # noqa: E402


def _v(**over):
    v = run_motor.defaults()
    v.update(over)
    return v


def test_specs_count_still_34_flag_not_a_param():
    """磁路闸门是独立 flag，不进 SPECS；参数计数契约 34 逐字不变。"""
    assert len(run_motor.SPECS) == 34
    assert "magnetic_prescreen" not in run_motor.SPECS
    ap = run_motor.build_parser()
    assert "--magnetic-prescreen" in ap.format_help()


def test_default_check_only_rc0_unchanged():
    """默认关：baseline --check-only rc=0，非法 Rs 仍 rc=2，逐字不变。"""
    assert run_motor.main(["--case", "e23d", "--check-only", "--quiet"]) == 0
    assert run_motor.main(["--case", "e23b", "--Rs", "2.2",
                           "--check-only", "--quiet"]) == 2


def test_default_generate_evidence_has_no_prescreen_field():
    """默认关：generate 证据 JSON 无 magnetic_prescreen 字段（逐字不变）。"""
    v = _v(case="e23nogate")
    cfg = run_motor.build_config(v)
    geom = run_motor.validate_geometry(cfg, v)
    ev = run_motor.generate(cfg, v, geom)
    assert "magnetic_prescreen" not in ev


def test_prescreen_gate_rejects_out_of_window_check_only():
    """开关开 + 出窗组合（t=0.30）：check-only rc=2，单 case 在生成前被拒。"""
    rc = run_motor.main(["--case", "e23out", "--tpm", "0.30", "--cps", "7",
                         "--pole-arc", "0.82", "--magnetic-prescreen",
                         "--check-only", "--quiet"])
    assert rc == 2


def test_prescreen_gate_allows_golden_point_check_only():
    """开关开 + 黄金点 t=0.96/cps7/arc0.82：check-only rc=0。"""
    rc = run_motor.main(["--case", "e23in", "--tpm", "0.96", "--cps", "7",
                         "--pole-arc", "0.82", "--magnetic-prescreen",
                         "--check-only", "--quiet"])
    assert rc == 0


def test_gate_uses_e22_single_source():
    """闸门结果逐位等于 e22_prescreen（单一真源，无第二份判据）。"""
    v = _v(tpm=0.96, cps=7, **{"pole-arc": 0.82}, magnetic_prescreen=True)
    g = run_motor.magnetic_window_prescreen(v)
    ref = e22.prescreen(0.96, 7, 0.82)
    assert g["verdict"] == ref["verdict"]
    assert abs(g["bg_pred"] - ref["bg_pred"]) < 1e-12
    assert abs(g["bemf_pred"] - ref["bemf_pred"]) < 1e-12
    v_off = run_motor.magnetic_window_prescreen(_v())
    assert v_off is None


def test_gate_writes_prescreen_into_evidence_when_on():
    """开关开：generate 证据含 magnetic_prescreen 先验字段与 caveat。"""
    v = _v(case="e23evi", tpm=0.96, cps=7, **{"pole-arc": 0.82},
           magnetic_prescreen=True)
    cfg = run_motor.build_config(v)
    geom = run_motor.validate_geometry(cfg, v)
    mg = run_motor.magnetic_window_prescreen(v)
    ev = run_motor.generate(cfg, v, geom, prescreen=mg)
    p = ev["magnetic_prescreen"]
    assert p["enabled"] is True
    assert p["verdict"] == "WORTH_FEA"
    assert p["feasible"] is True
    assert "非 FEA" in p["caveat"]
    assert p["bg_window"] == list(chk.BG_RANGE)


def test_six_group_build_sha_byte_identical_after_gate():
    """6 组 build SHA 逐位不变（闸门只在 main 前置，generate 默认路径零改动）。"""
    for group, overrides in GROUP_OVERRIDES.items():
        v = _v(**overrides)
        v["case"] = "guard_" + group
        cfg = run_motor.build_config(v)
        geom = run_motor.validate_geometry(cfg, v)
        ev = run_motor.generate(cfg, v, geom)
        with open(ev["outputs"]["script"], encoding="utf-8") as fh:
            digest = hashlib.sha256(fh.read().encode("utf-8")).hexdigest()
        assert digest == LOCKED_BUILD_SHA[group], group


def test_criteria_referenced_not_copied():
    """判据全引用 ipm_m2_check，未复制数字、未改判据。"""
    g = e22.prescreen(0.96, 7, 0.82)
    assert g["bg_window"] == list(chk.BG_RANGE)
    assert g["bemf_window"] == list(chk.BEMF_RANGE)
    assert chk.BG_RANGE == (0.70, 0.90)
    assert chk.BEMF_RANGE == (118.0, 145.0)
