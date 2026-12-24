# BACKLOG — 自主推进队列

> 用户 2026-12-03 19:22 授权：「最近没空管你，我希望你能把 skill 能力增强 100 倍」。
>
> **这个文件是每日迭代的自主推进队列**。任务每天做完用户指定项后，从这里按顺序取下一项自己做。
> 状态实时更新（`TODO` / `DOING` / `DONE` / `BLOCKED` / `NEED-DECISION`）。

## 0. 诚实的能力口径（先看这个，避免自欺）

| 指标 | 当前 | 目标 | 上限来源 |
|---|---:|---:|---|
| case / 天 | **3–4** | **12–16** | AEDT 单实例，单次 401 点 17–30 min；24h 连续理论 39 |
| 参数化覆盖 | 5 个 CLI 参数 | **全部尺寸（6 组）** | 工程工作量 |
| 人工介入 | 每天 1–2 次 | **每周 ≤1 次** | 需决策项才打断 |
| 有效 case 率 | 未统计 | **≥70%**（解析预筛后） | 解析模型精度 |

**"100 倍"做不到，3–5 倍（12–16 case/天）是物理上限。** 想要更高只能减少 FEA 次数，不是跑得更快。
判据：任何"能力提升"必须落到上表某一行的数字变化，否则不算。

## 1. 自主推进协议（每天必守）

1. **先做用户指定 P0**（prompt 里写明的当日第一优先）。
2. P0 完成后，从 §2 队列**按序取第一个 `TODO`**，置 `DOING`，自己做完。
3. 单项完成判据：401 点 + JSON/CSV 证据 + 判据对照 + commit。**不许 5 点凑数**。
4. 遇到 `NEED-DECISION`（merge main / 改判据 / 删文件 / license / 破坏性操作）：
   标 `NEED-DECISION` + 写清需要什么决策，**跳到下一项**，不空转等人。
5. 时间用尽（当日 13:30 起算 5 小时）或遇环境级 BLOCKED：写 `docs/DAILY_LESSONS.md` 收工。
6. **每天必须有产出**：至少一个 commit 或一份证据 JSON。无产出视为流程违规。
7. 队列取空时：自己按 §4 的筛法**提 3 个新候选**写进队列末尾，再继续做第一个。

## 2. 队列（按 ROI 排序，每日任务自行推进）

| # | 项 | 状态 | 依赖 | 验收口径 |
|---|---|---|---|---|
| B1 | **`P_cu` 修到 ≤160 W**：原方案"线径 Ø1.35→Ø1.38"经 12-04 核实**因果错误**——`wind_wire_mm` 只用于槽满率解析，不进 FEA 几何，改它不改变 Maxwell `StrandedLoss` | `DONE`（12-04） | 已改 `ipm_geom.coil_layers` y_pad 0.14→0.1248（commit `e3ce405`）；线圈截面 +1.20%、槽壁净距 0.2248 mm ≥0.20；guard 与 build 哈希同步 | **401 点真机：`P_cu 157.0004 W`（修前 161.63，−2.86%）PASS**；T_avg 24.9321 N·m（vs 基线 24.9738，−0.17%）、峰峰 2.482 N·m / 9.96%；证据 `D:/ANSYS_Run/csv_param_b1_pad1248/{stranded_loss,tq_load}.csv` + `projects/results/ipm8p48s/b1_pad1248_run.json`。注：E8 效率 94.86% 是修前数据，P_cu 降 4.63 W 后 η 会微升，**未重算，不得引用为新 η** |
| B2 | **G4 表数据同步**：`T_avg 22.6857→24.9738`、`P_cu 138.6→161.63`、`P_fe 39.0→51.02` | `DONE`（12-04） | 无 | 三行已在 `docs/ENGINEERING_ACCEPTANCE.md` 更新为 E8 真机值，逐字溯源 `projects/results/e8e6/e8_fea.json`；旧解析数保留为对照并注明来源 |
| B3 | **参数化建模 CLI**（用户 12-03 19:19 明确要求加入）：`run_motor.py` + 全尺寸参数 + 8 项几何校验前置 | `DONE`（12-04） | 无 | 6 组 34 参数全可传；非法组合被拒并打印哪一项/实测/限值；合法组合能生成脚本。证据 `projects/results/ipm8p48s/param_{baseline,legal_bs30,reject_report}.json`；pytest +13 = 670 passed |
| B4 | **批量扫参框架**：基于 B3 扫 `t_pm × cps × pole_arc`，自动判据 + 自动记录 + 夜间连续 | `DONE`（12-04） | B3 DONE | `sweep_motor.py`：24 组合全跑通、6 组合含 5 个 REJECTED 无中断；JSON+CSV 汇总表（有效 case 率统计）。证据 `projects/results/ipm8p48s/sweep_b4{x,mix}.json`；pytest +5 = 675 passed |
| B5 | **自动设计闭环**：扫参后自动挑"T_avg 25±0.5 且峰峰≤10%"的组合，收敛即停 | `DONE`（12-04） | B4 DONE | `auto_design.py`：基于 5 组已验证 401 点 FEA 响应面，1 步收敛到 t=0.65/cps=8（T_avg 25.1466/pp 3.2266%），cps=10 到 t=0.45（24.9632/3.5938%）；不可达目标 3 步 STALLED 不编造。证据 `auto_design_b5*.json`；pytest +8 = 683 passed |
| B6 | **减量分支 M3/M4**：版本号三处一致、README/API 文档去掉已删模块 | `NEED-DECISION`（12-04） | 用户硬约束"不改版本号" | 实测不一致：`pyproject.toml`/`scripts/__init__.py`=5.0.0、`README.md` badge=4.4.0、`docs/api/scripts.md`='4.4.0'、`SKILL_zh.md` 9 处 v4.5.0、`CHANGELOG.md` 无 5.0.0 条目。均为 main 减量分支历史遗留；README 幽灵模块已由 SKILL.md §5.0.0 变更段处理。不在本分支擅自改版本号/补 CHANGELOG 发布记录 |
| B7 | **G5 热 FEA**：用实测损耗（P_cu 161.63 + P_fe 51.02）做热电耦合 | `BLOCKED`（12-04） | AEDT 21.1 Maxwell 2D 无独立 Thermal 求解器：探针 3 轮实测 `InsertDesign("Maxwell 2D",...,"Steady-State Thermal")` 虽返回 OK，但项目树显示设计类型是 **Magnetostatic**（静默回退），`GetModule("ThermalSetup")` 报 "Unable to locate module"，`InsertSetup("SteadyState",...)` 报 "not a valid setup type"。证据 `D:/ANSYS_Run/thermal_probe{,2,3}.log`（未入库，TEMP） | 绕组热点 ≤155°C、磁钢 ≤120°C，来源标 FEA。现有 `projects/results/thermal_summary.json` 是 7 节点 LPTN + S4 解析损耗（8p12s 冻结基线），口径不符，**不得冒充 FEA**。需 Maxwell 支持 Thermal 的版本或外部热 FEA 工具 |
| B8 | **G6 NVH**：径向力波阶次/幅值 + 模态 | `NEED-DECISION`（12-04） | 需授权：① 时变气隙场 FEA（现有 `csv_spm_m2_A_t065c8/gap_*.csv` 是 t=0.02s 单时刻 181 点空间分布，无力波频率维度）；② 结构模态 FEA（AEDT 21.1 Maxwell 2D 无独立 Thermal 已实测回退 Magnetostatic，结构模块未验证）。现有 `projects/25Nm_PMSM/nvh_analysis.py` 是 8p12s 冻结基线解析薄环模型，不满足"力波与 FEA 一致" | 工作区 0–3000 rpm 无同阶共振；力波与 FEA 一致 |
| B9 | **E8 上界收紧**：`P_pm` 磁钢涡流 | `BLOCKED` | `SetEddyEffect` 在 21.1 五种签名全失效 | — |
| B10 | **3D 建模** | `BLOCKED`（用户 12-03 19:22：可以慢慢来） | AEDT 21.1 `MAXWELLCOMENGINE` 环境级故障，需 GUI 弹窗原文或重装 | — |
| B11 | **merge main** | `DONE`（12-04 19:06 用户授权） | 已完成 | `reduce/loc-half` 20 提交以 `--no-ff` 合并进 main（`d60e342`），当前 main @ `4aac902` = `origin/main`，工作树干净。合并后 guard 因 `.gitattributes` LF 生效出现 3 处哈希漂移，用官方 `guard --freeze` 重生成白名单修复（测试 688 passed / 3 skipped） |
| B12 | **G7 公差链/BOM** | `DONE`（12-04） | 已用 assumption 完成，不阻塞 | `g7_tolerance_bom.py`：g_min worst-case 0.5470 / RSS 0.6161 mm（≥0.50 双口径 PASS）；BOM 活动质量 22.5605 kg（±10% 带 20.30–24.82，来源解析待称重）。5 项公差全标 assumption=待验证。证据 `projects/results/ipm8p48s/g7_tolerance_bom.json`；pytest +5 = 688 passed |

## 2.1 队列冻结说明（用户 2026-12-04 11:06）

用户：「目前先做这些，目前的任务已经很多了」⇒ **B1–B12 之后不再新增任务项**，先把队列清空。

以下两项**已知缺口但暂不入队**，等 B1–B12 清空后再议：
- 成本模型（磁钢/硅钢/铜/工时）—— 唯一能改变设计决策的维度，但需要物料价格
- 公差链（气隙 0.675 mm 的轴承游隙 + 端盖同轴度 + 转子加工累积）—— 已含在 B12 部分

自主推进时**不要自行往队列里加这两项**，也不要因为"工程完整性"去碰——用户明确要求先收敛现有任务。

## 2.2 分支状态（2026-12-04 19:35）

**当前分支 `main`**，`reduce/loc-half` 已合并（20 提交）并保留分支引用。
每日 commit/push 直接推 main；回复最后一行必须写 `已 push 到 <分支>，HEAD=<短哈希>`。
旧约定"不擅自 merge main"已被用户 12-04 19:06 授权解除（仅本次合并，后续新分支仍不自动合）。

## 3. 每日必做（不论队列进度）

- **截图存档**：`projects/results/figures/YYYY-MM-DD/`，建模图用 `ExportModelImageToFile`，
  转矩曲线 dpi≥150。缺图写明原因。
- **每日经验**：`docs/DAILY_LESSONS.md` 四段（问题/根因/突破/对 skill 的影响），数字带证据路径。
- **commit + push**：只 add KEEP，核验 `HEAD == origin/<当前分支>`。

## 4. 新候选的筛选标准（队列空了才用）

按"是否直接提升 §0 表里的数字"排序，优先做能减少人工介入或减少无效 FEA 的项。
禁止往队列里塞：需要用户决策的、依赖外部 license 的、纯文档美化而无判据的。

## 5. 红线（自主推进时不许碰）

- 不改判据、不删失败数据、不用解析值填 FEA、不把旧几何数字当新性能。
- 不碰 license 文件、不碰根目录 `100`、不复活 Motor-CAD 任务。
- 不做破坏性 git 操作（`reset --hard` / `push --force`）；不擅自 merge main。
- 每项实验必须单变量；一次只改一个参数，其余不动。

## 6. 周检记录（2026-12-05）

队列无 `TODO`，按 §2.1 冻结不新增任务项；执行昨日既定路径「周检汇总 + 门禁复核 + 基线证据复算」。本轮**不改动任何任务状态**，仅追加周检结果。

| 核验项 | 结果 | 证据 |
|---|---|---|
| 25 N·m 基线（5 组 A 方案斜槽 0.75） | **PASS**：原始 CSV 独立重算 T_avg 24.9636–25.4594 N·m、峰峰 3.1180–3.5938 %，与 JSON 偏差 ≤0.0016 % | `weekly_audit_snapshot.py` → `projects/results/ipm8p48s/weekly_audit_2026-12-05.json` |
| 401 点 × 3 切片 | 5 组 × 3 片 × 401 点，全组四项判据 PASS | 同上 JSON `cases[].points_per_slice` / `criteria` |
| mesh JSON | 4 份全 `PARSE_OK` | `mesh_m2_A_t065c8` / `mesh_m3_ascheme_s{0,1,2}` |
| guard / 判据 | 脚本移出冻结目录后 guard 单测 10 passed；未改白名单、未改判据 | `tests/test_motorcad_bridge_guard.py` |
| ruff / dual_track / evidence_audit | ruff `All checks passed!`；dual_track `OVERALL: PASS`；5 组证据审计全 PASS | 当日命令输出 |
| 截图 | 401 点转矩曲线 dpi180 + SI 单位，`projects/results/figures/2026-12-05/` | `torque_a_t065c8_skew075.png` |
| 分支 | `main`，`HEAD == origin/main == fdb6b56`（提交前） | `git rev-parse` |

**保留项不改**：E8 BLOCKED（Kh/Kc/Ke 缺）、G4 Bg 0.6040 FAIL、B6/B8 NEED-DECISION、B7/B9/B10 BLOCKED、SPM 8p12s 冻结 baseline 只读。CRLF 行尾项 `projects/results/fea/skew_slice_check.json` 内容无差异，按纪律不动、不 add。

## 7. 当日追加产出（2026-12-05）— M4 斜槽 0.75 起动转矩曲线

用户追加要求：25 N·m 达标后仿真「转矩从 0 上升到 25」的图像，口径选三片斜槽 0.75（既有单切片图不属冻结基线）。**不改任务状态、不加队列项**。

| 项 | 结果 | 证据 |
|---|---|---|
| 3 片 × 401 点 FEA | 6 次 AEDT 调用全 rc=0（含 BUILD/SOLVE），53m37s | `D:/ANSYS_Run/csv_spm_m4_spm_t065c8_skew075_start_s{0,1,2}/tq_start.csv` |
| 起动判据 | 全 PASS：T_start 0.002227 N·m、T_ss 24.8826 N·m、t_settle 20.0 ms、稳态峰峰 6.1601 %、baseline 差 0.2705 N·m | `projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json` |
| 截图 | dpi180 双面板（全景 + 起动放大），N·m / ms 单位齐全 | `projects/results/figures/2026-12-05/m4_skew_start_spm_t065c8_skew075_start.png` |
| 可复现脚本 | `spm_m4_skew_start.py`（根目录，不进 guard 冻结目录） | `--run` 求解 / `--post` 复用 CSV 后处理 |

口径边界：M4 步长 0.5 ms、M3 步长 0.05 ms，稳态峰峰 6.1601 % vs 3.2266 % 属采样分辨率差异，不混用、不判定为回归。

## 8. 新候选（2026-12-06，队列取空按 §4 筛法提出，均为可自主完成的非决策项）

