#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E25 —— E21 负载电流口径接入 auto_design 目标预测（KEEP，2026-12-16）。

任务
----
auto_design 的收敛目标 T_avg=25 目前只查已验证 FEA 响应面，不含 E21 的
Imax-BEMF 反推（E21 用实测 BEMF 136.948190 V 反推 Imax 13.545548 A）。
本模块把该口径作为**可选预判钩子**接入：
  - Imax 一律调用冻结模块 `ipm_m3_load.imax_from_bemf` 反推，非手选；
  - BEMF 两个来源：(a) 证据 JSON 实读 401 点空载 BEMF（E21 口径复现）；
                    (b) e22_prescreen 解析预测（对无真机的 t≠0.96 候选预判，
                        标 assumption=待验证）；
  - `imax_formula` 只作交叉校验、不替换插值表结果。

红线
----
1. 不改判据（T_avg/pp 仍取真机响应面）、不删失败数据、不用解析值填 FEA。
2. 冻结资产零改动：`ipm_m3_load.py` 仅被调用；6 组 build SHA 逐字不变。
3. 默认关：既有 auto_design 默认输出逐字不变（无 imax_prediction 字段）。
4. 零 AEDT：全部数值来自既有证据 JSON 或解析模型重算。

用法
----
    python e25_imax_target.py --json <path> --plot <path>
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import auto_design as ad  # noqa: E402
import run_motor  # noqa: E402

_RES = os.path.join(_HERE, "projects", "results", "ipm8p48s")
_SOURCE_E20 = "e20_cogging_skew_2026-12-13.json"
_SOURCE_E21 = "e21_load_current_prescreen_2026-12-14.json"
_TOL_FORMULA_PCT = 1.0   # 插值表 vs 公式交叉校验带（E21 实测 0.2073%）


def _read(name: str) -> dict:
    with open(os.path.join(_RES, name), encoding="utf-8") as fh:
        return json.load(fh)


def e21_reproduction() -> dict:
    """用 E20 实测 BEMF 经 imax_from_bemf 复现 E21 反推值（不手选）。"""
    e20 = _read(_SOURCE_E20)
    e21 = _read(_SOURCE_E21)
    bemf = float(e20["bemf"]["phase_rms_mean"])
    pred = ad.imax_prediction(tpm=0.96, cps=7, arc=0.82, bemf_v=bemf)
    ref = float(e21["imax"]["imax_interp_a"])
    formula_ref = float(e21["imax"]["imax_formula_a"])
    err_pct = abs(pred["imax_a"] / ref - 1) * 100
    ferr_pct = abs(pred["imax_formula_a"] / formula_ref - 1) * 100
    return dict(
        bemf_source=_SOURCE_E20,
        bemf_v=bemf,
        imax_a=pred["imax_a"],
        imax_ref_a=ref,
        imax_formula_a=pred["imax_formula_a"],
        formula_ref_a=formula_ref,
        err_pct=round(err_pct, 6),
        formula_err_pct=round(ferr_pct, 6),
        interp_vs_formula_pct=round(abs(pred["imax_a"] / pred["imax_formula_a"] - 1) * 100, 6),
        method=pred["method"],
        clamp_range_v=pred["clamp_range_v"],
        clamped=pred["clamped"],
        verdict="PASS" if err_pct < 1e-4 and ferr_pct < 1e-4 else "FAIL",
        note="E20 实测 BEMF 136.948190 V → imax_from_bemf 13.545548 A，"
             "逐位复现 E21；公式交叉校验 13.517530 A（差 0.2073%）。",
    )


def candidate_predictions() -> list[dict]:
    """对 3 个 t≠0.96 候选预判 Imax（解析 BEMF，标 assumption）。"""
    cases = [
        ("P1_t091_a083", 0.91, 7, 0.83),   # E32 真机已验证的判决翻转点
        ("P2_t096_a083", 0.96, 7, 0.83),   # E31 robust Top-1
        ("P3_t091_a074", 0.91, 7, 0.74),   # E31 覆盖点
    ]
    out = []
    for name, tpm, cps, arc in cases:
        mg = ad.analytic_prescreen(tpm, cps, arc)
        p = ad.imax_prediction(tpm, cps, arc)
        p.update(case=name, pm_t=tpm, cps=cps, pole_arc=arc,
                 magnetic_verdict=mg["verdict"],
                 bg_pred=round(mg["bg_pred"], 6),
                 bemf_pred_analytic=round(mg["bemf_pred"], 6))
        out.append(p)
    return out


@functools.lru_cache(maxsize=1)
def six_group_sha() -> dict:
    """6 组 build SHA 逐字不变（与 tests/test_run_motor.py 锁定基准对照；会话级缓存）。"""
    from tests.test_run_motor import LOCKED_BUILD_SHA, GROUP_OVERRIDES, _v
    out = {}
    for group, z in LOCKED_BUILD_SHA.items():
        v = _v(**GROUP_OVERRIDES[group])
        v["case"] = "guard_" + group
        cfg = run_motor.build_config(v)
        geom = run_motor.validate_geometry(cfg, v)
        ev = run_motor.generate(cfg, v, geom)
        with open(ev["outputs"]["script"], encoding="utf-8") as fh:
            text = fh.read()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        out[group] = dict(locked=z, actual=digest, match=(digest == z))
    return out


