# 多学科数据接口定义（三条数据流转链）

> 2026-12-16 · 副线工具线 E30 · 纯解析、零 AEDT、零新算例
> 锚点：`docs/BACKLOG.md` §8 `TOOL_NEXT`=E30（12-15 由 E29 推进）
> 关联：B7（G5 热 FEA，`BLOCKED`）、B8（G6 NVH，`NEED-DECISION`）——本文件**只定义接口与可用性**，不为二者新造任务、不改其状态。

## 0. 为什么需要这份接口定义

G5/G6 长期卡住的根因不是求解器，而是**上下游产物没有统一的字段、单位和口径契约**：
G5 卡在"用哪一份损耗做热输入"——仓库里同时存在 S4 解析损耗（256.52 W）与
401 点真机损耗（P_cu 157.0004 W + P_fe 50.8380 W），两者口径不同却都叫"损耗"；
G6 卡在"力波来自单时刻空间分布还是时变场"——现有 `gap_*.csv` 是 t=0.02 s 单时刻
181 点空间采样，没有频率维度。

本文件把三条链拆成**上游产物 → 字段 → 单位 → 下游 → 当前可用性**，每一格都指向仓库中
真实存在的 JSON 字段路径或明确的 BLOCKED 原因。凡仓库没有的字段一律标 `MISSING`，
不用解析值回填 FEA、不拿旧口径冒充新口径。

**口径纪律（先于一切字段表）**
1. `status=PASS` 的 JSON 只证明其**本任务判据**通过，不等于跨学科可用；跨学科可用性以本文件"可用性"列为准。
2. 解析代理只可排序、不可定量外推：E18 二阶铁磁阻上界预测 Bg +8.9027%，真机 +0.0249%，高估 **357.5×**（证据 `e29_correlation_pareto_2026-12-15.json::e18_guardrail`）。
3. `thermal_summary.json` 是 7 节点 LPTN + S4 解析损耗（8p12s 冻结基线），**不得标称 FEA**。

---

## 1. 链 A：二维几何 → 电磁 → 性能　【已通】

```
[二维几何参数] ──→ [电磁场 FEA 401 点] ──→ [性能 / 判据]
 i1_slot / i4_rotor / i2_winding      m2_noload / m3_load        e8_post_b1 / e29_pareto
```

| 级 | 产物（真实路径） | 关键字段（JSON 路径） | 单位 | 下游消费者 | 可用性 |
|---|---|---|---|---|---|
| A1 定子槽 | `projects/results/ipm8p48s/i1_slot.json` | `config.stator_od`=150.0 / `config.stator_id`=93.0 / `config.slots`=48 / `config.stack`=160.0；`dims.Bs0/Hs0/Bs1/Hs1/Bs2/Rs/Hs2`；`radii.x0..x4`、`radii.h_yoke`；`thermal.J`=6.0、`thermal.a_cu_req_mm2`=20.777、`thermal.P_cu_at_J`=145.2602 | mm / mm² / A/mm² / W | A2 建模输入、G5 热-电输入 | 已通（`status=PASS`） |
| A2 转子 | `projects/results/ipm8p48s/i4_rotor.json` | `rotor_od`=91.65 / `poles`=8 / `pm_thickness`=2.8；`magnets`（32 块）、`magnet_area_total`、`rotor_area`；`checks[]`（桥厚/间距 7 项） | mm / mm² | A2 建模、链 B 的二维转子源 | 已通（`status=PASS`） |
| A3 绕组 | `projects/results/ipm8p48s/i2_winding.json` | `summary.q`=2.0 / `summary.pitch`=5 / `summary.slots_per_pole`=6.0 / `summary.alpha_e_deg`=30；`summary.kw."1"`=0.933013；`summary.phase_angle_deg.{A,B,C}` | 无量纲 / ° | A2 激励、A4 BEMF 口径 | 已通（`status=PASS`） |
| A4 空载电磁 | `projects/results/ipm8p48s/m2_noload_spm_A_t065c8_fields.json` | `flux_density.gap.b_max`=0.603967（Bg）、`flux_density.yoke.b_max`=1.157175、`flux_density.tooth.b_max`=0.934370；`bemf.phase_rms_mean`=135.0228；`cogging.pp_nm`=1.610941（`cogging.unit`=mNewtonMeter、`scale`=0.001）；`geometry.{pm_t,pole_arc,cps,airgap}`；`evidence`（CSV 路径） | T / V(rms) / N·m / mm | A6 判据、A5 工具线 | 已通（本 case `status=FAIL` 因 Bg 出窗，字段可用） |
| A5 负载电磁 | `projects/results/ipm8p48s/spm_m3_skew_e21_t096a082c7_i13546.json`（真机 401 点）；`projects/results/ipm8p48s/m3_load_check.json`（单 case 样例字段） | `torque.t_avg_nm`=25.2261（E21 三片平均）；`torque.pp_pct`、`torque.main_harmonic_order`；`excitation.current_A`=15.688（`current_unit`=A_peak）、`excitation.phase_deg`=90.0、`excitation.frequency_hz`=100.0 | N·m / % / A(peak) / ° / Hz | A6 判据、E29 负载相关登记 | 已通（E21 四项转矩判据 PASS） |
| A6 损耗/效率 | `projects/results/e8e6/e8_post_b1_pad1248.json` | `losses_w`、`p_fe_split_w`、`eta_pct`=94.9265、`torque`、`csv_files`（每份 401 行）、`pre_fix_reference.eta_pct`=94.8581（修前对照） | W / % / N·m | **链 C 的热输入（真机口径）**、A7 | 已通（401 点自证；修前值仅对照） |
| A7 解析内核/工具 | `projects/results/ipm8p48s/e26_kernel_backtest_2026-12-14.json`、`e26_inverse_design_2026-12-14.json`、`e29_correlation_pareto_2026-12-15.json` | `accuracy.{bg_max_abs_err_pct,bemf_max_abs_err_pct,torque_max_abs_err_pct}`；`feasible.n`=85；`correlation.cells[].r`、`pareto.front[]`、`tradeoff.skew_lever` | % / 无量纲 / T / V / N·m | 设计自动化的排序与权衡 | 已通（9 组回测 + 85 可行域复用不重算；E29 纯解析） |

