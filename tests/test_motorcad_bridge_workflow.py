#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作流状态机测试（2026-11-29 新增）。

验证四件事：
  1. 双轨门禁 Track B 不通过时，工作流**拒绝执行**；
  2. 状态流转合法且落盘；
  3. 阶段边界（Mock 无几何 → 跳过导出而非 ERROR）；
  4. 反馈机制（峰峰超标 → 记入队列）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge import workflow_manager as wm  # noqa: E402
from skills.motorcad_bridge.models import ScanCase  # noqa: E402


@pytest.fixture()
def isolated_dirs(tmp_path):
    """把 state/log/export 全部重定向到 tmp，避免污染真实工作区。"""
    return {
        "state_dir": tmp_path / "state",
        "log_dir": tmp_path / "logs",
        "export_dir": tmp_path / "exported",
    }


@pytest.fixture()
def manager(isolated_dirs):
    return wm.WorkflowManager(backend="mock", **isolated_dirs)


# ────────────────────────────────────────────────────────────────────
#  门禁
# ────────────────────────────────────────────────────────────────────

def test_trackB_gate_passes(manager):
    """真实环境下 Track B 必须 PASS（老架构基线完好）。"""
    assert manager.gate_trackB() is True
    assert manager.trackB is not None
    assert manager.trackB.verdict == "PASS"
    assert manager.trackB.t_avg_nm == pytest.approx(25.0004, abs=0.1)


def test_workflow_aborts_when_trackB_fails(manager, monkeypatch):
    """模拟老基线被破坏 → 工作流必须拒绝执行，且不产生任何 case。"""
    def _broken_gate():
        manager.trackB = None
        manager.log.error("模拟：Track B 失败")
        return False

    monkeypatch.setattr(manager, "gate_trackB", _broken_gate)

    result = manager.run([ScanCase(t_pm_mm=0.65, cps=8)], do_export=False,
                         do_validate=False)
    assert result["ok"] is False
    assert "TRACK_B" in result["reason"]
    assert result["state_counts"] == {}, "门禁失败时不应进入任何阶段"


def test_skip_trackB_is_explicit(tmp_path):
    """跳过门禁必须显式传参，不能是默认行为。"""
    mgr = wm.WorkflowManager(
        backend="mock",
        state_dir=tmp_path / "s", log_dir=tmp_path / "l",
        export_dir=tmp_path / "e",
        require_trackB=False,
    )
    assert mgr.require_trackB is False
    result = mgr.run([ScanCase(t_pm_mm=0.65, cps=8)],
                     do_export=False, do_validate=False)
    assert result["ok"] is True


# ────────────────────────────────────────────────────────────────────
#  状态机
# ────────────────────────────────────────────────────────────────────

def test_phase1_screens_all_cases(manager):
    cases = [ScanCase(t_pm_mm=0.65, cps=8), ScanCase(t_pm_mm=0.90, cps=10)]
    manager.gate_trackB()
    manager.phase1_screen(cases)

    assert set(manager.cases) == {"t065_cps8", "t090_cps10"}
    for cs in manager.cases.values():
        assert cs.state in (wm.ST_SCREENED, wm.ST_REJECTED, wm.ST_ERROR)
        assert cs.screening is not None
        assert len(cs.history) >= 2       # PENDING→SCREENING→SCREENED


def test_state_file_written_and_valid_json(manager, isolated_dirs):
    manager.run([ScanCase(t_pm_mm=0.65, cps=8)], do_export=False, do_validate=False)
    path = isolated_dirs["state_dir"] / "workflow_state.json"
    assert path.is_file()

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["git_tag"] == "v1.0_maxwell_stable"
    assert data["backend"] == "mock"
    assert len(data["cases"]) == 1
    assert data["cases"][0]["case_id"] == "t065_cps8"
    assert data["track_b"]["verdict"] == "PASS"


def test_log_file_created(manager, isolated_dirs):
    manager.run([ScanCase(t_pm_mm=0.65, cps=8)], do_export=False, do_validate=False)
    logs = list(isolated_dirs["log_dir"].glob("*_workflow.log"))
    assert logs, "未生成 workflow 日志"
    text = logs[0].read_text(encoding="utf-8")
    assert "Track B" in text
    assert "PHASE 1" in text


def test_history_is_append_only(manager):
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.65, cps=8)])
    cs = manager.cases["t065_cps8"]
    n1 = len(cs.history)
    manager.phase2_export()
    n2 = len(cs.history)
    assert n2 >= n1, "历史只能追加不能回退"
    for h in cs.history:
        assert {"ts", "from", "to", "detail"} <= set(h)


# ────────────────────────────────────────────────────────────────────
#  阶段边界
# ────────────────────────────────────────────────────────────────────

def test_mock_export_skips_without_error(manager):
    """Mock 无几何 → 导出跳过，case 保持 SCREENED，不是 ERROR。"""
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.65, cps=8)])
    manager.phase2_export()

    cs = manager.cases["t065_cps8"]
    assert cs.state == wm.ST_SCREENED, f"预期 SCREENED，得到 {cs.state}"
    assert cs.aedt_path is None
    # 历史里应有一次 SCREENED（带 export_skipped 说明）
    docked = [h for h in cs.history if h["to"] == wm.ST_SCREENED]
    assert any(h["detail"].get("export_skipped") for h in docked)


