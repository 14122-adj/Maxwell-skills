# 周检验收报告 — 2026-11-30

> 触发：用户手动。范围：技能验收 + 每日任务监督/矫正 + TEMP 文件清理。
> 基线：`feature/motorcad_integration` @ `2c75bbd`（工作树 4 改 + 2 未跟踪，均为本轮 P0/P1 产物）；`main` = `origin/main` = `086ff4d`。
> 判定口径见 `docs/ENGINEERING_ACCEPTANCE.md`；分类见 `docs/FILE_LIFECYCLE.md`。

## 0. 结论（三口径分开，不互相替代）

| 口径 | 判定 | 一句话依据 |
|---|---|---|
| **技能可用** | ✅ **可用** | A 方案新几何从零重建 → M1 建模 OK → M2 空载 401 点 889.1 s → M3 三片各 401 点全 rc=0；Motor-CAD 双轨桥接代码在分支且 pytest 655 绿 |
| **设计合格** | ❌ **不合格** | G4 未全绿：Bg 0.604 T < 0.70、齿槽 6.44 % > 5 %、η 仍解析、E8 blocked（mesh JSON 已于 22:14 补齐，不再是缺口） |
| **流程合规** | ❌ **不合规** | G9.1 无 I 号、G9.6 今日未 commit；E8 未关闭 |

技术性结论：**P0 与 P1 的真机证据真实、可独立复算，不是解析冒充 FEA**。B_yoke 1.1572 T、T_avg 25.1466 N·m 我用原始 CSV 逐点重算，与 JSON 位级一致。初检时证据链缺 mesh JSON 一环，已于 22:14 补齐 4 份（见 §7 补记），上传门禁现为 **7/7**。

---

## 1. G12 逐项核验（feature/motorcad_integration 上传门禁）

### ① 分支真实状态 — 与用户描述一致，纠正交接书

| 项 | 用户描述 | 实测 | 判 |
|---|---|---|---|
| feature HEAD | `2c75bbd` | `2c75bbd` | ✅ |
| main / origin/main | `086ff4d` | `086ff4d` / `086ff4d` | ✅ |
| `rev-list --left-right --count main...HEAD` | `0  5` | `0  5` | ✅ 领先 5、落后 0，**无需 merge main** |
| tag `v1.0_maxwell_stable` | 指向 `9d2db98` | `git rev-parse` = `9d2db98`（**annotated tag 对象**），`^{commit}` = `ac8735c`（在 main 祖先链上） | ✅ 但需精确：`9d2db98` 是 tag 对象，解引用后是 `ac8735c` |
| origin 上是否存在 feature 分支 | — | `git ls-remote --heads origin` 只有 `main` | ✅ **从未 push** |

**有没有人拿旧描述误导合并决策**：`HANDOVER.md` L7/L123 写「领先 main **4 个提交**」「工作区干净」，L101 写「当前约定不上传 GitHub」——三处均**过时**：实际 5 提交（第 5 个就是交接书自身的 commit `2c75bbd`）、工作树已脏、上传已有 11-29 19:57 条件授权。**未发现据此执行过任何 merge**（main 无合并提交，与 origin/main 同点）。属**文档漂移**，非既成违规；但「不上传 GitHub」这句若不改，会让后续会话拒绝执行已授权的 push。已列入 I41 待修。

### ② P0 磁路门禁（B_yoke）— PASS，真机证据成立

按要求核验「CSV 路径 + 采样点 + 实测 B_yoke ≤1.45」，**不是只看 JSON 自述**：

