# Maxwell 内部模型逆向记录（AEDT 2021 R1）

> 证据来源：`D:\ANSYS_Run\M1_min.aedt`、`M2_25Nm.aedt`、`M3_25Nm.aedt` 的纯文本工程格式，
> 以及 `m1_probe.log` / `m2_stdout.log` / `m3_fix_progress.log` 的实际运行日志。
> 目的：说明 Maxwell 如何存储几何、材料、绕组、边界与场，以及"创建工程 → 画定子"的真实过程。
> 结论均来自实测文件，未依赖猜测；`REA` 的编译运行时在本机缺失（Node 22.22 < 要求 22.23.4），
> 因此以 `.aedt` 文本格式作为一手证据。

---

## 1. 工程文件语法

AEDT 的 `.aedt` 是 UTF-8 文本，采用 `$begin '块名' ... $end '块名'` 的嵌套块 + `key=value` 行：

```
$begin 'AnsoftProject'
  Created='...'
  Product='ElectronicsDesktop'
  $begin 'Desktop'
    Version(2021, 1)
  $end 'Desktop'
  $begin 'Definitions'
    $begin 'Materials'
      $begin 'vacuum'
        MaterialValue=...
      $end 'vacuum'
    $end 'Materials'
  $end 'Definitions'
  $begin 'M1_Min'            # 设计名
    $begin 'Maxwell2DModel'
      ...
      $begin 'GeometryCore'
        $begin 'ToplevelParts'
          $begin 'GeometryPart'
            $begin 'Attributes'
              Name='StatorOuter'
              MaterialValue='"vacuum"'
            $end 'Attributes'
            $begin 'Operations'
              ... Circle / Polyline / Subtract / DuplicateAroundAxis ...
            $end 'Operations'
          $end 'GeometryPart'
        $end 'ToplevelParts'
        $begin 'allobjects' ...
      $end 'GeometryCore'
      $begin 'BoundarySetup' ...
      $begin 'MeshSetup' ...
      $begin 'AnalysisSetup' ...
    $end 'Maxwell2DModel'
  $end 'M1_Min'
$end 'AnsoftProject'
```

**关键结论**：Maxwell 的"模型"就是这棵块树；脚本 API 的每个调用最终都落到这些块/键上。
`ModelDepth`、`MaterialValue`、`Edges(...)` 都能在文本里直接核对，无需打开 GUI。

---

## 2. 设计对象（Maxwell2DModel）

| 块/键 | 含义 | 实测 |
|---|---|---|
| `$begin 'Maxwell2DModel'` | 一个 Maxwell 2D 设计 | `Motor_Design` |
| `SolutionType='Transient'` | 求解类型 | Transient（M1 为 Magnetostatic） |
| `ModelDepth='160mm'` | **2D 拉伸深度 = 叠长** | 原始 M2 为 `1meter`；M3 修正为 `160mm` |
| `$begin 'GeometryCore'` | 几何容器 | 包含 `ToplevelParts` / `allobjects` / `model` |
| `$begin 'BoundarySetup'` | 边界/激励 | `VectorPotential1`、`WindingA/B/C` |
| `$begin 'MeshSetup'` | 剖分 | `MeshOperations` |
| `$begin 'AnalysisSetup'` | 求解设置 | `Setup1`（Transient） |

**重要**：`ModelDepth` 默认是 **1 meter**（不是 1 mm）。不显式设置时，2D 转矩/铁耗/反电势会按 1 m 深度计算，
与 160 mm 设计相差 **6.25×**（相对 1 m），相对"1 mm"的常见误解则是 1000×。必须显式写 `160mm`。

---

## 3. 几何对象如何表达

`GeometryCore → ToplevelParts → GeometryPart → Attributes`：

| 键 | 示例 | 含义 |
|---|---|---|
| `Name` | `StatorOuter` | 对象名，后续绕组/材料/边界都按名引用 |
| `MaterialValue` | `'"vacuum"'` | 材料名（**带内层引号**） |
| `SolveInside` | `true` | 是否求解内部 |
| `Operations` | `Circle` / `Polyline` / `Subtract` / `DuplicateAroundAxis` | 建模操作链 |

### 3.1 定子
- `StatorOuter`：`Circle(Radius='75mm')`
- `StatorInner`：`Circle(Radius='46.5mm')`
- `Subtract(StatorOuter - StatorInner)` → 定子环
- `Slot_1`：`Polyline`，7 个点、**6 段**（`StartIndex 0..5`）
- `DuplicateAroundAxis(30deg × 12)` → `Slot_1_1` … `Slot_1_11`（共 12 个）
- `Subtract(StatorOuter - 12 slots)` → 带槽定子

### 3.2 转子
- `RotorOuter`：`Circle(45.825mm)`
- `Shaft`：`Circle(15mm)`
- `Subtract(RotorOuter - Shaft)` → 转子环
- `PM_1..PM_8`：`Rectangle(1.95mm × pm_h)`，按 45° 旋转，N/S 交替
- `Band`：`Circle(46.1625mm)`，气隙中心的运动带
- `Region`：`Circle(95mm)`，外部求解域

### 3.3 绕组
- `Coil_1..Coil_12`：槽内矩形，`MaterialValue='"copper"'`
- `WindingA/B/C`：`BoundType='Winding Group'`
- `AssignCoilGroup` 在 `.aedt` 中体现为线圈组 + 极性（`Positive/Negative`）
- 空间关系：槽 → 线圈 → 相带（A+/A−/B+/B−/C+/C−）→ 三相绕组；极性决定电流方向

---

## 4. 材料、边界、场的表达

### 4.1 材料
- 材料定义在 `Definitions → Materials`（`NdFe35_N`、`NdFe35_S`、`M270_35A`、`copper`）。
- 对象上的赋值是 `Attributes.MaterialValue='"材料名"'`。
- 用 `ChangeProperty` 修改时，`Value` 必须带内层引号：`'"M270_35A"'`。
- 实测：M2 的定/转子仍是 `vacuum`；M3 已改为 `M270_35A`（2 处）。

### 4.2 边界
- `BoundarySetup → Boundaries → VectorPotential1`：
  ```text
  $begin 'VectorPotential1'
    ID=3
    BoundType='Vector Potential'
    Edges(7)
    Value='0'
  $end 'VectorPotential1'
  ```
- **按边 ID 存储**，不是按对象名。脚本必须 `GetEdgeIDsFromObject("Region")` 取整数 ID，
  再 `AssignVectorPotential(["NAME:...", "Edges:=", [7], "Value:=", "0", ...])`。

### 4.3 求解设置
- `AnalysisSetup → SolveSetups → Setup1`：
  `StopTime=0.02s`、`TimeStep=50us`、`SaveFieldsType='Every N Steps'`。
- 场结果在 `Solutions` / `FieldsReporter` / `FieldsCalculator`；`.aedt` 只存设置，场数据在 `.aedtresults`。

---

## 5. 空间关系（Maxwell 怎么"理解"电机）

1. **2D 平面 = XY**：所有几何都是 XY 平面上的圆/多段线/矩形；Z 方向由 `ModelDepth` 拉伸。
2. **单位 = mm**：`SetModelUnits(["NAME:UnitsSettings", "Length:=", "mm"])`；
   注意不是 `Units:=`（错误键会导致单位不生效）。
3. **径向/切向**：定子/转子/磁钢/线圈都以原点为中心，按角度 `k·30°`（槽）或 `k·45°`（磁钢）旋转。
4. **气隙**：`Band` 位于定子内径 46.5 与转子外径 45.825 之间（半径 46.1625 mm），是运动带。
5. **槽 → 线圈 → 绕组**：槽是定子上的减法区域；线圈是槽内的铜矩形；线圈组按极性连成三相。
6. **场**：材料属性（μ、σ、Br/Hc）决定场分布；边界（VectorPotential=0）限定求解域；
   网格（MeshOperations）决定离散精度；`Setup1` 决定时间步与总时长。
7. **"电子"**：Maxwell 2D 不显式建"电子"粒子；电流以绕组激励（Current/Voltage）或外部电路体现，
   场是宏观连续介质解（A-formulation），电子只是电流的微观载体。

---

## 6. 创建过程（实测可用顺序）

```text
1. oDesktop.NewProject()
2. oProject.InsertDesign("Maxwell 2D", "Motor_Design", "Transient", "")
3. oDesign.SetDesignSettings(["NAME:DesignSettingsData",
       "ModelDepth:=", "160mm",
       "PreserveTransientSolution:=", False,
       "ComputeTransientInductance:=", True])
4. oEditor = oDesign.SetActiveEditor("3D Modeler")
5. oEditor.SetModelUnits(["NAME:UnitsSettings", "Length:=", "mm"])
6. CreateCircle(Region/StatorOuter/StatorInner/RotorOuter/Shaft/Band)
7. CreatePolyline(Slot_1, 7 points / 6 segments)
8. DuplicateAroundAxis(30deg × 12) → Slot_1_1..11
9. Subtract(StatorOuter - StatorInner) / Subtract(StatorOuter - 12 slots)
10. CreateRectangle(PM_1..8, Coil_1..12) + Rotate
11. EditMaterial(NdFe35_N/S, M270_35A) + ChangeProperty(MaterialValue)
12. BoundarySetup.AssignVectorPotential(Edges=[7], Value="0")
13. MeshSetup.AssignLengthOp(...)
14. AnalysisSetup.InsertSetup("Transient", Setup1)
15. oProject.SaveAs("D:/ANSYS_Run/M3_25Nm.aedt", True)
```

### 实测坑位（必须记住）
| 坑 | 正确做法 |
|---|---|
| `SetModelUnits` 用 `Units:=` | 用 `Length:=` |
| `CreatePolyline` 写 7 段 | 7 个点只能 6 段（`StartIndex 0..5`） |
| `AddMessage(0,0,0,msg)` | 签名是 `AddMessage(project, design, severity, msg)`；可省略 |
| `ChangeProperty` 材料值不带引号 | `Value:='"M270_35A"'`（内层引号） |
| `AssignVectorPotential(Objects=["Region"])` | `Edges:=[int(id)]`，用 `GetEdgeIDsFromObject` |
| 默认 `ModelDepth=1meter` | 显式 `ModelDepth:="160mm"` |
| `-ng -RunScriptAndExit` | 需配 `-batchsave/-batchsolve` 且文件名在最后；或直接用 `-RunScriptAndExit`（实测可用） |

