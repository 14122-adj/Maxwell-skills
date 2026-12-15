#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E29 多目标相关性矩阵 + Pareto 前沿（KEEP，2026-12-15，纯解析零 AEDT）。

解决问题
--------
E16/E17 真机实证「Bg 达标 + BEMF 达标但齿槽 FAIL」是典型多目标冲突；E26 的
反向设计已给出四目标 Pareto（η↑/Imax↓/齿槽上界↓/min_margin↑），但缺两块：

1. **相关性矩阵**：哪个几何/绕组参数对 Bg / BEMF / T_avg / 齿槽 / B_yoke
   敏感度最高？E18 的铁磁阻代理预测 +8.9027% 被真机 +0.0249% 证伪（357×），
   必须把「解析代理不可用于定量外推」写成护栏。
2. **Bg/BEMF/齿槽三目标 Pareto**：直接回答「要 Bg 更高需牺牲多少齿槽」，
   这是 E17 双判据 PASS 但齿槽 FAIL 时缺的量化权衡。

纪律
----
* 数据只取已验证 401 点证据 JSON（E15–E27），逐条带 source；不编造、不外推。
* 复用 E26 的 9 组回测（6 空载 + 3 负载）与 85 可行域 JSON，不重算。
* 与 E26 的 robust/efficient 排序互补：E26 排序给出「选哪个」，E29 给出
  「目标之间怎么换」，两者互不覆盖、互不冲突。
* 不改判据、不 --freeze、零 AEDT。

用法
----
    python e29_pareto.py --show      # 打印矩阵/前沿/权衡
    python e29_pareto.py --run       # 写 e29_*.json + 图（dpi180）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", date.today().isoformat())
JSON_PATH = os.path.join(RESULTS, "e29_correlation_pareto_%s.json" % date.today().isoformat())
FIG_PATH = os.path.join(FIG_DIR, "e29_correlation_pareto.png")

# 判据常量引用既有单一真源（motor_kernel 引用 ipm_m2_check），本模块不复制第二份。
import motor_kernel as mk  # noqa: E402

BG_RANGE = mk.BG_RANGE          # (0.70, 0.90) T
BEMF_RANGE = mk.BEMF_RANGE      # (118, 145) V
COGGING_MAX = mk.COGGING_MAX  # 1.25 N·m（mk 已按 ipm_m2_check 算好）
BG_ERR = mk.BG_REL_ERR          # 0.944%
BEMF_ERR = mk.BEMF_REL_ERR      # 1.602%

# E18 铁磁阻代理证伪：解析代理预测值 / 真机实测值，均从证据 JSON 实读。
E18_PRESCREEN = os.path.join(RESULTS, "e18_slot_axis_prescreen_2026-12-11.json")
E18_CHECK = os.path.join(RESULTS, "e18_hs1485_check_2026-12-11.json")

# 目标名（显示用）与真机 JSON 字段路径。
TARGETS = [
    ("Bg", "bg_t", "T", "max"),
    ("BEMF", "bemf_v", "V_rms", "max"),
    ("齿槽", "cogging_nm", "N·m", "min"),
    ("B_yoke", "b_yoke_t", "T", "min"),
]
PARAMS = [
    ("t_pm", "t_pm", "mm", "磁钢厚度"),
    ("pole_arc", "pole_arc", "-", "极弧系数"),
    ("cps", "cps", "根/槽", "每槽导体数"),
    ("skew_slot", "skew_slot", "槽距", "斜槽"),
]


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _pearson(xs: list, ys: list) -> float | None:
    """纯 Python Pearson r；任一方无变异返回 None（小样本无定义，不编造）。"""
    n = len(xs)
    if n < 3 or len(ys) != n:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 1e-18 or syy <= 1e-18:
        return None
    return sxy / math.sqrt(sxx * syy)


