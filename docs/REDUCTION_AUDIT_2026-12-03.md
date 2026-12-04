# 代码减量验收报告 — `reduce/loc-half`

> 验收日期：2026-12-03 08:30（M1/M2 修复与复跑：11:58）
> 被验分支：`reduce/loc-half` @ `4a0097c`（验收基线）→ 现 `7502c71`（含 M1/M2 修复）
> 基线：`main` @ `9159200`
> 验收方式：纯静态核查 + 本地全量测试；未启动 AEDT、未启动求解。08:30 轮次未改任何代码，11:58 轮次仅修 M1/M2。

---

## 0. 判定

**需修复后合入。** 减量本身（49 个文件零 import 依赖、657/3 全绿、guard 自洽）经得起复核；但分支携带 4 项必须修复的交付缺陷——**SKILL.md 仍在宣传已删除的能力**、**5 个文件以 CRLF 提交**、**版本号三处不一致**、**README/API 文档仍把已删模块列为公共 API**。这些不影响 `pytest`，但会影响 skill 被 AI 调用时的行为，属于"把幽灵模块从代码里删掉、却在契约里留住"的问题。

最小修复清单见 §7。**08:30 判定时未执行任何修复**；M1/M2 于 11:58 按用户指令修复（提交 `7502c71`），执行记录见 §7.1。

### 修复进展（2026-12-03 11:58 更新）

| 项 | 状态 | 落地提交 |
|---|---|---|
| M1 SKILL.md 能力声明 | ✅ 已修 | `7502c71` |
| M2 行尾归一 + `.gitattributes` | ✅ 已修 | `7502c71` |
| M3 版本三处不一致 | ⬜ 待办 | — |
| M4 README / API 文档 | ⬜ 待办 | — |

M1/M2 修复后复跑：`pytest` 657 passed / 3 skipped、`ruff` All checks passed、guard `FROZEN-ASSETS-OK`；`HEAD` 中 CRLF 文本文件数 = **0**。M2 的实测证据见 §7 备注。

---

## 1. 逐项核查表

| # | 疑点 | 证据 | 结论 |
|---|---|---|---|
| ① | 测试函数 284→282，3 个防回归护栏被删 | 见 §2 | **护栏删除合理，但能力边界未在文档中如实收缩** |
| ② | `gui_script_backend.py` 删除与交接书矛盾 | 见 §3 | **矛盾成立：`/RUN_SCRIPT` 从未有任何代码实现**，交接书"已打通"是手工验证 |
| ③ | 版本 4.5.0→5.0.0 | 见 §4 | **5.0.0 在 SemVer 上站得住，但三处版本声明不一致，必须先同步** |
| ④ | 49 个删除文件分类与归档 | 见 §5 | **分类与报告一致（10/22/6/4/6/1），48 个是 R100 真改名入 archive，49 个是硬删除无归档副本** |
| ⑤ | `test_template_vs_manual.py` +129 行性质 | 见 §6.1 | **改写而非新增：删 1 个测试、加 2 个、内联 6 个被测函数** |
| ⑥ | `guard_baseline.json` 下限 40 | 见 §6.2 | **合理。73→43 条全部对应已删/已移文件，剩余 43 条哈希全对，无活文件失守** |
| ⑦ | 减量后测试是否全绿 | 见 §6.3 | **657 passed / 3 skipped，与基线完全一致；ruff 绿；guard FROZEN-ASSETS-OK** |

---

## 2. 疑点①：3 个护栏被删

### 2.1 事实

`tests/test_motor_config.py` 的 3 个模块级函数被删（185 行 → 118 行），类内 11 个测试原样保留：

- `test_ipm_spoke_raises_not_implemented`
- `test_ipm_spoke_not_silently_aliased`
- `test_spm_magnetization_alternates_n_s`

### 2.2 测试函数数量按提交追溯

| 提交 | 模块级 `def test_` | 说明 |
|---|---:|---|
| `9159200` (main) | 284 | 基线 |
| `dece205` (减量) | 284 | 净 0：−3 护栏、+1 tvm |
| `87d747f` (配套清理) | 282 | 护栏在此移除 |
| `4a0097c` (E8 三态化) | 284 | +2 E8 测试 |

⇒ **相对 main 净变化为 0**。所谓"284→282"是 `87d747f` 的中间态，被随后的 E8 提交补回。报告里"655 测试零损失"的数字来源是 `pytest` 收集数（657 = 657），不是函数数。

