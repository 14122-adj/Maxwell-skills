#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E71 护栏：全仓 401 点样本量与时步口径一致性巡检索引（纯解析零 AEDT）。"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import e71_sampling_caliber_index as e71  # noqa: E402
import interface_contract_checker as icc  # noqa: E402

INDEX = ROOT / e71.OUT_REL
FIG = ROOT / e71.FIG_REL
BS = chr(92)
FAKE_CHECKER = (
    "def check_contracts(root=None):\n"
    "    return {'counts': {'PASS': 16, 'MISSING': 0, 'STALE': 0}, 'overall': 'PASS'}\n"
)


def _make_root(tmp_path: Path, *, mutate=None) -> Path:
    """构造最小可控 root：复制 12 份主证据、5 份派生契约与文档锚点，注入 checker 桩。"""
    rels = [r[2] for r in e71.REGISTRY]
    rels += [d[0] for d in e71.DERIVED_CONTRACTS]
    rels += [v[0] for v in e71.DOC_ANCHORS.values()]
    for rel in rels:
        src = ROOT / rel
        if not src.is_file():
            continue
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    (tmp_path / e71.CHECKER_REL).write_text(FAKE_CHECKER, encoding="utf-8")
    if mutate is not None:
        mutate(tmp_path)
    return tmp_path