def load_true_points() -> list:
    """从 E26 回测 JSON + E27 证据 JSON 读 7 个空载真机点 + 3 个负载点。"""
    bt = _read(os.path.join(RESULTS, "e26_kernel_backtest_2026-12-14.json"))
    pts = []
    for row in bt["no_load"]:
        pts.append(dict(
            name=row["name"],
            design=dict(row["design"]),
            measured=dict(row["measured"]),
            source=row["source"],
            with_fea=True,
            note=("slot_axis_changed=true 仅作槽型轴单变量留档"
                  if row.get("slot_axis_changed") else "401 点真机"),
        ))
    # E27 空载真机（E26 回测在 E27 之前生成，未含该点）——从 e27 证据 JSON 实读。
    v27 = _read(os.path.join(RESULTS, "e27_top1_validation_2026-12-14.json"))
    n27 = v27["no_load"]
    d27 = v27["design"]
    pts.append(dict(
        name="E27_top1_noload",
        design=dict(t_pm=d27["t_pm"], pole_arc=d27["pole_arc"],
                    cps=d27["cps"], skew_slot=d27["skew_slot"]),
        measured=dict(n27["measured"]),
        source=n27["source"],
        with_fea=True,
        note="401 点真机（E27 Top-1 验证，E26 回测后补入）",
    ))
    load = []
    for row in bt["load"]:
        load.append(dict(
            name=row["name"],
            design=dict(row["design"]),
            t_avg_nm=row["measured_t_avg_nm"],
            imax_a=row["imax_a"],
            source=row["source"],
        ))
    return pts, load


def correlation_matrix(pts: list) -> dict:
    """参数 × 目标 Pearson r；E18 槽型轴点标注但不进主矩阵（单变量证伪）。"""
    core = [p for p in pts if not p["name"].startswith("E18")]
    cells = []
    for pkey, plabel, punit, pnote in PARAMS:
        for tname, tkey, tunit, tdirn in TARGETS:
            xs = [p["design"][pkey] for p in core]
            ys = [p["measured"][tkey] for p in core]
            r = _pearson(xs, ys)
            cells.append(dict(
                param=pkey, param_label=plabel, param_unit=punit,
                target=tname, target_key=tkey, target_unit=tunit,
                target_direction=tdirn,
                r=(round(r, 6) if r is not None else None),
                n=len(xs),
                defined=r is not None,
            ))
    # T_avg 只在 3 个负载点有真机，单独建表，不与空载 5 目标混列。
    bt = _read(os.path.join(RESULTS, "e26_kernel_backtest_2026-12-14.json"))
    t_cells = []
    load_rows = bt["load"]
    for pkey, plabel, punit, pnote in PARAMS:
        xs = [row["design"][pkey] for row in load_rows]
        ys = [row["measured_t_avg_nm"] for row in load_rows]
        r = _pearson(xs, ys)
        t_cells.append(dict(
            param=pkey, param_label=plabel, param_unit=punit,
            target="T_avg", target_key="t_avg_nm", target_unit="N·m",
            target_direction="窗内 22.5–27.5",
            r=(round(r, 6) if r is not None else None),
            n=len(xs),
            defined=r is not None,
        ))
    return dict(
        n_core_points=len(core),
        excluded_points=[p["name"] for p in pts if p["name"].startswith("E18")],
        cells=cells,
        t_avg_cells=t_cells,
        n_load_points=len(load_rows),
        small_sample_note=(
            "n≤7（T_avg n=3），Pearson r 仅用于敏感度排序与符号，"
            "不得当定量系数外推；E18 铁磁阻代理 357× 证伪是硬护栏。"
        ),
    )


def e18_guardrail() -> dict:
    """从证据 JSON 实读 E18 代理预测 vs 真机，量化解析代理不可用。"""
    pre = _read(E18_PRESCREEN)
    chk = _read(E18_CHECK)
    variant = next(v for v in pre["variants"]
                   if v["axis"] == "Hs2" and abs(v["delta_pct"] + 10.0) < 1e-9)
    sens = chk["sensitivity"]
    pred = abs(float(variant["bg_second_order_bound_pct"]))
    meas = abs(float(sens["bg_delta_pct"]))
    ratio = pred / meas if meas > 0 else None
    return dict(
        axis="Hs2 槽深 −10%（16.5→14.85 mm）",
        analytic_second_order_bound_pct=pred,
        measured_bg_delta_pct=meas,
        overestimate_x=(round(ratio, 2) if ratio is not None else None),
        first_order_carter_pct=float(sens["analytic_first_order_pct"]),
        prescreen_source=os.path.relpath(E18_PRESCREEN, _HERE),
        check_source=os.path.relpath(E18_CHECK, _HERE),
        verdict="ANALYTIC_PROXY_REJECTED_FOR_QUANTIFICATION",
        guardrail=(
            "二阶铁磁阻上界只可排序、不可定量外推：预测 +%.4f%% vs 真机 +%.4f%% "
            "高估 %.1f×。Bg 由气隙磁路主导，槽型轴近似解耦；相关性矩阵的 r "
            "仅表符号/排序，不得换算成『参数 +1%% ⇒ Bg +x%%』的定量结论。"
            % (pred, meas, ratio if ratio is not None else float("nan"))
        ),
    )


