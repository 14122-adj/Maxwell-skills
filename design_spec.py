#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E26 反向设计 —— 给定指标窗，反解一组候选设计（KEEP，2026-12-14，纯解析零 AEDT）。

它解决什么问题
--------------
E22 的预筛回答"这个点值不值得跑 FEA"；本脚本回答"要满足 25 N·m / Bg 0.70–0.90 /
BEMF 118–145 / 齿槽 ≤1.25，应该取哪组 t、极弧、cps、斜槽"。做法是：

    1. 在置信域内枚举 (t_pm, pole_arc, cps, skew_slot)；
    2. 先用 run_motor 的 8 项几何前置剔除机械不可行；
    3. 再用 motor_kernel 的不确定度带判据剔除磁路不可行；
    4. 按目标函数排序（robust / efficient / current / quiet），出 Pareto 前沿；
    5. 用最远点采样给出 N 个"最值得送 FEA"的验证计划 + 可直接复制的命令。

诚实边界
--------
* 输出是**预筛建议**，不是 FEA 结论；每个候选都标 `validated`（是否在 401 点
  证据覆盖的置信域内）与 `extrapolation`（域外推）。
* 默认只搜置信域 t∈[0.65,0.96]；`--explore` 才放开到 t≤1.05，且域外点不得
  当结论、必须 401 点验证。
* 判据窗、几何前置、E19 系数全部引用既有模块，本脚本不改判据、不填 FEA。

用法
----
    python design_spec.py --show                     # 默认 25 N·m，robust 排序
    python design_spec.py --objective efficient --top 8
    python design_spec.py --explore --plan 3         # 放开外推 + 给 3 个 FEA 计划
    python design_spec.py --run                      # 写 JSON + 图
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import motor_kernel as mk  # noqa: E402
import run_motor  # noqa: E402

RESULTS = mk.RESULTS
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-14")
JSON_PATH = os.path.join(RESULTS, "e26_inverse_design_2026-12-14.json")
FIG_PATH = os.path.join(FIG_DIR, "e26_inverse_design.png")

# E21 真机值（用于"内核能否复现金标准点"的验收，不是设计输入）
E21 = dict(t_pm=0.96, pole_arc=0.82, cps=7, skew_slot=0.75,
           bg_t=0.73552285256, bemf_v=136.9481897542156,
           t_avg_nm=25.2261, imax_a=13.54554811376546,
           cogging_nm=0.5283595635,
           source="projects/results/ipm8p48s/e20_cogging_skew_2026-12-13.json + "
                  "spm_m3_skew_e21_t096a082c7_i13546.json")


@dataclass
class Spec:
    target_torque: float = 25.0
    t_range: tuple = mk.T_VALID
    arc_range: tuple = mk.ARC_VALID
    cps_values: tuple = (6, 7, 8)
    skew_values: tuple = (0.0, 0.75)
    t_step: float = 0.01
    arc_step: float = 0.01
    explore: bool = False
    objective: str = "robust"
    top_n: int = 10
    plan_n: int = 3


def _frange(lo: float, hi: float, step: float) -> list:
    n = int(round((hi - lo) / step))
    return [round(lo + i * step, 6) for i in range(n + 1)]


def _geom_gate(t_pm: float, pole_arc: float, cps: int) -> dict:
    v = run_motor.defaults()
    v.update(tpm=t_pm, cps=cps, **{"pole-arc": pole_arc})
    cfg = run_motor.build_config(v)
    return run_motor.validate_geometry(cfg, v)


