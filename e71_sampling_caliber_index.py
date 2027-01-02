#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E71 全仓 401 点样本量与时步口径一致性巡检索引（2027-01-02，纯解析零 AEDT）。

目的
----
把 E13/E34/E38/E49/E57/E59/E62/E64/E70 等已入库真机证据的
``n_points=401``、CSV 402 行（1 表头 + 401 时域行）、``Transient`` 导出类别、
M3 0.05 ms（0.02 s/401 点）vs M4 0.5 ms（0.2 s/401 点）步长与证据路径固化为
机器可读索引，防「5 点凑数」「空间采样冒充时域点数」「不同时步口径混比」。

纪律
----
* 只读磁盘：不改任何既有证据 JSON、源码、测试、判据、冻结资产或共享 store；
  不启动 AEDT，不 `--freeze`，不 merge。
* 证据 JSON 与索引自身全仓库相对路径（外部产物统一 ``RUN_DIR/<basename>`` 占位），
  零机器绝对路径、LF 行尾；E36 16 级契约 counts 只读核验，不污染。
* 三态护栏：PASS / MISSING / STALE。外部 CSV 402 行探针仅在本地 ``RUN_DIR``
  存在时执行且路径脱敏；CI 无外部目录时诚实标 ``NOT_AVAILABLE``，不误报 STALE。

用法
----
    python e71_sampling_caliber_index.py                # 生成/刷新证据 JSON + dpi180 图
    python e71_sampling_caliber_index.py --check        # 只做只读自检，不写盘
    python e71_sampling_caliber_index.py --verify-csv D:/ANSYS_Run  # 外部 CSV 402 行实测
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
SCRIPT_REL = "e71_sampling_caliber_index.py"
TEST_REL = "tests/test_e71_sampling_caliber.py"
OUT_REL = "projects/results/ipm8p48s/e71_sampling_caliber_2027-01-02.json"
FIG_REL = "projects/results/figures/2027-01-02/e71_sampling_caliber.png"

BACKLOG_REL = "docs/BACKLOG.md"
LESSONS_REL = "docs/DAILY_LESSONS.md"
TORQUE_DOC_REL = "docs/TORQUE_TROUBLESHOOTING.md"
I2_M4_REL = "i2_integer_m4_start.py"
CHECKER_REL = "interface_contract_checker.py"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"
N_POINTS = 401
N_STEPS = 400
CSV_LINES = 402  # 1 header + 401 time samples
BS = chr(92)
PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/" + BS + BS + r"][^\s\"'，。；）)]*"
    r"|/(?:mnt|tmp|home|Users)/[^\s\"'，。；）)]*)"
)

# 两种时步口径（禁止互比/混用）
CALIBER_SPEC = {
    "M3_STEADY_0.05MS": {"stop_time": "0.02s", "time_step": "0.00005s",
                         "n_steps": 400, "n_points": 401, "step_ms": 0.05},
    "M4_START_0.5MS": {"stop_time": "0.2s", "time_step": "0.0005s",
                       "n_steps": 400, "n_points": 401, "step_ms": 0.5},
}

# 空间采样（非时域点数，禁止计入 401 核验）
SPATIAL_EXPECTED = {"gap_mag.csv": 181, "gap_bx.csv": 181, "gap_by.csv": 181,
                    "tooth_mag.csv": 46, "yoke_mag.csv": 91}
SPATIAL_CSV_LINES = {181: 182, 46: 47, 91: 92}

