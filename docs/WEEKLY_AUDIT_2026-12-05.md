# 周检验收报告 — 2026-12-05

> 触发：每日自动化（13:30）。范围：25 N·m 冻结基线复核 + 门禁复核 + 每日任务监督。
> 基线：`main` @ `fdb6b56`（开工时 `HEAD == origin/main`，工作树仅 1 处 CRLF 显示差异）。
> 判定口径见 `docs/ENGINEERING_ACCEPTANCE.md`；任务队列见 `docs/BACKLOG.md`。
> 队列状态：B1–B12 全部 `DONE` / `BLOCKED` / `NEED-DECISION`，无 `TODO`；按 §2.1 冻结不新增任务项。

## 0. 结论（三口径分开，不互相替代）

| 口径 | 判定 | 一句话依据 |
|---|---|---|
| **技能可用** | ✅ **可用** | 新增 `weekly_audit_snapshot.py` 从 5 组 × 3 片 × 401 点原始 CSV 独立重算，全 PASS；pytest / ruff / guard / dual_track / evidence_audit 全绿 |
| **25 N·m 与转矩平直** | ✅ **达标** | A 方案 5 组斜槽 0.75：T_avg 24.9636–25.4594 N·m、峰峰 3.1180–3.5938 %、主谐波 ≤1.0410 %、跳变 ≤1.6194 %，四项判据全 PASS |
| **整机设计合格** | ❌ **未合格** | G4 遗留：Bg 0.6040 T < 0.70 T、齿槽 1.6109 N·m / 6.4438 % > 5 %；E8 效率 94.8581 % 是 P_cu 修前数据，修后未重算 |
| **流程合规** | ✅ **合规** | 有 commit + push；截图、每日经验、证据 JSON 齐全；未改判据、未删失败数据、未碰 license / `100`、未 merge 分支 |

技术性结论：**25 N·m 目标本身由原始 CSV 独立复算成立，不是解析值冒充 FEA**；但整机验收的 Bg 与齿槽两项仍未过，不能因为转矩达标就宣称设计全绿。

---

## 1. 25 N·m 基线独立复核（不读 JSON 自述）

方法：`weekly_audit_snapshot.py` 读取 `D:/ANSYS_Run/csv_spm_m3_*_ascheme_s{0,1,2}/tq_load.csv`，验证三片时间轴逐点对齐后逐点平均，独立重算 T_avg 与峰峰；主谐波 / 跳变沿用对应证据 JSON（本轮未重做 FFT，已如实标注）。

| # | case | t_pm / cps / Imax | 重算 T_avg (N·m) | 重算峰峰 | 与 JSON 偏差 | 判据 |
|---|---|---|---:|---:|---:|---|
| 1 | `spm_t045_cps10_skew075_ascheme` | 0.45 / 10 / 13.856 A | 24.9636 | 3.5938 % | 0.0016 % | PASS |
| 2 | `spm_t065c8_skew075_ascheme` | 0.65 / 8 / 13.978 A | 25.1469 | 3.2266 % | 0.0012 % | PASS |
| 3 | `spm_t065cps10_skew075_ascheme` | 0.65 / 10 / 11.182 A | 25.1460 | 3.2270 % | 0.0016 % | PASS |
| 4 | `spm_t090cps8_skew075_ascheme` | 0.90 / 8 / 11.993 A | 25.4594 | 3.1180 % | 0.0016 % | PASS |
| 5 | `spm_t090cps10_skew075_ascheme` | 0.90 / 10 / 9.594 A | 25.4583 | 3.1182 % | 0.0012 % | PASS |

- 采样：每组 3 片 × 401 点，时间轴 0–20 ms / 步长 0.05 ms，逐点对齐通过。
- 判据：T_avg ∈ [22.5, 27.5] N·m、峰峰 ≤10 %、主谐波 ≤5 %、跳变 ≤15 %，全部满足。
- 证据：`projects/results/ipm8p48s/weekly_audit_2026-12-05.json`（`cases[].recomputed`）。
- 曲线：`projects/results/figures/2026-12-05/torque_a_t065c8_skew075.png`（dpi180，三片 + 逐点平均，单位 N·m / ms）。

---

## 2. 门禁逐项

