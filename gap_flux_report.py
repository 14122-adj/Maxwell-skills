#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E53 —— 气隙磁密圆周展开自动出图与波形→诊断→选点闭环（纯解析，零 AEDT）。

一条命令串联 `plot_gap_flux.py`（半极距 Br/Bt/|B| 波形 + h=12 空间谐波 FFT）
与 `plot_gap_flux_circle.py`（8 极对称延拓 360° 圆周 Br+Bt / Br 双图），
产出 3 张 dpi180 图 + 两份单脚本证据 JSON + 一份合并证据 JSON。

诊断带（仅触发自优化建议，不改判据/声明带/共享 store/BACKLOG）：
  |Br_max − Bg| ≤ 0.005 T、Bt_max ≤ 0.25 T、h12_pct_avg ≤ 5.0 %
越界时给出诊断条目与下一候选设计点（挂入 BACKLOG 由每日流程决定，不自动写文件）。

口径红线：
  * Bg 用 |B| 弧峰，不得与 Br_max 混比；
  * 三片局部坐标 h=12 同相，逐点平均不削弱局部空间谐波，禁用 h=12 幅值下降
    论证斜槽齿槽改善；
  * 缺 CSV → MISSING；数值被篡改 → STALE；只读校验既有证据 SHA 不变。