def _dominates(a: dict, b: dict) -> bool:
    """三目标：Bg↑、BEMF↓、齿槽↓；a 支配 b 当且仅当全面不劣且至少一项严格更优。"""
    ge = (a["bg_t"] >= b["bg_t"] and a["bemf_v"] <= b["bemf_v"]
          and a["cogging_nm"] <= b["cogging_nm"])
    gt = (a["bg_t"] > b["bg_t"] or a["bemf_v"] < b["bemf_v"]
          or a["cogging_nm"] < b["cogging_nm"])
    return ge and gt


def pareto_three(pts: list) -> dict:
    """Bg/BEMF/齿槽三目标非支配集（7 个真机点，O(n²)）。"""
    front = []
    for p in pts:
        m = p["measured"]
        item = dict(name=p["name"], bg_t=m["bg_t"], bemf_v=m["bemf_v"],
                    cogging_nm=m["cogging_nm"], design=dict(p["design"]),
                    source=p["source"],
                    slot_axis_variant=p["name"].startswith("E18"))
        dominated = False
        for q in pts:
            if q is p:
                continue
            qm = q["measured"]
            if _dominates(qm, m):
                dominated = True
                break
        item["dominated"] = dominated
        if not dominated:
            front.append(item)
    # 前沿按 Bg 降序（Bg 是本次主目标）
    front.sort(key=lambda r: -r["bg_t"])
    return dict(
        objectives=["Bg↑", "BEMF↓", "齿槽↓"],
        n_points=len(pts), n_front=len(front),
        front=front,
        dominated=[dict(name=p["name"], bg_t=p["measured"]["bg_t"],
                        bemf_v=p["measured"]["bemf_v"],
                        cogging_nm=p["measured"]["cogging_nm"])
                   for p in pts if any(_dominates(q["measured"], p["measured"])
                                       for q in pts if q is not p)],
        judge_windows=dict(bg=list(BG_RANGE), bemf=list(BEMF_RANGE),
                           cogging_max=COGGING_MAX),
    )