def enumerate_designs(spec: Spec) -> tuple:
    """枚举 + 机械前置 + 磁路判据；返回 (可行列表, 统计)。"""
    t_hi = 1.05 if spec.explore else spec.t_range[1]
    ts = _frange(spec.t_range[0], t_hi, spec.t_step)
    arcs = _frange(spec.arc_range[0], spec.arc_range[1], spec.arc_step)
    n_total = 0
    n_mech_rej = 0
    n_mag_rej = 0
    feasible = []
    gate_cache = {}
    for t in ts:
        for cps in spec.cps_values:
            key = (round(t, 6), int(cps))
            if key not in gate_cache:
                gate_cache[key] = _geom_gate(t, spec.arc_range[0], cps)
            gate = gate_cache[key]
            for arc in arcs:
                for skew in spec.skew_values:
                    n_total += 1
                    if gate["status"] != "PASS":
                        n_mech_rej += 1
                        continue
                    p = mk.predict(mk.Design(t, arc, cps, skew),
                                   target_torque=spec.target_torque)
                    if p.verdict != "PASS":
                        n_mag_rej += 1
                        continue
                    feasible.append(p)
    stats = dict(n_total=n_total, n_mechanical_rejected=n_mech_rej,
                 n_magnetic_rejected=n_mag_rej, n_feasible=len(feasible),
                 n_validated=sum(1 for p in feasible if p.validated),
                 t_grid=len(ts), arc_grid=len(arcs),
                 cps=list(spec.cps_values), skew=list(spec.skew_values),
                 explore=spec.explore)
    return feasible, stats


