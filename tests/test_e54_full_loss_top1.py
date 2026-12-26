#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E54 护栏：E49 Top-1 全损耗接入契约校验器三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / icc.E54_INDEX_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_full_loss_top1(ROOT)


@pytest.fixture(scope="module")
def full() -> dict:
    return icc.check_contracts(root=ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _failed(report: dict) -> set[str]:
    return {h["id"] for h in report.get("hard_checks", []) if h["verdict"] != icc.PASS}


def _fake_root(tmp_path: Path, index_mutate=None, e49_mutate=None,
               e13_mutate=None, e38_mutate=None, doc_mutate=None) -> Path:
    idx = _read_index()
    paths = [icc.E54_INDEX_JSON, icc.E54_BACKLOG]
    paths += [v["path"] for v in idx["source_evidence"].values()]
    for rel in sorted(set(paths)):
        src, dst = ROOT / rel, tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not src.is_file():
            continue
        if rel == icc.E54_INDEX_JSON:
            if index_mutate:
                index_mutate(idx)
            dst.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                           encoding="utf-8", newline="\n")
            continue
        if rel == icc.E54_BACKLOG:
            text = src.read_text(encoding="utf-8")
            if doc_mutate:
                text = doc_mutate(text)
            dst.write_text(text, encoding="utf-8", newline="\n")
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        if rel == icc.E54_E49_JSON and e49_mutate:
            e49_mutate(data)
        if rel == icc.E54_E13_JSON and e13_mutate:
            e13_mutate(data)
        if rel == icc.E54_E38_JSON and e38_mutate:
            e38_mutate(data)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8", newline="\r\n" if b"\r\n" in src.read_bytes() else "\n")
    return tmp_path


# ── 真实仓库口径 ──────────────────────────────────────────────────────────────

def test_real_repo_e54_pass(rep):
    assert rep["verdict"] == icc.PASS
    assert len(rep["hard_checks"]) == len(icc.E54_HARD_IDS)
    assert not _failed(rep)


def test_e36_16_level_counts_not_polluted(full):
    assert full["overall"] == icc.PASS
    assert full["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert full["full_loss_top1"]["verdict"] == icc.PASS


def test_four_values_recomputed_from_e49(rep):
    v = rep["values_recomputed"]
    assert v["t_avg_nm"] == 24.9898
    assert v["P_cu"] == 113.786
    assert v["P_fe"] == 53.38777
    assert v["eta_pct"] == 95.9152
    assert v["upper_bound"] is True


def test_e38_and_e13_sha_verbatim(rep):
    """行尾归一化：CI 按 .gitattributes eol=lf 检出，Windows 工作树可带 CRLF。"""
    assert rep["e38_sha256_disk"] in icc._sha256_eol_variants(
        (ROOT / icc.E54_E38_JSON).read_bytes())
    assert rep["e49_sha256_disk"] in icc._sha256_eol_variants(
        (ROOT / icc.E54_E49_JSON).read_bytes())
    assert rep["e13_sha256_disk"] in icc._sha256_eol_variants(
        (ROOT / icc.E54_E13_JSON).read_bytes())


def test_rows_3x6_401_transient(rep):
    assert icc.e54_rows_ok(json.loads((ROOT / icc.E54_E49_JSON).read_text(encoding="utf-8")))
    assert "EXPORTS_3X6_401_TRANSIENT" not in _failed(rep)
    assert "NO_5PT_PADDING" not in _failed(rep)


# ── 三态护栏：MISSING / STALE ─────────────────────────────────────────────────

def test_missing_index_returns_missing(tmp_path):
    r = icc.check_full_loss_top1(tmp_path)
    assert r["verdict"] == icc.MISSING


def test_missing_e49_evidence_returns_missing(tmp_path):
    def mut(d):
        d["source_evidence"]["e49"]["path"] = "projects/results/ipm8p48s/NOT_EXIST.json"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.MISSING


def test_torque_tamper_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["torque_four"].update(t_avg_nm=25.214))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "TORQUE_FOUR_VERBATIM" in _failed(r)


def test_pcu_tamper_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["losses_w"].update(P_cu=157.0004))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "LOSSES_VERBATIM_AND_PCU_LIMIT" in _failed(r)


def test_eta_upper_bound_erased_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["efficiency"].update(upper_bound=False))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "ETA_UPPER_BOUND_NOT_MEASURED" in _failed(r)


def test_e38_evidence_modified_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e38_mutate=lambda d: d["torque"].update(t_avg_nm=99.0))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "E38_EVIDENCE_UNCHANGED" in _failed(r)


def test_5pt_padding_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["exports"][0].update(rows=[5] * 6))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert {"EXPORTS_3X6_401_TRANSIENT", "NO_5PT_PADDING"} <= _failed(r)


def test_wrong_report_category_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["exports"][1].update(report_category="SteadyState"))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "EXPORTS_3X6_401_TRANSIENT" in _failed(r)


def test_e13_old_efficiency_as_e49_returns_stale(tmp_path):
    def mut(d):
        d["efficiency"]["eta_pct"] = 94.9265
        d["losses_w"]["P_cu"] = 157.0004
    root = _fake_root(tmp_path, e49_mutate=mut)
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert {"LOSSES_VERBATIM_AND_PCU_LIMIT", "ETA_UPPER_BOUND_NOT_MEASURED"} <= _failed(r)


def test_e13_design_point_anchor_drift_returns_stale(tmp_path):
    root = _fake_root(tmp_path, doc_mutate=lambda t: t.replace(icc.E54_E13_ANCHOR, "相同设计点"))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "E13_DIFFERENT_DESIGN_POINT_NOT_MIXED" in _failed(r)


def test_e13_evidence_tamper_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e13_mutate=lambda d: d.update(eta_pct=95.9152))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE


def test_checks_flag_not_pass_returns_stale(tmp_path):
    root = _fake_root(tmp_path, e49_mutate=lambda d: d["checks"][4].update(status="FAIL"))
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "CHECKS_ALL_PASS" in _failed(r)


def test_absolute_path_in_index_returns_stale(tmp_path):
    def mut(d):
        d["note"] = "D:/ANSYS_Run/legacy_absolute_path_forbidden"
    root = _fake_root(tmp_path, index_mutate=mut)
    r = icc.check_full_loss_top1(root)
    assert r["verdict"] == icc.STALE
    assert "E36_16_LEVEL_COUNTS_UNPOLLUTED" in _failed(r)
