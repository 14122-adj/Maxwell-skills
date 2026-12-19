#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E40 判别三态契约校验测试（2026-12-19，纯解析零 AEDT）。

覆盖：
1. 证据 JSON 结构 + E34/E32 判别实值逐字对账；
2. 判决线来源 GUARD_BG[0]/(1−BG_REL_ERR)=0.713342 与 CLOSED_LOOP §6 锚点；
3. E34 三态重算（band 闭区间 CONFIRMED / guard 内 PARTIAL / guard 外 REFUTED）；
4. E32 判决线护栏（原始窗通过→RAW_WINDOW_ONLY，冒充触发 STALE）；
5. 三态判定：真实报告 PASS / 文档锚点漂移 STALE / 三态篡改 STALE / 证据缺失 MISSING；
6. E36 16 级 PASS 不污染 + E37 几何链 27 条独立承载；
7. 只读性：check_contracts/check_bg_discrimination 前后证据 SHA 一致。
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

EVIDENCE = ROOT / "projects/results/ipm8p48s/e40_bg_discrimination_2026-12-19.json"
CONTRACT = ROOT / "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"
E34_JSON = ROOT / icc.E40_E34_JSON
E32_JSON = ROOT / icc.E40_E32_JSON


@pytest.fixture(scope="module")
def ev() -> dict:
    return json.loads(EVIDENCE.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def disc() -> dict:
    return icc.check_bg_discrimination(ROOT)


# ── 1. 证据结构与实值对账 ────────────────────────────────────────────────────
def test_evidence_exists_and_verdict(ev):
    assert EVIDENCE.is_file()
    assert ev["stage"] == "E40"
    assert ev["date"] == "2026-12-19"
    assert ev["verdict"] == icc.PASS


def test_e34_real_values_verbatim(ev, disc):
    e34 = json.loads(E34_JSON.read_text(encoding="utf-8-sig"))
    declared = e34["e34_discrimination"]
    assert ev["e34_discrimination"]["bg_measured_T"] == declared["bg_measured_T"] == 0.737171
    assert ev["e34_discrimination"]["declared_verdict"] == declared["verdict"] == "CONFIRMED"
    assert disc["e34"]["recalc"]["verdict"] == "CONFIRMED"
    assert declared["in_band"] is True and declared["in_guard"] is True


def test_e32_real_bg_verbatim(ev, disc):
    e32 = json.loads(E32_JSON.read_text(encoding="utf-8-sig"))
    bg = e32["flux_density"]["gap"]["b_max"]
    assert bg == 0.71897746811
    assert ev["e32_decision"]["bg_T"] == bg
    assert disc["e32"]["bg_T"] == bg
    assert disc["e32"]["decision"]["verdict"] == "CONFIRMED"
    assert disc["e32"]["decision"]["raw_window_only"] is False


def test_e34_constants_match_e31_source(ev):
    assert ev["e34_constants"]["band"] == [0.727278, 0.741140]
    assert ev["e34_constants"]["guarded"] == [0.706608, 0.891504]
    assert ev["e34_constants"]["min_margin_target"] == 0.111792


# ── 2. 判决线来源与文档锚点 ──────────────────────────────────────────────────
def test_decision_line_source_formula(ev, disc):
    ls = disc["line_source"]
    assert ls["guard_bg0"] == 0.706608
    assert ls["bg_rel_err"] == 0.00944
    assert ls["line_recalc_T"] == 0.713342
    assert ls["line_recalc_T"] == ls["line_contract_T"] == icc.E40_DECISION_LINE_T
    assert ev["decision_line"]["source_formula"] == "GUARD_BG[0]/(1−BG_REL_ERR)"


def test_doc_anchors_verbatim(disc):
    assert disc["doc_anchors"]["verdict"] == icc.PASS
    assert disc["doc_anchors"]["missing"] == []
    doc = (ROOT / icc.E40_CLOSED_LOOP_DOC).read_text(encoding="utf-8-sig")
    for anchor in disc["doc_anchors"]["anchors"]:
        assert anchor in doc


# ── 3. E34 三态重算 ──────────────────────────────────────────────────────────
def test_e34_band_closed_interval_confirmed():
    assert icc.e40_reclassify(0.727278)["verdict"] == "CONFIRMED"
    assert icc.e40_reclassify(0.741140)["verdict"] == "CONFIRMED"
    assert icc.e40_reclassify(0.734209)["verdict"] == "CONFIRMED"


def test_e34_guard_inner_partial():
    assert icc.e40_reclassify(0.706608)["verdict"] == "PARTIAL"
    assert icc.e40_reclassify(0.891504)["verdict"] == "PARTIAL"
    assert icc.e40_reclassify(0.71)["verdict"] == "PARTIAL"


def test_e34_outside_guard_refuted():
    assert icc.e40_reclassify(0.70)["verdict"] == "REFUTED"
    assert icc.e40_reclassify(0.90)["verdict"] == "REFUTED"
    assert icc.e40_reclassify(0.706607)["verdict"] == "REFUTED"


def test_boundary_cases_in_evidence(ev):
    b = ev["boundary_cases"]
    assert b["e34_band_lo"] == b["e34_band_hi"] == "CONFIRMED"
    assert b["e34_guard_lo"] == b["e34_guard_hi"] == "PARTIAL"
    assert b["e34_below_guard"] == b["e34_above_guard"] == "REFUTED"
    assert b["raw_window_only"] == "RAW_WINDOW_ONLY"
    assert b["at_line"] == "CONFIRMED"
    assert b["below_raw"] == "REFUTED"


# ── 4. E32 判决线护栏（核心：原始窗冒充） ────────────────────────────────────
def test_e32_at_line_confirmed():
    d = icc.e32_decision(0.713342)
    assert d["verdict"] == "CONFIRMED"
    assert d["raw_window_only"] is False


def test_e32_raw_window_only_flagged():
    """仅原始窗通过、未过判决线 → RAW_WINDOW_ONLY（冒充护栏）。"""
    d = icc.e32_decision(0.713341)
    assert d["verdict"] == "RAW_WINDOW_ONLY"
    assert d["raw_window_only"] is True
    assert "不得冒充" in d["note"]


def test_e32_below_raw_refuted():
    d = icc.e32_decision(0.69)
    assert d["verdict"] == "REFUTED"
    assert d["raw_window_only"] is False


def test_hard_checks_all_pass(disc, ev):
    hc = {h["id"]: h["verdict"] for h in disc["hard_checks"]}
    assert hc == {
        "E34_THREE_STATE_SELFCONSISTENT": icc.PASS,
        "E32_DECISION_LINE_NOT_RAW_WINDOW": icc.PASS,
        "DOC_CLOSED_LOOP_SECTION6_ANCHOR": icc.PASS,
        "JUDGE_LINE_SOURCE_GUARD_BG": icc.PASS,
    }
    assert {h["id"]: h["verdict"] for h in ev["hard_checks"]} == hc


# ── 5. 三态判定 ──────────────────────────────────────────────────────────────
def test_real_report_pass(disc):
    assert disc["verdict"] == icc.PASS
    assert disc["issues"] == []


def test_three_state_tamper_yields_stale(tmp_path: Path, monkeypatch):
    """E34 verdict 声明被篡改（Bg 未变）→ STALE。"""
    e34 = json.loads((ROOT / icc.E40_E34_JSON).read_text(encoding="utf-8-sig"))
    e34["e34_discrimination"]["verdict"] = "REFUTED"  # 与 Bg=0.737171 重算 CONFIRMED 冲突
    rel = icc.E40_E34_JSON
    fake = tmp_path / rel
    fake.parent.mkdir(parents=True, exist_ok=True)
    fake.write_text(json.dumps(e34, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(icc, "E40_E34_JSON", rel)
    monkeypatch.setattr(icc, "E40_E32_JSON", icc.E40_E32_JSON)
    # CLOSED_LOOP 文档与证据需复制到 tmp_path（校验器从 root 读）
    doc_rel = icc.E40_CLOSED_LOOP_DOC
    (tmp_path / doc_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / doc_rel).write_text(
        (ROOT / doc_rel).read_text(encoding="utf-8-sig"), encoding="utf-8"
    )
    e32_rel = icc.E40_E32_JSON
    (tmp_path / e32_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / e32_rel).write_text(
        (ROOT / e32_rel).read_text(encoding="utf-8-sig"), encoding="utf-8"
    )
    rep = icc.check_bg_discrimination(tmp_path)
    assert rep["verdict"] == icc.STALE
    assert any("三态冒充" in x for x in rep["issues"])


def test_raw_window_impersonation_yields_stale(tmp_path: Path, monkeypatch):
    """E32 Bg 被改成仅原始窗通过（0.71 < 0.713342）→ STALE（冒充护栏）。"""
    e32 = json.loads((ROOT / icc.E40_E32_JSON).read_text(encoding="utf-8-sig"))
    e32["flux_density"]["gap"]["b_max"] = 0.71
    rel32 = icc.E40_E32_JSON
    (tmp_path / rel32).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel32).write_text(json.dumps(e32, ensure_ascii=False), encoding="utf-8")
    rel34 = icc.E40_E34_JSON
    (tmp_path / rel34).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel34).write_text(
        (ROOT / rel34).read_text(encoding="utf-8-sig"), encoding="utf-8"
    )
    doc_rel = icc.E40_CLOSED_LOOP_DOC
    (tmp_path / doc_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / doc_rel).write_text(
        (ROOT / doc_rel).read_text(encoding="utf-8-sig"), encoding="utf-8"
    )
    rep = icc.check_bg_discrimination(tmp_path)
    assert rep["verdict"] == icc.STALE
    assert any("冒充" in x for x in rep["issues"])


def test_raw_pass_but_refuted_yields_stale(tmp_path: Path, monkeypatch):
    """原始窗 checks=PASS 但 Bg 落在原始窗外（判决线 REFUTED）→ 口径混用 STALE。"""
    e32 = json.loads((ROOT / icc.E40_E32_JSON).read_text(encoding="utf-8-sig"))
    e32["flux_density"]["gap"]["b_max"] = 0.69  # 原始窗外，decision=REFUTED
    rel32 = icc.E40_E32_JSON
    (tmp_path / rel32).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel32).write_text(json.dumps(e32, ensure_ascii=False), encoding="utf-8")
    for rel in (icc.E40_E34_JSON, icc.E40_CLOSED_LOOP_DOC):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(
            (ROOT / rel).read_text(encoding="utf-8-sig"), encoding="utf-8"
        )
    rep = icc.check_bg_discrimination(tmp_path)
    assert rep["verdict"] == icc.STALE
    assert any("口径混用" in x for x in rep["issues"])


