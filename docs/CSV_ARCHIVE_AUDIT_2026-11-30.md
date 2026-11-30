# 121 个 Maxwell 工程 CSV 归档核对 — 2026-11-30

> 目的：为 `D:/ANSYS_Run/*.aedt`（TEMP）是否可清提供逐工程依据。
> 规则来源 `docs/FILE_LIFECYCLE.md` §2.2 / §4.2：`.aedt` 可删条件 = **求解已完成 且 CSV 已归档**；
> 「已归档」= `projects/results/**` 下有 KEEP 证据 JSON 显式引用该 csv 目录或该工程（而非 CSV 还躺在 `D:/ANSYS_Run/csv_*`）。
> 机读版：`docs/csv_archive_audit.json`（121 条，字段 aedt/stem/mb/res_mb/csvdir/rows/evidence/verdict/reason）。

## 0. 结论

| 类 | 含义 | 工程数 | .aedt | .aedtresults | 处置 |
|---|---|---:|---:|---:|---|
| A_ARCHIVED_OK | A 可删（CSV 已归档 + KEEP 证据） | 64 | 132.7 MB | 2684.5 MB | **可删**（本轮未删，等授权） |
| B_ARCHIVE_FIRST | B 先归档再删（CSV 有效但无 KEEP 引用） | 10 | 19.2 MB | 382.4 MB | 先写 KEEP JSON 归档，再删 |
| C_FAIL_DOCUMENTED | C 可删（失败求解，账本已留痕） | 3 | 6.1 MB | 58.9 MB | **可删**（本轮未删，等授权） |
| D_FAIL_UNDOCUMENTED | D 先补账本（失败/空 CSV，未入账本） | 4 | 8.3 MB | 74.3 MB | 先补账本留痕，再删 |
| E_NO_SOLVE | E 无求解产物（建模/探针/中间态） | 40 | 54.0 MB | 140.2 MB | **可删**（本轮未删，等授权） |
| **合计** | | **121** | **220.3 MB** | **3340.2 MB** | 3.56 GB |

**可立即回收（A+C+E）：192.8 MB + 2883.6 MB ≈ 3.00 GB**；B 类 401.6 MB 需先归档；D 类 82.6 MB 需先补账本。

关键判断：**空 CSV 不等于证据链断**。5 个「CSV 0/81 行却有 KEEP JSON」的工程全是 `solved=false` 的运行清单（无转矩/BEMF 数值），不是「有结论但数据丢了」。

## 1. 方法与可复核性

1. 枚举 `D:/ANSYS_Run/*.aedt`（121 个）与 `csv_*` 目录（80 个）。
2. 工程名 → csv 目录：先按命名规则归一（`IPM_8p48s_`→`ipm_`、`SPM_8p48s_`→`spm_`、去 `T4_`），精确匹配优先，否则取最长前缀匹配；3 个例外手工指定（`SPM_8p48s_M2_A_t065c8→csv_spm_m2_A_t065c8`、`IPM_8p48s_M2_rect→csv_ipm_m2rect`、`T4_tpl_noload→csv_tpl`）。
3. 行数：取该目录下所有 `*.csv` 的最大「非表头行数」（401 = 完整 401 点；801 = 0.4 s/801 点；81 = 试算；0 = 只有表头或空目录）。
4. 引用：在 `projects/results/**/*.json`、`docs/**/*.md`、`projects/**/*.md`、根目录 `*.md` 中做**词边界**正则匹配 csv 目录名，避免 `csv_ipm_m2` 命中 `csv_ipm_m2_bs10`。
5. 体积：`os.walk` 累加 `.aedt` 与同名 `.aedtresults/`。

## 2. 逐工程明细

### A 可删（CSV 已归档 + KEEP 证据）（64）