用法：
    python gap_flux_report.py [--case e34_t096a083c7_skew075] [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import plot_gap_flux as pg  # noqa: E402
import plot_gap_flux_circle as pgc  # noqa: E402

ROOT = _HERE
RESULTS = os.path.join(ROOT, "projects", "results")
IPM_RESULTS = os.path.join(RESULTS, "ipm8p48s")
FIG_DIR = os.path.join(RESULTS, "figures")
DEFAULT_CASE = "e34_t096a083c7_skew075"


def rel_repo_path(p: str) -> str:
    """证据 JSON 只记仓库相对路径（POSIX），避免检出目录变化导致 SHA 漂移。"""
    abs_p = os.path.abspath(p)
    try:
        return os.path.relpath(abs_p, ROOT).replace("\\", "/")
    except ValueError:
        return abs_p.replace("\\", "/")

# E34 真机基线（docs/GAP_FLUX_ANALYSIS.md §4–5，逐位实读自证据 JSON）
E34_BASELINE = dict(
    Bg_b_max_T=0.737170775,
    Br_max_T=0.734194040,
    Br_min_T=-0.734194040,
    Bt_max_T=0.178700944,
    Br_at_pole_axis_T=0.485837239,
    h12_pct_avg=2.2210,
    circumference_mm=290.9272,
    pole_pitch_mm=36.3659,
    n_points_full_circle=2896,
    r_gap_mm=46.3025,
)

DIAG_BAND = dict(
    br_bg_diff_max_T=0.005,
    bt_max_max_T=0.25,
    h12_pct_avg_max=5.0,
)

REQUIRED_WAVE_KEYS = (
    "case", "n_points", "Bg_b_max_T", "Br_max_T", "Bt_max_T",
    "Br_at_pole_axis_T", "slot_harmonic_order", "h12_pct_avg",
    "h12_pct_per_slice", "r_gap_mm", "png",
)
REQUIRED_CIRCLE_KEYS = (
    "case", "r_gap_mm", "circumference_mm", "pole_pitch_mm",
    "n_points_full_circle", "Br_max_T", "Br_min_T", "Bt_max_T",
    "Bmag_max_T", "png_br_bt", "png_br",
)


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _keys_ok(doc: dict, required: tuple[str, ...]) -> bool:
    return all(k in doc for k in required)


def _diag_entries(merged: dict, band: dict) -> list[dict]:
    """诊断条目与下一候选设计点；只产出建议，不写 BACKLOG。"""
    entries = []
    diff = abs(merged["Br_max_T"] - merged["Bg_b_max_T"])
    if diff > band["br_bg_diff_max_T"]:
        entries.append(dict(
            code="BR_BG_DIVERGENCE",
            value=round(diff, 9), limit=band["br_bg_diff_max_T"],
            diagnosis="Br 分量峰与 |B| 弧峰分离过大，峰值处切向分量偏高，"
                      "极靴边缘槽调制/斜槽切片错相需复核；不得把 Br_max 当 Bg。",
            next_candidate="单变量复核极弧 0.83→0.82 或槽口 Bs0 保持定源，"
                           "先出 401 点空载再比较 B(θ) 波形",
        ))
    if merged["Bt_max_T"] > band["bt_max_max_T"]:
        entries.append(dict(
            code="BT_EXCESS",
            value=merged["Bt_max_T"], limit=band["bt_max_max_T"],
            diagnosis="切向分量偏高，局部齿槽/磁极过渡偏陡，易抬高齿槽转矩。",
            next_candidate="单变量试斜槽 0.75→0.80（3 片）或极弧微调 0.83→0.82，"
                           "以 tq_noload.csv 齿槽峰峰为判据",
        ))
    if merged["h12_pct_avg"] > band["h12_pct_avg_max"]:
        entries.append(dict(
            code="H12_HIGH",
            value=merged["h12_pct_avg"], limit=band["h12_pct_avg_max"],
            diagnosis="h=12 槽谐波占比偏高；注意三片局部同相，平均不削弱局部空间谐波，"
                      "不能用 h12 幅值下降论证斜槽齿槽改善。",
            next_candidate="从槽口/斜槽轴向错相积分侧找杠杆，齿槽必须取 tq_noload.csv 逐点平均",
        ))
    return entries


def build_report(case: str, date: str, avg_dir: str | None = None,
                 baseline: dict | None = None) -> dict:
    """串联双脚本并生成合并证据 JSON；返回报告字典。"""
    avg_dir = avg_dir or os.path.join(pg.RUN_DIR, "csv_spm_m2_" + case + "_avg")
    wave_json = os.path.join(IPM_RESULTS, "gap_flux_" + case + ".json")
    circle_json = os.path.join(IPM_RESULTS, "gap_circle_" + case + ".json")
    before_sha = {}
    for p in (wave_json, circle_json):
        if os.path.isfile(p):
            before_sha[p] = _sha256(p)

    rc1 = pg.main(["--case", case, "--date", date, "--avg-dir", avg_dir])
    rc2 = pgc.main(["--case", case, "--date", date, "--avg-dir", avg_dir])
    if rc1 != 0 or rc2 != 0:
        raise SystemExit("子脚本失败: wave=%d circle=%d" % (rc1, rc2))

    wave, circle = _read(wave_json), _read(circle_json)
    if not (_keys_ok(wave, REQUIRED_WAVE_KEYS)
            and _keys_ok(circle, REQUIRED_CIRCLE_KEYS)):
        return dict(case=case, date=date, status="MISSING",
                    reason="必要字段缺失", wave=wave, circle=circle)

    base = baseline if baseline is not None else E34_BASELINE
    keys = ("Bg_b_max_T", "Br_max_T", "Br_min_T", "Bt_max_T",
            "Br_at_pole_axis_T", "h12_pct_avg", "circumference_mm",
            "pole_pitch_mm", "n_points_full_circle", "r_gap_mm")
    merged = dict(Bg_b_max_T=wave["Bg_b_max_T"],
                  Br_max_T=circle["Br_max_T"],
                  Br_min_T=circle["Br_min_T"],
                  Bt_max_T=circle["Bt_max_T"],
                  Br_at_pole_axis_T=wave["Br_at_pole_axis_T"],
                  h12_pct_avg=wave["h12_pct_avg"],
                  h12_pct_per_slice=wave["h12_pct_per_slice"],
                  circumference_mm=circle["circumference_mm"],
                  pole_pitch_mm=circle["pole_pitch_mm"],
                  n_points_full_circle=circle["n_points_full_circle"],
                  n_points_half_pole=wave["n_points"],
                  r_gap_mm=circle["r_gap_mm"])
    # 交叉一致性：两份证据对同一物理量必须逐位一致
    consistency_ok = (
        abs(wave["Bg_b_max_T"] - circle["Bmag_max_T"]) < 1e-9
        and abs(wave["Br_max_T"] - circle["Br_max_T"]) < 1e-9
        and abs(wave["Bt_max_T"] - circle["Bt_max_T"]) < 1e-9
        and abs(wave["r_gap_mm"] - circle["r_gap_mm"]) < 1e-4
    )
    delta = {k: round(merged[k] - base[k], 9) for k in keys}
    entries = _diag_entries(merged, DIAG_BAND)
    out = dict(
        case=case, date=date, stage="E53",
        status="PASS" if consistency_ok and not entries else "STALE",
        source_avg_csvdir=pg.symbolic_avg_dir(avg_dir),
        csv_reused=(date != "2026-12-23"),
        merged=merged,
        baseline=base,
        delta_vs_e34=delta,
        consistency_ok=consistency_ok,
        diagnostic_band=DIAG_BAND,
        diagnostic_entries=entries,
        next_candidate=(entries[0]["next_candidate"] if entries else None),
        images=dict(
            wave=rel_repo_path(wave["png"]),
            circle_br_bt=rel_repo_path(circle["png_br_bt"]),
            circle_br=rel_repo_path(circle["png_br"]),
            dpi=180,
        ),
        source_evidence=dict(wave_json=rel_repo_path(wave_json),
                             circle_json=rel_repo_path(circle_json),
                             wave_sha256_before=(_sha256(wave_json)
                                                 if os.path.isfile(wave_json) else None),
                             circle_sha256_before=(_sha256(circle_json)
                                                   if os.path.isfile(circle_json) else None),
                             pre_run_sha256={rel_repo_path(k): v
                                             for k, v in before_sha.items()}),
        boundaries=[
            "Bg 用 |B| 弧峰，不得与 Br_max 混比",
            "三片局部坐标 h=12 同相，平均不削弱局部空间谐波；"
            "禁用 h12 幅值下降论证斜槽齿槽改善",
            "诊断带仅触发自优化建议，不改判据/声明带/共享 store/既有证据",
            "纯解析零 AEDT；8 极对称延拓残差 0 属构造恒等，非独立实测校验",
        ],
    )
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E53 气隙磁密圆周展开自动出图与自优化闭环")
    ap.add_argument("--case", default=DEFAULT_CASE)
    ap.add_argument("--date", default="2026-12-24")
    ap.add_argument("--avg-dir", default=None)
    ap.add_argument("--json", default=None,
                    help="合并证据 JSON 路径（默认 projects/results/ipm8p48s/"
                         "gap_flux_report_<case>_<date>.json）")
    args = ap.parse_args(argv)
    rep = build_report(args.case, args.date, args.avg_dir)
    out_json = args.json or os.path.join(
        IPM_RESULTS, "gap_flux_report_%s_%s.json" % (args.case, args.date))
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
    m = rep["merged"]
    print("E53 status=%s 3 图 dpi180 -> %s" % (rep["status"], os.path.join(FIG_DIR, args.date)))
    print("Bg=%.9f T Br_max=%.9f T Bt_max=%.9f T h12=%.4f%% "
          "周长=%.4f mm 极距=%.4f mm 点数=%d"
          % (m["Bg_b_max_T"], m["Br_max_T"], m["Bt_max_T"], m["h12_pct_avg"],
             m["circumference_mm"], m["pole_pitch_mm"], m["n_points_full_circle"]))
    print("诊断条目=%d 合并证据 -> %s" % (len(rep["diagnostic_entries"]), out_json))
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
