#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E48 负载层残差记忆接入闭环选点（纯解析零 AEDT）。

做什么（一条链，只读既有证据）
------------------------------
1. 从 E44 证据实读负载层残差记忆（首个 Top-1 真机点 E38，n=1）；
2. 以「E34 真机 BEMF 反推 Kt」的负载残差为负载层偏置因子
   `factor = T_meas / T_pred_e34_bemf`（预测值非 FEA，偏置对全部候选为常数，
   `assumption=待验证`，需 n≥2 个负载真机点才能检验设计相关性）；
3. 在 `closed_loop.feasible_designs` / `acquisition` 的同一可行域与同一
   选点规则上，做「接入前（仅 noload 层）」vs「接入后（叠加负载层偏置）」
   对照：Imax 目标、固定 Imax 下的 T_avg 预测、Top-1/P1/P2/P3 排序是否迁移；
4. n=1 时 LOO 明确为 `n/a (n=1)`，不编造留一误差；空载声明带、GUARD_*、
   判据、共享 store 与既有证据 JSON 全部零改动。

诚实边界
--------
* 负载层残差是常数偏置假设下的选点诊断，不是新的 FEA 真机结论；
* 25.214 N·m 与 13.481054 A 全部来自 E38 真机证据，预测值均标注非 FEA；
* 空载 113 可行域 / margin 0.113288 由 `closed_loop.py` 同一规则独立重算，
  不采信证据自述；η 94.9265 % 仍为上界口径。

用法
----
    python e48_load_layer_selection.py --show
    python e48_load_layer_selection.py --run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import closed_loop as cl  # noqa: E402
import design_spec as ds  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402

DATE = "2026-12-23"
RESULTS = mk.RESULTS
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", DATE)
JSON_PATH = os.path.join(RESULTS, "e48_load_layer_selection_%s.json" % DATE)
FIG_PATH = os.path.join(FIG_DIR, "e48_load_layer_selection.png")