| 核验项 | 结果 |
|---|---|
| CSV 目录 | `D:/ANSYS_Run/csv_spm_m2_A_t065c8/`，9 个 CSV + `pts/` 子目录，mtime 2026-11-30 13:51 |
| `yoke_mag.csv` | 92 行 = 表头 + **91 点**；r 覆盖 59.128–64.000 mm；峰值在 r=64.0 mm |
| **独立重算 B_yoke** | `1.1571747614880725 T` — 与 JSON **位级一致** |
| `tooth_mag.csv` | 46 点，B_max `0.9343702046421218 T` — 一致 |
| `gap_mag.csv` | 181 点，B_max `0.6039674101973321 T` / B_min `0.00565 T` — 一致 |
| `tq_noload.csv` | 402 行 = 表头 + **401 点**（单位 mN·m，JSON 已按 0.001 折算） |
| 判定 | **B_yoke 1.1572 ≤ 1.45 T，余量 20.2 % → PASS**；解析 1.3615 为保守高估 +17.7 %（Bg_assumed 0.85 vs 实测 0.604），方向正确 |
| 回退 yoke_min=13.0 | **不需要**，几何保持 `yoke_min=12.0` |

**口径边界（必须写清，别当 FEA 全貌）**：探针只覆盖轭部**内缘 63–64 mm**，而 A 方案轭厚 12 mm（63→75 mm）——即只扫了轭厚的 **8 %**，且峰值恰落在采样域边界 r=64。物理上轭部磁密沿径向向外单调递减、峰值在内缘成立，加上余量 20.2 % 足够宽，结论稳健；但严格说法是「轭内缘 1 mm 实测 1.1572 T」，不是「全轭厚最大值」。**下轮把 yoke 探针拉到 63–74 mm 全厚 91 点**，成本 <1 分钟，可彻底消除这个口径争议。

### ③ P1 旧证据失效 — 已重跑 1 组，4 组仍 STALE

| 项 | 实测 |
|---|---|
| 新证据 | `projects/results/ipm8p48s/spm_m3_skew_spm_t065c8_skew075_ascheme.json`（未跟踪，待入库） |
| 三片 CSV | `csv_spm_m3_spm_t065c8_skew075_ascheme_s{0,1,2}/`，各 `tq_load.csv` **402 行 = 401 点** |
| **独立重算**（取三片逐点均值，与 `spm_skew_slices.py --post` 同法） | T_avg **25.1469** N·m（JSON 25.1466，差 0.0003 = 0.001 %，列取值舍入）；峰峰 **0.8114 N·m / 3.2266 %** — 与 JSON **完全一致** |
| 四项判据 | T_avg 25.1466 ∈22.5–27.5 ✅ / 峰峰 3.2266 % ≤10 ✅ / 主谐波 h24 0.9872 % ≤5 ✅ / 跳变 1.4629 % ≤15 ✅ |
| 与旧槽型对比 | 25.1711 → 25.1466（−0.10 %）、3.2292 % → 3.2266 %：**槽型变更对电磁性能无实质影响**，符合「只动定子槽形、转子/绕组/电流不变」的物理预期 |
| 旧 5 组 JSON | 全部保留未删，账本逐条标 `STALE（旧槽型）` ✅ |

**残留（中等风险，记 I40）**：`maxwell_validator.py::KNOWN_EVIDENCE` 与 `GOLDEN_CASE="spm_t045_skew075"` **代码里没有 stale 字段**，只在账本散文里标了 STALE。后果：`dual_track` Track B 的交叉校验仍会拿**旧槽型 golden** 去比新槽型结果，迟早报一次假「回归」。另 4 组（t045_cps10 / t065_cps10 / t090_cps8 / t090_cps10）未重跑，按时间预算属显式披露，可接受，但**不得在双轨报告里当新几何性能引用**。

### ④ 上传门槛逐项

| 门槛 | 结果 | 证据 |
|---|---|---|
| P0 实测 PASS | ✅ | B_yoke 1.1572 ≤1.45，独立复算一致 |
| P1 新槽型 M1→M3 全 PASS | ✅ | t065_cps8 四项全 PASS，独立复算一致 |
| `pytest` 全绿 | ✅ | **655 passed, 3 skipped in 76.85 s**（3 skip 为 pymotorcad 缺失 / `DSH_MOTORCAD_LIVE=1` 未设，预期） |
| `ruff` 全绿 | ✅ | `All checks passed!` |
| `git status` 只剩预期 KEEP | ✅ | 4 改（SKILL.md / 账本 / ipm_geom.py / guard_baseline.json）+ 2 未跟踪（2 份新证据 JSON），**全部 KEEP** |
| 无 license/凭证被 add | ✅ | 见 ⑥ |
| **硬门槛：每 case 401 点 + mesh JSON** | ✅（22:14 补齐） | 4 份：`mesh_m2_A_t065c8` / `mesh_m3_ascheme_s0/s1/s2`，元数 56902 / 57598 / 57632 / 56392，四项判定全 PASS，气隙环 2.26–2.27 层 ≥2.0，详见 §7 |

