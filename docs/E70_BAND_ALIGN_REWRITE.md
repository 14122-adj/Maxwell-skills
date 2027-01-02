# E70 — Band 对齐永磁体外径：建模口径重写规格（2027-01-01）

用户口径（2026-12-28 提出，2027-01-01 21:15 要求重写）：**Band 直径必须等于永磁体外径**，
定子内径与 Band 外径之间的 `AirgapRing` 吃满整段气隙。旧口径把 Band 放在气隙中线、
`AirgapRing` 只占半个气隙，本次重写为**源生口径**（不再用 `band_pm_align.py` 的字符串替换 hack）。

## 1. 旧口径 vs 新口径（公式级）

| 量 | 旧（`spm_build.py` 现值） | 新（本次重写） |
|---|---|---|
| `band_r` | `(rotor_od + stator_id) / 4.0`（气隙中线）`spm_build.py:190`、`:416` | `cfg.rotor_od / 2.0`（= PM 外半径） |
| `ring_inner_r` | `rotor_od / 2 + airgap / 2`（气隙中线）`spm_build.py:191` | `cfg.rotor_od / 2.0` |
| `ring_area` | `π((stator_id/2)² − (rotor_od/2 + airgap/2)²)` `spm_build.py:187-188` | `π((stator_id/2)² − (rotor_od/2)²)` |
| `spm_check` Band 判据 | `band_want = (rotor_od + stator_id) / 4.0`，名「Band 半径 = 气隙中线」`spm_check.py:119-125` | `band_want = cfg.rotor_od / 2.0`，名「Band 半径 = 永磁体外径半径」 |
| `motor_config.band_radius` | `(rotor_od + stator_id) / 2.0`（实为 band 直径）`scripts/motor_config.py:228` | `self.rotor_od`（band 直径 = PM 外径） |
| 不变量 | Band 圆 = 气隙中线 = 环内半径 | `band_r == ring_inner_r == pm_outer_r == rotor_od/2`（硬断言） |

新增快照字段：`band_diameter = cfg.rotor_od`、`ring_thickness = cfg.airgap`（= stator_id/2 − rotor_od/2）。

## 2. 三套设计点数值对照（旧 → 新）

| 设计点 | rotor_od | Band 半径 | 环内半径 | AirgapRing 厚 | 环面积 mm² |
|---|---:|---:|---:|---:|---:|
| 平衡点 A（E57，capsule Bs2=2.9） | 91.65 | 46.1625 → **45.8250** | 46.1625 → **45.8250** | 0.3375 → **0.6750** | 98.249 → **195.782** |
| I2 全整（E59，capsule Bs2=3.0） | 92.00 | 46.5000 → **46.0000** | 46.5000 → **46.0000** | 0.5000 → **1.0000** | 146.869 → **292.168** |
| OD120×L200（缩放版） | 73.32 | 36.9300 → **36.6600** | 36.9300 → **36.6600** | 0.2700 → **0.5400** | 62.879 → **125.301** |

## 3. 改动清单（文件:行 → 新内容）

1. `projects/IPM_8p48s/spm_build.py`（guard 冻结）
   - `spm_snapshot()`（`:186-193`）：`ring_area` 改新式；`band_r = cfg.rotor_od / 2.0`；`ring_inner_r = cfg.rotor_od / 2.0`；新增 `band_diameter`、`ring_thickness`；加断言
     `abs(band_r - r_out) < 1e-9`、`abs(ring_inner_r - band_r) < 1e-9`。
   - `build_script()` band 段（`:415-416`）：注释改「Band 直径 = 永磁体外径（对齐 PM 外圆，r=PM 外半径）」；行改为
     `A("band_r = %g / 2.0  # = 永磁体外径 r=%.4f mm" % (cfg.rotor_od, cfg.rotor_od / 2.0))`；
     `AirgapRingInner` 半径继续读 `snap["ring_inner_r"]`（`:434`）自动跟随；面积期望 `snap["ring_area"]`（`:441`）自动跟随。
   - 文件头 docstring（`:12-17`）「Band=46.1625 / AirgapRing 46.5/46.1625 厚 0.3375 / Mesh_Airgap 2.58 层」改为新口径描述（层数 = airgap/0.15）。
