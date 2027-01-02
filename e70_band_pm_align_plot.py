#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E70 Band 对齐单切片证据图与建模图（dpi180，全相对路径证据 JSON）。

以 `RUN_DIR/csv_bpa_s0` 的 401 点空载导出为基础，出：
  1. 气隙磁密半极距展开图（Br/Bt/|B|，单位 T，机械角 deg）
  2. 完整圆周 Br+Bt 展开图（Distance [mm]，T）
  3. 完整圆周 Br 单图（Distance [mm]，T）
  4. M1_bpa_s0.aedt 建模横截面图（ExportModelImageToFile，非整屏截图）

与 plot_gap_flux / plot_gap_flux_circle 不同，本脚本明确标注 **s0 单片（0°）**，
不套用「3 片斜槽平均」图例；纯出图零 AEDT（建模图导出单独一步用 AEDT）。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import plot_gap_flux as pg  # noqa: E402
import plot_gap_flux_circle as pgc  # noqa: E402
import spm_build  # noqa: E402

ROOT = _HERE
FIG_DIR = os.path.join(ROOT, "projects", "results", "figures")
IPM_RESULTS = os.path.join(ROOT, "projects", "results", "ipm8p48s")
CASE = "band_pm_align_e70"
CSV_DIR = os.path.join(pg.RUN_DIR, "csv_bpa_s0")
AEDT_M1 = os.path.join(pg.RUN_DIR, "M1_bpa_s0.aedt")


def rel_repo_path(p: str) -> str:
    return os.path.abspath(p).replace("\\", "/").replace(
        os.path.abspath(ROOT).replace("\\", "/") + "/", "", 1)


def _h12_pct(br: np.ndarray) -> float:
    """与 plot_gap_flux.harmonic_spectrum 同口径：单电周期 rFFT + Hanning，基波归一。"""
    return round(float(pg.harmonic_spectrum(br)["amp_pct"][pg.SLOT_HARMONIC]), 4)