def test_phase3_passes_cps8_t065_with_evidence(manager):
    """t065_cps8 有真实 FEA 证据 → 必须判 PASSED。"""
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.65, cps=8)])
    manager.phase2_export()
    manager.phase3_validate()

    cs = manager.cases["t065_cps8"]
    assert cs.state == wm.ST_PASSED, f"预期 PASSED，得到 {cs.state}: {cs.error}"
    assert cs.validation["verdict"] == "PASS"
    assert cs.validation["t_avg_nm"] == pytest.approx(25.1711, abs=1e-3)


def test_phase3_passes_all_four_matrix_cases(manager):
    """四组矩阵全部有真机证据 → 全部 PASSED（2026-11-29 补齐后）。

    历史：在此之前只有 t065_cps8 有证据，其余是 PENDING_FEA。
    本会话真机跑完 t065_cps10 / t090_cps8 / t090_cps10 三组后，
    KNOWN_EVIDENCE 覆盖全部四组，故此处应全 PASSED。
    """
    cases = [
        ScanCase(t_pm_mm=0.65, cps=8),
        ScanCase(t_pm_mm=0.65, cps=10),
        ScanCase(t_pm_mm=0.90, cps=8),
        ScanCase(t_pm_mm=0.90, cps=10),
    ]
    manager.gate_trackB()
    manager.phase1_screen(cases)
    manager.phase2_export()
    manager.phase3_validate()

    for cid in ("t065_cps8", "t065_cps10", "t090_cps8", "t090_cps10"):
        cs = manager.cases[cid]
        assert cs.state == wm.ST_PASSED, f"{cid} 期望 PASSED，得到 {cs.state}: {cs.error}"
        assert cs.validation["verdict"] == "PASS"
        # 四项判据必须全 PASS
        assert all(c["status"] == "PASS" for c in cs.validation["checks"])


def test_phase3_marks_unknown_case_as_pending(manager):
    """无证据的 case 必须标 PENDING_FEA 并保持 SCREENED —— 不是 FAILED。

    用矩阵外的厚度（0.50mm）构造无证据 case，守住「待执行 ≠ 失败」。
    """
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.50, cps=10)])
    manager.phase2_export()
    manager.phase3_validate()

    cs = manager.cases["t050_cps10"]
    assert cs.validation["verdict"] == "PENDING_FEA"
    assert cs.state == wm.ST_SCREENED, f"待执行不应变失败，实得 {cs.state}"


# ────────────────────────────────────────────────────────────────────
#  反馈机制
# ────────────────────────────────────────────────────────────────────

def test_feedback_records_pp_violation(manager):
    """峰峰超标 → 记入 feedback 队列，且带惩罚建议。"""
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.65, cps=8)])

    # 构造一个"峰峰超标"的验证结果
    from skills.motorcad_bridge.models import ValidationResult

    cs = manager.cases["t065_cps8"]
    bad = ValidationResult(
        case_id="t065_cps8", t_avg_nm=25.0, pp_pct=12.5,
        main_harmonic_pct=2.0, main_harmonic_order=24, jump_pct=3.0,
        verdict="FAIL",
    )
    manager._maybe_feedback(cs, bad)

    assert len(manager.feedback) == 1
    fb = manager.feedback[0]
    assert fb["case_id"] == "t065_cps8"
    assert fb["pp_pct"] == 12.5
    assert fb["penalty"]["excess_pct"] == pytest.approx(2.5)
    assert cs.state == wm.ST_FEEDBACK


def test_feedback_ignores_compliant_case(manager):
    """峰峰达标时不得产生反馈条目。"""
    manager.gate_trackB()
    manager.phase1_screen([ScanCase(t_pm_mm=0.65, cps=8)])
    cs = manager.cases["t065_cps8"]

    from skills.motorcad_bridge.models import ValidationResult

    good = ValidationResult(case_id="t065_cps8", t_avg_nm=25.0, pp_pct=3.6,
                            main_harmonic_pct=1.0, main_harmonic_order=24,
                            jump_pct=1.6, verdict="PASS")
    manager._maybe_feedback(cs, good)
    assert manager.feedback == []


# ────────────────────────────────────────────────────────────────────
#  矩阵解析
# ────────────────────────────────────────────────────────────────────

def test_parse_matrix_default_4_cases():
    cases = wm._parse_matrix("0.65,0.90x8,10")
    assert len(cases) == 4
    ids = {c.case_id for c in cases}
    assert ids == {"t065_cps8", "t065_cps10", "t090_cps8", "t090_cps10"}


def test_parse_matrix_explicit_pairs():
    cases = wm._parse_matrix("0.65:8,0.90:10")
    assert len(cases) == 2
    assert {c.case_id for c in cases} == {"t065_cps8", "t090_cps10"}


def test_no_cps6_in_default_matrix():
    """用户已确认不保留 cps=6；默认矩阵不得包含它。"""
    cases = wm._parse_matrix("0.65,0.90x8,10")
    assert all(c.cps != 6 for c in cases)
