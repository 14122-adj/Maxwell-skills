#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E31 — 自校准设计内核：把 401 点真机证据变成"残差记忆"（纯解析零 AEDT）。

为什么要这一层
--------------
E26 的设计内核是**静态**的：K / R90 / R74 来自 E19 三点，斜槽因子与磁密比来自
固定证据 JSON。E27 真机验证 Top-1 后出现两个缺口：

1. 静态内核在 t=0.96 设计域**系统性低估** Bg/BEMF（E20/E27 处 −0.92%/−1.57% 与
   −0.77%/−1.32%），不是随机误差；
2. 新证据（E27 等）已经存在，却不会自动进入模型——每次都要人工改系数/重跑。

本模块**不改 E26 静态内核、不改判据、不放宽误差带**，只在静态预测上叠一层
"残差记忆"：

    预测_cal(x) = 预测_static(x) · exp( α(x) · Σ_i w_i(x) · ln(实测_i / 预测_static_i) )
    w_i(x) = exp( −d(x, x_i)² / (2h²) )
    α(x)   = Σw_i / (Σw_i + λ)
    d(x1, x2) = sqrt( (Δt/0.16)² + (Δarc/0.08)² + (Δskew/0.75)² + (Δcps/2.0)² )

- 残差来自 6 个空载 401 点真机：baseline / E15 / E16 / E17 / E20 / E27。
  槽型轴证据 E18（Hs2 −10%）按 E19 声明排除（槽型轴解耦，不改槽深外推）。
- 近证据点校正强；远离证据时 α→0，预测自动回落到 E26 静态模型（λ 先验收缩，
  避免远场"乱修"）。
- 新证据经 `ingest_evidence()/--ingest` 落进 store JSON，下次 `load_corpus()`
  自动进入残差记忆 → 不重跑 AEDT 也能"学习"真机结果。

参数选择是**规则化**的，不是手挑
--------------------------------
- 带宽 h 从候选表 {0.5…1.0} 中按 LOO 规则选：使四个量的
  `LOO_max / 声明误差带` 最大值最小（并列取较小 h）。
- 收缩 λ = 0.25 先验固定（等价于 0.25 个"零残差"虚拟样本，防远场外推）。
- 校准后的 LOO 误差**只作报告**，不放宽 `GUARD_*` 闸门（闸门仍是 E26 声明带）。

诚实边界
--------
* 残差层只修**系统偏差**，不产生新物理；`calibrated=True` 的预测仍不是 FEA。
* 只用空载磁路证据（Bg/BEMF/B_tooth/B_yoke）。转矩由校正后 BEMF→Kt 派生，
  不做独立转矩残差；P_pm/P_stray 仍未建模，η 仍是上界估计。
* 证据稀疏（6 个空载点），h 的选择带数据窥探风险；LOO 已如实报告。
* 不吸收改了槽型（E18）、改了极弧以外几何或非 401 点格式的证据；`parse_evidence`
  对缺字段/槽型标记不符的 JSON 直接报错，不猜、不填。

用法
----
    from kernel_calibration import load_corpus, build_prediction, select_bandwidth, loo_report
    corpus = load_corpus()
    sel = select_bandwidth(corpus)
    p = build_prediction(mk.Design(0.96, 0.83, 7, 0.75), corpus, h=sel["selected_h"])
    print(p.bg_t, p.bemf_v, p.verdict)

    python kernel_calibration.py --show            # 语料 + LOO 对照 + 带宽选择
    python kernel_calibration.py --ingest <json>   # 新真机证据入库（写 store）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_IPM = os.path.join(_HERE, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import motor_kernel as mk  # noqa: E402

RESULTS = mk.RESULTS
STORE_PATH = os.path.join(RESULTS, "e31_calibration_store.json")

# ── 证据注册表（空载 401 点；槽型轴 E18 按 E19 声明排除）────────────────────
EVIDENCE_FILES = (
    ("baseline_t065c8", "m2_noload_spm_A_t065c8_fields.json"),
    ("E15_t081", "g4_bg_t081_check_2026-12-08.json"),
    ("E16_t096a074", "g4_bg_dual_t096a074_check_2026-12-09.json"),
    ("E17_t096a082c7", "e17_t096a082c7_check_2026-12-10.json"),
    ("E20_skew075", "e20_cogging_skew_2026-12-13.json"),
    ("E27_top1", "e27_top1_noload_2026-12-14.json"),
)