---

## 7. 与"电子/槽/线/绕组/磁场"的对应

| 概念 | Maxwell 中的对象 | 存储位置 |
|---|---|---|
| 电子/电流 | 不建粒子；绕组激励/外部电路 | `BoundarySetup → Winding Group` |
| 定子槽 | `Slot_1..Slot_1_11`（减法区域） | `GeometryCore → ToplevelParts` |
| 线/导体 | `Coil_1..Coil_12`（铜矩形） | `GeometryCore → ToplevelParts` |
| 绕组 | `WindingA/B/C` + 线圈组极性 | `BoundarySetup → Boundaries` |
| 磁场 | 材料 μ/σ + 边界 + 网格 → 解 | `Solutions` / `.aedtresults` |
| 空间 | XY 平面 + `ModelDepth` 拉伸 | `Maxwell2DModel → ModelDepth` |

---

## 8. 当前状态与下一步

| 阶段 | 状态 | 证据 |
|---|---|---|
| M1 打开 Maxwell + 新建工程 | ✅ | `M1_min.aedt`（Maxwell 2D / Magnetostatic） |
| M2 整机几何 | ✅ | `M2_25Nm.aedt` 281 KB：12 槽 + 8 磁钢 + 12 线圈 + Band + Region |
| M3 材料/边界/求解设置 | ✅ | `M3_25Nm.aedt`：`ModelDepth='160mm'`、`M270_35A`×2、`VectorPotential1 Edges(7)`、`Setup1` |
| M4 空载求解 | 🟡 **已跑通，BEMF 过 / 齿槽不过** | `M5_25Nm.aedt` 776 KB，401 点全时长解；相 BEMF RMS 118.88 V（折 81 匝 120.37 V，−9.09%）；齿槽 6.843 N·m = 27.37% 额定 |
| M5 负载求解 | ⬜ 下一步 | 9.89 A 三相电流，导出转矩 |
| M6 结果回填 | ⬜ | `ingest_fea.py` → `projects/results/fea_results.json`（已可用，待 M5 后重跑） |

**结论**：建模 → 材料 → 边界 → 求解 → 导出的**全链路已在 Maxwell 中打通**（不再需要 GUI 手建报告）。
当前不是「能不能跑」的问题，而是「跑出来的齿槽转矩是设计问题」——槽口/气隙比 3.7、无斜槽，
解析模型（1.82%）严重低估（FEA 27.37%），留给下一轮优化。

---

## 9. 2021.1 求解阶段实测坑位（2026-11-08，M4）

上一版（M2/M3）的模型**根本解不动**：`oDesign.Analyze("Setup1")` 立即失败，消息窗口
给出 36 条 `Parts "A" and "B" intersect` + 1 条 `Non-manifold vertices`。
逐条定位如下，全部是几何/参数写法问题，与许可证、沙箱无关。

### 9.1 `M4_25Nm.aedt` 为什么不可解

| # | 现象（AEDT 原文） | 真实原因 | 正确做法 |
|---|---|---|---|
| 1 | `Parts "StatorOuter" and "PM_x" intersect` | 磁钢用**平板弦**从 XStart=45.825 向外 1.95 mm ⇒ 径向跨 45.825…47.775，而定子内径 46.5，插入铁芯 1.275 mm | 磁钢改**环形扇区** 43.875…45.825，按弧离散（24 段/极，弧矢 4.5 µm） |
| 2 | `Parts "StatorOuter" and "Coil_x" intersect`（12 条） | 线圈取 13.2×5.7 矩形，而槽在 r=49.65 只有 3.2 mm 宽 | 线圈 = 槽多边形按 0.88 **缩放**（凸多边形收缩必内含） |
| 3 | `Non-manifold vertices found for "StatorOuter"` | 槽多边形首尾重复点未给闭合段；且槽口与内径**相切** | 顶点 N 个 → 给 N+1 个点（末点复写首点）+ N 段；槽口切入内径 0.2 mm |
| 4 | 全域重叠（无报错但结果不可信） | `Region` 是整圆，从未与定子/带/线圈布尔分离 | `Region −(定子, 转子, 磁钢, 线圈, Band)`，`KeepOriginals=True` |

**校验方法（可复用）**：布尔后按面积反算，并做**面积守恒**——
`Σ(Region+定子+线圈+Band) == π·95²`。本次实测 28352.8737 mm²，误差 0.000%。

### 9.2 `AssignBand` 的正确写法

```python
oDesign.GetModule("ModelSetup").AssignBand(
    ["NAME:BandData", "Move Type:=", "Rotate", "Coordinate System:=", "Global",
     "Axis:=", "Z", "Is Positive:=", True, "Init Pos:=", "0deg",
     "HasRotateLimit:=", False, "NonCylindrical:=", False,
     "Consider Mechanical Transient:=", False,
     "Angular Velocity:=", "1500rpm", "Objects:=", ["Band"]])
```

- 键名是 **`Init Pos:=`**（带空格）；写成 `InitPos:=` 会被忽略但不报错。
- **Band 必须是"包住转子"的整圆**：AEDT 的报错文案是
  `Invalid object selected for band. No objects within the band.`
  —— 把 Band 做成"气隙环、转子在洞内"会被判失败（试过洞内留 25/45 µm 净空、50 µm 均失败）。
  包含式重叠（转子在 Band 内）不触发 intersect 检查，只有**边界穿越**才报。
- 若报 `For 2D XY translation problem, only X or Y axis could be used`，
  说明 Move Type 没被识别/退化成平动，检查上面整串键是否原样传入。
- 旧文档称 M3 已"Band 1500 rpm"，实测 `MotionSetupList` 当时是**空的**——命令失败但被 try 吞掉。
  **判断 band 是否真落地，要读 `.aedt` 里 `$begin 'MotionSetup1'`，不能看脚本是否报错。**

### 9.3 其它 API 修正

| 用途 | 错误写法 | 可用写法 |
|---|---|---|
| 读面积 | `GetFaceArea(name, fid)`（2 参） | `GetFaceArea(fid)`（**1 参**），fid 来自 `GetFaceIDs(name)` |
| 求解 | `oDesign.GetModule("AnalysisSetup").Solve(...)` | **`oDesign.Analyze("Setup1")`**；成功返回 None，不能用返回值判成败 |
| 剖分 | `MeshSetup.AssignSurfApproxOp`（2021.1 无此方法） | 只用 `AssignLengthOp` |
| 重命名 | 同名重命名 | 会报 `Invalid PropServer` 并把对象改成 `Name_8` 之类；**old==new 必须跳过** |
| 单位 | `SetModelUnits("Length:=", "mm")` | `"Units:=", "mm"` |
| 折线闭合 | N 顶点 + N−1 段 | N 顶点 + 1 复写点 + N 段 |

### 9.4 报告导出（2026-11-08 解决：唯一可用配方）

先说结论：`ReportSetup.CreateReport` 在批处理下**能用**，但只有下面这一种写法。
此前「144 种组合全失败」是因为三处参数都踩在坑上，缺一即 `call failed`：

```python
rep.CreateReport(
    "Tq",                                   # 报告名
    "Standard",                             # ← 坑1：必须是 "Standard"，不是 "Transient"
    "Rectangular Plot",
    "Setup1 : Transient",                   # 求解名 + " : " + 求解类型
    ["NAME:Context", "SimValueContext:=",    # ← 坑2：必须 NAME:Context 包一层
     [1, 0, 2, 0, False, False, -1, 1, 0, 1, 1, "", 0, 0]],
    ["Time:=", ["All"]],
    ["X Component:=", "Time",             # ← 坑3：X/Y 写在同一参，且不再有 expr:=" 前缀
     "Y Component:=", ["Moving1.Torque"]],
    [])                                     # 第 8 参给空 list

rep.ExportToFile("Tq", r"D:/ANSYS_Run/csv/tq_noload.csv")   # 失败时再试三参 (..., True)
```

| 参数 | 错误写法（必失败） | 正确写法 |
|---|---|---|
| reportTypeArg | `"Transient"` | `"Standard"` |
| simValueCtxtArg | `["Domain:=", "Sweep"]` | `["NAME:Context", "SimValueContext:=", [1,0,2,0,False,False,-1,1,0,1,1,"",0,0]]` |
| expressionsOfTracesArg | `[expr + ":=", ["None","None","None"]]` | `["X Component:=", "Time", "Y Component:=", [expr]]` |
| pointSetArg | `["Time:=", "0.02s"]` | `["Time:=", ["All"]]` |

配套两个坑：

1. **`CreateReport` 抛异常 ≠ 报告没建成。** 报告已存在时重复 Create 会抛，但同名报告可用，
   直接 `ExportToFile` 即可；因此代码里要「忽略 Create 异常、照常尝试导出」。
2. **`ExportToFile` 可能在数据缺失时只给警告不报错**，返回的 CSV 是空的。
   消息窗口出现 `Report BemfA has no data for export` 即属此类 ⇒ 导出后必须数行数校验
   （见 `maxwell/export_m4_csv.py::data_rows`）。

**电流型绕组没有 `*.Voltage` 观测**：`AssignWindingGroup(Type="Current")` 下不存在
`WindingA.Voltage`，导它必然得到 "no data"。空载反电势的正确取法是导磁链再求导：

```
FluxLinkage(WindingA) [Wb]  →  e(t) = − dλ(t)/dt
```

求解与导出已解耦：重导出用 `maxwell/export_m4_csv.py`，不必重跑 400+ s 的求解。

### 9.5 求解耗时基线

| 项 | 实测 |
|---|---|
| 4 步试算（0.2 ms） | 16.2 s |
| 全时长（0.02 s / 50 µs = 400 步） | **416.7 s** |
| 并行进程 | `solver2d.exe` 独立进程，CPU 累计 975 s；`ansysedt.exe` 此时近乎空闲 |
| 结果体积 | `.aedtresults` 约 23 MB（SaveFields = Every 2 Steps） |

### 9.6 匝数口径：`Conductor number` 不是线圈匝数（2026-11-08 查实）

