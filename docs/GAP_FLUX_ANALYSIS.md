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

