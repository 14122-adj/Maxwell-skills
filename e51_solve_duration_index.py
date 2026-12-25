#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E51 单实例 401 点求解时长台账生成器（KEEP，2026-12-25，纯解析零 AEDT）。

数据来源与纪律
--------------
* 每条时长值来自本机 AEDT 运行日志（在证据 JSON 中仅以 ``RUN_DIR/<basename>``
  引用，不写机器绝对路径，遵守 12-25 CI 新规）+ 仓库内文档/证据逐字锚点。
* 只读磁盘、不启 AEDT、不改任何既有证据 JSON/判据/共享 store。
* 区分两档口径：``ANALYZE_OK``（求解器净时长）与 ``TOTAL``（含 build/导出开销）。
  明确纠偏：``docs/BACKLOG.md`` E34 行把 TOTAL 1082.1/1041.0/1010.7s 标作
  ``ANALYZE_OK``，原始日志实为 1064.7/1024.6/994.6s。
* 区分两类分母：``skew_slice_solve``（1 次 401 点切片求解）与 ``design_case``
  （1 个 3 片斜槽完整设计点）；§0 的 17–30 min / 39 case/天以切片为单位，
  不得把 39 当实测达标，也不得与 E46 的 3 次切片/天混称设计 case。

用法
----
    python e51_solve_duration_index.py            # 生成/刷新证据 JSON
    python e51_solve_duration_index.py --check    # 只做锚点与自洽核验，不写盘
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

_HERE = Path(__file__).resolve().parent
OUT = _HERE / "projects" / "results" / "ipm8p48s" / "e51_solve_duration_2026-12-25.json"

BACKLOG = "docs/BACKLOG.md"
DAILY = "docs/DAILY_LESSONS.md"
E34_JSON = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E38_JSON = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E49_JSON = "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json"
CAPSULE_JSON = "projects/results/ipm8p48s/capsule_a_noload_check.json"
M4_STEADY_JSON = "projects/results/ipm8p48s/spm_m4_start_spm_t065c8_steady.json"
M4_START_JSON = "projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json"
E46_JSON = "projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json"

S0_ANCHOR = "AEDT 单实例，单次 401 点 17–30 min；24h 连续理论 39"
E46_ANCHOR = "case/天=**3 次 401 点 FEA 求解/天**"
E34_DOC_ANCHOR = "ANALYZE_OK 1082.1/1041.0/1010.7s"
E38_DOC_ANCHOR = "ANALYZE_OK（1018.5/1047.5/1063.7 s）"
E49_DOC_ANCHOR = "s0 2115.9s / s1 2109.3s / s2 干净重跑 1911.4s"
CAPSULE_DOC_ANCHOR = "1395.8 / 1576.5 / 1809.8 s"
E34_BUILD_ANCHOR = "VALIDATE_OK（36.0/38.4/40.4s"
E49_FAIL_ANCHOR = "10.5s 留档"

