#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E42 ingest 迁移契约校验测试（2026-12-21，纯解析零 AEDT）。

覆盖：
1. 证据 JSON 结构 + E39 实值逐字对账（语料 7→8、h 0.8→0.7、可行域 113→113、
   翻转 33→34、Top-1 未迁移、margin 0.113288→0.117097、store SHA 三方一致）；
2. 纯函数：数值归一化拒 bool、design/top1 四元组解析、delta 独立重算、
   delta 对账、margin 护栏、guard 快照护栏；
3. 三态判定：真实 PASS / delta 篡改 / 可行域漂移 / Top-1 迁移 / margin 漂移 /
   guard 放宽 / store 被写 / 判别被重判 / 文档锚点漂移 → STALE；证据缺失 → MISSING；
4. E36 16 级 + E37 几何链 + E40 判别三态 + E41 Pareto 不污染；
5. 只读性：check_contracts/check_ingest_migration 前后证据与 store SHA 一致。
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

EVIDENCE = ROOT / "projects/results/ipm8p48s/e42_ingest_migration_2026-12-21.json"
CONTRACT = ROOT / "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"
E39_JSON = ROOT / icc.E42_E39_JSON
STORE_JSON = ROOT / icc.E42_STORE_JSON
DOC = ROOT / icc.E42_CLOSED_LOOP_DOC