| # | 项 | 状态 | 验收口径 |
|---|---|---|---|
| E13 | **E8 修后效率闭环**：B1 修后几何（y_pad=0.1248）工程未分配 CoreLoss，`ConsiderCoreLossEffectOnField=false`、CSV 仅 StrandedLoss/Torque，无法零成本补导出铁耗。须在修后几何上按 E8 同款 API（`BoundarySetup.SetCoreLoss(["StatorOuter","RotorOuter"], True)`）分配铁损，重解 401 点，一次导出转矩/铜耗/铁耗(分对象)/磁钢损耗 | `DONE`（12-06） | `ANALYZE_OK 1740.6s`、6 份 CSV 各 401 点（`Transient` 类别）；独立重算 **T_avg 24.75645 / P_cu 157.0004 W / P_fe 50.8380 W / η 94.9265 % PASS_TARGET**（修前 94.8581 % 原样保留作对照）。证据 `projects/results/e8e6/e8_post_b1_pad1248.json` |
| E14 | **损耗导出模板补全**：把 Item 3 的全损耗导出写进 `run_motor.py` solve 模板，消除 12-04 B1 暴露的"solve 模板只导出 flux/torque"缺口 | `DONE`（12-07） | 以后效率/损耗类 case 一次求解即拿全损耗，不需另写补导出脚本；6 组参数脚本逐字不变（护栏）；用 `csv_e8_post_b1_pad1248` 6 份 401 点 CSV 回归，η 须仍是 94.9265 % |
| E15 | **G4 Bg 几何侧诊断**：Bg 0.6040 T < 0.70 T 窗，解析预筛定子齿/槽参数后至少 1 次 401 点真机验证 | `DONE`（12-08） | 三轴解析预筛 + 1 次 401 点真机（`ANALYZE_OK 1389.7s`）：**单变量 t 路线证否** —— Bs0 轴上限仅 +9.86%（0.664，不足）、气隙轴 0.55 才 0.695 且低于 g_min 公差 0.5470（机械不可行）、t 轴 0.65→0.81 真机 Bg **0.603967→0.678524 T（+12.345%）仍未达 0.70**（解析 0.70005 高估 3.075%）。判据未改、FAIL 留档；证据 `projects/results/ipm8p48s/g4_bg_{prescreen,t081_check}_2026-12-08.json` |
| E16 | **Bg 双变量定源：t + 极弧**：E15 单变量 t 证否后的接棒。原假设"增大极弧"被真机两点（BEMF/Bg 比 223.56/223.15）导向反向——t 加厚已把 BEMF 推到 151.4 V，增极弧只会更超窗，唯一方向是 t 加厚 + 极弧减小 | `DONE`（12-09） | 凹模型 + 真机保守修正（BF_CORR=0.96186）预筛 28/64 可行，选 t=0.96/arc=0.74（core_od 89.73）；M1 `VALIDATE_OK`、M2 `ANALYZE_OK 1097.9s`、gap 181/tooth 46/yoke 91 点。**Bg 0.603967→0.731330 T（+21.1%）PASS（突破 E15 未达的 0.70 窗，解析误差仅 +0.69%）**；BEMF 151.14 V FAIL（超 145 窗 6.14 V）；齿槽 2.0485 N·m FAIL（遗留）；B_tooth 1.1549 / B_yoke 1.1283 PASS。判据未改、失败留档。证据 `projects/results/ipm8p48s/g4_bg_dual_{prescreen,t096a074_check}_2026-12-09.json` |
| E17 | **BEMF 极弧抑制曲率 + 降匝双路径**：E16 真机三点实证极弧 0.90→0.74 仅使 BEMF/Bg 降 7.47%（线性预期 17.78% 的 42%），`BEMF∝Bg×极弧` 模型在大幅降极弧时失效；须再取 1 点（arc≈0.82）确认曲率，并做 1 次 401 点验证降匝后 Bg 是否维持 PASS。**降匝 cps 已解析锁定为 7**（12-09 追加预筛：`ipm_m2_check.turns_backcalc` + E16 真机 BEMF 151.1382 V 反推，cps 7→132.246 V 是窗内唯一整数解；cps 6=113.35 低、cps 8=151.14 高）。原"BEMF∝N 12-04 I3 已证"为过度引用，已更正：I3 只证 cps=10 定源 | `DONE`（12-10） | **核心双判据同时达成**：t=0.96/arc=0.82/cps=7 真机 Bg **0.736933 T PASS** 0.70–0.90 窗、BEMF **139.5534 V PASS** 118–145 窗（E16 的 151.14 V 压回，−7.66%），双判据齐绿；B_tooth 1.1519 / B_yoke 1.1775 PASS。真机三点 ratio 曲率复现 E16 实证（极弧降 17.78% 仅使 ratio 降 7.474%，线性预期 17.778% 的 42%）；cps 8→7 降匝是 BEMF 回窗主因（arc=0.82 单独不足）。全项 verdict=FAIL 仅因齿槽 1.6639 N·m 遗留（E16 为 2.0485，本轮反而改善），不属 E17 验收范围；判据未改、失败留档。证据 `e17_bemf_cps_prescreen_2026-12-10.json` / `e17_t096a082c7_check_2026-12-10.json`。t=0.96 的 25 N·m 负载电流须重算（Bg 抬升使 Kt 变），标 assumption=待验证不进本轮 FEA |
| E18 | **Bg 槽型轴复核**：A 方案槽型 Bs1=1.0/Hs2=16.5/yoke_min=12.0 对 Bg 影响未单独量化（E15 只算槽口 Bs0 的 Carter 上限），用 Hs1/Hs2 各 ±10% 解析预筛 + 1 次 401 点真机 | `DONE`（12-11） | **核心三判据达成**：E17 黄金点 t=0.96/arc=0.82/cps=7 上唯一机械可行的 Hs2−10%（16.5→14.85，yoke 增厚 13.65）真机，Bg **0.737117 T PASS**（E17 0.736933，**单变量敏感度仅 +0.0249%**）、B_tooth **1.1521 PASS ≤1.65**、B_yoke **1.1185 PASS ≤1.45**（E17 1.1775，−5.0%，yoke 增厚生效）；BEMF 139.6039 V PASS。全项 verdict=FAIL 仅因齿槽 1.6678 N·m 遗留（E17 1.6639，非本轮引入），不属 E18 验收范围。Bs0/g 不变 ⇒ 一阶 Carter ΔBg=0；二阶铁磁阻上界 +8.90% 被真机证伪（实测 +0.025%，方向对但幅度严重高估）⇒ Bg 由气隙磁路主导，槽型轴对 Bg 近乎解耦。判据未改、失败留档。证据 `e18_slot_axis_prescreen_2026-12-11.json` / `e18_hs1485_check_2026-12-11.json` |
| E19 | **Bg 目标解析模型重标定**：E15 实测解析高估 3.075%，E16 凹模型 + 保守修正误差 +0.69%；用 0.65/0.81/0.96 三点真机重标定 `spm_sizing_calc.bg_cal` 与 BEMF 极弧系数 | `DONE`（12-12） | **重标定达成（纯解析零 AEDT）**：Bg 单点校准 K_old=1.067146（三点高估 +3.965%/+3.172%/+3.251%）→ 三点过原点最小二乘 **K_new=1.031885（−3.304%）**，三点误差 **+0.530%/−0.237%/−0.160%，最大 0.530% <1%（目标达成）**；BEMF 极弧 ratio 真机两点插值 R90=223.356435 / R74=206.662201，E17 arc=0.82 **未参与拟合独立验证点** ratio 误差 −0.653%、BEMF 误差 −1.567%，均 <2%；三点 BEMF 全模型误差 +0.439%/−0.146%/−0.160%。显式声明槽型轴解耦（E18 真机 +0.0249% 证伪铁磁阻代理 +8.90%），Bg 模型不接受槽深/肩高变量、不再用铁磁阻代理外推。**口径偏离（assumption=待验证）**：验收原文要求写进 `spm_sizing_calc.py`（非冻结），实测该文件在 guard 45 项冻结名单内，按红线不改冻结资产/不 `--freeze`，新系数落根目录 `e19_bg_model_recalib.py`（非冻结）+ `tests/test_e19_bg_model_recalib.py`（9 passed）；判据未改、zero FEA。证据 `projects/results/ipm8p48s/e19_bg_model_recalib_2026-12-12.json`，图 `projects/results/figures/2026-12-12/e19_bg_model_recalib_3panel.png`（dpi180） |
| **CI-1** | **CI 连续红（ROI 最高，需授权）**：最新 run `49092383481`（HEAD `eafe949`）4 failure（macos/ubuntu py3.10 + macos/ubuntu py3.11，均在 `Run pytest with coverage`）+ 2 cancelled（windows py3.10/3.11）；12-09~12-13 连续红。症状：`coil_pts` 一零坐标在 py3.10/3.11 输出 `-0.000000` vs 磁盘 `0.000000`（数值等价的 1 字符漂移），非几何错误。**12-14 根因修正**：独立复核 `docs/CI_INDEPENDENT_REVIEW.md` 推翻旧"依赖漂移"结论——scripts/ 对 numpy/matplotlib/scipy 零 import，真分叉点是 CPython 3.12 起 `sum()` 改 Neumaier 补偿求和（gh-100425），`scripts/slot_profile.py:137` `mean_centroid()` 3.10/3.11 得 `-1.69e-16`、3.12+ 得 `0.0`，经槽底对称点被 `%.6f` 渲染成 `-0.000000` | `NEED-DECISION`（12-13 插入，12-14 根因修正） | 真 py3.11 全量复现 `6 failed, 746 passed, 3 skipped`；行级 diff `geometry.py:188` / `build_25Nm_SPMSM.py:331`。**推荐方案 D（最小且根治）**：`scripts/slot_profile.py:134-137` `mean_centroid` 的 `sum()` 改 `math.fsum()`（1 行，math 已 import），同步 guard 白名单哈希 1 行；不需重生成任何基线（py3.11 实测 fsum 后逐字节等同磁盘、py3.13 no-op），不弱化逐字护栏。方案 A（main.py 近零归一）治标+重生成 2 基线；方案 C（pin 依赖）无效；方案 B（放宽测试）违红线。**12-14 用户授权后并发会话已执行方案 D（commit `b28caac`）**：`scripts/slot_profile.py` `sum()`→`math.fsum()` + guard 哈希同步 1 行，两个磁盘基线一字未动；py3.11 隔离 757 passed/4 skipped（修前 6 failed）。CI run `49208367396`（`b28caac`）失败 job **4→1**：仅 `Test (windows-latest · py3.10)` 在 `Run pytest with coverage` failure，其余 14 job success/skipped（smoke 因 test 未全绿 skipped）。**CI 仍红，不许写"CI 已修复"**；本地 py3.10 隔离复现排查中。不占唯一 `NEXT_P0`（当前 E22），排位仅表 ROI。**12-14 下午根因确证（与负零漂移独立的第二个问题）**：run `49208367396` 唯一红 job `Test (windows-latest · py3.10)` 的失败**不是** fsum 残留——隔离 py3.10 全量复现 `2 failed, 756 passed, 3 skipped`，失败在 `tests/test_motorcad_bridge_mock.py::test_mock_matches_old_sizing_script[8,10]`，报 `Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers to initialize Python`。根因：该测试第 90 行子进程 `env={"PYTHONIOENCODING":"utf-8","PATH":""}` 清空全部环境变量，Windows CPython 3.10 缺 `SYSTEMROOT` 无法读系统熵源（py3.11/3.12/3.13 有回退路径，故 CI 只有 windows py3.10 红——与"三平台 py3.10 全红"的旧负零问题分布完全不同，证实是两个独立 bug）。受控实验：同样代码补 `SYSTEMROOT` 后 py3.10 子进程 rc=0、老脚本正常输出。**本地修复已落**：测试加 `_subprocess_env()`（os.name=='nt' 时补 SYSTEMROOT/WINDIR），py3.10 定向 2 failed→2 passed、py3.13 无回归；**py3.10 隔离全量 795 passed/3 skipped、0 failed**（修前 2 failed/756 passed）。**12-14 CI 终态核验（run `49223398639`，head `511de78a` 逐位一致）**：16 job = **14 success + 1 cancelled（windows py3.11，`cancel-in-progress` 并发取消、非测试失败）+ 1 skipped（smoke，needs test 全绿未满足）+ 0 failure**。此前唯一红的 `Test (windows-latest · py3.10)` = **success** ⇒ 两个 CI bug（负零漂移 fsum + hash 随机化 SYSTEMROOT）均根治。run conclusion=cancelled 仅因一个 job 被并发取消，非代码失败；连续红自 12-09 起首次无任何 failure job。**CI 代码层面已绿**（如需全 16 job success 的干净 run，需无并发 push 窗口重跑） |
| E20 | **E17 黄金点齿槽闭合**：t=0.96/arc=0.82/cps=7 双判据已 PASS，但齿槽 1.6639 N·m > 1.25 FAIL（E16/E17/E18 全项 verdict=FAIL 的唯一遗留）。用斜槽 0.75（3 切片 × 401 点，SPM 已验证同法把峰峰 14.08%→3.29%）压齿槽 ≤1.25，不动 Bg/BEMF 窗 | `DONE`（12-13） | 3 片 × 401 点真机（ANALYZE_OK 1364.7/1437.0/968.9s，各 9 份 CSV：flux/tq 402 行、探针 181/46/91 点）+ 三片同时刻逐点平均 + 独立重算（空载无电流，无相位补偿项；Δ_elec=Δ_mech×4 天然错开）。**齿槽 1.6639→0.5284 N·m（−68.246%，2.113%）PASS**；Bg **0.735523 T PASS**（vs E17 −0.191%）、BEMF **136.9482 V PASS**（vs E17 −1.867%，斜槽基波 k1≈0.9936 实测落窗）、B_tooth 1.1523 / B_yoke 1.1734 PASS。**5 项判据全 PASS——E16 攻关以来首次全绿**，E20 核心目标 PASS。判据未改、失败留档。t=0.96 负载电流重算仍未做，标 assumption。解析预筛 `e20_cogging_skew_prescreen_2026-12-13.json`（k_cog=0.3001→0.4993 / k_bemf=0.9936→138.6584，真机齿槽 0.5284 误差 +5.8%）；证据 `e20_cogging_skew_2026-12-13.json`，图 `figures/2026-12-13/e20_cogging_skew_401pt.png`（dpi180） |
| E21 | **t=0.96 的 25 N·m 负载电流重算**：E16–E19 均标 `assumption=待验证` 未做——Bg 抬升使 Kt 变，E17 黄金点仍用旧 Imax。E20 之后须在**斜槽版 E20 几何**（齿槽已闭合 0.5284 N·m）上按实测 BEMF 136.9482 V + 重标定 Kt 反推新 Imax，1 次 401 点负载验证 T_avg 22.5–27.5 | `DONE`（12-14） | 按 E20 实测 BEMF **136.9481898 V** 用仓库 `ipm_m3_load.imax_from_bemf` 反推 **Imax 13.545548 A**（公式 13.517530 交叉校验，差 0.2073%），旧 13.856 A 不复用；E20 几何逐位冻结，唯一新变量=负载电流，3 片机械角 ±2.8125°、电流 φ_abs=[78.75,90,101.25]°（Δ_elec=Δ_mech×4 补偿）。6 次 AEDT rc=0（BUILD 38.9/36.1s，SOLVE 各 ~26 min，合计 1h14m35s），每片 tq_load.csv 401 行、单位 N·m；三片逐点平均独立重算 **T_avg 25.2261 N·m（PASS 22.5–27.5）/ 峰峰 3.2801%（PASS ≤10%）/ 主谐波 h=12 0.7808%（PASS ≤5%）/ 跳变 1.2877%（PASS ≤15%）**，四项全 PASS，assumption 经真机转结论。判据未改、失败数据未删、冻结资产零改动。证据 `e21_load_current_{prescreen,rediagnose}_2026-12-14.json` + `spm_m3_skew_e21_t096a082c7_i13546.json`，图 `figures/2026-12-14/e21_load_current_401pt.png`（dpi180）。pytest 758 passed/3 skipped |
| E22 | **E19 重标定系数接入解析预筛链**：把 K_new=1.031885 + ratio(R90/R74) 接入 `sweep_motor.py` / `auto_design.py` 的预筛口径（二者非冻结），替换旧的 t=2.38 单点校准，减少无效 FEA、提升 §0 有效 case 率 | `DONE`（12-14） | 新增根目录 `e22_prescreen.py`（非冻结，单一真源复用 E19 函数+ipm_m2_check 判据）。三点误差复现 Bg 0.530%/BEMF 0.439%、E17 hold-out ratio 0.653%/BEMF 1.567% 全 <判据；黄金点 t=0.96/cps7/arc0.82 预测 Bg 0.730157/BEMF 137.3668 V → WORTH_FEA；旧 K 高估 3.965% 把 Bg 出窗组合误判进窗已证。`sweep_motor.py`/`auto_design.py` 加 `--magnetic-prescreen`（**默认关**→既有测试与 6 组 build SHA 逐位不变）；12 组合端到端 10 个出窗组合 MAG_SKIPPED 不送 FEA、2 个进窗 GENERATED。护栏 `tests/test_e22_prescreen.py` 11 passed；纯解析零 AEDT、冻结资产零改动、判据未改。证据 `e22_prescreen_chain_2026-12-14.json` + `e22_sweep_demo_2026-12-14.{json,csv}`，图 `figures/2026-12-14/e22_prescreen_chain.png`（dpi180） |
| E23 | **磁路预筛接入 run_motor.py `--check-only` 前置**：E22 的 Bg/BEMF 预筛目前只在 sweep/auto_design 可选开关里，单次建模入口 `run_motor.py` 仍只有 8 项几何校验。把解析磁路窗作为第 9/10 项前置（默认关或仅警告），让单 case 也在 401 点前挡出窗设计 | `DONE`（12-15） | `run_motor.py` 加独立 `--magnetic-prescreen`（不进 SPECS，34 项参数契约不变），几何 PASS 后作第 9 项闸门：出窗 rc=2 在生成脚本/401 点前被拒。四类行为实测 rc 全对（默认 baseline=0 / 出窗=2 / 黄金点进窗=0 / 几何 FAIL 优先=2），默认关时 6 组 build SHA 逐位不变、证据无 prescreen 字段。判据单一真源 e22→ipm_m2_check 未改、冻结资产零改动。`tests/test_e23_run_prescreen.py` 9 passed。证据 `e23_run_prescreen_2026-12-15.json` + 图 `figures/2026-12-15/e23_run_prescreen_gate.png`（dpi180） |
| E24 | **E22 预筛阈值黄金点反校准**：E22 用 E19 模型预测黄金点 Bg 0.730157 vs E20 真机 0.735523、BEMF 137.3668 vs 136.9482，偏差 <1%。用 E20（斜槽空载）+ E21（斜槽负载）真机点反校预筛的保守余量，避免边缘组合误拒 | `DONE`（12-15） | 6 个真机点（E15/E16/E17 无斜槽单片 + E20/E27 斜槽三片）全部从证据 JSON 实读，pred/meas 偏差 **Bg max 0.920% <1%、BEMF max 1.567% <2%**，两口径分开统计。建议保守余量 Bg 下限 0.700→0.693224 T / BEMF 上限 145→145.78 V（取真机点最大观测偏差，**assumption=待验证**，不写回判据）；84 组合扫描 40 严格拒绝、加余量救回 8 个边缘组合（仅证减少误拒，非真机 PASS）。判据引用 ipm_m2_check 未改、零 FEA、冻结资产零改动。`tests/test_e24_prescreen_recalib.py` 6 passed。证据 `e24_prescreen_recalib_2026-12-15.json` + 图 `figures/2026-12-15/e24_prescreen_recalib.png`（dpi180） |
| E25 | **E21 负载电流口径接入 auto_design 目标预测**：auto_design 收敛目标 T_avg=25 目前只查已验证 FEA 响应面，不含 E21 的 Imax-BEMF 反推（13.5455 A）。接入后对 t≠0.96 候选能预判所需 Imax，减少电流口径返工 | `DONE`（12-16） | `auto_design.py` 加可选钩子 `imax_prediction()`（默认关），Imax 一律调用冻结 `ipm_m3_load.imax_from_bemf` 反推非手选、公式仅交叉校验；BEMF 两来源=证据 JSON 实读（E21 复现）/ e22 解析预测（t≠0.96 候选，assumption=待验证）。**E21 逐位复现 BEMF 136.948190 V → Imax 13.545548 A（err 0.000000%）、公式 13.517530 A（差 0.2073%）**；3 候选 t=0.91/arc=0.83→13.7450 A、t=0.96/arc=0.83→13.4406 A、t=0.91/arc=0.74→14.3583 A 全落插值表 [12.767,15.688] 有效域、clamped=false；出表场景标 clamped=true + 公式对照不静默钳位。默认关 6 组 build SHA 逐字不变、收敛证据无新字段；开关开每步含预判。判据单一真源未改、冻结资产零改动、零 AEDT；`tests/test_e25_imax_target.py` 9 passed。证据 `projects/results/ipm8p48s/e25_imax_target_2026-12-16.json`，图 `figures/2026-12-16/e25_imax_target.png`（dpi180） |
| E26 | **解析设计内核 + 反向设计（并行突破，非日更 P0）**：把 E19 的 Bg/BEMF、E20 的斜槽/齿槽、E13 的损耗、4 个无斜槽点的 B_yoke/Bg 比值收拢成 `motor_kernel.py`（不确定度带 + 置信域），再用 `design_spec.py` 反解指标窗：枚举→几何/磁路双筛→robust/efficient/current/quiet 排序→Pareto→FEA 计划。**编号说明**：原按 E23 落盘（`c37ea65`），因并发会话同日占用 E23（预筛接入 run_motor），重编号 E26（`34b0186`） | `DONE`（12-14，并行） | 9 组 401 点回测 **PASS**：Bg max 0.944% / BEMF 1.602% / T 2.247% / B_tooth 1.805% / B_yoke 0.739%（不含 E18 槽型轴）/ 齿槽上界 6/6 成立；置信域 3264 组枚举 **85 可行**（t 0.92–0.96、cps 7、skew 0.75，极弧为唯一自由旋钮）；Top-1 t=0.96/arc=0.87/cps=7/skew=0.75：Imax 13.407 A、η 95.465%、最小裕度 0.083（等裕度点）；**E21 复现 Bg −0.920%/BEMF −1.567%/Imax +1.382%/T −2.247%，robust rank 6/85**；`--explore` t=1.05 裕度 0.204（E21 的 2.5×）但 η 95.19%。26 passed、ruff 全过、零 AEDT、判据/冻结资产零改动。证据 `e26_kernel_backtest_2026-12-14.json` + `e26_inverse_design_2026-12-14.json`，图 `figures/2026-12-14/e26_*.png`，文档 `docs/DESIGN_KERNEL.md`；下一步 E27 真机验证 Top-1 |
| E27 | **E26 Top-1 真机验证（空载 + 负载）**：t=0.96/arc=0.87/cps=7/skew=0.75，相对 E20/E21 唯一变量=极弧 0.82→0.87。3 片 ×401 点空载（1711.5/1289.0/1267.2 s）+ 3 片 ×401 点负载（Imax 由实测 BEMF 139.9165 V 反推 13.2585 A） | `DONE`（12-14） | 空载五项全 PASS：Bg 0.734415 T / BEMF 139.9165 V / 齿槽 0.4695 N·m / B_tooth 1.1498 / B_yoke 1.21545（≤1.45）；相对 E20：Bg −0.151% / BEMF **+2.167%** / 齿槽 **−11.139%** / B_yoke +3.581%。负载四项全 PASS：T_avg **25.1686 N·m** / 峰峰 2.7849% / 主谐波 0.5995% / 跳变 1.1317%；相对 E21 同转矩（−0.228%）而 Imax **−2.119%**。内核误差 Bg +0.776% / BEMF +1.335% / B_tooth +0.710% / B_yoke +1.833% / T +1.805%，全在带内。结论：Top-1 验证成立，arc 0.87 是真实的小幅改进（低电流/低齿槽，BEMF/B_yoke 仍在窗内）；内核对极弧敏感性低估 BEMF（预测 +0.82% vs 实测 +2.17%）留作后续补校准。η 不在本轮验证范围（负载模板只导出 flux/torque）。证据 `e27_top1_{prescreen,noload,validation}_2026-12-14.json` + `spm_m3_skew_e27_top1_load.json`，图 `figures/2026-12-14/e27_top1_*.png` |


