# Motor-CAD ⇄ Maxwell 桥接层设计说明

> 建立日期：2026-11-29。状态：**MVP 已闭环（Mock 后端）**，真实 Motor-CAD
> 接入被许可证阻塞，详见 §5。

## 1. 这个包解决什么问题

把电机设计从"手工调参 + 单点真机验证"升级为
**Motor-CAD 快速筛选 → Maxwell 高保真终验** 的两级流水线：

| 阶段 | 工具 | 耗时量级 | 输出 |
|---|---|---|---|
| Phase 1 宏观筛选 | Motor-CAD | 秒~分钟 | 预测电流 / 温升 / BEMF / 是否淘汰 |
| Phase 2 交接 | Motor-CAD 导出 | 分钟 | `.aedt` 工程（材料与绕组不丢） |
| Phase 3 微观终验 | Maxwell 3 切片 401 点 | ~1 小时 | 四项硬指标 PASS/FAIL |
| Phase 4 反哺 | — | — | 峰峰超标方案记入惩罚队列 |

## 2. 最高优先级红线：不破坏已冻结的 Maxwell 资产

现有的 `projects/IPM_8p48s/` 与 `scripts/` 下的 Maxwell 闭环脚本
（斜槽 3 切片、401 点重算、四项判据）是**已冻结的稳定资产**。
本包对此实施三重保护：

### 2.1 只读性门禁 `guard.py`

`guard_baseline.json` 记录 68 个冻结文件的 SHA-256（冻结于 tag
`v1.0_maxwell_stable`）。任何改动都会被 `tests/test_motorcad_bridge_guard.py`
立即发现：

```bash
python -m skills.motorcad_bridge.guard          # 校验
python -m skills.motorcad_bridge.guard --freeze # 重新冻结（需评审）
```

### 2.2 适配器模式，不侵入

`maxwell_validator.py` 只做两件事：
1. 以**子进程**调用 `spm_skew_slices.py --post`；
2. 读回它写出的 JSON。

**不 import、不复制、不重写**老模块的任何算法。附带好处：老脚本末尾
`print("✔ ...")` 在 GBK 控制台会抛 `UnicodeEncodeError`，子进程方式用
`PYTHONIOENCODING=utf-8` 规避，**无需改动老代码**。

### 2.3 强制双轨回归

```bash
python -m skills.motorcad_bridge.dual_track --backend mock
```

- **Track B**（老架构）三路交叉校验冻结基线 `t_pm=0.45 / 斜槽 0.75`：
  - 路径 1：直读冻结 JSON + 校验原始 CSV 齐全
  - 路径 2：真正执行老脚本 `--post` 重算（覆盖后**逐字节恢复**）
  - 路径 3：新包 validator 交叉核验
  - 断言 `T_avg = 25.0004 ± 0.1 N·m`，其余三项 ±0.1%
- **Track A**（新架构）跑完整四阶段流程
- **两轨同时 PASS 才允许 commit**

`WorkflowManager.run()` 在做任何事之前**先跑 Track B**，不通过就拒绝执行
（`tests/test_motorcad_bridge_workflow.py::test_workflow_aborts_when_trackB_fails`
覆盖此行为）。

## 3. 目录结构

```
skills/motorcad_bridge/
├── __init__.py
├── models.py                 # 数据契约 + 四项判据独立实现
├── guard.py                  # 冻结资产 SHA-256 门禁
├── guard_baseline.json       # 68 个文件的哈希白名单
├── maxwell_validator.py      # 老 Maxwell 资产的黑盒包装
├── workflow_manager.py       # 状态机 + workflow_state.json + 日志
├── dual_track.py             # 双轨验收
└── backends/
    ├── base.py               # 协议 + check_status（-2 静默失败护栏）
    ├── mock_backend.py       # 解析推导（CI 默认）
    ├── pymotorcad_backend.py # 真实 RPC（当前被许可证阻塞）
    └── gui_script_backend.py # GUI Scripting 兜底（模拟点击）
```

**完全独立**：删除整个 `skills/motorcad_bridge/` 不影响主链路。

## 4. 状态机

```
PENDING → SCREENING → SCREENED ─┬→ REJECTED（温升超限）
                                └→ EXPORTING → EXPORTED
                                              → VALIDATING → PASSED
                                                           → FAILED → FEEDBACK
```

产物：
- `skills/motorcad_bridge/_state/workflow_state.json`：每个 case 的状态与完整历史
- `logs/YYYYMMDD_workflow.log`：全部运行日志

> 两者都已 `.gitignore`（TEMP）。

关键设计决策：**`PENDING_FEA` ≠ `FAILED`**。没有真机证据的 case 标记为
待执行并保持 `SCREENED`，而不是判失败。混淆二者会掩盖真实进度或掩盖缺陷。

## 5. 真实 Motor-CAD 接入的阻塞（2026-11-29 实测）

