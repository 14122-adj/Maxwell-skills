#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E36 三链接口契约一致性校验器（KEEP，2026-12-17，纯解析零 AEDT）。

职责
----
读 ``projects/results/ipm8p48s/e36_interface_contracts_YYYY-MM-DD.json`` 机器可读契约
索引 + 磁盘实际证据文件，逐条核对：

1. **字段存在性** —— 契约 required_fields[].path 在指定证据 JSON 中可 dig 到；
2. **401 行** —— row_count_field 声明的 n_points == expected_rows；external_csv_401
   若本机可读则去表头计数校验，CI 不可达记 external_unavailable 不判违例；
3. **单位标注** —— unit_path / unit_expect / scale_path / scale_expect 与证据一致；
4. **热输入口径硬校验** —— THERMAL_INPUT_TRUE_MACHINE_ONLY：C2 真机损耗
   157.0004 + 50.8380 W 必须匹配；256.52 W 只能以 LPTN 解析基线身份存在于
   thermal_summary.json，禁冒充 FEA 输入。
5. **E37 几何链维度** —— GEOMETRY_LINKAGE：从 E28 台账实读 27 条 fea_no_geometry
   断链，独立于字段级 PASS 判 geometry_linkage=MISSING；防止"A5/A6/C2 字段齐
   即 PASS"掩盖"证据无几何上游"的链路断裂。断链分档（严格四元组/命名变体/
   无字段）与 §0 有效 case 率影响一并输出。
6. **E40 判别三态维度** —— BG_DISCRIMINATION：把 E34 ``e34_discrimination`` 三态
   （CONFIRMED/PARTIAL/REFUTED）与 E32 判决线（Bg ≥ 0.713342 T）纳入机器可读
   校验。核心护栏：仅因 Bg ∈ [0.70,0.90] 原始窗 PASS 不得声称"校准判别成功"；
   必须过 E32 判决线或落 E34 校准带。三态重算、判据快照、文档锚点逐字对账。
7. **E41 Pareto 维度** —— PARETO_LINKAGE：把 E29 三目标 Pareto 前沿与相关性
   接入链 A 末级"设计→性能"级校验。核心护栏：链 A 声称"可达"须有 E29 Pareto
   证据且在声明带内（r(t_pm,Bg)=+0.998 / r(skew,齿槽)=−0.973，n=6；前沿 5/7）；
   E18 代理 357.5× 高估 verdict 必须为
   ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION，禁解析值冒充真机定量外推。
8. **E42 ingest 迁移维度** —— INGEST_MIGRATION：把 E39 的 E34 真机点 ingest
   前后对照（语料 7→8、h 0.8→0.7、可行域 113→113、判决翻转 33→34、
   Top-1 未迁移、margin 0.113288→0.117097）独立重算 delta 后与声明对账。
   核心护栏：禁"ingest 后可行域漂移/Top-1 迁移"被口头声称，禁声明带/判决线
   被放宽、禁共享 store 被写入（SHA 前后 + 磁盘三方一致）、禁 E34 判别被重判。
9. **E43 负载四项维度** —— LOAD_FOUR：把 E38 的 Top-1 负载四项真机值
   （T_avg 25.2140 / 峰峰 3.3428% / 主谐波 0.6993% / 跳变 1.3638%）与三片
   401 行字段接入链 A 末级"设计→性能"级校验。核心护栏：禁解析预筛值
   （E31 预测）冒充真机，禁 5 点凑数（csv_rows 必须 401×3），禁字段缺失仍 PASS；
   E34 空载五项/Bg 判别与 E38 负载四项口径正交不混用。
10. **E47 Top-1 合一证据链维度** —— TOP1_UNIFIED：独立重算 E34/E38 共同几何 6 项
   + 斜槽 4 项对齐、空载五项 + 负载四项判据、Bg 判别 CONFIRMED、口径正交、
   401/181 行数，并与 E45 自述逐项对账（防声明漂移）。
11. **E50 逐参覆盖度 / E51 时长台账 / E54 全损耗 Top-1 / E56 效率上界对照** ——
   四个独立维度分别固化 34 CLI 参数逐参分档、16 次 401 点 ANALYZE_OK/TOTAL 时长与
   §0「17–30 min / 39 case/天」分母纠偏、E49 3 片 ×6 条 401 行全损耗与 E13 禁混比、
   E49 vs E13 η 上界公式与 NOT_MODELLED/NOT_MEASURED 边界；均独立承载不污染 E36 16 级。

三态输出
--------
* PASS    —— 声明状态与证据一致，字段/行数/单位/口径全通过；
* MISSING —— 声明 OK/BLOCKED 但证据文件不存在，或必需字段 dig 不到；
* STALE   —— 证据存在但值漂移、单位不符、行数不符、或口径护栏被破坏。

纪律
----
* **只读**：不写、不删、不改任何既有证据 JSON；本模块只 print + 返回 report dict。
* 零 AEDT、零新依赖（标准库 json/pathlib/argparse）。
* 不 import 主线冻结脚本，不改判据、不 --freeze。
* 契约级 status=MISSING 的链 B/C 缺口（B3/B4/B5/C3）按"正确点名缺口"判 PASS，
  除非其上游证据被偷偷补齐（此时报 STALE 提示需人工更新契约）。

用法
----
    python interface_contract_checker.py                    # 默认 latest 契约
    python interface_contract_checker.py --contract <path>  # 指定契约
    python interface_contract_checker.py --json             # JSON 输出
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

DEFAULT_CONTRACT_DIR = _HERE / "projects" / "results" / "ipm8p48s"
CONTRACT_GLOB = "e36_interface_contracts_*.json"
# E37：E28 台账三处锚点（12-15 首测，冻结值；改动须显式自提新候选）
LEDGER_INDEX = "projects/results/ipm8p48s/e28_evidence_index_2026-12-15.json"
LEDGER_BOOK = "projects/results/ipm8p48s/e28_evidence_ledger_2026-12-15.json"
EXPECTED_BROKEN_N = 27
# E28 抽取器严格几何白名单：四元组 pm_t/pole_arc/cps/core_od 必须 4/4 全齐才算有几何。
# 反推自 E28 index 175 条：(4 维, True)=19、(3 维, False)=2、(0 维, False)=26。
# 3/4 不算（e21_rediagnose / spm_t045_skew075 实证），命名变体 pm_t_mm/t_pm 也不算。
STRICT_GEOM_DIMS = ("pm_t", "pole_arc", "cps", "core_od")
STRICT_GEOM_PATHS = {
    "pm_t": ("geometry.pm_t", "pm_t"),
    "pole_arc": ("geometry.pole_arc", "pole_arc"),
    "cps": ("geometry.cps", "cps"),
    "core_od": ("geometry.core_od", "core_od"),
}
VARIANT_GEOM_PATHS = ("geometry.pm_t_mm", "geometry.core_od_mm", "geometry.t_pm")
MIN_STRICT_GEOM_DIMS = 4  # E28 实测阈值：4/4 全齐，缺任一维即 has_geometry=false

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"

# E40：判别三态锚点（冻结值；改动须显式自提新候选）。来源均已 python 实读磁盘核对：
# - E32 判决线 0.713342 T = GUARD_BG[0]/(1−BG_REL_ERR) = 0.706608/0.99056
#   （docs/CLOSED_LOOP.md §6 第 158 行逐字；motor_kernel.GUARD_BG/BG_REL_ERR 未改）
# - E34 三态带 BG_BAND=(0.727278,0.741140) / BG_GUARD=(0.706608,0.891504) /
#   MIN_MARGIN_TARGET=0.111792（e34_p2_top1_noload.py 模块常量）
# - E34 实测 e34_discrimination.bg_measured_T=0.737171, verdict=CONFIRMED
# - E32 实测 flux_density.gap.b_max=0.71897746811（e32_p1_noload_check_2026-12-15.json）
E40_DECISION_LINE_T = 0.713342
E40_RAW_BG_RANGE = (0.7, 0.9)
E40_BG_BAND = (0.727278, 0.741140)
E40_BG_GUARD = (0.706608, 0.891504)
E40_MIN_MARGIN_TARGET = 0.111792
E40_E32_JSON = "projects/results/ipm8p48s/e32_p1_noload_check_2026-12-15.json"
E40_E34_JSON = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E40_CLOSED_LOOP_DOC = "docs/CLOSED_LOOP.md"
E40_DECISION_ANCHOR = "唯一判别线是真机 **Bg ≥ 0.713342 T**"
E40_RAW_WINDOW_ANCHOR = "原始窗 0.70–0.90 通过**不算**判别成功"

# E41：E29 Pareto 锚点（冻结值；改动须显式自提新候选）。来源均已 python 实读磁盘核对：
# - e29_correlation_pareto_2026-12-15.json::correlation.cells
#   t_pm->Bg r=0.99804、skew_slot->齿槽 r=-0.973208（n=6，两者 defined=True）
# - pareto.n_points=7 / n_front=5 / len(front)=5 / len(dominated)=2
# - e18_guardrail.overestimate_x=357.54、verdict=ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION
# - docs/MULTIPHYSICS_INTERFACES.md 链 A §4 "可达" + §0 "357.5×" 护栏
E41_E29_JSON = "projects/results/ipm8p48s/e29_correlation_pareto_2026-12-15.json"
E41_E30_DOC = "docs/MULTIPHYSICS_INTERFACES.md"
E41_R_TPM_BG = 0.99804
E41_R_SKEW_COG = -0.973208
E41_CORR_N = 6
E41_CORR_TOL = 1e-4  # 声明带 +0.998/-0.973 的舍入余量；实值 0.99804/-0.973208
E41_PARETO_N_POINTS = 7
E41_PARETO_N_FRONT = 5
E41_E18_OVERESTIMATE_X = 357.54
E41_E18_MIN_OVERESTIMATE_X = 100  # E29 checks[2] limit：代理证伪高估须 ≥100×
E41_PROXY_VERDICT = "ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION"
E41_CHAIN_A_REACH_ANCHOR = "**可达**（Bg/BEMF/齿槽/B_yoke/T/η 均有 401 点真机）"
E41_PROXY_ANCHOR = "解析代理只可排序、不可定量外推"
E41_E18_ANCHOR = "357.5×"

# E42：E39 ingest 迁移锚点（冻结值；改动须显式自提新候选）。来源均已 python 实读磁盘核对：
# - e39_e34_ingest_2026-12-20.json::before/after/delta/guards（12-20 临时 store 前后对照）
# - 语料 7→8、h 0.8→0.7、可行域 113→113(+0)、判决翻转 33→34(+1)、
#   Top-1 设计四元组未迁移、top1.min_margin 0.113288→0.117097
# - 声明带/判决线取 E39 guards 快照，与 motor_kernel.py 模块常量逐字对账
# - 共享 store SHA 2644d9b5... 前后一致且等于磁盘实测（本轮零改动）
# - docs/CLOSED_LOOP.md §6 判别口径锚点（第 158 行）ingest 前后不漂移
E42_E39_JSON = "projects/results/ipm8p48s/e39_e34_ingest_2026-12-20.json"
E42_STORE_JSON = "projects/results/ipm8p48s/e31_calibration_store.json"
E42_CLOSED_LOOP_DOC = "docs/CLOSED_LOOP.md"
E42_N_CORPUS_BEFORE = 7
E42_N_CORPUS_AFTER = 8
E42_H_BEFORE = 0.8
E42_H_AFTER = 0.7
E42_FEASIBLE_BEFORE = 113
E42_FEASIBLE_AFTER = 113
E42_FLIP_BEFORE = 33
E42_FLIP_AFTER = 34
E42_TOP1_DESIGN = (0.96, 0.83, 7, 0.75)
E42_MARGIN_BEFORE = 0.113288
E42_MARGIN_AFTER = 0.117097
E42_STORE_SHA256 = "2644d9b537542bef7e7c43606f39b7cae96087244bf6bab8a2fc6b99ca7cb428"
E42_DECLARED_BANDS = {"bg": 0.00944, "bemf": 0.01602, "b_tooth": 0.02, "b_yoke": 0.02}
E42_GUARD_BG = (0.706608, 0.891504)
E42_GUARD_BEMF = (119.89036, 142.6771)
E42_E34_VERDICT = "CONFIRMED"
E42_DECISION_ANCHOR = "唯一判别线是真机 **Bg ≥ 0.713342 T**"
E42_RAW_WINDOW_ANCHOR = "原始窗 0.70–0.90 通过**不算**判别成功"
E42_STORE_ANCHOR = "`--ingest` 的 store 落在"
E42_FLOAT_TOL = 1e-9

# E43：负载四项真机接入锚点（冻结值；改动须显式自提新候选）。来源 python 实读磁盘核对：
# - E38 证据 e38_top1_load_rediagnose_2026-12-21.json：torque 四值/csv_rows/checks/
#   geometry(t_pm/pole_arc/cps)+skew.slot/excitation.imax_a/e34Core；SHA a23906b8...
# - E38 prescreen e38_top1_load_prescreen_2026-12-19.json::inputs.e31_pred_bemf_v
#   =137.1832 V（E31 校准预测），真机 BEMF=137.61519375449498 V；防预测冒充真机。
# - 判据真源 ipm_skew_slices.check_wave（E38 未改）：T_avg 22.5–27.5 / pp≤10 /
#   主谐波≤5 / 跳变≤15，四项字段名实读 checks[].name 冻结。
# - 文档锚点 docs/DAILY_LESSONS.md 12-21 段「T_avg 25.2140 N·m」+「四项全 PASS」。
E43_E38_JSON = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E43_PRESCREEN_JSON = "projects/results/ipm8p48s/e38_top1_load_prescreen_2026-12-19.json"
E43_DAILY_DOC = "docs/DAILY_LESSONS.md"
E43_T_AVG = 25.214
E43_PP_PCT = 3.3428
E43_HARM_PCT = 0.6993
E43_JUMP_PCT = 1.3638
E43_FOUR_KEYS = ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct")
E43_FOUR_NAMES = ("T_avg ∈ 22.5–27.5", "pp ≤ 10% T_avg",
                  "主谐波 ≤ 5% T_avg", "跳变 ≤ 15% T_avg")
E43_CRITERIA = {"t_avg_range": (22.5, 27.5), "pp_max_pct": 10.0,
                "harmonic_max_pct": 5.0, "jump_max_pct": 15.0}
E43_CSV_ROWS = (401, 401, 401)
E43_TOP1_DESIGN = (0.96, 0.83, 7, 0.75)  # t_pm/pole_arc/cps/skew_slot
E43_IMAX_A = 13.481054
E43_E34_BEMF_V = 137.61519375449498  # E34 真机（非 E31 预测 137.1832）
E43_PRED_BEMF_V = 137.1832  # E31 校准预测，禁冒充真机填 FEA
E43_E34_CORE = "PASS"
E43_E34_DISC = "CONFIRMED"
E43_E34_BG_T = 0.737171  # E34 真机 Bg（落 E40 带 [0.727278,0.741140] 内，非 band 下限）
E43_BASELINES_NM = {"E21": 25.2261, "E27": 25.1686, "E20": None}
E43_FLOAT_TOL = 1e-6
E43_ANCHOR_T = "T_avg 25.2140 N·m"
E43_ANCHOR_PASS = "四项全 PASS"


def latest_contract(contract_dir: Path = DEFAULT_CONTRACT_DIR) -> Path:
    """按文件名排序取最新契约索引（同日多份取字典序末位）。"""
    candidates = sorted(contract_dir.glob(CONTRACT_GLOB))
    if not candidates:
        raise FileNotFoundError(f"未找到契约索引 {CONTRACT_GLOB} @ {contract_dir}")
    return candidates[-1]


