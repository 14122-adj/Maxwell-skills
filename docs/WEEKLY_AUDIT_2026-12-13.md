# 周检 2026-12-13（覆盖 12-08 ~ 12-13）

> 一次性周检任务 `f71f3b71`，2026-12-13 16:56 触发。周检本体 `386a03a5`（PAUSED，周一 00:40）未动。
> 口径：结论先行、证据留痕、不写"CI 已修复"、不碰判据与冻结资产。

---

## CI 状态（列在最前）

| 项 | 值 |
|---|---|
| 最新 run | `49092317474`（本次周检 commit `22684c1`）— **queued / pending**（推送后触发，尚未开跑） |
| 前一 run | `49089721320`（`94e6b7d`，E20）— 初查 in_progress，**周检结束前转为 failure**（CI 连红再增一例） |
| 上一完整 run | `48961523700`（`a81040b`，12-12）— **failure**（5 failure 明细见下） |
| 本周失败序列 | 12-09 `48313211147`、12-10 `48468530586`、12-11 `48721711887`、12-12 `48961523700`、12-13 `49089721320` 连续 failure；**尚未全绿** |
| 头号结论 | **CI 未修复**。根因已定位到 Python 版本相关的浮点负零格式化差异，但根治点在 guard 冻结资产内，按红线不擅自改；测试侧规范化会掩盖真漂移，不采用 |

### ① CI 连续红 — 详见"新突破"节的根因诊断

- 用 GitHub API `/actions/runs/48961523700/jobs` 列出 16 个 job：
  - **failure（5）**：`Test (macos-latest · py3.10)`、`Test (ubuntu-latest · py3.10)`、`Test (windows-latest · py3.10)`、`Test (ubuntu-latest · py3.11)`、`Test (macos-latest · py3.11)`
  - **cancelled（1）**：`Test (windows-latest · py3.11)`
  - **success（9）**：build / lint / mypy / py3.12×3（ubuntu/macos/windows）/ py3.13×3（ubuntu/macos/windows）；**skipped（1）**：smoke（依赖 test 未绿）。合计 16。
  - 失败步骤统一是 `Run pytest with coverage`；annotations 仅 `Process completed with exit code 1`，日志正文需 repo admin 权限下载（API 403），未取到 CI 原始 traceback。
- 本地用 py3.11 隔离 venv（pytest 8.4.2，与 CI dev 依赖一致）复现：`6 failed, 746 passed, 3 skipped`，与任务描述的"第二类 Python 版本问题"吻合。
- **根因（已定位，逐行 diff 实证）**：6 个失败全指向同一处 —— `gen_maxwell_model.check()` 逐字比对生成物与磁盘冻结基线时，`coil_pts` 列表中一个几何零坐标在 py3.10/3.11 下格式化为 `-0.000000`，而磁盘基线是 `0.000000`。差异仅 1 个字符（`0.000000` ↔ `-0.000000`），出现在 `projects/25Nm_PMSM/maxwell_model/geometry.py:188` 与 `build_25Nm_SPMSM.py:331`，涉及测试：`test_conductors_knob` / `test_gen_maxwell_model` / `test_load_winding` / `test_mesh_scale_knob` / `test_rotor_init_deg` / `test_time_step_knob`。
  - 数值等价（`-0.0 == 0.0`），非几何错误，但 `check()` 用的是字符串逐字相等，故红灯。
  - 触发源在 `scripts/main.py:418`：`"(%.6f, %.6f)" % (x, y)` —— 当上游 `shrink_toward_centroid` 产出符号位为负的零时，`%.6f` 原样输出 `-0.000000`。该行为与 Python 版本无关（3.11/3.12/3.13/3.14 实测一致），真正差异来自 py3.10/3.11 环境下依赖链（numpy 2.4.6，见下）在该几何点的浮点符号位与生成基线时不同。
  - **为何 py3.12/3.13 全绿**：CI 各版本独立解析依赖，py3.10/3.11 装 numpy 2.4.6 / matplotlib 3.11.2 等版本组合，坐标符号位为负；py3.12/3.13 解析到不同版本组合，符号位为正。根因本质是**依赖版本漂移导致生成物逐字比对不稳定**，非纯解释器版本问题。
