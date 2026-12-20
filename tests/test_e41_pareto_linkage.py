#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E41 Pareto 契约校验测试（2026-12-20，纯解析零 AEDT）。

覆盖：
1. 证据 JSON 结构 + E29 实值逐字对账（r=+0.99804 / -0.973208, n=6, 前沿 5/7, 357.54x）；
2. 相关系数声明带纯函数（符号 + 量级 + 边界 + 非数值拒绝）；
3. E18 代理护栏纯函数（拒绝定量外推 + >=100x）；
4. 三态判定：真实 PASS / r 漂移或符号翻转 STALE / 前沿计数 STALE /
   前沿点 source 冒充解析 STALE / E18 verdict 篡改或倍率放宽 STALE /
   文档锚点漂移 STALE / 证据或关键块缺失 MISSING；
5. E36 16 级 + E37 几何链 + E40 判别三态不污染；
6. 只读性：check_contracts/check_pareto_linkage 前后证据 SHA 一致。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

EVIDENCE = ROOT / "projects/results/ipm8p48s/e41_pareto_linkage_2026-12-20.json"
CONTRACT = ROOT / "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"
E29_JSON = ROOT / icc.E41_E29_JSON
E30_DOC = ROOT / icc.E41_E30_DOC


@pytest.fixture(scope="module")
def ev() -> dict:
    return json.loads(EVIDENCE.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def par() -> dict:
    return icc.check_pareto_linkage(ROOT)


def _fake_root(tmp_path: Path, mutate=None, doc_mutate=None) -> Path:
    """把 E29 证据 + E30 文档复制到 tmp_path，可选改写后供校验器读取。"""
    e29 = json.loads(E29_JSON.read_text(encoding="utf-8-sig"))
    if mutate:
        mutate(e29)
    p = tmp_path / icc.E41_E29_JSON
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(e29, ensure_ascii=False), encoding="utf-8")
    d = tmp_path / icc.E41_E30_DOC
    d.parent.mkdir(parents=True, exist_ok=True)
    text = E30_DOC.read_text(encoding="utf-8-sig")
    if doc_mutate:
        text = doc_mutate(text)
    d.write_text(text, encoding="utf-8")
    return tmp_path


# ── 1. 证据结构与实值对账 ────────────────────────────────────────────────────
def test_evidence_exists_and_verdict(ev):
    assert EVIDENCE.is_file()
    assert ev["case"] == ev["stage"] == "E41"
    assert ev["date"] == "2026-12-20"
    assert ev["verdict"] == icc.PASS


def test_e29_real_values_verbatim(ev, par):
    c = par["correlation"]
    assert c["t_pm_bg"]["r"] == ev["correlation"]["t_pm_bg"]["r"] == 0.99804
    assert c["skew_slot_cogging"]["r"] == ev["correlation"]["skew_slot_cogging"]["r"] == -0.973208
    assert c["n_core_points"] == 6
    assert c["t_pm_bg"]["n"] == c["skew_slot_cogging"]["n"] == 6
    assert c["t_pm_bg"]["target_unit"] == "T"
    assert c["skew_slot_cogging"]["target_unit"] == "N·m"


def test_pareto_front_real_values(ev, par):
    p = par["pareto"]
    assert p["n_points"] == ev["pareto"]["n_points"] == 7
    assert p["n_front"] == ev["pareto"]["n_front"] == 5
    assert p["len_front"] == 5
    assert p["len_dominated"] == 2
    assert p["len_front"] + p["len_dominated"] == p["n_points"] == 7
    assert p["objectives"] == ["Bg↑", "BEMF↓", "齿槽↓"]
    assert p["judge_windows"]["cogging_max"] == 1.25


def test_e18_guardrail_real_values(ev, par):
    g = par["e18_guardrail"]
    assert g["overestimate_x"] == ev["e18_guardrail"]["overestimate_x"] == 357.54
    assert g["verdict"] == ev["e18_guardrail"]["verdict"] == icc.E41_PROXY_VERDICT
    assert g["analytic_bound_pct"] == 8.9027
    assert g["measured_bg_delta_pct"] == 0.0249


# ── 2. 声明带纯函数 ──────────────────────────────────────────────────────────
def test_corr_in_declared_band():
    assert icc.e41_corr_in_band(0.99804, icc.E41_R_TPM_BG) is True
    assert icc.e41_corr_in_band(-0.973208, icc.E41_R_SKEW_COG) is True
    assert icc.e41_corr_in_band(0.99804 + 1e-5, icc.E41_R_TPM_BG) is True


def test_corr_rejects_drift_and_non_numeric():
    assert icc.e41_corr_in_band(0.90, icc.E41_R_TPM_BG) is False
    assert icc.e41_corr_in_band(0.973208, icc.E41_R_SKEW_COG) is False  # 符号翻转
    assert icc.e41_corr_in_band(None, icc.E41_R_TPM_BG) is False
    assert icc.e41_corr_in_band(True, icc.E41_R_TPM_BG) is False
    assert icc.e41_corr_in_band("0.99804", icc.E41_R_TPM_BG) is False


def test_e18_proxy_guard_accepts_only_rejected_large_overestimate():
    assert icc.e41_proxy_guard(357.54, icc.E41_PROXY_VERDICT) is True
    assert icc.e41_proxy_guard(100, icc.E41_PROXY_VERDICT) is True   # 下限闭区间
    assert icc.e41_proxy_guard(99.9, icc.E41_PROXY_VERDICT) is False
    assert icc.e41_proxy_guard(357.54, "ANALYTIC_PROXY_ACCEPTED") is False
    assert icc.e41_proxy_guard(None, icc.E41_PROXY_VERDICT) is False
    assert icc.e41_proxy_guard(True, icc.E41_PROXY_VERDICT) is False


