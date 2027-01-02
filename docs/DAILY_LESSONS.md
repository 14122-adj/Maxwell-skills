# 每日经验（Daily Lessons）

> 用户 2026-12-02 20:30 要求：「每次总结成经验，周检的时候把这些每日遇到的问题和新的突破写进 github 里」。
>
> **规则**：
> - 每天追加一段，格式固定四段（问题 / 根因 / 突破 / 对 skill 的影响）。
> - 只写当天真实发生的事；数字必须有 CSV/JSON 证据路径。
> - 根因未查清就写"未定位"+ 下一步验证方法，**不许编造**。
> - 解析推断不得写成结论。
> - 本文件是周检 `docs/WEEKLY_AUDIT_*.md` 的原料，周检必须汇总并 push 到 GitHub。

---

## 2026-12-02

### 问题
- 接手 DeepSeek/Hermes 的 `feature/motorcad_integration` 分支交接书时，其中三处状态描述与实际不符：
  1. 称"基线 tag v1.0_maxwell_stable 在 main @ `2c75bbd`"——实际 `main` @ `086ff4d`，tag 指向 `9d2db98`，`2c75bbd` 是 feature 头。
  2. 未给出 feature 与 main 的领先/落后关系。
  3. 交接书 P3 写"当前约定不上传 GitHub"，但用户 11-29 已给条件性 push 授权。
- 我自己在 11-29 首轮核查时也判断错了一次：说"feature 落后 main 5 个提交"，实际是**领先 5、落后 0**。

### 根因
- 交接书作者凭印象写分支状态，未跑 `git rev-list --left-right --count main...HEAD`。
- 我用 `git log --oneline --all` 目测提交顺序，把"main 的提交出现在列表下方"误读成落后；
  正确做法是直接跑 `--left-right --count` 拿数字。

### 突破
- **A 方案（槽型消台阶）已通过全部硬门禁**：
  - P0 磁路：真机 M2 场探针实测 `B_yoke = 1.1572 T` ≤ 1.45 T **PASS**（原解析估算 1.3615 T，偏差 −15%）
    证据：commit `1d5de9b`
  - P1 电磁：A 方案 5 组槽型 401 点全绿，STALE 全解除
    证据：commit `a71f110`
  - feature 已 push：`6f7f37b` == `origin/feature/motorcad_integration`，领先 main 11 提交、落后 0
- **3D 建模代价已量化**（本轮新算，用于定阶段）：
  2D 网格 68k 单元；8 极 48 槽缩 1/8 模型（45°）+ 沿 Z 拉伸 160 mm、Z 向 10–20 层
  ⇒ 3D 粗估 70 万–140 万单元；3D Transient 单步约为 2D 的 20–50×
  ⇒ **401 点 3D 瞬态在本机一天内跑不完**，必须阶段化。
- `ExportModelImageToFile(<path>, <width>)` 官方签名确认（`MaxwellScriptingGuide.pdf` P434）：
  支持 bmp/gif/jpeg/tiff/wrl，`width` 像素（0=默认）。截图存档可用此 API，不依赖整屏截屏。

### 对 skill 的影响
- 每日任务新增两条**长期要求**：截图存档（`projects/results/figures/YYYY-MM-DD/`）+ 每日经验（本文件）。
- 周检新增三组监督：
  - **G13** 3D 阶段门禁（1/8 模型、阶段 A 定义、与 2D B_yoke 1.1572 T 对照、Magnetostatic 转矩不得当瞬态、阶段 C 限 100 点）
  - **G14** 截图存档（路径规范、`ExportModelImageToFile` 真实性、禁止 ImageGrab 冒充、缺失须说明）
  - **G15** 每日经验→周检汇总并 push GitHub（三节必含：每日问题汇总 / 新突破 / 对 skill 的改进）
- **分工红线固化**：push 只到当前 feature 分支；`merge main` 不自动执行，需用户明确指令。
- license 红线重申：根目录 `100`（lmcksum 输出，含 SERVER/ISSUER/SIGN2）不移动、不删除、不修复；`git ls-files | grep '^100$'` 必须为空。

---

## 2026-12-03

### 问题
- 3D 1/8 扇形几何建成（`ValidateDesign` 无异常、20 solids、Master/Slave 官方签名 OK），但 `Analyze("Setup1")` 在 Magnetostatic 下 `call failed`，批处理和 GUI 两种方式均失败。E8 同日 PASS（η=94.8581%）已入基线；减量审计判"需修复后合入"，M3/M4 为文档项不影响 3D。
- 手册/资料与实际 API 不一致导致多轮 probe：`ExportModelImageToFile` P434 的 2 参数在 21.1 抛 "expects at least 4 arguments"；`CreateCylinder` 的 Angle/SweepAngle/ArcAngle 三种键名均被忽略（面积=完整圆柱）；`AssignMaster/Slave` 用 `Faces:=` 全失败，必须用零厚度 sheet + `Objects:=` + `CoordSysVector`；`SweepAlongVector` 用嵌套 vector 失败，正确键名 `SweepVectorX/Y/Z`；`InsertSetup` 需 2 参数。

### 根因
- **求解失败根因未定位**（不写推断为结论）。已排除周期边界：删除 Master/Slave sheet 后 Analyze 仍 FAIL（`projects/results/ipm8p48s/spm3d_noms_diag.log`）。`ValidateDesign` 返回 1；网格已生成、151 个低长宽比 tet（非致命）。候选：无绕组激励 + 14 个悬空铜块（`AssignWindingGroup` 3D 签名未定）/ 3D BH 注入 / 验证告警项。验证方法：最小工程（磁钢+空气）逐步加对象定位触发者。
- API 探测失败根因：2021.1 的 Maxwell 3D 脚本 API 与 2D/手册存在签名漂移；仓库无 3D 实现可复用，只能真机 probe。

### 突破
- **3D 1/8 扇形建模链路打通**（`projects/IPM_8p48s/spm3d_build.py`，建模 13.0 s，A 方案 t_pm=0.65/cps=8/极弧 0.90，Bs1=1.0/Hs2=16.5/yoke_min=12.0）。证据 `projects/results/ipm8p48s/spm3d_A_status.json` + `spm3d_A_build.log`。
- 扇形实体构造：`CreatePolyline` 闭合环扇 → `SweepAlongVector` + `SweepVectorX/Y/Z`（probe11/12 实测 36 面实体 + VALIDATE_OK）；官方 Ansys `Maxwl3DV.vbs` 给出 `AssignMaster/AssignSlave` 的 sheet + `CoordSysVector` 签名（probe6 真机 OK）。
- 截图 4 参数签名确认：`ExportModelImageToFile(path, 1920, 1080, [])`（probe2 真机出图，推翻 12-02 记录的 2 参数结论）。3 张 3D 图归档 `projects/results/figures/2026-12-03/`。
- 对照实验（删 Master/Slave 后仍 FAIL）把根因从"周期边界"缩到"求解配置/对象"，为下一步省一轮试错。

### 对 skill 的影响
- 新增 KEEP `spm3d_build.py` + I45 BLOCKED 段（账本）+ `spm3d_A_status.json`；不回写 2D 结论、不改判据、不填假场值。
- `docs/MAXWELL_INTERNALS.md` §19 已写 3D API 实测签名表（截图 4 参数、`CreateCylinder` Angle 无效、`SweepAlongVector` 2 参数+`SweepVectorX/Y/Z`、`AssignMaster/Slave` 零厚度 sheet + `CoordSysVector`、`InsertSetup` 2 参数、`ExportMeshStats` 在 oDesign 层、`ModelSetup` module 在 3D 未激活），后续 3D 脚本必须按表核对。
- 阶段 A 判定：几何通过、求解 BLOCKED，不满足"Magnetostatic 验证通过即算阶段 A 完成"；明日不得跳过求解直接做阶段 B/C。
- 截图存档规则补充：等轴图被 Region 遮挡时，须另存 Region 透明化后的剖面图，并在 JSON 注明哪张可见磁钢/气隙。

## 2026-12-03（下午）— I45 根因排查：4 个几何 bug 修复 + 3D 求解器环境级故障确证

### 问题
- 上午判 3D `Analyze` 失败"根因未定位"。用户要求查清并解决。本轮 15 组真机对照后：**几何侧 4 个真 bug 全部找到并修复；但 3D 求解器在求解阶段仍必败，证据指向 AEDT 21.1 安装级故障。**

### 根因
- **几何 bug（已修，逐项有证据）**：① 梨形槽 11 点含 2 对重复点，零长度边 `d=0.000e+00`；② `Region` r_in=0 时内弧 25 点全为 `(0,0)`，24 条零长边；③ 磁钢整片点列在 1/8 扇形斜穿 0° 切面；④ 完整 360° 外弧首尾点重合 `(95,0)` vs `(95,-2.3e-15)`。
- **阻止 Analyze 的对象**：悬空铜线圈（无 winding 激励）确凿阻止求解器启动（删 Coil 保留 sheet → 求解器启动；删 sheet 保留 Coil → 不启动）。Master/Slave 在 MCT 阶段恒有 16 unmatched tri / 48 edges，改胶缝 0.02→0.1 mm 后计数逐字不变 ⇒ 是 21.1 MCT 固有精度，不是窄缝。
- **环境级故障（未解决，阻塞）**：最小 3D Magnetostatic（2 真空 Box）4.6 s call failed；最小 3D Transient 8.3 s call failed；最小 3D + PM 返回 `ANALYZE_OK 18.8 s` 但 `.aedtresults` 仅 8 文件、无 mesh/profile/solution（**假成功**）；所有进入求解器的 3D 工程 `SafeRetCode=9999` 且 `minimum_dimension` 恒为 `3.442206e-11`（1/8 扇形与完整 360° 完全相同）。2D 同日真解 1801.2 s；license 全空闲；内存 12.3 GB；Defender 无拦截。
- **明确不做的**：不降网格凑求解、不改判据、不把假成功写成 PASS、不用 2D/解析值冒充 3D。

### 突破
- **3D 几何链彻底可用**：`spm3d_build.py` 新增 `--full`（完整 360°，48 槽 + 8 PM，绕开周期边界）与 `no_coil`（空载不建悬空线圈），并修复 4 个退化几何；两种模式均 CPython compile + 真机建模 + `VALIDATE_OK`（`SOLIDS=6` / `SOLIDS=12`）。
- **Master/Slave 配对本身是好的**：`Initial.Analysis.pair1.Setup1` 显示 5 组配对全部 `YES`（Region/Stator/Rotor/PM/Band），`CommArea` 5897/1920/4825/104/54 mm²，对称正确 ⇒ 边界逻辑没错，是 MCT 网格匹配精度不足。
- **`ExportMeshStats` 在 3D 也在 oDesign 层**（`oDesign.ExportMeshStats(...)`，`MeshSetup` 无此方法）—— 与 2D 同结论。
- **取证方法**：`SafeRetCode` / `Setup1.stt` / `Setup1.mshstat` / `MCT.g3derr` / `Pass*.g3derr` 是判断 3D 求解真实状态的关键文件，比 `Analyze` 的返回值可靠（`ANALYZE_OK` 可能是假成功）。

### 对 skill 的影响
- `spm3d_build.py` 保留全部 4 个几何修复 + `--full` + `no_coil`；`pm_glue_gap` 回退 0.02 mm（0.1 mm 实验无效，不做未验证设计变更）。
- `docs/MAXWELL_INTERNALS.md` §19 需补：3D 求解真伪判据（`SafeRetCode`/`.stt`/`.mshstat`）、MCT 不匹配的读法、悬空 Coil 阻止 Analyze。
- 阶段 A 判定维持 BLOCKED（几何通过、求解不可行）；阶段 B/C 不得跳过。
- 下一步需用户侧动作：GUI 手动 Analyze 看弹窗原文（脚本 API 与 computer-use 均够不到主桌面窗口），或修复/重装 Maxwell 3D 组件。

---

## 2026-12-04

### 问题
- 用户点名 B3 参数化建模：现状 `IPMConfig` 是 dataclass 全尺寸可改，但 CLI 只暴露 5 个参数，槽型 7 尺寸/轭厚/cps/极弧/磁钢厚都没暴露；生成脚本几何是硬编码数字。要求 `run_motor.py` 统一入口 + 6 组参数 + 8 项几何校验前置，任一 FAIL 拒绝建模并打印哪一项/实测/限值。
- guard 白名单（45 文件）冻结 `ipm_geom.py`/`spm_build.py`/`slot_profile.py`，B3 不能改这三个文件。
- 中途两处自身 bug：① argparse 把 `--stator-id` 的 dest 存成 `stator_id`，业务代码用连字符 key 访问 → KeyError；② 测试 `_v()` 用下划线 `stator_od` 覆盖连字符键 `stator-od`，实际未生效 → 断言假失败。均定位后修正，非判据问题。

### 根因
- `ipm_geom.derive_slot` 从 `wire_diameter_mm`/`yoke_min` **反推**槽尺寸（Bs2=ceil(2·d+0.5)、Hs2=(R_out−yoke)−R_bore），会忽略 CLI 传入的 `Bs2`/`Hs2`。若直接复用它做校验，参数化就被反推覆盖、形同虚设。
- `spm_build.build_script` 的几何点来自 `slot_only(cfg)`（实际尺寸），但日志 expect 来自 `derive_slot`（反推值）——自定义槽尺寸下二者不同源。这是**已知口径差**，不是几何错。
- 脚本 `SLOT_PTS` 是 11 关键点 + Arc 段：折线面积 46.137 mm² 与解析面积 47.886 mm² 差 3.65%，是圆弧离散化，**不能当参数化失效**。参数化生效的唯一正确判据是 11 关键点逐位比对。

### 突破
- 新增 `run_motor.py`（根目录，非冻结资产）：6 组 34 参数（定子6/槽型8/绕组5/转子5/执行7/校验3），`build_config` 把 `t_pm` 反算 `spm_core_od` 单点来源，`Rs=None` 自动取 `Bs2/2`；8 项几何校验用**实际尺寸独立重算**（不调用 derive_slot），baseline 8/8 PASS，数值与既有证据逐位对齐（槽面积 47.886 / B_yoke 1.3615）。
- 非法组合拒绝对照 5 组全中：`Rs=2.2` → 相切 FAIL（实测 2.2/限 1.75）；`Bs2=0.6` → 槽面积 FAIL；`Hs2=20` → 轭厚+B_yoke FAIL；`Bs2=6.0` → 齿宽 B_t FAIL；用户示例 `Bs2=3.8/Hs2=17` → 齿宽+轭厚 2 项 FAIL（正确拦截越界设计）。
- 参数化生效判据落地：脚本 `SLOT_PTS` 与 `pear_key_points(slot_only(cfg))` 11 点逐位一致（baseline + 合法 Bs2=3.0 两组均 `consistent=true`）。
- 证据：`projects/results/ipm8p48s/param_{baseline,legal_bs30,reject_report}.json`；判据图 `projects/results/figures/2026-12-04/b3_geometry_checks.png`（dpi180，中文字体 Microsoft YaHei）。
- 门禁 7/7：pytest 670 passed/3 skipped（+13 护栏）、ruff 全绿、guard FROZEN-ASSETS-OK。未改任何冻结文件、未 merge main、未碰 `100`/license。

### 对 skill 的影响
- 参数化覆盖从 5 参数扩到 34 参数/6 组（BACKLOG §0 指标"全部 6 组"达成），人工介入不需要逐尺寸手改脚本。
- 有效 case 率提升路径明确：8 项几何前置把越界设计挡在 FEA 之前，`Bs2=3.8/Hs2=17` 这类浪费一次 401 点的组合被解析拦截。
- 目标用法改为 `python run_motor.py --Bs2 3.8 --tpm 0.65 --cps 8 --case xxx --run`（校验→生成→建模→401 点→摘要）；`--run` 端到端求解链已写好但本轮未真机跑（B3 验收口径为"合法组合能生成脚本"，不要求 FEA；真机 401 点留 B4 批量扫参时统一验证）。
- `assumption=待验证`：`build_script` 的 `derive_slot` 日志 expect 在自定义槽尺寸下与几何不同源，已在证据 `derive_expect` 字段标注，待 B4 真机时确认日志不会误导。

### 问题（队列续推 B1/B2/B4）
- B1 原方案"线径 Ø1.35→Ø1.38 降铜耗 4.3%"经核实**因果错误**：`wind_wire_mm` 只喂 `slot_fill_factor` 解析，不进 `coil_layers` 几何，也不进 Maxwell `StrandedLoss`。E8 铜耗 161.63 W 来自 `csv_e8_coreloss_t65c8/stranded_loss.csv`（401 点、1801.2 s 重解），与制造线径无关。
- G4 表（ENGINEERING_ACCEPTANCE §2）3 行仍是 84 匝旧配置解析值：T_avg 22.6857 / P_cu 138.6 / P_fe 39.0，与 E8 真机值不符。

### 根因
- Maxwell StrandedLoss 按线圈几何截面积 × Conductor number 算电阻：真实杠杆是 `coil_layers` 的 `x_pad/y_pad`（绝缘留量），但该函数在 guard 冻结的 `ipm_geom.py` 内，且改留量牵动槽满率制造性判据 ⇒ 属判据级变更，红线禁止。解析预筛：只需降 1.01%（截面 +1.02%：y_pad 0.14→0.1281 或 x_pad 0.23→0.1901），方案存在但无授权。
- G4 表过时原因是 E8 真机 FEA（12-03）完成后未回写验收表，属文档滞后，非判据变更。

### 突破
- **B1 标 NEED-DECISION**（不静默改冻结资产/判据）：BACKLOG 写明因果错误 + 解析预筛杠杆 + 需授权项，跳到下一项。
- **B2 DONE**：G4 表 3 行改为 E8 真机值（T_avg 24.9738 / P_cu 161.63 / P_fe 51.02），旧解析值保留为对照并注来源；逐字溯源 `projects/results/e8e6/e8_fea.json`。P_cu 161.63 > 160 如实标 ❌，未改判据。
- **B4 DONE**：新增 `sweep_motor.py`，基于 B3 的 6 组参数做 `tpm × cps × arc` 笛卡尔积扫描；每组合独立 try/except + 8 项几何前置，失败不中断。24 组合全 GENERATED（`sweep_b4x.json`）；6 组合混 5 个越界 → 1 GENERATED + 5 REJECTED、无中断（`sweep_b4mix.json`，有效 case 率 16.67%）。可选 `--bs2/--hs2` 几何校验轴让 REJECTED 路径可测。
- 门禁 7/7：pytest 675 passed/3 skipped（+18）、ruff 全绿、guard FROZEN-ASSETS-OK。未 merge main、未碰 `100`/license、未改判据。

### 对 skill 的影响
- 有效 case 率指标首次可量化：`effective_case_rate = 通过几何前置的组合 / 总组合`，B4 汇总表自动统计并对比 ≥70% 目标；越界组合在 FEA 前被拦截，避免浪费 401 点。
- 队列状态：B3/B4 DONE，B1 NEED-DECISION，B2 DONE；下一个 TODO 为 B5（自动设计闭环，依赖 B4 已满足）。
- B1 的诚实结论：25 N·m 达标但 `P_cu` 超下限 1.63 W 是**唯一真实不达标项**，不靠改线径粉饰；需用户授权改冻结几何或接受留档。

### 问题（B5 自动设计闭环）
- B5 要"无人介入收敛到 T_avg 25±0.5 且峰峰≤10%"，但真实 T_avg 只能来自 401 点 FEA（每点 17–30 min），不能靠编造响应面。首版 `nearest()` 用归一化距离，cps=8 起点却选中 cps=10 的证据点，收敛设计与指定参数不符。

### 根因
- 归一化距离把 cps 差 2（权重 (2/10)²）与 t_pm 差 0.05（权重 (0.05/0.45)²）混在一个标量里，cps 维度被淹没。
- 证据 JSON 里 `pm_t=0.6500000000000057` 是浮点累积尾数，非物理值。

### 突破
- **B5 DONE**：`auto_design.py` 只从 5 组已验证 `spm_m3_skew_*_ascheme.json`（四项 PASS）建响应面，不外推当收敛依据。cps/极弧改硬约束优先匹配 → cps=8 从 t=0.50 一步收敛到冻结基线 t=0.65（T_avg 25.1466/pp 3.2266%），cps=10 收敛到 t=0.45（24.9632/3.5938%）；不可达目标 30.0 N·m 三步 STALLED 留档，不编造。
- 证据 `projects/results/ipm8p48s/auto_design_b5*.json`、收敛图 `figures/2026-12-04/b5_auto_design_convergence.png`（dpi180）。
- 数据加载时 `round(pm_t,4)` 消除浮点尾数。
- 门禁 7/7：pytest 683 passed/3 skipped（+8）、ruff 全绿、guard FROZEN-ASSETS-OK。

### 对 skill 的影响
- 队列 B3/B4/B5/B2 DONE，B1 NEED-DECISION；下一个 TODO 为 B6（减量分支版本号一致性，纯文档）。
- 自动闭环的诚实边界固化：响应面**只复用已验证 FEA**，超包络回退、不可达标 STALLED，绝不外推当收敛——这是"有效 case 率 ≥70%"能成立的前提（不拿假数据凑数）。

### 问题（B7/B8/B12 收尾）
- B7 要用 E8 实测损耗（161.63+51.02）做真热 FEA，现有 `thermal_summary.json` 却是 8p12s 冻结基线 + S4 解析损耗的 7 节点 LPTN，口径不符。
- B8 要"力波与 FEA 一致"的 NVH 避振，现有气隙场 CSV 是 t=0.02s 单时刻 181 点空间分布，无时间维度。
- B12 公差链/BOM 可用 assumption 做，但需区分解析设计值与实测称重。

### 根因
- AEDT 21.1 的 Maxwell 2D 无独立 Thermal 求解器：3 轮探针实测 `InsertDesign(...,"Steady-State Thermal")` 返回 OK 但项目树显示 **Magnetostatic**，`GetModule("ThermalSetup")` 报 "Unable to locate module"，`InsertSetup("SteadyState")` 报 "not a valid setup type"。与 3D 一样是静默回退/环境限制。
- IronPython 2 探针脚本需 `# -*- coding: utf-8 -*-` 头（第 2 轮因 Non-ASCII 失败）；`oDesign.GetModuleNames` 在 21.1 不存在（第 3 轮 AttributeError）。
- NVH 力波频率 = 阶次 × 转速，必须有多时刻气隙场；单时刻快照只能给空间阶次，不能闭环避振判据。

### 突破
- **B7 BLOCKED**：如实记录探针证据，不拿 LPTN 冒充 FEA、不硬耗时间。
- **B8 NEED-DECISION**：写清所需时变场 FEA + 结构模态 FEA，现有 8p12s 解析 NVH 不满足口径。
- **B12 DONE**：`g7_tolerance_bom.py` 算气隙公差链（worst-case 0.5470 / RSS 0.6161 mm，均 ≥0.50 PASS）+ BOM 活动质量 22.5605 kg（±10% 带 20.30–24.82）。5 项公差全标 `assumption=待验证`（轴承游隙 0.03 / 同轴度 0.025 / 转子加工 0.035 / 定子内径 0.02 / 热膨胀 0.018）。证据 `projects/results/ipm8p48s/g7_tolerance_bom.json`，pytest +5。
- 门禁最终：pytest 688 passed/3 skipped（+18）、ruff 全绿、guard FROZEN-ASSETS-OK。
- 队列清空：B2/B3/B4/B5/B12 DONE；B1/B6/B8/B11 NEED-DECISION；B7/B9/B10 BLOCKED。按 §2.1 冻结不新增任务。

### 对 skill 的影响
- 三条重要环境事实入账：21.1 Maxwell 2D 无独立 Thermal（静默回退 Magnetostatic）、IronPython 2 脚本需 UTF-8 头、`GetModuleNames` 不可用。后续热/结构 FEA 任务须先探测求解器类型有效性。
- 制造性维度首次量化：g_min 最坏 0.547 mm（余量 9.4%）、BOM 22.56 kg；均为解析 assumption，待供应商 BOM/称重复核。
- 队列进入"等决策"状态：4 项 NEED-DECISION（含 merge main）需用户单独授权；3 项 BLOCKED 需工具链/环境修复。自主推进暂告段落。

---

## 2026-12-05

### 问题
- 队列 B1–B12 全部关闭/冻结、无 `TODO`，按 §2.1 不新增任务项；执行昨日既定路径「周检汇总 + 门禁复核」。
- 门禁执行出现三处工具链偏差：① prompt 指定的 `python 3.13.12` 裸解释器无 `pytest`/`ruff` 模块；② 新建的两个周检脚本首版落在 `scripts/`，触发 guard 的 `test_frozen_assets_unmodified` 与 `test_no_untracked_py_injected_into_frozen_dirs` 两项 FAIL（2 failed / 686 passed / 3 skipped，199.82 s）；③ `evidence_audit --case spm_t045cps10_skew075` 误报"证据不存在"，实际文件名带 `_ascheme` 后缀。
- `projects/results/fea/skew_slice_check.json` 在 `git status` 显示 `M`，但 `git diff` 与 `git diff --ignore-space-at-eol` 均为空（只有 CRLF→LF 警告），属行尾显示差异。

### 根因
- 环境分层：测试与静态检查工具装在 `~/.workbuddy/binaries/python/envs/default/Scripts/` 与 `D:/python/Scripts/`，不在裸解释器 `3.13.12` 中；未探测就假设路径导致 `No module named pytest/ruff`，不是依赖损坏。
- `guard_baseline.json` 的 protected 范围包含 `scripts/`；B3 已确立先例——新增参数化/工具类脚本放仓库根目录（`run_motor.py`/`sweep_motor.py`/`auto_design.py`），不改白名单。首版放到 `scripts/` 属于违反既有约定。
- `evidence_audit.py` 按 `spm_m3_skew_{case}.json` 拼路径，case 必须写完整后缀 `_ascheme`，与 JSON 内 `case` 字段一致。
- CRLF 项是合并后 `.gitattributes` LF 生效遗留的行尾显示，非内容修改，按红线不动、不 add。

### 突破
- **周检证据可复现化**：新增根目录 `weekly_audit_snapshot.py`，从 `D:/ANSYS_Run` 下 5 组 × 3 片原始 `tq_load.csv` 逐点平均独立重算，不只读 JSON 自述。结果全 PASS：T_avg **24.9636–25.4594 N·m**、峰峰 **3.1180–3.5938 %**，与 JSON 报告值偏差 ≤**0.0016 %**；证据 `projects/results/ipm8p48s/weekly_audit_2026-12-05.json`。4 份 mesh JSON 全 `PARSE_OK`，`HEAD == origin/main == fdb6b56`。
- **截图**：新增根目录 `plot_weekly_torque.py`，从 401 点 × 3 片 CSV 绘图（三片细线 + 逐点平均粗线 + 22.5/27.5 N·m 上下界），dpi180、SI 单位标注，存 `projects/results/figures/2026-12-05/torque_a_t065c8_skew075.png`；独立重算 T_avg 25.1469 N·m / 峰峰 0.8114 N·m（3.2266 %）。当日未运行 AEDT 建模，故不产出建模图，不以旧图冒充。
- 脚本移到根目录后 guard 单测恢复 **10 passed**、ruff `All checks passed!`，未改白名单、未改判据。

### 对 skill 的影响
- 周检从「人工读文档 + 口头判定」升级为「一条命令生成可追溯证据 JSON」；数字来自原始 CSV，任何人可复算，减少人工介入，落到 §0 的「人工介入」指标。
- 工具链路径固化：pytest = `~/.workbuddy/binaries/python/envs/default/Scripts/pytest`，ruff = `D:/python/Scripts/ruff`；后续会话先探测再用，不再假设 `python -m`。
- 冻结目录纪律明确：新增工具脚本一律放仓库根目录；只有确实要改既有冻结脚本时才走 `guard --freeze` 官方流程并评审白名单 diff。
- 证据 case 名规范：`evidence_audit --case` 必须使用带 `_ascheme` 后缀的完整 case 名，与证据 JSON 内 `case` 字段逐字一致。

### 问题（M4 斜槽 0.75 起动转矩曲线，当日追加）
- 用户要在 25 N·m 达标后把「转矩从 0 上升」的曲线仿真出来。既有 `spm_m4_start_curve_t065c8.png` 是**单切片无斜槽**（稳态 25.2276 N·m），不属于当前斜槽 0.75 冻结基线（25.1466 N·m / 峰峰 3.2266 %）。
- 已证否的机械瞬态 + 固定 100 Hz 开环、`Moving1.Position` 位置反馈、改 J 三条路线禁止重试（`docs/DEMO_CASE_M4_TORQUE.md` §2）。

### 根因
- 「0→25 后稳定」只有稳态口径 + 电流软启动可给出：恒转速 1500 rpm、固定 100 Hz，电流乘 `min(t/0.02,1)`，对应驱动器电流环 20 ms 建立时间；不是凑图。
- 三片斜槽必须与 M3 同法：机械角 [-2.8125°, 0, +2.8125°]，电流相位补 Δ_mech × 极对数 4 = [-11.25°, 0, +11.25°] 电角，逐点平均。

### 突破
- 新增根目录 `spm_m4_skew_start.py`（不碰 guard 冻结脚本）：3 片 × 401 点（0.2 s / 0.5 ms）串行 FEA，6 次 AEDT 调用全 rc=0，耗时 53m37s。
- 判据全 PASS：`T_start=0.002227 N·m`、`T_ss=24.8826 N·m`、`t_settle=20.0 ms`、稳态峰峰 `6.1601 %`、与 M3 baseline T_avg 差 `0.2705 N·m`。
- 证据 `projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json`；图 `projects/results/figures/2026-12-05/m4_skew_start_spm_t065c8_skew075_start.png`（dpi180，双面板：0–200 ms 全景 + 0–30 ms 起动放大，含 N·m/ms 单位）。
- 踩坑：`pointwise_mean` 又把三片**首点**时间 `[0,0,0]` 当全体时间轴比对，导致三片 FEA 跑完后后处理 FAIL。三片 CSV 时间轴实测逐点完全一致（401 点、0–200 ms、步长 0.5 ms）。修正后 `--post` 直接复用已求解 CSV，未重跑 53 分钟。

### 对 skill 的影响
- **口径边界（不得混用）**：M4 起动为 0.5 ms 步长（0.2 s/401 点），M3 为 0.05 ms（0.02 s/401 点）；稳态峰峰 6.1601 % vs 3.2266 % 是采样分辨率差异，不构成矛盾，T_avg 差 0.2705 N·m（1.08 %）。
- 起动曲线判据固化为五项：起点近零 / T_avg ∈[22.5,27.5] / t_settle 与 T_soft 一致 / 稳态峰峰 ≤10 % / 与冻结 baseline 对照 ≤0.5 N·m。
- 逐点对齐判定必须比较同一索引的时间值，不能用首点时间代表全体——同一 bug 在 `weekly_audit_snapshot.py` 与 `spm_m4_skew_start.py` 各出现一次，后续新增逐点平均脚本先对照此条。

---

## 2026-12-06

### 问题
- 队列 B1–B12 无 `TODO`（7 DONE / 2 NEED-DECISION / 3 BLOCKED），按协议第 7 条 §4 筛法提出 E13/E14/E15 三候选，取 E13「E8 修后效率闭环」执行。
- 遗留缺口：B1 已把 `P_cu` 修到 157.0004 W（12-04），但 E8 效率 94.8581 % 仍是修前数据（`e8_fea.json`），不得引用为新效率。
- 零成本补导出路径被证否：B1 工程 `SPM_8p48s_M1_b1_pad1248.aedt` 的 `CoreLossObjectIDs[0:]`、`ConsiderCoreLossEffectOnField=false`，CSV 只有 `stranded_loss`/`tq_load`；铁耗是求解期量，未分配对象时事后补导出拿不到。

### 根因
- Maxwell 21.1 的铁损必须在 `BoundarySetup` 模块以 `SetCoreLoss(objs, True)` 分配后**重解**才有 `CoreLoss(...)` 报告量；`oDesign.SetCoreLoss` 不存在（`AttributeError: ADispatchWrapper`），E8 账簿 I46 已记。
- 带运动设置的设计导出报告类别必须是 `"Transient"`；`e8e6` 账簿实测 `"Standard"` 下 `Moving1.Torque` 只导 1 点、`CoreLoss(StatorOuter)` 不出文件。
- `SetCoreLoss` 副作用把 `ConsiderCoreLossEffectOnField` 由 false 置 true（铁损参与场反作用迭代），这是修后 T_avg 与修前差异放大的来源，不是几何回退。

### 突破
- 新增根目录 `e8_post_b1_check.py`（不进 guard 冻结目录）与 AEDT 脚本 `D:/ANSYS_Run/e8_post_b1_solve.py`：复制 B1 修后工程 → `SetCoreLoss(["StatorOuter","RotorOuter"],True)` 回读均 1 → `ANALYZE_OK 1740.6s` → 一次导出 6 份 CSV（各 401 点，类别 `Transient`）。未重解已验证的其它 case，未改判据/几何/电流。
- 独立重算（末电周期 200 点，复用 `e8_loss_analysis`）：**T_avg 24.75645 N·m、P_cu 157.0004 W、P_fe 50.8380 W（定 50.7300 / 转 0.1080）、P_mech 3888.9 W、η 94.9265 %（修前 94.8581 %，+0.0684 pt）PASS_TARGET**。P_cu 与 B1 独立证据逐位一致；修前 `e8_fea.json` 原样保留未覆盖。证据 `projects/results/e8e6/e8_post_b1_pad1248.json`。
- 截图 `projects/results/figures/2026-12-06/e8_post_b1_torque_loss.png`（dpi180，双面板：401 点转矩 N·m + 三项损耗 W，单位齐全，由 CSV 绘制非屏幕截图）。当日未新建几何，故不产建模图，不以旧图冒充。
- 效率上界敏感性同步重算：`P_pm+P_stray=46.66 W` 时 η 降到 93.7997 %（PASS_MIN 边界），与修前 46.65 W 边界同量级。

### 对 skill 的影响
- 修后效率首次有 401 点 FEA 自证：E8 行今后引用 94.9265 %（`e8_post_b1_pad1248.json`），修前 94.8581 % 只作对照；消除"P_cu 修了但 η 用旧数"的口径债。
- E14（solve 模板补全全损耗导出）的导出表达式已实测：`Moving1.Torque`/`StrandedLoss`/`SolidLoss`/`CoreLoss`/`CoreLoss(StatorOuter)`/`CoreLoss(RotorOuter)` 一律 `Transient` + 401 点，可直接落模板，不需再试错。
- 口径边界（不得混用）：E13 是**单片无斜槽**（与修前 E8 同片），T_avg 24.75645 与斜槽 0.75 三片冻结基线 25.1466 不可直接比较；修后单片较修前单片 −0.87 % 是 y_pad 单变量 + 铁损场反作用结果，仍落 25±5 % 窗。
- η 94.9265 % **仍是上界**：`P_pm` 涡流开关未开（NOT_MEASURED）、`P_stray` 未建模（NOT_MODELLED），未经实测不得表述为"已确认达标"；距 93.8 % 目标余量 ≈ 41 W 额外损耗。

---

## 2026-12-07

### 问题
- 当日 P0 = E14（BACKLOG §8 唯一 `NEXT_P0`）：12-04 B1 暴露的缺口仍在——`run_motor.py::solve()` 用 `ipm_m3_load.build_solve_script` 只导 flux/tq，效率/损耗类 case 必须另写补导出脚本，且未分配 `CoreLoss` 的工程事后补导出拿不到铁耗（12-06 E13 实测）。
- 约束：`ipm_m3_load.py`/`spm_build.py`/`ipm_geom.py`/`slot_profile.py` 全在 guard 白名单（45 文件），`--freeze` 被视为"允许改冻结资产"，不得为省事重冻结；6 组参数脚本必须逐字不变。

### 根因
- solve 模板与建模脚本是两个独立产物：改导出集合只需换 solve 段生成函数，不必也不许碰 build 段。`ipm_m3_load.build_solve_script` 是冻结资产的被调函数，直接改它等于改冻结资产；正确做法是在根目录（非冻结）新增模板函数，只让 `run_motor.py::solve()` 改调用点。
- 报告类别：带运动设计用 `"Standard"` 只导 1 点转矩；E13 的 `export()` 对 `Transient`/`Standard` 做回退循环，E14 必须删除回退，否则任一条降级成"1 点"也不会报错。
- 进程 `rc=0` 只证明 AEDT 脚本跑完，`ExportToFile` 可能只写表头（401 点未落地）；判据必须落在"逐条数据行 ≥400"，且由求解脚本写 JSON 回传 CPython 侧，不能靠日志文本猜。