| E28 | **证据索引表（借鉴比亚迪获奖论文「SQLite 多学科数据库」）**：当前 `projects/results/` 下 **162 个 JSON** 散落，靠文件命名 + 账本人工维系，已两次吃亏（E8 修前/修后 η 并存、旧槽型证据与新几何混放靠标 stale 区分）。建一张轻量索引（先 JSON 单表，不引 SQLite 依赖），字段 `case_id / 几何参数哈希 / 物理场 / 结果值 / 判据 / 证据路径 / 是否 stale / 生成日期`，让每日任务写 FEA 结果时同步登记、周检按它做反作弊抽查。**来源**：`D:/桌面/Ansys获奖论文/比亚迪_轮毂电机多学科仿真设计集成平台.pdf` 的技术拆解（注意：拆解 docx 自标"AI 生成仅供参考"；原 PDF 是扫描件、本机无 OCR，未逐页核对，仅取架构思路不取数字） | `DONE`（12-15 MiniMax 产出；5 文件未提交待收口，副线不代提交） | 162 个结果 JSON 可逐条登记（或标明哪些不登记及理由）；按索引能一键查出"当前有效证据=哪些、哪些标 stale、哪些几何哈希已过期"；**不许改任何既有 JSON、不许改判据、冻结资产零改动**；落 §0「有效 case 率 ≥70%」指标 |
| E29 | **多目标相关性矩阵 + Pareto 前沿（借鉴 OptiSlang）**：E17 已证「Bg 0.7369 + BEMF 139.55 双 PASS，齿槽 1.6639 FAIL」是典型多目标冲突，而 `auto_design.py` 只有响应面无相关性/Pareto；E18 用真机证伪铁磁阻代理（预测 +8.90% vs 实测 +0.0249%，357×）正该沉淀成相关系数。在 E26 `motor_kernel.py` 基础上加相关性矩阵与 Pareto 排序，输出"要 Bg 更高需牺牲齿槽多少"的量化权衡 | `DONE`（12-15 副线工具线；纯解析零 AEDT；复用 E26 9 组回测 + 85 可行域不重算，未与 E31 合并—E31 残差记忆属独立闭环，两者语料不重叠故不强行合并） | 新增根目录 `e29_pareto.py`（非冻结）+ `tests/test_e29_pareto.py`（11 passed）：7 空载真机点（含 E27 从证据 JSON 实读）+ 3 负载点；Pearson **t_pm↔Bg +0.998 / skew↔齿槽 −0.973**（n=6，仅符号不定量）；E18 代理 **+8.9027% vs 实测 +0.0249% = 357.5×** 写成"解析代理不可定量外推"硬护栏；三目标 Pareto（Bg↑/BEMF↓/齿槽↓）前沿 **5/7**，给出"要 Bg 更高"的齿槽代价 + **斜槽 0→0.75 用 0.19% Bg / 1.87% BEMF 换 68.25% 齿槽下降**（E17→E20 真机差分）；与 E26 四目标 Pareto（η/Imax/齿槽上界/裕度）互补不冲突、排序不改；判据引用 mk→ipm_m2_check 单一真源未改、冻结资产零改动；ruff 全绿、pytest 11 passed。证据 `projects/results/ipm8p48s/e29_correlation_pareto_2026-12-15.json`，图 `figures/2026-12-15/e29_correlation_pareto.png`（dpi180 三面板、单位齐全） |
| E30 | **多学科数据接口定义（借鉴论文三条数据流转链）**：论文定义「二维几何→电磁→性能 / 二维转子→三维转子→应力→强度 / 三维几何→温度→热特性」三条链。你的 G5/G6 卡住部分原因是没定义清输入接口（G5 卡在用哪份损耗的口径）。写 `docs/MULTIPHYSICS_INTERFACES.md`：明确每条链的上下游产物、单位、来源 JSON 字段、当前可用性（电磁链已通、应力/热链标 BLOCKED + 缺什么） | `DONE`（12-16 副线工具线；纯文档零 AEDT） | `docs/MULTIPHYSICS_INTERFACES.md` 成文：链 A 七级全部落真实 JSON 字段路径，标已通 7/7（i1_slot/i4_rotor/i2_winding/m2_noload/e21/e8_post_b1/e26+e29）；链 B/C 的 MISSING 级逐个点名缺口（时变力波 FEA/模态应力 FEA/温度场 FEA），与 B8 NEED-DECISION、B7 BLOCKED 状态一致；C2 热输入口径写死为真机 157.0004+50.8380 W、S4 的 256.52 W 不得冒充 FEA。文中每个数值 python 实读 JSON 逐字核验、未编造；不改判据、不重复造任务、未碰主线资产。E35 与其内容重复→合并入本项 |

| E31 | **闭环自校准设计智能体（并行突破，非日更 P0）**：把 E26 静态内核升级为"证据 → 残差自校准(LOO) → 重新反解 → 主动选点 → 新证据入库"的闭环。吸收 E27 真机、修正 t=0.96 处 Bg/BEMF 系统低估；`--ingest` 自动把新 401 点空载证据写入残差记忆，`GUARD_*` 声明误差带不放宽 | `DONE`（12-15，并行） | 6 空载点 LOO 四量全降：Bg 0.920→**0.687%**、BEMF 1.567→**0.818%**、B_tooth 1.805→**1.564%**、B_yoke 1.800→**1.329%**；E27 事前（不含 E27 语料）OOS 预测 **Bg −0.099% / BEMF −0.193%**（静态 −0.770%/−1.317%）；可行域 85→110、判决翻转 28 点（t=0.90/0.91）、Top-1 arc 0.87→0.83（margin 0.083→0.1118）；E21/E27 复现 in-sample+LOO 全 PASS；主动选点 P1=`t=0.91/arc=0.83`（静态 FAIL→校准 PASS，待 401 点真机）、P2=Top-1 `t=0.96/arc=0.83`、P3=覆盖点 `t=0.91/arc=0.74`；`tests/test_e31_closed_loop.py` 17 passed；零 AEDT、判据/冻结资产零改动；复核更正 E27"arc 灵敏度低估"记录（实为高估斜率 +2.43% vs 实测 +2.17%，+0.821% 是模型新点 vs 实测旧点混比） | `docs/CLOSED_LOOP.md`、`e31_closed_loop_2026-12-15.json`、图 `figures/2026-12-15/e31_closed_loop.png`；下一步 P1/P2 真机 401 点（未跑前只算校准预筛） |


> 提候选依据：B1–B12 全部已结论化（DONE/NEED-DECISION/BLOCKED），无 `TODO`；按协议第 7 条队列取空须提 3 个新候选并做第一个。三项均满足 §4：直接落 §0 表数字（E15/E16/E17 提升有效 case 率、E18 减少人工介入）、不需用户决策、不依赖 license、非纯文档美化。§2.1 冻结的是"成本模型/公差链"两项，不覆盖本节。

