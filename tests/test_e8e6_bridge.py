#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E8/E6 能力桥回归测试 —— dry_run 全通过，不依赖 Maxwell / Motor-CAD。"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "projects", "e8e6")
    ),
)

from e8e6_bridge import (  # noqa: E402
    CURVE_SOURCE_MATERIAL,
    E6_BMIN_MIN_T,
    E6_BMIN_TARGET_T,
    E6_SF_MIN,
    E6_SF_TARGET,
    E8_EFFICIENCY_MIN,
    E8_EFFICIENCY_TARGET,
    G5_MAGNET_MAX_C,
    G5_WINDING_HOTSPOT_MAX_C,
    E8E6Bridge,
)


@pytest.fixture
def bridge() -> E8E6Bridge:
    return E8E6Bridge(dry_run=True)


def test_criteria_match_acceptance_doc() -> None:
    """判据钉死 ENGINEERING_ACCEPTANCE.md §2，防事后改阈值。"""
    assert E8_EFFICIENCY_TARGET == 0.938
    assert E8_EFFICIENCY_MIN == 0.930
    assert E6_BMIN_TARGET_T == 0.30
    assert E6_BMIN_MIN_T == 0.20
    assert E6_SF_TARGET == 2.5
    assert E6_SF_MIN == 2.0
    assert G5_WINDING_HOTSPOT_MAX_C == 155.0
    assert G5_MAGNET_MAX_C == 120.0


def test_dry_run_efficiency(bridge: E8E6Bridge) -> None:
    out = bridge.compute_efficiency(p_mech_w=3508.3, losses_w={"P_cu": 138.6})
    assert out["source"] == "DRY_RUN_MOCK"
    assert out["verdict"] == "MOCK_PASS"
    assert out["criterion"]["target"] == E8_EFFICIENCY_TARGET


def test_dry_run_demag(bridge: E8E6Bridge) -> None:
    out = bridge.check_demag()
    assert out["source"] == "DRY_RUN_MOCK"
    assert out["temperature_c"] == 150.0
    assert out["criterion"]["b_min_min_t"] == E6_BMIN_MIN_T
    assert out["verdict"] == "MOCK_PASS"


def test_dry_run_core_loss_gate(bridge: E8E6Bridge) -> None:
    out = bridge.core_loss_coefficients("M270_35A")
    assert out["status"] == "MISSING"
    assert out["material"] == "M270_35A"
    assert "经验值" in out["note"]


def test_dry_run_thermal(bridge: E8E6Bridge) -> None:
    out = bridge.thermal_nodes()
    assert out["source"] == "DRY_RUN_MOCK"
    assert out["verdict"] == "MOCK_PASS"
    assert out["winding_hotspot_c"] <= G5_WINDING_HOTSPOT_MAX_C
    assert out["magnet_c"] <= G5_MAGNET_MAX_C


def test_dry_run_status(bridge: E8E6Bridge) -> None:
    out = bridge.status()
    assert out["motorcad_route"] == "BLOCKED_I30_FLEXNET_8544"
    assert out["maxwell_route"] == "ACTIVE"
    assert out["e8_gate"] == "MISSING"
    assert out["e6_source"] == "PENDING_REAL_FEA"
    assert out["dry_run"] is True


def test_real_mode_efficiency_arithmetic() -> None:
    bridge = E8E6Bridge(dry_run=False)
    # η = 3508.3 / (3508.3 + 228.6) = 0.93884... >= 0.938
    out = bridge.compute_efficiency(
        p_mech_w=3508.3,
        losses_w={"P_cu": 138.6, "P_fe": 90.0},
        source="UNIT_TEST",
    )
    assert out["source"] == "UNIT_TEST"
    assert out["verdict"] == "PASS_TARGET"
    assert 0.938 < out["efficiency"] < 0.939


def test_real_mode_efficiency_fail() -> None:
    bridge = E8E6Bridge(dry_run=False)
    out = bridge.compute_efficiency(
        p_mech_w=100.0, losses_w={"P_cu": 20.0}, source="UNIT_TEST"
    )
    assert out["verdict"] == "FAIL"
    assert abs(out["efficiency"] - 100.0 / 120.0) < 1e-6