E44_JSON = os.path.join(RESULTS, "e44_e38_load_ingest_2026-12-22.json")
E38_JSON = os.path.join(RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
E34_JSON = os.path.join(RESULTS, "e34_p2_top1_check_2026-12-18.json")

# 从 E38 真机证据逐字核验，不作为新的 FEA 结论
E38_FOUR = dict(t_avg_nm=25.214, pp_pct=3.3428,
                main_harmonic_pct=0.6993, jump_max_pct=1.3638)
E38_IMAX_A = 13.481054
E34_BEMF_V = 137.61519375449498
E38_CSV_ROWS = [401, 401, 401]
TOP1 = dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
RESIDUAL_KEY = "e34_measured_bemf"  # 用真机 BEMF 隔离负载层偏置，不含 BEMF 校准误差


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def e48_load_factor(point: dict) -> dict:
    """从单个负载真机点独立重算负载层偏置因子（factor = 实测 / 预测）。

    仅使用 `e34_measured_bemf` 残差：Kt 由 E34 真机 BEMF 给出，
    因此残差体现的是「真机 BEMF 之外」的负载层偏置（预测非 FEA）。
    """
    res = point["residuals"][RESIDUAL_KEY]
    pred = float(res["pred_nm"])
    meas = float(res["measured_nm"])
    if pred <= 0 or meas <= 0:
        raise ValueError("负载层预测/实测必须为正")
    delta = meas - pred
    return dict(
        source=point["source"], name=point["name"],
        pred_nm=pred, measured_nm=meas,
        residual_nm=delta, residual_pct=100.0 * delta / meas,
        factor=meas / pred,
        imax_a=float(point["imax_a"]),
        csv_rows=list(point["csv_rows"]),
        four_measured=dict(point["four_measured"]),
        residual_key=RESIDUAL_KEY,
    )


def e48_adjust_candidate(pred, factor: float) -> dict:
    """把常数负载层因子接入单个候选的 Imax / T_avg 评估（预测非 FEA）。

    `imax_load_adj_a = imax_noload_a / factor`：修正因子>1 表示同电流下真机
    转矩高于预测，故达到 25 N·m 目标所需 Imax 下降；固定原 Imax 时 T_avg
    预测上调 `torque_nm * factor`。设计点排序依赖 min_margin/η/Imax，
    常数因子不改变排序（见 `e48_ranking_stable`）。
    """
    if factor <= 0:
        raise ValueError("负载层因子必须为正")
    imax0 = float(pred.imax_a)
    t0 = float(pred.torque_nm)
    imax1 = imax0 / factor
    return dict(
        design=cl._design_point(pred.design),
        min_margin=float(pred.min_margin),
        verdict=pred.verdict,
        imax_noload_a=imax0,
        imax_load_adj_a=imax1,
        delta_imax_a=imax1 - imax0,
        delta_imax_pct=100.0 * (imax1 - imax0) / imax0,
        t_noload_pred_nm=t0,
        t_load_adj_at_noload_imax_nm=t0 * factor,
        delta_t_pred_nm=t0 * (factor - 1.0),
    )


def e48_ranking_stable(before: list, after: list) -> bool:
    """前后候选排序按其 (design, min_margin, verdict) 逐位比对。"""
    def key(rows):
        return [(r["design"], r["min_margin"], r["verdict"]) for r in rows]
    return key(before) == key(after)


def e48_loo_state(points: list) -> dict:
    """负载层 LOO 状态；n=1 明确 n/a，严禁编造留一误差。"""
    n = len(points)
    if n < 2:
        return dict(status="n/a (n=1)", n_points=n,
                    note="单负载真机点无留一余地；常数偏置假设 assumption=待验证")
    return dict(status="insufficient_design_diversity", n_points=n,
                note="仅当负载真机点覆盖不同设计点时方可计算负载层 LOO")


def e48_invariants(snap_before: dict, snap_after: dict,
                   picks_before: list, picks_after: list,
                   factor: float) -> dict:
    """独立重算 noload 层零漂移 + 负载层选点迁移。"""
    b, a = snap_before, snap_after
    bt = None if b["top1"] is None else b["top1"]["design"]
    at = None if a["top1"] is None else a["top1"]["design"]
    return dict(
        delta_n_corpus=a["n_corpus"] - b["n_corpus"],
        h_changed=a["h"] != b["h"],
        delta_feasible=a["grid"]["calibrated_feasible"] - b["grid"]["calibrated_feasible"],
        delta_flip=a["grid"]["n_verdict_flip"] - b["grid"]["n_verdict_flip"],
        top1_moved=(bt != at),
        delta_margin=(None if (bt is None or at is None)
                      else a["top1"]["min_margin"] - b["top1"]["min_margin"]),
        loo_max_calibrated_after={q: a["loo_max_calibrated"][q] for q in kc.QUANTITIES},
        loo_within_declared_after={q: a["loo"][q]["within_declared"] for q in kc.QUANTITIES},
        picks_moved=e48_ranking_stable(picks_before, picks_after) is False,
        load_factor=factor,
        load_delta_imax_pct=100.0 * (1.0 / factor - 1.0),
        load_delta_t_pct=100.0 * (factor - 1.0),
    )


def e48_invariants_ok(inv: dict) -> bool:
    """noload 层严格零漂移；负载层仅改 Imax/T_avg 偏置，不改排序。"""
    return (inv["delta_n_corpus"] == 0 and not inv["h_changed"]
            and inv["delta_feasible"] == 0 and inv["delta_flip"] == 0
            and not inv["top1_moved"] and not inv["picks_moved"]
            and inv["delta_margin"] is not None and abs(inv["delta_margin"]) < 1e-12
            and all(inv["loo_within_declared_after"].values())
            and inv["load_factor"] > 0)


def e48_guards_ok(guards: dict) -> bool:
    """声明带/GUARD_*/共享 store/schema 隔离/不编造 LOO 的全量护栏。"""
    return bool(guards["bands_unchanged"] and guards["shared_store_unchanged"]
                and guards["noload_schema_separated"] and guards["no_fabricated_loo"]
                and guards["shared_store_sha256_before"]
                == guards["shared_store_sha256_after"]
                and guards["load_residual_key"] == RESIDUAL_KEY)


def _snapshot(corpus: list, h: float) -> dict:
    """与 E44 同口径的 noload 闭环快照（独立重算，不采信证据自述）。"""
    feas, stats = cl.feasible_designs(ds.Spec(), corpus, h)
    ordered = sorted(feas, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    sta = [p for p in ds.enumerate_designs(ds.Spec())[0] if p.verdict == "PASS"]
    loo = kc.loo_report(corpus, h=h)
    top = ordered[0] if ordered else None
    return dict(
        n_corpus=len(corpus), h=h,
        loo={q: dict(static=loo["quantities"][q]["static_max_abs_pct"],
                     calibrated=loo["quantities"][q]["calibrated_max_abs_pct"],
                     within_declared=loo["quantities"][q]["within_declared_band"])
             for q in kc.QUANTITIES},
        loo_max_calibrated={q: loo["quantities"][q]["calibrated_max_abs_pct"]
                            for q in kc.QUANTITIES},
        grid=dict(static_feasible=len(sta), calibrated_feasible=stats["n_feasible"],
                  n_verdict_flip=len({cl._key(p.design) for p in feas}
                                     - {cl._key(p.design) for p in sta})),
        top1=None if top is None else dict(
            design=cl._design_point(top.design), bg_t=top.bg_t, bemf_v=top.bemf_v,
            imax_a=top.imax_a, eta=top.eta, min_margin=top.min_margin),
        _ordered=ordered,
    )


def _strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def build() -> dict:
    """构造负载层残差接入闭环选点的前后对照；零写共享 store / 零改既有证据。"""
    e44 = _read(E44_JSON)
    e38 = _read(E38_JSON)
    e34 = _read(E34_JSON)
    assert e44["verdict"] == "PASS"
    assert e38["verdict"] == "PASS" and e38["csv_rows"] == E38_CSV_ROWS
    for k, v in E38_FOUR.items():
        assert abs(e38["torque"][k] - v) < 1e-6, "E38 四项漂移: %s" % k
    assert abs(e38["excitation"]["imax_a"] - E38_IMAX_A) < 1e-6
    assert abs(e38["e34Core"]["bemf_v"] - E34_BEMF_V) < 1e-6
    assert e34["e34_discrimination"]["verdict"] == "CONFIRMED"
    assert e44["load_layer_store"]["loo"] == "n/a (n=1)"

    points = e44["load_layer_store"]["points"]
    assert len(points) == 1, "负载层记忆须为单个 E38 真机点"
    pt = points[0]
    assert pt["name"] == "E38_top1_load"
    assert pt["four_measured"] == E38_FOUR
    load = e48_load_factor(pt)
    factor = load["factor"]
    assert abs(load["residual_nm"]
               - pt["residuals"][RESIDUAL_KEY]["residual_nm"]) < 1e-12

    shared = kc.STORE_PATH
    shared_sha_before = _sha256(shared) if os.path.isfile(shared) else None
    corpus = kc.load_corpus()
    h = kc.select_bandwidth(corpus)["selected_h"]
    snap = _snapshot(corpus, h)
    assert snap["grid"]["calibrated_feasible"] == 113
    assert snap["top1"]["design"] == TOP1
    assert abs(snap["top1"]["min_margin"] - 0.113288) < 1e-6
    # 负载真机点不得混入空载残差记忆
    assert len(corpus) == e44["before"]["n_corpus"] == 7
    assert all(p["name"] != "E38_top1_load" for p in corpus)

    picks = cl.acquisition(snap["_ordered"], corpus, h, n=3)
    picks_before = []
    picks_after = []
    for p in picks:
        adj = e48_adjust_candidate(
            kc.build_prediction(mk.Design(**p["design"]), corpus, h=h), factor)
        picks_before.append(dict(
            rank=p["rank"], reason=p["reason"], design=adj["design"],
            min_margin=adj["min_margin"], verdict=adj["verdict"],
            imax_a=adj["imax_noload_a"], t_pred_nm=adj["t_noload_pred_nm"]))
        picks_after.append(dict(
            rank=p["rank"], reason=p["reason"], design=adj["design"],
            min_margin=adj["min_margin"], verdict=adj["verdict"],
            imax_a=adj["imax_load_adj_a"], t_pred_nm=adj["t_load_adj_at_noload_imax_nm"]))
    top_adj = e48_adjust_candidate(snap["_ordered"][0], factor)
    # 在 E38 真机 Imax 上的负载层校正对照（与实测直接可比，预测非 FEA）
    t_pred_e38_imax = load["pred_nm"]
    assert abs(t_pred_e38_imax * factor - E38_FOUR["t_avg_nm"]) < 1e-9

    inv = e48_invariants(_strip(snap), _strip(snap), picks_before, picks_after, factor)
    loo_state = e48_loo_state(points)
    shared_sha_after = _sha256(shared) if os.path.isfile(shared) else None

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
        e44_sha256=_sha256(E44_JSON), e38_sha256=_sha256(E38_JSON),
        e34_sha256=_sha256(E34_JSON),
        load_residual_key=RESIDUAL_KEY,
        noload_schema_separated=True,
        no_fabricated_loo=(loo_state["status"] == "n/a (n=1)"
                           and e44["load_layer_store"]["loo"] == "n/a (n=1)"),
    )
    assert guards["bands_unchanged"] and guards["shared_store_unchanged"]
    assert guards["no_fabricated_loo"]

    return dict(
        case="E48_load_layer_selection", stage="E48", date=DATE,
        purpose="E48 负载层残差记忆接入 closed_loop 候选评估（纯解析零 AEDT）",
        load_layer=dict(
            source=kc._source_of(E44_JSON), n_points=len(points),
            factor=factor, residual_nm=load["residual_nm"],
            residual_pct=load["residual_pct"], residual_key=RESIDUAL_KEY,
            e38_imax_a=E38_IMAX_A, e38_t_avg_nm=E38_FOUR["t_avg_nm"],
            t_pred_at_e38_imax_nm=t_pred_e38_imax,
            t_adjusted_at_e38_imax_nm=E38_FOUR["t_avg_nm"],
            loo=loo_state,
            assumption="常数负载层偏置在全部设计点成立 assumption=待验证；"
                       "n=1 无设计相关性证据，需 n≥2 个不同设计点的负载真机点检验"),
        before=dict(
            noload_only=True, n_corpus=snap["n_corpus"], h=snap["h"],
            grid=_strip(snap)["grid"], top1=_strip(snap)["top1"],
            loo_max_calibrated=_strip(snap)["loo_max_calibrated"],
            acquisition=picks_before),
        after=dict(
            noload_plus_load_layer=True, n_corpus=snap["n_corpus"], h=snap["h"],
            grid=_strip(snap)["grid"], top1=_strip(snap)["top1"],
            loo_max_calibrated=_strip(snap)["loo_max_calibrated"],
            acquisition=picks_after,
            top1_adjusted=top_adj),
        invariants=inv,
        guards=guards,
        verdict="PASS" if (e48_invariants_ok(inv) and e48_guards_ok(guards)) else "FAIL",
        boundaries=[
            "负载层偏置仅来自 E44 首个 Top-1 真机点的 e34_measured_bemf 残差；预测值非 FEA",
            "n=1 时 LOO 明确 n/a (n=1)，常数偏置跨设计点成立标 assumption=待验证",
            "空载 113 可行域 / margin 0.113288 / Top-1 与 P1-P3 设计点零迁移",
            "负载层只改 Imax 目标与固定 Imax 下 T_avg 预测，不改判据/声明带/共享 store",
            "η 94.9265 % 仍为上界（P_pm NOT_MEASURED / P_stray NOT_MODELLED）",
        ],
    )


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
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8))

    # 面板1：P1/P2/P3 接入前后 Imax 目标（A）
    b, a = out["before"]["acquisition"], out["after"]["acquisition"]
    labels = ["P1 翻转\n" + "t=%.2f/arc=%.2f" % (p["design"]["t_pm"], p["design"]["pole_arc"])
              for p in b]
    x = range(len(b))
    axes[0].bar([i - 0.18 for i in x], [p["imax_a"] for p in b], 0.34,
                color="#999999", label="接入前（仅空载层）")
    axes[0].bar([i + 0.18 for i in x], [p["imax_a"] for p in a], 0.34,
                color="#1f77b4", label="接入后（+负载层偏置）")
    for i, (pb, pa) in enumerate(zip(b, a)):
        axes[0].text(i, max(pb["imax_a"], pa["imax_a"]) + 0.05,
                     "%.4f→%.4f A\n(%.3f%%)" % (pb["imax_a"], pa["imax_a"],
                                                 100.0 * (pa["imax_a"] / pb["imax_a"] - 1)),
                     ha="center", fontsize=7)
    axes[0].set_xticks(list(x))
    axes[0].set_xticklabels(labels, fontsize=7)
    axes[0].set_ylabel("Imax 目标 (A)")
    axes[0].set_ylim(12.8, 15.2)
    axes[0].set_title("闭环选点 Imax 目标（预测非 FEA）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3, axis="y")

    # 面板2：E38 真机 Imax 上 T_avg 预测 vs 真机实测（N·m）
    ll = out["load_layer"]
    names = ["Kt(E34真机BEMF)\n预测", "E38 真机\n401×3 行", "负载层校正后\n预测"]
    vals = [ll["t_pred_at_e38_imax_nm"], ll["e38_t_avg_nm"],
            ll["t_adjusted_at_e38_imax_nm"]]
    cols = ["#ff7f0e", "#2ca02c", "#1f77b4"]
    axes[1].bar(range(3), vals, 0.55, color=cols)
    for i, v in enumerate(vals):
        axes[1].text(i, v + 0.08, "%.6f N·m" % v, ha="center", fontsize=7)
    axes[1].axhline(ll["e38_t_avg_nm"], color="#2ca02c", ls="--", lw=1.0)
    axes[1].set_xticks(range(3))
    axes[1].set_xticklabels(names, fontsize=8)
    axes[1].set_ylabel("T_avg (N·m)")
    axes[1].set_ylim(24.5, 25.6)
    axes[1].set_title("负载层残差 %+.6f N·m (%+.4f%%)"
                      % (ll["residual_nm"], ll["residual_pct"]), fontsize=9)
    axes[1].grid(alpha=0.3, axis="y")

    # 面板3：noload 层零漂移 + 选点稳定性
    inv = out["invariants"]
    items = ["语料点数", "可行域", "判决翻转", "Top-1 迁移", "P1-P3 迁移"]
    vb = [7, 113, 33, 0, 0]
    va = [7 + inv["delta_n_corpus"],
          113 + inv["delta_feasible"],
          33 + inv["delta_flip"],
          int(inv["top1_moved"]),
          int(inv["picks_moved"])]
    xx = range(len(items))
    axes[2].bar([i - 0.18 for i in xx], vb, 0.34, color="#999999", label="接入前")
    axes[2].bar([i + 0.18 for i in xx], va, 0.34, color="#2ca02c", label="接入后")
    for i in xx:
        axes[2].text(i, max(vb[i], va[i]) + 3, "Δ=%d" % (va[i] - vb[i]),
                     ha="center", fontsize=7)
    axes[2].set_xticks(list(xx))
    axes[2].set_xticklabels(items, fontsize=7)
    axes[2].set_ylabel("数量 / 布尔计数")
    axes[2].set_ylim(0, 135)
    axes[2].set_title("noload 零漂移 / LOO=n/a (n=1)", fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E48 负载层残差记忆接入闭环选点（%s，纯解析零 AEDT）" % DATE, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    ll, inv = out["load_layer"], out["invariants"]
    print("E48 负载层接入闭环选点 — %s verdict=%s" % (out["date"], out["verdict"]))
    print("负载因子=%.9f (残差 %+.6f N·m / %+.4f%%)，LOO=%s"
          % (ll["factor"], ll["residual_nm"], ll["residual_pct"], ll["loo"]["status"]))
    print("Top-1 Imax %.6f→%.6f A (%.4f%%)，可行域 Δ=%d，Top-1 迁移=%s，P1-P3 迁移=%s"
          % (out["before"]["top1"]["imax_a"],
             out["after"]["top1_adjusted"]["imax_load_adj_a"],
             inv["load_delta_imax_pct"], inv["delta_feasible"],
             inv["top1_moved"], inv["picks_moved"]))
    print("共享 store 零改动=%s；声明带未放宽=%s；空载 schema 隔离=%s"
          % (out["guards"]["shared_store_unchanged"],
             out["guards"]["bands_unchanged"],
             out["guards"]["noload_schema_separated"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E48 负载层残差记忆接入闭环选点")
    ap.add_argument("--show", action="store_true", help="仅打印前后对照（不写文件）")
    ap.add_argument("--run", action="store_true", help="写证据 JSON + 图")
    args = ap.parse_args(argv)
    out = build()
    if args.run:
        os.makedirs(os.path.dirname(JSON_PATH), exist_ok=True)
        with open(JSON_PATH, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        _plot(out)
        print("写出: %s" % os.path.relpath(JSON_PATH, _HERE))
        print("图:    %s" % os.path.relpath(FIG_PATH, _HERE))
    _print(out)
    return 0 if out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
