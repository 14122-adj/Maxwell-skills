---
name: ansys-maxwell-motor
description: ANSYS Maxwell 电机电磁设计 skill — 绕组布局（19 种极槽配合）/几何定源/Maxwell 2D 建模求解/四项判据验收/证据门禁全流程自动化 + Motor-CAD 桥接。触发词：电机设计/电机仿真/Maxwell/绕组/齿槽/退磁/铁耗/槽型。
agent_created: true
---

# ANSYS Maxwell 电机电磁设计 Skill

---

## 📦 安装（报告链路前置，AI 必读）

```bash
# ① 最小可用：含 25 N·m SPMSM 设计链路所需的 numpy / matplotlib
pip install -e .

# ② 需要跑测试 / lint / 类型检查
pip install -e ".[dev]"

# ③ 不装本包、只要绘图栈
pip install "numpy>=1.24" "matplotlib>=3.7"
```

`projects/25Nm_PMSM/` 全链路（`sim_analytical.py` → `thermal_analysis.py` → `nvh_analysis.py` →
`sensitivity_*.py` → `make_report.py`）都依赖 **numpy + matplotlib**；二者自 4.4.0 起已写入
`pyproject.toml` 的 `dependencies`，**不需要再手工补装**。装完后可直接复算整份交付物：

```bash
python projects/25Nm_PMSM/sim_analytical.py     # 解析仿真，写 projects/results/*.csv|json
python projects/25Nm_PMSM/make_report.py        # 自包含 HTML 报告（base64 内嵌图）
```

缺包时 `make_report.py` 会打印中文安装提示并以 **rc=2** 退出，不再抛裸 `ModuleNotFoundError` 栈。

---

## 🚨 绕组位置速查 (AI 必读区) 🚨

> **铁律**：接到"X 极 Y 槽电机"任务时，**先查本节**，再决定下一步。
> 不要靠直觉推断、不要改写 `references/winding_layouts.md` 里的数字、不要用旧 `pmsm_winding_builder.py` 的算法结果直接建 Maxwell。

### 速查命令

```bash
# 单个极槽配合的槽-相-极性映射 (Markdown 格式, 贴答案最快)
python scripts/winding_layout.py <slots> <poles> --list

# 例子: 8 极 12 槽
python scripts/winding_layout.py 12 8 --list

# 生成可直接喂 Maxwell 的 IronPython 脚本
python scripts/winding_layout.py 12 8 --maxwell

# 列出全部 19 种 canonical 组合
python scripts/winding_layout.py --all

# 对比两个组合
python scripts/winding_layout.py --compare 12 8 36 8
```

### 5 个最高频 case (查表后还应交叉验证)

#### 8p/12s 集中绕组 (伺服/小电机最常见)

```
Slot:    1   2   3   4   5   6   7   8   9  10  11  12
Phase:   A+  A-  B+  B-  C+  C-  A+  A-  B+  B-  C+  C-
Coil:    C1  C2  C3  C4  C5  C6  C7  C8  C9  C10 C11 C12
```

- 每相 2+ 2-，k_w = 0.866
- **每相总匝数 N_ph = 2 × N_s × 1/2 = N_s**（双层集中）

#### 10p/12s 集中绕组 (EV 驱动常用)

```
Slot:    1   2   3   4   5   6   7   8   9  10  11  12
Phase:   A+  C-  B+  A-  C+  B-  A+  C-  B+  A-  C+  B-
```

- 每相 2+ 2-，k_w = 0.933

#### 8p/24s 分布绕组 (标准工业电机)

```
Slot:     1    2    3    4    5    6    7    8    9   10   11   12
Phase:    A+   A-   B+   B-   C+   C-   A+   A-   B+  B-   C+   C-
... (12 槽为 1 个周期, 重复 2 次 = 24)
```

- 每相 4+ 4-，k_w = 0.96

#### 8p/36s 分布绕组 (风电/工业大功率)

```
Slot:    1   2   3   4   5   6   7   8   9
Phase:   A+  A-  C-  B+  B-  A-  C+  C-  B-      ← 9 槽 = 1 周期
(× 4 = 36 槽)
```

- 每相 4+ 8-（**q=1.5 固有不平衡, 不是 bug**），k_w = 0.96