### 突破
- 新增 `run_motor.build_full_loss_solve_script()`：6 条 `Moving1.Torque`/`StrandedLoss`/`SolidLoss`/`CoreLoss`/`CoreLoss(StatorOuter)`/`CoreLoss(RotorOuter)` 全 `Transient`，每条 `csv_rows >= 400` 才 PASS；求解前 `oB.SetCoreLoss(["StatorOuter","RotorOuter"], True)` 并回读 `GetCoreLossEffect`/`GetCoreLossEffectOnField`；导出结果写 `<csvdir>/full_loss_export.json`。`solve()` 读 JSON 判 `ANALYZE_DONE`/`EXPORT_FAIL`，缺 JSON 或任何一条不足 400 即 FAIL，写进 `param_<case>_summary.json`。
- 护栏不做"看起来没改"的主观断言：`tests/test_run_motor.py` 锁 6 组代表 case 的 build 脚本 SHA-256（baseline/stator/slot/winding/rotor/execute），并用 mock `oDesktop/oDesign/ReportSetup` 真正执行生成的脚本——401 行全 PASS、5 行全 FAIL、`SetCoreLoss` 确实发生在 `Analyze` 之前。单文件 15→23 passed；guard 白名单未动、未 `--freeze`。
- 回归用 12-06 六份 401 点 CSV（未跑 AEDT）：各 401 数据行、表头表达式逐字匹配；`e8_post_b1_check.py --post` 复算 η **94.9265 % PASS_TARGET**（T_avg 24.75645 / P_cu 157.0004 / P_fe 50.8380），`e14_regression_check.py` 写独立证据 `projects/results/e8e6/e14_regression_2026-12-07.json` 并出 dpi180 双面板图 `projects/results/figures/2026-12-07/e14_full_loss_regression.png`（转矩 N·m + 5 项损耗 W，`SolidLoss` 的 fW 按 1e-15 换算后同轴，未编造量级）。
- 全量门禁：pytest **698 passed / 3 skipped**、ruff `All checks passed!`、guard `FROZEN-ASSETS-OK`。证据 `projects/results/e8e6/e14_regression_2026-12-07.json`。

### 对 skill 的影响
- "一次求解拿全损耗"现已在参数化主链路（`run_motor.py` / `sweep_motor.py --run`）成立，消除 B1 缺口；效率/损耗类 case 不再需要另写补导出脚本。但 `spm_m3_load.py`/`spm_skew_slices.py` 等冻结脚本仍用旧 flux/tq 模板，属未覆盖边界，不得宣称全库统一。
- 新增模板改变了物理口径：`SetCoreLoss` 把 `ConsiderCoreLossEffectOnField` 置 true（铁损参与场反作用），与 E13 修后单片同口径；新 case 的 T_avg 不能与 12-06 之前未分配铁损的旧 case 直接比较。
- 判据硬化沉淀：`rc=0` 不算成功，`full_loss_export.json` 的 6×PASS + 6×401 行才算；后续新增导出量沿用"模板内逐条计数 + JSON 回传"模式，不再用日志正则。
- E15 接棒（Bg 0.6040 T < 0.70 T）：当日未跑新 AEDT，不占主预算的约定仍生效；η 94.9265 % 仍为上界（`P_pm` NOT_MEASURED / `P_stray` NOT_MODELLED），口径未变。

---

## 2026-12-08

### 问题
- 当日 P0 = E15（BACKLOG §8 唯一 `NEXT_P0`）：G4 Bg 0.603967 T < 0.70 T 窗，历史多日以"几何侧诊断"列为遗留但从未做敏感度证据链。
- 约束：SPM A 方案基线（t=0.65/极弧0.90/cps8）已冻结为 25 N·m 主线；`spm_build.py`/`ipm_geom.py` 等在 guard 白名单不可改；判据 `BG_RANGE` 不可动；实验须单变量。

### 根因
- Bg 由气隙磁路主导，定子槽参数只通过 Carter 系数修饰：解析预筛（三轴）证明 Bs0 1.0→2.0 最多 +9.86%（0.604→0.664，仍不足），气隙 0.675→0.55 才 0.695 且低于 `g_min_worstcase=0.5470`（B12 公差链，机械不可行）。真正可动的单变量只剩磁钢厚度 t。
- `spm_sizing_calc.bg_cal` 用 t=2.38 单点校准，解析在 t=0.65 高估约 3.8%、在 t=0.81 高估 3.075%——解析外推不能直接当 FEA 结论，这正是"必须真机验证"的根因。
- t 加厚同时抬 BEMF（∝N·Bg），t=0.81 时 BEMF 151.41 V 已超 145 窗——单变量 t 路线即便 Bg 达标也会破坏 BEMF 判据，这是双变量（t×极弧）才能解的耦合。

### 突破
- 写根目录 `g4_bg_diagnose.py`（不进 guard 冻结目录）五段：`--prescreen` 三轴 JSON、`--gen` 单变量建模/求解脚本、`--build/--solve` 真机、`--check` 独立重算 + dpi180 三面板图。冻结资产零改动、未 `--freeze`。
- 真机验证：M1 `VALIDATE_OK`（PM 20.8879→25.9838 mm²、气隙环 98.2489/Band 6694.6598 逐位不变证定子侧零动），M2 `ANALYZE_OK 1389.7s`、gap 181/tooth 46/yoke 91 点全导出；Bg **0.603967→0.678524 T（+12.345%）仍未达 0.70 → FAIL**，判据未改、失败留档。
- 门禁：ruff `All checks passed!`、guard `FROZEN-ASSETS-OK`、dual_track `OVERALL: PASS`。证据 `projects/results/ipm8p48s/g4_bg_{prescreen,t081_check}_2026-12-08.json`，图 `projects/results/figures/2026-12-08/g4_bg_t081_401pt.png`。

### 对 skill 的影响
- G4 Bg 从"遗留 FAIL 数字"升级为**有完整单变量证否链的诊断项**：三轴筛法（Carter 槽口 / 气隙公差 / 磁钢厚度）+ 真机落点，成为后续同类磁路诊断的模板；解析筛选先行可避免把 401 点预算浪费在已被机械公差/物理上限排除的轴上（直接落 BACKLOG §0 "有效 case 率"与"减少无效 FEA"）。
- 解析 Bg 模型在 0.65/0.81 两点系统高估 3.1–3.8%，E18 将用两点真机重标定 `spm_sizing_calc.bg_cal`，以后 Bg 外推误差目标 <1%。
- 口径边界：E15 是单片无斜槽 t=0.81 空载场探针，Bg 0.6785 与斜槽三片冻结基线不可直接比较；BEMF 151.41 V 超窗属 t 加厚副作用，不通过降匝数掩盖（那会动 25 N·m 主线）。
- E16 接棒（Bg 双变量 t×极弧）：须同时满足 Bg 0.70–0.90 T 与 BEMF 118–145 V；η 94.9265 % 仍为上界，口径未变。

---

## 2026-12-09

### 问题
- 当日 P0 = E16（BACKLOG §8 唯一 `NEXT_P0`）：E15 单变量 t 证否后，须以 t×极弧双变量同时满足 Bg ∈ 0.70–0.90 T 与 BEMF ∈ 118–145 V 双判据。
- 约束：SPM A 方案基线（t=0.65/极弧0.90/cps8）为 25 N·m 主线；`spm_build.py`/`ipm_geom.py` 在 guard 白名单不可改；判据 `BG_RANGE`/`BEMF_RANGE` 不可动；双变量仅 t + 极弧（E16 授权特例），其余继承基线。

### 根因
- BACKLOG §8 E16 原假设"极弧 0.90→0.92/0.94 增每极磁通"方向错误：真机两点 BEMF/Bg 比 223.56/223.15（差 0.18%）证明极弧不变时 BEMF∝Bg，t 加厚已把 BEMF 推到 151.41 V（t=0.81），再增极弧只会更超窗。唯一可行方向是 t 加厚 + 极弧减小。
- 线性外推 Bg(t) 在 t 大时高估（E15 解析在 t=0.81 高估 3.075%）；必须用凹饱和模型 `Br·t/(t+μr·g)` + 真机两点最小修正因子 BF_CORR=0.96186，保证两点回代不高估。
- **降极弧对 BEMF 的抑制力远弱于线性**：真机三点 BEMF/Bg 在 arc=0.90 时 223.36、arc=0.74 时 206.66，极弧降 17.78% 仅使该比降 7.47%（线性预期的 42%）。`BEMF∝Bg×极弧` 在极弧大幅下降时失效——这是双判据无法同时满足的真实根因，不是解析选型失误。证据 `projects/results/ipm8p48s/g4_bg_dual_t096a074_check_2026-12-09.json` 的 `bemf_arc_diagnosis` 字段。

### 突破
- 新增根目录 `g4_bg_dual_diagnose.py`（`--prescreen/--gen/--build/--solve/--check` 五段）与 `tests/test_g4_bg_dual.py`（10 passed）；判据全引用 `ipm_m2_check.py`，冻结资产零改动、未 `--freeze`。
- 凹模型 64 点网格 28 可行，选 t=0.96/arc=0.74（core_od 89.73）。M1 `VALIDATE_OK 33.0s`（PM 面积 20.8879→25.2858 mm² +21.1%，气隙环/Band 逐位不变证定子侧零动）；M2 `ANALYZE_OK 1097.9s`、gap 181/tooth 46/yoke 91 点全导出（`rows=0` 是历史已知带引号表头误判，实际 CSV 402 行）。
- **Bg 0.603967→0.731330 T（+21.1%）PASS 0.70–0.90 窗**——E15 单变量证否后首次真机破局，解析 0.7263 误差仅 +0.69%（凹模型 + 保守修正成功）；BEMF 151.1382 V FAIL（超窗 6.14 V）；齿槽 2.0485 N·m FAIL（遗留）；B_tooth 1.1549 / B_yoke 1.1283 PASS。判据未改、失败留档。证据 `projects/results/ipm8p48s/g4_bg_dual_{prescreen,t096a074_check}_2026-12-09.json`，图 `projects/results/figures/2026-12-09/g4_bg_dual_t096a074_401pt.png`（dpi180 双面板）。
- 门禁：新脚本/测试 ruff `All checks passed!`、pytest 10 passed（单文件）。

### 对 skill 的影响
- G4 Bg 从"单变量证否"升级为**双变量部分成功**：Bg 窗已突破（0.7313 T），证明"解析预筛 + 真机落点"的筛法能减少无效 FEA（直接落 BACKLOG §0 有效 case 率与减少人工介入）。凹饱和模型 + 真机保守修正（BF_CORR）成为 Bg 外推的标准写法，误差从 3.1% 降到 0.69%。
- BEMF 极弧抑制系数 0.9253（arc 0.90→0.74）是**新沉淀的真机事实**，推翻"降极弧线性压 BEMF"的简化；E17 须再取一点确认曲率，并走 cps 降匝路线。做任何"Bg 达标同时 BEMF 回窗"的方案，都不能再靠降极弧，须靠降匝数或降电流。
- **引用更正（12-09 追加）**：上文原写"BEMF∝N 严格线性，12-04 I3 已证"属过度引用——I3 账本只证 cps=10 定源（BEMF 127.7440 V），未做 cps 8→7 对照。真实依据是 `ipm_m2_check.turns_backcalc`（N_ph=16·cps，BEMF∝N_ph 线性反推）+ E16 真机 BEMF 151.1382 V；反推 cps 7 = 132.246 V 是窗内**唯一整数解**（cps 6=113.35 低、cps 8=151.14 高）。证据 `e17_cps_prescreen_2026-12-09.json`。
- 口径边界：E16 是单片无斜槽双变量空载场探针，Bg 0.7313 与斜槽三片冻结基线不可直接比较；BEMF 151.14 V 超窗属 t 加厚副作用，不通过改判据或删数据掩盖。25 N·m 冻结基线未动，t=0.96 若转负载须重算电流（Bg 抬升使 Kt 变），标 assumption=待验证。
- E17 接棒（BEMF 极弧抑制曲率 + 降匝双路径）；η 94.9265 % 仍为上界（`P_pm` NOT_MEASURED / `P_stray` NOT_MODELLED），口径未变。

---

## 2026-12-10

### 问题
- 当日 P0 = E17（BACKLOG §8 唯一 `NEXT_P0`）：E16 已把 Bg 0.603967→0.731330 T 推进 0.70–0.90 窗 PASS，但 BEMF 151.1382 V 超 145 上限 FAIL。E17 须在维持 Bg PASS 的同时把 BEMF 压回 118–145 V，双判据同时满足。
- 约束：SPM A 方案 25 N·m 冻结基线（t=0.65/极弧0.90/cps8）不动；`spm_build.py`/`ipm_geom.py` 在 guard 白名单不可改；判据 `BG_RANGE`/`BEMF_RANGE` 不可动；失败留档。

### 根因
- E16 实证已证否"降极弧压 BEMF"的线性模型：真机三点 BEMF/Bg 比在 arc=0.90 为 223.36、arc=0.74 为 206.66，极弧降 17.78% 仅使该比降 7.47%（线性预期 42%）。`BEMF∝Bg×极弧` 在大幅降极弧时失效——继续降极弧收益极低，且会牺牲每极磁通。
- 唯一有效杠杆是降匝数 cps：BEMF ∝ N_ph（N_ph=16·cps），cps 8→7 线性降 12.5%。依据 `ipm_m2_check.turns_backcalc` + E16 真机反推锁定 cps=7 为窗内唯一整数解（cps 6=113.35 低、cps 8=151.14 高）。**不引用 12-04 I3"BEMF∝N 严格线性已证"**——I3 只证 cps=10 定源，未做 8→7 对照（12-09 已更正三处）。
- Bg 由气隙磁路主导、与匝数解耦；Bg 峰对极弧不敏感（极轴离贴片边缘远），故 arc 0.74→0.82 预计 Bg 维持 ~0.7313 T，标 assumption=待验证，由本轮真机确认。

### 突破
- 新增根目录 `e17_bemf_cps_diagnose.py`（`--prescreen/--gen/--build/--solve/--check` 五段）与 `tests/test_e17_bemf_cps.py`（13 passed）。曲率 ratio 模型（真机三点 `[0.74,0.90]` 线性插值）替换 E16 被证否的 `BEMF∝arc` 线性模型；判据全引用 `ipm_m2_check.py` 未改、冻结资产零改动、未 `--freeze`。
- 解析预筛：ratio 曲率复现 E16 实证（arc 降 17.78% → ratio 降 7.474%），arc=0.82/cps=7 预测 BEMF 137.5874 V（余量 7.41 V）、Bg 0.731330；7/15 组合可行。
- 真机 t=0.96/arc=0.82/cps=7：M1 `VALIDATE_OK 31.1s`（PM 面积 28.0159 mm²、气隙环/Band 逐位不变证定子侧零动）；M2 `ANALYZE_OK 1003.2s`、gap 181/tooth 46/yoke 91 点全导出、flux/tq 各 402 行。
- **核心双判据首次同时达成**：Bg **0.736933 T PASS**（解析误差 +0.766%，arc 增大略升 0.77% 证 Bg 对极弧不敏感）、BEMF **139.5534 V PASS**（解析误差 +1.429%，E16 151.14→139.55 降 7.66%）；B_tooth 1.1519 / B_yoke 1.1775 PASS。全项 verdict=FAIL 仅因齿槽 1.6639 N·m 遗留（E16 为 2.0485，本轮改善 18.8%），不属 E17 验收范围。证据 `projects/results/ipm8p48s/e17_{bemf_cps_prescreen,t096a082c7_check}_2026-12-10.json`，图 `projects/results/figures/2026-12-10/e17_t096a082c7_401pt.png`（三面板 dpi180）。

### 对 skill 的影响
- G4 Bg 攻关从"部分成功"（E16 Bg 达标/BEMF 超窗）升级为**双判据全绿**：证明"解析预筛 + 真机落点 + 单变量杠杆"的筛法能减少无效 FEA（直接落 BACKLOG §0 有效 case 率与减少人工介入）。25 N·m 设计点的磁路侧前置条件（Bg 窗 + BEMF 窗）首次同时满足。
- **极弧抑制曲率 0.42 系数成为标准写法**：`ratio(arc)=BEMF/Bg` 在 [0.74,0.90] 区间近似线性，arc 降 17.78% 只换 ratio 降 7.474%；以后任何"降极弧压 BEMF"的方案都不能用线性模型（会严重高估收益），须用真机三点 ratio 插值。cps 降匝是唯一有效杠杆。
- 反自演纪律再验证：解析只筛选（Bg 误差 +0.766%、BEMF +1.429%），真机 CSV 独立重算填结论；全项 FAIL 因齿槽遗留如实留档、判据未改、失败数据未删；`e17_core_objective` 字段明确区分"验收口径达成"与"全项仍有遗留"，避免把 FAIL 包装成 PASS 或反之。
- 口径边界：E17 是单片无斜槽双变量空载场探针，Bg 0.7369 与斜槽三片冻结基线不可直接比较；bg 对极弧不敏感 assumption 由 E16 0.731330→E17 0.736933（+0.77%）真机确认；t=0.96 若转负载须重算电流（Bg 抬升使 Kt 变），标 assumption=待验证不进本轮 FEA。齿槽 1.6639 FAIL 是 E16 遗留非本轮引入。E18 接棒（Bg 槽型轴单变量复核）；η 94.9265 % 仍为上界，口径未变。

---

## 2026-12-11

### 问题
- 当日 P0 = E18（BACKLOG §8 唯一 `NEXT_P0`）：A 方案槽型 Bs1=1.0/Hs2=16.5/yoke_min=12.0 中，肩高 Hs1 与槽深 Hs2 对 Bg 的单变量敏感度从未量化（E15 只算过槽口 Bs0 的 Carter 上限 +9.86% 不足）。E17 已把 Bg/BEMF 双判据推进到同窗（0.736933 T / 139.5534 V），但槽型轴仍是"继承基线"的未验证假设。
- 约束：SPM A 方案 25 N·m 冻结基线不动；`spm_build.py`/`ipm_geom.py` guard 白名单不可改；判据 `BG_RANGE`/`BEMF_RANGE`/`B_TOOTH_MAX`/`B_YOKE_MAX` 不可动；失败留档。E18 验收口径 B_yoke ≤1.45 严于脚本 1.50，两者都判、常量不改。

### 根因
- 一阶 Carter 系数只由槽口 Bs0 与气隙 g 决定。Hs1/Hs2 **不改 Bs0，也不改 g** ⇒ 一阶 ΔBg=0 是几何事实——这不是"槽型无影响"，而是"一阶路径不经过槽深/肩高"，二阶齿/yoke 饱和只能由真机判定。
- 二阶铁磁阻代理 `R_fe/R_gap ≈ g·μr·A_fe/(L_fe·A_gap)`（μr=1000 保守）预测 Hs2−10% 使 Bg **+8.90%**（槽深减浅、线圈面积降、铁磁阻降）。该代理只作排序、标 assumption=待验证。
- 机械可行性前置淘汰一半方向：Hs2+10%=18.15 使 yoke=10.35 < yoke_min=12.0，制造上不可行，不能为凑对称差分去跑。唯一可行 Hs2 方向是 −10%（yoke 增厚到 13.65）。

### 突破
- 新增根目录 `e18_slot_axis_diagnose.py`（`--prescreen/--gen/--build/--solve/--check` 五段）与 `tests/test_e18_slot_axis.py`（8 passed）。机械可行性前置（yoke_min / coil wall 0.20 / fill 0.78）先筛后跑，4 方向预筛拒 1 个，避免 1 次无效 FEA（直接落 BACKLOG §0 有效 case 率）。判据全引用 `ipm_m2_check.py`、冻结资产零改动、未 `--freeze`。
- 真机 t=0.96/arc=0.82/cps=7 上**只改 Hs2 16.5→14.85**：M1 `VALIDATE_OK 31.8s`（转子 core_od 89.73 / PM 面积 28.0159 / Band 6694.6598 / 气隙环 98.2489 逐位不变证单变量纯净）；M2 `ANALYZE_OK 1003.9s`，gap 181/tooth 46/yoke 91/flux+tq 各 402 行全导出（`rows=0` 仍是带引号科学计数表头的历史误判）。
- **Bg 槽型轴敏感度定量落地**：Bg **0.737117 T PASS**（E17 0.736933，单变量敏感度仅 **+0.0249%**）；BEMF **139.6039 V PASS**；B_tooth **1.1521 T PASS ≤1.65**；B_yoke **1.1185 T PASS ≤1.45**（E17 1.1775，**−5.0%**，yoke 增厚生效）。`e18_core_objective`（Bg AND B_tooth AND B_yoke）**PASS**；全项 verdict=FAIL 仅因齿槽 1.6678 N·m 遗留（E17 1.6639，非本轮引入）。证据 `projects/results/ipm8p48s/e18_{slot_axis_prescreen,hs1485_check}_2026-12-11.json`，图 `projects/results/figures/2026-12-11/e18_slot_axis_401pt.png`（三面板 dpi180）。
- **解析证伪（高价值）**：二阶铁磁阻上界预测 +8.90%，真机仅 +0.0249%——方向对、幅度严重高估（357×）。证明 Bg 由气隙磁路主导，槽型轴（槽深/肩高）对 Bg 近乎解耦；铁磁阻代理不可用于定量外推。Bs0/g 不变时一阶 Carter Δ=0 与真机一致。

### 对 skill 的影响
- G4 Bg 攻关从"磁钢/极弧主路"扩展到"槽型正交路"：真机 +0.0249% 定量确认槽深几乎不影响 Bg，而 B_yoke −5.0% 证明**槽深是独立调节轭部磁密、不牺牲 Bg 的杠杆**。这对后续"Bg 达标但 B_yoke 偏高"的工况给了明确单变量旋钮，不需要动磁钢/极弧/BEMF。
- 单变量敏感度方法论落地：解析只筛方向（一阶 Carter 定路径、机械可行性定可行域），真机只填一个数（+0.0249%），不拿代理值当结论。二阶上界 +8.90% 被真机证伪后如实写入 JSON `sensitivity` 字段，标 assumption=待验证（−10% 单点、+10% 机械不可行、无法对称差分），不删代理模型、不改判据。
- 反自演纪律再验证：Hs2−10% 使线圈面积 20.726→16.352 mm²（−21.1%）、槽面积 −12.1%，如实记为副产品，本轮空载磁路诊断 BEMF 由 cps=7 决定、铜耗不进判据，标 assumption=待验证；不把副作用包装成收益。齿槽 FAIL 是 E16/E17 遗留，如实留档。
- 口径边界：E18 是单片无斜槽空载场探针，Bg 0.737117 与斜槽三片冻结基线不可直接比较；25 N·m 冻结基线未动；t=0.96 若转负载须重算电流（Bg 抬升使 Kt 变），标 assumption=待验证不进本轮 FEA。E19 接棒（Bg 解析模型重标定）：须把"槽型轴解耦、不再用铁磁阻代理外推"写进 `spm_sizing_calc.py`，误差目标 <1%；η 94.9265 % 仍为上界，口径未变。

---

## 2026-12-12

### 问题
- 当日 P0 = E19（BACKLOG §8 唯一 `NEXT_P0`）：Bg 解析外推误差 3.1%（E15 实测单点校准 t=2.38 高估 3.075%），要求压到 <1%；BEMF 极弧误差 <2%；纳入 E18 新证据（槽型轴二阶铁磁阻代理 +8.90% 被真机 +0.0249% 证伪），Bg 解析模型须显式声明槽型轴解耦、不再用铁磁阻代理外推。
- 约束：SPM A 方案 25 N·m 冻结基线不动；guard 白名单不可改；判据 `BG_RANGE`/`BEMF_RANGE` 不动；失败留档。**实测发现口径冲突**：验收原文要求「新系数写进 `spm_sizing_calc.py`（非冻结）」，但该文件在 `guard_baseline.json` 45 项冻结名单内——非冻结描述已过时。

### 根因
- 单点校准 `K = Bg_meas(2.38)/bg_analytic(2.38) = 1.067146` 把 t=2.38 的误差当成全区间常数；三点真机证明该 K 在 t=0.65/0.81/0.96 分别高估 +3.965%/+3.172%/+3.251%，是系统性偏差而非随机噪声。凹模型 `Br·t/(t+μr·g)` 的形状本身正确（E16 证线性外推在大 t 高估），错的是乘性系数。
- 旧 BEMF 极弧模型 `arc/0.90` 线性假设被 E16/E17 真机证伪：极弧 0.90→0.74 降 17.78%，ratio=BEMF/Bg 仅降 7.474%（线性预期的 42%）。真实抑制力必须用真机 ratio 两点插值，不能用极弧线性比例。
- E18 证伪的铁磁阻代理 `R_fe/R_gap` 给出 Hs2−10% → Bg +8.90%，真机仅 +0.0249%（高估 357×）；Bg 由气隙磁路主导，槽型轴（槽深/肩高）对 Bg 近乎解耦，任何解析外推不得再让槽型变量进入 Bg 表达式。

### 突破
- 新增根目录 `e19_bg_model_recalib.py`（`--recalib/--show`，纯解析零 AEDT）与 `tests/test_e19_bg_model_recalib.py`（9 passed）。Bg 形状固定，过原点最小二乘重标定单系数 **K=Σ(raw·Bg)/Σ(raw²)：1.067146→1.031885（−3.304%）**，三点误差 **+0.530%/−0.237%/−0.160%（max 0.530% <1%）**；E16 的 BF_CORR=0.96186 保守修正被三点最小二乘取代，不再依赖单点。
- BEMF 极弧系数改为真机 ratio 两点插值（R90=223.356435 / R74=206.662201），替换被证否的 `arc/0.90`。三点全模型误差 +0.439%/−0.146%/−0.160%；**E17 arc=0.82/cps=7 未参与拟合**的独立验证点 ratio −0.653%、BEMF −1.567%，均 <2%。`bg_model(t,k)` 签名只吃 t/k，`SLOT_AXIS_NOTE` 显式声明槽型轴解耦与铁磁阻代理被证伪。证据 `projects/results/ipm8p48s/e19_bg_model_recalib_2026-12-12.json`，图 `projects/results/figures/2026-12-12/e19_bg_model_recalib_3panel.png`（三面板 dpi180，Microsoft YaHei 实测可用、无缺字）。
- 口径冲突按红线处置：不改冻结的 `spm_sizing_calc.py`、不 `--freeze`、不动 guard 白名单；新系数落根目录非冻结模块 + 护栏测试，`scope_note` 标 `assumption=待验证` 交周检裁定。判据未改、失败数据未删、零 FEA。

### 对 skill 的影响
- Bg/BEMF 解析模型从「单点校准 + 线性极弧」升级为「三点最小二乘 + 真机 ratio 曲率」，直接落 BACKLOG §0「有效 case 率 ≥70%」：后续预筛用误差 <1% 的 Bg 模型和 <2% 的极弧模型，减少因解析高估导致的无效 FEA（E15 单点校准曾把 t=0.81 预测成 0.70005 真机只有 0.678524，误导一次 401 点方向）。
- 反自演纪律再验证：三点真机值全部从既有 401 点证据 JSON 实读（t=0.81/0.96 走 JSON、t=0.65 走嵌入并标 `source=embedded`），不用解析值填 FEA；E17 点完全未参与拟合，作为独立外推验证，避免「拟合点自证」。
- 冻结红线优先级高于验收口径字面描述：当任务书写的「非冻结」与 guard 实测冲突时，选最合理路径（非冻结新模块 + 护栏），把偏离写入 JSON `scope_note` 与账本，不擅自 `--freeze` 或改冻结文件。这是「全程自主、不问用户」前提下的可审计处置方式。
- 口径边界：本轮纯解析零 AEDT，Bg 真机为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽，不与斜槽三片 25 N·m 冻结基线直接比较；t=0.96 负载电流重算（Kt 变）仍标 assumption 未做。齿槽 1.6639 N·m FAIL 是 E16/E17 遗留（E18 1.6678），不属 E19 验收范围。§8 队列取空，按 §4 提 E20（齿槽闭合 3×401 点）/E21（负载电流重算）/E22（预筛链接入）三候选，E20 12-13 接棒；η 94.9265% 仍为上界口径未变。

---

## 2026-12-13

### 问题
- 当日 P0 = E20（BACKLOG §8 唯一 `NEXT_P0`）：E17 黄金点 t=0.96/arc=0.82/cps=7 的 Bg 0.736933 T / BEMF 139.5534 V 双判据已 PASS，但齿槽（tq_noload 峰峰）1.6639 N·m > 1.25 N·m FAIL——这是 E16/E17/E18 全项 verdict=FAIL 的唯一遗留项。要求斜槽 0.75 压齿槽 ≤1.25，同时维持 Bg/BEMF 双窗不动。
- 口径冲突：验收模板文字含"电流相位逐片补偿 Δ_elec=Δ_mech×4"（负载斜槽做法），但 E20 是**空载**齿槽/BEMF/Bg，无施加电流，该补偿项不适用。按最高优先级自主准则选最合理路径：各片转子位置天然差 Δ_j（电角 Δ_j×4），齿槽/磁链/BEMF/探针皆为转子位置函数，三片同一时刻逐点平均即斜槽空间平均；标 `phase_note` + `assumption=待验证`，写入 JSON 交审计。
- 硬约束：SPM A 方案 25 N·m 冻结基线不动；guard 白名单不可改；判据 `BG_RANGE`/`BEMF_RANGE`/`COGGING_MAX_PCT` 全引用 `ipm_m2_check.py` 未改；失败留档不删数据。

### 根因
- 齿槽 1.6639 N·m 来自 E16 t×极弧双变量攻关时 t 加厚（0.65→0.96）使磁钢面积 +21.1%，气隙磁密谐波幅值抬升，齿槽随之增大（E15 t=0.81 时 1.8963，E16 arc=0.74 时 2.0485，E17 arc=0.82 降至 1.6639 但仍超 1.25）。这是磁路优化（Bg 进窗）的副作用，非新引入缺陷。
- 降极弧已证只能小幅改善齿槽（arc 0.74→0.82 降 18.8%），继续降/升极弧会破坏 BEMF 窗，不可行；唯一不碰磁路双判据的正交旋钮是**轴向斜槽**——SPM 冻结基线已实证同法把峰峰 14.08%→3.29%、IPM 也证 14.08%→3.2855%，对直流转矩几乎不降。
- 斜槽抑制机理：对 h 次电角谐波衰减 `k_h=sin(hγ/2)/(hγ/2)`，γ=0.75×7.5°×4=22.5° 电角；齿槽主次 h=12（48 槽/8 极）k≈0.300，BEMF 基波 h=1 k≈0.9936。解析只筛选，真机为准。

### 突破
- 新增根目录 `e20_cogging_skew_diagnose.py`（`--prescreen/--gen/--build/--solve/--check` 五段）与 `tests/test_e20_cogging_skew.py`（7 passed + 1 skipped）。在 E17 黄金点 t=0.96/arc=0.82/cps=7 上只加一个变量轴——斜槽 0.75（3 片机械角 [-2.8125, 0, +2.8125]°），几何逐位冻结（core_od 89.73 / pm_t 0.96 / arc 0.82 / cps 7 / 气隙环 98.2489 / Band 6694.6598）。三片 M1 全 `VALIDATE_OK`（35.9/39.8/40.4s），M2 全 `ANALYZE_OK`（1364.7/1437.0/968.9s），各 9 份 CSV（flux/tq 402 行、gap 181/tooth 46/yoke 91 点）。
- **三片同时刻逐点平均 + 独立重算**：齿槽峰峰 **1.6639→0.5284 N·m（−68.246%，2.113% ≤5%）PASS**；Bg **0.735523 T PASS**（vs E17 −0.191%，斜槽空间平均几乎不动极下磁通）、BEMF **136.9482 V PASS**（vs E17 −1.867%，基波斜槽衰减 k1≈0.9936 实测落 118–145 窗）、B_tooth 1.1523 / B_yoke 1.1734 PASS。**5 项判据全 PASS——E16 转入 Bg 攻关（12-08）以来首次全项绿灯**，此前 E16/E17/E18 全项 verdict=FAIL 唯一因齿槽遗留，本轮闭环。证据 `projects/results/ipm8p48s/e20_cogging_skew_2026-12-13.json`，图 `projects/results/figures/2026-12-13/e20_cogging_skew_401pt.png`（双面板 dpi180，单位齐全、无缺字）。
- 解析预筛与真机闭合：`k_h=sin(hγ/2)/(hγ/2)`，γ=22.5° 电角，k_cog(h12)=0.3001→齿槽预测 0.4993（真机 0.5284，误差 +5.8%）、k_bemf(h1)=0.9936→BEMF 预测 138.6584（真机 136.9482，−1.23%）。解析只筛选方向/量级、真机填结论，不拿代理值当 FEA 结果。
- **踩坑（已修并固化回归）**：CSV 三片平均函数首版用 `any(ch.isalpha())` 判表头，但科学计数 `4.6302500000000003e-02` 含字母 `e`，会被误判成表头令三片平均静默失效（等于只取片0、齿槽压不下来）。改为 `float(first)` 可解析性判定；用 E17 单片 CSV 复制成三片做 dry-run，逐位复现 Bg 0.736933 / BEMF 139.5534 / 齿槽 1.6639（差异 <0.01%），确认平均函数非 no-op 后才放行真机。`rows=0` 日志仍是带引号科学计数表头误判（历史坑），实际各 402 行。

### 对 skill 的影响
- 空载斜槽方法论落地：明确"空载无电流 ⇒ 无电流相位补偿项"——各片转子位置天然差 Δ_elec=Δ_mech×4，齿槽/磁链/BEMF/场探针皆为转子位置函数，同一时刻逐点平均即斜槽空间平均。这是对负载斜槽模板（需补电流相位）的正交分支，写进 JSON `phase_note` 标 `assumption=待验证`，纠正了验收模板文字的口径冲突，避免后续误加相位补偿得到假不变量。
- 新增可复用的**三片 CSV 逐点平均**原语（`average_slice_csvs`）：表头原样、坐标列取片0、值列取均值，dry-run 恒等校验（三片相同→逐位复现单片）作为放行门槛。任何"多切片平均"类任务（斜槽/ Windage / 多角度统计）可直接复用，且自带 no-op 防呆。
- 直落 BACKLOG §0 数字：E20 用 1 组解析预筛 + 3 次 401 点（1 个设计轴），把困扰 3 天的齿槽遗留一次闭环，有效 case 率保持（预筛命中 +5.8% 量级正确）；人工介入 0 次（全程自动推进、无 NEED-DECISION）。至此 Bg/BEMF/齿槽三项核心判据全部真机 PASS，25 N·m 冻结基线未动。
- 口径边界：E20 为空载斜槽（Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照、3 切片近似非连续斜槽真解），不与斜槽三片 25 N·m 冻结基线直接比较；t=0.96 负载电流重算（Bg 抬升使 Kt 变，现应基于斜槽版 BEMF 136.9482 V）仍标 `assumption=待验证` 未做——E21 接棒（12-14）。η 94.9265% 上界口径未变。判据未改、失败数据未删、冻结资产零改动、未 `--freeze`。

### 追加：16:56 一次性周检（f71f3b71，覆盖 12-08~12-13）

**问题（本周最大盲区）**
- CI 连续红**未被每日完成判据捕获**——每日 prompt 只看 pytest/ruff/guard 本地三门禁，无 CI 核验行，连推红 CI 仍报"完成"。这是流程级监控盲区，不是某天某人的疏忽。12-09~12-12 四个完整 run failure；周检结束前 E20 run `49089721320` 也转 failure（连红延至 5 个完整 run）；本次周检 commit 的 run `49092317474` queued。
- 12-13 修复：每日 prompt（`74244a4a`）回复格式新增 `CI 状态：<run id> <success/failure/pending>` 行 + 【CI 核验纪律】4 条（API 查 run / failure 列 job 名 / 未绿不得称完成 / 未解决失败写明）；周检触发方式改为一次性任务 `f71f3b71`（周检本体 `386a03a5` 保持 PAUSED 不动），CI 状态列置周检报告最前。

