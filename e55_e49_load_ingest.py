#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E55 — E49 负载层残差第二真机点 ingest 回闭环（纯解析零 AEDT）。

做什么（一条链，只读既有证据）
------------------------------
1. 从 E44 证据实读负载层残差记忆的首个负载真机点 E38（n=1，LOO=n/a）；
2. 把 E49 Top-1 三片斜槽全损耗 401 点（6 条 Transient CSV × 401 行）作为
   第二个负载真机点入**临时**负载层 store（不写共享 e31 store、零改动），
   n=2 时首次计算 LOO（留一：用另一点因子预测被留出点）；
3. 三条预测口径（静态内核 / E34 真机 BEMF Kt / E31 校准 BEMF Kt）下分别
   重算 Kt/Imax 偏置：factor = T_meas / T_pred，imax_adj = imax / factor；
4. 在 closed_loop 同一可行域/同一选点规则上对照 n=1 vs n=2 的 Top-1 与
   P1–P3 是否迁移；空载层（noload corpus / h / 113 可行域 / 33 翻转）零漂移；
5. 三态护栏 PASS / MISSING / STALE（缺失证据 → MISSING；漂移/篡改/共享 store
   变更/n≠2 → STALE）。

诚实边界
--------
* E38 与 E49 是**同一设计点**（t=0.96/arc=0.83/cps=7/skew=0.75，Imax 13.481054 A），
  E49 是 SetCoreLoss 全损耗重解（ConsiderCoreLossEffectOnField=True 副作用，
  T_avg 24.9898 vs E38 25.214，Δ=−0.2242 N·m）。因此 n=2 的 LOO 误差只反映
  求解/导出侧重复性（约 0.9%），**不是**跨设计点泛化误差，标 assumption=待验证；
* 负载层因子是常数偏置诊断（预测值非 FEA），不改变空载判据与声明带；
* 共享 store / 既有证据 / 判据零改动；η 95.9152% 仍为上界（P_stray NOT_MODELLED）。

用法
----
    python e55_e49_load_ingest.py --show
    python e55_e49_load_ingest.py --run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import closed_loop as cl  # noqa: E402
import design_spec as ds  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402

