#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E39 — E34 Top-1 判别 ingest 回闭环（纯解析零 AEDT）。

做什么
------
把 E34 真机空载证据（t=0.96/arc=0.83/cps=7/skew=0.75，Bg 0.737171 T，
`e34_discrimination.verdict=CONFIRMED`）经 ``kernel_calibration.ingest_evidence``
入库到**临时 store**，与 ingest 前语料做同口径前后对照：

* LOO 四量静态/校准最大误差（声明带 GUARD_* 不放宽）；
* 可行域大小、判决翻转点数、Top-1 设计；
* 主动选点 P1/P2/P3。

为什么用临时 store
------------------
共享 ``e31_calibration_store.json`` 是 E31/E32 闭环的活资产，可能与副线并发写。
本脚本**只读共享 store**、复制其全部点到 temp 目录，再对 temp 做 ingest，
前后语料都从 temp/默认 store 读，零改动共享资产；`--commit-store` 才显式把
E34 写入共享 store（本次自动化不使用该开关，留待人工确认判别口径后决定）。

诚实边界
--------
* 校准只修系统偏差，预测仍不是 FEA；E34 判别三态取自证据 JSON 原文，
  不重新判、不改判据；
* 只吸收空载磁场 schema（Bg/BEMF/B_tooth/B_yoke），转矩/损耗/热不在此层；
* 前后对照 h 各自按 LOO 规则选，若 h 变化单独报告，不隐含固定 h。

用法
----
    python e39_e34_ingest.py --show
    python e39_e34_ingest.py --run
    python e39_e34_ingest.py --commit-store   # 显式写共享 store（默认不做）
