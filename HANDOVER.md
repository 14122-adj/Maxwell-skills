# 交接清单 — feature/motorcad_integration 分支

> 交接日期：2026-11-29 19:45
> 交接人：DeepSeek Harness 会话（电机仿真 skill 开发）
> 接收方：WorkBuddy
> 基线 tag：`v1.0_maxwell_stable`（main 分支，冻结的 Maxwell 资产）
> 工作分支：`feature/motorcad_integration`，**复核时领先 main 8 个提交**（2026-12-01；原写「4 个」已过时，
> 其中 `1d5de9b`/`5a13185`/`1ebab4b` 为交接后新增；I43 commit 后为 9），工作区在本次修补前有 5 个
> KEEP 文件改动，**未 push**（origin 无 feature 分支）。口径修补见 I43。

---

## 一、分支提交一览（main → HEAD，共 4 个）

| 提交 | 主题 |
|---|---|
| `6d733b8` | 双轨桥接层 MVP：Motor-CAD 筛选 + Maxwell 终验架构、guard 冻结门禁、状态机 |
| `c156274` | Maxwell 真机算子跑通（ANALYZE_OK）+ Motor-CAD 无头通道打通 + SKILL.md 文档 |
| `b5260a5` | 四组真机矩阵跑完（t_pm×cps 全 PASS），两条物理规律真机证实 |
| `7d08355` | 定子槽 A 方案：消除绕组-槽壁干涉，矩形绕组面积 +43% |

总量：32 个文件，+5664 / −31 行。

## 二、新增代码包 `skills/motorcad_bridge/`（纯增量，可整体删除不影响主链路）

| 模块 | 职责 |
|---|---|
| `models.py` | 数据契约（ScanCase/ScreeningResult/ValidationResult）+ 四项判据独立实现 |
| `guard.py` + `guard_baseline.json` | 冻结资产 SHA-256 门禁（68 文件，冻结于 v1.0_maxwell_stable，A 方案后已重新冻结） |
| `maxwell_validator.py` | 老 Maxwell 资产黑盒包装（子进程调 `spm_skew_slices.py --post`）；`KNOWN_EVIDENCE` 现含 5 组 |
| `maxwell_runner.py` | AEDT 真机求解算子（`-RunScriptAndExit`，判定硬失败优先） |
| `workflow_manager.py` | 四阶段状态机 + `workflow_state.json` + `logs/YYYYMMDD_workflow.log` |
| `dual_track.py` | 双轨验收：Track A 新架构 + Track B 老基线三路交叉 |
| `evidence_audit.py` | 证据归档校验器（3 切片/401 行/四项齐全） |
| `backends/` | mock（解析推导）/ pymotorcad（RPC，被许可证阻塞）/ gui-script（实验性） |
| `README.md` | 包内设计文档 |

**运行时产物（已 gitignore，不入库）**：`skills/motorcad_bridge/_state/`、`_run/`、`logs/`。

## 三、本轮完成的四件事

### 1. Git 未提交文件清理（已在 main，提交 `ac8735c`）
- `.workbuddy/` 与 2 个错误口径 JSON 加 `.gitignore`（账本 I37 已裁定不入库）
- **发现并拦截**：根目录 `100`（377 KB，lmcksum 残留，含 license ISSUER/SIGN2 凭证）已加 ignore；**建议 WorkBuddy 把它移出工作区**
- 评估结论：三项均无实质损失，无 KEEP 丢失、无引用断链

### 2. Motor-CAD 三通道排查（代码就绪，许可证阻塞）
- ✅ **无头批处理已打通**：`Motor-CAD_2025_2_1.exe /RUN_SCRIPT /SCRIPT_FILE=<py> /NO_GUI /CLOSE`
  （关键：只有 `/SCRIPT_FILE=` 时脚本只载入不执行，必须加 `/RUN_SCRIPT`）
- ❌ PyMotorCAD RPC：FlexNet `-8,544`（license 文件 `motorcad` feature 的 SIGN2 校验不符，**未破解也不应破解**）
- ❌ COM/ActiveX：仅注册在 Wow6432Node（32 位），exe 为 64 位；且官方已标 Deprecated
- ✅ GUI 本体可用（走 ANSYS licensing client）

