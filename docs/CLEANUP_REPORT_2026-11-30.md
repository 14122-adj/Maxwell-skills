# TEMP 清理报告 — 2026-11-30

> 依据 `docs/FILE_LIFECYCLE.md` §2.2 / §4 / §5。本周只清 TEMP；不碰 KEEP / ARCHIVE / git 跟踪文件 / `projects/results/**`。
> 执行人：周检自动化（386a03a5）。
>
> **修订（2026-11-30 22:20）**：初版写「AEDT 存活（1055/PID 27556）」，属误判——1055 的持有进程是 `lmgrd`（FlexNet 许可证守护），
> 对端 `ansyslmd`，**无 `ansysedt.exe`**。因此「不删 `.aedt`/`.lock`」的理由由「进程存活」改为「121 个工程尚未逐 case 核对
> CSV 已归档，`§4.2` 的删除条件未满足」。删除范围与数量不变，结论不变。

## 1. 已清理（本轮实删）

| 批次 | 对象 | 数量 | 释放 | 判类 | 理由 |
|---|---|---:|---:|---|---|
| 1–5 | 工作区 `**/__pycache__/`（分批 20×5） | 100 目录 | 10.38 MB | TEMP | `FILE_LIFECYCLE §2.2`「缓存随时可清」，由 Python 导入自动再生 |
| 6 | `.mypy_cache/` | 1 目录 | 3.81 MB | TEMP | 同上，类型检查缓存 |
| 6 | `.pytest_cache/` | 1 目录 | 53.4 KB | TEMP | 同上，测试缓存 |
| 6 | `.ruff_cache/` | 1 目录 | 14.8 KB | TEMP | 同上，lint 缓存 |

**合计：103 个目录 / 14.36 MB**。每批删后核验目录数递减，0 失败（`remaining __pycache__ = 0`）。
清后复核：`pytest` 与 `ruff` 仍绿（见周检报告 §2），缓存删除不影响可复现性。

## 2. 盘点后保留（REVIEW / 条件未满足）

| 对象 | 数量/体积 | 分类 | 保留原因 |
|---|---|---|---|
| `D:/ANSYS_Run/*.aedt` | 121 个 / 220.3 MB | TEMP | 未逐 case 核对「CSV 已归档」（§4.2 删除条件）；AEDT 实际**未运行**，进程不是障碍 |
| `D:/ANSYS_Run/*.aedtresults/` | 126 目录 / 约 3.7 GB（`ANSYS_Run` 总 4.1 GB） | TEMP | 同上 |
| `D:/ANSYS_Run/*.lock` | 11 个 | TEMP | 无 `ansysedt.exe` 存活，属残留锁；清理需与对应工程同步做，本轮未动 |
| `D:/ANSYS_Run/*.log` | 314 个 / 0.4 MB | TEMP | **体积可忽略**，且多份被新证据 JSON 直接引用（如 `spm_m2_A_t065c8.log`、`spm_m2_A_t065c8` 的 `ANALYZE_OK 889.1s` 行）。删了会让证据指针悬空，收益 0.4 MB 不值。下周做「日志行抄进账本 → 再删」的正规流程 |
| `D:/ANSYS_Run/csv_g4b/` 下 12 个 2 行空 CSV（52–64 B） | 12 个 / <1 KB | TEMP | **保留**：这是 2026-11-19 G4b 场导出失败的原始实证，而该失败**只在 `.workbuddy/memory/2026-11-19.md` 留痕，账本无 I 号**。按 §5「fail 记录必须先落账本再清文件」，先保留，待补账本条目 |
| `projects/25Nm_PMSM/maxwell_model_*/`（10 个派生目录） | 约 0.8 MB | TEMP | 可一键再生，但其 CSV 归档状态未逐项核对；体积小，本轮不动，标 REVIEW |
| 工作区 `debug/` | 193 KB | 保留 | `docs/MAXWELL_INTERNALS.md` L539、`docs/WORKSPACE_MAP.md` L13 明确引用 `debug/aedt_parser.py`、`com_extractor.py`，属 KEEP 级被引用资产 |

## 3. 遗留与下一步

1. **清理上限来自「未核对」而不是「进程」**。`ANSYS_Run` 4.1 GB 中约 3.9 GB 是 `.aedt` + `.aedtresults`，AEDT 已确认未运行；下次按「同 case 的 CSV 已归档 → 删 `.aedt`/`.aedtresults`」逐批清（≤20/批），预计可回收 3 GB 级。
2. **`_trash_2026-11-23`（637 KB，66 文件）已满 7 天保留期**。本报告只标注到期，**未彻底删除**——彻底删除属不可逆操作，需用户单独确认。
3. **`D:/ANSYS_Run/g4b_*.py` 等 38 个一次性脚本（约 486 KB）**：对应诊断 11-19 已结案，但结论未入账本，本轮不删；计入下周待办。
4. **账本缺口**：11-19 G4b 失败（场导出全空 + `Solutions have been invalidated`）无 I 号。建议补记 I42 后再清 `csv_g4b` 空表。

## 4. 合规声明

- 未删除任何 git 跟踪文件；未删除 `projects/results/**`；未删除 `100`（license 凭证残留，需用户单独授权）。
- 未发生「以清理为名删 fail 记录」：账本 `git diff` 为 61 insertions / 0 deletions。
- 所有删除均为可再生缓存；清理后 `pytest 655 passed / 3 skipped`、`ruff All checks passed`。