@pytest.fixture(scope="module")
def ev() -> dict:
    return json.loads(EVIDENCE.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def ing() -> dict:
    return icc.check_ingest_migration(ROOT)


def _fake_root(tmp_path: Path, mutate=None, doc_mutate=None, store_mutate=None) -> Path:
    """复制 E39/CLOSED_LOOP/store 到 tmp_path，可选改写后供校验器读取。"""
    src = json.loads(E39_JSON.read_text(encoding="utf-8-sig"))
    if mutate:
        mutate(src)
    p = tmp_path / icc.E42_E39_JSON
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8", newline="\n")
    d = tmp_path / icc.E42_CLOSED_LOOP_DOC
    d.parent.mkdir(parents=True, exist_ok=True)
    text = DOC.read_text(encoding="utf-8-sig")
    if doc_mutate:
        text = doc_mutate(text)
    d.write_text(text, encoding="utf-8", newline="\n")
    s = tmp_path / icc.E42_STORE_JSON
    s.parent.mkdir(parents=True, exist_ok=True)
    blob = STORE_JSON.read_bytes()
    if store_mutate:
        blob = store_mutate(blob)
    s.write_bytes(blob)
    return tmp_path


# ── 1. 证据结构与实值对账 ────────────────────────────────────────────────────
def test_evidence_exists_and_verdict(ev):
    assert EVIDENCE.is_file()
    assert ev["case"] == "E42_E39_ingest_migration" and ev["stage"] == "E42"
    assert ev["date"] == "2026-12-21"
    assert ev["verdict"] == icc.PASS and not ev["issues"]


def test_migration_real_values_verbatim(ev, ing):
    m = ing["migration"]
    assert m == ev["migration"]
    assert m["n_corpus"] == {"before": 7, "after": 8}
    assert m["h"] == {"before": 0.8, "after": 0.7}
    assert m["calibrated_feasible"] == {"before": 113, "after": 113}
    assert m["n_verdict_flip"] == {"before": 33, "after": 34}


def test_top1_not_migrated_and_margin(ev, ing):
    d = ing["migration"]["top1_design"]
    assert d == ev["migration"]["top1_design"]
    assert tuple(d["before"]) == tuple(d["after"]) == icc.E42_TOP1_DESIGN
    assert ing["recomputed_delta"]["top1_moved"] is False
    assert ev["delta_declared"]["top1_moved"] is False
    mg = ing["migration"]["top1_min_margin"]
    assert mg == {"before": 0.113288, "after": 0.117097}
    assert mg["after"] > mg["before"]


def test_guard_snapshot_verbatim(ev, ing):
    g = ing["guards"]
    assert g == ev["guards"] and g["guard_ok"] is True
    assert g["declared_bands"] == icc.E42_DECLARED_BANDS
    assert g["guard_bg"] == pytest.approx(list(icc.E42_GUARD_BG))
    assert g["guard_bemf"] == pytest.approx(list(icc.E42_GUARD_BEMF))
    assert g["bands_unchanged"] is True
    assert g["shared_store_unchanged"] is True
    assert g["temp_store_used"] is True
    assert g["sha256_before"] == g["sha256_after"] == icc.E42_STORE_SHA256
    assert ing["migration"]["store_sha256_disk"] == icc.E42_STORE_SHA256


def test_e34_verdict_not_rejudged(ev, ing):
    assert ing["migration"]["e34_verdict"] == icc.E42_E34_VERDICT == "CONFIRMED"


def test_hard_checks_all_pass(ev, ing):
    assert ing["hard_checks"] == ev["hard_checks"]
    assert len(ing["hard_checks"]) == 8
    assert all(h["verdict"] == icc.PASS for h in ing["hard_checks"])
    assert ing["verdict"] == icc.PASS and not ing["issues"]


def test_doc_anchors_section6(ev, ing):
    a = ing["doc_anchors"]
    assert a == ev["doc_anchors"] and a["verdict"] == icc.PASS and not a["missing"]
    assert a["section6_anchors"] == [icc.E42_DECISION_ANCHOR, icc.E42_RAW_WINDOW_ANCHOR]
    assert all(x in a["anchors"] for x in a["section6_anchors"])


# ── 2. 纯函数 ────────────────────────────────────────────────────────────────
def test_num_rejects_bool():
    assert icc._e42_num(True) is None
    assert icc._e42_num(False) is None
    assert icc._e42_num("0.8") is None
    assert icc._e42_num(0.8) == 0.8


def test_design_tuple_and_top1_layer():
    design = {"t_pm": 0.96, "pole_arc": 0.83, "cps": 7, "skew_slot": 0.75}
    assert icc.e42_design_tuple(design) == icc.E42_TOP1_DESIGN
    assert icc.e42_design_tuple({"t_pm": 0.96}) is None
    assert icc.e42_top1_design({"top1": {"design": design}}) == icc.E42_TOP1_DESIGN
    assert icc.e42_top1_design({"top1": design}) is None  # 不许把 top1 当 design 层


def test_recompute_delta_independent(ev, ing):
    src = json.loads(E39_JSON.read_text(encoding="utf-8-sig"))
    rec = icc.e42_recompute_delta(src["before"], src["after"])
    assert rec == ing["recomputed_delta"] == ev["recomputed_delta"]
    assert rec["n_corpus"] == 1 and rec["h_changed"] is True
    assert rec["n_feasible"] == 0 and rec["n_flip"] == 1
    assert rec["top1_moved"] is False
    assert icc.e42_delta_agrees(rec, src["delta"]) is True
    assert icc.e42_delta_agrees(rec, {"n_corpus": 1}) is False  # 声明字段缺项即不认


def test_delta_agrees_tamper():
    rec = {"n_corpus": 1.0, "h_changed": True, "h_before": 0.8, "h_after": 0.7,
           "n_feasible": 0.0, "n_flip": 1.0, "top1_moved": False}
    ok = dict(rec)
    assert icc.e42_delta_agrees(rec, ok) is True
    for key, bad in (("n_corpus", 2), ("h_changed", False), ("n_feasible", 1),
                     ("n_flip", 0), ("top1_moved", True)):
        mutated = dict(ok)
        mutated[key] = bad
        assert icc.e42_delta_agrees(rec, mutated) is False
    assert icc.e42_delta_agrees(rec, None) is False


def test_margin_guard():
    rec = {"margin_before": 0.113288, "margin_after": 0.117097}
    assert icc.e42_margin_ok(rec) is True
    assert icc.e42_margin_ok({"margin_before": 0.113288, "margin_after": 0.113288}) is False
    assert icc.e42_margin_ok({"margin_before": 0.2, "margin_after": 0.117097}) is False
    assert icc.e42_margin_ok({"margin_before": None, "margin_after": 0.117097}) is False


def test_guard_snapshot_guard():
    src = json.loads(E39_JSON.read_text(encoding="utf-8-sig"))
    sha = icc.E42_STORE_SHA256
    assert icc.e42_guard_snapshot_ok(src["guards"], sha) is True
    relaxed = json.loads(json.dumps(src["guards"]))
    relaxed["declared_bands"]["bg"] = 0.02
    assert icc.e42_guard_snapshot_ok(relaxed, sha) is False
    assert icc.e42_guard_snapshot_ok(src["guards"], "0" * 64) is False
    assert icc.e42_guard_snapshot_ok(None, sha) is False


# ── 3. 三态护栏 ──────────────────────────────────────────────────────────────
def test_real_pass(tmp_path):
    assert icc.check_ingest_migration(_fake_root(tmp_path))["verdict"] == icc.PASS


def test_delta_tamper_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, mutate=lambda d: d["delta"].__setitem__("n_feasible", 1))
    )
    assert r["verdict"] == icc.STALE
    assert any("delta" in x for x in r["issues"])


