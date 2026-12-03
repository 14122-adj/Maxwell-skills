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