### 2.3 护栏有无守护对象

```
$ grep -rn "PMBuilder\|build_single_pm\|set_magnetization_direction" --include="*.py" .
（空）
$ python .audit_imports.py
deleted py modules: 49
live py files: 207
IMPORT_HITS: NONE
```

`scripts/pm_builder.py` 整体删除，**全仓 207 个活 `.py` 文件中零 import、零符号引用**。三个护栏的被测对象完全消失。

**结论：删除合理，不属于"护栏缺失"。** 但按验收要求必须写明能力边界收缩，见 §8。

### 2.4 遗留的一处不一致（非阻塞）

`scripts/motor_config.py:33` 仍定义 `PMTopology.IPM_SPOKE`，`scripts/param_validator.py:471` 仍把 `"IPM_Spoke"` 列为合法值。护栏删掉之后，**没有任何一层再对"选了 IPM_Spoke 但没有生成器"这件事报错**——不是静默退化，是静默的无能力。原护栏至少还会在调用时抛 `NotImplementedError`。

---

## 3. 疑点②：`gui_script_backend.py` 与交接书矛盾（最高优先级）

### 3.1 删除前的完整能力（读 `git show main:...gui_script_backend.py`，408 行）

| 环节 | 实现 | 证据 |
|---|---|---|
| 启动 | `subprocess.Popen([self.exe, f"/PORT={self.port}"])` | L217–220 |
| 定位窗口 | `EnumWindows` 找 `class=TMainForm` 且标题含 `Motor-CAD` | L262–290 |
| 定位按钮 | `EnumChildWindows` 找 `class=TBitBtn` 且 `text=="Run"` | L293–311 |
| 灌脚本 | 剪贴板 + `SendMessage(editor, WM_SETTEXT)` 打到 `TAdvMemo` 编辑器 | L313–360 |
| 触发 | `PostMessage(run_hwnd, 0x00F5 /*BM_CLICK*/)` | L366 |
| 取结果 | 轮询脚本自写的 JSON，超时 1800 s | L385–408 |
| `.aedt` 导出 | 直接 `raise BackendUnavailable`（未验证） | L200–205 |

**该 backend 全程没有出现过 `/SCRIPT_FILE`、`/RUN_SCRIPT`、`/NO_GUI`、`/CLOSE` 四个参数中的任何一个。**

### 3.2 `/RUN_SCRIPT` 是否有过代码实现

```
$ grep -rn "RUN_SCRIPT" --include="*.py" .
skills/motorcad_bridge/backends/__init__.py:41:  # 实验性未验证（/RUN_SCRIPT 能载入脚本但 Run 点击未跑通），
$ git log --all --oneline -S "RUN_SCRIPT" -- '*.py'
87d747f refactor(reduce): ...   ← 这一条是"新增注释"，不是"新增实现"
```

⇒ **`/RUN_SCRIPT` 从未被任何 Python 代码封装过。** 全仓命中只有 3 处 markdown（`HANDOVER.md:48,49`、`REDUCTION_REPORT.md:30`）和 1 处注释。

### 3.3 交接书与减量报告的表述冲突

- `HANDOVER.md:48`：「✅ 无头批处理已打通：`Motor-CAD_2025_2_1.exe /RUN_SCRIPT /SCRIPT_FILE=<py> /NO_GUI /CLOSE`」
- `REDUCTION_REPORT.md:30`：「/RUN_SCRIPT 能载入但 Run 未跑通」

两句都指同一条**手工命令行**验证，差别只在"跑没跑完求解"。二者都不构成代码能力。

### 3.4 结论（能力边界变化条目）

**减量前**：存在一个 GUI 自动化兜底通道，能把脚本灌进 Motor-CAD 编辑器并模拟点击 Run；`auto` 降级链为 `pymotorcad → gui-script → mock`。该通道**从未端到端验证成功**（`health()` 可能返回 True，但 `run_magnetic()` 会卡在等 JSON 直到 1800 s 超时）。

**减量后**：`auto` 降级链为 `pymotorcad → mock`。CLI `--backend` 的 `gui-script` 选项同步移除（`workflow_manager.py:509`）。

**没有丢失任何"已验证可用"的能力**——丢掉的是一个未验证的兜底路径。但必须诚实记录：**当前代码层面不存在任何无头驱动 Motor-CAD 的通道**；`HANDOVER.md:48` 描述的无头命令只能在命令行手工执行，仓库里没有对应实现，也没有一条测试/脚本把它固化。若后续要做无头批处理，需要新写封装，不是"恢复某个 backend"就能拿回来。

