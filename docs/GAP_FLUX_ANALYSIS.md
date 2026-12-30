# 气隙磁密分析报告（圆周展开 Br / Bt + 空间谐波）

> 数据来源：E34 Top-1 真机空载 `t=0.96 / arc=0.83 / cps=7 / skew=0.75` 三片斜槽逐点平均 CSV（`D:/ANSYS_Run/csv_spm_m2_e34_t096a083c7_skew075_avg/`）。
> 口径边界：本报告**纯解析后处理，零 AEDT**，所有磁密数值均由已导出 `gap_bx.csv` / `gap_by.csv` / `gap_mag.csv` 重算，不生成新仿真值、不改判据、不改任何既有证据 JSON。
> 关联脚本：`plot_gap_flux.py`（半极距波形 + 空间谐波 FFT）、`plot_gap_flux_circle.py`（完整圆周展开双图）；关联自优化候选：`docs/BACKLOG.md` E53。

## 1. 目标与参考图对齐

按用户给出的两张 Maxwell Calculator Expressions Plot 参考图出图：

| 图 | 样式 | 输出文件 |
|---|---|---|
| 图 1 | 横轴 `Distance [mm]`（0–约 290.927 mm 完整气隙圆周），红 `Br` + 绿 `Bt` 叠加，图例含 `Curve Info` | `projects/results/figures/2026-12-23/gap_circle_br_bt_e34_t096a083c7_skew075.png` |
| 图 2 | 同横轴，仅红 `Br` 单图 | `projects/results/figures/2026-12-23/gap_circle_br_e34_t096a083c7_skew075.png` |
| 附图 | 半极距 `Br / Bt / \|B\|` 波形 + `Br` 空间谐波 FFT（含 h=12 槽谐波标记） | `projects/results/figures/2026-12-23/gap_flux_e34_t096a083c7_skew075.png` |

三张图 dpi=180、带 SI 单位，未用整屏截图冒充。证据 JSON：
`projects/results/ipm8p48s/gap_circle_e34_t096a083c7_skew075.json`、`gap_flux_e34_t096a083c7_skew075.json`。

## 2. 坐标与投影口径

- 气隙弧独立采样为 **181 点**、机械角 `θ = 0–22.5°`（8 极 48 槽的**半极距**，0° 极轴、22.5° 极间），对应 3 片斜槽 0.75 旋转后的**逐点平均**；三片机械角 `[-2.8125, 0, +2.8125]°`，电流相位补偿 `Δ_mech × 极对数(4)`（空载无电流，天然错开）。
- 气隙采样半径 `r_gap = 46.302500 mm`（181 点逐点恒定，无径向抖动）。
- 分量由场探针 `Bx / By` 投影得：
  - `Br = Bx·cosθ + By·sinθ`（径向向外为正）
  - `Bt = −Bx·sinθ + By·cosθ`（切向）
  - `|B| = gap_mag.csv` 原值；`Bg` 判据取 `|B|` 沿弧峰值，与 `Br` 分量峰**不同口径**。
- 圆周展开横轴 `Distance [mm] = θ_mech[rad] × r_gap`，与 Maxwell Calculator Expressions Plot 的弧长距离一致。

## 3. 八极对称延拓

8 极 ⇒ 1 个电周期 = 90° 机械 = 4 个 22.5° 半极距段；完整 360° 机械 = 4 个电周期：

```
Br_elec = [half, −half[::-1], −half,  half[::-1]]   # 偶于极轴、奇于极间
Bt_elec = [half, +half[::-1], −half, −half[::-1]]   # 奇于极轴、偶于极间
Br_full = tile(Br_elec, 4)，Bt_full = tile(Bt_elec, 4)
```

| 量 | 数值 | 来源 |
|---|---:|---|
| 半极距点数 | 181 | `gap_flux_*.json::n_points` |
| 完整圆周点数 | 2896 = 181 × 16 | `gap_circle_*.json::n_points_full_circle` |
| 气隙半径 `r_gap` | 46.3025 mm | `gap_circle_*.json::r_gap_mm` |
| 完整圆周长 | 290.9272 mm | `gap_circle_*.json::circumference_mm` |
| 极距（8 极） | 36.3659 mm | `gap_circle_*.json::pole_pitch_mm` |
| 90° 周期 / 45° 反对称残差 | 0.000000 T（构造恒等） | 由延拓公式保证，**非独立实测校验** |

