#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mesh 剖分统计 + 判定 + 面板图（纯解析，零 AEDT；网格由已求解工程导出）。

网格数据来源（AEDT 2021.1 真机 API，docs/MAXWELL_INTERNALS.md §18）：
  已求解工程副本 → oDesign.GenerateMesh("Setup1")
  → oDesign.ExportMeshStats("Setup1", "Nominal", <txt>, 1) → Close
本脚本读取 ExportMeshStats 文本与 .aedt 文本（LengthOp 5 组），产出：
  * 证据 JSON（仓库相对路径）projects/results/ipm8p48s/mesh_report_<case>_<date>.json
  * 面板图 dpi180 projects/results/figures/<date>/mesh_<case>.png

判定（契约 §8.3 / §9.2，未改判据）：
  * 5 组 AssignLengthOp 必须 Enabled 且 MaxLength 一致
    （Mesh_Band 0.25 / Mesh_Stator 0.9 / Mesh_Rotor 1.2 / Mesh_PM 0.5 / Mesh_Airgap 0.15 mm）
  * Band MaxLength ≤ 0.25 mm
  * AirgapRing 径向层数 = --ring-thickness-mm / rms_edge ≥ 2.0
  * 六类对象（Band/Stator/Rotor/PM/AirgapRing/Coil）单元数均非 0
  * 质量指标 skewness / 节点数：2021.1 ExportMeshStats 不导出 → unavailable（不编数）
  * 网格线图像：可用（2027-01-02 更正，见 D:/ANSYS_Run/mesh_plot_run.py 实测）——
    FieldsReporter.CreateFieldPlot(Quantity='Mesh', PlotFolder='MeshPlots', FieldType='Fields',
    SolutionName='Setup1 : Transient', IntrinsicVar="Time='0.02s'", Real time mode=True,
    MeshSettings...) + ExportPlotImageToFile(png, 'MeshPlots', '<MeshName>')；
    本脚本仍只出统计面板图，网格线图由该流程另出（meshplot_*.png）。

用法：
    python mesh_report.py --case capsule_a_s0 \
        --stats D:/ANSYS_Run/meshstats_capsule_a_s0.txt \
        --aedt D:/ANSYS_Run/M3_e57ca_s0.aedt \
        --ring-thickness-mm 0.3375 --date 2027-01-02
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _HERE
RESULTS = os.path.join(ROOT, "projects", "results")
IPM_RESULTS = os.path.join(RESULTS, "ipm8p48s")
FIG_DIR = os.path.join(RESULTS, "figures")
RUN_DIR = "D:/ANSYS_Run"

EXPECTED_LENGTH_OPS = {
    "Mesh_Band": ("Band", 0.25),
    "Mesh_Stator": ("StatorOuter", 0.9),
    "Mesh_Rotor": ("RotorOuter", 1.2),
    "Mesh_PM": ("PM", 0.5),
    "Mesh_Airgap": ("AirgapRing", 0.15),
}
BAND_MAXLEN_MM = 0.25
AIRGAP_MIN_LAYERS = 2.0
MM_PER_SI = 1000.0

GROUPS = ("Region", "Stator", "Rotor", "PM", "Band", "AirgapRing", "Coil")


def rel_repo_path(p: str) -> str:
    """证据 JSON 只记仓库相对路径（POSIX）；RUN_DIR 下文件记 RUN_DIR/<basename>."""
    norm = os.path.abspath(p).replace("\\", "/")
    root = ROOT.replace("\\", "/")
    run = RUN_DIR.replace("\\", "/")
    if norm.startswith(root + "/"):
        return norm[len(root) + 1:]
    if norm.startswith(run + "/"):
        return "RUN_DIR/" + os.path.basename(norm)
    return norm


def group_of(name: str) -> str:
    if name == "Region":
        return "Region"
    if name == "StatorOuter":
        return "Stator"
    if name == "RotorOuter":
        return "Rotor"
    if name == "Band":
        return "Band"
    if name == "AirgapRing":
        return "AirgapRing"
    if re.fullmatch(r"PM_\d+", name):
        return "PM"
    if re.fullmatch(r"Coil_[TB]\d+", name):
        return "Coil"
    return "Other"