#### 4p/24s 分布绕组 (通用工业)

```
Slot:     1    2    3    4    5    6    7    8    9   10   11   12
Phase:    A+   A-   A+   A-   B+   B-   B+   B-   C+  C-   C+   C-
... (× 2 = 24)
```

- 每相 4+ 4-，k_w = 0.933

### 命名与极性约定 (与 Maxwell UI 一致)

| 角色 | 名称 | Maxwell 对象 |
|------|------|-------------|
| 槽 | `Slot_1, Slot_2, ...` | 几何体 |
| 线圈截面 | `Coil_1, Coil_2, ...` | 几何体 |
| 线圈组 | `A+, A-, B+, B-, C+, C-` | Coil Group |
| 绕组 | `WindingA, WindingB, WindingC` | Winding |
| **A+ 极性** | **`PolarityType:="Positive"`** | **← 与 Maxwell UI 一致** |
| **A- 极性** | **`PolarityType:="Negative"`** | |

> ⚠️ 历史 bug: `output_scripts/36slot_industrial/winding.py` 和 `36slot_v2/winding.py` 旧版用了**相反**约定（A+ → Negative, A- → Positive），已在新版中修正。**新代码统一用 standard 约定**。

### 详细参考

- **完整真值表**（19 种极槽配合 + 算法 fallback + 验证清单）: `references/winding_layouts.md`
- **生成器代码**（lookup-first, 集中绕组极性 bug 已修）: `scripts/pmsm_winding_builder.py`
- **查表 CLI**: `scripts/winding_layout.py`
- **自动验证**: `python scripts/test_winding_layouts.py`

### ❌ 错误做法（AI 必避）

1. **不要**按 8p36s 的 AABBCC × 3 模式去套 8p12s（结果错位成 ABCABC，绕组位置全错）
2. **不要**靠"i % 3 == 0/1/2"硬编码相位（36slot_v2 的旧版这样写，对 8p36s 错，对 8p12s 错得更离谱）
3. **不要**把 `A+` 标 `PolarityType:="Negative"`（约定反了，BEMF 整流反向）
4. **不要**跳过查表直接调 `compute_winding()`（v1 算法有 bug，已在 v2 改用 lookup-first）
5. **不要**改 `references/winding_layouts.md` 里的数字（这是真值表，不是参考）

---

## 概述

**双模域能力：**

1. **电机电磁设计** — `scripts/main.py` 一条命令从 1~2 个参数出发，生成 Maxwell 2D 建模脚本：4 种槽型（矩形/梨形/梯形/圆形）可选，永磁体为**表贴式（SPM）单一拓扑**；电磁参数按 `references/motor_design_guide.md` §3 的公式逐条推导（原 `scripts/motor_param_calc.py` 已于 5.0.0 移除，推导改由 agent 照公式执行，不再有 CLI）。

> **能力边界（2026-12-03 按代码复核，见 `docs/MOTOR_TYPE_ROADMAP.md`）**：拓扑/槽型能选 ≠ 已验证。
> 真机跑通并有 401 点性能数据的是 **SPM 8p12s** 与 **IPM 8p48s 单层V** 两个机型。
> 通用链 `scripts/main.py` 只生成 **SPM** 磁钢；`IPM_Flat` / `IPM_V` **无通用生成器**
> （原 `pm_builder.py` 随 5.0.0 减量移除），只能走 `projects/IPM_8p48s/` 的机型专用脚本；
> `IPM_Spoke` **无任何实现**（`param_validator.py` 仍接受该值，但下游没有生成器，也不会报错）。
> `BLDC/SRM/IM` 仅有 `MotorType` 枚举与触发词，**无几何生成器**。判断某类型是否"支持"
> 以路线图 §2 的 6 条门禁为准，不以本节列举为准。

## 触发条件

**电机电磁设计：**
- 电机设计、电机仿真、motor design、PMSM、BLDC、SRM、IM
  （触发词保留以便识别意图；**当前只有 PMSM 有几何生成器**，BLDC/SRM/IM 会明确提示未实现）
- Maxwell自动化、参数化建模、槽型切换、永磁拓扑
- 反电动势分析、转矩仿真、效率优化、NVH


