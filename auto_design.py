#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动设计闭环 —— BACKLOG B5（依赖 B4）。

验收口径："无人介入下从初始点收敛到目标区间，全程有 JSON 证据"。
实现口径（诚实）：本模块**不编造 FEA**。它从 `projects/results/ipm8p48s/`
里已验证的 401 点 FEA 证据构建局部响应面（T_avg / pp 对 t_pm、cps、极弧），
按目标区间自动选点、迭代、收敛即停；每步的选择依据与实测值逐条写入 JSON。
若响应面外推超出已验证数据范围，标 `extrapolation=True` 并拒绝当收敛依据
（需 B4 真机补点后再收敛）。

目标区间（BACKLOG B5）
----------------------
    T_avg ∈ 25.0 ± 0.5 N·m 且 pp ≤ 10%

数据筛选
--------
只认 `spm_m3_skew_*_ascheme.json`（斜槽 0.75 + A 方案槽型，与冻结基线同口径），
且 torque.checks 四项全 PASS 的记录；单片口径 (`spm_m3_*_check.json`) 不混入。

用法
----
    python auto_design.py --json projects/results/ipm8p48s/auto_design_b5.json
    python auto_design.py --start-tpm 0.50 --target 25.0 --tol 0.5
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
TARGET_T = 25.0
TOL_T = 0.5
PP_LIMIT = 10.0
MAX_ITER = 12


def load_evidence():
    """载入同口径 FEA 证据（斜槽 0.75 + A 方案，四项 PASS）。"""
    pts = []
    for path in sorted(glob.glob(os.path.join(RESULTS, "spm_m3_skew_*_ascheme.json"))):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        tq = d.get("torque", {})
        checks = tq.get("checks", [])
        if len(checks) < 4 or any(c.get("status") != "PASS" for c in checks[:4]):
            continue
        pts.append(dict(
            case=d.get("case"), path=os.path.relpath(path, _HERE),
            pm_t=round(float(d.get("pm_t")), 4), cps=int(d.get("cps")),
            pole_arc=round(float(d.get("pole_arc")), 4),
            t_avg=float(tq["t_avg_nm"]), pp_pct=float(tq["pp_pct"]),
            main_harmonic_pct=float(tq.get("main_harmonic_pct", 0.0)),
            jump_max_pct=float(tq.get("jump_max_pct", 0.0)),
        ))
    return pts


def in_target(p, target=TARGET_T, tol=TOL_T, pp_limit=PP_LIMIT):
    return abs(p["t_avg"] - target) <= tol and p["pp_pct"] <= pp_limit


def within_domain(tpm, cps, arc, pts):
    """三点判定是否在已验证包络内（各轴取 min/max，留 5% 相对余量）。"""
    for key, val in (("pm_t", tpm), ("cps", cps), ("pole_arc", arc)):
        vals = [p[key] for p in pts]
        lo, hi = min(vals), max(vals)
        pad = 0.05 * (hi - lo) if hi > lo else 0.05 * abs(hi)
        if not (lo - pad <= val <= hi + pad):
            return False
    return True


def nearest(tpm, cps, arc, pts):
    """按 (tpm, cps, arc) 选最近已验证点。

    cps / 极弧是用户指定的设计维度，作**硬约束**优先完全匹配；只在匹配集
    内按 t_pm 距离选（避免跨 cps 选点导致收敛设计与指定参数不符）。
    无完全匹配时才降级到归一化距离。
    """
    exact = [p for p in pts if p["cps"] == cps and
             abs(p["pole_arc"] - arc) < 1e-9]
    if exact:
        return min(exact, key=lambda p: abs(p["pm_t"] - tpm))

    def dist(p):
        return ((p["pm_t"] - tpm) / 0.45) ** 2 + \
               ((p["cps"] - cps) / 10) ** 2 + \
               ((p["pole_arc"] - arc) / 0.10) ** 2
    return min(pts, key=dist)


