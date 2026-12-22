#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E44 — E38 Top-1 负载四项真机点 ingest 回闭环（纯解析零 AEDT）。

做什么
------
按 E39 临时 store 前后对照模式处理 E38 负载四项真机点，并给出**诚实分层**：

1. 空载残差记忆（``kernel_calibration``，4 量 Bg/BEMF/B_tooth/B_yoke）只接受
   空载磁场 schema；E38 是负载转矩证据（torque 四项 + csv_rows 401×3），
   直接 ``kc.parse_evidence(E38_JSON)`` 必报缺失 ``flux_density``/``bemf``。
   **不伪造空载四量、不把 E34 空载核心复述成新点**：实测前后对照证明
   noload 语料量、h、LOO、可行域、判决翻转、Top-1、margin 全部零漂移。
2. 建立正交的**负载层残差记忆**（临时 store，共享 store 零改动）：把 E38
   四点真机值 + 三片 401 行 + 静态内核/真机 BEMF 两条 Kt 预测残差作为
   第一个负载真机点入库，供后续负载层校准使用；n=1 时 LOO 明确标 n/a，
   不编造留一误差。

为什么这样分层
--------------
E39 吸收的是第二个空载真机点（E34 Bg 0.737171）；E38 是同一设计点的
负载四项验收，与 E34 空载五项/Bg 判别口径正交（E43 已固化）。把负载转矩
硬塞进空载残差记忆或把 E34 空载核心重复计数，都会污染可行域与 Top-1。

用法
----
    python e44_e38_load_ingest.py --show
    python e44_e38_load_ingest.py --run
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
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import closed_loop as cl  # noqa: E402
import design_spec as ds  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402