---

## 4. 疑点③：版本号 4.5.0 → 5.0.0

### 4.1 现状（三处不一致）

| 位置 | 声明 | 状态 |
|---|---|---|
| `pyproject.toml:7` | `5.0.0` | ✅ 已改 |
| `scripts/__init__.py:28` | `5.0.0` | ✅ 已改 |
| `SKILL_zh.md`（9 处） | `v4.5.0` | ❌ 未同步 |
| `docs/api/scripts.md` 版本块 | `'4.4.0'` | ❌ 未同步（比 4.5.0 更旧） |
| `CHANGELOG.md` | 最后条目 `4.5.0` | ❌ 无 5.0.0 条目 |

`SKILL_zh.md:10` 自己写着「修改任一处须同步另一处」——这条自定契约被打破了。`SKILL.md`（英文主版）全文**不含任何版本号字符串**（`grep -c "4\.5\|5\.0" SKILL.md` = 0），所以"SKILL.md 与 pyproject 一致"这个检查项无从谈起，真正该对齐的是 `SKILL_zh.md`。

### 4.2 该不该跳 5.0.0

| 视角 | 判断 |
|---|---|
| 有没有破坏性变更 | **有。** `scripts/` 下 5 个模块整体消失，`docs/api/scripts.md:26–31` 明确把它们列为公共 API，其中 `mdao_orchestrator` 还标注 `public`。任何 `from scripts.pm_builder import PMBuilder` 的外部代码直接 `ModuleNotFoundError`。按 SemVer 属 major。 |
| 有没有对外消费者 | 未知。这是个人 skill 仓库，若确认无外部 import，4.6.0 也成立。 |

**建议：保留 5.0.0，但必须补 `CHANGELOG.md` 的 5.0.0 条目**，把"删除 5 个公共模块"写成 breaking change 明示。若大哥认定 `scripts/*` 从未对外发布、不构成 API，则改为 4.6.0，同时要把 `docs/api/scripts.md` 里 `public` 的措辞一并降级——否则两个说法自相矛盾。

**本次不改版本号。**

---

## 5. 疑点④：49 个删除文件分类核对

### 5.1 实际分类（`git diff --name-status main...HEAD | grep "^D"`）

| 目录 | 报告声称 | 实测 | 差异 |
|---|---:|---:|---|
| `debug/*` | 9 | **10** | +1 |
| `output_scripts/probe_*` | 20 | **22** | +2 |
| `projects/25Nm_PMSM/*` | 8 | **6** | −2 |
| `projects/IPM_8p48s/slot_hs_*` | 4 | 4 | 0 |
| `scripts/*` | 6 | 6 | 0 |
| `skills/.../gui_script_backend.py` | 1 | 1 | 0 |
| **合计** | **48** | **49** | +1 |

报告 §2 的九刀表用的是实测口径（10/22/6/4/6/1），与 git 完全吻合；验收指令里的 9/20/8 是转述误差。**实际总数 49 与报告一致。**

### 5.2 归档 vs 硬删除

| 类型 | 数量 | 去向 |
|---|---:|---|
| `R100` 纯改名 | **48** | `archive/25Nm_maxwell_history/`(9)、`archive/25Nm_numbered_steps/`(14)、`archive/output_scripts_36slot_industrial/`(8)、`archive/output_scripts_36slot_v2/`(17) |
| `D` 硬删除 | **49** | 仅 git 可考（`git show 9159200:<path>`），**无 archive 副本** |

`R100` = 内容逐字节相同，改名即归档，无内容损失。49 个硬删除文件在 `archive/` 下**一个都不存在**（逐个 `find` 核实为空），恢复路径只有 `git show`。报告 §6 已如实写明，可接受，但"归档"与"删除"在报告里应分开表述——现在"删 49 文件"这一句容易被读成"都归档了"。

### 5.3 import 依赖

见 §2.3：207 个活 `.py`，零命中。这是本项最硬的证据。

---

## 6. 其余核查项

### 6.1 `test_template_vs_manual.py`（+129 行）

性质是**改写 + 内联**，不是纯新增：