| 工程 | CSV 目录 | 行 | .aedt | results | 证据 / 说明 |
|---|---|---:|---:|---:|---|
| `IPM_8p48s_M2` | `csv_ipm_m2` | 401 | 3.2 MB | 50.3 MB | PROBLEM_LEDGER.md |
| `IPM_8p48s_M2_apex33` | `csv_ipm_m2_apex33` | 401 | 2.2 MB | 40.3 MB | PROBLEM_LEDGER.md |
| `IPM_8p48s_M2_cps10` | `csv_ipm_m2_cps10` | 401 | 2.2 MB | 39.8 MB | PROBLEM_LEDGER.md |
| `IPM_8p48s_M2_rect` | `csv_ipm_m2rect` | 401 | 2.7 MB | 40.9 MB | PROBLEM_LEDGER.md |
| `IPM_8p48s_M3_airgap` | `csv_ipm_m3_airgap` | 401 | 2.4 MB | 57.7 MB | m3_load_airgap.json |
| `IPM_8p48s_M3_bs10` | `csv_ipm_m3_bs10` | 401 | 2.2 MB | 41.6 MB | m3_load_check_bs10.json |
| `IPM_8p48s_M3_cps10` | `csv_ipm_m3_cps10` | 401 | 2.2 MB | 39.8 MB | m3_load_check_cps10.json |
| `IPM_8p48s_M3_floor_e118` | `csv_ipm_m3_floor_e118` | 401 | 2.2 MB | 40.3 MB | m3_load_floor_e118.json |
| `IPM_8p48s_M3_phi90` | `csv_ipm_m3_phi90` | 401 | 2.3 MB | 40.5 MB | m3_load_check.json |
| `IPM_8p48s_M3_skew075_s0` | `csv_ipm_m3_skew075_s0` | 401 | 2.2 MB | 41.0 MB | m3_skew_skew075.json |
| `IPM_8p48s_M3_skew075_s1` | `csv_ipm_m3_skew075_s1` | 401 | 2.4 MB | 41.3 MB | m3_skew_skew075.json |
| `IPM_8p48s_M3_skew075_s2` | `csv_ipm_m3_skew075_s2` | 401 | 2.2 MB | 41.1 MB | m3_skew_skew075.json |
| `IPM_8p48s_M3_skew_bs10_s0` | `csv_ipm_m3_skew_bs10_s0` | 401 | 2.2 MB | 41.4 MB | m3_skew_skew_bs10.json |
| `IPM_8p48s_M3_skew_bs10_s1` | `csv_ipm_m3_skew_bs10_s1` | 401 | 2.2 MB | 41.6 MB | m3_skew_skew_bs10.json |
| `IPM_8p48s_M3_skew_bs10_s2` | `csv_ipm_m3_skew_bs10_s2` | 401 | 2.2 MB | 41.4 MB | m3_skew_skew_bs10.json |
| `IPM_8p48s_M4_chirp` | `csv_ipm_m4_chirp` | 401 | 2.2 MB | 34.8 MB | m4_start_chirp.json |
| `IPM_8p48s_M4_chirp2` | `csv_ipm_m4_chirp2` | 401 | 2.3 MB | 34.8 MB | m4_start_chirp2.json |
| `IPM_8p48s_M4_start` | `csv_ipm_m4_start` | 401 | 2.3 MB | 34.9 MB | m4_start_start.json |
| `IPM_8p48s_M4_steady` | `csv_ipm_m4_steady` | 401 | 2.2 MB | 49.2 MB | m4_start_steady.json |
| `SPM_8p48s_M2_A_t065c8` | `csv_spm_m2_A_t065c8` | 401 | 2.2 MB | 50.6 MB | m2_noload_spm_A_t065c8_fields.json |
| `SPM_8p48s_M2_t065c8` | `csv_spm_m2_t065c8` | 401 | 2.3 MB | 47.5 MB | m2_noload_spm_t065c8.json |
| `SPM_8p48s_M3_od120_t052_cps8_i13978` | `csv_spm_m3_od120_t052_cps8_i13978` | 401 | 2.2 MB | 44.0 MB | spm_m3_load_od120_t052_cps8_i13978.json |
| `SPM_8p48s_M3_spm_t045_skew075_s0` | `csv_spm_m3_spm_t045_skew075_s0` | 401 | 2.2 MB | 46.5 MB | spm_m3_skew_spm_t045_skew075.json |
| `SPM_8p48s_M3_spm_t045_skew075_s1` | `csv_spm_m3_spm_t045_skew075_s1` | 401 | 2.2 MB | 46.7 MB | spm_m3_skew_spm_t045_skew075.json |
| `SPM_8p48s_M3_spm_t045_skew075_s2` | `csv_spm_m3_spm_t045_skew075_s2` | 401 | 2.2 MB | 46.9 MB | spm_m3_skew_spm_t045_skew075.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_ascheme_s0` | `csv_spm_m3_spm_t065c8_skew075_ascheme_s0` | 401 | 2.1 MB | 51.1 MB | spm_m3_skew_spm_t065c8_skew075_ascheme.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_ascheme_s1` | `csv_spm_m3_spm_t065c8_skew075_ascheme_s1` | 401 | 2.1 MB | 51.1 MB | spm_m3_skew_spm_t065c8_skew075_ascheme.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_ascheme_s2` | `csv_spm_m3_spm_t065c8_skew075_ascheme_s2` | 401 | 2.1 MB | 50.2 MB | spm_m3_skew_spm_t065c8_skew075_ascheme.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_s0` | `csv_spm_m3_spm_t065c8_skew075_s0` | 401 | 2.2 MB | 46.8 MB | spm_m3_skew_spm_t065c8_skew075.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_s1` | `csv_spm_m3_spm_t065c8_skew075_s1` | 401 | 2.3 MB | 46.9 MB | spm_m3_skew_spm_t065c8_skew075.json |
| `SPM_8p48s_M3_spm_t065c8_skew075_s2` | `csv_spm_m3_spm_t065c8_skew075_s2` | 401 | 2.2 MB | 46.5 MB | spm_m3_skew_spm_t065c8_skew075.json |
| `SPM_8p48s_M3_spm_t065cps10_skew075_s0` | `csv_spm_m3_spm_t065cps10_skew075_s0` | 401 | 2.3 MB | 47.0 MB | spm_m3_skew_spm_t065cps10_skew075.json |
| `SPM_8p48s_M3_spm_t065cps10_skew075_s1` | `csv_spm_m3_spm_t065cps10_skew075_s1` | 401 | 2.4 MB | 46.9 MB | spm_m3_skew_spm_t065cps10_skew075.json |
| `SPM_8p48s_M3_spm_t065cps10_skew075_s2` | `csv_spm_m3_spm_t065cps10_skew075_s2` | 401 | 2.6 MB | 46.4 MB | spm_m3_skew_spm_t065cps10_skew075.json |
| `SPM_8p48s_M3_spm_t090cps10_skew075_s0` | `csv_spm_m3_spm_t090cps10_skew075_s0` | 401 | 2.2 MB | 47.2 MB | spm_m3_skew_spm_t090cps10_skew075.json |
| `SPM_8p48s_M3_spm_t090cps10_skew075_s1` | `csv_spm_m3_spm_t090cps10_skew075_s1` | 401 | 2.2 MB | 47.6 MB | spm_m3_skew_spm_t090cps10_skew075.json |
| `SPM_8p48s_M3_spm_t090cps10_skew075_s2` | `csv_spm_m3_spm_t090cps10_skew075_s2` | 401 | 2.2 MB | 46.3 MB | spm_m3_skew_spm_t090cps10_skew075.json |
| `SPM_8p48s_M3_spm_t090cps8_skew075_s0` | `csv_spm_m3_spm_t090cps8_skew075_s0` | 401 | 2.2 MB | 47.2 MB | spm_m3_skew_spm_t090cps8_skew075.json |
| `SPM_8p48s_M3_spm_t090cps8_skew075_s1` | `csv_spm_m3_spm_t090cps8_skew075_s1` | 401 | 2.2 MB | 47.2 MB | spm_m3_skew_spm_t090cps8_skew075.json |
| `SPM_8p48s_M3_spm_t090cps8_skew075_s2` | `csv_spm_m3_spm_t090cps8_skew075_s2` | 401 | 2.2 MB | 46.3 MB | spm_m3_skew_spm_t090cps8_skew075.json |
| `SPM_8p48s_M3_t045a90` | `csv_spm_m3_t045a90` | 401 | 2.3 MB | 46.7 MB | spm_m3_load_t045a90.json |
| `SPM_8p48s_M3_t045a92` | `csv_spm_m3_t045a92` | 401 | 2.2 MB | 46.5 MB | spm_m3_load_t045a92.json |
| `SPM_8p48s_M3_t050` | `csv_spm_m3_t050` | 401 | 2.3 MB | 47.4 MB | spm_m3_load_t050.json |
| `SPM_8p48s_M3_t050a80` | `csv_spm_m3_t050a80` | 401 | 2.4 MB | 47.2 MB | spm_m3_load_t050a80.json |
| `SPM_8p48s_M3_t050a90` | `csv_spm_m3_t050a90` | 401 | 2.2 MB | 46.9 MB | spm_m3_load_t050a90.json |
| `SPM_8p48s_M3_t065c8` | `csv_spm_m3_t065c8` | 401 | 2.2 MB | 46.9 MB | spm_m3_load_t065c8.json |
| `SPM_8p48s_M3_t065r` | `csv_spm_m3_t065r` | 401 | 2.3 MB | 47.4 MB | spm_m3_load_t065r.json |
| `SPM_8p48s_M3_t130` | `csv_spm_m3_t130` | 401 | 2.3 MB | 48.8 MB | spm_m3_load_t130.json |
| `SPM_8p48s_M3_t238_g03` | `csv_spm_m3_t238_g03` | 401 | 2.4 MB | 49.7 MB | spm_m3_load_t238_g03.json |
| `SPM_8p48s_M4_spm_steady` | `csv_spm_m4_spm_steady` | 401 | 2.2 MB | 39.1 MB | m4_start_summary_spm_steady.json |
| `SPM_8p48s_M4_spm_t045_steady` | `csv_spm_m4_spm_t045_steady` | 401 | 2.3 MB | 38.2 MB | m4_start_summary_spm_t045_steady.json |
| `SPM_8p48s_M4_spm_t065c8_steady` | `csv_spm_m4_spm_t065c8_steady` | 401 | 2.2 MB | 39.0 MB | m4_start_summary_spm_t065c8_steady.json |
| `T4_g4b` | `csv_g4b` | 401 | 1.2 MB | 30.6 MB | g4_flux_summary.json |
| `T4_g4b2` | `csv_g4b` | 401 | 1.4 MB | 29.8 MB | g4_flux_summary.json |
| `T4_g4b3` | `csv_g4b` | 401 | 1.1 MB | 14.3 MB | g4_flux_summary.json |
| `T4_g4b4` | `csv_g4b` | 401 | 1.4 MB | 31.4 MB | g4_flux_summary.json |
| `T4_g4b5` | `csv_g4b` | 401 | 1.5 MB | 30.7 MB | g4_flux_summary.json |
| `T4_tpl_e1c` | `csv_tpl_e1c` | 401 | 1.2 MB | 18.4 MB | e1_mesh_summary.json |
| `T4_tpl_e1f` | `csv_tpl_e1f` | 401 | 1.2 MB | 42.0 MB | e1_mesh_summary.json |
| `T4_tpl_e1m` | `csv_tpl_e1m` | 401 | 1.2 MB | 30.6 MB | e1_mesh_summary.json |
| `T4_tpl_e2t25` | `csv_tpl_e2t25` | 801 | 1.2 MB | 31.0 MB | e2_timestep_summary.json |
| `T4_tpl_load` | `csv_tpl_load` | 401 | 1.2 MB | 30.7 MB | m7_load_summary.json |
| `T4_tpl_noload` | `csv_tpl` | 401 | 1.2 MB | 30.6 MB | template_vs_manual.json |
| `e6_demag_full` | — | 0 | 1.1 MB | 30.8 MB | CSV 归档在 projects/results/e8e6/field/（current_a/b/c 各 401 行 + gap_bx/by 121 点），E6 证据 e6_fea.json |

### B 先归档再删（CSV 有效但无 KEEP 引用）（10）

| 工程 | CSV 目录 | 行 | .aedt | results | 证据 / 说明 |
|---|---|---:|---:|---:|---|
| `IPM_8p48s_M2_bhfix` | `csv_ipm_m2_bhfix` | 401 | 2.3 MB | 39.8 MB | CSV 401 行有效但无 KEEP 引用 |
| `IPM_8p48s_M2_bs10` | `csv_ipm_m2_bs10` | 401 | 2.2 MB | 41.7 MB | CSV 401 行有效但无 KEEP 引用 |
| `IPM_8p48s_M2b` | `csv_ipm_m2b` | 401 | 3.3 MB | 50.4 MB | CSV 401 行有效但无 KEEP 引用 |
| `IPM_8p48s_M2c` | `csv_ipm_m2c` | 401 | 3.1 MB | 46.9 MB | CSV 401 行有效但无 KEEP 引用 |
| `SPM_8p48s_M2_g03` | `csv_spm_m2_g03` | 401 | 2.4 MB | 49.7 MB | CSV 401 行有效但无 KEEP 引用 |
| `T4_tpl_load_n84` | `csv_tpl_load_n84` | 401 | 1.2 MB | 30.6 MB | CSV 401 行有效但无 KEEP 引用 |
| `T4_tpl_n84` | `csv_tpl_n84` | 401 | 1.2 MB | 30.6 MB | CSV 401 行有效但无 KEEP 引用 |
| `T4_tpl_s025` | `csv_tpl_s025` | 401 | 1.2 MB | 30.9 MB | CSV 401 行有效但无 KEEP 引用 |
| `T4_tpl_s075` | `csv_tpl_s075` | 401 | 1.2 MB | 30.9 MB | CSV 401 行有效但无 KEEP 引用 |
| `T4_tpl_s125` | `csv_tpl_s125` | 401 | 1.2 MB | 30.9 MB | CSV 401 行有效但无 KEEP 引用 |

### C 可删（失败求解，账本已留痕）（3）

| 工程 | CSV 目录 | 行 | .aedt | results | 证据 / 说明 |
|---|---|---:|---:|---:|---|
| `IPM_8p48s_M4_chirp2_05s` | `csv_ipm_m4_chirp2_05s` | 0 | 2.0 MB | 26.3 MB | m4_start_chirp2_05s.json |
| `IPM_8p48s_M4_soft` | `csv_ipm_m4_soft` | 0 | 2.0 MB | 16.5 MB | m4_start_soft.json |
| `SPM_8p48s_M3_t065` | `csv_spm_m3_t065` | 0 | 2.0 MB | 16.1 MB | spm_m3_load_t065.json |

### D 先补账本（失败/空 CSV，未入账本）（4）

| 工程 | CSV 目录 | 行 | .aedt | results | 证据 / 说明 |
|---|---|---:|---:|---:|---|
| `IPM_8p48s_M4_chirtest` | `csv_ipm_m4_chirtest` | 81 | 2.3 MB | 34.7 MB | m4_start_chirtest.json |
| `IPM_8p48s_M4_cltest` | `csv_ipm_m4_cltest` | 81 | 2.2 MB | 35.2 MB | m4_start_cltest.json |
| `SPM_8p48s_M2` | `csv_spm_m2` | 0 | 1.9 MB | 2.2 MB | csv_spm_m2 仅表头，无证据无账本记录（被 M2_g03/t065c8 取代） |
| `SPM_8p48s_M2_clean` | `csv_spm_m2_clean` | 0 | 1.9 MB | 2.2 MB | csv_spm_m2_clean 仅表头，无证据无账本记录 |

### E 无求解产物（建模/探针/中间态）（40）

| 工程 | CSV 目录 | 行 | .aedt | results | 证据 / 说明 |
|---|---|---:|---:|---:|---|
| `G3_depth160` | — | 0 | 0.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `G3_depth180` | — | 0 | 0.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `G3_generated_setup` | — | 0 | 0.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `G3b_regen` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `G3b_regen2` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `G3b_regen3` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1` | — | 0 | 3.0 MB | 2.6 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_airgap` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_apex33` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_bhfix` | — | 0 | 2.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_bs10` | — | 0 | 2.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_cps10` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1_rect` | — | 0 | 2.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1b` | — | 0 | 3.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `IPM_8p48s_M1c` | — | 0 | 2.8 MB | 2.7 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M1_min` | — | 0 | 0.0 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M2_25Nm` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M3_25Nm` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M3_step1` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M3_step2` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M4_25Nm` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M4_probe` | — | 0 | 0.3 MB | 0.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M5_25Nm` | — | 0 | 0.7 MB | 21.8 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M5_load_25Nm` | — | 0 | 0.7 MB | 26.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `M5_m4_final` | — | 0 | 0.6 MB | 22.5 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_8p48s_M1` | — | 0 | 1.9 MB | 2.1 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_8p48s_M1_A_t065c8` | — | 0 | 1.9 MB | 2.1 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_8p48s_M1_clean` | — | 0 | 1.9 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_8p48s_M1_g02` | — | 0 | 1.9 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_8p48s_M1_g03` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `SPM_OD120_M1` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `T4_keytest` | — | 0 | 1.5 MB | 0.0 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `e6_demag_trial` | — | 0 | 1.1 MB | 30.3 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_A` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_B` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_C` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_v2A` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_v2B` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_v3A` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |
| `probe_v3B` | — | 0 | 2.0 MB | 2.2 MB | 无 csv 导出：建模/探针/中间态工程，无可删性能结论 |


## 3. 待办与注意

1. **本轮未删除任何 `.aedt` / `.aedtresults`**。3.00 GB 的可删清单（A+C+E）已定位到具体工程，删除属不可逆操作，等单独授权后按 ≤20/批 执行并逐批核验。
2. **B 类 10 个**（401.6 MB）不要直接删：CSV 虽 401 行有效，但 `projects/results/**` 里没有 KEEP 引用，删了数字就只剩 `D:/ANSYS_Run/csv_*` 这层 TEMP。做法：每个工程写一份 KEEP JSON（T_avg / 峰峰 / 四项判据 / csvdir 路径），再删。
3. **D 类 4 个**（82.6 MB）先补账本：`M4_chirtest`/`M4_cltest` 的 81 行试算结论目前只在 `.workbuddy/memory/2026-11-24.md`；`SPM_8p48s_M2`/`M2_clean` 的 CSV 只有表头且无任何记录。
4. **C 类证据性质**：三份 JSON 均为 `solved=false` 的运行清单（无转矩/BEMF 数值），所以「CSV 0 行」与证据不矛盾。其中 `spm_m3_load_t065.json` 的 `p_mech_w=3926.99 W` 是按 25 N·m × 157.08 rad/s 算的目标值，**不是 FEA 结果**。
5. **E 类 40 个**是 M1 建模、`probe_*`、`G3/G3b` 网格试验、旧 25Nm 中间态，本身不含求解产物；删掉不影响任何已归档结论，但注意 `IPM_8p48s_M1_*` 与 `mesh_m1_*.json` 的对应关系——mesh JSON 是 KEEP，工程是 TEMP，可删。