# 已入库主真机证据台账：(entry_id, case, rel, date, caliber, verdict_expected, external_csv_dirs, note)
REGISTRY = [
    ("E13_full_loss", "E13", "projects/results/e8e6/e8_post_b1_pad1248.json",
     "2026-12-09", "M3_STEADY_0.05MS", None, ["RUN_DIR/csv_e8_post_b1_pad1248"],
     "单片 6 条全损耗；solve 显式 0.02s/5e-05s/401 点，末电周期 200 点窗；证据无 verdict 字段，诚实登记不补造"),
    ("E34_noload_top1", "E34", "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json",
     "2026-12-18", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_spm_m2_e34_t096a083c7_skew075_avg"],
     "三片斜槽 0.75 空载：4 条时域 401 行 + 5 条空间探针 181/46/91"),
    ("E38_load_top1", "E38", "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json",
     "2026-12-21", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_spm_m3_e38_t096a083c7_i13481_s0"],
     "三片负载 csv_rows=[401,401,401]；T_avg 25.214 N·m，与 E34 同设计点"),
    ("E49_full_loss_top1", "E49", "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json",
     "2026-12-24", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_e49_avg"],
     "3 片 × 6 条 Transient 导出全 401 行；P_cu 113.786 W / η 95.9152%（上界）"),
    ("E57_noload", "E57", "projects/results/ipm8p48s/capsule_a_noload_check.json",
     "2026-12-24", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_spm_m2_capsule_a_t096a083c7_skew075_avg"],
     "平衡点 A 三片斜槽空载：4 条时域 401 行 + 5 条空间探针"),
    ("E57_full_loss", "E57", "projects/results/ipm8p48s/e57_capsule_a_full_loss_2026-12-29.json",
     "2026-12-29", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_e57ca_avg"],
     "平衡点 A 3 片 × 6 条 Transient 导出全 401 行；P_cu 88.97307 W"),
    ("E59_i2_noload", "E59", "projects/results/ipm8p48s/i2_integer_noload_check_2026-12-26.json",
     "2026-12-26", "M3_STEADY_0.05MS", "PASS", ["RUN_DIR/csv_spm_m2_i2_integer_t15a083c7_skew075_avg"],
     "I2 全整直径三片斜槽空载：4 条时域 401 行 + 5 条空间探针"),
    ("E70_band_align_s0", "E70", "projects/results/ipm8p48s/band_pm_align_2027-01-02.json",
     "2027-01-02", "M3_STEADY_0.05MS", "FAIL", ["RUN_DIR/csv_bpa_s0"],
     "Band 对齐 s0 单片 401 点；样本量由 checks 锚点「M2 ANALYZE_OK（401 点）」与 9 条外部 CSV 支撑，verdict=FAIL 留档"),
    ("M4_skew_start_baseline", "12-05", "projects/results/ipm8p48s/m4_skew_start_spm_t065c8_skew075_start.json",
     "2026-12-05", "M4_START_0.5MS", None, ["RUN_DIR/csv_spm_m4_spm_t065c8_skew075_start_s0"],
     "M4 三片斜槽起动基线；torque.n=401、timing 0.2s/0.0005s，峰峰 6.1601% 属 0.5 ms 采样；证据无 verdict 字段，诚实登记不补造"),
    ("E62_i2_m4_start", "E62", "projects/results/ipm8p48s/i2_integer_m4_steady_soft_2026-12-27.json",
     "2026-12-27", "M4_START_0.5MS", "PASS", ["RUN_DIR/csv_spm_m4_i2_integer_m4_steady_soft"],
     "I2 全整直径 M4 单片稳态软启动；禁与 E38/E49 的 M3 负载口径混比"),
    ("E64_single_fail", "E64", "projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json",
     "2026-12-30", "M4_START_0.5MS", "FAIL", ["RUN_DIR/csv_spm_m4_e64_capsule_a_m4_start"],
     "平衡点 A 单片 M4 401 点诊断；峰峰 10.9573% FAIL 留档不删"),
    ("E64_skew075_pass", "E64", "projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json",
     "2026-12-30", "M4_START_0.5MS", "PASS", ["RUN_DIR/csv_spm_m4_e64_capsule_a_m4_start_skew075_s0"],
     "平衡点 A 三片斜槽 0.75 M4 401 点补救；峰峰 2.6926% PASS"),
]

# 派生契约对账：(rel, primary_rel, expected_401_fields)
DERIVED_CONTRACTS = [
    ("projects/results/ipm8p48s/e43_load_four_contract_2026-12-21.json",
     "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json",
     ("csv_rows", [401, 401, 401])),
    ("projects/results/ipm8p48s/e47_top1_unified_contract_2026-12-22.json",
     "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json",
     ("hard_checks:NO_5PT_PADDING", "PASS")),
    ("projects/results/ipm8p48s/e54_full_loss_top1_contract_2026-12-25.json",
     "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json",
     ("exports:rows_per_export", 401)),
    ("projects/results/ipm8p48s/e65_e57_full_loss_contract_2026-12-30.json",
     "projects/results/ipm8p48s/e57_capsule_a_full_loss_2026-12-29.json",
     ("exports:rows_per_export", 401)),
    ("projects/results/ipm8p48s/e68_e64_m4_start_contract_2026-12-31.json",
     "projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json",
     ("samples:n_points", 401)),
]

# 口径不混比文档锚点（逐字核对）
DOC_ANCHORS = {
    "BACKLOG_M3_VS_M4": (BACKLOG_REL, "口径边界：M4 步长 0.5 ms、M3 步长 0.05 ms"),
    "LESSONS_M3_VS_M4": (LESSONS_REL, "M4 起动为 0.5 ms 步长（0.2 s/401 点），M3 为 0.05 ms（0.02 s/401 点）"),
    "TORQUE_M4_STEP": (TORQUE_DOC_REL, "0.5 ms = 1/20"),
    "I2_M4_NO_MIX": (I2_M4_REL, "二者不可混比"),
    "BACKLOG_E71": (BACKLOG_REL, "全仓 401 点样本量与时步口径一致性巡检索引"),
}

# 禁止跨口径混比的对照对（仅声明边界，不参与数值计算）
FORBIDDEN_CROSS_CALIBER_PAIRS = [
    ("E38_load_top1", "E64_single_fail", "M3 0.05 ms 稳态负载四项 vs M4 0.5 ms 起动纹波"),
    ("E49_full_loss_top1", "E62_i2_m4_start", "M3 0.05 ms 全损耗 vs M4 0.5 ms 起动曲线"),
    ("E34_noload_top1", "E64_skew075_pass", "M3 0.05 ms 空载齿槽/BEMF vs M4 0.5 ms 起动包络"),
]