---

## 核心能力

### 1. 参数自动补全

最少输入2个参数即可自动推导全部电磁和几何参数：

| 提供 | 自动推导 |
|------|---------|
| 功率 + 转速 | 电压、极槽配合、直径、长度、全部电磁参数 |
| 功率 + 电压 | 转速、尺寸、绕组 |
| 外径 + 长度 | 功率范围、最优极槽、电压等级 |

**推导规则：**
- 电压等级：12V(<100W)、24V(100-300W)、48V(300-1000W)、310V(1-10kW)、380V(>10kW)
- 极槽配合：查表 `references/motor_design_guide.md` §6
- 裂比 Dsi/Dso：0.58(2p<8)、0.62(2p≥8)
- 气隙：δ=0.3+Dso/400 mm，截断[0.35, 2.0]
- 电流密度：6 A/mm²(自然)、8(风冷)、12(水冷)
- 转矩密度TRV：8 kN·m/m³(自然冷却500W)，大电机可至20

#### 🤖 Agent 参数补全执行模板（照此逐步做，每一步可追溯公式出处）

> 适用：用户只给了 1~2 个参数。**不要隐藏推导**——逐步输出公式与中间值，单位齐全。

```text
Step 0  采集输入: [功率][转速][电压][外径][长度] 中用户给到的项

Step 1  参数推导（1~2 参数 → 全参）
        按 references/motor_design_guide.md §3 逐条推导；无 CLI（motor_param_calc.py 已于 5.0.0 移除）
        # 原 20 步公式表仍在 §3，照公式逐项算给用户看，不要跳过中间值
        # 关键: δ=0.3+D/400 | 裂比 0.58~0.62 | Bg=Br/(1+μr·δ/hm·Cφ·k) | E=√2·π·f·Nph·Kw·φ
        #       每相匝数由此反解 → Nph = E_target/(√2·π·f·Kw·φ)

Step 2  槽尺寸反推（得到 Bs/Hs/Rs，用于 main.py --params）
        公式: references/motor_design_guide.md §4 "Slot size back-calculation"
        顺序: A_cu = Ns·a·A_wire → A_slot = A_cu/(η·kf)
             → h_total=(Dso−Dsi)/2−hy−1, hy=Bg·τp/(2Bsat·kfe), wt=Bg·τs/(Bsat·kfe)
             → bs2=τs−wt (≤0.7τs) → 分配 hs0/hs1/hs2, Rs≈bs2/2
        校验: bs0<bs1<bs2, bs0≤5δ, kf∈[0.3,0.5]

Step 3  极槽配合/绕组
        查 references/motor_design_guide.md §6 或 scripts/winding_layout.py <slots> <poles> --list
        不要心算槽-相-极性（真值表优先, references/winding_layouts.md）

Step 4  生成完整脚本（4 槽型任选, 默认 pear）
        # ⚠ 机型别混：下面这组梨形尺寸属于「210 mm 外径 / 36 槽」教程机，
        #   不是 25 N·m 8p12s 那台。25 N·m 的表 2 尺寸见 docs/PEAR_SLOT_SPEC.md
        #   （Bs0=0.8 / Hs0=1.5 / Hs1=1.8 / Hs2=12.5 / Bs1=6.0 / Bs2=9.5 / Rs=4.75），
        #   两者唯一共同的硬约束是 Rs 必须等于 Bs2/2（底部为半圆，否则 Acis 静默补弦）。
        python scripts/main.py --params "slots=36 poles=4 stator_od=210 stator_id=136 slot_type=pear slot_Hs0=0.8 slot_Hs1=1.5 slot_Hs2=11.5 slot_Bs0=3.5 slot_Bs1=6.2 slot_Bs2=8.3 slot_Rs=4.15" \
               --output_dir out/ --validate_only     # 先校验
        python scripts/main.py --params "..." --output_dir out/   # 再生成

Step 5  向用户汇报: 每个设计量给出 数值 + 单位 + 公式出处(§x.x)；校验 10 项 checks 全过再继续
```


### 3. 完整仿真套件（10种）

按最优顺序执行（先空载验证模型，再负载）：

