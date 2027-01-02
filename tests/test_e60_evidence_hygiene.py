#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E60 护栏：全仓证据 JSON 路径与行尾规范巡检三态判定（纯解析零 AEDT）。"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e60_evidence_hygiene_index as e60  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / e60.OUT_REL


@pytest.fixture(scope="module")
def audit() -> dict:
    return e60.build_audit(ROOT)


def test_audit_pass_eleven_hard_checks(audit):
    assert audit["verdict"] == e60.PASS
    assert audit["missing"] == []
    assert audit["stale"] == []
    assert len(audit["hard_checks"]) == 11
    assert all(h["verdict"] == e60.PASS for h in audit["hard_checks"])


def test_totals_verbatim(audit):
    """LF 归一唯一口径快照（12-27 CI 根因修复后跨平台确定；平台相关的原始工作区行尾仅记 worktree_eol）。"""
    t = audit["totals"]
    assert t["files"] == 250
    assert t["evidence_files"] == 243
    assert t["eol_counts"] == {"CRLF": 0, "LF": 250, "MIXED": 0, "NO_NEWLINE": 0}
    assert t["git_blob_lf_match"] == 250
    assert t["files_with_abs_paths"] == 141
    assert t["legacy_abs_hits"] == 618
    assert t["post_cutover_abs_hits"] == 0
    assert t["sha_claims"] == 123
    assert t["sha_claim_statuses"] == {"PASS_RAW": 68, "PASS_EOL_ONLY": 30, "UNMAPPED": 25}
    assert t["hard_checks_pass"] == 11
    # 平台无关不变量与工作区诊断分离
    assert sum(t["eol_counts"].values()) == t["files"]
    assert all(r["eol"] in ("LF", "NO_NEWLINE") for r in audit["files"])
    assert all(r["worktree_eol"] != "MIXED" for r in audit["files"])


def test_index_on_disk_matches_live_audit(audit):
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    assert idx["verdict"] == e60.PASS
    assert idx["totals"] == audit["totals"]
    assert idx["hard_checks"] == audit["hard_checks"]
    assert len(idx["files"]) == 250
    assert len(idx["sha_claims"]) == 123
    # LF 归一 SHA 逐文件跨平台确定（索引与现场重算逐位对账）
    assert [r["sha256_lf"] for r in idx["files"]] == [r["sha256_lf"] for r in audit["files"]]


def test_index_contains_no_machine_absolute_paths():
    text = INDEX.read_text(encoding="utf-8")
    assert "D:/" not in text and "D:" + chr(92) not in text
    assert "ANSYS MaxWell_skill" not in text
    assert "ANSYS_Run" not in text
    assert e60.ABS_RE.search(text) is None


def test_eol_variants_match_contract_checker():
    for raw in (b'{"a": 1}\r\n', b'{"a": 1}\n', b'{"a": 1}\r\n{"b": 2}\r\n'):
        assert e60.sha256_eol_variants(raw) == icc._sha256_eol_variants(raw)


def test_git_blob_sha_matches_git_hash_object():
    rel = e60.CHECKER_REL
    lf = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
    expected = subprocess.check_output(
        ["git", "hash-object", "--stdin"], cwd=ROOT, input=lf, text=False
    ).decode("ascii").strip()
    assert e60.git_blob_sha(lf) == expected


def test_classify_eol_four_cases():
    assert e60.classify_eol(b'a\r\nb\r\n') == "CRLF"
    assert e60.classify_eol(b'a\nb\n') == "LF"
    assert e60.classify_eol(b'a\r\nb\n') == "MIXED"
    assert e60.classify_eol(b'{"a": 1}') == "NO_NEWLINE"


def test_is_absolute_path_and_redaction():
    BS = chr(92)
    assert e60.is_absolute_path("D:/ANSYS_Run/csv/tq.csv")
    assert e60.is_absolute_path("D:" + BS + "ANSYS_Run" + BS + "log.txt")
    assert e60.is_absolute_path("/mnt/data/tq.csv")
    assert not e60.is_absolute_path("projects/results/ipm8p48s/e60.json")
    assert not e60.is_absolute_path("RUN_DIR/<basename>")
    assert e60.redact_absolute("D:/ANSYS_Run/a.csv")["class"] == "RUN_DIR"
    assert e60.redact_absolute("D:/桌面/ANSYS MaxWell_skill/a.json")["class"] == "REPO_ROOT"
    assert e60.redact_absolute("D:/Program Files/AnsysEM/a.py")["class"] == "ANSYS_INSTALL"
    assert e60.redact_absolute("/mnt/data/a.csv")["class"] == "OTHER_ABS"


def test_policy_class_cutover_boundary():
    assert e60.policy_class("projects/results/ipm8p48s/e55_2026-12-24.json") == "LEGACY"
    assert e60.policy_class("projects/results/ipm8p48s/e60_2026-12-25.json") == "POST_CUTOVER"
    assert e60.policy_class("projects/results/ipm8p48s/e60_2026-12-27.json") == "POST_CUTOVER"
    assert e60.policy_class("projects/results/ipm8p48s/e28_evidence_index.json") == "LEGACY"