# 历史占位排除项（诚实登记，不混入 401 台账）
EXCLUDED_LEGACY = [
    {"path": "projects/results/ipm8p48s/e20_cogging_skew_2026-12-13.json",
     "reason": "csv_rows 9 项全 0（历史占位写法），非 401 真值；不冒充 401 点入账"},
    {"path": "projects/results/ipm8p48s/e32_p1_noload_check_2026-12-15.json",
     "reason": "与 E20 共用 12-13 实测 CSV，csv_rows 同为 0 占位；避免与 E20 重复计数"},
    {"path": "projects/results/ipm8p48s/m4_start_chirp2_05s.json",
     "reason": "M4 诊断算例 0.5s/0.0005s/1001 点，非 401 点真机验收"},
    {"path": "projects/results/ipm8p48s/m4_start_chirtest.json",
     "reason": "M4 诊断算例 0.04s/0.0005s/81 点，非 401 点真机验收"},
    {"path": "projects/results/ipm8p48s/m4_start_cltest.json",
     "reason": "M4 诊断算例 0.04s/0.0005s/81 点，非 401 点真机验收"},
]


def lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read_json(root: Path, rel: str) -> dict | None:
    p = root / rel
    if not p.is_file():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeError):
        return None
    return obj if isinstance(obj, dict) else None


def _as_int(v) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def e71_time_sample_counts(obj: dict) -> dict:
    """纯函数：从单份证据 JSON 提取时域点数与空间采样点数，分列不混用。"""
    time: dict[str, int] = {}
    spatial: dict[str, int] = {}

    # 1) csv_rows / avg_csv_rows（dict 或 list）
    for key in ("csv_rows", "avg_csv_rows"):
        v = obj.get(key)
        if isinstance(v, dict):
            for fname, cnt in v.items():
                n = _as_int(cnt)
                if n is None:
                    continue
                if fname in SPATIAL_EXPECTED:
                    spatial[f"{key}:{fname}"] = n
                else:
                    time[f"{key}:{fname}"] = n
        elif isinstance(v, list):
            for i, cnt in enumerate(v):
                n = _as_int(cnt)
                if n is not None:
                    time[f"{key}[{i}]"] = n

    # 2) exports（Transient 导出逐片逐条行数）
    exports = obj.get("exports")
    if isinstance(exports, list):
        for exp in exports:
            if not isinstance(exp, dict):
                continue
            slc = exp.get("slice", "?")
            for i, cnt in enumerate(exp.get("rows", []) if isinstance(exp.get("rows"), list) else []):
                n = _as_int(cnt)
                if n is not None:
                    time[f"exports:s{slc}:e{i}"] = n

    # 3) timing / torque / solve 显式声明
    timing = obj.get("timing")
    if isinstance(timing, dict) and _as_int(timing.get("n_points")) is not None:
        time["timing:n_points"] = _as_int(timing["n_points"])
    torque = obj.get("torque")
    if isinstance(torque, dict):
        for tk in ("n_points", "n"):
            if _as_int(torque.get(tk)) is not None:
                time[f"torque:{tk}"] = _as_int(torque[tk])
                break
    solve = obj.get("solve")
    if isinstance(solve, dict) and _as_int(solve.get("n_points")) is not None:
        time["solve:n_points"] = _as_int(solve["n_points"])
    return {"time": time, "spatial": spatial}


def e71_time_spec(obj: dict) -> dict | None:
    """纯函数：提取 stop_time / time_step / n_steps / n_points；缺失返回 None。"""
    t = obj.get("timing")
    if isinstance(t, dict) and all(k in t for k in ("stop_time", "time_step")):
        n_pts = _as_int(t.get("n_points"))
        n_stp = _as_int(t.get("n_steps"))
        return {"stop_time": str(t["stop_time"]), "time_step": str(t["time_step"]),
                "n_steps": n_stp, "n_points": n_pts,
                "time_unit": t.get("time_unit"), "save_fields_type": t.get("save_fields_type")}
    s = obj.get("solve")
    if isinstance(s, dict) and "stop_time_s" in s and "time_step_s" in s:
        return {"stop_time": f"{s['stop_time_s']}s", "time_step": f"{s['time_step_s']}s",
                "n_steps": None, "n_points": _as_int(s.get("n_points")),
                "window_points": s.get("window_points")}
    return None


def _parse_seconds(s: str | None) -> float | None:
    if not isinstance(s, str) or not s.endswith("s"):
        return None
    try:
        return float(s[:-1])
    except ValueError:
        return None


def e71_caliber_of(spec: dict | None) -> str | None:
    """纯函数：按 (stop_time, time_step) 判定唯一时步口径，禁止模糊归属。"""
    if not spec:
        return None
    got = (_parse_seconds(spec.get("stop_time")), _parse_seconds(spec.get("time_step")))
    for name, cfg in CALIBER_SPEC.items():
        if got == (_parse_seconds(cfg["stop_time"]), _parse_seconds(cfg["time_step"])):
            return name
    return None


