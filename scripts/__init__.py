"""
ansys-maxwell-motor
===================

ANSYS Maxwell motor electromagnetic design skill (v5.0，2026-12-02 瘦身)。

主链 = 电磁：绕组布局 → 几何定源 → Maxwell 建模/求解 → 判据验收 → 证据归档。

Modules:
    pmsm_winding_builder  — Canonical winding layout generator (lookup-first)
    winding_layout        — CLI: look up slot-to-phase mapping for any pole-slot combo
    motor_config          — Central MotorConfig dataclass + slot/PM topology enums
    maxwell_bridge        — Unified Maxwell MCP API bridge (71 tools + 15 wrappers)
    mcp_connector         — stdio MCP client (real Maxwell connection)
    main                  — One-command model builder (MotorModelBuilder)

已移除（2026-12-02 减半行动，git 历史 7d08355 前可考）：
    motor_param_calc / motor_optimizer / mdao_orchestrator /
    slot_builder / pm_builder —— 多物理场与优化外挂，
    与电磁主链无 import 依赖，删除后功能由 projects/IPM_8p48s 解析链承担。

Entry points (after `pip install -e .`):
    maxwell-winding     → scripts.winding_layout:main
    maxwell-build       → scripts.main:main
    maxwell-test        → scripts.test_winding_layouts:main
"""

__version__ = "5.0.0"
__author__ = "Maxwell Skill Maintainers"
__license__ = "Unlicense (public domain)"