这是 M4 首轮反电势只有解析值一半的**唯一**原因，磁路本身是准的。

`BoundarySetup.AssignCoil` 的 `"Conductor number:="` 是**单个槽边**的导体数。
一匝必然「进一个槽、出另一个槽」，所以：

```
一个绕齿线圈的匝数 = 槽边导体数
相 A = 槽{1+,2−} 绕齿 1  +  槽{7+,8−} 绕齿 7   ⇒ 2 个线圈串联
N_phase = 2 × Conductor number
```

12S8P 单层集中绕组的分配（槽距电角 = 360°×4/12 = 120°）：

| 相 | 槽（极性） | 线圈数 | 槽边导体 20 时 | 槽边导体 40 时 |
|---|---|---|---|---|
| A | 1+, 2−, 7+, 8− | 2 | 40 匝 | **80 匝** |
| B | 3+, 4−, 9+, 10− | 2 | 40 匝 | **80 匝** |
| C | 5+, 6−, 11+, 12− | 2 | 40 匝 | **80 匝** |

旧注释「4 线圈/相 ⇒ 80 匝/相」把**槽边数**当成了线圈数，实际 4 个槽 = 2 个线圈。
取 40 导体/槽边 ⇒ 80 匝/相，与设计 81 匝差 −1.2%。

**反推校验（判断磁路对不对的关键手法）**：用 FEA 的每匝磁链除以真实绕组因数，
再与解析 φ_pm 比，就能把「绕组口径错」和「磁路错」分开：

| 量 | 首轮 FEA（20 导体/槽边） | 解析 | 比 |
|---|---|---|---|
| λ_pp（相） | 0.2594 Wb | — | — |
| 每匝 λ_peak = 0.2594/2/40 | 3.24 mWb | — | — |
| 反推 φ_pole = 3.24 / 0.866 | **3.74 mWb** | 3.946 mWb | **0.95** ✅ |
| E_ph_rms = ωλ_peak/√2 | 59.3 V | 132.4 V | 0.45 ❌ |

磁路只差 5%，反电势差 55% ⇒ 差异全部来自匝数（40 vs 81 ≈ 0.49），
而不是磁钢、气隙或饱和。**先做这个比值，再决定要不要动几何。**

12S8P 的真实绕组因数 **kw = 0.866**（= kp 0.866 × kd 1.0），
而 `pmsm_config.py` 里用的是 **0.933**（那是 12S10P 的值）——这是解析链路的独立问题，
会在 M6 回填时一并标注，不影响 M4 的 Maxwell 结论。

### 9.7 「求解」与「导出」之间的两个陷阱（2026-11-08 实测）

**陷阱一：不要为了保险在 `EditSetup` 后重挂 Band。**
`EditSetup` 改 StopTime 时，**运动设置是保留的**，读回即可确认：

```
[20:00:38] OK   EditSetup full
[20:00:38] motion setups before full solve: ['MotionSetup1']
```

反倒是「先 `DeleteMotionSetup()` 再 `AssignBand()`」这个看似稳妥的动作会重建求解列表，
使随后的 `CreateReport(..., "Time:=", ["All"])` 绑到**残留的试算解**上 ——
明明 `full elapsed 401.6 s` 跑完了 400 步，导出的 csv 却只有 5 个点（0–200 µs）。
正确做法是 `ensure_band()`：读回 `GetMotionSetupNames()`，有就保留，没有才用变体链补挂。

**陷阱二：导出后必须数行数，别信「没有异常」。**
`ExportToFile` 在数据不匹配时**只给警告不给异常**，照样生成一个小文件。判据很简单：

| 文件 | 数据行 | 含义 |
|---|---|---|
| `tq_noload.csv` | ~150 B / 5 行 | **试算段**（0–200 µs），不可用 |
| `tq_noload.csv` | ~11.7 KB / **401 行** | 全时长解（0–20 ms / 50 µs），可用 |

误用试算段的典型后果：把 t=0.2 ms 的 tq=0.4036 N·m 当成「齿槽峰值」，
得出「齿槽 1.6%、与解析吻合」的错误结论（真实值 6.84 N·m / 27.4%，差 15 倍）。
`build_m4_solve.py` 与 `export_m4_csv.py` 都在导出后立刻把行数写进日志。

**顺带的排查手法**：拿两次只有匝数不同的运行对比，若 λ_pp 之比精确等于匝数之比
（本例 0.51871 / 0.25937 = 2.000），说明差异**纯粹来自匝数**，磁路/网格/材料都没动过；
反之若比值不是整数倍，才需要往几何或材料上查。


## 10. 早期「空载求解与导出」排查记录（2026-11-08，多数已被推翻）

> **⚠️ 本节前三条已被同日晚间复算推翻**，权威版本见上方 §9.2 / §9.4 / §9.6 / §9.7。
> 保留原文仅为追溯当时的排查路径，**不要照着做**。

- ~~**Band 必须是与转子/磁钢不重叠的薄环**：`R_in=45.85`、`R_out=46.1625 mm`。整圆盘会覆盖转子/PM，
  等效削弱永磁磁通，BEMF 掉到解析的 ~45%；挖掉转子/PM 的带孔环会被 Maxwell 拒绝。~~
  → **实建模型是整圆 Band `R=46.1625` 包住转子**（面积 6694.6598 = π·46.1625² 实测通过）。
  「BEMF 掉到 45%」的真因是匝数被算成一半，与 Band 无关。
- ~~**`AssignBand`**：键名 `"InitPos:="`（无空格）；写成 `"Init Pos:="` 会被当成平动，
  报 `For 2D XY translation problem, only X or Y axis could be used`。~~
  → 两种键名在 motion 清干净后**都能成功**；失败与键名无必然关系，稳妥做法是变体链逐个试（§9.2）。
- ~~**`EditSetup` 会丢掉 band 运动**：全时长求解前先 `DeleteMotionSetup` 再重新 `AssignBand`，
  否则全时长磁链恒定、EMF≈0。~~
  → **`EditSetup` 保留运动**（`motion setups before full solve: ['MotionSetup1']`）；
  多余的 `DeleteMotionSetup` 会让报告绑到残留试算解，导出只剩 5 行（§9.7 陷阱一）。
- **BEMF 提取**（此条仍然有效）：电流型绕组的 `WindingA.Voltage` 为空；用 `FluxLinkage(WindingA)`，
  或直接读原生 `.aedtresults/*.Data/WindingA_TrCrv.txt`（第 4 列磁链 Wb、第 5 列电压 V）。
- **`CreateReport`**：`(name, "Standard", "Rectangular Plot", solution,
  ["NAME:Context","SimValueContext:=",[1,0,2,0,false,false,-1,1,0,1,1,"",0,0]],
  ["Time:=",["All"]], ["X Component:=","Time","Y Component:=",[expr]], [])`。
  `ExportToFile` 可能静默不写，必须检查文件存在与大小。
- **单位陷阱**：`Time [us]`、`Torque [mNewtonMeter]`；换算成 s / N·m。
- **结果**：相 BEMF 峰值 ≈157 V（相 RMS ≈111 V，解析 132.4 V，−16%）；齿槽峰值 0.404 N·m
  = 1.6% 额定（解析 0.454 N·m / 1.8%，吻合）。


## 11. 负载工况（M5，2026-11-09 实测）

### 11.1 「改已求解工程的绕组电流」是死路——必须重建

想省 7 min 的建模时间，天然会想到「打开 M4 的 `M5_25Nm.aedt`，把 `Current` 从 0A 改成
正弦，再 `Analyze`」。**这条路的每个 API 调用都成功，但结果不可用**，实测链路：

| 步骤 | 调用结果 | 真实状态 |
|---|---|---|
| `EditWindingGroup("WindingA", [...Current:="...sin(2*pi*100*Time)"...])` | 不抛异常 | 电流确实改上了（原生 TrCrv 第 1 列立刻变 −12.1128 A） |
| 消息窗口 | `Solutions have been invalidated. Undo to recover.` | 设计进入「解已失效」状态 |
| `EditSetup` + `Analyze` | `Normal completion`，304.1 s | 求解器真跑了 |
| `.aedtresults` | `DV42_SOL41_V111.Data/WindingA_TrCrv.txt` 只有 **10 步** | **解没落盘**（应是 400 步） |
| `CreateReport` | **成功**（`GetAllReportNames()` 里能看到新名字） | 报告建出来了 |
| `ExportToFile` | 不抛异常，CSV 只有表头（1 行）；`WindingX.Current` 直接不生成文件 | **报表无数据点** |

对照实验（同一台机、同一份导出代码、只换工程）：

```
M5_25Nm.aedt（未编辑，400 步空载解）  ->  CreateReport OK, ExportToFile 401 行
M5_load_25Nm.aedt（编辑过绕组电流）    ->  CreateReport OK, ExportToFile 1 行
```

⇒ 导出通道没问题，是**工程状态**问题。`Analyze` 在「解已失效」的设计上会跑，
但新解不登记为该设计的当前解，后处理拿不到时间轴。

**正确做法**：负载工况从头建一个新设计（`MAXWELL_CASE=load` 走同一条 build 代码路径），
不触碰任何已求解对象，一次跑通（本日实测：试算 24 s 得 21 行、全时长 300 s 得 401 行）。

### 11.2 三个新增 API 事实

| 事实 | 细节 |
|---|---|
| `oDesign.Analyze()` 成功时**返回 None** | 用 `if analyze(...) is None:` 判失败会把成功当失败（首轮因此空转 2 min 并放弃）。判据只能是「导出数据行数」 |
| 绕组电流表达式的时间变量是 `Time`（**大写**、单位**秒**） | `Current:="−13.9866*sin(2*pi*100*Time+2.094395)"`；原生 TrCrv 回读 −12.1128 A = −13.9866·sin120°，逐位吻合 |
| 试算必须存场 | `SaveFieldsType="None"` 时 `Moving1.Torque` / `FluxLinkage` 报表都导不出数据 |

### 11.3 相位与符号：电流要和 BEMF **反相**才对

对 M4 空载磁链做最小二乘基波拟合（第二电周期 400 点）：