# (entry_id, case_id, phase, slice, analyze_ok_s, total_s, evidence_path,
#  secondary_evidence, doc_anchor, log_ref, log_analyze_ok, log_total, note)
RAW_ENTRIES = [
    # --- E34 Top-1 空载三片：文档把 TOTAL 误标 ANALYZE_OK ---
    ("E34_noload_s0", "E34_noload", "SOLVE_401", 0, 1064.7, 1082.1, BACKLOG, E34_JSON,
     E34_DOC_ANCHOR, "RUN_DIR/spm_m2_e34_t096a083c7_skew075_s0.log",
     "ANALYZE_OK 1064.7s", "TOTAL 1082.1s",
     "BACKLOG E34 行 ANALYZE_OK 1082.1/1041.0/1010.7s 实为 TOTAL，净求解 1064.7s"),
    ("E34_noload_s1", "E34_noload", "SOLVE_401", 1, 1024.6, 1041.0, BACKLOG, E34_JSON,
     E34_DOC_ANCHOR, "RUN_DIR/spm_m2_e34_t096a083c7_skew075_s1.log",
     "ANALYZE_OK 1024.6s", "TOTAL 1041.0s",
     "BACKLOG E34 行该值实为 TOTAL（文档误标 ANALYZE_OK），净求解 1024.6s"),
    ("E34_noload_s2", "E34_noload", "SOLVE_401", 2, 994.6, 1010.7, BACKLOG, E34_JSON,
     E34_DOC_ANCHOR, "RUN_DIR/spm_m2_e34_t096a083c7_skew075_s2.log",
     "ANALYZE_OK 994.6s", "TOTAL 1010.7s",
     "BACKLOG E34 行该值实为 TOTAL（文档误标 ANALYZE_OK），净求解 994.6s"),
    # --- E38 Top-1 负载三片：文档与日志 ANALYZE_OK 逐字一致 ---
    ("E38_load_s0", "E38_load", "SOLVE_401", 0, 1018.5, 1024.6, BACKLOG, E38_JSON,
     E38_DOC_ANCHOR, "RUN_DIR/spm_m3_solve_e38_t096a083c7_i13481_s0.log",
     "ANALYZE_OK 1018.5s", "TOTAL 1024.6s", "文档 ANALYZE_OK 与日志逐字一致"),
    ("E38_load_s1", "E38_load", "SOLVE_401", 1, 1047.5, 1053.8, BACKLOG, E38_JSON,
     E38_DOC_ANCHOR, "RUN_DIR/spm_m3_solve_e38_t096a083c7_i13481_s1.log",
     "ANALYZE_OK 1047.5s", "TOTAL 1053.8s", "文档 ANALYZE_OK 与日志逐字一致"),
    ("E38_load_s2", "E38_load", "SOLVE_401", 2, 1063.7, 1070.0, BACKLOG, E38_JSON,
     E38_DOC_ANCHOR, "RUN_DIR/spm_m3_solve_e38_t096a083c7_i13481_s2.log",
     "ANALYZE_OK 1063.7s", "TOTAL 1070.0s", "文档 ANALYZE_OK 与日志逐字一致"),
    # --- E49 Top-1 全损耗三片（6 条 Transient 导出，超 §0 30 min 上界）---
    ("E49_full_loss_s0", "E49_full_loss", "SOLVE_401", 0, 2115.9, None, BACKLOG, E49_JSON,
     E49_DOC_ANCHOR, "RUN_DIR/e49_full_loss_s0.log", "ANALYZE_OK 2115.9s", None,
     "6 条 Transient 导出，日志无 TOTAL 行；35.27 min > §0 上界 30 min"),
    ("E49_full_loss_s1", "E49_full_loss", "SOLVE_401", 1, 2109.3, None, BACKLOG, E49_JSON,
     E49_DOC_ANCHOR, "RUN_DIR/e49_full_loss_s1.log", "ANALYZE_OK 2109.3s", None,
     "6 条 Transient 导出，日志无 TOTAL 行；35.16 min > §0 上界 30 min"),
    ("E49_full_loss_s2", "E49_full_loss", "SOLVE_401", 2, 1911.4, 1923.3, BACKLOG, E49_JSON,
     E49_DOC_ANCHOR, "RUN_DIR/e49_full_loss_s2.log", "ANALYZE_OK 1911.4s", "TOTAL 1923.3s",
     "s2 原工程 ANALYZE_FAIL 10.5s 留档后换新工程 M3_e49i134r_s2.aedt 干净重跑；31.86 min > 30 min"),
    # --- E57 平衡点 A（capsule）空载三片：文档记 TOTAL，日志含净求解 ---
    ("E57_capsule_a_s0", "E57_capsule_a_noload", "SOLVE_401", 0, 1379.9, 1395.8,
     DAILY, CAPSULE_JSON, CAPSULE_DOC_ANCHOR,
     "RUN_DIR/spm_m2_capsule_a_t096a083c7_skew075_s0.log",
     "ANALYZE_OK 1379.9s", "TOTAL 1395.8s", "DAILY_LESSONS 记 TOTAL 1395.8s，净求解 1379.9s"),
    ("E57_capsule_a_s1", "E57_capsule_a_noload", "SOLVE_401", 1, 1559.7, 1576.5,
     DAILY, CAPSULE_JSON, CAPSULE_DOC_ANCHOR,
     "RUN_DIR/spm_m2_capsule_a_t096a083c7_skew075_s1.log",
     "ANALYZE_OK 1559.7s", "TOTAL 1576.5s", "DAILY_LESSONS 记 TOTAL 1576.5s，净求解 1559.7s"),
    ("E57_capsule_a_s2", "E57_capsule_a_noload", "SOLVE_401", 2, 1786.3, 1809.8,
     DAILY, CAPSULE_JSON, CAPSULE_DOC_ANCHOR,
     "RUN_DIR/spm_m2_capsule_a_t096a083c7_skew075_s2.log",
     "ANALYZE_OK 1786.3s", "TOTAL 1809.8s",
     "DAILY_LESSONS 记 TOTAL 1809.8s（30.16 min 超带），净求解 1786.3s"),
    # --- M4 稳态 1 次 + 三片斜槽起动（0.5 ms 步长，401 点）---
    ("M4_steady_s0", "M4_steady", "SOLVE_401", 0, 1209.6, 1217.2,
     M4_STEADY_JSON, None, None,
     "RUN_DIR/spm_m4_solve_spm_t065c8_steady.log",
     "ANALYZE_OK 1209.6s", "TOTAL 1217.2s",
     "仓库内无时长文本锚点，证据路径为关联结果 JSON；0.5 ms 步长与 M3 0.05 ms 口径不混用"),
    ("M4_start_s0", "M4_skew_start", "SOLVE_401", 0, 1015.8, 1021.8,
     M4_START_JSON, None, None,
     "RUN_DIR/spm_m4_solve_spm_t065c8_skew075_start_s0.log",
     "ANALYZE_OK 1015.8s", "TOTAL 1021.8s", "三片斜槽起动第 1 片"),
    ("M4_start_s1", "M4_skew_start", "SOLVE_401", 1, 943.5, 950.7,
     M4_START_JSON, None, None,
     "RUN_DIR/spm_m4_solve_spm_t065c8_skew075_start_s1.log",
     "ANALYZE_OK 943.5s", "TOTAL 950.7s", "三片斜槽起动第 2 片"),
    ("M4_start_s2", "M4_skew_start", "SOLVE_401", 2, 1053.5, 1059.6,
     M4_START_JSON, None, None,
     "RUN_DIR/spm_m4_solve_spm_t065c8_skew075_start_s2.log",
     "ANALYZE_OK 1053.5s", "TOTAL 1059.6s", "三片斜槽起动第 3 片"),
    # --- BUILD / VALIDATE 建模耗时（非 401 点求解，独立 phase）---
    ("E34_build_s0", "E34_noload", "BUILD_VALIDATE", 0, None, 36.0, DAILY, E34_JSON,
     E34_BUILD_ANCHOR, "RUN_DIR/spm_m1_e34_t096a083c7_skew075_s0.log",
     None, "TOTAL 36.0s", "M1 建模+几何校验 VALIDATE_OK"),
    ("E34_build_s1", "E34_noload", "BUILD_VALIDATE", 1, None, 38.4, DAILY, E34_JSON,
     E34_BUILD_ANCHOR, "RUN_DIR/spm_m1_e34_t096a083c7_skew075_s1.log",
     None, "TOTAL 38.4s", "M1 建模+几何校验 VALIDATE_OK"),
    ("E34_build_s2", "E34_noload", "BUILD_VALIDATE", 2, None, 40.4, DAILY, E34_JSON,
     E34_BUILD_ANCHOR, "RUN_DIR/spm_m1_e34_t096a083c7_skew075_s2.log",
     None, "TOTAL 40.4s", "M1 建模+几何校验 VALIDATE_OK"),
    ("E38_build_s0", "E38_load", "BUILD_VALIDATE", 0, None, 30.3, DAILY, E38_JSON,
     None, "RUN_DIR/spm_m3_build_e38_t096a083c7_i13481_s0.log",
     None, "TOTAL 30.3s", "M3 build VALIDATE_OK"),
    ("E38_build_s1", "E38_load", "BUILD_VALIDATE", 1, None, 28.7, DAILY, E38_JSON,
     None, "RUN_DIR/spm_m3_build_e38_t096a083c7_i13481_s1.log",
     None, "TOTAL 28.7s", "M3 build VALIDATE_OK；DAILY 文写 ≈36s，以日志实读 28.7s 为准"),
    ("E38_build_s2", "E38_load", "BUILD_VALIDATE", 2, None, 30.0, DAILY, E38_JSON,
     None, "RUN_DIR/spm_m3_build_e38_t096a083c7_i13481_s2.log",
     None, "TOTAL 30.0s", "M3 build VALIDATE_OK；DAILY 文写 ≈36s，以日志实读 30.0s 为准"),
    ("E57_build_s0", "E57_capsule_a_noload", "BUILD_VALIDATE", 0, None, 35.5, BACKLOG,
     CAPSULE_JSON, None, "RUN_DIR/spm_m1_capsule_a_t096a083c7_skew075_s0.log",
     None, "TOTAL 35.5s", "平衡点 A M1 建模 VALIDATE_OK"),
    ("E57_build_s1", "E57_capsule_a_noload", "BUILD_VALIDATE", 1, None, 40.7, BACKLOG,
     CAPSULE_JSON, None, "RUN_DIR/spm_m1_capsule_a_t096a083c7_skew075_s1.log",
     None, "TOTAL 40.7s", "平衡点 A M1 建模 VALIDATE_OK"),
    ("E57_build_s2", "E57_capsule_a_noload", "BUILD_VALIDATE", 2, None, 47.2, BACKLOG,
     CAPSULE_JSON, None, "RUN_DIR/spm_m1_capsule_a_t096a083c7_skew075_s2.log",
     None, "TOTAL 47.2s", "平衡点 A M1 建模 VALIDATE_OK"),
    # --- 失败留档：不计入实测达标 ---
    ("E49_fail_s2", "E49_full_loss", "ANALYZE_FAIL", 2, None, 19.5, BACKLOG, E49_JSON,
     E49_FAIL_ANCHOR, "RUN_DIR/e49_full_loss_s2.log.fail_20261224_165126",
     "ANALYZE_FAIL 10.5s", "TOTAL 19.5s",
     "原工程半截求解状态致 Missing data to continue solution process；留档不删，不计入达标统计"),
]

