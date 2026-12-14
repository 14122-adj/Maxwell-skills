# -*- coding: utf-8 -*-
"""E31 闭环自校准设计智能体 —— 护栏测试。

验收口径：
- 语料从既有 401 点证据 JSON 实读（不重跑 AEDT）；
- 空语料时校准层与 E26 静态内核逐位一致（判据/闸门语义零漂移）；
- LOO 四个量全部严格优于静态且落在声明误差带内（误差带不放宽）；
- E27 事前 out-of-sample 命中（不含 E27 的语料预测 E27）；
- 校准后的可行域/Top-1/判决翻转区确定可复现；
- 主动选点确定、不选已测设计、命令可直接复制；
- 新证据 ingest 后语料/残差校正自动变化，重复 ingest 不重复计权。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import closed_loop as cl  # noqa: E402
import design_spec as ds  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402

RESULTS = mk.RESULTS


@pytest.fixture(scope="module")
def corpus():
    return kc.load_corpus(store_path=None)


@pytest.fixture(scope="module")
def report(corpus):
    return cl.build(corpus=corpus)


# ── 1) 语料与 schema ──────────────────────────────────────────────────
def test_corpus_loads_six_real_points(corpus):
    assert [p["name"] for p in corpus] == [
        "baseline_t065c8", "E15_t081", "E16_t096a074", "E17_t096a082c7",
        "E20_skew075", "E27_top1",
    ]
    for p in corpus:
        assert os.path.isfile(os.path.join(ROOT, p["source"]))
        for q in kc.QUANTITIES:
            assert p["measured"][q] > 0
    by = {p["name"]: p for p in corpus}
    assert by["E20_skew075"]["skew_slot"] == 0.75
    assert by["E27_top1"]["skew_slot"] == 0.75
    assert by["E17_t096a082c7"]["skew_slot"] == 0.0
    # E20 的斜槽在 skew.slot（老 schema），E27 在 geometry.skew_slot（新 schema）
    assert by["E20_skew075"]["skew_from_default"] is False
    assert by["E27_top1"]["skew_from_default"] is False


def test_corpus_measured_matches_source_json(corpus):
    by = {p["name"]: p for p in corpus}
    with open(os.path.join(RESULTS, "e27_top1_noload_2026-12-14.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    p = by["E27_top1"]
    assert p["measured"]["bg"] == doc["flux_density"]["gap"]["b_max"]
    assert p["measured"]["bemf"] == doc["bemf"]["phase_rms_mean"]
    assert p["measured"]["b_tooth"] == doc["flux_density"]["tooth"]["b_max"]
    assert p["measured"]["b_yoke"] == doc["flux_density"]["yoke"]["b_max"]


def _write_min_json(path, **overrides):
    doc = dict(
        case="synthetic",
        geometry=dict(pm_t=0.92, pole_arc=0.83, cps=7, skew_slot=0.75,
                      slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0"),
        flux_density=dict(gap=dict(b_max=0.72), tooth=dict(b_max=1.13),
                          yoke=dict(b_max=1.20)),
        bemf=dict(phase_rms_mean=134.0),
    )
    for k, v in overrides.items():
        doc[k] = v
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False)
    return str(path)


def test_parse_evidence_rejects_missing_fields(tmp_path):
    with pytest.raises(ValueError):
        kc.parse_evidence(_write_min_json(tmp_path / "no_flux.json", flux_density=None))
    with pytest.raises(ValueError):
        kc.parse_evidence(_write_min_json(
            tmp_path / "legacy_slot.json",
            geometry=dict(pm_t=0.92, pole_arc=0.83, cps=7, skew_slot=0.75,
                          slot="旧矩形槽型")))


# ── 2) 空语料 == 静态内核（判据/闸门零漂移）────────────────────────────
def test_empty_corpus_equals_static_kernel():
    for d in (mk.Design(0.96, 0.82, 7, 0.75), mk.Design(0.96, 0.87, 7, 0.75),
              mk.Design(0.92, 0.83, 7, 0.75), mk.Design(0.65, 0.90, 8, 0.0)):
        a = mk.predict(d)
        b = kc.build_prediction(d, [], h=0.7)
        assert a.to_dict() == b.to_dict(), d


def test_empty_corpus_feasible_set_equals_design_spec():
    fe, stats = cl.feasible_designs(ds.Spec(), [], 0.7)
    ref, ref_stats = ds.enumerate_designs(ds.Spec())
    keys_a = {(p.design.t_pm, p.design.pole_arc, p.design.cps, p.design.skew_slot) for p in fe}
    keys_b = {(p.design.t_pm, p.design.pole_arc, p.design.cps, p.design.skew_slot) for p in ref}
    assert keys_a == keys_b
    assert stats["n_feasible"] == ref_stats["n_feasible"]
    assert stats["n_total"] == ref_stats["n_total"]
    assert stats["n_mechanical_rejected"] == ref_stats["n_mechanical_rejected"]


def test_static_kernel_defaults_untouched():
    """E31 不改 E26 静态预测：E21 点（arc 0.82）Bg 仍是 0.728760 的静态值。"""
    a = mk.predict(mk.Design(0.96, 0.82, 7, 0.75))
    assert abs(a.bg_t - 0.7287596489108078) < 1e-12
    assert abs(a.bemf_v - 134.80239317279236) < 1e-12
    assert abs(mk.bg_model(0.96, 0.75) - 0.7287596489108078) < 1e-12


# ── 3) 校准数学：LOO 改善、带宽规则、声明带不放宽 ──────────────────────
def test_declared_bands_unchanged(report):
    assert kc.DECLARED_BANDS == dict(
        bg=mk.BG_REL_ERR, bemf=mk.BEMF_REL_ERR,
        b_tooth=mk.B_TOOTH_REL_ERR, b_yoke=mk.B_YOKE_REL_ERR)
    g = report["calibration"]["guards"]
    assert g["declared_bands_unchanged"] is True
    assert g["guard_bg"] == list(mk.GUARD_BG)
    assert g["guard_bemf"] == list(mk.GUARD_BEMF)
    assert report["calibration"]["lambda_"] == kc.LAMBDA == 0.25


def test_bandwidth_selected_by_loo_rule(corpus):
    sel = kc.select_bandwidth(corpus)
    assert sel["selected_h"] == 0.7
    assert sel["table"]
    best = min(sel["table"], key=lambda r: (r["worst_normalized"], r["h"]))
    assert best["h"] == sel["selected_h"]


def test_loo_improves_all_quantities_within_declared_bands(report):
    cal = report["calibration"]
    for q in kc.QUANTITIES:
        cal_max = cal["loo_max_pct"][q]
        sta_max = cal["static_loo_max_pct"][q]
        assert cal_max < sta_max, q
        assert cal_max <= cal["declared_bands"][q] * 100 + 1e-9, q
        assert cal["loo"]["quantities"][q]["within_declared_band"] is True, q
    # 数字护栏（防漂移；容差 0.02pt）
    assert abs(cal["loo_max_pct"]["bg"] - 0.687) < 0.02
    assert abs(cal["loo_max_pct"]["bemf"] - 0.818) < 0.02
    assert abs(cal["loo_max_pct"]["b_tooth"] - 1.564) < 0.02
    assert abs(cal["loo_max_pct"]["b_yoke"] - 1.329) < 0.02


def test_e27_out_of_sample_hit(corpus):
    oos = kc.e27_out_of_sample(corpus, h=0.7)
    assert oos is not None
    assert abs(oos["bg"]["calibrated_err_pct"]) < 0.3
    assert abs(oos["bemf"]["calibrated_err_pct"]) < 0.4
    # 静态模型事前误差明显更大（校准层确有增益）
    assert abs(oos["bg"]["static_err_pct"]) > 0.7
    assert abs(oos["bemf"]["static_err_pct"]) > 1.2
    # 不含 E27 的语料选带宽也选 0.7 → out-of-sample 预测不依赖 E27 调参
    pre = [p for p in corpus if p["name"] != "E27_top1"]
    assert kc.select_bandwidth(pre)["selected_h"] == 0.7


# ── 4) 重新反解：可行域、Top-1、判决翻转 ──────────────────────────────
def test_calibrated_design_grid_and_flip_region(report):
    g = report["design"]["grid"]
    assert g["static"]["n_feasible"] == 85
    assert g["calibrated"]["n_feasible"] == 110
    assert g["calibrated"]["n_validated"] == g["calibrated"]["n_feasible"]
    assert g["n_verdict_flip"] == 28
    assert g["flip_t_values"] == [0.9, 0.91]
    assert report["design"]["static_top1"]["design"]["pole_arc"] == 0.87
    top = report["design"]["calibrated_top10"][0]
    assert top["design"] == dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
    assert top["verdict"] == "PASS" and top["validated"] is True
    assert all(c["status"] == "PASS" for c in top["checks"])
    for r in report["design"]["calibrated_top10"]:
        assert r["verdict"] == "PASS"
        assert r["calibration"]["h"] == 0.7


def test_recovery_e21_e27_in_sample_and_loo_pass(report):
    for key in ("e21", "e27"):
        r = report["design"]["recovery"][key]
        assert r["in_sample"]["verdict"] == "PASS", key
        assert r["loo"]["verdict"] == "PASS", key
        for mode in ("in_sample", "loo"):
            e = r[mode]["errors_pct"]
            assert abs(e["bg_pct"]) < 1.0, (key, mode)
            assert abs(e["bemf_pct"]) < 2.0, (key, mode)
            assert abs(e["imax_pct"]) < 2.5, (key, mode)
            assert abs(e["torque_pct"]) < 3.0, (key, mode)
        # 校准 LOO 应优于静态（这两个真机锚点）
        loo = r["loo"]
        assert abs(loo["errors_pct"]["bg_pct"]) < abs(loo["static_errors_pct"]["bg_pct"])
        assert abs(loo["errors_pct"]["bemf_pct"]) < abs(loo["static_errors_pct"]["bemf_pct"])


# ── 5) 主动选点 ───────────────────────────────────────────────────────
def test_acquisition_picks_are_deterministic_and_actionable(report, corpus):
    picks = report["acquisition"]["picks"]
    assert len(picks) == 3
    p1, p2, p3 = picks
    assert p1["design"] == dict(t_pm=0.91, pole_arc=0.83, cps=7, skew_slot=0.75)
    assert p1["static_verdict"] == "FAIL"
    assert p1["verdict"] == "PASS"
    assert abs(p1["min_margin"] - 0.0213) < 0.001
    assert "判决翻转" in p1["reason"]
    assert p2["design"] == dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75)
    assert "Top-1" in p2["reason"]
    assert p3["design"] == dict(t_pm=0.91, pole_arc=0.74, cps=7, skew_slot=0.75)
    assert "覆盖" in p3["reason"]
    measured = {(round(p["t_pm"], 2), round(p["pole_arc"], 2), p["cps"],
                 round(p["skew_slot"], 2)) for p in corpus}
    for pk in picks:
        assert pk["command"].startswith("python projects/IPM_8p48s/spm_skew_slices.py ")
        assert "--case e31_" in pk["command"]
        assert pk["command"].endswith("--run")
        assert pk["verdict"] == "PASS"
        key = (round(pk["design"]["t_pm"], 2), round(pk["design"]["pole_arc"], 2),
               pk["design"]["cps"], round(pk["design"]["skew_slot"], 2))
        assert key not in measured
    # 确定性：再算一次 acquisition 完全一致
    h = report["calibration"]["bandwidth_selection"]["selected_h"]
    feasible, _ = cl.feasible_designs(ds.Spec(), corpus, h)
    again = cl.acquisition(feasible, corpus, h, n=3)
    assert [(p["design"], p["reason"]) for p in again] == [
        (p["design"], p["reason"]) for p in picks]


# ── 6) 入库前/后（E27 进入模型）────────────────────────────────────────
def test_before_after_e27(report):
    ba = report["before_after"]
    assert ba["pre_e27"]["n_corpus"] == 5
    assert ba["with_e27"]["n_corpus"] == 6
    assert ba["pre_e27"]["n_feasible"] == 106
    assert ba["with_e27"]["n_feasible"] == 110
    assert ba["pre_e27"]["top1"]["design"]["pole_arc"] == 0.83
    assert ba["pre_e27_bandwidth_selected"] == 0.7
    oos = ba["e27_out_of_sample"]
    assert abs(oos["bg"]["calibrated_err_pct"]) < 0.3
    assert abs(oos["bemf"]["calibrated_err_pct"]) < 0.4


def test_report_is_json_serializable_and_pass(report):
    text = json.dumps(report, allow_nan=False)
    assert "NaN" not in text
    assert report["verdict"] == "PASS"
    assert report["design"]["map"]["static_feasible"]
    assert report["design"]["map"]["calibrated_feasible"]
    assert report["case"] == "E31_closed_loop"


# ── 7) ingest 闭环 ────────────────────────────────────────────────────
def test_ingest_adds_point_and_changes_calibration(tmp_path, corpus):
    store = tmp_path / "store.json"
    ev = _write_min_json(tmp_path / "new_point.json",
                         case="new_point",
                         **{"geometry": dict(pm_t=0.92, pole_arc=0.83, cps=7,
                                             skew_slot=0.75,
                                             slot="A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0")})
    r = kc.ingest_evidence(ev, store_path=str(store))
    assert r["status"] == "added"
    assert r["corpus_n"] == 7
    assert store.is_file()
    c2 = kc.load_corpus(store_path=str(store))
    assert len(c2) == 7
    assert c2[-1]["name"] == "new_point"
    # 重复 ingest 不重复计权
    r2 = kc.ingest_evidence(ev, store_path=str(store))
    assert r2["status"] == "duplicate"
    assert len(kc.load_corpus(store_path=str(store))) == 7
    # 新点进入残差记忆：邻近设计的校正因子改变
    target = mk.Design(0.91, 0.83, 7, 0.75)
    before = kc.correction(target, "bg", corpus, h=0.7)["factor"]
    after = kc.correction(target, "bg", c2, h=0.7)["factor"]
    assert abs(after - before) > 1e-6


def test_ingest_rejects_load_only_schema(tmp_path):
    path = tmp_path / "load_only.json"
    path.write_text(json.dumps({"case": "load", "torque": {"t_avg_nm": 25.0}}),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        kc.ingest_evidence(str(path), store_path=str(tmp_path / "store.json"))
    assert not (tmp_path / "store.json").exists()