"""
from __future__ import annotations

import argparse
import hashlib
import json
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

DATE = "2026-12-20"
E34_JSON = os.path.join(kc.RESULTS, "e34_p2_top1_check_2026-12-18.json")
E34_DESIGN = dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
E34_BG_EXPECTED = 0.737171  # e34 JSON bg_measured_T，判别三态来源
RESULTS = kc.RESULTS
JSON_PATH = os.path.join(RESULTS, "e39_e34_ingest_%s.json" % DATE)
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", DATE)
FIG_PATH = os.path.join(FIG_DIR, "e39_e34_ingest_401pt.png")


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
    """同口径摘要：LOO + 可行域 + 判决翻转 + Top-1 + 选点。"""
    loo = _loo_max(corpus, h)
    feasible, stats = cl.feasible_designs(ds.Spec(), corpus, h)
    ordered = sorted(feasible, key=lambda p: (-p.min_margin, -p.eta, p.imax_a))
    static_preds, static_stats = ds.enumerate_designs(ds.Spec())
    static_keys = {cl._key(p.design) for p in static_preds}
    flips = [p for p in feasible if cl._key(p.design) not in static_keys]
    top = ordered[0] if ordered else None
    picks = cl.acquisition(feasible, corpus, h, n=3)
    return dict(
        n_corpus=len(corpus), h=h,
        loo=loo,
        loo_max_calibrated={q: v["calibrated"] for q, v in loo.items()},
        loo_max_static={q: v["static"] for q, v in loo.items()},
        grid=dict(static_feasible=static_stats["n_feasible"],
                  calibrated_feasible=stats["n_feasible"],
                  n_verdict_flip=len(flips),
                  flip_t_values=sorted({p.design.t_pm for p in flips})),
        top1=None if top is None else dict(
            design=cl._design_point(top.design), bg_t=top.bg_t, bemf_v=top.bemf_v,
            imax_a=top.imax_a, eta=top.eta, min_margin=top.min_margin),
        picks=[dict(rank=p["rank"], design=p["design"], min_margin=p["min_margin"],
                    static_verdict=p["static_verdict"], reason=p["reason"])
               for p in picks],
        feasible_designs=[[p.design.t_pm, p.design.pole_arc, p.design.cps,
                           p.design.skew_slot] for p in feasible],
    )


def build(store_path: str | None = None) -> dict:
    """构造前后对照；不写共享 store。"""
    e34 = _read(E34_JSON)
    disc = e34["e34_discrimination"]
    # 判别三态取证据原文，不重判、不改判据
    assert disc["verdict"] == "CONFIRMED", "E34 判别非 CONFIRMED，拒绝 ingest"
    assert abs(disc["bg_measured_T"] - E34_BG_EXPECTED) < 1e-9, "E34 Bg 判别值漂移"
    parsed = kc.parse_evidence(E34_JSON, name="E34_top1_t096a083c7")
    got = (parsed["t_pm"], parsed["pole_arc"], parsed["cps"], parsed["skew_slot"])
    want = (E34_DESIGN["t_pm"], E34_DESIGN["pole_arc"],
            E34_DESIGN["cps"], E34_DESIGN["skew_slot"])
    assert got == want, "E34 证据设计点与 E39 常量不符: %s vs %s" % (got, want)
    assert abs(parsed["measured"]["bg"] - disc["bg_measured_T"]) < 1e-6, \
        "E34 证据 Bg 与判别字段不一致"

    shared = kc.STORE_PATH
    shared_sha_before = _sha256(shared) if os.path.isfile(shared) else None
    before_corpus = kc.load_corpus()
    before_keys = {kc._design_key(p) for p in before_corpus}
    assert kc._design_key(parsed) not in before_keys, "E34 设计点已在语料中，重复 ingest 无意义"

    workdir = tempfile.mkdtemp(prefix="e39_ingest_")
    temp_store = os.path.join(workdir, "e31_calibration_store.json")
    try:
        if os.path.isfile(shared):
            shutil.copyfile(shared, temp_store)
        res = kc.ingest_evidence(E34_JSON, store_path=temp_store)
        # ingest_evidence 的 name 取证据 case；构造 name=E34 需副本，这里只认设计点去重
        assert res["status"] == "added", "E34 ingest 到临时 store 失败: %s" % res["status"]
        after_corpus = kc.load_corpus(store_path=temp_store)
        after_keys = {kc._design_key(p) for p in after_corpus}
        assert kc._design_key(parsed) in after_keys, "E34 未进入对照语料"
        assert len(after_corpus) == len(before_corpus) + 1, "对照语料增量 != 1"
        h_before = kc.select_bandwidth(before_corpus)["selected_h"]
        h_after = kc.select_bandwidth(after_corpus)["selected_h"]
        snap_before = _snapshot(before_corpus, h_before)
        snap_after = _snapshot(after_corpus, h_after)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    shared_sha_after = _sha256(shared) if os.path.isfile(shared) else None
    assert shared_sha_before == shared_sha_after, "共享 store 被意外修改"

    # 声明带/判据零改动（读源码常量，不写）
    guards = dict(
        declared_bands={q: kc.DECLARED_BANDS[q] for q in kc.QUANTITIES},
        guard_bg=list(mk.GUARD_BG), guard_bemf=list(mk.GUARD_BEMF),
        bands_unchanged=all(
            abs(kc.DECLARED_BANDS[q] - v) < 1e-15 for q, v in
            (("bg", mk.BG_REL_ERR), ("bemf", mk.BEMF_REL_ERR),
             ("b_tooth", mk.B_TOOTH_REL_ERR), ("b_yoke", mk.B_YOKE_REL_ERR))),
    )
    assert guards["bands_unchanged"], "声明带被放宽"

    loo_ok = all(snap_after["loo"][q]["within_declared"] for q in kc.QUANTITIES)
    return dict(
        case="E39_E34_ingest", stage="E39", date=DATE,
        purpose="E34 Top-1 判别真机 ingest 回闭环：LOO/可行域/Top-1/选点前后对照",
        e34=dict(
            source=kc._source_of(E34_JSON),
            design=E34_DESIGN,
            bg_t=parsed["measured"]["bg"], bemf_v=parsed["measured"]["bemf"],
            b_tooth_t=parsed["measured"]["b_tooth"], b_yoke_t=parsed["measured"]["b_yoke"],
            discrimination=dict(verdict=disc["verdict"], band=disc["band"],
                                in_band=disc["in_band"], guarded=disc["guarded"],
                                min_margin_target=disc["min_margin_target"]),
            note="判别三态取 E34 证据原文，未重新判、未改判据",
        ),
        before=snap_before, after=snap_after,
        delta=dict(
            n_corpus=snap_after["n_corpus"] - snap_before["n_corpus"],
            h_changed=snap_after["h"] != snap_before["h"],
            h_before=snap_before["h"], h_after=snap_after["h"],
            n_feasible=snap_after["grid"]["calibrated_feasible"]
                       - snap_before["grid"]["calibrated_feasible"],
            n_flip=snap_after["grid"]["n_verdict_flip"]
                   - snap_before["grid"]["n_verdict_flip"],
            top1_moved=(snap_before["top1"] is None or snap_after["top1"] is None or
                        snap_before["top1"]["design"] != snap_after["top1"]["design"]),
            loo_calibrated={q: snap_after["loo_max_calibrated"][q]
                               - snap_before["loo_max_calibrated"][q]
                            for q in kc.QUANTITIES},
        ),
        guards=dict(
            **guards,
            shared_store_sha256_before=shared_sha_before,
            shared_store_sha256_after=shared_sha_after,
            shared_store_unchanged=shared_sha_before == shared_sha_after,
            temp_store_used=True,
        ),
        verdict="PASS" if (loo_ok and guards["bands_unchanged"] and
                           shared_sha_before == shared_sha_after) else "FAIL",
        boundaries=[
            "E34 ingest 只学空载磁路四量；判别三态取证据原文不重判",
            "校准预测仍不是 FEA；可行域/Top-1 变化是校准后预筛结论",
            "声明带 GUARD_* 未放宽；LOO 误差只作报告",
            "共享 store 零改动（临时 store 对照）；--commit-store 才显式入库",
            "E38 Top-1 负载 401 点是独立真机验收，本轮不替代、不冒充",
        ],
        insertion_note="11:30 起算 5h，15:43 开工距收工 47min；E38 三片负载 401 点历史 74min "
                       "窗口不足，硬跑留孤儿锁+半截 CSV 违反不凑数红线；按协议第2条取队列"
                       "首个可自主 TODO=E39（纯解析零 AEDT），E38 保持 NEXT_P0 不置 DONE。",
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

    qs = list(kc.QUANTITIES)
    x = list(range(len(qs)))
    cal_b = [out["before"]["loo_max_calibrated"][q] for q in qs]
    cal_a = [out["after"]["loo_max_calibrated"][q] for q in qs]
    band = [out["guards"]["declared_bands"][q] * 100 for q in qs]
    axes[0].bar([i - 0.18 for i in x], cal_b, 0.34, label="ingest 前", color="#999999")
    axes[0].bar([i + 0.18 for i in x], cal_a, 0.34, label="ingest 后", color="#2ca02c")
    for i, b in enumerate(band):
        axes[0].plot([i - 0.4, i + 0.4], [b, b], color="#d62728", ls="--", lw=1.2)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(qs, fontsize=8)
    axes[0].set_ylabel("LOO 最大绝对误差 (%)")
    axes[0].set_title("E34 ingest 前后 LOO（红虚线=声明带）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3, axis="y")

    fb = out["before"]["feasible_designs"]
    fa = out["after"]["feasible_designs"]
    axes[1].scatter([p[0] for p in fb], [p[1] for p in fb], s=8, c="#bbbbbb",
                    label="ingest 前可行", alpha=0.7)
    axes[1].scatter([p[0] for p in fa], [p[1] for p in fa], s=10, c="#2ca02c",
                    label="ingest 后可行", alpha=0.6)
    d = out["e34"]["design"]
    axes[1].scatter([d["t_pm"]], [d["pole_arc"]], s=110, marker="*", c="#d62728",
                    label="E34 CONFIRMED 真机")
    tb = out["before"]["top1"]["design"]
    ta = out["after"]["top1"]["design"]
    axes[1].scatter([tb["t_pm"]], [tb["pole_arc"]], s=90, marker="s", facecolors="none",
                    edgecolors="#1f77b4", label="Top-1 前")
    axes[1].scatter([ta["t_pm"]], [ta["pole_arc"]], s=120, marker="D", facecolors="none",
                    edgecolors="#9467bd", label="Top-1 后")
    axes[1].set_xlabel("t_pm (mm)")
    axes[1].set_ylabel("pole_arc")
    axes[1].set_title("可行域 %d→%d / 翻转 %d→%d"
                      % (out["before"]["grid"]["calibrated_feasible"],
                         out["after"]["grid"]["calibrated_feasible"],
                         out["before"]["grid"]["n_verdict_flip"],
                         out["after"]["grid"]["n_verdict_flip"]), fontsize=9)
    axes[1].legend(fontsize=6, loc="best")
    axes[1].grid(alpha=0.3)

    labels, vals_b, vals_a = [], [], []
    for q in qs:
        labels.append(q)
        vals_b.append(out["before"]["loo_max_static"][q])
        vals_a.append(out["after"]["loo_max_static"][q])
    xx = list(range(len(labels)))
    axes[2].bar([i - 0.18 for i in xx], vals_b, 0.34, color="#999999", label="静态 前")
    axes[2].bar([i + 0.18 for i in xx], vals_a, 0.34, color="#ff7f0e", label="静态 后")
    axes[2].set_xticks(xx)
    axes[2].set_xticklabels(labels, fontsize=8)
    axes[2].set_ylabel("静态 LOO 误差 (%)")
    axes[2].set_title("静态内核误差（校准层未放宽判据）", fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E39 E34 判别 ingest 回闭环（%s）" % DATE, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    print("E39 E34 ingest 回闭环 — %s verdict=%s" % (out["date"], out["verdict"]))
    print("E34 判别：%s  Bg=%.6f ∈ band %s（margin≥%.4f）"
          % (out["e34"]["discrimination"]["verdict"], out["e34"]["bg_t"],
             out["e34"]["discrimination"]["band"],
             out["e34"]["discrimination"]["min_margin_target"]))
    b, a = out["before"], out["after"]
    print("语料 %d→%d；h %.1f→%.1f（变化=%s）"
          % (b["n_corpus"], a["n_corpus"], b["h"], a["h"], out["delta"]["h_changed"]))
    print("可行域 %d→%d（%+d）；判决翻转 %d→%d（%+d）"
          % (b["grid"]["calibrated_feasible"], a["grid"]["calibrated_feasible"],
             out["delta"]["n_feasible"], b["grid"]["n_verdict_flip"],
             a["grid"]["n_verdict_flip"], out["delta"]["n_flip"]))
    tb, ta = b["top1"], a["top1"]
    for tag, t in (("前", tb), ("后", ta)):
        if t:
            print("Top-1 %s t=%.2f arc=%.2f cps=%d skew=%.2f Bg=%.4f BEMF=%.2f "
                  "Imax=%.3f η=%.4f margin=%.4f"
                  % (tag, t["design"]["t_pm"], t["design"]["pole_arc"],
                     t["design"]["cps"], t["design"]["skew_slot"], t["bg_t"],
                     t["bemf_v"], t["imax_a"], t["eta"], t["min_margin"]))
    print("Top-1 迁移=%s；共享 store 零改动=%s；声明带未放宽=%s"
          % (out["delta"]["top1_moved"], out["guards"]["shared_store_unchanged"],
             out["guards"]["bands_unchanged"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E39 E34 判别 ingest 回闭环")
    ap.add_argument("--show", action="store_true", help="仅打印前后对照（不写文件）")
    ap.add_argument("--run", action="store_true", help="写证据 JSON + 图")
    ap.add_argument("--commit-store", action="store_true",
                    help="显式把 E34 写进共享 store（默认不做）")
    args = ap.parse_args(argv)
    out = build()
    if args.commit_store:
        res = kc.ingest_evidence(E34_JSON)
        print("commit-store: %s → %s" % (res["point"]["name"], res["status"]))
        return 0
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
