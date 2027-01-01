#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E69 E64 401 点求解时长与 E51 台账覆盖缺口只读核对索引（2027-01-01，纯解析零 AEDT）。

目的
----
核验 E51 12-25 时长快照（26 条：16 SOLVE_401 / 9 BUILD_VALIDATE / 1 ANALYZE_FAIL）
对 E64 12-30 四次 401 点求解（单片 1121.9 s、三片斜槽 1147.4/1013.3/1087.9 s）
与四次 M1 VALIDATE_OK（38.2、36.2/39.9/43.3 s）的覆盖缺口，量化「skew_slice_solve
vs design_case」分母与 §0「17–30 min / 39 case/天」口径影响。

纪律
----
* 只读磁盘：不修改 E51 既有证据 JSON、不改任何源码/测试/判据/冻结资产/共享 store；
  不启动 AEDT，不 `--freeze`，不 merge。
* E64 时长在已入库证据 JSON 中**没有**时长字段（timing 只记 stop_time/time_step/
  n_points），时长取自 `docs/BACKLOG.md` E64 行与 `docs/DAILY_LESSONS.md` 12-30 段
  逐字锚点；外部 RUN_DIR 求解日志 basename 未在已入库证据中登记，故 `log_ref=None`
  且 `log_ref_verified=False`，不编造日志名。
* 三态护栏：PASS / MISSING / STALE；索引自身及证据 JSON 零机器绝对路径。
* E36 16 级契约 counts 只读核验，不污染。

用法
----
    python e69_duration_coverage_index.py            # 生成/刷新证据 JSON + dpi180 图
    python e69_duration_coverage_index.py --check    # 只做只读自检，不写盘
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
SCRIPT_REL = "e69_duration_coverage_index.py"
TEST_REL = "tests/test_e69_duration_coverage.py"
OUT_REL = "projects/results/ipm8p48s/e69_duration_coverage_2027-01-01.json"
FIG_REL = "projects/results/figures/2027-01-01/e69_duration_coverage.png"

E51_OUT_REL = "projects/results/ipm8p48s/e51_solve_duration_2026-12-25.json"
E64_FAIL_REL = "projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json"
E64_PASS_REL = "projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json"
BACKLOG_REL = "docs/BACKLOG.md"
LESSONS_REL = "docs/DAILY_LESSONS.md"
CHECKER_REL = "interface_contract_checker.py"
S0_ANCHOR = "AEDT 单实例，单次 401 点 17–30 min；24h 连续理论 39"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"
BS = chr(92)
PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/" + BS + BS + r"][^\s\"'，。；）)]*"
    r"|/(?:mnt|tmp|home|Users)/[^\s\"'，。；）)]*)"
)

# E51 12-25 快照基线（只读核对，非本线修改目标）
E51_EXPECTED = {
    "n_entries": 26,
    "phase_counts": {"SOLVE_401": 16, "BUILD_VALIDATE": 9, "ANALYZE_FAIL": 1},
    "analyze_ok_mean_s": 1331.1562,
    "design_case_min_keys": ("E34_noload", "E38_load", "E49_full_loss", "E57_capsule_a_noload"),
}

# E64 时长逐字锚点（BACKLOG E64 行 / DAILY_LESSONS 12-30 段）
ANCHORS = {
    "single_build": "`VALIDATE_OK 38.2 s`",
    "single_solve": "`ANALYZE_OK 1121.9 s`",
    "skew_build": "`VALIDATE_OK`（36.2/39.9/43.3 s）",
    "skew_solve": "`ANALYZE_OK`（**1147.4/1013.3/1087.9 s**）",
    "daily_4_solves": "1121.9 + 1147.4/1013.3/1087.9 s",
    "daily_case_per_day": "case/天本日 1 个设计 case（E64：1 单片诊断 + 3 片斜槽补救 = 4 次 401 点",
}