**根因（CI 第二类问题，已定位但未修）**
- run `48961523700`（`a81040b`）16 jobs：5 failure（py3.10 三平台 + ubuntu/macos 的 py3.11）、1 cancelled（windows py3.11）、9 success（py3.12×3 + py3.13×3 + build/lint/mypy）、1 skipped（smoke）。
- 本地 py3.11 隔离 venv（pytest 8.4.2）复现 `6 failed, 746 passed, 3 skipped`。6 个失败同一根因：`gen_maxwell_model.check()` 逐字比对生成物与冻结基线时，`coil_pts` 一个几何零坐标在 py3.10/3.11 依赖组合下输出 `-0.000000`，磁盘基线是 `0.000000`，单字符 `-` 差异。数值等价（`−0.0 == 0.0`），非几何错误。
- 关键判别：`-0.0` 的 `%.6f` 格式化在 3.11/3.12/3.13/3.14 **完全一致**——不是解释器版本行为，是 CI 各版本独立解析依赖（py3.10/3.11 装 numpy 2.4.6 / matplotlib 3.11.2）导致生成几何的坐标符号位不同。这是**依赖版本漂移**，不是纯 Python 版本问题。
- 未修理由：根治点 `scripts/main.py:418` 在 guard 45 项冻结白名单内，需明确授权解冻；测试侧规范化会弱化"逐字比对"护栏，违背 12-09 `58db9e7`"不许借 skip/放宽掩盖真偏差"纪律。**不写"CI 已修复"**。

**突破（本周工程）**
- E16 Bg 0.603967→0.731330 T PASS（BEMF 151.14 FAIL 留档）；E17 Bg 0.736933 + BEMF 139.5534 双 PASS；E18 Hs2−10% 单变量 Bg 仅 +0.0249%，证伪铁磁阻代理（预测 +8.90%，高估 357×）；E19 Bg 解析 K 1.067146→1.031885、误差 3.97%→0.53%、E17 点独立外推 ratio −0.653%；E20 斜槽 0.75 三片 ×401 点齿槽 1.6639→0.5284 N·m PASS，5 项判据首次全绿。四项 JSON/图/401 点（CSV 402 行实读）、判据未改、失败留档、图带单位全部核对通过。
- 基线纠偏：任务书按 `a81040b` 写"齿槽 1.6639 唯一 NEXT_P0"，实际开工 HEAD `94e6b7d`（E20 已 DONE），唯一 `NEXT_P0` 已是 E21。

**对 skill 的影响**
- 新增护栏知识：**生成物逐字比对对浮点负零符号位敏感**，跨依赖版本会产生 1 字符漂移而数值不变——写进账本 top3（CI-1），修复须在冻结脚本侧规范化或 pin CI 依赖，二者都需授权。
- BACKLOG 按 ROI 重排：CI 项（NEED-DECISION，需授权）插到 E21 之前；E21 保持唯一 `NEXT_P0`（负载电流重算不依赖 CI，可照常推进）。
- 反自演（357× 证伪、E19 独立验证点、`source=embedded`）、口径债（η 94.9265% 上界、负载电流未重算）本周均无违规；推送透明度 git 层面每日已 push 可证，回复文本层 push 行因历史回复不可检索记为"待人工抽查"，CI 行 12-13 新增不追溯。
- 证据：`docs/WEEKLY_AUDIT_2026-12-13.md`、`docs/weekly_audit.json`、`docs/CLEANUP_REPORT_2026-12-13.md`。

## 2026-12-14（13:30 触发，~14:55 完成）— E21 负载电流重算闭合：25.2261 N·m 四项全 PASS

### 问题
- 唯一 `NEXT_P0`=E21：E16–E20 全程把 t=0.96 的负载电流标 `assumption=待验证`（Bg 抬升使 Kt 变，旧 Imax 13.856 A 属 t=0.65 冻结基线）。E20 空载齿槽已闭合、5 项全绿，但从未在负载上确认电流口径。
- CI 续红：最新 run `49092383481`（HEAD `eafe949`）**4 failure**（macos/ubuntu × py3.10 + macos/ubuntu × py3.11，均在 `Run pytest with coverage`）+ windows py3.10/3.11 两个 cancelled（concurrency 取消，非通过）；smoke skipped（needs test 绿）。历史根因结论写在 `docs/WEEKLY_AUDIT_2026-12-13.md`。

### 根因
- 电流口径：旧 Imax 是 t=0.65 基线的定源值，t=0.96 使 Bg 0.604→0.736、Kt 随之变化。按 E20 斜槽实测 BEMF 136.9481898 V 用仓库 `ipm_m3_load.imax_from_bemf` 反推 **Imax 13.545548 A**（`imax_formula` 13.517530 A 交叉校验，差 0.2073%），不是手工凑数。
- **CI 根因被独立复核推翻**：`docs/CI_INDEPENDENT_REVIEW.md`（12-13 MiniMax 独立复核）逐条实测——`scripts/` 对 numpy/matplotlib/scipy **零 import**，几何链路 100% 纯 stdlib，"pin 依赖版本可修"不成立。真分叉点是 **CPython 3.12 起 `sum()` 改用 Neumaier 补偿求和（gh-100425）**：`scripts/slot_profile.py:137` `mean_centroid()` 在 3.10/3.11 得 `cy=-1.69e-16`、3.12+ 得 `0.0`，槽底对称点在 3.11 是 `-2.025e-17`（真负数，**非**符号位零，`math.copysign` 判据 False），被 `scripts/main.py:418` `%.6f` 渲染成 `-0.000000`，与磁盘 `geometry.py:188` / `build_25Nm_SPMSM.py:331` 的 `0.000000` 逐字不等，触发 6 个生成物 drift 测试 FAIL。症状/数量/位置原结论对，归因错。

### 突破
- **E21 四项判据全 PASS**：E20 几何逐位冻结（t=0.96/arc=0.82/cps=7/core_od=89.73/斜槽 0.75 三片机械角 ±2.8125°），唯一新变量=负载电流。6 次 AEDT 全 rc=0（BUILD 38.9/36.1s + SOLVE 各 26 min，合计 1h14m35s），每片 `tq_load.csv` 401 行、单位 `[NewtonMeter]` scale=1。逐片电流相位按 Δ_elec=Δ_mech×4 补偿（φ_abs=[78.75,90,101.25]°），三片同时刻逐点平均后独立重算：**T_avg 25.2261 N·m（22.5–27.5 窗）、峰峰 3.2801%（≤10%）、主谐波 h=12 0.7808%（≤5%）、跳变 1.2877%（≤15%）**。与 `spm_m3_skew_*` JSON 自述交叉核对一致。证据 `projects/results/ipm8p48s/e21_load_current_rediagnose_2026-12-14.json`，图 `projects/results/figures/2026-12-14/e21_load_current_401pt.png`（dpi180 双面板）。
- **assumption 转结论**：Bg/BEMF/齿槽（E20 空载口径）与负载转矩（E21）分表记账不混用；旧 Imax 13.856 不复用、新 Imax 经真机确认。此前 E16–E20 连续 5 天的口径债本轮闭合。
- **CI 方案 D 已执行（并发会话，用户授权，commit `b28caac`）**：本 AI 按红线未自主碰冻结资产；并发会话在用户授权后把 `scripts/slot_profile.py:134-137` `mean_centroid` 的 `sum()` 改 `math.fsum()`（1 行注释+1 行实现）+ guard 白名单哈希 1 行 diff，两个磁盘基线一字未动；本地 py3.11.15 隔离 757 passed/4 skipped（修前 6 failed/746 passed/3 skipped）。**CI 效果实测**：run `49208367396`（`b28caac`）失败 job **4→1**，仅 `Test (windows-latest · py3.10)` 在 `Run pytest with coverage` failure（job `151382000037`，日志 API 403 需认证），其余 14 job success/skipped（smoke 因 test 未全绿 skipped）。方案 A/C/B 弃用（治标+重生成 2 基线 / 无效 / 违 12-09 `58db9e7`）。本地 py3.10 隔离复现排查中。

### 对 skill 的影响
- 新增根目录 `e21_load_current_rediagnose.py`（`--prescreen/--check/--plot`，非冻结）+ `tests/test_e21_load_current.py`（6 passed）：钉死 E20 BEMF 真机溯源、Imax 由仓库函数反推（非手选）、几何继承 E20 冻结、负载相位补偿、判据引用未改、真机 JSON 一致性。冻结资产零改动、未 `--freeze`、判据未改、失败数据未删。
- 门禁：pytest **758 passed / 3 skipped**（752→758，+6）、ruff `All checks passed!`、guard `FROZEN-ASSETS-OK`、`HEAD==origin/main`。
- 直落 BACKLOG §0 数字：E21 用 1 组解析反推 + 3 次 401 点（1 个设计轴）闭合负载电流口径，有效 case 率保持（反推命中 +0.9% 量级），人工介入 0 次。至此 t=0.96 黄金点的空载磁路（E16–E20）与负载转矩（E21）全部真机 PASS，25 N·m 目标在 0.75 斜槽口径下确认。
- 口径边界：T_avg 25.2261 是 3 片负载斜槽平均值（非单片、非冻结 25 N·m 基线口径）；M4 起动、OD120 版仍按各自历史口径；η 94.9265% 仍是上界（P_pm NOT_MEASURED / P_stray NOT_MODELLED）。CI 仍红（1 job：windows py3.10），不得宣称"全部完成"——工程项完成，CI 待修。

---

## 2026-12-14（续）— E22 预筛链接入 + CI 第二根因确证

### 问题
- 当日唯一 `NEXT_P0`=E22（任务书写的 E20/`a81040b` 已过时，按"只认 BACKLOG 状态列"纪律以实测为准）。开工 HEAD==origin/main==`b28caac`（CI 方案D），工作树有 E21 全套未提交产出——昨日会话 commit 前中断，先固化 E21（commit `ff5e01e`，核验三片 tq_load.csv 各 402 行、独立复算 T_avg 25.2261 四项 PASS）。
- CI run `49208367396`（head `b28caac`，方案 D 后）16 job 仅 1 红：`Test (windows-latest · py3.10)`（job `151382000037`），日志 API 403。任务书要求 CI failure 必须列 job 名并排查，不许静默收工。

### 根因
- **CI 红 job 与负零漂移无关，是第二个独立 bug**：隔离 py3.10 全量复现 `2 failed, 756 passed, 3 skipped`，失败在 `tests/test_motorcad_bridge_mock.py::test_mock_matches_old_sizing_script[8,10]`，报 `Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers to initialize Python`。
- 真因：该测试第 90 行把子进程 `env` 清空成 `{"PYTHONIOENCODING":"utf-8","PATH":""}`。Windows CPython 3.10 缺 `SYSTEMROOT` 无法读系统熵源；3.11/3.12/3.13 有回退路径（同测试 2 passed）。判别证据：失败分布仅 windows+py3.10（负零问题是三平台 py3.10 + 两平台 py3.11），且受控实验补 `SYSTEMROOT` 后 py3.10 子进程 rc=0、老脚本正常输出。方案 D 的 fsum 修的是负零漂移，与此无关。

### 突破
- **E22 DONE（纯解析零 AEDT）**：新增根目录 `e22_prescreen.py`（非冻结，单一真源复用 E19 的 K/ratio + `ipm_m2_check` 判据）。`prescreen(tpm,cps,arc)` 给 Bg/BEMF 先验与 verdict（WORTH_FEA/SKIP_FEA，明确"非 FEA 结论"）。三点误差复现 Bg 0.530%/BEMF 0.439%、E17 hold-out ratio 0.653%/BEMF 1.567% 全 <判据；旧 K 高估 3.965% 把 Bg 出窗组合误判进窗已证。`sweep_motor.py`/`auto_design.py` 加 `--magnetic-prescreen`（默认关→既有测试与 6 组 build SHA 逐位不变），12 组合端到端 10 个出窗组合 MAG_SKIPPED 不送 FEA、2 个 GENERATED。护栏 `tests/test_e22_prescreen.py` 11 passed（文件名无下划线拼写错误以实际为准）。证据 `e22_prescreen_chain_2026-12-14.json`、`e22_sweep_demo_2026-12-14.{json,csv}`、图 `figures/2026-12-14/e22_prescreen_chain.png`（dpi180 三面板，中文无缺字）。
- **CI 第二根因修复已落（本地验证）**：`tests/test_motorcad_bridge_mock.py` 加 `_subprocess_env()`（os.name=='nt' 补 SYSTEMROOT/WINDIR），py3.10 定向 2 failed→2 passed、py3.13 无回归，py3.10 全量复现确认中。不改判据、不碰冻结资产、不弱化 mock-vs-老脚本对拍。**CI 仍红未推**：本地生效≠GitHub 转绿，须 push 后用 API 核验 head_sha/status/conclusion 才能写"CI 已绿"。
- 门禁：pytest **795 passed/3 skipped**（758 + 并发 E26 的 26 + 本轮 E22 的 11）、ruff 全绿、guard FROZEN-ASSETS-OK（冻结资产零改动）。**py3.10 隔离全量 795 passed/3 skipped、0 failed**（修前 756 passed/2 failed）。
- **CI 终态核验（纪律要求）**：push 后新 run `49223398639`（head `511de78a` 与本地逐位一致）16 job = **14 success + windows py3.11 cancelled（并发 `cancel-in-progress`，非失败）+ smoke skipped + 0 failure**；此前唯一红的 `Test (windows-latest · py3.10)` = **success**。两个 CI bug 均根治，连续红自 12-09 起首次无 failure job。run 整体 conclusion=cancelled 是流程性取消非代码问题；如需 16/16 全绿 run 需无并发 push 窗口重跑。

### 对 skill 的影响
- E22 把 E19 解析精度（Bg<1%）转成"送 FEA 前的闸门"，直接落 §0 有效 case 率（12 组合挡 10 个无效 FEA）与减少人工介入。诚实口径：预筛 verdict 是解析先验、非 FEA 结论，PASS 仅表示值得送 401 点。
- 反自演纪律进护栏：系数单一真源（从 E19 导入，不硬编码第二份 K）、判据引用 ipm_m2_check（不复制 0.70/0.90 数字）、默认关保 6 组 build SHA 逐位不变、槽型轴解耦（bg 只吃 t）。
- **新工具链坑入账**：被测代码用 `subprocess.run(env={...})` 最小化环境，Windows 必须保留 SYSTEMROOT，否则 CPython 3.10 触发 hash 随机化初始化 Fatal error（症状是解释器崩溃而非断言失败，且只在 windows+3.10 出现）。排查方法：隔离 py3.10 全量复现 + 逐 job 分布对比 + 受控实验补变量。
- CI 核验纪律执行：失败 job 名=`Test (windows-latest · py3.10)` 已列、已排查到测试 env 根因、下一步=push 后核验。**工程项完成，CI 待推后核验**——不宣称"全部完成"。
- 队列：E21/E22 DONE，§8 全结论化；按 §4 提 E23（预筛接入 run_motor --check-only）/E24（黄金点反校准）/E25（Imax 接入 auto_design）三候选，E23 置 NEXT_P0。η 94.9265% 仍为上界口径未变。

---

## 2026-12-15 — E23 预筛接入 run_motor --check-only 前置 + E24 黄金点反校准

### 问题
- 开工实测三处与任务书不符：HEAD=`4c16855`（任务书写 `a81040b`，本地领先 origin/main 3 个 E31 提交未 push）、唯一 `NEXT_P0`=**E23**（任务书写 E20，已 DONE）、CI 最近 run `49249911059`（head `3013d7b4`）顶层 `cancelled`。按"只认状态列 + 实测优先"纪律以仓库实际为准。
- CI 纪律核验：查 `/actions/runs/49249911059/jobs`，16 job = 12 success + 4 cancelled（windows py3.10/3.11、ubuntu py3.11、macos py3.10，`cancel-in-progress` 并发取消）+ 1 skipped（smoke）+ **0 failure**。12-14 两个 CI bug（负零 fsum + hash 随机化 SYSTEMROOT）已根治，cancelled 非代码失败——CI 不再是 blocker。

### 根因
- E23 需求根因：E22 的 Bg/BEMF 解析预筛只在 `sweep_motor.py`/`auto_design.py` 可选开关里，单次建模入口 `run_motor.py` 仍只有 8 项几何校验，单 case 会在 401 点前放行出窗设计（白烧 17–30 min）。需要在生成脚本前加一道解析闸门。
- E24 需求根因：E22 用 E19 模型预测黄金点 Bg 0.730157 / BEMF 137.3668，与 E20 斜槽真机 0.735523 / 136.9482 有偏差，缺"真机反校保守余量"，边缘组合可能被误拒。

### 突破
- **E23 DONE（纯解析零 AEDT）**：`run_motor.py` 加独立 `--magnetic-prescreen`（刻意不进 SPECS——SPECS 是"34 项参数"护栏单一真源，加入会破坏计数契约），几何 PASS 后作第 9 项闸门；出窗 rc=2 在 `generate()`/401 点前被拒。四类行为实测 rc 全对：默认 baseline=0、出窗(t=0.30)=2、黄金点(t=0.96/cps7/arc0.82)=0、几何 FAIL(Rs=2.2) 优先=2。默认关时 6 组 build SHA 逐位不变、证据无 prescreen 字段、SPECS=34；判据单一真源 `e22_prescreen→ipm_m2_check` 未改。护栏 `tests/test_e23_run_prescreen.py` 9 passed。证据 `projects/results/ipm8p48s/e23_run_prescreen_2026-12-15.json`、图 `figures/2026-12-15/e23_run_prescreen_gate.png`（dpi180 三面板）。
- **E24 DONE（纯解析零 AEDT）**：新增根目录 `e24_prescreen_recalib.py`（非冻结），从证据 JSON 实读 6 个真机点（E15/E16 单片 + E17 hold-out + E20/E27 斜槽三片），pred/meas 偏差 **Bg max 0.920% <1%、BEMF max 1.567% <2%**，无斜槽/斜槽两口径分开统计（斜槽 BEMF 降 k1≈0.9936、Bg 降≈0.19%）。建议保守余量 Bg 下限 0.700→0.693224 T / BEMF 上限 145→145.78 V（取真机点最大观测偏差，**assumption=待验证**，不写回判据）；84 组合扫描 40 严格拒绝、加余量救回 8 个边缘组合（仅证减少误拒，非真机 PASS）。判据引用 ipm_m2_check 未改、零 FEA、冻结资产零改动。护栏 `tests/test_e24_prescreen_recalib.py` 6 passed。证据 `e24_prescreen_recalib_2026-12-15.json`、图 `figures/2026-12-15/e24_prescreen_recalib.png`（dpi180）。
- 门禁：pytest / ruff / guard 见下方 push 前核验；两脚本纯解析、未跑 AEDT、未以旧图冒充建模图。

### 对 skill 的影响
- E23 把 E22 的"可选预筛"升级为单 case 入口的强制前置闸门（可关），直接落 BACKLOG §0 的"有效 case 率 ≥70%"与"减少人工介入"——出窗设计在 401 点前被拒，不再白烧机时。
- 反自演纪律进护栏：磁路闸门不进 SPECS（保 34 项契约）、默认关保 6 组 build SHA 逐位不变、判据单一真源不复制数字、几何校验优先于磁路闸门。
- E24 诚实口径：真机值全部实读证据 JSON、不用解析值填 FEA；建议余量明确标 assumption 待验证、不写回判据；斜槽/无斜槽两口径不混用（E19 标定用单片、E20/E27 是斜槽三片平均的必然要求）。
- **CI 核验纪律执行**：head `3013d7b4` 的 run jobs 0 failure，两个 CI bug 已根治；本地 HEAD 领先 origin 3 个 E31 提交（并发会话合法产出），本日 push 后须再核验新 run 的 head_sha 与本地一致、conclusion 与 jobs。
- 队列：E23/E24 DONE，E25（`NEXT_P0`，Imax 接入 auto_design）12-16 接棒，状态列唯一；E32（P1 真机验证）标注"E23/E24/E25 后"，按序在 E25 之后。η 94.9265% 仍为上界口径未变；25 N·m 冻结基线未动。



---

## 2026-12-15（副线工具线）— E29 多目标相关性矩阵 + 三目标 Pareto

### 问题
- 双线机制（§8.1）下本线唯一 `TOOL_NEXT`=E29，与主线 13:30 错峰。开工 HEAD=`d845629`（11:45 提交，距当前 17:17 >1h，主线未在跑，本线可写）。BACKLOG §0 四项能力指标中"有效 case 率"已由 E28 填成实测，E29 承接"相关性/Pareto 缺失"这块。
- 两个具体缺口：① E17 实证「Bg 0.7369 + BEMF 139.55 双 PASS、齿槽 1.6639 FAIL」是多目标冲突，E26 只有响应面与四目标 Pareto（η/Imax/齿槽上界/裕度），没有"哪个参数驱动哪个目标"的相关性；② E18 铁磁阻代理预测 +8.9027% 被真机 +0.0249% 证伪（357×），一直只写在诊断 JSON 里，没沉淀成"解析代理不可定量外推"的通用护栏。

### 根因
- E26 的 85 个可行域点 cps=7/skew=0.75 全固定，齿槽上界恒为 0.650492 N·m —— 该维度在可行域内无变化，做不出 Bg/齿槽权衡；必须换用 7 个跨设计的真机空载点（齿槽 0.4695–2.0485 N·m）才能承载三目标 Pareto。
- 相关性若用解析代理而非真机 401 点数据，会重蹈 E18 覆辙（代理高估 357×）；故全部 Pearson r 只从证据 JSON 实读、n≤6 只标符号不定量。

### 突破
- **E29 DONE（纯解析零 AEDT）**：新增根目录 `e29_pareto.py`（非冻结）+ `tests/test_e29_pareto.py`（11 passed）。7 空载真机点（E15/E16/E17/E18/E20/baseline 从 E26 回测 JSON，E27 从 `e27_top1_validation` JSON 实读）+ 3 负载点；Pearson **t_pm↔Bg +0.998 / skew↔齿槽 −0.973 / cps↔齿槽 +0.762 / pole_arc↔B_yoke +0.688**（n=6），T_avg 单独用 3 负载点（skew 恒定 → r=None 不编造）。
- **E18 护栏固化**：从 `e18_slot_axis_prescreen` + `e18_hs1485_check` 实读，代理 +8.9027% vs 实测 +0.0249% = **357.5×**，写入 JSON 的 `guardrail` 字段 + verdict=`ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION`，明确 r 只表符号/排序、不得换算成"参数 +1% ⇒ Bg +x%"。
- **三目标 Pareto 前沿 5/7**（Bg↑/BEMF↓/齿槽↓）：E18/E17/E20/E27/baseline 为非支配集，E15/E16 被支配（独立 O(n²) 验算）。关键量化结论：**要 Bg 更高就须付齿槽代价**（E16→E17 双变量，Bg +0.77% 伴随齿槽 −18.8%，标"非单变量仅历史对照"）；**斜槽 0→0.75 单变量用 0.19% Bg / 1.87% BEMF 换 68.25% 齿槽下降**（E17→E20 真机差分）——E17 的齿槽 FAIL 主要靠 skew 解决，不是靠牺牲 Bg，这正是缺失的量化权衡。
- **与 E26 互补不冲突**：只读复用 9 组回测 + 85 可行域，不重算；E26 四目标 Pareto 保留（排序不改），E29 三目标补"目标之间怎么换"。
- 门禁：ruff `All checks passed!`、E29 测试 11 passed、JSON `verdict=PASS`（5 项判据全 PASS）。证据 `projects/results/ipm8p48s/e29_correlation_pareto_2026-12-15.json`，图 `figures/2026-12-15/e29_correlation_pareto.png`（dpi180 三面板、单位齐全）。

### 对 skill 的影响
- E29 把 E17 遗留的"多目标冲突只有定性描述"变成可查询的相关性矩阵 + 三目标 Pareto，落 BACKLOG §0 的"参数化覆盖"与"有效 case 率"：预筛阶段能回答"调哪个参数、要付多少齿槽代价"，减少盲目送 FEA 与人工判断。
- 反自演纪律进护栏：r 只从真机 JSON 实读（独立重算逐格对拍）、小样本标注 n≤6、E18 357× 硬护栏禁定量外推、T_avg 与空载五目标分表不混口径、判据引用 `motor_kernel→ipm_m2_check` 单一真源、源码零 AEDT/冻结资产调用（测试逐项断言）。
- 双线边界实证：本线只写 `docs/`、根目录 `*_pareto.py`、`e29_*.json`、`figures/2026-12-15/`；未碰主线三个入口脚本 / `scripts/**` / 判据 / `.github/**`，未改 `NEXT_P0`（仍 E25）。
- 队列：E29 DONE，`TOOL_NEXT` 状态列唯一 = E30（`docs/MULTIPHYSICS_INTERFACES.md` 三链接口定义，仅文档）。η 94.9265% 仍为上界口径、25 N·m 冻结基线未动。

## 2026-12-15（追加）— E32 P1 插队：负载/空载路径混淆的纠正

### 问题
E31 闭环首次真机检验（P1 t=0.91/arc=0.83）按 `closed_loop.py --plan 3` 给出的命令跑了
`spm_skew_slices.py --run`，56 分钟、三片全 rc=0、T_avg 25.22 N·m 四项转矩判据全 PASS。
但预注册判别线是**空载 Bg ≥ 0.713342 T**，而该脚本只导 flux/tq、无 gap 场 → **拿不到 Bg，无法判别**。

### 根因
`closed_loop.py --plan` 给的命令只写了建模参数与 `--run`，没区分空载/负载链路；
它给出的 Bg=0.7173 是**空载点预测**。项目里两条链路的产物不同：
- `spm_skew_slices.py --run` = 负载，导 flux_a/b/c + tq_load（无 gap）
- `e20_cogging_skew_diagnose.py` = 空载，导 gap_mag/bx/by + tooth_mag + yoke_mag + tq_noload + flux_*

### 突破
不改冻结脚本：复制 E20 为空载专用 `e32_p1_noload.py`，只改 4 处常量
（T_TRIAL 0.96→0.91、ARC_TRIAL 0.82→0.83、CASE、产物名），其余逻辑零改。
`--prescreen` 齿槽 0.4993 N·m IN / BEMF 138.6584 V IN；`--gen` 三片 gap 181 点编译 OK。

### 对 skill 的影响
- **判据驱动的执行路径必须显式标注工况**：以后任何"判别线 = Bg"的任务，
  命令行模板必须指向空载脚本，不能只给参数。已写进账本 I（E32 段）。
- 负载侧 56 分钟结果保留为 P1 转矩性能独立证据，不删；但它**不参与** E31 闭环判别。
- 这是"跑完才发现拿不到判据"的返工，代价约 56 分钟 AEDT 预算；下次开工前先核对
  "判据字段 ⊂ 脚本导出字段"。

## 2026-12-16 — E25 Imax-BEMF 目标预测接入（纯解析零 AEDT）

### 问题
auto_design 的 T_avg=25 收敛目标只查已验证 FEA 响应面，不含 E21 的 Imax-BEMF
反推（E21 实测 BEMF 136.948190 V → Imax 13.545548 A）。对 t≠0.96 候选无法在
送 401 点前预判所需电流幅值，造成电流口径返工。

### 根因
Imax 与几何通过 BEMF 耦合（Kt 随 Bg/极弧/匝数变），而响应面只存 T_avg/pp，
把电流口径信息丢了。E21 的反推公式与插值表都在冻结的 `ipm_m3_load.py` 里，
不能被改写；此前没有任何非冻结入口调用它做预判。

### 突破
根目录 `auto_design.py` 加可选钩子 `imax_prediction()`：BEMF 两个来源——
证据 JSON 实读的 401 点空载 BEMF（E21 口径复现）/ `e22_prescreen.predict`
解析预测（无真机候选，标 assumption=待验证）；Imax 一律调用冻结的
`imax_from_bemf` 反推非手选，`imax_formula` 仅交叉校验。默认关，6 组 build SHA
逐字不变；开关开每步与收敛设计带 `imax_prediction` 字段。
实测口径逐位复现 E21：BEMF 136.948190 V → **13.545548 A（err 0.000000%）**，
公式交叉校验 13.517530 A（差 0.2073%）；3 个 t≠0.96 候选预判 Imax
13.7450/13.4406/14.3583 A，全落插值表有效域 12.767–15.688 A、clamped=false。
证据 `projects/results/ipm8p48s/e25_imax_target_2026-12-16.json`，
图 `figures/2026-12-16/e25_imax_target.png`（dpi180 双面板）。

### 对 skill 的影响
- 新增诚实性护栏：BEMF 出插值表 [118,145] V 时标 `clamped=true` 并给出
  公式直算值对照（解析 BEMF 117.265 V 场景插值表 15.688 A vs 公式 15.786 A，
  差 0.62%），不静默把钳位值当有效反推。测试逐项断言非手选（monkeypatch 冻结函数
  返回哨兵值验证返回值确实来自函数）。
- 冻结边界实证：`ipm_m3_load.py` 仅调用不改、`--freeze` 未执行、guard 白名单零改动；
  6 组 SHA 与 `tests/test_run_motor.py::LOCKED_BUILD_SHA` 逐位一致；判据单一真源
  `ipm_m2_check` 未改。`tests/test_e25_imax_target.py` 9 passed。
- 双线边界：主线只改 `auto_design.py` + 根目录 `e25_imax_target.py` + 测试/证据/图；
  未碰 `scripts/**`、副线 `docs/` 新文档、判据与 `.github/**`。
- 队列：E25 DONE；按 §8/§4 提 E33（预判 Imax 接入 auto_design 目标函数本体，
  使收敛沿电流轴自动选点）/E34（P2 Top-1 t=0.96/arc=0.83 真机）/E35（E30 接口定义
  副线）三候选，E33 置 NEXT_P0（12-17 接棒）。η 94.9265% 仍上界口径，
  25 N·m 冻结基线未动。

## 2026-12-16 — E30 多学科三链接口定义（副线工具线，纯文档零 AEDT）

### 问题
G5 热、G6 NVH 卡了 12 天，根因不是求解器而是接口口径：仓库同时存在 S4 解析损耗
（256.52 W）与 401 点真机损耗（P_cu 157.0004 + P_fe 50.8380 W），都叫"损耗"；
气隙场只有 t=0.02s 单时刻 181 点空间分布，没有力波频率维度。没有统一的字段/单位/
可用性契约，每次开工都要口头重判"用哪份数据"。

### 根因
三条数据链（几何→电磁→性能 / 转子→应力 / 几何→温度）从未有过成文接口，
B7/B8 的 BLOCKED 状态只记了"缺求解器"，没记"缺哪个上游字段、单位是什么"。
下游消费者无法从证据 JSON 的字段名直接判定口径是否合规。

### 突破
新增 `docs/MULTIPHYSICS_INTERFACES.md`：链 A 七级全部落到真实 JSON 字段路径
（i1_slot/i4_rotor/i2_winding/m2_noload/e21/e8_post_b1/e26+e29），标已通 7/7；
链 B/C 的 MISSING 级逐个点名缺口（B3 时变力波 FEA、B4 模态/应力 FEA、C3 温度场 FEA），
与 B8 NEED-DECISION / B7 BLOCKED 状态一致，不改判据、不重复造任务。
关键口径写死：C2 热输入必须用真机 157.0004+50.8380 W，S4 的 256.52 W 不得冒充 FEA。

### 对 skill 的影响
- 纯文档零 AEDT：无新算例、无新曲线、无建模图，本日不产出新截图（E29 图属 12-15，不复用冒充）。
- 字段准确性：文中每个数值都用 python 实读 JSON 逐字核验（eta 94.9265/94.8581、
  t_avg 25.2261、Bg 0.603967、齿槽 mNewtonMeter×0.001、E18 护栏 357.5×），未编造。
- 双线纪律：开工先查 HEAD=9519906（11:43，距今 2h23m >1h）且无主线 python/ANSYS 活进程；
  只写 docs/ 新文档 + BACKLOG 状态列，未碰主线三个入口/scripts/判据/.github。
- 队列：E30 DONE、E35 合并入 E30（内容重复）；按 §8 协议第 7 条队列取空须提候选，
  提 E36（把三链接口落成机器可读契约索引 + 一致性校验器，服务参数化覆盖/人工介入指标）
  置副线 `TOOL_NEXT`，全表唯一；主线 `NEXT_P0`=E33 未动。

## 2026-12-17 — E33 Imax 预判接入 auto_design 收敛本体（电流轴候选生成，零 AEDT）

### 问题
E25 已能把 E21 反推的 Imax（13.545548 A）作为可选钩子记录到每步，但 `auto_design.converge()`
的搜索仍只沿 t_pm 单轴外推。对 t≠0.96 候选，"目标转矩需要多大电流"这个口径没参与选点，
可能把搜索引向电流不可达的 t_pm；同时 E25 钩子默认关时虽逐字不变，电流轴本身没进收敛本体。

### 根因
B5 响应面（斜槽 0.75 + A 方案 5 组 401 点）只存 T_avg/pp 对 t_pm/cps/极弧的映射，
没有 Imax 维度。E25 的反推函数挂在 `imax_predict` 可选钩子上，只写 `step["imax_prediction"]`
不参与 `nearest()`/`within_domain()`/下一步落点选择，所以收敛路径与电流口径解耦。

### 突破
`auto_design.py` 新增 `e21_target_imax()`（E20 实测 BEMF 136.948190 V → 冻结 `imax_from_bemf`
反推 13.545548 A，非手选）+ `current_axis_candidates()`（证据池 (cps,arc) × t_pm 网格，
每个候选 Imax 均由 E25 函数反推，clamped 出表剔除、magnetic_verdict 仅记录不改判据）。
`converge(..., current_axis=False)` 默认关逐字不变；开启时每步加 `current_axis` 字段，
并让下一步落点取"Imax 最接近目标且在已验证包络内"的候选。证据：窄容差 25.4±0.05 场景
默认关 12 步振荡 NOT_CONVERGED，开启后电流轴锁定 t_pm=0.66（Imax 13.5700 A，err 0.180%）
3 步 STALLED——落点被电流轴真实改变；正常目标 25±0.5 下 off/on 均 CONVERGED 到同一冻结
设计（spm_t065c8, t=0.65, T=25.1466, pp=3.2266%），判据未受影响。
证据 `projects/results/ipm8p48s/e33_imax_converge_2026-12-17.json`，图
`projects/results/figures/2026-12-17/e33_imax_converge.png`（dpi180 双面板）。

### 对 skill 的影响
- 电流轴作为候选生成的第二信号进入收敛本体，但不作新判据：hit 仍只依赖真机 T_avg/pp，
  解析 Imax 标 assumption=待验证、不填 FEA 真值；判据单一真源 `ipm_m2_check` 未改。
- 默认关逐字不变实证：`off` 分支每步无 `current_axis` 字段、hook.enabled=false，
  off/on 收敛设计逐字相同；6 组 build SHA 与 `tests/test_run_motor.py::LOCKED_BUILD_SHA`
  全一致；冻结资产零改动、未 `--freeze`。`tests/test_e33_imax_converge.py` 10 passed。
- 全量门禁：pytest 886 passed / 3 skipped（876→886，+10，`--basetemp` 避 safe-delete）、
  ruff 全过、guard FROZEN-ASSETS-OK。
- 队列：E33 DONE；下一可自主候选 E34（P2 Top-1 t=0.96/arc=0.83 真机 401 点）置 NEXT_P0
  12-18 接棒。η 94.9265% 仍上界口径，25 N·m 冻结基线未动。

---

## 2026-12-17（副线工具线 E36）

### 问题
- E30 `docs/MULTIPHYSICS_INTERFACES.md` 把三链接口写成文本表格（A 七级 / B 五级 / C 四级），字段、单位、口径、可用性靠人读，无法自动校验证据 JSON 是否按契约填写；G5"用哪份损耗"、G6"力波单时刻还是时变"两类口径分叉反复口头确认。
- 开工先跑 `tasklist | grep -i ansysedt` = NO_AEDT_PROCESS，主线未跑；仓库 HEAD=`e8a3cd0`（主线 E33 12-17），唯一 `TOOL_NEXT`=E36，与任务书一致。

### 根因
- 接口定义停在人类可读层，缺机器可读索引：字段路径写进 Markdown 表格，证据文件换了字段名（A5 excitation 在 `m3_load_check.json` 而非真机文件）或笔误（A7 写 `feasible.n`、真值 `grid.n_feasible`=85）不会被任何测试发现。
- 401 时域点与 181 空间点混用风险：A4 `evidence` 字段罗列 gap/tooth/yoke/tq CSV，若不显式区分，`gap_mag.csv`（182 行=181 空间点）会被误当 401 行时域证据。

