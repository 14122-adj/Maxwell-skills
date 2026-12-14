# 给 MiniMax 3.1 Flash 的任务书（可直接转发）

> 用途：让 MiniMax 在本仓库做**独立复核**，输出判断与证据，**不修改任何文件、不提交、不 push**。
> 我（WorkBuddy）负责据其结论决定是否执行修复。两人不同时改代码。
> 生成日期：2026-12-13 22:35

---

## 背景（先读，别急着动手）

工作目录：`D:\桌面\ANSYS MaxWell_skill`（Windows，Git Bash 可用）
仓库：`git@github.com:14122-adj/Maxwell-skills.git`，当前分支 `main` @ `eafe949`，`HEAD == origin/main`

这是一个 Maxwell 电机建模 skill 项目。CI（GitHub Actions）从 2026-12-09 起连续失败，
到 12-13 仍未全绿。我（另一个 AI）已做过一轮根因定位，结论在：
`docs/WEEKLY_AUDIT_2026-12-13.md` 的「① CI 连续红」与「新突破」节。

**本次任务不是让你修 CI，是让你独立复核我的结论是否站得住。**
不要假设我是对的。找到反例就明确说"结论错误"。

---

## 我的结论（待你复核，不要照抄）

1. CI 16 个 job 中 5 failure + 1 cancelled + 9 success + 1 skipped；
   失败全部在 `Run pytest with coverage`，py3.10 三平台 + py3.11 两个挂，py3.12/3.13 全绿。
2. 本地 py3.11 隔离 venv 复现：`6 failed, 746 passed, 3 skipped`。
3. 6 个失败同一根因：`gen_maxwell_model.check()` 逐字比对生成物与磁盘冻结基线时，
   `coil_pts` 的一个零坐标在 py3.10/3.11 下格式化成 `-0.000000`，
   基线里是 `0.000000`（差 1 个字符，`-0.0 == 0.0` 数值等价）。
4. 触发源：`scripts/main.py:418` 的 `"(%.6f, %.6f)" % (x, y)`，
   上游 `shrink_toward_centroid` 产出负符号位零。
5. 真正差异来自依赖版本漂移：py3.10/3.11 装 numpy 2.4.6 / matplotlib 3.11.2，
   py3.12/3.13 解析到不同组合，符号位不同。
6. 修复路径：
   - **方案 A（根治）**：在 `scripts/main.py:418` 对近零坐标规范化（`abs(x) < 5e-7 → 0.0`）。
     但该文件在 guard 冻结白名单（45 文件）内，擅改违反项目红线。
   - **方案 B（测试侧放宽）**：比对前归一 `-0.000000`。被否——会弱化"生成物逐字等于模板"护栏。
   - 当前状态：**未执行任何修复，等用户授权**。

---

## 你的任务（4 步，只读）

### Step 1 — 验证失败范围

用 GitHub API（不需要 admin）：
```
https://api.github.com/repos/14122-adj/Maxwell-skills/actions/runs/48961523700/jobs
```
列出每个 job 的 `name` / `conclusion`。核对是否真是 5 failure / 1 cancelled / 9 success / 1 skipped。
若有出入，明确指出。

### Step 2 — 本地复现（关键）

环境已备好，别重装、别改全局：
```
D:/ANSYS_Run/ci_py8_venv/Scripts/python.exe    # pytest 8.4.2，模拟 CI 依赖
~/.workbuddy/binaries/python/envs/default/Scripts/python.exe   # 主环境，pytest 9.x
```
在仓库根目录跑（**只读命令**，不要写文件）：
```
python -m pytest tests/test_gen_maxwell_model.py tests/test_conductors_knob.py tests/test_load_winding.py tests/test_mesh_scale_knob.py tests/test_rotor_init_deg.py tests/test_time_step_knob.py -q
```
核对：是否 6 failed？失败 diff 是否真的只是 `0.000000` ↔ `-0.000000`？
**给出你看到的 diff 原文片段**（至少 2 条）。

### Step 3 — 独立判断根因链

读这些位置（只读）：
- `scripts/main.py:410-425`（生成坐标的格式化）
- `projects/IPM_8p48s/slot_profile.py` 的 `shrink_toward_centroid`
- `docs/WEEKLY_AUDIT_2026-12-13.md` §① 与「新突破」
- `skills/motorcad_bridge/guard_baseline.json`（冻结白名单，确认 `scripts/main.py` 是否真在里面）

回答三个问题：
1. `scripts/main.py` 确实在 guard 白名单吗？给出 JSON 中的键名与哈希前 12 位。
2. 负零是来自 `%.6f` 格式化，还是上游几何计算本身产出 `-0.0`？如何用一条只读命令区分？
3. 方案 A（规范化近零）与方案 C（pin 依赖版本）哪个更根本？各自的代价是什么？
   **不许建议"放宽测试比对"**——那会掩盖真漂移，项目红线。

### Step 4 — 输出报告（唯一允许写的文件）

写入：`docs/CI_INDEPENDENT_REVIEW.md`（新文件，不要改任何已有文件）

固定结构：
```
## 结论
<三选一：支持我的结论 / 部分支持（列出哪几条错） / 反例推翻>

## 证据
- GitHub job 分布：<你实测的数字>
- 本地复现：<命令 + 6 条 FAILED 名 + 至少 2 条 diff 原文>
- 冻结白名单：<scripts/main.py 是否在列 + 哈希前12位>

## 三问回答
1. ...
2. ...
3. ...

## 建议的最小修复方案
<给出你推荐方案 + 影响的文件清单 + 需要哪些授权>
<不要执行，不要 git add/commit/push>
```

---

## 硬边界（违反即任务失败）

| 禁止 | 说明 |
|---|---|
| ❌ 修改任何已有文件 | 唯一可写：`docs/CI_INDEPENDENT_REVIEW.md` |
| ❌ `git add` / `commit` / `push` | 提交由我决定 |
| ❌ `git reset` / `push --force` / 删分支 | 破坏性操作 |
| ❌ 解冻 guard / 改判据 / 改 `.github/workflows/ci.yml` | 需用户授权 |
| ❌ 碰 license 文件、根目录 `100`、Motor-CAD | 敏感红线 |
| ❌ 启动 AEDT / 跑 401 点 FEA | 单实例，本任务是纯静态诊断 |
| ❌ 用"应该""大概"下结论 | 每条判断必须附命令输出或文件行号 |

## 验收标准（我会逐条核对）

1. `docs/CI_INDEPENDENT_REVIEW.md` 存在且四节齐全
2. job 分布数字与 API 实测一致
3. 至少 2 条 `-0.000000` diff 原文，来自真实运行不是编造
4. 三问都有明确答案，第 2 问给出可执行的只读区分命令
5. 没有修改任何已有文件（`git status --short` 除新报告外应只有 `projects/results/fea/skew_slice_check.json` 的换行符残留）
6. 结论明确（支持/部分支持/推翻），不含"可能也许大概"

## 回复格式

```
做了什么 / 关键证据 / 结论（支持|部分支持|推翻） / 遗留风险
未 push（本任务禁止提交）
```