DATE = "2026-12-22"
E38_JSON = os.path.join(kc.RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
E34_JSON = os.path.join(kc.RESULTS, "e34_p2_top1_check_2026-12-18.json")
E39_JSON = os.path.join(kc.RESULTS, "e39_e34_ingest_2026-12-20.json")
E43_JSON = os.path.join(kc.RESULTS, "e43_load_four_contract_2026-12-21.json")
TOP1 = dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
FOUR = dict(t_avg_nm=25.214, pp_pct=3.3428, main_harmonic_pct=0.6993,
            jump_max_pct=1.3638)
CSV_ROWS = [401, 401, 401]
IMAX_A = 13.481054
E34_BEMF_V = 137.61519375449498
E31_PRED_BEMF_V = 137.1832
RESULTS = kc.RESULTS
JSON_PATH = os.path.join(RESULTS, "e44_e38_load_ingest_%s.json" % DATE)
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", DATE)
FIG_PATH = os.path.join(FIG_DIR, "e44_e38_load_ingest_401pt.png")


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _loo_max(corpus: list, h: float) -> dict:
    r = kc.loo_report(corpus, h=h)
    return {q: dict(static=r["quantities"][q]["static_max_abs_pct"],
                    calibrated=r["quantities"][q]["calibrated_max_abs_pct"],
                    within_declared=r["quantities"][q]["within_declared_band"])
            for q in kc.QUANTITIES}


def _snapshot(corpus: list, h: float) -> dict:
    """与 E39 完全同口径的 noload 前后对照摘要。"""
    loo = _loo_max(corpus, h)
    feasible, stats = cl.feasible_designs(ds.Spec(), corpus, h)
    ordered = sorted(feasible, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    static_preds, static_stats = ds.enumerate_designs(ds.Spec())
    static_keys = {cl._key(p.design) for p in static_preds}
    flips = [p for p in feasible if cl._key(p.design) not in static_keys]
    top = ordered[0] if ordered else None
    return dict(
        n_corpus=len(corpus), h=h, loo=loo,
        loo_max_calibrated={q: v["calibrated"] for q, v in loo.items()},
        grid=dict(static_feasible=static_stats["n_feasible"],
                  calibrated_feasible=stats["n_feasible"],
                  n_verdict_flip=len(flips)),
        top1=None if top is None else dict(
            design=cl._design_point(top.design), bg_t=top.bg_t, bemf_v=top.bemf_v,
            imax_a=top.imax_a, eta=top.eta, min_margin=top.min_margin),
    )


def e44_load_residual(torque_pred_nm: float, t_avg_meas_nm: float) -> dict:
    """负载层残差（真机 − 预测）；预测值非 FEA，残差仅作负载层记忆。"""
    d = t_avg_meas_nm - torque_pred_nm
    return dict(pred_nm=torque_pred_nm, measured_nm=t_avg_meas_nm,
                residual_nm=d, residual_pct=100.0 * d / t_avg_meas_nm)


def e44_kt_torque(bemf_v: float, imax_a: float, omega_mech: float = None) -> float:
    """由 BEMF 基波与 Kt=3·E/(√2·ω) 推预测转矩（非 FEA）。"""
    w = mk.OMEGA_MECH if omega_mech is None else omega_mech
    return 3.0 * bemf_v / (math.sqrt(2.0) * w) * imax_a


def e44_noload_invariant(before: dict, after: dict) -> dict:
    """逐项独立重算 noload 层迁移；全零才算无漂移。"""
    b, a = before, after
    bt = None if b["top1"] is None else b["top1"]["design"]
    at = None if a["top1"] is None else a["top1"]["design"]
    margin_diff = (None if (bt is None or at is None)
                   else a["top1"]["min_margin"] - b["top1"]["min_margin"])
    return dict(
        delta_n_corpus=a["n_corpus"] - b["n_corpus"],
        h_changed=a["h"] != b["h"],
        delta_feasible=a["grid"]["calibrated_feasible"] - b["grid"]["calibrated_feasible"],
        delta_flip=a["grid"]["n_verdict_flip"] - b["grid"]["n_verdict_flip"],
        top1_moved=(bt != at),
        delta_margin=margin_diff,
        loo_max_calibrated_after={q: a["loo_max_calibrated"][q] for q in kc.QUANTITIES},
        loo_within_declared_after={q: a["loo"][q]["within_declared"]
                                   for q in kc.QUANTITIES},
    )


def e44_invariant_ok(inv: dict) -> bool:
    """noload 层必须严格零漂移，且 LOO 全在声明带内。"""
    return (inv["delta_n_corpus"] == 0 and not inv["h_changed"]
            and inv["delta_feasible"] == 0 and inv["delta_flip"] == 0
            and not inv["top1_moved"]
            and inv["delta_margin"] is not None and abs(inv["delta_margin"]) < 1e-12
            and all(inv["loo_within_declared_after"].values()))


def build() -> dict:
    """构造分层 ingest 前后对照；不写共享 store。"""
    e38 = _read(E38_JSON)
    e34 = _read(E34_JSON)
    e39 = _read(E39_JSON)
    e43 = _read(E43_JSON)

    # 1. E38 负载四项真机证据逐字核验（不采信 JSON 自述 verdict 之外的层）
    assert e38["verdict"] == "PASS", "E38 负载证据非 PASS"
    assert e38["csv_rows"] == CSV_ROWS, "E38 csv_rows 漂移"
    for k, v in FOUR.items():
        assert abs(e38["torque"][k] - v) < 1e-6, "E38 四项漂移: %s" % k
    g, s = e38["geometry"], e38["skew"]
    got = (g["t_pm"], g["pole_arc"], g["cps"], s["slot"])
    want = (TOP1["t_pm"], TOP1["pole_arc"], TOP1["cps"], TOP1["skew_slot"])
    assert got == want, "E38 设计点漂移: %s vs %s" % (got, want)
    assert abs(e38["excitation"]["imax_a"] - IMAX_A) < 1e-6, "E38 Imax 漂移"
    assert e38["e34Core"]["core_objective"] == "PASS"
    assert e38["e34Core"]["discrimination"] == "CONFIRMED"
    assert abs(e38["e34Core"]["bemf_v"] - E34_BEMF_V) < 1e-6
    assert e34["e34_discrimination"]["verdict"] == "CONFIRMED"
    assert abs(e34["e34_discrimination"]["bg_measured_T"]
               - e38["e34Core"]["bg_T"]) < 1e-6
    assert e43["verdict"] == "PASS" and e39["verdict"] == "PASS"

    # 2. 空载层 schema 闸门：E38 负载 JSON 不得入 noload 残差记忆
    shared = kc.STORE_PATH
    shared_sha_before = _sha256(shared) if os.path.isfile(shared) else None
    before_corpus = kc.load_corpus()
    workdir = tempfile.mkdtemp(prefix="e44_ingest_")
    temp_store = os.path.join(workdir, "e31_calibration_store.json")
    try:
        if os.path.isfile(shared):
            shutil.copyfile(shared, temp_store)
        schema_rejected = False
        schema_error = None
        try:
            kc.ingest_evidence(E38_JSON, store_path=temp_store)
        except (ValueError, KeyError, TypeError) as exc:
            schema_rejected = True
            schema_error = "%s: %s" % (type(exc).__name__, exc)
        assert schema_rejected, "E38 负载 JSON 被误纳入空载残差记忆"
        after_corpus = kc.load_corpus(store_path=temp_store)
        assert len(after_corpus) == len(before_corpus), "空载语料量被改动"
        h_before = kc.select_bandwidth(before_corpus)["selected_h"]
        h_after = kc.select_bandwidth(after_corpus)["selected_h"]
        snap_before = _snapshot(before_corpus, h_before)
        snap_after = _snapshot(after_corpus, h_after)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    shared_sha_after = _sha256(shared) if os.path.isfile(shared) else None
    assert shared_sha_before == shared_sha_after, "共享 store 被意外修改"

    inv = e44_noload_invariant(snap_before, snap_after)
    assert e44_invariant_ok(inv), "noload 层出现漂移: %s" % inv

    # 3. 负载层残差记忆（首个负载真机点；n=1 不做 LOO）
    design = mk.Design(**TOP1)
    pred = mk.predict(design, imax=IMAX_A)
    res_static = e44_load_residual(pred.torque_nm, FOUR["t_avg_nm"])
    res_e34_bemf = e44_load_residual(
        e44_kt_torque(E34_BEMF_V, IMAX_A), FOUR["t_avg_nm"])
    res_cal_bemf = e44_load_residual(
        e44_kt_torque(E31_PRED_BEMF_V, IMAX_A), FOUR["t_avg_nm"])
    load_store = dict(
        case="e44_load_layer_store", date=DATE,
        note="负载层残差记忆（临时，不写共享 store）；n=1 时 LOO=n/a",
        points=[dict(
            name="E38_top1_load",
            source=kc._source_of(E38_JSON),
            design=TOP1, imax_a=IMAX_A, csv_rows=CSV_ROWS,
            four_measured=FOUR,
            residuals=dict(static_kernel=res_static,
                           e34_measured_bemf=res_e34_bemf,
                           e31_calibrated_bemf=res_cal_bemf),
            comparison_baselines_nm=e38["comparison_baselines_nm"],
            noload_source=e34["case"],
            noload_discrimination=e34["e34_discrimination"]["verdict"],
        )],
        loo="n/a (n=1)",
    )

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
        e38_sha256=_sha256(E38_JSON),
        noload_schema_rejected=schema_rejected,
        noload_schema_error=schema_error,
        temp_store_used=True,
    )
    assert guards["bands_unchanged"], "声明带被放宽"

    return dict(
        case="E44_E38_load_ingest", stage="E44", date=DATE,
        purpose="E38 Top-1 负载四项真机点按 E39 临时 store 模式分层 ingest 回闭环",
        e38=dict(
            source=kc._source_of(E38_JSON),
            design=TOP1, imax_a=IMAX_A, csv_rows=CSV_ROWS,
            four_measured=FOUR,
            e34_core=dict(bg_T=e38["e34Core"]["bg_T"],
                          bemf_v=e38["e34Core"]["bemf_v"],
                          core_objective=e38["e34Core"]["core_objective"],
                          discrimination=e38["e34Core"]["discrimination"]),
            comparison_baselines_nm=e38["comparison_baselines_nm"],
            note="负载四项与 E34 空载五项/Bg 判别口径正交，未混用",
        ),
        before=snap_before, after=snap_after,
        noload_invariant=inv,
        load_layer_store=load_store,
        guards=guards,
        verdict="PASS" if (e44_invariant_ok(inv) and guards["bands_unchanged"]
                           and guards["shared_store_unchanged"]
                           and schema_rejected) else "FAIL",
        boundaries=[
            "空载残差记忆 schema 只含 Bg/BEMF/B_tooth/B_yoke 四量；E38 负载 JSON 不伪造空载字段",
            "E34 空载核心已在同一设计点入 E39 对照，E44 不重复计数、不把 E34 判别重判",
            "负载层残差记忆为首个真机点，n=1 时 LOO=n/a，预测值非 FEA",
            "声明带 GUARD_* 未放宽；共享 store 零改动（临时 store 对照）",
            "η 94.9265 % 仍为上界（P_pm NOT_MEASURED / P_stray NOT_MODELLED）",
        ],
        ci_priority_note="CI 优先排查：run 50783152865 (head ad1e7af) 2 failure "
                         "=ubuntu-latest py3.12/py3.13 的 Run pytest with coverage；"
                         "GitHub API 拉取 job 日志返回 403 Must have admin rights，"
                         "WSL Ubuntu py3.12.3 用 CI 原命令复现 1045 passed/22 skipped 无失败；"
                         "无代码层复现，不构成可信基线，待无并发窗口重跑确认。",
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

    # 面板1：E38 负载四项实测 + 判据上限归一化
    four = out["e38"]["four_measured"]
    names = ["T_avg\n(N·m)", "峰峰\n(%)", "主谐波\n(%)", "跳变\n(%)"]
    vals = [four["t_avg_nm"], four["pp_pct"],
            four["main_harmonic_pct"], four["jump_max_pct"]]
    limits = [27.5, 10.0, 5.0, 15.0]
    pct = [100.0 * v / lim for v, lim in zip(vals, limits)]
    x = range(len(names))
    axes[0].bar(x, pct, 0.55, color="#2ca02c", label="E38 真机 / 判据上限")
    axes[0].axhline(100, color="#d62728", ls="--", lw=1.2, label="判据上限 100%")
    for i, (v, lim) in enumerate(zip(vals, limits)):
        axes[0].text(i, pct[i] + 2, "%.4g\n(≤%.1f)" % (v, lim), ha="center", fontsize=7)
    axes[0].set_xticks(list(x))
    axes[0].set_xticklabels(names, fontsize=8)
    axes[0].set_ylabel("占判据上限 (%)")
    axes[0].set_ylim(0, 125)
    axes[0].set_title("E38 负载四项真机（401×3 行）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3, axis="y")

    # 面板2：负载层残差（两条 Kt 预测 + 静态内核）
    res = out["load_layer_store"]["points"][0]["residuals"]
    labels = ["静态内核\nBEMF 135.46 V", "E31 校准\nBEMF 137.18 V", "E34 真机\nBEMF 137.62 V"]
    errs = [res["static_kernel"]["residual_pct"],
            res["e31_calibrated_bemf"]["residual_pct"],
            res["e34_measured_bemf"]["residual_pct"]]
    colors = ["#ff7f0e", "#1f77b4", "#2ca02c"]
    axes[1].bar(range(3), errs, 0.55, color=colors)
    for i, (v, key) in enumerate(zip(errs, ("static_kernel", "e31_calibrated_bemf",
                                            "e34_measured_bemf"))):
        axes[1].text(i, v + 0.1, "%+.3f%%\n(%+.4f N·m)"
                     % (v, res[key]["residual_nm"]), ha="center", fontsize=7)
    axes[1].axhline(0, color="#333333", lw=0.9)
    axes[1].set_xticks(range(3))
    axes[1].set_xticklabels(labels, fontsize=8)
    axes[1].set_ylabel("真机 − 预测，占实测 (%)")
    axes[1].set_ylim(0, max(errs) + 1.0)
    axes[1].set_title("负载层残差记忆（预测非 FEA）", fontsize=9)
    axes[1].grid(alpha=0.3, axis="y")

    # 面板3：noload 层零漂移
    b, a = out["before"], out["after"]
    items = ["语料点数", "可行域", "判决翻转"]
    vb = [b["n_corpus"], b["grid"]["calibrated_feasible"], b["grid"]["n_verdict_flip"]]
    va = [a["n_corpus"], a["grid"]["calibrated_feasible"], a["grid"]["n_verdict_flip"]]
    xx = range(3)
    axes[2].bar([i - 0.18 for i in xx], vb, 0.34, color="#999999", label="ingest 前")
    axes[2].bar([i + 0.18 for i in xx], va, 0.34, color="#2ca02c", label="ingest 后")
    for i in xx:
        axes[2].text(i, max(vb[i], va[i]) + 2, "Δ=0", ha="center", fontsize=8)
    axes[2].set_xticks(list(xx))
    axes[2].set_xticklabels(items, fontsize=8)
    axes[2].set_ylabel("数量")
    axes[2].set_title("noload 层零漂移 / h=%.1f / Top-1 未迁移" % a["h"], fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E44 E38 负载真机点分层 ingest 回闭环（%s）" % DATE, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    print("E44 E38 负载 ingest 回闭环 — %s verdict=%s" % (out["date"], out["verdict"]))
    inv = out["noload_invariant"]
    print("noload schema 拒收=%s；语料 Δ=%d；h 变化=%s；可行域 Δ=%d；翻转 Δ=%d；"
          "Top-1 迁移=%s；margin Δ=%s"
          % (out["guards"]["noload_schema_rejected"], inv["delta_n_corpus"],
             inv["h_changed"], inv["delta_feasible"], inv["delta_flip"],
             inv["top1_moved"], inv["delta_margin"]))
    res = out["load_layer_store"]["points"][0]["residuals"]
    for key, tag in (("static_kernel", "静态内核"), ("e31_calibrated_bemf", "E31 校准 BEMF"),
                     ("e34_measured_bemf", "E34 真机 BEMF")):
        print("负载残差 %-14s T_pred=%.6f N·m，实测=%.4f，Δ=%+.6f N·m (%+.4f%%)"
              % (tag, res[key]["pred_nm"], FOUR["t_avg_nm"],
                 res[key]["residual_nm"], res[key]["residual_pct"]))
    print("共享 store 零改动=%s；声明带未放宽=%s；负载层 LOO=%s"
          % (out["guards"]["shared_store_unchanged"],
             out["guards"]["bands_unchanged"], out["load_layer_store"]["loo"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E44 E38 负载真机点分层 ingest 回闭环")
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