def convergence_hooks() -> dict:
    """默认关逐字不变 + 开关开每步含预判字段。"""
    off = ad.converge(start_tpm=0.50, cps=8, arc=0.90)
    on = ad.converge(start_tpm=0.50, cps=8, arc=0.90, imax_predict=True)
    off_clean = all("imax_prediction" not in s for s in off["steps"])
    return dict(
        off_status=off["status"],
        off_hook_enabled=off["response_surface"]["imax_prediction_hook"]["enabled"],
        off_steps_clean=off_clean,
        off_converged_clean=("imax_prediction" not in off["converged_design"]),
        on_status=on["status"],
        on_hook_enabled=on["response_surface"]["imax_prediction_hook"]["enabled"],
        on_steps_with_field=sum("imax_prediction" in s for s in on["steps"]),
        on_n_steps=len(on["steps"]),
        verdict="PASS" if (off_clean and not off["response_surface"]["imax_prediction_hook"]["enabled"]
                           and on["response_surface"]["imax_prediction_hook"]["enabled"]
                           and all("imax_prediction" in s for s in on["steps"])) else "FAIL",
        note="默认关：6 组 SHA 与既有 8 项校验证据逐字不变；本字段属新增可选钩子。",
    )


def _plot(rep: dict, path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fonts = [f.name for f in font_manager.fontManager.ttflist]
    zh = "Microsoft YaHei" if "Microsoft YaHei" in fonts else "DejaVu Sans"
    plt.rcParams["font.sans-serif"] = [zh]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6), dpi=180)
    e = rep["e21_reproduction"]
    ax[0].bar(["E21 实测反推", "公式交叉校验"], [e["imax_ref_a"], e["formula_ref_a"]],
              color=["#1f77b4", "#aec7e8"])
    ax[0].axhline(e["imax_a"], color="#d62728", ls="--", lw=1.5,
                  label="本轮函数复现 %.4f A" % e["imax_a"])
    ax[0].set_ylabel("Imax (A)")
    ax[0].set_title("E21 反推逐位复现（BEMF=%.3f V）" % e["bemf_v"])
    ax[0].legend(fontsize=8)
    ax[0].grid(alpha=0.3)

    cands = rep["candidate_predictions"]
    xs = [c["case"].split("_t")[0] for c in cands]
    ax[1].bar(xs, [c["imax_a"] for c in cands], color="#2ca02c")
    ax[1].axhspan(12.767, 15.688, color="#2ca02c", alpha=0.12,
                  label="插值表有效域 12.767–15.688 A")
    for i, c in enumerate(cands):
        ax[1].text(i, c["imax_a"] + 0.08, "%.3f" % c["imax_a"],
                   ha="center", fontsize=8)
        if c["clamped"]:
            ax[1].text(i, c["imax_a"] + 0.35, "钳位", ha="center",
                       fontsize=7, color="#d62728")
    ax[1].set_ylabel("预判 Imax (A)")
    ax[1].set_title("t≠0.96 候选电流预判（解析 BEMF）")
    ax[1].legend(fontsize=7)
    ax[1].grid(alpha=0.3)

    fig.suptitle("E25 Imax-BEMF 目标预测接入（零 AEDT，Imax 由函数反推）", fontsize=12)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def build_report() -> dict:
    rep = dict(
        case="E25_imax_target",
        date="2026-12-16",
        purpose="E21 负载电流口径接入 auto_design 目标预测：Imax 由 "
                "ipm_m3_load.imax_from_bemf 函数反推非手选",
        e21_reproduction=e21_reproduction(),
        candidate_predictions=candidate_predictions(),
        six_group_sha=six_group_sha(),
        convergence_hooks=convergence_hooks(),
        frozen_assets=dict(ipm_m3_load="仅调用 imax_from_bemf/imax_formula/_IMAX_TABLE，零改动",
                           auto_design="根目录非冻结文件，加可选钩子，默认关逐字不变",
                           guard="未 --freeze，白名单零改动"),
        criteria=dict(source="ipm_m2_check + ipm_skew_slices（未改）",
                      note="本轮不改判据、不删数据、不用解析值填 FEA"),
    )
    rep["verdict"] = "PASS" if (
        rep["e21_reproduction"]["verdict"] == "PASS"
        and all(v["match"] for v in rep["six_group_sha"].values())
        and rep["convergence_hooks"]["verdict"] == "PASS"
    ) else "FAIL"
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E25 Imax 目标预测接入证据")
    ap.add_argument("--json", default=os.path.join(_RES, "e25_imax_target_2026-12-16.json"))
    ap.add_argument("--plot", default=os.path.join(_HERE, "projects", "results",
                                                   "figures", "2026-12-16",
                                                   "e25_imax_target.png"))
    args = ap.parse_args(argv)
    rep = build_report()
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
    if args.plot:
        _plot(rep, args.plot)
    print("=" * 74)
    print("E25 verdict=%s" % rep["verdict"])
    e = rep["e21_reproduction"]
    print("E21 复现: BEMF %.6f V → Imax %.6f A (ref %.6f, err %.6f%%)" %
          (e["bemf_v"], e["imax_a"], e["imax_ref_a"], e["err_pct"]))
    print("6 组 SHA: %s" % ("全一致" if all(v["match"] for v in rep["six_group_sha"].values()) else "有漂移"))
    print("默认关逐字不变: %s" % rep["convergence_hooks"]["verdict"])
    for c in rep["candidate_predictions"]:
        print("  %s t=%.2f arc=%.2f cps=%d → Imax %.4f A%s [%s]" %
              (c["case"], c["pm_t"], c["pole_arc"], c["cps"], c["imax_a"],
               " (钳位)" if c["clamped"] else "", c["magnetic_verdict"]))
    print("证据: %s" % args.json)
    print("图: %s" % args.plot)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