| 门禁 | 结果 | 证据 |
|---|---|---|
| 完整 pytest | **688 passed / 3 skipped，rc=0（157.51 s）** | `pytest tests/ -q -W ignore::pytest.PytestUnraisableExceptionWarning`（输出 `/tmp/pytest_1205.log`；3 skip 为 pymotorcad 缺失 / `DSH_MOTORCAD_LIVE=1` 未设，预期） |
| ruff | `All checks passed!` | `/d/python/Scripts/ruff check .` |
| guard 冻结资产 | `FROZEN-ASSETS-OK`（rc=0）+ 10 passed | `python skills/motorcad_bridge/guard.py`；`tests/test_motorcad_bridge_guard.py` |
| dual_track | Track A PASS / Track B PASS / `OVERALL: PASS` | `skills/motorcad_bridge/_state/dual_track_report.json` |
| evidence_audit（5 组） | 全 PASS，每组 CSV 行数 `[401, 401, 401]` | `evidence_audit.py --case spm_*_ascheme` |
| mesh JSON | 4 份 `PARSE_OK` | `mesh_m2_A_t065c8` / `mesh_m3_ascheme_s{0,1,2}` |
| `HEAD == origin/main` | ✅ `fdb6b56` | `git rev-parse` |
| 截图 | 401 点转矩曲线 dpi180，SI 单位齐全 | `figures/2026-12-05/torque_a_t065c8_skew075.png` |
| 每日经验 | 四段格式齐全，数字带证据路径 | `docs/DAILY_LESSONS.md` §2026-12-05 |

**门禁期间发现并修复的流程缺陷**：首版两个新脚本放在 `scripts/`（guard 的 protected 目录），导致 `test_frozen_assets_unmodified` 与 `test_no_untracked_py_injected_into_frozen_dirs` 两项 FAIL。按 B3 既有先例（`run_motor.py` / `sweep_motor.py` / `auto_design.py` 均在根目录）移到仓库根目录，**未改白名单、未改判据**，guard 单测恢复 10 passed。白名单未做任何 `--freeze` 重生成。

---

## 3. 证据口径边界（防止把旧数当新数）

| 项 | 口径 | 数值 | 判定 |
|---|---|---|---|
| A 方案新槽型空载 B_yoke | M2 401 点真机 + 场探针 r=64 mm/91 点（`m2_noload_spm_A_t065c8_fields.json`） | **1.1572 T** ≤1.45 | PASS |
| A 方案 Bg | 同一证据，末时刻 t=0.02 s 快照 | **0.6040 T** ∉[0.70, 0.90] | **FAIL（已知遗留）** |
| A 方案齿槽 | 同一证据，201 点窗 | **1.6109 N·m / 6.4438 %** >5 % | **FAIL（已知遗留）** |
| B1 铜耗 | 401 点真机 `b1_pad1248_run.json` + `csv_param_b1_pad1248/stranded_loss.csv` | **157.0004 W** ≤160 | PASS |
| E8 效率 | 401 点真机（`e8_fea.json`），`P_cu=161.63122 W` **修前** | η **94.8581 %** PASS_TARGET | 仅为修前数据；B1 修后 η **未重算**，不得引用为新效率 |
| 8p12s 冻结基线 | `g4_flux_summary.json`（12 槽 / r_gap 46.1625） | Bg 0.8947 T 等 | 与 A 方案 48 槽**不同口径**，不得混用 |

`projects/results/fea/skew_slice_check.json` 在 `git status` 显示 `M`，但 `git diff` 为空、仅有 CRLF→LF 警告；属合并后 `.gitattributes` 行尾显示差异，按纪律不动、不 add。

---

## 4. 遗留风险（不改判据、不删失败数据）

1. **G4 Bg 0.6040 T / 齿槽 6.4438 % FAIL** —— 两条真机结论原样留档；修复需几何侧单变量诊断，不在周检范围内。
2. **E8 效率口径** —— P_cu 已从 161.63 → 157.0004 W，但 η 未重解，94.8581 % 只能标"修前"。
3. **E8 上界未闭合** —— `P_pm` 因 `SetEddyEffect` 在 AEDT 21.1 五种签名全失效而 `NOT_MEASURED`；`P_stray` 在 2D 无自由度，`NOT_MODELLED`；不填经验值。
4. **3D 求解环境级 BLOCKED** —— `MAXWELLCOMENGINE` 最小模型亦 `Analyze call failed`，不占主预算。
5. **B6 / B8 NEED-DECISION，B7 / B9 / B10 BLOCKED** —— 等用户授权或工具链修复；本轮未动。
6. **dual_track Track B 使用旧槽型 golden**（T_avg 25.1711 等），与 A 方案新几何数值不同；不得当新几何性能引用。

---

## 5. 下一步（不空转，按冻结队列约束）

队列无 `TODO`，不新增任务。下一日若无新授权，继续做低风险闭环：
1. 对 `docs/DAILY_LESSONS.md` 的每日结论做一致性复核，确认数字与证据路径逐条对应；
2. 检查 guard 白名单与新增根目录脚本的关系，确认没有新的冻结目录注入；
3. 与用户授权相关的项（B6 版本号、B8 NVH、merge main）只保留状态，不自主推进。

任何 merge main、改判据、删失败数据、碰 license / `100` 的动作，仍需用户单独授权。
