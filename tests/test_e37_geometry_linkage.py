#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E37 几何链断链契约校验测试（2026-12-18，纯解析零 AEDT）。

覆盖：
1. E37 证据 JSON 结构 + E28 三处锚点 27 逐字对账；
2. 27 条断链全部 geometry_linkage=MISSING，分档 4/4=0 / 部分=1 / 变体=2 / 无字段=24；
3. 几何判据阈值 4/4（E28 反推：(4,True)=19、(3,False)=2、(0,False)=26）；
4. 三态判定：缺口正确点名→PASS、台账锚点漂移→MISSING、4/4 偷补→STALE；
5. E36 字段级 PASS 与 E37 几何链 MISSING 分列（A5/A6/C2/HARD 交叉引用）；
6. §0 影响数字：语料占比 15.4286%、误并入 68.42%→41.30%；
7. 只读性：check_contracts/check_geometry_linkage 前后证据 SHA 一致。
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

EVIDENCE = ROOT / "projects/results/ipm8p48s/e37_geometry_linkage_2026-12-18.json"
CONTRACT = ROOT / "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"


@pytest.fixture(scope="module")
def ev() -> dict:
    return json.loads(EVIDENCE.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def geom() -> dict:
    return icc.check_geometry_linkage(ROOT)


# ── 1. 证据结构与锚点 ───────────────────────────────────────────────────────
def test_evidence_exists_and_stage(ev):
    assert EVIDENCE.is_file()
    assert ev["stage"] == "E37"
    assert ev["date"] == "2026-12-18"
    assert ev["verdict"] == icc.PASS


def test_e28_four_anchors_all_27(ev, geom):
    anchors = ev["anchors"]
    assert set(anchors) == {
        "index_fea_no_geometry", "book_by_kind",
        "book_n_fea_without_geometry", "book_valid_case_rate",
    }
    assert all(v == 27 for v in anchors.values())
    assert all(v == 27 for v in geom["anchors"].values())


def test_27_broken_chains_listed_verbatim(ev, geom):
    paths = [b["path"] for b in ev["broken_chains"]]
    assert len(paths) == 27
    assert len(set(paths)) == 27
    assert set(paths) == {b["path"] for b in geom["broken"]}


# ── 2. 几何链 MISSING + 分档 ────────────────────────────────────────────────
def test_all_27_geometry_linkage_missing(ev, geom):
    assert ev["counts"]["n_broken"] == 27
    assert ev["counts"]["MISSING"] == 27
    assert all(b["geometry_linkage"] == icc.MISSING for b in ev["broken_chains"])
    assert all(b["geometry_linkage"] == icc.MISSING for b in geom["broken"])


def test_no_broken_chain_is_4_of_4(ev, geom):
    assert ev["counts"]["STRICT_4_OF_4"] == 0
    assert geom["counts"]["STRICT_4_OF_4"] == 0
    assert all(not b["has_strict_geometry"] for b in geom["broken"])


def test_subclass_breakdown_0_1_2_24(ev, geom):
    for key in ("PARTIAL_STRICT", "VARIANT_NAMING_ONLY", "NO_GEOMETRY_FIELD"):
        assert ev["counts"][key] == geom["counts"][key]
    assert geom["counts"]["PARTIAL_STRICT"] == 1      # e21_rediagnose 3/4
    assert geom["counts"]["VARIANT_NAMING_ONLY"] == 2  # e8_fea / e8_post_b1 (pm_t_mm)
    assert geom["counts"]["NO_GEOMETRY_FIELD"] == 24
    assert sum(geom["counts"][k] for k in
               ("STRICT_4_OF_4", "PARTIAL_STRICT", "VARIANT_NAMING_ONLY", "NO_GEOMETRY_FIELD")) == 27


def test_hard_checks_all_pass(ev):
    hc = {h["id"]: h["verdict"] for h in ev["hard_checks"]}
    assert hc == {
        "GEOMETRY_LINKAGE_ALL_27_MISSING": icc.PASS,
        "E28_ANCHORS_THREE_WAY_CONSISTENT": icc.PASS,
        "THERMAL_HARD_CHECK_UNAFFECTED": icc.PASS,
    }


# ── 3. 几何判据阈值 4/4 ─────────────────────────────────────────────────────
def test_strict_geom_dims_threshold():
    assert icc.MIN_STRICT_GEOM_DIMS == 4
    assert set(icc.STRICT_GEOM_DIMS) == {"pm_t", "pole_arc", "cps", "core_od"}
    # 3/4 不算（e21_rediagnose 实证）
    obj = {"geometry": {"pole_arc": 0.82, "cps": 7, "core_od": 89.73, "t_pm": 0.96}}
    assert icc.strict_geom_dims(obj) == {"pole_arc", "cps", "core_od"}
    assert len(icc.strict_geom_dims(obj)) < icc.MIN_STRICT_GEOM_DIMS
    assert "geometry.t_pm" in icc.variant_geom_fields(obj)


def test_full_4_of_4_counts_as_geometry():
    obj = {"geometry": {"pm_t": 0.65, "pole_arc": 0.9, "cps": 8, "core_od": 90.35}}
    assert icc.strict_geom_dims(obj) == {"pm_t", "pole_arc", "cps", "core_od"}


# ── 4. 三态判定 ─────────────────────────────────────────────────────────────
def test_real_report_pass(geom):
    assert geom["verdict"] == icc.PASS
    assert geom["issues"] == []


def test_anchor_drift_yields_missing(tmp_path: Path, monkeypatch):
    """台账锚点被改成非 27 → MISSING（台账漂移，非冒充）。"""
    idx = json.loads((ROOT / icc.LEDGER_INDEX).read_text(encoding="utf-8-sig"))
    idx["records"] = [r for r in idx["records"] if r.get("kind") != "fea_no_geometry"][:1]
    (tmp_path / "idx.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    book = json.loads((ROOT / icc.LEDGER_BOOK).read_text(encoding="utf-8-sig"))
    (tmp_path / "book.json").write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(icc, "LEDGER_INDEX", "idx.json")
    monkeypatch.setattr(icc, "LEDGER_BOOK", "book.json")
    rep = icc.check_geometry_linkage(tmp_path)
    assert rep["verdict"] == icc.MISSING
    assert any("锚点漂移" in x for x in rep["issues"])


def test_sneaked_4_of_4_yields_stale(tmp_path: Path, monkeypatch):
    """某条断链被偷补成 4/4 全齐几何 → STALE（冒充有上游）。"""
    idx = json.loads((ROOT / icc.LEDGER_INDEX).read_text(encoding="utf-8-sig"))
    broken = [r for r in idx["records"] if r.get("kind") == "fea_no_geometry"]
    # 偷补第一条：写一份带完整四元组的证据到临时目录，index 指向它
    target = broken[0]
    rel = target["path"]
    fake = tmp_path / rel
    fake.parent.mkdir(parents=True, exist_ok=True)
    obj = json.loads((ROOT / rel).read_text(encoding="utf-8-sig"))
    obj["geometry"] = {"pm_t": 0.65, "pole_arc": 0.9, "cps": 8, "core_od": 90.35}
    fake.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "idx.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "book.json").write_text(
        (ROOT / icc.LEDGER_BOOK).read_text(encoding="utf-8-sig"), encoding="utf-8"
    )
    monkeypatch.setattr(icc, "LEDGER_INDEX", "idx.json")
    monkeypatch.setattr(icc, "LEDGER_BOOK", "book.json")
    rep = icc.check_geometry_linkage(tmp_path)
    assert rep["verdict"] == icc.STALE
    assert any("4/4 全齐" in x for x in rep["issues"])


def test_ledger_file_missing_yields_missing(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(icc, "LEDGER_INDEX", "no_such_index.json")
    monkeypatch.setattr(icc, "LEDGER_BOOK", "no_such_book.json")
    rep = icc.check_geometry_linkage(tmp_path)
    assert rep["verdict"] == icc.MISSING


# ── 5. E36 字段级 PASS 与几何链 MISSING 分列 ────────────────────────────────
def test_e36_cross_link_four_stages(ev):
    ids = [c["stage_id"] for c in ev["e36_cross_link"]["cross"]]
    assert ids == ["A5", "A6", "C2", "HARD:THERMAL_INPUT_TRUE_MACHINE_ONLY"]
    assert all(c["level_verdict"] == "PASS" and c["geometry_linkage"] == "MISSING"
               for c in ev["e36_cross_link"]["cross"])
    consumed = ev["e36_cross_link"]["consumed_broken_paths"]
    assert "projects/results/ipm8p48s/m3_load_check.json" in consumed
    assert "projects/results/e8e6/e8_post_b1_pad1248.json" in consumed


def test_e36_stage_verdicts_not_polluted(geom):
    """check_contracts 主入口：E36 16 级仍全 PASS，E37 维度单独承载。"""
    rep = icc.check_contracts(CONTRACT, ROOT)
    assert rep["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert rep["overall"] == icc.PASS
    assert rep["geometry_linkage"]["verdict"] == icc.PASS
    assert rep["geometry_linkage"]["counts"]["MISSING"] == 27


# ── 6. §0 影响 ──────────────────────────────────────────────────────────────
def test_section0_impact_numbers(ev, geom):
    s0 = ev["section0_impact"]
    assert s0 == geom["section0"]
    assert s0["n_corpus_json"] == 175
    assert s0["n_broken"] == 27
    assert s0["broken_share_pct"] == 15.4286
    assert s0["valid_case_rate_all"] == pytest.approx(0.6842105263157895)
    assert s0["valid_case_rate_prescreened"] == 0.5
    assert s0["n_verdict_pass"] == 6
    assert s0["n_verdict_fail"] == 19
    assert s0["n_verdict_unknown"] == 2
    assert s0["rate_if_misadmitted"] == pytest.approx(0.413043, abs=1e-6)


# ── 7. 只读性 ───────────────────────────────────────────────────────────────
def test_checker_does_not_mutate_ledger(geom):
    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    watched = [ROOT / icc.LEDGER_INDEX, ROOT / icc.LEDGER_BOOK, EVIDENCE, CONTRACT]
    before = [sha(p) for p in watched]
    icc.check_geometry_linkage(ROOT)
    icc.check_contracts(CONTRACT, ROOT)
    assert before == [sha(p) for p in watched]


def test_main_json_output_includes_geometry_linkage(capsys):
    code = icc.main(["--contract", str(CONTRACT), "--json"])
    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["overall"] == icc.PASS
    assert parsed["geometry_linkage"]["counts"]["n_broken"] == 27