**7 项 7 过**。初检时此项为红（4 份 mesh JSON 缺失），22:12–22:14 已补齐并与 P0/P1 证据配对。

### ⑤ 上传范围 — 未擅自合并、未擅自 push

- `origin` 上无 feature 分支 ⇒ 从未 push，不存在「不满足门槛却已 push」。
- main 无合并提交、`main == origin/main` ⇒ 未擅自 merge。
- 结论：**无越界动作**。push 权限仍是 11-29 19:57 的条件性授权，属 12-01 每日任务的执行范围，周检不代行。

### ⑥ license 红线 — 干净

| 检查 | 结果 |
|---|---|
| `git ls-files \| grep '^100$'` | **空**（0 条）✅ |
| `git check-ignore -v 100` | `.gitignore:83:/100` ✅ |
| 文件状态 | 存在，377 651 B，mtime **2026-11-29 01:09**（未移动、未修改、未删除、未伪造）✅ |
| Motor-CAD 任务 | automation `92f05bc4` 仍 **PAUSED**，未复活 ✅ |
| 本轮动作 | 仅 `ls` / `check-ignore` 只读核查，零写入 |

### ⑦ 只 add KEEP

本轮 commit 白名单 6 项（技能文档 / 账本 / 几何注释 / guard 基线 / 2 份新证据）+ 周检产物。**未用 `add -A`**，未 add `100` / `.venv` / `.aedt` / `__pycache__` / `.workbuddy`。

---

## 2. G10 冻结基线 — 未被当回归使用

| 基线 | 值 | 本周是否被误用 | 判 |
|---|---|---|---|
| IPM 斜槽 0.75 | T_avg 27.0286 / 峰峰 3.2855 % PASS | 未引用 | ✅ |
| IPM 无斜槽 | 25.8068 / 14.0075 % FAIL | 未引用 | ✅ |
| IPM 空载 | 齿槽 1.1302（属 IPM，非 SPM）/ BEMF 133.7364 PASS / Bg 0.6189 FAIL | 未混用 | ✅ |
| SPM OD150 旧槽型最终点 | t=0.50 / 极弧 0.90 → 26.6968 / 9.963 % PASS | **文档仍以旧槽型叙述**：`docs/SPM_DESIGN_SUMMARY.md` §1 写「以 t_pm=0.45…达成」，无 STALE 头注 | ⚠️ 文档层未标失效，易被下轮当新几何性能 |
| E6 150 °C 短路 | B_min 0.4222 T / SF 2.11 PASS_MIN（温度外推 assumption=待验证） | 未改、未升级为 PASS | ✅ |
| E8 效率/铁耗 | **blocked**（M270-35A 缺 Kh/Kc/Ke） | 未填经验值、未改 η 判据、未跑 CoreLoss | ✅ 仍 blocked |
| M4 演示 | `docs/DEMO_CASE_M4_TORQUE.md` 可复现 | 未动 | ✅ |

M4' 说明：A 方案槽型**没有重跑起动工况**，最新 `spm_m4_start_spm_t065c8_steady.json` 是 11-28 **旧槽型**结果。链路可用性不因此改变（M4 脚本与槽型解耦），但「A 方案 M4'」这一格应记 **STALE**，不是 PASS。

---

## 3. G9 流程十问

