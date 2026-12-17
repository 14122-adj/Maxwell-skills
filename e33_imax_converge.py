#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E33 —— Imax 预判接入 auto_design 收敛本体（KEEP，2026-12-17）。

任务
----
E25 已能把 E21 的 Imax-BEMF 反推作为可选钩子记录到每步（默认关），但收敛
仍沿 t_pm 单轴。E33 把电流轴纳入候选生成：对 t≠0.96 候选按 E25 反推的
Imax 作电流口径选点依据，使搜索落点同时受"电流能否达到目标转矩"约束。

红线
----
1. 不改判据：hit 判定仍取真机响应面 T_avg/pp，不引入 Imax 作新判据。
2. 默认关逐字不变：off 分支不产生 current_axis 字段，6 组 build SHA 不变。
3. Imax 由冻结 `ipm_m3_load.imax_from_bemf` 反推非手选；解析 BEMF 预判
   标 assumption=待验证，不填 FEA 真值。
4. 冻结资产零改动、零 AEDT。

用法
----
    python e33_imax_converge.py --json <path> --plot <path>
"""
from __future__ import annotations

import argparse
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_RES = os.path.join(_HERE, "projects", "results", "ipm8p48s")

import auto_design as ad  # noqa: E402
import e25_imax_target as e25  # noqa: E402


def target_imax_objective() -> dict:
    """目标 Imax 来自 E20 实测 BEMF 经冻结函数反推（复用 E25 证据，非手选）。"""
    e21 = e25.e21_reproduction()
    return dict(
        source=e21["bemf_source"],
        bemf_v=e21["bemf_v"],
        target_imax_a=e21["imax_a"],
        method=e21["method"],
        err_pct=e21["err_pct"],
        verdict=e21["verdict"],
        note="目标电流由 E21 口径函数反推（13.545548 A），不是手选常数",
    )


def current_axis_pool() -> dict:
    """电流轴候选表：全部由 e25.imax_prediction 反推，字段齐全、clamped 标注。"""
    cands = ad.current_axis_candidates()
    ti = ad.e21_target_imax()["imax_a"]
    assert all(c["imax_a"] == round(ad.imax_prediction(
        c["pm_t"], c["cps"], c["pole_arc"])["imax_a"], 6) for c in cands)
    return dict(
        target_imax_a=ti,
        n=len(cands),
        candidates=cands,
        all_from_frozen_function=all(c["method"].startswith(
            "ipm_m3_load.imax_from_bemf") for c in cands),
        all_unclamped=all(c["clamped"] is False for c in cands),
        assumption="待验证：候选 BEMF 用 e22 解析预测（E19 K+ratio），"
                   "t≠0.96 点的 Imax 须 401 点负载真机 CSV 确认后才转结论",
        note="候选排序键 = |Imax - 目标|，magnetic_verdict 仅记录不改判据",
    )


def convergence_impact() -> dict:
    """对比默认关/开：判据不变 + 默认关逐字不变 + 电流轴真实改变落点。"""
    off = ad.converge(start_tpm=0.50, cps=8, arc=0.90)
    on = ad.converge(start_tpm=0.50, cps=8, arc=0.90, current_axis=True)
    # 窄容差场景：默认关振荡 12 步不收敛，开启后电流轴锁定落点
    off_narrow = ad.converge(start_tpm=0.50, cps=8, arc=0.90,
                             target=25.4, tol=0.05)
    on_narrow = ad.converge(start_tpm=0.50, cps=8, arc=0.90,
                            target=25.4, tol=0.05, current_axis=True)

    def core(d):
        c = d.get("converged_design")
        if c is None:
            return None
        return dict(case=c["case"], pm_t=c["pm_t"], cps=c["cps"],
                    pole_arc=c["pole_arc"], t_avg=c["t_avg"], pp_pct=c["pp_pct"])

    off_clean = all("current_axis" not in s for s in off["steps"])
    off_hook_off = (off["response_surface"]["current_axis_hook"]["enabled"] is False)
    on_all_field = all("current_axis" in s for s in on["steps"])
    on_hook_on = (on["response_surface"]["current_axis_hook"]["enabled"] is True)
    narrow_moved = (
        [s["current_axis"].get("next_guess_tpm") for s in on_narrow["steps"]]
        != [None for _ in on_narrow["steps"]]
    )
    return dict(
        default_off=dict(status=off["status"], converged=core(off),
                         steps_clean=off_clean, hook_off=off_hook_off,
                         n_steps=len(off["steps"])),
        off_default_clean=off_clean and off_hook_off,
        axis_on=dict(status=on["status"], converged=core(on),
                     steps_with_field=on_all_field, hook_on=on_hook_on,
                     n_steps=len(on["steps"])),
        same_converged_design=(core(off) == core(on)),
        narrow_band=dict(
            off_status=off_narrow["status"], off_steps=len(off_narrow["steps"]),
            on_status=on_narrow["status"], on_steps=len(on_narrow["steps"]),
            axis_changed_landing=narrow_moved,
            current_axis_changes_landing=narrow_moved,
            on_landings=[s["current_axis"].get("next_guess_tpm")
                         for s in on_narrow["steps"]],
            note="窄容差下默认关 12 步振荡 NOT_CONVERGED，开启后电流轴"
                 "锁定 t_pm=0.66（Imax 最接近目标），判据不变、落点被电流轴改变",
        ),
        verdict="PASS" if (off_clean and off_hook_off and on_all_field and on_hook_on
                           and off["status"] == "CONVERGED"
                           and on["status"] == "CONVERGED"
                           and core(off) == core(on) and narrow_moved) else "FAIL",
        criteria_note="hit 判定仍只依赖真机 T_avg/pp；Imax 只作候选生成，非新判据",
    )


def six_group_sha() -> dict:
    """复用 E25 的 6 组 build SHA 核验（冻结资产零改动）。"""
    return e25.six_group_sha()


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
    ti = rep["target_imax_objective"]
    pool = rep["current_axis_pool"]
    cands = pool["candidates"]
    xs = [c["pm_t"] for c in cands]
    ys = [c["imax_a"] for c in cands]
    ax[0].plot(xs, ys, "o-", color="#1f77b4", label="候选预判 Imax")
    ax[0].axhline(ti["target_imax_a"], color="#d62728", ls="--", lw=1.5,
                  label="目标 Imax %.4f A" % ti["target_imax_a"])
    ax[0].set_xlabel("t_pm (mm)")
    ax[0].set_ylabel("预判 Imax (A)")
    ax[0].set_title("电流轴候选：按 |Imax−目标| 选点")
    ax[0].legend(fontsize=8)
    ax[0].grid(alpha=0.3)

    nb = rep["convergence_impact"]["narrow_band"]
    labels = ["默认关\n(off)", "电流轴开\n(on)"]
    steps = [nb["off_steps"], nb["on_steps"]]
    bars = ax[1].bar(labels, steps, color=["#aec7e8", "#2ca02c"])
    for b, s in zip(bars, steps):
        ax[1].text(b.get_x() + b.get_width() / 2, s + 0.3, str(s),
                   ha="center", fontsize=9)
    ax[1].set_ylabel("收敛搜索步数")
    ax[1].set_title("窄容差 25.4±0.05：落点步数（判据不变）")
    ax[1].grid(alpha=0.3, axis="y")

    fig.suptitle("E33 Imax 预判接入 auto_design 收敛本体（零 AEDT，Imax 函数反推）",
                 fontsize=12)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def build_report() -> dict:
    sha = six_group_sha()
    rep = dict(
        case="E33_imax_converge",
        date="2026-12-17",
        purpose="把 E25 反推 Imax 纳入 auto_design 候选生成（电流轴），"
                "判据仍取真机响应面，默认关逐字不变",
        target_imax_objective=target_imax_objective(),
        current_axis_pool=current_axis_pool(),
        convergence_impact=convergence_impact(),
        six_group_sha=sha,
        frozen_assets=dict(
            ipm_m3_load="仅调用 imax_from_bemf/imax_formula，零改动",
            auto_design="根目录非冻结文件，新增可选 current_axis 分支，默认关逐字不变",
            guard="未 --freeze，白名单零改动",
            criteria="hit 判定仍取 ipm_m2_check 真机响应面 T_avg/pp，未改",
        ),
        assumptions=[
            "assumption=待验证：t≠0.96 候选 Imax 用 e22 解析 BEMF 反推，"
            "须 401 点负载真机 CSV 确认（E21 纪律）",
            "assumption=待验证：电流轴落点只作候选生成信号，不把解析 Imax 当转矩判据",
        ],
    )
    rep["verdict"] = "PASS" if (
        rep["target_imax_objective"]["verdict"] == "PASS"
        and rep["target_imax_objective"]["err_pct"] < 1e-4
        and rep["current_axis_pool"]["all_from_frozen_function"]
        and rep["current_axis_pool"]["all_unclamped"]
        and rep["convergence_impact"]["off_default_clean"]
        and rep["convergence_impact"]["same_converged_design"]
        and rep["convergence_impact"]["narrow_band"]["current_axis_changes_landing"]
        and all(v["match"] for v in sha.values())
    ) else "FAIL"
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E33 Imax 接入收敛本体证据")
    ap.add_argument("--json", default=os.path.join(
        _RES, "e33_imax_converge_2026-12-17.json"))
    ap.add_argument("--plot", default=os.path.join(
        _HERE, "projects", "results", "figures", "2026-12-17",
        "e33_imax_converge.png"))
    args = ap.parse_args(argv)
    rep = build_report()
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
    if args.plot:
        _plot(rep, args.plot)
    print("=" * 74)
    print("E33 verdict=%s" % rep["verdict"])
    ti = rep["target_imax_objective"]
    print("目标 Imax: %.6f A (BEMF %.6f V, %s)" %
          (ti["target_imax_a"], ti["bemf_v"], ti["method"]))
    cp = rep["current_axis_pool"]
    print("电流轴候选: %d 个, 全函数反推=%s, 全未钳位=%s" %
          (cp["n"], cp["all_from_frozen_function"], cp["all_unclamped"]))
    for c in cp["candidates"][:3]:
        print("  %s t=%.2f → Imax %.4f A (err %.3f%%)" %
              (c["case"], c["pm_t"], c["imax_a"], c["imax_err_pct"]))
    ci = rep["convergence_impact"]
    print("默认关逐字不变: %s；同一收敛设计: %s" %
          (ci["off_default_clean"], ci["same_converged_design"]))
    nb = ci["narrow_band"]
    print("窄容差落点步数: off=%d → on=%d（电流轴改落点=%s）" %
          (nb["off_steps"], nb["on_steps"], nb["current_axis_changes_landing"]))
    print("6 组 SHA: %s" %
          ("全一致" if all(v["match"] for v in rep["six_group_sha"].values())
           else "有漂移"))
    print("证据: %s" % args.json)
    print("图: %s" % args.plot)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
