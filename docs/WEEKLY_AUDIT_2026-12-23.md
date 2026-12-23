# 周检专项（2026-12-23）— 气隙磁密波形 B(θ) / 空间谐波 FFT / 云图可行性

> 触发：用户 12-23 对能力矩阵中两行提出「做一遍试试可行性，然后写进周检，不用每天都仿真，一周做一次就行；若已检验可行直接写进周检」。
> 结论：**两项均已检验可行，直接写进周检**。执行频次 **每周一次**（周检时从已有已求解工程导出场数据，零重解、不占每日 401 点预算）；每日主线只做零 AEDT 的圆周展开图复用，不额外启仿真。

## 一、每日问题汇总（对应截图两行原状态）

| 截图项目 | 原状态 | 12-23 核实结论 | 周检状态 |
|---|---|---|---|
| 气隙磁密波形图 B(θ) | ✗ 没有专门出图，只有峰值数字 | **已可行**：`plot_gap_flux.py` + `plot_gap_flux_circle.py` 已从 E34 三片斜槽平均 CSV 出半极距 Br/Bt/\|B\| 波形 + 360° 圆周 Br+Bt / Br 双图 + 两份证据 JSON，见 `docs/GAP_FLUX_ANALYSIS.md` | **PASS（直接写进周检）** |
| 空间谐波 FFT / 云图 | ✗ 没做（G6 NVH 卡点："只有单时刻空间分布，无力波频率维度"） | **部分可行**：空间谐波 FFT（h=12）与 `Mag_B` 场云图 + 径向力波**空间阶次**谱均已真机验证；但**频率维度仍缺**，B8/G6 维持 `NEED-DECISION`，不越界宣称 NVH 闭环 | **PASS（空间维度）/ 频率维度仍 BLOCKED** |

## 二、新突破（含实测数值与证据）

### 1. 气隙磁密波形 B(θ) 与圆周展开（已可行，复用既有真机 CSV）

- 数据：E34 `t=0.96/arc=0.83/cps=7/skew=0.75`，`D:/ANSYS_Run/csv_spm_m2_e34_t096a083c7_skew075_avg/` 181 点 0–22.5° 半极距三片逐点平均；8 极对称延拓 4 电周期 = 2896 点，`r_gap=46.3025 mm`、周长 `290.9272 mm`、极距 `36.3659 mm`。
- 实测：`Bg=|B|_max=0.737170775 T`、`Br_max=0.734194040 T`（同在 θ=0.875°）、`Bt_max=0.178700944 T`（θ=15.5°）、`Br(0°)=0.485837239 T`、`Br` 弧均值 `0.537962371 T`。
- 图与证据：`figures/2026-12-23/gap_flux_e34_t096a083c7_skew075.png`、`gap_circle_br_bt_e34_t096a083c7_skew075.png`、`gap_circle_br_e34_t096a083c7_skew075.png`；`projects/results/ipm8p48s/gap_flux_*.json`、`gap_circle_*.json`。分析报告 `docs/GAP_FLUX_ANALYSIS.md`。
- 口径纠偏：Bg 用 `|B|` 弧峰不得与 `Br_max` 混比；8 极对称残差为 0 是延拓构造恒等非实测校验。

### 2. 空间谐波 FFT（已可行）

- 1 个电周期（90° 机械 = 724 点）Hanning 窗 rFFT，基波归一：`h=1 100%`、`h=2 40.5043%`、`h=3 19.0346%`、`h=4 8.7863%`、**槽谐波 `h=12 = 2.2210%`**（48 槽 / 4 极对，1200 Hz @ 1500 rpm），三片各自 `[1.6570, 1.4380, 3.4701] %`。
- 纠偏：三片局部坐标 h=12 **同相**，逐点平均不削弱局部空间谐波；斜槽齿槽下降（E17 1.6639 → E34 0.4742 N·m）来自轴向错相积分，禁止用 h=12 幅值下降论证斜槽有效。

### 3. Mag_B 磁密云图（本次新验证可行）

