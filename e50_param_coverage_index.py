#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E50：B3 6 组 34 个 CLI 参数逐项覆盖度索引（纯解析、零 AEDT、只读既有证据）。

逐参数映射 ``run_motor.py::SPECS`` / ``param_baseline.json`` 到：
  - ``build_refs``：CLI/几何/表达式代码消费点（``路径::符号``，校验器逐条核对磁盘源码）
  - ``unit_tests``：单测文件与用例名（校验器逐条核对 ``def <name>``）
  - ``real_fea_evidence``：真机 401 点 FEA 证据 JSON 中的字段路径（白名单内，逐条实读校验）

三档分级（不采信索引自述，校验器独立重算）：
  - ``REAL_FEA_VERIFIED``：真机 FEA 白名单证据中可逐字追溯取值，且非纯控制参数
  - ``ANALYTIC_ONLY``：仅有 CLI/几何/区间/单测或控制类参数，无真机 FEA 字段可追溯
  - ``UNVERIFIED``：无代码消费或无单测

用法：
    python e50_param_coverage_index.py --date 2026-12-24 --write
    python e50_param_coverage_index.py --date 2026-12-24 --check
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE_REL = "projects/results/ipm8p48s/param_baseline.json"
SPECS_REL = "run_motor.py"
GROUPS = ("stator", "slot", "winding", "rotor", "execute", "validate")
EXPECTED_GROUP_SIZES = {"stator": 6, "slot": 8, "winding": 5,
                        "rotor": 5, "execute": 7, "validate": 3}
# 已核对的合法差异：baseline 证据的 case 名覆盖 CLI 默认，非参数漂移。
DEFAULT_OVERRIDES = {"case": ("baseline", "default")}
TIERS = ("REAL_FEA_VERIFIED", "ANALYTIC_ONLY", "UNVERIFIED")
FLOAT_TOL = 1e-9