**诚实口径**：完整圆周只有 `0–22.5°` 一段是 3 片平均真机独立采样，其余由 8 极对称延拓得到；对称性残差为 0 是延拓定义的必然结果，不得当作"全圆周实测一致性"证据。

## 4. E34 真机波形数值

| 指标 | 数值 | 位置 / 说明 |
|---|---:|---|
| `Bg = \|B\|_max` | **0.737170775 T** | θ = 0.875°（极轴附近，极靴边缘槽调制效应） |
| `Br_max` | **0.734194040 T** | 同 θ = 0.875°，此时 `Bt = 0.066172240 T` |
| `Br_min` | −0.734194040 T | 极间侧反号（延拓段） |
| `Bt_max（绝对值）` | **0.178700944 T** | θ = 15.500°，此时 `Br = 0.515240351 T` |
| `Br(0°)` 极轴 | 0.485837239 T | 为 `Br_max` 的 66.17%；极轴并非 `|B|` 峰值点 |
| `Bt(0°)` 极轴 | 0.000017069 T | 奇对称 ⇒ 极轴近零 |
| `Bt(22.5°)` 极间 | 0.019128608 T | 近零小残差（离散/三片平均） |
| `Br` 弧均值 | 0.537962371 T | 181 点算术平均，仅作波形描述 |
| `Br` THD（h≥2） | 47.2834 % | 准方波平顶特征的谐波含量，非槽谐波指标 |

`Br` 与 `|B|` 峰值差 `0.737170775 − 0.734194040 = 0.002976735 T`（0.404%），来源于峰值处非零切向分量 `Bt = 0.066172240 T`。**判据用 `|B|` 弧峰（Bg），圆周展开图用 `Br/Bt` 分量，二者不得混比。**

## 5. 空间谐波与斜槽纠偏

对 1 个电周期（90° 机械 = 724 点）加 Hanning 窗做 rFFT，幅值相对基波归一：

| 阶次 h | 相对基波 [%] | 说明 |
|---:|---:|---|
| 1 | 100.0000 | 基波（8 极基波） |
| 2 | 40.5043 | 偶次分量（极靴/槽调制） |
| 3 | 19.0346 | 三次 |
| 4 | 8.7863 | 四次 |
| 12 | **2.2210** | **槽谐波 = 48 槽 / 4 极对**（1200 Hz @ 1500 rpm） |

三片局部坐标的 h=12 幅值：`[1.6570, 1.4380, 3.4701] %`，三片平均 `2.2210 %`。

**关键纠偏（不得复用旧叙事）**：三片在各自局部坐标下 h=12 **同相**，逐点平均**不削弱**局部空间槽谐波幅值；斜槽 0.75 带来的齿槽转矩下降（E17 1.6639 → E20 0.5284 → E34 0.4742 N·m）来自轴向错相积分效应，**不体现为单片局部 `B(θ)` 的 h=12 幅值衰减**。因此禁止用 h=12 幅值下降作为斜槽有效性的证据，齿槽指标必须取 `tq_noload.csv` 逐点平均的峰峰值。

## 6. 与判据 / 闭环的关系

- E34 空载五项判据：`Bg 0.737170775 T ∈ [0.70, 0.90]`、`BEMF 137.61519375 V ∈ [118, 145]`、`齿槽 0.47415645442 N·m ≤ 1.25`、`B_tooth 1.150697838 ≤ 1.65`、`B_yoke 1.1831531177 ≤ 1.45` 全 PASS；E31 预注册判别线 `Bg ≥ 0.713342 T` ⇒ `CONFIRMED`（证据 `e34_p2_top1_check_2026-12-18.json`）。
- 本报告只做波形可视化与诊断，**不重判 Bg、不改判据与声明带、不向 `e31_calibration_store.json` 写数据**。

## 7. 每日迭代固化与自优化触发