- **修复路径与红线判断（未执行，等授权）**：
  - 方案 A（根治）：在 `scripts/main.py:418` 对近零坐标做规范化（`abs(x) < 5e-7 → 0.0`）。**该文件在 guard 45 项冻结白名单内**，违反"不碰冻结资产"红线，不擅自做。
  - 方案 B（测试侧放宽）：在 `gen_maxwell_model.check()` 或 6 个测试里把 `-0.000000` 归一为 `0.000000` 再比对。会弱化"生成物逐字等于模板"这条护栏，与 12-09 `58db9e7` 确立的"不许借 skip/放宽掩盖真偏差"纪律冲突，不采用。
  - 下一步（需授权）：请大哥确认是否解冻 `scripts/main.py` 做方案 A（一次改动 + 重生成 2 个冻结基线 + guard 哈希同步 + 重跑全矩阵）；或授权锁定 CI 依赖版本（`requirements-ci.txt` pin numpy/matplotlib）后重生成基线。二者都需明确授权才动。
  - 若需进一步证据：请贴 CI job `150591610782`（ubuntu py3.10）的 `Run pytest with coverage` 日志中 6 条 `FAILED` 行——本地复现已给出等价列表，可交叉确认 CI 与本地同源。

---

## 环境核对（开工四项）

| 检查 | 结果 | 备注 |
|---|---|---|
| `git status --short` | 1 处修改：`M projects/results/fea/skew_slice_check.json` | CRLF 行尾差异，内容无差异；历史纪律：不动、不 add |
| `python -m pytest tests/ -q` | **752 passed / 3 skipped**（rc=0） | 用 `--basetemp` 新目录 + 忽略 `PytestUnraisableExceptionWarning` 避开沙箱 safe-delete 拦截；基线 744→752（E20 +8）一致 |
| `python -m ruff check .` | `All checks passed!` | 系统 `python -m ruff` 无模块；用 `/d/python/Scripts/ruff check .` 等价执行 |
| `python -m skills.motorcad_bridge.guard` | `FROZEN-ASSETS-OK` | guard 白名单 45 文件未改，未 `--freeze` |

- 分支 `main`，开工 HEAD `94e6b7d` = `origin/main`，tag `v1.1_fullloss` 在。
- **基线纠偏**：任务书写基线 `a81040b`，实际开工 HEAD 已是 `94e6b7d`（E20 于 12-13 完成并 push）。E20 齿槽已闭合，详见③。

---

## 一、每日问题汇总

| 日期 | 当日 P0（commit） | 暴露的问题 | 周检判定 |
|---|---|---|---|
| 12-08 | E15 G4 Bg 单变量（`05984f0`） | 单变量 t 路线证否（0.6040→0.6785 T 仍未达 0.70）；pytest 默认 basetemp 触发沙箱清理拦截 | 结论诚实，FAIL 留档；环境坑已在经验固化 |
| 12-09 | E16 Bg 双变量（`55981e9`）+ 17:11 cps 预筛（`db4d6f4`）+ CI fix（`58db9e7`） | BEMF 151.14 V 超窗；`BEMF∝Bg×极弧` 线性模型失效；过度引用 I3；CI 6 个 TEMP-CSV 依赖测试误 FAIL | 三处已修正；CI fix 只解决第一类问题，第二类未解（本次证实） |
| 12-10 | E17 双判据（`b57df73`） | 齿槽 1.6639 N·m 遗留导致全项 verdict=FAIL；`e17_core_objective` 子字段区分核心达成 | 处理正确：核心双判据 PASS、失败留档、不改判据 |
| 12-11 | E18 槽型轴（`7c51fbe`） | 铁磁阻代理预测 +8.90% 与真机 +0.0249% 差 357×；Hs2+10% 机械不可行 | 证伪结论写入经验与 JSON `sensitivity`，护栏知识落地 |
| 12-12 | E19 解析重标定（`a81040b`） | 验收原文要求写进 `spm_sizing_calc.py`，但该文件是 guard 冻结；口径冲突 | 按红线落非冻结模块 + `scope_note` 标 assumption，未解冻。正确 |
| 12-13 | E20 齿槽闭合（`94e6b7d`） | CSV 平均函数科学计数表头误判（已 dry-run 复现修）；验收模板电流相位补偿口径不适用空载 | 5 项全 PASS；口径自主裁定写 `phase_note`。正确 |

**连续性问题**：CI 连续 5 次 failure 未被每日完成判据捕获——每日 prompt 缺 CI 核验行。12-13 已修 prompt（新增 `CI 状态：<run id> ...` 行 + 【CI 核验纪律】4 条），本次周检是修复后的首次实战核验。

---

## 二、新突破（E16–E19 逐项核对 + E20 收尾）