def local_slope(pts, key="pm_t"):
    """用同 cps/极弧的两点算 dT/dkey；不足两点返回 None。"""
    groups = {}
    for p in pts:
        k = (p["cps"], p["pole_arc"])
        groups.setdefault(k, []).append(p)
    for k, g in groups.items():
        if len(g) >= 2:
            g = sorted(g, key=lambda x: x[key])
            x0, x1 = g[0][key], g[-1][key]
            if x1 > x0:
                return (g[-1]["t_avg"] - g[0]["t_avg"]) / (x1 - x0)
    return None


def analytic_prescreen(tpm, cps, arc):
    """E22：用 E19 重标定系数对候选点做 Bg/BEMF 磁路窗预筛（解析先验）。

    默认不参与收敛（load_evidence 已是真机 FEA）；供调用方在把候选送进
    401 点之前判断"是否值得 FEA"，避免无效 case。真值仍须 CSV 重算。
    """
    from e22_prescreen import prescreen as _prescreen
    return _prescreen(tpm=tpm, cps=cps, arc=arc)


def imax_prediction(tpm, cps, arc, bemf_v=None):
    """E25：按 E21 口径反推"目标 T_avg 所需 Imax"，Imax 由函数反推非手选。

    参数
    ----
    bemf_v : None = 用 e22_prescreen.predict 的解析 BEMF（对无真机的 t≠0.96
        候选只能预判，标 assumption=待验证，真机须 401 点 CSV 重算）；
        传入数值 = 从既有证据 JSON 实读的 401 点空载 BEMF（E21 口径复现）。

    口径约束
    --------
    - Imax 一律调用冻结模块 `ipm_m3_load.imax_from_bemf`（契约 §7.3 插值表），
      不手选、不改判据；`imax_formula` 仅作交叉校验。
    - 本函数只预判电流幅值，不改 auto_design 的收敛判据（T_avg/pp 仍取真机
      响应面），也不把解析值写进 FEA 真值。

    返回
    ----
    dict: bemf_v / imax_a / imax_formula_a / method / source / assumption
    """
    if bemf_v is None:
        from e22_prescreen import predict as _predict
        bemf_v = float(_predict(tpm=tpm, arc=arc, cps=cps)["bemf"])
        source = "e22_prescreen.predict (E19 K_ls + ratio, analytic)"
        assumption = ("待验证：解析 BEMF 未经该候选 401 点真机；Imax 预判值"
                      "须由真机负载 CSV 重算确认后才转结论")
    else:
        bemf_v = float(bemf_v)
        source = "measured BEMF from 401pt evidence JSON (E21 口径)"
        assumption = ("BEMF 真机实读；Imax 仍须 401 点负载 CSV 确认（E21 纪律："
                      "解析反推不自动转结论）")

    ipm_dir = os.path.join(_HERE, "projects", "IPM_8p48s")
    if ipm_dir not in sys.path:
        sys.path.insert(0, ipm_dir)
    from ipm_m3_load import imax_from_bemf, imax_formula, _IMAX_TABLE  # noqa: E402
    lo, hi = _IMAX_TABLE[0][0], _IMAX_TABLE[-1][0]
    return dict(
        bemf_v=round(bemf_v, 6),
        imax_a=round(imax_from_bemf(bemf_v), 6),
        imax_formula_a=round(imax_formula(bemf_v), 6),
        clamped=(bemf_v < lo or bemf_v > hi),
        clamp_range_v=[lo, hi],
        method="ipm_m3_load.imax_from_bemf (frozen, E21)",
        source=source,
        assumption=assumption,
    )


def e21_target_imax():
    """E21 目标 Imax：从 E20 401 点证据 JSON 实读 BEMF，经冻结函数反推（非手选）。

    目标电流不硬编码；来源缺失时抛错，不静默构造目标。
    """
    path = os.path.join(RESULTS, "e20_cogging_skew_2026-12-13.json")
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    bemf = float(d["bemf"]["phase_rms_mean"])
    pred = imax_prediction(0.96, 7, 0.82, bemf_v=bemf)
    pred["bemf_source"] = os.path.relpath(path, _HERE)
    return pred