DESIGN_CASES = {
    "E34_noload": ("E34_noload", "E34_build_s", 3),
    "E38_load": ("E38_load", "E38_build_s", 3),
    "E49_full_loss": ("E49_full_loss", None, 3),
    "E57_capsule_a_noload": ("E57_capsule_a_noload", "E57_build_s", 3),
}


def entries_from_raw() -> list[dict]:
    out = []
    for (eid, cid, phase, slc, ana, tot, ev, sec, anchor, logref,
         log_ana, log_tot, note) in RAW_ENTRIES:
        overhead = None
        if ana is not None and tot is not None and phase == "SOLVE_401":
            overhead = round(tot - ana, 4)
        out.append({
            "entry_id": eid, "case_id": cid, "phase": phase,
            "denominator_class": "skew_slice_solve" if phase == "SOLVE_401" else phase.lower(),
            "slice": slc, "analyze_ok_s": ana, "total_s": tot,
            "overhead_s": overhead,
            "within_17_30_min": (1020.0 <= ana <= 1800.0) if ana is not None else None,
            "evidence_path": ev, "secondary_evidence": sec,
            "doc_anchor": anchor, "log_ref": logref,
            "log_analyze_ok_verbatim": log_ana, "log_total_verbatim": log_tot,
            "note": note,
        })
    return out


