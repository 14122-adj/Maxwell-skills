#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E31 闭环设计智能体 —— 从"静态内核 + 手动搬数"到"证据→校准→反解→选点→再验证"。

它做什么（一条链，纯解析零 AEDT）
----------------------------------
1. **证据入库**：读 6 个空载 401 点真机（`kernel_calibration.load_corpus`），
   store 里已 ingest 的新证据自动进入残差记忆；
2. **自校准**：残差高斯核 + 先验收缩（E31），LOO 报告静态 vs 校准误差，
   带宽按规则选；`GUARD_*` 声明带不放宽；
3. **重新反解**：用校准后预测重跑 E26 反向设计（同一枚举网格 / 同一机械前置 /
   同一判据 / 同一排序），得到更新后的可行域、Top-1 与判决翻转区；
4. **主动选点**：下一批 FEA 不是"再跑一个点"，而是
   - P1：**判决翻转点**（静态 FAIL → 校准 PASS）中裕度最高者——一次真机即可
     证实/证伪校准带来的新结论；
   - P2：校准后 robust Top-1——验证更新后的最优设计；
   - P3：距现有真机证据最远的可行点——补覆盖度；
5. **闭环**：`--ingest <新证据JSON>` 后重跑，残差记忆/可行域/Top-1/选点随真机
   结果自动更新。校准层使 Top-1 从 E26 的 `arc=0.87` 变为 `arc=0.83`；
   E27 入库使可行域 106→110（均为校准后口径），且"不含 E27 的语料"对 E27 的
   事前预测 Bg −0.10% / BEMF −0.19%（静态 −0.77% / −1.32%）。

诚实边界
--------
* 输出仍是**预筛/设计建议**；`validated` / `extrapolation` 标记照旧，最终结论
  必须由 401 点 CSV 独立重算（P1/P2 点当前都未跑真机）。
* 校准层只修系统偏差、不改判据、不放宽误差带；E31 不声称"模型已准确到 X%"。
* `--ingest` 只吸收 E15–E27 同款空载磁场 schema；转矩/损耗/热证据不在此层。

用法
----
    python closed_loop.py --show          # 打印闭环报告摘要
    python closed_loop.py --plan 3        # 打印下一批 FEA 验证计划（含可复制命令）
    python closed_loop.py --run           # 写证据 JSON + 图
    python closed_loop.py --ingest <json> # 新真机证据入库并重算摘要
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import design_spec as ds  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402

RESULTS = mk.RESULTS
DATE = "2026-12-15"
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", DATE)
JSON_PATH = os.path.join(RESULTS, "e31_closed_loop_%s.json" % DATE)
FIG_PATH = os.path.join(FIG_DIR, "e31_closed_loop.png")

# E21 / E27 真机锚点（空载 401 点 + 负载 3 片 ×401 点；测试不重跑 AEDT）
E21_ANCHOR = dict(
    label="E21", t_pm=0.96, pole_arc=0.82, cps=7, skew_slot=0.75,
    bg_t=0.73552285256, bemf_v=136.9481897542156,
    imax_a=13.54554811376546, t_avg_nm=25.2261, cogging_nm=0.5283595635,
    source="e20_cogging_skew_2026-12-13.json + e21_load_current_rediagnose_2026-12-14.json",
)
E27_ANCHOR = dict(
    label="E27", t_pm=0.96, pole_arc=0.87, cps=7, skew_slot=0.75,
    bg_t=0.73441479071, bemf_v=139.9164593737569,
    imax_a=13.258539274399043, t_avg_nm=25.1686, cogging_nm=0.46950414389,
    source="e27_top1_noload_2026-12-14.json + spm_m3_skew_e27_top1_load.json",
)

RECOVERY_CHECKS = (
    ("Bg 误差 < 1%", 1.0),
    ("BEMF 误差 < 2%", 2.0),
    ("Imax 误差 < 2.5%", 2.5),
    ("T_avg 误差 < 3%", 3.0),
)