**链 A 的量化可用性**：A1–A7 共 7 级全部有真实字段与证据路径；401 点真机点覆盖空载
（Bg/BEMF/齿槽/B_tooth/B_yoke）与负载（T_avg/pp/谐波）两类；解析内核对 6 空载 + 3 负载
回测误差带 Bg ≤0.944% / BEMF ≤1.602% / T ≤2.247%（`e26_kernel_backtest...::accuracy`）。
这是三条链里**唯一贯通**的一条，G5/G6 的问题不是链 A 的字段缺失，而是链 B/C 的下游未建。

---

## 2. 链 B：二维转子 → 三维转子 → 应力 → 强度　【BLOCKED，对应 B8】

```
[二维转子] ──→ [三维转子几何] ──→ [电磁力波] ──→ [结构模态/应力] ──→ [强度判据]
 i4_rotor        spm3d_A_status        MISSING            MISSING              MISSING
```

| 级 | 产物 / 字段 | 单位 | 可用性 | 缺口（真实状态） |
|---|---|---|---|---|
| B1 二维转子 | `i4_rotor.json`：`rotor_od`=91.65、`poles`=8、`pm_thickness`=2.8、`magnets`、`checks[]` | mm / 块 | 已通 | —— |
| B2 三维转子几何 | `projects/results/ipm8p48s/spm3d_A_status.json`：`geometry.{sector_deg}`=45、`reduction`=1/8、`stack_length_mm`=160、`pm_t_mm`=0.65、`core_od_mm`=90.35；`build.solids`=20、`build.validate`=PASS；图 `figures/2026-12-03/spm3d_{iso,section,section_iso}.png` | mm / ° / 实体数 | **部分**：几何已建、ValidateDesign 无异常 | `build.winding`="NOT ASSIGNED — 3D Magnetostatic AssignWindingGroup signature unresolved; 0A no excitation"；`mesh.cells`=null、`solver did not complete` ⇒ **三维转子只有几何，没有可解的激励与网格** |
| B3 时变气隙力波 | **MISSING** —— 现有 `csv_spm_m2_A_t065c8/gap_*.csv` 是 t=0.02 s 单时刻 181 点**空间**分布（见 B8），`flux_density.gap` 亦为单时刻快照 | 目标：N/m²（径向力密度）、阶次、Hz | **BLOCKED** | 缺**时变**气隙场 FEA（时间/频率维度）；单时刻场不能积分出力波频谱 |
| B4 结构模态 / 应力 | **MISSING** —— `projects/25Nm_PMSM/nvh_analysis.py` 是 8p12s 冻结基线**解析薄环模型**，不满足"力波与 FEA 一致"（B8 原文） | 目标：Hz（模态）、MPa（应力） | **BLOCKED** | 缺结构模态 FEA 与应力 FEA；AEDT 21.1 Maxwell 2D 的结构求解能力**未验证**（热求解器已实测静默回退，结构不可假设可用） |
| B5 强度判据 | **MISSING** | 目标：安全系数（无量纲）、σ_max ≤ 材料许用（MPa） | **BLOCKED** | 依赖 B4；不得用解析薄环结果替代 FEA 判据 |

**边界**：B8 当前状态 `NEED-DECISION`（需授权：①时变气隙场 FEA ②结构模态 FEA）。
本文件**不改变 B8 状态、不把 BLOCKED 项包装成 TODO**。链 B 解封的前置条件是 B8 授权，
不是"补一份文档"。

---

## 3. 链 C：三维几何 → 温度 → 热特性　【BLOCKED，对应 B7】

```
[三维几何] ──→ [损耗输入口径] ──→ [温度场 FEA] ──→ [热特性判据]
 spm3d_A        e8_post_b1(LPTN?)      MISSING          MISSING
```

