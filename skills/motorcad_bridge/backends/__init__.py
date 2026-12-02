#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""后端适配器集合。"""
from __future__ import annotations

from .base import BackendError, BackendUnavailable, MotorCADBackend, check_status

__all__ = [
    "BackendError",
    "BackendUnavailable",
    "MotorCADBackend",
    "check_status",
    "make_backend",
]


def make_backend(kind: str, **kwargs):
    """工厂：按名字构造后端。

    kind ∈ {"mock", "pymotorcad", "gui-script", "auto"}

    ``auto`` 的降级顺序：pymotorcad → gui-script → mock，
    并且**必须**通过 ``health()`` 才算选定；任何一步抛
    ``BackendUnavailable`` 就换下一个。最终降级到 mock 时会在
    ``ScreeningResult.source`` 里标注 ``mock:analytic``，不会被误认作实测。
    """
    kind = kind.lower()

    if kind == "mock":
        from .mock_backend import MockBackend

        return MockBackend(**kwargs)

    if kind == "pymotorcad":
        from .pymotorcad_backend import PyMotorCADBackend

        return PyMotorCADBackend(**kwargs)

    if kind in ("gui-script", "guiscript"):
        from .gui_script_backend import GuiScriptBackend

        return GuiScriptBackend(**kwargs)

    if kind == "auto":
        candidates = ["pymotorcad", "gui-script", "mock"]
        reasons: list[str] = []
        for name in candidates:
            try:
                backend = make_backend(name, **kwargs)
                backend.connect()
                ok, why = backend.health()
                if ok:
                    return backend
                reasons.append(f"{name}: {why}")
                backend.close()
            except Exception as exc:                 # noqa: BLE001
                reasons.append(f"{name}: {type(exc).__name__}: {exc}")
        # 理论上 mock 永远可用；到这里说明 mock 也炸了
        raise BackendUnavailable("所有后端均不可用：\n  " + "\n  ".join(reasons))

    raise ValueError(f"未知后端类型: {kind}")
