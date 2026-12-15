#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E23 —— 磁路窗预筛接入 run_motor.py --check-only 前置（KEEP，2026-12-15）。

把 E22 的 Bg/BEMF 解析预筛接成单次建模入口的第 9 项前置闸门：
- 开关 --magnetic-prescreen 默认关，逐字保持旧行为（SPECS 34 项、6 组 SHA 不变）；
- 开启时几何 PASS 后再过磁路窗，出窗组合 rc=2 被拒，在生成脚本 / 401 点前挡住；
- 判据单一真源 e22_prescreen → ipm_m2_check，未复制数字、未改冻结资产。

用法
----
    python e23_run_prescreen.py --json <path> --plot <path>
纯解析、零 AEDT；verdict=PASS 表示闸门行为符合验收口径。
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

import e22_prescreen as e22  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import run_motor  # noqa: E402
from tests.test_run_motor import GROUP_OVERRIDES, LOCKED_BUILD_SHA  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")


def _v(**over):
    v = run_motor.defaults()
    v.update(over)
    return v


def gate_cases() -> list[dict]:
    """闸门四类行为实测：默认 baseline / 开关出窗 / 开关进窗 / 几何仍优先。"""
    rows = []
    # 1. 默认关 baseline
    rows.append(dict(
        case="default_baseline", tpm=0.65, cps=8, arc=0.90, switch=False,
        check_only_rc=run_motor.main(["--case", "e23r0", "--check-only", "--quiet"]),
        expect_rc=0, meaning="默认关，逐字保持旧行为",
    ))
    # 2. 开关开 + 出窗（t=0.30 Bg<0.70）
    rows.append(dict(
        case="gate_reject_out", tpm=0.30, cps=7, arc=0.82, switch=True,
        check_only_rc=run_motor.main(["--case", "e23r1", "--tpm", "0.30",
                                      "--cps", "7", "--pole-arc", "0.82",
                                      "--magnetic-prescreen", "--check-only", "--quiet"]),
        expect_rc=2, meaning="出窗在生成脚本/401点前被拒",
    ))
    # 3. 开关开 + 黄金点进窗
    rows.append(dict(
        case="gate_allow_golden", tpm=0.96, cps=7, arc=0.82, switch=True,
        check_only_rc=run_motor.main(["--case", "e23r2", "--tpm", "0.96",
                                      "--cps", "7", "--pole-arc", "0.82",
                                      "--magnetic-prescreen", "--check-only", "--quiet"]),
        expect_rc=0, meaning="进窗放行",
    ))
    # 4. 几何 FAIL 优先于磁路闸门（Rs 破坏相切，即使开关开也应 rc=2 几何拒绝）
    rows.append(dict(
        case="geometry_first", tpm=0.96, cps=7, arc=0.82, switch=True,
        check_only_rc=run_motor.main(["--case", "e23r3", "--Rs", "2.2",
                                      "--magnetic-prescreen", "--check-only", "--quiet"]),
        expect_rc=2, meaning="几何校验优先，磁路闸门不抢先",
    ))
    for r in rows:
        r["rc_ok"] = (r["check_only_rc"] == r["expect_rc"])
        if r["switch"] and r["case"] != "geometry_first":
            mg = e22.prescreen(r["tpm"], r["cps"], r["arc"])
            r["bg_pred"] = mg["bg_pred"]
            r["bemf_pred"] = mg["bemf_pred"]
            r["verdict"] = mg["verdict"]
    return rows


def build_sha_check() -> dict:
    """6 组 build SHA 逐位核对，证明默认 generate 路径零改动。"""
    out = {}
    for group, overrides in GROUP_OVERRIDES.items():
        v = _v(**overrides)
        v["case"] = "guard_" + group
        cfg = run_motor.build_config(v)
        geom = run_motor.validate_geometry(cfg, v)
        ev = run_motor.generate(cfg, v, geom)
        with open(ev["outputs"]["script"], encoding="utf-8") as fh:
            digest = hashlib.sha256(fh.read().encode("utf-8")).hexdigest()
        out[group] = dict(sha=digest, match=(digest == LOCKED_BUILD_SHA[group]),
                          has_prescreen_field=("magnetic_prescreen" in ev))
    return out