> **`NEXT_P0` 联动约定（2026-12-06 用户要求"把明日任务写进任务提示词、自动更新任务清单"）**：automation prompt 的「当日 P0」以本文件中唯一状态为 `NEXT_P0` 的项为锚点，不再在 prompt 里硬编码任务名。当日执行完毕：把该项置 `DONE`，并把队列下一个可自主完成的候选置 `NEXT_P0`（当前 E17 完成 → E18 接棒；若 E18 因 BLOCKED/NEED-DECISION 不可做，则跳到下一个可自主项）。**此状态推进即"任务清单自动更新"**，与 prompt 同步，无需改 automation 全文。`NEXT_P0` 全表必须唯一；出现 0 个或多个视为流程异常，按 §4 重新指定一个。唯一性**只按队列表格的状态列判定**，说明文字中的提及不计入（2026-12-12 实测：状态列唯一 `NEXT_P0`=E20；说明文字中"E17 完成→E18 接棒"为历史描述，不计入）。

## 8.1 双线机制（2026-12-15 用户确认方案 B）

| 线 | automation | 时间 | P0 锚点 | 负责范围 |
|---|---|---|---|---|
| 主线 | `74244a4a` Maxwell Skill 每日迭代 | 每日 11:30 | 状态列唯一 `NEXT_P0` 驱动（当前 E54；E49/E53 12-24 DONE，E44/E45/E47 12-22 DONE，E48 12-23 DONE） | `run_motor.py` / `sweep_motor.py` / `auto_design.py` / `scripts/**` / 401 点 FEA / `.github/**` |
| 副线 | `193e85f7` Maxwell 工具线每日迭代 | 每日 14:00 | **`TOOL_NEXT`**（当前 E51；E50 12-24 DONE） | `docs/` 新文档、根目录新增工具脚本、`e2{8,9,0}_*.json`、相关性/Pareto/接口定义 |

**两线边界**：`TOOL_NEXT` 与 `NEXT_P0` 互不覆盖；副线绝不碰 `scripts/**`（guard 冻结）、主线三个入口脚本、判据与 `.github/**`。
时间错开 5.5 小时避免文件冲突；若主线仍在跑（最近提交 <1h），副线只做纯解析不写文件。
E28 由 12-15 并行 agent 产出（工作树未提交），**副线不重复做、不代提交**——这是双线边界的实际案例。

## 8.2 双突破交叉核对与路线（2026-12-15 00:34，WorkBuddy 只读核对）

**语料冲突 = 假警报**：MiniMax 报「E31 手写 6 点 vs 台账 8 点不一致」。逐条 diff：E28 的 8 条中 2 条指向同一文件（`m2_noload_spm_A_t065c8_fields.json` 两个别名），独立文件只 7 个；唯一多出的是 E18，而 E18 按 E19 声明**故意不进残差**（`CLOSED_LOOP.md:70`）。⇒ **E31 语料无缺陷，LOO/可行域无需重算**。详见 `docs/CROSSCHECK_E28_E31_2026-12-15.md`。

**两条线推荐选点互补**：
| 来源 | 点 | 性质 |
|---|---|---|
| E31（DeepSeek） | P1 t=0.91/arc=0.83（判决翻转点，静态 FAIL→校准 PASS） | **方法论验证**（闭环首次真机检验，质变） |
| E28（MiniMax） | arc 0.88/0.89/0.90（信息增益，唯一未验证自由旋钮） | **边界扩展**（量变） |

**优先级：先 P1 后 arc 组**。E31 的闭环若能真机证实判决翻转，方法论成立；arc 组即使 PASS 只是外推边界。两者共用 3片×401点流程，P1 经验可复用。