def plot_gap(csv_dir: str, date: str, out_json: str | None = None) -> dict:
    avg = pg.load_case(csv_dir)
    r_gap = float(np.mean(avg["r_mm"]))
    circle = pgc.full_circle(avg)
    outdir = os.path.join(FIG_DIR, date)
    os.makedirs(outdir, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    # 图 1：半极距展开
    fig, axes = plt.subplots(2, 1, figsize=(12.5, 9.0),
                             gridspec_kw={"height_ratios": [1.2, 1.0]})
    ax = axes[0]
    ax.plot(avg["theta"], avg["br"], lw=2.2, color="#dc2626", label="Br（径向）")
    ax.plot(avg["theta"], avg["bt"], lw=1.8, color="#2563eb", label="Bt（切向）")
    ax.plot(avg["theta"], avg["bmag"], lw=2.2, color="#111827", label="|B|（弧峰 = Bg）")
    ax.axvline(0.0, color="#059669", ls="--", lw=1.1, label="极轴 0°")
    ax.axvline(22.5, color="#6b7280", ls=":", lw=1.1, label="极间 22.5°")
    ax.set_xlim(0, 22.5)
    ax.set_xlabel("机械角 θ [deg]（0–22.5° = 半极距，8极48槽）")
    ax.set_ylabel("气隙磁密 [T]")
    ax.set_title("E70 Band 对齐口径 v2 — s0 单片气隙磁密半极距展开 | r=%.4f mm" % r_gap)
    ax.grid(True, alpha=0.4)
    ax.legend(loc="upper right", fontsize=9)
    ax2 = axes[1]
    ax2.plot(avg["theta"], avg["bmag"], lw=2.2, color="#111827", label="|B|")
    ax2.set_xlim(0, 22.5)
    ax2.set_xlabel("机械角 θ [deg]")
    ax2.set_ylabel("|B| [T]")
    ax2.set_title("气隙 |B| 弧峰（Bg 用 |B|，不得与 Br_max 混比）")
    ax2.grid(True, alpha=0.4)
    ax2.legend(loc="upper right", fontsize=9)
    fig.tight_layout()
    p1 = os.path.join(outdir, "gap_flux_" + CASE + ".png")
    fig.savefig(p1, dpi=180)
    plt.close(fig)

    # 图 2/3：完整圆周
    curve_info = ("Br: Setup1: Transient\nE70 s0 single slice (0 deg)"
                  "\nBt: Setup1: Transient\nE70 s0 single slice (0 deg)")
    fig, ax = plt.subplots(figsize=(12.2, 5.0))
    ax.plot(circle["distance_mm"], circle["br"], color="#e11d1d", lw=1.25, label="Br")
    ax.plot(circle["distance_mm"], circle["bt"], color="#00b400", lw=1.25, label="Bt")
    pgc.style_ax(ax, "E70 气隙圆周展开 Br(红) + Bt(绿) | s0 单片 | r=%.4f mm"
                 % circle["r_gap_mm"], "Br, Bt [T]", 300.0)
    ax.legend(loc="upper right", fontsize=8.5, framealpha=0.92,
              title="Curve Info\n" + curve_info, title_fontsize=7.5)
    p2 = os.path.join(outdir, "gap_circle_br_bt_" + CASE + ".png")
    fig.tight_layout()
    fig.savefig(p2, dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12.2, 5.0))
    ax.plot(circle["distance_mm"], circle["br"], color="#e11d1d", lw=1.25, label="Br")
    pgc.style_ax(ax, "E70 气隙圆周展开 Br | s0 单片 | r=%.4f mm" % circle["r_gap_mm"],
                 "Br [T]", 300.0)
    ax.legend(loc="upper right", fontsize=8.5, framealpha=0.92,
              title="Curve Info\nBr: Setup1: Transient\nE70 s0 single slice (0 deg)",
              title_fontsize=7.5)
    p3 = os.path.join(outdir, "gap_circle_br_" + CASE + ".png")
    fig.tight_layout()
    fig.savefig(p3, dpi=180)
    plt.close(fig)

    doc = dict(
        case=CASE, date=date, stage="E70",
        scope="s0 单片（0°）空载 401 点（非三片斜槽平均）",
        source_avg_csvdir=pg.symbolic_avg_dir(csv_dir),
        Bg_b_max_T=float(np.max(avg["bmag"])),
        Br_max_T=float(np.max(circle["br"])),
        Bt_max_T=float(np.max(circle["bt"])),
        h12_pct_avg=_h12_pct(avg["br"]),
        r_gap_mm=r_gap,
        circumference_mm=float(circle["circumference_mm"]),
        n_points_half_pole=len(avg["theta"]),
        n_points_full_circle=len(circle["theta_deg"]),
        images=dict(wave=rel_repo_path(p1), circle_br_bt=rel_repo_path(p2),
                    circle_br=rel_repo_path(p3), dpi=180),
        boundaries=[
            "Bg 用 |B| 弧峰，不得与 Br_max 混比",
            "单片局部 h=12 空间谐波不代表三片斜槽平均效果",
            "纯解析出图零新 AEDT；8 极对称延拓属构造恒等，非独立实测校验",
        ],
    )
    out_json = out_json or os.path.join(IPM_RESULTS, "gap_flux_report_%s_%s.json" % (CASE, date))
    with open(out_json, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("E70 3 图 dpi180 -> %s" % outdir)
    print("Bg=%.9f T Br_max=%.9f T Bt_max=%.9f T h12=%.4f%% 点数=%d"
          % (doc["Bg_b_max_T"], doc["Br_max_T"], doc["Bt_max_T"],
             doc["h12_pct_avg"], doc["n_points_full_circle"]))
    print("JSON -> %s" % rel_repo_path(out_json))
    return 0


def model_image(date: str) -> int:
    """ExportModelImageToFile 导出 M1_bpa_s0.aedt 的 2D 横截面建模图。"""
    outdir = os.path.join(FIG_DIR, date)
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, "e70_band_pm_align_geometry.png")
    script = os.path.join(pg.RUN_DIR, "e70_model_image.py")
    log = os.path.join(pg.RUN_DIR, "e70_model_image.log")
    src = (
        "# -*- coding: utf-8 -*-\n"
        "import traceback\n"
        'AEDT = r"%s"\n'
        'FIG = r"%s"\n'
        'LOG = r"%s"\n'
        "_lines = []\n"
        "def log(s):\n"
        "    _lines.append(str(s))\n"
        "    f = open(LOG, 'w')\n"
        "    f.write('\\n'.join(_lines))\n"
        "    f.close()\n"
        "try:\n"
        "    oProject = oDesktop.OpenProject(AEDT)\n"
        '    oDesign = oProject.SetActiveDesign("Motor_Design")\n'
        '    oEditor = oDesign.SetActiveEditor("3D Modeler")\n'
        "    oEditor.FitAll()\n"
        "    oEditor.ExportModelImageToFile(FIG, 1600, 1200, [])\n"
        '    log("EXPORTED_OK")\n'
        "except Exception:\n"
        '    log("EXPORT_FAIL " + repr(traceback.format_exc()))\n'
    ) % (AEDT_M1.replace("\\", "/"), png.replace("\\", "/"), log.replace("\\", "/"))
    with open(script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(src)
    rc = subprocess.call([spm_build.AEDT, "-RunScriptAndExit", script])
    ok = rc == 0 and os.path.isfile(png)
    print("model image rc=%d ok=%s -> %s" % (rc, ok, rel_repo_path(png)))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", default="2027-01-02")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--model-image", action="store_true")
    args = ap.parse_args(argv)
    rc = 0
    if args.plot:
        rc |= plot_gap(CSV_DIR, args.date)
    if args.model_image:
        rc |= model_image(args.date)
    if not args.plot and not args.model_image:
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
