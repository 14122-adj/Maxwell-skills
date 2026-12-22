#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E45 — E34 空载五项 + E38 负载四项合一 Top-1 完整证据链（纯解析零 AEDT）。

做什么
------
把同一设计点 t=0.96/arc=0.83/cps=7/skew=0.75 的两份独立真机验收证据
合成单一验收表：

* E34 空载五项判据（Bg/BEMF/齿槽/B_tooth/B_yoke）+ Bg 判别 CONFIRMED
  （E31 校准带 [0.727278, 0.741140] 内，margin≥0.1118）；
* E38 负载四项判据（T_avg/峰峰/主谐波/跳变）+ 三片 401 行；
* 几何与斜槽逐项对照（共同 9 字段逐位一致，浮点表示差 <1e-9）；
* 口径正交不混用：E34 判据只含空载磁场/齿槽，E38 判据只含负载转矩；
  E38 的 e34Core 仅作指向 E34 的引用，不重复计为负载真机测量。

判据/既有证据 JSON 全部只读，不伪造、不重判、不改共享 store。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import kernel_calibration as kc  # noqa: E402

DATE = "2026-12-22"
E34_JSON = os.path.join(kc.RESULTS, "e34_p2_top1_check_2026-12-18.json")
E38_JSON = os.path.join(kc.RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
E43_JSON = os.path.join(kc.RESULTS, "e43_load_four_contract_2026-12-21.json")
DESIGN = dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
E34_BG_T = 0.737171  # e34_discrimination.bg_measured_T（判别三态来源）；checks 原值 0.73717077523
E34_BAND = [0.727278, 0.741140]
E34_FOUR_LOAD_KEYS = ("t_avg_nm", "pp_pct", "main_harmonic_pct", "jump_max_pct")
RESULTS = kc.RESULTS
JSON_PATH = os.path.join(RESULTS, "e45_top1_unified_%s.json" % DATE)
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", DATE)
FIG_PATH = os.path.join(FIG_DIR, "e45_top1_unified_401pt.png")


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def e45_geometry_align(e34: dict, e38: dict, tol: float = 1e-9) -> dict:
    """逐项对照两份证据的共同几何/斜槽字段；返回逐项 diff 与全一致标志。"""
    g34 = dict(e34["geometry"])
    g34["t_pm"] = g34.pop("pm_t")  # E34 用 pm_t，E38 用 t_pm
    g38 = dict(e38["geometry"])
    s34, s38 = e34["skew"], e38["skew"]
    scalar_keys = ("t_pm", "pole_arc", "cps", "core_od", "airgap", "slot")
    skew_keys = ("slot", "n_slices", "angles_mech_deg", "gamma_elec_deg")
    rows = []
    for k in scalar_keys:
        a, b = g34.get(k), g38.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            ok = abs(a - b) <= tol
        else:
            ok = (a == b)
        rows.append(dict(field="geometry." + k, e34=a, e38=b, aligned=ok))
    for k in skew_keys:
        a, b = s34.get(k), s38.get(k)
        if isinstance(a, list) and isinstance(b, list):
            ok = (len(a) == len(b)
                  and all(abs(x - y) <= tol for x, y in zip(a, b)))
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
            ok = abs(a - b) <= tol
        else:
            ok = (a == b)
        rows.append(dict(field="skew." + k, e34=a, e38=b, aligned=ok))
    return dict(rows=rows, n_checked=len(rows),
                n_aligned=sum(1 for r in rows if r["aligned"]),
                aligned=all(r["aligned"] for r in rows),
                one_side_only=dict(e34=("stator_od", "delta_vs_e27"),
                                   e38=("pm_area", "band_r", "unchanged_vs_e34")),
                tol=tol)


def e45_checks_from(doc: dict, expected_names: tuple) -> dict | None:
    """从 checks[] 按 name 提取判据值；缺任一或状态非 PASS 返回 None。"""
    checks = doc.get("checks")
    if not isinstance(checks, list):
        return None
    by_name = {c.get("name"): c for c in checks if isinstance(c, dict)}
    out = {}
    for name in expected_names:
        c = by_name.get(name)
        if c is None or c.get("status") != "PASS":
            return None
        out[name] = c.get("value")
    return out


def e45_orthogonal(e34: dict, e38: dict) -> dict:
    """口径正交校验：E34 判据无负载转矩字段；E38 checks 无空载磁场字段。"""
    noload_names = [c["name"] for c in e34["checks"]]
    load_names = [c["name"] for c in e38["checks"]]
    load_keys = [k for k in E34_FOUR_LOAD_KEYS if k in e38["torque"]]
    # 齿槽峰峰属空载判据，负载峰峰判据名含 "pp ≤" / "主谐波" / "跳变" / "T_avg"
    load_tokens = ("T_avg", "pp ≤", "主谐波", "跳变")
    no_load_in_e34 = not any(any(t in n for t in load_tokens) for n in noload_names)
    no_field_in_e34 = not any(k in e34 for k in E34_FOUR_LOAD_KEYS)
    no_field_in_e38_checks = not any(
        any(q in n for q in ("Bg ", "BEMF", "B_tooth", "B_yoke", "齿槽"))
        for n in load_names)
    return dict(
        noload_checks=noload_names, load_checks=load_names,
        load_four_keys_used=load_keys,
        no_load_in_e34=no_load_in_e34,
        no_field_in_e34=no_field_in_e34,
        no_field_in_e38_checks=no_field_in_e38_checks,
        e34_core_is_reference_only=(e38["e34Core"]["core_objective"] == "PASS"
                                    and e38["e34Core"]["discrimination"] == "CONFIRMED"),
        ok=(no_load_in_e34 and no_field_in_e34 and no_field_in_e38_checks
            and len(load_keys) == 4),
    )


def build() -> dict:
    e34 = _read(E34_JSON)
    e38 = _read(E38_JSON)
    e43 = _read(E43_JSON)
    assert e34["verdict"] == "PASS" and e38["verdict"] == "PASS" and e43["verdict"] == "PASS"
    disc = e34["e34_discrimination"]
    assert disc["verdict"] == "CONFIRMED" and disc["in_band"] is True
    assert abs(disc["bg_measured_T"] - E34_BG_T) < 1e-9
    assert E34_BAND[0] <= disc["bg_measured_T"] <= E34_BAND[1]
    assert e34["csv_rows"]["tq_noload.csv"] == 401
    assert e34["csv_rows"]["gap_mag.csv"] == 181
    assert e38["csv_rows"] == [401, 401, 401]
    assert e38["geometry"]["unchanged_vs_e34"] is True
    assert abs(e38["excitation"]["imax_a"] - 13.481054) < 1e-6

    align = e45_geometry_align(e34, e38)
    assert align["aligned"], "几何/斜槽未逐项对齐: %s" % align["rows"]
    ortho = e45_orthogonal(e34, e38)
    assert ortho["ok"], "口径正交校验失败: %s" % ortho

    noload_names = tuple(ortho["noload_checks"])
    load_names = tuple(ortho["load_checks"])
    noload = e45_checks_from(e34, noload_names)
    load = e45_checks_from(e38, load_names)
    assert noload is not None and load is not None, "判据字段缺失或状态非 PASS"

    e34_sha, e38_sha = _sha256(E34_JSON), _sha256(E38_JSON)
    return dict(
        case="E45_top1_unified", stage="E45", date=DATE,
        purpose="E34 空载五项 + Bg 判别 + E38 负载四项合一 Top-1 完整证据链",
        design=DESIGN,
        noload=dict(
            source=kc._source_of(E34_JSON), sha256=e34_sha,
            verdict=e34["verdict"], csv_rows=e34["csv_rows"],
            checks=noload, discrimination=dict(
                verdict=disc["verdict"], bg_measured_T=disc["bg_measured_T"],
                band=disc["band"], in_band=disc["in_band"],
                guarded=disc["guarded"], min_margin_target=disc["min_margin_target"]),
            note="Bg 为 t=0.02s 末时刻气隙弧 |B| 峰快照；三片逐点平均为 3 切片近似",
        ),
        load=dict(
            source=kc._source_of(E38_JSON), sha256=e38_sha,
            verdict=e38["verdict"], csv_rows=e38["csv_rows"],
            checks=load, imax_a=e38["excitation"]["imax_a"],
            comparison_baselines_nm=e38["comparison_baselines_nm"],
            e34_core_reference=e38["e34Core"],
            note="Imax 由 E34 真机 BEMF 137.61519375 V 经冻结 imax_from_bemf 反推，非手选",
        ),
        geometry_alignment=align,
        orthogonality=ortho,
        verdict=("PASS" if (align["aligned"] and ortho["ok"]
                            and disc["verdict"] == "CONFIRMED") else "FAIL"),
        boundaries=[
            "E34 空载五项/Bg 判别与 E38 负载四项分列，口径正交不混用",
            "E38.e34Core 仅作指向 E34 的引用，不重复计为负载真机测量",
            "Bg 判别三态取 E34 证据原文 CONFIRMED，未重新判、未改判据",
            "η 94.9265 % 仍为上界（P_pm NOT_MEASURED / P_stray NOT_MODELLED）",
            "两份证据 JSON 只读；未跑新 AEDT、未改共享 store",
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
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.0))

    # 面板1：E34 空载五项 + Bg 判别带
    nl = out["noload"]["checks"]
    keys = list(nl)
    labels = ["Bg\n(T)", "BEMF\n(V)", "齿槽\n(N·m)", "B_tooth\n(T)", "B_yoke\n(T)"]
    vals = [nl[k] for k in keys]
    axes[0].bar(range(5), vals, 0.55, color="#1f77b4")
    for i, v in enumerate(vals):
        axes[0].text(i, v + max(vals) * 0.02, "%.4f" % v, ha="center", fontsize=7)
    axes[0].set_xticks(range(5))
    axes[0].set_xticklabels(labels, fontsize=8)
    axes[0].set_ylabel("真机实测值（含单位）")
    axes[0].set_ylim(0, max(vals) * 1.2)
    b = out["noload"]["discrimination"]["band"]
    axes[0].set_title("E34 空载五项全 PASS\nBg 判别 CONFIRMED ∈ [%.6f, %.6f] T"
                      % (b[0], b[1]), fontsize=9)
    axes[0].grid(alpha=0.3, axis="y")

    # 面板2：E38 负载四项 + 判据上限归一化
    ld = out["load"]["checks"]
    lkeys = list(ld)
    llabels = ["T_avg\n(N·m)", "峰峰\n(%)", "主谐波\n(%)", "跳变\n(%)"]
    limits = [27.5, 10.0, 5.0, 15.0]
    pct = [100.0 * ld[k] / lim for k, lim in zip(lkeys, limits)]
    axes[1].bar(range(4), pct, 0.55, color="#2ca02c")
    axes[1].axhline(100, color="#d62728", ls="--", lw=1.2, label="判据上限 100%")
    for i, (k, lim) in enumerate(zip(lkeys, limits)):
        axes[1].text(i, pct[i] + 2, "%.4f\n(≤%.1f)" % (ld[k], lim),
                     ha="center", fontsize=7)
    axes[1].set_xticks(range(4))
    axes[1].set_xticklabels(llabels, fontsize=8)
    axes[1].set_ylabel("实测 / 判据上限 (%)")
    axes[1].set_ylim(0, 125)
    axes[1].set_title("E38 负载四项全 PASS（401×3 行）\nImax=%.6f A" % out["load"]["imax_a"],
                      fontsize=9)
    axes[1].legend(fontsize=7)
    axes[1].grid(alpha=0.3, axis="y")

    # 面板3：几何 10 项对齐（1=逐位一致）
    rows = out["geometry_alignment"]["rows"]
    yy = list(range(len(rows)))
    ok = [1.0 if r["aligned"] else 0.0 for r in rows]
    axes[2].barh(yy, ok, 0.55, color="#2ca02c")
    axes[2].set_yticks(yy)
    axes[2].set_yticklabels([r["field"] for r in rows], fontsize=7)
    axes[2].set_xlim(0, 1.25)
    axes[2].set_xticks([0, 1])
    axes[2].set_xticklabels(["漂移", "一致"])
    axes[2].set_xlabel("E34 vs E38 对齐状态")
    axes[2].set_title("几何/斜槽 %d/%d 逐项对齐\n容差 %.0e（浮点表示差）"
                      % (out["geometry_alignment"]["n_aligned"],
                         out["geometry_alignment"]["n_checked"],
                         out["geometry_alignment"]["tol"]), fontsize=9)
    axes[2].grid(alpha=0.3, axis="x")

    fig.suptitle("E45 Top-1 完整证据链（t=0.96 / arc=0.83 / cps=7 / skew=0.75，%s）" % DATE,
                 fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def _print(out: dict) -> None:
    print("E45 Top-1 合一证据链 — %s verdict=%s" % (out["date"], out["verdict"]))
    print("E34 空载五项：%s；Bg 判别=%s（%.6f ∈ %s）"
          % (list(out["noload"]["checks"].values()),
             out["noload"]["discrimination"]["verdict"],
             out["noload"]["discrimination"]["bg_measured_T"],
             out["noload"]["discrimination"]["band"]))
    print("E38 负载四项：%s；csv_rows=%s；Imax=%.6f A"
          % (list(out["load"]["checks"].values()),
             out["load"]["csv_rows"], out["load"]["imax_a"]))
    print("几何/斜槽对齐 %d/%d；口径正交=%s；E34/E38 SHA 只读"
          % (out["geometry_alignment"]["n_aligned"],
             out["geometry_alignment"]["n_checked"], out["orthogonality"]["ok"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E45 Top-1 完整证据链")
    ap.add_argument("--show", action="store_true", help="仅打印（不写文件）")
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