def _write_json(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


@pytest.fixture(scope="module")
def audit() -> dict:
    return e71.build_audit(ROOT, run_dir=e71._default_run_dir())


def test_audit_pass_twelve_hard_checks(audit):
    assert audit["verdict"] == e71.PASS
    assert audit["missing"] == []
    assert audit["stale"] == []
    assert audit["hard_checks_total"] == 12
    assert audit["hard_checks_pass"] == 12
    assert all(h["verdict"] == e71.PASS for h in audit["hard_checks"])


def test_registry_numbers_recomputed_verbatim(audit):
    s = audit["summary"]
    assert (s["n_primary"], s["n_m3"], s["n_m4"]) == (12, 8, 4)
    assert s["n_caliber_mix"] == 0
    assert s["n_time_declared"] == 73
    assert s["n_spatial_declared"] == 15
    assert s["n_transient_exports"] == 36
    assert s["n_derived_contracts"] == 5
    assert s["n_sha256"] == 17
    assert audit["csv_402_convention"]["time_csv_lines"] == 402
    assert audit["csv_402_convention"]["spatial_csv_lines"] == {181: 182, 46: 47, 91: 92}


def test_external_csv_probe_402_verbatim(audit):
    probe = audit["external_csv_probe"]
    assert probe["status"] == "AVAILABLE"
    assert probe["n_dirs_probed"] == 12
    assert probe["n_csv_files_probed"] == 70
    assert (probe["n_time_csv_402"], probe["n_time_csv_non402"]) == (50, 0)
    assert (probe["n_spatial_csv_expected"], probe["n_spatial_csv_mismatch"]) == (20, 0)
    assert probe["all_time_csv_402"] is True
    assert all("D:" not in d["dir_ref"] and d["dir_ref"].startswith("RUN_DIR/")
               for d in probe["dirs"])


def test_index_on_disk_matches_live(audit):
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    for key in ("verdict", "registry", "derived_contracts", "summary", "hard_checks",
                "lf_sha256", "anchor_hits"):
        assert idx[key] == audit[key]
    assert FIG.is_file() and FIG.stat().st_size > 10000


def test_index_and_evidence_relative_only_lf():
    idx = INDEX.read_bytes()
    assert b"\r\n" not in idx
    text = idx.decode("utf-8")
    assert "D:/" not in text and "D:" + BS not in text
    assert "ANSYS MaxWell_skill" not in text and "ANSYS_Run" not in text
    assert e71.PATH_RE.search(text) is None
    assert icc.check_contracts(root=ROOT)["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}


def test_pure_sample_extraction_separates_spatial():
    obj = {"csv_rows": {"flux_a.csv": 401, "tq_noload.csv": 401,
                        "gap_mag.csv": 181, "tooth_mag.csv": 46, "yoke_mag.csv": 91}}
    counts = e71.e71_time_sample_counts(obj)
    assert counts["time"] == {"csv_rows:flux_a.csv": 401, "csv_rows:tq_noload.csv": 401}
    assert counts["spatial"] == {"csv_rows:gap_mag.csv": 181,
                                 "csv_rows:tooth_mag.csv": 46,
                                 "csv_rows:yoke_mag.csv": 91}
    assert e71.e71_sample_ok(counts["time"]) is True
    assert e71.e71_sample_ok({"a": 5, "b": 5}) is False
    assert e71.e71_sample_ok({}) is False


def test_pure_caliber_detection_and_arithmetic():
    assert e71.e71_caliber_of({"stop_time": "0.02s", "time_step": "0.00005s"}) == "M3_STEADY_0.05MS"
    assert e71.e71_caliber_of({"stop_time": "0.2s", "time_step": "0.0005s"}) == "M4_START_0.5MS"
    assert e71.e71_caliber_of({"stop_time": "0.5s", "time_step": "0.0005s"}) is None
    assert e71.e71_caliber_of(None) is None


def test_pure_transient_export_guard():
    good = {"exports": [{"slice": i, "status": "PASS", "analyze_ok": True,
                         "report_category": "Transient", "rows": [401] * 6}
                        for i in range(3)]}
    assert e71.e71_transient_exports_ok(good) is True
    bad = copy.deepcopy(good)
    bad["exports"][1]["rows"][2] = 5
    assert e71.e71_transient_exports_ok(bad) is False
    assert e71.e71_transient_exports_ok({}) is None


def test_classify_snapshot_three_states(audit):
    verdict, reasons = e71.classify_snapshot(audit, copy.deepcopy(audit))
    assert (verdict, reasons) == (e71.PASS, [])
    verdict, reasons = e71.classify_snapshot(audit, {})
    assert verdict == e71.MISSING and len(reasons) == 9
    bad = copy.deepcopy(audit)
    bad["summary"]["n_m4"] = 3
    verdict, reasons = e71.classify_snapshot(audit, bad)
    assert verdict == e71.STALE and "字段漂移: summary" in reasons
    bad = copy.deepcopy(audit)
    bad["hard_checks_pass"] = 11
    verdict, reasons = e71.classify_snapshot(audit, bad)
    assert verdict == e71.STALE and "计数漂移: hard_checks_pass" in reasons


def test_probe_external_csv_synthetic_402_and_bad(tmp_path):
    d = tmp_path / "csv_demo"
    d.mkdir()
    for name in ("tq_load.csv", "flux_a.csv"):
        (d / name).write_text("t\n" + "0\n" * 401, encoding="utf-8")
    (d / "gap_mag.csv").write_text("t\n" + "0\n" * 181, encoding="utf-8")
    rows = [{"external_csv_dirs": ["RUN_DIR/csv_demo"]}]
    ok = e71.probe_external_csv(rows, tmp_path)
    assert ok["status"] == "AVAILABLE" and ok["all_time_csv_402"] is True
    assert (ok["n_time_csv_402"], ok["n_spatial_csv_expected"]) == (2, 1)
    (d / "tq_load.csv").write_text("t\n" + "0\n" * 4, encoding="utf-8")
    bad = e71.probe_external_csv(rows, tmp_path)
    assert bad["all_time_csv_402"] is False and bad["n_time_csv_non402"] == 1
    assert e71.probe_external_csv(rows, None)["status"] == "NOT_AVAILABLE"


def test_missing_when_required_files_absent(tmp_path):
    data = e71.build_audit(tmp_path)
    assert data["verdict"] == e71.MISSING
    assert len(data["missing"]) >= 12
    assert any(e71.REGISTRY[0][2] in m for m in data["missing"])


def test_synthetic_root_passes_without_external_csv(tmp_path):
    data = e71.build_audit(_make_root(tmp_path))
    assert data["verdict"] == e71.PASS
    assert data["external_csv_probe"]["status"] == "NOT_AVAILABLE"
    assert data["hard_checks_pass"] == 12


def test_stale_when_5pt_padding_injected(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["csv_rows"] = [5, 5, 5]
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("样本/口径核验失败: E38_load_top1" in s for s in data["stale"])


def test_stale_when_spatial_mislabeled_as_time_401(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["csv_rows"]["gap_mag.csv"] = 401
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE


def test_stale_when_time_step_mixed(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e64_capsule_a_m4_start_skew075_2026-12-30.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["timing"]["time_step"] = "0.00005s"
        obj["timing"]["stop_time"] = "0.02s"
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("E64_skew075_pass" in s for s in data["stale"])


def test_stale_when_transient_category_dropped(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e49_top1_full_loss_2026-12-24.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["exports"][2]["report_category"] = "SteadyState"
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("E49_full_loss_top1" in s for s in data["stale"])


def test_stale_when_derived_contract_drift(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e54_full_loss_top1_contract_2026-12-25.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["exports"]["rows_per_export"] = 5
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("派生契约 401 对账失败" in s for s in data["stale"])


def test_stale_when_doc_caliber_anchor_drift(tmp_path):
    def mutate(d: Path):
        p = d / e71.BACKLOG_REL
        p.write_text(p.read_text(encoding="utf-8").replace(
            "口径边界：M4 步长 0.5 ms、M3 步长 0.05 ms", "口径边界：M4 步长 0.05 ms"),
            encoding="utf-8")
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("时步口径文档锚点漂移" in s for s in data["stale"])


def test_stale_when_e36_counts_polluted(tmp_path):
    def mutate(d: Path):
        (d / e71.CHECKER_REL).write_text(
            "def check_contracts(root=None):\n"
            "    return {'counts': {'PASS': 15, 'MISSING': 1, 'STALE': 0}, 'overall': 'MISSING'}\n",
            encoding="utf-8")
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("E36 16 级 counts 漂移" in s for s in data["stale"])


def test_stale_when_absolute_path_injected(tmp_path):
    def mutate(d: Path):
        p = d / "projects/results/ipm8p48s/e64_capsule_a_m4_start_2026-12-30.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["injected_path"] = "D:/ANSYS_Run/secret.csv"
        _write_json(p, obj)
    data = e71.build_audit(_make_root(tmp_path, mutate=mutate))
    assert data["verdict"] == e71.STALE
    assert any("机器绝对路径" in s for s in data["stale"])


def test_readonly_idempotent(audit):
    again = e71.build_audit(ROOT, run_dir=e71._default_run_dir())
    assert again["summary"] == audit["summary"]
    assert again["registry"] == audit["registry"]
    assert again["hard_checks"] == audit["hard_checks"]
    assert again["lf_sha256"] == audit["lf_sha256"]