| E32 | **P1 真机验证 + 闭环 ingest**（E31 的下一步，主线候选，P1 优先于 arc 组）：t=0.91/arc=0.83/cps=7/skew=0.75 三片×401点空载；若判决翻转（静态 FAIL→校准 PASS）被真机证实，用 `closed_loop.ingest()` 入库并重算 LOO | `DONE`（12-15，P1 插队完成） | 三片×401点全导出；`closed_loop` 判决翻转前后对照；**不改判据/声明带/冻结资产**；失败留档不删。先跑 P1，arc 0.88–0.90 组排其后。预注册判别线：真机 Bg ≥ 0.713342 T 判校准成立 / < 0.713342 T 判证伪。**原始窗通过不算判别成功**（`docs/CLOSED_LOOP.md` §6）  **实测**：Bg 0.718977 T ≥ 0.713342 ⇒ **校准成立**；BEMF 134.31/齿槽 0.4595/B_tooth 1.121/B_yoke 1.1705 全 PASS；ingest 后可行域 110→113、E27 OOS −0.10%→−0.02%；证据 `e32_p1_noload_check_2026-12-15.json`。 |
| E33 | **Imax 预判接入 auto_design 收敛本体**：E25 已能用函数反推目标 Imax，但只挂在可选钩子上，收敛仍沿 t_pm 单轴。把电流轴纳入候选生成——对 t≠0.96 候选按 E25 预判 Imax 作电流口径选点依据（不动响应面判据、默认关保 6 组 SHA） | `DONE`（12-17） | `auto_design.py` 加 `e21_target_imax()`（E20 实测 BEMF 136.948190 V → 冻结 `imax_from_bemf` 反推 **13.545548 A** 非手选）+ `current_axis_candidates()`（证据池 (cps,arc)×t_pm 网格，6 候选全函数反推/未钳位，magnetic_verdict 仅记录）；`converge(..., current_axis=False)` 默认关逐字不变、开启每步含 `current_axis` 字段且下一步落点取 Imax 最接近目标者。**落点实证**：窄容差 25.4±0.05 默认关 12 步 NOT_CONVERGED → 开启后锁定 t_pm=0.66（Imax 13.5700 A, err 0.180%）3 步 STALLED；正常目标 off/on 均 CONVERGED 到同一冻结点 spm_t065c8（T=25.1466/pp=3.2266%），判据未受影响、hit 仍只依赖真机 T_avg/pp。6 组 SHA 逐字一致、冻结资产零改动、未 `--freeze`、判据未改、零 AEDT。`tests/test_e33_imax_converge.py` 10 passed；证据 `e33_imax_converge_2026-12-17.json` + 图 dpi180 |
| E34 | **P2 Top-1 真机 401 点**：E31 robust Top-1 `t=0.96/arc=0.83/cps=7/skew=0.75`，相对 E27（arc 0.87）单变量降极弧；三片空载 + 负载，判别 margin 是否 ≥0.1118 | `DONE`（12-18，空载五项 + Bg 判别已闭环；负载 T_avg 四项转 E38） | 三片×401点全导出（flux/tq 各 401 行、gap 181/tooth 46/yoke 91 空间点）、Bg/BEMF/齿槽/B_tooth/B_yoke 五项判据全 PASS、失败留档不删、判据不改。**实测**：Bg **0.737171 T PASS** ∈ E31 预测带 [0.727278, 0.741140] ⇒ `e34_discrimination.verdict=CONFIRMED`（Top-1 margin≥0.1118 独立确认）；BEMF 137.6152 V / 齿槽 0.4742 N·m / B_tooth 1.1507 / B_yoke 1.1832 全 PASS；相对校准预测 Bg +0.403%/BEMF +0.315%/齿槽 −27.108%（预测上界、真机更优）。三片 ANALYZE_OK 1082.1/1041.0/1010.7s。证据 `e34_p2_top1_check_2026-12-18.json`，图 `figures/2026-12-18/e34_p2_top1_{noload_401pt,geometry}.png`。**负载 T_avg 四项（E34 验收原文）本轮未做**，按不凑数原则转 E38，不冒充已完成。 |
| E35 | **多学科三链接口定义文档**：`docs/MULTIPHYSICS_INTERFACES.md`，三条链（几何→电磁→性能 / 2D 转子→3D 转子→应力 / 3D 几何→温度→热）上下游产物、单位、来源 JSON 字段、可用性；与 B7/B8 状态一致 | `DONE`（12-16 合并入 E30；二者产物同为 `docs/MULTIPHYSICS_INTERFACES.md`，不重复造任务、不占主线 NEXT_P0） | 仅文档、不改代码/判据；每条链有真实证据路径或明确 BLOCKED 原因 |
| E36 | **三链接口契约索引 + 一致性校验器**：把 E30 的 `MULTIPHYSICS_INTERFACES.md` 字段/单位/口径契约落成机器可读索引（根目录新增 `*_index.py`，非冻结），自动校验现有证据 JSON 是否按契约字段填写、是否触发"解析冒充 FEA""旧损耗口径混用"两类护栏，输出覆盖度/违例数（服务 §0 参数化覆盖 + 人工介入指标） | `DONE`（12-17 副线工具线；纯解析零 AEDT） | 落 `projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json`（16 级 stage，七列 stage_id/上游产物模式/下游消费/必需字段/单位/状态/证据路径，全带 E30 逐字核验值）+ 根目录新增 `interface_contract_checker.py`（非冻结、只读）+ `tests/test_e36_interface_contract.py`（21 passed）。实跑 16 级 **PASS=16 / MISSING=0 / STALE=0**，热口径硬校验 `THERMAL_INPUT_TRUE_MACHINE_ONLY` PASS（真机 157.0004+50.8380 W；256.52 W 仅 LPTN 基线禁冒充 FEA），文档 9 锚点全命中。三态判定单测覆盖字段缺失→MISSING / 值漂移·单位标注不符·401 行不符→STALE / 缺口正确点名→PASS；只读 SHA 前后一致。**E30 两处笔误按磁盘真值更正**：A5 `excitation.*` 实绑定 `m3_load_check.json`（非真机文件）、A7 `feasible.n` 实为 `grid.n_feasible`=85；401 点=时域 `tq_noload.csv`(402 行)，gap=181 点空间采样，二者不混用。图 `figures/2026-12-17/e36_interface_contract_matrix.png`（dpi180、微软雅黑、带单位）。未改判据/冻结资产、零 AEDT。 |
| E37 | **E28 `fea_no_geometry 27 条`分档固化进契约校验**：E28 台账 `corpus.by_kind.fea_no_geometry`=27、`valid_case_rate.n_fea_without_geometry` 已首测，但这 27 条"有 FEA 结果无几何参数"的证据目前只在台账点名，未进 E36 契约校验器——按契约索引它们缺 A1/A2 几何必需字段，属"链路断裂"却不会被现有校验发现 | `DONE`（12-18 副线工具线；纯解析零 AEDT） | 扩展 `interface_contract_checker.py` 加 `check_geometry_linkage()`（只读，独立于 E36 字段级 16 级判定）：凡 E28 `kind=fea_no_geometry` 且严格四元组 pm_t/pole_arc/cps/core_od 未 4/4 的证据，`geometry_linkage=MISSING`。落 `projects/results/ipm8p48s/e37_geometry_linkage_2026-12-18.json`：27 条逐字对账（E28 四处锚点全 27），分档 **4/4全齐=0 / 部分严格(3/4)=1 / 命名变体=2 / 无字段=24**，verdict PASS=6/FAIL=19/UNKNOWN=2。几何判据阈值 **4/4** 反推自 E28 index 175 条：(4维,True)=19、(3维,False)=2、(0维,False)=26，缺任一维即断链；命名变体 pm_t_mm/core_od_mm/t_pm 如实分档但不计入严格几何。**E36 字段级 PASS 与几何链 MISSING 分列**：A5(m3_load_check)/A6+C2+HARD(e8_post_b1_pad1248) 4 条交叉证据双维度标注，不互相顶替。§0 量化：27 条占 175 语料 15.4286%，有效 case 率正确 13/19=68.42%，误并入稀释为 19/46=41.30%（−27.12 pt）。三态护栏 `tests/test_e37_geometry_linkage.py` 18 passed（锚点漂移→MISSING、4/4 偷补→STALE、只读 SHA 一致）；E36 16 级仍全 PASS 不污染。图 `figures/2026-12-18/e37_geometry_linkage.png`（dpi180 三面板带单位）。pytest 907→925 passed/3 skipped；ruff 全过、guard OK；判据/冻结资产零改动、未 --freeze。 |
| E38 | **Top-1 负载 T_avg 四项 401 点**：E34 验收原文含负载 T_avg 四项，本轮只做空载五项；在 t=0.96/arc=0.83/cps=7/skew=0.75 上，Imax 按 E34 真机 BEMF 137.61519375 V 经冻结 `imax_from_bemf` 反推 13.481053 A 跑三片负载 401 点，独立重算 T_avg 22.5–27.5 / 峰峰 ≤10% / 主谐波 ≤5% / 跳变，补齐 E34 验收 | `DONE`（12-21，三片真机四项全 PASS） | 三片负载 401 点全导出（flux/tq 各 401 行）、T_avg 四项判据独立重算 + 对照 E27(25.1686)/E21(25.2261)（E20 为空载证据无负载 T_avg）；失败留档不删、判据不改；不凑数。**12-19 前置完成（零 AEDT）**：`e38_top1_load_prescreen.py` + `tests/test_e38_top1_load_prescreen.py`（10 passed），证据 `e38_top1_load_prescreen_2026-12-19.json` + 图 dpi180；Imax 13.481053 A（公式 13.452012，差 0.2159%）、三片相位 [78.75,90,101.25]°、判据字段 ⊂ tq_load.csv 导出字段核对通过。**12-21 真机完成**：build=E34 arc=0.83 磁钢几何 + E21 负载电流链路（diff 0 行证除磁钢坐标/电流/路径外逐字一致），三片 M1 全 VALIDATE_OK、M3 全 ANALYZE_OK（1018.5/1047.5/1063.7 s），各 tq_load+3flux 402 行；Imax 13.481054 A（冻结反推，公式仅校验）；三片逐点平均独立重算 **T_avg 25.2140 N·m / 峰峰 3.3428% / 主谐波 0.6993% / 跳变 1.3638%，四项全 PASS**，对照 E21 25.2261（−0.048%）/E27 25.1686（+0.18%）。新增根目录 `e38_top1_load_rediagnose.py`（KEEP）+ `tests/test_e38_top1_load_rediagnose.py`（9 项，真机后全绿）；证据 `e38_top1_load_rediagnose_2026-12-21.json`，图 `figures/2026-12-21/e38_top1_{load_401pt,geometry}.png`（dpi180 + ExportModelImageToFile）。E34 空载五项/Bg 判别与 E38 负载四项口径正交、不混用；判据未改、失败数据未删、冻结资产零改动、零人工凑数 |
| E39 | **E34 判别 ingest 回闭环**：把 E34 Top-1 真机 Bg 0.737171 T 用 `closed_loop.ingest()` 入残差记忆，重算 LOO/可行域/Top-1 是否迁移（E32 P1 ingest 后可行域 110→113，E34 是第二个真机点） | `DONE`（12-20；纯解析零 AEDT；**临时插队**，E38 真机窗口不足顺延，理由见下） | 新增 `e39_e34_ingest.py`（临时 store 前后对照，共享 `e31_calibration_store.json` 零改动，SHA 前后逐位一致）+ `tests/test_e39_e34_ingest.py`（11 passed）。判别三态取 E34 证据原文 `CONFIRMED`、Bg 0.737171 ∈ band [0.727278, 0.741140]，未重判。前后对照：语料 **7→8**、h 按 LOO 规则 **0.8→0.7**、可行域 **113→113（+0）**、判决翻转 **33→34（+1）**、Top-1 **未迁移**（仍 t=0.96/arc=0.83/cps=7/skew=0.75），margin **0.1133→0.1171**（更稳健）；LOO 四量校准误差全在声明带内，声明带/判据/冻结资产零改动。证据 `e39_e34_ingest_2026-12-20.json`，图 `figures/2026-12-20/e39_e34_ingest_401pt.png`（dpi180 三面板）。**共享 store 未提交 ingest**（`--commit-store` 开关默认关，留判别口径人工确认后决定，本轮零改动共享资产）。<br>**插队理由**：11:30 起算 5h，15:43 开工距收工 47min < E38 三片负载 401 点历史 74min，硬跑留孤儿锁+半截 CSV 违反不凑数红线；按协议第 2 条取队列首个可自主 TODO=E39，E38 保持 `NEXT_P0` 不置 DONE |
| E40 | **Bg 判别三态接入契约校验器**：把 E34 `e34_discrimination` 三态（CONFIRMED/PARTIAL/REFUTED）与 E32 判决线纳入 E36 `interface_contract_checker.py` 的机器可读校验，防止"原始窗通过冒充校准判别成功" | `DONE`（12-19 副线工具线；纯解析零 AEDT） | 扩展 `interface_contract_checker.py` 加 `check_bg_discrimination()` + 纯函数 `e40_reclassify()`/`e32_decision()`（只读、零依赖、独立于 E36 字段级/E37 几何链）。落 `projects/results/ipm8p48s/e40_bg_discrimination_2026-12-19.json`：判决线来源 **0.713342 T = GUARD_BG[0]/(1−BG_REL_ERR)=0.706608/0.99056** 与 `docs/CLOSED_LOOP.md` §6 两处锚点逐字命中；E34 三态实值 `bg_measured_T=0.737171`∈band[0.727278,0.741140]⇒CONFIRMED、E32 实测 `Bg=0.71897746811`≥判决线⇒CONFIRMED；边界带闭区间 CONFIRMED/guard 内 PARTIAL/guard 外 REFUTED 全对齐。**核心护栏：原始窗 [0.70,0.90] PASS 不得冒充校准判别成功**——Bg∈原始窗却<0.713342 判 `RAW_WINDOW_ONLY`→STALE，原始 checks=PASS 但判决线 REFUTED 判口径混用→STALE。三态护栏 `tests/test_e40_bg_discrimination.py` 24 passed（三态篡改/冒充/口径混用/文档锚点漂移/判决线常量放宽→STALE、证据缺失→MISSING、只读 SHA 一致）；E36 16 级仍全 PASS、E37 几何链 27 条不污染。图 `figures/2026-12-19/e40_bg_discrimination.png`（dpi180 三面板带单位）。未改任何既有证据 JSON、未改判据、未 --freeze、零 AEDT。 |
| E41 | **E29 Pareto 前沿接入 E30 链 A"设计→性能"级契约校验**：把 E29 的 `r(t_pm,Bg)=+0.998`/`r(skew,齿槽)=−0.973`（n=6 真机点）与三目标 Pareto 前沿 5/7 固化进 `interface_contract_checker.py`，新增 `check_pareto_linkage()` 维度——链 A 末级"设计→性能"若声称可达，须有 Pareto 证据且在 E29 声明带内；E18 代理 357.5× 高估写护栏禁冒充真机 | `DONE`（12-20 副线工具线；纯解析零 AEDT） | 扩展根目录 `interface_contract_checker.py` 加 `check_pareto_linkage()` + 纯函数 `e41_corr_in_band()`/`e41_proxy_guard()`（只读、零依赖、独立于 E36 字段级/E37 几何链/E40 判别三态）+ 新增 `tests/test_e41_pareto_linkage.py`（24 passed）+ 证据 `projects/results/ipm8p48s/e41_pareto_linkage_2026-12-20.json` + 图 `figures/2026-12-20/e41_pareto_linkage.png`（dpi180 三面板带单位）。实值 python 实读磁盘逐字核验：r(t_pm,Bg)=**0.99804**、r(skew_slot,齿槽)=**−0.973208**（均 n=6、defined=True、target_unit T/N·m）；Pareto **5/7**（n_points=7、n_front=5、len(front)=5、dominated=2、objectives Bg↑/BEMF↓/齿槽↓）；E18 护栏 **357.54×**（解析 8.9027% vs 真机 0.0249%，verdict=`ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION`）。四个硬校验项全 PASS：CHAIN_A_REACHABLE_NEEDS_PARETO / CORRELATION_IN_DECLARED_BAND / E18_PROXY_NOT_QUANTITATIVE / DOC_MULTIPHYSICS_CHAIN_A_ANCHOR（E30 链 A "可达" + §0 "357.5×" 锚点逐字命中）。三态护栏：r 漂移/符号翻转/前沿计数漂移/前沿点 source 指向 `thermal_summary.json` 冒充真机/E18 verdict 篡改或倍率放宽/文档锚点漂移 → STALE；证据或 correlation 块缺失、前沿为空 → MISSING。E36 16 级全 PASS、E37 几何链 27 条、E40 三态不污染、overall=PASS；未改任何既有证据 JSON、未改判据、未 --freeze、零 AEDT。 |
| E42 | **E39 闭环 ingest 判别迁移接入契约校验器**：把 E39 的 E34 真机点 ingest 前后对照（语料 7→8、h 0.8→0.7、可行域 113→113、判决翻转 33→34、margin 0.1133→0.1171、Top-1 未迁移）固化为机器可读校验，新增 `check_ingest_migration()` 维度，防"ingest 后可行域漂移/Top-1 迁移"被口头声称；纯解析零 AEDT、共享 store 零改动 | `DONE`（12-21 副线工具线；纯解析零 AEDT） | 扩展根目录 `interface_contract_checker.py` 加 `check_ingest_migration()` + 纯函数 `e42_recompute_delta()`/`e42_delta_agrees()`/`e42_margin_ok()`/`e42_guard_snapshot_ok()`（只读、零依赖、独立于 E36 字段级/E37 几何链/E40 判别三态/E41 Pareto）。证据 `projects/results/ipm8p48s/e42_ingest_migration_2026-12-21.json` + 图 `figures/2026-12-21/e42_ingest_migration.png`（dpi180 三面板带单位）。**delta 从 before/after 独立重算，不采信证据自述**：语料 7→8(+1)、h 0.8→0.7、可行域 **113→113(+0)**、判决翻转 33→34(+1)、Top-1 四元组 t=0.96/arc=0.83/cps=7/skew=0.75 逐位未迁移、margin **0.113288→0.117097**（+0.003809，更稳健）。8 项硬校验全 PASS：INGEST_DELTA_RECOMPUTED / FEASIBLE_NOT_DRIFTED / TOP1_NOT_MIGRATED / MARGIN_IMPROVED_NOT_INVENTED / GUARDS_AND_STORE_UNCHANGED / DISCRIMINATION_NOT_REJUDGED / LOO_WITHIN_DECLARED / DOC_CLOSED_LOOP_SECTION6_ANCHOR。声明带快照 bg 0.00944/bemf 0.01602/b_tooth 0.02/b_yoke 0.02、guard_bg[0.706608,0.891504]/guard_bemf[119.89036,142.6771] 与 `motor_kernel.py` 逐字对账；共享 `e31_calibration_store.json` SHA `2644d9b5...` **证据前后 + 磁盘实测三方一致**（零改动）；E34 判别取原文 CONFIRMED 未重判；CLOSED_LOOP §6 判别线 + 原始窗不算 + store 口径三锚点逐字命中。`tests/test_e42_ingest_migration.py` 26 passed（delta 篡改/可行域漂移/Top-1 迁移/margin 漂移/guard 放宽/store 被写/判别重判/文档锚点漂移→STALE，证据或 delta 块缺失→MISSING，只读 SHA 一致）。三态护栏：E36 16 级 / E37 27 条 / E40 三态 / E41 Pareto 不污染，overall=PASS；未改任何既有证据 JSON、未改判据、未 --freeze、零 AEDT。 |
| E43 | **E38 负载四项真机证据接入 E36 契约链 A 末级**：把 E38 的 T_avg 25.2140/峰峰 3.3428%/主谐波 0.6993%/跳变 1.3638% 四项真机值与三片 401 行字段固化进 `interface_contract_checker.py`，新增 `check_load_four()` 维度，防"解析预筛冒充真机""5 点凑数""字段缺失仍 PASS"；纯解析零 AEDT、只读 | `DONE`（12-21，9 项硬校验全 PASS） | 只读、零依赖、零 AEDT；四项真机值 python 实读 `e38_top1_load_rediagnose_2026-12-21.json`，csv_rows 必须 [401,401,401] 非凑数；判据字段 ⊂ tq_load.csv 导出字段；三态护栏（值漂移/行数不足/解析冒充→STALE，证据缺失→MISSING）；E36 16 级/E37/E40/E41/E42 维度不污染，overall=PASS。**实测**：扩展 `interface_contract_checker.py` 加 E43 常量区 + 5 纯函数（`e43_four_from_torque`/`e43_design_tuple`/`e43_four_in_criteria`/`e43_rows_ok`/`e43_not_prescreen`）+ `check_load_four()` 三态维度 + 接入 `check_contracts` 主聚合/`format_table`。实跑 overall=PASS、16 级全 PASS、9 项 hard_checks 全 PASS（FOUR_VALUES_VERBATIM/FOUR_IN_CRITERIA_WINDOW/CHECKS_FIELD_SUBSET_PASS/NO_5PT_PADDING/DESIGN_POINT_FROZEN/NO_PRESCREEN_AS_FEA/E34_NOLOAD_ORTHOGONAL/BASELINES_VERBATIM/DOC_DAILY_1221_ANCHOR）；E38 证据 SHA `a23906b8…` 前后一致。三态护栏：四值漂移/越窗/字段名变体/5 点凑数/设计点退回 arc0.82/E31 预测 137.1832 冒充真机/E34 判别重判/基线漂移/DAILY 锚点漂移/prescreen BEMF 分叉→STALE，证据或 torque 字段缺失→MISSING。新测试 `tests/test_e43_load_four.py` 27 passed；证据 `e43_load_four_contract_2026-12-21.json`，图 `figures/2026-12-21/e43_load_four_contract.png`（dpi180 三面板：四项实测/判据上限归一化 + 9 项硬校验 + 6 维度独立承载）。未改任何既有证据 JSON、未改判据、未 --freeze、零 AEDT |
| E44 | **E38 Top-1 负载真机点 ingest 回闭环**：把 E38 负载四项真机点按 E39 临时 store 前后对照模式入残差记忆，重算 LOO/可行域/Top-1 是否迁移（E39 是第二个空载真机点，E38 是第一个负载四项点）；纯解析、共享 store 零改动 | `DONE`（12-22；纯解析零 AEDT；CI 红优先排查后回归 P0） | 新增根目录 `e44_e38_load_ingest.py` + `tests/test_e44_e38_load_ingest.py`（14 passed）。**诚实分层结论**：`kernel_calibration` 残差记忆只收空载四量（Bg/BEMF/B_tooth/B_yoke），`kc.ingest_evidence(E38_JSON)` 实测因缺 `flux_density`/`bemf` 被拒；不伪造空载字段、不把 E34 空载核心重复计数。临时 store 前后对照 noload 语料 **7→8→8（Δ=0）**、h **0.7 不变**、可行域 **113→113（Δ=0）**、翻转 **34→34（Δ=0）**、Top-1 **未迁移**、margin **Δ=0.0**、LOO 四量全在声明带内；共享 store SHA `2644d9b5…` 零改动。正交**负载层残差记忆**首个真机点（n=1，LOO=n/a）：静态内核 T_pred 24.660976 N·m → 实测 25.2140（+0.553024 / +2.1933%）；E31 校准 BEMF 137.1832 V → 24.975326（+0.238674 / +0.9466%）；E34 真机 BEMF 137.61519 V → 25.053974（+0.160026 / +0.6347%），预测非 FEA。证据 `e44_e38_load_ingest_2026-12-22.json` + 图 `figures/2026-12-22/e44_e38_load_ingest_401pt.png`（dpi180 三面板）。<br>**CI 优先排查临时插队理由**：开工核验 run `50783152865`（head ad1e7af）failure，2 red job=ubuntu-latest py3.12/py3.13；按"红 CI = 提交不是可信基线"优先排查，GitHub API 日志 403（无 admin 权限），WSL Ubuntu py3.12.3 用 CI 原命令复现 **1045 passed/22 skipped 无失败**，无代码层复现；登记于证据 `ci_priority_note` 后回归 P0=E44。 |
| E45 | **E34 空载五项 + E38 负载四项合一 Top-1 完整证据链**：把同一 t=0.96/arc=0.83/cps=7/skew=0.75 几何的 E34 空载五项（Bg 判别 CONFIRMED）+ E38 负载四项（全 PASS）合并为单一设计点验收表，核对几何哈希一致、口径正交不混用；纯解析零 AEDT | `DONE`（12-22；纯解析零 AEDT；按序取首个 TODO） | 新增根目录 `e45_top1_unified.py` + `tests/test_e45_top1_unified.py`（10 passed）。证据 `e45_top1_unified_2026-12-22.json` + 图 `figures/2026-12-22/e45_top1_unified_401pt.png`（dpi180 三面板带单位）。E34 空载五项 Bg 0.73717077523 / BEMF 137.61519375 / 齿槽 0.47415645442 / B_tooth 1.150697838 / B_yoke 1.1831531177 全 PASS、Bg 判别 CONFIRMED ∈ [0.727278,0.741140]；E38 负载四项 25.214 / 3.3428% / 0.6993% / 1.3638% 全 PASS、csv_rows [401,401,401]、Imax 13.481053957738446 A。**共同几何 6 项 + 斜槽 4 项共 10/10 逐项对齐**（airgap 0.675 vs 0.6749999999999972 为浮点表示差，容差 1e-9）；口径正交校验通过（E38.e34Core 仅作引用不重复计为负载真机测量）；E34/E38 证据 SHA 前后一致，判据/既有证据零改动。 |
| E46 | **§0 四指标能力度量索引 + 契约校验**：把 BACKLOG §0 的 case/天、参数化覆盖、人工介入、有效 case 率四项指标的首测数字（磁路族 25%→预筛后 50%、全 19 case 68.4%、E28 27 条断链占 15.4286%、E39 ingest 人工介入下降）固化为机器可读索引，扩展 `interface_contract_checker.py` 加 `check_capability_metrics()` 维度，防指标被口头声称或分母口径漂移；纯解析零 AEDT、只读 | `DONE`（12-22 副线工具线；纯解析零 AEDT） | 落 `projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json`（四指标首测数字 + 分母口径 + 14 份证据 SHA256 + 5 份文档锚点）+ `interface_contract_checker.py::check_capability_metrics()`（10 项硬校验，独立承载不污染 E36 16 级 counts）+ `tests/test_e46_capability_metrics.py`（38 passed）+ 图 `figures/2026-12-22/e46_capability_metrics.png`（dpi180 三面板带单位）。四项首测实值：case/天=3 次 401 点求解/天（E34 三片 12-18 & E38 三片 12-21，零 AEDT 日=0）；参数化覆盖 **6 组 34 CLI 参数**（5→34，8/8 几何校验、5 非法拒绝、24 扫参、链 A 7/7）；人工介入代理 **既有 6 维度 34 项机器硬校验**（E41 4 项 / E42 8 项 / E43 9 项 / E47 8 项等，E39 ingest 人工核对→机器判定）；有效 case 率 **13/19=68.42%**（磁路族 25.0%(2/8)→预筛后 50.0%(2/4)、转矩族 100%(11/11)、27 断链占 175 语料 15.4286%、误并入稀释 19/46=41.30%）。核心护栏：E28 `design_ledger.RATE_DEFINITION` 分母逐字对账，`sweep_b4x.json::summary.effective_case_rate=1.0`（24 解析生成组合）禁冒充 §0 真机 13/19；值/分母/声明/文档锚点/证据 SHA 漂移→STALE，索引/证据/必需字段缺失→MISSING；只读、判据与共享 store 零改动。 |
| E47 | **Top-1 合一证据链接入 E36 契约校验器**：把 E45 的几何 10 项对齐 + 空载五项 + 负载四项 + Bg 判别 CONFIRMED + 口径正交固化为 `check_top1_unified()` 独立维度，独立重算并与 E45 自述对账，防声明漂移；纯解析零 AEDT、只读 | `DONE`（12-22；队列取空按 §4 自提三候选并执行第一个） | 扩展 `interface_contract_checker.py` 加 E47 常量区 + 3 纯函数（`e47_geom_align_ok`/`e47_checks_from`/`e47_orthogonal_ok`）+ `check_top1_unified()` 三态维度 + 接入 `check_contracts`/`format_table`（不污染 E36 16 级 counts）。8 项硬校验全 PASS：GEOM_10_ALIGNED / NOLOAD_FIVE_PASS / LOAD_FOUR_PASS / BG_DISCRIMINATION_CONFIRMED / NOLOAD_LOAD_ORTHOGONAL / NO_5PT_PADDING / TOP1_DESIGN_FROZEN / E45_CLAIMS_RECOMPUTED。新测试 `tests/test_e47_top1_unified_contract.py` 14 passed（几何/斜槽漂移/判据状态漂移/判别重判/正交污染/5 点凑数/E45 声明漂移/证据缺失→STALE/MISSING，E36/E37/E40/E41/E42/E43 不污染，只读 SHA 一致）；证据 `e47_top1_unified_contract_2026-12-22.json` + 图 `figures/2026-12-22/e47_top1_unified_contract.png`（dpi180 三面板）。 |
| E48 | **负载层残差记忆接入闭环选点**：基于 E44 首个 Top-1 负载真机点，把 Kt/Imax 负载层残差纳入 `closed_loop.py` 的候选评估（不动空载声明带与判据、共享 store 零改动）；纯解析零 AEDT | `DONE`（12-23；纯解析零 AEDT；临时插队 CI 优先排查并行进行，理由见本行末与账本） | 新增根目录 `e48_load_layer_selection.py` + `tests/test_e48_load_layer_selection.py`（24 passed）。从 E44 证据实读首个负载真机点，负载层因子取 `e34_measured_bemf` 残差 `factor=1.006387269`（+0.160026 N·m / +0.634673%，预测 25.0539735 N·m 非 FEA，实测 25.214 N·m）。前后对照：空载语料 7→7、h 0.8 不变、可行域 113→113、翻转 33→33、Top-1 与 P1–P3 设计点零迁移、margin 0.113288 零漂移、LOO 四量全在声明带内；负载层 Imax 目标 13.491821→13.406192 A（−0.6347%）、固定 Imax 下 T_avg 预测 +0.160026 N·m。n=1 时 LOO 明确 `n/a (n=1)` 不编造，常数偏置跨设计点成立标 `assumption=待验证`。共享 store SHA `2644d9b5…` 零改动、声明带/GUARD_*/判据零改动；证据 `e48_load_layer_selection_2026-12-23.json` + 图 `figures/2026-12-23/e48_load_layer_selection.png`（dpi180 三面板带单位）。**CI 插队理由**：开工 CI run `50991282790`（head 19ffe4c）failure，4 failure job + 8 个 15min timeout cancelled；按「红 CI 优先排查」先在 WSL 干净检出复现 CI 原命令（并行进行），同时推进零 AEDT 的 E48，不占用 AEDT 单实例预算。 |
| E49 | **Top-1 三片斜槽全损耗 401 点真机**：在 t=0.96/arc=0.83/cps=7/skew=0.75 上以 E38 负载电流链路导出 6 条全损耗（P_cu/P_fe/η），验证 P_cu ≤160 W 与 η 上界口径；单变量=仅导出表达式 | `DONE`（12-24，三片 401 点真机全绿；**CI 红临时插队排查在前，理由见本行末与账本**） | 3 片 × 6 条 `Transient` 导出全 401 行（s0 2115.9s / s1 2109.3s / s2 干净重跑 1911.4s；s2 原工程 `ANALYZE_FAIL: Missing data to continue solution process` 10.5s 留档 `e49_full_loss_s2.log.fail_20261224_165126` 与 `full_loss_export.json.fail_20261224_165126`，换新工程 `M3_e49i134r_s2.aedt` 重跑）。3 片逐点平均独立重算：T_avg **24.9898 N·m** / 峰峰 **3.4637%** / 主谐波 **0.6974%** / 跳变 **1.3730%** 四项全 PASS（vs E38 25.2140 delta −0.2242 N·m，`ConsiderCoreLossEffectOnField=True` 预期副作用，E38 证据 SHA `a23906b8…` 逐位不变）；**P_cu 113.7860 W ≤160 W PASS**、P_fe 53.3878 W（定 53.3356/转 0.0522）、P_pm 0.0000 W、**η 95.9152% ≥93.8% PASS_TARGET（上界：P_stray NOT_MODELLED；JFE 35JN270 库替代 M270-35A，assumption=待验证）**。注意与 E13 94.9265%/157.0004 W 是**不同设计点**（cps=7 三片斜槽 Top-1 vs cps=8 单片），不得混比。证据 `e49_top1_full_loss_2026-12-24.json`，图 `figures/2026-12-24/e49_top1_{full_loss,geometry}.png`（dpi180 + ExportModelImageToFile）。<br>**CI 插队理由**：开工 run `51258709114`（head `7661b22` 一致）`conclusion=failure`，16 job = 8 success + 7 在 `Run pytest with coverage` 命中 15min timeout 被 cancelled + 1 skipped + **0 个 conclusion=failure job**；按「红 CI = 提交不是可信基线」优先排查，修复 `.github/workflows/ci.yml` `timeout-minutes: 15→25` 与 `tests/conftest.py` 共享 `e25_imax_target.six_group_sha()` 进程级缓存（局部 CI 原命令 388.44→363.09s），再回 P0=E49。 |
| E50 | **34 参数逐项覆盖度索引 + 契约校验**：把 B3 `param_baseline.json` 6 组 34 个 CLI 参数逐项映射到 build/表达式/真机证据/单测，输出「已真机验证 / 仅解析校验 / 未验证」三档计数与每项证据路径，扩展 `interface_contract_checker.py` 加 `check_param_coverage()` 维度，防「参数化覆盖=6 组 34 参数」被口头声称而缺乏逐参证据；纯解析零 AEDT、只读 | `DONE`（12-24 副线工具线；纯解析零 AEDT） | 新增根目录 `e50_param_coverage_index.py`（纯 stdlib、AST 读 `run_motor.py::SPECS` 不执行主线脚本）+ 证据 `projects/results/ipm8p48s/e50_param_coverage_2026-12-24.json`（34 项逐参 build_refs/unit_tests/真机字段路径/unit/默认值/档位）+ 扩展 `interface_contract_checker.py::check_param_coverage()`（10 项硬校验，独立承载不污染 E36 16 级 counts）+ `tests/test_e50_param_coverage.py` + 图 `figures/2026-12-24/e50_param_coverage.png`（dpi180 三面板带单位）。**三档实测 23/11/0**：真机可追溯 **23**、仅解析/控制 **11**（`coil-pitch`/`layers`/`wire-diam`/`wind-wire`/`glue-gap`/`rotor-id` + 5 个控制参数）、未验证 **0**；其中 **12 项在真机中取过非默认值**（stator-od 120 / stator-id 74.4 / airgap 0.54 / stack 200 / Hs2 14.85 / cps 7 / tpm 0.96·0.52 / pole-arc 0.83 / init-deg ±2.8125 / imax 13.481054·13.978 / stop 0.2s / dt 0.0005s）。分组真机档 stator 6/6、slot 8/8、winding 1/5、rotor 3/5、execute 5/7、validate 0/3；点名 `layers` 仅声明与区间校验、build_script 未消费，`wind-wire` 明确不进 FEA。护栏：真机证据白名单 12 份 401 点 FEA JSON，禁 `sweep_b4x.json`/`param_baseline.json`/解析预筛冒充；逐参档位、字段取值、计数、代码符号、单测链接、文档锚点与 LF 归一化 SHA256 全量独立重算；既有证据/判据/共享 store 零改动。 |
| E51 | **单实例 401 点求解时长台账与 case/天上限校验**：把 E34/E38 等 401 点 `ANALYZE_OK` 时长与 build/导出耗时固化为机器可读索引，核验 §0「单次 17–30 min / 24h 理论 39 case/天」上限口径来源，区分「设计 case」与「斜槽切片求解」分母；纯解析零 AEDT、只读 | `TOOL_NEXT`（副线工具线 12-24 E50 DONE 后按 §4 自提；全表唯一） | 只读、零 AEDT；时长值逐项带证据路径；不把理论上限当实测达标；三态护栏 + 证据 JSON + 图 dpi180 |
| E52 | **契约校验器维度健康度自检**：核查 `check_contracts()`/`format_table()` 是否接入全部已登记维度、每维度硬校验数与证据 SHA 全量一致、无「新维度漏接入聚合」或「E36 16 级 counts 被污染」；纯解析零 AEDT、只读 | `TODO`（副线 12-22 §4 自提候选） | 只读、零 AEDT；维度清单从代码实际反射而非手写；三态护栏 + 证据 JSON + 图 dpi180 |
| E53 | **气隙磁密圆周展开自动出图与自优化迭代闭环**：把 `plot_gap_flux.py`（半极距 Br/Bt/\|B\| + h=12 谐波 FFT）与 `plot_gap_flux_circle.py`（8 极对称延拓 360° 圆周 Br+Bt / Br 双图）封装成单一入口 `gap_flux_report.py`，每次真机空载 401 点后一条命令自动生成 3 张 dpi180 图 + 合并证据 JSON（`Bg`/`Br_max`/`Br_min`/`Bt_max`/`Br(0°)`/`h12_pct_avg`/三片 h12/周长/极距/2896 点 + 与 E34 基线 delta），并把数值写进 `docs/GAP_FLUX_ANALYSIS.md` 真机记录；诊断带越界（\|Br_max−Bg\|>0.005 T、Bt_max>0.25 T、h12_pct_avg>5%）时自动产出诊断条目与下一候选设计点挂入 BACKLOG，形成波形→诊断→选点自优化；诊断带仅触发自优化，不改判据/声明带/共享 store；纯解析零 AEDT、只读 | `DONE`（12-24，E49 后按序取首个主线 TODO；纯解析零 AEDT） | 新增 `gap_flux_report.py`（KEEP）+ `tests/test_gap_flux_report.py`（**11 passed**）。单命令 `python gap_flux_report.py --case e34_t096a083c7_skew075 --date 2026-12-24` status=PASS、诊断条目 0、3 张 dpi180 图 + 合并证据 `gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json`；E34 基线逐位复现 `Bg 0.737170775` / `Br_max 0.734194040` / `Bt_max 0.178700944` / `Br(0°) 0.485837239` / `h12_pct_avg 2.2210` / 周长 `290.9272 mm` / 极距 `36.3659 mm` / `2896` 点；护栏覆盖 90° 周期与 45° 反对称延拓、Distance=θ·r_gap、证据字段子集、CSV 缺失→MISSING、数值篡改→STALE、h=12 同相纠偏断言、既有证据只读 SHA 一致、诊断带越界只出候选不写 BACKLOG。当日无新空载真机，复用 E34 CSV 并在 `docs/GAP_FLUX_ANALYSIS.md` §9 注明。冻结资产/判据/共享 store 零改动、未 `--freeze`、零 AEDT。 |
| E54 | **E49 Top-1 全损耗真机接入 E36 契约校验器**：把 E49 3 片 × 6 条 `Transient` 401 行、T_avg 24.9898 / P_cu 113.7860 / P_fe 53.3878 / η 95.9152%（上界）、E38 零改动与「不同设计点禁混比 E13」固化为 `interface_contract_checker.py` 独立维度 `check_full_loss_top1()`，防解析预筛/5 点凑数/旧效率数字冒充；纯解析零 AEDT、只读 | `DOING`（12-24 用户授权分担 → **12-25 副线 14:00 接管**，原主线唯一锚点顺延至 E55；与副线工具线锚点 E51 独立） | 三态护栏测试 ≥10 passed；E36 16 级 counts 不污染；证据 JSON + dpi180 图；既有证据/判据/共享 store 零改动；落 `interface_contract_checker.py`（根目录 `*checker*.py`，副线允许写范围） |
| E55 | **E49 负载层残差第二真机点 ingest 回闭环**：把 E49 作为 E44 之后的第二个负载真机点（n=2，LOO 首次可算），按 E48 负载层临时 store 模式重算 Kt/Imax 偏置与 Top-1 是否迁移；纯解析零 AEDT | `NEXT_P0`（12-24 E54 转副线分担后主线唯一锚点；涉及 `closed_loop.py`，仅主线可做） | 共享 store 零改动；n=2 LOO 实测值带证据路径，不编造 n=1 结果；三态护栏 + 证据 JSON + dpi180 图 |
| E56 | **E49 vs E13 效率上界口径对照台账**：固化 cps=7 三片斜槽 Top-1（η 95.9152% / P_cu 113.7860 W）与 cps=8 单片 E13（η 94.9265% / P_cu 157.0004 W）的设计点差异、铁损材质替代与 P_stray NOT_MODELLED 边界，防旧数字当新性能；纯解析零 AEDT、只读 | `TODO`（12-24 §4 自提候选；12-25 副线 E54 后按序分担） | 两份真机证据 SHA 与数值逐字对账；明确 η 上界口径；三态护栏 + 证据 JSON + dpi180 图 |
| E57 | **平衡点 A 圆顶直槽 + 扁线真机验证（用户 12-24 指定 B 方案）**：`slot_type=capsule, Bs2=2.9, Rs=1.45, r_step=48.17, Bs0=1.0, Hs0=0.5, Hs2=16.5, yoke=12`，保 48 槽 / t=0.96 / arc=0.83 / cps=7 / skew=0.75；扁线双边 12.92 × 1.0252 mm（单条 13.2460 mm²，双边铜窗 26.4920 mm²，边距 0.2248 mm），顶部半圆留空；验证 Bg/BEMF/齿槽/B_tooth/B_yoke 五项不劣于 E34 且 P_cu ≤ E49 113.7860 W | `DOING`（12-24 用户指定，不占两线唯一锚点（主线 E55 / 副线 E51）；**空载五项已 PASS，负载四项+全损耗 P_cu 待每日主线续跑**——用户 12-24 要求本轮仿真后停止释放内存） | 9 项几何前置全 PASS（B_t 1.5992 ≤1.65）；`capsule_a_noload.py` 三片 401 点空载（1395.8/1576.5/1809.8 s，9 CSV×3）五项全 PASS：`Bg 0.73713974293`（vs E34 0.73717077523，−0.0042%）、`BEMF 137.6549 V`（+0.029%）、齿槽 `0.4735568 N·m`（−0.126%）、`B_tooth 1.1352943 T`（−1.34%）、`B_yoke 1.2003750 T`（+1.46%），均不劣于 E34；证据 `capsule_a_noload_check.json` + `gap_flux_*`/`gap_circle_*` 三图；判据全引用 `ipm_m2_check.py` 未改；guard 同步 3 个哈希、`tests/test_capsule_a.py` 10 passed；P_cu 估算 89.02 W `assumption=待验证`，须真机确认 |
| E58 | **Winding Plot 轴范围修复 + 报告说明（用户 12-24 截图指定「明天记得改」）**：Winding Plot 1 中 Y2 轴（InducedVoltage [V]）被设为全负 `−200 ~ −100 V`，感应电压越界不可见/被裁平；Y1 磁链平顶（±0.3188 Wb 峰值、\|λ\|>0.295 占 22.94%）是 8p48s 集中绕组真实物理波形，非求解错误（三相 120° 对称，均值≈0，−dλ/dt 峰值 ±174.33 V、RMS 137.65 V、线 THD 0.867% PASS） | `TODO`（12-25 主线开工第一项，用户明确要求；不占两线唯一锚点主线 E55 / 副线 E51） | 修正 Winding Plot 三轴为对称范围（Y1 ±0.35 Wb / Y2 ±200 V / Y3 ±1.00 p.u. 或电流 A），重出 dpi180 图 + 证据 JSON；附「磁链平顶为真实物理，非削波」说明，禁止为"看起来像正弦"去改判据/绕组匝数/极弧；若 InputCurrent 非零须核对工程 `CURRENTS` 表达式（空载应为 0A）；零重解优先，需打开工程时先清孤儿锁 |