### 3. Maxwell 真机链路 + 四组真机矩阵（全部四项 PASS）

| case | t(mm) | cps | I(A) | T_avg | 峰峰% | 主谐波% | 跳变% |
|---|---:|---:|---:|---:|---:|---:|---:|
| t045_cps10 | 0.45 | 10 | 13.856 | 25.0004 | 3.6022 | 1.0432 | 1.6277 |
| t065_cps8 | 0.65 | 8 | 13.978 | 25.1711 | 3.2292 | 0.9894 | 1.4692 |
| t065_cps10 | 0.65 | 10 | 11.182 | 25.1702 | 3.2292 | 0.9894 | 1.4692 |
| t090_cps8 | 0.90 | 8 | 11.993 | 25.4800 | 3.1175 | 0.9951 | 1.4556 |
| t090_cps10 | 0.90 | 10 | 9.594 | 25.4789 | 3.1175 | 0.9951 | 1.4556 |

**两条真机证实的物理规律**（已固化为 `tests/test_motorcad_bridge_matrix.py`）：
1. cps 对转矩脉动**完全无影响**（Δ峰峰=0.0000），电流比精确 0.8000（I·N≈const）
2. 磁钢加厚略降脉动、略升转矩（0.65→0.90：峰峰 3.23→3.12%，T_avg +1.2%）

### 4. 定子槽 A 方案（提交 `7d08355`，消除绕组-槽壁干涉）

根因：`coil_layers` 扫描域硬编码（51.5/58.2/1.55），矩形起点被推进斜肩区（50.65 < x2=53.0）。

| 参数 | 原 | 新 | 说明 |
|---|---:|---:|---|
| slot_Bs1 | 1.5 | 1.0 | 消台阶（=Bs0）；x1 齿宽 4.65→5.15 |
| slot_Hs2 | 13.5 | 16.5 | 直身段 5.25→8.25 mm |
| yoke_min | 15.0 | 12.0 | B_yoke 解析 1.362 T ≤ 1.45 |
| coil_layers 扫描域 | 硬编码 | 跟随槽型 | 矩形强制在直身段 [x2,x3] |

效果：矩形起点 50.65→**53.20（直身段内）**；边距 0.2055→**0.2400**；
单条绕组面积 7.172→**10.244 mm²（+43%）**；槽面积 38.886→47.886。
真机验证：VALIDATE_OK，StatorOuter 面积偏差 0.0005%。

## 四、⚠ 交接后待办（按优先级）

### P0 — A 方案磁路复核（唯一硬性待验证）
- **内容**：B_yoke=1.3615 T 是解析估算（Bg_assumed=0.85），轭厚 15→12 mm 后必须真机复核
- **做法**：真机跑一次 M2 空载 401 点 + 场探针（`spm_m2_field_probe.py` 已有，约 15–20 分钟），
  读 yoke_mag 弧线，确认 B_yoke ≤ 1.45 T
- **若超限**：回退 yoke_min 到 13.0（Hs2=15.5，B_yoke 解析 1.2568 T，余量 13%），重跑 pytest
- **通过后**：删除 SKILL.md 与 `ipm_geom.py` 里的 `assumption=待验证` 标注，写实测值

### P1 — 真机四项复核 A 方案槽型下的性能
- 槽面积 +23% 会改变齿/槽比例，建议按矩阵任一组（如 t065_cps8）重跑 M1→M3 全链路
  确认 T_avg/峰峰仍在判据内（几何变了，电磁性能可能微移）
- 注意：`KNOWN_EVIDENCE` 里的 5 组证据 JSON 是**旧槽型**跑的，A 方案后需重新生成才能代表新几何

### P2 — Motor-CAD 许可证
- 合法 license 到位后直接 `python -m skills.motorcad_bridge.workflow_manager --backend pymotorcad`，无需改代码
- **不要尝试修复/伪造现有 license 文件签名**（ISSUER 为盗版组标识，-8,544 即篡改检测结果）