def test_doc_anchor_drift_yields_stale(tmp_path: Path, monkeypatch):
    """CLOSED_LOOP §6 锚点被删 → STALE。"""
    for rel in (icc.E40_E34_JSON, icc.E40_E32_JSON):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(
            (ROOT / rel).read_text(encoding="utf-8-sig"), encoding="utf-8"
        )
    doc_rel = icc.E40_CLOSED_LOOP_DOC
    doc = (ROOT / doc_rel).read_text(encoding="utf-8-sig")
    doc = doc.replace(icc.E40_DECISION_ANCHOR, "唯一判别线已删除")
    (tmp_path / doc_rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / doc_rel).write_text(doc, encoding="utf-8")
    rep = icc.check_bg_discrimination(tmp_path)
    assert rep["verdict"] == icc.STALE
    assert rep["doc_anchors"]["missing"]


def test_evidence_missing_yields_missing(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(icc, "E40_E34_JSON", "no_such_e34.json")
    monkeypatch.setattr(icc, "E40_E32_JSON", "no_such_e32.json")
    monkeypatch.setattr(icc, "E40_CLOSED_LOOP_DOC", "no_such_doc.md")
    rep = icc.check_bg_discrimination(tmp_path)
    assert rep["verdict"] == icc.MISSING


def test_line_source_drift_yields_stale(monkeypatch):
    """判决线常量被放宽（如改 0.70）→ 来源自洽失败 STALE。"""
    monkeypatch.setattr(icc, "E40_DECISION_LINE_T", 0.70)
    rep = icc.check_bg_discrimination(ROOT)
    assert rep["verdict"] == icc.STALE
    assert any("判决线来源漂移" in x for x in rep["issues"])


# ── 6. E36/E37 维度不污染 ────────────────────────────────────────────────────
def test_e36_16_pass_unchanged(disc):
    rep = icc.check_contracts(CONTRACT, ROOT)
    assert rep["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert rep["geometry_linkage"]["verdict"] == icc.PASS
    assert rep["geometry_linkage"]["counts"]["n_broken"] == 27
    assert rep["bg_discrimination"]["verdict"] == icc.PASS
    assert rep["overall"] == icc.PASS


def test_main_json_output_includes_bg_discrimination(capsys):
    code = icc.main(["--contract", str(CONTRACT), "--json"])
    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["overall"] == icc.PASS
    assert parsed["bg_discrimination"]["verdict"] == icc.PASS
    assert parsed["bg_discrimination"]["e34"]["declared_verdict"] == "CONFIRMED"


# ── 7. 只读性 ────────────────────────────────────────────────────────────────
def test_checker_does_not_mutate_evidence(disc):
    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    watched = [E34_JSON, E32_JSON, ROOT / icc.E40_CLOSED_LOOP_DOC, EVIDENCE, CONTRACT]
    before = [sha(p) for p in watched]
    icc.check_bg_discrimination(ROOT)
    icc.check_contracts(CONTRACT, ROOT)
    assert before == [sha(p) for p in watched]