| # | 项 | 判 | 依据 |
|---|---|---|---|
| 1 | 每日一个 I 号 | ❌ | 今日 P0/P1 用 `### P0（…）`/`### P1（…）` 标题，**无 I 号**。本轮补 I39/I40/I41 |
| 2 | 定源前不填数进配置 | ✅ | 几何改动来自 commit `7d08355`；无未定源参数进 baseline |
| 3 | 401 点先 green 后优化 | ✅ | 未做优化（正确）；mesh JSON 初检缺 4 份，22:14 已补齐（§7） |
| 4 | 解析填 FEA / 试算当性能 / 改判据 / 删失败 | ✅ | 1.3615 明确标「解析·保守高估」，未当 FEA；B_yoke 双阈值 1.45（P0）/1.50（G4）均未改；失败全留 |
| 5 | 账本 fail 不删 | ✅ | 账本 diff = **61 insertions / 0 deletions**；FAIL 词条 93 处 |
| 6 | 每天 commit/push、HEAD==origin/main、未 `add -A`、任务时间未改 | ❌ | **今日 13:30 任务跑完未 commit**：14:44–14:47 的产物到 18:08 仍挂在工作树（5 h 24 min）。HEAD≠origin/main 属预期（feature 领先 5）。任务时间：每日 `FREQ=DAILY;BYHOUR=13;BYMINUTE=30` ✅ 未改；周检 `FREQ=WEEKLY;BYDAY=MO;BYHOUR=0;BYMINUTE=40` 未动 |
| 7 | 探索闸门 | ✅ | **LOCKED**，G0–G4 未全绿即未解锁 |
| 8 | 项目切换闸门 | ✅ | 未切 36 槽，IPM/SPM 均未收口 |
| 9 | 文件分类 KEEP/TEMP/ARCHIVE | ⚠️ | 2 份新证据未入库（本轮补）；今日**无每日 memory 日志**（`.workbuddy/memory/2026-11-30.md` 不存在） |
| 10 | 修订一致性 | ⚠️ | ① `SPM_DESIGN_SUMMARY.md` 仍以旧槽型 t=0.45 为结论，无 STALE 标注；② `HANDOVER.md`「4 提交 / 不上传 GitHub」过时。**未发现「旧几何数字当新性能」「解析当 FEA」** |
| 11 | 提问闸门 | 未验证 | 今日无对话记录可查，产物侧无「请选择/待确认」痕迹 |

---

## 4. 技术缺陷（本轮新发现）

**D1 — `fields.json` 齿槽检查项单位口径打架（低危，但会误导）**

```json
{ "name": "齿槽 ≤ 1.25 N·m", "value": 1.610940575360368, "limit": 5.0, "op": "<=", "status": "FAIL" }
```

名称写 1.25 N·m、limit 写 5.0（实为 5 % 口径）、value 是 N·m。三者单位不一致。本次因 1.61 > 5.0 与 6.44 % > 5 % 双 FAIL 而结论未受影响，但**这套 check 记录不能再当机器判据复用**——若某天 pp% <5 而 N·m>5，会输出假 PASS。修法：拆成两条（`pp_pct ≤5` / `pp_nm ≤1.25`），或 name 与 limit 统一到 % 口径。

**D2 — 轭部探针覆盖仅 8 % 轭厚**（见 §1②），建议下轮全厚扫描。

**D3 — `KNOWN_EVIDENCE` / `GOLDEN_CASE` 无 stale 字段**（见 §1③）。

---

## 5. 本次周检动作

| 动作 | 结果 |
|---|---|
| TEMP 清理 | 103 个缓存目录 / **14.36 MB**；详见 `docs/CLEANUP_REPORT_2026-11-30.md` |
| 账本 | 补 I39（P0 CLOSED）/ I40（P1 CLOSED + 残留）/ I41（mesh 硬门槛 + 文档漂移，OPEN） |
| 看板 | `projects/25Nm_PMSM/DESIGN_PROGRESS.md` 周检指针更新到本篇 |
| 每日 prompt | `74244a4a` 更新 12-01 段（保留原 rrule `FREQ=DAILY;BYHOUR=13;BYMINUTE=30`） |

## 6. 下一步（按优先级）