def recompute_summary(entries: list[dict]) -> dict:
    solve = [e for e in entries if e["phase"] == "SOLVE_401"]
    ana = [e["analyze_ok_s"] for e in solve if e["analyze_ok_s"] is not None]
    tot = [e["total_s"] for e in solve if e["total_s"] is not None]
    phases = {}
    for e in entries:
        phases[e["phase"]] = phases.get(e["phase"], 0) + 1
    by_case = {}
    for e in solve:
        d = by_case.setdefault(e["case_id"], [])
        if e["analyze_ok_s"] is not None:
            d.append(e["analyze_ok_s"])
    case_solve = {k: round(sum(v), 4) for k, v in by_case.items()}
    design = {}
    by_id = {e["entry_id"]: e for e in entries}
    for cname, (solve_cid, build_prefix, n_slices) in DESIGN_CASES.items():
        s_vals = by_case.get(solve_cid, [])
        build_vals = []
        if build_prefix:
            build_vals = [by_id[f"{build_prefix}{i}"]["total_s"]
                          for i in range(n_slices)
                          if f"{build_prefix}{i}" in by_id]
        total_s = round(sum(s_vals) + sum(build_vals), 4)
        design[cname] = {
            "n_slices": len(s_vals), "solve_sum_s": round(sum(s_vals), 4),
            "build_sum_s": round(sum(build_vals), 4), "design_case_s": total_s,
            "design_case_min": round(total_s / 60.0, 4),
            "theoretical_24h_design_cases": round(86400.0 / total_s, 4),
        }
    return {
        "n_entries": len(entries),
        "n_by_phase": phases,
        "n_solve_401": len(solve),
        "analyze_ok_min_s": min(ana), "analyze_ok_max_s": max(ana),
        "analyze_ok_mean_s": round(sum(ana) / len(ana), 4),
        "total_min_s": min(tot), "total_max_s": max(tot),
        "n_within_17_30_min": sum(1020.0 <= v <= 1800.0 for v in ana),
        "n_over_30_min": sum(v > 1800.0 for v in ana),
        "n_under_17_min": sum(v < 1020.0 for v in ana),
        "n_total_over_30_min": sum(v > 1800.0 for v in tot),
        "n_no_repo_anchor": sum(e["doc_anchor"] is None for e in entries),
        "n_doc_label_mismatch": sum(e["entry_id"].startswith("E34_noload_s") for e in solve),
        "n_failure_excluded": phases.get("ANALYZE_FAIL", 0),
        "case_solve_sum_s": case_solve,
        "design_cases": design,
    }


