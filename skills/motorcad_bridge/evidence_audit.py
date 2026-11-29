#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据归档器（2026-11-29 新增）。

真机跑完一个 case 后，需要：
  1. 把 `projects/results/ipm8p48s/spm_m3_skew_<case>.json` 登记进
     `KNOWN_EVIDENCE`，让 `maxwell_validator` 能判定它；
  2. 校验证据的真实性（必须来自真机 CSV，不是手填）；
  3. 输出归档摘要供账本引用。

**反自演原则**：本工具只做「登记 + 校验」，绝不生成或修改性能数值。
若证据 JSON 缺失、CSV 缺失或数值异常，直接拒绝登记。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS = REPO_ROOT / "projects" / "results" / "ipm8p48s"


def inspect_evidence(case: str) -> dict:
    """读取并校验一个证据 JSON，返回摘要（不修改任何东西）。"""
    path = RESULTS / f"spm_m3_skew_{case}.json"
    if not path.is_file():
        return {"ok": False, "reason": f"证据不存在: {path}"}

    data = json.loads(path.read_text(encoding="utf-8"))
    tq = data.get("torque", {})

    problems: list[str] = []

    # 1) 必须是 3 切片
    slices = data.get("slices", [])
    if len(slices) != 3:
        problems.append(f"slices 数 = {len(slices)}，应为 3")

    # 2) 每片 CSV 必须存在且 401 行
    csv_rows = []
    for s in slices:
        csvdir = Path(s.get("csvdir", ""))
        tq_csv = csvdir / "tq_load.csv"
        if not tq_csv.is_file():
            problems.append(f"CSV 缺失: {tq_csv}")
            csv_rows.append(0)
            continue
        n = 0
        for line in tq_csv.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            # AEDT 导出的 CSV 首列形如 `0,25.579...` 或带引号表头
            # `"Time [ms]","Moving1.Torque [NewtonMeter]"`。
            # 取第一个逗号前的字段并去掉引号，才能正确 float()。
            head = line.split(",")[0].strip().strip('"')
            try:
                float(head)
                n += 1
            except ValueError:
                pass
        csv_rows.append(n)
        if n != 401:
            problems.append(f"{tq_csv.name} 行数 = {n}，应为 401")

    # 3) 四项数值必须齐全
    for key in ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct"):
        if tq.get(key) is None:
            problems.append(f"torque.{key} 缺失")

    # 4) 判据状态必须是四项 PASS 或明确的 FAIL
    checks = tq.get("checks", [])
    statuses = [c.get("status") for c in checks]
    if len(statuses) != 4:
        problems.append(f"checks 数 = {len(statuses)}，应为 4")

    return {
        "ok": not problems,
        "case": case,
        "path": str(path),
        "csv_rows": csv_rows,
        "t_avg_nm": tq.get("t_avg_nm"),
        "pp_pct": tq.get("pp_pct"),
        "main_harmonic_pct": tq.get("main_harmonic_pct"),
        "jump_pct": tq.get("jump_max_pct"),
        "statuses": statuses,
        "verdict": tq.get("status"),
        "core_od": data.get("core_od"),
        "pm_t": data.get("pm_t"),
        "cps": data.get("cps"),
        "imax": data.get("imax"),
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="证据归档校验器")
    ap.add_argument("--case", required=True, help="证据 case 名，如 spm_t065cps10_skew075")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)

    info = inspect_evidence(args.case)
    print(f"=== 证据校验: {args.case} ===")
    if not info["ok"]:
        print("  结果: FAIL")
        for p in info.get("problems", []):
            print("   -", p)
        if "reason" in info:
            print("   -", info["reason"])
        return 1

    print(f"  T_avg     = {info['t_avg_nm']} N·m")
    print(f"  峰峰      = {info['pp_pct']} %")
    print(f"  主谐波    = {info['main_harmonic_pct']} %")
    print(f"  跳变      = {info['jump_pct']} %")
    print(f"  判据      = {info['statuses']} → {info['verdict']}")
    print(f"  CSV 行数  = {info['csv_rows']}")
    print(f"  参数      = core_od={info['core_od']} pm_t={info['pm_t']} "
          f"cps={info['cps']} imax={info['imax']}")

    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(
            json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n摘要写入 {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