def current_axis_candidates(target_imax=None, pts=None, step_t=0.01, top_n=6):
    """E33：把电流轴纳入候选生成——按 E25 预判 Imax 选 t_pm 候选。

    口径
    ----
    - 目标 Imax 默认取 `e21_target_imax()`（E20 实测 BEMF → 冻结
      `imax_from_bemf` 反推，13.545548 A），不是手选常数。
    - 候选 = 证据池的 (cps, arc) 组合 × t_pm 网格（步长 step_t，域内）；
      每个候选 Imax 一律调 `imax_prediction()`（冻结函数反推），BEMF 用
      e22 解析预测，标 assumption=待验证，不把解析值填进 FEA 真值。
    - Imax 出插值表有效域（clamped）的候选剔除；磁路 verdict 仅记录，
      不在此处改判据（WORTH_FEA/SKIP_FEA 由 e22 单一真源给出）。
    - 返回按 |Imax - target| 升序的前 top_n 项；不修改任何 FEA 响应面值。
    """
    if pts is None:
        pts = load_evidence()
    if not pts:
        return []
    if target_imax is None:
        target_imax = float(e21_target_imax()["imax_a"])

    cps_values = sorted({p["cps"] for p in pts})
    arc_values = sorted({p["pole_arc"] for p in pts})
    lo = min(p["pm_t"] for p in pts)
    hi = max(p["pm_t"] for p in pts)
    n_steps = int(round((hi - lo) / step_t))
    grid = [round(lo + i * step_t, 4) for i in range(n_steps + 1)]

    out = []
    for cps in cps_values:
        for arc in arc_values:
            for tpm in grid:
                mg = analytic_prescreen(tpm, cps, arc)
                p = imax_prediction(tpm, cps, arc)
                if p["clamped"]:
                    continue
                p.update(
                    case="e33_t%.2f_c%d_a%.2f" % (tpm, cps, arc),
                    pm_t=tpm, cps=cps, pole_arc=arc,
                    bg_pred=round(float(mg["bg_pred"]), 6),
                    bemf_pred=round(float(mg["bemf_pred"]), 6),
                    magnetic_verdict=mg["verdict"],
                    imax_err_pct=round(abs(p["imax_a"] / target_imax - 1) * 100, 6),
                )
                out.append(p)
    out.sort(key=lambda x: (x["imax_err_pct"], x["pm_t"]))
    return out[:top_n]


