#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Maxwell 真机算子测试（2026-11-29 新增）。

本会话最重要的两件事在这里固化为回归测试：
  1. **AedtResult 判定逻辑**：AEDT 在 Analyze 失败时**仍会产出 .aedt**，
     因此绝不能"产物存在 = 成功"。必须靠日志里的 ANALYZE_OK 判定。
     （这是实测踩坑：探针第一次报 ok=True 但实际 Analyze 失败。）
  2. **AEDT 正确用法**：`NewProject()` 无参数，直接返回 oProject；
     不要用 `NewProject(path)` + `SetActiveProject(name)`。

真机测试（--live 才跑）：
  * `probe` 需 20 秒左右，会启动 ansysedt
  * 默认跳过，避免污染 CI
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge.maxwell_runner import (  # noqa: E402
    AEDT,
    AedtResult,
    MaxwellRunner,
)

HAS_AEDT = Path(AEDT).is_file()

# 真机测试默认关闭；设 DSH_MOTORCAD_LIVE=1 才跑（避免每次 CI 起 20 秒 AEDT）
LIVE = __import__("os").environ.get("DSH_MOTORCAD_LIVE") == "1"


# ────────────────────────────────────────────────────────────────────
#  判定逻辑（不需要 AEDT）
# ────────────────────────────────────────────────────────────────────

def _write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_analyze_fail_beats_artifact_existence(tmp_path):
    """核心断言：日志含 ANALYZE_FAIL 时，即使 .aedt 存在也必须判失败。

    这是本模块最重要的修正。AEDT 的 Analyze 失败不会回滚工程文件，
    只看产物会把失败误判为成功（实测踩过）。
    """
    log_text = "BUILD OK\nANALYZE_FAIL 4.0s Exception\n"
    artifact = _write(tmp_path, "Probe.aedt", "fake-content")

    res = MaxwellRunner()._decide(
        rc=0, elapsed=1.0, log_text=log_text, tail=log_text,
        artifacts=[str(artifact)], success_markers=("ANALYZE_OK",),
        have_expected_artifacts=True,
    )
    assert res.ok is False
    assert "ANALYZE_FAIL" in res.reason


def test_fatal_beats_artifact_existence(tmp_path):
    """FATAL 同理：必须判失败。"""
    log_text = "FATAL\nTraceback...\n"
    artifact = _write(tmp_path, "P.aedt", "x")
    res = MaxwellRunner()._decide(
        rc=0, elapsed=1.0, log_text=log_text, tail=log_text,
        artifacts=[str(artifact)], success_markers=("ANALYZE_OK",),
        have_expected_artifacts=True,
    )
    assert res.ok is False
    assert "FATAL" in res.reason


def test_success_marker_wins():
    """有 ANALYZE_OK 且无硬失败 → 成功。"""
    log_text = "BUILD OK\nANALYZE_OK 4.0s\n"
    res = MaxwellRunner()._decide(
        rc=0, elapsed=1.0, log_text=log_text, tail=log_text,
        artifacts=[], success_markers=("ANALYZE_OK",),
        have_expected_artifacts=False,
    )
    assert res.ok is True


def test_no_marker_no_artifact_fails():
    """既无成功标志也无产物 → 失败。"""
    res = MaxwellRunner()._decide(
        rc=0, elapsed=1.0, log_text="BUILD OK\n", tail="BUILD OK\n",
        artifacts=[], success_markers=("ANALYZE_OK",),
        have_expected_artifacts=True,
    )
    assert res.ok is False


def test_missing_script_returns_error():
    runner = MaxwellRunner()
    res = runner.run_script(Path(r"F:\definitely\not\here.py"))
    assert res.ok is False
    assert "脚本不存在" in res.reason


def test_health_reports_aedt():
    ok, why = MaxwellRunner().health()
    if HAS_AEDT:
        assert ok is True
        assert "2021" in why
    else:
        assert ok is False
        assert "不存在" in why


