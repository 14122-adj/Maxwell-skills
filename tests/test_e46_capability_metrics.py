#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E46 护栏：BACKLOG §0 四指标能力度量索引 + 分母口径（纯解析零 AEDT，三态判定 + 不污染）。"""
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

import interface_contract_checker as icc  # noqa: E402

EVIDENCE_DIR = ROOT / "projects/results/ipm8p48s"
INDEX = ROOT / icc.E46_INDEX_JSON


@pytest.fixture(scope="module")
def rep() -> dict:
    return icc.check_capability_metrics(ROOT)


def _read_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _refresh_sha(index: dict, root: Path) -> None:
    """仅刷新测试副本的 SHA 表，隔离单项硬校验（不涉及仓库真文件）。"""
    for rel in index.get("evidence_sha256", {}):
        p = root / rel
        if p.is_file():
            index["evidence_sha256"][rel] = hashlib.sha256(p.read_bytes()).hexdigest()


def _fake_root(tmp_path: Path, index_mutate=None, json_mutate=None, doc_mutate=None,
               refresh_sha: bool = False) -> Path:
    """构造只读测试副本：全部证据 JSON + docs + design_ledger.py。"""
    for p in EVIDENCE_DIR.glob("*.json"):
        dst = tmp_path / "projects/results/ipm8p48s" / p.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(p.read_text(encoding="utf-8"))
        if json_mutate:
            json_mutate(p.name, data)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8", newline="\n")
    for p in (ROOT / "docs").glob("*.md"):
        dst = tmp_path / "docs" / p.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = p.read_text(encoding="utf-8")
        if doc_mutate:
            text = doc_mutate(p.name, text)
        dst.write_text(text, encoding="utf-8", newline="\n")
    shutil.copy2(ROOT / "design_ledger.py", tmp_path / "design_ledger.py")
    idx = _read_index()
    if index_mutate:
        index_mutate(idx)
    if refresh_sha:
        _refresh_sha(idx, tmp_path)
    dst = tmp_path / icc.E46_INDEX_JSON
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                   encoding="utf-8", newline="\n")
    return tmp_path


def _hids(rep: dict) -> set[str]:
    return {h["id"] for h in rep["hard_checks"] if h["verdict"] != icc.PASS}


def test_real_pass_and_10_hard_checks(rep):
    assert rep["verdict"] == icc.PASS and not rep["issues"]
    assert len(rep["hard_checks"]) == 10
    assert all(h["verdict"] == icc.PASS for h in rep["hard_checks"])
    assert {h["id"] for h in rep["hard_checks"]} == set(icc.E46_HARD_IDS)
    assert rep["section0"]["valid_case_rate"] == pytest.approx(13 / 19, abs=1e-12)
    assert rep["section0"]["valid_case_rate_prescreened"] == 0.5
    assert rep["section0"]["broken_share_pct"] == 15.4286


def test_index_structure_and_14_sha(rep):
    idx = _read_index()
    mm = icc.e46_metric_map(idx)
    assert mm is not None and set(mm) == set(icc.E46_METRIC_IDS)
    assert set(idx["evidence_sha256"]) == {(EVIDENCE_DIR.relative_to(ROOT) / p.name).as_posix()
                                           for p in EVIDENCE_DIR.glob("*.json")
                                           if p.name in {
                                               "e28_evidence_ledger_2026-12-15.json",
                                               "e28_evidence_index_2026-12-15.json",
                                               "e37_geometry_linkage_2026-12-18.json",
                                               "e34_p2_top1_check_2026-12-18.json",
                                               "e38_top1_load_rediagnose_2026-12-21.json",
                                               "param_baseline.json", "param_legal_bs30.json",
                                               "param_reject_report.json", "sweep_b4x.json",
                                               "e41_pareto_linkage_2026-12-20.json",
                                               "e42_ingest_migration_2026-12-21.json",
                                               "e43_load_four_contract_2026-12-21.json",
                                               "e47_top1_unified_contract_2026-12-22.json",
                                               "e36_interface_contracts_2026-12-17.json"}}
    ok, bad = icc.e46_sha_ok(ROOT, idx["evidence_sha256"], set(idx["evidence_sha256"]))
    assert ok and not bad
    ok_doc, bad_doc = icc.e46_doc_anchors_ok(ROOT, idx["doc_anchors"])
    assert ok_doc and not bad_doc