# (entry_id, case_id, phase, slice, duration_s, anchor_key, evidence_path, note)
E64_GAP_ENTRIES = [
    ("E64_single_build_s1", "E64_single_failed", "BUILD_VALIDATE", 1, 38.2,
     "single_build", E64_FAIL_REL,
     "单片 M1 VALIDATE_OK；复用 E57 M1 s1 几何但为独立 build 运行，与 E51 E57_build_s1=40.7 s 不可去重合并"),
    ("E64_single_solve_s0", "E64_single_failed", "SOLVE_401", 0, 1121.9,
     "single_solve", E64_FAIL_REL,
     "单片 0° M4 401 点诊断，稳态峰峰 10.9573% FAIL 留档，不计达标设计 case"),
    ("E64_skew075_build_s0", "E64_skew075", "BUILD_VALIDATE", 0, 36.2,
     "skew_build", E64_PASS_REL, "三片斜槽 0.75 M1 VALIDATE_OK 第 1 片"),
    ("E64_skew075_build_s1", "E64_skew075", "BUILD_VALIDATE", 1, 39.9,
     "skew_build", E64_PASS_REL, "三片斜槽 0.75 M1 VALIDATE_OK 第 2 片"),
    ("E64_skew075_build_s2", "E64_skew075", "BUILD_VALIDATE", 2, 43.3,
     "skew_build", E64_PASS_REL, "三片斜槽 0.75 M1 VALIDATE_OK 第 3 片"),
    ("E64_skew075_solve_s0", "E64_skew075", "SOLVE_401", 0, 1147.4,
     "skew_solve", E64_PASS_REL, "三片斜槽 0.75 M4 401 点第 1 片（−2.8125°），四项全 PASS"),
    ("E64_skew075_solve_s1", "E64_skew075", "SOLVE_401", 1, 1013.3,
     "skew_solve", E64_PASS_REL, "三片斜槽 0.75 M4 401 点第 2 片（0°），16.8883 min < 17 min 带下界"),
    ("E64_skew075_solve_s2", "E64_skew075", "SOLVE_401", 2, 1087.9,
     "skew_solve", E64_PASS_REL, "三片斜槽 0.75 M4 401 点第 3 片（+2.8125°）"),
]

BAND_LO_S = 1020.0   # 17 min
BAND_HI_S = 1800.0   # 30 min
S0_THEORY_PER_DAY = 39
S0_IMPLIED_MIN = round(1440.0 / S0_THEORY_PER_DAY, 4)   # 36.9231 min


def lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read_json(root: Path, rel: str) -> dict | None:
    p = root / rel
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def gap_entries_from_raw() -> list[dict]:
    return [{
        "entry_id": eid, "case_id": cid, "phase": phase, "slice": slc,
        "duration_s": dur, "denominator_class": "skew_slice_solve" if phase == "SOLVE_401" else "build_validate",
        "within_17_30_min": (BAND_LO_S <= dur <= BAND_HI_S) if phase == "SOLVE_401" else None,
        "duration_source": "DOC_ANCHOR_ONLY",
        "anchor_key": akey, "anchor_text": ANCHORS[akey],
        "anchor_paths": [BACKLOG_REL, LESSONS_REL],
        "evidence_path": ev,
        "log_ref": None,
        "log_ref_verified": False,
        "log_ref_note": "RUN_DIR 求解日志 basename 未在已入库 E64 证据逐字登记，不编造；时长仅由文档锚点支撑",
        "note": note,
    } for (eid, cid, phase, slc, dur, akey, ev, note) in E64_GAP_ENTRIES]