```
lambda_A = 0.26610*cos(wt + 120.005 deg)     amp 0.26610 Wb
lambda_B = 0.26612*cos(wt - 119.998 deg)
lambda_C = 0.26611*cos(wt +   0.013 deg)
```

几何自洽：t=0 时 N 极轴在 0°、相 A 线圈轴 15° 机械 = 60° 电角，cos60°=0.5，
λ_A(0) 应为 −0.133 Wb（实测 −0.1297，差漏磁）。

符号推导（系统的功率平衡，无歧义）：

```
T_em * w_m = avg(i * dlambda/dt) = - avg(i * e),      e = -dlambda/dt
⇒ 正转矩要求 i 与 e 反相
```

若写成与 e 同相，会得到 −23 N·m（发电机/制动）。脚本用 `MAXWELL_SIGN` 控制，
并用 1 ms 试算的转矩均值判号（|T| 与齿槽 3.4 N·m 差一个数量级，判号无歧义）。

**旁证**：t=50 µs 时 `i_A=−11.887 A`、`v_A=−116.8 V`，三相 Σv·i ≈ 4.2 kW > 0，
即绕组从电源吸收功率 ⇒ 电动，与转矩为正一致。

### 11.4 原生 `WindingX_TrCrv.txt` 的列含义（电流型绕组）

```
WindingA
  5 5              <- 5 列 x 5 行数据块头
  0                <- 时间 [s]
  -12.1128  0  0  -0.236714  0        <- i[A], 0, 0, lambda[Wb], v[V]
```

第 1 列电流、第 4 列磁链、第 5 列电压（= dλ/dt，**不含** R·i）。
这条通道在报表不可用时可作兜底（转矩无对应 TrCrv，只能靠报表）。

## 12. 叠长 `ModelDepth`（G3，2026-11-11 实测）

### 12.1 默认深度会静默吃掉 160 倍

Maxwell 2D 的 `DesignSettingsData` 里有一个 `ModelDepth`，**默认 1 mm**。
不写它，求解照跑、曲线照出、报告照导，但转矩 / 反电势 / 铁耗 / 铜耗全部按 1 mm 厚度算，
物理量整体缩小约 160 倍（本机型叠长 160 mm）。这是最难查的一类错：
**模型自洽、单位干净、量级离谱**。

正确写法（与 `SetDesignSettings` 的其它键同在一个字典里）：

```python
oDesign.SetDesignSettings(
    ["NAME:DesignSettingsData",
     "ModelDepth:=", "160mm",
     "PreserveTransientSolution:=", False,
     "ComputeTransientInductance:=", True])
```

单位是字符串 `"160mm"`，不是裸数字、也不是 `160`（裸数字会按工程单位 mm 解析，
但跨脚本容易与 `SetModelUnits` 的 `"Units:="` / `"Length:="` 混淆，统一带单位更稳）。

### 12.2 没有读接口：只能解析 `.aedt`

`dir(oDesign)` 共 **90** 个成员，与深度相关的**只有 `SetDesignSettings`**：

| 尝试 | 结果 |
|---|---|
| `oDesign.GetDesignSettings()` | `AttributeError: 'ADispatchWrapper' object has no attribute ...` |
| `oDesign.GetModelDepth()` | 同上 |
| `oDesign.getModelDepth()` | 同上（pyaedt 有这个，裸 COM 没有） |

所以核对只能**存盘后读文件**：

```
$begin 'Maxwell2DModel'
    ...
    ModelDepth='160mm'
```

（`debug/aedt_parser.py` 就是干这个的。）别把"读不出来"当成"写失败"——
2026-11-11 首轮脚本就是这么误判的，白跑一轮。

### 12.3 不写就查不到：默认值没有留痕

`M1_min.aedt`（从未设过深度）里搜不到任何 `ModelDepth=` 字样。也就是说：

- 事后想从工程文件反查"当时用了多深"——**做不到**；
- 只有显式写入才留痕，所以注入不是"补个参数"，而是"让物理量有据可查"。

### 12.4 判据：两个工程必须给出不同值

单看一个工程等于自证。有效判据是：同一段代码写 `160mm` 存一个工程、写 `180mm` 存另一个，
两个文件里的 `ModelDepth` **必须是各自的值**（实测 `'160mm'` / `'180mm'`）。
这能一次性排除"参数被静默忽略、实际用的是默认值"这种最坏情况。

## 13. 模板生成脚本的 8 处 API 陷阱（G3b，2026-11-12 实测）

`scripts/main.py` 的 7 段模板是"看起来像 Maxwell 脚本"的文本，其中 8 处 API 用法
在 AEDT 2021.1 批处理（`-RunScriptAndExit`）下必然失败。它们是 M2/M4 阶段用手写脚本
逐条试出来的，一直没回灌模板，导致 `gen_maxwell_model.py` 的重生成产物不可解。
本节按真机报错顺序记录，**报错原文优先于任何文档**。

### 13.1 `SetModelUnits` 的键是 `Units`，不是 `Length`

```python
oEditor.SetModelUnits(["NAME:UnitsSettings", "Units:=", "mm"])   # ✅
oEditor.SetModelUnits(["NAME:UnitsSettings", "Length:=", "mm"])  # ❌ 未知键
```

### 13.2 `DuplicateAroundAxis` 是 3 参接口

```
DuplicateAroundAxis expects at least 3 arguments
```

第 3 个参数是 `["NAME:Options", "DuplicateAssignments:=", False]`。
缺它时克隆**不执行**，且报错发生在建完第一个槽之后，容易误以为是槽轮廓有问题。

### 13.3 克隆体实名是 `Slot_1_1..Slot_1_{N-1}`

`DuplicateAroundAxis` 给克隆体命名 = 原对象名 + `_` + 序号，**不是** `Slot_2..Slot_N`。
按后者去 `Subtract` 会报 Object not found，槽一个都减不掉 —— 但脚本会继续往下跑，
最后得到一个"没有槽的实心定子环"，面积校验才会暴露。

生成期用运行期表达式拼名（不要在 Python 端展开成字面量，槽数一变就错）：

```python
slot_names = ["Slot_1"] + ["Slot_1_" + str(i) for i in range(1, 12)]
oEditor.Subtract(
    ["NAME:Selections", "Blank Parts:=", "StatorOuter",
     "Tool Parts:=", ", ".join(slot_names)], ...)
```

### 13.4 `CreatePolyline` 只吃 2 个位置参数

点集 `PolylinePoints` 与段集 `PolylineSegments` 必须**嵌在** `PolylineParameters`
字典内部，不能作为第 2/3 个并列实参：

```python
oEditor.CreatePolyline(
    ["NAME:PolylineParameters", "IsPolylineCovered:=", True, "IsPolylineClosed:=", True,
     ["NAME:PolylinePoints", ["NAME:PLPoint", ...], ...],
     ["NAME:PolylineSegments", ["NAME:PLSegment", ...], ...]],
    ["NAME:Attributes", "Name:=", "Slot_1", ...])
```

并列写法不会立刻报错（AEDT 把它当成"多余的实参"忽略或错位），失败的形态是
**槽轮廓缺段**或 `CreatePolyline` 抛 `expects 2 arguments`。

### 13.5 `AssignCoilGroup` 在 2021.1 批处理下不可用

```
AssignCoilGroup(Structured Array nameArg, Structured Array dataArg)
    expects at least 2 arguments. 1 arguments provided
```

COM 签名是 `(nameArg, dataArg)`，而模板/历史生成物一直按单数组调用。
**结论：绕组不要走"组 + `AddWindingCoils`"两级结构**，直接一个槽边一个 `AssignCoil`，
用 `Winding:="WindingX"` 挂到相绕组上（M4/M5 跑出 401 点解时用的就是这条）：

```python
oBnd.AssignWindingGroup(["NAME:WindingA", "Type:=", "Current", "IsSolid:=", False,
                         "Current:=", "0A", "Resistance:=", "0.1ohm",
                         "Inductance:=", "0.001H", "Voltage:=", "0V",
                         "ParallelBranchesNum:=", "1"])
oBnd.AssignCoil(["NAME:A_1", "Objects:=", ["Coil_1"],
                 "Conductor number:=", "40", "PolarityType:=", "Positive",
                 "Winding:=", "WindingA"])
```

`Conductor number` 是**单槽边**导体数，不是线圈匝数（此坑 2026-11-09 已踩过一次）。

### 13.6 `AssignVectorPotential` 只吃 1D 实体

```
Boundary 'VectorPotential1' can only be assigned on 1D entities.
```

传 `"Objects:=", ["Region"]`（一张 sheet）无效，必须给边号，而边号只能运行期取：

```python
edges = [int(e) for e in oEditor.GetEdgeIDsFromObject("Region")]
oBnd.AssignVectorPotential(["NAME:VectorPotential1", "Edges:=", edges,
                            "Value:=", "0", "CoordinateSystem:=", ""])
```

Region 是整圆 sheet，唯一一条边就是外圆；因此这条边界必须在 Region 还是"素圆"
时赋值（`m4_build_solve.py` 的顺序就是先赋边界、再减定转子）。

### 13.7 `AssignBand`：键名 `Init Pos`（带空格）+ 可选键给全

```
For 2D XY translation problem, only X or Y axis could be used
```

出现这句说明 band 被判成了**平动**。实测通过（`m4_build_solve_progress.log`：
`OK AssignBand A Init Pos`，两轮）的写法是：`"Init Pos:="`（带空格）**并给全**
`Coordinate System` / `HasRotateLimit` / `NonCylindrical` /
`Consider Mechanical Transient`。存盘后可从 `.aedt` 复核：

```
$begin 'MotionSetup1'
    MotionType='Band'
    'Move Type'='Rotate'
    Axis='Z'
    InitPos='0deg'
    'Angular Velocity'='1500rpm'
$end 'MotionSetup1'
```

注意文件里键被归一化成 `InitPos`（无空格），**别拿文件里的写法反推脚本该怎么写**。

### 13.8 2021.1 没有 `AssignSurfApproxOp`

气隙网格只能用 `AssignLengthOp`（`"MaxLength:=", "0.5mm"`）控 Band 内最大边长，
不要照抄 `CurvedSurfaceApproxChoice` / `SurfDev` / `NormalDev` 那一套。

### 13.9 一键自检：`gen_maxwell_model.py --check`

