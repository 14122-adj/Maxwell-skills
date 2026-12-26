#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E59 I2 401 点空载曲线图（dpi180 带单位）与建模图（ExportModelImageToFile）。

--plot        纯解析读 3 片平均 CSV，出 401 点转矩/磁链/感应电压双面板图
--model-image 打开已建 M1 .aedt，ExportModelImageToFile 导出 2D 横截面建模图
               （不求解、不整屏截图；调用前须确认无 ansysedt 进程）
证据 JSON 只记仓库相对路径。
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
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ingest_fea as ing  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import spm_build  # noqa: E402

RUN_DIR = spm_build.RUN_DIR
CASE = "i2_integer_t15a083c7_skew075"
AVG_DIR = RUN_DIR + "/csv_spm_m2_" + CASE + "_avg"
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-26")
JSON_PATH = os.path.join(_HERE, "projects", "results", "ipm8p48s",
                         "i2_integer_noload_plot_2026-12-26.json")


def _read_two_col(path: str):
    with open(path, encoding="utf-8-sig") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]
    hdr = lines[0]
    xs, ys = [], []
    for ln in lines[1:]:
        p = ln.replace(",", " ").split()
        if len(p) < 2:
            continue
        try:
            xs.append(float(p[0]))
            ys.append(float(p[1]))
        except ValueError:
            continue
    return hdr, np.array(xs), np.array(ys)


def plot() -> int:
    os.makedirs(FIG_DIR, exist_ok=True)
    tq_h, t, tq_raw = _read_two_col(os.path.join(AVG_DIR, "tq_noload.csv"))
    umap = ing._units_by_column(os.path.join(AVG_DIR, "tq_noload.csv"))
    scale = chk.torque_scale(next(iter(umap.values()), ""))
    tq = tq_raw * scale
    fa_h, tf, lam_a = _read_two_col(os.path.join(AVG_DIR, "flux_a.csv"))
    _, _, lam_b = _read_two_col(os.path.join(AVG_DIR, "flux_b.csv"))
    _, _, lam_c = _read_two_col(os.path.join(AVG_DIR, "flux_c.csv"))
    # -dλ/dt：λ [Wb]，t [ms] ⇒ V = -dλ/dt[s] = -1000·dλ/dt[ms]
    dt = float(tf[1] - tf[0]) * 1e-3
    e_a = -np.gradient(lam_a, dt)
    e_b = -np.gradient(lam_b, dt)
    e_c = -np.gradient(lam_c, dt)
    pp = float(np.max(tq) - np.min(tq))
    rms_e = float(np.sqrt(np.mean(e_a ** 2)))

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 1, figsize=(12.5, 8.8))
    ax = axes[0]
    ax.plot(t, tq, color="#dc2626", lw=1.4, label="空载齿槽转矩（3片平均）")
    ax.set_xlabel("Time [ms]")
    ax.set_ylabel("Torque [N·m]")
    ax.set_title("E59 I2 全整直径 + Hs1=1 mm — 空载 401 点（3片斜槽 0.75 逐点平均）\n"
                 "齿槽峰峰 = %.6f N·m（判据 ≤1.25 N·m）" % pp)
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(loc="upper right", fontsize=9)

    ax2 = axes[1]
    ax2.plot(tf, lam_a, color="#dc2626", lw=1.3, label="λ_A [Wb]")
    ax2.plot(tf, lam_b, color="#2563eb", lw=0.9, alpha=0.8, label="λ_B [Wb]")
    ax2.plot(tf, lam_c, color="#059669", lw=0.9, alpha=0.8, label="λ_C [Wb]")
    ax2.set_xlabel("Time [ms]")
    ax2.set_ylabel("Flux linkage [Wb]", color="#111827")
    ax2.set_title("三相磁链与感应电压 −dλ/dt（e_A RMS = %.4f V，判据 118–145 V）" % rms_e)
    ax2.grid(alpha=0.25, lw=0.5)
    ax2.legend(loc="upper left", fontsize=9)
    ax3 = ax2.twinx()
    ax3.plot(tf, e_a, color="#7c3aed", lw=1.1, alpha=0.85, label="e_A = −dλ_A/dt [V]")
    ax3.set_ylabel("Induced voltage [V]", color="#7c3aed")
    ax3.legend(loc="upper right", fontsize=9)
    fig.tight_layout()
    png = os.path.join(FIG_DIR, "i2_integer_noload_401pt.png")
    fig.savefig(png, dpi=180)
    plt.close(fig)
    out = dict(case=CASE, date="2026-12-26", dpi=180,
               csv_rows=dict(tq_noload=len(t), flux_a=len(tf)),
               torque_unit_header=tq_h, flux_unit_header=fa_h,
               torque_scale=scale, cogging_pp_Nm=round(pp, 6),
               emf_a_rms_V=round(rms_e, 4),
               figure="projects/results/figures/2026-12-26/i2_integer_noload_401pt.png",
               source_csvdir="RUN_DIR/csv_spm_m2_" + CASE + "_avg")
    with open(JSON_PATH, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("PNG -> %s" % png)
    print("JSON -> %s" % JSON_PATH)
    return 0


def model_image() -> int:
    aedt = "%s/SPM_8p48s_M1_%s_s1.aedt" % (RUN_DIR, CASE)
    png = os.path.join(FIG_DIR, "i2_integer_geometry.png")
    if not os.path.isfile(aedt):
        raise SystemExit("缺建模工程：%s" % aedt)
    os.makedirs(FIG_DIR, exist_ok=True)
    script = "%s/i2_integer_export_model_image.py" % RUN_DIR
    log_path = "%s/i2_integer_export_model_image.log" % RUN_DIR
    fig_posix = png.replace("\\", "/")
    aedt_posix = aedt.replace("\\", "/")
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
    ) % (aedt_posix, fig_posix, log_path)
    with open(script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(src)
    rc = subprocess.call([spm_build.AEDT, "-RunScriptAndExit", script])
    ok = rc == 0 and os.path.isfile(png)
    print("model image rc=%d ok=%s -> %s" % (rc, ok, png))
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            print("\n".join(fh.read().splitlines()[-6:]))
    except OSError:
        pass
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--model-image", action="store_true")
    args = ap.parse_args(argv)
    if args.plot:
        return plot()
    if args.model_image:
        return model_image()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
