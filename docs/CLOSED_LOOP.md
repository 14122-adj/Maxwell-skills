# E31 闭环自校准设计智能体 — 从"静态内核"到"会学习的闭环"

> 2026-12-15 · 纯解析零 AEDT · 代码 `kernel_calibration.py` / `closed_loop.py`
> 证据 `projects/results/ipm8p48s/e31_closed_loop_2026-12-15.json`
> 图 `projects/results/figures/2026-12-15/e31_closed_loop.png`（dpi180）
> 测试 `tests/test_e31_closed_loop.py`（17 passed）

## 1. 为什么做这一步（E27 之后的新缺口）

到 E27 为止，能力链已经走到：

```
E19 重标定 → E22 预筛 → E26 静态设计内核 + 反向设计 → E27 真机验证 Top-1
```

E27 的结果是 5 项空载全 PASS + 4 项负载全 PASS，Top-1（`t=0.96 / arc=0.87 /
cps=7 / skew=0.75`）被真机证实。但 E31 开工前的能力仍是**开环**的：

| 缺口 | 现状（E27 后） | E31 之后 |
|---|---|---|
| 新真机证据进入模型 | 人工改系数/重跑脚本 | `ingest` 自动进入残差记忆，预测随之更新 |
| 内核对真机的系统偏差 | 静态内核在 t=0.96 处 Bg/BEMF 系统性低估 −0.92%/−1.57% | 高斯残差记忆自动校正，LOO 四量全部下降 |
| 下一个 FEA 选哪个点 | 人凭经验/排名挑 | 主动选点：**判决翻转点**（静态 FAIL→校准 PASS）优先 |
| E27 预测说明 | 记录为"内核低估 arc 灵敏度 +0.82% vs +2.17%" | 复核更正：静态内核实际**高估** arc 斜率（+2.43% vs +2.17%）；+0.82% 是"模型新点 vs 实测旧点"的混比（§7） |

E31 的定位：**不改 E26 静态内核、不改判据、不放宽误差带**，在它上面加一层
"证据 → 校准 → 重新反解 → 主动选点 → 再入库"的闭环，让下一次真机验证
既验证设计、也验证模型。

## 2. 闭环结构

```
 6 个空载 401 点真机证据（E15/E16/E17/E20/E27 + baseline）
        │  kernel_calibration.load_corpus()
        ▼
 E31 自校准内核（残差记忆 + λ 先验收缩；LOO 选 h；声明带不变）
        │  kernel_calibration.build_prediction() → mk.Prediction
        ▼
 closed_loop.feasible_designs()：与 E26 同网格(3264)/同机械前置/同判据/同排序
        │
        ├─ 静态可行 85 / 校准可行 110 / 判决翻转 28（t=0.90、0.91）
        ├─ Top-1 从 arc=0.87 移到 arc=0.83（margin 0.083 → 0.1118）
        ├─ E21/E27 复现：in-sample 与 LOO 全 PASS（LOO Bg −0.31%/−0.10%）
        ▼
 closed_loop.acquisition()：P1 判决翻转（最值得跑）/ P2 Top-1 / P3 覆盖度
        │  → spm_skew_slices.py 可复制命令（case 前缀 e31_）
        ▼
 401 点真机 FEA
        │  kernel_calibration.ingest_evidence() / closed_loop --ingest
        ▼
 残差记忆更新 → 重新反解 → 重新选点 …（闭环）
```

`kernel_calibration.py` 是**唯一新增的模型层**，`closed_loop.py` 是编排与选点；
E26/E21/E19 的模块与判据常量全部只读引用。

## 3. 自校准数学（全部真机来源，不伪造）

对每个空载磁路量 `q ∈ {Bg, BEMF, B_tooth, B_yoke}`：

```
pred_cal(x) = pred_static(x) · exp( α(x) · Σ_i w_i(x) · ln( meas_i / pred_static_i ) )

w_i(x) = exp( −d(x, x_i)² / (2h²) )
α(x)   = Σw_i / (Σw_i + λ)、λ = 0.25
d(x, x_i)² = (Δt/0.16)² + (Δarc/0.08)² + (Δskew/0.75)² + (Δcps/2.0)²
```