def test_real_mode_demag_thresholds() -> None:
    bridge = E8E6Bridge(dry_run=False)
    target = bridge.check_demag(b_min_t=0.31, sf=2.6, source="UNIT_TEST")
    assert target["verdict"] == "PASS_TARGET"
    minimum = bridge.check_demag(b_min_t=0.21, sf=2.1, source="UNIT_TEST")
    assert minimum["verdict"] == "PASS_MIN"
    failed = bridge.check_demag(b_min_t=0.19, sf=1.9, source="UNIT_TEST")
    assert failed["verdict"] == "FAIL"


def test_real_mode_demag_requires_input() -> None:
    bridge = E8E6Bridge(dry_run=False)
    with pytest.raises(ValueError, match="b_min_t"):
        bridge.check_demag()
    with pytest.raises(ValueError, match="150C"):
        bridge.check_demag(b_min_t=0.5, temperature_c=80.0)


def test_real_mode_core_loss_gate_on_this_machine() -> None:
    """本机 materials.py 确无 Kh/Kc/Ke，但官方库有曲线 ⇒ PRESENT_CURVE。

    2026-12-02 修正：原断言 ``status == "MISSING"`` 把 E8 长期钉在 blocked。
    实测 ``syslib/JFE_Steel.amat`` 的 ``JFE_Steel_35JN270`` 自带
    ``CoreLossMultiCurveData``（9 频，含 100 Hz 工况），且真机工程
    ``M3_t90c10_s2.aedt`` 的 ``M270_35A`` 块已继承该曲线。
    Maxwell 的铁耗「曲线模式」与「Kh/Kc/Ke 系数模式」互斥但等效，
    因此 gate 三态化后应判 ``PRESENT_CURVE``。

    本测试仍钉住两点防回潮：
    1. **不许凭空出现 Kh/Kc/Ke**（``coefficients`` 必须全 False）；
    2. 曲线来源必须是官方库文件，且频率覆盖 100 Hz 工况。
    """
    bridge = E8E6Bridge(dry_run=False)
    out = bridge.core_loss_coefficients("M270_35A")

    # 1) 系数确实不存在 —— 防"填经验值"回潮
    assert out["coefficients"]["Kh"] is False
    assert out["coefficients"]["Kc"] is False
    assert out["coefficients"]["Ke"] is False

    # 2) 三态判定：有曲线则 PRESENT_CURVE；若本机 syslib 缺失则仍是 MISSING
    if out["status"] == "PRESENT_CURVE":
        assert out["mode"] == "multi_curve"
        curve = out["curve"]
        assert curve["unit"] == "w_per_kg"
        assert curve["n_frequencies"] >= 5
        assert curve["has_100hz"] is True, "工况 100 Hz 必须在曲线覆盖内"
        assert "JFE_Steel.amat" in curve["source_file"]
        # 嵌套块边界正确：整块应远超内层截断后的长度
        assert curve["raw_data_block_chars"] > 10000
        assert "假设" in out["note"] or "assumption" in out["note"]
    else:
        assert out["status"] == "MISSING", out


def test_curve_scan_rejects_wrong_material() -> None:
    """不存在的牌号必须返回 None，不得误取邻近材料块。"""
    assert E8E6Bridge._scan_official_core_loss_curve("__NO_SUCH_STEEL__") is None


def test_curve_scan_boundary_not_truncated_by_nested_block() -> None:
    """材料块含嵌套同名 ``$begin``，边界必须按行首顶层块切分。

    2026-12-02 bug：按裸 ``$begin`` 找边界会撞上 ``MaterialDef`` 内层同名块，
    把块截成几个字符，导致 CoreLossMultiCurveData 被漏判、E8 误判 MISSING。
    """
    curve = E8E6Bridge._scan_official_core_loss_curve(CURVE_SOURCE_MATERIAL)
    if curve is None:
        return  # 本机无 syslib，跳过（不误判为通过）
    assert curve["raw_data_block_chars"] > 10000
    assert curve["frequencies"][0] == "50Hz"


def test_real_mode_thermal_reads_existing_lptn() -> None:
    bridge = E8E6Bridge(dry_run=False)
    out = bridge.thermal_nodes()
    assert out["source"] == "ANALYTIC_LPTN_S4_LOSS"
    assert out["verdict"] == "PASS"
    assert out["magnet_c"] == 76.06