## 9. 当日产出（2026-12-06）— E13 修后效率 401 点闭环

| 项 | 结果 | 证据 |
|---|---|---|
| 401 点重解 | 复制 B1 修后工程 → `SetCoreLoss(StatorOuter/RotorOuter)` 回读 1/1 → `ANALYZE_OK 1740.6s` → 6 份 CSV 各 401 点（类别 `Transient`） | `D:/ANSYS_Run/e8_post_b1_solve.log`、`csv_e8_post_b1_pad1248/{tq_load,stranded_loss,solid_loss,core_loss_{total,stator,rotor}}.csv` |
| 独立重算 | T_avg **24.75645 N·m**、P_cu **157.0004 W**（B1 逐位一致）、P_fe **50.8380 W**、η **94.9265 %** → `PASS_TARGET`（≥93.8 %） | `projects/results/e8e6/e8_post_b1_pad1248.json`、`e8_post_b1_check.py --post` |
| 判据/对照 | 判据未改；修前 `e8_fea.json`（94.8581 % / P_cu 161.63）原样保留对照，P_cu 由 161.63→157.00（−2.86 %）、η +0.0684 pt | 同上 JSON `pre_fix_reference` |
| 截图 | 401 点转矩（N·m）+ 三项损耗（W）双面板，dpi180 | `projects/results/figures/2026-12-06/e8_post_b1_torque_loss.png` |

