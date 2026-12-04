#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量扫参框架 —— BACKLOG B4（依赖 B3 run_motor.py）。

设计目标（BACKLOG §0 四个数字）
--------------------------------
- **有效 case 率 ≥70%**：每个组合先过 B3 的 8 项几何校验前置，越界组合
  在 FEA 之前被拦截，不浪费一次 401 点（17–30 min）。
- **case/天 3–4 → 12–16**：一次调用排 N 组合、失败不中断、夜间连续；
  单实例、单变量串行约束由调用方保证（本框架不并发 AEDT）。
- **人工介入每周 ≤1 次**：扫完自动出汇总表 + 自动挑候选（B5 的接口预留），
  无需逐组合手工判读。

扫描维度（单变量原则的批量化：每组合内部 3 个维度同时取值，
但组合之间按笛卡尔积排列，汇总表逐组合给出，可筛出单变量相邻对）
---------------------------------------------------------------------
    --tpm      贴片厚度 mm
    --cps      每槽导体数
    --arc      极弧系数

用法
----
    # 解析预筛 + 生成脚本（默认，不碰 AEDT，CI 友好）
    python sweep_motor.py --tpm 0.50,0.65,0.80 --cps 8 --arc 0.85,0.90 \\
        --case-prefix sweep1 --json projects/results/ipm8p48s/sweep1.json

    # 真机连续（每组合校验通过才建模求解，失败留档不中断）
    python sweep_motor.py ... --run

失败语义
--------
1. 几何校验 FAIL → status=REJECTED，记 8 项逐项结果，不生成脚本、不跑 FEA。
2. 生成脚本异常 → status=GEN_ERROR，记异常文本，继续下一组合。
3. 真机求解失败 → status=SOLVE_FAIL，记 rc 与失败阶段，继续下一组合。
   任何失败都不修改判据、不删数据、不中断后续组合。
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import run_motor  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")


def parse_list(text: str, typ):
    """解析逗号分隔列表，去重保序。"""
    out, seen = [], set()
    for tok in text.split(","):
        tok = tok.strip()
        if not tok:
            continue
        val = typ(tok)
        if val not in seen:
            seen.add(val)
            out.append(val)
    return out


def sweep(tpm_list, cps_list, arc_list, prefix, do_run=False,
          stop="0.02s", dt="0.00005s", imax=13.856,
          bs2_list=None, hs2_list=None):
    """笛卡尔积扫参；每组合独立 try/except，失败不中断。

    tpm/cps/arc 为主扫描轴；bs2/hs2 可选几何校验轴，用于让解析预筛的
    REJECTED 路径可测（主三轴不改定子槽型，8 项几何校验恒 PASS）。
    """
    bs2_list = bs2_list or [None]
    hs2_list = hs2_list or [None]
    combos = list(itertools.product(tpm_list, cps_list, arc_list, bs2_list, hs2_list))
    rows = []
    for i, (tpm, cps, arc, bs2, hs2) in enumerate(combos):
        geom_tag = ""
        if bs2 is not None:
            geom_tag += "_b%02d" % round(bs2 * 10)
        if hs2 is not None:
            geom_tag += "_h%02d" % round(hs2 * 10)
        case = "%s_t%03d_c%02d_a%03d%s" % (prefix, round(tpm * 100), cps,
                                            round(arc * 100), geom_tag)
        row = dict(index=i, case=case, tpm=tpm, cps=cps, arc=arc,
                   bs2=bs2, hs2=hs2, status="PENDING", checks_pass=0,
                   checks_total=8, failures=[], script=None, aedt=None, error=None)
        try:
            v = run_motor.defaults()
            v.update(case=case, tpm=tpm, cps=cps,
                     **{"pole-arc": arc, "stop": stop, "dt": dt, "imax": imax})
            if bs2 is not None:
                v["Bs2"] = bs2
                v["Rs"] = bs2 / 2.0  # 相切恒等式，单变量改槽宽时自动跟随
            if hs2 is not None:
                v["Hs2"] = hs2
            cfg = run_motor.build_config(v)
            geom = run_motor.validate_geometry(cfg, v)
            row["checks_pass"] = sum(c["status"] == "PASS" for c in geom["checks"])
            row["geometry"] = dict(core_od=cfg.spm_core_od,
                                   slot_area_mm2=geom["derived"]["slot_area_mm2"],
                                   B_tooth=geom["derived"]["B_tooth_min"],
                                   B_yoke=geom["derived"]["B_yoke"])
            if geom["status"] != "PASS":
                row["status"] = "REJECTED"
                row["failures"] = [c["name"] for c in geom["checks"]
                                   if c["status"] == "FAIL"]
                row["geometry_check"] = geom
                print("[%d/%d] %s REJECTED: %s" %
                      (i + 1, len(combos), case, ", ".join(row["failures"])))
                rows.append(row)
                continue

            ev = run_motor.generate(cfg, v, geom)
            row["script"] = ev["outputs"]["script"]
            row["aedt"] = ev["outputs"]["aedt"]
            row["derive_expect_consistent"] = ev["derive_expect"]["consistent"]
            row["status"] = "GENERATED"
            print("[%d/%d] %s GENERATED (8/8 PASS)" % (i + 1, len(combos), case))

            if do_run:
                res = run_motor.solve(cfg, v, ev)
                row["solve_status"] = res["solve_status"]
                row["solve_rc"] = dict(build=res.get("build_rc"),
                                       solve=res.get("solve_rc"))
                row["csvdir"] = res["csvdir"]
                row["status"] = ("SOLVED" if res["solve_status"] == "ANALYZE_DONE"
                                 else "SOLVE_FAIL")
                print("[%d/%d] %s %s" % (i + 1, len(combos), case, row["status"]))
        except Exception as exc:  # 单组合失败不影响队列
            row["status"] = "GEN_ERROR"
            row["error"] = "%s: %s" % (type(exc).__name__, exc)
            row["traceback_last"] = traceback.format_exc().splitlines()[-1]
            print("[%d/%d] %s ERROR: %s" % (i + 1, len(combos), case, row["error"]))
        rows.append(row)
    return rows