- 语料：6 个空载 401 点（`m2_noload_spm_A_t065c8_fields`、E15、E16、E17、E20、E27）；
  E18（Hs2 −10%，槽型轴）按 E19 声明**不进入**残差。
- **λ 先验收缩**：`α ∈ (0,1)`，远离证据时 α→0，预测自动回落到 E26 静态模型，
  避免"拿 6 个点的残差平均去修任意外推点"。
- **h 规则化选择**：候选 `{0.5, 0.6, 0.7, 0.8, 0.9, 1.0}`，取
  `min_h max_q(LOO_max_q / 声明带_q)`（并列取小 h）→ **h=0.7**。
- 判据闸门保持 E26 原样：`BG_REL_ERR=0.944% / BEMF 1.602% / B_TOOTH 2% / B_YOKE 2%`，
  `GUARD_*` 一字未动；校准后的 LOO 误差**只作报告，不用于放宽闸门**。

## 4. 校准效果（真机 401 点，LOO）

| 量 | 静态 LOO 最大误差 | 校准 LOO 最大误差 | 声明误差带（未放宽） | 是否在带内 |
|---|---:|---:|---:|---|
| Bg | 0.920% | **0.687%** | ±0.944% | PASS |
| BEMF | 1.567% | **0.818%** | ±1.602% | PASS |
| B_tooth | 1.805% | **1.564%** | ±2.000% | PASS |
| B_yoke | 1.800% | **1.329%** | ±2.000% | PASS |

设计域关键点（LOO，校准 vs 静态）：

| 证据点 | Bg | BEMF | B_tooth | B_yoke |
|---|---|---|---|---|
| E20（arc 0.82, skew 0.75） | −0.308% vs −0.920% | −0.539% vs −1.567% | −0.362% vs −0.920% | +0.483% vs −0.588% |
| E27（arc 0.87, skew 0.75） | −0.099% vs −0.770% | −0.193% vs −1.317% | −0.121% vs −0.705% | −1.329% vs −1.800% |

**E27 事前 out-of-sample 预测**（用**不含 E27** 的 5 点语料，同一 h=0.7，且 5 点语料
自己选出的 h 也是 0.7）：

| 量 | 校准时前预测误差 | 静态误差 |
|---|---:|---:|
| Bg | **−0.099%** | −0.770% |
| BEMF | **−0.193%** | −1.317% |
| B_tooth | −0.121% | −0.705% |
| B_yoke | −1.329% | −1.800% |

即：在 E27 真机结果进入语料之前，闭环模型对 E27 的 Bg/BEMF 预测已在 **0.2%** 内
（静态内核误差为其 4–7 倍）。E27 入库后残差记忆覆盖到 arc=0.87 邻域。

## 5. 重新反解（与 E26 同口径）

| 项 | E26 静态 | E31 校准 | 说明 |
|---|---:|---:|---|
| 枚举网格 | 3264 | 3264 | 同 `design_spec.Spec()` |
| 可行设计 | 85 | **110** | 全部在置信域内（`n_validated=110`） |
| 判决翻转 | — | **28**（t=0.90：arc 0.78–0.88；t=0.91：arc 0.74–0.90） | 静态 FAIL → 校准 PASS |
| robust Top-1 | `t=0.96 / arc=0.87 / cps=7 / skew=0.75`（margin 0.083） | `t=0.96 / arc=0.83 / cps=7 / skew=0.75`（margin 0.1118） | 校准修正了 t=0.96 处的系统低估，Top-1 移到 E20–E27 之间 |
| Top-1 预测 | Bg 0.7288 T / BEMF 138.07 V / Imax 13.407 A / η 95.465% | Bg 0.7342 T / BEMF 137.18 V / Imax 13.494 A / η 95.405% | **仍是预筛值，不是 FEA 结论** |

E21/E27 真机复现（相同判据阈值：Bg<1%、BEMF<2%、Imax<2.5%、T<3%）：

| 锚点 | 模式 | Bg | BEMF | Imax @25N·m | T @实测 Imax | verdict |
|---|---|---:|---:|---:|---:|---|
| E21（arc 0.82） | in-sample | −0.181% | −0.317% | +0.111% | −1.006% | PASS |
| E21（arc 0.82） | LOO | −0.308% | −0.539% | +0.334% | −1.226% | PASS |
| E27（arc 0.87） | in-sample | −0.055% | −0.108% | −0.101% | −0.569% | PASS |
| E27（arc 0.87） | LOO | −0.099% | −0.193% | −0.017% | −0.653% | PASS |