def _key(design) -> tuple:
    return (round(float(design.t_pm), 4), round(float(design.pole_arc), 4),
            int(design.cps), round(float(design.skew_slot), 4))


def _pt_key(p: dict) -> tuple:
    return (round(p["t_pm"], 4), round(p["pole_arc"], 4), int(p["cps"]),
            round(p["skew_slot"], 4))


def _design_point(p) -> dict:
    d = getattr(p, "design", p)
    return dict(t_pm=float(d.t_pm), pole_arc=float(d.pole_arc),
                cps=int(d.cps), skew_slot=float(d.skew_slot))


def _cmd(p) -> str:
    """FEA 可复制命令（沿用 E26 spm_skew_slices.py 接口，case 前缀 e31_）。"""
    import run_motor
    v = run_motor.defaults()
    rotor_od = v["stator-id"] - 2.0 * v["airgap"]
    core_od = round(rotor_od - 2.0 * p.design.t_pm, 4)
    case = "e31_t%03d_a%03d_c%02d_s%02d" % (
        round(p.design.t_pm * 100), round(p.design.pole_arc * 100),
        p.design.cps, round(p.design.skew_slot * 100))
    return ("python projects/IPM_8p48s/spm_skew_slices.py --core-od %.4f "
            "--pole-arc %.2f --cps %d --imax %.4f --skew %.2f --case %s --run"
            % (core_od, p.design.pole_arc, p.design.cps, p.imax_a,
               p.design.skew_slot, case))


def _nearest(target, corpus: list) -> dict:
    tp = target if isinstance(target, dict) else _design_point(target)
    best = None
    for o in corpus:
        d = kc._distance(tp, o)
        if best is None or d < best["distance"]:
            best = dict(distance=d, name=o["name"], design=_pt_key(o))
    return best or dict(distance=99.0, name=None, design=None)


# ─────────────────────────────────────────────────────────────────────
#  1) 用校准内核重跑反解（与 E26 同网格/同前置/同判据/同排序）
# ─────────────────────────────────────────────────────────────────────
def feasible_designs(spec: ds.Spec, corpus: list, h: float, lam: float = kc.LAMBDA):
    """镜像 design_spec.enumerate_designs，但 `mk.predict` 换成校准版。

    空语料（corpus=[]）时结果必须与 `ds.enumerate_designs(spec)` 完全一致。
    """
    t_hi = 1.05 if spec.explore else spec.t_range[1]
    ts = ds._frange(spec.t_range[0], t_hi, spec.t_step)
    arcs = ds._frange(spec.arc_range[0], spec.arc_range[1], spec.arc_step)
    n_total = n_mech = n_mag = 0
    feasible = []
    gate_cache = {}
    for t in ts:
        for cps in spec.cps_values:
            key = (round(t, 6), int(cps))
            if key not in gate_cache:
                gate_cache[key] = ds._geom_gate(t, spec.arc_range[0], cps)
            gate = gate_cache[key]
            for arc in arcs:
                for skew in spec.skew_values:
                    n_total += 1
                    if gate["status"] != "PASS":
                        n_mech += 1
                        continue
                    p = kc.build_prediction(
                        mk.Design(t, arc, cps, skew), corpus, h=h, lam=lam,
                        target_torque=spec.target_torque)
                    if p.verdict != "PASS":
                        n_mag += 1
                        continue
                    feasible.append(p)
    stats = dict(
        n_total=n_total, n_mechanical_rejected=n_mech, n_magnetic_rejected=n_mag,
        n_feasible=len(feasible),
        n_validated=sum(1 for p in feasible if p.validated),
        t_grid=len(ts), arc_grid=len(arcs),
        cps=list(spec.cps_values), skew=list(spec.skew_values),
        explore=spec.explore,
    )
    return feasible, stats