def parse_meshstats(txt_path: str) -> dict:
    """解析 ExportMeshStats 文本：总单元数 + 逐对象 8 列统计（SI→mm 换算）。"""
    with open(txt_path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    meta = {"project": "", "design": "", "setup": ""}
    total = None
    rows: list[dict] = []
    for raw in lines:
        s = raw.strip()
        m = re.match(r"Project:\s+(.+)$", s)
        if m:
            meta["project"] = m.group(1).strip()
            continue
        m = re.match(r"Design:\s+(.+)$", s)
        if m:
            meta["design"] = m.group(1).strip()
            continue
        m = re.match(r"Solution setup:\s+(.+)$", s)
        if m:
            meta["setup"] = m.group(1).strip()
            continue
        m = re.match(r"Total number of mesh elements:\s+(\d+)", s)
        if m:
            total = int(m.group(1))
            continue
        if "|" not in s:
            continue
        parts = [p.strip() for p in s.split("|")]
        if len(parts) < 9:
            continue
        try:
            nums = [float(x) for x in parts[1:9]]
        except ValueError:
            continue
        rows.append(dict(
            object=parts[0],
            group=group_of(parts[0]),
            num_elements=int(nums[0]),
            min_edge_mm=round(nums[1] * MM_PER_SI, 6),
            max_edge_mm=round(nums[2] * MM_PER_SI, 6),
            rms_edge_mm=round(nums[3] * MM_PER_SI, 6),
            mean_elem_area_mm2=round(nums[6] * MM_PER_SI ** 2, 10),
        ))
    return dict(meta=meta, total_elements=total, per_object=rows)


def parse_length_ops(aedt_path: str) -> dict:
    """从 .aedt 文本块读 5 组 LengthBased 的 Enabled / MaxLength。"""
    with open(aedt_path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    found: list[tuple[str, str]] = []
    for m in re.finditer(r"Type='LengthBased'", text):
        window = text[m.start(): m.start() + 500]
        en = re.search(r"Enabled=(true|false)", window, re.IGNORECASE)
        mx = re.search(r"MaxLength='([0-9.]+mm)'", window)
        if en and mx:
            found.append((en.group(1), mx.group(1)))
    out: dict = {}
    names = list(EXPECTED_LENGTH_OPS)
    for idx, (enabled, maxlen) in enumerate(found[: len(names)]):
        name = names[idx]
        out[name] = dict(
            enabled=enabled.lower() == "true",
            max_length_mm=float(maxlen.replace("mm", "")),
            expected_max_length_mm=EXPECTED_LENGTH_OPS[name][1],
            objects=EXPECTED_LENGTH_OPS[name][0],
        )
    return out


def group_summary(rows: list[dict]) -> dict:
    out: dict = {}
    for g in GROUPS:
        sub = [r for r in rows if r["group"] == g]
        if not sub:
            out[g] = None
            continue
        n_el = sum(r["num_elements"] for r in sub)
        rms_w = sum(r["rms_edge_mm"] * r["num_elements"] for r in sub) / max(n_el, 1)
        out[g] = dict(
            n_objects=len(sub),
            num_elements=n_el,
            num_elements_pct=round(100.0 * n_el / max(sum(r["num_elements"] for r in rows), 1), 2),
            rms_edge_weighted_mm=round(rms_w, 6),
            max_edge_mm=round(max(r["max_edge_mm"] for r in sub), 6),
            min_edge_mm=round(min(r["min_edge_mm"] for r in sub), 6),
        )
    return out


def judge(stats: dict, ops: dict, ring_thickness_mm: float) -> dict:
    checks: list[dict] = []
    # 1) 5 组 LengthOp
    all_ok = True
    for name, (_, exp) in EXPECTED_LENGTH_OPS.items():
        o = ops.get(name)
        if not o:
            checks.append(dict(name="LengthOp %s 存在且一致" % name, status="FAIL",
                               value="missing", limit=exp))
            all_ok = False
            continue
        ok = o["enabled"] and abs(o["max_length_mm"] - exp) < 1e-9
        checks.append(dict(name="LengthOp %s Enabled+MaxLength" % name,
                           status="PASS" if ok else "FAIL",
                           value=o["max_length_mm"], limit=exp,
                           enabled=o["enabled"]))
        all_ok = all_ok and ok
    # 2) Band ≤ 0.25
    band_ml = ops.get("Mesh_Band", {}).get("max_length_mm", 999.0)
    checks.append(dict(name="Band MaxLength ≤ 0.25 mm", status="PASS" if band_ml <= BAND_MAXLEN_MM else "FAIL",
                       value=band_ml, limit=BAND_MAXLEN_MM))
    # 3) 六类对象单元数非 0
    gs = group_summary(stats["per_object"])
    for g in ("Band", "Stator", "Rotor", "PM", "AirgapRing", "Coil"):
        v = gs.get(g, {}).get("num_elements", 0) if gs.get(g) else 0
        checks.append(dict(name="%s 单元数 > 0" % g, status="PASS" if v > 0 else "FAIL",
                           value=v))
    # 4) 气隙环层数
    ag = gs.get("AirgapRing")
    rms = ag["rms_edge_weighted_mm"] if ag else None
    layers = ring_thickness_mm / rms if rms else None
    checks.append(dict(name="AirgapRing 径向层数 ≥ 2.0",
                       status="PASS" if (layers is not None and layers >= AIRGAP_MIN_LAYERS) else "FAIL",
                       value=round(layers, 4) if layers is not None else None,
                       ring_thickness_mm=ring_thickness_mm,
                       rms_edge_mm=rms, limit=AIRGAP_MIN_LAYERS,
                       assumption="rms_edge 作径向层厚代理（指导书 §3.4 口径）；周向拉长使其偏低"))
    # 5) 不可得项（不编数）
    checks.append(dict(name="质量指标 skewness/aspect/orthogonal", status="unavailable",
                       reason="2021.1 ExportMeshStats 只导 8 列单元统计，dir(oDesign) 无质量 getter（§18.3）"))
    checks.append(dict(name="节点数", status="unavailable",
                       reason="ExportMeshStats 不导出节点数；2021.1 无可读节点统计 API（§18.3）"))
    checks.append(dict(name="网格线渲染图（本脚本不出；另脚本 CreateFieldPlot(Mesh)+ExportPlotImageToFile 出）",
                       status="unavailable",
                       reason="本脚本仅解析 ExportMeshStats 出统计面板图；网格线图由 FieldsReporter.CreateFieldPlot"
                              "(Quantity='Mesh', PlotFolder='MeshPlots', MeshSettings…) + ExportPlotImageToFile 另出"
                              "（meshplot_*.png，AEDT 21.1 实测）"))
    overall = all(c["status"] in ("PASS", "unavailable") for c in checks) and all_ok
    return dict(checks=checks, overall_pass=overall)


def make_figure(stats: dict, ops: dict, verd: dict, out_png: str, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    gs = group_summary(stats["per_object"])
    groups = [g for g in GROUPS if gs.get(g)]
    counts = [gs[g]["num_elements"] for g in groups]
    rms = [gs[g]["rms_edge_weighted_mm"] for g in groups]
    lim_map = {"Band": 0.25, "Stator": 0.9, "Rotor": 1.2, "PM": 0.5, "AirgapRing": 0.15}

    fig = plt.figure(figsize=(13.5, 8.6))
    gsp = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.05], hspace=0.42, wspace=0.28)

    ax1 = fig.add_subplot(gsp[0, :])
    bars = ax1.bar(groups, counts, color="#3b6fb6")
    for b, v in zip(bars, counts):
        ax1.text(b.get_x() + b.get_width() / 2, v, "{:,}".format(v), ha="center", va="bottom", fontsize=9)
    ax1.set_ylabel("单元数 [—]")
    ax1.set_title("各对象组单元数分布（总单元数 = %s）" % "{:,}".format(stats["total_elements"] or sum(counts)))
    ax1.grid(axis="y", alpha=0.25, lw=0.5)

    ax2 = fig.add_subplot(gsp[1, 0])
    ax2.bar(groups, rms, color="#e08a2e")
    for g, v in zip(groups, rms):
        ax2.text(list(groups).index(g), v, "%.4f" % v, ha="center", va="bottom", fontsize=7.5)
    for g in groups:
        if g in lim_map:
            ax2.hlines(lim_map[g], list(groups).index(g) - 0.4, list(groups).index(g) + 0.4,
                       colors="crimson", linestyles="dashed", lw=1.0)
    ax2.set_yscale("log")
    ax2.set_ylabel("RMS 边长 [mm]（对数）")
    ax2.set_title("逐类 RMS 边长 vs LengthOp MaxLength（红虚线）")
    ax2.grid(axis="y", alpha=0.25, lw=0.5)
    ax2.tick_params(axis="x", labelsize=8)

    ax3 = fig.add_subplot(gsp[1, 1])
    ax3.axis("off")
    ag = gs.get("AirgapRing") or {}
    agg = [c for c in verd["checks"] if c["name"].startswith("AirgapRing 径向层数")][0]
    lines = [
        "网格统计（%s）" % stats["meta"].get("project", ""),
        "总单元数: %s" % ("{:,}".format(stats["total_elements"]) if stats["total_elements"] else "n/a"),
        "对象数: %d（PM×8, Coil×96）" % len(stats["per_object"]),
        "",
        "LengthOp（mm）: Band %.2f / Stator %.2f / Rotor %.2f / PM %.2f / Airgap %.2f"
        % (ops.get("Mesh_Band", {}).get("max_length_mm", float("nan")),
           ops.get("Mesh_Stator", {}).get("max_length_mm", float("nan")),
           ops.get("Mesh_Rotor", {}).get("max_length_mm", float("nan")),
           ops.get("Mesh_PM", {}).get("max_length_mm", float("nan")),
           ops.get("Mesh_Airgap", {}).get("max_length_mm", float("nan"))),
        "AirgapRing: rms_edge %.4f mm, 环厚 %.4f mm, 层数 %.2f (≥2.0)"
        % (ag.get("rms_edge_weighted_mm", float("nan")), agg["ring_thickness_mm"],
           agg["value"] if agg["value"] is not None else float("nan")),
        "Band: max_edge %.3f mm (Band 域被气隙网格重填)" % (gs.get("Band", {}).get("max_edge_mm", float("nan"))),
        "",
        "判定: %s" % ("PASS" if verd["overall_pass"] else "FAIL"),
        "skewness / 节点数: unavailable（ExportMeshStats 不导出）",
        "网格线图: 见 meshplot_*.png（CreateFieldPlot(Mesh)+ExportPlotImageToFile）",
    ]
    ax3.text(0.0, 1.0, "\n".join(lines), va="top", ha="left", fontsize=9.0)

    fig.suptitle(title, fontsize=12)
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    fig.savefig(out_png, dpi=180, bbox_inches="tight")
    plt.close(fig)


def build_report(case: str, stats_txt: str, aedt: str, ring_thickness_mm: float,
                 date: str, title: str) -> dict:
    st = parse_meshstats(stats_txt)
    ops = parse_length_ops(aedt)
    verd = judge(st, ops, ring_thickness_mm)
    png = os.path.join(FIG_DIR, date, "mesh_%s.png" % case)
    make_figure(st, ops, verd, png, title)
    return dict(
        case=case, date=date, stage="周检目标④ 网格剖分（真机 ExportMeshStats 统计 + 判定 + 面板图）",
        source=dict(stats_txt=rel_repo_path(stats_txt), aedt=rel_repo_path(aedt),
                    generator="AEDT 2021.1 oDesign.GenerateMesh + ExportMeshStats（docs/MAXWELL_INTERNALS.md §18）"),
        mesh=dict(total_elements=st["total_elements"], n_objects=len(st["per_object"]),
                  groups=group_summary(st["per_object"]), per_object=st["per_object"]),
        length_ops=ops,
        airgap_layers=dict(ring_thickness_mm=ring_thickness_mm,
                           rms_edge_mm=(group_summary(st["per_object"]).get("AirgapRing") or {}).get("rms_edge_weighted_mm"),
                           layers=[c["value"] for c in verd["checks"] if c["name"].startswith("AirgapRing 径向层数")][0]),
        checks=verd["checks"], verdict="PASS" if verd["overall_pass"] else "FAIL",
        figure=rel_repo_path(png), figure_dpi=180,
        boundaries=[
            "网格由已求解工程副本跑 GenerateMesh + ExportMeshStats 得到，不重解（零 Solve）",
            "ExportMeshStats 只导 8 列单元统计：无 skewness/aspect 质量指标、无节点数（§18.3）",
            "网格线图另出：FieldsReporter.CreateFieldPlot(Quantity='Mesh', PlotFolder='MeshPlots', FieldType='Fields', "
            "SolutionName='Setup1 : Transient', IntrinsicVar=\"Time='0.02s'\", 'Real time mode:=True, MeshSettings…) + "
            "ExportPlotImageToFile(png, 'MeshPlots', <MeshName>) 实测导出；本图为统计面板图，非网格线渲染（2027-01-02 更正）",
            "统计长度按 SI(m) 读 ×1000→mm（§18.4 assumption=待验证，Band rms≈气隙厚交叉验证）",
            "判据全引用既有契约 §8.3/§9.2 未改；AirgapRing 厚度随 Band 对齐口径变（0.3375→0.655，E70），不拿旧值判新 mesh",
        ],
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="mesh 剖分统计+判定+面板图（纯解析）")
    ap.add_argument("--case", required=True)
    ap.add_argument("--stats", required=True, help="ExportMeshStats 文本路径")
    ap.add_argument("--aedt", required=True, help=".aedt 路径（读 LengthOp）")
    ap.add_argument("--ring-thickness-mm", type=float, required=True,
                    help="该设计点 AirgapRing 径向厚度 mm（E57 capsuleA 0.3375；E70 band-v2 0.655）")
    ap.add_argument("--date", default="2027-01-02")
    ap.add_argument("--title", default="")
    ap.add_argument("--json", default="")
    args = ap.parse_args(argv)
    title = args.title or ("%s 网格剖分统计（%s）" % (args.case, args.date))
    rep = build_report(args.case, args.stats, args.aedt, args.ring_thickness_mm, args.date, title)
    out = args.json or os.path.join(IPM_RESULTS, "mesh_report_%s_%s.json" % (args.case, args.date))
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("case=%s total=%s verdict=%s layers=%s" % (
        args.case, rep["mesh"]["total_elements"], rep["verdict"], rep["airgap_layers"]["layers"]))
    print("figure ->", rep["figure"])
    print("json   ->", rel_repo_path(out))
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