### 突破
- 新增 `projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json`：16 级 stage，每级七列（stage_id / 上游产物模式 / 下游消费 / 必需字段[带单位] / 状态 OK|MISSING|BLOCKED / 证据路径 / 口径契约），所有值 python 实读磁盘逐字核验。根目录新增 `interface_contract_checker.py`（只读、零依赖、零 AEDT），输出 PASS/MISSING/STALE 三态表。
- **实跑 16 级 PASS=16 / MISSING=0 / STALE=0**；热口径硬校验 `THERMAL_INPUT_TRUE_MACHINE_ONLY` PASS（真机 P_cu 157.0004 + P_fe 50.8380 W，401 点 `e8e6/e8_post_b1_pad1248.json::losses_w`；S4/LPTN 256.52 W 仅 `thermal_summary.json::loss_total_W` 解析基线，禁冒充 FEA）；文档 9 锚点全命中。证据：图 `projects/results/figures/2026-12-17/e36_interface_contract_matrix.png`（dpi180、微软雅黑、带单位）。
- 三态判定单测 21 passed（`tests/test_e36_interface_contract.py`）：缺字段→MISSING、值漂移→STALE、单位标注错标（cogging.unit mNewtonMeter 误标 NewtonMeter）→STALE、401 行不符→STALE、缺口正确点名（B3/B4/B5/C3）→PASS、缺口被偷补→STALE、热口径漂移（P_cu 改 256.52）→STALE、LPTN 标记被改成 FEA→STALE、只读 SHA 前后一致。

### 对 skill 的影响
- 契约索引把 E30 的"链 A 7/7 全通、链 B/C BLOCKED 对齐 B8 NEED-DECISION / B7 BLOCKED"固化成可执行门禁：B3 时变力波、C3 温度场 FEA 的缺口若被解析值偷补，校验器立即 STALE 报警，不靠人盯。
- 401 点/181 点两个采样维度显式分列（`external_csv_401`=tq_noload.csv 402 行、`external_csv_spatial`=gap_mag.csv 182 行），杜绝"空间采样冒充时域证据"。
- 全量门禁：pytest 886+21=907 passed / 3 skipped（基线 886）、ruff 0.17.6 全过、guard FROZEN-ASSETS-OK；零 AEDT、判据未改、冻结资产零改动、未 --freeze、他线遗留（skew_slice_check.json、3 个 .miora、2 个 PATCH_GUIDE）一律未碰。
- 队列：E36 DONE；按 §4 自提 E37（把 E28 `fea_no_geometry` 27 条断链固化进契约校验，服务 §0 有效 case 率）置唯一 `TOOL_NEXT`，12-18 接棒；主线 `NEXT_P0`=E34 未动。

---

## 2026-12-18 — E34 P2 Top-1 真机 401 点（Bg 判别 CONFIRMED）

### 问题
- E31 闭环校准后 robust Top-1 从 arc=0.87 移到 arc=0.83（t=0.96/cps=7/skew=0.75），校准预测 Bg 0.734209 T、BEMF 137.1832 V、min_margin=0.111792（全库最高）。E32 只验证了 P1 判决翻转点（t=0.91），Top-1 本身从未上真机——校准把最优点搬到这里，若真机 Bg 掉出预测带，闭环的选点结论就站不住。
- 开工实测 HEAD=origin=5ce9440（含副线 E36 提交），状态列唯一 NEXT_P0=E34（任务书写的 P0=E20/HEAD a81040b 已过时，按实测执行）。AEDT 单实例空闲（仅 license 守护）。

### 根因
- 判据字段必须 ⊂ 脚本导出字段（E32 教训）：Bg/BEMF/齿槽/B_tooth/B_yoke 要 gap_mag.csv，而 closed_loop --plan 默认命令是负载 spm_skew_slices.py（只导 flux/tq、无 gap）——判据要 Bg 必须走空载脚本。E34 复制 e32_p1_noload.py（P1 的 t=0.91）改 T_TRIAL=0.96 单变量，原脚本不动。
- 判别口径与判据口径分离：原始窗 Bg∈[0.70,0.90] PASS 不算校准判别成功（CLOSED_LOOP §6）。预注册三态——真机 Bg∈E31 校准带 [0.727278,0.741140]→CONFIRMED；∈guarded [0.706608,0.891504] 但带外→PARTIAL；带外→REFUTED。

### 突破
- 三片 M1 全 VALIDATE_OK（36.0/38.4/40.4s，PM 面积 28.357 mm² 与 E17 t=0.96 同口径），M2 全 ANALYZE_OK（1082.1/1041.0/1010.7s），flux/tq 各 401 行、gap 181/tooth 46/yoke 91 空间点全导出。三片 CSV 逐点平均后独立重算：Bg 0.737171 T PASS（∈预测带 → e34_discrimination.verdict=CONFIRMED，Top-1 margin≥0.1118 独立确认）；BEMF 137.6152 V / 齿槽 0.4742 N·m / B_tooth 1.1507 / B_yoke 1.1832 全 PASS，五项全绿。相对校准预测 Bg +0.403% / BEMF +0.315% / 齿槽 −27.108%（预测为上界，真机更优）。证据 projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json，图 figures/2026-12-18/e34_p2_top1_noload_401pt.png（dpi180）+ e34_p2_top1_geometry.png（ExportModelImageToFile 4 参数，2D 横截面 48 槽+8 极+标尺）。
- 判别纯函数 bg_discrimination() 可单测锁定三态；护栏测试 8 passed（设计点冻结/单变量几何/三态/边界闭区间/判据未改/预测锚点可溯源）。预筛 JSON e34_p2_top1_prescreen_2026-12-18.json（BEMF 136.30 V / 齿槽 0.1952 N·m 落窗）。

### 对 skill 的影响
- 闭环选点从"方法论验证"（E32 P1）走到"最优设计真机确认"（E34 Top-1）：校准带内命中说明残差记忆对 t=0.96/arc=0.83 的外推可信；判别仍标 assumption=待验证（单点），原始判据与声明带 GUARD_BG 逐字未改。
- E34 验收原文含负载 T_avg 四项，本轮只做空载五项（Bg 判别是核心），按"不凑数"原则转 E38 下轮补齐，不冒充完成。双线表锚点 + 队列状态同步：E34 DONE，§4 自提 E38（负载四项，NEXT_P0 12-19）/E39（E34 ingest 回闭环）/E40（判别三态入契约校验），状态列唯一 E38。
- 全量门禁：pytest 915 passed / 3 skipped（907→915，+8）、ruff 全绿、guard FROZEN-ASSETS-OK。只 add E34 KEEP 产物；CRLF 项 skew_slice_check.json、4 个并发未跟踪文档（.miora/PATCH_GUIDE）未碰。CI：run 49992440049（head 5ce9440 一致）conclusion=cancelled，16 job=6 success+9 cancelled+1 skipped、0 failure（历史红 job windows py3.10=cancelled 流程性取消），无失败 job 需排查。η 94.9265% 仍上界，25 N·m 冻结基线未动。



---

## 2026-12-18（副线工具线 E37）

### 问题
- E28 台账首测已点名 `corpus.by_kind.fea_no_geometry=27` 条"有 FEA 结果、无几何参数"的证据，但这 27 条只在台账里计数，E36 契约校验器看不见——按 E36 字段级判定，A5 励磁、A6 损耗、C2 热输入、热口径硬校验 4 条证据因字段齐全判 PASS，掩盖了它们同时属于 E28 的 27 条断链（无几何上游）。字段级 PASS 与几何链断裂是两个维度，混判会虚增 §0 有效 case 率。
- 开工 `tasklist | grep -i ansysedt` = NO_AEDT_PROCESS，主线未跑。任务书写"当前 TOOL_NEXT=E36"已过时（E36 于 12-17 commit 5ce9440 DONE）；仓库实际 HEAD=c6bf82d（主线 E34），状态列唯一 TOOL_NEXT=E37，按仓库实测执行。

### 根因
- E28 的 `has_geometry` 判定是严格四元组口径（pm_t/pole_arc/cps/core_od 必须 4/4 全齐）。反推 E28 index 175 条：(4维,True)=19、(3维,False)=2、(0维,False)=26——缺任一维即断链。若误用 3/4 阈值，e21_rediagnose（3/4 + t_pm 变体）与两条 e8 证据（pm_t_mm/core_od_mm 变体）会被误判为"有几何"，27 条对账立刻破功。
- 契约校验器原只核对 required_fields 字段存在性与值，字段齐就 PASS；没有"几何上游是否存在"的独立维度，导致"解析值/无几何 FEA 结果冒充完整链路"无法被发现。

### 突破
- 新增 `projects/results/ipm8p48s/e37_geometry_linkage_2026-12-18.json`：27 条断链逐字实读 E28 index + ledger，四元组 4/4 判 `geometry_linkage=MISSING`；分档 4/4 全齐=0 / 部分严格(3/4)=1 / 命名变体=2 / 无几何字段=24；verdict PASS=6 / FAIL=19 / UNKNOWN=2；E28 四处锚点（index 条数、by_kind、n_fea_without_geometry、valid_case_rate）全 27 逐字对账。
- 扩展根目录 `interface_contract_checker.py` 加 `check_geometry_linkage()`（只读、零依赖、零 AEDT），输出 PASS/MISSING/STALE 三态：缺口正确点名→PASS、台账锚点漂移→MISSING、断链被偷补成 4/4 全齐→STALE。E36 16 级字段级判定不污染（仍全 PASS），E37 维度独立承载。
- §0 量化：27 条占 175 语料的 15.4286%；有效 case 率正确口径 13/19=68.42%，若把 27 条（含 6 条 verdict=PASS）误并入分母则稀释为 19/46=41.30%（−27.12 百分点）。证据 `projects/results/ipm8p48s/e37_geometry_linkage_2026-12-18.json`，图 `projects/results/figures/2026-12-18/e37_geometry_linkage.png`（dpi180，微软雅黑，三面板带单位）。
- 三态护栏测试 18 passed（`tests/test_e37_geometry_linkage.py`）：4/4 阈值、27 条逐字、分档、E36 交叉引用 4 条（A5/A6/C2/HARD 同时字段 PASS + 几何链 MISSING）、锚点漂移→MISSING、4/4 偷补→STALE、只读 SHA 前后一致。

### 对 skill 的影响
- 几何链维度把"字段齐 ≠ 链路完整"固化成可执行门禁：E36 的 A5/A6/C2 字段级 PASS 不再被当成"有几何上游"的证明；4 条交叉证据（m3_load_check.json、e8_post_b1_pad1248.json）显式双维度标注，任何一条被补成 4/4 全齐几何即 STALE 报警。
- 命名变体（pm_t_mm/core_od_mm/t_pm）如实分档但不计入严格几何——E28 现行口径下仍属断链；要"救回"须自提新候选改判据，不得在校验器里静默放宽。E28 三项锚点与 E37 新判据均零改动、零 AEDT、冻结资产零改动、未 --freeze。
- 全量门禁：pytest 925 passed / 3 skipped（907→925，+18，`--basetemp` 避 safe-delete）、ruff 全过、guard FROZEN-ASSETS-OK。只 add 本线 KEEP 产物；他线遗留（skew_slice_check.json CRLF、4 个 .miora、2 个 PATCH_GUIDE）一律未碰。
- 队列：E37 DONE；按 §4 自提下一工具线候选（E40 判别三态接入契约校验器，纯解析零 AEDT）置唯一 TOOL_NEXT，12-19 接棒；主线 NEXT_P0=E38 未动。

---

## 2026-12-19（11:30 触发，15:51 续跑）— E38 解析预筛前置（真机顺延，零 AEDT）

### 问题
- 状态列唯一 NEXT_P0=E38（Top-1 负载 T_avg 四项 401 点），任务书写的 P0=E34/HEAD `e8a3cd0` 已过时——E34 于 12-18 commit c6bf82d DONE；开工实测 HEAD=origin=`e80f132`（含副线 E37），按实测执行。
- 当日续跑开工 15:51，距 16:30 收工仅 39 min；E21 三片负载 401 点历史耗时 74 min（BUILD 38.9/36.1s + 3×SOLVE ~26 min）。窗口不足跑完整真机，硬跑会留下孤儿锁 + 半截 CSV，违反"不许 5 点凑数"。
- CI 开工核验：run `50240987014`（head `e80f132` 逐位一致）conclusion=cancelled，16 job = 8 success + 7 cancelled + 1 skipped、**0 failure**（历史红 job windows py3.10=cancelled 流程性取消，非 failure）；无失败 job 需排查。

### 根因
- 判据字段必须 ⊂ 脚本导出字段（E32 教训）：E38 四项判据 T_avg/峰峰/主谐波/跳变全部来自 `tq_load.csv`（负载脚本导出），**不需要 gap_mag**——与 E34 空载 Bg 判据必须走空载脚本相反。开工先核对通过（`field_subset_check.ok=true`）。
- E34 验收原文负载四项本轮（12-18）只做空载五项，按"不凑数"转 E38；今日窗口同样不足，按协议第 5/6 条 + 12-09 17:11 先例（跑不了真机就做解析预筛锁定求明日），做零 AEDT 前置，不冒充完成。
- 测试首跑 4 fail + 1 error：① `json.load(open())` 未关闭触发 ResourceWarning 被本仓 pytest 升级为失败；② BEMF 断言写 round(6) 但报告存全精度 137.61519375449498；③ E20 是空载诊断（keys 无 `torque`），`t_avg_nm` 返回 None 被当数值比较。三处均修正，非物理问题。

### 突破
- 新增根目录 `e38_top1_load_prescreen.py`（非冻结）+ `tests/test_e38_top1_load_prescreen.py`（10 passed）：从 E34 真机 JSON 实读 BEMF `bemf.phase_rms_mean`=137.61519375 V（不用 E31 校准预测 137.1832，差 +0.315%），经冻结 `ipm_m3_load.imax_from_bemf` 反推 **Imax 13.481054 A**（非手选；`imax_formula` 交叉校验 13.452012，差 0.2159%）；三片相位 φ_abs=[78.75,90,101.25]°（Δ_elec=Δ_mech×4）；四项判据引用 `ipm_skew_slices.check_wave` 真源未改；对照基线 E21 25.2261 / E27 25.1686 N·m（E20 空载无值，诚实留 None）。
- 证据 `projects/results/ipm8p48s/e38_top1_load_prescreen_2026-12-19.json`（`status=PRESCREEN_ONLY`，无 t_avg/verdict 假结论）+ 图 `projects/results/figures/2026-12-19/e38_top1_load_prescreen.png`（dpi180 双面板，Imax 反推 + 对照基线）。预注册明日真机口径：复制 `e21_load_current_rediagnose.py` 改设计点常量（t=0.96/arc=0.83/cps=7/core_od=89.73/Imax=13.481053/skew 0.75/三片相位），不动原脚本。
- 护栏测试 10 项钉死：设计点冻结/真机 BEMF 溯源/非 CONFIRMED 拒绝预筛/Imax 非手选/相位补偿/判据未改+字段子集/基线实读/PRESCREEN_ONLY 零 FEA/落盘一致/护栏函数不误报。

### 对 skill 的影响
- E34→E38 的负载四项补齐采用"解析预筛前置 + 真机顺延"两段式：Imax 锁定与判据预注册在窗口内确定完成，真机不因赶时间降质。BACKLOG E38 保持唯一 `NEXT_P0`（真机未做不置 DONE），验收口径栏标注 12-19 前置完成/真机顺延 12-20。
- 诚实口径：本轮零 AEDT、零 FEA、判据未改、冻结资产零改动、未 --freeze；`status=PRESCREEN_ONLY` 明确无 FEA 结论。E38 最终 T_avg 四项必须由明日 3 片 ×401 点负载真机 CSV 独立重算确认后才转结论。
- 门禁全量复核结果见当日回复；η 94.9265% 仍上界，25 N·m 冻结基线未动。

---

## 2026-12-19（副线工具线 E40）

### 问题
- E34 `e34_discrimination` 三态（CONFIRMED/PARTIAL/REFUTED）与 E32 判决线（Bg ≥ 0.713342 T）此前只写在证据 JSON 与 `docs/CLOSED_LOOP.md` §6，E36 契约校验器看不见——按 E36 字段级判定，E32/E34 证据 Bg 字段齐全即 PASS，无法发现"原始窗 Bg∈[0.70,0.90] PASS 冒充校准判别成功"的口径混用，也无法发现三态声明与实测 Bg 重算不符。
- 开工 `tasklist | grep -i ansysedt` = NO_AEDT_PROCESS，主线未跑。任务书写"当前 TOOL_NEXT=E36"已过时（E36 12-17 DONE、E37 12-18 DONE）；仓库实际 HEAD=679dae6（主线 E38 解析预筛），状态列唯一 TOOL_NEXT=E40，按仓库实测执行。

### 根因
- 判别口径与判据口径是两件事：原始判据窗 Bg∈[0.70,0.90] PASS 只说明磁路量在声明带内，**不等于**校准判别成功。CLOSED_LOOP §6 预注册判决线 Bg ≥ 0.713342 T = GUARD_BG[0]/(1−BG_REL_ERR)=0.706608/0.99056（python 实读 motor_kernel 常量确认），夹在静态点估计 0.712141 与校准 0.717327 之间；低于该线即使原始窗 PASS 也判校准在 t=0.91 处高估。
- 三态判定必须纯函数重算再比对声明，不能采信 JSON 里写死的 verdict——否则 verdict 被篡改（如 CONFIRMED 改成 REFUTED）时字段级校验仍 PASS。E34 三态口径：band[0.727278,0.741140] 闭区间 CONFIRMED、guarded[0.706608,0.891504] 内但带外 PARTIAL、guarded 外 REFUTED（python 实读 e34_p2_top1_noload.py 模块常量与 e31_closed_loop calibrated_top10[0] 交叉核对）。

### 突破
- 扩展根目录 `interface_contract_checker.py` 加 `check_bg_discrimination()` + 纯函数 `e40_reclassify()`/`e32_decision()`（只读、零依赖、零 AEDT，独立于 E36 字段级 16 级与 E37 几何链）。落 `projects/results/ipm8p48s/e40_bg_discrimination_2026-12-19.json`：判决线来源 0.713342 T 与 CLOSED_LOOP §6 两处锚点逐字命中；E34 三态实值 bg_measured_T=0.737171∈band⇒CONFIRMED、E32 实测 Bg=0.71897746811≥判决线⇒CONFIRMED；边界带闭区间 CONFIRMED/guard 内 PARTIAL/guard 外 REFUTED 全对齐。
- **核心护栏落地**：Bg∈原始窗却<0.713342 判 RAW_WINDOW_ONLY→STALE（冒充校准判别成功）；原始 checks[0]=PASS 但判决线 REFUTED 判口径混用→STALE。三态护栏 `tests/test_e40_bg_discrimination.py` 24 passed（三态篡改/冒充/口径混用/文档锚点漂移/判决线常量放宽→STALE、证据缺失→MISSING、只读 SHA 一致）；E36 16 级仍全 PASS、E37 几何链 27 条不污染。图 `figures/2026-12-19/e40_bg_discrimination.png`（dpi180 三面板带单位）。
- 证据路径：判决线公式与锚点 `projects/results/ipm8p48s/e40_bg_discrimination_2026-12-19.json` + `docs/CLOSED_LOOP.md` §6；E34 三态源 `projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json`；E32 判决源 `projects/results/ipm8p48s/e32_p1_noload_check_2026-12-15.json`。

### 对 skill 的影响
- 判别三态维度把"原始窗 PASS ≠ 校准判别成功"固化成可执行门禁：E32/E34 的 Bg 字段级 PASS 不再被当成校准成立的证明，任何 verdict 篡改、判决线常量放宽、文档锚点漂移都触发 STALE；与 E36 字段级、E37 几何链三维度分列、互不顶替。
- §0 量化继续服务"有效 case 率"口径：冒充校准判别成功会让有效 case 计数虚增（E37 已量化 27 条断链误并入稀释 68.42%→41.30%），E40 从判别侧补上第二道护栏；本轮纯解析零 AEDT、未改任何既有证据 JSON、未改判据、未 --freeze。
- 队列：E40 DONE；按 §4 自提 E41（E29 Pareto 前沿接入 E30 链 A"设计→性能"级契约校验）置唯一 TOOL_NEXT，12-20 接棒；主线 NEXT_P0=E38 未动。全量门禁数字见当日回复。

---

## 2026-12-20（主线 11:30 触发，15:43 续跑）— E39 E34 判别 ingest 回闭环（纯解析零 AEDT）

### 问题
- 开工实测：HEAD=origin=main=`1c7fe5f`（任务书 P0=E34/HEAD a81040b 已过时，状态列唯一 NEXT_P0=E38）；无 AEDT 进程、无孤儿锁。CI run `50465474183`（head `1c7fe5f` 一致）`conclusion=cancelled`，16 job=7 success+8 cancelled+1 skipped、**0 failure**，历史红 job `Test (windows-latest · py3.10)`=cancelled（流程性取消非 failure）。
- 唯一 NEXT_P0=E38（Top-1 负载三片 401 点）。11:30 起算 5h，15:43 开工距收工仅 47min，而 E38 三片负载 401 点历史 74min（E21，12-14）——窗口不足，硬跑必留孤儿锁+半截 CSV。

### 根因
- 时间窗口是硬约束不是借口：E38 真机 74min，47min 塞不下；按红线"不许为凑 case 数降质量"，不做 5 点凑数也不半途中断求解。
- 按协议第 2 条，P0 因窗口不足顺延不空转，取队列首个可自主 TODO=E39（纯解析零 AEDT），临时插队理由写进 BACKLOG E39 行 + e39 JSON `insertion_note`，E38 保持 NEXT_P0 不置 DONE。
- 共享 `e31_calibration_store.json` 是 E31/E32 闭环活资产，可能与副线（14:00）并发写；E39 若直接 ingest 共享 store 会抢写、且改了判别语料口径。根因处置：只读复制共享 store 到 temp 目录，对 temp 做 ingest，前后语料都从 temp/默认 store 读，零改动共享资产。

### 突破
- 新增根目录 `e39_e34_ingest.py`（非冻结）+ `tests/test_e39_e34_ingest.py`（11 passed）。E34 判别三态取证据 JSON 原文 `CONFIRMED`、Bg 0.737171 ∈ band [0.727278,0.741140] T（margin≥0.1118），未重判、未改判据。
- 前后对照实测（证据 `projects/results/ipm8p48s/e39_e34_ingest_2026-12-20.json`）：语料 **7→8**、h 按 LOO 规则 **0.8→0.7**、可行域 **113→113（+0）**、判决翻转 **33→34（+1）**、Top-1 **未迁移**（仍 t=0.96/arc=0.83/cps=7/skew=0.75，Bg 0.7345→0.7352、BEMF 137.21→137.34 V、Imax 13.492→13.479 A、η 0.9540→0.9541），margin **0.1133→0.1171**（Top-1 更稳健）；LOO 四量校准误差全在声明带内，声明带 `GUARD_*`/判据/冻结资产零改动，共享 store SHA `2644d9b5…` 前后逐位一致。
- 语义：E34 是 E32 P1 之后的第二个 ingest 真机点。可行域不增（113→113）说明 E32 后 113 个可行点已覆盖 E34 邻域；判决翻转 +1 说明新增 1 个静态 FAIL→校准 PASS 点；Top-1 稳在 E34 设计点且 margin 提升 0.0038 ⇒ E31 闭环对第二个真机点仍自洽，无漂移。
- 图 `projects/results/figures/2026-12-20/e39_e34_ingest_401pt.png`（dpi180 三面板：LOO 前后 vs 声明带 / 可行域+Top-1+E34 星号 / 静态内核误差），Microsoft YaHei 实测可用、无缺字。

### 对 skill 的影响
- 闭环 ingest 从"直接改共享 store"升级为"临时 store 前后对照 + 显式 `--commit-store` 开关"：默认零改动共享资产，判别口径留人工确认后决定。这是双线并发纪律在闭环层的落地，E32 当时的 ingest 是直写共享 store（无并发场景），本轮补齐并发安全。
- 诚实口径：本轮零 AEDT、零 FEA、判据未改、冻结资产零改动、未 --freeze；判别三态取原文不重判；校准预测仍不是 FEA，可行域/Top-1 是校准后预筛结论。E38 的 Top-1 负载 T_avg 四项必须由三片 ×401 点负载真机 CSV 独立重算确认，本轮不替代、不冒充。
- 队列：E39 DONE；E38 保持唯一 NEXT_P0（真机未做不置 DONE），明日 12-21 11:30 有完整 5h 窗口做 E38 真机。η 94.9265% 仍上界，25 N·m 冻结基线未动。门禁数字见当日回复。

---

## 2026-12-20（副线 14:00 触发）— E41 E29 Pareto 接入链 A 设计→性能级契约校验（纯解析零 AEDT）

### 问题
- 开工实测：自动化任务书锚点写"当前 TOOL_NEXT=E36"已过时（E36 12-17 DONE）；仓库实际 HEAD=`084bb10`（主线已推 E39），状态列唯一 `TOOL_NEXT`=E41。`tasklist | grep -i ansysedt`=`NO_AEDT_PROCESS`，主线未在求解，本线按硬边界可写。
- E36 契约 A7 stage 对 `correlation.cells` / `pareto.front` / `tradeoff.skew_lever` / `e18_guardrail` 只做"字段存在性"检查：四个 required_fields 仅声明 unit 说明、无 expected 值，`_value_match()` 在 expected 缺失时直接返回 True ⇒ 字段在即 PASS。链 A 末级"设计→性能"声称可达，若 r 值漂移、符号翻转或解析代理冒充真机，现有校验发现不了。

### 根因
- "存在性 ≠ 正确性"是契约口径缺口：E36 阶段目标是字段/单位/口径映射，未覆盖 E29 数值带内判定。本次不修改 E36 的 16 级判定（避免污染），新增独立维度承载。
- 任务书锚点是舍入值（+0.998 / −0.973 / 357.5×），证据实值是 `0.99804` / `−0.973208` / `357.54`。若按舍入值硬编码常量，1e-4 量级漂移会误判 STALE；处置为实值冻结 + `tol=1e-4`，纯函数重算再比对声明，不采信 JSON 写死的 verdict。

### 突破
- 扩展根目录 `interface_contract_checker.py` 加 `check_pareto_linkage()` + 纯函数 `e41_corr_in_band()` / `e41_proxy_guard()`（只读、零依赖、零 AEDT，独立于 E36 字段级 / E37 几何链 / E40 判别三态）；证据 `projects/results/ipm8p48s/e41_pareto_linkage_2026-12-20.json`。
- python 实读磁盘逐字核验：r(t_pm,Bg)=**0.99804**、r(skew_slot,齿槽)=**−0.973208**（均 n=6、defined=True、target_unit T / N·m）；Pareto **5/7**（n_points=7、n_front=5、len(front)=5、dominated=2、objectives Bg↑/BEMF↓/齿槽↓）；E18 护栏 **357.54×**（解析二阶上界 8.9027% vs 真机 0.0249%，verdict=`ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION`）。四硬校验项全 PASS：CHAIN_A_REACHABLE_NEEDS_PARETO / CORRELATION_IN_DECLARED_BAND / E18_PROXY_NOT_QUANTITATIVE / DOC_MULTIPHYSICS_CHAIN_A_ANCHOR（E30 链 A "可达" + §0 "357.5×" 锚点逐字命中）。
- `tests/test_e41_pareto_linkage.py` 24 passed：r 漂移 / 符号翻转 / 前沿计数漂移 / 前沿点 source 指向 `thermal_summary.json` 冒充真机 / E18 verdict 篡改或倍率放宽 / 文档锚点漂移 → STALE；证据或 correlation 块缺失、前沿为空 → MISSING；只读 SHA 前后一致。E36 16 级全 PASS、E37 几何链 27 条、E40 三态不污染，overall=PASS。
- 图 `projects/results/figures/2026-12-20/e41_pareto_linkage.png`（dpi180 三面板：16 个相关系数 cell 突出两项关键 r / Pareto 前沿 Bg-齿槽散点带判据窗 / E18 解析 vs 真机对数轴 357.54×），Microsoft YaHei 带单位、无整屏截图。

### 对 skill 的影响
- 契约校验从"字段存在性"升级到"声明带内正确性"：链 A 末级可达性现在有机器判据，r 漂移、符号翻转、前沿计数漂移、解析冒充真机、文档锚点漂移均触发 STALE；与 E36/E37/E40 四维度分列、互不顶替。
- §0 量化落点（证据 `e41_pareto_linkage_2026-12-20.json::section0`）：人工介入从"人工逐字核对 E29 与 E30"降为 4 个硬校验项机器判定；参数化覆盖维持链 A 7/7 级、新增 16 个相关系数 cell / 6 真机点；有效 case 率不重算（复用 E28 13/19=68.42%）；case/天=0 AEDT。
- 诚实口径：本轮纯解析零 AEDT、零新依赖、未改任何既有证据 JSON、未改判据、未 --freeze；未碰主线资产（`scripts/**`、三个入口脚本、冻结白名单）——工作区他线遗留（`skew_slice_check.json`、4 个 `.miora`、2 个 PATCH_GUIDE）一律未 add。
- 队列：E41 DONE；按 §4 自提 E42（E39 闭环 ingest 判别迁移接入契约校验器）置唯一 `TOOL_NEXT`，12-21 接棒；主线 `NEXT_P0`=E38 未动。全量门禁数字见当日回复。

---

## 2026-12-21（11:30 触发，14:33 续跑，~15:40 完成）— E38 P2 Top-1 负载四项真机全绿（已 push）

### 问题
- 开工实测推翻任务书锚点：任务书写 P0=E34/HEAD `a81040b` 已过时；仓库实际 HEAD==origin==main=`f7e643e`（含副线 E41），状态列唯一 `NEXT_P0`=E38（E34 12-18 DONE、负载四项转 E38、E38 12-19 零 AEDT 前置）。当前 14:33 距收工 16:30 约 117 min，E21 同类三片负载 401 点历史 74 min，窗口充足 ⇒ 做真机、不做解析顺延。
- CI 开工核验：run `50598652971`（head `084bb10` 逐位一致）15 job = 5 success（mypy/ruff/build/macos py3.13+py3.12）+ 9 cancelled（含历史红 windows py3.10）+ 1 skipped + **0 failure**，流程性取消非失败；head `f7e643e` 开工时无对应 run。

### 根因
- E38 单变量口径：相对 E34 空载（t=0.96/arc=0.83/cps=7/skew=0.75，Bg 判别 CONFIRMED）唯一新增轴=负载电流。关键校验——E34（arc=0.83）与 E21（arc=0.82）build 脚本 grep 去 PM 坐标/CURRENTS/路径后 diff **0 行**，证明几何除磁钢外逐字一致，可直接用 E34 arc=0.83 磁钢坐标 + E21 负载电流链路，不手工改几何、不三重变量。
- 三片相位与 E21 完全相同（机械角 ±2.8125°/0，φ_abs=[78.75,90,101.25]°，Δ_elec=Δ_mech×4），仅幅值 13.545548→13.481054（E34 实测 BEMF 137.61519375449498 V 经冻结 `ipm_m3_load.imax_from_bemf` 反推，非手选；公式 13.452011 仅交叉校验，差 0.2159%）。

### 突破
- 三片真机（AEDT 单实例串行，BUILD 30.3/≈36/≈36 s 全 VALIDATE_OK；SOLVE `ANALYZE_OK 1018.5/1047.5/1063.7 s`），每片 tq_load + flux_a/b/c 各 402 行（401 数据点），PM 面积 28.357 mm²（总 226.8564）/气隙环 98.2489/Band 6694.6598 逐位不变。
- 三片 tq_load.csv 逐点平均独立重算（单位 `[NewtonMeter]`，scale=1，不读 JSON 自述）：**T_avg 25.2140 N·m（PASS 22.5–27.5）/ 峰峰 3.3428%（PASS ≤10%）/ 主谐波 0.6993%（PASS ≤5%）/ 跳变 1.3638%（PASS ≤15%），四项全 PASS**。对照 E21 25.2261（−0.048%）/ E27 25.1686（+0.18%）同量级，E34 验收原文负载四项独立闭环。rows=0 日志是带引号科学表头误判（历史已知），实际 402 行。
- 新增根目录 `e38_top1_load_rediagnose.py`（KEEP）+ `tests/test_e38_top1_load_rediagnose.py`（9 项）。证据 `projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json`，图 `projects/results/figures/2026-12-21/e38_top1_load_401pt.png`（dpi180 双面板）+ `e38_top1_geometry.png`（`ExportModelImageToFile`，2D 横截面可见 48 槽/8 贴片/气隙环/轴孔，带 mm 标尺；非整屏截图）。
- 门禁：pytest **1011 passed / 3 skipped**（978→1011，+33；含 E38 9 项与副线并发项），ruff 全过、guard 10 passed/FROZEN-ASSETS-OK。只 add KEEP；CRLF 项 `skew_slice_check.json` 与 4 `.miora`/2 PATCH_GUIDE 并发文档未碰；未碰 license/`100`/判据/冻结资产、未 --freeze、未 merge。

### 对 skill 的影响
- "解析预筛 → 真机"两段式在本线首次完整落地：12-19 因窗口不足只做零 AEDT 前置（status=PRESCREEN_ONLY 不冒充），12-21 有 117 min 窗口才跑三片真机，证据 JSON 由 CSV 独立重算、cross_check.available=False 诚实留空（未生成 spm_skew JSON 自述就不假造交叉核对）。
- 构建复用范式固化：新设计点真机 = 已验证几何模板（E34 arc=0.83） + 已验证电流链路（E21），生成器做精确字符串替换（仅 CURRENTS 幅值/路径/工程名），开工前用 diff=0 证明单变量纯净，避免手工改写几何坐标引入隐性双变量。
- 诚实口径：E38 负载四项与 E34 空载五项/Bg 判别口径正交、不混用；η 94.9265% 仍上界（P_pm NOT_MEASURED / P_stray NOT_MODELLED）；25 N·m 冻结基线未动。效率/铁耗不在本轮范围。
- 队列：E38 DONE；按 §4 自提 E43（E38 负载四项接入 E36 契约，NEXT_P0 12-22 接棒）/E44（E38 负载点 ingest 回闭环）/E45（E34 空载+E38 负载合一证据链），状态列 NEXT_P0 唯一=E43、TOOL_NEXT 唯一=E42。

---

## 2026-12-21（副线 14:00 触发）— E42 E39 ingest 迁移接入契约校验（纯解析零 AEDT）

### 问题
- 开工实测：`tasklist | grep -i ansysedt` = NO_AEDT_PROCESS；任务书锚点"当前 TOOL_NEXT=E36"已过时（E36 12-17 DONE），仓库实际 HEAD=`df74371`（主线 E38 12-21 真机已提交），状态列唯一 `TOOL_NEXT`=E42，按仓库实际状态执行。
- E36 契约 A7 对 `delta` / `guards` 只做字段存在性检查，E39 的"语料 7→8、可行域 113→113、Top-1 未迁移、margin 0.1133→0.1171"全是证据自述：若 ingest 后可行域真漂移、Top-1 真迁移，或被口头声称"扩展了可行域"，现有校验发现不了。

### 根因
- 延续 E41 的"存在性 ≠ 正确性"缺口：声明值不等于重算值。E42 处置为 delta 从 before/after 独立重算再与声明逐字段对账（1e-9 容差），不采信 JSON 写死的 verdict。
- 首跑暴露三处实现缺陷，均已定位并纠正：① Top-1 设计四元组嵌在 `top1.design` 而非 `top1` 层，直接取 top1 导致 `top1_moved=None`；② CLOSED_LOOP 文档锚点含反引号（`` `--ingest` 的 store 落在 ``），无反引号版本不命中；③ 证据 guard_bg[0]=0.7066079999999999 是浮点乘算结果，与常量 0.706608 需 1e-9 容差，测试端不能用 `==`。

### 突破
- 扩展根目录 `interface_contract_checker.py` 加 `check_ingest_migration()` + 纯函数 `e42_recompute_delta()` / `e42_delta_agrees()` / `e42_margin_ok()` / `e42_guard_snapshot_ok()`（只读、零依赖、零 AEDT，独立于 E36/E37/E40/E41）；证据 `projects/results/ipm8p48s/e42_ingest_migration_2026-12-21.json`（153 行 LF）+ 图 `figures/2026-12-21/e42_ingest_migration.png`（dpi180 三面板带单位）。
- python 实读磁盘逐字核验：语料 **7→8(+1)**、h **0.8→0.7**、可行域 **113→113(+0)**、判决翻转 **33→34(+1)**、Top-1 四元组 t=0.96/arc=0.83/cps=7/skew=0.75 逐位未迁移、margin **0.113288→0.117097**（+0.003809）。8 项硬校验全 PASS；声明带快照与 `motor_kernel.py` 逐字对账；共享 store SHA `2644d9b5...` 证据前后 + 磁盘实测三方一致（零改动）；E34 判别取原文 CONFIRMED 未重判；CLOSED_LOOP §6 三锚点逐字命中。
- `tests/test_e42_ingest_migration.py` 26 passed：delta 篡改 / 可行域漂移 / Top-1 迁移 / margin 漂移 / guard 放宽 / store 被写 / 判别重判 / 文档锚点漂移 → STALE；证据或 delta 块缺失 → MISSING；只读 SHA 一致。E36 16 级 / E37 27 条 / E40 三态 / E41 Pareto 不污染，overall=PASS。