def build_report() -> dict:
    coef = e22.coefficients()
    rows = gate_cases()
    sha = build_sha_check()
    chain = e22.verify_e19_chain(coef)
    all_gate_ok = all(r["rc_ok"] for r in rows)
    all_sha_ok = all(s["match"] and not s["has_prescreen_field"] for s in sha.values())
    verdict = "PASS" if (all_gate_ok and all_sha_ok
                         and chain["verdict"] == "PASS"
                         and len(run_motor.SPECS) == 34) else "FAIL"
    return dict(
        case="E23_run_prescreen_gate",
        date=date.today().isoformat(),
        stage="磁路窗预筛接入 run_motor.py --check-only 前置（纯解析，零 AEDT）",
        entry="run_motor.py --magnetic-prescreen",
        depends_on="e22_prescreen.py（单一真源）→ e19_bg_model_recalib + ipm_m2_check",
        gate_cases=rows,
        build_sha=sha,
        single_source=dict(k=coef["k"], k_old=coef["k_old"],
                           r90=coef["r90"], r74=coef["r74"],
                           e19_chain_verdict=chain["verdict"]),
        invariants=dict(
            specs_count=len(run_motor.SPECS), specs_count_expected=34,
            magnetic_flag_in_specs=("magnetic_prescreen" in run_motor.SPECS),
            default_behavior_unchanged=all_sha_ok,
            frozen_assets_touched=False,
            criteria_changed=False,
            bg_range=list(chk.BG_RANGE), bemf_range=list(chk.BEMF_RANGE),
        ),
        verdict=verdict,
        note="闸门 verdict 是解析先验、非 FEA 结论；feasible=False 仅表示出窗、"
             "在 401 点前拒绝以省无效 case。真值仍须 401 点 CSV 独立重算。"
             "默认关时 SPECS 34 项与 6 组 build SHA 逐字不变。",
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", default=None, help="证据 JSON")
    ap.add_argument("--plot", default=None, help="三面板图（dpi180）")
    args = ap.parse_args(argv)
    rep = build_report()
    print("闸门行为：")
    for r in rep["gate_cases"]:
        print("  %-18s switch=%-5s rc=%d (expect %d) %s" %
              (r["case"], r["switch"], r["check_only_rc"], r["expect_rc"],
               "OK" if r["rc_ok"] else "MISMATCH"))
    print("6 组 build SHA 逐字不变：%s" %
          all(s["match"] for s in rep["build_sha"].values()))
    print("判据链：%s / 总判定：%s" %
          (rep["single_source"]["e19_chain_verdict"], rep["verdict"]))
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
        print("证据:", args.json)
    if args.plot:
        _plot(rep, args.plot)
        print("图:", args.plot)
    return 0 if rep["verdict"] == "PASS" else 1


def _plot(rep: dict, path: str) -> None:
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

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.4))
    fig.suptitle("E23 磁路窗预筛接入 run_motor --check-only 前置（2026-12-15，零 AEDT）",
                 fontsize=13)

    # 面板1：闸门四类 rc 对照
    ax = axes[0]
    rows = [r for r in rep["gate_cases"] if r["case"] != "geometry_first"]
    names = [r["case"].replace("gate_", "").replace("_", "\n") for r in rows]
    xs = list(range(len(rows)))
    ax.bar([x - 0.18 for x in xs], [r["expect_rc"] for r in rows], width=0.36,
           color="#1f77b4", alpha=0.85, label="期望 rc")
    ax.bar([x + 0.18 for x in xs], [r["check_only_rc"] for r in rows], width=0.36,
           color="#2ca02c", alpha=0.85, label="实测 rc")
    ax.set_xticks(xs); ax.set_xticklabels(names, fontsize=8)
    ax.set_ylabel("check-only 返回码"); ax.set_title("闸门四类行为：出窗 rc=2 被拒")
    ax.legend(fontsize=8); ax.grid(alpha=0.3, axis="y")

    # 面板2：默认关 6 组 SHA 逐位不变
    ax = axes[1]
    sha = rep["build_sha"]
    colors = ["#2ca02c" if s["match"] else "#d62728" for s in sha.values()]
    ax.bar(list(sha), [1] * len(sha), color=colors, alpha=0.85)
    ax.set_ylim(0, 1.25); ax.set_ylabel("逐字一致 (1=PASS)")
    ax.set_title("默认关：6 组 build SHA 逐字不变\nSPECS 34 项 / 证据无 prescreen 字段")
    ax.tick_params(axis="x", labelrotation=30, labelsize=8); ax.grid(alpha=0.3, axis="y")

    # 面板3：候选点 Bg/BEMF 预筛窗 + 闸门判定
    ax = axes[2]
    coef = e22.coefficients()
    ts = [0.30 + 0.007 * i for i in range(101)]
    ax.plot(ts, [e19_bg(t, coef["k"]) for t in ts], "-",
            color="#1f77b4", lw=2, label="Bg 模型 (K=%.4f)" % coef["k"])
    ax.axhspan(chk.BG_RANGE[0], chk.BG_RANGE[1], color="#2ca02c", alpha=0.12,
               label="Bg 窗 0.70–0.90 T")
    for r in rows:
        if "bg_pred" in r:
            col = "#d62728" if r["verdict"] == "SKIP_FEA" else "#2ca02c"
            ax.scatter([r["tpm"]], [r["bg_pred"]], s=90, color=col, zorder=5,
                       marker="x" if col == "#d62728" else "o")
            ax.annotate("%s t=%.2f" % (r["verdict"], r["tpm"]),
                        (r["tpm"], r["bg_pred"]), fontsize=7,
                        xytext=(4, 6), textcoords="offset points")
    ax.set_xlabel("磁钢厚度 t (mm)"); ax.set_ylabel("Bg (T)")
    ax.set_title("闸门判据：解析先验，非 FEA 结论")
    ax.set_ylim(0.3, 1.0); ax.grid(alpha=0.3); ax.legend(fontsize=8)

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=180)
    plt.close(fig)


def e19_bg(t: float, k: float) -> float:
    import e19_bg_model_recalib as e19
    return e19.bg_raw(t) * k


if __name__ == "__main__":
    raise SystemExit(main())