```bash
python projects/25Nm_PMSM/gen_maxwell_model.py --check   # 无漂移 rc=0，有漂移 rc=1 并列出文件
```

`tests/test_gen_maxwell_model.py` 把「模板输出 == 仓库生成物」钉成 pytest 用例：
改模板不重生成、或手改生成物，都会红灯。这是"重生成入口可信"的可执行定义。

### 13.10 本节的真机证据

| 轮次 | 修复项 | 结果 |
|---|---|---|
| 1 | 几何 4 处（13.1–13.4） | `Sheets=24`、12 个 `Coil_*` 都建出来了；卡在 `AssignCoilGroup` |
| 2 | + 绕组（13.5） | 绕组通过；卡在 `AssignVectorPotential` |
| 3 | + 边界/网格（13.6–13.8） | **`BODY_OK`**，7 段全部跑完、rc=0 |

第 3 轮产物 `D:\ANSYS_Run\G3b_regen3.aedt`（288,557 B）文本核验：
`Conductor number'='40'` × **12**、`VectorPotential1` × 2、`MotionSetup1`（`Move Type='Rotate'`）、
`Setup1` × 8、`ModelDepth='160mm'` × 1、`Sheets=24`、`Solids=0`。

### 13.11 机械瞬态：`Consider Mechanical Transient=true` 的 5 个键（2026-11-24 实测）

**权威来源**：本机 `D:\Program Files\AnsysEM\AnsysEM21.1\Win64\Help\Maxwell\MaxwellScriptingGuide.pdf`
P758–760「MotionSetupScriptCommands」。可直接复现：

```python
from pypdf import PdfReader
r = PdfReader(r"D:/Program Files/AnsysEM/AnsysEM21.1/Win64/Help/Maxwell/MaxwellScriptingGuide.pdf")
print(r.pages[759].extract_text())      # Rotate + 机械瞬态完整示例
```

官方示例（Rotate 旋转 + 机械瞬态）的键**平铺**在 Band 数组里，不嵌套：

```python
oModule.AssignBand([
    "NAME:Band", "Move Type:=", "Rotate", "Coordinate System:=", "Global",
    "Axis:=", "Z", "Is Positive:=", True, "InitPos:=", "0deg",
    "HasRotateLimit:=", False, "NonCylindrical:=", False,
    "Consider Mechanical Transient:=", True,
    "Angular Velocity:=", "0deg_per_sec",   # ← 机械瞬态下它是**初始**转速，单位 deg_per_sec
    "Moment of Inertia:=", "1",             # ← 纯数字，不写单位
    "Damping:=", "0",
    "Load Torque:=", "0NewtonMeter",
    "Objects:=", ["band"]])
```

三个反直觉点：

1. **`Moment of Inertia` 不带单位**。写 `"0.0092kg*m^2"` 不会报错但语义未定义；官方示例是
   `"1"`、官方 .aedt 存的是 `'Moment of Inertia'='0.0024'`（纯数字，按 SI 解释）。
2. **`Angular Velocity` 语义翻转**。稳态模式下它是"恒转速"（`"1500rpm"`）；机械瞬态模式下
   它是 t=0 的初速，单位习惯写 `deg_per_sec`（`"0deg_per_sec"` = 静止起动）。
3. **它改变的是"转速从哪来"**。`False` 时求解器把 ω 当常数，从不积分 `J·dω/dt = T_em − T_load`，
   所以 t=0 第一点就是稳态转矩（IPM 实测 `tq_load.csv` 首行 26.58 N·m，整条曲线无起动段）；
   `True` 时才真正解机械方程，才画得出从零爬升。**这两条曲线的判据不能混用**。

#### 改已有 motion setup：`EditMotionSetup`，别用 Delete + Assign

```python
oModule.EditMotionSetup("MotionSetup1", ["NAME:Data", "Move Type:=", "Rotate", ...])
```

`EditMotionSetup(SetupName, BandDataArray)` 是官方文档 P760 给出的编辑入口，数组首元素是
`"NAME:Data"`（不是 `"NAME:Band"`），且多一个 `"PostProcessing Coordinate System:="`。

**为什么不用「先 Delete 再 Assign」**：`AssignBand` 对同一个 band 重复调用会直接失败——

```
Already has motion setup with same band assignment.
```

而 `DeleteMotionSetup` 的签名要求 **Structured Array**，传字符串会失败：

```
DeleteMotionSetup(Structured Array namesArg)(BandData) - call failed
```

即便删成功了，§14 的教训还在：多余的 `DeleteMotionSetup` 会重建求解列表，让
`CreateReport(... "Time:=", ["All"])` 绑到残留试算解，导出只剩 5 行。**新建工程一次写对**是唯一干净路径。

#### 两条死路（省下次的探索时间）

| 尝试 | 结果 | 原因 |
|---|---|---|
| `oDesign.ChangeProperty(... "ModelSetup", PropServers="MotionSetup1"/"BandData" ...)` | `Invalid PropServer 'MotionSetup1'` / `'BandData'` | Motion 不在这两个属性 tab 下；`GetPropertyValue` 真实签名是 `(tabArg, serverArg, propArg)` 三参，说明它是三层结构，靠猜路径不划算 |
| 在裸 `NewProject` + 单个圆上验证 `AssignBand` | 连 `False + 1500rpm`（仓库已验证写法）都失败 | band 需要完整建模上下文（Region / ModelDepth / 求解类型设置）；**最小工程法在这里不成立**，必须用真实几何验 |

#### 唯一可靠的验证方式：存盘后从 `.aedt` 二进制直搜

`.aedt` 是 OLE 复合文档，但运动设置块是**明文**（`tr -c '[:print:]\n' '\n'` 或 `grep -a` 可读）。
`GetPropertyValue` 在 2021.1 上对 Motion 不可用，所以判据只能是文件本身：

```bash
grep -a -o "Consider Mechanical Transient'=true"  IPM_8p48s_M4_start.aedt | wc -l   # 期望 1
grep -a -o "Moment of Inertia'='0.0092'"          IPM_8p48s_M4_start.aedt | wc -l   # 期望 1
```

2026-11-24 实测 M4 产物 `IPM_8p48s_M4_start.aedt` 的 `MotionSetup1` 块：

```
$begin 'MotionSetup1'
ID=0
MotionType='Band'
'Move Type'='Rotate'
'Coordinate System'=1
Axis='Z'
'Is Positive'=true
InitPos='0deg'
HasRotateLimit=false
NonCylindrical=false
'Consider Mechanical Transient'=true
'Angular Velocity'='0deg_per_sec'
'Moment of Inertia'='0.0092'
Damping='0'
'Load Torque'='0NewtonMeter'
Objects(2622)
$end 'MotionSetup1'
```

注意 `'Init Pos'` 被归一化成 `InitPos`、`'Load Torque'` 保留引号而 `Damping` 没有——
**文件里的写法不能反推脚本该怎么写**（§13.7 的老坑，这里再验证一次）。

#### 机械瞬态下的求解开销与配平

`SaveFieldsType="None"`（P641 确认合法）能让 M4 在同样的 400 步规模下抵消
band remesh + 运动方程积分的额外开销——M4 只取转矩/转速曲线，不需要每步场快照。
稳态工况（M1'–M3'）必须保留 `"Every N Steps"`，M2' 的 Bg 场探针依赖它。

实测对比：稳态 401 点 `ANALYZE_OK 723.3 s`（M3' cps10）；机械瞬态 401 点
`1100 s` 量级（M4，含 remesh + 运动积分），约 1.5×。**"点数相同"不等于"时间相同"**，
报价时要按 1.5× 估。

#### 机械瞬态能跑通 ≠ 转子能起动（两条死路，2026-11-24 真机）

这是本节最贵的教训：`Consider Mechanical Transient=true` 只解决"转速从哪来"，
**不解决"转子能不能被驱动起来"**。同一个 M4 工程，两种激励：

| 激励 | 实测 | 死因 |
|---|---|---|
| 固定 100 Hz 三相正弦（开环） | `speed.csv` 峰值 59.3 rpm @122.5 ms、末段 −8.1 rpm；转矩 +33.84/−33.88 N·m 正负交替、末段均值 0.381 N·m；`position.csv` 停在 358.72° 抖动 | **PMSM 没有阻尼绕组**。定子磁场以 1500 rpm 旋转，静止转子只能被正负交替的转矩原地拉扯，平均转矩≈0。异步机能自起动靠鼠笼，PMSM 必须变频器爬坡 / 阻尼笼 / 编码器闭环 |
| 位置反馈 `−Imax·sin(p·Moving1.Position·pi/180+φ)` | 转矩仅 **55 µN·m**（单位自动降到 µN·m）、`position.csv` 末值 0.00029° | **`Moving1.Position` 在 winding 电流表达式里不被实时求值**，当成常量 0 ⇒ 三相退化为固定直流 ⇒ 合成磁动势静止。这条路在 2021.1 上不可用 |
| 变频起动 `f(t)=f0+k·min(t,T)`、`θ(t)=2π[f0·t+k·min(t,T)²/2]` | 40 ms 验证：转速 0→490.6 rpm，理论同步速 520 rpm | **可行**。纯时间函数、不依赖反馈；`min()` 在表达式引擎里可用，可用于"爬到目标频率后封顶" |

**判据教训**：只导 `Moving1.Torque` 会看不出上面两种失败——转矩在 ±33 N·m 之间摆也能
画得像"起动曲线"。**必须同时导 `Moving1.Speed`**：它是"转子到底动没动"的唯一硬证据。

#### 两个计数器：极对数 vs 极数

闭环表达式里 `sin(p·θ_m)` 的 p 是**极对数**（8 极 → 4），写 `cfg.poles` 直接进表达式会让
电角翻倍、驱动频率错一倍。这类错误不会报错，只会让曲线"看起来怪"，所以生成后必须
`grep` 一次表达式本身（M4 现场就是这么抓到的）。

## 14. 模板路径「能建 ≠ 能解」的 9 处缺陷与等价性证明（G4，2026-11-13 实测）

§13 让模板脚本"不报错地把 24 个图元建出来"，但**建出来并不等于能解**，更不等于解的数对。
本节记录把 m4 手写工程的"可解前提"回灌模板时抓出的 9 处缺陷，以及一次真机 401 点解
对"两条路径等价"的证明。