| # | 仿真类型 | 求解器 | 关键输出 |
|---|---------|--------|---------|
| 1 | 空载反电动势 | Transient | BEMF波形、THD、齿槽转矩 |
| 2 | 额定负载 | Transient | 平均/脉动转矩、效率、功率因数 |
| 3 | 过载(2xI_rated) | Transient | 转矩能力、饱和检查 |
| 4 | 气隙磁密 | Transient/Static | Bg空间波形、FFT谐波、饱和云图 |
| 5 | 电感(Ld/Lq) | Static | 冻结磁导率法 |
| 6 | 铁耗分布 | Transient | 铁耗分布、热点识别 |
| 7 | PM涡流损耗 | Transient | 有/无分段PM损耗 |
| 8 | 热稳态 | Transient+Thermal | 绕组温度、热点裕度 |
| 9 | 退磁 | Transient | 高温短路、PM中B_min |
| 10 | NVH快速扫描 | Transient+FFT | 径向力密度谐波、共振风险 |

### 4. 槽型切换系统

| 槽型 | 适用 | 参数集 |
|------|------|--------|
| `rectangular` | 简单电机/教学 | Bs0, Bs2, Hs0, Hs2 |
| `pear`（梨形） | 高性能PMSM | Bs0, Bs1, Bs2, Hs0, Hs1, Hs2, Rs |
| `trapezoidal` | 大功率电机 | Bs0, Bs1, Hs0, Hs1, Hs2 |
| `round` | 特殊应用 | 直径, 深度 |

参数合法性由 `scripts/param_validator.py` 自动校验（11个尺寸约束）。

### 5. 永磁拓扑支持现状

| 拓扑 | 通用生成器 | 可行路径 |
|------|------|------|
| `SPM` | ✅ `scripts/main.py`（磁钢贴转子表面） | 通用链；真机验证见 SPM 8p12s |
| `IPM_Flat` | ❌ 无（原 `pm_builder.py` 于 5.0.0 移除） | 仅 `projects/IPM_8p48s/` 机型专用脚本 |
| `IPM_V` | ❌ 无（同上） | 仅 `projects/IPM_8p48s/`（已真机验证，401 点） |
| `IPM_Spoke` | ❌ 无 | 无。`param_validator.py` 仍接受该值，但下游无实现 |

> **5.0.0 变更**：`scripts/pm_builder.py` / `slot_builder.py` 随减量行动移除，通用多拓扑
> 切换能力同时消失。`main.py` 从来只生成 SPM 磁钢——`pm_topology` 在该文件里只被
> `print`（L157 / L1082），没有任何几何分支，所以此前"四拓扑一键切换"的表述与代码不符。
> 新增拓扑请按 `docs/MOTOR_TYPE_ROADMAP.md` 的门禁补专用生成器，**不要恢复旧模块**
> （它从未接入 `main.py` 主链，恢复也换不回"一键切换"）。

### 6. 仿真收敛保证

每次仿真自动：
1. 验证网格质量（气隙≥3层单元）
2. 检查时间步（≥100步/电周期）
3. 验证收敛（能量误差<0.5%或转矩脉动<1%）
4. 不收敛自动调整：细化网格→减半时间步→重试（最多3次）

### 7. MCP代码质量

内嵌代码审查：
- 每次`run_script()`调用验证ANSYS COM API正确性
- `_safe()`死锁检测与规避
- 材料名称与Maxwell库校验
- 依赖版本兼容性检查

---

## Maxwell建模管线

### 阶段A — 几何建模
1. 设置单位(mm)
2. 绘制Band圆（气隙中心）
3. 绘制Shaft + OuterRegion
4. 定子铁心（外圆-内圆）
5. 生成单槽→阵列Q个→布尔减法
6. 生成单极磁钢→阵列2p个
7. 转子铁心 + 线圈截面


### 阶段B — 材料
- 12种硅钢牌号（M235至非晶）
- 14种PM牌号（N35至N52SH、SmCo、铁氧体）
- 8种AWG线规（含温变电阻）
- 6种绝缘等级（含热极限）
- **N/S极双磁钢材料**：自动生成N极（磁化径向向外）和S极（磁化径向向内）两种材料定义