# ─────────────────────────────────────────────────────────────────────
#  2) 主动选点（判决翻转 / Top-1 / 覆盖）
# ─────────────────────────────────────────────────────────────────────
def _plan_entry(pred, rank: int, reason: str, corpus: list) -> dict:
    near = _nearest(pred, corpus)
    return dict(
        rank=rank, reason=reason,
        design=dict(t_pm=pred.design.t_pm, pole_arc=pred.design.pole_arc,
                    cps=pred.design.cps, skew_slot=pred.design.skew_slot),
        bg_t=pred.bg_t, bemf_v=pred.bemf_v, imax_a=pred.imax_a,
        torque_nm=pred.torque_nm, eta=pred.eta,
        b_tooth_t=pred.b_tooth_t, b_yoke_t=pred.b_yoke_t,
        cogging_bound_nm=pred.cogging_bound_nm,
        min_margin=pred.min_margin, verdict=pred.verdict,
        static_verdict=mk.predict(pred.design).verdict,
        validated=pred.validated, flags=list(pred.flags),
        nearest_evidence=near, command=_cmd(pred),
        command_tail="--post",  # 求解后后处理入口（spm_skew_slices.py）
    )


def acquisition(feasible: list, corpus: list, h: float, lam: float = kc.LAMBDA,
                n: int = 3) -> list:
    """主动选点：判决翻转（最值得验证的决策变化）→ 校准 Top-1 → 覆盖度；确定性，不依赖随机。

    这不是形式化的信息增益（无高斯过程后验/熵）：P1 依据的是"校准改写了静态判决，
    一次真机即可证实/证伪"；P3 依据"距现有证据最远"补覆盖。语义吹嘘从宽，行动从严。
    """
    measured = {_pt_key(p) for p in corpus}
    unmeasured = [p for p in feasible if _key(p.design) not in measured]
    if not unmeasured:
        return []
    flips = [p for p in unmeasured if mk.predict(p.design).verdict != "PASS"]
    flips.sort(key=lambda p: (-p.min_margin, p.design.t_pm, p.design.pole_arc))
    by_margin = sorted(unmeasured, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    picks = []
    if flips and n >= 1:
        picks.append((flips[0], "判决翻转：静态 FAIL → 校准 PASS 中裕度最高，"
                                "一次真机即可证实/证伪校准的新结论"))
    # P2：校准后 robust Top-1（与 P1 不同）
    if len(picks) < n:
        for p in by_margin:
            if all(_key(p.design) != _key(q.design) for q, _ in picks):
                picks.append((p, "校准后 robust Top-1（裕度 %.4f）" % p.min_margin))
                break
    # P3：覆盖度——距现有真机证据最远的可行点（补外推/不确定性）
    if len(picks) < n:
        taken = {_key(q.design) for q, _ in picks}
        rest = [p for p in unmeasured if _key(p.design) not in taken]
        if rest:
            far = max(rest, key=lambda p: _nearest(p, corpus)["distance"])
            picks.append((far, "距现有真机证据最远（覆盖度最大）"))
    # 仍不足 n 条时按裕度补足
    for p in by_margin:
        if len(picks) >= n:
            break
        if all(_key(p.design) != _key(q.design) for q, _ in picks):
            picks.append((p, "校准后 robust 排序候选（裕度 %.4f）" % p.min_margin))
    return [_plan_entry(p, i + 1, reason, corpus)
            for i, (p, reason) in enumerate(picks[:n])]


# ─────────────────────────────────────────────────────────────────────
#  3) E21 / E27 真机复现（样本内 + LOO）
# ─────────────────────────────────────────────────────────────────────
def recovery(anchor: dict, corpus: list, h: float, lam: float = kc.LAMBDA) -> dict:
    d = mk.Design(anchor["t_pm"], anchor["pole_arc"], anchor["cps"],
                  anchor["skew_slot"])
    own_key = _key(d)
    others = [p for p in corpus if _pt_key(p) != own_key]

    def evaluate(cps: list, tag: str) -> dict:
        at_target = kc.build_prediction(d, cps, h=h, lam=lam)
        at_meas = kc.build_prediction(d, cps, h=h, lam=lam, imax=anchor["imax_a"])
        sta = mk.predict(d)
        sta_at_meas = mk.predict(d, imax=anchor["imax_a"])
        errs = dict(
            bg_pct=(at_target.bg_t / anchor["bg_t"] - 1) * 100,
            bemf_pct=(at_target.bemf_v / anchor["bemf_v"] - 1) * 100,
            imax_pct=(at_target.imax_a / anchor["imax_a"] - 1) * 100,
            torque_pct=(at_meas.torque_nm / anchor["t_avg_nm"] - 1) * 100,
        )
        sta_errs = dict(
            bg_pct=(sta.bg_t / anchor["bg_t"] - 1) * 100,
            bemf_pct=(sta.bemf_v / anchor["bemf_v"] - 1) * 100,
            imax_pct=(sta.imax_a / anchor["imax_a"] - 1) * 100,
            torque_pct=(sta_at_meas.torque_nm / anchor["t_avg_nm"] - 1) * 100,
        )
        checks = []
        for (label, limit), key in zip(RECOVERY_CHECKS,
                                       ("bg_pct", "bemf_pct", "imax_pct", "torque_pct")):
            checks.append(dict(name=label, value=abs(errs[key]), limit=limit,
                               status="PASS" if abs(errs[key]) < limit else "FAIL"))
        cog_ok = at_target.cogging_bound_nm >= anchor["cogging_nm"]
        checks.append(dict(name="齿槽上界成立", value=at_target.cogging_bound_nm,
                           limit=anchor["cogging_nm"],
                           status="PASS" if cog_ok else "FAIL"))
        return dict(
            mode=tag, n_corpus=len(cps),
            predicted=dict(bg_t=at_target.bg_t, bemf_v=at_target.bemf_v,
                           imax_at_25_a=at_target.imax_a,
                           torque_at_meas_imax_nm=at_meas.torque_nm,
                           cogging_bound_nm=at_target.cogging_bound_nm, eta=at_target.eta),
            errors_pct=errs, static_errors_pct=sta_errs,
            checks=checks,
            verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        )

    return dict(
        label=anchor["label"], design=_design_point(d), measured=dict(
            bg_t=anchor["bg_t"], bemf_v=anchor["bemf_v"], imax_a=anchor["imax_a"],
            t_avg_nm=anchor["t_avg_nm"], cogging_nm=anchor["cogging_nm"]),
        in_sample=evaluate(corpus, "in_sample"),
        loo=evaluate(others, "leave_design_out"),
        source=anchor["source"],
    )


# ─────────────────────────────────────────────────────────────────────
#  4) 入库前/后（E27 的证据进入模型前后）
# ─────────────────────────────────────────────────────────────────────
def before_after(corpus: list, h: float, lam: float = kc.LAMBDA) -> dict:
    pre = [p for p in corpus if p["name"] != "E27_top1"]
    spec = ds.Spec()

    def summary(cps: list) -> dict:
        feas, stats = feasible_designs(spec, cps, h, lam)
        ordered = sorted(feas, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
        top = ordered[0] if ordered else None
        loo = kc.loo_report(cps, h=h, lam=lam)
        return dict(
            n_corpus=len(cps), n_feasible=stats["n_feasible"],
            t_values=sorted({p.design.t_pm for p in feas}),
            top1=None if top is None else dict(
                design=_design_point(top.design), bg_t=top.bg_t, bemf_v=top.bemf_v,
                imax_a=top.imax_a, eta=top.eta, min_margin=top.min_margin),
            loo_max_pct={q: loo["quantities"][q]["calibrated_max_abs_pct"]
                         for q in kc.QUANTITIES},
            static_loo_max_pct={q: loo["quantities"][q]["static_max_abs_pct"]
                                for q in kc.QUANTITIES},
        )

    return dict(
        note="同一 h/λ 下，仅切换语料是否含 E27；'pre' 是 E27 之前闭环会给出的答案",
        pre_e27=summary(pre),
        with_e27=summary(corpus),
        pre_e27_bandwidth_selected=kc.select_bandwidth(pre)["selected_h"],
        e27_out_of_sample=kc.e27_out_of_sample(corpus, h=h, lam=lam),
    )


# ─────────────────────────────────────────────────────────────────────
#  5) 报告
# ─────────────────────────────────────────────────────────────────────
def build(corpus: list | None = None, h: float | None = None) -> dict:
    corpus = kc.load_corpus() if corpus is None else corpus
    sel = kc.select_bandwidth(corpus)
    h = sel["selected_h"] if h is None else h
    spec = ds.Spec()
    feasible, cal_stats = feasible_designs(spec, corpus, h)
    static_preds, static_stats = ds.enumerate_designs(spec)
    cal_order = sorted(feasible, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    sta_order = sorted(static_preds, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    static_keys = {_key(p.design) for p in static_preds}
    flips = [p for p in feasible if _key(p.design) not in static_keys]
    top = cal_order[:10]
    loo = kc.loo_report(corpus, h=h)

    checks_guard = dict(
        declared_bands_unchanged=all(
            abs(kc.DECLARED_BANDS[q] - v) < 1e-15 for q, v in
            (("bg", mk.BG_REL_ERR), ("bemf", mk.BEMF_REL_ERR),
             ("b_tooth", mk.B_TOOTH_REL_ERR), ("b_yoke", mk.B_YOKE_REL_ERR))),
        guard_bg=list(mk.GUARD_BG), guard_bemf=list(mk.GUARD_BEMF),
    )

    top_rows = []
    for i, p in enumerate(top):
        row = ds._row(p, i + 1)
        row["fea_command"] = _cmd(p)
        row["calibration"] = p.calibration
        top_rows.append(row)

    e21 = recovery(E21_ANCHOR, corpus, h)
    e27 = recovery(E27_ANCHOR, corpus, h)
    plan = acquisition(feasible, corpus, h, n=3)
    ba = before_after(corpus, h)

    loo_ok = all(loo["quantities"][q]["within_declared_band"] for q in kc.QUANTITIES)
    rec_ok = all(r["in_sample"]["verdict"] == "PASS" and r["loo"]["verdict"] == "PASS"
                 for r in (e21, e27))
    verdict = "PASS" if (loo_ok and rec_ok and checks_guard["declared_bands_unchanged"]) else "FAIL"

    return dict(
        case="E31_closed_loop", date=DATE, stage="E31",
        purpose="闭环自校准设计智能体：证据入库 → 残差自校准(LOO) → 重新反解 → 主动选点",
        loop_version="1.0",
        corpus=[dict(name=p["name"], source=p["source"],
                     design=dict(t_pm=p["t_pm"], pole_arc=p["pole_arc"],
                                 cps=p["cps"], skew_slot=p["skew_slot"]),
                     measured=dict(p["measured"]),
                     skew_from_default=p["skew_from_default"]) for p in corpus],
        calibration=dict(
            method="高斯残差记忆 + 先验收缩：cal=static·exp(α·Σw·ln(meas/static))",
            lambda_=kc.LAMBDA,
            bandwidth_selection=sel,
            declared_bands={q: kc.DECLARED_BANDS[q] for q in kc.QUANTITIES},
            loo=loo,
            loo_max_pct={q: loo["quantities"][q]["calibrated_max_abs_pct"] for q in kc.QUANTITIES},
            static_loo_max_pct={q: loo["quantities"][q]["static_max_abs_pct"] for q in kc.QUANTITIES},
            guards=checks_guard,
        ),
        design=dict(
            grid=dict(static=static_stats, calibrated=cal_stats,
                      n_verdict_flip=len(flips),
                      flip_t_values=sorted({p.design.t_pm for p in flips}),
                      flip_arc_range=[min(p.design.pole_arc for p in flips),
                                      max(p.design.pole_arc for p in flips)] if flips else None),
            static_top1=dict(design=_design_point(sta_order[0].design),
                             bg_t=sta_order[0].bg_t, bemf_v=sta_order[0].bemf_v,
                             imax_a=sta_order[0].imax_a, eta=sta_order[0].eta,
                             min_margin=sta_order[0].min_margin),
            calibrated_top10=top_rows,
            recovery=dict(e21=e21, e27=e27),
            map=dict(static_feasible=[[p.design.t_pm, p.design.pole_arc, p.design.cps,
                                       p.design.skew_slot] for p in static_preds],
                     calibrated_feasible=[[p.design.t_pm, p.design.pole_arc, p.design.cps,
                                           p.design.skew_slot] for p in feasible],
                     flips=[[p.design.t_pm, p.design.pole_arc] for p in flips]),
        ),
        acquisition=dict(
            rule="P1 判决翻转(静态FAIL→校准PASS)裕度最高；P2 校准后 robust Top-1；"
                 "P3 距现有真机证据最远；均排除已测设计",
            picks=plan,
        ),
        before_after=ba,
        verdict=verdict,
        boundaries=[
            "P1/P2 选点当前均未跑 401 点真机：校准预测仍不是 FEA 结论",
            "残差层只修系统偏差；h 由 6 个点 LOO 规则选，存在数据窥探风险",
            "只用空载磁路证据；转矩由校准 BEMF→Kt 派生，P_pm/P_stray 未建模",
            "声明误差带 GUARD_* 未放宽；校准 LOO 误差只作报告",
            "E18 槽型轴证据按 E19 声明不进入 Bg/BEMF 残差",
            "η 仍为上界估计，不是验收值",
        ],
    )


def print_report(out: dict) -> None:
    print("E31 闭环设计智能体 — %s  verdict=%s" % (out["date"], out["verdict"]))
    print("语料：%d 个空载 401 点真机" % len(out["corpus"]))
    cal = out["calibration"]
    sel = cal["bandwidth_selection"]
    print("校准：h=%.1f (λ=%.2f)  [按 LOO 规则选择]" % (sel["selected_h"], cal["lambda_"]))
    for q in kc.QUANTITIES:
        print("  LOO %-8s 静态 %.3f%% → 校准 %.3f%%  声明带 ±%.3f%%"
              % (q, cal["static_loo_max_pct"][q], cal["loo_max_pct"][q],
                 cal["declared_bands"][q] * 100))
    g = out["design"]["grid"]
    print("反解：静态可行 %d → 校准可行 %d；判决翻转 %d 点（t=%s）"
          % (g["static"]["n_feasible"], g["calibrated"]["n_feasible"],
             g["n_verdict_flip"], g["flip_t_values"]))
    t1 = out["design"]["calibrated_top10"][0]
    print("Top-1（校准 robust）：t=%.2f arc=%.2f cps=%d skew=%.2f  Bg=%.4f BEMF=%.2f "
          "Imax=%.3f η=%.4f margin=%.4f"
          % (t1["design"]["t_pm"], t1["design"]["pole_arc"], t1["design"]["cps"],
             t1["design"]["skew_slot"], t1["bg_t"], t1["bemf_v"], t1["imax_a"],
             t1["eta"], t1["min_margin"]))
    for label in ("e21", "e27"):
        r = out["design"]["recovery"][label]
        print("  %s 复现：in-sample %s (Bg %+.2f%% BEMF %+.2f%% T %+.2f%%) | "
              "LOO %s (Bg %+.2f%% BEMF %+.2f%% T %+.2f%%)"
              % (label.upper(), r["in_sample"]["verdict"],
                 r["in_sample"]["errors_pct"]["bg_pct"],
                 r["in_sample"]["errors_pct"]["bemf_pct"],
                 r["in_sample"]["errors_pct"]["torque_pct"],
                 r["loo"]["verdict"], r["loo"]["errors_pct"]["bg_pct"],
                 r["loo"]["errors_pct"]["bemf_pct"], r["loo"]["errors_pct"]["torque_pct"]))
    oos = out["before_after"]["e27_out_of_sample"] or {}
    if oos:
        print("E27 事前 out-of-sample 预测：Bg %+.2f%% (静态 %+.2f%%)  BEMF %+.2f%% (静态 %+.2f%%)"
              % (oos["bg"]["calibrated_err_pct"], oos["bg"]["static_err_pct"],
                 oos["bemf"]["calibrated_err_pct"], oos["bemf"]["static_err_pct"]))
    b = out["before_after"]["pre_e27"]
    a = out["before_after"]["with_e27"]
    print("E27 入库前→后：可行 %d→%d；Top-1 极弧 %.2f→%.2f"
          % (b["n_feasible"], a["n_feasible"],
             b["top1"]["design"]["pole_arc"] if b["top1"] else float("nan"),
             a["top1"]["design"]["pole_arc"] if a["top1"] else float("nan")))
    print("\n下一批 FEA 验证计划：")
    for pk in out["acquisition"]["picks"]:
        print("  P%d %s\n     设计 t=%.2f arc=%.2f cps=%d skew=%.2f | Bg=%.4f BEMF=%.2f "
              "Imax=%.3f margin=%.4f static=%s"
              % (pk["rank"], pk["reason"], pk["design"]["t_pm"], pk["design"]["pole_arc"],
                 pk["design"]["cps"], pk["design"]["skew_slot"], pk["bg_t"],
                 pk["bemf_v"], pk["imax_a"], pk["min_margin"], pk["static_verdict"]))
        print("     %s" % pk["command"])


def _plot(out: dict) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover
        print("matplotlib 不可用，跳过画图：%s" % exc)
        return
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    os.makedirs(FIG_DIR, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))

    # panel 1: LOO max error static vs calibrated
    cal = out["calibration"]
    qs = list(kc.QUANTITIES)
    x = list(range(len(qs)))
    sta = [cal["static_loo_max_pct"][q] for q in qs]
    cadv = [cal["loo_max_pct"][q] for q in qs]
    band = [cal["declared_bands"][q] * 100 for q in qs]
    axes[0].bar([i - 0.18 for i in x], sta, width=0.34, label="静态 E26", color="#999999")
    axes[0].bar([i + 0.18 for i in x], cadv, width=0.34, label="校准 E31", color="#2ca02c")
    for i, b in enumerate(band):
        axes[0].plot([i - 0.4, i + 0.4], [b, b], color="#d62728", ls="--", lw=1.2)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(qs, fontsize=8)
    axes[0].set_ylabel("LOO 最大绝对误差 (%)")
    axes[0].set_title("LOO 误差：静态 vs 校准（红虚线=声明带）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3, axis="y")

    # panel 2: feasible map t vs arc
    m = out["design"]["map"]
    if m["static_feasible"]:
        axes[1].scatter([p[0] for p in m["static_feasible"]],
                        [p[1] for p in m["static_feasible"]],
                        s=10, c="#bbbbbb", label="静态可行", alpha=0.8)
    if m["calibrated_feasible"]:
        axes[1].scatter([p[0] for p in m["calibrated_feasible"]],
                        [p[1] for p in m["calibrated_feasible"]],
                        s=10, c="#2ca02c", label="校准可行", alpha=0.6)
    if m["flips"]:
        axes[1].scatter([p[0] for p in m["flips"]], [p[1] for p in m["flips"]],
                        s=14, c="#d62728", marker="x", label="判决翻转")
    obs = [p for p in out["corpus"] if p["design"]["cps"] == 7 and
           p["design"]["skew_slot"] == 0.75]
    if obs:
        axes[1].scatter([p["design"]["t_pm"] for p in obs],
                        [p["design"]["pole_arc"] for p in obs],
                        s=80, marker="*", c="#1f77b4", label="已测真机(cps7/skew.75)")
    picks = out["acquisition"]["picks"]
    if picks:
        p1 = picks[0]
        axes[1].scatter([p1["design"]["t_pm"]], [p1["design"]["pole_arc"]],
                        s=90, marker="D", facecolors="none", edgecolors="#9467bd",
                        label="P1 校准闸门新增点")
    t1 = out["design"]["calibrated_top10"][0]["design"]
    axes[1].scatter([t1["t_pm"]], [t1["pole_arc"]], s=100, marker="s",
                    facecolors="none", edgecolors="#ff7f0e", label="Top-1 校准")
    axes[1].set_xlabel("t_pm (mm)")
    axes[1].set_ylabel("pole_arc")
    grid = out["design"]["grid"]
    axes[1].set_title("可行域：静态(%d) vs 校准(%d) 与选点"
                      % (grid["static"]["n_feasible"], grid["calibrated"]["n_feasible"]),
                      fontsize=9)
    axes[1].legend(fontsize=6, loc="best")
    axes[1].grid(alpha=0.3)

    # panel 3: E21/E27 recovery errors static vs calibrated (LOO)
    labels = []
    sta_e, cal_e = [], []
    for key in ("e21", "e27"):
        r = out["design"]["recovery"][key]
        for errk, lab in (("bg_pct", "Bg"), ("bemf_pct", "BEMF"),
                          ("torque_pct", "T"), ("imax_pct", "Imax")):
            labels.append("%s-%s" % (key.upper(), lab))
            sta_e.append(r["loo"]["static_errors_pct"][errk])
            cal_e.append(r["loo"]["errors_pct"][errk])
    xx = list(range(len(labels)))
    axes[2].bar([i - 0.18 for i in xx], sta_e, width=0.34, color="#999999", label="静态")
    axes[2].bar([i + 0.18 for i in xx], cal_e, width=0.34, color="#2ca02c", label="校准(LOO)")
    axes[2].axhline(0, color="k", lw=0.6)
    axes[2].set_xticks(xx)
    axes[2].set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
    axes[2].set_ylabel("相对真机误差 (%)")
    axes[2].set_title("E21/E27 真机复现：LOO 校准 vs 静态", fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E31 闭环自校准设计智能体（%s）" % out["date"], fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def run(out: dict | None = None) -> dict:
    out = build() if out is None else out
    os.makedirs(os.path.dirname(JSON_PATH), exist_ok=True)
    with open(JSON_PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    _plot(out)
    print_report(out)
    print("\n写出: %s" % os.path.relpath(JSON_PATH, _HERE))
    print("图:    %s" % os.path.relpath(FIG_PATH, _HERE))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E31 闭环自校准设计智能体")
    ap.add_argument("--show", action="store_true", help="构建并打印报告摘要（不写文件）")
    ap.add_argument("--plan", type=int, default=None, help="打印下一批 FEA 计划条数")
    ap.add_argument("--run", action="store_true", help="写证据 JSON + 图")
    ap.add_argument("--ingest", default=None, help="新真机证据入库（空载磁场 schema）")
    args = ap.parse_args(argv)
    if args.ingest:
        res = kc.ingest_evidence(args.ingest)
        print("ingest: %s → %s（%s）" % (res["point"]["name"], res["status"],
                                       res["point"]["source"]))
        if res["status"] == "added":
            out = build()
            print_report(out)
        return 0
    if args.run:
        out = run()
        return 0 if out["verdict"] == "PASS" else 1
    out = build()
    print_report(out)
    if args.plan is not None:
        corpus = kc.load_corpus()
        h = kc.select_bandwidth(corpus)["selected_h"]
        feasible, _ = feasible_designs(ds.Spec(), corpus, h)
        picks = acquisition(feasible, corpus, h, n=args.plan)
        print("\n计划（%d 条）：" % len(picks))
        for pk in picks:
            print(" P%d t=%.2f arc=%.2f cps=%d skew=%.2f  %s"
                  % (pk["rank"], pk["design"]["t_pm"], pk["design"]["pole_arc"],
                     pk["design"]["cps"], pk["design"]["skew_slot"], pk["command"]))
    return 0 if out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