### P3 — 收尾
- 根目录 `100`（license 凭证残留）：**禁止移动/删除/伪造/修复**（lmcksum 输出，含 SERVER/ISSUER/SIGN2，
  `.gitignore:83` 已排除且未被跟踪）。原交接建议「移出工作区」作废，2026-12-01 I43 更正。
- **11-29 19:57 已获条件性授权**：满足 7 项上传门禁后由 WorkBuddy push feature 分支，无需再等批准；
  merge 到 main 不自动执行，push 后另发「待用户确认是否合并 main」指令。原写「当前约定不上传 GitHub」作废。

## 五、机器环境的 AEDT/Motor-CAD 实战要点（接手必读）

**遇到 AEDT COM/脚本问题，先抄仓库里已真机跑通的脚本**
（`projects/IPM_8p48s/ipm_build.py:204/256/460`、`ipm_m3_load.py:111+`），不要凭记忆猜 API。

| 坑 | 现象 | 正确写法 |
|---|---|---|
| `NewProject(path)` 传路径 | `SetActiveProject` 报 Loading project failed + 模态框阻塞 COM | `oDesktop.NewProject()` **无参** |
| setup 类型不匹配 | InsertSetup call failed | Transient 设计配 `InsertSetup("Transient", ...)` |
| 边界用 `Faces:=` | A geometry selection is required | 2D 用 **`Edges:=`** + `int()` + `CoordinateSystem:=""` |
| 缺边界直接 Analyze | At least one of the following boundaries... | 先 AssignVectorPotential |
| 几何不带单位 | Model dimensions beyond expected range | 坐标写 `"10mm"` |
| IronPython 写中文日志 | EncoderFallbackException: 'ascii' codec（脚本整体崩） | `encode("ascii","backslashreplace")` |
| AEDT 的 rc | **恒为 0**，即使脚本异常 | 只看日志 `ANALYZE_OK` 标志位 |
| Analyze 失败仍产出 .aedt | 产物在但解是废的 | 硬失败优先判定（`maxwell_runner._decide`） |
| CSV 首列带引号 | `"Time [ms]"` 使 float() 失败 → 证据被误判 0 行 | `split(",")[0].strip('"')` |

## 六、验证状态快照（交接时点）

```
分支: feature/motorcad_integration @ 1ebab4b→I43（2026-12-01 复核：领先 main 8→9 提交，push 待门禁）
工作区: 交接时点 7d08355 干净；12-01 口径修补有 5 个 KEEP 文件改动待 commit
全量 pytest: 655 passed / 3 skipped（66.9s）
ruff: All checks passed
双轨验收: Track A PASS / Track B PASS / OVERALL PASS
黄金基线: 25.0004 N·m 零漂移（老 Maxwell 链路未被 A 方案污染）
guard: FROZEN-ASSETS-OK（68 文件，含 A 方案改动后重冻结）
真机: A 方案建模 VALIDATE_OK；四组矩阵 + 基线共 5 组证据 JSON 已入库
workflow 状态: {'PASSED': 4}（注意：基于旧槽型证据，A 方案后建议 P1 重跑）
```

## 七、关键命令速查

```bash
# 双轨验收（commit 前必跑）
python -m skills.motorcad_bridge.dual_track --backend mock

# 冻结资产门禁
python -m skills.motorcad_bridge.guard            # 校验
python -m skills.motorcad_bridge.guard --freeze   # 重冻结（需评审）

# 工作流（四组矩阵）
python -m skills.motorcad_bridge.workflow_manager --backend mock

# Maxwell 真机
python -m skills.motorcad_bridge.maxwell_runner --probe
python -m skills.motorcad_bridge.maxwell_runner --build --core-od 90.35
# 真机 pytest: $env:DSH_MOTORCAD_LIVE="1"

# 证据校验
python -m skills.motorcad_bridge.evidence_audit --case <case_name>

# 全量回归
python -m pytest -q
python -m ruff check .
```