### 阶段C — 绕组（自动生成）
- 常用极槽配合预计算绕组表
- 非常用组合用**星形图法**自动生成线圈-相位分配
- **`scripts/pmsm_winding_builder.py`** 自动生成AssignCoilGroup和AddWindingCoils脚本
- 支持**双层分布绕组**，每相12个线圈（6+ / 6-）

#### 关键概念：线组位置（Winding Position）— AI 必须理解

**为什么这很重要**：AI 接进来建模时，最大失败原因是**看不懂输出脚本里的槽-相-极性对应关系**，导致改写/调试时改错相位、极性反转。**必须按本节规则理解 winding.py**。

##### 1. 两种绕组拓扑的关键差异

| 拓扑 | 槽极对 | q = slots/(3×极对) | 相位带规律 | 极性 |
|------|--------|---------------------|------------|------|
| **整数槽分布式** | 36s/4p, 48s/8p, 24s/4p | q=2,3,4 整数 | A+/A-/B+/B-/C+/C- 每相带 q 槽 | 每相带前 q 槽=+，后 q 槽=− |
| **集中绕组** | 8p12s, 12p18s, 6p9s | q=0.5 | A+/A-/B+/B-/C+/C- 每相对极 1 槽 | Maxwell 双层 y=1 内部反转 bot |

##### 2. winding.py 输出长这样（AI 必须会解读）

```python
# 头部有自动 print 出的完整相位带表 (★=N 极下电流方向+, ·=S 极下-)
# Slot_ 1   A+    [A+] ★   上 N 极下
# Slot_ 2   A-    [A-] ·   下 S 极下
# Slot_ 3   B+    [B+] ★   上 N 极下
# ...

# AssignCoilGroup 把"同相+同极性"的所有 Coil_xxx 槽位归一组
oModule.AssignCoilGroup(["NAME:A+", "Objects:=", ["Coil_1", "Coil_3", "Coil_5", ...], ...])
oModule.AssignCoilGroup(["NAME:A-", "Objects:=", ["Coil_2", "Coil_4", "Coil_6", ...], ...])
# ...
# AddWindingCoils 把 + / - 线圈组连到对应相绕组
oModule.AddWindingCoils("WindingA", ["A+", "A-"])
```

##### 3. AI 调 winding builder 的标准算法（v3 工业标准 Pyrhonen 公式）

```python
# 整数槽分布式公式 (q≥1 整数):
相索引 = (s * pole_pairs) // (slots // 3)  mod 3
极性   = '+' if (s // q) % 2 == 0 else '-'
其中 s = 0-indexed 槽号, q = slots / (3 * pole_pairs)
```

##### 4. 改/调试规则（AI 改相位前必读）

- **加新槽位**：用 builder 输出 `WindingConfig.slot_map[s] = (phase, polarity)`，**不要**手动算电角
- **改极性**：直接调 `WindingConfig.slot_map`，不要碰 `coil_to_phase` / `coil_to_polarity`（内部已废弃字段）
- **验证方法**：跑 `pmsm_winding_builder.WindingBuilder(slots, poles, phases=3).compute_winding()` 检查 `slot_map`、`coil_groups`、`winding_factor`，kw 应接近 0.866 (q=1) / 0.933 (q=0.5) / 0.96 (q=3) / 0.95 (q=4)
- **失败信号**：`winding_factor < 0.5` 或 +/- 不均（>30% 不平衡）= 算法走兜底分支，应检查槽极配合
- **保留 Token**：实际 Maxwell 调用只跑 builder 一次，把结果嵌进脚本（`output_scripts/winding.py`），不要在 AEDT 里再算

### 阶段D — 仿真配置
每种仿真预置配置见 `references/simulation_configs.md`

### 阶段E — 结果提取与绘图
1. `get_solution_data()` → 原始时间序列
2. Python处理 → 均值、脉动、FFT、THD
3. `create_report()` → Maxwell原生图
4. `export_data()` → CSV自定义绘图

---

## Prompt模板

### 最小输入

```
设计一台电机。我只知道：
- 功率：500W
- 转速：3000rpm
自动计算其余参数，优化最高效率，建模，跑空载+额定负载+气隙磁密仿真，生成报告。
```

### 完整规格