### 14.1 三类缺陷（按发现难度从易到难）

| 类 | 缺陷 | 症状 | 判据 |
|---|---|---|---|
| 几何 | 磁钢是**平板弦**（XStart=45.825，宽 1.95 ⇒ 径向 45.825..47.775） | 插入定子铁芯 1.275 mm，`StatorOuter and PM_x intersect` | 磁钢任一点半径 > 定子内径 |
| 几何 | 线圈是 `13.2 × 5.7` 矩形放在槽中线 | r=49.65 处槽仅 3.2 mm 宽，两侧穿出槽壁 | 线圈顶点是否在槽多边形内（**槽肩是凹角，不能用凸多边形判据**） |
| 几何 | 转子盘半径 = 磁钢外半径 | 转子自己顶到定子内径 | `r_rotor < r_pm_out`，且 `= r_pm_in + 0.03` |
| 几何 | 槽口第一边与内孔圆弧严格相切 | `Non-manifold vertices found for "StatorOuter"` | 槽口 `x0 = r_bore - 0.2` |
| 几何 | `Region` 从未参与布尔 | 与定子/线圈/Band 全域重叠，网格重复计面积（**不报错**） | 面积守恒：`Region + 定子 + 12 线圈 + Band = π·R_region²` |
| 材料 | 定转子建造成 `vacuum` | 磁路磁阻全落在空气上，BEMF 掉到零头（**不报错**） | `.aedt` 里出现 `MaterialValue='M270_35A'` |
| 边界 | `VectorPotential=0` 写在 Region 切孔**之后** | 边集含外圆 + 所有孔边，AZ=0 落到材料界面 ⇒ 磁通被短路（**不报错**） | `AssignVectorPotential` 的位置必须早于第一次 `Subtract` |
| 求解 | 存场 `N=1` | 401 次场存盘，磁盘与耗时翻倍（不影响曲线） | 与 m4 全时长口径 `N=2` 对齐 |
| 建模 | 生成物 `"Tool Parts:=", PM_1, PM_2, ...` 引号丢失 | 运行时 `NameError`；`py_compile` **发现不了** | 生成物必须"编译 + 真机跑"双检 |

### 14.2 关键顺序：边界必须早于布尔

```python
# geometry.py —— 正确顺序
oEditor.CreateCircle([... "Name:=", "Region" ...])       # 整圆，只有 1 条边
oDesign.GetModule("BoundarySetup").AssignVectorPotential(
    ["NAME:VectorPotential1", "Edges:=", [int(e) for e in oEditor.GetEdgeIDsFromObject("Region")], ...])
oEditor.CreateCircle([... "StatorOuter" ...])            # 之后才开始切
oEditor.Subtract(...)                                    # Region / 定子 / 转子 / 线圈 / Band
```

写在 `boundary.py`（几何之后）时 `GetEdgeIDsFromObject("Region")` 返回的是
**外圆 + 所有孔边**，`AZ=0` 就把每个材料界面钉成零磁位。求解器不报错，
只是 BEMF/转矩变小。这类"顺序敏感"的缺陷**无法**用参数级测试发现，
只能靠与已知正确结果的数值比对。

### 14.3 等价性证明（真机，rc=0，`ANALYZE_OK 437.1s`）

| 量 | 手写路径 `M5_25Nm.aedt` | 模板路径 `T4_tpl_noload.aedt` | 偏差 |
|---|---|---|---|
| BEMF 相 RMS | 118.8832 V | **118.9077 V** | +0.02% |
| 齿槽峰峰值 | 6.84307 N·m | **6.8181 N·m** | −0.37% |
| 磁链峰峰（A/B/C） | — | 0.518813 / 0.518829 / 0.518833 Wb | 不平衡 0.004% |
| 采样点 | 401 | 401 | — |

面积核验（模板路径，`.aedt` 存盘后 `GetFaceIDs`+`GetFaceArea`）：
`Region 11,053.35`（2 faces，已切孔）= `π·95² − 9,645.38(定子) − 12×79.957(线圈) − 6,694.66(Band)`；
`PM_1 59.751` 对解析扇区 59.79；`Coil_1 79.957` 对 `0.88²×103.25 = 79.95`。

**结论**：模板路径与手写路径在空载工况下等价，此后几何试验只走生成器，不再维护第二套手写模型。

### 14.4 一条副产品结论

手写路径的线圈中心取 `(46.5+64.5)/2 = 55.5`，模板按顶点均值取 53.6（整体偏内 1.9 mm），
但 BEMF 只差 0.02% ⇒ **空载 BEMF 由匝数与主磁通决定，对线圈径向位置不敏感**；
线圈位置影响的是槽漏抗与铜耗分布，不是磁链。这也解释了 M2 阶段"线圈穿出槽壁"
为何没在 BEMF 上暴露，只暴露在 intersect 报错上。

## 15. 斜槽与转子初始角（G7，2026-11-15 实测）

### 15.1 `AssignBand` 的 `Init Pos` **不**旋转几何

多切片法需要「同一模型、不同转子初始角」。直觉做法是改 `AssignBand` 的初始位置：

```python
oDesign.GetModule("ModelSetup").AssignBand(
    ["NAME:BandData", "Move Type:=", "Rotate", ..., "Init Pos:=", "7.5deg", ...])
```

实测（`T4_tpl_s075.aedt`，`ANALYZE_OK 725.6s`，401 点）：

| 对照 | 结果 |
|---|---|
| 齿槽峰峰值 | 0.88011 N·m（基线 0.88011，**完全相同**） |
| 逐点最大差 | **3e-5 N·m**（数值噪声量级） |
| 互相关最佳滞后 | **0 步**（0 ms / 0°） |

⇒ 2021.1 的 `Init Pos` 只影响运动参考/机械瞬态，**不改 t=0 的场与网格**。
判据：改完参数后转矩波形必须**不是**逐点相同；相同即参数没进模型，
且求解器不会给任何警告。模板里 `Init Pos` 因此固定 `"0deg"`。

### 15.2 正确做法：在几何生成处旋转磁钢扇区

本机型的转子满足三个条件，使「只转磁钢」等价于「转整个转子」：

| 对象 | 性质 | 结论 |
|---|---|---|
| `RotorOuter` | 轴对称环带（面积 = π(45.825²−20²) = 5341.1 mm²） | 转不转都一样 |
| `Band` / `Region` | 整圆 | 同上 |
| `PM_1..8` | 材料 `Cylindrical` + `DirComp1=±1` ⇒ 绕**全局 Z** 的径向磁化 | 绕该轴旋转是**不变量**，转几何不必改材料 |
| 槽/绕组 | 在定子上 | 不动 |

实现：`angle = i * pm_pitch + rotor_init_deg`（`_gen_geometry` 的 `_ang_off`），
并把 guard 从 `if angle > 0:` 改成 `if abs(angle) > 1e-9:`，否则 `i=0` 的
那块磁钢在负偏置下会被跳过。

**几何证据**（`.aedt` 几何块加密，只能靠 API 读回）：`GetFaceIDs` + `GetFaceCenter`
写在求解驱动里，`Init Pos` 无效那次与偏置生效那次的形心：

| 偏置 | `PM_1` 形心 (mm) | 半径 / 角度 |
|---|---|---|
| 0°（基线） | 未单独测（未加 dump）；由 2.5° 反算半径 **43.986** | 43.986 / 0° |
| 2.5° | **(43.9447, 1.9187)** | 43.986 / **2.5°** |
| 7.5° | **(43.6102, 5.7414)** | 43.986 / **7.5°** |
| 12.5° | 见 `tpl_app_s125.log` | 43.986 / **12.5°** |

旁证：三次切片的齿槽波形与基线逐点最大差 **0.42–0.64 N·m**（同一设计、仅转子角不同），
而 `Init Pos` 那次的差是 **3e-5 N·m** —— 差三个数量级。

### 15.3 2D 多切片后处理的两个数值陷阱

在 401 点波形上做「按 Δ_j 平移再平均」时，两个静默错误都会把结论放大到好看的方向：

1. **不能用线性插值**。齿槽主频是 **600 Hz**（`LCM(12,8)=24` 次/转 × 25 Hz，
   周期 **1.667 ms**，不是 15° 对应的 5 ms），50 µs 采样只有 33 点/周期且带尖峰。
   线性插值重采样的最大误差 **7.7e-2 N·m ≈ 峰峰值的 9%**，恒等校验（skew=0
   应逐位复现基线）当场差 **4.67%**。正解：取一个电周期（200 点）的 DFT，
   在谐波域乘平移因子（带限精确）。
2. **单周期不能含重复端点**。写成 N+1 点（首尾同相）会让 a5 从 28.30 漂到
   31.27 V、THD 从 **11.180% 漂到 12.422%**（+1.24 pt）。真值在 P1/P2 两个周期、
   任意起点上都稳定（相 a5 = 16.338 V、THD = 11.179%）。
3. **双边谱按 `h/T` 乘相位会错**。`h > N/2` 的系数是**负频**，频率应为 `(h−N)/T`；
   直接按 `h/T` 处理使负频半边走错相位，基波掉到 **47.6%**（BEMF 120.56 → 57.43 V）。
   正解：只存单边谱 `h=0..N/2`，重构用 `c0 + 2ReΣ + Nyquist`。

### 15.4 斜槽**不能**作用在转矩波形上

`T_load(t)` 的时间依赖同时来自「转子角度」与「电流相位」。直接对转矩做时间平移
等于把两者一起移相（**重复移相**），于是得到「平均转矩与斜槽无关」的假不变量
（首版三个斜槽水平的 `T_avg` 都是 22.6296 N·m，ripple 全变 0.01%）。

线性模型（`M270_35A` 现为线性 μ=1000）下的正确合成：

```
T(t) = T_cog(θ) − (1/ω)·Σ_ph e_ph(θ)·i_ph(t)
```

斜槽只作用在「由转子角度决定」的 `e_ph(θ)` 与 `T_cog(θ)` 上，电流保持不移相。
口径自检（skew=0，对 FEA 负载转矩）：均值差 **−0.02%**、峰峰差 **−0.11%**。