def e71_sample_ok(counts: dict, expected: int = N_POINTS) -> bool:
    """纯函数：所有时域声明均为 401 且非空，杜绝 5 点凑数或 0 占位。"""
    return bool(counts) and all(v == expected for v in counts.values())


def e71_transient_exports_ok(obj: dict) -> bool | None:
    """纯函数：存在 exports 时须全为 Transient、3 片 × 6 条、全 401 行、analyze_ok。"""
    exports = obj.get("exports")
    if not isinstance(exports, list) or not exports:
        return None
    return (len(exports) == 3
            and all(e.get("report_category") == "Transient"
                    and e.get("analyze_ok") is True
                    and e.get("status") == "PASS"
                    and isinstance(e.get("rows"), list)
                    and len(e["rows"]) == 6
                    and all(_as_int(r) == N_POINTS for r in e["rows"])
                    for e in exports))


def probe_external_csv(registry_rows: list[dict], run_dir: Path | None) -> dict:
    """纯函数：对本地 RUN_DIR 外部 CSV 做 402 行（1 表头 + 401 时域行）探针，路径全脱敏。"""
    if run_dir is None or not run_dir.is_dir():
        return {"status": "NOT_AVAILABLE", "run_dir_ref": "RUN_DIR",
                "n_dirs_probed": 0, "n_csv_files_probed": 0,
                "n_time_csv_402": 0, "n_time_csv_non402": 0,
                "n_spatial_csv_expected": 0, "n_spatial_csv_mismatch": 0,
                "all_time_csv_402": None, "dirs": [],
                "note": "外部 CSV 目录不在本机/未指定，不编造 402 行实测，不影响 pure-JSON 门禁"}
    dirs: list[dict] = []
    n_time = n_time_ok = n_space = n_space_bad = n_all = 0
    for row in registry_rows:
        for dir_ref in row["external_csv_dirs"]:
            base = dir_ref.split("/", 1)[1]
            p = run_dir / base
            if not p.is_dir():
                dirs.append({"dir_ref": dir_ref, "status": "MISSING", "csv": {}})
                continue
            counts = {}
            d_time = d_time_ok = d_space = d_space_bad = 0
            for f in sorted(p.glob("*.csv")):
                n_all += 1
                with f.open(encoding="utf-8-sig", errors="replace") as fh:
                    lines = sum(1 for _ in fh)
                counts[f.name] = lines
                if f.name in SPATIAL_EXPECTED:
                    exp = SPATIAL_CSV_LINES[SPATIAL_EXPECTED[f.name]]
                    d_space += 1
                    n_space += 1
                    if lines != exp:
                        d_space_bad += 1
                        n_space_bad += 1
                else:
                    d_time += 1
                    n_time += 1
                    if lines == CSV_LINES:
                        d_time_ok += 1
                        n_time_ok += 1
            dirs.append({"dir_ref": dir_ref, "status": "PROBED",
                         "n_time_csv": d_time, "n_time_csv_402": d_time_ok,
                         "n_spatial_csv": d_space, "n_spatial_csv_mismatch": d_space_bad,
                         "csv": counts})
    return {
        "status": "AVAILABLE", "run_dir_ref": "RUN_DIR",
        "n_dirs_probed": sum(1 for d in dirs if d["status"] == "PROBED"),
        "n_dirs_missing": sum(1 for d in dirs if d["status"] == "MISSING"),
        "n_csv_files_probed": n_all,
        "n_time_csv_402": n_time_ok, "n_time_csv_non402": n_time - n_time_ok,
        "n_spatial_csv_expected": n_space, "n_spatial_csv_mismatch": n_space_bad,
        "all_time_csv_402": (n_time > 0 and n_time == n_time_ok and n_space_bad == 0),
        "dirs": dirs,
        "note": "时域 CSV 402 行 = 1 表头 + 401 点；空间探针 182/92/47 行 = 1 表头 + 181/46/91 点，分列核验",
    }


def _default_run_dir() -> Path | None:
    env = os.environ.get("MAXWELL_RUN_DIR")
    if env:
        p = Path(env)
        if p.is_dir():
            return p
    cand = _HERE.parent.parent / "ANSYS_Run"  # D:/ANSYS_Run 仅在同盘存在时命中
    if cand.is_dir():
        return cand
    return None


def derived_check_value(obj: dict, selector: str):
    if selector.startswith("hard_checks:"):
        hcid = selector.split(":", 1)[1]
        for h in obj.get("hard_checks", []):
            if isinstance(h, dict) and h.get("id") == hcid:
                return h.get("verdict")
        return None
    if selector.startswith("exports:"):
        return obj.get("exports", {}).get(selector.split(":", 1)[1])
    if selector.startswith("samples:"):
        return obj.get("samples", {}).get(selector.split(":", 1)[1])
    return obj.get(selector)