## 6. 主动选点：下一批真机 FEA 计划

选点规则（确定性，无随机）：

1. **P1 判决翻转**：校准 PASS 且静态 FAIL 的可行点里 min_margin 最高者。
   它一次真机就能**同时**检验"校准层是否正确"和"新可行域是否成立"。
2. **P2 校准 Top-1**：校准 robust 第一名（与 P1 不同）。
3. **P3 覆盖度**：距现有真机证据最远的可行点（补外推/不确定性）。

| 序 | 设计 | 预测（校准） | margin | 静态 verdict | 为什么 |
|---|---|---|---:|---|---|
| P1 | `t=0.91 / arc=0.83 / cps=7 / skew=0.75` | Bg 0.7173 T, BEMF 134.01 V, Imax 13.814 A | 0.0213 | **FAIL** | 判决翻转点；静态在 t=0.91 的 Bg 带下沿 0.7054 < 0.7066 被拒，校准修正后进窗 |
| P2 | `t=0.96 / arc=0.83 / cps=7 / skew=0.75` | Bg 0.7342 T, BEMF 137.18 V, Imax 13.494 A | 0.1118 | PASS | 校准后 Top-1 |
| P3 | `t=0.91 / arc=0.74 / cps=7 / skew=0.75` | Bg 0.7157 T, BEMF 127.65 V, Imax 14.502 A | 0.0124 | FAIL | 距现有证据最远（覆盖度） |

可复制命令（JSON 里逐条存了完整串）：

```bash
python projects/IPM_8p48s/spm_skew_slices.py --core-od 89.8300 \
  --pole-arc 0.83 --cps 7 --imax 13.8143 --skew 0.75 \
  --case e31_t091_a083_c07_s75 --run
python projects/IPM_8p48s/spm_skew_slices.py --core-od 89.7300 \
  --pole-arc 0.83 --cps 7 --imax 13.4944 --skew 0.75 \
  --case e31_t096_a083_c07_s75 --run
```

**当前状态**：P1/P2/P3 均**未跑真机**（标 `待执行`）。P1 的物理含义：校准把
t=0.91 处 Bg 预测从 0.7121 抬到 0.7173 T（+0.73%），若真机 Bg 落在 0.717 附近，
t=0.90–0.91 的新可行域成立；若真机仍 <0.70 T 或显著低于预测，则校准层在
"无直接证据的 t=0.91"处高估，需收紧支撑度/降低 α 或回退静态闸门。

## 7. 复核更正：E27 账本的"模型修正项"

`docs/BACKLOG.md` E27 行与 `projects/IPM_8p48s/PROBLEM_LEDGER.md` E27 段记录：

> 「内核对 arc 的 BEMF 灵敏度低估：预测 arc 0.82→0.87 使 BEMF +0.821%，真机
> +2.167%（差 1.35 pt）」

复核（2026-12-15，静态内核 `motor_kernel` 实算，零 AEDT）：

- 静态内核模型自身对 arc 0.82→0.87 的 BEMF 变化：
  `138.0732 / 134.8024 − 1 = +2.426%`；
- 真机 E20→E27 的 BEMF 变化：`139.9165 / 136.9482 − 1 = +2.167%`；
- 即静态内核**高估** arc 斜率约 **+0.26 pt**，不是低估 1.35 pt。
- 被引用的 **+0.821%** = `138.0732 / 136.9482 − 1`，是"模型对新点的预测 vs
  实测旧点 E20"的混比，把静态在 E20 的 −1.57% 系统低估算进了"灵敏度"。
- 真正需要修的是**水平偏差**（t=0.96 处 Bg/BEMF 系统低估），由 E31 残差记忆修正；
  Bg 的极弧弱依赖（实测 −0.151%）保留为边界，不把它当 E27 灵敏度误差来源。

E27 既有证据 JSON 与账本原文**不删不改**；本更正记录在 E31 账本与
`docs/CLOSED_LOOP.md`（本文件），后续引用以本段为准。

## 8. 怎么用