1. **每日主线（11:30）固化步骤**：凡当日完成真机空载 401 点（含 3 片斜槽逐点平均 `gap_bx/by/mag.csv`），必须运行 `plot_gap_flux.py` + `plot_gap_flux_circle.py`，产出 `Br+Bt` 叠加、`Br` 单图、波形+FFT 附图及两份证据 JSON 到 `projects/results/figures/YYYY-MM-DD/` 与 `projects/results/ipm8p48s/`；零 AEDT。若当日无新空载真机，则复用最新 case 重出图保证流水线可复现，并在日报注明"复用既有 CSV，非新仿真"。
2. **自优化迭代任务（E53，12-24 DONE）**：`gap_flux_report.py` 单命令串联双脚本，产出 3 张 dpi180 图 + 两份单脚本证据 JSON + 合并证据 `projects/results/ipm8p48s/gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json`；诊断带 `|Br_max−Bg|≤0.005 T`、`Bt_max≤0.25 T`、`h12_pct_avg≤5.0%` 越界时只输出诊断条目与下一候选设计点（不自动写 BACKLOG、不改判据/声明带/共享 store）。`tests/test_gap_flux_report.py` 11 passed（字段子集、90° 周期与 45° 反对称延拓、Distance=θ·r_gap、CSV 缺失→MISSING、数值篡改→STALE、h=12 同相纠偏、只读 SHA 一致）。

## 8. 复现命令

```bash
cd "D:/桌面/ANSYS MaxWell_skill"
python plot_gap_flux.py --case e34_t096a083c7_skew075 --date 2026-12-23
python plot_gap_flux_circle.py --case e34_t096a083c7_skew075 --date 2026-12-23
```

## 9. 每日复现记录

| 日期 | 数据来源 | 3 张 dpi180 图 | 关键数值（逐位复现 E34 基线） |
|---|---|---|---|
| 2026-12-23 | E34 真机空载 401 点（新出图） | `figures/2026-12-23/gap_{flux,circle_br_bt,circle_br}_e34_t096a083c7_skew075.png` | Bg 0.737170775 T / Br_max 0.734194040 T / Bt_max 0.178700944 T / h12 2.2210 % |
| 2026-12-24 | **复用既有 CSV，非新仿真**（当日真机为 E49 负载全损耗，无新空载场探针） | `figures/2026-12-24/gap_{flux,circle_br_bt,circle_br}_e34_t096a083c7_skew075.png` | Bg 0.737170775 T / Br_max 0.734194040 T / Bt_max 0.178700944 T / Br(0°) 0.485837239 T / h12 2.2210 % / 周长 290.9272 mm / 极距 36.3659 mm / 2896 点 |

2026-12-24 用 E53 单命令 `python gap_flux_report.py --case e34_t096a083c7_skew075 --date 2026-12-24` 复现（status=PASS、诊断条目 0），两份单脚本证据数值与 12-23 逐位一致（仅 png 路径指向当日目录），合并证据 `gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json`；零新增空载仿真、判据/共享 store 零改动。


## 10. E59 I2 全整直径 + Hs1=1 mm 新槽型（2026-12-26，新空载真机）

新仿真三片 401 点（斜槽 0.75，机械角 −2.8125/0/+2.8125°，逐点平均），
`i2_integer_noload.py --solve` 净求解 `ANALYZE_OK 1599.1/1498.6/1475.8 s`，
9 CSV×3（flux/tq 402 行、gap 182、tooth 47、yoke 92）。
`plot_gap_flux.py` + `plot_gap_flux_circle.py` + `gap_flux_report.py` 零 AEDT 出 3 张 dpi180 图
`figures/2026-12-26/gap_{flux,circle_br_bt,circle_br}_i2_integer_t15a083c7_skew075.png`
与证据 `projects/results/ipm8p48s/gap_flux_report_i2_integer_t15a083c7_skew075_2026-12-26.json`（status=PASS、诊断条目 0，全部仓库相对路径）。