def verify_repo_links(entries: list[dict], root: Path = _HERE) -> list[str]:
    issues = []
    for e in entries:
        for key in ("evidence_path", "secondary_evidence"):
            p = e.get(key)
            if p is None:
                continue
            if Path(p).is_absolute() or ":/" in str(p) or "\\" in str(p):
                issues.append(f"{e['entry_id']} {key} 非仓库相对路径: {p}")
            elif not (root / p).is_file():
                issues.append(f"{e['entry_id']} {key} 不存在: {p}")
        anchor = e.get("doc_anchor")
        if anchor:
            ev = root / e["evidence_path"]
            if ev.is_file() and anchor not in ev.read_text(encoding="utf-8"):
                issues.append(f"{e['entry_id']} 锚点未在 {e['evidence_path']} 逐字命中: {anchor}")
        logref = str(e["log_ref"])
        if not logref.startswith("RUN_DIR/") or ":/" in logref or "\\" in logref:
            issues.append(f"{e['entry_id']} log_ref 非 RUN_DIR/<basename> 规范: {logref}")
    for anchor, path in ((S0_ANCHOR, BACKLOG), (E46_ANCHOR, DAILY)):
        p = root / path
        if not p.is_file() or anchor not in p.read_text(encoding="utf-8"):
            issues.append(f"§0 锚点漂移: {path} 缺 {anchor}")
    return issues