若驱动器沿用未斜槽的换相角，还会额外损失 `cos(γ_e/2)`：γ=0.5 槽距
（60° 电角）时 0.866，`T_avg` 从 21.61 掉到 18.71 N·m（−13.4%）。
这是「没重新标定」的代价，不是斜槽本身的代价 —— 报告里必须分开写。

### 15.5 取任意点场值：**别建几何，用 Fields Calculator**（G4-B，2026-11-19）

要拿气隙/齿/轭的磁密，直觉做法是"建一条探针线 + 建 Fields 报告"。在 21.1 批处理下
这条路**全灭**，且灭得很隐蔽：报告不抛异常，导出文件只有表头（`Distance=1, Mag_B` 空）。

#### 为什么全灭

1. **Fields 报告对 polyline 不绑定 Context**。试过 6 种 `CreateReport("Standard", ...)`
   写法（`Context:=", "PROBE_GAP"`、`Polyline`、`SimValueContext` 第 12 位塞线名、
   Domain 组合、Data Table、后补 `AddTraces`），**全部**导出 1 行空表。
   `CreateReport` 的报错倒是暴露了真实参数名：`simValueCtxtArg` / `pointSetArg` /
   `expressionsOfTrace` —— 但按它改名也还是空。
2. **求解后新建任何几何都会作废解**。加一条 Non-Model 线（甚至是 Model 线）之后，
   同一个报告的 `rows` 从 401 变 −1，`Solutions have been invalidated` 直接出现在日志里。
   实测指纹（`g4b_test6.log`）：`TORQUE pre rows=401` → `MODEL_LINE_OK` → `TORQUE post rows=-1`。
3. **`SaveFieldsType` 的键名是个坑**。生成器写 `"N:=", "2"`，21.1 静默忽略，落盘是
   `'N Steps'='0'`，即**只存末时刻**。所以想采样 `0.0105s` 一定失败，只有 `0.02s` 有场。
   正确键名没测出来：**已求解的工程上 `InsertSetup` 对所有数组都 raise**
   （连历史上能用的旧数组也 raise），只能在重解前设置。见 `PROBLEM_LEDGER` P17。

#### 能用的写法

不建任何几何，直接用 `FieldsReporter` 按坐标逐点求值：

```python
oF = oDesign.GetModule("FieldsReporter")
oF.EnterQty("B")
oF.CalcOp("Mag")                      # 或 "ScalarX" / "ScalarY"
oF.ExportToFile(out_csv, pts_txt,     # 5 个参数，不是 4 个
                "Setup1 : Transient",
                ["Time:=", "0.02s"],
                1)                    # 1 = 用点文件的坐标
```

`pts_txt` 每行 `x y z`，**单位必须是米**：

```
0.0461625  0.0  0.0        ← r=46.1625 mm 的 0° 点
```

写成 `46.1625` 不会报错，会得到一列 `Nan`。这个坑在 `g4b_test10.log` 里第一次踩到
（r=67 mm 全表 NaN），改成米后同一半径返回 0.08–0.30 T，物理合理。

#### 只要末时刻够不够？

G4-B 的结论是**够**，前提是把相位算清楚：`t = 0.02 s` 是两个电周期末，转子机械角 0°，
8 极磁钢中心在 0°/45°/90°、12 槽中心在 0°/30°/60° ⇒ **15°/45° 的齿正对极轴**，
正是齿磁密最大相位；同快照的 22.5°（极间）/31.5°（轭部）覆盖其余两个最大值。
不够的是"全时程扫描"——那需要 `N Steps > 0` 的多快照存场，见 P17。

#### 顺手记一个反例

`g4b_solve2.py`（解前建 Model 线、`Flags=""`、vacuum、Line 分段）在 `SAVED_OK` 之后
**静默崩溃**（RC=1，无 `ANALYZE_OK`，没有 Python 栈）。`g4b_solve3.py` 用文本改写
`'N Steps'='0'→'5'` 重解（569.2 s 成功），但 `tq_g4b5.csv` 只剩 **1 行**，
121/123 个时刻导出全失败 —— 存场设置改动与 Standard 报告退化的因果关系**没查清**。
结论：涉及存场口径的改动一律视为未验证变更，必须重解并核对"报告仍 401 行"。

---

## 17. 负载电流公式与 IPM 8p48s 的幅值计算（2026-11-22，用户视频 + 截图）

**来源**：用户给的视频《永磁同步电机Maxwell仿真：第三集 电机负载仿真》
（BV1kS411P7p4，2024-06-12）与截图中的三相电流公式。B 站页面正文/字幕为动态渲染，
本工具只抓到标题；以下内容以**截图公式 + 本项目实测代码**为准，不声称复述视频讲解。

### 17.1 截图公式（与 §11.2 的 Maxwell 写法等价）

```
Ia = Imax·sin(ωt + φ)
Ib = Imax·sin(ωt − 2π/3 + φ)
Ic = Imax·sin(ωt + 2π/3 + φ)
ω  = 2πf = 2π·n·p/60
Maxwell 输入框形式：2000*sin(60*time+deg)   （幅值·sin(角频率*Time+相位)）
```

**与本项目已有实现逐项对应**（`scripts/main.py:755-771`）：

| 截图符号 | 本项目实现 | 注意 |
|---|---|---|
| `ωt` | `2*pi*f*Time` | `Time` **大写**、单位秒（§11.2 实测） |
| `f = n·p/60` | `f_elec = pole_pairs·rated_speed_rpm/60` | 8p48s: 4×1500/60 = **100 Hz** |
| `φ` | `math.radians(current_phase_deg)` 加到表达式里 | 电流与 BEMF **反相**才是电动（§11.3） |
| `Imax` | `i_pk = rated_current_rms·√2` | 峰值，不是 rms |
| 相位差 2π/3 | A/B/C 分别 +0/−120°/+120°（电角） | 与 §11.3 的 λ 三相 120° 一致 |

### 17.2 IPM 8p48s 的 Imax 实算（25 N·m 目标，2026-11-22）

```
p=4, n=1500 rpm ⇒ f=100 Hz, ω_e=628.3185 rad/s
P_mech = T·ω_m = 25 × 2π×1500/60 = 3926.99 W
P = 3·E_phase_rms·I_rms·cosφ   (id=0 起算 cosφ≈1)
Imax = √2·I_rms
```

| E(V) | I_rms(A) | Imax(A) | Current 表达式（φ=0 起算） |
|---:|---:|---:|---|
| 118 | 11.093 | 15.688 | `15.688*sin(628.3185*Time)` |
| **125** | **10.472** | **14.810** | `14.810*sin(628.3185*Time)` |
| 132 | 9.917 | 14.024 | `14.024*sin(628.3185*Time)` |
| 145 | 9.028 | 12.767 | `12.767*sin(628.3185*Time)` |

**不能现在就钉死 Imax**：I16 磁路未修时 BEMF 仅 4.2552 V，按它反推 Imax≈438 A，
槽满率必爆表。顺序必须是「apex=33 重跑 M2' → 实测 E → 按表插值 → 跑负载」。
IPM 有磁阻转矩，MTPA 的 φ 需扫描 φ=0/−15°/−30° 取 T_avg 最大且脉动最小者。

### 17.3 两工况口径（用户 15:04 明确纠正）

- **空载** = `WindingA/B/C` 的 `Current:="0A"`，无电流；只验 BEMF/THD/齿槽/Bg，
  **不存在 25 N·m**（零电流无额定转矩）。上一版"额定励磁空载/三工况"作废。
- **负载** = 三相正弦电流（本节公式）；验 T_avg 25±10%、峰峰值 ≤2.5 N·m、
  主谐波 ≤5%、单点跳变 ≤15%。
- **重建而不是改电流**：§11.1 已实测，对已求解工程 `EditWindingGroup` 改电流虽不报错，
  但报表退化成 1 行；负载必须从头建新设计（独立 `ipm_m3_load.py` + 独立 CSV/JSON）。

---

## 18. 网格生成与统计 API（AEDT 2021.1 真机探测，2026-11-23）

> 一手证据：`D:/ANSYS_Run/probe_mesh_api.log`、`probe_mesh_api2.log`、`probe_mesh_api3.log`
> 三轮 `-RunScriptAndExit` 真机日志 + 导出文件 `D:/ANSYS_Run/meshstats_nominal.txt`（19363 B）。
> 探测对象 `IPM_8p48s_M1_rect.aedt` / `Motor_Design` / `Setup1`，未保存工程。
> 本节结论**只来自实测**；未验证项显式标注，禁止写死未验证的 API 名。

### 18.1 方法挂在哪个对象（最关键，先记坑）

| 层级 | 方法 | 结论 |
|---|---|---|
| `oDesign.GetModule("MeshSetup")` | `AssignLengthOp` / `EditLengthOp` / `GetOperationNames` / `InitialMeshSettings` 等 32 个 | ✅ 存在，但**只有剖分设置操作**（`dir()` 列全，见 probe1 log） |
| 同上 | `GenerateMesh` / `GetMeshInfo` / `GetMeshStats` / `GetStatistics` / `GetMeshData` | ❌ **全部不存在**（`ADispatchWrapper has no attribute`，probe1 实测） |
| **`oDesign`（设计层）** | **`GenerateMesh` / `ExportMeshStats` / `ApplyMeshOps`** | ✅ **三个都在**（`DESIGN_MESH_METHODS`，probe1/2 实测） |

**结论**：2021.1 的网格**生成统计在设计层**，不在 MeshSetup 模块层。旧记忆里
"oMesh 是否有 GenerateMesh"问错了对象——问 oMesh 永远得到 AttributeError。

### 18.2 三个方法的精确签名（probe2 从异常消息实读）

```
GenerateMesh(Structured Array simulationNames) -> long
    # GenerateMesh() 0 参数 → Exception；GenerateMesh("Setup1") → 返回 0（成功）
ExportMeshStats(string setup, string variationKeys, string filePath,
                [long overwriteIfExists /*optional*/])
    # 至少 3 参数；0/1/2 参数全部 Exception（签名逐字来自异常消息）
ApplyMeshOps(Structured Array simulationNames) -> long
    # 至少 1 参数；0 参数 Exception
```

