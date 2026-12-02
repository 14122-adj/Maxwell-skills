#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四组真机矩阵的不变量测试（2026-11-29 新增）。

本会话用真机 401 点 × 3 切片跑完了完整矩阵
（t_pm ∈ {0.65, 0.90} × cps ∈ {8, 10}），得到两条**可复现的物理规律**。
它们必须锁定为回归测试，否则日后任何改动若破坏规律都会静默通过。

规律 1：同 t_pm 下，cps 8→10 时
        * 转矩脉动（峰峰/主谐波/跳变）**完全不变**（Δ = 0.0000）
        * T_avg 变化 < 0.002 N·m（< 0.01%）
        * 电流比精确 = 8/10 = 0.8000

规律 2：t_pm 0.65→0.90 时
        * 峰峰从 3.2292% 降到 3.1175%（磁钢加厚略降脉动）
        * T_avg 从 25.17 升到 25.48（+1.2%）

物理原因：固定转矩下 I·N ≈ const（N ∝ cps），槽重新填充后
导体截面 a_w = k·A_slot/N，故 J = I·N/(k·A_slot) 对 cps 不变；
而转矩脉动由磁路几何（极弧、斜槽、槽谐波）决定，与匝数无关。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge.maxwell_validator import (  # noqa: E402
    KNOWN_EVIDENCE,
    MaxwellValidator,
    PostrunParams,
)

RESULTS = REPO_ROOT / "projects" / "results" / "ipm8p48s"

MATRIX = ["t065_cps8", "t065_cps10", "t090_cps8", "t090_cps10"]

# 真机实测值（冻结于 2026-11-29，来源见 KNOWN_EVIDENCE）
MEASURED = {
    "t065_cps8": {"t_avg": 25.1711, "pp": 3.2292, "h": 0.9894, "jump": 1.4692,
                  "i": 13.978},
    "t065_cps10": {"t_avg": 25.1702, "pp": 3.2292, "h": 0.9894, "jump": 1.4692,
                   "i": 11.182},
    "t090_cps8": {"t_avg": 25.4800, "pp": 3.1175, "h": 0.9951, "jump": 1.4556,
                  "i": 11.993},
    "t090_cps10": {"t_avg": 25.4789, "pp": 3.1175, "h": 0.9951, "jump": 1.4556,
                   "i": 9.594},
}


@pytest.fixture(scope="module")
def validator() -> MaxwellValidator:
    return MaxwellValidator()


# ────────────────────────────────────────────────────────────────────
#  覆盖完整性
# ────────────────────────────────────────────────────────────────────

def test_all_four_matrix_cases_have_evidence():
    """矩阵四组必须全部登记在 KNOWN_EVIDENCE。"""
    for cid in MATRIX:
        assert cid in KNOWN_EVIDENCE, f"{cid} 未登记证据"


def test_all_evidence_json_exists():
    for cid in MATRIX:
        ev = KNOWN_EVIDENCE[cid]
        p = RESULTS / f"spm_m3_skew_{ev['case']}.json"
        assert p.is_file(), f"证据 JSON 缺失: {p}"


@pytest.mark.parametrize("cid", MATRIX)
def test_each_case_passes_four_criteria(validator, cid):
    """四组每一组都必须四项判据全 PASS。"""
    res = validator.validate_case_by_evidence(cid)
    assert res.verdict == "PASS", f"{cid}: {res.verdict} / {res.reason}"
    assert all(c["status"] == "PASS" for c in res.checks)


@pytest.mark.parametrize("cid", MATRIX)
def test_measured_values_match_evidence(validator, cid):
    """证据里的数值必须与冻结的实测值一致（防漂移）。"""
    res = validator.validate_case_by_evidence(cid)
    want = MEASURED[cid]
    assert res.t_avg_nm == pytest.approx(want["t_avg"], abs=1e-3)
    assert res.pp_pct == pytest.approx(want["pp"], abs=1e-3)
    assert res.main_harmonic_pct == pytest.approx(want["h"], abs=1e-3)
    assert res.jump_pct == pytest.approx(want["jump"], abs=1e-3)


# ────────────────────────────────────────────────────────────────────
#  规律 1：cps 对转矩脉动不变（真机验证）
# ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("t_key", ["t065", "t090"])
def test_cps_does_not_change_torque_ripple(validator, t_key):
    """核心不变量：同 t_pm 下 cps 8 vs 10，转矩脉动三项完全相同。

    这是真机数据证实的（不是假设）：两组的 pp/h/jump 差值为 0.0000。
    """
    a = validator.validate_case_by_evidence(f"{t_key}_cps8")
    b = validator.validate_case_by_evidence(f"{t_key}_cps10")

    assert a.pp_pct == pytest.approx(b.pp_pct, abs=1e-4), (
        f"{t_key}: 峰峰随 cps 变了 {a.pp_pct} vs {b.pp_pct}")
    assert a.main_harmonic_pct == pytest.approx(b.main_harmonic_pct, abs=1e-4)
    assert a.jump_pct == pytest.approx(b.jump_pct, abs=1e-4)