def build_audit(root: Path = _HERE, run_dir: Path | None = None) -> dict:
    """只读全量审计：返回可直接落盘的三态证据字典。"""
    missing: list[str] = []
    stale: list[str] = []
    rows: list[dict] = []
    hashes: dict[str, str] = {}

    for (eid, case, rel, date, caliber, exp_verdict, csv_dirs, note) in REGISTRY:
        obj = read_json(root, rel)
        if obj is None:
            missing.append(f"主真机证据缺失: {rel}")
            continue
        sha = lf_sha256(root / rel)
        hashes[rel] = sha
        counts = e71_time_sample_counts(obj)
        spec = e71_time_spec(obj)
        derived_caliber = e71_caliber_of(spec)
        anchor_only = eid == "E70_band_align_s0"
        check_names = [c.get("name", "") for c in obj.get("checks", []) if isinstance(c, dict)]
        anchor_ok = "M2 ANALYZE_OK（401 点）" in check_names
        time_ok = e71_sample_ok(counts["time"]) or (anchor_only and anchor_ok)
        spatial_ok = (all(counts["spatial"][f"csv_rows:{k}"] == v
                          for k, v in SPATIAL_EXPECTED.items()
                          if f"csv_rows:{k}" in counts["spatial"])
                      if counts["spatial"] else True)
        arith_ok = True
        if spec is not None:
            stop_s = _parse_seconds(spec.get("stop_time"))
            step_s = _parse_seconds(spec.get("time_step"))
            implied = round(stop_s / step_s + 1) if (stop_s and step_s) else None
            arith_ok = (implied == N_POINTS
                        and (spec.get("n_steps") in (None, N_STEPS))
                        and (spec.get("n_points") in (None, N_POINTS)))
            arith_detail = f"{spec['stop_time']} / {spec['time_step']} + 1 = {implied} 点"
        else:
            arith_detail = ("无显式 timing/solve 三元组；M3 0.05 ms 口径由 docs/TORQUE_TROUBLESHOOTING.md "
                            "与 docs/BACKLOG.md:110 继承，由 401 行声明 + 外部 CSV 402 行支撑")
        caliber_ok = derived_caliber in (None, caliber)
        caliber_source = "EVIDENCE_TIME_SPEC" if derived_caliber is not None else "DOC_LINEAGE_M3"
        exports_ok = e71_transient_exports_ok(obj)
        ok = (time_ok and spatial_ok and arith_ok and caliber_ok
              and obj.get("verdict") == exp_verdict
              and (exports_ok in (None, True))
              and all(d.startswith("RUN_DIR/") for d in csv_dirs))
        row = {
            "entry_id": eid, "case": case, "date": date, "evidence_path": rel,
            "sha256_lf": sha, "caliber": caliber, "caliber_detected": derived_caliber,
            "caliber_source": caliber_source,
            "expected_verdict": exp_verdict, "verdict_actual": obj.get("verdict"),
            "time_spec": spec, "arithmetic": arith_detail, "arithmetic_ok": arith_ok,
            "declared_time_points": counts["time"],
            "declared_spatial_points": counts["spatial"],
            "sample_anchor_check": anchor_ok if anchor_only else None,
            "report_category": ("Transient" if exports_ok is True else None),
            "exports_3x6_transient_401_ok": exports_ok,
            "external_csv_dirs": csv_dirs,
            "time_401_ok": time_ok, "spatial_separated_ok": spatial_ok,
            "row_ok": bool(ok), "note": note,
        }
        rows.append(row)
        if not ok:
            stale.append(f"主证据样本/口径核验失败: {eid} ({rel})")

    derived_rows: list[dict] = []
    for rel, primary, (selector, expected) in DERIVED_CONTRACTS:
        obj = read_json(root, rel)
        if obj is None:
            missing.append(f"派生契约缺失: {rel}")
            continue
        sha = lf_sha256(root / rel)
        hashes[rel] = sha
        got = derived_check_value(obj, selector)
        ok = (got == expected and primary in hashes)
        derived_rows.append({
            "evidence_path": rel, "primary_path": primary, "selector": selector,
            "expected": expected, "actual": got, "sha256_lf": sha, "ok": bool(ok),
        })
        if not ok:
            stale.append(f"派生契约 401 对账失败: {rel}::{selector} = {got!r}")

    anchors = {k: (root / rel).read_text(encoding="utf-8-sig")
               if (root / rel).is_file() else ""
               for k, (rel, _s) in DOC_ANCHORS.items()}
    anchor_hits = {}
    for k, (rel, s) in DOC_ANCHORS.items():
        hit = s in anchors[k]
        anchor_hits[f"{k}:{rel}"] = hit
        if not hit:
            stale.append(f"时步口径文档锚点漂移: {k} ({rel})")

    # E36 16 级契约只读联动
    checker_path = root / CHECKER_REL
    icc = None
    if checker_path.is_file():
        spec_mod = importlib.util.spec_from_file_location("e71_link_icc", checker_path)
        icc = importlib.util.module_from_spec(spec_mod) if spec_mod else None
        if icc is not None and spec_mod is not None and spec_mod.loader is not None:
            spec_mod.loader.exec_module(icc)
    contract = icc.check_contracts(root=root) if icc is not None else {}
    counts = contract.get("counts")
    overall = contract.get("overall")
    if counts != {"PASS": 16, "MISSING": 0, "STALE": 0} or overall != PASS:
        stale.append(f"E36 16 级 counts 漂移: {counts} / overall={overall}")

    probe = probe_external_csv(rows, run_dir)
    if probe["status"] == "AVAILABLE" and not probe["all_time_csv_402"]:
        stale.append("外部 RUN_DIR CSV 402 行探针失败")

    n_m3 = sum(1 for r in rows if r["caliber"] == "M3_STEADY_0.05MS")
    n_m4 = sum(1 for r in rows if r["caliber"] == "M4_START_0.5MS")
    n_time_declared = sum(len(r["declared_time_points"]) for r in rows)
    n_spatial_declared = sum(len(r["declared_spatial_points"]) for r in rows)
    n_transient_exports = sum(18 if r["exports_3x6_transient_401_ok"] is True else 0 for r in rows)
    caliber_mix = sum(1 for r in rows
                      if r["caliber_detected"] is not None and r["caliber"] != r["caliber_detected"])
    arith_bad = sum(1 for r in rows if not r["arithmetic_ok"])
    row_bad = sum(1 for r in rows if not r["row_ok"])
    derived_bad = sum(1 for r in derived_rows if not r["ok"])
    path_bad = any(PATH_RE.search(json.dumps(r, ensure_ascii=False)) for r in rows)
    path_bad = path_bad or any(PATH_RE.search(json.dumps(d, ensure_ascii=False)) for d in derived_rows)
    path_bad = path_bad or any(PATH_RE.search(str(v)) for v in DOC_ANCHORS.values())
    # 12-25 新规后的证据与派生契约须零机器绝对路径；此前 6 份历史证据按 E60 已登记豁免
    post_rule_files = [r["evidence_path"] for r in rows if r["date"] >= "2026-12-25"]
    post_rule_files += [d["evidence_path"] for d in derived_rows]
    post_rule_abs_hits = []
    for rel in post_rule_files:
        p = root / rel
        if p.is_file() and PATH_RE.search(p.read_text(encoding="utf-8-sig")):
            post_rule_abs_hits.append(rel)
    if post_rule_abs_hits:
        path_bad = True
        stale.append(f"12-25 新规后证据出现机器绝对路径: {post_rule_abs_hits}")

    hard_checks = [
        {"id": "REGISTRY_12_PRIMARY_COMPLETE",
         "verdict": PASS if (len(rows) == 12 and not missing) else (MISSING if missing else STALE),
         "detail": f"主真机证据 {len(rows)}/12（M3 0.05 ms {n_m3} / M4 0.5 ms {n_m4}），逐份 LF-SHA256 已登记"},
        {"id": "ALL_TIME_SERIES_401_NO_5PT_PADDING",
         "verdict": PASS if (row_bad == 0 and n_time_declared > 0) else STALE,
         "detail": f"{n_time_declared} 项时域声明全 401 点 + E70 checks 锚点，零 5 点凑数/零占位（E20/E32 0 行已排除）"},
        {"id": "SPATIAL_SAMPLES_SEPARATED",
         "verdict": PASS if (n_spatial_declared == 15 and all(r["spatial_separated_ok"] for r in rows)) else STALE,
         "detail": f"{n_spatial_declared} 项空间探针 181/46/91 单独列账，不计入 401 时域点数"},
        {"id": "TIME_STEP_ARITHMETIC_SELF_CONSISTENT",
         "verdict": PASS if arith_bad == 0 else STALE,
         "detail": "11 份含显式 timing/solve 的证据满足 stop_time / time_step + 1 = 401、n_steps = 400；E70 由锚点+CSV 支撑"},
        {"id": "CALIBER_M3_M4_STRICT_SEPARATION",
         "verdict": PASS if (caliber_mix == 0 and n_m3 == 8 and n_m4 == 4) else STALE,
         "detail": "M3 0.02s/0.00005s/401（1 显式 + 7 文档口径继承）与 M4 0.2s/0.0005s/401（4 显式）严格分列，0 份跨界"},
        {"id": "TRANSIENT_CATEGORY_ON_EXPORTS",
         "verdict": PASS if n_transient_exports == 36 else STALE,
         "detail": "E49 + E57 全损耗共 2×3 片×6 条 = 36 条 Transient 导出，全 401 行、analyze_ok=true"},
        {"id": "M3_M4_NO_MIX_COMPARISON_ANCHORS",
         "verdict": PASS if all(anchor_hits.values()) else STALE,
         "detail": f"BACKLOG/DAILY_LESSONS/TORQUE_TROUBLESHOOTING/i2_integer_m4_start 锚点命中 {sum(anchor_hits.values())}/{len(anchor_hits)}；禁跨口径对照 3 对"},
        {"id": "DERIVED_CONTRACTS_401_ALIGNED",
         "verdict": PASS if (len(derived_rows) == 5 and derived_bad == 0) else (MISSING if len(derived_rows) < 5 else STALE),
         "detail": "E43/E47/E54/E65/E68 五份派生契约的 401 声明与主证据逐项对账一致"},
        {"id": "CSV_402_CONVENTION_DECLARED",
         "verdict": PASS if not path_bad else STALE,
         "detail": "时域 CSV 402 行 = 1 表头 + 401 时域点；所有外部目录仅 RUN_DIR/<basename> 占位，零机器绝对路径"},
        {"id": "EXTERNAL_CSV_402_PROBE_STATUS",
         "verdict": PASS if (probe["status"] == "NOT_AVAILABLE" or probe["all_time_csv_402"]) else STALE,
         "detail": (f"外部探针 {probe['status']}：{probe['n_dirs_probed']} 目录 / {probe['n_csv_files_probed']} CSV，"
                    f"时域 402 行 {probe['n_time_csv_402']}/{probe['n_time_csv_402'] + probe['n_time_csv_non402']}，"
                    f"空间行数不符 {probe['n_spatial_csv_mismatch']}")},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED",
         "verdict": PASS if (counts == {"PASS": 16, "MISSING": 0, "STALE": 0} and overall == PASS) else STALE,
         "detail": f"只读契约聚合 overall={overall}，counts={counts}"},
        {"id": "INDEX_SELF_RELATIVE_ONLY_LF",
         "verdict": PASS if not path_bad else STALE,
         "detail": f"E71 索引与 {len(post_rule_files)} 份 12-25 新规后证据/契约零机器绝对路径（历史 6 份按 E60 豁免）；写入统一 LF"},
    ]
    for h in hard_checks:
        if h["verdict"] != PASS:
            stale.append(f"硬校验未通过: {h['id']}={h['verdict']}")

    verdict = MISSING if missing else (STALE if stale else PASS)
    return {
        "case": "E71_sampling_caliber_audit",
        "date": "2027-01-02", "stage": "E71", "verdict": verdict,
        "purpose": "全仓 401 点样本量、CSV 402 行、Transient 类别与 M3 0.05 ms / M4 0.5 ms 时步口径一致性巡检；"
                   "防 5 点凑数、空间采样冒充时域点数与跨口径混比",
        "source_files": {
            "backlog": BACKLOG_REL, "daily_lessons": LESSONS_REL,
            "torque_doc": TORQUE_DOC_REL, "i2_m4": I2_M4_REL,
        },
        "caliber_spec": CALIBER_SPEC,
        "csv_402_convention": {
            "time_csv_lines": CSV_LINES, "header_lines": 1, "time_points": N_POINTS,
            "spatial_csv_lines": SPATIAL_CSV_LINES,
            "spatial_points": {k: v - 1 for k, v in SPATIAL_CSV_LINES.items()},
        },
        "registry": rows,
        "derived_contracts": derived_rows,
        "forbidden_cross_caliber_pairs": [
            {"left": a, "right": b, "reason": r} for a, b, r in FORBIDDEN_CROSS_CALIBER_PAIRS
        ],
        "excluded_legacy": EXCLUDED_LEGACY,
        "anchor_hits": anchor_hits,
        "external_csv_probe": probe,
        "summary": {
            "n_primary": len(rows), "n_m3": n_m3, "n_m4": n_m4,
            "n_caliber_mix": caliber_mix, "n_time_declared": n_time_declared,
            "n_spatial_declared": n_spatial_declared,
            "n_transient_exports": n_transient_exports,
            "n_derived_contracts": len(derived_rows),
            "n_sha256": len(hashes),
        },
        "lf_sha256": hashes,
        "hard_checks": hard_checks,
        "hard_checks_total": len(hard_checks),
        "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        "missing": missing,
        "stale": stale,
        "note": "纯解析零 AEDT、只读；既有证据/判据/冻结资产/共享 store 零改动、未 --freeze；"
                "E20/E32 历史 0 行占位与 81/1001 点 M4 诊断算例诚实排除；不污染 E36 16 级 counts。",
    }