def test_scan_json_obj_detects_abs_hits_and_sha_claims():
    obj = {
        "path": "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json",
        "sha256_lf": "a" * 64,
        "nested": {"csvdir": "D:/ANSYS_Run/csv_e38"},
    }
    hits, claims = e60.scan_json_obj(obj)
    assert len(hits) == 1 and hits[0]["class"] == "RUN_DIR"
    assert hits[0]["field"] == "nested.csvdir"
    assert len(claims) == 1 and claims[0]["target"].endswith("e38_top1_load_rediagnose_2026-12-21.json")


def test_resolve_sha_target_variants():
    h = "b" * 64
    assert e60.resolve_sha_target({"path": "a.json"}, "sha256_raw") == "a.json"
    assert e60.resolve_sha_target({"source": "b.json"}, "sha256") == "b.json"
    assert e60.resolve_sha_target({"wave_json": "c.json"}, "wave_sha256_before") == "c.json"
    assert e60.resolve_sha_target({}, "e38_sha256") == e60.E38_REL
    assert e60.resolve_sha_target({}, "build_sha") is None


def test_reconcile_sha_claims_all_four_statuses(tmp_path):
    assert e60.reconcile_sha_claims([{"field": "x", "claimed": "c" * 64, "target": None}], {})[0]["status"] == "UNMAPPED"
    raw = b'{"a": 1}\r\n'
    lf = raw.replace(b"\r\n", b"\n")
    targets = {"e.json": {"raw_bytes": raw, "sha256_raw": hashlib.sha256(raw).hexdigest(),
                          "sha256_lf": hashlib.sha256(lf).hexdigest()}}
    claims = [
        {"field": "raw", "target": "e.json", "claimed": targets["e.json"]["sha256_raw"]},
        {"field": "lf", "target": "e.json", "claimed": targets["e.json"]["sha256_lf"]},
        {"field": "bad", "target": "e.json", "claimed": "0" * 64},
        {"field": "gone", "target": "absent.json", "claimed": "1" * 64},
    ]
    statuses = [c["status"] for c in e60.reconcile_sha_claims(claims, targets)]
    assert statuses == ["PASS_RAW", "PASS_EOL_ONLY", "TAMPER", "MISSING_TARGET"]


def test_verdict_three_state_semantics():
    assert e60.build_audit(ROOT / "no_such_directory")["verdict"] == e60.MISSING
    assert e60.reconcile_sha_claims([], {}) == []
    assert e60.STALE != e60.PASS != e60.MISSING


def test_missing_when_checker_absent(tmp_path):
    d = e60.build_audit(tmp_path)
    assert d["verdict"] == e60.MISSING
    assert d["missing"] == [e60.CHECKER_REL]


def test_stale_when_post_cutover_absolute_path_injected(tmp_path):
    """合成新规后证据 JSON 含绝对路径 ⇒ STALE（护住 12-25 CI 第一根因）。"""
    (tmp_path / e60.CHECKER_REL).write_text("def check_contracts(root):\n    return {}\n", encoding="utf-8")
    rel = "projects/results/ipm8p48s/e60_synth_2026-12-27.json"
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"run_dir": "D:/ANSYS_Run/csv"}), encoding="utf-8")
    try:
        d = e60.build_audit(tmp_path)
        assert d["verdict"] == e60.STALE
        assert any("新规后绝对路径命中" in s for s in d["stale"])
    finally:
        p.unlink()


def test_stale_when_sha_claim_tampered(tmp_path):
    """合成 64 位 SHA 声明篡改 ⇒ SHA_CLAIMS_EOL_VARIANT_RECONCILED 报 STALE。"""
    (tmp_path / e60.CHECKER_REL).write_text("def check_contracts(root):\n    return {}\n", encoding="utf-8")
    p = tmp_path / "e.json"
    q = tmp_path / "t.json"
    p.write_text(json.dumps({"path": "t.json", "sha256_lf": "0" * 64}) + "\n", encoding="utf-8")
    q.write_text('{"a": 1}\n', encoding="utf-8")
    try:
        d = e60.build_audit(tmp_path)
        assert any(c["status"] == "TAMPER" for c in d["sha_claims"])
        hc = {h["id"]: h for h in d["hard_checks"]}
        assert hc["SHA_CLAIMS_EOL_VARIANT_RECONCILED"]["verdict"] == e60.STALE
    finally:
        p.unlink()
        q.unlink()


def test_stale_when_mixed_eol_file(tmp_path):
    (tmp_path / e60.CHECKER_REL).write_text("def check_contracts(root):\n    return {}\n", encoding="utf-8")
    p = tmp_path / "m.json"
    p.write_bytes(b'{"a": 1}\r\n{"b": 2}\n')
    try:
        d = e60.build_audit(tmp_path)
        assert any("混合行尾" in s for s in d["stale"])
        hc = {h["id"]: h for h in d["hard_checks"]}
        assert hc["EOL_TAXONOMY_COMPLETE"]["verdict"] == e60.STALE
    finally:
        p.unlink()


def test_e36_counts_unpolluted_and_readonly_idempotent(audit):
    assert icc.check_contracts(root=ROOT)["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    again = e60.build_audit(ROOT)
    assert again["totals"] == audit["totals"]
    assert again["sha_claims"] == audit["sha_claims"]
    assert [r["sha256_lf"] for r in again["files"]] == [r["sha256_lf"] for r in audit["files"]]