def test_boundary_cases_in_evidence(ev):
    b = ev["boundary_cases"]
    assert b["corr_at_band"] == "IN_BAND"
    assert b["corr_sign_flip"] == "OUT_OF_BAND"
    assert b["proxy_at_floor"] == "GUARD_OK"
    assert b["proxy_below_floor"] == "GUARD_REJECTED"
    assert b["proxy_accepted_verdict"] == "GUARD_REJECTED"


def test_hard_checks_all_pass(par, ev):
    hc = {h["id"]: h["verdict"] for h in par["hard_checks"]}
    assert hc == {
        "CHAIN_A_REACHABLE_NEEDS_PARETO": icc.PASS,
        "CORRELATION_IN_DECLARED_BAND": icc.PASS,
        "E18_PROXY_NOT_QUANTITATIVE": icc.PASS,
        "DOC_MULTIPHYSICS_CHAIN_A_ANCHOR": icc.PASS,
    }
    assert {h["id"]: h["verdict"] for h in ev["hard_checks"]} == hc


# ── 3. 三态判定 ──────────────────────────────────────────────────────────────
def test_real_report_pass(par):
    assert par["verdict"] == icc.PASS
    assert par["issues"] == []
    assert par["doc_anchors"]["verdict"] == icc.PASS
    assert par["doc_anchors"]["missing"] == []


def test_doc_anchors_verbatim(par):
    doc = E30_DOC.read_text(encoding="utf-8-sig")
    for anchor in par["doc_anchors"]["anchors"]:
        assert anchor in doc


def _mutate_corr(o, param, target, key, value):
    for c in o["correlation"]["cells"]:
        if c["param"] == param and c["target"] == target:
            c[key] = value
            return


def test_r_drift_yields_stale(tmp_path):
    root = _fake_root(tmp_path, lambda o: _mutate_corr(o, "t_pm", "Bg", "r", 0.90))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("声明带漂移" in x for x in rep["issues"])


def test_sign_flip_yields_stale(tmp_path):
    root = _fake_root(tmp_path, lambda o: _mutate_corr(o, "skew_slot", "齿槽", "r", 0.973208))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("声明带漂移" in x for x in rep["issues"])


def test_front_count_drift_yields_stale(tmp_path):
    root = _fake_root(tmp_path, lambda o: o["pareto"].__setitem__("n_front", 4))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("n_front" in x for x in rep["issues"])


def test_front_source_impersonation_yields_stale(tmp_path):
    def mutate(o):
        o["pareto"]["front"][0]["source"] = "projects/results/thermal_summary.json"
    root = _fake_root(tmp_path, mutate)
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("冒充真机" in x for x in rep["issues"])


def test_e18_verdict_tamper_yields_stale(tmp_path):
    root = _fake_root(tmp_path, lambda o: o["e18_guardrail"].__setitem__(
        "verdict", "ANALYTIC_PROXY_ACCEPTED_FOR_QUANTIFICATION"))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("解析代理护栏破坏" in x for x in rep["issues"])


def test_e18_overestimate_weakened_yields_stale(tmp_path):
    root = _fake_root(tmp_path, lambda o: o["e18_guardrail"].__setitem__("overestimate_x", 50))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert any("overestimate_x" in x for x in rep["issues"])


def test_doc_anchor_drift_yields_stale(tmp_path):
    root = _fake_root(tmp_path, doc_mutate=lambda t: t.replace(icc.E41_E18_ANCHOR, "无护栏"))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.STALE
    assert rep["doc_anchors"]["missing"] == [icc.E41_E18_ANCHOR]


def test_evidence_missing_yields_missing(tmp_path):
    rep = icc.check_pareto_linkage(tmp_path)
    assert rep["verdict"] == icc.MISSING
    assert any("E29 证据缺失" in x for x in rep["issues"])


def test_correlation_block_missing_yields_missing(tmp_path):
    def mutate(o):
        del o["correlation"]
    root = _fake_root(tmp_path, mutate)
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.MISSING
    assert any("correlation 块缺失" in x for x in rep["issues"])


def test_empty_front_yields_missing(tmp_path):
    root = _fake_root(tmp_path, lambda o: o["pareto"].__setitem__("front", []))
    rep = icc.check_pareto_linkage(root)
    assert rep["verdict"] == icc.MISSING
    assert any("Pareto 前沿为空" in x for x in rep["issues"])


# ── 4. E36/E37/E40 维度不污染 ───────────────────────────────────────────────
def test_e36_e37_e40_unchanged(par):
    rep = icc.check_contracts(CONTRACT, ROOT)
    assert rep["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert rep["geometry_linkage"]["verdict"] == icc.PASS
    assert rep["geometry_linkage"]["counts"]["n_broken"] == 27
    assert rep["bg_discrimination"]["verdict"] == icc.PASS
    assert rep["pareto_linkage"]["verdict"] == icc.PASS
    assert rep["overall"] == icc.PASS


def test_main_json_output_includes_pareto_linkage(capsys):
    code = icc.main(["--contract", str(CONTRACT), "--json"])
    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["overall"] == icc.PASS
    assert parsed["pareto_linkage"]["verdict"] == icc.PASS
    assert parsed["pareto_linkage"]["e18_guardrail"]["overestimate_x"] == 357.54


# ── 5. 只读性 ────────────────────────────────────────────────────────────────
def test_checker_does_not_mutate_evidence(par):
    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    watched = [E29_JSON, E30_DOC, EVIDENCE, CONTRACT]
    before = [sha(p) for p in watched]
    icc.check_pareto_linkage(ROOT)
    icc.check_contracts(CONTRACT, ROOT)
    assert before == [sha(p) for p in watched]