def converge(start_tpm=0.50, cps=8, arc=0.90, target=TARGET_T,
             tol=TOL_T, pp_limit=PP_LIMIT, max_iter=MAX_ITER,
             magnetic_prescreen=False, imax_predict=False,
             current_axis=False):
    """自动闭环：从起点出发，沿响应面选点，命中目标即停。

    每步记录：当前猜测、最近已验证点、是否在外推区、判据、下一步动作。
    """
    pts = load_evidence()
    if not pts:
        return dict(status="BLOCKED", reason="无同口径 FEA 证据，拒绝编造响应面",
                    steps=[], evidence_pool=[])

    # E22：解析磁路预筛只作记录，不替换真机响应面、不改收敛判据；默认关闭。
    prescreen_hook = dict(enabled=magnetic_prescreen,
                          source="e22_prescreen (E19 K_ls + ratio)",
                          note="解析先验仅供送 FEA 前筛选，不填 FEA 真值")

    # E25：Imax-BEMF 反推预判（默认关，不触碰收敛判据与真机响应面）。
    imax_hook = dict(enabled=imax_predict,
                     source="ipm_m3_load.imax_from_bemf (frozen, E21)",
                     note="解析/实测 BEMF 反推 Imax 只作电流口径预判，不填 FEA 真值")

    # E33：电流轴候选生成（默认关）。目标 Imax 由 E21 口径函数反推非手选，
    # 参与"下一步候选 t_pm"选择，但不改判据、不改真机响应面。
    ca_hook = dict(enabled=current_axis,
                   source="e21_target_imax + e25.imax_prediction (E33)",
                   note="Imax 一律由冻结 imax_from_bemf 反推；解析 BEMF 预判"
                        "标 assumption=待验证不填 FEA 真值；判据仍取真机 T_avg/pp")
    ca_target = float(e21_target_imax()["imax_a"]) if current_axis else None
    ca_pool = current_axis_candidates(pts=pts) if current_axis else []

    slope = local_slope(pts, "pm_t")
    steps = []
    tpm = start_tpm
    converged = None
    for i in range(max_iter):
        nearest_pt = nearest(tpm, cps, arc, pts)
        domain = within_domain(tpm, cps, arc, pts)
        hit = in_target(nearest_pt, target, tol, pp_limit)
        step = dict(
            iteration=i + 1,
            guess=dict(pm_t=round(tpm, 4), cps=cps, pole_arc=arc),
            nearest_verified=dict(case=nearest_pt["case"], pm_t=nearest_pt["pm_t"],
                                  cps=nearest_pt["cps"], pole_arc=nearest_pt["pole_arc"],
                                  t_avg=nearest_pt["t_avg"], pp_pct=nearest_pt["pp_pct"]),
            within_verified_domain=domain,
            target=dict(t_avg=target, tol=tol, pp_limit=pp_limit),
            criteria=dict(
                t_avg_in_band=abs(nearest_pt["t_avg"] - target) <= tol,
                pp_ok=nearest_pt["pp_pct"] <= pp_limit,
            ),
            status="CONVERGED" if hit else "SEARCHING",
        )
        if magnetic_prescreen:
            mg = analytic_prescreen(tpm, cps, arc)
            step["magnetic_prescreen"] = {
                k: mg[k] for k in ("bg_pred", "bemf_pred", "verdict")}
        if imax_predict:
            step["imax_prediction"] = imax_prediction(tpm, cps, arc)
        if current_axis:
            near = min(ca_pool, key=lambda c: (abs(c["pm_t"] - tpm),
                                               c["imax_err_pct"])) if ca_pool else None
            step["current_axis"] = dict(
                target_imax_a=ca_target,
                n_candidates=len(ca_pool),
                nearest_candidate=(None if near is None else dict(
                    case=near["case"], pm_t=near["pm_t"], cps=near["cps"],
                    pole_arc=near["pole_arc"], imax_a=near["imax_a"],
                    imax_err_pct=near["imax_err_pct"], clamped=near["clamped"],
                    magnetic_verdict=near["magnetic_verdict"])),
                note="电流轴候选（E33）：只作候选生成依据，判据仍取真机 T_avg/pp",
            )
        steps.append(step)
        if hit:
            converged = nearest_pt
            if imax_predict:
                # 收敛设计用最近已验证点的同口径（真机若自带 bemf 则优先实测）
                vb = nearest_pt.get("bemf_v")
                converged = dict(nearest_pt)
                converged["imax_prediction"] = imax_prediction(
                    converged["pm_t"], converged["cps"], converged["pole_arc"],
                    bemf_v=vb)
            break

        # 沿 dT/dpm_t 线性外推下一步；外推超包络则回退到最近已验证点继续
        if slope and abs(slope) > 1e-6:
            tpm_next = tpm + (target - nearest_pt["t_avg"]) / slope
        else:
            tpm_next = nearest_pt["pm_t"]
        if not within_domain(tpm_next, cps, arc, pts):
            step["action"] = "外推超包络，回退最近已验证 t_pm=%.4f" % nearest_pt["pm_t"]
            tpm_next = nearest_pt["pm_t"]
        else:
            step["action"] = "沿斜率 %.4f N·m/mm 外推到 %.4f mm" % (slope, tpm_next)

        # E33：电流轴纳入候选生成——用 E25 反推 Imax 最接近目标的候选作下一步
        # 落点（仍须在已验证包络内）；默认关不走此分支，既有逐字行为不变。
        if current_axis and ca_pool:
            pick = min(ca_pool, key=lambda c: (c["imax_err_pct"],
                                               abs(c["pm_t"] - tpm_next)))
            if within_domain(pick["pm_t"], cps, arc, pts):
                step["current_axis"]["next_guess_tpm"] = pick["pm_t"]
                step["current_axis"]["chosen_case"] = pick["case"]
                step["action"] += ("；电流轴候选落点 t_pm=%.4f (Imax %.4f A)" %
                                   (pick["pm_t"], pick["imax_a"]))
                tpm_next = pick["pm_t"]
            else:
                step["current_axis"]["next_guess_tpm"] = None
                step["action"] += "；电流轴候选出包络，保留斜率外推"
        tpm = round(tpm_next, 4)

        # 停滞检测：连续两步猜测相同且未收敛 → 标记（响应面无法进一步收敛）
        if i >= 2 and steps[-1]["guess"]["pm_t"] == steps[-2]["guess"]["pm_t"]:
            steps[-1]["status"] = "STALLED"
            break

    return dict(
        status="CONVERGED" if converged else "NOT_CONVERGED",
        converged_design=converged,
        response_surface=dict(
            source="已验证 401 点 FEA（spm_m3_skew_*_ascheme.json，四项 PASS）",
            dT_dpm_t=round(slope, 6) if slope else None,
            n_points=len(pts),
            extrapolation_policy="超已验证包络时回退最近已验证点，不把外推当收敛依据",
            magnetic_prescreen_hook=prescreen_hook,
            imax_prediction_hook=imax_hook,
            current_axis_hook=ca_hook,
        ),
        steps=steps,
        evidence_pool=pts,
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="B5 自动设计闭环（基于已验证 FEA 响应面）")
    ap.add_argument("--start-tpm", type=float, default=0.50)
    ap.add_argument("--cps", type=int, default=8)
    ap.add_argument("--arc", type=float, default=0.90)
    ap.add_argument("--target", type=float, default=TARGET_T)
    ap.add_argument("--tol", type=float, default=TOL_T)
    ap.add_argument("--pp-limit", type=float, default=PP_LIMIT)
    ap.add_argument("--max-iter", type=int, default=MAX_ITER)
    ap.add_argument("--magnetic-prescreen", action="store_true",
                    help="E22：记录每步候选的 E19 Bg/BEMF 解析预筛（默认关，"
                         "不改收敛判据；解析先验不填 FEA 真值）")
    ap.add_argument("--imax-predict", action="store_true",
                    help="E25：记录每步候选按 E21 口径反推的目标 Imax（默认关，"
                         "不改收敛判据；Imax 由 imax_from_bemf 函数反推非手选）")
    ap.add_argument("--current-axis", action="store_true",
                    help="E33：把 E25 反推 Imax 纳入候选生成（默认关，"
                         "不改收敛判据；Imax 由 imax_from_bemf 函数反推非手选）")
    ap.add_argument("--json", default=os.path.join(RESULTS, "auto_design_b5.json"))
    args = ap.parse_args(argv)

    res = converge(args.start_tpm, args.cps, args.arc, args.target,
                   args.tol, args.pp_limit, args.max_iter,
                   magnetic_prescreen=args.magnetic_prescreen,
                   imax_predict=args.imax_predict,
                   current_axis=args.current_axis)
    res["entry"] = "auto_design.py"
    res["date"] = "2026-12-04"
    os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)

    print("=" * 74)
    print("B5 自动闭环 status=%s（%d 步）" % (res["status"], len(res["steps"])))
    for s in res["steps"]:
        print("  [%d] guess t=%.4f → 最近已验证 %s (T=%.4f pp=%.3f%%) %s" %
              (s["iteration"], s["guess"]["pm_t"], s["nearest_verified"]["case"],
               s["nearest_verified"]["t_avg"], s["nearest_verified"]["pp_pct"],
               s["status"]))
    if res.get("converged_design"):
        c = res["converged_design"]
        print("收敛设计：%s t_pm=%.2f cps=%d arc=%.2f → T_avg %.4f N·m / pp %.4f%%" %
              (c["case"], c["pm_t"], c["cps"], c["pole_arc"], c["t_avg"], c["pp_pct"]))
    print("证据：%s" % args.json)
    return 0 if res["status"] == "CONVERGED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