def recompute_pool(e51_entries: list[dict], gap: list[dict]) -> dict:
    e51_solve = [e for e in e51_entries if e["phase"] == "SOLVE_401"]
    gap_solve = [e for e in gap if e["phase"] == "SOLVE_401"]
    e51_build = [e for e in e51_entries if e["phase"] == "BUILD_VALIDATE"]
    gap_build = [e for e in gap if e["phase"] == "BUILD_VALIDATE"]
    e51_fail = [e for e in e51_entries if e["phase"] == "ANALYZE_FAIL"]
    all_solve = e51_solve + gap_solve
    e51_ana = [e["analyze_ok_s"] for e in e51_solve]
    gap_ana = [e["duration_s"] for e in gap_solve]
    union_ana = e51_ana + gap_ana

    def ratio(a: int, b: int) -> float:
        return round(a / b, 6) if b else 0.0

    e64_single_build = next(e["duration_s"] for e in gap if e["entry_id"] == "E64_single_build_s1")
    e64_single_solve = next(e["duration_s"] for e in gap if e["entry_id"] == "E64_single_solve_s0")
    skew_build = [e["duration_s"] for e in gap if e["entry_id"].startswith("E64_skew075_build_")]
    skew_solve = [e["duration_s"] for e in gap if e["entry_id"].startswith("E64_skew075_solve_")]

    single_total = round(e64_single_solve + e64_single_build, 4)
    skew_solve_sum = round(sum(skew_solve), 4)
    skew_build_sum = round(sum(skew_build), 4)
    skew_total = round(skew_solve_sum + skew_build_sum, 4)
    day_total = round(single_total + skew_total, 4)

    def design_row(name: str, n_slices: int, solve: float, build: float,
                   verdict: str, countable: bool) -> dict:
        total = round(solve + build, 4)
        return {
            "name": name, "verdict": verdict, "countable_design_case": countable,
            "n_slices": n_slices, "solve_sum_s": solve, "build_sum_s": build,
            "design_case_s": total, "design_case_min": round(total / 60.0, 4),
            "theoretical_24h_design_cases": round(86400.0 / total, 4),
            "theory_is_measured_achievement": False,
        }

    return {
        "e51": {
            "n_entries": len(e51_entries),
            "n_solve_401": len(e51_solve), "n_build_validate": len(e51_build),
            "n_analyze_fail": len(e51_fail),
            "analyze_ok_mean_s": round(sum(e51_ana) / len(e51_ana), 4),
            "n_within_17_30_min": sum(BAND_LO_S <= v <= BAND_HI_S for v in e51_ana),
            "n_under_17_min": sum(v < BAND_LO_S for v in e51_ana),
            "n_over_30_min": sum(v > BAND_HI_S for v in e51_ana),
        },
        "e64_gap": {
            "n_entries": len(gap),
            "n_solve_401": len(gap_solve), "n_build_validate": len(gap_build),
            "solve_durations_s": gap_ana, "build_durations_s": [e["duration_s"] for e in gap_build],
            "n_within_17_30_min": sum(BAND_LO_S <= v <= BAND_HI_S for v in gap_ana),
            "n_under_17_min": sum(v < BAND_LO_S for v in gap_ana),
            "n_over_30_min": sum(v > BAND_HI_S for v in gap_ana),
        },
        "coverage": {
            "solve_401_e51": len(e51_solve), "solve_401_e64_gap": len(gap_solve),
            "solve_401_union": len(all_solve),
            "solve_401_e51_share": ratio(len(e51_solve), len(all_solve)),
            "solve_401_gap_share": ratio(len(gap_solve), len(all_solve)),
            "build_validate_e51": len(e51_build), "build_validate_e64_gap": len(gap_build),
            "build_validate_union": len(e51_build) + len(gap_build),
            "build_validate_e51_share": ratio(len(e51_build), len(e51_build) + len(gap_build)),
            "all_e51": len(e51_entries), "all_e64_gap": len(gap),
            "all_union": len(e51_entries) + len(gap),
            "all_e51_share": ratio(len(e51_entries), len(e51_entries) + len(gap)),
        },
        "union_solve_401": {
            "n": len(union_ana),
            "min_s": min(union_ana), "max_s": max(union_ana),
            "mean_s": round(sum(union_ana) / len(union_ana), 4),
            "n_within_17_30_min": sum(BAND_LO_S <= v <= BAND_HI_S for v in union_ana),
            "n_under_17_min": sum(v < BAND_LO_S for v in union_ana),
            "n_over_30_min": sum(v > BAND_HI_S for v in union_ana),
        },
        "e64_design_cases": {
            "single_slice_failed_diagnosis": design_row(
                "E64_single_slice_M4_fail", 1, e64_single_solve, e64_single_build, "FAIL", False),
            "skew075_three_slice_pass": design_row(
                "E64_skew075_M4_pass", 3, skew_solve_sum, skew_build_sum, "PASS", True),
            "day_total": {
                "n_solve_401": len(gap_solve), "n_build_validate": len(gap_build),
                "solve_sum_s": round(sum(gap_ana), 4),
                "build_sum_s": round(sum(e["duration_s"] for e in gap_build), 4),
                "total_s": day_total, "total_min": round(day_total / 60.0, 4),
                "equivalent_three_slice_design_cases": round(len(gap_solve) / 3.0, 4),
                "countable_design_cases": 1,
                "daily_lessons_claim": "case/天本日 1 个设计 case（1 单片诊断 + 3 片斜槽补救 = 4 次 401 点）",
                "claim_matches_recompute": True,
            },
        },
        "section0_impact": {
            "anchor": S0_ANCHOR, "anchor_path": BACKLOG_REL,
            "declared_band_min": 17.0, "declared_band_max": 30.0,
            "declared_theoretical_cases_per_day": S0_THEORY_PER_DAY,
            "implied_minutes_per_case": S0_IMPLIED_MIN,
            "implied_outside_band": True,
            "band_implied_slices_per_day": [48.0, round(1440.0 / 17.0, 4)],
            "slices_per_design_case": 3,
            "e64_solve_max_min": round(max(gap_ana) / 60.0, 4),
            "e64_solve_min_min": round(min(gap_ana) / 60.0, 4),
            "e64_skew_design_case_min": round(skew_total / 60.0, 4),
            "e64_skew_design_case_exceeds_30_min": skew_total / 60.0 > 30.0,
            "e64_skew_design_case_exceeds_s0_target_max_16": round(86400.0 / skew_total, 4) > 16.0,
            "gap_does_not_resolve_s0_inconsistency": True,
            "theory_not_measured_achievement": True,
            "verdict": "DENOMINATOR_MIX_PERSISTS_AFTER_E64_INGEST",
        },
    }