def rank(preds: list, objective: str = "robust") -> list:
    """按目标函数排序；efficient 要求最小裕度 ≥3%，避免"高效但压线"。"""
    if objective == "robust":
        return sorted(preds, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    if objective == "efficient":
        safe = [p for p in preds if p.min_margin >= 0.03] or preds
        return sorted(safe, key=lambda p: (-p.eta, -p.min_margin, p.imax_a))
    if objective == "current":
        return sorted(preds, key=lambda p: (p.imax_a, -p.min_margin))
    if objective == "quiet":
        return sorted(preds, key=lambda p: (p.cogging_bound_nm, -p.min_margin))
    raise ValueError("未知 objective: %s" % objective)


def _dominates(a, b) -> bool:
    ge = (a.eta >= b.eta and a.imax_a <= b.imax_a
          and a.cogging_bound_nm <= b.cogging_bound_nm
          and a.min_margin >= b.min_margin)
    gt = (a.eta > b.eta or a.imax_a < b.imax_a
          or a.cogging_bound_nm < b.cogging_bound_nm
          or a.min_margin > b.min_margin)
    return ge and gt


def pareto_front(preds: list) -> list:
    """四目标（η↑、Imax↓、齿槽↓、裕度↑）非支配集；n 小，O(n²) 足够。"""
    front = []
    for p in preds:
        if not any(_dominates(q, p) for q in preds if q is not p):
            front.append(p)
    return sorted(front, key=lambda p: (-p.eta, p.imax_a))


def _norm_dist(a, b) -> float:
    dt = (a.design.t_pm - b.design.t_pm) / 0.31
    da = (a.design.pole_arc - b.design.pole_arc) / 0.16
    dc = (a.design.cps - b.design.cps) / 2.0
    ds = (a.design.skew_slot - b.design.skew_slot) / 0.75
    return math.sqrt(dt * dt + da * da + dc * dc + ds * ds)


def fea_plan(preds: list, n: int = 3) -> list:
    """最远点采样：先取 robust 第一名，再逐个取离已选点最远的候选。"""
    if not preds or n <= 0:
        return []
    ordered = rank(preds, "robust")
    picked = [ordered[0]]
    while len(picked) < min(n, len(ordered)):
        rest = [p for p in ordered if p not in picked]
        nxt = max(rest, key=lambda p: min(_norm_dist(p, q) for q in picked))
        picked.append(nxt)
    return picked


def e21_recovery(preds: list) -> dict:
    """内核能否把 E21 金标准点找回来（可行 + 误差 + 排名）。"""
    target = mk.Design(E21["t_pm"], E21["pole_arc"], E21["cps"], E21["skew_slot"])
    found = None
    for p in preds:
        if p.design == target:
            found = p
            break
    if found is None:
        return dict(found=False, verdict="FAIL",
                    note="E21 点不在本次枚举的可行集内（检查 spec 是否覆盖 t=0.96/arc=0.82/cps=7/skew=0.75）")
    p_meas = mk.predict(target, imax=E21["imax_a"])
    imax_pred = mk.imax_for_torque(25.0, target.t_pm, target.pole_arc,
                                   target.cps, target.skew_slot)
    errs = dict(
        bg_pct=(found.bg_t / E21["bg_t"] - 1) * 100,
        bemf_pct=(found.bemf_v / E21["bemf_v"] - 1) * 100,
        imax_pct=(imax_pred / E21["imax_a"] - 1) * 100,
        torque_pct=(p_meas.torque_nm / E21["t_avg_nm"] - 1) * 100,
    )
    checks = [
        dict(name="Bg 误差 < 1%", value=abs(errs["bg_pct"]), limit=1.0,
             status="PASS" if abs(errs["bg_pct"]) < 1.0 else "FAIL"),
        dict(name="BEMF 误差 < 2%", value=abs(errs["bemf_pct"]), limit=2.0,
             status="PASS" if abs(errs["bemf_pct"]) < 2.0 else "FAIL"),
        dict(name="Imax 误差 < 2.5%", value=abs(errs["imax_pct"]), limit=2.5,
             status="PASS" if abs(errs["imax_pct"]) < 2.5 else "FAIL"),
        dict(name="T_avg 误差 < 3%", value=abs(errs["torque_pct"]), limit=3.0,
             status="PASS" if abs(errs["torque_pct"]) < 3.0 else "FAIL"),
        dict(name="齿槽上界成立", value=found.cogging_bound_nm,
             limit=E21["cogging_nm"],
             status="PASS" if found.cogging_bound_nm >= E21["cogging_nm"] else "FAIL"),
    ]
    by_robust = rank(preds, "robust")
    by_eff = rank(preds, "efficient")
    return dict(
        found=True,
        design=asdict(target),
        measured=dict(bg_t=E21["bg_t"], bemf_v=E21["bemf_v"],
                      t_avg_nm=E21["t_avg_nm"], imax_a=E21["imax_a"],
                      cogging_nm=E21["cogging_nm"]),
        predicted=dict(bg_t=found.bg_t, bemf_v=found.bemf_v,
                       imax_at_25_a=imax_pred, torque_at_meas_imax_nm=p_meas.torque_nm,
                       cogging_bound_nm=found.cogging_bound_nm,
                       eta=found.eta),
        errors_pct=errs,
        rank_robust=by_robust.index(found) + 1,
        rank_efficient=by_eff.index(found) + 1,
        n_feasible=len(preds),
        checks=checks,
        verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        source=E21["source"],
    )


def _cmd(p) -> str:
    v = run_motor.defaults()
    rotor_od = v["stator-id"] - 2.0 * v["airgap"]
    core_od = round(rotor_od - 2.0 * p.design.t_pm, 4)
    case = "e26_t%03d_a%03d_c%02d_s%02d" % (
        round(p.design.t_pm * 100), round(p.design.pole_arc * 100),
        p.design.cps, round(p.design.skew_slot * 100))
    return ("python projects/IPM_8p48s/spm_skew_slices.py --core-od %.4f "
            "--pole-arc %.2f --cps %d --imax %.4f --skew %.2f --case %s --run"
            % (core_od, p.design.pole_arc, p.design.cps, p.imax_a,
               p.design.skew_slot, case))


def _row(p, rank_i: int) -> dict:
    return dict(
        rank=rank_i,
        design=asdict(p.design),
        bg_t=p.bg_t, bemf_v=p.bemf_v, imax_a=p.imax_a, torque_nm=p.torque_nm,
        eta=p.eta, p_cu_w=p.p_cu_w, p_fe_w=p.p_fe_w,
        b_tooth_t=p.b_tooth_t, b_yoke_t=p.b_yoke_t,
        cogging_bound_nm=p.cogging_bound_nm,
        min_margin=p.min_margin, verdict=p.verdict,
        validated=p.validated, flags=p.flags,
        checks=p.checks, fea_command=_cmd(p),
    )


def _point(p) -> dict:
    """紧凑点（画图/散点用），不含逐项 checks。"""
    return dict(design=asdict(p.design), bg_t=p.bg_t, bemf_v=p.bemf_v,
                imax_a=p.imax_a, eta=p.eta, min_margin=p.min_margin,
                cogging_bound_nm=p.cogging_bound_nm,
                b_yoke_t=p.b_yoke_t, validated=p.validated)


def build(spec: Spec) -> dict:
    preds, stats = enumerate_designs(spec)
    if not preds:
        return dict(case="E26_inverse_design", date=date.today().isoformat(),
                    spec=asdict(spec), grid=stats, verdict="FAIL",
                    note="无可行设计：检查指标窗或放开 --explore")
    ordered = rank(preds, spec.objective)
    top = [_row(p, i + 1) for i, p in enumerate(ordered[:spec.top_n])]
    front = pareto_front(preds)
    plan = fea_plan(preds, spec.plan_n)
    recovery = e21_recovery(preds)
    checks = [
        dict(name="可行设计 > 0", value=len(preds), limit=1,
             status="PASS" if preds else "FAIL"),
        dict(name="Top 候选全部 PASS", value=sum(r["verdict"] == "PASS" for r in top),
             limit=len(top),
             status="PASS" if all(r["verdict"] == "PASS" for r in top) else "FAIL"),
        dict(name="E21 金标准点可复现", value=recovery.get("verdict"),
             limit="PASS",
             status="PASS" if recovery.get("verdict") == "PASS" else "FAIL"),
        dict(name="Pareto 前沿非空", value=len(front), limit=1,
             status="PASS" if front else "FAIL"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    return dict(
        case="E26_inverse_design",
        date=date.today().isoformat(),
        stage="反向设计：指标窗 → 枚举 → 几何/磁路双筛 → 排序 → Pareto → FEA 计划（纯解析零 AEDT）",
        spec=asdict(spec),
        kernel=mk.provenance(),
        grid=stats,
        points=[_point(p) for p in preds],
        top=top,
        pareto=dict(
            n=len(front),
            objectives=["η↑", "Imax↓", "齿槽上界↓", "min_margin↑"],
            rows=[_row(p, i + 1) for i, p in enumerate(front[:20])],
        ),
        fea_plan=[_row(p, i + 1) for i, p in enumerate(plan)],
        e21_recovery=recovery,
        checks=checks,
        verdict=verdict,
        note=(
            "全部输出为解析预筛建议，不是 FEA 结论；validated=False 的点标 extrapolation，"
            "必须 401 点验证后才能引用。默认只搜置信域 t∈[0.65,0.96]/arc∈[0.74,0.90]/"
            "cps∈[6,8]/skew∈{0,0.75}；--explore 才放开 t≤1.05。"
            "判据窗、几何前置、E19 系数均引用既有模块，未改判据、未填 FEA。"
        ),
    )


def print_report(out: dict) -> None:
    if out["verdict"] == "FAIL" and "grid" in out and not out.get("top"):
        print(out.get("note", "无可行设计"))
        return
    s = out["grid"]
    print("枚举 %d 组：机械拒绝 %d，磁路拒绝 %d，可行 %d（置信域内 %d）" %
          (s["n_total"], s["n_mechanical_rejected"], s["n_magnetic_rejected"],
           s["n_feasible"], s["n_validated"]))
    print("\n%-4s %-6s %-6s %-4s %-5s %8s %8s %8s %8s %8s %8s" %
          ("#", "t", "arc", "cps", "skew", "Bg(T)", "BEMF(V)", "Imax(A)",
           "η(%)", "齿槽上界", "裕度"))
    for r in out["top"]:
        d = r["design"]
        print("%-4d %-6.2f %-6.2f %-4d %-5.2f %8.4f %8.2f %8.3f %8.3f %8.4f %8.3f%s" %
              (r["rank"], d["t_pm"], d["pole_arc"], d["cps"], d["skew_slot"],
               r["bg_t"], r["bemf_v"], r["imax_a"], r["eta"] * 100,
               r["cogging_bound_nm"], r["min_margin"],
               "" if r["validated"] else "  [外推]"))
    rec = out["e21_recovery"]
    print("\nE21 金标准点：%s" % ("在可行集内" if rec.get("found") else "未找到"))
    if rec.get("found"):
        e = rec["errors_pct"]
        print("  Bg %+.3f%% / BEMF %+.3f%% / Imax %+.3f%% / T %+.3f%%；"
              "robust 排名 %d/%d，efficient 排名 %d/%d ⇒ %s" %
              (e["bg_pct"], e["bemf_pct"], e["imax_pct"], e["torque_pct"],
               rec["rank_robust"], rec["n_feasible"], rec["rank_efficient"],
               rec["n_feasible"], rec["verdict"]))
    print("\nPareto 前沿 %d 个（η↑ / Imax↓ / 齿槽↓ / 裕度↑）" % out["pareto"]["n"])
    print("\n最值得送 FEA 的 %d 个点：" % len(out["fea_plan"]))
    for r in out["fea_plan"]:
        d = r["design"]
        print("  t=%.2f arc=%.2f cps=%d skew=%.2f  margin=%.3f  %s" %
              (d["t_pm"], d["pole_arc"], d["cps"], d["skew_slot"],
               r["min_margin"], "" if r["validated"] else "[外推，需验证]"))
        print("    " + r["fea_command"])
    print("\n判据：")
    for c in out["checks"]:
        print("  [%s] %-28s 实测=%s 限值=%s" %
              (c["status"], c["name"], c["value"], c["limit"]))
    print("verdict = %s" % out["verdict"])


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

    rows = out.get("points") or (out["top"] + out["pareto"]["rows"])
    pts = rows
    if not pts:
        return

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
    fig.suptitle("E26 反向设计 — 指标窗反解（2026-12-14，纯解析预筛）", fontsize=13)

    ax = axes[0]
    sc = ax.scatter([r["design"]["t_pm"] for r in pts],
                    [r["design"]["pole_arc"] for r in pts],
                    c=[r["min_margin"] for r in pts], cmap="viridis", s=55)
    e21 = out["e21_recovery"]
    if e21.get("found"):
        ax.scatter([e21["design"]["t_pm"]], [e21["design"]["pole_arc"]],
                   marker="*", s=260, color="#d62728", zorder=6,
                   label="E21 金标准点（真机）")
    top = out["top"][0]
    ax.scatter([top["design"]["t_pm"]], [top["design"]["pole_arc"]],
               marker="D", s=90, facecolors="none", edgecolors="#ff7f0e",
               linewidths=2, zorder=7, label="Top-1 建议")
    ax.set_xlabel("磁钢厚度 t_pm (mm)"); ax.set_ylabel("极弧系数")
    ax.set_title("可行域与最小裕度（颜色=裕度）")
    ax.grid(alpha=0.3); ax.legend(fontsize=8)
    fig.colorbar(sc, ax=ax, label="min margin")

    ax = axes[1]
    sc = ax.scatter([r["imax_a"] for r in pts], [r["eta"] * 100 for r in pts],
                    c=[r["min_margin"] for r in pts], cmap="viridis", s=55)
    if e21.get("found"):
        ax.scatter([e21["predicted"]["imax_at_25_a"]],
                   [e21["predicted"]["eta"] * 100],
                   marker="*", s=260, color="#d62728", zorder=6,
                   label="E21 金标准点（真机）")
    ax.set_xlabel("Imax@25N·m (A)"); ax.set_ylabel("效率估计 (%)")
    ax.set_title("Pareto 权衡：电流 vs 效率（颜色=裕度）")
    ax.grid(alpha=0.3); ax.legend(fontsize=8)
    fig.colorbar(sc, ax=ax, label="min margin")

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E26 反向设计：指标窗 → 候选设计")
    ap.add_argument("--target-torque", type=float, default=25.0)
    ap.add_argument("--objective", default="robust",
                    choices=["robust", "efficient", "current", "quiet"])
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--plan", type=int, default=3, help="FEA 验证计划点数")
    ap.add_argument("--explore", action="store_true",
                    help="放开 t 到 1.05（域外推，必须 401 点验证）")
    ap.add_argument("--run", action="store_true", help="写 JSON + 图")
    ap.add_argument("--show", action="store_true", help="只打印报告")
    args = ap.parse_args(argv)

    spec = Spec(target_torque=args.target_torque, explore=args.explore,
                objective=args.objective, top_n=args.top, plan_n=args.plan)
    out = build(spec)
    print_report(out)
    if args.run:
        with open(JSON_PATH, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        _plot(out)
        print("\n证据: %s" % JSON_PATH)
        print("图  : %s" % FIG_PATH)
    return 0 if out["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