口径边界：E13 为**单片无斜槽**（同修前 E8 片），T_avg 24.75645 与斜槽 0.75 三片冻结基线 25.1466 不可直接比较；η 94.9265 % 为上界（`P_pm` NOT_MEASURED / `P_stray` NOT_MODELLED），距 93.8 % 目标余量 ≈ 41 W 额外损耗。下一项 E14：把实测的 6 条导出表达式写入 `run_motor.py` solve 模板。

## 10. 当日产出（2026-12-07）— E14 全损耗 solve 模板落地

| 项 | 结果 | 证据 |
|---|---|---|
| solve 模板 | `run_motor.build_full_loss_solve_script()`（根目录非冻结）：6 条表达式一律 `"Transient"`、删掉 `"Standard"` 回退、逐条 `n >= 400` 不足即 FAIL；求解前 `BoundarySetup.SetCoreLoss(['StatorOuter','RotorOuter'], True)`；导出结果写 `full_loss_export.json`，`solve()` 读它判 `ANALYZE_DONE`/`EXPORT_FAIL` | `run_motor.py`（`FULL_LOSS_EXPORTS` / `CORELOSS_OBJECTS` / `MIN_EXPORT_ROWS`） |
| 护栏 | 6 组代表 case 的 build 脚本 SHA-256 逐字锁定（baseline / stator / slot / winding / rotor / execute）；模板 mock 401 行全 PASS、5 行全 FAIL；6 表达式 + 仅 Transient + `SetCoreLoss` 前置 + 编译通过 | `tests/test_run_motor.py`，单文件 **23 passed**（原 15，+8）；未改 guard 白名单、未 `--freeze` |
| 401 点回归 | 六份 `csv_e8_post_b1_pad1248/*.csv` 各 **401 数据行**、表头表达式与模板逐字一致；`e8_post_b1_check.py --post` 复算 η **94.9265 % PASS_TARGET**，T_avg 24.75645 / P_cu 157.0004 / P_fe 50.8380；新证据 JSON 与原 `e8_post_b1_pad1248.json` 无内容漂移 | `projects/results/e8e6/e14_regression_2026-12-07.json`、`e14_regression_check.py` |
| 截图 | 401 点转矩（N·m）+ 5 项损耗（W，`SolidLoss` fW→W 换算）双面板，dpi180、单位齐全 | `projects/results/figures/2026-12-07/e14_full_loss_regression.png` |
| 门禁 | pytest **698 passed / 3 skipped**、ruff `All checks passed!`、guard FROZEN-ASSETS-OK、`HEAD == origin/main` | 当日命令输出 |

口径与遗留：新模板只替换 `run_motor.py::solve()` 的 solve 段；`spm_m3_load.py`/`spm_skew_slices.py` 等冻结脚本仍用旧 flux/tq 模板（未擅改冻结资产），故"一次求解拿全损耗"目前仅对 `run_motor.py` / `sweep_motor.py --run` 链路生效。新模板把铁损场反作用置 true，属预期物理变化，与 12-06 E13 同口径；当日未跑新 AEDT case，未以旧图冒充建模图。E15 接棒，Bg 0.6040 FAIL 仍未闭环。

## 11. 当日产出（2026-12-08）— E15 G4 Bg 几何侧诊断（单变量 t 路线证否）

| 项 | 结果 | 证据 |
|---|---|---|
| 解析预筛 | 三轴敏感度：定子槽口 Bs0 1.0→2.0 仅 **+9.86%**（0.604→0.664，不足）；气隙 0.675→0.55 才 0.695 且低于 `g_min_worstcase=0.5470`（机械不可行）；磁钢厚度 t 解析 **0.81 → Bg=0.7000**，唯一单变量候选。`t*=0.8099` | `projects/results/ipm8p48s/g4_bg_prescreen_2026-12-08.json` |
| 单变量真机 | `spm_core_od 90.35→90.03`（仅 t 0.65→0.81，极弧0.90/cps8/A槽型/气隙/叠厚全冻结）；M1 `VALIDATE_OK`、PM 面积 20.8879→25.9838 mm²、气隙环 98.2489 与 Band 6694.6598 逐位不变；M2 **ANALYZE_OK 1389.7s**，gap 181/tooth 46/yoke 91 点全导出 | `D:/ANSYS_Run/{spm_m1_A_t081.log,spm_m2_A_t081.log,csv_spm_m2_A_t081/}` |
| 独立重算 | Bg **0.603967→0.678524 T（+12.345%）仍未达 0.70 窗 → FAIL**（解析 0.70005 高估 3.075%）；BEMF 151.41 V 超 145 窗（t 加厚副作用）、齿槽 1.8963 N·m FAIL；B_tooth 1.0559 T / B_yoke 1.2128 T PASS。判据未改、失败未删 | `projects/results/ipm8p48s/g4_bg_t081_check_2026-12-08.json` |
| 截图 | 三面板 dpi180（轴3 t 真机落点 + 轴1 槽口 + 轴2 气隙），单位 T/mm 齐全 | `projects/results/figures/2026-12-08/g4_bg_t081_401pt.png` |
| 能力沉淀 | 新增根目录 `g4_bg_diagnose.py`（`--prescreen/--gen/--build/--solve/--check` 五段）；冻结资产零改动、未 `--freeze`、未改判据、未碰 license/`100` | 当日 git diff |

口径与遗留：E15 交付的是**"能否到 0.70 T 的单变量证据链"**，结论为证否——单变量在可行几何域内到不了 Bg 窗。解析 Bg 模型在 t=0.81 高估 3.075%，是 BEMF 超窗与 Bg 未达的双重来源；E16 转 t×极弧双变量，须同时满足 Bg 0.70–0.90 T 与 BEMF 118–145 V。t 加厚也抬 BEMF/转矩，25 N·m 冻结基线未动、不与此单片空载口径直接比较。Bg 仍为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽。

## 12. 当日产出（2026-12-09）— E16 Bg 双变量定源：Bg 窗突破、BEMF 仍 FAIL

| 项 | 结果 | 证据 |
|---|---|---|
| 解析预筛 | 真机两点 BEMF/Bg 比 223.56/223.15（差 0.18%）证 `BEMF∝Bg`（极弧不变）；BACKLOG 原假设"增极弧"被证否，唯一方向 t 加厚 + 极弧减小。凹模型 `BR·t/(t+μr·g)×BG_CAL×BF_CORR(0.96186)` 64 点网格 28 可行，选 t=0.96/arc=0.74（core_od 89.73），Bg≈0.7263 / BEMF≈133.5 | `g4_bg_dual_prescreen_2026-12-09.json`；`g4_bg_dual_diagnose.py --prescreen` |
| 双变量真机 | M1 `VALIDATE_OK 33.0s`（PM 面积 20.8879→25.2858 mm² +21.1%，气隙环 98.2489 / Band 6694.6598 逐位不变证定子侧零动）；M2 **ANALYZE_OK 1097.9s**，gap 181 / tooth 46 / yoke 91 / tq 402 / flux 402 行全导出 | `D:/ANSYS_Run/{spm_m1_A_t096a074.log,spm_m2_A_t096a074.log,csv_spm_m2_A_t096a074/}` |
| 独立重算 | **Bg 0.603967→0.731330 T（+21.1%）PASS 0.70–0.90 窗**（E15 单变量未达，本轮双变量破局；解析 0.7263 误差仅 +0.69%）；BEMF **151.1382 V FAIL**（超 145 窗 6.14 V，解析 133.5 偏低 13.2%）；齿槽 2.0485 N·m FAIL（遗留）；B_tooth 1.1549 / B_yoke 1.1283 PASS。判据未改、失败留档 | `g4_bg_dual_t096a074_check_2026-12-09.json`，`g4_bg_dual_diagnose.py --check` |
| BEMF 极弧抑制诊断 | 真机三点反推 BEMF/Bg：arc=0.90 时 223.36（两点）、arc=0.74 时 206.66；极弧降 17.78% 仅使该比降 **7.47%（线性预期的 42%）** ⇒ `BEMF∝Bg×极弧` 在大幅降极弧时失效，降极弧几乎压不住 BEMF。这是双判据无法同时满足的根因，assumption=待验证（单点样本） | 同上 JSON `bemf_arc_diagnosis` 字段 |
| 截图 | 双面板 dpi180（BEMF 双变量约束 + Bg 双变量约束），真机落点/判据线/单位齐全 | `projects/results/figures/2026-12-09/g4_bg_dual_t096a074_401pt.png` |
| 能力沉淀 | 新增根目录 `g4_bg_dual_diagnose.py`（五段）与 `tests/test_g4_bg_dual.py`（10 passed）；判据常量全引用 `ipm_m2_check.py` 未改；冻结资产零改动、未 `--freeze` | 当日 git diff |

口径与遗留：E16 交付的是**"Bg 能否进 0.70–0.90 窗的双变量证据链"**，结论为**部分成功**——Bg 窗已突破（0.7313 T，E15 证否后首次真机 PASS），但 BEMF 151.14 V 仍超窗，五项判据整体 FAIL 如实留档。25 N·m 冻结基线未动；t=0.96 若转负载须重算电流（Bg 抬升使 Kt 变），标 assumption=待验证不进本轮 FEA。Bg 仍为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽。E17 接棒：第二极弧点 + 降匝双路径。

## 13. 当日追加优化（2026-12-09 17:11）— E17 降匝 cps 锁定 + 引用更正

不抢明日 E17 的 P0（唯一 `NEXT_P0` 仍为 E17，未改）；本轮只做不占 AEDT 预算的解析预筛与证据更正。

| 项 | 结果 | 证据 |
|---|---|---|
| 降匝 cps 反推 | 用仓库 `ipm_m2_check.turns_backcalc`（N_ph=16·cps）+ E16 真机 BEMF 151.1382 V，锁定 **cps=7 为窗内唯一整数解**：cps 6→113.35 V（低）、**cps 7→132.246 V（IN，±12.75 V 余量）**、cps 8→151.14 V（高）。Bg 与匝数无关，预计维持 0.7313 T，标 assumption=待验证 | `e17_cps_prescreen.py`、`projects/results/ipm8p48s/e17_cps_prescreen_2026-12-09.json` |
| 引用更正 | 12-09 E16 段原写"BEMF∝N 严格线性，12-04 I3 已证"属过度引用——I3 账本只证 cps=10 定源（BEMF 127.7440 V），**未做 cps 8→7 对照**。真实依据为仓库函数 + E16 真机反推；`DAILY_LESSONS.md`、`BACKLOG.md` E17 行、automation prompt 三处已同步更正 | 本文件 E17 行、`docs/DAILY_LESSONS.md` 12-09 段 |
| 能力沉淀 | 新增根目录 `e17_cps_prescreen.py` 与 `tests/test_e17_cps_prescreen.py`（6 passed），锁定唯一整数解、真机溯源、`assumption` 标注、引用更正四项断言 | 当日 git diff |

口径：本轮解析预筛不写 FEA 结论；cps 7 的 BEMF/Bg 必须由明日 E17 真机 CSV 重算后判据对照，失败留档、判据不改。冻结资产零改动、未 `--freeze`。

## 14. 当日产出（2026-12-10）— E17 核心双判据达成：Bg 0.7369 T + BEMF 139.55 V 同窗

| 项 | 结果 | 证据 |
|---|---|---|
| 解析预筛 | 真机三点 ratio 曲率复现 E16 实证：arc 0.90→0.74 降 17.78%，ratio 仅降 **7.474%**（线性预期 17.778% 的 42%）；arc=0.82 插值 ratio=215.01。cps 8→7 线性缩放 7/8，arc=0.82/cps=7 预测 BEMF **137.5874 V**（上限余量 7.41 V）、Bg 0.731330（下限余量 0.031 T）。7/15 组合可行。cps=7 是 arc=0.82 下窗内唯一整数解（cps 6=113.4 低、cps 8=157.2 高） | `e17_bemf_cps_prescreen.py`、`projects/results/ipm8p48s/e17_bemf_cps_prescreen_2026-12-10.json` |
| 真机 401 点 | t=0.96/arc=0.82/cps=7（相对 E16：arc 0.74→0.82 + cps 8→7）。M1 `VALIDATE_OK 31.1s`（PM 面积 28.0159 mm²，气隙环 98.2489/Band 6694.6598 逐位不变证定子侧零动）；M2 **ANALYZE_OK 1003.2s**，gap 181/tooth 46/yoke 91 点全导出，flux/tq 各 402 行 | `D:/ANSYS_Run/{spm_m1,spm_m2}_A_t096a082c7.log`、`csv_spm_m2_A_t096a082c7/` |
| 独立重算 | **Bg 0.736933 T PASS 0.70–0.90 窗**（解析 0.731330，误差 +0.766%；E16 为 0.731330，arc 增大略升 0.77% 证 Bg 对极弧不敏感）；**BEMF 139.5534 V PASS 118–145 窗**（解析 137.5874，误差 +1.429%；E16 151.1382→139.5534，−7.66% 降匝生效）；B_tooth 1.1519 / B_yoke 1.1775 PASS。齿槽 1.6639 N·m FAIL（E16 2.0485，本轮改善 18.8%，遗留项） | `projects/results/ipm8p48s/e17_t096a082c7_check_2026-12-10.json`，`e17_bemf_cps_diagnose.py --check` |
| 核心目标判定 | JSON 增 `e17_core_objective` 字段：Bg AND BEMF 双判据 **PASS**（E17 验收口径）；全项 5 判据 verdict=FAIL 仅因齿槽遗留，如实留档、判据未改 | 同上 JSON `e17_core_objective`（`bg_pass=true`/`bemf_pass=true`/`verdict=PASS`） |
| 截图 | 三面板 dpi180（极弧曲率 + BEMF 双判据 + Bg 与匝数解耦），真机落点星号/判据线/单位 V·T·mm 齐全 | `projects/results/figures/2026-12-10/e17_t096a082c7_401pt.png` |
| 能力沉淀 | 新增根目录 `e17_bemf_cps_diagnose.py`（五段）与 `tests/test_e17_bemf_cps.py`（13 passed）；曲率 ratio 模型替换 E16 被证否的 `BEMF∝arc` 线性模型；判据常量全引用 `ipm_m2_check.py` 未改；冻结资产零改动、未 `--freeze` | 当日 git diff |