### ② 工程收获逐项核对

| 项 | 证据 JSON / 图 | 401 点实证 | 判据未改 | 失败留档 | 图带单位 | 判定 |
|---|---|---|---|---|---|---|
| E16（`55981e9`） | `g4_bg_dual_{prescreen,t096a074_check}_2026-12-09.json`；`figures/2026-12-09/g4_bg_dual_t096a074_401pt.png` | ✅ `tq_noload.csv` 402 行 | ✅ | ✅ BEMF 151.14 FAIL、齿槽 2.0485 FAIL | ✅ V / T / mm / deg | 通过 |
| E17（`b57df73`） | `e17_{bemf_cps_prescreen,t096a082c7_check}_2026-12-10.json`；`figures/2026-12-10/e17_t096a082c7_401pt.png` | ✅ 402 行 | ✅ | ✅ 齿槽 1.6639 FAIL | ✅ V / T / 无量纲比 | 通过 |
| E18（`7c51fbe`） | `e18_{slot_axis_prescreen,hs1485_check}_2026-12-11.json`；`figures/2026-12-11/e18_slot_axis_401pt.png` | ✅ 402 行 | ✅ | ✅ 齿槽 1.6678 FAIL | ✅ % / T | 通过 |
| E19（`a81040b`） | `e19_bg_model_recalib_2026-12-12.json`；`figures/2026-12-12/e19_bg_model_recalib_3panel.png` | ✅ 三点真机值全部来自既有 401 点 CSV/JSON（本轮零 AEDT） | ✅ | ✅ 无新 FAIL；旧 FAIL 保留 | ✅ T / % / V | 通过 |
| E20（`94e6b7d`） | `e20_{cogging_skew_prescreen,cogging_skew}_2026-12-13.json`；`figures/2026-12-13/e20_cogging_skew_401pt.png` | ✅ 3 片 + avg 各 402 行 | ✅ | ✅ 5 项全 PASS（首次） | ✅（图核验在 12-13 当日完成） | 通过 |

**确认数据**：
- E16：Bg 0.603967→**0.731330 T PASS**（t=0.96/arc=0.74）；BEMF 151.1382 FAIL 留档。
- E17：t=0.96/arc=0.82/cps=7，Bg **0.736933 T** + BEMF **139.5534 V** 双 PASS；齿槽 1.6639 FAIL。
- E18：Hs2 −10% 单变量，Bg 仅 +0.0249%，**证伪铁磁阻代理**（预测 +8.90%，高估 357×）。
- E19：K 1.067146→**1.031885**，Bg 误差 3.97%→**0.53%**；BEMF 极弧线性→真机 ratio 曲率。
- E20（收尾）：斜槽 0.75 三片 ×401 点，齿槽 **1.6639→0.5284 N·m（−68.2%）PASS**，5 项判据首次全绿。

**轻微缺陷（不阻断）**：
1. E20 JSON `csv_rows` 字段 8 个值全为 `0`（带引号科学计数表头误判所致），与 CSV 实存 402 行不符——机器读者可能误判缺数据。建议 E21 顺手修标注（不改判据、只改诊断脚本输出）。
2. 图文件在 `figures/2026-12-{09..12}/` 均为单张存在；本次抽查 E16/E17/E18/E19 四张，坐标轴与单位齐全（见上表）。

### ③ 唯一遗留 FAIL 核查（任务书口径已过时，须纠偏）

- 任务书写"齿槽 1.6639 N·m 是 E20 唯一 `NEXT_P0`"——**以 `a81040b` 为基线成立，但已过时**。
- 实际：E20 已于 12-13 完成（`94e6b7d`），齿槽降到 **0.5284 N·m PASS**，5 项判据全绿。状态列唯一 `NEXT_P0` 现为 **E21**（12-14 接棒，t=0.96 负载电流重算），非 E20。
- "E17→E18 接棒"确为 `BACKLOG.md` §9 说明文字中的历史描述，按 12-12 约定不计入 `NEXT_P0` 唯一性判定，未引用为当前状态。正确。
- 明日任务按更新后的锚点：E21（负载电流重算），**但 CI 未修，按本周 ROI 重排应优先排查 CI（见 BACKLOG 变更）**。

### ④ 口径债（禁止写成"已确认达标"）