def test_aedtresult_serializes():
    r = AedtResult(True, 0, 1.234, "log", ["a.aedt"], "")
    d = r.to_dict()
    assert d["ok"] is True
    assert d["elapsed_s"] == 1.23
    assert d["artifacts"] == ["a.aedt"]


# ────────────────────────────────────────────────────────────────────
#  权威用法的静态守护（不需 AEDT）
# ────────────────────────────────────────────────────────────────────

def test_probe_script_uses_parameterless_newproject():
    """探针脚本必须用无参 NewProject()。

    这是本会话最大的方法论教训：`NewProject(path)` 得到的是空壳项目，
    `SetActiveProject` 必失败。仓库权威写法见 ipm_build.py:204。
    """
    from skills.motorcad_bridge.maxwell_runner import _PROBE_SCRIPT

    assert "oDesktop.NewProject()" in _PROBE_SCRIPT
    assert "NewProject(AEDT_OUT)" not in _PROBE_SCRIPT
    assert "SetActiveProject" not in _PROBE_SCRIPT


def test_probe_script_uses_edges_not_faces_for_boundary():
    """边界必须用 Edges:= + int() 转换（ipm_build.py:256-258 权威写法）。

    用 Faces:= 会报 "A geometry selection is required"。
    """
    from skills.motorcad_bridge.maxwell_runner import _PROBE_SCRIPT

    assert 'GetEdgeIDsFromObject("Region")' in _PROBE_SCRIPT
    assert '"Edges:=", edges' in _PROBE_SCRIPT
    assert '"CoordinateSystem:=", ""' in _PROBE_SCRIPT
    # 不得再用 Faces:= 赋 VectorPotential
    assert '"Faces:=", faces' not in _PROBE_SCRIPT


def test_probe_script_log_is_ascii_safe():
    """日志写入必须 ASCII 安全。

    IronPython 的 open() 默认 ascii，写中文会抛
    EncoderFallbackException: 'ascii' codec can't decode byte —— 实测踩坑。
    """
    from skills.motorcad_bridge.maxwell_runner import _PROBE_SCRIPT

    assert 'encode("ascii", "backslashreplace")' in _PROBE_SCRIPT


def test_probe_script_has_analyze_ok_marker():
    """必须有 ANALYZE_OK 标志位（判定依赖它）。"""
    from skills.motorcad_bridge.maxwell_runner import _PROBE_SCRIPT

    assert "ANALYZE_OK" in _PROBE_SCRIPT
    assert "ANALYZE_FAIL" in _PROBE_SCRIPT


def test_probe_script_is_valid_python():
    """探针模板格式化成实际脚本后必须语法正确。"""
    from skills.motorcad_bridge.maxwell_runner import _PROBE_SCRIPT

    rendered = _PROBE_SCRIPT.format(log="x.log", aedt="x.aedt")
    compile(rendered, "probe.py", "exec")


# ────────────────────────────────────────────────────────────────────
#  真机（默认跳过）
# ────────────────────────────────────────────────────────────────────

@pytest.mark.skipif(not HAS_AEDT, reason="ansysedt 未安装")
@pytest.mark.skipif(not LIVE, reason="真机测试需 DSH_MOTORCAD_LIVE=1")
def test_live_probe_solves(tmp_path):
    """真机：最小可求解模型必须跑出 Normal completion。"""
    runner = MaxwellRunner(timeout_s=600)
    res = runner.probe(work_dir=tmp_path)
    assert res.ok is True, f"探针失败: {res.reason}\n{res.log_tail[-1500:]}"
    assert "ANALYZE_OK" in res.log_tail


@pytest.mark.skipif(not HAS_AEDT, reason="ansysedt 未安装")
@pytest.mark.skipif(not LIVE, reason="真机测试需 DSH_MOTORCAD_LIVE=1")
def test_live_build_spm(tmp_path):
    """真机：权威脚本建模必须产出 .aedt。"""
    runner = MaxwellRunner(timeout_s=900)
    res = runner.build_spm(core_od=90.35, tag="M1_TEST")
    assert res.ok is True, f"建模失败: {res.reason}\n{res.log_tail[-1500:]}"
    assert res.artifacts