| 动作 | 内容 |
|---|---|
| 删除 1 个测试 | `test_results_dir_points_at_projects_results` —— 断言 `mod.RESULTS == projects/results` 且 `fea_results.json` 存在。被测模块已删，`RESULTS` 常量不存在；且 `projects/results/fea/fea_results.json` **当前确实不存在**，该断言早已失效 |
| 新增 2 个测试 | `test_results_evidence_json_exists`（改查 `template_vs_manual.json` + `template_vs_manual_m8_pear.json`）、`test_quoted_first_column_is_skipped` |
| 内联 6 个函数 | `F_ELEC`/`T_ELEC`/`_unit`/`read_curve`/`window`/`derivative`，逐字搬自被删的 `projects/25Nm_PMSM/template_vs_manual.py` |
| 保留 4 个测试 | 断言一字未动，只把 `mod.xxx()` 换成同文件内联函数 |

原先靠 `importlib.util.spec_from_file_location` 动态加载项目脚本的做法被消除，护栏不再依赖外部文件——**这是净改进**，单位口径护栏（µs/mN·m、中心差分、电气周期窗口）全部保留。

### 6.2 `guard_baseline.json`

| 项 | main | HEAD |
|---|---:|---:|
| 白名单条数 | 73 | **43** |
| 测试下限 | `>= 60` | **`>= 40`** |
| 哈希自洽 | — | **43/43 全对，0 mismatch，0 missing** |

减少的 30 条 = 30 个已删/已移文件，逐条对得上（`git diff` 逐行核对）。新增 0 条。`scripts/__init__.py` 哈希变化属预期（模块表重写）。

**判定：没有放松。** 下限 40 对 43 条实际值留 3 条余量，比原来 60 对 73 留 13 条更紧。`FROZEN-ASSETS-OK` 实测通过。

唯一真实代价：48 个归档文件的哈希守卫消失。归档目录本身是只读历史，可接受，但应在 guard 文档里写明"archive/ 不在门禁范围"。

### 6.3 测试与静态检查

```
$ python -m pytest tests/ -q --tb=no --basetemp=.audit_tmp
657 passed, 3 skipped in 69.85s
$ python -m ruff check .
All checks passed!
$ python -m skills.motorcad_bridge.guard
FROZEN-ASSETS-OK：既有 Maxwell 资产未被触碰
```

与基线 657/3 **完全一致**。

> ⚠️ 复现陷阱（环境性，非分支缺陷）：直接跑 `pytest tests/ -q` 会因 `E:\Temp\pytest-of-ASUS` 积压 170 个历史目录，session 结束时 `cleanup_numbered_dir` 触发宿主 safe-delete 拦截 → `ResourceWarning` → 被 `pyproject.toml:147 filterwarnings=["error"]` 升级为异常 → **退出码 1，但 657 个测试全绿**。加 `--basetemp=.audit_tmp` 即恢复正常。main 上同样存在，不是本轮引入。

---

## 7. 必须修复项（最小清单，未执行）

| ID | 问题 | 位置 | 最小修法 |
|---|---|---|---|
| **M1** | SKILL.md 宣传已删能力 | `SKILL.md:147`（"支持多槽型…多永磁拓扑…一键切换"）、`SKILL.md:253–261`（§5 四拓扑状态表）、`SKILL.md:194`（`python scripts/motor_param_calc.py --power 500 --speed 3000` 已是不存在的命令） | 三处删改：拓扑/槽型改为"生成器已于 5.0.0 移除，当前仅 `projects/IPM_8p48s` 与 `projects/25Nm_PMSM` 两条机型专用链"；参数补全模板改用 `scripts/main.py` 现有路径，或明确标注该步骤暂无实现 |
| **M2** | CRLF 污染已提交 | `pyproject.toml`(271)、`projects/e8e6/e8e6_bridge.py`(369)、`tests/test_e8e6_bridge.py`(188)、`projects/results/fea/skew_slice_check.json`(79)、`skills/motorcad_bridge/guard_baseline.json`(49) —— main 上均为纯 LF | 5 个文件转回 LF 重新提交；新增 `.gitattributes`（`* text=auto eol=lf`）固化，避免再犯。**注意：转 LF 后 guard 哈希全变，必须重新 `--freeze` 并复跑全量测试** |
| **M3** | 版本三处不一致 | `SKILL_zh.md` 9 处 `v4.5.0`；`docs/api/scripts.md` 版本块 `'4.4.0'`；`CHANGELOG.md` 无 5.0.0 条目 | 统一到 5.0.0；CHANGELOG 增 5.0.0 段，明示"删除 5 个公共模块 = breaking" |
| **M4** | README / API 文档仍列已删模块 | `README.md:31,32,162,164,165,166,167`（7 处）；`docs/api/scripts.md:26,28,29,30,31` + `:50`（`mdao_orchestrator — public but under active development`） | 表格与目录树删除对应行；`public API` 段落移除 4 个已删模块 |

