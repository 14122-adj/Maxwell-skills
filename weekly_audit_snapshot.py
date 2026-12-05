#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""周检证据快照：从原始 CSV 独立重算 25 N·m 基线，输出可追溯 JSON。

用法（仓库根目录执行）：
    python scripts/weekly_audit_snapshot.py --date 2026-12-05 \
        --json projects/results/ipm8p48s/weekly_audit_2026-12-05.json

只做只读核验；不修改任何 FEA 工程、证据 JSON 或判据。
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "projects" / "results" / "ipm8p48s"
RUN_ROOT = Path("D:/ANSYS_Run")

# 用户冻结的 SPM A 方案 8p48s 基线：5 组 401 点 × 3 切片斜槽 0.75
CASES = [
    ("spm_t045_cps10_skew075_ascheme", "csv_spm_m3_spm_t045_cps10_skew075_ascheme"),
    ("spm_t065c8_skew075_ascheme", "csv_spm_m3_spm_t065c8_skew075_ascheme"),
    ("spm_t065cps10_skew075_ascheme", "csv_spm_m3_spm_t065cps10_skew075_ascheme"),
    ("spm_t090cps8_skew075_ascheme", "csv_spm_m3_spm_t090cps8_skew075_ascheme"),
    ("spm_t090cps10_skew075_ascheme", "csv_spm_m3_spm_t090cps10_skew075_ascheme"),
]
MESH_FILES = [
    "mesh_m2_A_t065c8.json",
    "mesh_m3_ascheme_s0.json",
    "mesh_m3_ascheme_s1.json",
    "mesh_m3_ascheme_s2.json",
]
# 判据（来自 docs/ENGINEERING_ACCEPTANCE.md，不在本脚本内改）
CRITERIA = {"t_avg": (22.5, 27.5), "pp_pct": (None, 10.0),
            "h_pct": (None, 5.0), "jump_pct": (None, 15.0)}