- η **94.9265%** 仍是**上界**：`P_pm` NOT_MEASURED / `P_stray` NOT_MODELLED，距 93.8% 目标余量约 41 W 额外损耗。本周所有文档均表述为"上界 / PASS_TARGET"，未越界。
- t=0.96 负载电流重算未做：Kt 随 Bg 变，E17/E20 黄金点仍用旧 Imax，全部标 `assumption=待验证`。E21 接棒仍未动。
- 结论：**未发现把上界写成"已确认达标"的违规**。

### ⑤ 反自演抽查

- E18 357× 证伪：已正确写入 `DAILY_LESSONS.md:371/390` 与 E18 JSON `sensitivity`，作为"解析代理不得定量外推"护栏。✅
- E19 独立验证点：E17 点未参与拟合、ratio −0.653% / BEMF −1.567% 均 <2%，写入 `DAILY_LESSONS.md:394/399` 与 JSON `hold_out`。✅
- 三点真机值实读：t=0.65 标 `source=embedded`、t=0.81/0.96 走既有 JSON，`no_fea=True`，无解析值冒充 FEA。✅
- 结论：反自演纪律本周无违规。

### ⑥ 推送透明度（12-04 硬规则）

- 检查对象：12-09 / 12-10 / 12-11 / 12-12 每日最终回复是否含"已 push 到 <分支>"行。
- 当前可访问证据：`conversation_search` 对这四天返回 0 条（历史回复文本不可检索）；automation memory（`74244a4a`）四天均记"已 push"、HEAD==origin/main 一致，git 提交链连续（59…、b57df73、7c51fbe、a81040b 均在 main）。
- 判定：**git 层面每日确有 push，可证**；**回复文本层的 push 行无法从当前证据直接验证**，记为"待人工抽查"缺陷，不记为硬违规（有 push 实证背书）。CI 行是 12-13 新增，本周不追溯——符合任务要求。

### ⑦ 经验连续性

- `docs/DAILY_LESSONS.md` 12-08 / 09 / 10 / 11 / 12 / 13 六天标题齐全（line 281/305/331/356/381/405）。✅
- 12-13 条目本次追加周检经验（CI 监控盲区 + 周检触发方式），见该文件 12-13 段"追加：周检"小节。✅

---

## 三、对 skill 的改进

1. **CI 核验进入每日完成判据**（12-13 已落 prompt）：新增 `CI 状态：<run id> <success/failure/pending>` 行 + 【CI 核验纪律】4 条。本次周检是该纪律首次实战，确认能抓出连续红。
2. **CI 依赖版本漂移被识别为独立故障类**：与 12-09 的 TEMP-CSV 缺失并列，成为第二类 CI 根因。修复方案（解冻生成脚本 / pin CI 依赖）待授权。
3. **生成物逐字比对的脆弱性**：`%.6f` 对负零符号位敏感，跨平台/跨依赖版本会产生 1 字符漂移。这是一条新的护栏知识，写入经验与账本 top3。
4. **BACKLOG 按 ROI 重排**：CI 项插到 E21 之前，标 `NEED-DECISION`（需授权解冻，无法自主完成），E21 保持唯一 `NEXT_P0`（CI 阻塞期间不启动需改冻结资产的修复，E21 负载电流重算不依赖 CI，可照常推进）。
5. **E20 JSON `csv_rows=0` 标注缺陷**：诊断脚本的表头判定误把科学计数行当表头，建议 E21 顺手修（只改输出，不改判据）。

---

## 清理与提交

- 清理报告：`docs/CLEANUP_REPORT_2026-12-13.md`。本轮只清工作区缓存类 TEMP，D:/ANSYS_Run 下的工程/CSV 一律不删（无 ansysedt 进程也保留——CSV 是 E16–E20 证据源，删了破坏可复现性）。
- 提交：只 add KEEP（本报告 / `weekly_audit.json` / `DAILY_LESSONS.md` / `CLEANUP_REPORT` / `PROBLEM_LEDGER.md` / `BACKLOG.md`），不 add CRLF 项、不 `-A`。
- 核验：`HEAD == origin/main`。

---

## 遗留风险

1. **CI 未全绿**：本次周检 commit 的 run `49092317474` 仍 queued；E20 run `49089721320` 已确认 failure，连红序列延至 5 个完整 run；根治需授权解冻冻结资产或 pin 依赖。
2. **CI 原始日志未取到**：API 403（需 admin），根因依赖本地 py3.11 复现 + 行级 diff，非 CI 原始 traceback 逐字。
3. **推送透明度文本层未验证**：历史回复不可检索，仅 git push 实证。
4. **η 口径债、负载电流重算**仍未闭环（E21 接棒）。