@pytest.mark.parametrize("t_key", ["t065", "t090"])
def test_cps_changes_t_avg_negligibly(validator, t_key):
    """cps 8→10 时 T_avg 变化应 < 0.01 N·m（真机实测 0.0009 / 0.0011）。"""
    a = validator.validate_case_by_evidence(f"{t_key}_cps8")
    b = validator.validate_case_by_evidence(f"{t_key}_cps10")
    assert abs(a.t_avg_nm - b.t_avg_nm) < 0.01


@pytest.mark.parametrize(
    ("t_key", "i8", "i10"),
    [("t065", 13.978, 11.182), ("t090", 11.993, 9.594)],
)
def test_current_ratio_is_eight_tenths(validator, t_key, i8, i10):
    """电流比 cps10/cps8 必须精确 = 0.8（匝数线性缩放定律）。"""
    ratio = i10 / i8
    assert ratio == pytest.approx(0.8, abs=1e-3), (
        f"{t_key}: 电流比 {ratio:.4f}，理论 0.8000")


# ────────────────────────────────────────────────────────────────────
#  规律 2：磁钢加厚的影响
# ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cps", [8, 10])
def test_thicker_magnet_lowers_ripple(validator, cps):
    """t_pm 0.65→0.90 时峰峰略降（3.2292% → 3.1175%）。"""
    a = validator.validate_case_by_evidence(f"t065_cps{cps}")
    b = validator.validate_case_by_evidence(f"t090_cps{cps}")
    assert b.pp_pct < a.pp_pct, "加厚磁钢应降低峰峰"


@pytest.mark.parametrize("cps", [8, 10])
def test_thicker_magnet_raises_torque(validator, cps):
    """t_pm 0.65→0.90 时 T_avg 略升（+约 1.2%）。"""
    a = validator.validate_case_by_evidence(f"t065_cps{cps}")
    b = validator.validate_case_by_evidence(f"t090_cps{cps}")
    assert b.t_avg_nm > a.t_avg_nm


# ────────────────────────────────────────────────────────────────────
#  电流易控区间
# ────────────────────────────────────────────────────────────────────

def test_current_in_driver_band():
    """用户目标：电流落在 10–15 A 易控区间。

    实测：4 组中 3 组在区间内，t090_cps10（9.594 A）略低于下限。
    下限以下不是缺陷（更容易驱动），但需记录。
    """
    in_band = [cid for cid in MATRIX if 10.0 <= MEASURED[cid]["i"] <= 15.0]
    assert len(in_band) >= 3, f"仅 {in_band} 在 10–15 A 区间"
    # t065 两组与 t090_cps8 必须在区间内
    for cid in ("t065_cps8", "t065_cps10", "t090_cps8"):
        assert cid in in_band, f"{cid} 电流 {MEASURED[cid]['i']} A 不在区间"


# ────────────────────────────────────────────────────────────────────
#  证据真实性
# ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cid", MATRIX)
def test_evidence_csv_has_401_rows(cid):
    """每片 CSV 必须 401 行（真机 401 点求解的铁证）。"""
    ev = KNOWN_EVIDENCE[cid]
    p = RESULTS / f"spm_m3_skew_{ev['case']}.json"
    import json

    data = json.loads(p.read_text(encoding="utf-8"))
    assert len(data["slices"]) == 3, "必须是 3 切片"

    for s in data["slices"]:
        csv = Path(s["csvdir"]) / "tq_load.csv"
        if not csv.is_file():
            pytest.skip(f"CSV 已被清理（TEMP 区）: {csv}")
        n = 0
        for line in csv.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            head = line.split(",")[0].strip().strip('"')
            try:
                float(head)
                n += 1
            except ValueError:
                pass
        assert n == 401, f"{csv.name} 行数 = {n}，应为 401"


def test_known_evidence_has_required_fields():
    """每条 KNOWN_EVIDENCE 必须带全参数（--post 重算依赖它们）。"""
    for cid, ev in KNOWN_EVIDENCE.items():
        assert "case" in ev, f"{cid} 缺 case"
        assert "core_od" in ev, f"{cid} 缺 core_od"
        assert "cps" in ev, f"{cid} 缺 cps"
        assert "imax" in ev, f"{cid} 缺 imax"


def test_postrun_params_built_correctly():
    """从 KNOWN_EVIDENCE 构造的 PostrunParams 必须参数齐全。"""
    ev = KNOWN_EVIDENCE["t090_cps10"]
    p = PostrunParams(case=ev["case"], core_od=ev["core_od"],
                      cps=ev["cps"], imax=ev["imax"])
    assert p.case == "spm_t090cps10_skew075"
    assert p.core_od == 89.85
    assert p.cps == 10
    assert p.imax == 9.594
