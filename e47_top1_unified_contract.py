#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E47 — Top-1 合一证据链契约校验证据 + 图（纯解析零 AEDT，只读）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import interface_contract_checker as icc  # noqa: E402

DATE = "2026-12-22"
JSON_PATH = os.path.join(icc._HERE, "projects", "results", "ipm8p48s",
                         "e47_top1_unified_contract_%s.json" % DATE)
FIG_DIR = os.path.join(icc._HERE, "projects", "results", "figures", DATE)
FIG_PATH = os.path.join(FIG_DIR, "e47_top1_unified_contract.png")


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build() -> dict:
    rep = icc.check_top1_unified()
    full = icc.check_contracts()
    assert rep["verdict"] == icc.PASS and full["overall"] == icc.PASS
    files = (icc.E47_E45_JSON, icc.E47_E34_JSON, icc.E47_E38_JSON)
    return dict(
        case="E47_top1_unified_contract", stage="E47", date=DATE,
        purpose="Top-1 合一证据链接入 E36 契约校验器（独立维度，纯解析零 AEDT）",
        verdict=rep["verdict"], overall=full["overall"], counts=full["counts"],
        design=rep["design"], bg_discrimination=rep["bg_discrimination"],
        noload_five=rep["noload_five"], load_four=rep["load_four"],
        hard_checks=rep["hard_checks"],
        evidence_sha256={fn: _sha(os.path.join(icc._HERE, fn)) for fn in files},
        boundaries=[
            "E47 独立承载不污染 E36 16 级 counts",
            "E34 空载五项/Bg 判别与 E38 负载四项口径正交不混用",
            "Bg 判别取 E34 原文 CONFIRMED 未重判",
            "判据/既有证据 JSON/共享 store 零改动；零 AEDT",
        ],
    )


def _plot(out: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.0))
    nl, ld = out["noload_five"], out["load_four"]
    axes[0].bar(range(5), list(nl.values()), 0.55, color="#1f77b4")
    for i, v in enumerate(nl.values()):
        axes[0].text(i, v + 3, "%.4f" % v, ha="center", fontsize=7)
    axes[0].set_xticks(range(5))
    axes[0].set_xticklabels(["Bg\n(T)", "BEMF\n(V)", "齿槽\n(N·m)",
                             "B_tooth\n(T)", "B_yoke\n(T)"], fontsize=8)
    axes[0].set_ylabel("真机实测值（含单位）")
    axes[0].set_ylim(0, max(nl.values()) * 1.2)
    axes[0].set_title("E34 空载五项 PASS\nBg 判别 CONFIRMED (0.737171 T)", fontsize=9)
    axes[0].grid(alpha=0.3, axis="y")
    lims = [27.5, 10.0, 5.0, 15.0]
    pct = [100.0 * v / lim for v, lim in zip(ld.values(), lims)]
    axes[1].bar(range(4), pct, 0.55, color="#2ca02c")
    axes[1].axhline(100, color="#d62728", ls="--", lw=1.2, label="判据上限 100%")
    for i, ((_, v), lim) in enumerate(zip(ld.items(), lims)):
        axes[1].text(i, pct[i] + 2, "%.4f\n(≤%.1f)" % (v, lim), ha="center", fontsize=7)
    axes[1].set_xticks(range(4))
    axes[1].set_xticklabels(["T_avg\n(N·m)", "峰峰\n(%)", "主谐波\n(%)",
                             "跳变\n(%)"], fontsize=8)
    axes[1].set_ylabel("实测 / 判据上限 (%)")
    axes[1].set_ylim(0, 125)
    axes[1].set_title("E38 负载四项 PASS（401×3 行）", fontsize=9)
    axes[1].legend(fontsize=7)
    axes[1].grid(alpha=0.3, axis="y")
    hc = out["hard_checks"]
    axes[2].barh(range(len(hc)), [1] * len(hc), 0.55, color="#2ca02c")
    axes[2].set_yticks(range(len(hc)))
    axes[2].set_yticklabels([h["id"] for h in hc], fontsize=7)
    axes[2].set_xlim(0, 1.2)
    axes[2].set_xticks([0, 1])
    axes[2].set_xticklabels(["FAIL", "PASS"])
    axes[2].set_xlabel("8 项硬校验状态")
    axes[2].set_title("E47 独立维度 8/8 PASS\nE36 16 级 counts 不污染", fontsize=9)
    axes[2].grid(alpha=0.3, axis="x")
    fig.suptitle("E47 Top-1 合一证据链契约校验（%s）" % DATE, fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    os.makedirs(FIG_DIR, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E47 Top-1 合一证据链契约校验")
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
    print("E47 verdict=%s overall=%s counts=%s hard_checks=%d/%d"
          % (out["verdict"], out["overall"], out["counts"],
             sum(1 for h in out["hard_checks"] if h["verdict"] == icc.PASS),
             len(out["hard_checks"])))
    return 0 if out["verdict"] == icc.PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