### 对 skill 的影响
- 契约校验从"字段存在性"→"声明带内正确性"（E41）→"迁移可重算性"（E42）：ingest 后每一条迁移量都可由原始 before/after 复现，口头声称无法替代证据。
- §0 量化落点：case/天=0 AEDT（纯解析）；参数化覆盖维持 E36 16 级、新增 8 项迁移硬校验；人工介入从人工逐字核对 E39 前后表降为机器判定；有效 case 率不重算（复用 E28 13/19=68.42%，分母口径未混用）。
- 诚实口径：零 AEDT、零新依赖、未改任何既有证据 JSON、未改判据、未改共享 store、未 --freeze；未碰主线资产（`scripts/**`、三个入口脚本、冻结白名单）——工作区他线遗留（`skew_slice_check.json`、4 个 `.miora`、2 个 PATCH_GUIDE）一律未 add。
- 队列：E42 DONE；按 §4 自提 E46（§0 四指标能力度量索引 + 契约校验）置唯一 `TOOL_NEXT`，12-22 接棒；主线 `NEXT_P0`=E43 未动。门禁：全量 pytest **1037 passed / 3 skipped**（1011+26，全新 basetemp 串行 364.33s）、ruff 全仓 All checks passed、guard 10 passed / FROZEN-ASSETS-OK。

---

## 2026-12-21（18:30 用户触发 E43）— E38 负载四项接入 E36 契约（纯解析零 AEDT）

### 问题
- 开工实测：HEAD 已是 `b7defa7`（含副线 E42 commit），非 E38 收工的 `df74371`；HEAD==origin==main。副线已完成 push，无并发 AEDT，共享 `interface_contract_checker.py` 可安全写。
- E43 是 E38 自提的 NEXT_P0。缺口：E36 契约链 A 末级 A5 只登记 E21 负载四项真机值，E38（Top-1 arc=0.83）四项真机值仅存在于证据 JSON，未进机器可读校验；靠人工核对挡不住"E31 解析预筛值冒充真机""5 点凑数""字段缺失仍 PASS"三类口径风险。

### 根因
- 两类实现 bug 在烟测中暴露并当场修正（非数据问题）：①防预筛冒充用 `abs(137.61519−137.1832)>1.0` 判真伪，实际两值只差 0.432 V，误判真机为预测冒充——改为 >0.01 V；②E34 口径正交护栏误要求 `bg_T` 远离 band 下限 0.727278（差 0.0099<0.01 即失败），但真机 Bg 0.737171 本就该落带内——改为逐字命中 E34 真机冻结值 0.737171 且落 E40 带内。修正后实跑 PASS。

### 突破
- 扩展 `interface_contract_checker.py`：加 E43 常量区（四项冻结值/csv_rows/design/Imax/真机 BEMF 137.61519 vs E31 预测 137.1832/E34 Bg 0.737171/双文档锚点）+ 5 个纯函数（`e43_four_from_torque`/`e43_design_tuple`/`e43_four_in_criteria`/`e43_rows_ok`/`e43_not_prescreen`）+ `check_load_four()` 三态维度 + 接入 `check_contracts` 主聚合与 `format_table`。
- 实跑：overall=PASS、E36 16 级全 PASS、9 项 hard_checks 全 PASS（FOUR_VALUES_VERBATIM / FOUR_IN_CRITERIA_WINDOW / CHECKS_FIELD_SUBSET_PASS / NO_5PT_PADDING / DESIGN_POINT_FROZEN / NO_PRESCREEN_AS_FEA / E34_NOLOAD_ORTHOGONAL / BASELINES_VERBATIM / DOC_DAILY_1221_ANCHOR）；四项真机值 25.214/3.3428/0.6993/1.3638、rows=[401,401,401]、design=[0.96,0.83,7,0.75]、Imax 13.481054、E38 证据 SHA `a23906b8…` 前后一致。
- 新测试 `tests/test_e43_load_four.py` 27 passed：实值对账 + 纯函数（bool 拒收/字段缺失/判据窗/5 点凑数/设计点/防预测冒充）+ 三态护栏（四值漂移/越窗/字段名变体/5 点凑数/退回 arc0.82/E31 预测冒充真机/E34 重判/基线漂移/DAILY 锚点漂移/prescreen 分叉→STALE，证据缺失或 torque 字段缺失→MISSING）+ E36/E37/E40/E41/E42 不污染 + 只读 SHA。
- 证据 `projects/results/ipm8p48s/e43_load_four_contract_2026-12-21.json`，图 `figures/2026-12-21/e43_load_four_contract.png`（dpi180 三面板：四项实测/判据上限归一化 91.7%/33.4%/14.0%/9.1% + 9 项硬校验全 PASS + 6 维度独立承载）。

### 对 skill 的影响
- 契约校验第九维度 LOAD_FOUR 落地：链 A 末级"设计→性能"的负载四项由人工核对升为 9 项机器判定，与 E36 16 级/E37 几何链/E40 判别三态/E41 Pareto/E42 ingest 五维度分列、互不顶替；异常只提升 overall、不污染 counts。
- §0 量化：case/天=0（本轮零 AEDT）；参数化覆盖 +1 契约维度（负载四项机器可读）；人工介入下降（四类口径风险机器挡）；有效 case 率沿用 E28 13/19=68.42% 不重算。
- 诚实口径：只读、零新依赖、零 AEDT、不改任何既有证据 JSON、不改判据、未 --freeze、未碰冻结资产/副线并发文档；E43 四项真机口径与 E34 空载五项/Bg 判别正交、不混用；η 94.9265% 仍上界，25 N·m 冻结基线未动。
- 队列：E43 DONE；按序取 E44（E38 负载点 ingest 回闭环）为唯一 NEXT_P0，E45 仍 TODO，TOOL_NEXT 副线 E46 未动。门禁数字见当日回复。

---

## 2026-12-22（11:30 触发，CI 红优先排查 + E44/E45/E47；纯解析零 AEDT）

### 问题
- 开工实测 HEAD==origin==main=`ad1e7af`，状态列唯一 `NEXT_P0`=E44；无 AEDT 进程。开工 CI 核验 run `50783152865`（head ad1e7af 逐位一致）`conclusion=failure`：16 job = 3 success + 10 cancelled + 1 skipped + **2 failure** = `Test (ubuntu-latest · py3.12)` 与 `Test (ubuntu-latest · py3.13)`，均在 `Run pytest with coverage` 步骤退出码 1；`Type-check (mypy)`、`Lint (ruff)`、`Build sdist + wheel` 全 success。按"红 CI = 提交不是可信基线"优先排查，临时插队理由写入 E44 行与证据 `ci_priority_note`。
- E44 原口径"把 E38 负载四项按 E39 模式入残差记忆"与现有 schema 冲突：`kernel_calibration.py` 的 `parse_evidence`/`QUANTITIES` 只收空载四量（Bg/BEMF/B_tooth/B_yoke），E38 是负载转矩证据（torque 四项 + csv_rows 401×3），且同一设计点的 E34 空载核心已在 E39 对照中入库，重复 ingest 会污染可行域与 Top-1。

### 根因
- CI 失败日志取不到：GitHub API `/actions/jobs/<id>/logs` 返回 `403 Must have admin rights to Repository`，`check-runs/<id>/annotations` 只有 `Process completed with exit code 1`，无失败用例名。改用 WSL Ubuntu 22.04 / Python 3.12.3 隔离 venv 复现 CI 原命令 `pytest --cov=scripts --cov-report=xml --cov-report=term-missing -v`：首轮 `-q` 1045 passed/22 skipped（381.52 s），次轮带 coverage 仍 **1045 passed/22 skipped（801.78 s，RC=0）**，无代码层复现 ⇒ 失败限定在 GitHub runner 环境或瞬时依赖/资源，未定位到具体用例，不得宣称 CI 已绿。同期并发会话指引 `docs/CI_RED_PATCH_GUIDE_2026-12-22.md`（未入库、未代其收口）据 GitHub API 时间线补证：10 个 cancelled 全部落在 15:01–15:18，对应 `ci.yml:97` 的 `timeout-minutes: 15`；耗时中心为 6 组 build 被 5 处重复生成（30 次→6 次，省约 230 s），该指引未改代码未提交。WSL 复现产生 `.coverage`/`coverage.xml`/`D:＼ANSYS_Run`（28 个相对路径脚本，目录名含 U+F03A 映射冒号），已全部清理，未入库。
- E44 schema 冲突的实测定性：`kc.ingest_evidence(E38_JSON)` 在临时 store 上确实抛 `ValueError`（缺 `flux_density.gap.b_max`），证明不能"填假的空载四量"凑 ingest；正确处置是分层——noload 层零漂移 + 独立负载层残差记忆（n=1，LOO 明确 n/a）。
- 实现期间三处断言错误当场修正（非数据问题）：E44 测试把 E34 `case` 写死为 `E34_top1_t096a083c7`，实读为 `E34_t096a083c7_skew075`；E45 正交护栏把"齿槽峰峰"误判成负载峰峰，改为负载专属词元 `("T_avg","pp ≤","主谐波","跳变")`；E45 判别 Bg 常量 0.73717077523→0.737171（判别字段原值，checks 保留全精度），Imax 断言用全精度 13.481053957738446。

### 突破
- E44 新增 `e44_e38_load_ingest.py` + `tests/test_e44_e38_load_ingest.py`（14 passed）：noload schema 拒收=True，临时 store 前后对照语料 Δ=0、h=0.7 不变、可行域 113→113、翻转 34→34、Top-1 未迁移、margin Δ=0.0、LOO 四量全在声明带内；共享 store SHA `2644d9b5…` 零改动。负载层首点残差（预测非 FEA）：静态内核 24.660976 N·m→实测 25.2140（+0.553024/+2.1933%）、E31 校准 BEMF→24.975326（+0.238674/+0.9466%）、E34 真机 BEMF→25.053974（+0.160026/+0.6347%）。证据 `projects/results/ipm8p48s/e44_e38_load_ingest_2026-12-22.json` + 图 `figures/2026-12-22/e44_e38_load_ingest_401pt.png`（dpi180 三面板带单位）。
- E45 新增 `e45_top1_unified.py` + `tests/test_e45_top1_unified.py`（10 passed）：E34 空载五项（Bg 0.73717077523 / BEMF 137.61519375 / 齿槽 0.47415645442 / B_tooth 1.150697838 / B_yoke 1.1831531177）+ Bg 判别 CONFIRMED ∈ [0.727278,0.741140] 与 E38 负载四项（25.214 / 3.3428% / 0.6993% / 1.3638%，401×3 行）合一；共同几何 6 项 + 斜槽 4 项 **10/10 逐项对齐**（airgap 0.675 vs 0.6749999999999972 为浮点表示差，容差 1e-9）；口径正交通过，E38.e34Core 仅作引用。证据 `e45_top1_unified_2026-12-22.json` + 图 `figures/2026-12-22/e45_top1_unified_401pt.png`（dpi180）。
- E47 队列取空按 §4 自提 E47/E48/E49 并执行 E47：扩展 `interface_contract_checker.py` 加 `check_top1_unified()` + 3 纯函数 + 8 项硬校验全 PASS（独立重算几何 10 项/九判据/判别/正交/行数/声明对账），不污染 E36 16 级 counts；`tests/test_e47_top1_unified_contract.py` 14 passed；证据 `e47_top1_unified_contract_2026-12-22.json` + 图 `figures/2026-12-22/e47_top1_unified_contract.png`（dpi180）。

### 对 skill 的影响
- 契约维度扩到 9：Top-1 合一证据链由人工核对升为机器 8 项判定，与 E43 负载四项维度分列、互不顶替；异常只提升 overall、不污染 counts。
- §0 量化：case/天=0 AEDT（纯解析，3 项工程产出 E44/E45/E47）；参数化覆盖 +1 契约维度（10 项几何对齐 + 9 判据）；人工介入下降（E44/E45 声明对账机器化）；有效 case 率沿用 E28 13/19=68.42% 不重算。
- 诚实口径：零 AEDT，故本日无新建模图（未用整屏截图冒充）；判据/声明带/冻结资产/共享 store/既有证据 JSON 零改动，未 --freeze、未 merge；η 94.9265 % 仍上界，25 N·m 冻结基线未动。CI 两 red job 未定位到代码缺陷，需无并发窗口重跑确认，不宣称 CI 全绿。
- 队列：E44/E45/E47 DONE；E48（负载层残差记忆接入闭环选点）置唯一 `NEXT_P0`，E49 TODO，副线 TOOL_NEXT=E46 未动。

---

## 2026-12-22（14:00 副线工具线）— E46 §0 四指标能力度量索引 + 契约校验（纯解析零 AEDT）

### 问题
- 开工 `tasklist | grep -i ansysedt` = NO_AEDT_PROCESS，主线未跑可写；仓库实际 HEAD=`76b1d2e`（主线 E44/E45/E47 已提交），状态列唯一 `TOOL_NEXT`=E46（任务书"当前 E36"过时，按仓库实测执行）。他线遗留（skew_slice_check.json CRLF、5 个 .miora、2 个 PATCH_GUIDE、CI_RED_PATCH_GUIDE、ci_red_diagnosis_2026-12-22.json）一律未碰。
- BACKLOG §0 四项指标（case/天、参数化覆盖、人工介入、有效 case 率）首测数字散落在 E28 台账、E37 几何链、E39/E42 ingest、E41/E43/E47 契约与 docs/EVIDENCE_LEDGER.md 中，没有统一机器可读索引；且存在真实分母漂移陷阱：`sweep_b4x.json::summary.effective_case_rate=1.0` 是 24 个解析生成组合的几何前置通过率，与 §0 真机 FEA `13/19=68.42%` 分母不同，口头声称极易混用。

### 根因
- 实现期四处纠错（均为代码/口径问题，非数据问题）：①`fm` 局部变量在硬校验 #2–#5 间被复用覆盖，导致 #6–#8 误读人工介入的 first_measured → 拆为 `fm_case/fm_param/fm_rate/fm_human`；②`design_ledger.RATE_DEFINITION.note` 是跨行字符串拼接且含额外「分母只算真跑过的 FEA case…」句，索引首写为前缀、源码原文含 `""` 拼接符 → 索引改由 `design_ledger.RATE_DEFINITION` 直接实读，校验器去空白与 `""` 后逐字比对；③BACKLOG §0 原文为 `**≥70%**（解析预筛后）`，声明值去加粗标记，单测按两段逐字命中；④`evidence_sha256` 初漏 E36 契约文件，补齐至 14 份；⑤`valid_case_rate` 缺失时按 MISSING 返回而非 STALE，落实「证据/必需字段缺失→MISSING」。

### 突破
- 新增 `projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json`（四指标 declared/current-target-upper_bound、unit、denominator、first_measured + 14 份证据 SHA256 + 5 份文档锚点，数值全由磁盘实读）+ 扩展 `interface_contract_checker.py` 加 E46 常量区、4 纯函数（`e46_metric_map`/`e46_rate_from_ledger`/`e46_doc_anchors_ok`/`e46_sha_ok`）与 `check_capability_metrics()` 独立三态维度 + 接入 `check_contracts`/`format_table`；新增 `tests/test_e46_capability_metrics.py`（38 passed）。
- 实跑 10 项硬校验全 PASS：BACKLOG_SECTION0_ANCHORS / CASE_PER_DAY_401_SOLVES / PARAM_GROUPS_34_VERBATIM / NO_SWEEP_RATE_DENOMINATOR_MIXING / HUMAN_INTERVENTION_MACHINE_CHECKS / VALID_RATE_13_OF_19 / VALID_RATE_FAMILY_SPLIT / DENOMINATOR_EXCLUDES_BROKEN_27 / RATE_DEFINITION_VERBATIM / EVIDENCE_SHA256_UNCHANGED。
- 四项实测数字与分母：case/天=**3 次 401 点 FEA 求解/天**（E34 三片 12-18 `slices=3` 且 `tq_noload.csv=401` 行；E38 三片 12-21 `csv_rows=[401,401,401]`；零 AEDT 日=0；§0 声明 3–4 / 目标 12–16 / 24h 理论 39）；参数化覆盖 **6 组 34 CLI 参数**（5→34，8/8 几何校验、5 非法拒绝、24 扫参、链 A 7/7，证据 `param_baseline.json`）；人工介入代理 **既有 6 维度 34 项机器硬校验**（E36 1 / E40 4 / E41 4 / E42 8 / E43 9 / E47 8；E41 口径「人工逐字核对→4 项机器判定」，E42 ingest 8 项 delta 独立重算）；有效 case 率 **13/19=68.42%**（磁路族 25.0%(2/8)→预筛后 50.0%(2/4)、转矩族 100%(11/11)、27 断链占 175 语料 15.4286%、误并入稀释 19/46=41.30%，证据 `e28_evidence_ledger_2026-12-15.json` 与 `e37_geometry_linkage_2026-12-18.json`）。
- 图 `projects/results/figures/2026-12-22/e46_capability_metrics.png`（dpi180 三面板带单位：有效 case 率分母隔离 / case/天与参数数双轴 / 44 项机器硬校验分布）。

### 对 skill 的影响
- 契约维度扩至 10（E36 16 级字段 + E37 几何链 + E40 判别 + E41 Pareto + E42 ingest + E43 负载四项 + E47 Top-1 合一 + E46 §0 能力度量），E46 独立承载不污染 E36 16 级 counts；异常只提升 overall。
- §0 量化：case/天=0 新 AEDT（本轮纯解析，首测 3 次/天来自 E34/E38 既有真机日）；参数化覆盖 34 参数/6 组机器可读；人工介入代理从人工逐字核对降为 44 项机器判定（既有 34 + E46 10）；有效 case 率沿用 E28 13/19=68.42% 不重算，并锁死 `sweep_b4x` 1.0 与真机 68.42% 的分母隔离。
- 诚实口径：只读、零新依赖、零 AEDT、不改任何既有证据 JSON、不改判据、不改共享 store、未 --freeze、未碰冻结资产；零 AEDT 故无新建模图，未用整屏截图冒充。
- 队列：E46 DONE；按 §4 自提 E50（34 参数逐项覆盖度索引）置副线唯一 `TOOL_NEXT`，E51/E52 TODO；主线 `NEXT_P0`=E48 未动。门禁数字见当日回复。

---

## 2026-12-23（11:30 触发，CI 红根因定位 + E48 + E49；主线）

### 问题
- 开工实测 HEAD==origin==main=`19ffe4c`（副线 E46 提交），状态列唯一 `NEXT_P0`=E48；无 AEDT 进程/孤儿锁。开工 CI 核验 run `50991282790`（head `19ffe4c` 逐位一致）`conclusion=failure`：16 job = 3 success + **4 failure**（`Test (macos-latest · py3.12)` 847s、`Test (macos-latest · py3.13)` 592s、`Test (ubuntu-latest · py3.12)` 688s、`Test (ubuntu-latest · py3.13)` 710s）+ 8 cancelled（全部 911–918s，命中 `ci.yml:97` `timeout-minutes: 15`）+ 1 skipped。按「红 CI = 提交不是可信基线」优先排查，临时插队理由写入 BACKLOG E48 行与账本；E48 纯解析零 AEDT 并行推进，不占 AEDT 单实例预算。
- GitHub API `/actions/jobs/<id>/logs` 仍 403（无 admin 权限），`check-runs/<id>/annotations` 仅给 `Process completed with exit code 1`，无失败用例名。

### 根因
- **WSL Ubuntu 22.04 / Python 3.12.3 干净检出复现 CI 原命令**（`pytest --cov=scripts --cov-report=xml --cov-report=term-missing -v`）：**16 failed / 1105 passed / 22 skipped，743.60 s，RC=1**，失败清单集中在 E36/E37/E40/E41/E42/E43/E46/E47 8 个契约测试文件，全部报 `overall=STALE == PASS`。
- 单独运行 `interface_contract_checker.py --json` 定位唯一 STALE 维度 = `capability_metrics`，硬校验 `EVIDENCE_SHA256_UNCHANGED` 报 4 份证据 SHA 漂移（`e28_evidence_index_2026-12-15.json` / `e28_evidence_ledger_2026-12-15.json` / `e34_p2_top1_check_2026-12-18.json` / `e38_top1_load_rediagnose_2026-12-21.json`）。
- **真因是行尾归一化，不是证据被篡改**：`.gitattributes` 对这些 JSON 设 `text=auto eol=lf`，Linux CI 检出 LF（CRLF 计数 0），Windows 工作树为 CRLF；E46 索引登记的 SHA 来自 Windows CRLF 字节，LF 归一化后 Windows 文件 SHA 与 Linux 文件 SHA **逐位一致**（例 `e38_top1_load_rediagnose_2026-12-21.json` Win-LF=`caf4eb06c18c3f8c` == Linux=`caf4eb06c18c3f8c`）。结论：CI 红 = E46 契约校验把「行尾字节差」误判为「内容篡改」，16 个失败全为同一根因；8 个 cancelled 是另一独立根因（套件耗时贴 900s 悬崖，6 组 build 被 5 处重复生成 30 次→6 次可省约 230s）。
- 实现期两处纠错：①E48 `_snapshot` 误读 `loo["quantities"][q]["within_declared"]`，实为 `within_declared_band`；②E49 建模图脚本用 `os.makedirs(FIG, exist_ok=True)`，IronPython 2.7 报 `TypeErrorException: makedirs() got an unexpected keyword argument 'exist_ok'`，改 try/except 后修复（与 E38 同口径）。

### 突破
- **CI 根因修复（零改判据/零改证据 JSON/零解冻）**：`interface_contract_checker.py` 新增 `_sha256_eol_variants()`，`e46_sha_ok()` 比较原始 / LF / CRLF 三种行尾变体 SHA，只容行尾差异、内容篡改仍 STALE；`tests/test_e46_capability_metrics.py` 加回归护栏 `test_e46_sha_ok_eol_normalized_not_content_tampered`。同步落地会话级缓存治超时：`tests/conftest.py` 加 `six_group_build_sha` session fixture（保 `geom["status"]=="PASS"` 断言），`tests/test_run_motor.py` / `test_e22_prescreen.py` / `test_e23_run_prescreen.py` 改读缓存，`e25_imax_target.six_group_sha()` 加 `lru_cache(maxsize=1)` 使 e33 复用；6 组 `LOCKED_BUILD_SHA` 与用例总数逐字不变。
- **E48 DONE（纯解析零 AEDT）**：新增 `e48_load_layer_selection.py` + `tests/test_e48_load_layer_selection.py`（24 passed）。从 E44 实读首个负载真机点，负载层因子取 `e34_measured_bemf` 残差 `factor=1.006387269`（+0.160026 N·m / +0.634673%，预测 25.0539735 N·m 非 FEA，实测 25.214 N·m）。前后对照：空载语料 7→7、h 0.8 不变、可行域 113→113、翻转 33→33、Top-1 与 P1–P3 设计点零迁移、margin 0.113288 零漂移、LOO 四量全在声明带内；负载层 Imax 目标 13.491821→13.406192 A（−0.6347%）、固定 Imax 下 T_avg 预测 +0.160026 N·m。**n=1 时 LOO 明确 `n/a (n=1)` 不编造**，常数偏置跨设计点成立标 `assumption=待验证`。共享 store SHA `2644d9b5…` 零改动、声明带/GUARD_*/判据零改动。证据 `e48_load_layer_selection_2026-12-23.json` + 图 `figures/2026-12-23/e48_load_layer_selection.png`（dpi180 三面板带单位）。

### 对 skill 的影响
- CI 两个独立根因均定位并修复（E46 行尾 SHA 误判 + 15min timeout），不再以「runner 环境偶发」含糊收口；三态护栏对内容篡改仍有效，6 组冻结脚本 SHA 与用例数零变化。
- §0 量化：case/天由 E49 真机决定（E48 零 AEDT）；参数化覆盖未变（6 组 34 参数）；人工介入下降（CI 失败由不可复现降为单点行尾归一化修复 + 30→6 次重复生成）；有效 case 率沿用 E28 13/19=68.42% 不重算。
- 诚实口径：E48 零 AEDT；判据/声明带/冻结资产/共享 store/既有证据 JSON 零改动，未 --freeze、未 merge；η 94.9265% 仍上界，25 N·m 冻结基线未动。CI 最终是否全绿以 push 后 GitHub Actions 实跑为准。
- 队列：E48 DONE；E49（Top-1 三片斜槽全损耗 401 点真机）置唯一 `NEXT_P0` 并 DOING。

### 当日追加（12-23 气隙磁密圆周展开图固化进每日主线）

- **问题**：气隙磁密完整圆周展开双图（Br+Bt / Br）与半极距波形+FFT 已出图并入库（`366a73a`），但每日主线 11:30 提示词尚未把这一步列为必做，缺分析报告与自优化迭代任务。
- **根因**：`plot_gap_flux.py` / `plot_gap_flux_circle.py` 是纯解析零 AEDT 后处理，挂靠在真机空载 CSV 上，若不在提示词里明确触发条件与口径，容易出现「跑了空载却没出圆周图」或「把 `Br_max` 与 Bg、`h=12` 幅值与齿槽混用」。
- **突破**：新增 `docs/GAP_FLUX_ANALYSIS.md`（E34 真机实测 `Bg 0.737170775` / `Br_max 0.734194040` / `Bt_max 0.178700944` / `Br(0°) 0.485837239` / `h12 2.2210%` / `r_gap 46.3025 mm` / 周长 `290.9272 mm` / 极距 `36.3659 mm` / 2896 点，峰值位置 Br=|B| 同在 θ=0.875°、|Bt| 峰在 θ=15.5°；8 极对称延拓 4 电周期、90° 周期/45° 反对称残差 0 属构造恒等非实测校验）；`docs/BACKLOG.md` §8 新增 E53（气隙磁密自动出图与波形→诊断→选点自优化闭环，状态 `TODO`，不占 `NEXT_P0`=E49/`TOOL_NEXT`=E50）；主线 automation `74244a4a` 在【真机执行口径】与【每日必做】加入双脚本出图与口径纠偏，rrule 仍为每日 11:30。
- **对 skill 的影响**：零 AEDT、不改判据/声明带/共享 store/既有证据 JSON、未 `--freeze`；后续每次真机空载 401 点后必出 3 张 dpi180 图 + 两份证据 JSON，无新空载时复用最新 CSV 并注明；§0 人工介入维度由 E53 落地（自动挑图与数值核对→单命令复现 + ≥10 项三态护栏）。

### 当日追加 2（12-23 周检专项：B(θ)/FFT/云图/力波空间阶次可行性）

- **问题**：能力矩阵两行标 ✗——「气隙磁密波形图 B(θ) 没有专门出图」与「空间谐波 FFT / 云图没做（G6 NVH 卡点：只有单时刻空间分布，无力波频率维度）」。用户要求试可行性并写进周检，每周一次、不进每日仿真预算。
- **根因**：①AEDT 21.1 `FieldsReporter.CreateFieldPlot` 对本工程报 `Plot definition data is not valid for this defintion type`，`ExportFieldPlot` 不在 `oDesign` 上，`ExportPlotImageToFile` 需已存在 Plot Folder（MCP server 新版本写法不适配 21.1）；②首次 `-RunScriptAndExit` 中断残留 `.aedt.lock` + `.asol*.semaphore` 导致用户桌面弹窗 `Project ... is locked and cannot be opened`（`tasklist` 确无进程）；③半极距对称延拓算 Br² 会因 Br 峰偏离 0°（θ=0.875°）引入 m=4 伪阶次，Hanning 窗又把 DC 泄漏成 m=1、m=8 泄漏成 m=7/9。
- **突破**：①波形 B(θ) 与圆周展开、h=12 FFT 已在前一步验证可行，直接写进周检；②云图改走已验证的 `FieldsReporter.ExportToFile`，在已求解 E34 s1 上导出 0–45° 整极距 121×181=21901 点 `Mag/ScalarX/ScalarY`（t=0.02 s，零重解 5.2 s），按 8 极延拓渲染 `Mag_B` 云图（`Mag_B_max 1.277120 T`、气隙带单片 `0.710744 T`）；③由整极距真机 Bx/By 插值得 Br(θ)，8 极 Tile 成严格 45° 周期 1440 点，用精确周期 DFT（矩形窗）算 `p_r=Br²/(2μ0)`，得主导 m=8 70302.75 Pa（2p）、m=16 48889.18、m=24 29305.79、静态均值 138934.32 Pa；④只清目标工程 3 个孤儿锁后重试成功。新增 `plot_field_cloud.py`、`docs/WEEKLY_AUDIT_2026-12-23.md`，扩展 `docs/weekly_audit.json`，周检 automation `386a03a5` 加入每周一次专项（rrule 未改）。
- **对 skill 的影响**：两项均已检验可行并写进周检，频次每周一次、从已求解工程导出零重解；**单时刻空间阶次 ≠ 力波频率维度**，B8/G6 维持 `NEED-DECISION`（需授权多时刻场 FEA + 结构模态/应力 FEA）；判据/状态/冻结资产/共享 store 零改动，未 `--freeze`。

---

## 2026-12-24（11:30 触发，CI 红排查 + E49 + E53；主线）

### 问题
- 开工实测 HEAD==origin==main=`7661b22`，状态列唯一 `NEXT_P0`=E49；无 AEDT 进程。开工 CI 核验 run `51258709114`（head `7661b22` 逐位一致）`conclusion=failure`：16 job = 8 success + **7 在 `Run pytest with coverage` 命中 15min timeout 被 cancelled**（`Test (ubuntu-latest · py3.10)`、`Test (windows-latest · py3.10/py3.11)`、`Test (macos-latest · py3.10/py3.11/py3.12/py3.13)`）+ 1 skipped + **0 个 `conclusion=failure` job**。按「红 CI = 提交不是可信基线」优先排查，临时插队理由写入 `docs/BACKLOG.md` E49 行与 IPM 账本。
- E49 12-23 已跑完 s0（2115.9s）/s1（2109.3s），s2 因会话中断停在 `CONFIG_SAVE_OK` 留 `.aedt.lock`；清锁后重跑 s2 原工程在 10.5s 报 `Internal Solver Error: 'Missing data to continue solution process!'`（`BEFORE_CORELOSS=1` 说明旧工程已带半截求解/配置状态）。
- 当日无新空载真机，气隙磁密圆周展开图须复用 E34 CSV 并标注「复用既有 CSV，非新仿真」。

### 根因
- CI 红不是测试失败而是 900s 超时悬崖：本地用 CI 原命令 `pytest --cov=scripts --cov-report=xml --cov-report=term-missing -q` 实跑 **1165 passed / 3 skipped，388.44s（第一次）/ 363.09s（共享缓存后），RC=0**；`--durations=25` 定位 6 组 build 生成仍被 conftest 与 `e25_imax_target.six_group_sha()` 各算一次（各 ~36s），加上 macOS/Ubuntu py3.10 runner 比本机慢约 2×，超过 15min 即被取消，run 结论为 failure。
- E49 s2 失败根因是中断后的 `.aedt` 求解状态损坏（非几何/判据问题）；按 12-02 `t090_cps8 s1` 先例，换新工程名从 E38 原工程干净复制重跑即可，不删失败日志与失败导出状态。
- `e49_top1_full_loss.py::_average_csvs()` 首版平均后只写单列 y，`e8_loss_analysis.read_series()` 需要 `x,y` 两列 ⇒ `--post` 报「转矩 CSV 缺失」；改为写 `x,y` 两列（x 取 slice0 时间轴）后通过，属后处理格式 bug，非 FEA 数据问题。

### 突破
- **CI 两处最小修复**：`.github/workflows/ci.yml` test matrix `timeout-minutes: 15→25`（仅 1 行，不弱化任何测试/判据）；`tests/conftest.py` `six_group_build_sha` fixture 改为复用 `e25_imax_target.six_group_sha()` 进程级 `lru_cache`（省 ~36s 重复生成，6 项 `LOCKED_BUILD_SHA` 与用例总数逐字不变）。定向 91 passed；CI 原命令全量 **1165 passed / 3 skipped，363.09s，RC=0**；ruff 绿、guard FROZEN-ASSETS-OK。
- **E49 DONE（Top-1 三片斜槽全损耗 401 点真机）**：s2 换新工程 `M3_e49i134r_s2.aedt` 干净重跑 `ANALYZE_OK 1911.4s`、6×401 行；原失败留档 `e49_full_loss_s2.log.fail_20261224_165126` 与 `full_loss_export.json.fail_20261224_165126`。3 片 × 6 条 `Transient` 导出逐点平均后独立重算：**T_avg 24.9898 N·m / 峰峰 3.4637% / 主谐波 0.6974% / 跳变 1.3730% 四项全 PASS**（vs E38 25.2140 delta −0.2242 N·m，`ConsiderCoreLossEffectOnField=True` 预期副作用，E38 证据 SHA `a23906b8…` 逐位不变）；**P_cu 113.7860 W ≤160 W PASS**、P_fe 53.3878 W（定 53.3356/转 0.0522）、P_pm 0.0000 W、**η 95.9152% ≥93.8% PASS_TARGET（上界：P_stray NOT_MODELLED；JFE 35JN270 库替代 M270-35A，assumption=待验证）**。与 E13 94.9265%/157.0004 W 属**不同设计点**（cps=7 三片斜槽 Top-1 vs cps=8 单片），禁止混比。证据 `projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json`，图 `projects/results/figures/2026-12-24/e49_top1_{full_loss,geometry}.png`（dpi180 + `ExportModelImageToFile`）。
- **E53 DONE（E49 后按序取首个主线 TODO，纯解析零 AEDT）**：新增 `gap_flux_report.py` + `tests/test_gap_flux_report.py`（11 passed），单命令对 E34 复现 `Bg 0.737170775 / Br_max 0.734194040 / Bt_max 0.178700944 / Br(0°) 0.485837239 / h12 2.2210% / 周长 290.9272 mm / 极距 36.3659 mm / 2896 点`，诊断条目 0；3 张 dpi180 图 + 合并证据 `gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json`；`docs/GAP_FLUX_ANALYSIS.md` §9 记录当日「复用既有 CSV，非新仿真」。

### 对 skill 的影响
- CI 超时根因由「不可复现」收敛为「15min 超时悬崖 + 重复 6 组 build」，两项均已最小修复；最终是否全绿以 push 后 GitHub Actions 实跑为准，不宣称全绿。
- §0 量化：case/天=1 个新 401 点切片求解（s2 1911.4s；s0/s1 为 12-23 既有真机）+ 零 AEDT 的 E53；参数化覆盖未变（6 组 34 参数）；人工介入下降（CI 30→6 次 build 再合并为 6 次 + 气隙三图与诊断单命令化）；有效 case 率沿用 E28 13/19=68.42% 不重算。
- 诚实口径：判据/声明带/冻结资产/共享 store/E38 证据零改动，未 `--freeze`、未 merge；η 95.9152% 仍上界，25 N·m 冻结基线未动；未用整屏截图冒充建模图。
- 队列：E49/E53 DONE；按 §4 自提 E54/E55/E56，E54 置唯一 `NEXT_P0`，副线 `TOOL_NEXT`=E50 未动。

---

## 2026-12-24（14:00 触发，E50 逐参覆盖度索引；工具线）

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写；HEAD 起点 `3b653ab`（主线 E49/E53），状态列唯一 `TOOL_NEXT`=E50（任务书仍写 E36 已过时，按仓库实测执行）。
- §0 与 E46 均宣称「参数化覆盖 6 组 34 CLI 参数」，但此前无逐参映射：哪些参数真机 FEA 取值可追溯、哪些仅解析校验、哪些只是控制开关，无法按项举证，存在把「34 项 CLI 声明」笼统当成「34 项已真机验证」的口径风险。

### 根因
- `run_motor.py::SPECS` 是 34 项护栏单一真源，但真机证据 JSON 的字段命名与 CLI 参数并非一一对应（`tpm`↔`pm_t`/`pm_t_mm`、`stack`↔`stack_length`、`init-deg`↔`rotor_init_deg_mech` 列表、`imax`↔`imax_a`/`current_A`），且部分参数只进几何校验或控制流（`layers` 仅声明 + 1/2 区间校验、build_script 未消费；`wind-wire` 明确不进 FEA）。
- 索引若采信自身声明的 tier/value 或允许 `sweep_b4x.json`、`param_baseline.json` 等解析产物作真机证据，会把解析覆盖冒充真机覆盖。