2. `projects/IPM_8p48s/spm_check.py`（guard 冻结）：`:119-125` 改 `band_want = cfg.rotor_od / 2.0` 与校验名。
3. `scripts/motor_config.py`（guard 冻结）：`:228` `self.band_radius = self.rotor_od`。
4. `band_pm_align.py`：删 4 处字符串替换（`:108-126`），`gen()` 直接调新口径 `spm_build.build_script`；`proof` 保留 old/new 对照字段（旧值作为常量记录，非从 snapshot 取），`post()` 与 PTS/CSV 路径不动。
5. 测试更新（旧值 → 新值）
   - `tests/test_spm_build.py`：`:39-40`、`:95`、`:132`、`:149` 46.1625 → 45.825；`:41` 环面积公式 → `π(46.5² − 45.825²)`；`:83` 脚本文本断言 → 新 `band_r` 行；`:96` 98.248892 → 195.781...（按 `test_spm_core_od_single_variable_scan` 现算）；`:225-226`、`:316-317` 36.93 → 36.66；文件头注释 `:6`。
   - `tests/test_i2_integer_noload.py:65`：46.5 → 46.0；同步 `i2_integer_noload.py:222` 的 `abs(snap["band_r"] - 46.5)` → 46.0（并把 `probe_audit` 的 `matches_brief` 注释同步）。
   - `tests/test_motor_config.py:49`：`(91.65 + 93.0) / 2` → `91.65`。
   - `tests/test_band_pm_align.py`：重写为「新口径 = PM 外径 + 环吃满气隙」护栏（`band_r == rotor_od/2`、`ring_inner_r == band_r`、`ring_thickness == airgap`）。
   - `tests/test_e18_slot_axis.py:141` 的 `98.248892` 断言在 e18 生成脚本文本里——e18 走 `spm_build.build_script`，需同步数值。
6. 门禁：`python -m skills.motorcad_bridge.guard --freeze`（只这 3 个变更哈希）；`e52/e60/e61/e63` 索引刷新（文件数不变、SHA 声明可能变）；`ruff`；相关 pytest；`interface_contract_checker --json` overall=PASS。
7. 文档：`docs/BACKLOG.md` 新增 E70（E67 并入并标注被 E70 取代）、`docs/DAILY_LESSONS.md`、`docs/GAP_FLUX_ANALYSIS.md` 若引用 band 值。

## 4. 真机验收（单切片，零新判据）

入口：重写后的 `band_pm_align.py --gen/--build/--solve/--post`（默认平衡点 A s0；亦可对 I2）。
1. M1：`VALIDATE_OK`，严查 `PM and Band intersect` / `No objects within the band`——新口径 Band 圆与 PM 外圆**共面**（r=45.825 对平衡点 A；46.0 对 I2）。若 intersect：唯一变量退让 +0.02 mm 缝（band_r = rotor_od/2 + 0.02），留档并报用户。
2. M2：401 点空载，对照旧口径同片（`csv_spm_m2_capsule_a_t096a083c7_skew075_s0`）：Bg / BEMF / 齿槽 / B_tooth / B_yoke，Δ ≤ 0.5%。
3. 证据 JSON（仓库相对路径）+ 图（dpi180）；失败留档不删。
4. 求解时间预期上升：`AirgapRing` 厚度 0.3375→0.675（平衡点 A）/ 0.5→1.0（I2），`Mesh_Airgap 0.15 mm` 层数翻倍（2.25→4.5 层）；25 min 未出 CSV 先看日志，不中断。

## 5. 风险清单

| 风险 | 说明 | 处置 |
|---|---|---|
| PM/Band 共面 intersect | Band 半径 = PM 外半径，共切线 | M1 先验；失败退 +0.02 mm 缝 |
| 网格/时长上涨 | AirgapRing 厚度翻倍、0.15mm 加密覆盖变厚 | 单切片先验；记录耗时 |
| 冻结资产联动 | spm_build/spm_check/motor_config 属 guard 白名单 | 3 个哈希 `--freeze` 同步；索引快照刷新 |
| 既有证据 | E57/E59/E62/E66 等历史 FEA 证据是旧口径 | 不重算、不改数值；只在新证据里标「口径 v2（Band=PM 外径）」 |
| 其它脚本打印 | e17/e18/e21/e38/g4 等打印 `snap["band_r"]` | 只打印，无断言，不改 |

## 6. 回滚

`git revert <E70 commit>` 或 `git checkout <E70前 SHA> -- projects/IPM_8p48s/spm_build.py projects/IPM_8p48s/spm_check.py scripts/motor_config.py band_pm_align.py` + `guard --freeze` 回到旧哈希。