| 级 | 产物 / 字段 | 单位 | 可用性 | 缺口（真实状态） |
|---|---|---|---|---|
| C1 三维几何 | 同 B2：`spm3d_A_status.json::geometry` | mm / ° | 部分（同 B2：无激励、无网格） | 三维热-电耦合的几何源已存在，但不可解 |
| C2 损耗输入（口径分叉点） | **真机口径**：`e8e6/e8_post_b1_pad1248.json::losses_w`、`::p_fe_split_w`（P_cu **157.0004 W**、P_fe **50.8380 W**，401 点）；**解析口径**：`projects/results/thermal_summary.json::losses_W`（EW 59.39 + WS 79.19 + TOOTH 24.8 + YOKE 31.11 + HOUSE 41.23 + ROTOR 20.4 + MAGNET 0.4 = `loss_total_W` 256.52）、`::method`="7-node LPTN (steady + implicit transient)" | W | **分叉**：两份都可实读，口径不同 | 这正是 G5 卡点：热 FEA 输入必须用**真机口径** 157.0004 + 50.8380 W，S4 解析 256.52 W 是 8p12s 冻结基线，二者不可混用；不得用 `thermal_summary.json` 冒充 FEA 结果 |
| C3 温度场 | **MISSING**（FEA 意义下） | 目标：°C（节点/热点）、K/W（热阻）、W/m²K（h） | **BLOCKED** | B7：AEDT 21.1 Maxwell 2D 无独立 Thermal 求解器——3 轮探针 `InsertDesign("Maxwell 2D",...,"Steady-State Thermal")` 返回 OK 但项目树静默回退 Magnetostatic；`GetModule("ThermalSetup")` 报 "Unable to locate module"；`InsertSetup("SteadyState",...)` 报 "not a valid setup type"。证据 `D:/ANSYS_Run/thermal_probe{,2,3}.log`（未入库，TEMP） |
| C4 热特性判据 | 仅**解析基线**可读：`thermal_summary.json::scenarios.forced_air_pm4seg.{hotspot_C}`=89.47、`nodes_C.MAGNET`=76.06、`checks.{winding_hotspot_le_155C,magnet_le_120C}`=true、`cooling_requirement`="必须强迫风冷（h≥30 W/m²K）" | °C / W/m²K | **解析 PASS，FEA BLOCKED** | 绕组热点 ≤155 °C、磁钢 ≤120 °C 目前只有 LPTN 结论；B7 要求"来源标 FEA"，故**未达目标判据**，不得把 89.47 °C 当 FEA 结论 |

**边界**：B7 当前状态 `BLOCKED`（12-04）。本文件**不改变 B7 状态**。链 C 解封的前置
条件是 B7 授权（支持 Thermal 的 Maxwell 版本或外部热 FEA 工具），不是"换一份损耗 JSON"。

---

## 4. 字段—单位—可用性总表（速查）

| 链 | 已通级数 | BLOCKED 级数 | 上游真机证据 | 当前目标判据是否可达 |
|---|---:|---:|---|---|
| A 几何→电磁→性能 | 7 / 7 | 0 | `i1_slot` / `i4_rotor` / `i2_winding` / `m2_noload_*` / `m3_*` / `e8_post_b1` / `e26_*` / `e29_*` | **可达**（Bg/BEMF/齿槽/B_yoke/T/η 均有 401 点真机） |
| B 转子→应力→强度 | 2 / 5 | 3 | `i4_rotor` / `spm3d_A_status`（几何） | **不可达**（缺时变力波 FEA + 模态/应力 FEA，B8 NEED-DECISION） |
| C 几何→温度→热 | 2 / 4 | 2 | `spm3d_A_status`（几何）/ `e8_post_b1`（损耗真机口径） | **不可达**（缺温度场 FEA，B7 BLOCKED；解析基线达标但不标 FEA） |

---

## 5. 对 §0 四项能力度量的贡献

| §0 指标 | 本文件落点 | 数字 |
|---|---|---|
| case/天 | 零新增算例；纯接口梳理 | 0 AEDT case（本日） |
| 参数化覆盖 | 链 A 覆盖 A1–A7 共 7 级、含空载 5 目标 + 负载 T_avg 共 6 类物理量 | 7/7 级已通 |
| 人工介入 | G5/G6 的"用哪份损耗/力波口径"一次性写死为字段契约，后续不再反复口头确认 | 2 处口径分叉已定义（C2、B3） |
| 有效 case 率 | 不重算（E28 已首测 68.4%，磁路族预筛后 50.0%）；本文件不改判据、不动证据 | 复用 `e28_evidence_ledger_2026-12-15.json` |

---

## 6. 变更记录

| 日期 | 变更 | 证据 / 边界 |
|---|---|---|
| 2026-12-16 | 首次定义三条数据链接口；链 A 标已通（7/7），链 B/C 标 BLOCKED（对齐 B8/B7） | 纯文档、零 AEDT、零新算例；不改判据、不改 B7/B8 状态、不重复造任务 |