| 量 | E34 梨形基线 | E59 I2 全整直径 | 差值 |
|---|---:|---:|---:|
| Bg（\|B\| 弧峰）[T] | 0.737170775 | **0.723886382** | −0.013284393（−1.801%） |
| Br_max [T] | 0.734194040 | 0.723023577 | −0.011170463 |
| Bt_max [T] | 0.178700944 | 0.124956960 | −0.053743984 |
| Br(0°) [T] | 0.485837239 | 0.570851000 | +0.085013761 |
| h12 槽谐波平均 [%] | 2.2210 | 1.6866（各片 1.4464/0.8495/2.6998） | −0.5344 pt |
| 气隙圆周周长 [mm] | 290.9272 | 293.0478（r_gap=46.64 mm） | +2.1206 |
| 极距 [mm] | 36.3659 | 36.6310 | +0.2651 |

`Br_max` 与 `Bg` 差 `0.001862805 T`（0.257%），仍按「Bg 用 \|B\| 弧峰、圆周图用 Br/Bt 分量」口径不混比；
h12 三片局部同相、平均不削弱局部空间谐波，齿槽改善（0.474156→0.298546 N·m，−37.04%）必须取 `tq_noload.csv` 逐点平均，不得归因于 h12 幅值下降。

## 11. 2026-12-27 每日复用（无新空载真机，非新仿真）

当日主线真机为 E59 I2 设计点的 M4 稳态 1500 rpm + 电流软启动（`SaveFieldsType=None`，
不存场快照），无新空载 401 点场数据；按每日纪律复用 E59/I2 既有三片 CSV（复用既有 CSV，
非新仿真），单命令 `python gap_flux_report.py --case i2_integer_t15a083c7_skew075 --date 2026-12-27`
复出 3 张 dpi180 图 `figures/2026-12-27/gap_{flux,circle_br_bt,circle_br}_i2_integer_t15a083c7_skew075.png`
与合并证据 `projects/results/ipm8p48s/gap_flux_report_i2_integer_t15a083c7_skew075_2026-12-27.json`：
**Bg 0.723886382 T / Br_max 0.723023577 T / Bt_max 0.124956960 T / h12 1.6866% / 周长 293.0478 mm / 2896 点**，
与 12-26 逐位一致；两份不带日期的单脚本证据 `gap_flux_i2_integer_t15a083c7_skew075.json` /
`gap_circle_i2_integer_t15a083c7_skew075.json` 保持 12-26 原样不改写（E60 证据不可变护栏：
改写已提交证据会触发 TAMPER；12-27 的数值与路径以日期化合并证据 + 3 张 12-27 图为准），
status=PASS、诊断条目 0。合并证据的 `source_evidence.wave_sha256_before` / `circle_sha256_before`
已校正为运行前已提交内容实际 SHA（与 `pre_run_sha256` 一致；`gap_flux_report.py` 原在子进程跑完后
取 `_sha256`，字段语义为运行后哈希，属脚本既有 bug，本轮未改脚本逻辑，只在合并证据加
`source_evidence_note` 说明）。
判据/共享 store/既有数值零改动。

## 12. 2026-12-28 每日复用（无新空载真机，非新仿真）

当日主线真机为 E57 平衡点 A 圆顶直槽 + 扁线的负载四项与全损耗（`SetCoreLoss` + 6 条
`Transient` 导出，不重跑空载场快照）；按每日纪律复用 E57 12-24 既有三片 401 点空载 CSV
（**复用既有 CSV，非新仿真**），单命令
`python gap_flux_report.py --case capsule_a_t096a083c7_skew075 --date 2026-12-28`
复出 3 张 dpi180 图 `figures/2026-12-28/gap_{flux,circle_br_bt,circle_br}_capsule_a_t096a083c7_skew075.png`
与合并证据 `projects/results/ipm8p48s/gap_flux_report_capsule_a_t096a083c7_skew075_2026-12-28.json`：
**Bg 0.737139743 T / Br_max 0.734164201 T / Bt_max 0.178518790 T /
Br(0°) 0.486156 T / h12 2.2160%（各片 1.6522/1.4310/3.4670%）/
周长 290.9272 mm / 极距 36.3659 mm / 2896 点**，status=PASS、诊断条目 0，数值与
E57 空载证据 `capsule_a_noload_check.json`（Bg 0.73713974293 T）逐位一致。
两份不带日期的单脚本证据 `gap_flux_capsule_a_t096a083c7_skew075.json` /
`gap_circle_capsule_a_t096a083c7_skew075.json` 在子进程运行后已还原至 HEAD（与运行前
`pre_run_sha256` 一致）；合并证据 `source_evidence.wave/circle_sha256_before` 同步校正为
运行前已提交内容 SHA，并记 `reuse_note`。h12 三片局部同相、平均不削弱局部空间谐波，
不据此论证斜槽有效；判据/共享 store/既有数值零改动。