QUANTITIES = ("bg", "bemf", "b_tooth", "b_yoke")
# 声明误差带：与 E26 静态内核完全一致，**只作对照/报告，不放宽**
DECLARED_BANDS = {
    "bg": mk.BG_REL_ERR,
    "bemf": mk.BEMF_REL_ERR,
    "b_tooth": mk.B_TOOTH_REL_ERR,
    "b_yoke": mk.B_YOKE_REL_ERR,
}
# 归一化距离尺度（设计域量级）
DIST_SCALES = dict(t=0.16, arc=0.08, skew=0.75, cps=2.0)
LAMBDA = 0.25
H_GRID = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
DEFAULT_H = 0.7


# ─────────────────────────────────────────────────────────────────────
#  1) 证据读取（严格 schema，不猜不填）
# ─────────────────────────────────────────────────────────────────────
def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _num(value, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError("证据 JSON 缺少数值字段: %s" % label)
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("证据 JSON 字段非数值: %s=%r" % (label, value)) from None


def _source_of(path: str) -> str:
    """仓库内路径用相对路径；跨盘符（如测试临时目录）保留绝对路径。"""
    try:
        return os.path.relpath(path, _HERE).replace("\\", "/")
    except ValueError:
        return os.path.abspath(path).replace("\\", "/")


def _get(doc, keys):
    cur = doc
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def parse_evidence(path: str, name: str | None = None) -> dict:
    """解析一个空载磁场证据 JSON（E15–E27 同款 schema）。

    必需：geometry.pm_t / pole_arc / cps，flux_density.{gap,tooth,yoke}.b_max，
    bemf.phase_rms_mean。skew_slot 缺失按 0.0（老无斜槽证据），并在 note 标注。
    """
    doc = _read_json(path)
    if not isinstance(doc, dict):
        raise ValueError("证据 JSON 不是对象: %s" % path)
    def _geom_or_top(key):
        g = doc.get("geometry")
        if isinstance(g, dict) and g.get(key) is not None:
            return g.get(key)
        return doc.get(key)
    t = _num(_geom_or_top("pm_t"), "geometry.pm_t")
    arc = _num(_geom_or_top("pole_arc"), "geometry.pole_arc")
    cps = _num(_geom_or_top("cps"), "geometry.cps")
    # 斜槽字段：E27 起在 geometry.skew_slot；E20 起在 skew.slot；老证据无斜槽 → 0
    skew_raw = _geom_or_top("skew_slot")
    if skew_raw is None and isinstance(doc.get("skew"), dict):
        skew_raw = doc["skew"].get("slot")
    if skew_raw is None and isinstance(doc.get("skew"), (int, float)):
        skew_raw = doc["skew"]
    skew_missing = skew_raw is None
    skew = 0.0 if skew_missing else _num(skew_raw, "geometry.skew_slot")
    measured = dict(
        bg=_num(_get(doc, ("flux_density", "gap", "b_max")), "flux_density.gap.b_max"),
        bemf=_num(_get(doc, ("bemf", "phase_rms_mean")), "bemf.phase_rms_mean"),
        b_tooth=_num(_get(doc, ("flux_density", "tooth", "b_max")),
                     "flux_density.tooth.b_max"),
        b_yoke=_num(_get(doc, ("flux_density", "yoke", "b_max")),
                    "flux_density.yoke.b_max"),
    )
    slot = _get(doc, ("geometry", "slot"))
    if isinstance(slot, str) and slot and "A方案" not in slot and "A 方案" not in slot:
        raise ValueError("证据槽型不是 A 方案（当前内核只覆盖 A 方案槽型）: %s" % slot)
    return dict(
        name=str(name or doc.get("case") or os.path.splitext(os.path.basename(path))[0]),
        source=_source_of(path),
        t_pm=round(t, 4), pole_arc=round(arc, 4), cps=int(round(cps)),
        skew_slot=round(skew, 4), measured=measured,
        skew_from_default=bool(skew_missing),
    )


def _design_key(p: dict) -> tuple:
    return (round(p["t_pm"], 4), round(p["pole_arc"], 4), int(p["cps"]),
            round(p["skew_slot"], 4))


def _load_store(store_path: str) -> list:
    if not store_path or not os.path.isfile(store_path):
        return []
    doc = _read_json(store_path)
    pts = doc.get("points") if isinstance(doc, dict) else None
    if not isinstance(pts, list):
        raise ValueError("store 格式错误（缺 points 列表）: %s" % store_path)
    out = []
    for p in pts:
        measured = p.get("measured") if isinstance(p.get("measured"), dict) else {}
        out.append(dict(
            name=str(p.get("name") or "ingested"),
            source=str(p.get("source") or _source_of(store_path)),
            t_pm=float(p["t_pm"]), pole_arc=float(p["pole_arc"]),
            cps=int(p["cps"]), skew_slot=float(p.get("skew_slot", 0.0)),
            measured={q: float(measured[q]) for q in QUANTITIES},
            skew_from_default=bool(p.get("skew_from_default", False)),
            ingested=True,
        ))
    return out


def load_corpus(extra_files: list | None = None, store_path: str | None = STORE_PATH) -> list:
    """加载证据语料：注册表 6 个空载点 + store 里已 ingest 的新证据 + 额外文件。

    同一设计（t/arc/cps/skew 完全一致）只保留第一个，避免重复计权。
    """
    points = []
    seen = set()
    for name, fn in EVIDENCE_FILES:
        path = os.path.join(RESULTS, fn)
        if not os.path.isfile(path):
            continue
        p = parse_evidence(path, name=name)
        points.append(p)
        seen.add(_design_key(p))
    for p in _load_store(store_path):
        if _design_key(p) in seen:
            continue
        points.append(p)
        seen.add(_design_key(p))
    for path in extra_files or []:
        p = parse_evidence(path)
        if _design_key(p) in seen:
            continue
        points.append(p)
        seen.add(_design_key(p))
    return points


def ingest_evidence(path: str, store_path: str = STORE_PATH) -> dict:
    """把一个新的空载证据 JSON 写进 store（闭环"学习"入口）。

    返回 dict(status="added"|"duplicate", point=..., corpus_n=...)。
    """
    p = parse_evidence(path)
    existing = _load_store(store_path)
    keys = {_design_key(q) for q in load_corpus(store_path=None)}
    keys |= {_design_key(q) for q in existing}
    if _design_key(p) in keys:
        return dict(status="duplicate", point=p, corpus_n=len(keys))
    existing.append(p)
    doc = dict(case="e31_calibration_store", date=date.today().isoformat(),
               note="E31 自校准内核的新证据 store（--ingest 追加；不改既有证据 JSON）",
               points=existing)
    os.makedirs(os.path.dirname(store_path) or ".", exist_ok=True)
    with open(store_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
    return dict(status="added", point=p, corpus_n=len(keys) + 1)


# ─────────────────────────────────────────────────────────────────────
#  2) 静态基线 + 残差校正
# ─────────────────────────────────────────────────────────────────────
def _static_value(p: dict, quantity: str) -> float:
    """E26 静态内核在点 p=(t_pm,pole_arc,cps,skew_slot) 的预测。"""
    t, arc, cps, skew = p["t_pm"], p["pole_arc"], p["cps"], p["skew_slot"]
    c = mk.coefficients()
    bg = mk.bg_model(t, skew)
    if quantity == "bg":
        return bg
    if quantity == "bemf":
        return mk.bemf_model(t, arc, cps, skew)
    if quantity == "b_tooth":
        return c["b_tooth_per_bg"] * bg
    if quantity == "b_yoke":
        return mk.b_yoke_ratio(t, arc) * bg
    raise ValueError("未知量: %s" % quantity)


def _distance(a: dict, b: dict) -> float:
    s = DIST_SCALES
    return math.sqrt(
        ((a["t_pm"] - b["t_pm"]) / s["t"]) ** 2
        + ((a["pole_arc"] - b["pole_arc"]) / s["arc"]) ** 2
        + ((a["skew_slot"] - b["skew_slot"]) / s["skew"]) ** 2
        + ((a["cps"] - b["cps"]) / s["cps"]) ** 2
    )


def _as_point(design) -> dict:
    """mk.Design 或 dict → 残差层用的点 dict。"""
    if isinstance(design, dict):
        return dict(t_pm=float(design["t_pm"]), pole_arc=float(design["pole_arc"]),
                    cps=int(design["cps"]), skew_slot=float(design.get("skew_slot", 0.0)))
    return dict(t_pm=float(design.t_pm), pole_arc=float(design.pole_arc),
                cps=int(design.cps), skew_slot=float(design.skew_slot))


def correction(target, quantity: str, corpus: list, h: float = DEFAULT_H,
               lam: float = LAMBDA) -> dict:
    """对 target 的 quantity 做高斯残差校正；返回 factor 与支撑度指标。"""
    tp = _as_point(target)
    sw = 0.0
    sr = 0.0
    near = None
    for o in corpus:
        if quantity not in o.get("measured", {}):
            continue
        d = _distance(tp, o)
        if near is None or d < near:
            near = d
        w = math.exp(-0.5 * (d / h) ** 2)
        static_o = _static_value(o, quantity)
        if static_o <= 0:
            continue
        sw += w
        sr += w * math.log(o["measured"][quantity] / static_o)
    if sw <= 0.0:
        return dict(factor=1.0, sum_w=0.0, alpha=0.0, nearest=99.0, n_eff=0.0)
    alpha = sw / (sw + lam)
    mean = sr / sw
    return dict(factor=math.exp(alpha * mean), sum_w=sw, alpha=alpha,
                nearest=float(near) if near is not None else 99.0, n_eff=1.0)


def calibrated_values(target, corpus: list, h: float = DEFAULT_H,
                      lam: float = LAMBDA) -> dict:
    """返回校正后的 4 个空载磁路量 + 每个量的校正因子/支撑度。"""
    tp = _as_point(target)
    out = dict()
    detail = dict()
    for q in QUANTITIES:
        base = _static_value(tp, q)
        corr = correction(tp, q, corpus, h=h, lam=lam)
        out[q] = base * corr["factor"]
        detail[q] = corr
    return dict(values=out, corrections=detail)


def _loo_errors(quantity: str, corpus: list, h: float, lam: float) -> list:
    rows = []
    for i, p in enumerate(corpus):
        others = corpus[:i] + corpus[i + 1:]
        corr = correction(p, quantity, others, h=h, lam=lam)
        pred = _static_value(p, quantity) * corr["factor"]
        meas = p["measured"][quantity]
        static = _static_value(p, quantity)
        rows.append(dict(
            name=p["name"], design=dict(t_pm=p["t_pm"], pole_arc=p["pole_arc"],
                                        cps=p["cps"], skew_slot=p["skew_slot"]),
            measured=meas,
            static_pred=static, calibrated_pred=pred,
            static_err_pct=(static / meas - 1) * 100,
            calibrated_err_pct=(pred / meas - 1) * 100,
        ))
    return rows


def loo_report(corpus: list, h: float = DEFAULT_H, lam: float = LAMBDA) -> dict:
    """全量 LOO：每个量每个点的静态/校准误差 + 最大值 + 对照声明带。"""
    out = dict(h=h, lam=lam, quantities={})
    for q in QUANTITIES:
        rows = _loo_errors(q, corpus, h, lam)
        static_max = max(abs(r["static_err_pct"]) for r in rows) if rows else 0.0
        cal_max = max(abs(r["calibrated_err_pct"]) for r in rows) if rows else 0.0
        out["quantities"][q] = dict(
            rows=rows,
            static_max_abs_pct=static_max,
            calibrated_max_abs_pct=cal_max,
            within_declared_band=bool(cal_max / 100.0 <= DECLARED_BANDS[q] + 1e-12),
            declared_band_pct=DECLARED_BANDS[q] * 100.0,
        )
    return out


def select_bandwidth(corpus: list, h_grid=H_GRID, lam: float = LAMBDA) -> dict:
    """按 LOO 规则选带宽：min_h max_q(LOO_max_q / 声明带_q)；并列取较小 h。"""
    table = []
    for h in h_grid:
        rep = loo_report(corpus, h=h, lam=lam)
        ratios = {q: rep["quantities"][q]["calibrated_max_abs_pct"] / 100.0 / DECLARED_BANDS[q]
                  for q in QUANTITIES}
        worst = max(ratios.values())
        table.append(dict(
            h=h, worst_normalized=worst,
            loo_max_pct={q: rep["quantities"][q]["calibrated_max_abs_pct"] for q in QUANTITIES},
            static_max_pct={q: rep["quantities"][q]["static_max_abs_pct"] for q in QUANTITIES},
        ))
    best = min(table, key=lambda r: (r["worst_normalized"], r["h"]))
    return dict(rule="min_h max_q(LOO_max_q / 声明带_q)，并列取较小 h",
                selected_h=best["h"], table=table, lam=lam)


# ─────────────────────────────────────────────────────────────────────
#  3) Prediction 构建（判据/闸门与 E26 完全一致，只是点预测换成校准值）
# ─────────────────────────────────────────────────────────────────────
def build_prediction(design, corpus: list, h: float = DEFAULT_H,
                     lam: float = LAMBDA, target_torque: float = mk.TARGET_TORQUE,
                     imax: float | None = None) -> mk.Prediction:
    """用校准后的 4 个磁路量构造 mk.Prediction（判据/护栏带/置信域全部沿用 E26）。

    当 corpus 为空时，结果必须与 `mk.predict(design, ...)` 逐位一致（护栏测试）。
    """
    vals = calibrated_values(design, corpus, h=h, lam=lam)
    c = mk.coefficients()
    bg = vals["values"]["bg"]
    bemf = vals["values"]["bemf"]
    b_tooth = vals["values"]["b_tooth"]
    b_yoke = vals["values"]["b_yoke"]
    kt = 3.0 * bemf / (math.sqrt(2.0) * mk.OMEGA_MECH)
    imax_used = target_torque / kt if imax is None else float(imax)
    torque = kt * imax_used
    cog = mk.cogging_bound(design.skew_slot)
    p_cu = 3.0 * (imax_used ** 2 / 2.0) * c["r_phase_cps8"] * (design.cps / mk.CPS_REF) ** 2
    p_fe = c["p_fe_ref"] * (bg / c["bg_ref"]) ** 2
    p_out = torque * mk.OMEGA_MECH
    eta = p_out / (p_out + p_cu + p_fe) if p_out > 0 else 0.0

    bg_band = (bg * (1 - mk.BG_REL_ERR), bg * (1 + mk.BG_REL_ERR))
    bemf_band = (bemf * (1 - mk.BEMF_REL_ERR), bemf * (1 + mk.BEMF_REL_ERR))
    bt_band = (b_tooth * (1 - mk.B_TOOTH_REL_ERR), b_tooth * (1 + mk.B_TOOTH_REL_ERR))
    by_band = (b_yoke * (1 - mk.B_YOKE_REL_ERR), b_yoke * (1 + mk.B_YOKE_REL_ERR))
    pcu_band = (p_cu, p_cu * (1 + mk.P_CU_REL_ERR))

    checks = [
        mk._check("Bg ∈ 0.70–0.90 T", bg, bg_band, mk.BG_RANGE, "in",
                  min((bg_band[0] - mk.GUARD_BG[0]) / (mk.GUARD_BG[1] - mk.GUARD_BG[0]),
                      (mk.GUARD_BG[1] - bg_band[1]) / (mk.GUARD_BG[1] - mk.GUARD_BG[0])),
                  mk.GUARD_BG),
        mk._check("BEMF ∈ 118–145 V", bemf, bemf_band, mk.BEMF_RANGE, "in",
                  min((bemf_band[0] - mk.GUARD_BEMF[0]) / (mk.GUARD_BEMF[1] - mk.GUARD_BEMF[0]),
                      (mk.GUARD_BEMF[1] - bemf_band[1]) / (mk.GUARD_BEMF[1] - mk.GUARD_BEMF[0])),
                  mk.GUARD_BEMF),
        mk._check("B_tooth ≤ 1.65 T", b_tooth, bt_band, mk.B_TOOTH_MAX, "<=",
                  (mk.GUARD_B_TOOTH - bt_band[1]) / mk.GUARD_B_TOOTH, mk.GUARD_B_TOOTH),
        mk._check("B_yoke ≤ 1.45 T", b_yoke, by_band, mk.B_YOKE_TARGET, "<=",
                  (mk.GUARD_B_YOKE - by_band[1]) / mk.GUARD_B_YOKE, mk.GUARD_B_YOKE),
        mk._check("齿槽峰峰 ≤ 1.25 N·m", cog, (cog, cog), mk.COGGING_MAX, "<=",
                  (mk.COGGING_MAX - cog) / mk.COGGING_MAX),
        mk._check("P_cu ≤ 160 W", p_cu, pcu_band, mk.P_CU_BUDGET, "<=",
                  (mk.P_CU_BUDGET - pcu_band[1]) / mk.P_CU_BUDGET),
    ]
    min_margin = min(ch["margin"] for ch in checks)
    verdict = "PASS" if all(ch["status"] == "PASS" for ch in checks) else "FAIL"
    ok_env, flags = mk.validated_envelope(design)
    if not ok_env:
        flags.append("extrapolation")
    pred = mk.Prediction(
        design=design, bg_t=bg, bemf_v=bemf, kt_nm_per_a=kt,
        imax_a=imax_used, torque_nm=torque, b_tooth_t=b_tooth,
        b_yoke_t=b_yoke, cogging_bound_nm=cog, p_cu_w=p_cu, p_fe_w=p_fe,
        eta=eta, bg_band=bg_band, bemf_band=bemf_band,
        checks=checks, min_margin=min_margin, verdict=verdict,
        validated=ok_env, flags=flags,
    )
    pred.calibration = dict(  # type: ignore[attr-defined]
        h=h, lam=lam,
        factors={q: vals["corrections"][q]["factor"] for q in QUANTITIES},
        alpha={q: vals["corrections"][q]["alpha"] for q in QUANTITIES},
        nearest={q: vals["corrections"][q]["nearest"] for q in QUANTITIES},
    )
    return pred


def e27_out_of_sample(corpus: list, h: float = DEFAULT_H, lam: float = LAMBDA) -> dict | None:
    """用"不含 E27"的语料预测 E27 真机点 → 校准模型的事前命中误差（真·out-of-sample）。"""
    e27 = None
    others = []
    for p in corpus:
        if p["name"] == "E27_top1":
            e27 = p
        else:
            others.append(p)
    if e27 is None:
        return None
    vals = calibrated_values(e27, others, h=h, lam=lam)["values"]
    m = e27["measured"]
    rows = {}
    for q in QUANTITIES:
        static = _static_value(e27, q)
        rows[q] = dict(
            predicted=vals[q], measured=m[q],
            calibrated_err_pct=(vals[q] / m[q] - 1) * 100,
            static_err_pct=(static / m[q] - 1) * 100,
        )
    return rows


# ─────────────────────────────────────────────────────────────────────
#  4) CLI
# ─────────────────────────────────────────────────────────────────────
def _print_show() -> int:
    corpus = load_corpus()
    print("E31 自校准语料：%d 个空载 401 点真机" % len(corpus))
    for p in corpus:
        print("  %-18s t=%.2f arc=%.2f cps=%d skew=%.2f  Bg=%.5f BEMF=%.3f  %s"
              % (p["name"], p["t_pm"], p["pole_arc"], p["cps"], p["skew_slot"],
                 p["measured"]["bg"], p["measured"]["bemf"], p["source"]))
    sel = select_bandwidth(corpus)
    print("\n带宽选择（%s）：" % sel["rule"])
    for r in sel["table"]:
        print("  h=%.1f worst_norm=%.3f  LOO_max=%s"
              % (r["h"], r["worst_normalized"],
                 ", ".join("%s %.2f%%" % (q, r["loo_max_pct"][q]) for q in QUANTITIES)))
    print("  → selected h = %.1f  (λ=%.2f)" % (sel["selected_h"], LAMBDA))
    rep = loo_report(corpus, h=sel["selected_h"])
    print("\nLOO 最大误差（静态 → 校准，声明带）：")
    for q in QUANTITIES:
        x = rep["quantities"][q]
        print("  %-8s %.3f%% → %.3f%%  (带 ±%.3f%%)  %s"
              % (q, x["static_max_abs_pct"], x["calibrated_max_abs_pct"],
                 x["declared_band_pct"], "OK" if x["within_declared_band"] else "OUT"))
    oos = e27_out_of_sample(corpus, h=sel["selected_h"])
    if oos:
        print("\nE27 事前（不含 E27 的语料）out-of-sample 预测：")
        for q in QUANTITIES:
            r = oos[q]
            print("  %-8s 校准 %+.3f%%  静态 %+.3f%%"
                  % (q, r["calibrated_err_pct"], r["static_err_pct"]))
    return 0


def _print_ingest(path: str) -> int:
    res = ingest_evidence(path)
    p = res["point"]
    print("ingest: %s → %s（t=%.2f arc=%.2f cps=%d skew=%.2f；语料 %d）"
          % (p["name"], res["status"], p["t_pm"], p["pole_arc"], p["cps"],
             p["skew_slot"], res["corpus_n"]))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E31 自校准设计内核")
    ap.add_argument("--show", action="store_true", help="打印语料 + 带宽选择 + LOO 对照")
    ap.add_argument("--ingest", default=None, help="追加一个空载证据 JSON 到 store")
    args = ap.parse_args(argv)
    if args.ingest:
        return _print_ingest(args.ingest)
    if args.show:
        return _print_show()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