- **API 坑位**：AEDT 21.1 的 `FieldsReporter.CreateFieldPlot` 对本工程报 `Plot definition data is not valid for this defintion type`，`ExportFieldPlot` 不在 `oDesign` 上、`ExportPlotImageToFile` 要求已存在的 Plot Folder（报 `Plot Folder: Field Plots is not found`）；MCP server 里的新版本写法不适配 21.1。
- **可行路线**：改用已验证的 `FieldsReporter.ExportToFile` 在已求解 E34 中间片 `SPM_8p48s_M2_e34_t096a083c7_skew075_s1.aedt` 上导出 **0–45° 整极距极坐标网格 121×181=21901 点**的 `Mag(<Bx,By,0>)` / `ScalarX` / `ScalarY`（`t=0.02 s`，**不重解，3 分量合计 5.2 s**），再按 8 极对称延拓为 360°，`matplotlib contourf` 渲染。
- 实测：`Mag_B_max=1.277120 T`，`gap band (r≈46.3 mm)=0.710744 T`（单片 s1，不与三片平均 Bg 0.737171 T 混比）；新增根目录 `plot_field_cloud.py`。
- 图：`figures/2026-12-23/feas_mag_b_cloud_e34_t096a083c7_skew075_s1.png`；证据 `projects/results/ipm8p48s/feas_field_cloud_e34_t096a083c7_skew075_s1.json`。

### 4. 径向力波空间阶次谱（空间维度可行，频率维度仍缺）

- 由 0–45° 整极距真实 Bx/By 在 `r_gap=46.3025 mm` 插值出 `Br(θ)`，8 极 Tile 为 360°（1440 点，严格 45° 周期），`p_r = Br²/(2μ0)`，用**精确周期 DFT（矩形窗）**避免 Hanning 主瓣把 DC 泄漏成 m=1、把 m=8 泄漏成 m=7/9。
- 实测（去掉静态均值 `138934.32 Pa` 后）：**m=8 主导 70302.75 Pa（2p 力波）**、m=16 48889.18 Pa、m=24 29305.79 Pa，其余阶次 ≈0；`p_r_max=211578.93 Pa`。与 8p 基波平方产生 2p 阶力波的物理预期一致。
- 图：`figures/2026-12-23/feas_force_wave_spectrum_e34_t096a083c7_skew075_s1.png`；证据同上 JSON `force_wave` 字段。
- **诚实边界**：这是单时刻 `t=0.02 s` 单片 s1 的**空间阶次**，**没有力波频率维度**。B8/G6 维持 `NEED-DECISION`，解封仍需授权：① 多时刻气隙场 FEA（给 f 维度）；② 结构模态/应力 FEA（AEDT 21.1 Maxwell 2D 结构求解能力未验证）。`docs/MULTIPHYSICS_INTERFACES.md` 链 B3/B4 状态不变。

### 5. 现场弹窗处理（AEDT 孤儿锁）

- 试跑中出现 `Project ... is locked and cannot be opened`：首次 `-RunScriptAndExit` 中断残留 `.aedt.lock` + `.Motor_Design.asol.semaphore` / `.asol_priv.semaphore`，且 `tasklist` 无 `ansysedt` 进程。
- 处理：仅清理目标工程对应 3 个孤儿锁文件后重试成功；不碰其他工程锁。口径已记入 `DAILY_LESSONS.md` 与每日主线 AEDT 要点。

## 三、对 skill 的改进（周检执行口径）

1. **频率**：上述 B(θ) 波形、空间谐波 FFT、Mag_B 云图、力波空间阶次谱列为**周检项，每周一次**，不进每日 401 点仿真预算；每日主线仅零 AEDT 复用既有 CSV 出圆周展开图（已在 automation `74244a4a` 固化）。
2. **周检标准流程**：周检时若有新近已求解空载工程，用 `plot_field_cloud.py` 从已求解中间片导出 0–45° 整极距 Bx/By/Mag_B 场（零重解）→ 云图 + 力波空间阶次谱；同时跑 `plot_gap_flux.py` / `plot_gap_flux_circle.py` 出波形/FFT/圆周展开；数值写入本周周检报告，`docs/GAP_FLUX_ANALYSIS.md` 维护口径与基线。
3. **衔接自优化候选**：E53（`docs/BACKLOG.md` TODO）负责把每日零 AEDT 出图封装成单命令闭环；云图与力波空间谱属于周检专项，不并入 E53 每日触发。
4. **护栏与红线**：不改判据、不改 B7/B8/G6 状态、不把单时刻空间谱包装成 NVH 频率闭环、不用解析值填 FEA、不 `--freeze`、不碰冻结资产与共享 store；图 dpi≥150 带单位，禁 ImageGrab 整屏冒充。

## 四、复现命令

```bash
cd "D:/桌面/ANSYS MaxWell_skill"
python plot_gap_flux.py --case e34_t096a083c7_skew075 --date 2026-12-23
python plot_gap_flux_circle.py --case e34_t096a083c7_skew075 --date 2026-12-23
# 云图/空间力波谱：先由 D:/ANSYS_Run/feas_cloud_probe.py 在已求解工程导出三分量场（零重解）
python plot_field_cloud.py --tag e34_t096a083c7_skew075_s1 --date 2026-12-23
```
