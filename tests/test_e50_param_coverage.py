#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E50 护栏：B3 6 组 34 CLI 参数逐项覆盖度索引 + 真机/解析分档三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e50_param_coverage_index as idx_mod  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX_REL = "projects/results/ipm8p48s/e50_param_coverage_2026-12-24.json"
INDEX = ROOT / INDEX_REL
BASELINE_REL = icc.E50_BASELINE


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_param_coverage(ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _hids(report: dict) -> set[str]:
    return {h["id"] for h in report["hard_checks"] if h["verdict"] != icc.PASS}


def _refresh_sha(index: dict, root: Path) -> None:
    """仅刷新测试副本的 LF 归一化 SHA 表，隔离单项硬校验。"""
    for rel in index.get("evidence_sha256_lf", {}):
        p = root / rel
        if p.is_file():
            index["evidence_sha256_lf"][rel] = hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _fake_root(tmp_path: Path, index_mutate=None, json_mutate=None,
               doc_mutate=None, src_mutate=None, refresh_sha: bool = False) -> Path:
    """构造只读测试副本：索引 + 真机白名单证据 + 基线 + 被引源码/单测 + 锚点文档。"""
    idx = _read_index()
    refs = {BASELINE_REL, icc.E50_SPECS_SRC, INDEX_REL}
    for e in idx["params"]:
        for r in e["build_refs"]:
            refs.add(r.split("::", 1)[0])
        for t in e["unit_tests"]:
            refs.add(t["file"])
    for rel in sorted(refs):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_file():
            text = src.read_text(encoding="utf-8")
            if src_mutate:
                text = src_mutate(rel, text)
            dst.write_text(text, encoding="utf-8", newline="\n")
    for rel in sorted(icc.E50_WHITELIST):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if json_mutate:
            data = json.loads(src.read_text(encoding="utf-8"))
            json_mutate(rel, data)
            dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                           encoding="utf-8", newline="\n")
        else:
            shutil.copy2(src, dst)
    for rel in ("docs/BACKLOG.md", "docs/DAILY_LESSONS.md"):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text(encoding="utf-8")
        if doc_mutate:
            text = doc_mutate(rel, text)
        dst.write_text(text, encoding="utf-8", newline="\n")
    if index_mutate:
        index_mutate(idx)
    if refresh_sha:
        _refresh_sha(idx, tmp_path)
    (tmp_path / INDEX_REL).write_text(
        json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_e50_real_repo_all_hard_checks_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == 10
    assert not _hids(rep)
    assert rep["total_params"] == 34


def test_e50_index_34_keys_match_baseline_and_ast(rep):
    idx = _read_index()
    flat = {k for g in icc.E50_GROUPS
            for k in _read_baseline()["param_groups"][g]}
    specs = idx_mod.specs_from_ast(ROOT)
    assert set(specs) == flat == {e["param"] for e in idx["params"]}
    assert len(idx["params"]) == 34 == idx["total_params"]


def _read_baseline() -> dict:
    return json.loads((ROOT / BASELINE_REL).read_text(encoding="utf-8"))


def test_e50_group_sizes_6_8_5_5_7_3(rep):
    idx = _read_index()
    assert idx["groups"] == list(icc.E50_GROUPS)
    assert idx["group_sizes"] == {"stator": 6, "slot": 8, "winding": 5,
                                  "rotor": 5, "execute": 7, "validate": 3}
    assert {g: v["total"] for g, v in idx["group_counts"].items()} == idx["group_sizes"]


def test_e50_defaults_and_units_match_source(rep):
    idx = _read_index()
    flat = {k: v for g in icc.E50_GROUPS
            for k, v in _read_baseline()["param_groups"][g].items()}
    specs = idx_mod.specs_from_ast(ROOT)
    for e in idx["params"]:
        assert e["default"] == flat[e["param"]]
        assert e["specs_default"] == specs[e["param"]]["default"]
        assert e["unit"] == specs[e["param"]]["unit"]


def test_e50_tiers_recomputed_23_11_0(rep):
    assert rep["declared_counts"] == rep["counts"]
    assert rep["counts"] == {"REAL_FEA_VERIFIED": 23, "ANALYTIC_ONLY": 11,
                             "UNVERIFIED": 0}
    idx = _read_index()
    for p in idx["params"]:
        r = icc.e50_reclassify(p, p["effective_default"], icc.E50_WHITELIST, ROOT)
        assert r["tier"] == p["tier"]
        assert r["ok"]


def test_e50_analytic_only_list_verbatim(rep):
    idx = _read_index()
    got = sorted(p["param"] for p in idx["params"]
                 if p["tier"] == "ANALYTIC_ONLY")
    assert got == sorted(["coil-pitch", "layers", "wire-diam", "wind-wire",
                          "glue-gap", "rotor-id", "case", "run",
                          "check-only", "json", "quiet"])


def test_e50_non_default_variants_12_named(rep):
    idx = _read_index()
    assert rep["n_non_default_real_fea"] == idx["n_non_default_real_fea"] == 12
    got = [p["param"] for p in idx["params"] if p["non_default_in_real_fea"]]
    assert got == ["stator-od", "stator-id", "airgap", "stack", "Hs2",
                   "cps", "tpm", "pole-arc", "init-deg", "imax", "stop", "dt"]


def test_e50_control_params_never_real_fea(rep):
    idx = _read_index()
    ctrl = [p for p in idx["params"] if p["consumption"] == "control_only"]
    assert sorted(p["param"] for p in ctrl) == sorted(
        ["case", "run", "check-only", "json", "quiet"])
    assert all(p["tier"] == "ANALYTIC_ONLY" and not p["real_fea_evidence"]
               for p in ctrl)


def test_e50_evidence_whitelist_excludes_analytic(rep):
    idx = _read_index()
    assert idx["real_fea_evidence_whitelist"] == icc.E50_WHITELIST
    assert not (set(icc.E50_WHITELIST) & icc.E50_FORBIDDEN_EVIDENCE)
    assert "projects/results/ipm8p48s/sweep_b4x.json" in icc.E50_FORBIDDEN_EVIDENCE
    assert BASELINE_REL in icc.E50_FORBIDDEN_EVIDENCE


def test_e50_generator_reproduces_index(rep):
    regen = idx_mod.build_index(ROOT, "2026-12-24")
    disk = _read_index()
    assert regen["counts"] == disk["counts"]
    assert regen["group_counts"] == disk["group_counts"]
    assert regen["n_non_default_real_fea"] == disk["n_non_default_real_fea"]
    assert regen["evidence_sha256_lf"] == disk["evidence_sha256_lf"]
    assert [p["param"] for p in regen["params"]] == [p["param"] for p in disk["params"]]


def test_e50_consumption_refs_exist(rep):
    idx = _read_index()
    for p in idx["params"]:
        assert p["build_refs"]
        for ref in p["build_refs"]:
            rel, sym = ref.split("::", 1)
            assert sym in (ROOT / rel).read_text(encoding="utf-8")


def test_e50_unit_test_links_exist(rep):
    idx = _read_index()
    for p in idx["params"]:
        assert len(p["unit_tests"]) >= 2
        for t in p["unit_tests"]:
            assert "def " + t["test"] + "(" in (ROOT / t["file"]).read_text(encoding="utf-8")


def test_e50_doc_anchors_and_sha_ok(rep):
    idx = _read_index()
    assert rep["doc_anchors_ok"] is True
    assert rep["sha256_ok"] is True
    for rel, sha in idx["evidence_sha256_lf"].items():
        lf = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(lf).hexdigest() == sha


def test_e50_read_only_sha_unchanged():
    """check_contracts 只读：E50 证据与基线 SHA 前后逐位一致。"""
    idx = _read_index()
    paths = list(idx["evidence_sha256_lf"])
    before = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    icc.check_contracts(root=ROOT)
    after = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    assert before == after


def test_e50_does_not_pollute_e36_counts():
    report = icc.check_contracts(root=ROOT)
    assert report["overall"] == icc.PASS
    assert report["counts"] == {icc.PASS: 16, icc.MISSING: 0, icc.STALE: 0}
    assert report["param_coverage"]["verdict"] == icc.PASS


# ── 三态护栏：STALE ───────────────────────────────────────────────────────────

def test_e50_tier_inflation_to_real_fea_stale(tmp_path):
    def mutate(idx):
        for p in idx["params"]:
            if p["param"] == "coil-pitch":
                p["tier"] = "REAL_FEA_VERIFIED"
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "TIERS_RECOMPUTED_FROM_DISK" in _hids(r)


def test_e50_tier_deflation_to_analytic_stale(tmp_path):
    def mutate(idx):
        for p in idx["params"]:
            if p["param"] == "tpm":
                p["tier"] = "ANALYTIC_ONLY"
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "TIERS_RECOMPUTED_FROM_DISK" in _hids(r)


def test_e50_evidence_value_drift_stale(tmp_path):
    def jam(rel, data):
        if rel.endswith("e34_p2_top1_check_2026-12-18.json"):
            data["geometry"]["pm_t"] = 0.99
    r = icc.check_param_coverage(_fake_root(tmp_path, json_mutate=jam, refresh_sha=True))
    assert r["verdict"] == icc.STALE
    assert "EVIDENCE_VALUES_VERBATIM" in _hids(r)
    assert "TIERS_RECOMPUTED_FROM_DISK" in _hids(r)


def test_e50_evidence_field_missing_stale(tmp_path):
    def jam(rel, data):
        if rel.endswith("e38_top1_load_rediagnose_2026-12-21.json"):
            data["excitation"].pop("imax_a", None)
    r = icc.check_param_coverage(_fake_root(tmp_path, json_mutate=jam, refresh_sha=True))
    assert r["verdict"] == icc.STALE
    assert "EVIDENCE_VALUES_VERBATIM" in _hids(r)


def test_e50_whitelist_injection_analytic_prescreen_stale(tmp_path):
    def mutate(idx):
        idx["real_fea_evidence_whitelist"]["projects/results/ipm8p48s/sweep_b4x.json"] = "伪真机"
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "NO_ANALYTIC_PRESCREEN_AS_REAL_FEA" in _hids(r)


def test_e50_forbidden_evidence_path_stale(tmp_path):
    def mutate(idx):
        for p in idx["params"]:
            if p["param"] == "imax":
                p["real_fea_evidence"].append({
                    "path": "projects/results/ipm8p48s/sweep_b4x.json",
                    "json_path": "summary.total", "match_mode": "equal",
                    "role": "伪真机", "value": 24, "field_ok": True, "matched": False,
                })
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "TIERS_RECOMPUTED_FROM_DISK" in _hids(r)
    assert "EVIDENCE_VALUES_VERBATIM" in _hids(r)


def test_e50_param_key_drift_stale(tmp_path):
    def mutate(idx):
        idx["params"][0]["param"] = "stator-od-fake"
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "PARAM_KEYS_34_VERBATIM" in _hids(r)


def test_e50_param_count_drop_stale(tmp_path):
    def mutate(idx):
        idx["params"].pop()
        idx["total_params"] = 33
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "PARAM_KEYS_34_VERBATIM" in _hids(r)
    assert "COUNTS_RECOMPUTED" in _hids(r)


def test_e50_counts_drift_stale(tmp_path):
    def mutate(idx):
        idx["counts"]["REAL_FEA_VERIFIED"] = 34
        idx["counts"]["ANALYTIC_ONLY"] = 0
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "COUNTS_RECOMPUTED" in _hids(r)


def test_e50_build_ref_symbol_drift_stale(tmp_path):
    def mutate(idx):
        for p in idx["params"]:
            if p["param"] == "tpm":
                p["build_refs"].append("run_motor.py::no_such_symbol")
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "CONSUMPTION_REFS_EXIST" in _hids(r)


def test_e50_unit_test_link_broken_stale(tmp_path):
    def mutate(idx):
        for p in idx["params"]:
            if p["param"] == "cps":
                p["unit_tests"].append({"file": "tests/test_run_motor.py",
                                        "test": "test_does_not_exist"})
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.STALE
    assert "UNIT_TEST_LINKS_EXIST" in _hids(r)


def test_e50_doc_anchor_drift_stale(tmp_path):
    def mutate_doc(rel, text):
        if rel == "docs/BACKLOG.md":
            return text.replace("| E50 | **34 参数逐项覆盖度索引 + 契约校验**", "| E50 | 已漂移 |")
        return text
    r = icc.check_param_coverage(_fake_root(tmp_path, doc_mutate=mutate_doc))
    assert r["verdict"] == icc.STALE
    assert "DOC_ANCHORS_AND_SHA256" in _hids(r)


def test_e50_sha_content_tamper_stale_not_eol(tmp_path):
    def jam(rel, data):
        if rel.endswith("e49_top1_full_loss_2026-12-24.json"):
            data["design"]["cps"] = 99
    r = icc.check_param_coverage(_fake_root(tmp_path, json_mutate=jam))
    assert r["verdict"] == icc.STALE
    assert "DOC_ANCHORS_AND_SHA256" in _hids(r)


def test_e50_sha_eol_variant_not_content_tamper(tmp_path):
    """行尾 CRLF/LF 差不算篡改（与 E46 CI 根因修复同口径）。"""
    root = _fake_root(tmp_path)
    for rel in icc.E50_WHITELIST:
        p = root / rel
        p.write_text(p.read_text(encoding="utf-8"), encoding="utf-8", newline="\r\n")
    assert icc.check_param_coverage(root)["verdict"] == icc.PASS


# ── 三态护栏：MISSING ─────────────────────────────────────────────────────────

def test_e50_missing_index_is_missing(tmp_path):
    root = _fake_root(tmp_path)
    (root / INDEX_REL).unlink()
    r = icc.check_param_coverage(root)
    assert r["verdict"] == icc.MISSING
    assert "E50 参数覆盖度索引缺失" in r["issues"]


def test_e50_missing_required_field_is_missing(tmp_path):
    def mutate(idx):
        del idx["params"][0]["unit_tests"]
    r = icc.check_param_coverage(_fake_root(tmp_path, index_mutate=mutate))
    assert r["verdict"] == icc.MISSING
    assert any("缺字段" in i for i in r["issues"])


def test_e50_missing_baseline_is_missing(tmp_path):
    root = _fake_root(tmp_path)
    (root / BASELINE_REL).unlink()
    assert icc.check_param_coverage(root)["verdict"] == icc.MISSING