`GenerateMesh("Setup1")` 必须在**同一个 oDesign 会话**里先执行，再 `ExportMeshStats`，
否则导出的统计文件为空/旧网格（probe3 顺序：Open→GenerateMesh→ExportMeshStats→Close，全绿）。

### 18.3 ExportMeshStats 实测可用调用与导出格式

```python
des.GenerateMesh("Setup1")                                  # r=0
des.ExportMeshStats("Setup1", "Nominal", outpath, 1)         # r=None，落盘 19363 B
```

- `variationKeys` 实测 `"Nominal"` 与 `""` 导出**完全相同**（文件逐字节同长 19363 B）；
  本仓库统一用 `"Nominal"` 以表意明确（assumption=待验证：多设计点多 variation 的语义未测）。
- 第 4 参数 overwrite：0/1 均成功落盘；统一用 `1` 防残留。
- 扩展名 `.txt`/`.csv` **导出内容相同**（都是同一份文本表，非真 CSV），仓库统一用 `.txt`
  作中间物，再由宿主侧 CPython 解析成 KEEP 的 `mesh_<case>.json`。

**导出文本结构**（表头逐字，8 列）：

```
Maxwell 2D Mesh Statistics
  Project: ...
  Design: ...
  Solution setup: ...
Total number of mesh elements: 42838
            | Num Elements | Min edge length | Max edge length | RMS edge length |
   Min elem area | Max elem area | Mean elem area | Std Devn (area) |
     Region | 12341 | 0.000123019 | 0.00882865 | 0.00152195 | ...
```

- 每个对象一行：`Region` / `StatorOuter` / `RotorOuter` / `PM_01..16` / `Band` /
  `Coil_T01..48` + `Coil_B01..48`（本 case 共 123 行对象，96 个 coil 边各自成行）。
- **无节点数列、无 skewness/质量指标**：`ExportMeshStats` 的 8 列全为单元统计，
  没有 node count、skewness、aspect ratio、orthogonal quality。
  ⇒ `mesh_<case>.json` 的 `quality_metrics` 必须写 `unavailable` + 原因
  （"2021.1 ExportMeshStats 不输出质量指标；dir(oDesign) 无质量 getter"），
  禁止编数。节点数同理写 unavailable（除非另有实测 API，当前未发现）。

### 18.4 长度/面积单位 —— 推断 + 交叉验证（assumption=待验证）

`ExportMeshStats` 文本**不写单位**。工程 `Units='mm'`（`.aedt` 实测），但统计数值必须按 **SI（m）** 读：

| 对象 | 统计值 | 按 m 读（×1000→mm） | 交叉校验 |
|---|---:|---:|---|
| Band RMS edge | 0.000656487 | **0.656 mm** | ≈ 气隙 0.675 mm（Band 径向恰跨一层气隙），吻合到 2.8% |
| Band min edge | 0.000151049 | 0.151 mm | 气隙内多单元，合理 |
| Band max edge | 0.00763688 | 7.637 mm | 沿圆周方向的长边，与气隙径向无关，合理 |
| PM max edge | 0.00160478 | 1.605 mm | V 磁钢厚 2.8 mm / 腿长 13 mm，合理 |

反证：若按 mm 读，Band min edge = 0.000151 mm = 0.15 µm，42838 单元覆盖 150 mm 电机
不可能（气隙 0.675 mm 里塞 4500 层单元），**排除**。
面积列同理按 m² 读（×1e6→mm²）：Region mean area 9.46917e-7 m² → 0.947 mm²，合理。
**验证方法**：换一个已知几何长度（如 PM 厚 2.8 mm）比对其 max edge，若仍在 0.1–3 mm 量级即坐实。
在坐实前，`mesh_<case>.json` 的 `units` 字段写 `"SI_m_inferred"` 并带 `assumption=待验证`。

### 18.5 落盘流程（契约 §8 的标准动作）

```
oProject = oDesktop.OpenProject(aedt)
oDesign  = oProject.GetDesign("Motor_Design")
oDesign.GenerateMesh("Setup1")
oDesign.ExportMeshStats("Setup1", "Nominal", out_txt, 1)
oProject.Close()
→ 宿主 CPython 解析 out_txt → projects/results/ipm8p48s/mesh_<case>.json（KEEP）
```

**禁止**：①跳过 GenerateMesh 直接 ExportMeshStats（统计可能来自旧网格/空）；
②把 API 名写死进任何未验证脚本（先 probe）；③质量指标/节点数导不出时编数。

---

## 19. Maxwell 3D 21.1 脚本 API 实测签名（2026-12-03，真机 probe 1–16）

全部来自本日真机执行，证据 `projects/results/ipm8p48s/spm3d_api_probe*.log`。
背景：2D 链 API 与手册在 3D 上存在签名漂移，写 3D 脚本前必须按本节核对，禁止照搬 2D 或手册。

| API | 2D / 手册写法 | **3D 21.1 实测可用写法** | 证据 |
|---|---|---|---|
| `ExportModelImageToFile` | `ExportModelImageToFile(path, width)`（P434） | `ExportModelImageToFile(path, 1920, 1080, [])` — **4 参数**；2 参数抛 `expects at least 4 arguments` | probe1/2 |
| `CreateCylinder` 扇形 | `Angle:="45deg"` | **无效**：Angle/SweepAngle/SectorAngle/ArcAngle 四种键名均生成完整圆柱（3 面面积均 314.159）。扇形改用 `CreatePolyline` 闭合环扇 → `SweepAlongVector` | probe1/4 |
| `SweepAlongVector` | 4 参数 / 嵌套 `SweepVector` | **2 参数**：`(selections, ["NAME:SweepStructure","SweepType:=","Linear","SweepLength:=","160mm","SweepVectorX:=",0,"SweepVectorY:=",0,"SweepVectorZ:=",1])`。嵌套 vector 全失败 | probe7/8/11/12 |
| `AssignMaster` / `AssignSlave` | `Faces:=` / `Objects:=[volume]` | **零厚度 sheet 对象** + `Objects:=` + `["NAME:CoordSysVector","Origin:=",[...],"UPos:=",[...]]` + `ReverseV` + `RelationIsSame`。`Faces:=`、体积 object 全失败。签名来源 `Examples/.../Maxwl3DV.vbs` | probe3/5/6 |
| `SetSymmetryMultiplier` | `GetModule("ModelSetup")` | 3D 打开已存工程时 `GetModule("ModelSetup")` 抛 `call failed`；MeshSetup/AnalysisSetup 无此方法 — **unavailable** | probe5/14/final |
| `InsertSetup` | `InsertSetup("Setup1")` | `InsertSetup("Magnetostatic", ["NAME:Setup1"])` — **2 参数** | build log / probe15 |
| `Analyze` | `Analyze(["Setup1"])` | `Analyze("Setup1")` — **字符串**，list 抛 `IronPython.Runtime.List` | probe14/15 |
| `ExportMeshStats` | `oMesh.ExportMeshStats` | **oDesign 层**：`oDesign.ExportMeshStats("Setup1", ["Nominal"], out, True)`；oMesh 无此方法 | probe14 |
| `FieldsReporter.EnterPoint` | `EnterPoint(x,y,z)` | `EnterPoint(string geomName)` 仅 1 参数且需存在点对象 — 点探针改用 `ExportToFile` + points 文件（2D 同款），3D 未验证 | probe14 |
| `Geometry3DAttributeTab` 隐藏对象 | `Visibility` | `Transparent` 属性可写（Region 透明化出剖面图）；`Visibility` 报 `Property does not exist` | section log |
| `AssignWindingGroup`（3D Magnetostatic） | 2D 的 Type/Current/... | **未定**（probe13 卡住）；5 种候选签名未取证。此项是 3D 求解失败的首要嫌疑 | probe13 / I45 |

**未解问题**：即使 Setup1 存在、网格已生成、Master/Slave 已移除，`Analyze("Setup1")` 仍 `call failed`；
`ValidateDesign()` 返回 1。不是周期边界导致（对照实验）。根因未定位，禁写推断为结论。

扇形构造可复用代码骨架（`spm3d_build.py::poly_sector`）：
```
CreatePolyline(环扇点列, IsPolylineCovered=True, IsPolylineClosed=True)
SweepAlongVector(selections, SweepStructure + SweepVectorX/Y/Z)
```

### 19.1 3D 求解是否真的发生 —— 判据（2026-12-03 真机，比 `ANALYZE_OK` 可靠）

`oDesign.Analyze("Setup1")` 返回成功**不等于**求解发生。本日实测到两类假阳性：
① 有历史解的工程 3.1 s 返回 OK，实际复用缓存；
② 最小 3D+PM 工程 `ANALYZE_OK 18.8 s`，但结果目录只有 8 个文件、无 mesh/solution。

**必须查这五个文件，缺任一即为未真解：**

| 文件 | 位置 | 真解应有 |
|---|---|---|
| `SafeRetCode` | 求解器 TEMP `maxwell_*_<pid>.pjt/` | `0 ExitCode saved to disk`；`9999` = 失败 |
| `Setup1.stt` | 同上 | `minimum_dimension` 为实际几何量级；恒为 `3.442206e-11` 说明未进入有效求解 |
| `Setup1.mshstat` | 同上 | `ntets` 与几何规模相称（1/8 扇形 13k、完整 360° 应 ×8） |
| `*.aedtresults/<Design>.results/*.profile` + `*.imesh/` + `*.sd/` | 工程结果目录 | 三者齐全才代表自适应真的跑了 |
| 求解器 TEMP 目录是否**新建** | `C:/Users/ASUS/AppData/Local/Temp/maxwell_*pjt` | 时间戳晚于本次 Analyze；没有新目录 = solver 未启动 |

**另两个 3D 专项陷阱：**
- **悬空铜线圈**（Coil 实体但无 winding 激励）会让 `Analyze` 直接拒绝启动求解器。空载 0A 应不建 Coil（`spm3d_build.py --no-coil` 默认）。
- **Master/Slave 的 MCT 阶段**必须看 `MCT.g3derr`：出现 `unmatched tri / unmatched edges` 即为两切面网格节点不一致；`Initial.Analysis.pair1.Setup1` 里 `CommArea` 全 YES 只证明几何配对正确，不证明网格匹配。
