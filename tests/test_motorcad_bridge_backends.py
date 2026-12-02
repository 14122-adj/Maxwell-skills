#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""后端适配器与协议测试（2026-11-29 新增）。

重点验证：
  1. 三个后端都满足 MotorCADBackend 协议；
  2. 不可用时抛 BackendUnavailable，**绝不**伪造成功；
  3. ``check_status`` 能拦住 -2 静默失败（用户明确要求的护栏）；
  4. ``make_backend("auto")`` 的降级链正确且诚实标注来源。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge.backends import (  # noqa: E402
    BackendError,
    BackendUnavailable,
    MotorCADBackend,
    check_status,
    make_backend,
)
from skills.motorcad_bridge.backends.base import MC_SUCCESS  # noqa: E402
from skills.motorcad_bridge.backends.mock_backend import MockBackend  # noqa: E402
from skills.motorcad_bridge.models import ScanCase  # noqa: E402


# ────────────────────────────────────────────────────────────────────
#  协议合规
# ────────────────────────────────────────────────────────────────────

def test_mock_satisfies_protocol():
    assert isinstance(MockBackend(), MotorCADBackend)


def test_unknown_backend_raises():
    with pytest.raises(ValueError, match="未知后端类型"):
        make_backend("does-not-exist")


def test_make_backend_mock():
    b = make_backend("mock")
    assert b.name == "mock"


def test_protocol_requires_expected_methods():
    """协议必须有这 6 个方法（接口草图固化为测试）。"""
    for meth in ("connect", "health", "apply_case", "run_magnetic",
                 "export_maxwell", "close"):
        assert hasattr(MotorCADBackend, meth), f"协议缺少 {meth}"


# ────────────────────────────────────────────────────────────────────
#  check_status：静默失败护栏
# ────────────────────────────────────────────────────────────────────

def test_check_status_accepts_success():
    check_status(MC_SUCCESS)          # 不抛即通过
    check_status(0, "", "probe")


@pytest.mark.parametrize("code", [-1, -2, -99, -12345])
def test_check_status_rejects_failures(code):
    with pytest.raises(BackendError) as ei:
        check_status(code, "some error", context="GetVariable(Foo)")
    msg = str(ei.value)
    assert str(code) in msg
    assert "GetVariable(Foo)" in msg


def test_check_status_mentions_minus_two_specifically():
    """-2 是用户点名的静默失败值，错误信息必须可识别。"""
    with pytest.raises(BackendError) as ei:
        check_status(-2, "", context="SetVariable")
    assert "参数或类型错误" in str(ei.value)


def test_check_status_includes_error_message():
    with pytest.raises(BackendError) as ei:
        check_status(-99, "RPC timeout")
    assert "RPC timeout" in str(ei.value)


# ────────────────────────────────────────────────────────────────────
#  不可用后端：诚实失败
# ────────────────────────────────────────────────────────────────────

def test_pymotorcad_backend_unavailable_without_package(monkeypatch):
    """缺 ansys.motorcad.core 时必须抛 BackendUnavailable 而非 ImportError。"""
    from skills.motorcad_bridge.backends.pymotorcad_backend import PyMotorCADBackend

    import builtins
    real_import = builtins.__import__

    def _fake_import(name, *a, **kw):
        if name.startswith("ansys.motorcad"):
            raise ModuleNotFoundError(f"No module named {name!r}")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    b = PyMotorCADBackend()
    with pytest.raises(BackendUnavailable, match="未安装"):
        b.connect()


def test_pymotorcad_backend_unavailable_when_exe_missing(tmp_path):
    from skills.motorcad_bridge.backends.pymotorcad_backend import PyMotorCADBackend

    pytest.importorskip("ansys.motorcad.core",
                        reason="需要 pymotorcad 才能走到 exe 检查")
    b = PyMotorCADBackend(exe=str(tmp_path / "nope.exe"))
    with pytest.raises(BackendUnavailable, match="exe 不存在"):
        b.connect()


def test_licence_error_detection():
    """许可证错误指纹识别：命中 -8,544 时判为"阻塞"而非"算错"。"""
    from skills.motorcad_bridge.backends.pymotorcad_backend import (
        _looks_like_licence_error,
    )

    assert _looks_like_licence_error(
        "Unable to check out feature: motorcad\nFlexNet Licensing error:-8,544"
    )
    assert _looks_like_licence_error("Invalid (inconsistent) license key")
    assert not _looks_like_licence_error("Normal completion of simulation")
    assert not _looks_like_licence_error("")


# ────────────────────────────────────────────────────────────────────
#  auto 降级链
# ────────────────────────────────────────────────────────────────────

def test_auto_backend_falls_back_to_mock(monkeypatch):
    """真实后端都不可用时，auto 必须降级到 mock 并如实标注。"""
    # 屏蔽 GUI 后端（无 pywin32 环境下本来就不可用，但显式更稳）
    def _boom(*a, **kw):
        raise BackendUnavailable("模拟不可用")

    import skills.motorcad_bridge.backends as pkg
    real = pkg.make_backend

    def _patched(kind, **kw):
        if kind in ("pymotorcad", "gui-script"):
            raise BackendUnavailable(f"模拟 {kind} 不可用")
        return real(kind, **kw)

    monkeypatch.setattr(pkg, "make_backend", _patched)

    b = pkg.make_backend("auto")
    assert b.name == "mock"

    res = b.run_magnetic(ScanCase(t_pm_mm=0.65, cps=8))
    assert res.source == "mock:analytic", "降级后必须如实标注来源"


def test_auto_backend_never_returns_unhealthy(monkeypatch):
    """auto 只返回 health() 为 True 的后端。"""
    import skills.motorcad_bridge.backends as pkg

    class _Bad:
        name = "bad"

        def connect(self):
            pass

        def health(self):
            return False, "故意不健康"

        def close(self):
            pass

    real = pkg.make_backend

    def _patched(kind, **kw):
        if kind in ("pymotorcad", "gui-script"):
            return _Bad()
        return real(kind, **kw)

    monkeypatch.setattr(pkg, "make_backend", _patched)
    b = pkg.make_backend("auto")
    assert b.name == "mock"


# ────────────────────────────────────────────────────────────────────
#  生命周期
# ────────────────────────────────────────────────────────────────────

def test_mock_close_is_idempotent():
    b = MockBackend()
    b.connect()
    b.close()
    b.close()        # 第二次不应抛


def test_mock_health_before_connect_still_ok():
    """mock 无外部依赖，未 connect 也应报可用（区别于 RPC 后端）。"""
    b = MockBackend()
    ok, _why = b.health()
    assert ok