### 突破
- **E50 DONE（纯解析零 AEDT）**：新增根目录 `e50_param_coverage_index.py`（AST 读 `run_motor.py::SPECS` 不执行主线脚本）+ 证据 `projects/results/ipm8p48s/e50_param_coverage_2026-12-24.json` + 扩展 `interface_contract_checker.py::check_param_coverage()`（10 项硬校验，独立承载不污染 E36 16 级 counts）+ `tests/test_e50_param_coverage.py` + 图 `figures/2026-12-24/e50_param_coverage.png`（dpi180 三面板带单位）。
- **三档硬数据 23/11/0（34 参数，23 项真机可追溯）**：真机可追溯 23、仅解析/控制 11、未验证 0；其中 **12 项在真机中取过非默认值**（stator-od 120 mm / stator-id 74.4 mm / airgap 0.54 mm / stack 200 mm / Hs2 14.85 mm / cps 7 / tpm 0.96·0.52 mm / pole-arc 0.83 / init-deg ±2.8125° / imax 13.481054·13.978 A / stop 0.2 s / dt 0.0005 s）。分组真机档：stator 6/6、slot 8/8、winding 1/5、rotor 3/5、execute 5/7、validate 0/3；11 项仅解析/控制逐项点名（`coil-pitch`/`layers`/`wire-diam`/`wind-wire`/`glue-gap`/`rotor-id`/`case`/`run`/`check-only`/`json`/`quiet`）。
- 护栏：12 份 401 点 FEA 证据白名单逐条实读，禁 `sweep_b4x.json`/`param_baseline.json`/预筛 JSON 冒充；逐参 tier、字段取值、matched、计数、代码符号 `file::symbol`、单测 `def test`、文档锚点与 LF 归一化 SHA256 全量独立重算。修正一处口径：`param_baseline.json::param_groups.execute.case="baseline"` 与 CLI 默认 `"default"` 属已核对合法覆盖，显式登记不误判漂移。

### 对 skill 的影响
- §0 参数化覆盖第一次落到逐参证据：23/34 真机可追溯、12/34 非默认真机变体、11/34 仅解析或控制，杜绝「34 参数全已真机验证」的口头声称；`layers` 的代码消费缺口与 `wind-wire` 不进 FEA 边界显式留档，不为此改冻结资产或判据。
- 诚实口径：零 AEDT、只读；既有证据 JSON/判据/共享 store/冻结资产零改动，未 `--freeze`、未 merge；case/天与有效 case 率沿用既有口径不重算（E50 不产生新 FEA 算例）。
- 队列：E50 DONE；按 §4 自提 E51（401 点求解时长台账与 case/天上限）置副线唯一 `TOOL_NEXT`，主线 `NEXT_P0`=E54 未动。

## 2026-12-24（晚间交互）— 用户 B 方案圆顶直槽 + 扁线填充平衡点 A

### 问题
- 用户对现梨形槽不满意（铜窗仅占槽 43.28%，`y_pad` 0.2248 挨着 0.20 工艺下限），给出目标槽型截图（窄颈 1.0×0.5 → 台阶 3.5 → 圆顶直槽 Rs=1.75）并要求铜线尽可能填满；选定 B 方案（保 48 槽、台阶外移满足齿宽判据），确认绕组为矩形扁线、槽顶半圆留空，要求按平衡点 A 计算铜线宽度使转矩/发热不差于现状后实施。

### 根因
- 截图 Bs2=3.5 若在近槽口台阶扩张，48 槽齿宽仅 2.65 mm、B_tooth 2.05 T > 1.65 判据；3.5 宽最小合法台阶须退到 r=51.96（B_t 1.6478 贴线，铜窗 23.377 mm²/54.38%）。齿宽约束随半径放宽 ⇒ 收窄槽身、前移台阶可同时拉长直身与扩大铜窗。
- 实现期两处纠错：① 新增 `--slot-type`/`--slot-r-step` 到 `run_motor.SPECS` 破坏 E50 的 34 参数契约（`test_six_groups_cover_all_params`）→ 撤回 `run_motor.py`，改用独立 `capsule_a_noload.py` 驱动；② `derive_slot` 对 capsule 仍用梨形反推值（Bs2=3.5/Rs=1.75），致生成脚本 `exp_stator` 期望 8370.02 与实际 8777.35 不符 → 改为 capsule 直读 cfg 实际尺寸。

### 突破
- 解析权衡前沿（36 个 8 项 PASS 候选）定平衡点 A（Bs2=2.9, Rs=1.45, r_step=48.17, Hs2=16.5, yoke=12）：槽面积 43.975 mm²、9 项几何全 PASS（B_t=1.5992 ≤1.65 留 0.0508 T 解析裕度）、扁线双边 **12.92 × 1.0252 mm**（单条 13.2460 mm²、双边铜窗 26.4920 mm²、占槽 60.24%、边距 0.2248 mm），J_peak 1.3009→1.0177 A/mm²、P_cu 估算 113.7860→89.02 W（−24.77 W，`assumption=待验证`，须真机确认）。
- 以 opt-in `slot_type="capsule"` 落地 `scripts/slot_profile.py` / `ipm_geom.py` / `spm_build.py`，梨形基线路径逐位不变（104 项既有测试全过）；guard 同步 3 个哈希，`tests/test_capsule_a.py` 10 passed；三片 M1 `VALIDATE_OK`，401 点空载求解进行中。

### 对 skill 的影响
- 槽型 7 维参数首次可拓扑扩展（capsule 不破坏 pear 与 34 参数契约）；E57 记入 BACKLOG `DOING`（不占唯一 `NEXT_P0`=E54 / `TOOL_NEXT`=E51）；判据未改、失败留档、铜耗与转矩结论待 401 点真机，不把解析估算当 FEA 结果。

### 当日追加 4（12-24 晚间）— 平衡点 A 三片空载真机五项全 PASS + 用户停仿真指令

- **问题**：用户 12-24 20:08 要求「做完此次仿真就停止，我要玩游戏，需要内存；把剩下的任务写到每日迭代主线；检查副线；周检目标=当前槽型电机转矩 0→25 仿真图、气隙磁密、热分布、网格剖分」。
- **突破**：三片 401 点空载真机完成（1395.8 / 1576.5 / 1809.8 s，各 9 CSV），`capsule_a_noload.py --check` 逐点平均后五项判据全 PASS：`Bg 0.73713974293 T`（vs E34 0.73717077523，−0.0042%）、`BEMF 137.65490044 V`（+0.029%）、齿槽 `0.47355677 N·m`（−0.126%）、`B_tooth 1.13529430 T`（−1.34%）、`B_yoke 1.20037501 T`（+1.46%），全部不劣于 E34；`SHEET_AREA StatorOuter=8777.3262` 与解析期望 `8777.349961` 对账（差 0.024 mm²）。零 AEDT 出气隙磁密波形/FFT/圆周展开双图，`Br_max 0.734164 T / Bt_max 0.178519 T / h12 2.216%`。真机结束后 `tasklist` 确认 `NO_AEDT_PROCESS`，未再启任何新仿真。
- **对 skill 的影响**：每日主线 `74244a4a` 写入 E57 后续（E57 收口→负载四项+全损耗 P_cu≤113.7860 W→转矩 0→25 起动曲线→E54/E55/E56）与内存纪律；周检 `386a03a5` 写入四项周检目标（转矩 0→25 / 气隙磁密 / 热分布 / 网格剖分，`weekly_audit.json::weekly_goals_2026_12_24`），rrule/状态均未改。副线 12-24 14:00 已 DONE E50（commit `9c614ff`），`TOOL_NEXT`=E51；主线 `NEXT_P0`=E54。CI run `51576106323`（head `9899293`）11 job failure，本地全量 `1218 passed / 3 skipped` 全绿，平台差异待主线定位。
- **诚实口径**：负载四项与 P_cu≤113.7860 W 未跑真机（用户要求停仿真），估算 89.02 W 仅 `assumption=待验证`；热分布 B7 仍 BLOCKED（AEDT 21.1 Maxwell 2D 无独立 Thermal），不得把损耗云图冒充温度场。

### 当日追加 5（12-24 20:50）— Winding Plot 波形异常诊断（E58，明日修复）