def build_index(root: Path = _HERE) -> dict:
    entries = entries_from_raw()
    summary = recompute_summary(entries)
    claim_range = [round(1440.0 / 30.0, 4), round(1440.0 / 17.0, 4)]
    implied_min = round(1440.0 / 39.0, 4)
    return {
        "case": "E51_solve_duration_ledger",
        "stage": "E51",
        "date": "2026-12-25",
        "purpose": "单实例 401 点求解时长台账与 §0 case/天上限口径校验；纯解析零 AEDT、只读",
        "source_doc": BACKLOG,
        "source_section": "§0 诚实的能力口径（先看这个，避免自欺）",
        "run_dir_note": "RUN_DIR 为本机 AEDT 运行目录（仓库外）；仅以 RUN_DIR/<basename> 引用，禁止写机器绝对路径",
        "section0_claim": {
            "anchor": S0_ANCHOR,
            "anchor_path": BACKLOG,
            "declared_min_minutes": 17.0,
            "declared_max_minutes": 30.0,
            "declared_theoretical_cases_per_day": 39,
            "band_implied_range_per_day": claim_range,
            "theoretical_39_implied_minutes_per_case": implied_min,
            "theory_in_declared_band": False,
            "theory_is_measured_achievement": False,
            "verdict": "SELF_INCONSISTENT_DENOMINATOR_MIX",
        },
        "denominators": {
            "skew_slice_solve": "1 次 401 点 Transient 求解（单切片/单工况）；§0 的 17–30 min 与 39 case/天以此为单位",
            "design_case": "1 个完整设计点（3 片斜槽切片 + M1/M3 build + 求解 + CSV 逐点平均 + 判据对照）",
            "slices_per_design_case": 3,
            "e46_anchor": E46_ANCHOR,
            "e46_anchor_path": DAILY,
            "e46_claim": "3 次 401 点 FEA 求解/天 = 1 个设计 case/天（E34 12-18 / E38 12-21 各 3 片）",
            "theoretical_39_slices_to_design_cases": round(39 / 3, 4),
            "ratio_slice_to_design_case": 3,
        },
        "entries": entries,
        "summary": summary,
        "section0_inconsistencies": [
            {
                "id": "S0_THEORY_VS_BAND",
                "detail": "39 case/天隐含 36.9231 min/次，超出声明的 17–30 min 带；带内理论应为 48.0–84.7059 次/天",
            },
            {
                "id": "S0_SLICE_VS_DESIGN_CASE",
                "detail": "39 以切片求解为单位（39/3=13 设计 case/天，与目标 12–16 吻合）；E46 的 3 次切片/天=1 设计 case/天，不是 3 个设计 case/天",
            },
            {
                "id": "S0_FULL_LOSS_OVER_BAND",
                "detail": "E49 6 条 Transient 全损耗 2115.9/2109.3/1911.4 s（31.86–35.27 min）全部 >30 min；3 片合计 6136.6 s=102.28 min，24h 换算仅 14.079 设计 case/天",
            },
            {
                "id": "E34_DOC_LABEL_MISMATCH",
                "detail": "BACKLOG E34 行 ANALYZE_OK 1082.1/1041.0/1010.7s 实为 TOTAL，净 ANALYZE_OK 为 1064.7/1024.6/994.6s（虚高 17.4/16.4/16.1s）",
            },
        ],
        "hard_checks_expected": [
            "S0_39_VS_BAND_RECOMPUTED", "DENOMINATOR_SEPARATED",
            "THEORY_NOT_CLAIMED_AS_MEASURED", "ALL_ENTRIES_EVIDENCE_LINKED",
            "NO_MACHINE_ABSOLUTE_PATHS", "SUMMARY_RECOMPUTED",
            "E34_TOTAL_VS_ANALYZE_OK_CORRECTED", "OVER_BAND_NOT_HIDDEN",
            "E46_CASE_PER_DAY_NOT_DESIGN_CASE", "FAILURE_EXCLUDED_FROM_MEASURED",
        ],
        "note": "所有时长逐项带仓库内证据路径与外部 RUN_DIR 日志引用；E34/E38/E49/capsule A/M4 均只读核对；不把理论换算当实测达标，不改 §0 判据、不改既有证据 JSON、不 --freeze。",
    }