def load_contract(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dig(obj: object, dotted: str) -> tuple[bool, object]:
    """点路径下钻；支持 dict 数字字符串键与 list 索引。返回 (found, value)。"""
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            elif part.isdigit() and str(part) in cur:
                cur = cur[str(part)]
            else:
                return False, None
        elif isinstance(cur, list):
            if part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def _value_match(actual: object, field: dict) -> bool:
    """值匹配：数值走 tol，字符串走 prefix/exact，其余严格相等。"""
    if "expected" not in field:
        return True
    expected = field["expected"]
    if expected is None:
        return actual is None
    if isinstance(expected, bool) or isinstance(actual, bool):
        return actual is expected
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        tol = field.get("tol")
        if tol is not None:
            return abs(float(actual) - float(expected)) <= float(tol)
        return actual == expected
    if isinstance(expected, str) and isinstance(actual, str):
        if field.get("match") == "prefix":
            return actual.startswith(expected)
        return actual == expected
    return actual == expected


def _load_json(root: Path, rel: str) -> object | None:
    p = root / rel
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _count_data_rows(path: Path) -> int | None:
    """去空行计数；第一行按表头剔除。文件不存在返回 None。"""
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        rows = [line for line in fh if line.strip()]
    return max(0, len(rows) - 1)


def check_stage(stage: dict, root: Path) -> dict:
    """核对单个 stage，返回 {stage_id, chain, verdict, expected_status, issues[], checks}。"""
    stage_id = stage["stage_id"]
    declared = stage["status"]
    issues: list[str] = []
    checks: dict = {
        "fields_checked": 0,
        "fields_ok": 0,
        "row_check": "n/a",
        "unit_check": "n/a",
        "hard_check": "n/a",
    }
    evidence = stage.get("evidence_json")

    # 声明缺口级：证据本应不存在；若被补齐则 STALE 提示更新契约。
    if declared == MISSING:
        if evidence is None and not stage.get("required_fields"):
            return _row(stage_id, PASS, declared, ["缺口正确点名（无证据 JSON，符合 E30）"], checks)
        if evidence and (root / evidence).is_file():
            return _row(stage_id, STALE, declared,
                        [f"声明 MISSING 但证据文件已存在: {evidence} —— 需人工更新契约"], checks)
        return _load_ok_or_missing(root, stage, declared)

    if not evidence:
        return {
            "stage_id": stage_id, "verdict": MISSING, "declared_status": declared,
            "issues": ["声明非 MISSING 但无 evidence_json"], "checks": {},
        }

    primary = _load_json(root, evidence)
    if primary is None:
        return {
            "stage_id": stage_id, "verdict": MISSING,
            "declared_status": declared,
            "issues": [f"证据文件不存在: {evidence}"], "checks": {},
        }

    cache: dict[str, object] = {evidence: primary}
    verdict = PASS

    for field in stage.get("required_fields", []):
        src = field.get("file", evidence)
        if src not in cache:
            cache[src] = _load_json(root, src)
        obj = cache[src]
        checks["fields_checked"] += 1
        if obj is None:
            issues.append(f"字段源不存在: {src}")
            verdict = MISSING
            continue
        found, actual = dig(obj, field["path"])
        if not found:
            issues.append(f"缺字段: {src}::{field['path']}")
            verdict = MISSING
            continue
        if not _value_match(actual, field):
            issues.append(
                f"值漂移: {src}::{field['path']} 实际={actual!r} 期望={field.get('expected')!r}"
            )
            verdict = STALE
            continue
        # 单位标注核对（证据内显式 unit / scale 字段）
        unit_bad = []
        if "unit_expect" in field:
            up = field.get("unit_path")
            if not up:
                unit_bad.append("声明 unit_expect 但缺 unit_path")
            else:
                ufound, uactual = dig(obj, up)
                if not ufound or uactual != field["unit_expect"]:
                    unit_bad.append(f"{up}={uactual!r} != {field['unit_expect']!r}")
        if "scale_expect" in field:
            sp = field.get("scale_path")
            if not sp:
                unit_bad.append("声明 scale_expect 但缺 scale_path")
            else:
                sfound, sactual = dig(obj, sp)
                if not sfound or abs(float(sactual) - float(field["scale_expect"])) > 1e-12:
                    unit_bad.append(f"{sp}={sactual!r} != {field['scale_expect']!r}")
        if unit_bad:
            issues.append("单位标注不符: " + "; ".join(unit_bad))
            verdict = STALE
        else:
            checks["fields_ok"] += 1

    # 401 行：JSON 内声明的 n_points
    row_field = stage.get("row_count_field")
    if row_field:
        found, actual = dig(primary, row_field)
        expected_rows = stage.get("expected_rows")
        if not found or actual != expected_rows:
            issues.append(
                f"401 行不符: {evidence}::{row_field}={actual!r} != {expected_rows!r}"
            )
            verdict = STALE
            checks["row_check"] = f"FAIL actual={actual!r}"
        else:
            checks["row_check"] = f"OK {actual} 行"

    # 仓库外 CSV：本机可读则去表头计数；CI 不可达不判违例
    for key in ("external_csv_401", "external_csv_spatial"):
        ext = stage.get(key)
        if not ext:
            continue
        n = _count_data_rows(Path(ext["path"]))
        expect = ext.get("data_rows")
        if n is None:
            checks.setdefault("external_notes", []).append(f"external_unavailable: {ext['path']}")
        elif n != expect:
            issues.append(f"外部 CSV 行数不符: {ext['path']} data_rows={n} != {expect}")
            verdict = STALE
        else:
            checks.setdefault("external_notes", []).append(f"external_ok {key} {n} 行")

    return _row(stage_id, verdict, declared, issues, checks)


def _load_ok_or_missing(root: Path, stage: dict, declared: str) -> dict:
    """MISSING 级但 required_fields 非空时的兜底核对。"""
    evidence = stage.get("evidence_json")
    if not evidence or (root / evidence).is_file():
        return _row(stage["stage_id"], PASS, declared, ["缺口（证据不可读，符合声明）"], {})
    return _row(stage["stage_id"], MISSING, declared, [f"证据文件缺失: {evidence}"], {})


def _row(stage_id: str, verdict: str, declared: str, issues: list[str], checks: dict) -> dict:
    return {
        "stage_id": stage_id,
        "verdict": verdict,
        "declared_status": declared,
        "issues": issues,
        "checks": checks,
    }


def check_hard_checks(contract: dict, root: Path) -> list[dict]:
    """核对口径硬校验项（当前实现 THERMAL_INPUT_TRUE_MACHINE_ONLY）。"""
    out: list[dict] = []
    for hc in contract.get("hard_checks", []):
        issues: list[str] = []
        verdict = PASS
        src = hc.get("true_machine_source", {})
        obj = _load_json(root, src.get("json", "")) if src.get("json") else None
        if obj is None:
            issues.append(f"真机口径源不存在: {src.get('json')}")
            verdict = MISSING
        else:
            for f in src.get("fields", []):
                found, actual = dig(obj, f["path"])
                if not found:
                    issues.append(f"缺真机字段: {f['path']}")
                    verdict = MISSING
                elif not _value_match(actual, f):
                    issues.append(
                        f"真机口径漂移: {f['path']}={actual!r} != {f.get('expected')!r}"
                    )
                    verdict = STALE
        forb = hc.get("forbidden_as_fea", {})
        fobj = _load_json(root, forb.get("json", "")) if forb.get("json") else None
        if fobj is None:
            issues.append(f"解析口径源不存在: {forb.get('json')}")
            if verdict != STALE:
                verdict = MISSING
        else:
            found, val = dig(fobj, forb["value_field"])
            if not found or not _value_match(val, {"expected": forb["expected"]}):
                issues.append(
                    f"解析基线值漂移: {forb['value_field']}={val!r} != {forb['expected']!r}"
                )
                verdict = STALE
            mfound, method = dig(fobj, forb["method_field"])
            if not mfound or forb["method_must_contain"] not in str(method):
                issues.append(
                    f"解析基线口径丢失: {forb['method_field']}={method!r} "
                    f"不含 {forb['method_must_contain']!r}（不得被标为 FEA）"
                )
                verdict = STALE
        out.append({
            "id": hc.get("id"), "verdict": verdict, "issues": issues,
        })
    return out


def strict_geom_dims(obj: object) -> set[str]:
    """按 E28 严格白名单返回命中的几何维度（pm_t/pole_arc/cps/core_od）。"""
    hit: set[str] = set()
    if not isinstance(obj, dict):
        return hit
    for dim in STRICT_GEOM_DIMS:
        for path in STRICT_GEOM_PATHS[dim]:
            found, val = dig(obj, path)
            if found and val is not None:
                hit.add(dim)
                break
    return hit


def variant_geom_fields(obj: object) -> dict[str, object]:
    """命名变体字段（pm_t_mm/core_od_mm/t_pm）——不算严格几何，但需如实分档。"""
    out: dict[str, object] = {}
    if not isinstance(obj, dict):
        return out
    for path in VARIANT_GEOM_PATHS:
        found, val = dig(obj, path)
        if found and val is not None:
            out[path] = val
    return out


def check_geometry_linkage(root: Path = _HERE) -> dict:
    """E37 维度：从 E28 台账实读 27 条 fea_no_geometry，核几何链断链。

    与 E36 字段级 stage 判定独立：A5/A6/C2 可因字段齐全判 PASS，但其证据
    若属 E28 的 27 条断链（几何四元组未 4/4），几何链维度仍判 MISSING。

    三态：
    * PASS    —— 27 条全部几何链断（严格四元组 <4/4），缺口正确点名；
    * MISSING —— 台账锚点数与 index 实读的 fea_no_geometry 条数不符；
    * STALE   —— 某条被补成 4/4 全齐（冒充有几何上游）或磁盘文件丢失。
    """
    idx_path = root / LEDGER_INDEX
    book_path = root / LEDGER_BOOK
    if not idx_path.is_file() or not book_path.is_file():
        return {
            "verdict": MISSING,
            "issues": [f"E28 台账文件缺失: {LEDGER_INDEX} / {LEDGER_BOOK}"],
            "broken": [], "counts": {}, "section0": {},
        }
    idx = json.loads(idx_path.read_text(encoding="utf-8-sig"))
    book = json.loads(book_path.read_text(encoding="utf-8-sig"))

    records = idx.get("records", [])
    broken_rows = [r for r in records if r.get("kind") == "fea_no_geometry"]
    issues: list[str] = []
    verdict = PASS

    # 锚点逐字对账：E28 index 条数 / ledger 三处声明 / 任务书 27
    anchors = {
        "index_fea_no_geometry": len(broken_rows),
        "book_by_kind": book.get("corpus", {}).get("by_kind", {}).get("fea_no_geometry"),
        "book_n_fea_without_geometry": book.get("corpus", {}).get("n_fea_without_geometry"),
        "book_valid_case_rate": book.get("valid_case_rate", {}).get("n_fea_without_geometry"),
    }
    for k, v in anchors.items():
        if v != EXPECTED_BROKEN_N:
            issues.append(f"E28 锚点漂移 {k}={v!r} != {EXPECTED_BROKEN_N}")
            verdict = MISSING

    broken: list[dict] = []
    for r in broken_rows:
        rel = r.get("path", "")
        obj = _load_json(root, rel)
        dims = sorted(strict_geom_dims(obj)) if obj is not None else []
        variants = variant_geom_fields(obj) if obj is not None else {}
        # E28 判据：严格四元组 4/4 才算有几何；<4 即断链。
        has_strict_geometry = len(dims) >= MIN_STRICT_GEOM_DIMS
        if obj is None:
            issues.append(f"断链证据磁盘丢失: {rel}")
            verdict = STALE
        elif has_strict_geometry:
            issues.append(f"断链被偷补成 4/4 全齐几何（冒充几何上游）: {rel} dims={dims}")
            verdict = STALE
        if r.get("has_geometry") is not False:
            issues.append(f"E28 标 has_geometry 非 false: {rel}={r.get('has_geometry')!r}")
            verdict = STALE
        if r.get("fingerprint") is not None:
            issues.append(f"断链意外带 fingerprint: {rel}")
            verdict = STALE
        # 分档：严格几何维数 + 命名变体（如实标注，不掩盖）
        if len(dims) >= MIN_STRICT_GEOM_DIMS:
            grade = "STRICT_4_OF_4"
        elif dims:
            grade = "PARTIAL_STRICT_%d_OF_4" % len(dims)
        elif variants:
            grade = "VARIANT_NAMING_ONLY"
        else:
            grade = "NO_GEOMETRY_FIELD"
        broken.append({
            "path": rel,
            "case": r.get("case"),
            "verdict_e28": r.get("verdict"),
            "criteria_family": r.get("criteria_family"),
            "strict_dims": dims,
            "variant_fields": variants,
            "grade": grade,
            "has_strict_geometry": has_strict_geometry,
            "geometry_linkage": MISSING if not has_strict_geometry else PASS,
        })

    counts = {
        "n_broken": len(broken),
        "PASS": sum(1 for b in broken if b["geometry_linkage"] == PASS),
        "MISSING": sum(1 for b in broken if b["geometry_linkage"] == MISSING),
        "STRICT_4_OF_4": sum(1 for b in broken if b["grade"] == "STRICT_4_OF_4"),
        "PARTIAL_STRICT": sum(1 for b in broken if b["grade"].startswith("PARTIAL_STRICT")),
        "VARIANT_NAMING_ONLY": sum(1 for b in broken if b["grade"] == "VARIANT_NAMING_ONLY"),
        "NO_GEOMETRY_FIELD": sum(1 for b in broken if b["grade"] == "NO_GEOMETRY_FIELD"),
    }
    vr = book.get("valid_case_rate", {})
    corpus_n = book.get("corpus", {}).get("n_json", 0)
    section0 = {
        "n_corpus_json": corpus_n,
        "n_broken": EXPECTED_BROKEN_N,
        "broken_share_pct": round(100.0 * EXPECTED_BROKEN_N / corpus_n, 4) if corpus_n else None,
        "n_fea_cases": vr.get("n_fea_cases"),
        "valid_case_rate_all": vr.get("all"),
        "valid_case_rate_prescreened": vr.get("prescreened"),
        "n_verdict_pass": sum(1 for b in broken if b["verdict_e28"] == PASS),
        "n_verdict_fail": sum(1 for b in broken if b["verdict_e28"] == "FAIL"),
        "n_verdict_unknown": sum(1 for b in broken if b["verdict_e28"] == "UNKNOWN"),
        "rate_if_misadmitted": round(
            (vr.get("n_verdict_pass", 0) + sum(1 for b in broken if b["verdict_e28"] == PASS))
            / (vr.get("n_fea_cases", 0) + EXPECTED_BROKEN_N), 6
        ) if vr.get("n_fea_cases") else None,
        "note": "27 条无几何上游证据，不计入 §0 有效 case 率分母；"
                "若误并入会把 13/19=68.42% 稀释为 19/46=41.30%",
    }
    return {
        "verdict": verdict,
        "issues": issues,
        "anchors": anchors,
        "broken": broken,
        "counts": counts,
        "section0": section0,
    }


def e40_reclassify(bg_meas: float,
                   band: tuple[float, float] = E40_BG_BAND,
                   guard: tuple[float, float] = E40_BG_GUARD) -> dict:
    """E34 三态重算（与 e34_p2_top1_noload.bg_discrimination 同口径，纯函数）。

    band 内 ⇒ CONFIRMED；guarded 内但带外 ⇒ PARTIAL；guarded 外 ⇒ REFUTED。
    """
    in_band = band[0] <= bg_meas <= band[1]
    in_guard = guard[0] <= bg_meas <= guard[1]
    verdict = "CONFIRMED" if in_band else ("PARTIAL" if in_guard else "REFUTED")
    return dict(in_band=in_band, in_guard=in_guard, verdict=verdict)


def e32_decision(bg_meas: float,
                 line: float = E40_DECISION_LINE_T,
                 raw: tuple[float, float] = E40_RAW_BG_RANGE) -> dict:
    """E32 判决线（docs/CLOSED_LOOP.md §6）：过线才算校准成立。

    "原始窗 0.70–0.90 通过不算判别成功" —— 若 Bg 在原始窗内却 < 判决线，
    标 raw_window_only=True，供 check_bg_discrimination 判 STALE（冒充护栏）。
    """
    if bg_meas >= line:
        return dict(verdict="CONFIRMED", raw_window_only=False,
                    note="过判决线 %.6f T，校准成立" % line)
    in_raw = raw[0] <= bg_meas <= raw[1]
    if in_raw:
        return dict(verdict="RAW_WINDOW_ONLY", raw_window_only=True,
                    note="仅原始窗 [%.2f,%.2f] 通过，未过判决线 %.6f T，不得冒充校准判别成功"
                         % (raw[0], raw[1], line))
    return dict(verdict="REFUTED", raw_window_only=False,
                note="原始窗外且未过判决线，校准证伪")


def check_bg_discrimination(root: Path = _HERE) -> dict:
    """E40 维度：E34 判别三态 + E32 判决线机器可读校验（只读、零依赖、零 AEDT）。

    与 E36 字段级 stage 判定、E37 几何链维度独立承载；异常时提升 overall。

    三态：
    * PASS    —— E34 三态自洽（声明=重算）、E32 过判决线、文档锚点逐字存在、
                 判决线来源（GUARD_BG[0]/(1−BG_REL_ERR)）自洽；
    * MISSING —— 证据 JSON / 判别字段 / 文档缺失；
    * STALE   —— 三态被篡改（verdict 与 Bg 重算不符）、判别常量漂移、
                 Bg 与 gap b_max 对不上、或"原始窗通过冒充校准判别成功"。
    """
    issues: list[str] = []
    verdict = PASS
    e34_path = root / E40_E34_JSON
    e32_path = root / E40_E32_JSON
    doc_path = root / E40_CLOSED_LOOP_DOC
    for p, label in ((e34_path, "E34"), (e32_path, "E32"), (doc_path, "CLOSED_LOOP")):
        if not p.is_file():
            issues.append(f"{label} 证据缺失: {p}")
            verdict = MISSING
    if verdict == MISSING:
        return {"verdict": verdict, "issues": issues, "e34": {}, "e32": {},
                "doc_anchors": {}, "line_source": {}, "hard_checks": []}

    e34 = _load_json(root, E40_E34_JSON)
    e32 = _load_json(root, E40_E32_JSON)
    doc_text = doc_path.read_text(encoding="utf-8-sig")

    # 文档锚点逐字（E30/E31 口径）
    anchors = (E40_DECISION_ANCHOR, E40_RAW_WINDOW_ANCHOR)
    doc_missing = [a for a in anchors if a not in doc_text]
    doc_anchors = {"verdict": PASS if not doc_missing else MISSING,
                   "missing": doc_missing, "anchors": list(anchors)}
    if doc_missing:
        issues.append(f"CLOSED_LOOP §6 判别口径锚点缺失: {doc_missing}")
        verdict = STALE

    # 判决线来源自洽：GUARD_BG[0]/(1−BG_REL_ERR)（常量冻结，不 import 主线脚本）
    line_recalc = round(E40_BG_GUARD[0] / (1 - 0.00944), 6)
    line_source = {"guard_bg0": E40_BG_GUARD[0], "bg_rel_err": 0.00944,
                   "line_recalc_T": line_recalc, "line_contract_T": E40_DECISION_LINE_T}
    if abs(line_recalc - E40_DECISION_LINE_T) > 1e-9:
        issues.append(f"判决线来源漂移: recalc={line_recalc} != {E40_DECISION_LINE_T}")
        verdict = STALE

    # E34 三态块
    d = e34.get("e34_discrimination") if isinstance(e34, dict) else None
    e34_rep: dict = {}
    if not d:
        issues.append("E34 e34_discrimination 块缺失")
        verdict = MISSING
    else:
        for key, exp in (("band", list(E40_BG_BAND)), ("guarded", list(E40_BG_GUARD)),
                         ("min_margin_target", E40_MIN_MARGIN_TARGET)):
            got = d.get(key)
            ok = (abs(got - exp) < 1e-9) if isinstance(exp, float) else (
                isinstance(got, list) and len(got) == 2
                and all(abs(a - b) < 1e-9 for a, b in zip(got, exp)))
            if not ok:
                issues.append(f"E34 判别常量漂移 {key}={got!r} != {exp!r}")
                verdict = STALE
        bg = d.get("bg_measured_T")
        if bg is None:
            issues.append("E34 bg_measured_T 缺失")
            verdict = MISSING
        else:
            rc = e40_reclassify(bg)
            e34_rep = {"bg_measured_T": bg, "recalc": rc,
                       "declared_verdict": d.get("verdict"),
                       "declared_in_band": d.get("in_band"),
                       "declared_in_guard": d.get("in_guard")}
            if rc["verdict"] != d.get("verdict"):
                issues.append(f"E34 三态冒充: 声明={d.get('verdict')!r} "
                              f"重算={rc['verdict']!r} (Bg={bg})")
                verdict = STALE
            if rc["in_band"] != d.get("in_band") or rc["in_guard"] != d.get("in_guard"):
                issues.append(f"E34 in_band/in_guard 与重算不符: "
                              f"声明=({d.get('in_band')},{d.get('in_guard')}) "
                              f"重算=({rc['in_band']},{rc['in_guard']})")
                verdict = STALE
            gap_bg = e34.get("flux_density", {}).get("gap", {}).get("b_max")
            if gap_bg is not None and abs(gap_bg - bg) > 1e-6:
                issues.append(f"E34 判别 Bg 与 gap b_max 对不上: {bg} vs {gap_bg}")
                verdict = STALE
        # rule 文本含判别带关键数字
        rule = str(d.get("rule", ""))
        for tok in ("0.727278", "0.741140", "0.706608", "0.891504"):
            if tok not in rule:
                issues.append(f"E34 rule 缺判别带数字 {tok}")
                verdict = STALE

    # E32 判决线：核心护栏 —— 原始窗通过不得冒充校准判别成功
    e32_bg = e32.get("flux_density", {}).get("gap", {}).get("b_max") if isinstance(e32, dict) else None
    e32_rep: dict = {}
    if e32_bg is None:
        issues.append("E32 flux_density.gap.b_max 缺失")
        verdict = MISSING
    else:
        dec = e32_decision(e32_bg)
        e32_rep = {"bg_T": e32_bg, "decision": dec,
                   "in_raw_window": E40_RAW_BG_RANGE[0] <= e32_bg <= E40_RAW_BG_RANGE[1]}
        if dec["raw_window_only"]:
            issues.append(f"E32 冒充护栏触发: Bg={e32_bg} 仅原始窗通过、未过判决线 "
                          f"{E40_DECISION_LINE_T} T，不得声称校准判别成功")
            verdict = STALE
        # 原始判据 PASS 但判决线 REFUTED = 口径混用，点名
        raw_pass = e32.get("checks", [{}])[0].get("status") == "PASS" if e32.get("checks") else False
        if raw_pass and dec["verdict"] == "REFUTED":
            issues.append(f"E32 口径混用: 原始窗 checks[0]=PASS 但判决线 REFUTED (Bg={e32_bg})")
            verdict = STALE

    hard_checks = [
        {"id": "E34_THREE_STATE_SELFCONSISTENT",
         "verdict": PASS if e34_rep and e34_rep["recalc"]["verdict"] == e34_rep["declared_verdict"] else STALE},
        {"id": "E32_DECISION_LINE_NOT_RAW_WINDOW",
         "verdict": PASS if e32_rep and not e32_rep["decision"]["raw_window_only"] else STALE},
        {"id": "DOC_CLOSED_LOOP_SECTION6_ANCHOR", "verdict": doc_anchors["verdict"]},
        {"id": "JUDGE_LINE_SOURCE_GUARD_BG",
         "verdict": PASS if abs(line_recalc - E40_DECISION_LINE_T) < 1e-9 else STALE},
    ]
    return {
        "verdict": verdict, "issues": issues, "e34": e34_rep, "e32": e32_rep,
        "doc_anchors": doc_anchors, "line_source": line_source,
        "hard_checks": hard_checks,
    }


def e41_corr_in_band(r: object, expected: float,
                     tol: float = E41_CORR_TOL) -> bool:
    """相关系数在 E29 声明带内（符号 + 量级；n≤7 的 r 只作排序/符号，不作定量系数）。"""
    if isinstance(r, bool) or not isinstance(r, (int, float)):
        return False
    return abs(float(r) - expected) <= tol


def e41_proxy_guard(overestimate_x: object, verdict: object) -> bool:
    """E18 解析代理护栏：必须明确拒绝定量外推，且高估倍数 ≥100×（E29 checks[2]）。"""
    if isinstance(overestimate_x, bool) or not isinstance(overestimate_x, (int, float)):
        return False
    return (verdict == E41_PROXY_VERDICT
            and float(overestimate_x) >= E41_E18_MIN_OVERESTIMATE_X)


def _e41_find_corr(cells: list, param: str, target: str) -> dict | None:
    for c in cells:
        if isinstance(c, dict) and c.get("param") == param and c.get("target") == target:
            return c
    return None


def check_pareto_linkage(root: Path = _HERE) -> dict:
    """E41 维度：E29 三目标 Pareto 与相关性接入链 A 末级"设计→性能"级校验。

    与 E36 字段级 stage、E37 几何链、E40 判别三态独立承载；异常时提升 overall。

    三态：
    * PASS    —— 链 A 声称可达，E29 证据齐备，r(t_pm,Bg)/r(skew,齿槽) 在声明带
                 （n=6）、Pareto 前沿 5/7、E18 护栏拒绝定量外推、文档锚点逐字命中；
    * MISSING —— E29 证据/文档/关键块缺失（声称可达却无 Pareto 证据）；
    * STALE   —— r 值漂移或符号翻转、n 漂移、前沿计数漂移、前沿点丢真机 source
                 或指向解析文件、E18 护栏被放宽/改成可定量、文档锚点漂移。
    """
    issues: list[str] = []
    verdict = PASS
    e29_path = root / E41_E29_JSON
    doc_path = root / E41_E30_DOC
    for p, label in ((e29_path, "E29"), (doc_path, "MULTIPHYSICS_INTERFACES")):
        if not p.is_file():
            issues.append(f"{label} 证据缺失: {p}")
            verdict = MISSING
    if verdict == MISSING:
        return {"verdict": verdict, "issues": issues, "correlation": {},
                "pareto": {}, "e18_guardrail": {}, "doc_anchors": {},
                "hard_checks": []}

    e29 = _load_json(root, E41_E29_JSON)
    doc_text = doc_path.read_text(encoding="utf-8-sig")

    # 文档锚点逐字（E30 链 A "可达" + §0 357.5× 护栏）
    anchors = (E41_CHAIN_A_REACH_ANCHOR, E41_PROXY_ANCHOR, E41_E18_ANCHOR)
    doc_missing = [a for a in anchors if a not in doc_text]
    doc_anchors = {"verdict": PASS if not doc_missing else MISSING,
                   "missing": doc_missing, "anchors": list(anchors)}
    if doc_missing:
        issues.append(f"E30 链 A 口径锚点缺失: {doc_missing}")
        verdict = STALE

    if e29.get("verdict") != PASS:
        issues.append(f"E29 verdict 非 PASS: {e29.get('verdict')!r}")
        verdict = STALE

    # 相关系数：t_pm->Bg 与 skew_slot->齿槽（真机点，n=6）
    corr = e29.get("correlation")
    corr_rep: dict = {}
    if not isinstance(corr, dict):
        issues.append("E29 correlation 块缺失")
        verdict = MISSING
        corr = {}
    cells = corr.get("cells", [])
    c_bg = _e41_find_corr(cells, "t_pm", "Bg")
    c_cog = _e41_find_corr(cells, "skew_slot", "齿槽")
    if c_bg is None or c_cog is None:
        issues.append("E29 关键相关系数缺失 (t_pm->Bg / skew_slot->齿槽)")
        verdict = MISSING
    else:
        band = {
            "t_pm->Bg": e41_corr_in_band(c_bg.get("r"), E41_R_TPM_BG),
            "skew_slot->齿槽": e41_corr_in_band(c_cog.get("r"), E41_R_SKEW_COG),
        }
        corr_rep = {
            "n_core_points": corr.get("n_core_points"),
            "t_pm_bg": {"r": c_bg.get("r"), "n": c_bg.get("n"),
                        "param_unit": c_bg.get("param_unit"),
                        "target_unit": c_bg.get("target_unit"),
                        "defined": c_bg.get("defined")},
            "skew_slot_cogging": {"r": c_cog.get("r"), "n": c_cog.get("n"),
                                  "param_unit": c_cog.get("param_unit"),
                                  "target_unit": c_cog.get("target_unit"),
                                  "defined": c_cog.get("defined")},
            "in_declared_band": band,
        }
        for name, c, exp in (("t_pm->Bg", c_bg, E41_R_TPM_BG),
                             ("skew_slot->齿槽", c_cog, E41_R_SKEW_COG)):
            if not band[name]:
                issues.append(f"E29 相关系数据声明带漂移 {name}: r={c.get('r')!r} != {exp!r}")
                verdict = STALE
            if c.get("n") != E41_CORR_N or c.get("defined") is not True:
                issues.append(f"E29 相关系数 n/defined 漂移 {name}: "
                              f"n={c.get('n')!r} defined={c.get('defined')!r}")
                verdict = STALE
        if corr.get("n_core_points") != E41_CORR_N:
            issues.append(f"E29 n_core_points 漂移: {corr.get('n_core_points')!r} != {E41_CORR_N}")
            verdict = STALE

    # Pareto 前沿：5/7，且每点须有真机 source（不得指向解析文件）
    pa = e29.get("pareto")
    pareto_rep: dict = {}
    if not isinstance(pa, dict):
        issues.append("E29 pareto 块缺失")
        verdict = MISSING
        pa = {}
    front = pa.get("front", [])
    pareto_rep = {
        "objectives": pa.get("objectives"),
        "n_points": pa.get("n_points"), "n_front": pa.get("n_front"),
        "len_front": len(front), "len_dominated": len(pa.get("dominated", [])),
        "judge_windows": pa.get("judge_windows"),
        "front_names": [f.get("name") for f in front if isinstance(f, dict)],
    }
    for key, exp in (("n_points", E41_PARETO_N_POINTS), ("n_front", E41_PARETO_N_FRONT)):
        if pa.get(key) != exp:
            issues.append(f"E29 pareto.{key} 漂移: {pa.get(key)!r} != {exp!r}")
            verdict = STALE
    if len(front) != E41_PARETO_N_FRONT:
        issues.append(f"E29 pareto.front 长度漂移: {len(front)} != {E41_PARETO_N_FRONT}")
        verdict = STALE
    if not front:
        issues.append("链 A 声称可达但 Pareto 前沿为空（缺证据）")
        verdict = MISSING
    for f in front:
        if not isinstance(f, dict):
            issues.append("Pareto 前沿点非对象")
            verdict = STALE
            continue
        src = str(f.get("source", ""))
        name = f.get("name")
        if not src.endswith(".json"):
            issues.append(f"Pareto 前沿点缺真机 source: {name}")
            verdict = STALE
        elif "thermal_summary" in src or "analytic" in src.lower():
            issues.append(f"Pareto 前沿点 source 指向解析文件（冒充真机）: {src}")
            verdict = STALE

    # E18 代理护栏：357.54× 高估，verdict 必须为拒绝定量外推
    g = e29.get("e18_guardrail")
    e18_rep: dict = {}
    if not isinstance(g, dict):
        issues.append("E29 e18_guardrail 块缺失")
        verdict = MISSING
    else:
        guard_ok = e41_proxy_guard(g.get("overestimate_x"), g.get("verdict"))
        e18_rep = {
            "overestimate_x": g.get("overestimate_x"),
            "verdict": g.get("verdict"),
            "analytic_bound_pct": g.get("analytic_second_order_bound_pct"),
            "measured_bg_delta_pct": g.get("measured_bg_delta_pct"),
            "guard_ok": guard_ok,
        }
        if not guard_ok:
            issues.append(
                f"E18 解析代理护栏破坏: overestimate_x={g.get('overestimate_x')!r} "
                f"verdict={g.get('verdict')!r}（须拒绝定量外推且 ≥"
                f"{E41_E18_MIN_OVERESTIMATE_X}×）"
            )
            verdict = STALE
        if g.get("overestimate_x") != E41_E18_OVERESTIMATE_X:
            issues.append(f"E18 overestimate_x 冻结值漂移: "
                          f"{g.get('overestimate_x')!r} != {E41_E18_OVERESTIMATE_X}")
            verdict = STALE

    hard_checks = [
        {"id": "CHAIN_A_REACHABLE_NEEDS_PARETO",
         "verdict": PASS if (isinstance(pa, dict) and front
                             and e29.get("verdict") == PASS) else MISSING},
        {"id": "CORRELATION_IN_DECLARED_BAND",
         "verdict": PASS if (corr_rep and all(corr_rep["in_declared_band"].values()))
                     else STALE},
        {"id": "E18_PROXY_NOT_QUANTITATIVE",
         "verdict": PASS if e18_rep and e18_rep["guard_ok"] else STALE},
        {"id": "DOC_MULTIPHYSICS_CHAIN_A_ANCHOR", "verdict": doc_anchors["verdict"]},
    ]
    return {
        "verdict": verdict, "issues": issues, "correlation": corr_rep,
        "pareto": pareto_rep, "e18_guardrail": e18_rep,
        "doc_anchors": doc_anchors, "hard_checks": hard_checks,
    }


def _e42_num(v: object) -> float | None:
    """数值归一化；bool 拒绝（Python bool 是 int 子类，防 True==1 混判）。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def e42_design_tuple(design: object) -> tuple | None:
    """design 归一化为 (t_pm, pole_arc, cps, skew_slot)；缺字段返回 None。"""
    if not isinstance(design, dict):
        return None
    keys = ("t_pm", "pole_arc", "cps", "skew_slot")
    if any(k not in design for k in keys):
        return None
    return tuple(design[k] for k in keys)


def e42_top1_design(phase: object) -> tuple | None:
    """取 phase.top1.design 四元组（E39 证据 design 嵌在 top1 层内）。"""
    top = phase.get("top1") if isinstance(phase, dict) else None
    return e42_design_tuple(top.get("design")) if isinstance(top, dict) else None


def e42_recompute_delta(before: object, after: object) -> dict:
    """从 before/after 独立重算迁移量，不读证据 delta（防 delta 被篡改）。"""
    out: dict = {"n_corpus": None, "h_changed": None, "h_before": None,
                 "h_after": None, "n_feasible": None, "n_flip": None,
                 "top1_moved": None, "margin_before": None, "margin_after": None}
    if not isinstance(before, dict) or not isinstance(after, dict):
        return out
    bc, ac = _e42_num(before.get("n_corpus")), _e42_num(after.get("n_corpus"))
    if bc is not None and ac is not None:
        out["n_corpus"] = ac - bc
    bh, ah = _e42_num(before.get("h")), _e42_num(after.get("h"))
    if bh is not None and ah is not None:
        out["h_before"], out["h_after"] = bh, ah
        out["h_changed"] = bh != ah
    bg = before.get("grid")
    ag = after.get("grid")
    if isinstance(bg, dict) and isinstance(ag, dict):
        bf, af = _e42_num(bg.get("calibrated_feasible")), _e42_num(ag.get("calibrated_feasible"))
        if bf is not None and af is not None:
            out["n_feasible"] = af - bf
        bflip, aflip = _e42_num(bg.get("n_verdict_flip")), _e42_num(ag.get("n_verdict_flip"))
        if bflip is not None and aflip is not None:
            out["n_flip"] = aflip - bflip
    bt, at = e42_top1_design(before), e42_top1_design(after)
    if bt is not None and at is not None:
        out["top1_moved"] = bt != at
    btop, atop = before.get("top1"), after.get("top1")
    out["margin_before"] = _e42_num(btop.get("min_margin")) if isinstance(btop, dict) else None
    out["margin_after"] = _e42_num(atop.get("min_margin")) if isinstance(atop, dict) else None
    return out


def e42_delta_agrees(recomputed: dict, declared: object) -> bool:
    """重算 delta 与证据声明逐字段对账（数值 1e-9 容差）。"""
    if not isinstance(declared, dict):
        return False
    for key in ("n_corpus", "h_changed", "h_before", "h_after",
                "n_feasible", "n_flip", "top1_moved"):
        a, b = recomputed.get(key), declared.get(key)
        if isinstance(a, bool) or isinstance(b, bool):
            if a is not b:
                return False
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if abs(float(a) - float(b)) > E42_FLOAT_TOL:
                return False
        else:
            return False
    return True


def e42_margin_ok(recomputed: dict) -> bool:
    """margin 必须 0.113288→0.117097 且实际增加（更稳健），不接受凭空缩小。"""
    mb, ma = recomputed.get("margin_before"), recomputed.get("margin_after")
    if mb is None or ma is None:
        return False
    return (abs(mb - E42_MARGIN_BEFORE) <= E42_FLOAT_TOL
            and abs(ma - E42_MARGIN_AFTER) <= E42_FLOAT_TOL and ma > mb)


def e42_guard_snapshot_ok(guards: object, store_sha_disk: str) -> bool:
    """声明带/判决线/共享 store 三方一致：证据前后快照 + 磁盘实测。"""
    if not isinstance(guards, dict):
        return False
    bands = guards.get("declared_bands")
    if not isinstance(bands, dict) or set(bands) != set(E42_DECLARED_BANDS):
        return False
    for k, exp in E42_DECLARED_BANDS.items():
        v = _e42_num(bands.get(k))
        if v is None or abs(v - exp) > E42_FLOAT_TOL:
            return False
    for key, exp in (("guard_bg", E42_GUARD_BG), ("guard_bemf", E42_GUARD_BEMF)):
        val = guards.get(key)
        if not isinstance(val, list) or len(val) != 2:
            return False
        for got, want in zip(val, exp):
            v = _e42_num(got)
            if v is None or abs(v - want) > E42_FLOAT_TOL:
                return False
    sha_b, sha_a = guards.get("shared_store_sha256_before"), guards.get("shared_store_sha256_after")
    return (guards.get("bands_unchanged") is True
            and guards.get("shared_store_unchanged") is True
            and guards.get("temp_store_used") is True
            and sha_b == sha_a == E42_STORE_SHA256 == store_sha_disk)


def _e42_grid(obj: object, key: str) -> object:
    g = obj.get("grid") if isinstance(obj, dict) else None
    return g.get(key) if isinstance(g, dict) else None


def check_ingest_migration(root: Path = _HERE) -> dict:
    """E42 维度：E39 ingest 前后对照独立重算 + 口径护栏（只读，不改共享 store）。

    与 E36 字段级 16 级、E37 几何链、E40 判别三态、E41 Pareto 独立承载；
    异常时只提升 overall，不污染其他维度 counts。

    三态：
    * PASS    —— 重算 delta 与声明逐字段一致，语料/h/可行域/翻转/margin/Top-1
                 冻结值命中，声明带与判决线未放宽，共享 store 三方 SHA 一致，
                 E34 判别取原文未重判，CLOSED_LOOP §6 锚点逐字命中；
    * MISSING —— E39 证据/CLOSED_LOOP 文档/共享 store 或 before/after/delta 块缺失；
    * STALE   —— delta 被篡改、可行域漂移、Top-1 迁移、margin 漂移、guard 放宽、
                 store SHA 变化、声明带/判决线锚点漂移、E34 判别被重判。
    """
    issues: list[str] = []
    verdict = PASS
    e39_path = root / E42_E39_JSON
    doc_path = root / E42_CLOSED_LOOP_DOC
    store_path = root / E42_STORE_JSON
    for p, label in ((e39_path, "E39"), (doc_path, "CLOSED_LOOP"), (store_path, "STORE")):
        if not p.is_file():
            issues.append(f"{label} 证据缺失: {p}")
            verdict = MISSING
    if verdict == MISSING:
        return {"verdict": verdict, "issues": issues, "migration": {},
                "recomputed_delta": {}, "delta_agrees": False, "guards": {},
                "doc_anchors": {}, "hard_checks": []}

    e39 = _load_json(root, E42_E39_JSON)
    if not isinstance(e39, dict):
        return {"verdict": MISSING, "issues": ["E39 证据非 JSON 对象"],
                "migration": {}, "recomputed_delta": {}, "delta_agrees": False,
                "guards": {}, "doc_anchors": {}, "hard_checks": []}
    before, after = e39.get("before"), e39.get("after")
    declared_delta = e39.get("delta")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return {"verdict": MISSING, "issues": ["E39 before/after 块缺失"],
                "migration": {}, "recomputed_delta": {}, "delta_agrees": False,
                "guards": {}, "doc_anchors": {}, "hard_checks": []}
    if not isinstance(declared_delta, dict):
        return {"verdict": MISSING, "issues": ["E39 delta 块缺失"],
                "migration": {}, "recomputed_delta": {}, "delta_agrees": False,
                "guards": {}, "doc_anchors": {}, "hard_checks": []}

    doc_text = doc_path.read_text(encoding="utf-8-sig")
    store_bytes = store_path.read_bytes()
    store_sha_disk = hashlib.sha256(store_bytes).hexdigest()
    # E42 登记的 SHA 采自 Windows CRLF 工作树；CI 按 .gitattributes eol=lf
    # 检出为 LF。仅当磁盘内容与其 EOL 变体逐字节一致时才认作同一文件。
    if E42_STORE_SHA256 in _sha256_eol_variants(store_bytes):
        store_sha_disk = E42_STORE_SHA256
    anchors = [E42_DECISION_ANCHOR, E42_RAW_WINDOW_ANCHOR, E42_STORE_ANCHOR]
    doc_missing = [a for a in anchors if a not in doc_text]
    doc_anchors = {"verdict": PASS if not doc_missing else MISSING,
                   "missing": doc_missing, "anchors": anchors,
                   "section6_anchors": [E42_DECISION_ANCHOR, E42_RAW_WINDOW_ANCHOR]}
    if doc_missing:
        issues.append(f"CLOSED_LOOP §6/ingest 口径锚点缺失: {doc_missing}")
        verdict = STALE

    if e39.get("verdict") != PASS:
        issues.append(f"E39 verdict 非 PASS: {e39.get('verdict')!r}")
        verdict = STALE

    rec = e42_recompute_delta(before, after)
    delta_ok = e42_delta_agrees(rec, declared_delta)
    if not delta_ok:
        issues.append(f"E39 delta 与 before/after 独立重算不一致: 重算={rec!r} 声明={declared_delta!r}")
        verdict = STALE

    # 冻结绝对值：语料/h/可行域/翻转（禁口头声称迁移）
    abs_checks = (
        ("before.n_corpus", before.get("n_corpus"), E42_N_CORPUS_BEFORE),
        ("after.n_corpus", after.get("n_corpus"), E42_N_CORPUS_AFTER),
        ("before.h", before.get("h"), E42_H_BEFORE),
        ("after.h", after.get("h"), E42_H_AFTER),
        ("before.grid.calibrated_feasible", _e42_grid(before, "calibrated_feasible"), E42_FEASIBLE_BEFORE),
        ("after.grid.calibrated_feasible", _e42_grid(after, "calibrated_feasible"), E42_FEASIBLE_AFTER),
        ("before.grid.n_verdict_flip", _e42_grid(before, "n_verdict_flip"), E42_FLIP_BEFORE),
        ("after.grid.n_verdict_flip", _e42_grid(after, "n_verdict_flip"), E42_FLIP_AFTER),
    )
    for name, got, exp in abs_checks:
        v = _e42_num(got)
        if v is None or abs(v - exp) > E42_FLOAT_TOL:
            issues.append(f"E39 {name} 冻结值漂移: {got!r} != {exp!r}")
            verdict = STALE

    feasible_ok = (rec["n_feasible"] == 0 and declared_delta.get("n_feasible") == 0
                   and _e42_num(_e42_grid(after, "calibrated_feasible")) == E42_FEASIBLE_AFTER)
    if not feasible_ok:
        issues.append("E39 可行域漂移: ingest 后 calibrated_feasible 必须 113→113（+0）")
        verdict = STALE

    bt, at = e42_top1_design(before), e42_top1_design(after)
    top1_ok = (bt == E42_TOP1_DESIGN and at == E42_TOP1_DESIGN
               and rec["top1_moved"] is False and declared_delta.get("top1_moved") is False)
    if not top1_ok:
        issues.append(f"E39 Top-1 迁移或设计漂移: before={bt!r} after={at!r} "
                      f"重算 moved={rec['top1_moved']!r} 声明={declared_delta.get('top1_moved')!r}")
        verdict = STALE

    margin_ok = e42_margin_ok(rec)
    if not margin_ok:
        issues.append(f"E39 margin 漂移: before={rec['margin_before']!r} "
                      f"after={rec['margin_after']!r}（须 0.113288→0.117097 且增加）")
        verdict = STALE

    guards = e39.get("guards")
    guard_ok = e42_guard_snapshot_ok(guards, store_sha_disk)
    if not guard_ok:
        issues.append("E39 声明带/判决线/共享 store 护栏破坏（快照放宽、SHA 前后不一致或磁盘被写）")
        verdict = STALE

    e34 = e39.get("e34")
    disc = e34.get("discrimination") if isinstance(e34, dict) else None
    disc_ok = (isinstance(disc, dict)
               and disc.get("verdict") == E42_E34_VERDICT
               and disc.get("in_band") is True
               and disc.get("band") == [E40_BG_BAND[0], E40_BG_BAND[1]]
               and disc.get("guarded") == [E40_BG_GUARD[0], E40_BG_GUARD[1]]
               and disc.get("min_margin_target") == E40_MIN_MARGIN_TARGET)
    if not disc_ok:
        issues.append("E34 判别三态被 ingest 重判或带/判决线漂移（须取证据原文 CONFIRMED）")
        verdict = STALE

    loo_ok = all(
        isinstance(v, dict) and v.get("within_declared") is True
        for phase in (before, after)
        for v in (phase.get("loo").values()
                  if isinstance(phase.get("loo"), dict) else [])
    )
    loo_ok = loo_ok and all(isinstance(phase.get("loo"), dict) and phase["loo"] for phase in (before, after))
    if not loo_ok:
        issues.append("E39 ingest 后 LOO 误差越出声明带（或 loo 块缺失）")
        verdict = STALE

    fd_ok = all(isinstance(p.get("feasible_designs"), list)
                and len(p["feasible_designs"]) == E42_FEASIBLE_AFTER for p in (before, after))
    if not fd_ok:
        issues.append("E39 before/after feasible_designs 非 113 条（可行域口径漂移）")
        verdict = STALE

    hard_checks = [
        {"id": "INGEST_DELTA_RECOMPUTED", "verdict": PASS if delta_ok else STALE},
        {"id": "FEASIBLE_NOT_DRIFTED", "verdict": PASS if feasible_ok else STALE},
        {"id": "TOP1_NOT_MIGRATED", "verdict": PASS if top1_ok else STALE},
        {"id": "MARGIN_IMPROVED_NOT_INVENTED", "verdict": PASS if margin_ok else STALE},
        {"id": "GUARDS_AND_STORE_UNCHANGED", "verdict": PASS if guard_ok else STALE},
        {"id": "DISCRIMINATION_NOT_REJUDGED", "verdict": PASS if disc_ok else STALE},
        {"id": "LOO_WITHIN_DECLARED", "verdict": PASS if loo_ok and fd_ok else STALE},
        {"id": "DOC_CLOSED_LOOP_SECTION6_ANCHOR", "verdict": doc_anchors["verdict"]},
    ]
    migration = {
        "n_corpus": {"before": before.get("n_corpus"), "after": after.get("n_corpus")},
        "h": {"before": before.get("h"), "after": after.get("h")},
        "calibrated_feasible": {"before": _e42_grid(before, "calibrated_feasible"),
                                "after": _e42_grid(after, "calibrated_feasible")},
        "n_verdict_flip": {"before": _e42_grid(before, "n_verdict_flip"),
                           "after": _e42_grid(after, "n_verdict_flip")},
        "top1_design": {"before": list(bt) if bt else None, "after": list(at) if at else None},
        "top1_min_margin": {"before": rec["margin_before"], "after": rec["margin_after"]},
        "e34_verdict": disc.get("verdict") if isinstance(disc, dict) else None,
        "store_sha256_disk": store_sha_disk,
    }
    guards_rep = {
        "declared_bands": guards.get("declared_bands") if isinstance(guards, dict) else None,
        "guard_bg": guards.get("guard_bg") if isinstance(guards, dict) else None,
        "guard_bemf": guards.get("guard_bemf") if isinstance(guards, dict) else None,
        "bands_unchanged": guards.get("bands_unchanged") if isinstance(guards, dict) else None,
        "shared_store_unchanged": guards.get("shared_store_unchanged") if isinstance(guards, dict) else None,
        "temp_store_used": guards.get("temp_store_used") if isinstance(guards, dict) else None,
        "sha256_before": guards.get("shared_store_sha256_before") if isinstance(guards, dict) else None,
        "sha256_after": guards.get("shared_store_sha256_after") if isinstance(guards, dict) else None,
        "guard_ok": guard_ok,
    }
    return {"verdict": verdict, "issues": issues, "migration": migration,
            "recomputed_delta": rec, "delta_agrees": delta_ok,
            "guards": guards_rep, "doc_anchors": doc_anchors,
            "hard_checks": hard_checks}


def _e43_num(v: object) -> float | None:
    """数值归一化；bool 拒绝（Python bool 是 int 子类，防 True==1 混判）。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def e43_four_from_torque(torque: object) -> dict | None:
    """从 evidence.torque 提取四项真机值；缺任一字段返回 None（防字段缺失仍 PASS）。"""
    if not isinstance(torque, dict):
        return None
    if any(k not in torque for k in E43_FOUR_KEYS):
        return None
    out = {}
    for k in E43_FOUR_KEYS:
        n = _e43_num(torque.get(k))
        if n is None:
            return None
        out[k] = n
    return out


def e43_design_tuple(geometry: object, skew: object) -> tuple | None:
    """设计点四元组 (t_pm, pole_arc, cps, skew_slot)：几何块 3 项 + skew 块 1 项。"""
    if not isinstance(geometry, dict) or not isinstance(skew, dict):
        return None
    gkeys = ("t_pm", "pole_arc", "cps")
    if any(k not in geometry for k in gkeys) or "slot" not in skew:
        return None
    return (geometry["t_pm"], geometry["pole_arc"],
            geometry["cps"], skew["slot"])


def e43_four_in_criteria(four: dict | None) -> bool:
    """四项真机值须全部落在 E38 判据窗内（引用真源 check_wave 声明，未在 E43 复制判据）。"""
    if four is None:
        return False
    lo, hi = E43_CRITERIA["t_avg_range"]
    return (lo <= four["t_avg_nm"] <= hi
            and 0 <= four["pp_pct"] <= E43_CRITERIA["pp_max_pct"]
            and 0 <= four["main_harmonic_pct"] <= E43_CRITERIA["harmonic_max_pct"]
            and 0 <= four["jump_max_pct"] <= E43_CRITERIA["jump_max_pct"])


def e43_rows_ok(csv_rows: object) -> bool:
    """三片各 401 行（禁 5 点凑数）；接受 list/tuple，逐位比。"""
    if not isinstance(csv_rows, (list, tuple)) or len(csv_rows) != 3:
        return False
    return all(_e43_num(v) == exp for v, exp in zip(csv_rows, E43_CSV_ROWS))


def e43_not_prescreen(excitation: object, e34core: object) -> bool:
    """防解析预筛冒充真机：imax 由 E34 真机 BEMF 反推（非 E31 预测 137.1832）。"""
    if not isinstance(excitation, dict) or not isinstance(e34core, dict):
        return False
    bemf = _e43_num(e34core.get("bemf_v"))
    imax = _e43_num(excitation.get("imax_a"))
    if bemf is None or imax is None:
        return False
    pred = _e43_num(e34core.get("pred_bemf_v"))
    # 若证据额外带预测值字段，须与真机值区分且不等于真机值
    if pred is not None and abs(pred - E43_PRED_BEMF_V) > E43_FLOAT_TOL:
        return False
    return (abs(bemf - E43_E34_BEMF_V) <= E43_FLOAT_TOL
            and abs(bemf - E43_PRED_BEMF_V) > 0.01  # 真机 137.61519 vs 预测 137.1832 差 0.432 V
            and abs(imax - E43_IMAX_A) <= E43_FLOAT_TOL)


def check_load_four(root: Path = _HERE) -> dict:
    """E43 维度：E38 负载四项真机值接入链 A 末级（只读，不改任何证据）。

    与 E36 字段级 16 级、E37 几何链、E40 判别三态、E41 Pareto、E42 ingest 独立承载；
    异常时只提升 overall，不污染其他维度 counts。

    三态：
    * PASS    —— 四项真机值逐字命中、全在判据窗内、checks 四项全 PASS、三片 401 行、
                 设计点/Imax/E34 真机口径冻结值一致、E34 空载与负载口径正交、
                 DAILY_LESSONS §12-21 双锚点逐字命中；
    * MISSING —— E38 证据/pre-screen/DAILY_LESSONS 缺失，或 torque/imax/e34Core 块缺失；
    * STALE   —— 四值漂移、越窗、字段名变体、行数不足(5 点凑数)、预测值冒充真机、
                 设计点漂移、E34 判别被重判、文档锚点漂移。
    """
    issues: list[str] = []
    verdict = PASS
    e38_path = root / E43_E38_JSON
    pre_path = root / E43_PRESCREEN_JSON
    doc_path = root / E43_DAILY_DOC
    for p, label in ((e38_path, "E38"), (pre_path, "PRESCREEN"), (doc_path, "DAILY")):
        if not p.is_file():
            issues.append(f"{label} 证据缺失: {p}")
            verdict = MISSING
    if verdict == MISSING:
        return {"verdict": verdict, "issues": issues, "four": {}, "checks": [],
                "design": None, "imax_a": None, "rows": [], "criteria": {},
                "doc_anchors": {}, "hard_checks": [], "evidence_sha256": None}

    e38 = _load_json(root, E43_E38_JSON)
    pre = _load_json(root, E43_PRESCREEN_JSON)
    if not isinstance(e38, dict):
        return {"verdict": MISSING, "issues": ["E38 证据非 JSON 对象"],
                "four": {}, "checks": [], "design": None, "imax_a": None,
                "rows": [], "criteria": {}, "doc_anchors": {},
                "hard_checks": [], "evidence_sha256": None}

    four = e43_four_from_torque(e38.get("torque"))
    if four is None:
        return {"verdict": MISSING, "issues": ["E38 torque 四项字段缺失（字段 ⊂ 导出字段失败）"],
                "four": {}, "checks": [], "design": None, "imax_a": None,
                "rows": [], "criteria": {}, "doc_anchors": {},
                "hard_checks": [], "evidence_sha256": None}

    four_ok = all(abs(four[k] - exp) <= E43_FLOAT_TOL
                  for k, exp in zip(E43_FOUR_KEYS,
                                    (E43_T_AVG, E43_PP_PCT, E43_HARM_PCT, E43_JUMP_PCT)))
    if not four_ok:
        issues.append(f"E38 四项真机值漂移: {four!r}")
        verdict = STALE
    crit_ok = e43_four_in_criteria(four)
    if not crit_ok:
        issues.append("E38 四项真机值越出判据窗（T_avg 22.5–27.5/pp≤10/主谐波≤5/跳变≤15）")
        verdict = STALE

    # checks 四项名称 + status 全 PASS（字段名 ⊂ tq_load 导出字段，防变体蒙混）
    checks = e38.get("checks")
    check_names = [c.get("name") for c in checks] if isinstance(checks, list) else []
    check_status = [c.get("status") for c in checks] if isinstance(checks, list) else []
    checks_ok = (tuple(check_names) == E43_FOUR_NAMES
                 and all(s == PASS for s in check_status)
                 and e38.get("verdict") == PASS)
    if not checks_ok:
        issues.append(f"E38 checks 四项名称/status 与判据真源不一致: {check_names!r}/{check_status!r}")
        verdict = STALE

    rows = e38.get("csv_rows")
    rows_ok = e43_rows_ok(rows)
    if not rows_ok:
        issues.append(f"E38 csv_rows 非 401×3（5 点凑数护栏）: {rows!r}")
        verdict = STALE

    design = e43_design_tuple(e38.get("geometry"), e38.get("skew"))
    design_ok = design == E43_TOP1_DESIGN
    if not design_ok:
        issues.append(f"E38 设计点漂移: {design!r} != {E43_TOP1_DESIGN!r}")
        verdict = STALE

    imax = _e43_num(e38.get("excitation", {}).get("imax_a")
                    if isinstance(e38.get("excitation"), dict) else None)
    ortho_ok = e43_not_prescreen(e38.get("excitation"), e38.get("e34Core"))
    if not ortho_ok:
        issues.append("E38 Imax/E34 BEMF 口径破坏（预测值 137.1832 冒充真机 137.61519，或 Imax 漂移）")
        verdict = STALE
    e34c = e38.get("e34Core")
    cbg = _e43_num(e34c.get("bg_T")) if isinstance(e34c, dict) else None
    core_ok = (isinstance(e34c, dict)
               and e34c.get("core_objective") == E43_E34_CORE
               and e34c.get("discrimination") == E43_E34_DISC
               and cbg is not None and abs(cbg - E43_E34_BG_T) <= E43_FLOAT_TOL
               and E40_BG_BAND[0] <= cbg <= E40_BG_BAND[1])
    if not core_ok:
        issues.append("E34 空载五项/Bg 判别口径被重判或与 E38 负载四项混用")
        verdict = STALE

    # prescreen 真机 BEMF 与 E38 e34Core 逐字一致（防两处口径分叉）
    pre_bemf = _e43_num(pre.get("inputs", {}).get("bemf_v")
                        if isinstance(pre, dict) and isinstance(pre.get("inputs"), dict) else None)
    pre_ok = pre_bemf is not None and abs(pre_bemf - E43_E34_BEMF_V) <= E43_FLOAT_TOL
    if not pre_ok:
        issues.append("E38 prescreen BEMF 与真机证据分叉")
        verdict = STALE

    doc_text = doc_path.read_text(encoding="utf-8-sig")
    anchors = (E43_ANCHOR_T, E43_ANCHOR_PASS)
    doc_missing = [a for a in anchors if a not in doc_text]
    doc_anchors = {"verdict": PASS if not doc_missing else MISSING,
                   "missing": doc_missing, "anchors": list(anchors)}
    if doc_missing:
        issues.append(f"DAILY_LESSONS 12-21 负载四项锚点缺失: {doc_missing}")
        verdict = STALE

    baselines = e38.get("comparison_baselines_nm")
    base_ok = (isinstance(baselines, dict)
               and all((baselines.get(k) is None and v is None) or
                       (_e43_num(baselines.get(k)) is not None and v is not None
                        and abs(_e43_num(baselines[k]) - v) <= E43_FLOAT_TOL)
                       for k, v in E43_BASELINES_NM.items()))
    if not base_ok:
        issues.append("E38 对照基线 E21/E27/E20 漂移")
        verdict = STALE

    evidence_sha = hashlib.sha256(e38_path.read_bytes()).hexdigest()
    hard_checks = [
        {"id": "FOUR_VALUES_VERBATIM", "verdict": PASS if four_ok else STALE},
        {"id": "FOUR_IN_CRITERIA_WINDOW", "verdict": PASS if crit_ok else STALE},
        {"id": "CHECKS_FIELD_SUBSET_PASS", "verdict": PASS if checks_ok else STALE},
        {"id": "NO_5PT_PADDING", "verdict": PASS if rows_ok else STALE},
        {"id": "DESIGN_POINT_FROZEN", "verdict": PASS if design_ok else STALE},
        {"id": "NO_PRESCREEN_AS_FEA", "verdict": PASS if ortho_ok and pre_ok else STALE},
        {"id": "E34_NOLOAD_ORTHOGONAL", "verdict": PASS if core_ok else STALE},
        {"id": "BASELINES_VERBATIM", "verdict": PASS if base_ok else STALE},
        {"id": "DOC_DAILY_1221_ANCHOR", "verdict": doc_anchors["verdict"]},
    ]
    return {
        "verdict": verdict, "issues": issues, "four": four,
        "four_declared": {k: exp for k, exp in zip(E43_FOUR_KEYS,
                          (E43_T_AVG, E43_PP_PCT, E43_HARM_PCT, E43_JUMP_PCT))},
        "checks": {"names": check_names, "status": check_status, "ok": checks_ok},
        "design": list(design) if design else None,
        "imax_a": imax, "rows": list(rows) if isinstance(rows, (list, tuple)) else None,
        "criteria": E43_CRITERIA, "baselines_nm": baselines,
        "doc_anchors": doc_anchors, "hard_checks": hard_checks,
        "evidence_sha256": evidence_sha,
    }


def check_doc_anchors(contract: dict, root: Path) -> dict:
    """核对契约引用的 E30 文档锚点仍逐字存在，防文档与契约脱节。"""
    dc = contract.get("doc_consistency", {})
    rel = dc.get("source_doc")
    if not rel:
        return {"verdict": "SKIP", "missing_anchors": []}
    p = root / rel
    text = p.read_text(encoding="utf-8-sig") if p.is_file() else ""
    missing = [a for a in dc.get("required_anchors", []) if a not in text]
    return {"verdict": PASS if not missing and text else MISSING, "missing_anchors": missing}


# ── E47：Top-1 合一证据链维度（2026-12-22，纯解析零 AEDT） ─────────────────
E47_E45_JSON = "projects/results/ipm8p48s/e45_top1_unified_2026-12-22.json"
E47_E34_JSON = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E47_E38_JSON = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E47_TOP1 = (0.96, 0.83, 7, 0.75)
E47_BG_BAND = (0.727278, 0.741140)
E47_BG_T = 0.737171
E47_NOLOAD_FIVE = ("Bg ∈ 0.70–0.90 T (未改)", "BEMF RMS ∈ 118–145 V (未改)",
                   "齿槽峰峰 ≤ 1.25 N·m (5%)", "B_tooth ≤ 1.65 T", "B_yoke ≤ 1.50 T")
E47_LOAD_FOUR = ("T_avg ∈ 22.5–27.5", "pp ≤ 10% T_avg",
                 "主谐波 ≤ 5% T_avg", "跳变 ≤ 15% T_avg")
E47_TOL = 1e-6


def e47_geom_align_ok(e34: object, e38: object, tol: float = 1e-9) -> bool:
    """E34(pm_t)/E38(t_pm) 共同几何 6 项 + 斜槽 4 项逐项对齐。"""
    if not isinstance(e34, dict) or not isinstance(e38, dict):
        return False
    g34, g38 = e34.get("geometry"), e38.get("geometry")
    s34, s38 = e34.get("skew"), e38.get("skew")
    if not all(isinstance(x, dict) for x in (g34, g38, s34, s38)):
        return False
    if "pm_t" not in g34 or "t_pm" not in g38:
        return False
    pairs = [(g34["pm_t"], g38["t_pm"]),
             (g34.get("pole_arc"), g38.get("pole_arc")),
             (g34.get("cps"), g38.get("cps")),
             (g34.get("core_od"), g38.get("core_od")),
             (g34.get("airgap"), g38.get("airgap")),
             (g34.get("slot"), g38.get("slot")),
             (s34.get("slot"), s38.get("slot")),
             (s34.get("n_slices"), s38.get("n_slices")),
             (s34.get("gamma_elec_deg"), s38.get("gamma_elec_deg"))]
    for a, b in pairs:
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if abs(float(a) - float(b)) > tol:
                return False
        elif a != b:
            return False
    a_ang, b_ang = s34.get("angles_mech_deg"), s38.get("angles_mech_deg")
    if (not isinstance(a_ang, list) or not isinstance(b_ang, list)
            or len(a_ang) != len(b_ang)
            or any(abs(float(x) - float(y)) > tol for x, y in zip(a_ang, b_ang))):
        return False
    return True


def e47_checks_from(doc: object, names: tuple) -> dict | None:
    """从 checks[] 提取全部判据 PASS 值；缺项或非 PASS 返回 None。"""
    if not isinstance(doc, dict) or not isinstance(doc.get("checks"), list):
        return None
    by = {c.get("name"): c for c in doc["checks"] if isinstance(c, dict)}
    out = {}
    for n in names:
        c = by.get(n)
        if c is None or c.get("status") != PASS or not isinstance(c.get("value"), (int, float)):
            return None
        out[n] = float(c["value"])
    return out


def e47_orthogonal_ok(e34: dict, e38: dict) -> bool:
    """E34 判据无负载转矩字段；E38 checks 无空载磁场字段；正交不混用。"""
    nl = [str(c.get("name", "")) for c in e34.get("checks", []) if isinstance(c, dict)]
    ld = [str(c.get("name", "")) for c in e38.get("checks", []) if isinstance(c, dict)]
    tokens = ("T_avg", "pp ≤", "主谐波", "跳变")
    if any(any(t in n for t in tokens) for n in nl):
        return False
    if any(any(q in n for q in ("Bg ", "BEMF", "B_tooth", "B_yoke", "齿槽")) for n in ld):
        return False
    return not any(k in e34 for k in ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct"))


def check_top1_unified(root: Path = _HERE) -> dict:
    """E47 合一证据链三态维度：独立重算几何对齐/9 判据/正交/Bg 判别，并对账 E45。"""
    p45 = root / E47_E45_JSON
    p34 = root / E47_E34_JSON
    p38 = root / E47_E38_JSON
    if not p45.is_file() or not p34.is_file() or not p38.is_file():
        return {"verdict": MISSING, "issues": ["E45/E34/E38 证据缺失"],
                "hard_checks": []}
    e45, e34, e38 = _load_json(root, E47_E45_JSON), _load_json(root, E47_E34_JSON), \
        _load_json(root, E47_E38_JSON)
    issues = []
    hard = []

    def _h(cid: str, ok: bool, note: str = "") -> None:
        hard.append({"id": cid, "verdict": PASS if ok else STALE, "note": note})
        if not ok:
            issues.append(f"{cid}: {note}")

    geom_ok = e47_geom_align_ok(e34, e38)
    _h("GEOM_10_ALIGNED", geom_ok, "E34/E38 共同几何 6 + 斜槽 4 项须逐位对齐")
    nl = e47_checks_from(e34, E47_NOLOAD_FIVE)
    ld = e47_checks_from(e38, E47_LOAD_FOUR)
    _h("NOLOAD_FIVE_PASS", nl is not None, "E34 空载五项须全 PASS")
    _h("LOAD_FOUR_PASS", ld is not None, "E38 负载四项须全 PASS")
    disc = e34.get("e34_discrimination", {}) if isinstance(e34, dict) else {}
    disc_ok = (disc.get("verdict") == "CONFIRMED" and disc.get("in_band") is True
               and abs(float(disc.get("bg_measured_T", -1)) - E47_BG_T) <= E47_TOL
               and E47_BG_BAND[0] <= float(disc.get("bg_measured_T", -1)) <= E47_BG_BAND[1])
    _h("BG_DISCRIMINATION_CONFIRMED", disc_ok, "Bg 判别取 E34 原文 CONFIRMED，未重判")
    ortho_ok = isinstance(e34, dict) and isinstance(e38, dict) and e47_orthogonal_ok(e34, e38)
    _h("NOLOAD_LOAD_ORTHOGONAL", ortho_ok, "空载五项与负载四项分列不混用")
    rows_ok = (isinstance(e34.get("csv_rows"), dict)
               and e34["csv_rows"].get("tq_noload.csv") == 401
               and e34["csv_rows"].get("gap_mag.csv") == 181
               and e38.get("csv_rows") == [401, 401, 401])
    _h("NO_5PT_PADDING", rows_ok, "E34 401 时域/181 空间 + E38 401×3")
    design_ok = (isinstance(e45.get("design"), dict)
                 and (e45["design"].get("t_pm"), e45["design"].get("pole_arc"),
                      e45["design"].get("cps"), e45["design"].get("skew_slot")) == E47_TOP1
                 and e45.get("verdict") == PASS)
    _h("TOP1_DESIGN_FROZEN", design_ok, "E45 设计点 (0.96,0.83,7,0.75) 且 verdict=PASS")
    # 独立重算值对账 E45 自述（防声明漂移）
    agree = (nl is not None and ld is not None
             and isinstance(e45.get("noload", {}).get("checks"), dict)
             and isinstance(e45.get("load", {}).get("checks"), dict)
             and all(abs(float(e45["noload"]["checks"][k]) - v) <= E47_TOL
                     for k, v in nl.items())
             and all(abs(float(e45["load"]["checks"][k]) - v) <= E47_TOL
                     for k, v in ld.items())
             and e45.get("geometry_alignment", {}).get("aligned") is True
             and e45.get("orthogonality", {}).get("ok") is True)
    _h("E45_CLAIMS_RECOMPUTED", agree, "E45 自述九值/几何对齐/正交须与原始数据重算一致")
    verdict = PASS if not issues else STALE
    return {"verdict": verdict, "issues": issues, "hard_checks": hard,
            "noload_five": nl, "load_four": ld, "design": list(E47_TOP1),
            "bg_discrimination": disc.get("verdict")}


# ── E46：§0 四指标能力度量索引 + 分母口径护栏（2026-12-22，纯解析零 AEDT） ──
E46_INDEX_JSON = "projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json"
E46_METRIC_IDS = ("case_per_day", "parameterization_coverage",
                  "human_intervention", "valid_case_rate")
E46_BACKLOG_DOC = "docs/BACKLOG.md"
E46_LEDGER_DOC = "docs/EVIDENCE_LEDGER.md"
E46_CLOSED_LOOP_DOC = "docs/CLOSED_LOOP.md"
E46_DAILY_DOC = "docs/DAILY_LESSONS.md"
E46_RATE_DEF_DOC = "design_ledger.py"
E46_DECLARED = {
    "case_per_day": {"current": "3–4", "target": "12–16", "upper_bound": "39"},
    "parameterization_coverage": {"current": "5 个 CLI 参数",
                                  "target": "全部尺寸（6 组）", "upper_bound": "工程工作量"},
    "human_intervention": {"current": "每天 1–2 次",
                           "target": "每周 ≤1 次", "upper_bound": "需决策项才打断"},
    "valid_case_rate": {"current": "未统计",
                        "target": "≥70%（解析预筛后）", "upper_bound": "解析模型精度"},
}
E46_RATE_DEFINITION = {
    "denominator": "语料中判定为 fea_case 且抽出几何(t, arc, cps)的真机 FEA 结果数",
    "numerator": "其中真机判据 verdict=PASS 的数量（失败留档，不删除、不改判）",
    "prescreened_denominator": "上述集合中，E22 解析预筛判 feasible=True（值得送 FEA）的数量",
    "prescreened_numerator": "其中真机判据 verdict=PASS 的数量",
    "note": "「预筛后」= 先过 E22 解析磁路窗再送 401 点 FEA 的口径，"
            "对应 BACKLOG §0「有效 case 率 ≥70%（解析预筛后）」。"
            "分母只算真跑过的 FEA case，不含解析预筛产出、建模检查、汇总 JSON。",
}
E46_E28_JSON = "projects/results/ipm8p48s/e28_evidence_ledger_2026-12-15.json"
E46_E28_INDEX = "projects/results/ipm8p48s/e28_evidence_index_2026-12-15.json"
E46_E37_JSON = "projects/results/ipm8p48s/e37_geometry_linkage_2026-12-18.json"
E46_E34_JSON = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E46_E38_JSON = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E46_PARAM_BASE = "projects/results/ipm8p48s/param_baseline.json"
E46_PARAM_LEGAL = "projects/results/ipm8p48s/param_legal_bs30.json"
E46_PARAM_REJECT = "projects/results/ipm8p48s/param_reject_report.json"
E46_SWEEP = "projects/results/ipm8p48s/sweep_b4x.json"
E46_E36_JSON = "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"
E46_N_CASES = 19
E46_N_PASS = 13
E46_N_MAG = 8
E46_N_PRESCR = 4
E46_N_TORQUE = 11
E46_N_BROKEN = 27
E46_N_CORPUS = 175
E46_BROKEN_SHARE_PCT = 15.4286
E46_PARAM_GROUPS = 6
E46_PARAM_COUNT = 34
E46_BASELINE_HARD = 34
E46_FLOAT_TOL = 1e-9
E46_PCT_TOL = 1e-4
E46_HARD_IDS = (
    "BACKLOG_SECTION0_ANCHORS", "CASE_PER_DAY_401_SOLVES", "PARAM_GROUPS_34_VERBATIM",
    "NO_SWEEP_RATE_DENOMINATOR_MIXING", "HUMAN_INTERVENTION_MACHINE_CHECKS",
    "VALID_RATE_13_OF_19", "VALID_RATE_FAMILY_SPLIT", "DENOMINATOR_EXCLUDES_BROKEN_27",
    "RATE_DEFINITION_VERBATIM", "EVIDENCE_SHA256_UNCHANGED",
)


def e46_metric_map(index: object) -> dict | None:
    """校验四指标结构完整；缺任一 metric_id 返回 None。"""
    if not isinstance(index, dict) or not isinstance(index.get("metrics"), list):
        return None
    out = {}
    for m in index["metrics"]:
        if isinstance(m, dict) and m.get("metric_id") in E46_METRIC_IDS:
            out[m["metric_id"]] = m
    return out if set(out) == set(E46_METRIC_IDS) else None


def e46_rate_from_ledger(ledger: object) -> dict | None:
    """从 E28 台账读取有效 case 率首测数字，不采信索引自述。"""
    if not isinstance(ledger, dict) or not isinstance(ledger.get("valid_case_rate"), dict):
        return None
    vr = ledger["valid_case_rate"]
    return {
        "all": _e43_num(vr.get("all")),
        "n_fea_cases": vr.get("n_fea_cases"),
        "n_verdict_pass": vr.get("n_verdict_pass"),
        "magnetic_family_rate": _e43_num(vr.get("magnetic_family_rate")),
        "n_magnetic_family": vr.get("n_magnetic_family"),
        "prescreened": _e43_num(vr.get("prescreened")),
        "torque_family_rate": _e43_num(vr.get("torque_family_rate")),
        "n_torque_family": vr.get("n_torque_family"),
        "n_fea_without_geometry": vr.get("n_fea_without_geometry"),
    }


def e46_doc_anchors_ok(root: Path, anchors: object) -> tuple[bool, list[str]]:
    """逐字核对索引登记的文档锚点是否仍存在于磁盘。"""
    if not isinstance(anchors, dict) or not anchors:
        return False, ["doc_anchors 缺失"]
    missing = []
    for rel, lines in anchors.items():
        p = root / rel
        if not isinstance(rel, str) or not p.is_file():
            missing.append(f"{rel}: 文档缺失")
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if not isinstance(lines, list) or not lines:
            missing.append(f"{rel}: 锚点列表为空")
            continue
        for a in lines:
            if not isinstance(a, str) or a not in text:
                missing.append(f"{rel}: {a}")
    return (not missing), missing


def _sha256_eol_variants(data: bytes) -> set[str]:
    """同一文本内容的 CRLF/LF 行尾变体 SHA256（只容行尾差异，不容内容篡改）。

    `.gitattributes` 对证据 JSON 设 `eol=lf`：Linux CI 检出为 LF，Windows 工作树
    可带 CRLF；索引 SHA 登记于 Windows 侧，故必须按文本内容而非行尾字节判漂移。
    """
    lf = data.replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    return {hashlib.sha256(v).hexdigest() for v in (data, lf, crlf)}


def e46_sha_ok(root: Path, sha_map: object, required: set[str]) -> tuple[bool, list[str]]:
    """核对索引登记的证据 SHA256 与磁盘实测一致（只读，行尾归一化）。"""
    if not isinstance(sha_map, dict) or not required.issubset(sha_map):
        return False, ["evidence_sha256 覆盖不全"]
    bad = []
    for rel in sorted(required):
        p = root / rel
        if not p.is_file():
            bad.append(f"{rel}: 文件缺失")
            continue
        if sha_map.get(rel) not in _sha256_eol_variants(p.read_bytes()):
            bad.append(f"{rel}: SHA 漂移")
    return (not bad), bad


def check_capability_metrics(root: Path = _HERE) -> dict:
    """E46 三态维度：§0 四指标首测数字 + 分母口径硬护栏，独立承载不污染 E36 16 级 counts。"""
    p = root / E46_INDEX_JSON
    if not p.is_file():
        return {"verdict": MISSING, "issues": ["E46 能力度量索引缺失"],
                "hard_checks": [], "metrics": {}}
    index = _load_json(root, E46_INDEX_JSON)
    mm = e46_metric_map(index)
    if mm is None:
        return {"verdict": MISSING, "issues": ["E46 四指标结构缺失或 metric_id 不全"],
                "hard_checks": [], "metrics": {}}
    missing = []
    for mid, m in mm.items():
        for k in ("declared", "denominator", "first_measured", "unit", "label"):
            if k not in m:
                missing.append(f"{mid}: 缺字段 {k}")
        fm = m.get("first_measured")
        if not isinstance(fm, dict):
            missing.append(f"{mid}: first_measured 非对象")
            continue
        refs = [fm.get("evidence")]
        for k in ("broken_evidence", "ingest_evidence", "analytic_day_evidence"):
            if k in fm:
                refs.append(fm[k])
        if isinstance(fm.get("supporting_evidence"), list):
            refs.extend(fm["supporting_evidence"])
        cc = fm.get("cross_check")
        if isinstance(cc, dict):
            refs.append(cc.get("evidence"))
        for rel in refs:
            if not isinstance(rel, str) or not rel or not (root / rel).is_file():
                missing.append(f"{mid}: 证据路径不存在 {rel}")
    paths = {
        "e28": E46_E28_JSON, "e28i": E46_E28_INDEX, "e37": E46_E37_JSON,
        "e34": E46_E34_JSON, "e38": E46_E38_JSON, "pb": E46_PARAM_BASE,
        "pl": E46_PARAM_LEGAL, "pr": E46_PARAM_REJECT, "sw": E46_SWEEP,
        "e36": E46_E36_JSON, "e41": ("projects/results/ipm8p48s/"
                                     "e41_pareto_linkage_2026-12-20.json"),
        "e42": ("projects/results/ipm8p48s/"
                "e42_ingest_migration_2026-12-21.json"),
        "e43": ("projects/results/ipm8p48s/"
                "e43_load_four_contract_2026-12-21.json"),
        "e47": ("projects/results/ipm8p48s/"
                "e47_top1_unified_contract_2026-12-22.json"),
    }
    docs = {k: _load_json(root, v) for k, v in paths.items()}
    if missing or any(v is None for v in docs.values()):
        missing.extend(f"{k}: 证据 JSON 缺失" for k, v in docs.items() if v is None)
        return {"verdict": MISSING, "issues": missing,
                "hard_checks": [], "metrics": {}}
    e28, e28i, e37, e34, e38 = (docs[k] for k in ("e28", "e28i", "e37", "e34", "e38"))
    pb, pl, pr, sw, e36 = (docs[k] for k in ("pb", "pl", "pr", "sw", "e36"))
    e41, e42, e43, e47 = (docs[k] for k in ("e41", "e42", "e43", "e47"))
    vr = e46_rate_from_ledger(e28)
    s0 = e37.get("section0_impact", {}) if isinstance(e37, dict) else {}
    if vr is None or vr["all"] is None or not isinstance(s0, dict) or not s0:
        return {"verdict": MISSING,
                "issues": ["E28 台账 valid_case_rate 或 E37 section0_impact 缺失"],
                "hard_checks": [], "metrics": {}}
    issues: list[str] = []
    hard: list[dict] = []

    def _h(cid: str, ok: bool, note: str = "") -> None:
        hard.append({"id": cid, "verdict": PASS if ok else STALE, "note": note})
        if not ok:
            issues.append(f"{cid}: {note}")

    def _decl(mid: str) -> bool:
        d = mm[mid].get("declared")
        return isinstance(d, dict) and all(d.get(k) == v
                                           for k, v in E46_DECLARED[mid].items())

    def _close(v: object, target: float, tol: float = E46_FLOAT_TOL) -> bool:
        x = _e43_num(v)
        return x is not None and abs(x - target) <= tol

    # 1. BACKLOG §0 行逐字锚点
    anchors = index.get("doc_anchors", {})
    backlog_anchors = anchors.get(E46_BACKLOG_DOC) if isinstance(anchors, dict) else None
    backlog_text = (root / E46_BACKLOG_DOC).read_text(encoding="utf-8", errors="replace")
    _h("BACKLOG_SECTION0_ANCHORS",
       isinstance(backlog_anchors, list) and len(backlog_anchors) >= 5
       and all(isinstance(a, str) and a in backlog_text for a in backlog_anchors),
       "BACKLOG §0 四指标行 + 能力判据须逐字命中")

    # 2. case/天：E34 三片 401 点 + E38 三片 401 点，零 AEDT 日=0
    fm_case = mm["case_per_day"]["first_measured"]
    cc = fm_case.get("cross_check", {}) if isinstance(fm_case, dict) else {}
    e34_rows = e34.get("csv_rows", {}) if isinstance(e34, dict) else {}
    ok_case = (_decl("case_per_day")
               and isinstance(fm_case, dict) and isinstance(cc, dict)
               and isinstance(e34.get("slices"), list)
               and len(e34["slices"]) == 3
               and e34_rows.get("tq_noload.csv") == 401
               and _e43_num(fm_case.get("value")) == 3.0
               and _e43_num(fm_case.get("denominator_n")) == 3.0
               and _e43_num(cc.get("value")) == 3.0
               and cc.get("csv_rows") == [401, 401, 401]
               and _e43_num(fm_case.get("analytic_day_value")) == 0.0
               and "401" in mm["case_per_day"].get("denominator", "")
               and "解析预筛" in mm["case_per_day"].get("denominator", ""))
    _h("CASE_PER_DAY_401_SOLVES", bool(ok_case),
       "声明 3–4/12–16/39；实测 E34/E38 各 3 次 401 点求解，解析日=0")

    # 3. 参数化覆盖：6 组 34 参数 + 8/8 几何校验 + 5 非法拒绝 + 24 扫参 + 链 A 7/7
    fm_param = mm["parameterization_coverage"]["first_measured"]
    pgroups = pb.get("param_groups", {}) if isinstance(pb, dict) else {}
    gcheck = pb.get("geometry_check", {}) if isinstance(pb, dict) else {}
    a_stages = sum(1 for s in e36.get("stages", [])
                   if isinstance(s, dict) and str(s.get("stage_id", "")).startswith("A"))
    ok_param = (_decl("parameterization_coverage")
                and isinstance(fm_param, dict) and isinstance(pgroups, dict)
                and len(pgroups) == E46_PARAM_GROUPS
                and sum(len(v) for v in pgroups.values() if isinstance(v, dict)) == E46_PARAM_COUNT
                and fm_param.get("n_groups") == E46_PARAM_GROUPS
                and fm_param.get("n_params") == E46_PARAM_COUNT
                and fm_param.get("geometry_check_pass") == 8
                and fm_param.get("geometry_check_total") == len(gcheck.get("checks", [])) == 8
                and fm_param.get("legal_case_status") == pl.get("status") == PASS
                and fm_param.get("rejected_illegal_cases") == len(pr.get("cases", {})) == 5
                and fm_param.get("sweep_b4x_generated") == sw.get("summary", {}).get("total") == 24
                and fm_param.get("chain_a_stages") == "7/7" and a_stages == 7)
    _h("PARAM_GROUPS_34_VERBATIM", bool(ok_param),
       "6 组 34 CLI 参数 / 8/8 几何校验 / 5 非法拒绝 / 24 扫参 / 链 A 7/7")

    # 4. 分母隔离：sweep 1.0（24 解析生成）禁冒充 §0 有效 case 率 13/19
    fm_rate = mm["valid_case_rate"]["first_measured"]
    sweep_rate = _e43_num(sw.get("summary", {}).get("effective_case_rate"))
    all_rate = _e43_num(fm_rate.get("all")) if isinstance(fm_rate, dict) else None
    ok_denom = (vr is not None and isinstance(fm_rate, dict) and all_rate is not None
                and sweep_rate == 1.0
                and _e43_num(fm_rate.get("sweep_b4x_effective_case_rate")) == sweep_rate
                and sw.get("summary", {}).get("total") == 24
                and "24" in str(fm_rate.get("sweep_rate_denominator", ""))
                and "解析生成口径" in str(fm_rate.get("sweep_rate_denominator", ""))
                and all_rate != sweep_rate
                and _close(vr["all"], all_rate)
                and "24" in str(fm_rate.get("denominator_warning", ""))
                and "68.42%" in str(fm_rate.get("denominator_warning", "")))
    _h("NO_SWEEP_RATE_DENOMINATOR_MIXING", bool(ok_denom),
       "sweep_b4x 1.0=24 组合成口径，禁冒充 §0 真机 FEA 13/19=68.42%")

    # 5. 人工介入：E41/E42/E43/E47 机器判定数与既有维度硬校验总数逐项对账
    fm_human = mm["human_intervention"]["first_measured"]
    hi = e41.get("section0", {}).get("human_intervention", {})
    actual_hard = {
        "E36": len(check_hard_checks(load_contract(latest_contract(root / "projects/results/ipm8p48s")), root)),
        "E40": len(check_bg_discrimination(root).get("hard_checks", [])),
        "E41": len(check_pareto_linkage(root).get("hard_checks", [])),
        "E42": len(check_ingest_migration(root).get("hard_checks", [])),
        "E43": len(check_load_four(root).get("hard_checks", [])),
        "E47": len(check_top1_unified(root).get("hard_checks", [])),
    }
    bd = fm_human.get("baseline_hard_checks_breakdown", {}) if isinstance(fm_human, dict) else {}
    ok_human = (_decl("human_intervention")
                and isinstance(fm_human, dict) and isinstance(bd, dict)
                and fm_human.get("before") == hi.get("before")
                and fm_human.get("after") == hi.get("after")
                and fm_human.get("ingest_machine_checks") == len(e42.get("hard_checks", [])) == 8
                and fm_human.get("load_four_machine_checks") == len(e43.get("hard_checks", [])) == 9
                and fm_human.get("top1_unified_machine_checks") == len(e47.get("hard_checks", [])) == 8
                and all(bd.get(k) == v for k, v in actual_hard.items())
                and sum(actual_hard.values()) == E46_BASELINE_HARD
                and fm_human.get("baseline_hard_checks_total") == E46_BASELINE_HARD
                and _e43_num(fm_human.get("analytic_day_needs_decision")) == 0.0)
    _h("HUMAN_INTERVENTION_MACHINE_CHECKS", bool(ok_human),
       "E39 ingest 人工核对→机器判定；6 维度 34 项硬校验逐项对账")

    # 6. 有效 case 率首测 13/19，独立重算不采信索引自述
    ok_rate = (vr is not None and _decl("valid_case_rate")
               and isinstance(fm_rate, dict)
               and vr["n_fea_cases"] == E46_N_CASES
               and vr["n_verdict_pass"] == E46_N_PASS
               and all_rate is not None
               and abs(all_rate - E46_N_PASS / E46_N_CASES) <= E46_FLOAT_TOL
               and abs(vr["all"] - E46_N_PASS / E46_N_CASES) <= E46_FLOAT_TOL
               and fm_rate.get("n_verdict_pass") == E46_N_PASS
               and fm_rate.get("n_fea_cases") == E46_N_CASES
               and all_rate < 0.70)
    _h("VALID_RATE_13_OF_19", bool(ok_rate),
       "13/19=0.6842105263157895，未达 70% 目标，不虚报达标")

    # 7. 分族口径：磁路族 25.0%(2/8) → 预筛后 50.0%(2/4)，转矩族 100%(11/11)
    ok_fam = (vr is not None and isinstance(fm_rate, dict)
              and _close(fm_rate.get("magnetic_family_rate"), 2 / 8)
              and _close(fm_rate.get("prescreened"), 2 / 4)
              and _close(fm_rate.get("torque_family_rate"), 11 / 11)
              and _close(vr["magnetic_family_rate"], 2 / 8)
              and _close(vr["prescreened"], 2 / 4)
              and _close(vr["torque_family_rate"], 11 / 11)
              and fm_rate.get("n_magnetic_family") == vr["n_magnetic_family"] == E46_N_MAG
              and fm_rate.get("n_prescreened") == E46_N_PRESCR
              and fm_rate.get("n_torque_family") == vr["n_torque_family"] == E46_N_TORQUE)
    _h("VALID_RATE_FAMILY_SPLIT", bool(ok_fam),
       "磁路族 25.0%(2/8)→预筛后 50.0%(2/4)；转矩族 100%(11/11)")

    # 8. 分母排除 27 条断链：175 语料 15.4286%，误并入稀释 19/46=41.30%
    mis = _e43_num(fm_rate.get("rate_if_misadmitted")) if isinstance(fm_rate, dict) else None
    ok_broken = (vr is not None and isinstance(fm_rate, dict)
                 and fm_rate.get("n_fea_without_geometry") == vr["n_fea_without_geometry"]
                 == e37.get("counts", {}).get("n_broken") == E46_N_BROKEN
                 and fm_rate.get("n_corpus_json") == s0.get("n_corpus_json")
                 == e28i.get("n") == E46_N_CORPUS
                 and _close(fm_rate.get("broken_share_pct"), E46_BROKEN_SHARE_PCT, E46_PCT_TOL)
                 and _close(s0.get("broken_share_pct"), E46_BROKEN_SHARE_PCT, E46_PCT_TOL)
                 and mis is not None and all_rate is not None
                 and _close(s0.get("rate_if_misadmitted"), mis, 1e-6)
                 and _close(mis, (E46_N_PASS + 6) / (E46_N_CASES + E46_N_BROKEN), 1e-6)
                 and mis < all_rate
                 and "fea_no_geometry" in mm["valid_case_rate"].get("denominator", "")
                 and "真机 FEA" in mm["valid_case_rate"].get("denominator", ""))
    _h("DENOMINATOR_EXCLUDES_BROKEN_27", bool(ok_broken),
       "27 条断链占 175 语料 15.4286%，不进分母；误并入稀释 19/46=41.30%")

    # 9. 口径定义逐字对账 design_ledger.RATE_DEFINITION（源码字符串跨行拼接，去空白后比对）
    rd = fm_rate.get("rate_definition") if isinstance(fm_rate, dict) else None
    def_text = "".join((root / E46_RATE_DEF_DOC).read_text(
        encoding="utf-8", errors="replace").split()).replace('""', "")
    ok_def = (isinstance(rd, dict)
              and all(rd.get(k) == v for k, v in E46_RATE_DEFINITION.items())
              and all("".join(v.split()) in def_text
                      for v in E46_RATE_DEFINITION.values()))
    _h("RATE_DEFINITION_VERBATIM", bool(ok_def),
       "design_ledger.RATE_DEFINITION 分子/分母/预筛口径逐字一致")

    # 10. 证据 SHA256 + 文档锚点全量核对
    sha_map = index.get("evidence_sha256", {})
    required = {paths[k] for k in paths}
    required.discard(E46_INDEX_JSON)
    sha_ok, sha_bad = e46_sha_ok(root, sha_map, required)
    doc_ok, doc_bad = e46_doc_anchors_ok(root, anchors)
    _h("EVIDENCE_SHA256_UNCHANGED", sha_ok and doc_ok,
       "; ".join(sha_bad + doc_bad) or "14 份证据 SHA + 5 份文档锚点全命中")

    verdict = PASS if not issues else STALE
    return {
        "verdict": verdict,
        "issues": issues,
        "hard_checks": hard,
        "metrics": {mid: {"declared": mm[mid]["declared"],
                          "unit": mm[mid]["unit"],
                          "denominator": mm[mid]["denominator"],
                          "first_measured": mm[mid]["first_measured"]}
                    for mid in E46_METRIC_IDS},
        "section0": {
            "case_per_day": 3,
            "parameterization_coverage": f"{E46_PARAM_COUNT} params / {E46_PARAM_GROUPS} groups",
            "human_intervention": f"{E46_BASELINE_HARD} hard checks machine-decided",
            "valid_case_rate": E46_N_PASS / E46_N_CASES,
            "valid_case_rate_prescreened": 0.5,
            "broken_share_pct": E46_BROKEN_SHARE_PCT,
            "rate_if_misadmitted": (E46_N_PASS + 6) / (E46_N_CASES + E46_N_BROKEN),
        },
    }


# ── E50：B3 6 组 34 参数逐项覆盖度索引 + 真机/解析分档护栏 ──
E50_INDEX_GLOB = "e50_param_coverage_*.json"
E50_BASELINE = E46_PARAM_BASE
E50_SPECS_SRC = "run_motor.py"
E50_GROUPS = ("stator", "slot", "winding", "rotor", "execute", "validate")
E50_GROUP_SIZES = {"stator": 6, "slot": 8, "winding": 5,
                   "rotor": 5, "execute": 7, "validate": 3}
E50_TIERS = ("REAL_FEA_VERIFIED", "ANALYTIC_ONLY", "UNVERIFIED")
E50_CONTROL_CONSUMPTION = "control_only"
E50_DEFAULT_OVERRIDES = {"case": ("baseline", "default")}
E50_FLOAT_TOL = 1e-9
E50_FORBIDDEN_EVIDENCE = {
    "projects/results/ipm8p48s/param_baseline.json",
    "projects/results/ipm8p48s/param_legal_bs30.json",
    "projects/results/ipm8p48s/param_reject_report.json",
    "projects/results/ipm8p48s/b1_pad1248_run.json",
    "projects/results/ipm8p48s/sweep_b4x.json",
    "projects/results/ipm8p48s/e29_correlation_pareto_2026-12-15.json",
    "projects/results/ipm8p48s/e38_top1_load_prescreen_2026-12-19.json",
    "projects/results/ipm8p48s/e46_capability_metrics_2026-12-22.json",
    "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json",
}
E50_WHITELIST = {
    "projects/results/e8e6/e8_post_b1_pad1248.json": "E13 401 点全损耗真机（B1 修后）",
    "projects/results/ipm8p48s/m2_noload_spm_A_t065c8_fields.json": "B1 A 方案 401 点空载真机",
    "projects/results/ipm8p48s/m2_noload_spm_t065c8_fields.json": "B1 基线空载真机",
    "projects/results/ipm8p48s/e18_hs1485_check_2026-12-11.json": "E18 Hs2=14.85 真机（FAIL 留档）",
    "projects/results/ipm8p48s/e21_load_current_rediagnose_2026-12-14.json": "E21 负载 401 点真机",
    "projects/results/ipm8p48s/e32_p1_noload_check_2026-12-15.json": "E32 P1 空载 401 点真机",
    "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json": "E34 Top-1 空载 401 点真机",
    "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json": "E38 Top-1 负载 401 点真机",
    "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json": "E49 Top-1 全损耗 401 点真机",
    "projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json": "M4 三片斜槽起动 401 点真机",
    "projects/results/ipm8p48s/spm_m3_load_od120_t052_cps8_i13978.json": "OD120 变体负载真机",
    "projects/results/ipm8p48s/m3_load_check_bs10.json": "Bs=1.0 变体负载真机",
}
E50_HARD_IDS = (
    "PARAM_KEYS_34_VERBATIM", "GROUPS_6_VERBATIM", "DEFAULTS_UNITS_MATCH_SOURCE",
    "TIERS_RECOMPUTED_FROM_DISK", "EVIDENCE_VALUES_VERBATIM",
    "NO_ANALYTIC_PRESCREEN_AS_REAL_FEA", "CONSUMPTION_REFS_EXIST",
    "UNIT_TEST_LINKS_EXIST", "COUNTS_RECOMPUTED", "DOC_ANCHORS_AND_SHA256",
)


def e50_specs_from_ast(root: Path) -> dict | None:
    """AST 读 run_motor.py::SPECS（不执行主线脚本），返回 {param: {group, default, unit}}。"""
    p = root / E50_SPECS_SRC
    if not p.is_file():
        return None
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None
    out: dict[str, dict] = {}
    for node in tree.body:
        target = value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        if target != "SPECS" or not isinstance(value, ast.Dict):
            continue
        for k, v in zip(value.keys, value.values):
            if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                continue
            if not (isinstance(v, ast.Call) and len(v.args) >= 4):
                continue
            g, default, _typ, unit = v.args[:4]
            if not (isinstance(g, ast.Constant) and isinstance(unit, ast.Constant)):
                continue
            try:
                dv = ast.literal_eval(default)
            except Exception:
                dv = None
            out[k.value] = {"group": g.value, "default": dv, "unit": unit.value}
    return out if len(out) == 34 else None


def e50_num_eq(a: object, b: object, tol: float = E50_FLOAT_TOL) -> bool:
    if a == b:
        return True
    if (isinstance(a, (int, float)) and isinstance(b, (int, float))
            and not isinstance(a, bool) and not isinstance(b, bool)):
        return abs(float(a) - float(b)) <= tol
    return False


def e50_reclassify(entry: dict, baseline_default: object,
                   whitelist: dict, root: Path) -> dict:
    """独立重算单参数档位；不采信索引自述 tier / value / matched。"""
    if not isinstance(entry, dict):
        return {"tier": None, "non_default": False, "ok": False, "issues": ["条目非对象"]}
    eff = entry.get("effective_default", baseline_default)
    issues: list[str] = []
    evs = entry.get("real_fea_evidence")
    if not isinstance(evs, list):
        evs = []
        issues.append("real_fea_evidence 非列表")
    non_default = False
    field_ok = True
    for e in evs:
        if not isinstance(e, dict):
            issues.append("证据条目非对象")
            field_ok = False
            continue
        rel, jp, mode = e.get("path"), e.get("json_path"), e.get("match_mode")
        if not isinstance(rel, str) or rel not in whitelist:
            issues.append(f"证据不在真机白名单: {rel}")
            field_ok = False
            continue
        obj = _load_json(root, rel)
        ok, val = dig(obj, jp) if isinstance(jp, str) else (False, None)
        if not ok or val is None:
            issues.append(f"字段不可追溯: {rel}::{jp}")
            field_ok = False
            continue
        if not e50_num_eq(e.get("value"), val):
            issues.append(f"证据值漂移: {rel}::{jp}")
            field_ok = False
        if mode == "equal":
            matched = e50_num_eq(val, eff)
        elif mode == "contains" and isinstance(val, list):
            matched = any(e50_num_eq(x, eff) for x in val)
        else:
            issues.append(f"match_mode 非法: {mode}")
            field_ok = False
            matched = False
        if e.get("matched") is not matched:
            issues.append(f"matched 漂移: {rel}::{jp}")
            field_ok = False
        if not matched or (isinstance(val, list) and any(not e50_num_eq(x, eff) for x in val)):
            non_default = True
    consumption = entry.get("consumption")
    if consumption == E50_CONTROL_CONSUMPTION:
        tier = "ANALYTIC_ONLY"
        if evs:
            issues.append("纯控制参数不得挂真机证据")
            field_ok = False
    elif (evs and field_ok
          and any(not e50_num_eq(x.get("value"), eff) or x.get("matched")
                  for x in evs if isinstance(x, dict))):
        tier = "REAL_FEA_VERIFIED"
    elif isinstance(entry.get("build_refs"), list) and entry["build_refs"] and isinstance(entry.get("unit_tests"), list) and entry["unit_tests"]:
        tier = "ANALYTIC_ONLY"
    else:
        tier = "UNVERIFIED"
    if tier != entry.get("tier"):
        issues.append(f"tier 漂移: 声明={entry.get('tier')} 重算={tier}")
    return {"tier": tier, "non_default": non_default, "ok": not issues, "issues": issues}


def check_param_coverage(root: Path = _HERE) -> dict:
    """E50 三态维度：34 CLI 参数逐项覆盖度 + 真机/解析分档护栏，独立不污染 E36 16 级 counts。"""
    matches = sorted((root / "projects/results/ipm8p48s").glob(E50_INDEX_GLOB))
    if not matches:
        return {"verdict": MISSING, "issues": ["E50 参数覆盖度索引缺失"],
                "hard_checks": [], "counts": {}}
    p = matches[-1]
    index = _load_json(root, str(p.relative_to(root).as_posix()))
    if not isinstance(index, dict) or not isinstance(index.get("params"), list):
        return {"verdict": MISSING, "issues": ["E50 索引 params 缺失"],
                "hard_checks": [], "counts": {}}
    baseline = _load_json(root, E50_BASELINE)
    specs = e50_specs_from_ast(root)
    if not isinstance(baseline, dict) or specs is None:
        return {"verdict": MISSING, "issues": ["param_baseline.json 或 run_motor.py::SPECS 缺失"],
                "hard_checks": [], "counts": {}}
    pgroups = baseline.get("param_groups")
    if not isinstance(pgroups, dict) or set(pgroups) != set(E50_GROUPS):
        return {"verdict": MISSING, "issues": ["param_baseline.json 6 组缺失"],
                "hard_checks": [], "counts": {}}
    flat = {k: v for g in E50_GROUPS for k, v in pgroups[g].items()}
    params = index["params"]
    required = ("param", "group", "default", "unit", "consumption",
                "build_refs", "unit_tests", "tier", "real_fea_evidence")
    malformed = [f"params[{i}]: 缺字段" for i, e in enumerate(params)
                 if not isinstance(e, dict) or any(k not in e for k in required)]
    if malformed:
        return {"verdict": MISSING, "issues": malformed,
                "hard_checks": [], "counts": {}}
    issues: list[str] = []
    hard: list[dict] = []

    def _h(cid: str, ok: bool, note: str) -> None:
        hard.append({"id": cid, "verdict": PASS if ok else STALE, "note": note})
        if not ok:
            issues.append(f"{cid}: {note}")

    pkeys = [e["param"] for e in params]
    _h("PARAM_KEYS_34_VERBATIM",
       len(pkeys) == 34 and len(set(pkeys)) == 34
       and set(pkeys) == set(flat) == set(specs),
       "索引键集须与 param_baseline.json 与 SPECS AST 34 项逐字一致")
    _h("GROUPS_6_VERBATIM",
       index.get("groups") == list(E50_GROUPS)
       and index.get("group_sizes") == E50_GROUP_SIZES
       and all(e["group"] == specs[e["param"]]["group"] for e in params if e["param"] in specs),
       "6 组名与组大小 6/8/5/5/7/3 须逐字一致")
    unit_ok = True
    for e in params:
        k = e["param"]
        if k not in flat or k not in specs:
            unit_ok = False
            continue
        d_ok = e50_num_eq(e["default"], flat[k]) and e50_num_eq(e.get("specs_default", flat[k]), specs[k]["default"])
        allowed = E50_DEFAULT_OVERRIDES.get(k)
        if not d_ok and not (allowed and (flat[k], specs[k]["default"]) == allowed):
            unit_ok = False
        if e["unit"] != specs[k]["unit"]:
            unit_ok = False
    _h("DEFAULTS_UNITS_MATCH_SOURCE", unit_ok, "默认值与单位须与基线 JSON 和 SPECS AST 逐字一致")

    wl = index.get("real_fea_evidence_whitelist")
    wl_ok = (isinstance(wl, dict) and wl == E50_WHITELIST
             and not (set(wl) & E50_FORBIDDEN_EVIDENCE))
    _h("NO_ANALYTIC_PRESCREEN_AS_REAL_FEA", wl_ok,
       "真机白名单须与校验器逐字一致，且禁解析预筛/建模证据混入")

    recomputed = []
    ev_ok = True
    for e in params:
        eff = e.get("effective_default", flat.get(e["param"]))
        r = e50_reclassify(e, eff, E50_WHITELIST, root)
        recomputed.append(r)
        if not r["ok"]:
            ev_ok = False
    _h("TIERS_RECOMPUTED_FROM_DISK", ev_ok and all(r["tier"] == e["tier"]
                                                   for r, e in zip(recomputed, params)),
       "逐参档位须由磁盘真机证据独立重算，不得声明漂移")
    _h("EVIDENCE_VALUES_VERBATIM", all(r["ok"] for r in recomputed),
       "每条真机证据字段须可 dig 且值与 matched 逐字一致")

    ref_ok = True
    for e in params:
        for ref in e["build_refs"]:
            if not isinstance(ref, str) or "::" not in ref:
                ref_ok = False
                continue
            rel, sym = ref.split("::", 1)
            fp = root / rel
            if not fp.is_file() or sym not in fp.read_text(encoding="utf-8", errors="replace"):
                ref_ok = False
        if e["consumption"] == E50_CONTROL_CONSUMPTION and e["real_fea_evidence"]:
            ref_ok = False
    _h("CONSUMPTION_REFS_EXIST", ref_ok,
       "代码消费点 file::symbol 须在磁盘源码逐字存在；控制类禁挂真机证据")

    test_ok = True
    for e in params:
        for t in e["unit_tests"]:
            if not isinstance(t, dict) or not isinstance(t.get("file"), str) or not isinstance(t.get("test"), str):
                test_ok = False
                continue
            fp = root / t["file"]
            if not fp.is_file() or ("def " + t["test"] + "(") not in fp.read_text(encoding="utf-8", errors="replace"):
                test_ok = False
    _h("UNIT_TEST_LINKS_EXIST", test_ok, "每参单测链接文件与 def test 须在磁盘存在")

    counts = {t: sum(r["tier"] == t for r in recomputed) for t in E50_TIERS}
    gc = {g: {"total": sum(e["group"] == g for e in params),
              **{t: sum(e["group"] == g and r["tier"] == t
                        for e, r in zip(params, recomputed)) for t in E50_TIERS}}
          for g in E50_GROUPS}
    nd = sum(r["non_default"] for r in recomputed)
    _h("COUNTS_RECOMPUTED",
       index.get("total_params") == len(params) == 34
       and index.get("counts") == counts
       and index.get("group_counts") == gc
       and index.get("n_non_default_real_fea") == nd,
       "三档计数/分组计数/非默认真机变体数须与磁盘重算一致")

    sha_map = index.get("evidence_sha256_lf")
    used_ev = sorted({e["path"] for p_entry in params for e in p_entry["real_fea_evidence"]
                      if isinstance(e, dict) and isinstance(e.get("path"), str)})
    required_sha = {E50_BASELINE, *used_ev}
    sha_ok, sha_bad = e46_sha_ok(root, sha_map, required_sha)
    doc_ok, doc_bad = e46_doc_anchors_ok(root, index.get("doc_anchors"))
    _h("DOC_ANCHORS_AND_SHA256", sha_ok and doc_ok,
       f"文档锚点与证据 SHA256（EOL 归一化）须一致: {doc_bad or '-'} {sha_bad or '-'}")

    verdict = STALE if any(h["verdict"] != PASS for h in hard) else PASS
    return {
        "verdict": verdict, "index": str(p), "total_params": len(params),
        "declared_counts": index.get("counts"), "counts": counts,
        "group_counts": gc, "n_non_default_real_fea": nd,
        "hard_checks": hard, "doc_anchors_ok": doc_ok, "sha256_ok": sha_ok,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# E51：单实例 401 点求解时长台账与 §0 case/天上限口径校验（独立维度，只读）
# ---------------------------------------------------------------------------
E51_INDEX_JSON = "projects/results/ipm8p48s/e51_solve_duration_2026-12-25.json"
E51_BACKLOG = "docs/BACKLOG.md"
E51_DAILY = "docs/DAILY_LESSONS.md"
E51_S0_ANCHOR = "AEDT 单实例，单次 401 点 17–30 min；24h 连续理论 39"
E51_E46_ANCHOR = "case/天=**3 次 401 点 FEA 求解/天**"
E51_BAND_MIN_MIN = 17.0
E51_BAND_MAX_MIN = 30.0
E51_THEORY_39 = 39
E51_SLICES_PER_DESIGN_CASE = 3
E51_FLOAT_TOL = 1e-4
E51_HARD_IDS = (
    "S0_39_VS_BAND_RECOMPUTED", "DENOMINATOR_SEPARATED",
    "THEORY_NOT_CLAIMED_AS_MEASURED", "ALL_ENTRIES_EVIDENCE_LINKED",
    "NO_MACHINE_ABSOLUTE_PATHS", "SUMMARY_RECOMPUTED",
    "E34_TOTAL_VS_ANALYZE_OK_CORRECTED", "OVER_BAND_NOT_HIDDEN",
    "E46_CASE_PER_DAY_NOT_DESIGN_CASE", "FAILURE_EXCLUDED_FROM_MEASURED",
)


def e51_num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def e51_section0_check(claim: dict) -> dict:
    """独立重算 §0 的 17–30 min 与 39 case/天自洽性。"""
    lo, hi = E51_BAND_MIN_MIN, E51_BAND_MAX_MIN
    band_range = [round(1440.0 / hi, 4), round(1440.0 / lo, 4)]
    implied = round(1440.0 / E51_THEORY_39, 4)
    return {
        "band_range_per_day": band_range,
        "theory_39_implied_minutes": implied,
        "theory_in_band": lo <= implied <= hi,
        "declared_min": claim.get("declared_min_minutes"),
        "declared_max": claim.get("declared_max_minutes"),
        "declared_theory": claim.get("declared_theoretical_cases_per_day"),
        "theory_is_measured": claim.get("theory_is_measured_achievement"),
        "verdict": claim.get("verdict"),
    }


def e51_recompute_summary(entries: list) -> dict:
    """从 entries 独立重算汇总（不采信索引自述）。"""
    solve = [e for e in entries if e.get("phase") == "SOLVE_401"]
    ana = [e51_num(e.get("analyze_ok_s")) for e in solve]
    ana = [v for v in ana if v is not None]
    tot = [e51_num(e.get("total_s")) for e in solve]
    tot = [v for v in tot if v is not None]
    phases: dict[str, int] = {}
    for e in entries:
        ph = str(e.get("phase", ""))
        phases[ph] = phases.get(ph, 0) + 1
    return {
        "n_entries": len(entries), "n_by_phase": phases,
        "n_solve_401": len(solve),
        "analyze_ok_min_s": min(ana) if ana else None,
        "analyze_ok_max_s": max(ana) if ana else None,
        "analyze_ok_mean_s": round(sum(ana) / len(ana), 4) if ana else None,
        "total_min_s": min(tot) if tot else None,
        "total_max_s": max(tot) if tot else None,
        "n_within_17_30_min": sum(1020.0 <= v <= 1800.0 for v in ana),
        "n_over_30_min": sum(v > 1800.0 for v in ana),
        "n_under_17_min": sum(v < 1020.0 for v in ana),
        "n_total_over_30_min": sum(v > 1800.0 for v in tot),
        "n_no_repo_anchor": sum(e.get("doc_anchor") is None for e in entries),
        "n_doc_label_mismatch": sum(str(e.get("entry_id", "")).startswith("E34_noload_s")
                                    for e in solve),
        "n_failure_excluded": phases.get("ANALYZE_FAIL", 0),
    }


def e51_links_ok(root: Path, entries: list, claim: dict, denom: dict) -> tuple[bool, list[str]]:
    issues: list[str] = []
    for e in entries:
        eid = str(e.get("entry_id", "?"))
        for key in ("evidence_path", "secondary_evidence"):
            p = e.get(key)
            if p is None:
                continue
            s = str(p)
            if Path(s).is_absolute() or ":/" in s or "\\" in s:
                issues.append(f"{eid} {key} 机器绝对路径: {s}")
                continue
            if not (root / s).is_file():
                issues.append(f"{eid} {key} 不存在: {s}")
        anchor = e.get("doc_anchor")
        if anchor:
            ev = root / str(e.get("evidence_path", ""))
            if ev.is_file() and str(anchor) not in ev.read_text(encoding="utf-8"):
                issues.append(f"{eid} 文档锚点未逐字命中: {anchor}")
        logref = str(e.get("log_ref", ""))
        if not logref.startswith("RUN_DIR/") or ":/" in logref or "\\" in logref:
            issues.append(f"{eid} log_ref 非 RUN_DIR/<basename> 规范: {logref}")
        if e.get("phase") == "SOLVE_401":
            ana, tot = e51_num(e.get("analyze_ok_s")), e51_num(e.get("total_s"))
            if ana is not None and tot is not None:
                if abs(e51_num(e.get("overhead_s")) - (tot - ana)) > E51_FLOAT_TOL:
                    issues.append(f"{eid} overhead_s 与 TOTAL-ANALYZE_OK 不一致")
                if e.get("within_17_30_min") != (1020.0 <= ana <= 1800.0):
                    issues.append(f"{eid} within_17_30_min 漂移")
    for anchor, path in ((E51_S0_ANCHOR, E51_BACKLOG), (E51_E46_ANCHOR, E51_DAILY)):
        p = root / path
        if not p.is_file() or anchor not in p.read_text(encoding="utf-8"):
            issues.append(f"§0/E46 锚点漂移: {path} 缺 {anchor}")
    if str(claim.get("anchor", "")) != E51_S0_ANCHOR:
        issues.append("section0_claim.anchor 漂移")
    if str(denom.get("e46_anchor", "")) != E51_E46_ANCHOR:
        issues.append("denominators.e46_anchor 漂移")
    raw = (root / E51_INDEX_JSON).read_text(encoding="utf-8") if (root / E51_INDEX_JSON).is_file() else ""
    if "D:/" in raw or "D:\\" in raw:
        issues.append("证据 JSON 含机器绝对路径（违反 12-25 CI 新规）")
    return (not issues), issues


def e51_e34_correction_ok(entries: list) -> bool:
    """E34 三条必须保留 TOTAL 误标纠偏，且净 ANALYZE_OK < TOTAL。"""
    e34 = [e for e in entries if str(e.get("entry_id", "")).startswith("E34_noload_s")]
    if len(e34) != 3:
        return False
    for e in e34:
        ana, tot = e51_num(e.get("analyze_ok_s")), e51_num(e.get("total_s"))
        if ana is None or tot is None or ana >= tot:
            return False
        note = str(e.get("note", ""))
        if "TOTAL" not in note or ("误" not in note and "实为 TOTAL" not in note):
            return False
    return True


def check_solve_duration_ledger(root: Path = _HERE) -> dict:
    """E51 401 点时长台账与 §0 上限口径维度：三态 PASS/MISSING/STALE。"""
    p = root / E51_INDEX_JSON
    issues: list[str] = []
    hard = []
    if not p.is_file():
        return {"verdict": MISSING, "index": E51_INDEX_JSON,
                "issues": [f"E51 时长台账不存在: {E51_INDEX_JSON}"], "hard_checks": []}
    idx = json.loads(p.read_text(encoding="utf-8"))
    entries = idx.get("entries")
    claim = idx.get("section0_claim")
    denom = idx.get("denominators")
    summary = idx.get("summary")
    if not isinstance(entries, list) or not entries or not isinstance(claim, dict) \
            or not isinstance(denom, dict) or not isinstance(summary, dict):
        return {"verdict": MISSING, "index": E51_INDEX_JSON,
                "issues": ["E51 索引缺 entries/section0_claim/denominators/summary"],
                "hard_checks": []}

    s0 = e51_section0_check(claim)
    recalc = e51_recompute_summary(entries)
    links_ok, link_issues = e51_links_ok(root, entries, claim, denom)
    e34_ok = e51_e34_correction_ok(entries)
    over_band_ok = recalc["n_over_30_min"] > 0 and recalc["n_total_over_30_min"] > 0
    failure_ok = (recalc["n_failure_excluded"] >= 1 and
                  all(e.get("analyze_ok_s") is None
                      for e in entries if e.get("phase") == "ANALYZE_FAIL"))

    declared_summary_ok = True
    for k, v in recalc.items():
        dv = summary.get(k)
        if isinstance(v, (int, float)):
            if e51_num(dv) is None or abs(float(dv) - float(v)) > E51_FLOAT_TOL:
                declared_summary_ok = False
                issues.append(f"summary.{k} 独立重算不符: declared={dv} recomputed={v}")
        elif dv != v:
            declared_summary_ok = False
            issues.append(f"summary.{k} 独立重算不符")

    hard = [
        ("S0_39_VS_BAND_RECOMPUTED",
         s0["theory_in_band"] is False and abs(s0["theory_39_implied_minutes"] - 36.9231) < 1e-3
         and s0["band_range_per_day"] == [48.0, 84.7059]
         and s0["declared_min"] == E51_BAND_MIN_MIN
         and s0["declared_max"] == E51_BAND_MAX_MIN
         and s0["declared_theory"] == E51_THEORY_39
         and s0["verdict"] == "SELF_INCONSISTENT_DENOMINATOR_MIX"),
        ("DENOMINATOR_SEPARATED",
         denom.get("slices_per_design_case") == E51_SLICES_PER_DESIGN_CASE
         and set(denom.keys()) >= {"skew_slice_solve", "design_case", "ratio_slice_to_design_case"}
         and abs(e51_num(denom.get("theoretical_39_slices_to_design_cases")) - 13.0) < E51_FLOAT_TOL),
        ("THEORY_NOT_CLAIMED_AS_MEASURED", s0["theory_is_measured"] is False),
        ("ALL_ENTRIES_EVIDENCE_LINKED", links_ok and not link_issues),
        ("NO_MACHINE_ABSOLUTE_PATHS", "D:/" not in p.read_text(encoding="utf-8")
         and "D:\\" not in p.read_text(encoding="utf-8")),
        ("SUMMARY_RECOMPUTED", declared_summary_ok),
        ("E34_TOTAL_VS_ANALYZE_OK_CORRECTED", e34_ok and recalc["n_doc_label_mismatch"] == 3),
        ("OVER_BAND_NOT_HIDDEN", over_band_ok),
        ("E46_CASE_PER_DAY_NOT_DESIGN_CASE", E51_E46_ANCHOR in (root / E51_DAILY).read_text(encoding="utf-8")
         and "3 次 401 点 FEA 求解/天" in str(denom.get("e46_claim", ""))),
        ("FAILURE_EXCLUDED_FROM_MEASURED", failure_ok),
    ]
    hard_checks = [{"id": hid, "verdict": PASS if ok else STALE,
                    "issues": [] if ok else [f"{hid} 护栏破坏"]}
                   for hid, ok in hard]
    issues.extend(link_issues)
    for h in hard_checks:
        issues.extend(h["issues"])
    verdict = PASS if all(h["verdict"] == PASS for h in hard_checks) else STALE
    return {
        "verdict": verdict, "index": E51_INDEX_JSON,
        "section0": s0, "denominators": denom, "recomputed_summary": recalc,
        "hard_checks": hard_checks, "issues": issues,
    }


# ---------------------------------------------------------------------------
# E54：E49 Top-1 全损耗真机接入契约校验器独立维度（只读、不污染 E36 16 级）
# ---------------------------------------------------------------------------
E54_INDEX_JSON = "projects/results/ipm8p48s/e54_full_loss_top1_contract_2026-12-25.json"
E54_E49_JSON = "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json"
E54_E38_JSON = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E54_E13_JSON = "projects/results/e8e6/e8_post_b1_pad1248.json"
E54_BACKLOG = "docs/BACKLOG.md"
E54_E13_ANCHOR = "注意与 E13 94.9265%/157.0004 W 是**不同设计点**"
E54_T_AVG_NM = 24.9898
E54_P_CU_W = 113.786
E54_P_FE_W = 53.38777
E54_ETA_PCT = 95.9152
E54_E13_ETA_PCT = 94.9265
E54_E13_P_CU_W = 157.0004
E54_P_CU_LIMIT_W = 160.0
E54_ETA_TARGET_PCT = 93.8
E54_ROWS = 401
E54_TOL = 1e-4
E54_HARD_IDS = (
    "EXPORTS_3X6_401_TRANSIENT", "TORQUE_FOUR_VERBATIM",
    "LOSSES_VERBATIM_AND_PCU_LIMIT", "ETA_UPPER_BOUND_NOT_MEASURED",
    "E38_EVIDENCE_UNCHANGED", "E13_DIFFERENT_DESIGN_POINT_NOT_MIXED",
    "NO_ANALYTIC_PRESCREEN_AS_FEA", "NO_5PT_PADDING",
    "CHECKS_ALL_PASS", "E36_16_LEVEL_COUNTS_UNPOLLUTED",
)


def e54_close(a: object, b: float, tol: float = E54_TOL) -> bool:
    v = e51_num(a)
    return v is not None and abs(v - b) <= tol


def e54_rows_ok(e49: dict) -> bool:
    """3 片 × 6 条 Transient × 401 行 + avg_csv_rows 6 键全 401。"""
    exports = e49.get("exports")
    avg = e49.get("avg_csv_rows")
    if not isinstance(exports, list) or len(exports) != 3 or not isinstance(avg, dict):
        return False
    if len(avg) != 6 or any(v != E54_ROWS for v in avg.values()):
        return False
    for i, e in enumerate(exports):
        if not isinstance(e, dict):
            return False
        if e.get("slice") != i or e.get("status") != "PASS" or e.get("analyze_ok") is not True:
            return False
        if e.get("report_category") != "Transient":
            return False
        rows = e.get("rows")
        if not isinstance(rows, list) or len(rows) != 6 or any(r != E54_ROWS for r in rows):
            return False
    return True


def e54_values_from(e49: dict) -> dict | None:
    tf = e49.get("torque_four")
    ls = e49.get("losses_w")
    ef = e49.get("efficiency")
    if not isinstance(tf, dict) or not isinstance(ls, dict) or not isinstance(ef, dict):
        return None
    return {
        "t_avg_nm": tf.get("t_avg_nm"), "pp_pct": tf.get("pp_pct"),
        "main_harmonic_pct": tf.get("main_harmonic_pct"),
        "jump_max_pct": tf.get("jump_max_pct"), "torque_status": tf.get("status"),
        "P_cu": ls.get("P_cu"), "P_fe": ls.get("P_fe"),
        "P_pm": ls.get("P_pm"), "P_stray": ls.get("P_stray"),
        "eta_pct": ef.get("eta_pct"), "upper_bound": ef.get("upper_bound"),
    }


def e54_e38_sha_ok(e49: dict, e38_raw: bytes, idx: dict) -> bool:
    """E38 证据零改动：磁盘 raw SHA == E49 checks 记录 == E54 索引两处。"""
    checks = e49.get("checks")
    if not isinstance(checks, list):
        return False
    recorded = None
    for c in checks:
        if isinstance(c, dict) and "E38" in str(c.get("name", "")) and "零改动" in str(c.get("name", "")):
            recorded = c.get("value")
            break
    variants = _sha256_eol_variants(e38_raw)
    ref = idx.get("e38_reference", {})
    return (isinstance(recorded, str) and recorded in variants
            and ref.get("sha256_in_e49_checks") in variants
            and ref.get("sha256_disk_raw") in variants)


def e54_e13_design_point_ok(e13: dict, idx: dict) -> bool:
    g = e13.get("geometry", {})
    guard = idx.get("different_design_point_guard", {})
    return (g.get("conductors_per_slot") == 8
            and "single-slice" in str(g.get("slice", ""))
            and e54_close(e13.get("eta_pct"), E54_E13_ETA_PCT)
            and e54_close((e13.get("losses_w") or {}).get("P_cu"), E54_E13_P_CU_W)
            and e54_close(guard.get("e13_eta_pct"), E54_E13_ETA_PCT)
            and e54_close(guard.get("e13_p_cu_w"), E54_E13_P_CU_W)
            and guard.get("verdict") == "MIXING_FORBIDDEN")


def check_full_loss_top1(root: Path = _HERE) -> dict:
    """E54 全损耗 Top-1 维度：三态 PASS/MISSING/STALE，独立于 E36 16 级 counts。"""
    idxp = root / E54_INDEX_JSON
    if not idxp.is_file():
        return {"verdict": MISSING, "index": E54_INDEX_JSON,
                "issues": [f"E54 索引不存在: {E54_INDEX_JSON}"], "hard_checks": []}
    raw_idx = idxp.read_text(encoding="utf-8")
    idx = json.loads(raw_idx)
    src = idx.get("source_evidence", {})
    paths = {k: (v or {}).get("path") for k, v in src.items()}
    if any(not p for p in paths.values()) or "exports" not in idx:
        return {"verdict": MISSING, "index": E54_INDEX_JSON,
                "issues": ["E54 索引缺 source_evidence.path 或 exports"], "hard_checks": []}
    blobs = {}
    for k, rel in paths.items():
        p = root / str(rel)
        if not p.is_file():
            return {"verdict": MISSING, "index": E54_INDEX_JSON,
                    "issues": [f"E54 证据缺失: {rel}"], "hard_checks": []}
        blobs[k] = p.read_bytes()
    e49 = json.loads(blobs["e49"].decode("utf-8"))
    e13 = json.loads(blobs["e13"].decode("utf-8"))
    vals = e54_values_from(e49)
    if vals is None:
        return {"verdict": MISSING, "index": E54_INDEX_JSON,
                "issues": ["E49 证据缺 torque_four/losses_w/efficiency"],
                "hard_checks": []}

    rows_ok = e54_rows_ok(e49)
    exp = idx.get("exports", {})
    idx_rows_ok = (exp.get("n_slices") == 3 and exp.get("n_exports_per_slice") == 6
                   and exp.get("report_category") == "Transient"
                   and exp.get("rows_per_export") == E54_ROWS
                   and exp.get("analyze_ok") == [True, True, True]
                   and exp.get("status") == ["PASS", "PASS", "PASS"]
                   and exp.get("avg_csv_rows") == e49.get("avg_csv_rows"))
    tf = idx.get("torque_four", {})
    ls = idx.get("losses_w", {})
    ef = idx.get("efficiency", {})
    torque_ok = all(e54_close(tf.get(k), vals[k]) for k in
                    ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct")) \
        and e54_close(vals["t_avg_nm"], E54_T_AVG_NM) and vals["torque_status"] == "PASS"
    losses_ok = (e54_close(ls.get("P_cu"), E54_P_CU_W)
                 and e54_close(ls.get("P_fe"), E54_P_FE_W)
                 and e54_close(vals["P_cu"], E54_P_CU_W)
                 and e54_close(vals["P_fe"], E54_P_FE_W)
                 and vals["P_cu"] <= E54_P_CU_LIMIT_W
                 and ls.get("p_cu_limit_w") == E54_P_CU_LIMIT_W)
    eta_ok = (e54_close(ef.get("eta_pct"), E54_ETA_PCT)
              and e54_close(vals["eta_pct"], E54_ETA_PCT)
              and ef.get("upper_bound") is True and vals["upper_bound"] is True
              and e54_close(ef.get("target_min_pct"), E54_ETA_TARGET_PCT)
              and vals["eta_pct"] >= E54_ETA_TARGET_PCT
              and "NOT_MODELLED" in str(ef.get("reason", "")))
    sha_ok = all(
        (v or {}).get("sha256_raw") in _sha256_eol_variants(blobs[k])
        and hashlib.sha256(blobs[k].replace(b"\r\n", b"\n")).hexdigest() == (v or {}).get("sha256_lf")
        for k, v in src.items()
    )
    e38_ok = e54_e38_sha_ok(e49, blobs["e38"], idx)
    e13_ok = e54_e13_design_point_ok(e13, idx)
    design = idx.get("design_top1", {})
    no_mix_ok = (e13_ok
                 and design.get("cps") == 7 and design.get("n_slices") == 3
                 and design.get("t_pm") == 0.96 and design.get("pole_arc") == 0.83
                 and E54_E13_ANCHOR in (root / E54_BACKLOG).read_text(encoding="utf-8")
                 and E54_E13_ANCHOR in str(idx["different_design_point_guard"].get("anchor", "")))
    no_analytic_ok = (e49.get("verdict") == "PASS" and vals["upper_bound"] is True
                      and all(tok not in str(ef.get("reason", ""))
                              for tok in ("prescreen", "PREDICTED")))
    no_5pt_ok = rows_ok and idx_rows_ok
    checks_ok = (isinstance(e49.get("checks"), list)
                 and len(e49["checks"]) == 7
                 and all(c.get("status") == "PASS" for c in e49["checks"]))
    counts_ok = (list(idx.get("hard_checks_expected", [])) == list(E54_HARD_IDS)
                 and "D:/" not in raw_idx and "D:\\" not in raw_idx)
    hard = [
        ("EXPORTS_3X6_401_TRANSIENT", rows_ok and idx_rows_ok),
        ("TORQUE_FOUR_VERBATIM", torque_ok),
        ("LOSSES_VERBATIM_AND_PCU_LIMIT", losses_ok),
        ("ETA_UPPER_BOUND_NOT_MEASURED", eta_ok),
        ("E38_EVIDENCE_UNCHANGED", e38_ok and sha_ok),
        ("E13_DIFFERENT_DESIGN_POINT_NOT_MIXED", no_mix_ok),
        ("NO_ANALYTIC_PRESCREEN_AS_FEA", no_analytic_ok),
        ("NO_5PT_PADDING", no_5pt_ok),
        ("CHECKS_ALL_PASS", checks_ok),
        ("E36_16_LEVEL_COUNTS_UNPOLLUTED", counts_ok),
    ]
    hard_checks = [{"id": hid, "verdict": PASS if ok else STALE,
                    "issues": [] if ok else [f"{hid} 护栏破坏"]}
                   for hid, ok in hard]
    issues = [i for h in hard_checks for i in h["issues"]]
    return {
        "verdict": PASS if all(h["verdict"] == PASS for h in hard_checks) else STALE,
        "index": E54_INDEX_JSON, "values_recomputed": vals,
        "e38_sha256_disk": hashlib.sha256(blobs["e38"]).hexdigest(),
        "e49_sha256_disk": hashlib.sha256(blobs["e49"]).hexdigest(),
        "e13_sha256_disk": hashlib.sha256(blobs["e13"]).hexdigest(),
        "hard_checks": hard_checks, "issues": issues,
    }


# ---------------------------------------------------------------------------
# E56：E49 vs E13 效率上界口径对照台账（独立维度，只读）
# ---------------------------------------------------------------------------
E56_INDEX_JSON = "projects/results/ipm8p48s/e56_efficiency_bound_2026-12-25.json"
E56_E49_JSON = E54_E49_JSON
E56_E13_JSON = E54_E13_JSON
E56_BACKLOG = E54_BACKLOG
E56_MULTI_DOC = "docs/MULTIPHYSICS_INTERFACES.md"
E56_E13_ANCHOR = E54_E13_ANCHOR
E56_C2_ANCHOR = "热 FEA 输入必须用**真机口径** 157.0004 + 50.8380 W"
E56_OMEGA = 157.079633
E56_TOL = 1e-3
E56_HARD_IDS = (
    "SHA_BOTH_VERBATIM", "TWO_DIFFERENT_DESIGN_POINTS",
    "ETA_UPPER_BOUND_FORMULA_RECOMPUTED", "P_STRAY_NOT_MODELLED_BOUNDARY",
    "P_PM_NOT_MEASURED_BOUNDARY", "MATERIAL_SUBSTITUTION_DECLARED",
    "DELTA_INDEPENDENTLY_RECOMPUTED", "NO_OLD_NUMBER_AS_NEW_PERFORMANCE",
    "THERMAL_INPUT_CALIBER_SEPARATED", "DOC_ANCHORS_VERBATIM",
)


def e56_eta_recompute(t_avg_nm: object, losses: dict, omega: float = E56_OMEGA) -> float | None:
    t = e51_num(t_avg_nm)
    if t is None or not isinstance(losses, dict):
        return None
    total_loss = sum(e51_num(losses.get(k)) or 0.0 for k in ("P_cu", "P_fe", "P_pm", "P_stray"))
    p_mech = t * omega
    return round(p_mech / (p_mech + total_loss) * 100.0, 5) if p_mech > 0 else None


def e56_delta_from(e49: dict, e13: dict) -> dict | None:
    e49_loss, e13_loss = e49.get("losses_w"), e13.get("losses_w")
    e49_eta, e13_eta = (e49.get("efficiency") or {}).get("eta_pct"), e13.get("eta_pct")
    t49 = (e49.get("torque_four") or {}).get("t_avg_nm")
    t13 = (e13.get("torque") or {}).get("t_avg_nm")
    if not all(isinstance(d, dict) for d in (e49_loss, e13_loss)):
        return None
    if any(e51_num(v) is None for v in (e49_eta, e13_eta, t49, t13)):
        return None
    p49, p13 = e51_num(e49_eta), e51_num(e13_eta)
    cu49, cu13 = e51_num(e49_loss["P_cu"]), e51_num(e13_loss["P_cu"])
    fe49, fe13 = e51_num(e49_loss["P_fe"]), e51_num(e13_loss["P_fe"])
    return {
        "eta_percentage_points": round(p49 - p13, 4),
        "P_cu_w": round(cu49 - cu13, 4),
        "P_cu_pct": round((cu49 - cu13) / cu13 * 100.0, 4),
        "P_fe_w": round(fe49 - fe13, 5),
        "P_fe_pct": round((fe49 - fe13) / fe13 * 100.0, 4),
        "total_modelled_loss_w": round(
            (cu49 + fe49) - (cu13 + fe13), 5),
        "t_avg_nm": round(e51_num(t49) - e51_num(t13), 5),
        "t_avg_pct": round((e51_num(t49) - e51_num(t13)) / e51_num(t13) * 100.0, 4),
    }


def check_efficiency_bound(root: Path = _HERE) -> dict:
    """E56 效率上界口径对照维度：三态 PASS/MISSING/STALE，独立于 E36 16 级 counts。"""
    p = root / E56_INDEX_JSON
    if not p.is_file():
        return {"verdict": MISSING, "index": E56_INDEX_JSON,
                "issues": [f"E56 台账不存在: {E56_INDEX_JSON}"], "hard_checks": []}
    raw = p.read_text(encoding="utf-8")
    idx = json.loads(raw)
    if "e49" not in idx or "e13" not in idx or "delta_e49_minus_e13" not in idx:
        return {"verdict": MISSING, "index": E56_INDEX_JSON,
                "issues": ["E56 索引缺 e49/e13/delta_e49_minus_e13"], "hard_checks": []}
    blobs = {}
    data = {}
    for k in ("e49", "e13"):
        rel = (idx[k] or {}).get("path")
        src = root / str(rel)
        if not rel or not src.is_file():
            return {"verdict": MISSING, "index": E56_INDEX_JSON,
                    "issues": [f"E56 证据缺失: {rel}"], "hard_checks": []}
        blobs[k] = src.read_bytes()
        data[k] = json.loads(blobs[k].decode("utf-8"))
    e49, e13 = data["e49"], data["e13"]
    sha_ok = all(
        idx[k].get("sha256_raw") in _sha256_eol_variants(blobs[k])
        and hashlib.sha256(blobs[k].replace(b"\r\n", b"\n")).hexdigest() == idx[k].get("sha256_lf")
        for k in ("e49", "e13"))
    design_ok = (idx["e49"]["design"]["cps"] == 7 and idx["e49"]["design"]["n_slices"] == 3
                 and idx["e49"]["design"]["skew_slot"] == 0.75
                 and idx["e13"]["design"]["cps"] == 8
                 and "single-slice" in str(idx["e13"]["design"]["slice"]))
    eta49_disk = (e49.get("efficiency") or {}).get("eta_pct")
    eta13_disk = e13.get("eta_pct")
    t49 = (e49.get("torque_four") or {}).get("t_avg_nm")
    t13 = (e13.get("torque") or {}).get("t_avg_nm")
    eta49_rc = e56_eta_recompute(t49, e49.get("losses_w") or {})
    eta13_rc = e56_eta_recompute(t13, e13.get("losses_w") or {})
    eta_formula_ok = (eta49_rc is not None and eta13_rc is not None
                      and abs(eta49_rc - e51_num(eta49_disk)) <= E56_TOL
                      and abs(eta13_rc - e51_num(eta13_disk)) <= E56_TOL
                      and (e49.get("efficiency") or {}).get("upper_bound") is True
                      and idx["e49"]["upper_bound"] is True
                      and idx["e13"]["upper_bound"] is True)
    ub = idx.get("eta_upper_bound_caliber", {})
    e13_unmod = e13.get("unmodelled", {})
    pstray_ok = (ub.get("p_stray_status") == "NOT_MODELLED"
                 and e13_unmod.get("P_stray", {}).get("status") == "NOT_MODELLED"
                 and "NOT_MODELLED" in str((e49.get("efficiency") or {}).get("reason", "")))
    ppm_ok = ("NOT_MEASURED" in str(ub.get("p_pm_status_e13", ""))
              and "NOT_MEASURED" in str(e13_unmod.get("P_pm", {}).get("status", ""))
              and "占位" in str(ub.get("p_pm_status_e49", "")))
    mat = idx.get("material_substitution", {})
    mat_ok = ("JFE 35JN270" in str(mat.get("library_curve_used", ""))
              and "M270-35A" in str(mat.get("declared_design", ""))
              and "待验证" in str(mat.get("status", ""))
              and "JFE 35JN270" in str((e49.get("efficiency") or {}).get("reason", ""))
              and "JFE 35JN270" in str(e13.get("assumption", "")))
    delta_rc = e56_delta_from(e49, e13)
    decl_delta = idx["delta_e49_minus_e13"]
    delta_ok = (delta_rc is not None and isinstance(decl_delta, dict)
                and all(abs(e51_num(decl_delta.get(k)) - delta_rc[k]) <= E56_TOL
                        for k in delta_rc))
    no_old_ok = (e54_close(eta49_disk, 95.9152, 1e-4)
                 and e54_close(eta13_disk, 94.9265, 1e-4)
                 and e54_close((e49.get("losses_w") or {}).get("P_cu"), 113.786, 1e-4)
                 and e54_close((e13.get("losses_w") or {}).get("P_cu"), 157.0004, 1e-3)
                 and "不同设计点" in str(decl_delta.get("interpretation", "")))
    thermal = idx.get("thermal_input_boundary", {})
    lptn_txt = str(thermal.get("lptn_forbidden", ""))
    thermal_ok = ("157.0004 + 50.8380 W" in str(thermal.get("e13_c2_anchor", ""))
                  and "167.17377 W" in str(thermal.get("e49_modelled_anchor", ""))
                  and "256.52" in lptn_txt
                  and "不得冒充" in lptn_txt
                  and "不作" not in lptn_txt and "可作 FEA" not in lptn_txt)
    anchors = idx.get("doc_anchors", [])
    anchors_ok = (len(anchors) == 2
                  and all((root / str(a.get("path", ""))).is_file()
                          and str(a.get("text", "")) in
                          (root / str(a["path"])).read_text(encoding="utf-8")
                          for a in anchors)
                  and E56_E13_ANCHOR in (root / E56_BACKLOG).read_text(encoding="utf-8")
                  and E56_C2_ANCHOR in (root / E56_MULTI_DOC).read_text(encoding="utf-8")
                  and "D:/" not in raw and "D:\\" not in raw)
    hard = [
        ("SHA_BOTH_VERBATIM", sha_ok),
        ("TWO_DIFFERENT_DESIGN_POINTS", design_ok),
        ("ETA_UPPER_BOUND_FORMULA_RECOMPUTED", eta_formula_ok),
        ("P_STRAY_NOT_MODELLED_BOUNDARY", pstray_ok),
        ("P_PM_NOT_MEASURED_BOUNDARY", ppm_ok),
        ("MATERIAL_SUBSTITUTION_DECLARED", mat_ok),
        ("DELTA_INDEPENDENTLY_RECOMPUTED", delta_ok),
        ("NO_OLD_NUMBER_AS_NEW_PERFORMANCE", no_old_ok),
        ("THERMAL_INPUT_CALIBER_SEPARATED", thermal_ok),
        ("DOC_ANCHORS_VERBATIM", anchors_ok),
    ]
    hard_checks = [{"id": hid, "verdict": PASS if ok else STALE,
                    "issues": [] if ok else [f"{hid} 护栏破坏"]}
                   for hid, ok in hard]
    return {
        "verdict": PASS if all(h["verdict"] == PASS for h in hard_checks) else STALE,
        "index": E56_INDEX_JSON, "delta_recomputed": delta_rc,
        "eta_recomputed": {"e49_pct": eta49_rc, "e13_pct": eta13_rc},
        "hard_checks": hard_checks,
        "issues": [i for h in hard_checks for i in h["issues"]],
    }


# ---------------------------------------------------------------------------
# E65：E57 平衡点 A 负载四项 + 全损耗 P_cu 接入契约校验器独立维度（只读）
# ---------------------------------------------------------------------------
E65_INDEX_JSON = "projects/results/ipm8p48s/e65_e57_full_loss_contract_2026-12-30.json"
E65_E57_JSON = "projects/results/ipm8p48s/e57_capsule_a_full_loss_2026-12-29.json"
E65_E49_JSON = E54_E49_JSON
E65_NOLOAD_JSON = "projects/results/ipm8p48s/capsule_a_noload_check.json"
E65_BACKLOG = "docs/BACKLOG.md"
E65_DAILY = "docs/DAILY_LESSONS.md"
E65_BACKLOG_ANCHOR = "P_cu 88.9731 W ≤ E49 113.7860 W（−24.8129 W / −21.81%）"
E65_DAILY_ANCHOR = "E57 DONE（单日唯一三片真机，负载四项 + 全损耗 401 点全 PASS）"
E65_IMAX_TABLE = ((118.0, 15.688), (125.0, 14.810),
                  (132.0, 14.024), (145.0, 12.767))
E65_OMEGA = 157.079633
E65_T_AVG_NM = 25.0029
E65_PP_PCT = 3.4193
E65_HARM_PCT = 0.6884
E65_JUMP_PCT = 1.3598
E65_P_CU_W = 88.97307
E65_P_FE_W = 52.93733
E65_ETA_PCT = 96.5127
E65_P_CU_LIMIT_W = 113.786
E65_ETA_TARGET_PCT = 93.8
E65_BEMF_V = 137.65490044384856
E65_IMAX_A = 13.477214626314026
E65_ROWS = 401
E65_TOL = 1e-4
E65_PCT_TOL = 2e-4
E65_FLOAT_TOL = 1e-9
E65_HARD_IDS = (
    "EXPORTS_3X6_401_TRANSIENT", "TORQUE_FOUR_VERBATIM_AND_CRITERIA",
    "LOSSES_VERBATIM_AND_PCU_LIMIT", "ETA_UPPER_BOUND_FORMULA_RECOMPUTED",
    "IMAX_FROM_NOLOAD_BEMF", "E49_DESIGN_POINT_NOT_MIXED",
    "COPPER_ESTIMATE_CROSSCHECK_BOUNDARY", "NO_ANALYTIC_PRESCREEN_AS_FEA",
    "NO_5PT_PADDING", "CHECKS_ALL_PASS", "E36_16_LEVEL_COUNTS_UNPOLLUTED",
)


def e65_close(a: object, b: float, tol: float = E65_TOL) -> bool:
    v = e51_num(a)
    return v is not None and abs(v - b) <= tol


def e65_imax_from_bemf(e_rms: object) -> float | None:
    """冻结 projects/IPM_8p48s/ipm_m3_load.py::imax_from_bemf 的线性插值（只读复制常量）。"""
    e = e51_num(e_rms)
    if e is None:
        return None
    if e <= E65_IMAX_TABLE[0][0]:
        return E65_IMAX_TABLE[0][1]
    if e >= E65_IMAX_TABLE[-1][0]:
        return E65_IMAX_TABLE[-1][1]
    for (e0, i0), (e1, i1) in zip(E65_IMAX_TABLE, E65_IMAX_TABLE[1:]):
        if e0 <= e <= e1:
            return i0 + (i1 - i0) * (e - e0) / (e1 - e0)
    return None


def e65_eta_recompute(t_avg_nm: object, losses: dict,
                      omega: float = E65_OMEGA) -> float | None:
    t = e51_num(t_avg_nm)
    if t is None or not isinstance(losses, dict):
        return None
    total_loss = sum(e51_num(losses.get(k)) or 0.0
                     for k in ("P_cu", "P_fe", "P_pm", "P_stray"))
    p_mech = t * omega
    return round(p_mech / (p_mech + total_loss) * 100.0, 5) if p_mech > 0 else None


def e65_rows_ok(e57: dict) -> bool:
    """3 片 × 6 条 Transient × 401 行 + avg_csv_rows 6 键全 401。"""
    exports = e57.get("exports")
    avg = e57.get("avg_csv_rows")
    if not isinstance(exports, list) or len(exports) != 3 or not isinstance(avg, dict):
        return False
    if len(avg) != 6 or any(v != E65_ROWS for v in avg.values()):
        return False
    for i, e in enumerate(exports):
        if not isinstance(e, dict):
            return False
        if e.get("slice") != i or e.get("status") != "PASS" or e.get("analyze_ok") is not True:
            return False
        if e.get("report_category") != "Transient":
            return False
        rows = e.get("rows")
        if not isinstance(rows, list) or len(rows) != 6 or any(r != E65_ROWS for r in rows):
            return False
    return True


def check_e57_capsule_a_full_loss(root: Path = _HERE) -> dict:
    """E65 E57 负载四项 + 全损耗维度：三态 PASS/MISSING/STALE，独立于 E36 16 级 counts。"""
    p = root / E65_INDEX_JSON
    if not p.is_file():
        return {"verdict": MISSING, "index": E65_INDEX_JSON,
                "issues": [f"E65 索引不存在: {E65_INDEX_JSON}"], "hard_checks": []}
    raw_idx = p.read_text(encoding="utf-8")
    idx = json.loads(raw_idx)
    src = idx.get("source_evidence", {})
    paths = {k: (v or {}).get("path") for k, v in src.items()}
    if any(not q for q in paths.values()) or "torque_four" not in idx or "exports" not in idx:
        return {"verdict": MISSING, "index": E65_INDEX_JSON,
                "issues": ["E65 索引缺 source_evidence.path / torque_four / exports"],
                "hard_checks": []}
    blobs = {}
    for k, rel in paths.items():
        fp = root / str(rel)
        if not fp.is_file():
            return {"verdict": MISSING, "index": E65_INDEX_JSON,
                    "issues": [f"E65 证据缺失: {rel}"], "hard_checks": []}
        blobs[k] = fp.read_bytes()
    e57 = json.loads(blobs["e57"].decode("utf-8"))
    e49 = json.loads(blobs["e49"].decode("utf-8"))
    noload = json.loads(blobs["noload"].decode("utf-8"))
    tf = e57.get("torque_four")
    ls = e57.get("losses_w")
    ef = e57.get("efficiency")
    if not all(isinstance(d, dict) for d in (tf, ls, ef)):
        return {"verdict": MISSING, "index": E65_INDEX_JSON,
                "issues": ["E57 证据缺 torque_four/losses_w/efficiency"],
                "hard_checks": []}

    sha_ok = all(
        (v or {}).get("sha256_raw") in _sha256_eol_variants(blobs[k])
        and hashlib.sha256(blobs[k].replace(b"\r\n", b"\n")).hexdigest() == (v or {}).get("sha256_lf")
        for k, v in src.items()
    )
    rows_ok = e65_rows_ok(e57)
    exp = idx.get("exports", {})
    idx_rows_ok = (exp.get("n_slices") == 3 and exp.get("n_exports_per_slice") == 6
                   and exp.get("report_category") == "Transient"
                   and exp.get("rows_per_export") == E65_ROWS
                   and exp.get("analyze_ok") == [True, True, True]
                   and exp.get("status") == ["PASS", "PASS", "PASS"]
                   and exp.get("avg_csv_rows") == e57.get("avg_csv_rows"))
    idxtf = idx.get("torque_four", {})
    crit = idxtf.get("criteria", {})
    t_avg = e51_num(tf.get("t_avg_nm"))
    torque_ok = (
        t_avg is not None and crit.get("t_avg_range_nm") == [22.5, 27.5]
        and crit.get("pp_max_pct") == 10.0 and crit.get("main_harmonic_max_pct") == 5.0
        and crit.get("jump_max_pct") == 15.0
        and all(e65_close(idxtf.get(k), tf.get(k)) for k in
                ("t_avg_nm", "pp_nm", "pp_pct", "main_harmonic_nm",
                 "main_harmonic_pct", "jump_max_nm", "jump_max_pct"))
        and e65_close(tf.get("t_avg_nm"), E65_T_AVG_NM)
        and e65_close(tf.get("pp_pct"), E65_PP_PCT)
        and e65_close(tf.get("main_harmonic_pct"), E65_HARM_PCT)
        and e65_close(tf.get("jump_max_pct"), E65_JUMP_PCT)
        and tf.get("status") == "PASS"
        and 22.5 <= t_avg <= 27.5
        and e65_close(tf.get("pp_pct"), e51_num(tf.get("pp_nm")) / t_avg * 100.0, E65_PCT_TOL)
        and e65_close(tf.get("main_harmonic_pct"),
                      e51_num(tf.get("main_harmonic_nm")) / t_avg * 100.0, E65_PCT_TOL)
        and e65_close(tf.get("jump_max_pct"),
                      e51_num(tf.get("jump_max_nm")) / t_avg * 100.0, E65_PCT_TOL)
    )
    idxls = idx.get("losses_w", {})
    fe_split_obj = ls.get("P_fe_split") or {}
    fe_split = e51_num(fe_split_obj.get("P_fe_stator")) or 0.0
    fe_rotor = e51_num(fe_split_obj.get("P_fe_rotor")) or 0.0
    losses_ok = (
        all(e65_close(idxls.get(k), ls.get(k)) for k in
            ("P_cu", "P_fe", "P_pm", "P_stray", "P_fe_designlevel_crosscheck"))
        and e65_close(idxls.get("P_fe_stator"), fe_split_obj.get("P_fe_stator"))
        and e65_close(idxls.get("P_fe_rotor"), fe_split_obj.get("P_fe_rotor"))
        and e65_close(ls.get("P_cu"), E65_P_CU_W)
        and e65_close(ls.get("P_fe"), E65_P_FE_W)
        and e51_num(ls.get("P_cu")) <= E65_P_CU_LIMIT_W
        and idxls.get("p_cu_limit_w") == E65_P_CU_LIMIT_W
        and abs(fe_split + fe_rotor - E65_P_FE_W) <= 1e-4
        and e65_close(ls.get("P_fe_designlevel_crosscheck"), ls.get("P_fe"))
    )
    eta_rc = e65_eta_recompute(tf.get("t_avg_nm"), ls)
    idxef = idx.get("efficiency", {})
    eta_ok = (
        eta_rc is not None and abs(eta_rc - E65_ETA_PCT) <= E65_TOL
        and e65_close(ef.get("eta_pct"), E65_ETA_PCT, E65_TOL)
        and e65_close(idxef.get("eta_pct"), E65_ETA_PCT, E65_TOL)
        and e65_close(idxef.get("eta_recomputed_pct"), eta_rc, E65_TOL)
        and idxef.get("omega_rad_s") == E65_OMEGA
        and idxef.get("upper_bound") is True and ef.get("upper_bound") is True
        and e65_close(idxef.get("target_min_pct"), E65_ETA_TARGET_PCT)
        and e51_num(ef.get("eta_pct")) >= E65_ETA_TARGET_PCT
        and all(tok in str(ef.get("reason", "")) + str(idxef.get("reason", ""))
                for tok in ("NOT_MODELLED", "JFE 35JN270", "待验证"))
        and "上界" in str(idxef.get("forbidden_claim", ""))
    )
    design = idx.get("design_e57", {})
    noload_checks = noload.get("checks", [])
    bemf_meas = next((c.get("value") for c in noload_checks
                      if isinstance(c, dict) and "BEMF" in str(c.get("name", ""))), None)
    imax_rc = e65_imax_from_bemf(bemf_meas)
    frozen = idx.get("frozen_imax_source", {})
    imax_ok = (
        imax_rc is not None and abs(imax_rc - E65_IMAX_A) <= E65_FLOAT_TOL
        and e65_close(design.get("bemf_v"), E65_BEMF_V, E65_TOL)
        and e65_close(design.get("imax_a"), E65_IMAX_A, E65_FLOAT_TOL)
        and e65_close(design.get("imax_recomputed"), imax_rc, E65_FLOAT_TOL)
        and e65_close((e57.get("design") or {}).get("imax_a"), E65_IMAX_A, E65_FLOAT_TOL)
        and e65_close((e57.get("design") or {}).get("bemf_v"), E65_BEMF_V, E65_TOL)
        and "imax_from_bemf" in str(design.get("imax_source", ""))
        and frozen.get("path") == "projects/IPM_8p48s/ipm_m3_load.py"
        and frozen.get("function") == "imax_from_bemf"
        and [list(t) for t in E65_IMAX_TABLE] == frozen.get("table")
    )
    e49_ref = idx.get("e49_reference", {})
    p49 = e51_num((e49.get("losses_w") or {}).get("P_cu"))
    cu57 = e51_num(ls.get("P_cu"))
    d_pcu = None if p49 is None or cu57 is None else round(cu57 - p49, 5)
    d_pcu_pct = None if d_pcu is None or not p49 else round(d_pcu / p49 * 100.0, 4)
    d_eta = e51_num(ef.get("eta_pct")) - e51_num((e49.get("efficiency") or {}).get("eta_pct")) \
        if e51_num((e49.get("efficiency") or {}).get("eta_pct")) is not None else None
    e49_ok = (
        p49 is not None and e65_close(p49, E65_P_CU_LIMIT_W)
        and e65_close((e49.get("losses_w") or {}).get("P_fe"), E54_P_FE_W)
        and e65_close((e49.get("efficiency") or {}).get("eta_pct"), E54_ETA_PCT)
        and e65_close((e49.get("torque_four") or {}).get("t_avg_nm"), E54_T_AVG_NM)
        and d_pcu is not None and e65_close(e49_ref.get("delta_p_cu_w"), d_pcu)
        and e65_close(e49_ref.get("delta_p_cu_pct"), d_pcu_pct)
        and e65_close(e49_ref.get("delta_eta_percentage_points"), d_eta)
        and e49_ref.get("different_design_point_verdict") == "MIXING_FORBIDDEN"
        and "单变量" in str(e49_ref.get("interpretation", ""))
        and "禁混比" in str(e49_ref.get("interpretation", ""))
        and sha_ok
    )
    cc = idx.get("copper_estimate_crosscheck", {})
    est = e51_num(cc.get("estimated_w"))
    meas = e51_num(cc.get("measured_w"))
    cc_d = None if est is None or meas is None else round(meas - est, 5)
    cc_dpct = None if cc_d is None or not est else round(cc_d / est * 100.0, 4)
    cc_ok = (
        e65_close(est, 89.02) and e65_close(meas, E65_P_CU_W)
        and e65_close(cc.get("delta_w"), cc_d)
        and e65_close(cc.get("delta_pct"), cc_dpct, 1e-3)
        and cc.get("assumption") == "待验证"
        and "禁冒充" in str(cc.get("boundary", ""))
        and e65_close((e57.get("copper_estimate_crosscheck") or {}).get("estimated_w"), 89.02)
        and e65_close((e57.get("copper_estimate_crosscheck") or {}).get("measured_w"), E65_P_CU_W)
    )
    reason = str(ef.get("reason", "")) + str(idxef.get("reason", ""))
    forbidden = [str(s) for s in idx.get("forbidden_sources", [])]
    no_analytic_ok = (
        e57.get("verdict") == "PASS" and idxtf.get("status") == "PASS"
        and ef.get("upper_bound") is True
        and all(tok not in reason for tok in ("prescreen", "PREDICTED"))
        and any("解析铜窗估算" in s and "冒充" in s for s in forbidden)
        and any("E49" in s and "冒充" in s for s in forbidden)
        and any("单变量提升" in s for s in forbidden)
        and any("P_stray NOT_MODELLED" in s for s in e57.get("boundaries", []))
        and any("禁混比" in s for s in e57.get("boundaries", []))
    )
    first_check = (e57.get("checks") or [{}])[0]
    no_5pt_ok = rows_ok and idx_rows_ok and first_check.get("value") == e57.get("avg_csv_rows")
    checks_ok = (
        isinstance(e57.get("checks"), list) and len(e57["checks"]) == 8
        and all(c.get("status") == "PASS" for c in e57["checks"])
        and e57.get("verdict") == "PASS"
        and (e57.get("geometry_checks") or {}).get("status") == "PASS"
        and len((e57.get("geometry_checks") or {}).get("checks", [])) == 9
        and all(c.get("status") == "PASS"
                for c in (e57.get("geometry_checks") or {}).get("checks", []))
    )
    anchors = idx.get("doc_anchors", [])
    counts_ok = (
        list(idx.get("hard_checks_expected", [])) == list(E65_HARD_IDS)
        and "D:/" not in raw_idx and "D:\\" not in raw_idx
        and len(anchors) == 2
        and all((root / str(a.get("path", ""))).is_file()
                and str(a.get("text", "")) in
                (root / str(a["path"])).read_text(encoding="utf-8")
                for a in anchors)
        and E65_BACKLOG_ANCHOR in (root / E65_BACKLOG).read_text(encoding="utf-8")
        and E65_DAILY_ANCHOR in (root / E65_DAILY).read_text(encoding="utf-8")
    )
    hard = [
        ("EXPORTS_3X6_401_TRANSIENT", rows_ok and idx_rows_ok and sha_ok),
        ("TORQUE_FOUR_VERBATIM_AND_CRITERIA", torque_ok),
        ("LOSSES_VERBATIM_AND_PCU_LIMIT", losses_ok),
        ("ETA_UPPER_BOUND_FORMULA_RECOMPUTED", eta_ok),
        ("IMAX_FROM_NOLOAD_BEMF", imax_ok),
        ("E49_DESIGN_POINT_NOT_MIXED", e49_ok),
        ("COPPER_ESTIMATE_CROSSCHECK_BOUNDARY", cc_ok),
        ("NO_ANALYTIC_PRESCREEN_AS_FEA", no_analytic_ok),
        ("NO_5PT_PADDING", no_5pt_ok),
        ("CHECKS_ALL_PASS", checks_ok),
        ("E36_16_LEVEL_COUNTS_UNPOLLUTED", counts_ok),
    ]
    hard_checks = [{"id": hid, "verdict": PASS if ok else STALE,
                    "issues": [] if ok else [f"{hid} 护栏破坏"]}
                   for hid, ok in hard]
    return {
        "verdict": PASS if all(h["verdict"] == PASS for h in hard_checks) else STALE,
        "index": E65_INDEX_JSON,
        "values_recomputed": {
            "t_avg_nm": tf.get("t_avg_nm"), "pp_pct": tf.get("pp_pct"),
            "main_harmonic_pct": tf.get("main_harmonic_pct"),
            "jump_max_pct": tf.get("jump_max_pct"),
            "P_cu": ls.get("P_cu"), "P_fe": ls.get("P_fe"),
            "eta_pct": ef.get("eta_pct"), "eta_recomputed_pct": eta_rc,
            "imax_a": imax_rc, "delta_p_cu_vs_e49_w": d_pcu,
            "delta_p_cu_vs_e49_pct": d_pcu_pct, "delta_eta_vs_e49_pt": d_eta,
        },
        "sha256_disk": {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()},
        "hard_checks": hard_checks,
        "issues": [i for h in hard_checks for i in h["issues"]],
    }


# ---------------------------------------------------------------------------
# E68：E64 M4 起动四项 + 「单片 FAIL 留档 → 单变量斜槽补救」路径（只读）
# ---------------------------------------------------------------------------
E68_INDEX_JSON = "projects/results/ipm8p48s/e68_e64_m4_start_contract_2026-12-31.json"
E68_SINGLE_JSON = "projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json"
E68_SKEW_JSON = "projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json"
E68_FROZEN_IMAX_PY = "projects/IPM_8p48s/ipm_m3_load.py"
E68_BACKLOG = "docs/BACKLOG.md"
E68_DAILY = "docs/DAILY_LESSONS.md"
E68_T_AVG_NM = 25.2512
E68_T_START_NM = -0.002605
E68_PP_NM = 0.6799
E68_PP_PCT = 2.6926
E68_T_SETTLE_MS = 18.5
E68_SINGLE_PP_PCT = 10.9573
E68_SINGLE_T_START_NM = 0.005988
E68_SINGLE_T_AVG_NM = 25.2644
E68_SINGLE_PP_NM = 2.7683
E68_SINGLE_T_SETTLE_MS = 18.5
E68_BEMF_V = 137.65490044384856
E68_IMAX_A = 13.477214626314026
E68_SLICE_ANGLES = [-2.8125, 0.0, 2.8125]
E68_SLICE_PP_PCT = [10.0965, 10.9548, 11.4938]
E68_CRITERIA_KEYS = ("start_near_zero", "t_avg_in_band_22p5_27p5",
                     "settle_at_soft_start_15_30ms", "plateau_pp_le_10pct")
E68_TOL = 1e-4
E68_PCT_TOL = 2e-4
E68_FLOAT_TOL = 1e-9
E68_HARD_IDS = (
    "EVIDENCE_SHA_AND_RELATIVE_PATHS",
    "SKEW_3SLICE_401_SAMPLES_AND_SINGLE_401",
    "FOUR_CRITERIA_VERBATIM_AND_RECOMPUTED",
    "SINGLE_SLICE_FAIL_ARCHIVED_UNDELETED",
    "SINGLE_VARIABLE_SKEW_ONLY",
    "NO_SINGLE_SLICE_REMEDY_IMPERSONATION",
    "CRITERIA_SOURCE_2026_12_05_UNCHANGED",
    "IMAX_FROM_FROZEN_BEMF_TABLE",
    "SKEW_REMEDY_DELTA_RECOMPUTED",
    "REFERENCE_BASELINE_NOT_A_CRITERION",
    "E36_16_LEVEL_COUNTS_UNPOLLUTED_AND_ANCHORS",
)


def e68_four_criteria(torque: dict) -> dict:
    """12-05 固化四项 M4 起动判据独立重算（阈值与 capsule_a_m4_start.py 逐字一致）。"""
    if not isinstance(torque, dict):
        return {}
    t_start = e51_num(torque.get("t_start_nm"))
    t_avg = e51_num(torque.get("t_avg_nm"))
    t_settle = e51_num(torque.get("t_settle_90pct_ms"))
    pp = e51_num(torque.get("plateau_pp_pct"))
    return {
        "start_near_zero": t_start is not None and abs(t_start) <= 0.05,
        "t_avg_in_band_22p5_27p5": t_avg is not None and 22.5 <= t_avg <= 27.5,
        "settle_at_soft_start_15_30ms": t_settle is not None and 15.0 <= t_settle <= 30.0,
        "plateau_pp_le_10pct": pp is not None and pp <= 10.0,
    }


def check_e64_m4_start_path(root: Path = _HERE) -> dict:
    """E68 E64 起动四项 + 单片 FAIL 留档/单变量斜槽补救维度：三态，独立于 E36 16 级 counts。"""
    p = root / E68_INDEX_JSON
    if not p.is_file():
        return {"verdict": MISSING, "index": E68_INDEX_JSON,
                "issues": [f"E68 索引不存在: {E68_INDEX_JSON}"], "hard_checks": []}
    raw_idx = p.read_text(encoding="utf-8")
    idx = json.loads(raw_idx)
    src = idx.get("source_evidence", {})
    paths = {k: (v or {}).get("path") for k, v in src.items()}
    required = ("single_slice_fail", "skew075_pass", "frozen_imax_source")
    if any(not paths.get(k) for k in required):
        return {"verdict": MISSING, "index": E68_INDEX_JSON,
                "issues": ["E68 索引缺 source_evidence.path"], "hard_checks": []}
    blobs = {}
    docs = {}
    for rel in sorted(set(paths.values()) | {E68_BACKLOG, E68_DAILY}):
        fp = root / str(rel)
        if not fp.is_file():
            return {"verdict": MISSING, "index": E68_INDEX_JSON,
                    "issues": [f"E68 证据缺失: {rel}"], "hard_checks": []}
        blobs[rel] = fp.read_bytes()
    a = json.loads(blobs[paths["single_slice_fail"]].decode("utf-8"))
    b = json.loads(blobs[paths["skew075_pass"]].decode("utf-8"))
    need_dicts = ("design_point", "excitation", "motion", "timing", "torque",
                  "criteria", "evidence_paths", "baseline_reference")
    if (not all(isinstance(obj.get(k), dict) for obj in (a, b) for k in need_dicts)
            or not isinstance(b.get("per_slice"), list)
            or not isinstance(b.get("precursor_single_slice"), dict)):
        return {"verdict": MISSING, "index": E68_INDEX_JSON,
                "issues": ["E68 证据缺关键字段"], "hard_checks": []}

    sha_ok = all(
        (v or {}).get("sha256_raw") in _sha256_eol_variants(blobs[str(rel)])
        and hashlib.sha256(blobs[str(rel)].replace(b"\r\n", b"\n")).hexdigest() == (v or {}).get("sha256_lf")
        for k, v in src.items() for rel in [paths[k]]
    ) and "D:/" not in raw_idx and "D:\\" not in raw_idx \
        and all("D:/" not in blobs[str(rel)].decode("utf-8")
                and "D:\\" not in blobs[str(rel)].decode("utf-8")
                for rel in (paths["single_slice_fail"], paths["skew075_pass"]))

    timing_need = {"stop_time": "0.2s", "time_step": "0.0005s", "n_steps": 400,
                   "n_points": 401, "save_fields_type": "None"}
    sample_ok = (
        all(obj["timing"].get(k) == v for obj in (a, b) for k, v in timing_need.items())
        and all(obj["torque"].get("n_points") == 401
                and obj["torque"].get("plateau_n_points") == 80
                and obj["torque"].get("plateau_window_ms") == [160.5, 200.0]
                and (obj["torque"].get("speed_rpm") or {}).get("n") == 401
                for obj in (a, b))
        and len(b["per_slice"]) == 3
        and all(s.get("slice") == i and s.get("angle_deg") == E68_SLICE_ANGLES[i]
                and e65_close(s.get("plateau_pp_pct"), E68_SLICE_PP_PCT[i])
                for i, s in enumerate(b["per_slice"]))
        and all(str(v).startswith("RUN_DIR/") or str(v).startswith("projects/results/")
                for obj in (a, b) for v in obj["evidence_paths"].values())
        and (idx.get("samples") or {}).get("single_slice_csv") == ["tq_start.csv", "speed.csv"]
        and (idx.get("samples") or {}).get("skew075_csv_per_slice") == ["tq_start.csv"]
        and {"tq_csv", "speed_csv"} <= set(a["evidence_paths"])
        and sum(1 for k in b["evidence_paths"] if k.endswith("_tq_csv")) == 3
        and (idx.get("samples") or {}).get("n_points") == 401
        and (idx.get("samples") or {}).get("skew_slices") == 3
        and (idx.get("samples") or {}).get("slice_angles_deg") == E68_SLICE_ANGLES
    )
    bt = b["torque"]
    ip = idx.get("four_criteria_skew075_pass", {})
    crit_recompute = e68_four_criteria(bt)
    four_ok = (
        all(e65_close(ip.get(k), bt.get(k)) for k in
            ("t_start_nm", "t_avg_nm", "plateau_pp_nm", "plateau_pp_pct", "t_settle_90pct_ms"))
        and e65_close(bt.get("t_start_nm"), E68_T_START_NM)
        and e65_close(bt.get("t_avg_nm"), E68_T_AVG_NM)
        and e65_close(bt.get("plateau_pp_nm"), E68_PP_NM)
        and e65_close(bt.get("plateau_pp_pct"), E68_PP_PCT)
        and e65_close(bt.get("t_settle_90pct_ms"), E68_T_SETTLE_MS)
        and b["criteria"] == ip.get("criteria") == crit_recompute
        and all(b["criteria"].get(k) is True for k in E68_CRITERIA_KEYS)
        and b.get("verdict") == ip.get("verdict") == "PASS"
        and abs(e51_num(bt.get("plateau_pp_pct")) -
                e51_num(bt.get("plateau_pp_nm")) / e51_num(bt.get("t_avg_plateau_nm")) * 100.0) <= 0.01
    )
    at = a["torque"]
    isf = idx.get("four_criteria_single_slice_fail", {})
    prec = b["precursor_single_slice"]
    fail_ok = (
        paths["single_slice_fail"] == E68_SINGLE_JSON
        and a.get("verdict") == "FAIL" and isf.get("verdict") == "FAIL"
        and a["criteria"] == isf.get("criteria") == e68_four_criteria(at)
        and a["criteria"].get("plateau_pp_le_10pct") is False
        and all(a["criteria"].get(k) is True for k in E68_CRITERIA_KEYS[:3])
        and e65_close(at.get("t_start_nm"), E68_SINGLE_T_START_NM)
        and e65_close(at.get("t_avg_nm"), E68_SINGLE_T_AVG_NM)
        and e65_close(at.get("plateau_pp_nm"), E68_SINGLE_PP_NM)
        and e65_close(at.get("plateau_pp_pct"), E68_SINGLE_PP_PCT)
        and e65_close(at.get("t_settle_90pct_ms"), E68_SINGLE_T_SETTLE_MS)
        and e65_close(isf.get("plateau_pp_pct"), E68_SINGLE_PP_PCT)
        and isf.get("archived_not_deleted") is True
        and prec.get("case") == a.get("case") == "e64_capsule_a_m4_start"
        and prec.get("verdict") == "FAIL"
        and e65_close(prec.get("plateau_pp_pct"), E68_SINGLE_PP_PCT)
        and prec.get("evidence") == paths["single_slice_fail"]
    )
    da, db = a["design_point"], b["design_point"]
    common_design = set(da) & set(db)
    design_diff = {k for k in common_design if da[k] != db[k]} | (set(db) - set(da)) | (set(da) - set(db))
    common_exc = set(a["excitation"]) & set(b["excitation"])
    exc_diff = {k for k in common_exc if a["excitation"][k] != b["excitation"][k]}
    sv = idx.get("single_variable_delta", {})
    single_var_ok = (
        da.get("skew_slices") == 1 and db.get("skew_slices") == 3
        and db.get("skew_slot") == 0.75
        and design_diff == {"skew_slices", "skew_slot", "note"}
        and exc_diff == set()
        and set(b["excitation"]) - set(a["excitation"]) == {"phase_compensation"}
        and a["motion"] == b["motion"] and a["timing"] == b["timing"]
        and "Δ_elec = Δ_mech × 4" in str(b["excitation"].get("phase_compensation", ""))
        and sv.get("verdict") == "SINGLE_VARIABLE_SKEW_ONLY"
        and "skew_slices 1 -> 3" in str(sv.get("only_design_change", ""))
        and "0.75" in str(sv.get("only_design_change", ""))
        and set(sv.get("unchanged_fields", [])) <= (common_design | common_exc
                                                    | (set(a["timing"]) & set(b["timing"]))
                                                    | {"rpm", "consider_mechanical_transient"})
    )
    forbidden = [str(s) for s in idx.get("forbidden_sources", [])]
    no_impersonation_ok = (
        a.get("verdict") == "FAIL" and b.get("verdict") == "PASS"
        and isinstance(b.get("precursor_single_slice"), dict)
        and any("删除" in s and "FAIL" in s for s in forbidden)
        and any("单片 0°" in s and "冒充" in s for s in forbidden)
        and any("判据" in s for s in forbidden)
        and any("5 点凑数" in s for s in forbidden)
    )
    frozen = idx.get("criteria_frozen", {})
    crit_src = str(a.get("criteria_source", ""))
    crit_ok = (
        crit_src == str(b.get("criteria_source", ""))
        and "2026-12-05 M4 起动判据固化（四项，未改）" in crit_src
        and set(a["criteria"]) == set(b["criteria"]) == set(E68_CRITERIA_KEYS)
        and crit_src.startswith(str(frozen.get("source", "")))
        and frozen.get("start_near_zero_abs_t_start_le_nm") == 0.05
        and frozen.get("t_avg_range_nm") == [22.5, 27.5]
        and frozen.get("t_settle_90pct_range_ms") == [15.0, 30.0]
        and frozen.get("plateau_pp_max_pct") == 10.0
        and frozen.get("plateau_window_ms") == [160.5, 200.0]
        and frozen.get("plateau_n_points") == 80
        and "not_applicable" in str(frozen.get("fifth_baseline_criterion", ""))
    )
    imax_rc = e65_imax_from_bemf(E68_BEMF_V)
    imax_idx = idx.get("imax_from_frozen_table", {})
    imax_ok = (
        imax_rc is not None and abs(imax_rc - E68_IMAX_A) <= E68_FLOAT_TOL
        and e65_close(imax_idx.get("imax_a_recomputed"), imax_rc, E68_FLOAT_TOL)
        and e65_close(imax_idx.get("bemf_rms_v"), E68_BEMF_V, E68_TOL)
        and all(e65_close(obj["excitation"].get("imax_a"), E68_IMAX_A, E68_FLOAT_TOL)
                and e65_close(obj["excitation"].get("bemf_rms_v"), E68_BEMF_V, E68_TOL)
                for obj in (a, b))
        and imax_idx.get("path") == paths["frozen_imax_source"] == E68_FROZEN_IMAX_PY
        and imax_idx.get("function") == "imax_from_bemf"
        and [list(t) for t in E65_IMAX_TABLE] == imax_idx.get("table")
    )
    before = e51_num(at.get("plateau_pp_pct"))
    after = e51_num(bt.get("plateau_pp_pct"))
    d_pp = None if before is None or after is None else round(after - before, 4)
    d_pp_rel = None if d_pp is None or not before else round(d_pp / before * 100.0, 4)
    rd = idx.get("remedy_delta_recomputed", {})
    delta_ok = (
        e65_close(rd.get("plateau_pp_pct_before"), E68_SINGLE_PP_PCT)
        and e65_close(rd.get("plateau_pp_pct_after"), E68_PP_PCT)
        and e65_close(rd.get("delta_pp_percentage_points"), d_pp)
        and e65_close(rd.get("delta_pp_relative_pct"), d_pp_rel, 1e-3)
        and "唯一变量" in str(rd.get("interpretation", ""))
        and "禁删除失败证据" in str(rd.get("interpretation", ""))
    )
    ref = idx.get("baseline_reference_boundary", {})
    ref_ok = (
        ref.get("e57_skew_three_slice") is None
        and ref.get("not_a_criterion") is True
        and e65_close((ref.get("e62_i2_m4_different_geom") or {}).get("t_avg_nm"), 25.2297)
        and all(obj["baseline_reference"].get("e57_skew_three_slice") is None
                and e65_close((obj["baseline_reference"].get("e62_i2_m4_different_geom") or {}).get("t_avg_nm"), 25.2297)
                and "不作判据" in str(obj["baseline_reference"].get("note", ""))
                for obj in (a, b))
        and any("E62/I2" in s and "冒充" in s for s in forbidden)
    )
    anchors = idx.get("doc_anchors", [])
    counts_ok = (
        list(idx.get("hard_checks_expected", [])) == list(E68_HARD_IDS)
        and len(anchors) == 3
        and all((root / str(an.get("path", ""))).is_file()
                and str(an.get("text", "")) in
                (root / str(an["path"])).read_text(encoding="utf-8")
                for an in anchors)
    )
    hard = [
        ("EVIDENCE_SHA_AND_RELATIVE_PATHS", sha_ok),
        ("SKEW_3SLICE_401_SAMPLES_AND_SINGLE_401", sample_ok),
        ("FOUR_CRITERIA_VERBATIM_AND_RECOMPUTED", four_ok),
        ("SINGLE_SLICE_FAIL_ARCHIVED_UNDELETED", fail_ok),
        ("SINGLE_VARIABLE_SKEW_ONLY", single_var_ok),
        ("NO_SINGLE_SLICE_REMEDY_IMPERSONATION", no_impersonation_ok),
        ("CRITERIA_SOURCE_2026_12_05_UNCHANGED", crit_ok),
        ("IMAX_FROM_FROZEN_BEMF_TABLE", imax_ok),
        ("SKEW_REMEDY_DELTA_RECOMPUTED", delta_ok),
        ("REFERENCE_BASELINE_NOT_A_CRITERION", ref_ok),
        ("E36_16_LEVEL_COUNTS_UNPOLLUTED_AND_ANCHORS", counts_ok),
    ]
    hard_checks = [{"id": hid, "verdict": PASS if ok else STALE,
                    "issues": [] if ok else [f"{hid} 护栏破坏"]}
                   for hid, ok in hard]
    return {
        "verdict": PASS if all(h["verdict"] == PASS for h in hard_checks) else STALE,
        "index": E68_INDEX_JSON,
        "values_recomputed": {
            "single_slice_fail_pp_pct": before, "skew075_pass_pp_pct": after,
            "delta_pp_percentage_points": d_pp, "delta_pp_relative_pct": d_pp_rel,
            "four_criteria_recomputed": crit_recompute,
            "imax_a": imax_rc,
        },
        "sha256_disk": {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()},
        "hard_checks": hard_checks,
        "issues": [i for h in hard_checks for i in h["issues"]],
    }


def check_contracts(contract_path: Path | None = None, root: Path = _HERE) -> dict:
    """主入口：返回完整 report dict（不写盘）。"""
    cp = contract_path or latest_contract(root / "projects/results/ipm8p48s")
    contract = load_contract(cp)
    rows = [check_stage(s, root) for s in contract.get("stages", [])]
    hard = check_hard_checks(contract, root)
    doc = check_doc_anchors(contract, root)
    geom = check_geometry_linkage(root)
    disc = check_bg_discrimination(root)
    pareto = check_pareto_linkage(root)
    ingest = check_ingest_migration(root)
    load_four = check_load_four(root)
    top1_unified = check_top1_unified(root)
    capability_metrics = check_capability_metrics(root)
    param_coverage = check_param_coverage(root)
    solve_duration = check_solve_duration_ledger(root)
    full_loss_top1 = check_full_loss_top1(root)
    efficiency_bound = check_efficiency_bound(root)
    e57_full_loss = check_e57_capsule_a_full_loss(root)
    e64_m4_start = check_e64_m4_start_path(root)
    counts = {
        PASS: sum(r["verdict"] == PASS for r in rows),
        MISSING: sum(r["verdict"] == MISSING for r in rows),
        STALE: sum(r["verdict"] == STALE for r in rows),
    }
    overall = PASS
    if counts[MISSING] or counts[STALE]:
        overall = STALE if counts[STALE] else MISSING
    if any(h["verdict"] != PASS for h in hard):
        overall = STALE
    if doc["verdict"] != PASS:
        overall = STALE
    # E37 几何链维度独立承载，不污染 E36 16 级 counts；异常时提升 overall。
    if geom["verdict"] != PASS:
        overall = STALE if geom["verdict"] == STALE else MISSING
    # E40 判别三态维度独立承载，不污染 E36 counts；异常时提升 overall。
    if disc["verdict"] != PASS:
        overall = STALE if disc["verdict"] == STALE else MISSING
    # E41 Pareto 维度独立承载，不污染 E36 counts；异常时提升 overall。
    if pareto["verdict"] != PASS:
        overall = STALE if pareto["verdict"] == STALE else MISSING
    # E42 ingest 迁移维度独立承载，不污染 E36 counts；异常时提升 overall。
    if ingest["verdict"] != PASS:
        overall = STALE if ingest["verdict"] == STALE else MISSING
    # E43 负载四项维度独立承载，不污染 E36 counts；异常时提升 overall。
    if load_four["verdict"] != PASS:
        overall = STALE if load_four["verdict"] == STALE else MISSING
    # E47 Top-1 合一证据链维度独立承载，不污染 E36 counts；异常时提升 overall。
    if top1_unified["verdict"] != PASS:
        overall = STALE if top1_unified["verdict"] == STALE else MISSING
    # E46 §0 四指标能力度量维度独立承载，不污染 E36 counts；异常时提升 overall。
    if capability_metrics["verdict"] != PASS:
        overall = STALE if capability_metrics["verdict"] == STALE else MISSING
    # E50 逐参覆盖度维度独立承载，不污染 E36 counts；异常时提升 overall。
    if param_coverage["verdict"] != PASS:
        overall = STALE if param_coverage["verdict"] == STALE else MISSING
    # E51 时长台账维度独立承载，不污染 E36 counts；异常时提升 overall。
    if solve_duration["verdict"] != PASS:
        overall = STALE if solve_duration["verdict"] == STALE else MISSING
    # E54 全损耗 Top-1 维度独立承载，不污染 E36 counts；异常时提升 overall。
    if full_loss_top1["verdict"] != PASS:
        overall = STALE if full_loss_top1["verdict"] == STALE else MISSING
    # E56 效率上界口径对照维度独立承载，不污染 E36 counts；异常时提升 overall。
    if efficiency_bound["verdict"] != PASS:
        overall = STALE if efficiency_bound["verdict"] == STALE else MISSING
    # E65 E57 负载四项 + 全损耗维度独立承载，不污染 E36 counts；异常时提升 overall。
    if e57_full_loss["verdict"] != PASS:
        overall = STALE if e57_full_loss["verdict"] == STALE else MISSING
    # E68 E64 M4 起动四项 + 单片 FAIL 留档/单变量斜槽补救维度独立承载，不污染 E36 counts。
    # 与 §0 主判定同口径：STALE 优先于 MISSING，后接入维度不得冲淡已判定的 STALE。
    if e64_m4_start["verdict"] != PASS:
        overall = STALE if (e64_m4_start["verdict"] == STALE or overall == STALE) else MISSING
    return {
        "contract": str(cp),
        "overall": overall,
        "counts": counts,
        "stages": rows,
        "hard_checks": hard,
        "doc_anchors": doc,
        "geometry_linkage": geom,
        "bg_discrimination": disc,
        "pareto_linkage": pareto,
        "ingest_migration": ingest,
        "load_four": load_four,
        "top1_unified": top1_unified,
        "capability_metrics": capability_metrics,
        "param_coverage": param_coverage,
        "solve_duration": solve_duration,
        "full_loss_top1": full_loss_top1,
        "efficiency_bound": efficiency_bound,
        "e57_full_loss": e57_full_loss,
        "e64_m4_start": e64_m4_start,
    }


def format_table(report: dict) -> str:
    lines = [
        f"# E36 接口契约一致性（{report['contract']}）",
        f"{'stage':<7}{'verdict':<9}{'declared':<10}issues",
        "-" * 78,
    ]
    for r in report["stages"]:
        issue = "; ".join(r["issues"]) if r["issues"] else "-"
        lines.append(f"{r['stage_id']:<7}{r['verdict']:<9}{r['declared_status']:<10}{issue}")
    lines.append("-" * 78)
    for h in report["hard_checks"]:
        issue = "; ".join(h["issues"]) if h["issues"] else "热口径 157.0004+50.8380 W / 256.52 W 仅解析"
        lines.append(f"{h['id']:<34}{h['verdict']:<9}{issue}")
    doc = report["doc_anchors"]
    lines.append(f"{'DOC_ANCHORS':<34}{doc['verdict']:<9}{doc['missing_anchors'] or '全部命中'}")
    c = report["counts"]
    lines.append(
        f"\n合计 {len(report['stages'])} 级：PASS={c[PASS]} MISSING={c[MISSING]} "
        f"STALE={c[STALE]}；overall={report['overall']}"
    )
    geom = report.get("geometry_linkage")
    if geom:
        gc = geom["counts"]
        lines.append("-" * 78)
        lines.append(
            f"E37 几何链维度: {geom['verdict']} — 断链 {gc.get('n_broken')} 条 "
            f"(几何链 MISSING={gc.get('MISSING')})"
        )
        lines.append(
            f"  分档: 4/4全齐={gc.get('STRICT_4_OF_4')} 部分严格={gc.get('PARTIAL_STRICT')} "
            f"命名变体={gc.get('VARIANT_NAMING_ONLY')} 无字段={gc.get('NO_GEOMETRY_FIELD')}"
        )
        s0 = geom.get("section0", {})
        lines.append(
            f"  §0: 语料占比 {s0.get('broken_share_pct')}%, "
            f"有效 case 率 {s0.get('valid_case_rate_all')} "
            f"(误并入降为 {s0.get('rate_if_misadmitted')})"
        )
        for issue in geom["issues"]:
            lines.append(f"  ! {issue}")
    disc = report.get("bg_discrimination")
    if disc:
        lines.append("-" * 78)
        e34 = disc.get("e34", {})
        e32 = disc.get("e32", {})
        lines.append(
            f"E40 判别三态维度: {disc['verdict']} — "
            f"E34={e34.get('declared_verdict')}(Bg={e34.get('bg_measured_T')} T), "
            f"E32={e32.get('decision', {}).get('verdict')}(Bg={e32.get('bg_T')} T)"
        )
        ls = disc.get("line_source", {})
        lines.append(
            f"  判决线 {ls.get('line_recalc_T')} T = GUARD_BG[0]/(1−BG_REL_ERR) "
            f"= {ls.get('guard_bg0')}/(1−{ls.get('bg_rel_err')})"
        )
        for h in disc.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in disc["issues"]:
            lines.append(f"  ! {issue}")
    par = report.get("pareto_linkage")
    if par:
        pc = par.get("correlation", {})
        pp = par.get("pareto", {})
        pg = par.get("e18_guardrail", {})
        r_bg = pc.get("t_pm_bg", {}).get("r")
        r_cog = pc.get("skew_slot_cogging", {}).get("r")
        lines.append("-" * 78)
        lines.append(
            f"E41 Pareto 维度: {par['verdict']} — "
            f"r(t_pm,Bg)={r_bg} / r(skew,齿槽)={r_cog} "
            f"(n={pc.get('n_core_points')}), 前沿 {pp.get('n_front')}/{pp.get('n_points')}"
        )
        lines.append(
            f"  E18 护栏 {pg.get('verdict')} 高估 {pg.get('overestimate_x')}x "
            f"(解析 {pg.get('analytic_bound_pct')}% vs 真机 {pg.get('measured_bg_delta_pct')}%)"
        )
        for h in par.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in par["issues"]:
            lines.append(f"  ! {issue}")
    ing = report.get("ingest_migration")
    if ing:
        m = ing.get("migration", {})
        lines.append("-" * 78)
        lines.append(
            f"E42 ingest 维度: {ing['verdict']} — "
            f"语料 {m.get('n_corpus', {}).get('before')}→{m.get('n_corpus', {}).get('after')}, "
            f"h {m.get('h', {}).get('before')}→{m.get('h', {}).get('after')}, "
            f"可行域 {m.get('calibrated_feasible', {}).get('before')}→"
            f"{m.get('calibrated_feasible', {}).get('after')}"
        )
        lines.append(
            f"  翻转 {m.get('n_verdict_flip', {}).get('before')}→"
            f"{m.get('n_verdict_flip', {}).get('after')}, "
            f"Top-1 未迁移={ing.get('recomputed_delta', {}).get('top1_moved') is False}, "
            f"margin {m.get('top1_min_margin', {}).get('before')}→"
            f"{m.get('top1_min_margin', {}).get('after')}"
        )
        lines.append(
            f"  共享 store SHA 前后一致 + 磁盘实测 {m.get('store_sha256_disk')} "
            f"(guard_ok={ing.get('guards', {}).get('guard_ok')})"
        )
        for h in ing.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in ing["issues"]:
            lines.append(f"  ! {issue}")
    lf = report.get("load_four")
    if lf:
        f = lf.get("four", {})
        lines.append("-" * 78)
        lines.append(
            f"E43 负载四项维度: {lf['verdict']} — "
            f"T_avg={f.get('t_avg_nm')} / pp={f.get('pp_pct')}% / "
            f"主谐波={f.get('main_harmonic_pct')}% / 跳变={f.get('jump_max_pct')}%, "
            f"csv_rows={lf.get('rows')}, design={lf.get('design')}"
        )
        lines.append(
            f"  Imax={lf.get('imax_a')} A (E34 真机 BEMF 反推, 非 E31 预测 137.1832 V), "
            f"E34 空载/Bg 判别口径正交"
        )
        for h in lf.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in lf["issues"]:
            lines.append(f"  ! {issue}")
    tu = report.get("top1_unified")
    if tu:
        lines.append("-" * 78)
        lines.append(
            f"E47 Top-1 合一证据链维度: {tu['verdict']} — "
            f"design={tu.get('design')}, Bg 判别={tu.get('bg_discrimination')}, "
            f"空载五项 + 负载四项 + 几何 10 项独立重算"
        )
        for h in tu.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in tu["issues"]:
            lines.append(f"  ! {issue}")
    cm = report.get("capability_metrics")
    if cm:
        s0 = cm.get("section0", {})
        lines.append("-" * 78)
        lines.append(
            f"E46 §0 能力度量维度: {cm['verdict']} — "
            f"case/天={s0.get('case_per_day')}(401点求解), "
            f"参数化={s0.get('parameterization_coverage')}, "
            f"有效 case 率={s0.get('valid_case_rate')} "
            f"(预筛后 {s0.get('valid_case_rate_prescreened')})"
        )
        lines.append(
            f"  人工介入={s0.get('human_intervention')}; "
            f"27 断链占 {s0.get('broken_share_pct')}%, "
            f"误并入稀释 {s0.get('rate_if_misadmitted')}"
        )
        for h in cm.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in cm["issues"]:
            lines.append(f"  ! {issue}")
    pc = report.get("param_coverage")
    if pc:
        cc = pc.get("counts", {})
        lines.append("-" * 78)
        lines.append(
            f"E50 逐参覆盖度维度: {pc['verdict']} — "
            f"34 参数: 真机可追溯={cc.get('REAL_FEA_VERIFIED')}, "
            f"仅解析/控制={cc.get('ANALYTIC_ONLY')}, "
            f"未验证={cc.get('UNVERIFIED')}, "
            f"真机非默认变体={pc.get('n_non_default_real_fea')}"
        )
        for h in pc.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in pc.get("issues", []):
            lines.append(f"  ! {issue}")
    sd = report.get("solve_duration")
    if sd:
        rc = sd.get("recomputed_summary", {})
        s0 = sd.get("section0", {})
        lines.append("-" * 78)
        lines.append(
            f"E51 时长台账维度: {sd['verdict']} — "
            f"ANALYZE_OK {rc.get('analyze_ok_min_s')}–{rc.get('analyze_ok_max_s')} s "
            f"(均值 {rc.get('analyze_ok_mean_s')} s), "
            f"17–30 min 带内 {rc.get('n_within_17_30_min')} / "
            f"超 30 min {rc.get('n_over_30_min')} / 不足 17 min {rc.get('n_under_17_min')}"
        )
        lines.append(
            f"  §0: 17–30 min ⇒ {s0.get('band_range_per_day')} 次/天；"
            f"39 隐含 {s0.get('theory_39_implied_minutes')} min/次（带外），"
            f"理论不作实测达标；39 切片/天 ÷ 3 = 13 设计 case/天"
        )
        for h in sd.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in sd.get("issues", []):
            lines.append(f"  ! {issue}")
    fl = report.get("full_loss_top1")
    if fl:
        v = fl.get("values_recomputed", {})
        lines.append("-" * 78)
        lines.append(
            f"E54 全损耗 Top-1 维度: {fl['verdict']} — "
            f"T_avg={v.get('t_avg_nm')} N·m / P_cu={v.get('P_cu')} W / "
            f"P_fe={v.get('P_fe')} W / η={v.get('eta_pct')}% (上界)"
        )
        lines.append("  3 片 × 6 条 Transient × 401 行；E38 零改动；E13 94.9265%/157.0004 W 不同设计点禁混比")
        for h in fl.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in fl.get("issues", []):
            lines.append(f"  ! {issue}")
    eb = report.get("efficiency_bound")
    if eb:
        d = eb.get("delta_recomputed") or {}
        lines.append("-" * 78)
        lines.append(
            f"E56 效率上界对照维度: {eb['verdict']} — "
            f"E49 95.9152% / P_cu 113.786 W vs E13 94.9265% / P_cu 157.0004 W "
            f"(Δη={d.get('eta_percentage_points')} pt, ΔP_cu={d.get('P_cu_w')} W, 不同设计点)"
        )
        for h in eb.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in eb.get("issues", []):
            lines.append(f"  ! {issue}")
    e57 = report.get("e57_full_loss")
    if e57:
        v = e57.get("values_recomputed", {})
        lines.append("-" * 78)
        lines.append(
            f"E65 E57 全损耗维度: {e57['verdict']} — "
            f"T_avg={v.get('t_avg_nm')} N·m / pp={v.get('pp_pct')}% / "
            f"主谐波={v.get('main_harmonic_pct')}% / 跳变={v.get('jump_max_pct')}%, "
            f"P_cu={v.get('P_cu')} W (≤ E49 {E65_P_CU_LIMIT_W} W, "
            f"Δ={v.get('delta_p_cu_vs_e49_w')} W), "
            f"P_fe={v.get('P_fe')} W, η={v.get('eta_pct')}% (上界)"
        )
        lines.append(
            f"  Imax={v.get('imax_a')} A (冻结 imax_from_bemf 反推自 E57 空载 BEMF "
            f"{E65_BEMF_V} V), 3 片 × 6 条 Transient × 401 行；不同槽型/铜线设计点禁混比"
        )
        for h in e57.get("hard_checks", []):
            lines.append(f"  {h['id']:<36}{h['verdict']}")
        for issue in e57.get("issues", []):
            lines.append(f"  ! {issue}")
    m4 = report.get("e64_m4_start")
    if m4:
        v = m4.get("values_recomputed", {})
        lines.append("-" * 78)
        lines.append(
            f"E68 E64 M4 起动维度: {m4['verdict']} — "
            f"单片 FAIL {v.get('single_slice_fail_pp_pct')}% 留档 → 三片斜槽 0.75 PASS "
            f"{v.get('skew075_pass_pp_pct')}% (Δ={v.get('delta_pp_percentage_points')} pt), "
            f"T_start={E68_T_START_NM} N·m / T_avg={E68_T_AVG_NM} N·m / t_settle(90%)={E68_T_SETTLE_MS} ms"
        )
        lines.append(
            "  四项固化判据 12-05 未改；单片 401 点与三片 ×3×401 点真机；禁删失败留档/禁单片冒充补救"
        )
        for h in m4.get("hard_checks", []):
            lines.append(f"  {h['id']:<48}{h['verdict']}")
        for issue in m4.get("issues", []):
            lines.append(f"  ! {issue}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="E36 三链接口契约一致性校验（只读）")
    ap.add_argument("--contract", type=Path, default=None, help="指定契约 JSON 路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = ap.parse_args(argv)
    report = check_contracts(args.contract)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_table(report))
    return 0 if report["overall"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