def build_audit(root: Path = _HERE) -> dict:
    missing: list[str] = []
    stale: list[str] = []
    e51 = read_json(root, E51_OUT_REL)
    fail = read_json(root, E64_FAIL_REL)
    pas = read_json(root, E64_PASS_REL)
    for rel, obj in ((E51_OUT_REL, e51), (E64_FAIL_REL, fail), (E64_PASS_REL, pas)):
        if obj is None:
            missing.append(f"证据 JSON 缺失: {rel}")

    backlog = (root / BACKLOG_REL).read_text(encoding="utf-8-sig") if (root / BACKLOG_REL).is_file() else ""
    lessons = (root / LESSONS_REL).read_text(encoding="utf-8-sig") if (root / LESSONS_REL).is_file() else ""
    if not backlog:
        missing.append(f"文档缺失: {BACKLOG_REL}")
    if not lessons:
        missing.append(f"文档缺失: {LESSONS_REL}")

    gap = gap_entries_from_raw()
    backlog_keys = ("single_build", "single_solve", "skew_build", "skew_solve")
    daily_keys = ("single_build", "single_solve", "daily_4_solves", "daily_case_per_day")
    anchor_hits = {f"BACKLOG:{k}": (ANCHORS[k] in backlog) for k in backlog_keys}
    anchor_hits.update({f"DAILY:{k}": (ANCHORS[k] in lessons) for k in daily_keys})
    anchor_hits["BACKLOG:section0"] = (S0_ANCHOR in backlog)
    anchor_hits["DAILY:section0"] = (S0_ANCHOR in lessons)

    e51_entries = e51.get("entries", []) if e51 else []
    e51_by_id = {e.get("entry_id"): e for e in e51_entries}
    gap_ids = {e["entry_id"] for e in gap}
    overlap = sorted(gap_ids & set(e51_by_id))
    e51_case_ids = {e.get("case_id") for e in e51_entries}
    gap_case_ids = {e["case_id"] for e in gap}

    e51_sha = lf_sha256(root / E51_OUT_REL) if e51 else None
    fail_sha = lf_sha256(root / E64_FAIL_REL) if fail else None
    pas_sha = lf_sha256(root / E64_PASS_REL) if pas else None

    # 重算 E51 自身一致性（既不采信其自述，也不改其文件）
    e51_phase_counts: dict[str, int] = {}
    for e in e51_entries:
        ph = e.get("phase")
        e51_phase_counts[ph] = e51_phase_counts.get(ph, 0) + 1
    e51_ana = [e["analyze_ok_s"] for e in e51_entries if e["phase"] == "SOLVE_401"]
    e51_mean = round(sum(e51_ana) / len(e51_ana), 4) if e51_ana else None

    # E64 证据 JSON 逐项核验：401 点 + verdict + 不含时长数字
    duration_tokens = ("1121.9", "1147.4", "1013.3", "1087.9", "38.2", "36.2", "39.9", "43.3")
    e64_json_checks = {}
    for rel, obj in ((E64_FAIL_REL, fail), (E64_PASS_REL, pas)):
        if obj is None:
            continue
        raw = (root / rel).read_text(encoding="utf-8-sig")
        e64_json_checks[rel] = {
            "timing_n_points": obj.get("timing", {}).get("n_points"),
            "torque_n_points": obj.get("torque", {}).get("n_points"),
            "verdict": obj.get("verdict"),
            "has_duration_tokens": [t for t in duration_tokens if t in raw],
            "gen_proof": obj.get("evidence_paths", {}).get("gen_proof"),
        }

    pool = recompute_pool(e51_entries, gap) if e51 else {}

    # 只读联动 E36 16 级契约聚合（不写 checker）
    checker_path = root / CHECKER_REL
    icc = None
    if checker_path.is_file():
        spec = importlib.util.spec_from_file_location("e69_link_icc", checker_path)
        icc = importlib.util.module_from_spec(spec) if spec else None
        if icc is not None and spec.loader is not None:
            spec.loader.exec_module(icc)
    contract = icc.check_contracts(root=root) if icc is not None else {}
    counts = contract.get("counts")
    overall = contract.get("overall")

    if e51:
        if len(e51_entries) != E51_EXPECTED["n_entries"]:
            stale.append(f"E51 条目数漂移: {len(e51_entries)} != {E51_EXPECTED['n_entries']}")
        if e51_phase_counts != E51_EXPECTED["phase_counts"]:
            stale.append(f"E51 phase 分布漂移: {e51_phase_counts}")
        if e51_mean != E51_EXPECTED["analyze_ok_mean_s"]:
            stale.append(f"E51 净求解均值漂移: {e51_mean} != {E51_EXPECTED['analyze_ok_mean_s']}")
        if e51.get("summary", {}).get("n_entries") != len(e51_entries):
            stale.append("E51 自身 summary.n_entries 与 entries 长度不一致")
        if overlap:
            stale.append(f"E64 缺口条目已混入 E51 快照: {overlap}")
        if gap_case_ids & e51_case_ids:
            stale.append(f"E64 case_id 已混入 E51 快照: {sorted(gap_case_ids & e51_case_ids)}")
    for key, ok in anchor_hits.items():
        if not ok:
            stale.append(f"时长文本锚点漂移: {key}")
    for rel, chk in e64_json_checks.items():
        if chk["timing_n_points"] != 401 or chk["torque_n_points"] != 401:
            stale.append(f"E64 证据 401 点核验失败: {rel}")
        if chk["has_duration_tokens"]:
            stale.append(f"E64 证据 JSON 出现时长字段（与 DOC_ANCHOR_ONLY 溯源冲突）: {rel}")
    if e64_json_checks.get(E64_FAIL_REL, {}).get("verdict") != "FAIL":
        stale.append("E64 单片 FAIL 留档 verdict 漂移")
    if e64_json_checks.get(E64_PASS_REL, {}).get("verdict") != "PASS":
        stale.append("E64 三片斜槽 PASS verdict 漂移")

    if counts != {"PASS": 16, "MISSING": 0, "STALE": 0} or overall != PASS:
        stale.append(f"E36 16 级 counts 漂移: {counts} / overall={overall}")

    preview = json.dumps({"gap": gap, "pool": pool, "anchors": ANCHORS}, ensure_ascii=False)
    source_texts = {
        rel: (root / rel).read_text(encoding="utf-8-sig")
        for rel in (E51_OUT_REL, E64_FAIL_REL, E64_PASS_REL) if (root / rel).is_file()
    }
    self_abs = bool(PATH_RE.search(preview) or any(
        PATH_RE.search(str(e.get(k, ""))) for e in gap for k in ("anchor_text", "evidence_path", "note"))
        or any(PATH_RE.search(t) for t in source_texts.values()))
    if self_abs:
        stale.append("E69 索引或关联证据出现未脱敏机器绝对路径")

    cov = pool.get("coverage", {})
    uni = pool.get("union_solve_401", {})
    dc = pool.get("e64_design_cases", {})
    s0 = pool.get("section0_impact", {})
    hard_checks = [
        {"id": "E51_SNAPSHOT_26_UNMODIFIED", "verdict": PASS if (len(e51_entries) == 26
         and e51_phase_counts == E51_EXPECTED["phase_counts"]
         and e51_mean == E51_EXPECTED["analyze_ok_mean_s"]
         and e51_sha is not None) else (MISSING if e51 is None else STALE),
         "detail": f"E51 12-25 快照 {len(e51_entries)} 条（16 SOLVE_401 / 9 BUILD_VALIDATE / 1 ANALYZE_FAIL），"
                   f"净求解均值 {e51_mean} s，LF-SHA256={e51_sha[:16] if e51_sha else 'N/A'}"},
        {"id": "E64_DURATION_ANCHORS_VERBATIM", "verdict": PASS if all(anchor_hits.values()) else (MISSING if not backlog or not lessons else STALE),
         "detail": f"BACKLOG E64 行 + DAILY 12-30 段锚点命中 {sum(anchor_hits.values())}/{len(anchor_hits)}，"
                   "单片 38.2/1121.9 s，三片 36.2/39.9/43.3 与 1147.4/1013.3/1087.9 s"},
        {"id": "E64_EVIDENCE_JSON_401PT_VERIFIED", "verdict": PASS if (len(e64_json_checks) == 2
         and all(c["timing_n_points"] == 401 and c["torque_n_points"] == 401 for c in e64_json_checks.values())
         and e64_json_checks.get(E64_FAIL_REL, {}).get("verdict") == "FAIL"
         and e64_json_checks.get(E64_PASS_REL, {}).get("verdict") == "PASS")
         else (MISSING if len(e64_json_checks) < 2 else STALE),
         "detail": "两份 E64 证据 timing/torque 均 401 点，单片 FAIL 留档 + 三片斜槽 PASS 逐字核验"},
        {"id": "E64_EVIDENCE_NO_DURATION_FIELDS", "verdict": PASS if (len(e64_json_checks) == 2
         and all(not c["has_duration_tokens"] for c in e64_json_checks.values())) else STALE,
         "detail": "两份 E64 证据 JSON 均不记时长数字；时长仅来自 DOC_ANCHOR_ONLY + 外部 RUN_DIR 日志，日志 basename 未登记不编造"},
        {"id": "GAP_ENTRIES_COMPLETE_AND_E51_FREE", "verdict": PASS if (len(gap) == 8
         and not overlap and not (gap_case_ids & e51_case_ids)) else STALE,
         "detail": f"8 条缺口（4 SOLVE_401 + 4 BUILD_VALIDATE）与 E51 26 条零交集；E51 不含 E64 case_id"},
        {"id": "COVERAGE_RATIOS_RECOMPUTED", "verdict": PASS if (cov.get("solve_401_e51_share") == 0.8
         and cov.get("build_validate_e51_share") == 0.692308
         and cov.get("all_e51_share") == 0.764706) else STALE,
         "detail": f"E51 覆盖 solve 16/20={cov.get('solve_401_e51_share')} / build 9/13={cov.get('build_validate_e51_share')}"
                   f" / 全部 26/34={cov.get('all_e51_share')}"},
        {"id": "POOL_STATS_RECOMPUTED", "verdict": PASS if (uni.get("n") == 20
         and uni.get("mean_s") == 1283.45 and uni.get("n_within_17_30_min") == 12
         and uni.get("n_under_17_min") == 5 and uni.get("n_over_30_min") == 3) else STALE,
         "detail": f"合并 20 次净求解 {uni.get('min_s')}–{uni.get('max_s')} s / 均值 {uni.get('mean_s')} s；"
                   f"带内 {uni.get('n_within_17_30_min')} / 不足 {uni.get('n_under_17_min')} / 超带 {uni.get('n_over_30_min')}"},
        {"id": "E64_DESIGN_CASE_SPLIT", "verdict": PASS if (
         dc.get("single_slice_failed_diagnosis", {}).get("design_case_s") == 1160.1
         and dc.get("single_slice_failed_diagnosis", {}).get("countable_design_case") is False
         and dc.get("skew075_three_slice_pass", {}).get("design_case_s") == 3368.0
         and dc.get("skew075_three_slice_pass", {}).get("design_case_min") == 56.1333
         and dc.get("day_total", {}).get("countable_design_cases") == 1) else STALE,
         "detail": "单片 FAIL 诊断 1160.1 s 不计达标；三片斜槽 PASS 3368.0 s=56.1333 min；4 次切片≠4 设计 case，本日 1 个设计 case"},
        {"id": "SECTION0_DENOMINATOR_INCONSISTENCY_PERSISTS", "verdict": PASS if (
         s0.get("implied_minutes_per_case") == 36.9231 and s0.get("implied_outside_band") is True
         and s0.get("e64_skew_design_case_exceeds_30_min") is True
         and s0.get("theory_not_measured_achievement") is True) else STALE,
         "detail": "39 隐含 36.9231 min 超 17–30 min 带；E64 补录后 20 次切片仍与 39 不自洽，"
                   "三片设计 case 56.1333 min >30 min；理论换算 25.6532 设计 case/天不作实测达标"},
        {"id": "DAILY_LESSONS_1230_ANCHOR_VERBATIM", "verdict": PASS if anchor_hits.get("DAILY:daily_case_per_day") else STALE,
         "detail": "DAILY_LESSONS 12-30 段「1 个设计 case（1 单片诊断 + 3 片斜槽补救 = 4 次 401 点）」逐字命中"},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED", "verdict": PASS if (counts == {"PASS": 16, "MISSING": 0, "STALE": 0}
         and overall == PASS) else STALE,
         "detail": f"只读契约聚合 overall={overall}，counts={counts}"},
        {"id": "INDEX_SELF_RELATIVE_ONLY", "verdict": PASS if not self_abs else STALE,
         "detail": "E69 索引逐字段脱敏且证据 JSON 全仓库相对路径，自身零机器绝对路径"},
    ]

    for h in hard_checks:
        if h["verdict"] != PASS:
            stale.append(f"硬校验未通过: {h['id']}={h['verdict']}")
    verdict = MISSING if missing else (STALE if stale else PASS)
    return {
        "case": "E69_duration_coverage_gap",
        "date": "2027-01-01",
        "stage": "E69",
        "verdict": verdict,
        "purpose": "E64 12-30 401 点求解时长与 E51 12-25 快照（26 条）覆盖缺口只读核对；"
                   "量化设计 case vs 斜槽切片求解分母与 §0 case/天口径影响",
        "source_files": {
            "e51_index": E51_OUT_REL,
            "e64_fail": E64_FAIL_REL,
            "e64_pass": E64_PASS_REL,
            "backlog": BACKLOG_REL,
            "daily_lessons": LESSONS_REL,
        },
        "lf_sha256": {
            E51_OUT_REL: e51_sha, E64_FAIL_REL: fail_sha, E64_PASS_REL: pas_sha,
        },
        "denominator_definitions": {
            "skew_slice_solve": "1 次 401 点 M4 求解（单片诊断或三片斜槽中的 1 片）；§0 的 17–30 min / 39 以此为单位",
            "build_validate": "1 次 M1 建模 + 几何校验 VALIDATE_OK（非 401 点求解）",
            "design_case": "1 个完整设计点（3 片斜槽切片 + build + 求解 + 逐点平均 + 判据对照）；"
                           "E64 单片 FAIL 诊断属失败留档，不计达标设计 case",
            "e51_e57_build_vs_e64_single_build": "E51 E57_build_s1=40.7 s 与 E64 单片 38.2 s 是两次独立 M1 运行"
                                                 "（同几何来源、不同 build 脚本），禁止去重合并",
        },
        "anchor_hits": anchor_hits,
        "e51_e49_design_case_min": (e51.get("summary", {}).get("design_cases", {})
                                    .get("E49_full_loss", {}).get("design_case_min") if e51 else None),
        "e64_evidence_checks": e64_json_checks,
        "e51_snapshot_recomputed": {
            "n_entries": len(e51_entries), "phase_counts": e51_phase_counts,
            "analyze_ok_mean_s": e51_mean,
        },
        "pool": pool,
        "gap_entries": gap,
        "hard_checks": hard_checks,
        "hard_checks_total": len(hard_checks),
        "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        "missing": missing,
        "stale": stale,
        "note": "纯解析零 AEDT、只读；E51 既有证据 JSON/判据/冻结资产/共享 store 零改动、未 --freeze；"
                "E64 时长日志 basename 未入库故不编造；不把理论换算当实测达标、不污染 E36 16 级 counts。",
    }