## 13. 2026-12-29 每日复用（无新空载真机，非新仿真）

当日主线真机为 E57 平衡点 A 负载四项 + 全损耗（s2 因 `.aedt` 中断状态触发
`Internal Solver Error: Missing data to continue solution process`，换新工程名
`M3_e57car_s2.aedt` 干净重跑；不重跑空载场快照）。按每日纪律复用 E57 12-24 既有
三片 401 点空载 CSV（**复用既有 CSV，非新仿真**），单命令
`python gap_flux_report.py --case capsule_a_t096a083c7_skew075 --date 2026-12-29`
复出 3 张 dpi180 图 `figures/2026-12-29/gap_{flux,circle_br_bt,circle_br}_capsule_a_t096a083c7_skew075.png`
与合并证据 `projects/results/ipm8p48s/gap_flux_report_capsule_a_t096a083c7_skew075_2026-12-29.json`：
**Bg 0.737139743 T / Br_max 0.734164201 T / Bt_max 0.178518790 T /
Br(0°) 0.486156073 T / h12 2.2160%（各片 1.6522/1.431/3.467%）/
周长 290.9272 mm / 极距 36.3659 mm / 2896 点**，与 12-28 逐位一致，status=PASS、
诊断条目 0。修复 `gap_flux_report.py::build_report` 的 EOL 哈希语义 bug：
`wave/circle_sha256_before` 原在子进程重写 JSON 后取运行后原始 SHA，Windows LF 检出下
与 `before_sha` 行尾不一致致 `tests/test_gap_flux_report.py::test_pre_run_evidence_sha_recorded`
在干净 LF 克隆失败（1 failed/1356 passed/3 skipped）；改为直接取运行前 `before_sha`，
LF 克隆复验 13 passed。两份不带日期单脚本证据已还原至 HEAD，合并证据记 `reuse_note`；
判据/共享 store/既有数值零改动。

## 14. 2026-12-30 每日复用（无新空载真机，非新仿真）

当日主线真机为 E64 平衡点 A M4 起动曲线（单片 0°，仅导 `tq_start.csv`/`speed.csv`/
`position.csv`，不导场快照）；按每日纪律复用 E57 12-24 既有三片 401 点空载 CSV
（**复用既有 CSV，非新仿真**），单命令
`python gap_flux_report.py --case capsule_a_t096a083c7_skew075 --date 2026-12-30`
复出 3 张 dpi180 图 `figures/2026-12-30/gap_{flux,circle_br_bt,circle_br}_capsule_a_t096a083c7_skew075.png`
与合并证据 `projects/results/ipm8p48s/gap_flux_report_capsule_a_t096a083c7_skew075_2026-12-30.json`：
**Bg 0.737139743 T / Br_max 0.734164201 T / Bt_max 0.178518790 T /
Br(0°) 0.486156 T / h12 2.2160%（各片 1.6522/1.431/3.467%）/
周长 290.9272 mm / 极距 36.3659 mm / 2896 点**，与 12-28/12-29 逐位一致，
status=PASS、诊断条目 0。子进程重写的两份不带日期单脚本证据
`gap_flux_capsule_a_t096a083c7_skew075.json` /
`gap_circle_capsule_a_t096a083c7_skew075.json` 已还原至 HEAD（运行前 `pre_run_sha256`
逐位一致）；h12 三片局部同相、平均不削弱局部空间谐波，不据此论证斜槽有效；
判据/共享 store/既有数值零改动。