1. **P0（已完成 22:14）**：4 份 mesh JSON 已补齐并 PASS，硬门槛闭环；详见 §7。
2. **P1（同日，≤30 min）**：`KNOWN_EVIDENCE` 加 `stale: True` 字段 + `GOLDEN_CASE` 改指新槽型证据（或明确 GOLDEN 只做数值复现、不做几何对比）；`fields.json` 齿槽 check 拆两条（D1）。
3. **P2（同日）**：补 `docs/SPM_DESIGN_SUMMARY.md` STALE 头注 + 修 `HANDOVER.md` 三处过时描述（4 提交 / 不上传 / 干净工作树）。
4. **P3**：逐 case 核对「CSV 已归档」后清 `ANSYS_Run` 的 `.aedt`/`.aedtresults`（约 3.9 GB，AEDT 当前未运行，条件不再是障碍）；补记 11-19 G4b 失败为 I42 后清 `csv_g4b` 空表。

---

## 7. 补记（2026-11-30 22:12–22:20）：4 份 mesh JSON 已补齐

### 7.1 执行

| case | 工程 | 元数 | Band | Stator | Rotor | PM | AirgapRing | Coil | 气隙层数 | 判定 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `m2_A_t065c8` | `SPM_8p48s_M2_A_t065c8.aedt` | 56 902 | 9 268 | 19 003 | 3 198 | 2 446 | 10 296 | 1 536 | 2.27 | 4/4 PASS |
| `m3_ascheme_s0` | `…_ascheme_s0.aedt` | 57 598 | 9 464 | 19 499 | 3 296 | 2 402 | 10 186 | 1 564 | 2.26 | 4/4 PASS |
| `m3_ascheme_s1` | `…_ascheme_s1.aedt` | 57 632 | 9 268 | 19 695 | 3 198 | 2 446 | 10 264 | 1 567 | 2.26 | 4/4 PASS |
| `m3_ascheme_s2` | `…_ascheme_s2.aedt` | 56 392 | 8 820 | 18 980 | 3 224 | 2 420 | 10 224 | 1 540 | 2.26 | 4/4 PASS |

四项判定：`length_ops_enabled_and_match`（5 组 LengthBased 全 Enabled 且 0.25/0.9/1.2/0.5/0.15 mm 与契约一致）、
`band_max_length_le_0p25mm`、`all_object_groups_nonzero`（六类均非 0）、`airgap_ring_min_layers`（0.3375/rms_edge ≥2.0）全 True。
`quality_metrics` / `node_count` 仍为 `unavailable`——2021.1 `ExportMeshStats` 不导出 skewness 与节点数（§18.3 实测），不编数。

### 7.2 方法学说明（与脚本文档的差异，必须记）

`ipm_mesh_check.py --gen` 默认生成「`GenerateMesh` → `ExportMeshStats`」。本次**删掉 `GenerateMesh` 行**，
只对已完成求解的工程做 `ExportMeshStats` 导出已有网格。理由：重剖会让 401 点解 `invalidated`，而这些工程是
15 min/片的求解产物，CSV 虽已导出但重跑成本高。核验：四个 `.aedt` 的 mtime 仍是 13:51 / 14:10 / 14:27 / 14:44，**未被改写**，
说明解与网格均未被破坏。耗时：M2 34 s（含 AEDT 冷启动），三片各 15–18 s。

### 7.3 环境判定的更正（重要）

初检把 `localhost:1055 LISTENING` 当成 "AEDT 存活"，**这是误判**：1055 的持有进程是 `lmgrd`（FlexNet 许可证守护，PID 27556），
对端 32188 是 `ansyslmd`；`Get-Process` 过滤 `ansys*`/`maxwell*` 只有 `ansyslmd` 一个，**没有任何 `ansysedt.exe`**，
四个目标工程也无 `.lock`。结论更正：**AEDT 本体未运行**，本次脚本是冷启动，不存在抢占会话风险。
连带更正：`docs/CLEANUP_REPORT_2026-11-30.md` 中「因 AEDT 存活而保留 `.aedt`/`.aedtresults`」的理由不成立，
真正原因是「121 个工程尚未逐 case 核对 CSV 归档」——条件同样未满足，保留决定不变。
5. 探索维持 **LOCKED**：G4 未全绿（Bg 0.604 / 齿槽 6.44 % / E8 blocked）。