```bash
# 1) 校准层自检：语料 + 带宽规则 + LOO 对照 + E27 事前预测
python kernel_calibration.py --show

# 2) 闭环报告（不写文件）：可行域/翻转/Top-1/选点
python closed_loop.py --show
python closed_loop.py --plan 3

# 3) 写证据 JSON + 图
python closed_loop.py --run

# 4) 新 401 点空载磁场证据入库（E15–E27 同款 schema）→ 自动重算
python closed_loop.py --ingest projects/results/ipm8p48s/e27_top1_noload_2026-12-14.json
#   或直接调底层：
python kernel_calibration.py --ingest <新证据.json>
```

代码层：

```python
import kernel_calibration as kc, motor_kernel as mk, closed_loop as cl
corpus = kc.load_corpus()
p = kc.build_prediction(mk.Design(0.96, 0.83, 7, 0.75), corpus, h=0.7)
print(p.bg_t, p.bemf_v, p.verdict)
feasible, stats = cl.feasible_designs(cl.ds.Spec(), corpus, h=0.7)
```

`--ingest` 的 store 落在 `projects/results/ipm8p48s/e31_calibration_store.json`
（首次 ingest 才创建；重复设计不重复计权；缺字段/非 A 方案槽型的 JSON 直接拒绝）。
store 存在时 `load_corpus()` 自动并入，`--show/--run/--plan` 随之变化。

## 9. 能力口径影响

| §0 指标 | E31 前 | E31 后 | 备注 |
|---|---|---|---|
| 人工介入 | 新证据要人工改系数/重跑脚本；下一 FEA 靠人挑 | 一条命令：校准→反解→选点；新证据 `--ingest` 自更新 | FEA 执行仍需外部 AEDT |
| 有效 case 率 | 未统计（E28 在建） | 不改变分母口径；P1/P2 用于验证 | 不声称已提高 |
| case/天 | 不变 | 不变 | E31 零 AEDT，不占求解预算 |
| 参数化覆盖 | 5 个 CLI 参数 + 反解 3264 组 | 同 | 未扩参数域 |

## 10. 边界（必须写清楚）

1. **不是 FEA**：校准预测仍是预筛值；`validated` 只表示落在 401 点证据覆盖的
   变量域内，P1/P2/P3 当前均未跑真机。
2. **校准层只修系统偏差**：残差记忆来自 6 个空载点，不产生新物理；设计域外的
   校正会被 α 收缩自动拉回静态模型。
3. **h 选择的统计风险**：h 由 6 点 LOO 规则选；LOO 误差只作报告，声明误差带与
   `GUARD_*` 未放宽；E27 事前预测用不含 E27 的语料（且该语料自选 h 也是 0.7）。
4. **只用空载磁路证据**：不校准转矩/损耗/热；转矩由校准 BEMF→Kt 派生，P_cu 由
   Imax 反推，P_pm/P_stray 未建模，η 仍是上界估计。
5. **槽型轴解耦**：E18（Hs2 −10%）按 E19 声明不进入残差；槽型变化仍须重新验证。
6. **语料仅覆盖 A 方案槽型、斜槽 0/0.75**：`parse_evidence` 对非 A 方案槽型报错；
   其他斜槽角不进入校准，`validated_envelope` 仍标 `skew_unvalidated`。
7. **E31 不改冻结资产**：新增文件都在根目录/`tests`/`docs`/`projects/results`，
   未 `--freeze`、未改判据、未删失败数据。

## 11. 下一步

| 项 | 为什么 |
|---|---|
| **P1 真机 401 点（t=0.91 / arc=0.83 / cps=7 / skew=0.75）** | 判决翻转点；一次真机同时验证校准与新增可行域。跑完 `--ingest` 进闭环 |
| **P2 真机 401 点（t=0.96 / arc=0.83）** | 验证校准后 Top-1；与 E20(arc 0.82)/E27(arc 0.87) 构成三点 arc 插值 |
| E28 证据索引 + E29 相关性/Pareto | 与 E31 的残差记忆互补：E28 管"证据是哪一份"，E31 管"证据怎么改模型" |
| E30 多物理接口 | 把热/NVH 的 BLOCKED 原因和接口写清（E31 不碰热/结构） |

> 纪律：P1/P2 未跑真机之前，E31 的 110 个可行设计只是"校准后的预筛结论"；
> 判据不改、失败留档、声明误差带不放宽、冻结资产零改动。