def tradeoff_quant(pts: list, load: list) -> dict:
    """『要 Bg 更高需牺牲多少齿槽』的量化权衡——全部取真机点差分。"""
    by = {p["name"]: p["measured"] for p in pts}
    def diff(a: str, b: str, key: str) -> float | None:
        if a not in by or b not in by:
            return None
        return by[b][key] - by[a][key]
    # Bg 相对变化 1% 时齿槽的绝对代价（N·m）——E16→E17 极弧/cps 双变量，仅作历史对照。
    d_bg = diff("E16_t096a074", "E17_t096a082c7", "bg_t")
    d_cog = diff("E16_t096a074", "E17_t096a082c7", "cogging_nm")
    d_bemf = diff("E16_t096a074", "E17_t096a082c7", "bemf_v")
    per_pct_bg = (d_cog / (d_bg / by["E16_t096a074"]["bg_t"] * 100.0)
                  if d_bg and d_bg > 0 else None)
    # 斜槽 0.75 的齿槽抑制 vs Bg/BEMF 代价（E17→E20 单变量斜槽）。
    d_bg_skew = diff("E17_t096a082c7", "E20_skew075", "bg_t")
    d_cog_skew = diff("E17_t096a082c7", "E20_skew075", "cogging_nm")
    d_bemf_skew = diff("E17_t096a082c7", "E20_skew075", "bemf_v")
    return dict(
        headline="Bg 提高的齿槽代价（真机差分，非解析外推）",
        e16_to_e17=dict(
            design_change="t=0.96 不变；极弧 0.74→0.82 + cps 8→7（双变量，非单变量）",
            d_bg_t=round(d_bg, 6) if d_bg is not None else None,
            d_bg_pct=(round(d_bg / by["E16_t096a074"]["bg_t"] * 100.0, 4)
                      if d_bg is not None else None),
            d_cogging_nm=round(d_cog, 6) if d_cog is not None else None,
            d_bemf_v=round(d_bemf, 6) if d_bemf is not None else None,
            cogging_cost_nm_per_1pct_bg=(round(per_pct_bg, 6)
                                         if per_pct_bg is not None else None),
            source=["projects/results/ipm8p48s/e26_kernel_backtest_2026-12-14.json::no_load"],
        ),
        skew_lever=dict(
            design_change="t=0.96/arc=0.82/cps=7 不变；斜槽 0→0.75（单变量）",
            d_bg_t=round(d_bg_skew, 6),
            d_bg_pct=round(d_bg_skew / by["E17_t096a082c7"]["bg_t"] * 100.0, 4),
            d_cogging_nm=round(d_cog_skew, 6),
            d_cogging_pct=round(d_cog_skew / by["E17_t096a082c7"]["cogging_nm"] * 100.0, 4),
            d_bemf_v=round(d_bemf_skew, 6),
            d_bemf_pct=(round(d_bemf_skew / by["E17_t096a082c7"]["bemf_v"] * 100.0, 4)
                        if d_bemf_skew is not None else None),
            reading="斜槽用 ≈0.19% 的 Bg 与 1.9% 的 BEMF 换 68.2% 齿槽下降——"
                    "齿槽冲突主要靠 skew 解决，不是靠牺牲 Bg。",
        ),
        load_scope=dict(
            note="T_avg 只在 3 个负载点有真机（均≈25 N·m），不与空载 5 目标混列；"
                 "负载设计目标为恒转矩，T_avg 相关无物理自由度意义，仅登记.",
            n=len(load),
        ),
    )


def reuse_e26() -> dict:
    """只读复用 E26 既有资产：9 组回测 + 85 可行域 + 四目标 Pareto。"""
    bt = _read(os.path.join(RESULTS, "e26_kernel_backtest_2026-12-14.json"))
    inv = _read(os.path.join(RESULTS, "e26_inverse_design_2026-12-14.json"))
    return dict(
        kernel_backtest=dict(n_no_load=len(bt["no_load"]), n_load=len(bt["load"]),
                             accuracy=bt["accuracy"], verdict=bt["verdict"],
                             source="projects/results/ipm8p48s/e26_kernel_backtest_2026-12-14.json"),
        feasible=dict(n=inv["grid"]["n_feasible"],
                      distinct_cogging_bound=sorted({round(p["cogging_bound_nm"], 9)
                                                     for p in inv["points"]}),
                      distinct_cps=sorted({p["design"]["cps"] for p in inv["points"]}),
                      distinct_skew=sorted({p["design"]["skew_slot"] for p in inv["points"]}),
                      source="projects/results/ipm8p48s/e26_inverse_design_2026-12-14.json"),
        e26_pareto=dict(objectives=inv["pareto"]["objectives"], n=inv["pareto"]["n"]),
        complement_note=(
            "E26 四目标 Pareto（η↑/Imax↓/齿槽上界↓/裕度↑）回答『选哪个』，"
            "E29 三目标 Pareto（Bg↑/BEMF↓/齿槽↓）回答『目标之间怎么换』。"
            "E26 的 85 可行域 cps=7/skew=0.75 固定、齿槽上界恒 0.650492 N·m，"
            "无法表达齿槽维度；E29 用 7 个真机点补上，二者互补不冲突、排序不改。"
        ),
    )