def read_tq(path: Path) -> list[tuple[float, float]]:
    """读 tq_load.csv，返回 (time_ms, torque_Nm)；按表头单位自适应。"""
    with path.open(newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    header, body = rows[0], rows[1:]
    t_idx = next(i for i, h in enumerate(header) if "Time" in h)
    q_idx = next(i for i, h in enumerate(header) if "Torque" in h)
    h_txt = header[q_idx]
    scale = 1.0
    if "mNewtonMeter" in h_txt:
        scale = 1e-3
    elif "uNewtonMeter" in h_txt or "MicronewtonMeter" in h_txt:
        scale = 1e-6
    return [(float(r[t_idx]), float(r[q_idx]) * scale) for r in body if r]


def pointwise_mean(slices: list[list[tuple[float, float]]]) -> list[float]:
    """按时间列对齐后逐点平均（与 spm_skew_slices.py --post 同法）。"""
    n = min(len(s) for s in slices)
    ref = [round(t, 6) for t, _ in slices[0][:n]]
    for s in slices[1:]:
        if [round(t, 6) for t, _ in s[:n]] != ref:
            raise ValueError("三片时间轴未逐点对齐，不能逐点平均")
    return [sum(s[i][1] for s in slices) / len(slices) for i in range(n)]


def torque_stats(values: list[float]) -> dict:
    avg = sum(values) / len(values)
    pp = max(values) - min(values)
    return {"t_avg_nm": round(avg, 4), "pp_nm": round(pp, 4),
            "pp_pct": round(pp / avg * 100.0, 4)}


def pass_flags(tq: dict, h_pct: float, jump_pct: float) -> dict:
    lo, hi = CRITERIA["t_avg"]
    return {
        "t_avg": bool(lo <= tq["t_avg_nm"] <= hi),
        "pp_pct": bool(tq["pp_pct"] <= CRITERIA["pp_pct"][1]),
        "h_pct": bool(h_pct <= CRITERIA["h_pct"][1]),
        "jump_pct": bool(jump_pct <= CRITERIA["jump_pct"][1]),
    }


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                         text=True, check=False)
    return out.stdout.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", required=True, help="周检日期 YYYY-MM-DD")
    ap.add_argument("--json", required=True, help="输出证据 JSON 路径")
    args = ap.parse_args()

    cases = []
    for case, stem in CASES:
        ev_path = RESULTS / f"spm_m3_skew_{case}.json"
        ev = json.loads(ev_path.read_text(encoding="utf-8"))
        csvs = [RUN_ROOT / f"{stem}_s{i}" / "tq_load.csv" for i in range(3)]
        missing = [str(p) for p in csvs if not p.exists()]
        if missing:
            raise FileNotFoundError(f"{case} 缺 CSV: {missing}")
        series = [read_tq(p) for p in csvs]
        counts = [len(s) for s in series]
        if counts != [401, 401, 401]:
            raise ValueError(f"{case} 采样点不是 401×3: {counts}")
        tq = torque_stats(pointwise_mean(series))
        jt = ev["torque"]
        flags = pass_flags(tq, jt["main_harmonic_pct"], jt["jump_max_pct"])
        cases.append({
            "case": case,
            "evidence": str(ev_path.relative_to(ROOT)).replace("\\", "/"),
            "csv": [str(p).replace("\\", "/") for p in csvs],
            "points_per_slice": counts,
            "recomputed": tq,
            "json_reported": {"t_avg_nm": jt["t_avg_nm"], "pp_pct": jt["pp_pct"]},
            "t_avg_delta_pct": round(
                abs(tq["t_avg_nm"] - jt["t_avg_nm"]) / jt["t_avg_nm"] * 100.0, 4),
            "h_pct": jt["main_harmonic_pct"],
            "jump_pct": jt["jump_max_pct"],
            "criteria": flags,
            "status": "PASS" if all(flags.values()) else "FAIL",
            "params": {"core_od": ev["core_od"], "pm_t": round(ev["pm_t"], 4),
                       "cps": ev["cps"], "imax": ev["imax"],
                       "pole_arc": ev["pole_arc"], "skew_slot": ev["skew_slot"]},
        })

    meshes = []
    for name in MESH_FILES:
        p = RESULTS / name
        if not p.exists():
            meshes.append({"file": name, "status": "MISSING"})
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        meshes.append({"file": name, "status": "PARSE_OK",
                       "keys": sorted(d.keys())[:8]})

    extra = {}
    for label, rel in [
        ("b1", "projects/results/ipm8p48s/b1_pad1248_run.json"),
        ("e8", "projects/results/e8e6/e8_fea.json"),
        ("byoke", "projects/results/fea/g4_flux_summary.json"),
    ]:
        p = ROOT / rel
        extra[label] = (str(p.relative_to(ROOT)).replace("\\", "/")
                        if p.exists() else "MISSING")

    head = git("rev-parse", "HEAD")
    origin = git("rev-parse", "origin/main")
    branch = git("branch", "--show-current")
    status = git("status", "--short")

    report = {
        "date": args.date,
        "scope": "SPM A 方案 8p48s 冻结 baseline / 25 N·m 且转矩平直 / 周检证据复核",
        "method": "401 点 × 3 切片原始 CSV 逐点平均独立重算 T_avg 与峰峰；"
                  "主谐波与跳变沿用对应案例 JSON（未重新做 FFT）",
        "cases": cases,
        "summary": {
            "case_count": len(cases),
            "all_pass": all(c["status"] == "PASS" for c in cases),
            "t_avg_range_nm": [min(c["recomputed"]["t_avg_nm"] for c in cases),
                               max(c["recomputed"]["t_avg_nm"] for c in cases)],
            "pp_pct_range": [min(c["recomputed"]["pp_pct"] for c in cases),
                             max(c["recomputed"]["pp_pct"] for c in cases)],
        },
        "meshes": meshes,
        "auxiliary_evidence": extra,
        "git": {"branch": branch, "head": head, "origin_main": origin,
                "head_equals_origin": head == origin, "status_short": status},
    }
    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"WROTE {args.json}  all_pass={report['summary']['all_pass']}"
          f"  t_avg={report['summary']['t_avg_range_nm']}"
          f"  pp%={report['summary']['pp_pct_range']}"
          f"  HEAD==origin={report['git']['head_equals_origin']}")


if __name__ == "__main__":
    main()