口径与遗留：E17 交付的是**「Bg 与 BEMF 双判据首次同时满足」的证据链**——这是 25 N·m 设计点磁路侧的关键前置（此前 E15 单变量 Bg 未达、E16 Bg 达标但 BEMF 超窗）。降匝 cps 8→7 是 BEMF 回窗主因：arc=0.82 单独预测 BEMF≈157 V 仍超窗，配 cps=7 才落 139.55 V。25 N·m 冻结基线未动；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽，不与斜槽三片冻结基线直接比较；t=0.96 若转负载须重算电流（Bg 抬升使 Kt 变），标 assumption=待验证不进本轮 FEA。齿槽 1.6639 N·m FAIL 是 E16 遗留（非本轮引入、已改善），按纪律不改判据不删数据。E18 接棒（Bg 槽型轴单变量复核）。

## 15. 当日产出（2026-12-11）— E18 Bg 槽型轴复核：槽深对 Bg 近乎解耦

| 项 | 结果 | 证据 |
|---|---|---|
| 解析预筛 | Hs1/Hs2 各 ±10% 四点：一阶 Carter 对槽深/肩高 ΔBg=0（Bs0/g 不变）；二阶铁磁阻上界 Hs1 ±3.24% / Hs2 ±8.90%，只排序不定结论。机械可行性：Hs2+10%=18.15 使 yoke=10.35 < yoke_min=12.0 被拒；Hs2−10%=14.85（yoke=13.65）为唯一可行 Hs2 方向，线圈 wall=0.225 / fill=0.4781 均 PASS | `e18_slot_axis_prescreen_2026-12-11.json`；`e18_slot_axis_diagnose.py --prescreen` |
| 真机 401 点 | E17 黄金点 t=0.96/arc=0.82/cps=7 上**只改 Hs2 16.5→14.85**（转子 core_od 89.73 / PM 面积 28.0159 / Band 6694.6598 / 气隙环 98.2489 逐位不变证单变量纯净）。M1 `VALIDATE_OK 31.8s`；M2 **ANALYZE_OK 1003.9s**，gap 181 / tooth 46 / yoke 91 / flux+tq 各 402 行全导出 | `D:/ANSYS_Run/{spm_m1,spm_m2}_A_t096a082c7_hs1485.log`、`csv_spm_m2_A_t096a082c7_hs1485/` |
| 独立重算 | **Bg 0.737117 T PASS**（E17 0.736933，单变量敏感度仅 **+0.0249%**）；BEMF **139.6039 V PASS**；B_tooth **1.1521 T PASS ≤1.65**；B_yoke **1.1185 T PASS ≤1.45**（E17 1.1775，−5.0%，yoke 增厚生效）；齿槽 1.6678 N·m FAIL（E17 1.6639 遗留，非本轮引入） | `e18_hs1485_check_2026-12-11.json`，`e18_slot_axis_diagnose.py --check` |
| 核心目标判定 | JSON 增 `e18_core_objective` 字段：Bg ∈ 0.70–0.90 **AND** B_tooth ≤1.65 **AND** B_yoke ≤1.45 → **PASS**（E18 验收口径）；全项 6 判据 verdict=FAIL 仅因齿槽遗留，如实留档、判据未改 | 同上 JSON `e18_core_objective` |
| 解析证伪 | 二阶铁磁阻上界预测 Hs2−10% 使 Bg **+8.90%**，真机仅 **+0.0249%**（方向对、幅度严重高估）⇒ 上界模型不可用于定量外推；Bg 由气隙磁路主导，槽型轴（槽深/肩高）对 Bg 近乎解耦。Bs0/g 不变 ⇒ 一阶 Carter 预测 Δ=0 与真机一致 | 同上 JSON `sensitivity` 字段 |
| 截图 | 三面板 dpi180（四方向解析敏感度 + Bg 单变量真机落点 + 真机四量对照），判据线/单位齐全 | `projects/results/figures/2026-12-11/e18_slot_axis_401pt.png` |
| 能力沉淀 | 新增根目录 `e18_slot_axis_diagnose.py`（五段）与 `tests/test_e18_slot_axis.py`（8 passed）；机械可行性前置（yoke_min / coil wall / fill）先筛后跑，避免 1 次无效 FEA；判据全引用 `ipm_m2_check.py` 未改；冻结资产零改动、未 `--freeze` | 当日 git diff |

口径与遗留：E18 交付的是**「Bg 对槽深/肩高单变量敏感度」的证据链**——真机 +0.0249% 定量确认槽深轴近乎不影响 Bg（E15 只算过槽口 Bs0 的 Carter 上限，槽型轴此前从未单独量化），而 B_yoke −5.0% 证明槽深是**独立调节轭部磁密、不牺牲 Bg 的杠杆**。Hs2+10% 因 yoke<yoke_min 机械不可行，无法做对称差分，敏感度只给 −10% 单点（标 assumption=待验证）。Bs0/g 不变时一阶 Carter ΔBg=0 是几何事实，二阶铁磁阻代理的 +8.90% 被真机证伪，E19 重标定须显式声明槽型轴解耦、不再用铁磁阻代理外推。Hs2−10% 使线圈面积 20.726→16.352 mm²（−21.1%）、槽面积 −12.1%，本轮为空载磁路诊断、BEMF 由 cps=7 决定，铜耗不进判据，标 assumption=待验证。25 N·m 冻结基线未动；Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽，不与斜槽三片冻结基线直接比较。齿槽 1.6678 N·m FAIL 是 E16/E17 遗留（本轮 +0.24% 微升），按纪律不改判据不删数据。E19 接棒（Bg 解析模型重标定）。

## 16. 当日产出（2026-12-12）— E19 解析模型重标定：Bg 误差 3.97%→0.53%（零 AEDT）

| 项 | 结果 | 证据 |
|---|---|---|
| 标定数学 | Bg 凹饱和形状 `Br·t/(t+μr·g)` 固定，过原点最小二乘重标定单系数 K=Σ(raw·Bg)/Σ(raw²)：**K_old=1.067146（t=2.38 单点）→ K_new=1.031885（−3.304%）**。E16 的 BF_CORR=0.96186 保守修正被三点最小二乘取代，不再依赖单点 | `e19_bg_model_recalib.py::fit_k`；`e19_bg_model_recalib_2026-12-12.json` `model` 字段 |
| Bg 三点精度 | t=0.65/0.81/0.96 旧模型 **+3.965%/+3.172%/+3.251%**（全 >3%）→ 新 **+0.530%/−0.237%/−0.160%（max 0.530% < 1%）**，E19 验收目标达成 | 同上 JSON `calibration_points[].bg_{old,new}_err_pct`、`accuracy.bg_max_abs_err_{old,new}_pct` |
| BEMF 极弧系数 | ratio=BEMF/Bg 真机两点插值 R90=223.356435 / R74=206.662201，替换 E16 被证否的线性 `arc/0.90`。三点全模型误差 +0.439%/−0.146%/−0.160%；**E17 arc=0.82/cps=7 未参与拟合独立验证**：ratio −0.653%、BEMF −1.567%，均 <2% | 同上 JSON `hold_out` / `accuracy` |
| 槽型轴解耦 | 显式声明：Hs2 16.5→14.85 真机 Bg +0.0249%（E18）证伪二阶铁磁阻代理 +8.90%；`bg_model(t,k)` 签名只吃 t/k，不接受槽深/肩高变量 | 同上 JSON `slot_axis_decoupling`，`SLOT_AXIS_NOTE` 常量，护栏 test 钉死签名 |
| 口径偏离标注 | 验收原文「写进 spm_sizing_calc.py（非冻结）」与实测冲突：该文件在 guard 45 项冻结名单内。按红线不改冻结资产、不 `--freeze`，新系数落根目录非冻结模块 + 护栏测试；标 `assumption=待验证` 口径裁定，交周检 | 同上 JSON `scope_note`；`docs/DAILY_LESSONS.md` 12-12 段 |
| 门禁 | pytest **744 passed / 3 skipped**（735→744，+9，`--basetemp` 避开 safe-delete）、ruff `All checks passed!`、guard `FROZEN-ASSETS-OK`、9 项新护栏全过 | 当日命令输出 |
| 截图 | 三面板 dpi180（Bg 新旧对照 + 极弧 ratio 曲线 + 四点误差判据），Microsoft YaHei 实测可用、无缺字警告 | `projects/results/figures/2026-12-12/e19_bg_model_recalib_3panel.png` |

口径与遗留：本轮**纯解析、零 AEDT 算例**——三点/BEMF 真机值全部来自既有 401 点证据 JSON，未跑新求解、未用解析值填 FEA、未改判据、未删失败数据。Bg 真机仍为 t=0.02s 末时刻气隙弧 |B| 峰快照、单片无斜槽，不与斜槽三片冻结基线直接比较；25 N·m 冻结基线未动；t=0.96 的负载电流重算（Bg 抬升使 Kt 变）仍标 `assumption=待验证` 未做。齿槽 1.6639 N·m FAIL 是 E16/E17 遗留（E18 1.6678），不属 E19 验收范围，按纪律不改判据不删数据。§8 队列 E19 后取空，按协议第 7 条 §4 筛法提出 E20/E21/E22 三个可自主候选（齿槽闭合 / 负载电流重算 / 预筛链接入），E20 置 `NEXT_P0` 12-13 接棒。E20 的 `NEXT_P0` 为状态列唯一标记（说明文字提及不计入）。

## 17. 周检 ROI 重排（2026-12-13，一次性任务 f71f3b71）

- **CI-1 插入队列表格最前**（E20 之前），状态 `NEED-DECISION`——根因已定位（py3.10/3.11 生成物 `-0.000000` vs 磁盘 `0.000000` 的逐字漂移），但根治需授权解冻 `scripts/main.py` 或 pin CI 依赖，不可自主完成，故**不占唯一 `NEXT_P0`**。排位仅表 ROI：CI 未修是头号问题，优先于任何工程项。
- **唯一 `NEXT_P0` 仍为 E21**（状态列判定，12-13 E20 已 DONE 后接棒）。E21 负载电流重算不依赖 CI，可照常推进；但按 12-13 每日 prompt 约定，CI 仍红时可临时插队排查（插队理由已写入本段与 IPM 账本 CI-1）。
- 状态列核验：全表 `NEXT_P0` 唯一（E21）；说明文字中"E17→E18 接棒""E20 12-13 接棒"均为历史描述，按 12-12 约定不计入。符合同一条历史描述不得当作当前状态的纪律。
- 本周新增基线纠偏：任务书按 `a81040b` 写"齿槽 1.6639 唯一 NEXT_P0"已过时——实际开工 HEAD `94e6b7d`，E20 DONE（齿槽 0.5284 PASS，5 项全绿）。详见 `docs/WEEKLY_AUDIT_2026-12-13.md`。

## 18. 并行突破（2026-12-15）— E31 闭环自校准设计智能体（不占 NEXT_P0）

E27 后能力仍是开环：新真机证据要人工改系数，下一 FEA 靠人挑，E27 记录里还把
"模型新点 vs 实测旧点"混比成"arc 灵敏度低估"。E31 加一层**残差记忆**闭环，不改
E26 静态内核默认、不改判据、不放宽 `GUARD_*`、零 AEDT：

| 项 | 结果 | 证据 |
|---|---|---|
| 自校准 LOO | 6 个空载 401 点（baseline/E15/E16/E17/E20/E27；E18 槽型轴按 E19 排除）：四量 LOO 最大误差全降——Bg **0.920→0.687%**、BEMF **1.567→0.818%**、B_tooth **1.805→1.564%**、B_yoke **1.800→1.329%**；h=0.7 由 LOO 规则选（λ=0.25 先验收缩）；声明误差带未放宽 | `e31_closed_loop_2026-12-15.json::calibration`；`kernel_calibration.py --show` |
| E27 事前 OOS | 用**不含 E27** 的 5 点语料（其自选 h 也是 0.7）预测 E27：**Bg −0.099% / BEMF −0.193%**（静态 −0.770%/−1.317%）；B_tooth −0.121%、B_yoke −1.329% | 同上 `before_after.e27_out_of_sample` |
| 重新反解 | 同 E26 网格 3264：可行 **85→110**（全在置信域）；判决翻转 **28 点**（t=0.90 arc 0.78–0.88、t=0.91 arc 0.74–0.90）；robust Top-1 `t=0.96/arc=0.83`（margin **0.1118** vs E26 0.083），E21/E27 复现 in-sample+LOO 全 PASS | 同上 `design` |
| 主动选点 | P1 **判决翻转** `t=0.91/arc=0.83/cps7/skew0.75`（校准 PASS/静态 FAIL，margin 0.0213）——一次真机同时检验校准层与新可行域；P2 Top-1 `t=0.96/arc=0.83`；P3 覆盖点 `t=0.91/arc=0.74`；命令 `case e31_*`、**均待真机** | 同上 `acquisition`；`closed_loop.py --plan 3` |
| 闭环入库 | `kernel_calibration.py --ingest <证据JSON>` / `closed_loop.py --ingest` 把新空载 401 点证据写入 `e31_calibration_store.json`，残差/可行域/Top-1/选点自动更新；缺字段或非 A 方案槽型直接拒绝，重复设计不重复计权 | `tests/test_e31_closed_loop.py`（17 passed） |
| 复核更正 | E27 记录「内核低估 arc 灵敏度：预测 +0.821% vs 真机 +2.167%」为**混比**：静态内核自身 0.82→0.87 的 BEMF 变化 = 138.073/134.802−1 = **+2.426%**（高估斜率 0.26 pt），+0.821% 是 138.073/136.948−1（模型新点 vs 实测旧点）。需修的是系统水平偏差（E31 残差层）；E27 既有证据 JSON/原文不删不改，更正以 `docs/CLOSED_LOOP.md` §7 为准 | `docs/CLOSED_LOOP.md` §7 |
| 门禁 | 全量 `pytest` **841 passed / 3 skipped**（含 E31 17 与并发 E28 用例）、ruff 全过、guard `FROZEN-ASSETS-OK`；判据/声明带/冻结资产零改动 | 当日命令输出 |

口径边界：P1/P2/P3 当前**均未跑真机 401 点**，110 个可行设计只是校准后的预筛结论；
校准层只修系统偏差，只用空载磁路证据，不给 η/热/结构结论；E31 不改 E26 静态内核
默认、不 `--freeze`、不删失败数据。详细文档见 `docs/CLOSED_LOOP.md`。