| 通道 | 状态 | 根因 |
|---|---|---|
| GUI 本体 | ✅ 可用 | 走 ANSYS licensing client，`lmstat` 可见 30 席位 in-use |
| PyMotorCAD RPC | ❌ | FlexNet `-8,544`：`motorcad` feature 的 `SIGN2` 与 vendor daemon 校验不符 |
| COM/ActiveX | ❌ | `MotorCAD.AppAutomation` 只注册在 `Wow6432Node`（32 位视图），exe 是 64 位，跨位 Dispatch 失败（`OLE 0x800700c1`） |
| GUI Scripting | ⚠️ 未验证 | 脚本能被 `/SCRIPT_FILE=` 载入编辑器，但 `Run` 按钮点击后未观察到执行 |

**重要更正**：`lmutil lmdiag -n motorcad` 报「This license can be checked out」
只做**语法校验**，不发起真实 checkout，因此**不能**作为可用性证据。
PROBLEM_LEDGER I30 中引用它的一处需要更正。

代码本身是完整可用的：一旦许可证修复，
`--backend pymotorcad` 可直接跑，无需改代码。

## 6. Mock 后端为什么不是"编造"

`mock_backend.py` 把 `projects/IPM_8p48s/spm_sizing_calc.py` 的公式
**原样移植**（不 import，因为那是冻结资产），并逐点与老脚本对拍：

```
tests/test_motorcad_bridge_mock.py::test_mock_matches_old_sizing_script
```

该测试实际执行老脚本，正则抽取表格，断言 Mock 输出与之一致（±2e-3 A）。
输出示例（与老脚本逐位一致）：

| t_pm | cps | I@25N·m | BEMF | 备注 |
|---:|---:|---:|---:|---|
| 0.65 | 8 | **13.978 A** | 135.79 V | = I35 新基线 |
| 0.65 | 10 | 11.182 A | 169.74 V | |
| 0.90 | 8 | 11.993 A | 158.80 V | |
| 0.90 | 10 | 9.594 A | 198.50 V | |

所有 Mock 结果的 `source="mock:analytic"`、`extras.assumption="待验证"`，
**不会**被误认作 FEA 实测量。

### 6.1 一个由测试发现的真实物理结论

开发中测试 `test_current_density_invariant_to_cps` 失败，暴露出：
固定转矩下 `I·N ≈ const`（N ∝ cps），而槽被重新填满后导体截面
`a_w = k·A_slot/N`，故

```
J = I/a_w = I·N/(k·A_slot) = 常数（对 cps 不变）
```

**因此温升判据只在 `t_pm` 维度上有区分力**，cps 只影响「电流是否落在
驱动器易控区间」。这是真实结论，已固化为回归测试防止日后被"优化"掉。

另：cps 过大（>16）时导线塞不进槽，属槽满率问题，本解析模型不覆盖，
输出里标 `slot_fill_unverified=true` 提示需几何定源。

## 7. 用法

```bash
# MVP（Mock，CI 默认）
python -m skills.motorcad_bridge.workflow_manager --backend mock

# 指定扫描矩阵（默认 0.65,0.90 × 8,10，共 4 组）
python -m skills.motorcad_bridge.workflow_manager \
    --backend mock --matrix "0.65:8,0.90:10"

# 双轨验收（commit 前必须跑）
python -m skills.motorcad_bridge.dual_track --backend mock

# 冻结资产校验
python -m skills.motorcad_bridge.guard
```

## 8. 测试清单

| 文件 | 覆盖 |
|---|---|
| `test_motorcad_bridge_trackB.py` | 黄金回归、判据漂移、只读性 |
| `test_motorcad_bridge_guard.py` | 68 文件哈希、删除/修改/注入检测 |
| `test_motorcad_bridge_mock.py` | 与老脚本对拍、物理不变量、电流不淘汰 |
| `test_motorcad_bridge_backends.py` | 协议合规、`check_status` 护栏、降级链 |
| `test_motorcad_bridge_workflow.py` | 门禁拦截、状态流转、阶段边界、反馈 |
| `test_motorcad_bridge_dual_track.py` | 三路 Track B 交叉、字节恢复 |

## 9. 已知局限

1. **真实 Motor-CAD 未跑通**（§5），Phase 2 导出与 Phase 3 真机终验未验证。
2. **GUI Scripting 后端未验证**：`Run` 按钮点击后未观察到脚本执行，
   该后端标记为实验性，失败时抛 `BackendUnavailable` 而非假装成功。
3. **仅 2 个 case 有 Maxwell 证据**（`t045_cps10`、`t065_cps8`），
   其余 `PENDING_FEA`。`KNOWN_EVIDENCE` 映射表必须来自真实求解结果，
   不得手填。
4. **温升为相对估计**（一阶热阻，铜损 ∝ I²），非散热仿真；
   基准点 60 K 取自自然冷却口径，绝对温升需真实热网络标定。
5. **槽满率未校核**，`slot_fill_unverified` 仅作提示。