def test_feasible_drift_stale(tmp_path):
    def mutate(d):
        d["after"]["grid"]["calibrated_feasible"] = 114
        d["delta"]["n_feasible"] = 1
    r = icc.check_ingest_migration(_fake_root(tmp_path, mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert any("可行域" in x for x in r["issues"])


def test_top1_migrated_stale(tmp_path):
    def mutate(d):
        d["after"]["top1"]["design"]["t_pm"] = 0.95
        d["delta"]["top1_moved"] = True
    r = icc.check_ingest_migration(_fake_root(tmp_path, mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert any("Top-1" in x for x in r["issues"])


def test_margin_drift_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, mutate=lambda d: d["after"]["top1"].__setitem__("min_margin", 0.2))
    )
    assert r["verdict"] == icc.STALE
    assert any("margin" in x for x in r["issues"])


def test_guard_relaxed_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, mutate=lambda d: d["guards"]["declared_bands"].__setitem__("bg", 0.02))
    )
    assert r["verdict"] == icc.STALE
    assert any("护栏" in x for x in r["issues"])


def test_store_sha_changed_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, store_mutate=lambda b: b + b"\n")
    )
    assert r["verdict"] == icc.STALE
    assert any("护栏" in x for x in r["issues"])


def test_discrimination_rejudged_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, mutate=lambda d: d["e34"]["discrimination"].__setitem__("verdict", "REFUTED"))
    )
    assert r["verdict"] == icc.STALE
    assert any("重判" in x for x in r["issues"])


def test_doc_anchor_drift_stale(tmp_path):
    r = icc.check_ingest_migration(
        _fake_root(tmp_path, doc_mutate=lambda t: t.replace(icc.E42_DECISION_ANCHOR, "判决线被删"))
    )
    assert r["verdict"] == icc.STALE
    assert any("锚点" in x for x in r["issues"])


def test_missing_evidence(tmp_path):
    root = _fake_root(tmp_path)
    (root / icc.E42_E39_JSON).unlink()
    r = icc.check_ingest_migration(root)
    assert r["verdict"] == icc.MISSING
    assert any("E39 证据缺失" in x for x in r["issues"])


def test_missing_delta_block(tmp_path):
    def mutate(d):
        del d["delta"]
    r = icc.check_ingest_migration(_fake_root(tmp_path, mutate=mutate))
    assert r["verdict"] == icc.MISSING
    assert any("delta 块缺失" in x for x in r["issues"])


# ── 4. 不污染其他维度 ────────────────────────────────────────────────────────
def test_other_dims_not_polluted():
    r = icc.check_contracts(CONTRACT, ROOT)
    assert r["overall"] == icc.PASS
    assert r["counts"] == {icc.PASS: 16, icc.MISSING: 0, icc.STALE: 0}
    for key in ("geometry_linkage", "bg_discrimination", "pareto_linkage", "ingest_migration"):
        assert r[key]["verdict"] == icc.PASS


def test_readonly_sha():
    paths = [E39_JSON, EVIDENCE, STORE_JSON]
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    icc.check_ingest_migration(ROOT)
    icc.check_contracts(CONTRACT, ROOT)
    after = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    assert before == after