# 真机 FEA 证据白名单：全部为实际求解产物（401 点 CSV / 转矩 / 磁密 / 损耗），
# 明确排除解析预筛、建模脚本生成、汇总台账、Pareto 与契约索引。
REAL_FEA_EVIDENCE = {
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

TEST_BASE = (
    ("tests/test_run_motor.py", "test_six_groups_cover_all_params"),
    ("tests/test_run_motor.py", "test_parser_exposes_all_six_groups"),
)
T_GEOM = ("tests/test_run_motor.py", "test_baseline_geometry_check_all_pass_with_traceable_numbers")
T_DEFAULT = ("tests/test_run_motor.py", "test_defaults_match_frozen_baseline")
T_RANGE = ("tests/test_run_motor.py", "test_range_check_catches_bad_values")
T_PTS = ("tests/test_run_motor.py", "test_generate_script_points_match_actual_dims")
T_SCHEMA = ("tests/test_run_motor.py", "test_generate_baseline_evidence_json_schema")
T_SHA = ("tests/test_run_motor.py", "test_six_group_build_scripts_byte_identical")
T_CLI = ("tests/test_run_motor.py", "test_cli_check_only_baseline_rc0")
T_SOLVE = ("tests/test_run_motor.py", "test_solve_template_contains_all_constraints")
T_FULL = ("tests/test_run_motor.py", "test_full_loss_exports_contract")
T_MOCK = ("tests/test_run_motor.py", "test_solve_template_mock_401_rows_all_pass")
T_RS = ("tests/test_run_motor.py", "test_invalid_rs_rejected_with_item_and_limit")
T_SINGLE = ("tests/test_run_motor.py", "test_single_parameter_violations_rejected")
T_EXPLICIT_RS = ("tests/test_run_motor.py", "test_explicit_rs_equal_half_bs2_passes")

E13 = "projects/results/e8e6/e8_post_b1_pad1248.json"
B1A = "projects/results/ipm8p48s/m2_noload_spm_A_t065c8_fields.json"
B1 = "projects/results/ipm8p48s/m2_noload_spm_t065c8_fields.json"
E18 = "projects/results/ipm8p48s/e18_hs1485_check_2026-12-11.json"
E34 = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E38 = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E49 = "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json"
M4 = "projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json"
OD120 = "projects/results/ipm8p48s/spm_m3_load_od120_t052_cps8_i13978.json"

RUN = "run_motor.py"
GEOM = "projects/IPM_8p48s/ipm_geom.py"
BUILD = "projects/IPM_8p48s/spm_build.py"
PROFILE = "scripts/slot_profile.py"

# 每条证据：path / json_path（点分路径）/ match_mode（equal|contains）
def ev(path: str, json_path: str, match_mode: str = "equal") -> dict:
    return {"path": path, "json_path": json_path, "match_mode": match_mode}


def entry(param: str, consumption: str, build_refs: list[str],
          unit_tests: list[tuple[str, str]], evidence: list[dict],
          note: str, effective_default: object = "__BASELINE__") -> dict:
    return {
        "param": param,
        "consumption": consumption,
        "build_refs": build_refs,
        "unit_tests": [{"file": f, "test": t} for f, t in list(TEST_BASE) + unit_tests],
        "real_fea_evidence": evidence,
        "effective_default": effective_default,
        "note": note,
    }


PARAM_MAP: list[dict] = [
    # ---- stator (6) ----
    entry("stator-od", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.stator_od"],
          [T_DEFAULT, T_SHA, T_RANGE],
          [ev(B1A, "geometry.stator_od"), ev(OD120, "geometry.stator_od")],
          "OD120 变体真机取 120.0 mm（非默认），证明外径参数进入 FEA 几何"),
    entry("stator-id", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.stator_id"],
          [T_DEFAULT, T_RANGE],
          [ev(B1A, "geometry.stator_id"), ev(OD120, "geometry.stator_id")],
          "OD120 变体真机取 74.4 mm（非默认）；同时反算 rotor_od"),
    entry("airgap", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.airgap"],
          [T_DEFAULT, T_RANGE],
          [ev(B1A, "geometry.airgap"), ev(OD120, "geometry.airgap")],
          "OD120 变体气隙 0.54 mm（非默认）"),
    entry("stack", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.stack_length"],
          [T_DEFAULT, T_RANGE],
          [ev(OD120, "geometry.stack_length")],
          "OD120 变体叠长 200.0 mm（非默认）；基线 160.0 mm 见 param_baseline.json"),
    entry("slots", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.slots"],
          [T_DEFAULT, T_RANGE],
          [ev(B1, "geometry.slots")],
          "槽数 48 在 B1 真机几何中逐字可追溯"),
    entry("poles", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.poles"],
          [T_DEFAULT, T_RANGE],
          [ev(B1, "geometry.poles")],
          "极数 8（偶数约束）在 B1 真机几何中逐字可追溯"),
    # ---- slot (8) ----
    entry("Bs0", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Bs0"],
          [T_GEOM, T_PTS], [ev(E13, "geometry.slot_dims.Bs0")],
          "槽口宽进入 11 点梨形槽轮廓，E13 真机 slot_dims 可追溯"),
    entry("Hs0", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Hs0"],
          [T_GEOM, T_PTS], [ev(E13, "geometry.slot_dims.Hs0")],
          "颈高进入 slot_only 关键点与 x1 齿宽校验"),
    entry("Bs1", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Bs1"],
          [T_GEOM, T_PTS], [ev(E13, "geometry.slot_dims.Bs1")],
          "肩宽进入 slot_only 关键点与 A 方案标识"),
    entry("Hs1", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Hs1"],
          [T_GEOM, T_PTS], [ev(E13, "geometry.slot_dims.Hs1"), ev(E18, "geometry.slot_Hs1")],
          "斜肩高在 E13/E18 两份真机证据中一致为 6.0 mm"),
    entry("Bs2", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Bs2"],
          [T_SINGLE, T_PTS, T_SHA], [ev(E13, "geometry.slot_dims.Bs2")],
          "槽身宽；param_legal_bs30.json 的 3.0 mm 仅解析校验，非真机"),
    entry("Rs", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Rs"],
          [T_RS, T_EXPLICIT_RS, T_SHA], [ev(E13, "geometry.slot_dims.Rs")],
          "CLI 默认 None 表示自动 Rs=Bs2/2=1.75 mm；真机按生效值 1.75 mm 对账",
          effective_default=1.75),
    entry("Hs2", "build_geometry", [f"{RUN}::build_config", f"{PROFILE}::cfg.slot_Hs2"],
          [T_SINGLE, T_GEOM, T_PTS],
          [ev(E13, "geometry.slot_dims.Hs2"), ev(E18, "geometry.slot_Hs2")],
          "E18 真机把 Hs2 改为 14.85 mm（FAIL 留档），是槽深非默认真机证据"),
    entry("yoke-min", "analytic_check", [f"{RUN}::validate_geometry", f"{GEOM}::cfg.yoke_min"],
          [T_DEFAULT, T_GEOM], [ev(B1A, "geometry.yoke_min")],
          "轭厚下限进入 8 项几何前置校验，A 方案真机证据记 12.0 mm"),
    # ---- winding (5) ----
    entry("cps", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.conductors_per_slot"],
          [T_DEFAULT, T_SHA],
          [ev(B1A, "geometry.cps"), ev(E34, "geometry.cps"), ev(E49, "design.cps")],
          "默认 8（B1）；E34/E38/E49 Top-1 真机取 7（非默认），匝数随之变化"),
    entry("coil-pitch", "analytic_check", [f"{RUN}::validate_geometry", f"{GEOM}::cfg.coil_pitch"],
          [T_SCHEMA, T_RANGE], [],
          "节距进入端部长度与铜耗预算反算；现有真机 JSON 无 coil_pitch 字段，不冒充真机验证"),
    entry("layers", "range_check_only", [f"{RUN}::_range_check", f"{GEOM}::layers: int = 2"],
          [T_SCHEMA, T_RANGE], [],
          "仅声明于 SPECS/SPMConfig 并做 1/2 区间校验；build_script 未消费，属已点名缺口"),
    entry("wire-diam", "analytic_check", [f"{RUN}::build_config", f"{GEOM}::cfg.wire_diameter_mm"],
          [T_SCHEMA, T_RANGE], [],
          "槽定标线径用于 derive_slot 反推 bs2_wire；真机 JSON 无该字段，不记真机档"),
    entry("wind-wire", "manufacturing_only", [f"{RUN}::build_config", f"{GEOM}::cfg.wind_wire_mm"],
          [T_SCHEMA, T_RANGE], [],
          "制造绕线口径，明确不进 FEA（slot_fill_factor），不能记真机档"),
    # ---- rotor (5) ----
    entry("tpm", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.spm_pm_t"],
          [T_DEFAULT, T_SHA],
          [ev(B1A, "geometry.pm_t"), ev(E34, "geometry.pm_t"),
           ev(OD120, "geometry.pm_t_mm")],
          "默认 0.65 mm（B1）；E34 0.96 mm、OD120 0.52 mm 均为非默认真机；反算 core_od"),
    entry("pole-arc", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.pm_pole_arc"],
          [T_DEFAULT, T_SHA],
          [ev(B1A, "geometry.pole_arc"), ev(E34, "geometry.pole_arc")],
          "默认 0.90（B1）；E34 Top-1 取 0.83（非默认真机）"),
    entry("glue-gap", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.pm_glue_gap"],
          [T_DEFAULT, T_SCHEMA], [],
          "进入 spm_snapshot 的铁心外半径收缩，避免共面；真机 JSON 无 glue_gap 字段"),
    entry("rotor-id", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.rotor_id"],
          [T_DEFAULT, T_SCHEMA], [],
          "轴孔直径进入转子面积与 shaft_r=rotor_id/2；真机证据仅记间接 shaft_r，不记直接真机档"),
    entry("init-deg", "build_geometry", [f"{RUN}::build_config", f"{BUILD}::cfg.rotor_init_deg"],
          [T_DEFAULT, T_SCHEMA],
          [ev(M4, "excitation.rotor_init_deg_mech", "contains")],
          "转子初始机械角；M4 三片斜槽真机实跑 [-2.8125, 0.0, 2.8125] deg（含非默认）"),
    # ---- execute (7) ----
    entry("imax", "build_expression", [f"{RUN}::compute_currents(v[\"imax\"]", f"{RUN}::freq=v[\"freq\"]"],
          [T_SHA, T_FULL, T_MOCK],
          [ev(E38, "excitation.imax_a"), ev(E49, "design.imax_a"),
           ev(OD120, "excitation.current_A"), ev("projects/results/ipm8p48s/m3_load_check_bs10.json", "excitation.current_A")],
          "峰值相电流；E38/E49 13.481054 A（E34 BEMF 反推）、OD120 13.978 A 均非默认"),
    entry("phi", "build_expression", [f"{RUN}::BEMF_OFFSET_DEG + v[\"phi\"]"],
          [T_SOLVE, T_FULL], [ev(OD120, "excitation.phase_deg")],
          "电流相对反相点偏移；真机 0.0 deg 与默认一致，无非默认真机点"),
    entry("freq", "build_expression", [f"{RUN}::freq=v[\"freq\"]", f"{RUN}::compute_currents"],
          [T_SOLVE, T_FULL], [ev(E38, "excitation.frequency_hz"), ev(OD120, "excitation.frequency_hz")],
          "电频率进入电流表达式 2*pi*f*Time；真机 100 Hz"),
    entry("stop", "build_expression", [f"{RUN}::stop_time=v[\"stop\"]"],
          [T_SOLVE, T_FULL], [ev(M4, "timing.stop_time")],
          "求解停止时间；M4 起动真机 0.2 s 为非默认（基线 0.02 s）"),
    entry("dt", "build_expression", [f"{RUN}::time_step=v[\"dt\"]"],
          [T_SOLVE, T_FULL], [ev(M4, "timing.time_step")],
          "求解时间步；M4 起动真机 0.0005 s 为非默认（基线 0.00005 s）"),
    entry("case", "control_only", [f"{RUN}::case = v[\"case\"]"],
          [T_CLI, T_SCHEMA], [],
          "输出文件名后缀控制参数，不进几何/表达式，不可记真机档"),
    entry("run", "control_only", [f"{RUN}::if v[\"run\"]:"],
          [T_CLI, T_SCHEMA], [],
          "端到端建模+求解开关，控制流参数，不可记真机档"),
    # ---- validate (3) ----
    entry("check-only", "control_only", [f"{RUN}::if v[\"check-only\"]:"],
          [T_CLI, T_SCHEMA], [],
          "只校验不生成脚本开关，控制流参数"),
    entry("json", "control_only", [f"{RUN}::json_path = v[\"json\"]"],
          [T_CLI, T_SCHEMA], [],
          "证据 JSON 输出路径控制参数"),
    entry("quiet", "control_only", [f"{RUN}::print_checks(geom, v[\"quiet\"])"],
          [T_CLI, T_SCHEMA], [],
          "静默模式控制参数"),
]

DOC_ANCHORS = {
    "docs/BACKLOG.md": [
        "| E50 | **34 参数逐项覆盖度索引 + 契约校验**",
        "6 组 34 个 CLI 参数逐项映射",
    ],
    "docs/DAILY_LESSONS.md": [
        "E50 DONE（纯解析零 AEDT）",
        "23 项真机可追溯",
    ],
}


def specs_from_ast(root: Path = ROOT) -> dict[str, dict]:
    """从 run_motor.py AST 读 SPECS，不执行主线脚本（零副作用）。"""
    tree = ast.parse((root / SPECS_REL).read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        if target != "SPECS" or not isinstance(value, ast.Dict):
            continue
        for k, v in zip(value.keys, value.values):
            if not isinstance(k, ast.Constant) or not isinstance(k.value, str):
                continue
            if not isinstance(v, ast.Call) or len(v.args) < 4:
                continue
            g, default, _typ, unit = v.args[:4]
            if not (isinstance(g, ast.Constant) and isinstance(unit, ast.Constant)):
                continue
            try:
                def_val = ast.literal_eval(default)
            except Exception:
                def_val = None
            out[k.value] = {"group": g.value, "default": def_val, "unit": unit.value}
    return out


def sha256_lf(path: Path) -> str:
    """LF 归一化 SHA256，CI(LF) 与 Windows(CRLF/LF) 工作树逐位一致。"""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def dig(obj: object, dotted: str) -> tuple[bool, object]:
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False, None
    return True, cur


def _num_eq(a: object, b: object, tol: float = FLOAT_TOL) -> bool:
    if a == b:
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= tol
    return False


def resolve_entry(root: Path, item: dict, default: object) -> dict:
    """实读磁盘证据，逐条核对字段与取值，独立判定档位与非默认真机变体。"""
    eff = default if item["effective_default"] == "__BASELINE__" else item["effective_default"]
    resolved = []
    non_default = []
    for e in item["real_fea_evidence"]:
        p = root / e["path"]
        obj = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
        ok, val = dig(obj, e["json_path"]) if obj is not None else (False, None)
        mode = e["match_mode"]
        matched = False
        if ok and mode == "equal":
            matched = _num_eq(val, eff)
            if not matched:
                non_default.append(val)
        elif ok and mode == "contains" and isinstance(val, list):
            matched = any(_num_eq(x, eff) for x in val)
            non_default.extend([x for x in val if not _num_eq(x, eff)])
        resolved.append({
            "path": e["path"],
            "json_path": e["json_path"],
            "match_mode": mode,
            "role": REAL_FEA_EVIDENCE.get(e["path"], "NOT_IN_WHITELIST"),
            "value": val if ok else None,
            "field_ok": bool(ok and val is not None),
            "matched": matched,
        })
    has_refs = bool(item["build_refs"]) and bool(item["unit_tests"])
    if item["consumption"] == "control_only":
        tier = "ANALYTIC_ONLY"
    elif (resolved and all(r["field_ok"] and r["role"] != "NOT_IN_WHITELIST" for r in resolved)
          and any(r["matched"] or (r["field_ok"] and not _num_eq(r["value"], eff)) for r in resolved)):
        tier = "REAL_FEA_VERIFIED"
    elif has_refs:
        tier = "ANALYTIC_ONLY"
    else:
        tier = "UNVERIFIED"
    return {
        "tier": tier,
        "non_default_in_real_fea": bool(non_default),
        "non_default_values": non_default,
        "resolved_evidence": resolved,
    }


def build_index(root: Path = ROOT, date: str | None = None) -> dict:
    date = date or dt.date.today().isoformat()
    baseline = json.loads((root / BASELINE_REL).read_text(encoding="utf-8"))
    specs = specs_from_ast(root)
    flat = {k: v for g in GROUPS for k, v in baseline["param_groups"][g].items()}
    assert set(flat) == set(specs) == {e["param"] for e in PARAM_MAP}, "34 参数键不一致"
    params = []
    for item in PARAM_MAP:
        p = item["param"]
        spec = specs[p]
        if item.get("effective_default", "__BASELINE__") == "__BASELINE__":
            allowed = DEFAULT_OVERRIDES.get(p)
            assert _num_eq(flat[p], spec["default"]) or (allowed and (flat[p], spec["default"]) == allowed), (
                f"{p} 默认值与 SPECS 不一致")
        res = resolve_entry(root, item, flat[p])
        params.append({
            "param": p,
            "group": spec["group"],
            "default": flat[p],
            "specs_default": spec["default"],
            "effective_default": flat[p] if item["effective_default"] == "__BASELINE__" else item["effective_default"],
            "unit": spec["unit"],
            "consumption": item["consumption"],
            "build_refs": item["build_refs"],
            "unit_tests": item["unit_tests"],
            "real_fea_evidence": res["resolved_evidence"],
            "tier": res["tier"],
            "non_default_in_real_fea": res["non_default_in_real_fea"],
            "non_default_values": res["non_default_values"],
            "note": item["note"],
        })
    counts = {t: sum(p["tier"] == t for p in params) for t in TIERS}
    group_counts = {
        g: {"total": sum(p["group"] == g for p in params),
            **{t: sum(p["group"] == g and p["tier"] == t for p in params) for t in TIERS}}
        for g in GROUPS
    }
    used_ev = sorted({r["path"] for p in params for r in p["real_fea_evidence"]})
    sha_map = {rel: sha256_lf(root / rel) for rel in [BASELINE_REL] + used_ev}
    return {
        "id": "E50",
        "date": date,
        "entry": "e50_param_coverage_index.py",
        "checker": "interface_contract_checker.py::check_param_coverage",
        "sources": {"baseline": BASELINE_REL, "specs": SPECS_REL, "ast_parsed": True},
        "groups": list(GROUPS),
        "group_sizes": EXPECTED_GROUP_SIZES,
        "real_fea_evidence_whitelist": REAL_FEA_EVIDENCE,
        "tier_rules": {
            "REAL_FEA_VERIFIED": "真机 FEA 白名单证据中可逐字追溯取值且非纯控制参数",
            "ANALYTIC_ONLY": "仅 CLI/几何/区间/单测或控制类/制造口径参数，无真机 FEA 字段可追溯",
            "UNVERIFIED": "无代码消费或无单测",
        },
        "total_params": len(params),
        "counts": counts,
        "group_counts": group_counts,
        "n_non_default_real_fea": sum(p["non_default_in_real_fea"] for p in params),
        "hard_check_ids": [
            "PARAM_KEYS_34_VERBATIM", "GROUPS_6_VERBATIM", "DEFAULTS_UNITS_MATCH_SOURCE",
            "TIERS_RECOMPUTED_FROM_DISK", "EVIDENCE_VALUES_VERBATIM",
            "NO_ANALYTIC_PRESCREEN_AS_REAL_FEA", "CONSUMPTION_REFS_EXIST",
            "UNIT_TEST_LINKS_EXIST", "COUNTS_RECOMPUTED", "DOC_ANCHORS_AND_SHA256",
        ],
        "doc_anchors": DOC_ANCHORS,
        "evidence_sha256_lf": sha_map,
        "params": params,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--out", default=None)
    ap.add_argument("--write", action="store_true", help="写出 E50 证据 JSON（仅写自身产物）")
    ap.add_argument("--check", action="store_true", help="核对索引与磁盘一致，不写盘")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else ROOT / "projects/results/ipm8p48s" / f"e50_param_coverage_{args.date}.json"
    idx = build_index(ROOT, args.date)
    if args.check:
        disk = json.loads(out.read_text(encoding="utf-8"))
        same = (disk.get("counts") == idx["counts"]
                and [p["param"] for p in disk["params"]] == [p["param"] for p in idx["params"]]
                and disk.get("evidence_sha256_lf") == idx["evidence_sha256_lf"])
        print("CHECK", "PASS" if same else "STALE", json.dumps(idx["counts"], ensure_ascii=False))
        return 0 if same else 1
    if args.write:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("WROTE", out, json.dumps(idx["counts"], ensure_ascii=False),
              "non_default=", idx["n_non_default_real_fea"])
    else:
        print(json.dumps({"date": args.date, "total": idx["total_params"],
                          "counts": idx["counts"], "n_non_default_real_fea": idx["n_non_default_real_fea"]},
                         ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