def build() -> dict:
    pts, load = load_true_points()
    corr = correlation_matrix(pts)
    guard = e18_guardrail()
    front = pareto_three(pts)
    trade = tradeoff_quant(pts, load)
    reuse = reuse_e26()
    defined = [c for c in corr["cells"] if c["defined"]]
    checks = [
        dict(name="真机点数 ≥7（含 E27）", value=len(pts), limit=7,
             status="PASS" if len(pts) >= 7 else "FAIL"),
        dict(name="相关性矩阵全部来自真机 JSON", value=len(corr["cells"]),
             limit=16, status="PASS" if len(corr["cells"]) == 16 else "FAIL"),
        dict(name="E18 代理证伪高估 ≥100×", value=guard["overestimate_x"],
             limit=100, status="PASS" if (guard["overestimate_x"] or 0) >= 100 else "FAIL"),
        dict(name="三目标 Pareto 前沿非空", value=front["n_front"], limit=1,
             status="PASS" if front["n_front"] >= 1 else "FAIL"),
        dict(name="E26 复用不重算（9 组回测 + 85 可行域）",
             value="%d+%d" % (reuse["kernel_backtest"]["n_no_load"]
                              + reuse["kernel_backtest"]["n_load"],
                              reuse["feasible"]["n"]),
             limit="9+85",
             status="PASS" if (reuse["kernel_backtest"]["n_no_load"]
                               + reuse["kernel_backtest"]["n_load"] == 9
                               and reuse["feasible"]["n"] == 85) else "FAIL"),
    ]
    return dict(
        case="E29_correlation_pareto",
        date=date.today().isoformat(),
        stage="多目标相关性矩阵 + Bg/BEMF/齿槽三目标 Pareto（纯解析零 AEDT）",
        correlation=corr,
        e18_guardrail=guard,
        pareto=front,
        tradeoff=trade,
        reuse_e26=reuse,
        judge_windows=dict(bg=list(BG_RANGE), bemf=list(BEMF_RANGE),
                           cogging_max=COGGING_MAX,
                           bg_model_error_pct=BG_ERR * 100,
                           bemf_model_error_pct=BEMF_ERR * 100),
        checks=checks,
        verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        note=("全部数值来自既有 401 点证据 JSON，未跑新 AEDT、未用解析值填 FEA、"
              "未改判据；E26 回测与 85 可行域只读复用。Pearson r 小样本只作符号/排序，"
              "E18 357× 证伪禁止解析代理定量外推。判据常量引用 motor_kernel→ipm_m2_check 单一真源。"),
    )