```
设计SPMSM：
功率500W，3000rpm，48V DC母线，8极12槽，外径80mm，长度50mm。
优化磁钢厚度追求最高效率，成本≤¥180。
运行：空载、额定负载、2x过载、气隙BFFT、150°C退磁。
生成完整报告含全部图表。
```

### 按机型选择生成链

```
设计 SPMSM（通用链，4 槽型可选）：
功率500W，3000rpm，48V DC母线，8极12槽，外径80mm，长度50mm，槽型：梨形槽。
运行：空载、额定负载、2x过载、气隙BFFT、150°C退磁。
生成完整报告含全部图表。
```

```
设计 IPM 8p48s 单层V（专用链，无通用生成器）：
功率10kW，6000rpm，310V，8极48槽，外径180mm，长度120mm。
→ 走 projects/IPM_8p48s/ipm_build.py + ipm_geom.py，不要调 scripts/main.py
```

### 自定义参数输入

支持多种参数输入方式：

```bash
# 关键词输入
python main.py --params "slots=36 poles=8 stator_od=210 stator_id=136"

# JSON输入
python main.py --json '{"slots":36,"poles":8,"stator_od":210}'

# CSV输入
python main.py --csv "slots,36\npoles,8\nstator_od,210"

# 文件输入
python main.py --input params.txt

# 交互式输入
python main.py --interactive

# 使用预设
python main.py --preset 8p36s_tutorial    # 教程模式（N/S极磁钢+自动绕组）
python main.py --preset 8p12s_servo       # 8极12槽伺服电机
python main.py --preset 36slot_industrial  # 36槽工业电机
python main.py --preset 8p12s_ipm_ev      # 8极12槽 IPM_V 配置（⚠ 仅配置标签；main.py 仍按 SPM 出磁钢）
```

### Codex System Prompt

```
SYSTEM: 你是Maxwell电机设计和FEA自动化智能体。
可调用 references/mcp_tools_reference.md 中全部MCP工具。

设计原则：
1. 自动补全缺失参数——不要让用户自己算
2. 保守首版→验证→仅在不达标时优化
3. 仿真按序执行：先空载验证模型，再负载，最后专项
4. 每一步仿真前验证、后检查
5. 所有结果标注与设计目标的通过/不通过
```
---

## 脚本地图（2026-12-02 瘦身后）

| 模块 | 功能 |
|------|------|
| \scripts/pmsm_winding_builder.py\ | 绕组生成器（星形图法，任意槽极配合） |
| \scripts/winding_layout.py\ | CLI：极槽配合查表（19 种 canonical） |
| \scripts/motor_config.py\ | 中心配置类（MotorConfig + 拓扑枚举） |
| \scripts/main.py\ | 主入口（MotorModelBuilder 一键建模） |
| \scripts/maxwell_bridge.py\ | **统一 MCP 抽象层**：71 工具 + 15 补救；dry_run 免软件跑通 |
| \scripts/mcp_connector.py\ | stdio MCP 客户端（真连 Maxwell） |
| \mcp-maxwell/server.py\ | MCP 服务端（71 工具真实现，COM 层） |
| \skills/motorcad_bridge/\ | **Motor-CAD ⇄ Maxwell 双轨桥接**（筛选→导出→终验→反哺；guard 冻结门禁；dual_track 验收） |
| \projects/IPM_8p48s/\ | **现役真机链**：SPM/IPM 8p48s 几何定源 + M1–M4 全链 + 四项判据 |
| \projects/25Nm_PMSM/\ | 25 N·m 8p12s 交付物（gen_maxwell_model 模板链 + make_report） |

已移除（2026-12-02 减半，git 历史 7d08355 前可考）：
\motor_param_calc\/\motor_optimizer\/\mdao_orchestrator\/\slot_builder\/\pm_builder\
（多物理场/优化外挂，与电磁主链零 import 依赖）；
\output_scripts/probe_*\（22 个一次性 AEDT 探针）；\debug/\ 10 个零引用诊断脚本；
\projects/25Nm_PMSM/maxwell/\ m2/m3/m5 历史里程碑（证据已固化 results/）；
01–13 编号教学链（archive/25Nm_numbered_steps/）。全部移入 \archive/\ 或 git 可考。