**可选（M5）**：`SKILL.md:456` 含一个字面 BEL 字符（`0x07`），文本渲染成"全部移入 `\x07rchiv/`"，是 `\a` 被当转义吃掉的产物。一行修掉即可。

### 7.1 M1 / M2 实际执行记录（提交 `7502c71`）

**M1 落地 5 处**（比清单多 2 处同类残留，均属"文档宣传已删能力"）：

| 位置 | 改法 |
|---|---|
| `SKILL.md:147` | 删"多拓扑一键切换"，改为"`main.py` 只出 SPM 磁钢 + 4 槽型" |
| `SKILL.md:149–153` | 能力边界注重写：`IPM_Flat`/`IPM_V` 标注"无通用生成器，仅走项目专用链" |
| `SKILL.md:194` | 移除 `motor_param_calc.py` 命令，改为按 guide §3 逐步推导 |
| `SKILL.md:253–261` | "拓扑切换系统"表 → "拓扑支持现状"表，四拓扑逐条标"有无通用生成器" |
| `SKILL.md:384–392` | "带拓扑选择"示例 → "按机型选择生成链"（通用链 / 专用链二分） |
| `SKILL.md:427` | `8p12s_ipm_ev` preset 加注"仅配置标签；`main.py` 仍按 SPM 出磁钢" |
| `SKILL.md:465` | 修掉字面 BEL(`0x07`)，恢复为 `archive/`（清单里的 M5，顺手做掉） |

**M2 实际范围比清单大 2 个文件**：`e8_loss_figure.py` / `e8_fea.json` 经查不是 main 遗留，而是 `5817b6e`（12-03 10:00 E8 任务）新增时即以 CRLF 提交——同一台机器的同一个成因。

**关键动作：guard 重新冻结。** 因为 `.gitattributes` 的 `eol=lf` 会让下次 checkout 写出 LF 工作区，而旧 baseline 记的是 CRLF 字节哈希，届时必然全红。所以把 guard 保护范围内 13 个 `.py` 一并归一为 LF（它们的 blob 本就是 LF，**这一步 git diff 为零**），再 `--freeze`：

- 条数 43 → 43，增删 0，仅 13 条哈希更新；
- 新哈希 **43/43 等于 `git show HEAD:<path>` 的 sha256** ⇒ 基线从此绑定"仓库内容"，不再随工作区行尾漂移。

**验证**：`git diff --cached --ignore-cr-at-eol --stat` 显示真实改动仅 3 个文件（`.gitattributes` 19 行、`SKILL.md` 59 行、`guard_baseline.json` 26 行），其余 6 个文件是纯行尾归一、零内容变更。

**不建议现在做的**：不要恢复 `gui_script_backend.py`。它未验证、依赖 hwnd 结构、`export_maxwell` 直接抛错，恢复等于把一条会挂 30 分钟超时的路径放回 `auto` 降级链。若要做无头，应新写基于 `/RUN_SCRIPT` 的实现并配一条真机测试，而不是复活旧模块。

---

## 8. 能力边界变化清单

### 8.1 Motor-CAD 三通道

| 通道 | 减量前 | 减量后 | 变化性质 |
|---|---|---|---|
| `pymotorcad` (RPC) | 代码完整，FlexNet `-8,544` 阻塞 | 同左 | 无变化（仍阻塞） |
| `gui-script`（GUI 自动化） | 408 行，剪贴板注入 + BM_CLICK，`auto` 链第二顺位 | **已删除** | **能力移除**；且它从未端到端跑通，属于"移除未验证路径" |
| 无头 `/RUN_SCRIPT` | 交接书称"已打通"，代码零实现 | 同左，注释保留 | **从来不是代码能力**，仅在命令行手工可用 |
| `mock` | 假数据，`source="mock:analytic"` | 同左 | 无变化 |
| `auto` 降级链 | `pymotorcad → gui-script → mock` | `pymotorcad → mock` | 实际可用通道数不变（pymotorcad 仍被 license 挡），但**少了一层可能成功的兜底** |

### 8.2 电机几何生成