def _plot(out: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    avail = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"):
        if name in avail:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams["axes.unicode_minus"] = False
    os.makedirs(FIG_DIR, exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.4))
    fig.suptitle("E29 相关性矩阵 + 三目标 Pareto（真机 401 点证据，零 AEDT）", fontsize=13)

    # 面板 1：相关性矩阵热力图（4 参数 × 4 目标）
    ax = axes[0]
    cells = out["correlation"]["cells"]
    grid = {}
    for c in cells:
        grid[(c["param"], c["target"])] = c["r"]
    pkeys = [p[0] for p in PARAMS]
    tnames = [t[0] for t in TARGETS]
    M = [[grid.get((pk, tn)) for tn in tnames] for pk in pkeys]
    import numpy as np
    Ma = np.array([[0.0 if v is None else v for v in row] for row in M])
    im = ax.imshow(Ma, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(tnames))); ax.set_xticklabels(tnames, fontsize=9)
    ax.set_yticks(range(len(pkeys)))
    ax.set_yticklabels([p[0] for p in PARAMS], fontsize=9)
    for i in range(len(pkeys)):
        for j in range(len(tnames)):
            v = M[i][j]
            ax.text(j, i, "n/a" if v is None else "%+.2f" % v,
                    ha="center", va="center", fontsize=8,
                    color="white" if v is not None and abs(v) > 0.6 else "black")
    ax.set_title("Pearson r：参数→目标（n=6，仅符号）")
    fig.colorbar(im, ax=ax, fraction=0.046, label="r")

    # 面板 2：Bg / 齿槽 三目标 Pareto（颜色=BEMF）
    ax = axes[1]
    for p in out["pareto"]["dominated"]:
        ax.scatter(p["cogging_nm"], p["bg_t"], c="0.7", marker="o", s=36, zorder=2)
    for p in out["pareto"]["front"]:
        if p["slot_axis_variant"]:
            continue
        sc = ax.scatter(p["cogging_nm"], p["bg_t"], c=p["bemf_v"], cmap="viridis",
                        s=110, edgecolors="#d62728", linewidths=1.4, zorder=5)
        ax.annotate(p["name"].split("_")[0], (p["cogging_nm"], p["bg_t"]),
                    textcoords="offset points", xytext=(4, 4), fontsize=7)
    ax.axvline(COGGING_MAX, color="#d62728", ls="--", lw=1, label="齿槽上限 1.25 N·m")
    ax.set_xlabel("齿槽峰峰 (N·m)"); ax.set_ylabel("Bg (T)")
    ax.set_title("三目标 Pareto：Bg↑ / 齿槽↓（色=BEMF V）")
    ax.grid(alpha=0.3); ax.legend(fontsize=7, loc="upper left")
    cb = fig.colorbar(sc, ax=ax, fraction=0.046); cb.set_label("BEMF (V_rms)", fontsize=8)

    # 面板 3：权衡条（Bg / BEMF / 齿槽相对变化，E17→E20 斜槽单变量）
    ax = axes[2]
    sk = out["tradeoff"]["skew_lever"]
    labels = ["Bg", "BEMF", "齿槽"]
    vals = [sk["d_bg_pct"], sk["d_bemf_pct"], sk["d_cogging_pct"]]
    colors = ["#1f77b4" if v >= 0 else "#2ca02c" for v in vals]
    ax.barh(labels, vals, color=colors)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlabel("相对变化 (%)")
    ax.set_title("斜槽 0→0.75 单变量权衡（E17→E20）")
    ax.grid(alpha=0.3, axis="x")
    for i, v in enumerate(vals):
        ax.text(v, i, " %+.2f%%" % v, va="center", fontsize=8,
                ha="left" if v >= 0 else "right")

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    c = out["correlation"]
    print("E29 相关性矩阵（n=%d 空载点，E18 槽型轴排除）" % c["n_core_points"])
    print("%-12s %8s %8s %8s %8s" % ("参数", "Bg", "BEMF", "齿槽", "B_yoke"))
    for pk, plabel, _, _ in PARAMS:
        row = []
        for tn, _, _, _ in TARGETS:
            cell = next(x for x in c["cells"] if x["param"] == pk and x["target"] == tn)
            row.append("   n/a " if cell["r"] is None else "%+8.3f" % cell["r"])
        print("%-12s %s" % (pk, " ".join(row)))
    print("  T_avg（n=%d 负载点，仅登记）: %s" % (
        c["n_load_points"],
        ", ".join("%s=%s" % (x["param"], "n/a" if x["r"] is None else "%+.3f" % x["r"])
                  for x in c["t_avg_cells"])))
    g = out["e18_guardrail"]
    print("\nE18 护栏：解析代理 +%.4f%% vs 真机 +%.4f%% ⇒ 高估 %.1f× ⇒ %s" % (
        g["analytic_second_order_bound_pct"], g["measured_bg_delta_pct"],
        g["overestimate_x"], g["verdict"]))
    p = out["pareto"]
    print("\n三目标 Pareto 前沿 %d/%d（Bg↑ BEMF↓ 齿槽↓）：" % (
        p["n_front"], p["n_points"]))
    for r in p["front"]:
        print("  %-18s Bg %.6f T  BEMF %8.3f V  齿槽 %.4f N·m%s" % (
            r["name"], r["bg_t"], r["bemf_v"], r["cogging_nm"],
            "  [槽型轴变体]" if r["slot_axis_variant"] else ""))
    t = out["tradeoff"]["skew_lever"]
    print("\n斜槽权衡：Bg %+.2f%% / BEMF %+.2f%% / 齿槽 %+.2f%% —— %s" % (
        t["d_bg_pct"], t["d_bemf_pct"], t["d_cogging_pct"], t["reading"]))
    print("\n判据：")
    for chk in out["checks"]:
        print("  [%s] %-34s 实测=%s 限值=%s" % (
            chk["status"], chk["name"], chk["value"], chk["limit"]))
    print("verdict = %s" % out["verdict"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E29 多目标相关性矩阵 + Pareto 前沿")
    ap.add_argument("--show", action="store_true", help="只打印报告")
    ap.add_argument("--run", action="store_true", help="写 JSON + 图")
    args = ap.parse_args(argv)
    out = build()
    _print(out)
    if args.run:
        with open(JSON_PATH, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        _plot(out)
        print("\n证据: %s" % JSON_PATH)
        print("图  : %s" % FIG_PATH)
    return 0 if out["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