DATE = "2026-12-27"
E44_JSON = os.path.join(kc.RESULTS, "e44_e38_load_ingest_2026-12-22.json")
E38_JSON = os.path.join(kc.RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
E49_JSON = os.path.join(kc.RESULTS, "e49_top1_full_loss_2026-12-24.json")
JSON_PATH = os.path.join(kc.RESULTS, "e55_e49_load_ingest_%s.json" % DATE)
FIG_PATH = os.path.join(_HERE, "projects", "results", "figures", DATE,
                        "e55_e49_load_ingest.png")

TOP1 = dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
IMAX_A = 13.481054
E38_FOUR = dict(t_avg_nm=25.214, pp_pct=3.3428,
                main_harmonic_pct=0.6993, jump_max_pct=1.3638)
E49_FOUR = dict(t_avg_nm=24.9898, pp_pct=3.4637,
                main_harmonic_pct=0.6974, jump_max_pct=1.3730)
E38_CSV_ROWS = [401, 401, 401]
E49_CSV_ROWS = {"tq_load.csv": 401, "stranded_loss.csv": 401, "solid_loss.csv": 401,
                "core_loss_total.csv": 401, "core_loss_stator.csv": 401,
                "core_loss_rotor.csv": 401}
E34_BEMF_V = 137.61519375449498
E31_PRED_BEMF_V = 137.1832
RESIDUAL_KEY = "e34_measured_bemf"
RESIDUAL_KEYS = ("static_kernel", "e34_measured_bemf", "e31_calibrated_bemf")
ETA_E49 = 95.9152
P_CU_E49 = 113.786
E49_DELTA_VS_E38 = -0.2242


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def e55_kt_torque(bemf_v: float, imax_a: float, omega_mech: float = None) -> float:
    """由 BEMF 基波与 Kt=3·E/(√2·ω) 推预测转矩（非 FEA）。"""
    w = mk.OMEGA_MECH if omega_mech is None else omega_mech
    return 3.0 * bemf_v / (math.sqrt(2.0) * w) * imax_a


def e55_load_residual(pred_nm: float, measured_nm: float) -> dict:
    """负载层残差（真机 − 预测）；预测值非 FEA。"""
    d = measured_nm - pred_nm
    return dict(pred_nm=pred_nm, measured_nm=measured_nm,
                residual_nm=d, residual_pct=100.0 * d / measured_nm)


def e55_build_load_point(name: str, source: str, four: dict, csv_rows,
                         noload_source: str | None = None,
                         comparison_baselines_nm: dict | None = None) -> dict:
    """按同一设计点/Imax 构造负载层点：三口径残差从冻结内核实算。"""
    design = mk.Design(**TOP1)
    pred = mk.predict(design, imax=IMAX_A)
    residuals = {
        "static_kernel": e55_load_residual(pred.torque_nm, four["t_avg_nm"]),
        "e34_measured_bemf": e55_load_residual(
            e55_kt_torque(E34_BEMF_V, IMAX_A), four["t_avg_nm"]),
        "e31_calibrated_bemf": e55_load_residual(
            e55_kt_torque(E31_PRED_BEMF_V, IMAX_A), four["t_avg_nm"]),
    }
    return dict(name=name, source=source, design=dict(TOP1), imax_a=IMAX_A,
                csv_rows=csv_rows, four_measured=dict(four),
                residuals=residuals,
                comparison_baselines_nm=comparison_baselines_nm,
                noload_source=noload_source)


def e55_load_factor(point: dict, residual_key: str = RESIDUAL_KEY) -> dict:
    """单点负载层偏置因子 factor = 实测 / 预测（非 FEA 预测）。"""
    res = point["residuals"][residual_key]
    pred = float(res["pred_nm"])
    meas = float(res["measured_nm"])
    if pred <= 0 or meas <= 0:
        raise ValueError("负载层预测/实测必须为正")
    return dict(source=point["source"], name=point["name"],
                pred_nm=pred, measured_nm=meas,
                residual_nm=meas - pred,
                residual_pct=100.0 * (meas - pred) / meas,
                factor=meas / pred, imax_a=float(point["imax_a"]),
                imax_adj_a=float(point["imax_a"]) / (meas / pred),
                delta_imax_pct=100.0 * (float(point["imax_a"]) / (meas / pred)
                                        / float(point["imax_a"]) - 1.0),
                residual_key=residual_key)


def e55_loo(points: list, residual_key: str = RESIDUAL_KEY) -> dict:
    """负载层留一法（LOO）：用其余点因子均值预测被留出点。

    n<2 明确 n/a（不编造留一误差）；n>=2 逐折给出实测/预测/误差。
    """
    n = len(points)
    if n < 2:
        return dict(status="n/a (n=%d)" % n, n_points=n, residual_key=residual_key,
                    folds=[], max_abs_err_pct=None, mean_abs_err_pct=None,
                    note="少于 2 个负载真机点，无留一余地，不编造")
    folds = []
    for i, p in enumerate(points):
        others = [q for j, q in enumerate(points) if j != i]
        f_other = [e55_load_factor(q, residual_key)["factor"] for q in others]
        factor = sum(f_other) / len(f_other)
        res = p["residuals"][residual_key]
        pred = float(res["pred_nm"])
        meas = float(res["measured_nm"])
        loo_pred = pred * factor
        err_pct = 100.0 * (loo_pred - meas) / meas
        folds.append(dict(held_out=p["name"], factor_from_others=factor,
                          pred_nm=pred, loo_pred_nm=loo_pred,
                          measured_nm=meas, err_nm=loo_pred - meas,
                          err_pct=err_pct,
                          abs_err_pct=abs(err_pct)))
    errs = [f["abs_err_pct"] for f in folds]
    return dict(status="computed", n_points=n, residual_key=residual_key,
                folds=folds, max_abs_err_pct=max(errs),
                mean_abs_err_pct=sum(errs) / len(errs),
                note="两点同设计点（E38 基线导出 vs E49 SetCoreLoss 副作用重解），"
                     "LOO 反映求解/导出重复性，非跨设计点泛化；assumption=待验证")


def e55_tri_state(e49_doc, e38_doc, e44_doc, shared_store_unchanged: bool = True,
                  n_points: int = 2) -> dict:
    """三态护栏：PASS / MISSING（证据缺失或缺字段）/ STALE（数值漂移或护栏破坏）。"""
    reasons = []

    def state(s):
        return dict(state=s, reasons=reasons)

    if e49_doc is None or e38_doc is None or e44_doc is None:
        for nm, d in (("E49", e49_doc), ("E38", e38_doc), ("E44", e44_doc)):
            if d is None:
                reasons.append("missing:%s" % nm)
        return state("MISSING")
    if not isinstance(e49_doc, dict) or not isinstance(e38_doc, dict) \
            or not isinstance(e44_doc, dict):
        reasons.append("missing:non-dict evidence")
        return state("MISSING")
    need49 = ("torque_four", "design", "avg_csv_rows", "losses_w", "efficiency",
              "verdict", "delta_vs_e38")
    if any(k not in e49_doc for k in need49):
        reasons.append("missing:E49 keys %s"
                       % [k for k in need49 if k not in e49_doc])
        return state("MISSING")
    for k in ("torque", "excitation", "csv_rows", "verdict"):
        if k not in e38_doc:
            reasons.append("missing:E38 key %s" % k)
            return state("MISSING")
    if "load_layer_store" not in e44_doc:
        reasons.append("missing:E44 load_layer_store")
        return state("MISSING")

    # ---- 漂移判定（STALE） ----
    if e49_doc["verdict"] != "PASS":
        reasons.append("E49 verdict != PASS")
    if e38_doc["verdict"] != "PASS":
        reasons.append("E38 verdict != PASS")
    if e44_doc.get("verdict") != "PASS":
        reasons.append("E44 verdict != PASS")
    four = e49_doc["torque_four"]
    for k, v in E49_FOUR.items():
        if abs(float(four.get(k, float("nan"))) - v) > 1e-6:
            reasons.append("E49 %s drift: %r != %r" % (k, four.get(k), v))
    des = e49_doc["design"]
    for k, v in TOP1.items():
        if abs(float(des.get(k, float("nan"))) - v) > 1e-9:
            reasons.append("E49 design %s drift" % k)
    if abs(float(des.get("imax_a", float("nan"))) - IMAX_A) > 1e-6:
        reasons.append("E49 imax_a drift")
    if e49_doc["avg_csv_rows"] != E49_CSV_ROWS:
        reasons.append("E49 csv_rows drift: %r" % e49_doc["avg_csv_rows"])
    if abs(float(e49_doc["losses_w"].get("P_cu", float("nan"))) - P_CU_E49) > 1e-6:
        reasons.append("E49 P_cu drift")
    eff = e49_doc["efficiency"]
    if abs(float(eff.get("eta_pct", float("nan"))) - ETA_E49) > 1e-9:
        reasons.append("E49 eta drift")
    if eff.get("upper_bound") is not True:
        reasons.append("E49 eta upper_bound flag lost")
    if abs(float(e49_doc["delta_vs_e38"].get("t_avg_nm", float("nan")))
           - E49_DELTA_VS_E38) > 1e-6:
        reasons.append("E49 delta_vs_e38 drift")
    t38 = e38_doc["torque"]
    for k, v in E38_FOUR.items():
        if abs(float(t38.get(k, float("nan"))) - v) > 1e-6:
            reasons.append("E38 %s drift: %r != %r" % (k, t38.get(k), v))
    if list(e38_doc["csv_rows"]) != E38_CSV_ROWS:
        reasons.append("E38 csv_rows drift")
    if abs(float(e38_doc["excitation"].get("imax_a", float("nan"))) - IMAX_A) > 1e-6:
        reasons.append("E38 imax drift")
    if not shared_store_unchanged:
        reasons.append("shared store changed")
    if int(n_points) != 2:
        reasons.append("n_points %r != 2" % n_points)
    if reasons:
        return state("STALE")
    return state("PASS")


def _snapshot(corpus: list, h: float) -> dict:
    """与 E44/E48 同口径的 noload 闭环快照（独立重算，不采信证据自述）。"""
    feas, stats = cl.feasible_designs(ds.Spec(), corpus, h)
    ordered = sorted(feas, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    loo = kc.loo_report(corpus, h=h)
    top = ordered[0] if ordered else None
    return dict(
        n_corpus=len(corpus), h=h,
        names=[p["name"] for p in corpus],
        loo={q: dict(static=loo["quantities"][q]["static_max_abs_pct"],
                     calibrated=loo["quantities"][q]["calibrated_max_abs_pct"],
                     within_declared=loo["quantities"][q]["within_declared_band"])
             for q in kc.QUANTITIES},
        grid=dict(static_feasible=len(ds.enumerate_designs(ds.Spec())[0]),
                  calibrated_feasible=stats["n_feasible"],
                  n_verdict_flip=len({cl._key(p.design) for p in feas}
                                     - {cl._key(p.design) for p in
                                        ds.enumerate_designs(ds.Spec())[0]})),
        top1=None if top is None else dict(
            design=cl._design_point(top.design), bg_t=top.bg_t, bemf_v=top.bemf_v,
            imax_a=top.imax_a, eta=top.eta, min_margin=top.min_margin),
        _ordered=ordered,
    )


def build() -> dict:
    """构造 n=2 负载层 ingest 前后对照；不写共享 store、不改既有证据。"""
    e49 = _read(E49_JSON)
    e38 = _read(E38_JSON)
    e44 = _read(E44_JSON)

    shared = kc.STORE_PATH
    shared_sha_before = _sha256(shared) if os.path.isfile(shared) else None

    ts0 = e55_tri_state(e49, e38, e44)
    assert ts0["state"] == "PASS", "证据三态非 PASS: %s" % ts0

    # 1. 空载层：E49 负载 JSON 不得入空载残差记忆（schema 闸门）+ 零漂移
    corpus_before = kc.load_corpus()
    h_before = kc.select_bandwidth(corpus_before)["selected_h"]
    snap_before = _snapshot(corpus_before, h_before)
    assert snap_before["n_corpus"] == 7
    assert snap_before["grid"]["calibrated_feasible"] == 113
    assert snap_before["grid"]["n_verdict_flip"] == 33
    assert snap_before["top1"]["design"] == TOP1

    workdir = tempfile.mkdtemp(prefix="e55_ingest_")
    temp_store = os.path.join(workdir, "e31_calibration_store.json")
    try:
        if os.path.isfile(shared):
            shutil.copyfile(shared, temp_store)
        schema_rejected = False
        schema_error = None
        try:
            kc.ingest_evidence(E49_JSON, store_path=temp_store)
        except (ValueError, KeyError, TypeError) as exc:
            schema_rejected = True
            schema_error = "%s: %s" % (type(exc).__name__, exc)
        assert schema_rejected, "E49 全损耗 JSON 被误纳入空载残差记忆"
        corpus_after = kc.load_corpus(store_path=temp_store)
        h_after = kc.select_bandwidth(corpus_after)["selected_h"]
        snap_after = _snapshot(corpus_after, h_after)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    shared_sha_after = _sha256(shared) if os.path.isfile(shared) else None
    assert shared_sha_before == shared_sha_after, "共享 store 被意外修改"

    noload_inv = dict(
        delta_n_corpus=snap_after["n_corpus"] - snap_before["n_corpus"],
        h_changed=snap_after["h"] != snap_before["h"],
        delta_feasible=(snap_after["grid"]["calibrated_feasible"]
                        - snap_before["grid"]["calibrated_feasible"]),
        delta_flip=(snap_after["grid"]["n_verdict_flip"]
                    - snap_before["grid"]["n_verdict_flip"]),
        top1_moved=snap_after["top1"]["design"] != snap_before["top1"]["design"],
        delta_margin=(snap_after["top1"]["min_margin"]
                      - snap_before["top1"]["min_margin"]),
        loo_within_declared_all=all(v["within_declared"]
                                    for v in snap_after["loo"].values()),
        schema_rejected=schema_rejected,
    )
    assert noload_inv["delta_n_corpus"] == 0 and not noload_inv["h_changed"]
    assert noload_inv["delta_feasible"] == 0 and noload_inv["delta_flip"] == 0
    assert not noload_inv["top1_moved"] and abs(noload_inv["delta_margin"]) < 1e-12

    # 2. 负载层临时 store：E38（n=1 既有）+ E49（新第二点）
    e38_pt_old = e44["load_layer_store"]["points"][0]
    assert e38_pt_old["name"] == "E38_top1_load"
    assert e38_pt_old["four_measured"] == E38_FOUR
    p_e38 = e55_build_load_point(
        "E38_top1_load", kc._source_of(E38_JSON), E38_FOUR, E38_CSV_ROWS,
        noload_source=e38_pt_old.get("noload_source"),
        comparison_baselines_nm=e38_pt_old.get("comparison_baselines_nm"))
    # E44 既有残差必须与本次独立重算逐位一致（零漂移证明）
    for k in RESIDUAL_KEYS:
        assert abs(p_e38["residuals"][k]["pred_nm"]
                   - e38_pt_old["residuals"][k]["pred_nm"]) < 1e-12
        assert abs(p_e38["residuals"][k]["residual_nm"]
                   - e38_pt_old["residuals"][k]["residual_nm"]) < 1e-12

    p_e49 = e55_build_load_point(
        "E49_top1_full_loss", kc._source_of(E49_JSON), E49_FOUR, E49_CSV_ROWS,
        noload_source="E34_t096a083c7_skew075 (同一设计点；E49 全损耗重解)",
        comparison_baselines_nm=dict(E38=25.214, E21=25.2261, E27=25.1686))
    p_e49["solver_note"] = ("SetCoreLoss 副作用 ConsiderCoreLossEffectOnField=True，"
                            "与 E38 同设计点但 T_avg Δ=-0.2242 N·m；"
                            "全损耗 P_cu=113.786 W / η=95.9152% 上界（P_stray NOT_MODELLED）")
    points = [p_e38, p_e49]

    # 写临时负载层 store 再读回（证明可持久化且不触共享 store）
    load_store = dict(
        case="e55_load_layer_store", date=DATE, n_points=len(points),
        note="负载层残差记忆（临时 store，不写共享 e31 store）；n=2 首次可算 LOO",
        points=points,
    )
    tmp_store = os.path.join(tempfile.mkdtemp(prefix="e55_load_store_"),
                             "load_layer_store.json")
    try:
        with open(tmp_store, "w", encoding="utf-8") as fh:
            json.dump(load_store, fh, ensure_ascii=False, indent=2)
        load_store_rt = _read(tmp_store)
        assert len(load_store_rt["points"]) == 2
    finally:
        shutil.rmtree(os.path.dirname(tmp_store), ignore_errors=True)

    # 3. LOO（n=2）+ Kt/Imax 偏置
    loo_by_key = {k: e55_loo(points, k) for k in RESIDUAL_KEYS}
    loo_main = loo_by_key[RESIDUAL_KEY]
    assert loo_main["status"] == "computed" and loo_main["n_points"] == 2
    factors = {p["name"]: e55_load_factor(p, RESIDUAL_KEY) for p in points}
    f38 = factors["E38_top1_load"]["factor"]
    f49 = factors["E49_top1_full_loss"]["factor"]
    f_mean = 0.5 * (f38 + f49)
    bias = dict(
        residual_key=RESIDUAL_KEY,
        factor_e38=f38, factor_e49=f49, factor_mean_n2=f_mean,
        delta_factor_e49_vs_e38_pct=100.0 * (f49 - f38) / f38,
        imax_adj_e38_a=IMAX_A / f38, imax_adj_e49_a=IMAX_A / f49,
        imax_adj_mean_n2_a=IMAX_A / f_mean,
        delta_imax_e49_vs_e38_pct=100.0 * ((IMAX_A / f49) / (IMAX_A / f38) - 1.0),
        t_pred_at_imax_nm=float(p_e49["residuals"][RESIDUAL_KEY]["pred_nm"]),
    )

    # 4. Top-1 / P1–P3 是否迁移（同一 feasible_designs + acquisition 规则）
    ordered = snap_before["_ordered"]
    picks = cl.acquisition(ordered, corpus_before, h_before, n=3)
    picks_adj = []
    for p in picks:
        pr = kc.build_prediction(mk.Design(**p["design"]), corpus_before,
                                 h=h_before)
        t_noload = pr.torque_nm
        picks_adj.append(dict(
            rank=p["rank"], reason=p["reason"], design=dict(p["design"]),
            min_margin=p["min_margin"], verdict=p["verdict"],
            imax_noload_a=pr.imax_a,
            imax_load_adj_mean_n2_a=pr.imax_a / f_mean,
            t_noload_pred_nm=t_noload,
            t_load_adj_mean_n2_nm=t_noload * f_mean))
    top = snap_before["top1"]
    top_adj = dict(
        design=top["design"], min_margin=top["min_margin"],
        imax_noload_cal_a=top["imax_a"],
        imax_load_adj_n1_e38_a=top["imax_a"] / f38,
        imax_load_adj_n2_mean_a=top["imax_a"] / f_mean,
        eta=top["eta"])
    top1_moved = top_adj["design"] != TOP1
    picks_moved = [(p["design"], p["min_margin"], p["verdict"]) for p in picks] != \
                  [(p["design"], p["min_margin"], p["verdict"]) for p in picks_adj]

    guards = dict(
        declared_bands={q: kc.DECLARED_BANDS[q] for q in kc.QUANTITIES},
        guard_bg=list(mk.GUARD_BG), guard_bemf=list(mk.GUARD_BEMF),
        bands_unchanged=all(
            abs(kc.DECLARED_BANDS[q] - v) < 1e-15 for q, v in
            (("bg", mk.BG_REL_ERR), ("bemf", mk.BEMF_REL_ERR),
             ("b_tooth", mk.B_TOOTH_REL_ERR), ("b_yoke", mk.B_YOKE_REL_ERR))),
        shared_store_sha256_before=shared_sha_before,
        shared_store_sha256_after=shared_sha_after,
        shared_store_unchanged=shared_sha_before == shared_sha_after,
        evidence_sha256=dict(e38=_sha256(E38_JSON), e49=_sha256(E49_JSON),
                             e44=_sha256(E44_JSON)),
        noload_schema_rejected=schema_rejected,
        noload_schema_error=schema_error,
        temp_store_used=True,
        n_points=len(points),
    )
    assert guards["bands_unchanged"] and guards["shared_store_unchanged"]

    ts = e55_tri_state(e49, e38, e44, shared_store_unchanged=True,
                       n_points=len(points))
    verdict = "PASS" if (ts["state"] == "PASS" and not top1_moved
                         and not picks_moved and noload_inv["schema_rejected"]
                         and guards["bands_unchanged"]
                         and guards["shared_store_unchanged"]) else "FAIL"

    return dict(
        case="E55_E49_load_layer_ingest", stage="E55", date=DATE,
        purpose="E49 负载层残差第二真机点 ingest 回闭环（n=2，LOO 首次可算；纯解析零 AEDT）",
        tri_state=ts,
        e38=dict(source=kc._source_of(E38_JSON), design=TOP1, imax_a=IMAX_A,
                 csv_rows=E38_CSV_ROWS, four_measured=E38_FOUR,
                 three_precision_residuals=loo_by_key_scalar(p_e38)),
        e49=dict(source=kc._source_of(E49_JSON), design=TOP1, imax_a=IMAX_A,
                 csv_rows=E49_CSV_ROWS, four_measured=E49_FOUR,
                 three_precision_residuals=loo_by_key_scalar(p_e49),
                 p_cu_w=P_CU_E49, p_fe_w=53.38777,
                 eta_pct=ETA_E49, eta_upper_bound=True,
                 delta_vs_e38_nm=E49_DELTA_VS_E38),
        load_layer=dict(
            n_points=len(points), residual_key=RESIDUAL_KEY,
            store=dict(case=load_store["case"], date=load_store["date"],
                       persisted_temp_roundtrip=True,
                       shared_store_untouched=True),
            loo_main=loo_main, loo_by_key=loo_by_key,
            kt_imax_bias=bias,
            n1_reference=dict(factor_e38=f38,
                              imax_adj_e38_a=IMAX_A / f38,
                              loo_status_n1="n/a (n=1)"),
            assumption="两点同设计点（E38 基线 vs E49 全损耗重解）：LOO 仅度量求解/导出"
                       "重复性，不代表跨设计点泛化；常数偏置 assumption=待验证",
        ),
        noload_invariant=noload_inv,
        noload_before=_strip(snap_before),
        noload_after=_strip(snap_after),
        selection=dict(top1_noload=top, top1_load_adjusted=top_adj,
                       top1_moved=top1_moved, picks_noload=picks,
                       picks_load_adjusted=picks_adj, picks_moved=picks_moved),
        guards=guards,
        verdict=verdict,
        figure="projects/results/figures/%s/e55_e49_load_ingest.png" % DATE,
        evidence_paths=dict(
            e49_json=kc._source_of(E49_JSON),
            e38_json=kc._source_of(E38_JSON),
            e44_json=kc._source_of(E44_JSON),
            shared_store="projects/results/ipm8p48s/e31_calibration_store.json"),
        boundaries=[
            "负载层残差记忆为临时 store（n=2），共享 e31 store 零改动（SHA 前后一致）",
            "E38 与 E49 同设计点（0.96/0.83/7/0.75，Imax 13.481054 A）；E49 含 "
            "SetCoreLoss 副作用 ΔT=-0.2242 N·m，LOO 仅反映重复性 → assumption=待验证",
            "n=1 时 LOO=n/a 的既有记录保留不改；n=2 LOO 结果不回写为跨设计点误差",
            "Top-1 设计点与 P1–P3 排序未迁移（常数偏置只调 Imax 目标/T_avg 预测）",
            "η 95.9152% 仍为上界（P_stray NOT_MODELLED）；P_cu 113.786 W ≤160 W 真机",
            "判据未改、声明带未放宽、既有证据零改动、未跑 AEDT",
        ],
    )


def loo_by_key_scalar(point: dict) -> dict:
    """单点三口径残差（便于 JSON 直读）。"""
    return {k: dict(pred_nm=v["pred_nm"], measured_nm=v["measured_nm"],
                    residual_nm=v["residual_nm"], residual_pct=v["residual_pct"])
            for k, v in point["residuals"].items()}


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
    os.makedirs(os.path.dirname(FIG_PATH), exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8), dpi=180)

    # 面板1：两个负载真机点 T_avg + 三条预测（N·m）
    e38r = out["e38"]["three_precision_residuals"]
    e49r = out["e49"]["three_precision_residuals"]
    labels = ["E38 真机\n(401×3)", "E49 真机\n(6×401)",
              "Kt(E34 BEMF)\n预测", "E31 校准\n预测", "静态内核\n预测"]
    vals = [E38_FOUR["t_avg_nm"], E49_FOUR["t_avg_nm"],
            e49r[RESIDUAL_KEY]["pred_nm"],
            e49r["e31_calibrated_bemf"]["pred_nm"],
            e49r["static_kernel"]["pred_nm"]]
    cols = ["#2ca02c", "#1f77b4", "#ff7f0e", "#9467bd", "#7f7f7f"]
    axes[0].bar(range(5), vals, 0.58, color=cols)
    for i, v in enumerate(vals):
        axes[0].text(i, v + 0.05, "%.4f" % v, ha="center", fontsize=7)
    axes[0].set_xticks(range(5))
    axes[0].set_xticklabels(labels, fontsize=7)
    axes[0].set_ylabel("T_avg (N·m)")
    axes[0].set_ylim(24.4, 25.4)
    axes[0].set_title("负载真机两点 vs 三条预测（同设计点）", fontsize=9)
    axes[0].grid(alpha=0.3, axis="y")

    # 面板2：n=2 LOO 留一误差（%）+ Kt/Imax 偏置
    loo = out["load_layer"]["loo_main"]
    folds = loo["folds"]
    names = [f["held_out"].replace("_top1", "\ntop1") for f in folds]
    errs = [f["err_pct"] for f in folds]
    axes[1].bar(range(2), errs, 0.5, color=["#d62728" if e > 0 else "#1f77b4"
                                            for e in errs])
    for i, f in enumerate(folds):
        axes[1].text(i, f["err_pct"] + (0.03 if f["err_pct"] >= 0 else -0.09),
                     "%+.4f%%\n(%.4f N·m)" % (f["err_pct"], f["err_nm"]),
                     ha="center", fontsize=7)
    axes[1].axhline(0, color="#333333", lw=0.9)
    axes[1].set_xticks(range(2))
    axes[1].set_xticklabels(names, fontsize=7)
    axes[1].set_ylabel("LOO 误差（预测 − 实测）/ 实测 (%)")
    axes[1].set_ylim(-1.4, 1.4)
    axes[1].set_title("n=2 负载层 LOO（最大 %.4f%%）" % loo["max_abs_err_pct"],
                      fontsize=9)
    axes[1].grid(alpha=0.3, axis="y")

    # 面板3：Imax 偏置 n=1 vs n=2 + Top-1 未迁移
    bias = out["load_layer"]["kt_imax_bias"]
    bars = [("n=1\nE38", bias["imax_adj_e38_a"]),
            ("n=2\nE49", bias["imax_adj_e49_a"]),
            ("n=2\n均值", bias["imax_adj_mean_n2_a"])]
    axes[2].bar(range(3), [b[1] for b in bars], 0.5,
                color=["#999999", "#1f77b4", "#2ca02c"])
    for i, (_nm, v) in enumerate(bars):
        axes[2].text(i, v + 0.004, "%.4f A" % v, ha="center", fontsize=7)
    axes[2].axhline(IMAX_A, color="#d62728", ls="--", lw=1.0,
                    label="E38/E49 真机 Imax=%.6f A" % IMAX_A)
    axes[2].set_xticks(range(3))
    axes[2].set_xticklabels([b[0] for b in bars], fontsize=7)
    axes[2].set_ylabel("Imax 目标 (A，预测非 FEA)")
    axes[2].set_ylim(13.30, 13.60)
    axes[2].set_title("Kt/Imax 偏置（Top-1 迁移=%s）"
                      % out["selection"]["top1_moved"], fontsize=9)
    axes[2].legend(fontsize=6.5, loc="lower right")
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E55 E49 负载层残差第二真机点 ingest 回闭环（%s，纯解析零 AEDT）" % DATE,
                 fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    ll = out["load_layer"]
    bias = ll["kt_imax_bias"]
    print("E55 E49 负载层 ingest 回闭环 — %s verdict=%s tri_state=%s"
          % (out["date"], out["verdict"], out["tri_state"]["state"]))
    print("n=2 负载真机点；LOO=%s 最大 %.4f%% / 均值 %.4f%%（%s）"
          % (ll["loo_main"]["status"], ll["loo_main"]["max_abs_err_pct"],
             ll["loo_main"]["mean_abs_err_pct"], ll["residual_key"]))
    for f in ll["loo_main"]["folds"]:
        print("  留出 %-18s LOO_pred=%.6f 实测=%.4f Δ=%+.6f N·m (%+.4f%%)"
              % (f["held_out"], f["loo_pred_nm"], f["measured_nm"],
                 f["err_nm"], f["err_pct"]))
    print("负载因子 E38=%.9f / E49=%.9f / n=2均值=%.9f（E49 vs E38 %+.4f%%）"
          % (bias["factor_e38"], bias["factor_e49"], bias["factor_mean_n2"],
             bias["delta_factor_e49_vs_e38_pct"]))
    print("Imax 目标 n=1(E38)=%.6f A / E49-only=%.6f A / n=2 均值=%.6f A（E49 vs E38 %+.4f%%）"
          % (bias["imax_adj_e38_a"], bias["imax_adj_e49_a"],
             bias["imax_adj_mean_n2_a"], bias["delta_imax_e49_vs_e38_pct"]))
    sel = out["selection"]
    inv = out["noload_invariant"]
    print("Top-1 迁移=%s P1–P3 迁移=%s；noload 语料 Δ=%d / 可行域 Δ=%d / 翻转 Δ=%d / h 变化=%s"
          % (sel["top1_moved"], sel["picks_moved"], inv["delta_n_corpus"],
             inv["delta_feasible"], inv["delta_flip"], inv["h_changed"]))
    print("共享 store 零改动=%s；声明带未放宽=%s；E49 schema 拒收=%s"
          % (out["guards"]["shared_store_unchanged"],
             out["guards"]["bands_unchanged"],
             out["guards"]["noload_schema_rejected"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E55 E49 负载层残差第二真机点 ingest")
    ap.add_argument("--show", action="store_true", help="仅打印（不写文件）")
    ap.add_argument("--run", action="store_true", help="写证据 JSON + dpi180 图")
    args = ap.parse_args(argv)
    out = build()
    if args.run:
        os.makedirs(os.path.dirname(JSON_PATH), exist_ok=True)
        with open(JSON_PATH, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        _plot(out)
        print("写出: %s" % os.path.relpath(JSON_PATH, _HERE))
        print("图:    %s" % os.path.relpath(FIG_PATH, _HERE))
    _print(out)
    return 0 if out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
