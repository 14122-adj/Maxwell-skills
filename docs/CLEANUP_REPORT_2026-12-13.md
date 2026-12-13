# 清理报告 2026-12-13

> 一次性周检 `f71f3b71` 配套产出。依据 `docs/FILE_LIFECYCLE.md` §2.2 / §4，只清 TEMP，不碰 KEEP / ARCHIVE。

## 判定前置

| 检查 | 结果 |
|---|---|
| ANSI EDT 进程 | `NO ansysedt`（无 Maxwell 在跑） |
| 根目录 `100` | 未碰 |
| `D:/ANSYS_Run/*.aedt` / `.aedtresults` / `.lock` / `.aedt.bak` | **全部保留**（E16–E20 的 401 点 CSV 与工程在此，是证据源，删了破坏可复现性；不以"无进程"为由清工程） |
| license 文件 | 未碰 |
| git 跟踪文件 | 未删任何一个 |
| 失败数据 / FAIL 记录 | 删除 0 条（fail 只增不减） |

## 清理清单（工作区内 gitignored 可再生缓存）

按 §2.2"工作区 `debug/`、`.pytest_cache/`、`.ruff_cache/`、`__pycache__/` 随时可清"。共 12 个目录，分 2 批（9 + 3），每批 ≤20，0 失败。

| # | 路径（相对工作区） | 分类 | 动作 |
|---|---|---|---|
| 1 | `__pycache__/` | TEMP 缓存 | 删除 |
| 2 | `.pytest_cache/` | TEMP 缓存 | 删除 |
| 3 | `.ruff_cache/` | TEMP 缓存 | 删除 |
| 4 | `examples/__pycache__/` | TEMP 缓存 | 删除 |
| 5 | `projects/25Nm_PMSM/__pycache__/` | TEMP 缓存 | 删除 |
| 6 | `projects/25Nm_PMSM/maxwell_model/__pycache__/` | TEMP 缓存 | 删除 |
| 7 | `projects/e8e6/__pycache__/` | TEMP 缓存 | 删除 |
| 8 | `projects/IPM_8p48s/__pycache__/` | TEMP 缓存 | 删除 |
| 9 | `scripts/__pycache__/` | TEMP 缓存 | 删除 |
| 10 | `skills/motorcad_bridge/__pycache__/` | TEMP 缓存 | 删除 |
| 11 | `skills/motorcad_bridge/backends/__pycache__/` | TEMP 缓存 | 删除 |
| 12 | `tests/__pycache__/` | TEMP 缓存 | 删除 |

- 释放空间：约 4 MB（缓存 `.pyc` 与工具元数据，可自动再生）。
- 清理后核验：缓存目录剩余 0；`git status --short` 无缓存相关条目。

## 保留清单（明确不删，附理由）

| 路径 | 分类 | 保留理由 |
|---|---|---|
| `D:/ANSYS_Run/csv_spm_m2_A_t096a074/` | TEMP 但为证据源 | E16 401 点 CSV，周检实读 402 行核验 |
| `D:/ANSYS_Run/csv_spm_m2_A_t096a082c7/` | 同上 | E17 证据 |
| `D:/ANSYS_Run/csv_spm_m2_A_t096a082c7_hs1485/` | 同上 | E18 证据 |
| `D:/ANSYS_Run/csv_spm_m2_A_t096a082c7_skew075_s{0,1,2}/`、`_avg/` | 同上 | E20 三片 + 平均证据 |
| `D:/ANSYS_Run/*.aedt` / `.aedtresults`（约 6 GB） | TEMP 工程 | 401 点解算工程，保留可供复算；无 ansysedt 也不删 |
| `projects/IPM_8p48s/TEMP/`（409 KB）、`projects/motorcad_mcp/TEMP/`（8 KB） | TEMP | 含 README.md（git 跟踪）与历史探测脚本，未逐项确认引用前不擅删，标 REVIEW |
| `projects/results/fea/skew_slice_check.json` | CRLF 行尾项 | 内容无差异，历史纪律：不动、不 add |
| `100`（根目录） | 用户资产 | 红线不碰 |

## 一次性清理脚本处置

- 本次用 `cleanup_weekly_20261213.py`（根目录，一次性）执行删除，带白名单校验 + 每批 ≤20。该脚本属 TEMP，报告中不入库；执行完成后删除（不计入 KEEP 提交清单）。

## 结论

- 清理 12 个缓存目录（0 失败），释放约 4 MB；fail 记录 0 删除；工程/CSV/license/`100` 全部保留。
- 清理后可重跑 `pytest`（缓存自动再生），证据链未受影响。