@pytest.mark.parametrize("mid,key,val", [
    ("case_per_day", "current", "3–4"),
    ("case_per_day", "target", "12–16"),
    ("case_per_day", "upper_bound", "39"),
    ("parameterization_coverage", "current", "5 个 CLI 参数"),
    ("parameterization_coverage", "target", "全部尺寸（6 组）"),
    ("human_intervention", "current", "每天 1–2 次"),
    ("human_intervention", "target", "每周 ≤1 次"),
    ("valid_case_rate", "current", "未统计"),
    ("valid_case_rate", "target", "≥70%（解析预筛后）"),
    ("valid_case_rate", "upper_bound", "解析模型精度"),
])
def test_backlog_section0_declared_verbatim(mid, key, val):
    assert icc.E46_DECLARED[mid][key] == val
    text = (ROOT / icc.E46_BACKLOG_DOC).read_text(encoding="utf-8")
    if key == "target" and mid == "valid_case_rate":
        # BACKLOG 原文为 **≥70%**（解析预筛后）；声明值去加粗标记，两段分别逐字命中
        assert "≥70%" in text and "（解析预筛后）" in text
    else:
        assert val in text


def test_case_per_day_first_measured():
    fm = icc.e46_metric_map(_read_index())["case_per_day"]["first_measured"]
    assert fm["value"] == 3 and fm["denominator_n"] == 3
    assert fm["cross_check"]["csv_rows"] == [401, 401, 401]
    assert fm["analytic_day_value"] == 0


def test_parameterization_first_measured():
    fm = icc.e46_metric_map(_read_index())["parameterization_coverage"]["first_measured"]
    assert (fm["n_groups"], fm["n_params"]) == (6, 34)
    assert (fm["geometry_check_pass"], fm["geometry_check_total"]) == (8, 8)
    assert fm["legal_case_status"] == icc.PASS
    assert fm["rejected_illegal_cases"] == 5
    assert fm["sweep_b4x_generated"] == 24
    assert fm["chain_a_stages"] == "7/7"


def test_valid_rate_first_measured_independent_recompute():
    fm = icc.e46_metric_map(_read_index())["valid_case_rate"]["first_measured"]
    assert fm["all"] == pytest.approx(13 / 19, abs=1e-12)
    assert fm["magnetic_family_rate"] == pytest.approx(2 / 8, abs=1e-12)
    assert fm["prescreened"] == pytest.approx(2 / 4, abs=1e-12)
    assert fm["torque_family_rate"] == pytest.approx(11 / 11, abs=1e-12)
    assert fm["n_fea_without_geometry"] == 27
    assert fm["broken_share_pct"] == 15.4286
    assert fm["rate_if_misadmitted"] == pytest.approx(19 / 46, abs=1e-6)
    assert fm["rate_definition"] == icc.E46_RATE_DEFINITION


def test_pure_functions_reject_malformed():
    assert icc.e46_metric_map({}) is None
    idx = _read_index()
    idx["metrics"] = idx["metrics"][:3]
    assert icc.e46_metric_map(idx) is None
    assert icc.e46_rate_from_ledger(None) is None
    ok, bad = icc.e46_doc_anchors_ok(ROOT, {"docs/BACKLOG.md": ["绝不存在的锚点 XYZ"]})
    assert not ok and bad
    ok2, bad2 = icc.e46_sha_ok(ROOT, {}, set(idx["evidence_sha256"]))
    assert not ok2 and bad2


def test_missing_index(tmp_path):
    assert icc.check_capability_metrics(tmp_path)["verdict"] == icc.MISSING


def test_missing_metric_id(tmp_path):
    r = _fake_root(tmp_path, index_mutate=lambda d: d["metrics"].pop())
    assert icc.check_capability_metrics(r)["verdict"] == icc.MISSING


def test_missing_evidence_path(tmp_path):
    def _m(d):
        d["metrics"][0]["first_measured"]["evidence"] = "projects/results/ipm8p48s/nope.json"
    r = _fake_root(tmp_path, index_mutate=_m)
    assert icc.check_capability_metrics(r)["verdict"] == icc.MISSING


def test_missing_ledger_key(tmp_path):
    def _m(name, d):
        if name == "e28_evidence_ledger_2026-12-15.json":
            d.pop("valid_case_rate", None)
    r = _fake_root(tmp_path, json_mutate=_m, refresh_sha=True)
    assert icc.check_capability_metrics(r)["verdict"] == icc.MISSING


@pytest.mark.parametrize("path,val", [
    (("metrics", 0, "first_measured", "value"), 4),
    (("metrics", 0, "first_measured", "analytic_day_value"), 3),
    (("metrics", 0, "first_measured", "cross_check", "csv_rows"), [5, 5, 5]),
])
def test_case_per_day_drift_stale(tmp_path, path, val):
    def _m(d):
        node = d
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = val
    r = _fake_root(tmp_path, index_mutate=_m, refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "CASE_PER_DAY_401_SOLVES" in _hids(out)


def test_case_per_day_denominator_mix_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][0].__setitem__("denominator", "设计数/天"),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "CASE_PER_DAY_401_SOLVES" in _hids(out)


def test_param_count_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][1]["first_measured"].__setitem__("n_params", 33),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "PARAM_GROUPS_34_VERBATIM" in _hids(out)