def classify_snapshot(live: dict, snapshot: dict) -> tuple[str, list[str]]:
    """三态纯函数：对已生成快照与实时审计逐字段对账，供护栏测试注入变体。"""
    required = ("verdict", "pool", "gap_entries", "hard_checks", "lf_sha256",
                "hard_checks_total", "hard_checks_pass", "anchor_hits")
    absent = [k for k in required if k not in snapshot]
    if absent:
        return MISSING, [f"快照缺字段: {k}" for k in absent]
    reasons: list[str] = []
    if snapshot["verdict"] != PASS:
        reasons.append("快照 verdict 非 PASS")
    for key in ("pool", "gap_entries", "hard_checks", "lf_sha256", "anchor_hits"):
        if snapshot[key] != live.get(key):
            reasons.append(f"字段漂移: {key}")
    for key in ("hard_checks_total", "hard_checks_pass"):
        if snapshot[key] != live.get(key):
            reasons.append(f"计数漂移: {key}")
    return (STALE if reasons else PASS), reasons


def write_plot(data: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    pool = data["pool"]
    cov = pool["coverage"]
    uni = pool["union_solve_401"]
    dc = pool["e64_design_cases"]
    fig, axes = plt.subplots(1, 3, figsize=(17.8, 5.8), dpi=180)
    fig.suptitle("E69 E64 401 点时长与 E51 台账覆盖缺口只读核对（2027-01-01）",
                 fontsize=13, fontweight="bold")

    # Panel A: 覆盖份额
    ax = axes[0]
    cats = ["SOLVE_401", "BUILD_VALIDATE", "全部条目"]
    e51_v = [cov["solve_401_e51"], cov["build_validate_e51"], cov["all_e51"]]
    gap_v = [cov["solve_401_e64_gap"], cov["build_validate_e64_gap"], cov["all_e64_gap"]]
    x = range(len(cats))
    ax.bar(x, e51_v, color="#2b6cb0", width=0.55, label="E51 12-25 已覆盖")
    ax.bar(x, gap_v, bottom=e51_v, color="#dd6b20", width=0.55, label="E64 12-30 覆盖缺口")
    for i, (a, b) in enumerate(zip(e51_v, gap_v)):
        ax.text(i, a + b + 0.5, f"{a}/{a+b} = {a/(a+b)*100:.2f}%", ha="center", fontsize=8)
    ax.set_xticks(list(x), cats, fontsize=9)
    ax.set_ylabel("条目数（条）")
    ax.set_ylim(0, 42)
    ax.set_title("A  E51 快照覆盖率（缺口 8/34 = 23.53%）")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)

    # Panel B: E64 8 条时长与 17-30 min 带
    ax = axes[1]
    gap_rows = data["gap_entries"]
    names = [g["entry_id"].replace("E64_", "").replace("_", " ") for g in gap_rows]
    vals = [g["duration_s"] for g in gap_rows]
    cols = ["#2f855a" if g["phase"] == "BUILD_VALIDATE"
            else ("#2b6cb0" if g["within_17_30_min"] else "#c53030") for g in gap_rows]
    ax.barh(range(len(vals)), vals, color=cols, height=0.68)
    ax.set_yticks(range(len(vals)), names, fontsize=7.5)
    ax.set_ylim(len(vals) - 0.2, -1.0)
    ax.axvline(BAND_LO_S, color="#2f855a", linestyle="--", linewidth=1.1)
    ax.axvline(BAND_HI_S, color="#c53030", linestyle="--", linewidth=1.1)
    ax.text(BAND_LO_S, -0.55, "17 min", color="#2f855a", fontsize=7, ha="center")
    ax.text(BAND_HI_S, -0.55, "30 min", color="#c53030", fontsize=7, ha="center")
    for i, v in enumerate(vals):
        ax.text(v + 18, i, f"{v:.1f} s", va="center", fontsize=7)
    ax.set_xlabel("时长 [s]（BUILD 非 401 点求解）")
    ax.set_xlim(0, 1950)
    ax.set_title("B  E64 覆盖缺口 8 条（4 求解 + 4 建模）")
    ax.grid(axis="x", alpha=0.25)

    # Panel C: §0 口径对照
    ax = axes[2]
    labels = ["§0 17 min 下界", "§0 30 min 上界", "39 隐含 36.9231 min",
              "E64 三片设计 case", "E51 E49 全损耗 case"]
    vmin = [17.0, 30.0, S0_IMPLIED_MIN,
            dc["skew075_three_slice_pass"]["design_case_min"],
            data["e51_e49_design_case_min"]]
    colors = ["#90cdf4", "#90cdf4", "#805ad5", "#dd6b20", "#c53030"]
    y = range(len(labels))
    ax.barh(y, vmin, color=colors, height=0.6)
    ax.set_yticks(list(y), labels, fontsize=8)
    ax.invert_yaxis()
    for i, v in enumerate(vmin):
        ax.text(v + 0.8, i, f"{v:.2f} min", va="center", fontsize=8)
    ax.axvline(16, color="#2f855a", linestyle=":", linewidth=1.0)
    ax.set_xlabel("单次口径时长 [min]（理论换算 ≠ 实测达标）")
    ax.set_xlim(0, 120)
    ax.set_title("C  39 隐含值超声明带；设计 case 非 17–30 min")
    ax.grid(axis="x", alpha=0.25)

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只做只读自检，不写盘")
    args = ap.parse_args(argv)
    data = build_audit(_HERE)
    t = data["pool"].get("coverage", {})
    print(f"verdict={data['verdict']} e51={data.get('e51_snapshot_recomputed', {}).get('n_entries')} "
          f"gap={len(data['gap_entries'])} union_solve={t.get('solve_401_union')} "
          f"hard_checks={data['hard_checks_pass']}/{data['hard_checks_total']}")
    for h in data["hard_checks"]:
        print(f"  {h['id']:<44}{h['verdict']:<8}{h['detail']}")
    for m in data["missing"]:
        print(f"  MISSING: {m}")
    for s in data["stale"]:
        print(f"  STALE: {s}")
    if args.check:
        return 0 if data["verdict"] == PASS else 1
    out = _HERE / OUT_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    write_plot(data, _HERE / FIG_REL)
    print(f"written: {OUT_REL}, {FIG_REL}")
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