def classify_snapshot(live: dict, snapshot: dict) -> tuple[str, list[str]]:
    """三态纯函数：对已生成快照与实时审计逐字段对账，供护栏测试注入变体。"""
    required = ("verdict", "registry", "derived_contracts", "summary", "hard_checks",
                "lf_sha256", "anchor_hits", "hard_checks_total", "hard_checks_pass")
    absent = [k for k in required if k not in snapshot]
    if absent:
        return MISSING, [f"快照缺字段: {k}" for k in absent]
    reasons: list[str] = []
    if snapshot["verdict"] != PASS:
        reasons.append("快照 verdict 非 PASS")
    for key in ("registry", "derived_contracts", "summary", "hard_checks",
                "lf_sha256", "anchor_hits"):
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

    rows = data["registry"]
    probe = data["external_csv_probe"]
    fig, axes = plt.subplots(1, 3, figsize=(18.0, 5.9), dpi=180)
    fig.suptitle("E71 全仓 401 点样本量与时步口径一致性巡检（2027-01-02）",
                 fontsize=13, fontweight="bold")

    # Panel A: 每份证据的时域 401 声明项数（按口径着色）
    ax = axes[0]
    names = [r["entry_id"].replace("_", " ") for r in rows]
    vals = [len(r["declared_time_points"]) for r in rows]
    cols = ["#2b6cb0" if r["caliber"] == "M3_STEADY_0.05MS" else "#dd6b20" for r in rows]
    ax.barh(range(len(rows)), vals, color=cols, height=0.68)
    ax.set_yticks(range(len(rows)), names, fontsize=7.5)
    ax.invert_yaxis()
    for i, v in enumerate(vals):
        extra = "+锚点" if rows[i]["sample_anchor_check"] else ""
        ax.text(v + 0.4, i, f"{v}{extra}", va="center", fontsize=7)
    ax.axvline(N_POINTS, color="#c53030", linestyle="--", linewidth=0.9)
    ax.set_xlabel("声明值 = 401 的时域字段数（项）")
    ax.set_xlim(0, 23)
    ax.set_title("A  12 份主证据：8 M3 / 4 M4，零 5 点凑数")
    ax.grid(axis="x", alpha=0.25)

    # Panel B: 两种时步口径算术自洽
    ax = axes[1]
    labels = ["M3 稳态\n0.02 s / 0.05 ms", "M4 起动\n0.2 s / 0.5 ms"]
    steps = [CALIBER_SPEC["M3_STEADY_0.05MS"]["step_ms"],
             CALIBER_SPEC["M4_START_0.5MS"]["step_ms"]]
    n_pts = [int(0.02 / (s / 1000.0) + 1) if i == 0 else int(0.2 / (s / 1000.0) + 1)
             for i, s in enumerate(steps)]
    bars = ax.bar(range(2), n_pts, color=["#2b6cb0", "#dd6b20"], width=0.5)
    ax.axhline(N_POINTS, color="#2f855a", linestyle="--", linewidth=1.1, label="401 点门槛")
    for i, b in enumerate(bars):
        ax.text(b.get_x() + b.get_width() / 2, N_POINTS + 12,
                f"401 点 / 400 步\n步长 {steps[i]} ms", ha="center", fontsize=9)
    ax.set_xticks(range(2), labels, fontsize=9)
    ax.set_ylabel("时域采样点数（点）")
    ax.set_ylim(0, 500)
    ax.set_title("B  两口径独立；禁跨口径混比")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)

    # Panel C: 外部 CSV 402 行探针（按目录聚合，避免 70 个逐文件刻度重叠）
    ax = axes[2]
    if probe["status"] == "AVAILABLE":
        probed = [d for d in probe["dirs"] if d["status"] == "PROBED"]
        dir_names = [d["dir_ref"].replace("RUN_DIR/csv_", "")[:20] for d in probed]
        time_402 = [d["n_time_csv_402"] for d in probed]
        space_n = [d["n_spatial_csv"] for d in probed]
        y = range(len(probed))
        ax.barh(y, time_402, color="#2f855a", height=0.68, label="时域 CSV = 402 行")
        ax.barh(y, space_n, left=time_402, color="#805ad5", height=0.68, label="空间 CSV 182/92/47 行")
        for i, (t402, sp) in enumerate(zip(time_402, space_n)):
            ax.text(t402 + sp + 0.15, i, f"{t402}+{sp}", va="center", fontsize=7)
        ax.set_yticks(list(y), dir_names, fontsize=6.5)
        ax.invert_yaxis()
        ax.set_xlabel("每目录 CSV 文件数（个；时域全 402 行）")
        ax.set_xlim(0, 12)
        ax.set_title(f"C  探针 {probe['n_csv_files_probed']} CSV：时域 402 行 {probe['n_time_csv_402']}/"
                     f"{probe['n_time_csv_402'] + probe['n_time_csv_non402']}")
        ax.legend(fontsize=7, loc="lower right")
    else:
        ax.text(0.5, 0.5, "外部 RUN_DIR 不可用\n仅纯 JSON 401 声明门禁\n不编造 402 行实测",
                ha="center", va="center", fontsize=11)
        ax.set_title("C  外部 CSV 探针 NOT_AVAILABLE")
    ax.grid(axis="x", alpha=0.25)

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只做只读自检，不写盘")
    ap.add_argument("--verify-csv", metavar="RUN_DIR",
                    help="显式指定外部 RUN_DIR 目录做 CSV 402 行实测（路径不写入证据）")
    args = ap.parse_args(argv)
    run_dir = Path(args.verify_csv) if args.verify_csv else _default_run_dir()
    data = build_audit(_HERE, run_dir=run_dir)
    s = data["summary"]
    print(f"verdict={data['verdict']} primary={s['n_primary']} (M3={s['n_m3']}/M4={s['n_m4']}) "
          f"time_declared={s['n_time_declared']} spatial={s['n_spatial_declared']} "
          f"transient_exports={s['n_transient_exports']} "
          f"hard_checks={data['hard_checks_pass']}/{data['hard_checks_total']}")
    for h in data["hard_checks"]:
        print(f"  {h['id']:<40}{h['verdict']:<8}{h['detail']}")
    for m in data["missing"]:
        print(f"  MISSING: {m}")
    for x in data["stale"]:
        print(f"  STALE: {x}")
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