def plot_ledger(idx: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    entries = [e for e in idx["entries"] if e["phase"] == "SOLVE_401"]
    design = idx["summary"]["design_cases"]
    s0 = idx["section0_claim"]
    fig, axes = plt.subplots(1, 3, figsize=(17.4, 5.4), dpi=180)
    fig.suptitle("E51 单实例 401 点求解时长台账与 §0 case/天口径核验（2026-12-25）",
                 fontsize=13, fontweight="bold")

    # Panel A: 各切片净求解时长
    ax = axes[0]
    labels = [f"{e['entry_id'].replace('_', ' ')}" for e in entries]
    vals = [e["analyze_ok_s"] for e in entries]
    colors = ["#2b6cb0" if 1020 <= v <= 1800 else ("#c53030" if v > 1800 else "#dd6b20")
              for v in vals]
    ax.barh(range(len(vals)), vals, color=colors, height=0.72)
    ax.set_yticks(range(len(vals)), [s.replace(" ", "") for s in labels], fontsize=6.0)
    ax.invert_yaxis()
    for x, c, ls in ((1020.0, "#2f855a", "--"), (1800.0, "#c53030", "--"),
                     (1440.0 / 39.0 * 60.0, "#6b46c1", ":")):
        ax.axvline(x, color=c, linestyle=ls, linewidth=1.2)
    ax.text(1020, -1.2, "17 min", color="#2f855a", fontsize=7, ha="center")
    ax.text(1800, -1.2, "30 min", color="#c53030", fontsize=7, ha="center")
    ax.text(1440 / 39 * 60, len(vals) - 0.3, "39 隐含 36.92 min",
            color="#6b46c1", fontsize=7, ha="right")
    ax.set_xlabel("ANALYZE_OK 净求解时长 [s]")
    ax.set_title("A  16 次 401 点切片求解（9 带内 / 3 超带 / 4 不足）")
    ax.grid(axis="x", alpha=0.25)

    # Panel B: 完整设计 case 合计时长与 24h 换算
    ax = axes[1]
    names = list(design.keys())
    mins = [design[k]["design_case_min"] for k in names]
    rate = [design[k]["theoretical_24h_design_cases"] for k in names]
    x = range(len(names))
    ax.bar(x, mins, color="#3182ce", width=0.56, label="设计 case 合计 [min]")
    ax.set_ylabel("完整设计 case 合计时长 [min]", color="#2b6cb0")
    ax.set_xticks(list(x), [n.replace("_", "\n") for n in names], fontsize=7)
    for i, (m, r) in enumerate(zip(mins, rate)):
        ax.text(i, m + 1.4, f"{m:.1f} min\n24h 换算 {r:.2f} 设计 case",
                ha="center", fontsize=7)
    ax.set_ylim(0, max(mins) * 1.28)
    ax.set_title("B  3 片斜槽设计 case（含 build）非 17–30 min")
    ax.grid(axis="y", alpha=0.25)

    # Panel C: case/天口径对照
    ax = axes[2]
    bands = s0["band_implied_range_per_day"]
    bars = [
        ("§0 带下界 (30 min)", bands[0], "#90cdf4"),
        ("§0 带上界 (17 min)", bands[1], "#90cdf4"),
        ("§0 声称 39 切片/天", 39, "#805ad5"),
        ("39 切片 ÷ 3 = 13 设计", 39 / 3, "#ed8936"),
        ("E46 实测 3 切片 = 1 设计", 1, "#c53030"),
    ]
    ax.barh(range(len(bars)), [b[1] for b in bars],
            color=[b[2] for b in bars], height=0.62)
    ax.set_yticks(range(len(bars)), [b[0] for b in bars], fontsize=8)
    ax.invert_yaxis()
    for i, (_, v, _) in enumerate(bars):
        ax.text(v + 1.0, i, f"{v:.2f}", va="center", fontsize=8)
    ax.axvline(12, color="#2f855a", linestyle="--", linewidth=1.0)
    ax.axvline(16, color="#2f855a", linestyle="--", linewidth=1.0)
    ax.text(14, -0.75, "§0 目标 12–16", color="#2f855a", fontsize=7, ha="center")
    ax.set_xlabel("换算 case / 天（理论换算 ≠ 实测达标）")
    ax.set_title("C  分母混用：39 隐含 36.92 min 超出 17–30 min")
    ax.grid(axis="x", alpha=0.25)

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="E51 401 点求解时长台账生成器（只读核验）")
    ap.add_argument("--check", action="store_true", help="只做锚点核验，不写盘")
    ap.add_argument("--plot", action="store_true", help="生成 dpi180 三面板图")
    args = ap.parse_args(argv)
    idx = build_index()
    issues = verify_repo_links(idx["entries"])
    if issues:
        for s in issues:
            print("ISSUE:", s)
        return 1
    if args.check:
        print(f"E51 CHECK OK: {idx['summary']['n_entries']} entries, "
              f"SOLVE_401={idx['summary']['n_solve_401']}, issues=0")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"E51 INDEX OK: {OUT.relative_to(_HERE).as_posix()} "
          f"({idx['summary']['n_entries']} entries, "
          f"SOLVE_401={idx['summary']['n_solve_401']})")
    if args.plot:
        png = _HERE / "projects" / "results" / "figures" / "2026-12-25" / "e51_solve_duration.png"
        plot_ledger(idx, png)
        print(f"E51 PLOT OK: {png.relative_to(_HERE).as_posix()} (dpi180)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
