#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Motor-CAD ⇄ Maxwell 桥接层（隔离包，2026-11-29 新增）。

设计红线
--------
本包是**纯增量**代码。``projects/IPM_8p48s/`` 与 ``scripts/`` 下的既有
Maxwell 闭环资产一行不改，只以子进程方式黑盒调用。任何对本包以外的
修改都必须先通过 ``tests/test_motorcad_bridge_*.py`` 的双轨门禁。

目录
----
* ``backends/``  —— Motor-CAD 后端适配器（Mock / PyMotorCAD / Blocked）
* ``models.py``   —— 数据契约（ScanCase / ScreeningResult / ValidationResult）
* ``maxwell_validator.py`` —— 既有 Maxwell 资产的**黑盒包装**
* ``workflow_manager.py``  —— 状态机 + workflow_state.json + 日志
* ``guard.py``    —— 现有资产的只读性门禁（SHA-256 白名单）

为什么独立成包
--------------
``ansys_maxwell_motor`` 主体包承载已冻结的 Maxwell 能力；Motor-CAD 是
实验性接入，必须可整体删除而不影响主链路。独立包天然满足这一点。
"""
from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.1.0"