def summarize(rows):
    n = len(rows)
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    accepted = counts.get("GENERATED", 0) + counts.get("SOLVED", 0)
    return dict(
        total=n,
        status_counts=counts,
        accepted=accepted,
        rejected=counts.get("REJECTED", 0),
        errors=counts.get("GEN_ERROR", 0) + counts.get("SOLVE_FAIL", 0),
        effective_case_rate=round(accepted / n, 4) if n else 0.0,
        target_effective_case_rate=0.70,
        note="effective_case_rate = 通过几何前置的组合 / 总组合；"
             "本指标衡量解析预筛是否减少无效 FEA（BACKLOG §0）。",
    )


def write_outputs(rows, json_path, csv_path):
    summary = summarize(rows)
    payload = dict(
        entry="sweep_motor.py", depends_on="B3 run_motor.py",
        date="2026-12-04",
        scan_axes=dict(tpm="贴片厚度 mm", cps="每槽导体数", arc="极弧系数"),
        summary=summary,
        rows=rows,
    )
    os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    if csv_path:
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        cols = ["index", "case", "tpm", "cps", "arc", "status", "checks_pass",
                "failures", "script", "aedt", "error"]
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                rr = dict(r)
                rr["failures"] = ";".join(r.get("failures") or [])
                w.writerow(rr)
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser(description="B4 批量扫参框架（t_pm × cps × pole_arc）")
    ap.add_argument("--tpm", default="0.50,0.65,0.80", help="贴片厚度 mm，逗号分隔")
    ap.add_argument("--cps", default="8", help="每槽导体数，逗号分隔")
    ap.add_argument("--arc", default="0.85,0.90", help="极弧系数，逗号分隔")
    ap.add_argument("--bs2", default=None, help="槽身宽 mm（几何校验轴，逗号分隔；用于解析预筛失败路径）")
    ap.add_argument("--hs2", default=None, help="槽深 mm（几何校验轴，逗号分隔）")
    ap.add_argument("--case-prefix", default="sweep")
    ap.add_argument("--run", action="store_true", help="真机建模+求解（默认只预筛+生成脚本）")
    ap.add_argument("--stop", default="0.02s")
    ap.add_argument("--dt", default="0.00005s")
    ap.add_argument("--imax", type=float, default=13.856)
    ap.add_argument("--json", default=os.path.join(RESULTS, "sweep_summary.json"))
    ap.add_argument("--csv", default=os.path.join(RESULTS, "sweep_summary.csv"))
    args = ap.parse_args(argv)

    tpm = parse_list(args.tpm, float)
    cps = parse_list(args.cps, int)
    arc = parse_list(args.arc, float)
    rows = sweep(tpm, cps, arc, args.case_prefix, do_run=args.run,
                 stop=args.stop, dt=args.dt, imax=args.imax,
                 bs2_list=parse_list(args.bs2, float) if args.bs2 else None,
                 hs2_list=parse_list(args.hs2, float) if args.hs2 else None)
    payload = write_outputs(rows, args.json, args.csv)
    s = payload["summary"]
    print("=" * 74)
    print("扫参完成：%d 组合，状态 %s" % (s["total"], s["status_counts"]))
    print("有效 case 率 %.2f%%（目标 ≥70%%），拒绝 %d，错误 %d" %
          (s["effective_case_rate"] * 100, s["rejected"], s["errors"]))
    print("JSON: %s" % args.json)
    print("CSV : %s" % args.csv)
    # 失败不中断：即使全部 REJECTED 也返回 0（汇总表是产出）
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