- **问题**：用户截图 `Winding Plot 1`（三轴 Y1 [Wb] −0.38..+0.37 / Y2 [V] −100..−200 / Y3 [p.u.] −1..+1），磁链与电压呈平顶/梯形，要求排查原因并明天改。
- **根因**：两个独立现象叠加——① **Y2 轴范围全负且倒置**（`−200 ~ −100 V`），感应电压真值 `−dλ/dt` 为 ±174.33 V 零均值交流，正半周与 −100 V 以上全部越界被裁平，属**报表轴设置错误**；② **磁链平顶是真实物理波形**，非求解出错：平衡点 A 三片平均 `flux_a.csv` `|λ|max=0.318811 Wb`，`|λ|>0.295` 占 **22.94%**，三相 120° 对称、均值≈0（A 6.42e-09 / B 6.66e-04 / C −6.66e-04），由 8p48s 集中绕组 + 极弧 0.83 + 短距 5/6 决定；平顶小凹陷为 48 槽齿槽调制（h=12 2.216%）。`
- **证据链**：`−dλ/dt` 峰值 ±174.33 V、RMS 137.7557 V，`bemf_block` 相 RMS 137.6549 V、线 THD 0.867% PASS（118–145 V 窗）；负载 E38 `flux_a.csv` 为 ±0.3496 Wb（电流电枢反应叠加），形态同类。空载 `CURRENTS={"A":"0A","B":"0A","C":"0A"}`（`spm_build.py:465`），若 Plot 出现非零正弦 InputCurrent 则属负载工程或激励表达式未改。
- **明日修复**：BACKLOG E58 `TODO` + 主线 `74244a4a` 已置 12-25 开工第一项——三轴改对称（Y1 ±0.35 Wb / Y2 ±200 V / Y3 ±1.00 p.u. 或电流 A），重出 dpi180 图 + 证据 JSON，附「磁链平顶为真实物理，非削波」说明；**禁止为看起来像正弦而改判据/匝数/极弧**；零重解优先，未启 AEDT。

### 当日追加 6（12-24 21:45）— CI 11 job 全红真因定位与根治（非 macOS/Ubuntu 定制问题）

- **问题**：用户问「CI 提交问题怎么解决不了？删除掉为 macOS 和 Ubuntu 定制的内容能解决吗？」；run `51591860925`（head `0ea976c`）11/12 test job failure，覆盖三平台全 Python 版本，耗时 6.5–22.7 min（均未触 25 min timeout）。
- **根因**：**不是平台矩阵问题，删 macOS/Ubuntu 定制完全无效**。12-24 commit `3b653ab` 新增 E53 `gap_flux_report.py` 把结果目录写死 `D:/桌面/ANSYS MaxWell_skill/projects/results`（`plot_gap_flux.py` / `plot_gap_flux_circle.py` / `plot_field_cloud.py` 同），且证据 JSON 的 `png`、`source_evidence.wave_json`、`pre_run_sha256` 键全记本机绝对路径；`tests/test_gap_flux_report.py` 的 `e34_report` fixture 直接 `open()` 这些路径且无 skip 保护 ⇒ 任何非 `D:/桌面/ANSYS MaxWell_skill` 检出（CI 三平台全部）必挂。时间线佐证：`7661b22`（12-23）0 failure，`3b653ab` 引入 E53 后首次完整跑 `51559742703` 即 11 failure。本机全量 1218 passed 是因 D 盘路径恰好存在。CI job 日志 API 403（需 admin）、check-runs annotations 仅 `Process completed with exit code 1`，靠 CI 等价 venv（`pytest 8.4.2 / numpy 2.5.5 / matplotlib 3.11.2`）+ 异路径 git clone 复现定位。
- **突破**：4 个根目录脚本统一 `RESULTS` 由 `__file__` 推导 + 新增 `rel_repo_path()` 把证据路径写为仓库相对 POSIX；`tests/test_gap_flux_report.py` 图片路径按 `ROOT` 解析，并加 `test_evidence_paths_are_repo_relative` 护栏禁绝对路径回归；重生 3 份 E34 证据 JSON。异路径干净 clone（`E:/Temp/ci_clone`）+ CI 等价 venv 全量 **1218 passed / 3 skipped**，ruff 全过、contract PASS。
- **对 skill 的影响**：不动 `.github/workflows/ci.yml` 平台矩阵、不改判据、不碰冻结资产与 `--freeze`；确立新规「证据 JSON 只记仓库相对路径，禁止写 `D:/桌面/...` 或 `D:/ANSYS_Run/...` 绝对路径」。

## 2026-12-25（03:02 定源）— I2 全整直径 + Hs1=1 mm 新槽型

### 问题
- 用户 12-25 要求 `Hs1` 改为 1 mm，定转子直径采用取整设计避免加工难度，并计算新槽型；随后确认采用 **I2 全整方案**，要求按已有清单写明日的迭代计划。

### 根因
- 48 槽在 `r_step=r_bore+Hs0+Hs1=48.5 mm`（ID94）处槽距 `2π·48.5/48 = 6.350 mm`，扣齿宽下限 `b_t_min=3.3007` ⇒ `Bs2 ≤ 3.048 mm`；Hs1=1 mm 强制槽身宽收窄，不能照搬现 Bs2=2.9 之外的宽槽。
- 现直径 `150/93/0.675/91.65/89.73` 后三者非整数；要让定转子直径全整毫米，气隙只能取 0.5 或 1.0 mm（0.675 下 93−2g 不可能为整数），气隙变动联动 Bg/BEMF，必须同时调 t_pm/cps。

### 突破
- I2 定源：`stator_od=150 / stator_id=94 / airgap=1.0 / rotor_od=92 / spm_core_od=89 / t_pm=1.5 / cps=7 / arc=0.83 / skew=0.75`；槽 `capsule, Bs0=1.0, Hs0=0.5, Bs1=1.0, Hs1=1.0, Bs2=3.0, Rs=1.50, Hs2=16.0, r_step=48.5, yoke=12`；扁线双边 `12.52 × 1.0752 mm`（单条 13.4615 mm²、双边 26.923 mm²、占槽 60.86%、边距 0.2248 mm、顶部半圆留空）。
- 9 项几何解析全 PASS：槽面积 44.234 mm²、B_tooth 1.6254 ≤1.65（余 0.0246 T）、台阶齿宽 3.3506 ≥3.3007、槽底净距 5.050 mm；E19 域外推预测 Bg≈0.7452 T / BEMF≈138.51 V / Imax≈13.365 A / P_cu≈111.8 W（`assumption=待验证`，t_pm=1.5 与 g=1.0 均超 E19 标定域 [0.65,0.96]）。
- BACKLOG E59 `TODO` 写明日的迭代计划；12-25 主线 = E58 轴修复 + E59 I2 槽型解析→建模→三片 401 点空载真机（单日唯一真机，~82 min）；E57 负载与起动曲线顺延 12-26/12-27；两线 rrule 与唯一锚点（主线 E55 / 副线 E51）未动。

### 对 skill 的影响
- 直径取整与 Hs1=1 mm 首次成为可复算定源；气隙 1.0 mm 降低加工/装配难度，代价是磁钢 0.96→1.5 mm（+56%）与 E19 域外推，须真机闭环；本轮纯解析零 AEDT、未改代码与冻结资产、未 `--freeze`。
- **CI 后续核验（03:10）**：修复提交 `2e70efd` 的 run `51605243029` 仍 **9 failure / 3 cancelled**（macOS 1 + Ubuntu 4 + Windows 4，耗时 5.8–21.6 min，未触 timeout），较修复前 11 failure 减少 2 个，说明绝对路径修复有效但**尚有第二个跨平台根因未定位**。异路径 Windows clone 1218 passed 全绿，剩余失败疑与 CI runner 缺失 `D:/ANSYS_Run` 或 Linux/macOS 路径/行尾语义有关；已列为 12-25 主线开工第一排查项（需仓库 owner 授权读 job log 或在 Linux 干净环境复现，勿再凭猜测改 ci.yml）。

## 2026-12-25（11:30 触发，16:36 起跑）— CI 第二根因根治 + E58 Winding Plot 三轴对称修复

### 问题
- 开工 CI run `51649303128`（head `cfdfdbc`）`conclusion=failure`，16 job = 8 failure（三平台 `Test (ubuntu/windows · py3.10–3.13)` 全组）+ 5 cancelled + 1 skipped + 3 success；2e70efd 修复后仍有 8 failure，API 日志 403 无 admin 权限。
- 用户 12-24 截图指出的 Winding Plot 1 Y2 轴全负 `−200 ~ −100 V` 导致感应电压越界被裁平（E58）。
- 11:30 起算 5h 收工窗口（16:30）已过，E59 三片 401 点空载约 80 min，不硬跑以免留孤儿锁与半截 CSV。

### 根因
- **CI 第二根因（实锤复现，非猜测）**：WSL Ubuntu 22.04/py3.12.3 干净异路径 clone `cfdfdbc` + CI 等价 venv 跑全量 `pytest -q` 得 `1194 passed / 22 skipped / 6 errors`，6 个 error 全在 `tests/test_gap_flux_report.py::e34_report` fixture：调用 `gap_flux_report.build_report()` 默认 `avg_dir = D:/ANSYS_Run/csv_spm_m2_e34_t096a083c7_skew075_avg`，CI 无该外部 FEA CSV ⇒ `FileNotFoundError: gap_bx.csv`。2e70efd 只修了证据 JSON 的 png/wave_json/pre_run_sha256，漏了三份 E53 证据 JSON 的 `avg_csvdir` / `source_avg_csvdir` 仍是 `D:/ANSYS_Run/...` 绝对路径，且测试 fixture 依赖外部 CSV。
- **E58 根因**：Y2 轴设置错误属报表轴范围问题；Y1 磁链平顶是 8p48s 集中绕组 + 极弧 0.83 + 5/6 短距的真实物理波形，非求解削波（三相 120° 对称、均值≈0、−dλ/dt 峰值 ±174.33 V、RMS 137.76 V、线 THD 0.867% PASS）。

### 突破
- **CI 根治**：`plot_gap_flux.py` 新增 `symbolic_avg_dir()`（仓库内记相对路径、外部 RUN_DIR 记 `RUN_DIR/<basename>`，禁写机器绝对路径），`plot_gap_flux_circle.py` / `gap_flux_report.py` 同步使用；3 份 E53 证据 JSON 重生（`source_avg_csvdir` 改 `RUN_DIR/csv_spm_m2_e34_t096a083c7_skew075_avg`，SHA 稳定、数值逐位不变 Bg 0.737170775 / Br_max 0.734194040 / Bt_max 0.178700944 / h12 2.2210%）；`tests/test_gap_flux_report.py` fixture 改为「本机有外部 CSV 则重出图，CI 无外部 CSV 则读已提交合并证据 JSON」+ 新增 `test_evidence_json_has_no_machine_absolute_paths` 护栏。
- **E58 DONE（零重解）**：新增 `e58_winding_plot_fix.py` + `tests/test_e58_winding_plot_fix.py`（6 passed），Y1/Y2/Y3 三轴对称，旧轴 e_A 越界 **64.59% → 0.00%**，dpi180 图 `projects/results/figures/2026-12-25/e58_winding_plot_symmetric.png` + 证据 `projects/results/ipm8p48s/e58_winding_plot_fix_2026-12-25.json`（全仓库相对路径）。

### 对 skill 的影响
- CI 新规落地为可执行护栏：证据 JSON 中 `avg_csvdir` / `source_avg_csvdir` 同样禁止绝对路径；测试 fixture 不得依赖仓库外 `D:/ANSYS_Run` 文件，CI 只读已提交证据或跳过。不删失败数据、不改判据、不碰冻结资产、未 `--freeze`。
- E59 顺延 12-26（单日唯一三片真机），E57 负载与起动顺延其后；主线唯一 `NEXT_P0` 仍 E55，副线 `TOOL_NEXT` 仍 E51，rrule 未动。零 AEDT 求解，内存释放。

## 2026-12-25（14:00 触发，17:00 起跑）— 工具线 E51 + 分担主线 E54/E56 全 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线 11:30 已收工（HEAD `2ccf012`），本线可写。BACKLOG 状态列唯一 `TOOL_NEXT`=E51（E50 12-24 DONE），分担项 E54 `DOING`（12-25 副线接管）、E56 `TODO`（E54 后按序）；主线唯一 `NEXT_P0`=E55 未动。
- §0 表「AEDT 单实例，单次 401 点 17–30 min；24h 连续理论 39」缺少口径来源与分母定义；E34/E38/E49/capsule A/M4 时长散落在文档与外部求解日志，E49 全损耗与 E13 旧效率数字存在被混比风险。

### 根因
- **§0 自相矛盾与分母混用**：`39 case/天` 隐含 `1440/39=36.9231 min/次`，超出声明带 17–30 min（带内换算应为 **48.0–84.7059 次/天**）；39 实际以「1 次切片求解」为单位（39÷3=**13 设计 case/天**，恰与目标 12–16 吻合），而 E46 记「case/天=3 次 401 点 FEA 求解/天」实为 **1 个设计 case/天**（3 片斜槽）。证据 `docs/BACKLOG.md:12`、`docs/DAILY_LESSONS.md:949`、`projects/results/ipm8p48s/e51_solve_duration_2026-12-25.json`。
- **E34 文档标签错把 TOTAL 当 ANALYZE_OK**：`docs/BACKLOG.md:170` 写 `ANALYZE_OK 1082.1/1041.0/1010.7s`，原始日志 `RUN_DIR/spm_m2_e34_t096a083c7_skew075_s{0,1,2}.log` 实为 `ANALYZE_OK 1064.7/1024.6/994.6s` + `TOTAL 1082.1/1041.0/1010.7s`（虚高 17.4/16.4/16.1 s）；capsule A 文档 1395.8/1576.5/1809.8 s 同为 TOTAL，净求解 1379.9/1559.7/1786.3 s。
- **E49 与 E13 属不同设计点**：E49 为 cps=7 三片斜槽 Top-1（η 95.9152% / P_cu 113.786 W，上界），E13 为 cps=8 单片无斜槽（η 94.9265% / P_cu 157.0004 W，上界）；两者均用 JFE 35JN270 库替代 M270-35A（`assumption=待验证`），P_stray NOT_MODELLED、E13 P_pm NOT_MEASURED。证据 `projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json`、`projects/results/e8e6/e8_post_b1_pad1248.json`、`docs/MULTIPHYSICS_INTERFACES.md:81`。

### 突破
- **E51 DONE**：新增根目录 `e51_solve_duration_index.py` + 证据 `projects/results/ipm8p48s/e51_solve_duration_2026-12-25.json`（26 条：16 `SOLVE_401` / 9 `BUILD_VALIDATE` / 1 `ANALYZE_FAIL`，逐项带仓库相对证据路径与外部 `RUN_DIR/<basename>` 日志引用）+ `interface_contract_checker.py::check_solve_duration_ledger()` 10 项硬校验 + `tests/test_e51_solve_duration.py` **20 passed** + 图 `projects/results/figures/2026-12-25/e51_solve_duration.png`（dpi180）。16 次净求解 **943.5–2115.9 s**（均值 1331.1562 s），17–30 min 带内 9 / 超 30 min 3（E49 全损耗 2115.9/2109.3/1911.4 s）/ 不足 17 min 4；4 个完整设计 case 合计 53.31/53.65/102.28/80.82 min（E34/E38/E49/capsule A），24h 理论换算 27.011/26.843/14.0795/17.817 设计 case/天，全部仅理论换算不作实测达标；M4 稳态 1209.6 s、三片斜槽起动 1015.8/943.5/1053.5 s、capsule A 建模 35.5/40.7/47.2 s、E49 s2 失败 10.5 s 单列不计入。
- **E54 DONE**：`interface_contract_checker.py::check_full_loss_top1()` 10 项硬校验 + 证据 `projects/results/ipm8p48s/e54_full_loss_top1_contract_2026-12-25.json` + `tests/test_e54_full_loss_top1.py` **18 passed** + 图 `projects/results/figures/2026-12-25/e54_full_loss_top1_contract.png`（dpi180）。独立重算 E49 3 片 × 6 条 `Transient` × 401 行、T_avg 24.9898 / P_cu 113.786 ≤160 / P_fe 53.38777 / η 95.9152%（上界）；E38 原件 raw SHA `a23906b8…` 与 E49 checks 逐位一致（零改动）；E13 94.9265%/157.0004 W 锚定不同设计点禁混比；E36 16/0/0 不污染。
- **E56 DONE**：`interface_contract_checker.py::check_efficiency_bound()` 10 项硬校验 + 证据 `projects/results/ipm8p48s/e56_efficiency_bound_2026-12-25.json` + `tests/test_e56_efficiency_bound.py` **18 passed** + 图 `projects/results/figures/2026-12-25/e56_efficiency_bound.png`（dpi180）。两份真机 SHA 逐位对账（E49 `e01996e5…` / E13 `0ec61a87…`），η 上界公式 `P_mech/(P_mech+Σloss)` 独立重算 **95.91518% / 94.92653%**；delta **Δη +0.9887 pt / ΔP_cu −43.2144 W (−27.525%) / ΔP_fe +2.54977 W / ΔT_avg +0.23335 N·m**，禁表述为单变量提升；固化 JFE 35JN270 替代、P_stray NOT_MODELLED、E13 P_pm NOT_MEASURED、C2 热输入 157.0004+50.8380 W 与 256.52 W LPTN 禁冒充 FEA。

### 对 skill 的影响
- 三项工具线维度全部独立承载，E36 16 级 counts 始终 16/0/0、overall=PASS；既有证据 JSON / 判据 / 声明带 / 共享 store 零改动，未 `--freeze`，零 AEDT；三态护栏合计 E51 20 + E54 18 + E56 18 = **56 passed**，且证据 JSON 全部遵守 12-25「只记仓库相对路径」新规。
- §0 口径首次落到机器可读台账：后续任何「case/天」提升必须声明分母（切片求解 vs 设计 case），不得把 39 理论上限或 24h 换算当实测达标；`TOOL_NEXT` 按 §4 自提 **E52（契约校验器维度健康度自检）**，主线唯一 `NEXT_P0`=E55 未动，rrule 未改。

## 2026-12-26（14:00 触发，18:06 起跑）— 工具线 E52 契约校验器维度健康度自检 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线 11:30 已收工（HEAD `77f910d`），本线可写。BACKLOG 状态列唯一 `TOOL_NEXT`=E52（E51/E54/E56 12-25 DONE），主线唯一 `NEXT_P0`=E55；分担项 E54/E56 均 DONE。
- 契约校验器 `interface_contract_checker.py` 已累积 11 个独立维度与 83 项硬校验，但缺少机器可读的「维度接入健康度」自检：新维度可能漏接 `check_contracts()` 聚合、返回字典、overall 提升或 `format_table()`，或意外污染 E36 16 级 counts，且证据 SHA 声明没有全量对账入口。
- 工作区存在主线 12-26 未提交产物（E59 DONE 状态行、`docs/GAP_FLUX_ANALYSIS.md`、`interface_contract_checker.py` 的 EOL 变体修复、`tests/test_e5{4,6}_*.py` 等）；本线不覆盖、不 add、不替主线收口。

### 根因
- 维度接入契约此前靠人工评审与约定维持，没有从代码 AST 反射出「已登记维度清单」并与聚合调用/返回键/overall 提升/表格呈现做逐项闭环；命名也不统一（10 个维度报告键与函数名去 `check_` 同名，E51 为 `check_solve_duration_ledger` → 报告键 `solve_duration`），若写死映射会漏检或误报。
- 证据 SHA 声明分散在多维索引 JSON 与实跑报告的 `sha256_raw`/`sha256_lf`/`evidence_sha256`/`*_sha256_disk` 字段中，且 Windows CRLF 与 CI LF 检出对应不同 SHA，必须按行尾变体逐位对账而非单值比较。证据 `projects/results/ipm8p48s/e52_contract_health_2026-12-26.json`、`projects/results/ipm8p48s/e54_full_loss_top1_contract_2026-12-25.json`。

### 突破
- **E52 DONE**：新增根目录 `e52_contract_health_index.py`（纯 stdlib、只读；不修改 `interface_contract_checker.py`）+ 证据 `projects/results/ipm8p48s/e52_contract_health_2026-12-26.json`（全仓库相对路径）+ `tests/test_e52_contract_health.py` **18 passed** + 图 `projects/results/figures/2026-12-26/e52_contract_health.png`（dpi180 三面板带单位）。
- 反射实测（源码 AST 而非手写）：独立维度 **11 个**（排除 4 个基础设施 `check_*`），`check_contracts()` 调用/返回字典/overall 提升/`format_table()` 呈现均 **11/11**；`counts` 表达式 `rows_only=True`（仅由 `rows` 三态求和构成），实跑 counts **16/0/0**、overall=PASS；11 维度 verdict 全 PASS，硬校验合计 **83 项**（10 维度 hard_checks + E37 geometry_linkage anchors 4 项）；21 项反射证据引用全存在且无机器绝对路径，**14/14 项证据 SHA 声明逐位对账**（CRLF/LF 行尾变体）。10 项硬校验全 PASS。
- 三态护栏覆盖漏接入新维度/返回键缺失/overall 未提升/表格漏呈现/counts 污染/维度 verdict 与硬校验漂移/证据 SHA 漂移/绝对路径→STALE、checker 缺失或报告缺维度→MISSING；`ruff check` 全绿。

### 对 skill 的影响
- 维度健康度首次成为可执行门禁：后续每新增一个 `check_*` 维度，`python e52_contract_health_index.py --check` 即可检出漏聚合或污染；E36 16/0/0 不被任何独立维度污染。既有证据 JSON / 判据 / 声明带 / 共享 store 零改动，未 `--freeze`，零 AEDT；只 add 本线产物，主线工作区遗留原样保留。
- `TOOL_NEXT` 按 §4 自提 **E60（全仓证据 JSON 路径与行尾规范巡检索引）**，直接针对 12-25 CI 第二根因减少人工介入与无效返工；主线唯一 `NEXT_P0`=E55 未动，rrule 未改。

## 2026-12-26（11:30 触发，16:36 起跑，20:2x 收口）— CI 第三根因（EOL SHA 漂移）根治 + E59 I2 全整直径三片 401 点空载全 PASS

### 问题
- 开工 CI run `51817479244`（head `77f910d` 逐位一致）`conclusion=failure`：16 job = **10 个 `Test` job failure**（`ubuntu/windows/macos-latest · py3.10–3.13` 全组）+ 3 success + 2 cancelled + 1 skipped；job log API 403 无 admin 权限。
- 多日顺延的 E59（用户 12-25 03:02 确认的 I2 全整直径 + Hs1=1 mm 新槽型）需在单日唯一三片真机窗口内完成 401 点空载五项验证。

### 根因
- **CI 第三根因实锤（干净检出复现，非猜测）**：`git archive HEAD` 到异路径跑全量 `pytest -q` 得 `23 failed / 1259 passed / 3 skipped`；其中 21 个失败为契约维度 `STALE`，根因是 `.gitattributes * text=auto eol=lf` 下 CI 检出 LF、Windows 工作树长期 CRLF，而 E42/E54/E56 等证据 JSON 登记的 SHA 锚点采自 Windows CRLF 字节（如 E38 `a23906b8…` CRLF vs `caf4eb06…` LF），`interface_contract_checker.py` 的 `check_ingest_migration`/`e54_e38_sha_ok`/`check_full_loss_top1`/`check_efficiency_bound` 与 `tests/test_e54_full_loss_top1.py`/`tests/test_e56_efficiency_bound.py` 直接比对 raw 磁盘 SHA，导致 CI 干净检出必红。另 2 个失败为 `git archive` 无 `.git` 与 Windows 报告重写出图行尾差异的复现假象，非 CI 缺陷。
- **E59 风险点**：`ipm_geom.coil_layers(cfg)` 自动扫描给 x∈[48.70, 61.27]（12.57 mm），与定源 12.52 mm（x∈[48.75, 61.27]）差 0.05 mm；`slot_profile.capsule_key_points` 不含 `Hs1` 字段（由 `r_step=48.5` 表达 `Hs1=1.0`）。冻结资产不可改，也不能改判据凑结果。

### 突破
- **CI 根治**：统一复用已有 `interface_contract_checker._sha256_eol_variants()`（只容 CRLF/LF 行尾差异，不容内容篡改）到 E42/E54/E56 四个比较点；两处测试断言改为 EOL 变体比对；新增 `tests/test_contract_eol_sha_ci.py`（全仓 `git ls-files` 内容 LF 归一化副本模拟 CI 检出，校验 E43/E36/E54/E56 全 PASS，2 passed）。干净检出 13 个原失败测试文件 **294 passed**，本地补丁 43 passed、ruff 全过。
- **E59 DONE（三片 401 点空载真机，五项全 PASS）**：新增非冻结 `i2_integer_noload.py` / `i2_integer_plot.py` + `tests/test_i2_integer_noload.py`（7 passed）；以 `_i2_coil_layers` 临时替换仅改 x_lo 48.70→48.75，96 边反旋转核验 `max_err=6e-7 mm`，冻结资产/梨形基线/平衡点 A 证据零改动、未 `--freeze`。9 项几何全 PASS（槽面积 44.234 mm²、B_t 1.6439 ≤1.65、台阶齿宽 3.3486≥3.3362、槽底净距 5.050 mm）；探针 gap_r 46.64 / yoke_r 64.0 / band_r 46.5 mm；`StatorOuter` AEDT 实测 8617.9919 vs 解析 8608.4345 mm²（+0.111%，弧离散差 `assumption=待验证`）。M1 三片全 `VALIDATE_OK`（109 sheet、96 边零 intersect，建模 49.6/54.2/60.1 s）；M2 三片 `ANALYZE_OK 1599.1/1498.6/1475.8 s`（各 9 CSV、401 点）。逐点平均独立重算：**Bg 0.72388638172 T**（vs E34 −1.801%、E19 域外推 0.7452 误差 −2.86%）、**BEMF 142.65871460 V**（+3.666%、距上限 145 V 余 2.3413 V）、**齿槽 0.29854567 N·m**（−37.04%）、**B_tooth 1.22199251 T**、**B_yoke 1.21301395 T**。气隙双图（零 AEDT）Bg 0.723886382 / Br_max 0.723023577 / Bt_max 0.124956960 / h12 1.6866% / 周长 293.0478 mm / 2896 点，E53 合并证据 status=PASS、诊断条目 0；5 张 dpi180 图 + `ExportModelImageToFile` 建模图 `projects/results/figures/2026-12-26/`；6 份新证据 JSON 全仓库相对路径、无机器绝对路径；收工 `tasklist` 无 ansysedt 进程。

### 对 skill 的影响
- **CI 新规**：所有证据 SHA 声明的比对一律走 `_sha256_eol_variants`，禁止 raw 字节直接比对；新维度必须包含 LF 检出回归护栏。E60（全仓证据 JSON 路径与行尾规范巡检索引）已由副线自提 `TOOL_NEXT`，与本轮根因同向。
- **工程结论边界**：I2 五项空载判据全 PASS，且齿槽较 E34 降 37.04%，但 Bg 较 E19 预测低 2.86%、BEMF 距 145 V 上限仅 2.3413 V；负载四项、全损耗 P_cu、Imax 13.365 A 与起动曲线均未做真机，标 `assumption=待验证`，不得用 `P_cu≈111.8 W` 解析估算冒充达标。主线唯一 `NEXT_P0` 仍 E55、副线 `TOOL_NEXT` E60；E57 负载与起动曲线顺延至 12-27 起，rrule 未改。

## 2026-12-27（14:00 触发）— 工具线 E60 全仓证据 JSON 路径与行尾规范巡检 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑，本线可写。HEAD=`3830f80`，BACKLOG 状态列唯一 `TOOL_NEXT`=E60；分担项 E54/E56 均 DONE；主线唯一 `NEXT_P0`=E55 未动。工作区他线遗留（`skew_slice_check.json` CRLF、多个 `.miora`、`PATCH_GUIDE`、`coverage.xml`、`.coverage`）一律未覆盖、未 add、未替主线收口。
- 12-25 CI 第二根因（证据 JSON 写机器绝对路径、Windows CRLF 与 CI LF 行尾 SHA 漂移）与 12-26 第三根因（契约维度 raw SHA 误判 STALE）此前只在单次提交中修补，缺少全仓机器可读巡检：到底多少文件带绝对路径、多少 SHA 声明属于纯行尾差异、CI 检出内容与 Windows 工作树是否逐字节一致，均无统一台账。

### 根因
- `.gitattributes * text=auto eol=lf` 使 CI 检出 LF、Windows 工作树长期 CRLF：`projects/results/ipm8p48s/e60_evidence_hygiene_2026-12-27.json` 实测全仓 git 跟踪 JSON **230** 份中 **CRLF 175 / LF 55 / MIXED 0**；**230/230** LF 归一化内容计算出的 git blob SHA1 与 `git ls-tree HEAD` 完全命中，证明内容无差异、纯行尾差异。
- 同一内容在 CRLF 与 LF 下 SHA256 不同：**78 项携带 SHA 声明中 10 项 `PASS_EOL_ONLY`**（如 E38 真机证据 `a23906b8…` CRLF vs `caf4eb06…` LF；E13 `0ec61a87…` vs `6d1a5185…`），若按 raw 字节比对必判 STALE；raw 一致的 62 项、内容篡改 0 项、目标缺失 0 项、未映射 6 项（E23 构建脚本 SHA，非证据 JSON）。
- 绝对路径命中 **141 文件 / 618 处**（`RUN_DIR` 574 / `REPO_ROOT` 42 / `ANSYS_INSTALL` 2），全部位于 12-24 及以前的历史证据；12-25 路径新规之后 **0 处**。证据：`projects/results/ipm8p48s/e60_evidence_hygiene_2026-12-27.json`、`docs/DAILY_LESSONS.md` 12-25 段、`docs/BACKLOG.md:196`。

### 突破
- **E60 DONE**：新增根目录 `e60_evidence_hygiene_index.py`（纯 stdlib、只读、零 AEDT）+ 证据 `projects/results/ipm8p48s/e60_evidence_hygiene_2026-12-27.json`（LF、全仓库相对路径、绝对路径命中全部脱敏为 `RUN_DIR/<basename>` 等类别）+ `tests/test_e60_evidence_hygiene.py` **18 passed** + 图 `projects/results/figures/2026-12-27/e60_evidence_hygiene.png`（dpi180 三面板带单位）。
- **11 项硬校验全 PASS**：跟踪 JSON 枚举/解析 230/230、逐文件 `sha256_raw`/`sha256_lf`/`sha256_crlf`、git blob LF 一致性 230/230、EOL 分类完备、新规后绝对路径 0、历史 618 处脱敏登记、78 项 SHA 声明 EOL 变体对账（62 raw / 10 EOL_ONLY / 0 TAMPER）、纯行尾差异与篡改分离、E36 16 级 counts 16/0/0 与 overall=PASS 不污染、索引自身零机器绝对路径。三态护栏覆盖新规后绝对路径注入/声明篡改/混合行尾→STALE、checker 缺失或空列表→MISSING，只读二次运行逐位一致；ruff 全仓 All checks passed。

### 对 skill 的影响
- 12-25/12-26 两轮 CI 根因首次成为可重复执行的全仓门禁：`python e60_evidence_hygiene_index.py --check` 一条命令即可检出新证据 JSON 的绝对路径违规、行尾混合与 SHA 声明伪造，每次提交前可执行，直接减少人工介入与无效 CI 返工。
- 依据 §4 自提 **E61（全仓 Python 源码机器绝对路径依赖巡检索引，E60 代码侧补集）** 置副线唯一 `TOOL_NEXT`，针对 12-22 CI 第一根因 `RUN_DIR = "D:/ANSYS_Run"`；主线唯一 `NEXT_P0`=E55 未动，rrule 未改。既有证据 JSON / 判据 / 声明带 / 共享 store 零改动、未 `--freeze`、零 AEDT。

## 2026-12-27（11:30 触发，14:37 续跑，15:0x 收口）— E55 负载层 n=2 LOO 首算 + E62 I2 M4 起动曲线四项 PASS + CI 第四根因（E60 快照跨平台）修复

### 问题
- 开工实测 HEAD==origin==main==`7b7fbcd`（副线 E60，14:31 push）；状态列唯一 `NEXT_P0`=E55，`TOOL_NEXT`=E61 未动；E57 仍 `DOING` 未跑。无 ansysedt 进程/孤儿锁（14:37 起单实例求解）。工作树仅 CRLF 项 `skew_slice_check.json` 与本轮产物。
- CI run `52069222537`（head `7b7fbcd` 逐位一致）`failure`：10 个 `Test` job（macos/windows/ubuntu × py3.10–3.13）全红，3 个非 test job success。按纪律 CI 红优先排查（缘由写入 BACKLOG E60/E62），不占 `NEXT_P0` 顺位。
- 12-27 顺延任务：E59 I2 设计点 M4 稳态 1500 rpm + 电流软启动 401 点起动曲线；E55 按序解析闭环。

### 根因
- **CI 第四根因（E60 快照跨平台）**：本地干净 LF 克隆（模拟 CI 检出）`pytest tests/test_e60_evidence_hygiene.py` 复现 `2 failed/16 passed`，日志显示 `verdict=PASS` 但 `test_totals_verbatim`、`test_index_on_disk_matches_live_audit` 红——E60 索引与测试钉值采自 Windows 混合工作区：`eol_counts CRLF 175 / LF 55`、`PASS_RAW 62 / PASS_EOL_ONLY 10`；CI 全 LF 检出得 `LF 230 / PASS_RAW 50 / PASS_EOL_ONLY 22`。`build_audit` 对工作区原始行尾字节分类/哈希，平台相关维度被硬编码进断言 ⇒ CI 三平台必红。非 E60 逻辑错，是口径（工作区 vs 仓库 LF 规范）错。
- **E49 负载层 n=1→n=2**：E38/E49 同设计点（0.96/0.83/7/0.75，Imax 13.481054 A），LOO 首算只反映求解/导出重复性（E49 含 `SetCoreLoss` 副作用 ΔT=−0.2242 N·m），非跨设计点泛化。
- **E53 日常复跑陷阱**：`gap_flux_report.build_report` 调 `plot_gap_flux*` 默认输出路径会把不带日期的已提交单脚本证据覆写（仅 png 日期变），触发 E60 `git blob` 不一致 + 旧报告 `wave_sha256_before` TAMPER；且报告内 `wave_sha256_before` 实为子进程跑完后取值（字段语义 bug）。处置：还原已提交 12-26 文件，日期化报告 `source_evidence` 两字段校正为 `pre_run_sha256` 同名哈希并加 `source_evidence_note`。

### 突破
- **CI 根治**：`e60_evidence_hygiene_index.py::build_audit` 改为全量指标 **LF 归一行尾唯一口径**（仓库 `.gitattributes eol=lf`），工作区原始行尾仅记 `worktree_eol` 诊断（MIXED 仍 STALE，硬校验 `EOL_TAXONOMY_COMPLETE` 同步纳入）。修后同一命令在本地混合工作区与干净 LF 克隆结果逐位一致：`files 233 / evidence 226 / eol LF 233 / blob LF 一致 233/233 / abs 141 文件 618 处（新规后 0）/ sha 声明 82 项：PASS_RAW 52 / PASS_EOL_ONLY 24 / TAMPER 0 / UNMAPPED 6 / 硬校验 11/11`；索引重生成、测试钉值同步更新（`files 230→233` 含 12-27 三份新证据）。干净 LF 克隆与本地全量回归绿色（含新测试）。
- **E55 DONE（纯解析零 AEDT）**：新增 `e55_e49_load_ingest.py` + `tests/test_e55_e49_load_ingest.py`（8 passed）+ 证据 JSON + dpi180 三面板图。n=2 LOO 首次可算：留出 E38 → LOO_pred 24.989800、Δ=−0.2242 N·m（−0.8892%）；留出 E49 → LOO_pred 25.214000、Δ=+0.2242（+0.8972%）；max 0.8972% / mean 0.8932%。负载因子 E38 1.006387269 / E49 0.997438589 / 均值 1.001912929；Imax 目标 E49-only 13.515673 / n=1 13.395493 / 均值 13.455315 A。Top-1 未迁移（min_margin 0.113288）、P1–P3 未迁移；noload 语料 7→7、可行域 113→113、翻转 33→33、h=0.8；共享 store SHA `2644d9b5…` 前后逐位一致；三态护栏 PASS/MISSING/STALE 全覆盖；noload 临时 store 拒收 E49 schema。
- **E62 DONE（12-27 顺延真机唯一一跑，四判据全 PASS）**：新增 `i2_integer_m4_start.py`（`--gen/--build/--solve/--check`，非冻结）+ `tests/test_i2_integer_m4_start.py`（4 passed）。Imax 由 E59 实测 BEMF 142.65871460 V 经冻结 `imax_from_bemf` 反推 **12.993384288 A**（非手选；E19 域外推 13.365 A 未用）；T_soft=20 ms、T=0.2 s / 0.5 ms / 401 点、1500 rpm 恒定、`SaveFieldsType=None`、φ_abs=90°。M1 `VALIDATE_OK 33.9 s`、`SAVED_OK`（AirgapRing 146.8695 / Band 6792.9087 / 8×PM 44.215 mm² / 定子 8617.9919 mm²）；M4 `ANALYZE_OK 1413.5 s`（TOTAL 1421.2 s），三 CSV 各 402 行。独立重算四项：**T_start −0.009657 N·m ≤0.05 PASS；T_avg(末80点) 25.2297 N·m∈[22.5,27.5] PASS（平台均值 25.2321）；稳态峰峰 2.1165 N·m=8.3891% ≤10% PASS（余量 1.61 pt，160.5–200 ms）；t_settle(90%) 18.5 ms∈[15,30] PASS（95% 19.5 ms）**；峰值 26.117 N·m@55 ms、超调 3.5169%、速度 1500.000 rpm。单片 0° 口径不与三片斜槽负载 E38/E49 混比（Δ vs E49 +0.2399 仅记录）；I2 负载四项/全损耗 P_cu/η 仍未真机（assumption=待验证）。证据 `i2_integer_m4_steady_soft_2026-12-27.json` + 图 `figures/2026-12-27/i2_integer_m4_steady_soft_401pt.png`（dpi180 双面板）。
- **每日气隙复用（非新仿真）**：无新空载真机，`gap_flux_report.py --case i2_integer_t15a083c7_skew075 --date 2026-12-27` 复用 E59 三片 CSV 复出 3 张 dpi180 图 + 日期化合并证据：Bg 0.723886382 T / Br_max 0.723023577 T / Bt_max 0.124956960 T / h12 1.6866% / 周长 293.0478 mm / 2896 点，与 12-26 逐位一致，status=PASS、诊断条目 0；`docs/GAP_FLUX_ANALYSIS.md` §11 已记。
- **门禁**：本地全量 pytest（见收工行）、ruff 全过、guard FROZEN-ASSETS-OK；冻结资产/判据/共享 store 零改动、未 `--freeze`、未 merge；收工 `tasklist` 无 ansysedt 进程释放内存。

### 对 skill 的影响
- **新口径纪律**：仓库级巡检/证据对账一律以 LF 归一内容为唯一口径（工作区行尾只作诊断），不得把 Windows 工作区 EOL 分布写进索引或断言；CI 红排查以干净 LF 克隆复现为准。
- **E60 工具改进**：`worktree_eol` 字段保留混合行尾 STALE 拦网，同时 cross-platform 输出确定；`--check` 可作为提交前一条命令门禁。
- **遗留风险（诚实登记）**：① `gap_flux_report.py` 调单脚本会覆写不带日期的已提交证据 JSON 且 `*_sha256_before` 语义为运行后哈希，本轮未改脚本逻辑只校正日期化证据字段，后续建议加只读/隔离输出参数；② I2 负载四项/全损耗 P_cu/η 未真机、E57（平衡点 A 负载四项+P_cu）待续跑；③ 本地 173 份旧文件工作区仍 CRLF（口径已不受影响）。
- 队列推进：E55 → `DONE`，新增 E62（12-27 M4 起动）`DONE`；E57 由 `DOING` 置唯一 `NEXT_P0`（12-28 接棒）；副线 `TOOL_NEXT` E61 未动；rrule 未改。

## 2026-12-28（14:00 触发）— 工具线 E61 全仓 Python 源码机器绝对路径依赖巡检 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写。HEAD=`ab3bcbb`，BACKLOG 状态列唯一 `TOOL_NEXT`=E61，分担 E54/E56 均 DONE，主线唯一 `NEXT_P0`=E57 未动。工作区主线 12-28 未提交产物（`docs/GAP_FLUX_ANALYSIS.md`、`projects/results/fea/skew_slice_check.json`、`band_pm_align.py`、`capsule_a_full_loss.py`、`tests/test_band_pm_align.py`、`tests/test_capsule_a_full_loss.py`、`projects/results/figures/2026-12-28/` 下非本线图、多个 .miora、PATCH_GUIDE、coverage.xml/.coverage）一律未覆盖、未 add、未替主线收口。
- 12-22 CI 第一根因此前只有文字诊断：`RUN_DIR = "D:/ANSYS_Run"` 在 Windows 是绝对路径、Linux 变相对路径，测试把 28 个 build 产物写进仓库工作树（`docs/DAILY_LESSONS.md:920`）；Linux 22 skipped vs Windows 3 skipped 的 19 条外部 CSV 依赖差值只记在未跟踪诊断 `docs/CI_RED_PATCH_GUIDE_2026-12-22.md` 与 `projects/results/ipm8p48s/ci_red_diagnosis_2026-12-22.json`。缺少代码侧机器可读索引，无法量化哪些源码真正宿主绑定、哪些只是文档/护栏负例提及，也无法把 19 条 skip 差值的来源诚实区分于已入库证据。

### 根因
- AST 实测 12-22 根因仍在：`RUN_DIR` 宿主绝对路径赋值文件 **14 份**（根目录 5 份 + `projects/IPM_8p48s/` 8 份 + `skills/motorcad_bridge/maxwell_runner.py` 1 份），其中 `projects/IPM_8p48s/spm_build.py:48` 是 12-22 诊断点名的写入源；`tests/` 静态 skip 门 **21 处**（16 个 `pytest.skip` + 5 个 `pytest.mark.skipif`），已入库 `docs/DAILY_LESSONS.md:920` 记录 WSL Linux 复现 `1045 passed/22 skipped`、CI job timeout 15 min。
- 角色分类必须区分「运行时依赖」与「文本提及」，否则索引会把护栏负例与文档说明误报成代码违规：全仓 214 处绝对路径字面量中仅 **134 处**为 `CODE_HOST_BOUND`，其余 26 护栏负例 / 30 文档字符串 / 19 短前缀常量 / 4 正则模式 / 1 长文本均为非运行时依赖。首轮实现把 `D:/ANSYS_Run` 误纳入短前缀正则、且嵌套函数覆盖外层测试名，导致 RUN_DIR 赋值被判 `PATTERN_CONSTANT`、护栏负例被误判宿主绑定；改用「精确前缀正则 + 沿父链收集全部外层函数名」后修正，RUN_DIR 赋值文件 13→14、`CODE_HOST_BOUND` 107→134。
- E61 证据 JSON 入跟踪后会使 E60 快照 `files` 从 233→234、且 E60 测试 `test_totals_verbatim` 钉死 233；同时在 E61 索引中写死 E60 文件数会形成两索引互锁循环。解法：E61 索引不记录 E60 文件数（只记录 `verdict` 与新规后绝对路径 0 处），E60 快照在 E61 提交后单独刷新，两者字节互不耦合。

### 突破
- **E61 DONE**：新增根目录 `e61_source_path_index.py`（纯 stdlib、只读、零 AEDT）+ 证据 `projects/results/ipm8p48s/e61_source_path_2026-12-28.json`（LF、全相对路径、命中全脱敏）+ `tests/test_e61_source_path_index.py` **17 passed** + 图 `projects/results/figures/2026-12-28/e61_source_path.png`（dpi180 三面板带单位）。
- **12 项硬校验全 PASS**：跟踪 Python **281 份**（AST 成功 280，1 份历史 py2 语法错 `projects/e8e6/e6_demag_solver.py:34` 逐条登记不静默跳过）、LF 归一化 git blob **281/281** 一致、绝对路径字面量 **214 处 / 79 文件**、脱敏 6 类（RUN_DIR 116 / OTHER_ABS 69 / ANSYS_INSTALL 16 / MCP_SERVER 6 / REPO_ROOT 5 / MOTORCAD_INSTALL 2）、CI 可移植性 **NON_PORTABLE 65 / GUARD_ONLY 7 / PORTABLE 209**、RUN_DIR 赋值 14 份、134 处宿主绑定命中全给临时目录/环境变量替换建议、12-22 文档锚点 4/4、19 条 skip 差值诚实标 `delta_source_tracked=false`、E60 联动 PASS、E36 16/0/0 不污染、索引自身零机器绝对路径。三态护栏覆盖 MISSING / STALE（宿主绝对路径注入、文档锚点漂移），只读二次运行逐位一致。
- `python e61_source_path_index.py --check` 可作为提交前一条命令门禁，直接定位 Linux 相对路径污染来源与优先替换点（`tmp_path` + `monkeypatch.setattr(mod, "RUN_DIR", str(tmp_path))`，仓库已有 `tests/test_i2_integer_m4_start.py:36` 与 `tests/test_spm_build.py:164,240` 先例）。
- 依据 §4 自提 **E63（全仓 pytest skip 门与 CI 覆盖缺口索引）** 置副线唯一 `TOOL_NEXT`，把 E61 静态 skip 门 21 处与 19 条差值固化为逐门台账，防「CI 绿 = 全检查过」误读；主线唯一 `NEXT_P0`=E57 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：人工介入维度新增可重复执行的源码侧门禁（281 份 Python / 214 处命中 / 134 处待替换），与 E60 证据 JSON 侧 233 份 / 新规后绝对路径 0 处形成互补；有效 case 率口径继续隔离 13/19=68.42%（`projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json`），E61 不把 skip 门算成通过也不修改任何判据。
- **现有代码零改动**：14 份 RUN_DIR 宿主绑定文件与 65 份 NON_PORTABLE 源码全部只读登记，未改任何源码/测试/冻结资产/判据，未 `--freeze`、零 AEDT。遗留风险：`projects/e8e6/e6_demag_solver.py` 历史 py2 语法错未修（不在本线改动范围）；19 条 skip 差值源自未跟踪诊断，待 E63 用已入库口径逐门核实。

## 2026-12-29（11:30 触发）— 主线 E57 平衡点 A 负载四项 + 全损耗 DONE + CI EOL 哈希语义根治

### 问题
- 开工 HEAD==origin/main==`caf32d5`（12-28 副线 E61/E60 快照提交），状态列唯一 `NEXT_P0`=E57、副线唯一 `TOOL_NEXT`=E63；`tasklist` 无 ansysedt 进程。CI run `52245434000`（head `caf32d5` 逐位一致）`conclusion=failure`：16 job = 10 success + 4 cancelled（macos py3.10/3.13、windows py3.10/3.11）+ 1 skipped + **0 个 job conclusion=failure**，job log API 403 无 admin 权限。
- 按「CI 未绿不得宣称全部完成」，用 `git clone` 干净 LF 检出 + CI 等价命令本地复现：`1 failed, 1356 passed, 3 skipped`，失败 `tests/test_gap_flux_report.py::test_pre_run_evidence_sha_recorded`——`src["wave_sha256_before"]=4b35076d…`（CRLF）≠ `src["pre_run_sha256"][wave_json]=c6de77b3…`（LF）。

### 根因
- `gap_flux_report.py::build_report` 在 `before_sha` 记录运行前原始字节 SHA 后，先调用 `plot_gap_flux.py` / `plot_gap_flux_circle.py` 重写两份不带日期的证据 JSON，再用 `_sha256(wave_json)` 取**运行后**原始 SHA 填 `wave_sha256_before` / `circle_sha256_before`。Windows 工作树按 CRLF 落盘、干净 LF 检出为 LF，同一文件重写前后原始哈希不一致；这正是 12-27 已记录的「运行后取值语义 bug」，本日 LF 克隆把它暴露成真实 CI 层失败。
- E57 s2 真机复现 12-24 E49 s2 同型故障：沿用 12-28 会话中断留下的 `M3_e57ca_s2.aedt`（留有 `DesktopProcessID=52920` 孤儿锁），确认无 ansysedt 进程清锁后 Analyze 报 `Internal Solver Error: 'Missing data to continue solution process!'`（10.5 s），属于 `.aedt` 中断状态损坏，不是几何/电流/判据问题。

### 突破
- **CI 根治（1 行语义修复）**：`gap_flux_report.py::build_report` 的 `wave_sha256_before` / `circle_sha256_before` 改为直接取运行前 `before_sha.get(...)`，与 `pre_run_sha256` 同源；LF 克隆复跑 `tests/test_gap_flux_report.py` **13 passed**（修前 1 failed）。不改判据/既有证据数值，E60 不可变护栏零 TAMPER。
- **E57 DONE（单日唯一三片真机，负载四项 + 全损耗 401 点全 PASS）**：`capsule_a_full_loss.py --retry-slice 2` 换新工程 `M3_e57car_s2.aedt` 干净重跑（建模 `VALIDATE_OK 31.7 s`、求解 `ANALYZE_OK 2171.4 s`、6×401 行），失败日志与导出状态留档 `*.fail_20261229_120126`；s0/s1 复用 12-28 `ANALYZE_OK 2004.5/1874.8 s` PASS 结果。Imax **13.477214626 A** 由 E57 空载 BEMF 137.65490044 V 经冻结 `imax_from_bemf` 反推（非手选）。三片逐点平均独立重算：**T_avg 25.0029 N·m / 峰峰 3.4193% / 主谐波 0.6884% / 跳变 1.3598% 四项全 PASS**；**P_cu 88.9731 W ≤ E49 113.7860 W（−24.8129 W / −21.81%）**、P_fe 52.9373 W、P_pm 0.0000 W、**η 96.5127% 上界 PASS_TARGET**（P_stray NOT_MODELLED、JFE 35JN270 替代 M270-35A `assumption=待验证`）；P_cu 真机 vs 空载铜窗估算 89.02 W 偏差 **−0.0469 W（−0.0527%）**。证据 `projects/results/ipm8p48s/e57_capsule_a_full_loss_2026-12-29.json`（全仓库相对路径）+ `figures/2026-12-29/e57_capsule_a_full_loss.png`（dpi180 三面板）+ `e57_capsule_a_geometry.png`（ExportModelImageToFile，复用 12-28 同几何建模图）。收工 `tasklist` 无 ansysedt 进程。
- **每日气隙复用（非新仿真）**：`gap_flux_report.py --case capsule_a_t096a083c7_skew075 --date 2026-12-29` 复用 E57 12-24 三片空载 CSV，3 张 dpi180 图 + 日期化合并证据 `gap_flux_report_capsule_a_t096a083c7_skew075_2026-12-29.json`：**Bg 0.737139743 T / Br_max 0.734164201 T / Bt_max 0.178518790 T / h12 2.2160% / 周长 290.9272 mm / 2896 点**，status=PASS、诊断条目 0；两份不带日期证据还原至 HEAD，`docs/GAP_FLUX_ANALYSIS.md` §13 已记。

### 对 skill 的影响
- **工程结论**：平衡点 A 圆顶直槽 + 扁线成为第二个「25 N·m 且转矩平直」全链路真机设计点（空载五项 + 负载四项 + P_cu 全 PASS），P_cu 比 E49 Top-1 低 21.81%，η 上界高 0.5975 pt；但 η 仍为上界口径，禁写成已确认实测效率，且与 E49 属不同槽型/铜线设计点，禁把 ΔP_cu 表述为单变量提升。
- **新口径纪律**：证据 JSON 的 `*_sha256_before` 必须取运行前哈希，不得在子进程重写后重取；所有 SHA 声明统一同源 `before_sha`，避免 Windows CRLF 与 CI LF 检出分叉。
- **队列推进**：E57 → `DONE`，按 §4 自提 E64/E65/E66 三候选，E64（平衡点 A 0→25 N·m M4 起动曲线）置唯一 `NEXT_P0`；副线 `TOOL_NEXT`=E63 未动；rrule 未改。遗留：I2 负载四项/全损耗 P_cu/η 未真机；E64 起动曲线未跑；E60/E61 快照随本日提交需联动刷新。

## 2026-12-29（14:00 触发）— 工具线 E63 全仓 pytest skip 门与 CI 覆盖缺口索引 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写；HEAD=`fc8c136`，BACKLOG 状态列唯一 `TOOL_NEXT`=E63，分担 E54/E56 均 DONE，主线唯一 `NEXT_P0`=E64 未动。工作区主线遗留（`.coverage`、`coverage.xml`、多个 `.miora`、PATCH_GUIDE、`skew_slice_check.json`、`band_pm_align.py`、`tests/test_band_pm_align.py`、12-28 未跟踪 PNG 与 JSON）一律未覆盖、未 add、未替主线收口。
- 12-22 CI 第一根因的「Linux 22 skipped vs Windows 3 skipped = 19 条外部真机产物 skip 差值」此前只在未跟踪诊断 `docs/CI_RED_PATCH_GUIDE_2026-12-22.md` §1.6 以 8 条文件:行号文字列出；E61 只给出静态 skip 门总数 23 处，没有逐门台账，无法解释「8 条门如何对应 19 条 CI 跳过用例」，也无法把「CI 绿」与实际检查覆盖分开量化。

### 根因
- 8 条门对应 19 条用例的差异来自 `@pytest.mark.parametrize` 静态展开，而不是门数本身：`tests/test_motorcad_bridge_evidence.py:49` 与 `:63` 各挂 `REAL_CASES`（5 例，合计 10），`tests/test_motorcad_bridge_matrix.py:189` 挂 `MATRIX`（4 例），另 5 条未参数化门各 1 例 ⇒ **5 + 10 + 4 = 19**（占 Linux 22 skipped 的 86.36%）。另有 `tests/test_motorcad_bridge_mock.py:101` 参数化 2 例（`cps=[8,10]`）不在 12-22 差值内，全仓参数化 skip 门合计展开 16 例。
- 首轮实现两处分类错误当场纠正：① `parametrize` 第二实参是模块级常量名 `REAL_CASES`/`MATRIX` 而非字面列表，需 AST 收集模块级 list/tuple 长度才能复算倍数（否则 19 误算成 8）；② `pytest.skip(f"CSV 已被清理（TEMP 区）: {csv}")` 是 `JoinedStr`，只取 `ast.Constant` 会漏理由，需按模板提取 `{expr}` 占位；③ 理由脱敏的 `e60.ABS_RE` 只匹配盘符前缀 `D:/`，必须用完整路径正则 `e63.PATH_RE` 才能把 `D:/ANSYS_Run/csv/tq.csv` 整段替换为 `RUN_DIR/<basename>`。
- 提交前后确定性：E63 排除自身脚本/测试/证据 3 份；E60/E61 各自排除自身输出 JSON，新增 3 份文件入 HEAD 后 blob 校验逐位一致，故 E60（237 JSON / 230 证据 / 84 SHA 声明）与 E61（285 Python / 218 命中 / 23 skip 门）快照与测试钉值需同提交联动刷新，避免互锁。

### 突破
- **E63 DONE**：新增根目录 `e63_skip_gate_index.py`（纯 stdlib + E60/E61 只读联动）+ `tests/test_e63_skip_gate_index.py` **18 passed** + 证据 `projects/results/ipm8p48s/e63_skip_gate_index_2026-12-29.json`（LF、全相对路径、脱敏）+ 图 `projects/results/figures/2026-12-29/e63_skip_gate_index.png`（dpi180 三面板带单位）。**14 项硬校验全 PASS**：跟踪 Python 283 份（blob LF 283/283，AST 282 成功 + 1 历史 py2 语法错逐条登记）、逐门台账 **23 门 / 35 静态用例**（`CALL_SKIP 16 / MARK_SKIPIF 7`，与 E61 `skip_gate_calls=23` 逐位一致）、依赖五类 `RUN_DIR_CSV 5 / GENERATED_EVIDENCE 7 / GENERATED_SCRIPT 3 / HOST_AEDT 5 / LEGACY_SCRIPT 3`、CI 可达性 `CI_SKIPPED_EXTERNAL 8 / CI_CONDITIONAL 5 / CI_GENERATED_OR_LOCAL 10`、**19 条差值 8 门逐行 AST 命中并独立复算 19 例**（`docs/CI_RED_PATCH_GUIDE_2026-12-22.md` §1.6 仍诚实登记 `delta_source_tracked=False`，已入库锚点仅 `docs/DAILY_LESSONS.md:920` 4/4）；`requires_maxwell` 1 定义 0 使用不重复计数；E60 新规后绝对路径 0 处、E36 16 级 counts 16/0/0 不污染；三态护栏 PASS/MISSING/STALE 全覆盖、只读二次运行逐位一致。
- 依据 §4 自提 **E65（E57 负载四项 + 全损耗 P_cu 接入 E36 契约校验器）** 置副线唯一 `TOOL_NEXT`；主线唯一 `NEXT_P0`=E64 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：人工介入维度新增可重复执行的 skip 门台账门禁（`python e63_skip_gate_index.py --check`），明确「CI 绿 ≠ 全检查过」的量化边界（19/22 = 86.36% Linux skip 来自 `RUN_DIR` 外部真机产物），与 E60 证据路径规范、E61 源码绝对路径索引形成三件套；不把 skip 门算成通过，也不修改任何判据。
- **现有代码零改动**：既有源码/测试/判据/冻结资产/共享 store 零改动，未 `--freeze`、零 AEDT。遗留风险：19 条差值来源仍是未跟踪诊断（仅逐行锚点经 AST 复算，未在当前 CI runner 重跑 Linux 22 vs Windows 3 实测）；`projects/e8e6/e6_demag_solver.py` 历史 py2 语法错仍在 E61/E63 中逐条登记未修（不在本线改动范围）。

## 2026-12-29（15:40 主线遗留收口）— Band 对齐 PM 外径脚本入库 + E53 12-28 气隙图补提交

### 问题
- 12-28 主线用户要求「Band 直径应与永磁体外径相同、AirgapRing 吃满整气隙」后写出 `band_pm_align.py`（--gen/--build/--solve/--post）与 `tests/test_band_pm_align.py`，但既未跑真机也未入库；12-28 复出的 E53 气隙三图与合并证据 `gap_flux_report_capsule_a_..._2026-12-28.json` 也在工作树未跟踪，而 `docs/GAP_FLUX_ANALYSIS.md` 已引用它们。
### 根因
- 12-28/12-29 主线会话在真机与报告后中断收尾，后续副线按纪律不替主线 add，导致主线产物连续遗留；未跟踪文件不计入 E60/E61 索引计数（237 JSON / 285 Python），一旦提交会改变计数，需同步刷新快照钉值。
### 突破
- 补提交 12-28 遗留：`band_pm_align.py`、`tests/test_band_pm_align.py`（11 passed）、12-28 气隙 4 图 + `gap_flux_report_capsule_a_2026-12-28.json`；BACKLOG 新增 E67 `TODO`（Band 对齐真机验证，未占两线唯一锚点 E64/E65）；同步刷新 E52/E60/E61/E63 索引快照并复核测试全绿。
- 单变量口径：Band 半径与 AirgapRing 内半径 46.1625→45.825 mm（Band 直径=PM 外径 91.65 mm，AirgapRing 厚 0.3375→0.675 mm 全气隙），材料均为 vacuum，理论电磁解不变，须 M1 Validate + 401 点空载对照确认无 intersect。
### 对 skill 的影响
- 主线工作树清零（除长期 CRLF 残留 `skew_slice_check.json`、`.miora`、PATCH_GUIDE、`.coverage`/`coverage.xml` 不入库）；E60/E61/E63/E52 快照与测试钉值随本次新增文件同步，判据/冻结资产/共享 store 零改动、未 `--freeze`、零 AEDT。

## 2026-12-30（11:30 主线）— CI 超时/取消排查 + E64 平衡点 A 0→25 N·m 起动曲线（单片 FAIL 留档 → 三片斜槽四项 PASS）

### 问题
- 开工 HEAD==origin/main==`b8113b0`；唯一 `NEXT_P0`=E64、唯一 `TOOL_NEXT`=E65；`tasklist` 无 ansysedt 进程/孤儿锁。CI run `52477317349`（head `b8113b05fe` 逐位一致）`conclusion=failure`：16 job = **10 success + 4 cancelled + 1 skipped + 0 个 conclusion=failure job**。4 个取消 job = `Test (macos-latest · py3.10/3.11/3.12)`（均 901 s）与 `Test (windows-latest · py3.11)`（1512 s，命中 `.github/workflows/ci.yml` `timeout-minutes: 25`）；无新 run 取代（排除 `cancel-in-progress`），非测试断言失败。对照上一成功 run `52453600951`（head `ef04f01`，16/16 success、windows py3.11 1218 s、ubuntu py3.10 1449 s），判定为 runner 超时/容量波动而非代码回归；GitHub job log API 403 无 admin 权限。
- E64 首轮单片 0°（复用 E57 M1 s1 几何，仅加软启动电流 `min(t/0.02,1)`、稳态 1500 rpm、401 点）：M1 `VALIDATE_OK 38.2 s`、M4 `ANALYZE_OK 1121.9 s`，四项判据 **3 PASS / 1 FAIL**：`T_start 0.005988 N·m`、`T_avg 25.2644 N·m`、`t_settle(90%) 18.5 ms` 全 PASS，**稳态峰峰 10.9573% > 10% FAIL**（`plateau_pp_nm 2.7683`）。失败证据 `projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json` 原样保留，图 `figures/2026-12-30/e64_capsule_a_m4_start_401pt.png`。

### 根因
- CI：`.github/workflows/ci.yml` 25 min 上限对当前 **1365+ 条测试**的慢 windows py3.11 偶发不足（1512 s 被取消）；macOS 901 s 取消发生在 25 min 上限之前，属 runner 侧抢占，配置无法根治。代码层 0 个失败断言。
- E64 单片纹波：末 20 点单周期 DFT（100 Hz 基波、0.5 ms 步长）得 **h=8 分量 1.2093 N·m 主导**，对应 48 槽 × 25 Hz 机械 = 1200 Hz 槽谐波（在 1000 Hz Nyquist 下混叠到 800 Hz）；E57 同设计点三片斜槽 0.75 负载四项峰峰 3.4193% 已证该谐波可由斜槽空间平均抵消。故单片超限属口径（无斜槽）而非几何/电流定源错误。

### 突破
- **CI 缓解**：`.github/workflows/ci.yml` test matrix `timeout-minutes: 25→40`（仅放宽超时，未改判据/测试/并发策略）；macOS 901 s 抢占记为遗留风险，下次 CI 仍需按 API 终态核验，不宣称全绿。
- **E64 DONE（单变量斜槽补救，失败证据不删）**：新增非冻结 `capsule_a_m4_start.py`（`--gen/--build/--solve/--check`，`--skew` opt-in）+ `tests/test_capsule_a_m4_start.py` **6 passed**。Imax **13.477214626 A** 由 E57 空载 BEMF `137.65490044384856 V` 经冻结 `imax_from_bemf` 反推（非手选），φ_abs=90°、f=100 Hz、T_soft=20 ms、0.2 s/0.5 ms/401 点、1500 rpm 恒定、`SaveFieldsType=None`。三片机械角 `[-2.8125, 0, +2.8125]°`、电流相位补偿 `Δ_elec=Δ_mech×4`（[78.75, 90, 101.25]°），单片 M1 全 `VALIDATE_OK`（36.2/39.9/43.3 s）、M4 全 `ANALYZE_OK`（**1147.4/1013.3/1087.9 s**），各 `tq_start.csv`/`speed.csv`/`position.csv` 401 点。三片逐点平均独立重算四项全 PASS：**T_start −0.002605 N·m（≤0.05）**、**T_avg（末 80 点）25.2512 N·m（∈[22.5,27.5]）**、**稳态峰峰 0.6799 N·m = 2.6926%（≤10%，较单片 10.9573% 降 8.2647 pt）**、**t_settle(90%) 18.5 ms（∈[15,30]）**；峰值 25.5871 N·m @57 ms、超调 1.3303%、转速 1500.000 rpm 恒定。单片峰峰 10.0965/10.9548/11.4938%、平台均值 25.2629/25.2644/25.2263 N·m。证据 `projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json`（全仓库相对路径，`precursor_single_slice` 记 FAIL 原委）+ 图 `figures/2026-12-30/e64_capsule_a_m4_start_skew075_401pt.png`（dpi180 双面板带单位）。建模图沿用 E57 同几何 `figures/2026-12-29/e57_capsule_a_geometry.png`（`ExportModelImageToFile`，非整屏截图）。
- **每日气隙复用（非新仿真）**：`gap_flux_report.py --case capsule_a_t096a083c7_skew075 --date 2026-12-30` 复用 E57 12-24 既有三片 401 点空载 CSV，3 张 dpi180 图 + 合并证据 `gap_flux_report_capsule_a_t096a083c7_skew075_2026-12-30.json`：Bg 0.737139743 T / Br_max 0.734164201 T / Bt_max 0.178518790 T / h12 2.2160% / 周长 290.9272 mm / 2896 点，status=PASS、诊断 0；两份不带日期单脚本证据还原至 HEAD，运行前 SHA 逐位一致。

### 对 skill 的影响
- **§0 指标落地**：case/天本日 1 个设计 case（E64：1 单片诊断 + 3 片斜槽补救 = 4 次 401 点，净求解 1121.9 + 1147.4/1013.3/1087.9 s），单实例顺序求解、无并行；`T_soft=20 ms` 仍标 `assumption=待验证`。**「先单片真实 FAIL 留档、再单变量斜槽补救」**固化为 M4 起动曲线标准路径，判据/冻结资产/共享 store 零改动、未 `--freeze`、未 merge；收工 `tasklist` 无 ansysedt 进程、内存已释放。BACKLOG：E64→DONE、E66→唯一 `NEXT_P0`、E65 仍唯一 `TOOL_NEXT`；rrule 未改。遗留：E65（副线 14:00）、E66（I2 负载四项 + 全损耗）、E67（Band 对齐真机）；CI 40 min 缓解后 macOS 抢占风险仍在。

## 2026-12-30（14:00 触发）— 工具线 E65 E57 负载四项 + 全损耗 P_cu 契约维度 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写；HEAD=`7715e18`（主线 12-30 E64 已提交，本地 ahead 6 / behind 0），BACKLOG 状态列唯一 `TOOL_NEXT`=E65，主线唯一 `NEXT_P0`=E66 未动。工作区主线遗留（`.coverage`、`coverage.xml`、多个 `.miora`、PATCH_GUIDE、`skew_slice_check.json`、`ci_red_diagnosis_2026-12-22.json`）一律未覆盖、未 add、未替主线收口。
- **E57 DONE（单日唯一三片真机，负载四项 + 全损耗 401 点全 PASS）** 的真机数字此前只存在于证据 JSON 与 BACKLOG/DAILY_LESSONS 文字中，契约校验器只覆盖 E49 Top-1（E54）与 E49 vs E13 效率上界（E56），无法拦截「解析铜窗估算 89.02 W 或 E49 P_cu 113.786 W 冒充 E57 全损耗」「抹除上界口径」「手选 Imax」三类漂移。

### 根因
- E57 与 E49 属不同槽型/铜线设计点（平衡点 A 圆顶直槽 + 扁线 vs Top-1 圆角梯形槽 + 圆线），ΔP_cu −24.81293 W 与 Δη +0.5975 pt 是**两个设计点之差**，不能当单变量提升；η 96.5127% 依赖 `P_stray NOT_MODELLED` 与 JFE 35JN270 库替代 M270-35A（`assumption=待验证`），不是实测总效率。
- E57 的 `losses_w` 把铁损拆分嵌在 `P_fe_split` 子字典，而 E65 索引按平铺键 `P_fe_stator`/`P_fe_rotor` 记录；首轮校验因此触发 `TypeError`，按磁盘真值改为映射子字典后消除。测试侧三处口径修正：Δη 浮点尾差用 `1e-9` 容差、`no_analytic_ok` 增补 `upper_bound is True` 护栏、overall 提升测试显式传 `contract_path` 以免临时根缺 E36 契约索引。

### 突破
- **E65 DONE**：扩展 `interface_contract_checker.py` 加 `check_e57_capsule_a_full_loss()` 独立维度（**11 项硬校验全 PASS**）+ 证据 `projects/results/ipm8p48s/e65_e57_full_loss_contract_2026-12-30.json`（LF、全相对路径）+ `tests/test_e65_e57_full_loss_contract.py` **23 passed** + 图 `projects/results/figures/2026-12-30/e65_e57_full_loss_contract.png`（dpi180 三面板带单位）。独立重算 E57 **3 片 × 6 条 Transient × 401 行**、负载四项 `T_avg 25.0029 N·m / 峰峰 3.4193% / 主谐波 0.6884% / 跳变 1.3598%`、`P_cu 88.97307 W ≤ E49 113.786 W` / `P_fe 52.93733 W`（拆分 52.8864+0.05092）、`η 96.5127%`（公式重算 96.51271%，上界 `P_stray NOT_MODELLED`）；Imax **13.477214626 A** 由冻结 `imax_from_bemf` 对 E57 空载 BEMF 137.65490044384856 V 独立复算逐位一致；ΔP_cu **−24.81293 W（−21.8067%）** / Δη **+0.5975 pt** 独立重算，锚定 E49 不同设计点禁混比；铜窗估算 89.02 W vs 真机 88.97307 W 偏差 −0.0469 W 仅交叉校验。三态护栏覆盖数值/上界/Imax/冻结表/E49 冒充/解析估算冒充/5 点凑数/绝对路径/文档锚点漂移 → STALE，索引或证据缺失 → MISSING；E36 16/0/0、overall=PASS 不污染。
- 依据 §4 自提 **E68（E64 M4 起动四项 + 单片 FAIL 留档 → 单变量斜槽补救路径接入契约校验器）** 置副线唯一 `TOOL_NEXT`；主线 `NEXT_P0`=E66 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：人工介入维度新增可重复执行的 E57 全损耗契约门禁，把 12-29 唯一三片真机（空载五项 + 负载四项 + P_cu）从文字声明固化为机器可判定约束；E52 反射维度由 11→12、硬校验总数 83→94，快照与测试钉值同步联动，避免维度漏接入或 counts 污染。
- **现有代码零改动**：既有证据 JSON/判据/冻结资产/共享 store 零改动，未 `--freeze`、零 AEDT。遗留风险：E57 η 上界中的 JFE 35JN270 材质替代与 `P_stray NOT_MODELLED` 仍为 `assumption=待验证`，本维度只固化边界不消除物理不确定性；E66（I2 负载四项 + 全损耗）、E67（Band 对齐真机）与 E68（工具线）待执行；CI 40 min 缓解后 macOS runner 抢占风险仍在。

## 2026-12-31（14:00 触发）— 工具线 E68 E64 M4 起动四项 + 单片 FAIL 留档/单变量斜槽补救契约维度 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写；HEAD=`62dab06`（与 origin/main 一致），BACKLOG 状态列唯一 `TOOL_NEXT`=E68，分担 E54/E56 均 DONE，主线唯一 `NEXT_P0`=E66 未动。工作区主线 12-31 未提交产物（`i2_integer_full_loss.py`、`tests/test_i2_integer_full_loss.py`、`gap_flux_report_i2_integer_t15a083c7_skew075_2026-12-31.json`、`docs/GAP_FLUX_ANALYSIS.md`、4 张 12-31 气隙/几何图、`skew_slice_check.json` CRLF、多个 `.miora`、PATCH_GUIDE、`.coverage`/`coverage.xml`）一律未覆盖、未 add、未替主线收口。
- E64 真机四项与「单片 FAIL 留档 → 单变量斜槽 0.75 补救」路径只存在于 `projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json`（FAIL）与 `projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json`（PASS）及文字记录中，契约校验器此前无独立维度，无法拦截「删 10.9573% FAIL 留档」「单片 401 点冒充三片补救」「放宽 12-05 四项判据」三类漂移。

### 根因
- 单片 0° 与三片斜槽 0.75 同属平衡点 A 设计点、唯一变量为斜槽，但单片平台峰峰 `10.9573% > 10%` FAIL 与三片 `2.6926%` PASS 是**两个求解口径**：单片仅描述电流软启动响应，三片才是 M4 四项验收结果。删掉失败留档会把「先暴露谐波、再单变量补救」的工程证据链抹平，并使 `Δ = −8.2647 pt / −75.4264%` 失去分母。
- 实现期三处口径纠错：① `per_slice` 是 list 而非 dict，初版字段检查误返 `MISSING`；② 两份证据 `evidence_paths` 含 `e57_noload_json`（`projects/results/...`），不可按 `RUN_DIR/` 一刀切；③ 冻结 `projects/IPM_8p48s/ipm_m3_load.py` 与 `docs/` 含历史绝对路径，绝对路径护栏只覆盖新证据 JSON 与索引自身；④ 索引 `samples.single_slice_csv` / `skew075_csv_per_slice` 按证据 JSON 实际点名收敛为 `["tq_start.csv","speed.csv"]` / `["tq_start.csv"]`，不虚报未逐片点名的 CSV。测试侧 `_fake_root` 冻结 `.py` 文件误走 `json.loads` 已修。

### 突破
- **E68 DONE**：扩展 `interface_contract_checker.py` 加 `check_e64_m4_start_path()` 独立维度（**11 项硬校验全 PASS**）+ 证据 `projects/results/ipm8p48s/e68_e64_m4_start_contract_2026-12-31.json`（LF、全相对路径、三项源证据 SHA 逐位对账）+ `tests/test_e68_e64_m4_start_contract.py` **23 passed** + 图 `projects/results/figures/2026-12-31/e68_e64_m4_start_contract.png`（dpi180 三面板带单位）。
- 独立重算四项 12-05 固化判据（未改）：三片斜槽 0.75 `T_start −0.002605 N·m`（≤0.05）、`T_avg 25.2512 N·m`（∈[22.5,27.5]）、`t_settle(90%) 18.5 ms`（∈[15,30]）、稳态峰峰 `0.6799 N·m = 2.6926%`（≤10%）四项全 PASS；首轮单片 `10.9573%`（`2.7683 N·m`）FAIL 留档未删，`precursor_single_slice` 逐字指向单片证据，补救降幅 `−8.2647 pt / −75.4264%` 独立复算。401 点样本、三片角 `[-2.8125,0,+2.8125]°`、单片峰峰 `10.0965/10.9548/11.4938%`、Imax `13.477214626 A`（冻结 `imax_from_bemf` 对 E57 空载 BEMF `137.65490044384856 V` 反推）逐位核验。
- 三态护栏覆盖删失败留档/单片冒充补救/判据放宽/数值漂移/5 点凑数/单变量破坏/手选 Imax/绝对路径注入/文档锚点漂移 → STALE，索引或证据缺失 → MISSING；E36 16/0/0 与 overall=PASS 不污染。依据 §4 自提 **E69（E64 401 点求解时长与 E51 时长台账覆盖缺口只读核对）** 置副线唯一 `TOOL_NEXT`；主线 `NEXT_P0`=E66 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：人工介入维度新增可重复执行的 E64 M4 起动契约门禁，把「失败留档不删 + 单变量补救 + 401 点真机」从叙述固化为机器可判定约束；E52 反射维度由 12→13、硬校验总数 94→105，联动刷新 E52/E60/E61/E63 快照与测试钉值。
- **现有代码零改动**：既有证据 JSON/判据/冻结资产/共享 store 零改动，未 `--freeze`、零 AEDT。遗留风险：`T_soft=20 ms` 仍标 `assumption=待验证`；E51 12-25 时长快照（26 条）对 E64 4 次 401 点求解（`1121.9 / 1147.4/1013.3/1087.9 s`）存在覆盖缺口，留待 E69 只读核对；E66（I2 负载四项 + 全损耗）、E67（Band 对齐真机）与 E69（工具线）待执行；CI 40 min 缓解后 macOS runner 抢占风险仍在。

## 2027-01-01（14:00 触发）— 工具线 E69 E64 401 点时长与 E51 台账覆盖缺口只读核对 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`，主线未跑可写；HEAD=`35a4217`（与 origin/main 一致），BACKLOG 状态列唯一 `TOOL_NEXT`=E69，分担 E54/E56 均 DONE，主线唯一 `NEXT_P0`=E66 未动。工作区主线遗留（`docs/GAP_FLUX_ANALYSIS.md`、`skew_slice_check.json` CRLF、2026-12-31/2027-01-01 气隙与几何图、`gap_flux_report_i2_integer...json`、`i2_integer_full_loss.py`、`tests/test_i2_integer_full_loss.py`、多个 `.miora`、PATCH_GUIDE、`.coverage`/`coverage.xml`）一律未覆盖、未 add、未替主线收口。
- E51 12-25 时长快照（`projects/results/ipm8p48s/e51_solve_duration_2026-12-25.json`，26 条）建立于 E64 12-30 之前，对 E64 单片 `1121.9 s`、三片斜槽 `1147.4/1013.3/1087.9 s` 及对应 4 次 M1 `VALIDATE_OK`（`38.2、36.2/39.9/43.3 s`）存在覆盖缺口；§0「单次 17–30 min / 24h 理论 39」口径在补录后是否自洽需量化，不得口头声称。

