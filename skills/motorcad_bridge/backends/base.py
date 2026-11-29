#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Motor-CAD 后端协议（适配器模式的抽象层，2026-11-29 新增）。

三种实现共用本协议：
  * ``MockBackend``          —— 解析推导（当前可跑，CI 默认）
  * ``PyMotorCADBackend``    —— 真实 RPC（当前被许可证 -8,544 阻塞）
  * ``GuiScriptBackend``     —— GUI Scripting 兜底（模拟点击，稳定性较低）

调用方（workflow_manager）只依赖本协议，不感知具体实现。
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from ..models import ScanCase, ScreeningResult


class BackendUnavailable(RuntimeError):
    """后端不可用（许可证 / 依赖 / 进程状态）。**绝不**用此异常伪造成功。"""


class BackendError(RuntimeError):
    """后端在计算过程中失败。"""


@runtime_checkable
class MotorCADBackend(Protocol):
    """Motor-CAD 适配器协议。

    实现者必须保证：任何失败都通过异常或 ``verdict="ERROR"`` 显式暴露，
    绝不允许静默返回伪造的数值结果（本项目反自演条款）。
    """

    name: str

    def connect(self) -> None:
        """建立连接 / 启动进程。不可用时抛 ``BackendUnavailable``。"""
        ...

    def health(self) -> tuple[bool, str]:
        """探活。返回 (是否可用, 描述)。"""
        ...

    def apply_case(self, case: ScanCase) -> None:
        """把 ``case`` 的几何与绕组写入 Motor-CAD 模型。"""
        ...

    def run_magnetic(self, case: ScanCase) -> ScreeningResult:
        """跑电磁计算，返回宏观筛选结果。"""
        ...

    def export_maxwell(self, case: ScanCase, out_dir: Path) -> Path:
        """导出 Maxwell 工程文件（.aedt）。"""
        ...

    def close(self) -> None:
        """释放资源。必须幂等。"""
        ...


# ── 运行时状态校验（用户明确要求） ──────────────────────────────────
# "Motor-CAD 的 API 经常静默失败（如返回 -2 异常值），在调用
#  GetVariable 和 SetVariable 后必须加状态校验"

# Motor-CAD 的 success 字段约定（见 ansys.motorcad.core.rpc_client_core）：
#   0  = 成功
#   -1 = Motor-CAD 内业务错误（errorMessage 有内容）
#   -2 = 参数/类型错误（本机实测 SetVariable 传错类型时出现）
#   -99 = RPC 层错误
MC_SUCCESS = 0
MC_KNOWN_FAILURES = {
    -1: "Motor-CAD 业务错误",
    -2: "参数或类型错误（静默失败常见值）",
    -99: "RPC 层错误",
}


def check_status(success: int, error_message: str = "", context: str = "") -> None:
    """校验 Motor-CAD 返回的 success 码；非 0 立即抛错。

    这是"静默失败"的护栏：不校验就会把 -2 当成正常返回值继续算下去，
    最终产出一份看似合理实为垃圾的结果。
    """
    if success == MC_SUCCESS:
        return
    desc = MC_KNOWN_FAILURES.get(success, f"未知状态码 {success}")
    msg = f"{context + ': ' if context else ''}{desc} (success={success})"
    if error_message:
        msg += f" | {error_message}"
    raise BackendError(msg)
