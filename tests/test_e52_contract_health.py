#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E52 护栏：契约校验器维度健康度自检三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e52_contract_health_index as e52  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX_REL = e52.OUT_REL
INDEX = ROOT / INDEX_REL
CHECKER = ROOT / e52.CHECKER_REL


@pytest.fixture(scope="module")
def health() -> dict:
    return e52.build_health(ROOT)


@pytest.fixture(scope="module")
def ref() -> dict:
    return e52.reflect_checker(CHECKER.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def report() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def test_reflected_dimensions_from_ast_not_handwritten(ref):
    tree = ast.parse(CHECKER.read_text(encoding="utf-8"))
    expected = sorted(n.name for n in tree.body
                      if isinstance(n, ast.FunctionDef)
                      and n.name.startswith("check_")
                      and n.name not in e52.BASE_CHECKS)
    assert [d["function"] for d in ref["dimensions"]] == expected
    assert len(expected) == 13
    assert ref["counts_expr"]["rows_only"] is True


def test_all_dimensions_wired_into_aggregate_and_table(ref):
    assert all(d["called_in_check_contracts"] for d in ref["dimensions"])
    assert all(d["in_return_dict"] for d in ref["dimensions"])
    assert all(d["in_overall_promotion"] for d in ref["dimensions"])
    assert all(d["in_format_table"] for d in ref["dimensions"])
    assert set(ref["base_checks_called"]) == set(e52.BASE_CHECKS - {"check_contracts"})
    assert set(ref["base_keys_in_return"]) == set(e52.BASE_KEYS)
    assert set(ref["base_keys_in_table"]) == set(e52.BASE_KEYS)


def test_health_pass_and_ten_hard_checks(health):
    assert health["verdict"] == e52.PASS
    assert health["overall"] == e52.PASS
    assert health["counts"] == e52.EXPECTED_STAGE_COUNTS
    assert len(health["hard_checks"]) == 10
    assert all(h["verdict"] == e52.PASS for h in health["hard_checks"])
    assert health["missing"] == []
    assert health["stale"] == []


def test_totals_verbatim(health):
    t = health["totals"]
    assert t["dimensions"] == 13
    assert t["hard_checks_total"] == 105
    assert t["geometry_linkage_anchors"] == 4
    assert t["evidence_refs"] == 24
    assert t["sha_claims_checked"] == 26
    assert t["hard_checks_pass"] == 10


def test_index_verdict_and_reflected_keys_match_disk():
    idx = _read_index()
    assert idx["verdict"] == e52.PASS
    assert idx["counts"] == e52.EXPECTED_STAGE_COUNTS
    assert len(idx["reflected"]["dimensions"]) == 13
    assert len(idx["hard_checks"]) == 10
    assert all(c["ok"] for c in idx["sha_audit"])


def test_index_has_no_machine_absolute_paths():
    text = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in text and "D:\\" not in text
    assert "ANSYS MaxWell_skill" not in text


def test_e36_16_level_counts_unpolluted(report, health):
    assert report["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert health["reflected"]["counts_expr"]["rows_only"] is True
    assert [h["id"] for h in health["hard_checks"] if h["id"] == "E36_16_LEVEL_COUNTS_UNPOLLUTED"]


def test_sha_claims_all_verbatim(health):
    assert health["totals"]["sha_claims_checked"] == 26
    assert all(c["ok"] for c in health["sha_audit"])
    for c in health["sha_audit"]:
        assert e52.e52_evidence_sha_ok(c["path"], c["claimed"], ROOT)


def test_sha_eol_variants_pass_crlf_lf_and_reject_tamper(tmp_path):
    p = tmp_path / "sample.json"
    raw = b'{"a": 1}\r\n'
    p.write_bytes(raw)
    h_raw = hashlib.sha256(raw).hexdigest()
    h_lf = hashlib.sha256(b'{"a": 1}\n').hexdigest()
    assert e52.e52_evidence_sha_ok("sample.json", h_raw, tmp_path)
    assert e52.e52_evidence_sha_ok("sample.json", h_lf, tmp_path)
    assert not e52.e52_evidence_sha_ok("sample.json", "0" * 64, tmp_path)
    assert not e52.e52_evidence_sha_ok("missing.json", h_raw, tmp_path)


def test_verdict_three_state_semantics():
    assert e52.e52_verdict([], []) == e52.PASS
    assert e52.e52_verdict([], ["drift"]) == e52.STALE
    assert e52.e52_verdict(["absent"], []) == e52.MISSING
    assert e52.e52_verdict(["absent"], ["drift"]) == e52.MISSING


def test_counts_polluted_detects_dimension_injection():
    assert not e52.e52_counts_polluted({"names": ["rows", "PASS", "MISSING", "STALE"], "rows_only": True})
    assert e52.e52_counts_polluted({"names": ["rows", "efficiency_bound"], "rows_only": False})
    assert e52.e52_counts_polluted({"efficiency_bound"})


def test_missing_when_checker_absent(tmp_path):
    d = e52.build_health(tmp_path, "nonexistent_checker.py")
    assert d["verdict"] == e52.MISSING
    assert d["missing"] == ["nonexistent_checker.py"]


def test_stale_when_new_dimension_not_in_aggregate(tmp_path):
    """合成源码：新维度 check_beta 未接入 check_contracts ⇒ AST 反射检出 STALE。"""
    src = '''def check_alpha(root):
    return {"verdict": "PASS", "hard_checks": []}
def check_beta(root):
    return {"verdict": "PASS", "hard_checks": []}
def check_contracts(root):
    a = check_alpha(root)
    if a["verdict"] != "PASS":
        overall = "STALE"
    return {"alpha": a, "counts": {}, "overall": "PASS"}
def format_table(report):
    return report["alpha"]
'''
    p = tmp_path / "synth.py"
    p.write_text(src, encoding="utf-8")
    r = e52.reflect_checker(p.read_text(encoding="utf-8"))
    by_fn = {d["function"]: d for d in r["dimensions"]}
    assert set(by_fn) == {"check_alpha", "check_beta"}
    assert by_fn["check_alpha"]["in_overall_promotion"] is True
    assert by_fn["check_beta"]["called_in_check_contracts"] is False
    assert by_fn["check_beta"]["in_return_dict"] is False
    assert by_fn["check_beta"]["in_format_table"] is False
    fake_report = {
        "counts": {}, "overall": "PASS",
        "alpha": {"verdict": "PASS", "hard_checks": [{"id": "H1", "verdict": "PASS"}]},
        "beta": {"verdict": "PASS", "hard_checks": [{"id": "H2", "verdict": "PASS"}]},
    }
    m, s, _, _ = e52.review_report(r, fake_report)
    assert m == []
    assert e52.e52_verdict(m, s) == e52.STALE
    assert any("check_beta" in x for x in s)


def test_stale_when_dimension_dropped_from_report(ref, report):
    bad = copy.deepcopy(report)
    bad.pop("efficiency_bound")
    m, s, _, _ = e52.review_report(ref, bad)
    assert any("实跑报告缺维度 efficiency_bound" in x for x in m)
    assert e52.e52_verdict(m, s) == e52.MISSING


def test_stale_when_dimension_verdict_or_hc_drift(ref, report):
    bad = copy.deepcopy(report)
    bad["efficiency_bound"]["verdict"] = e52.STALE
    bad["efficiency_bound"]["hard_checks"] = bad["efficiency_bound"]["hard_checks"][:8]
    m, s, _, _ = e52.review_report(ref, bad)
    assert e52.e52_verdict(m, s) == e52.STALE
    assert any("efficiency_bound verdict=STALE" in x for x in s)


def test_stale_when_counts_polluted_in_runtime_report(ref, report):
    bad = copy.deepcopy(report)
    bad["counts"] = {"PASS": 16, "MISSING": 0, "STALE": 1}
    m, s, _, _ = e52.review_report(ref, bad)
    assert e52.e52_verdict(m, s) == e52.STALE
    assert any("实跑 E36 16 级 counts 不符" in x for x in s)


def test_stale_when_return_dict_lacks_dimension(ref, report):
    bad_ref = copy.deepcopy(ref)
    for d in bad_ref["dimensions"]:
        if d["function"] == "check_full_loss_top1":
            d["in_return_dict"] = False
            d["in_format_table"] = False
    m, s, _, _ = e52.review_report(bad_ref, report)
    assert e52.e52_verdict(m, s) == e52.STALE
    assert any("check_full_loss_top1 未接入 in_return_dict" in x for x in s)


def test_readonly_checker_and_evidence_unchanged(health):
    assert hashlib.sha256(CHECKER.read_bytes()).hexdigest() in \
        e52.sha_eol_variants(CHECKER.read_bytes())
    # build_health 只读：二次运行结果逐字一致
    again = e52.build_health(ROOT)
    assert again["verdict"] == health["verdict"]
    assert again["totals"] == health["totals"]
    assert again["sha_audit"] == health["sha_audit"]