### 根因
- E64 两份证据 JSON（`projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json`、`e64_capsule_a_m4_start_skew075_2026-12-30.json`）的 `timing` 只记 `stop_time=0.2s` / `time_step=0.0005s` / `n_points=401`，**不含任何墙钟时长数字**；E64 时长仅存于 `docs/BACKLOG.md` E64 行与 `docs/DAILY_LESSONS.md` 12-30 段文本锚点，外部 RUN_DIR 求解日志 basename 未逐字入库，故不编造 `log_ref`，全部标 `DOC_ANCHOR_ONLY` / `log_ref_verified=False`。
- E51 `E57_build_s1=40.7 s` 与 E64 单片 `38.2 s` 均源自 E57 M1 s1 几何但属两次独立 M1 build 运行，禁止去重合并；`1013.3 s = 16.8883 min` 低于 17 min 带下界，不能因其余 3 次带内而笼统写「E64 全在带内」。
- 实现期三处口径纠错：① 锚点来源按文档分组（BACKLOG 4 项 + DAILY 4 项 + §0 双文档 2 项 = 10/10），初版把 DAILY 专属锚点误挂 BACKLOG 触发 STALE；② `86400/3368.0 = 25.6532`（非手算 25.6538），以脚本重算为准；③ 硬校验原未汇入 `stale` 列表，导致 checker counts 污染时单项 STALE 而 overall=PASS，已修为「非 PASS 硬校验汇入 stale」，并补 `E36 16 级 counts 漂移` 明细。

### 突破
- **E69 DONE**：新增根目录 `e69_duration_coverage_index.py`（纯 stdlib、只读）+ 证据 `projects/results/ipm8p48s/e69_duration_coverage_2027-01-01.json`（LF、全相对路径）+ `tests/test_e69_duration_coverage.py` **18 passed** + 图 `projects/results/figures/2027-01-01/e69_duration_coverage.png`（dpi180 三面板带单位）。**12 项硬校验全 PASS**：E51 26 条（16 SOLVE_401 / 9 BUILD_VALIDATE / 1 ANALYZE_FAIL，均值 1331.1562 s，LF-SHA256 `f4ffe980a3e196c0`）重算自洽零改动；E64 缺口 **8 条（4 求解 + 4 建模）**与 E51 零交集；E51 覆盖 solve **16/20 = 80.00%** / build **9/13 = 69.2308%** / 全部 **26/34 = 76.4706%**；合并 20 次净求解 **943.5–2115.9 s / 均值 1283.45 s**，带内 12 / 不足 5 / 超带 3。
- **分母与 §0 口径影响**：E64 单片 FAIL 诊断 1121.9+38.2=**1160.1 s** 不计达标设计 case；三片斜槽 PASS 3248.6+119.4=**3368.0 s = 56.1333 min**，24h 理论 **25.6532 设计 case/天**（仅理论换算不作实测达标）；本日 4 次 401 点切片求解 = **1 个达标设计 case**，与 `docs/DAILY_LESSONS.md` 12-30 段逐字一致。§0「17–30 min / 39」隐含 **36.9231 min/次** 超出声明带，E64 补录后 20 次切片仍不自洽；E64 三片设计 case 56.1333 min >30 min，与 E51 4 个设计 case 53.3117–102.2767 min 同量级。
- 三态护栏覆盖 E51 条目篡改/缺口混入/文档锚点漂移/E64 证据注入时长/FAIL 留档篡改/checker counts 污染/绝对路径注入 → STALE、缺文件 → MISSING；E36 16/0/0、overall=PASS 不污染；既有证据/判据/共享 store 零改动、未 `--freeze`、零 AEDT。依据 §4 自提 **E71（全仓 401 点样本量与时步口径一致性巡检索引）** 置副线唯一 `TOOL_NEXT`（E70 编号留给主线 Band 对齐重写文档）；主线 `NEXT_P0`=E66 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：case/天维度新增可重复执行的「快照覆盖缺口 + 分母分离」机器门禁，把 E51 12-25 快照与 E64 12-30 四次 401 点求解之间的 8 条缺口从遗留风险固化为机器可判定台账；理论换算 25.6532 设计 case/天明确不作实测达标，防止「39 case/天」被误读为已达成。
- **现有代码零改动**：既有证据 JSON/判据/冻结资产/共享 store 零改动，未 `--freeze`、零 AEDT。遗留风险：E64 外部 RUN_DIR 求解日志 basename 未入库，时长仅靠文档锚点支撑（新增真机时应在证据 JSON 同步墙钟时长与日志引用）；`T_soft=20 ms` 仍标 `assumption=待验证`；E66（I2 负载四项 + 全损耗）、E67（Band 对齐真机）与 E71（工具线）待执行；CI 40 min 缓解后 macOS runner 抢占风险仍在。

## 2027-01-02（11:30 触发）— 主线插队 E70 Band 对齐永磁体外径：建模口径重写 + 真机 FAIL 留档

### 问题
- 开工 HEAD==origin/main==`29487ae`，CI run `53151765548`（head 一致）`conclusion=success`，无 AEDT 进程；状态列唯一 `NEXT_P0`=E66、`TOOL_NEXT`=E71。按用户指定，E70 插队优先于 E66，做完恢复锚点。
- 历史 E67 用 `band_pm_align.py` 4 处字符串替换 hack 把气隙中线 Band 改到 PM 外径，未源生化；`spm_build.spm_snapshot` / `spm_check` / `scripts/motor_config.py` 仍写旧口径 `band_r=(rotor_od+stator_id)/4`、`ring_area=π((stator_id/2)²−(rotor_od/2+airgap/2)²)`。需按 `docs/E70_BAND_ALIGN_REWRITE.md` 重写为源生口径并真机核验五项 Δ≤0.5%。

### 根因
- **三重共面 ACIS 故障（真机新发现）**：理想共面 `band_r = ring_inner_r = pm_outer_r = 45.825` 使 Band 整圆、AirgapRingInner 整圆与 8 块 PM 外弧在同一圆周重合。M1 虽 `VALIDATE_OK` 但日志含 `Acis error: Fails in Acis api_slice. Acis Error 21035 - inconsistent edge-face relationships`，M2 `ANALYZE_FAIL 8.5s` 报 `Failed to recover circles`（失败工程与日志留档 `RUN_DIR/e70_fail_20270102/`）。仅 Band 退让 +0.02 mm 而环内半径不动则 `Parts "AirgapRing" and "Band" intersect`（留档 `bpa_m1_s0_build_v2_clear_band_only.log`）。**唯一可行拓扑**：Band 与 AirgapRingInner 同步退让 +0.02 mm（r=45.845，环厚 0.655 mm，Band+AirgapRing 合计覆盖整段气隙 0.675 mm），保持 `band_r == ring_inner_r` 且与 PM 外圆留 0.02 mm 缝，无 ACIS 错、无 intersect。
- **五项 Δ≤0.5% 判据 FAIL 的数值根因（假设）**：BEMF 仅 +0.000514% 证磁链/主磁通未变；Bg −1.324695%、齿槽 +0.970453%、B_yoke +0.634808% 超阈，与 Band 从气隙中线移到 PM 外表面附近后 Maxwell 应力积分面迁移及气隙网格重分布同向。根因单变量拆分未做，标 `assumption=待验证`；判据未改、失败数据未删。

### 突破
- **口径重写**：`projects/IPM_8p48s/spm_build.py`（`spm_snapshot` 新 `ring_area`/`band_r`/`ring_inner_r`/`band_diameter`/`ring_thickness` + 硬断言，`build_script` band 行与文件头）、`projects/IPM_8p48s/spm_check.py`（`band_want=rotor_od/2`、校验名与动态环面积名）、`scripts/motor_config.py:228`（`band_radius=rotor_od`）三冻结文件重写，guard `--freeze` 同步 3 哈希；`band_pm_align.py` 删 4 处字符串替换改直接调用源生 `build_script`，新增 `--band-clearance` 预案分支与五项 Δ 判据；测试同步 `test_spm_build`/`test_i2_integer_noload`/`i2_integer_noload.py`/`test_motor_config`/`test_band_pm_align`/`test_e18_slot_axis`/`test_run_motor` 6 组锁定哈希。
- **真机（平衡点 A s0 单片 401 点）**：M1 干净 `VALIDATE_OK`（33.4 s，Band 半径实机 45.845 mm；理想共面版 45.825 mm 已留档）、M2 `ANALYZE_OK 1576.7 s`（9 CSV 各 402 行）。对照旧口径同片 `csv_spm_m2_capsule_a_t096a083c7_skew075_s0`：Bg `0.74226777→0.73243499 T`（−1.324695% FAIL）、BEMF `140.29067867→140.29139919 V`（+0.000514% PASS）、齿槽 `1.37730243→1.39066851 N·m`（+0.970453% FAIL）、B_tooth `1.13390395→1.13626667 T`（+0.208371% PASS）、B_yoke `1.19678440→1.20438168 T`（+0.634808% FAIL），整体 `verdict=FAIL` 留档于 `projects/results/ipm8p48s/band_pm_align_2027-01-02.json`（全相对路径）。
- **每日图与气隙展开**：`e70_band_pm_align_plot.py` 出 3 张 dpi180 气隙图（明确标 s0 单片、不套「3片平均」图例）+ `ExportModelImageToFile` 建模图，均在 `projects/results/figures/2027-01-02/`；合并证据 `projects/results/ipm8p48s/gap_flux_report_band_pm_align_e70_2027-01-02.json`：Bg 0.732434990 T（与独立重算逐位一致）/ Br_max 0.726562016 T / Bt_max 0.176360372 T / h12 1.5671% / 2896 点。门禁：`ruff` 全过、guard `FROZEN-ASSETS-OK`、`interface_contract_checker --json` overall=PASS（16/0/0）、相关测试 77 passed。

### 对 skill 的影响
- **§0 指标落地**：把用户口径从「临时脚本替换」固化为源生建模口径（Band=PM 外径 + AirgapRing 吃满气隙），新增硬断言 `band_r == ring_inner_r == pm_outer_r`；同时用真机数据划出边界：**该口径拓扑可行但并不保证局部场/齿槽逐点等价（5 项 3 FAIL 2 PASS）**，避免后续把「两区均 vacuum」误当成「电磁解不变」。
- **现有代码零改动**：判据/共享 store/E57/E59/E62/E66 历史 FEA 证据零改动（仍属口径 v1，不重算）；未 merge。遗留风险：+0.02 mm 退让缝属 `assumption=待验证`；三项超 0.5% 的网格/应力面积分面拆分未做；E66（I2 负载四项 + 全损耗）与副线 E71 待执行；主线恢复唯一 `NEXT_P0`=E66、rrule 未改。



## 2027-01-02（13:20 主线 E70 收尾后，用户指定）— 周检目标④ 网格剖分：真机 ExportMeshStats 统计 + 判定 + 面板图

### 问题
- 周检目标④「网格剖分」长期 `PENDING_DATA`：没有 capsule / band-v2 设计的真机网格统计与图；`ipm_mesh_check.py` 的判据常量写死 IPM 环厚 0.3375 与旧几何，直接套 capsule 会错。

### 根因
- AEDT 2021.1 网格数据只有 `oDesign.GenerateMesh` + `oDesign.ExportMeshStats` 两条真机 API（§18）；`Solutions` 模块无 `ExportMesh`（AttributeError）；`FieldsReporter.CreateFieldPlot(Quantity='Mesh')` 静默无产出（`GetMeshPlotNames()==[]`，完整参数版 call failed）→ 无法脚本导出 Mesh 线图，只能出「统计面板图」，边界必须写明。

### 突破
- 新增根目录 `mesh_report.py`（纯解析：meshstats 文本 + .aedt LengthOp → 判定 + dpi180 面板图 + 证据 JSON，全仓库相对路径）与 `tests/test_mesh_report.py` 5 passed。
- 两设计点真机统计（均 PASS）：E57 平衡点 A s0 **58,922 单元**（Stator 18,427 / Band 9,949 / AirgapRing 9,926 / PM 3,556 / Rotor 3,759 / Coil 2,202 / Region 11,103），AirgapRing rms 0.151369 mm / 环厚 0.3375 mm → **2.2297 层**；E70 band-v2（+0.02 缝，环厚 0.655）**65,124 单元（+10.5%）**，rms 0.166334 mm → **3.9379 层**。5 组 LengthOp（Band 0.25 / Stator 0.9 / Rotor 1.2 / PM 0.5 / Airgap 0.15 mm）全 Enabled 一致。
- 证据 `projects/results/ipm8p48s/mesh_report_capsule_a_s0_2027-01-02.json`、`mesh_report_bpa_e70_s0_2027-01-02.json` + `figures/2027-01-02/mesh_{capsule_a_s0,bpa_e70_s0}.png`；`weekly_audit.json` goal 4 → `PARTIAL_PASS`（boundary 写明无网格线图）、goal 1 → `PASS`（E64/E62）。

### 对 skill 的影响
- 判据/冻结资产/共享 store 零改动、未 `--freeze`；只读复用已求解工程副本（GenerateMesh + ExportMeshStats 不重解）；新规：网格类交付须同时写清「统计可得 / 网格线图不可得（21.1 脚本）」的 API 边界，禁把统计面板图冒充 Mesh 视图；skewness/节点数保持 unavailable 不编数。

## 2027-01-02（14:00 触发）— 工具线 E71 全仓 401 点样本量与时步口径一致性巡检索引 DONE

### 问题
- 开工 `tasklist | grep -i ansysedt` = `NO_AEDT_PROCESS`（grep exit=1），主线未在跑可写；HEAD=`fe4a9a4`（==origin/main，0/0）。BACKLOG 状态列唯一 `TOOL_NEXT`=E71，分担 E54/E56 均 DONE，主线唯一 `NEXT_P0`=E66 未动。工作区主线遗留（`docs/GAP_FLUX_ANALYSIS.md`、`skew_slice_check.json` CRLF、`i2_integer_full_loss.py`、`tests/test_i2_integer_full_loss.py`、2026-12-31/2027-01-01 气隙与几何图、多个 `.miora`、PATCH_GUIDE、`.coverage`/`coverage.xml`）一律未覆盖、未 add、未替主线收口。
- 已入库真机证据存在三类口径风险：①「5 点凑数」需以 401 点/CSV 402 行机器判定，不能口头声称；②时间轴 401/空间探针 181·46·91 易混用；③M3 0.05 ms（0.02 s/401）与 M4 0.5 ms（0.2 s/401）稳态峰峰 3.2266% vs 6.1601% 属采样分辨率差异（`docs/BACKLOG.md:110`、`docs/DAILY_LESSONS.md:224`），禁混比。

### 根因
- 12 份主真机证据中仅 5 份在 JSON 内显式写 `timing`/`solve` 三元组（E13、E62、E64×2、M4 12-05 基线）；7 份 M3 证据（E34/E38/E49/E57 空载与全损耗/E59/E70）无显式 `timing`，时步口径由文档继承，首次实现按「显式时间三元组判定 + 文档口径继承」分层，不伪造字段、不把继承误当跨界。
- E13 与 M4 12-05 基线两份历史证据无 `verdict` 字段，登记为 `expected_verdict=None` 并写明「证据无 verdict 字段，诚实登记不补造」；E20/E32 `csv_rows` 9 项全 0 属历史占位写法，与 81/1001 点 M4 诊断算例一并诚实排除，不混入 401 台账。
- 实现期三处纠错：① 外部 CSV 行数探针初用 `sum(1 for _ in f.open(...))` 未关句柄，pytest 报 70 个 `ResourceWarning` 聚合 `ExceptionGroup` → 改 `with f.open(...)` 后清零；② 绝对路径守卫原仅扫索引携带字段，注入 `D:/ANSYS_Run/secret.csv` 到新规后证据未被捕获 → 增扫 12-25 新规后 6 份主证据 + 5 份派生契约（历史 6 份按 E60 豁免）；③ Panel C 70 条逐 CSV 刻度重叠不可读 → 改按 12 目录聚合展示（`t402+sp`），dpi180 三面板复核可读。

### 突破
- **E71 DONE**：新增根目录 `e71_sampling_caliber_index.py`（纯 stdlib、只读）+ 证据 `projects/results/ipm8p48s/e71_sampling_caliber_2027-01-02.json`（LF、全相对路径）+ `tests/test_e71_sampling_caliber.py` **21 passed** + 图 `projects/results/figures/2027-01-02/e71_sampling_caliber.png`（dpi180 三面板带单位）。**12 项硬校验全 PASS**：12 份主真机（M3 0.05 ms **8** / M4 0.5 ms **4**，0 份跨界）、**73 项时域声明全 401**、**15 项空间探针 181/46/91 分列**、11 份显式 `stop_time/time_step + 1 = 401` 与 `n_steps=400` 算术自洽、E49+E57 共 **36 条 `Transient` 导出全 401 行**（3 片×6 条）、5 份派生契约（E43/E47/E54/E65/E68）401 声明对账一致、禁跨口径对照 3 对与 5/5 文档锚点逐字命中。
- **外部 CSV 402 行实测**（`probe_external_csv`，仅本机可用且路径脱敏为 `RUN_DIR/<basename>`）：12 目录 / 70 CSV，时域 **50/50 = 402 行**（1 表头 + 401 时域点），空间 20 份 182/92/47 行零不符；CI 无 `RUN_DIR` 时诚实标 `NOT_AVAILABLE`，不编造实测、不误报 STALE。
- 三态护栏覆盖 5 点凑数/空间冒充时域/时步跨界/`Transient` 类别篡改/派生契约漂移/文档锚点漂移/checker counts 污染/新规后绝对路径注入/外部 CSV 行数异常 → STALE、缺证据 → MISSING；E36 16/0/0 与 overall=PASS 不污染；既有证据/判据/共享 store 零改动、未 `--freeze`、零 AEDT。按 §4 自提 **E73（全仓真机证据设计点唯一性与跨设计点禁混比巡检索引）** 置副线唯一 `TOOL_NEXT`；主线 `NEXT_P0`=E66 未动，rrule 未改。

### 对 skill 的影响
- **§0 指标落地**：人工介入维度新增可重复执行的「401 样本量 + CSV 402 行 + M3/M4 时步隔离」机器门禁，把「5 点凑数」「空间/时域混数」「不同时步混比」从人工核对固化为三态判定；有效 case 率的分母不再接受 0 行占位与 81/1001 点诊断算例。
- **现有代码零改动**：既有证据 JSON/判据/冻结资产/共享 store 零改动，未 `--freeze`、零 AEDT。遗留风险：7 份 M3 证据 JSON 未内嵌 `timing` 三元组，口径靠文档继承+外部 CSV 支撑，建议后续新增真机证据时同步写入 `timing` 字段；E66（I2 负载四项 + 全损耗）与副线 E73 待执行；CI 40 min 缓解后 macOS runner 抢占风险仍在。


## 2027-01-02（15:45 更正）— Maxwell MeshPlot 网格线图实测打通（推翻「脚本不可用」判断）

### 问题
- 上午 14:00 版「网格剖分」判断 AEDT 21.1 脚本无法出 Mesh 线图（CreateFieldPlot(Quantity='Mesh') 静默无产出），只交了统计面板图；用户指出 Maxwell 里 Field Overlays > MeshPlots 是存在的（书本仿制工程截图 Mesh1/Mesh2），要求出真正的 MeshPlot。

### 根因
- 之前 CreateFieldPlot 参数结构不对（缺 MeshSettings/FieldType/Real time mode，PlotFolder 写成 'Mesh Plots'，SolutionName 用了 LastAdaptive 且缺 FacesList），故静默失败；Ansys 帮助文档 CreateFieldPlot 的「Maxwell Plot with Skew Slice」示例给出正确结构：plotType="Field"，SolutionName="Setup1 : Transient"，IntrinsicVar="Time='0.02s'"，PlotGeomInfo=[1,"Surface","FacesList",n,<faceIDs>]，FilterBoxes=[0]，"Real time mode:=",True，[NAME:MeshSettings,...]，QuantityName="Mesh"，PlotFolder="MeshPlots"。faceIDs 用 `oEditor.GetFaceIDs(objName)`（每个 sheet 1 个）；导出用 `FieldsReporter.ExportPlotImageToFile(pngPath, "MeshPlots", plotName)`（签名 sFilename,folderName,plotItemname）。`ExportPlotImageToFile` 单独存在但无 plot 时静默；`ExportFieldPlot(Mesh)` 只出 aedtplt 桩。

### 突破
- 在副本 `mc_plot_ca.aedt`(E57 s0) / `mc_plot_bpa.aedt`(E70 band-v2 s0) 上实测建出 MeshPlot 并导出：`projects/results/figures/2027-01-02/meshplot_capsule_a_s0.png`（全模型）+ `meshplot_capsule_a_s0_detail.png`（局部网格线可读）+ `meshplot_bpa_e70_s0.png`（全模型）；脚本 `D:/ANSYS_Run/mesh_plot_run.py`（CreateFieldPlot）/`mesh_plot_run4.py`（FitAll + 导出）。`ed.FitAll()` 后才全模型视野。
- `mesh_report.py` 边界文案与两份证据 JSON 同步更正；`weekly_audit.json` goal 4 → PASS（boundary 记「此前 unavailable 判断作废」）。

### 对 skill 的影响
- 更正此前「AEDT 21.1 脚本无法出 Mesh 线图」结论：网格线图可自动化（CreateFieldPlot 正确参数 + ExportPlotImageToFile + FitAll）；判据/冻结资产零改动、未 --freeze；后续网格剖分交付同时给统计面板图 + MeshPlot 网格线图。


## 2027-01-02（16:20 用户确认）— 平衡点 A capsule 槽台阶 直角→45° 斜肩（B 方案）+ MeshPlot 已存入 Maxwell 工程

### 问题
- 用户指出槽型台阶是 90° 直角，冲片模具内凹尖角难加工；选 B（45° 斜肩）。同时要求网格剖分必须在 Maxwell 工程里做出（Field Overlays > MeshPlots），不是渲染图。

### 根因
- capsule 拓扑原为"窄颈→垂直台阶→直身"，`capsule_key_points` 在 `r_step` 处直接 ±0.5→±1.45 竖直跳变（直角）；网格图此前只导出统计图/`.aedtplt` 重渲染，未写入工程 MeshPlot。

### 突破
- `scripts/slot_profile.py` capsule 系列加 `slot_taper_deg`（默认 45°，90° 退化旧直角回归）：`r_a = r_step − (Bs2−Bs0)/(2·tanθ)`，45° 时 `h=0.95`、`r_a=47.22`；槽面积 43.9746→44.8771 mm²（+0.9025），铜窗 26.492 不变（60.24%→59.03%），最窄齿 3.405/解析 B_t 1.5865 不变；11 点拓扑与半圆 Arc 索引 4 不变。
- 测试同步：`test_capsule_a.py`（面积 44.8771、stator expect 8734.053961、新增 h_taper/r_a/45° 断言）+ `test_i2_integer_noload.py`（面积 45.234、窗 59.52%）；`guard --freeze` 同步；17 passed。
- 真机：新 case `capsule_a_taper45_t096a083c7_skew075` 三片 M1 全部 `VALIDATE_OK`（43.6~47.5 s，stator 8734.0062 vs expect 8734.053961、AirgapRing 195.7821）；建模图 `projects/results/figures/2027-01-02/e73_capsule_a_taper45_geometry.png`；预演对比图 `slot_taper45_preview.png`；几何证据 `capsule_a_taper45_geom_2027-01-02.json`。
- MeshPlot 进工程：在 E70 band-v2 已求解副本 `D:/ANSYS_Run/mp_e70.aedt`（带 mp_e70.aedtresults）上用文档结构 CreateFieldPlot(Mesh)+`prj.Save()`，重开验证 `GetMeshPlotNames()==['Mesh1']`、.aedt 文本含 MeshPlots —— Maxwell 里可直接看到 Field Overlays > MeshPlots > Mesh1。

### 对 skill 的影响
- 新槽型口径（45° 斜肩）入库待真机 401 点验证（BACKLOG E74 TODO，不占 E66/E73 锚点）；E57/E70 旧直角证据保留不重算；提示词需写入 E74 与 MeshPlot 必做（在工程内保存）。