| 能力 | 减量前 | 减量后 |
|---|---|---|
| 通用永磁拓扑生成（SPM / IPM_Flat / IPM_V） | `scripts/pm_builder.py`，任意配置 | **无** |
| `IPM_Spoke` 显式拒绝 | `NotImplementedError` + 2 条护栏 | **无**（枚举与校验器仍接受该值，无任何一层报错） |
| 通用槽型生成（矩形/梨形/梯形/圆形） | `scripts/slot_builder.py` | **无** |
| 参数自动补全（功率+转速 → 全参） | `scripts/motor_param_calc.py` | **无** |
| 多目标优化（NSGA-II/PSO/Bayesian） | `scripts/motor_optimizer.py` | **无** |
| MDAO + IGBT 可靠性 | `scripts/mdao_orchestrator.py` | **无** |
| 绕组布局（19 种极槽） | `pmsm_winding_builder` + `winding_layout` | **保留** |
| 机型专用真机链 | IPM_8p48s（M1–M4）、25Nm（gen_maxwell_model） | **保留** |
| Maxwell MCP 桥（71 工具） | `maxwell_bridge` + `mcp-maxwell/server.py` | **保留** |

**一句话**：这个 skill 从"通用电机设计工作台"收缩为"两条机型专用链 + 绕组查表 + Maxwell 桥"。这个定位本身是报告的主张，也讲得通；但 `SKILL.md`、`README.md`、`docs/api/scripts.md`、`param_validator.py` 四处仍在按旧定位说话，是本次减量最大的遗留风险——**代码诚实地变小了，文档没有**。

---

## 9. 遗留风险

1. ~~**CRLF 会让 guard 变脆**：43 条哈希现在绑定的是 CRLF 字节。任何一台 `core.autocrlf=true` 的机器 checkout 后，43 条会集体 MISMATCH。仓库无 `.gitattributes` 兜底。~~ **已消除（`7502c71`）**：`.gitattributes` + 13 个受保护文件归一 LF + 重新 freeze，新基线 43/43 与 HEAD blob 一致。
2. **`param_validator` 接受 `IPM_Spoke` 但无生成器**：配置文件通过校验 → 后续无路可走，且不报错。文档已如实标注（`SKILL.md` §5），代码层仍未拦截。
3. **`HANDOVER.md:48` 仍宣称无头已打通**：与代码事实不符，会持续误导后续会话。
4. **减量报告的行数口径不可复现**：报告称 −6,565（−17.4%），按 tracked `.py` 原始行数复算为 **46,118 → 37,787，−8,331（−18.1%）**，差 ~1,766 行（疑为剔除注释/空行后的口径）。方向一致、量级一致，但报告未声明度量方式。
5. **`.gitignore` 第 83 行 `/100`**：凭证残留文件未被跟踪，`git ls-files | grep -x "100"` 为空，符合红线；文件本体仍在工作区（377,651 B），未动。
6. **工作区仍有大量 CRLF 文件未被 checkout 刷新**：`.gitattributes` 已阻止它们再次入库，但 `core.autocrlf` 的 system/local 冲突依旧存在（system=true / local=false）。下次 `git checkout` 或 `git restore` 会自动写回 LF，属预期行为。

---

## 10. 验收动作记录

| 动作 | 结果 |
|---|---|
| `tasklist \| grep -i ansysedt` | 无 AEDT 进程（未占用机器） |
| `git status --porcelain` | 干净（验收开始前） |
| `python -m pytest tests/ -q` | 657 passed / 3 skipped |
| `python -m ruff check .` | All checks passed |
| `python -m skills.motorcad_bridge.guard` | FROZEN-ASSETS-OK |
| 被删模块 import 扫描（207 活 `.py`） | 0 命中 |
| `git ls-files \| grep -x "100"` | 空 |
| 代码改动（08:30 验收） | **无**（仅新增本报告） |

### 10.1 M1/M2 修复后复跑（11:58）

| 动作 | 结果 |
|---|---|
| `pytest tests/ -q --basetemp=.audit_tmp3` | **657 passed / 3 skipped** |
| `ruff check .` | **All checks passed** |
| `guard`（重新 freeze 后） | **FROZEN-ASSETS-OK** |
| baseline 哈希 vs `HEAD` blob | **43/43 一致** |
| `HEAD` 中 CRLF 文本文件数 | **0** |
| `git diff --cached --ignore-cr-at-eol --stat` | 真实改动仅 3 文件（19 + 59 + 26 行） |