def test_param_target_declared_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][1]["declared"].__setitem__(
                       "target", "全部尺寸（5 组）"),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "PARAM_GROUPS_34_VERBATIM" in _hids(out)


def test_human_intervention_declared_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][2]["first_measured"].__setitem__(
                       "baseline_hard_checks_total", 35),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "HUMAN_INTERVENTION_MACHINE_CHECKS" in _hids(out)


def test_valid_rate_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][3]["first_measured"].__setitem__("all", 0.7),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert {"NO_SWEEP_RATE_DENOMINATOR_MIXING", "VALID_RATE_13_OF_19"}.issubset(_hids(out))


def test_family_split_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][3]["first_measured"].__setitem__(
                       "prescreened", 0.7),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "VALID_RATE_FAMILY_SPLIT" in _hids(out)


def test_sweep_rate_impersonating_fea_rate_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][3]["first_measured"].__setitem__("all", 1.0),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "NO_SWEEP_RATE_DENOMINATOR_MIXING" in _hids(out)


def test_broken_27_drift_stale(tmp_path):
    def _m(name, d):
        if name == "e28_evidence_ledger_2026-12-15.json":
            d["valid_case_rate"]["n_fea_without_geometry"] = 26
    r = _fake_root(tmp_path, json_mutate=_m, refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "DENOMINATOR_EXCLUDES_BROKEN_27" in _hids(out)


def test_broken_share_pct_drift_stale(tmp_path):
    def _m(name, d):
        if name == "e37_geometry_linkage_2026-12-18.json":
            d["section0_impact"]["broken_share_pct"] = 15.0
    r = _fake_root(tmp_path, json_mutate=_m, refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "DENOMINATOR_EXCLUDES_BROKEN_27" in _hids(out)


def test_rate_definition_drift_stale(tmp_path):
    r = _fake_root(tmp_path,
                   index_mutate=lambda d: d["metrics"][3]["first_measured"]["rate_definition"].__setitem__(
                       "denominator", "全部 JSON 数"),
                   refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "RATE_DEFINITION_VERBATIM" in _hids(out)


def test_doc_anchor_drift_stale(tmp_path):
    def _dm(name, text):
        if name == "BACKLOG.md":
            return text.replace("**≥70%**（解析预筛后）", "**≥50%**（解析预筛后）")
        return text
    r = _fake_root(tmp_path, doc_mutate=_dm, refresh_sha=True)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "BACKLOG_SECTION0_ANCHORS" in _hids(out)
    assert "EVIDENCE_SHA256_UNCHANGED" in _hids(out)


def test_e46_sha_ok_eol_normalized_not_content_tampered(tmp_path):
    """CRLF/LF 行尾差异不算 SHA 漂移（.gitattributes eol=lf vs Windows CRLF）；
    内容篡改仍必须 STALE。"""
    p = tmp_path / "evidence.json"
    p.write_bytes(b'{"a": 1}\r\n')
    crlf_sha = hashlib.sha256(p.read_bytes()).hexdigest()
    p.write_bytes(b'{"a": 1}\n')
    ok, bad = icc.e46_sha_ok(tmp_path, {"evidence.json": crlf_sha}, {"evidence.json"})
    assert ok is True and bad == []
    p.write_bytes(b'{"a": 2}\n')
    ok2, bad2 = icc.e46_sha_ok(tmp_path, {"evidence.json": crlf_sha}, {"evidence.json"})
    assert ok2 is False and "evidence.json: SHA 漂移" in bad2


def test_evidence_sha_drift_stale(tmp_path):
    def _m(name, d):
        if name == "e28_evidence_ledger_2026-12-15.json":
            d["valid_case_rate"]["prescreened"] = 0.6
    r = _fake_root(tmp_path, json_mutate=_m)
    out = icc.check_capability_metrics(r)
    assert out["verdict"] == icc.STALE
    assert "EVIDENCE_SHA256_UNCHANGED" in _hids(out)


def test_other_dims_not_polluted():
    rep = icc.check_contracts()
    assert rep["counts"] == {icc.PASS: 16, icc.MISSING: 0, icc.STALE: 0}
    assert rep["overall"] == icc.PASS
    assert rep["capability_metrics"]["verdict"] == icc.PASS
    for k in ("geometry_linkage", "bg_discrimination", "pareto_linkage",
              "ingest_migration", "load_four", "top1_unified"):
        assert rep[k]["verdict"] == icc.PASS
    assert "E46 §0 能力度量维度" in icc.format_table(rep)


def test_cli_json(capsys):
    assert icc.main(["--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["overall"] == icc.PASS
    assert out["capability_metrics"]["verdict"] == icc.PASS
    assert len(out["capability_metrics"]["hard_checks"]) == 10


def test_readonly_sha():
    files = [ROOT / rel for rel in _read_index()["evidence_sha256"]] + [INDEX]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    icc.check_capability_metrics(ROOT)
    icc.check_contracts()
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files} == before
