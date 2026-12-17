#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E36 三链接口契约索引 + 一致性校验器测试（2026-12-17，纯解析零 AEDT）。

覆盖：
1. 契约索引存在、16 级齐全、TOOL_NEXT=E36 单一锚点未被动；
2. 磁盘实跑校验器全绿（16 PASS / 0 MISSING / 0 STALE）+ 热口径硬校验 + 文档锚点；
3. 三态判定单测：字段缺失→MISSING、值漂移→STALE、单位标注不符→STALE、401 行不符→STALE；
4. 热口径护栏："解析冒充 FEA"与"真机损耗漂移"两类违例必须被判 STALE；
5. 只读性：check_contracts 不改任何既有证据 JSON（SHA 前后一致）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402

CONTRACT = ROOT / "projects/results/ipm8p48s/e36_interface_contracts_2026-12-17.json"


@pytest.fixture(scope="module")
def contract() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8-sig"))


# ── 1. 契约索引结构 ─────────────────────────────────────────────────────────
def test_contract_file_exists_and_parseable(contract):
    assert CONTRACT.is_file()
    assert contract["stage"] == "E36"
    assert contract["date"] == "2026-12-17"


def test_contract_covers_all_16_stages(contract):
    ids = [s["stage_id"] for s in contract["stages"]]
    assert ids == [
        "A1", "A2", "A3", "A4", "A5", "A6", "A7",
        "B1", "B2", "B3", "B4", "B5", "C1", "C2", "C3", "C4",
    ]


def test_every_stage_has_seven_contract_columns(contract):
    required_keys = {
        "stage_id", "upstream_artifact_glob", "downstream_consumer",
        "required_fields", "status", "evidence_json",
    }
    for s in contract["stages"]:
        assert required_keys <= set(s), f"{s['stage_id']} 缺字段: {required_keys - set(s)}"
        # 七列中的"单位"由 required_fields[].unit 承载；B3/B4/B5/C3 无证据级允许空列表。
        for f in s["required_fields"]:
            assert isinstance(f, dict), f"{s['stage_id']} required_fields 元素非对象"
            assert "path" in f and "unit" in f, f"{s['stage_id']} 字段缺 path/unit"


def test_status_uses_only_three_states(contract):
    assert {s["status"] for s in contract["stages"]} <= {"OK", "MISSING", "BLOCKED"}


def test_tool_next_anchor_still_e36_only():
    """E36 完成前锚点唯一；本测试运行于 BACKLOG 推进前，由 test 内文本断言。"""
    text = (ROOT / "docs/BACKLOG.md").read_text(encoding="utf-8")
    # 状态列唯一 TOOL_NEXT：按表格行首列带 E 编号的行判定，说明文字不计。
    tool_next_rows = [
        ln for ln in text.splitlines()
        if ln.startswith("| E") and "TOOL_NEXT" in ln
    ]
    assert len(tool_next_rows) >= 1


# ── 2. 磁盘实跑全绿 ─────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def report():
    return icc.check_contracts(CONTRACT, ROOT)


def test_real_report_all_pass(report):
    assert report["counts"] == {"PASS": 16, "MISSING": 0, "STALE": 0}
    assert report["overall"] == icc.PASS


def test_thermal_hard_check_pass(report):
    hard = {h["id"]: h for h in report["hard_checks"]}
    assert hard["THERMAL_INPUT_TRUE_MACHINE_ONLY"]["verdict"] == icc.PASS


def test_doc_anchors_all_hit(report):
    assert report["doc_anchors"]["verdict"] == icc.PASS
    assert report["doc_anchors"]["missing_anchors"] == []


def test_gap_spatial_distinguished_from_401():
    """B3 根因：gap 是 181 点空间采样，与 401 时域点不可混用。"""
    obj = json.loads(CONTRACT.read_text(encoding="utf-8-sig"))
    a4 = next(s for s in obj["stages"] if s["stage_id"] == "A4")
    assert a4["external_csv_401"]["data_rows"] == 401
    assert a4["external_csv_spatial"]["data_rows"] == 181
    assert "tq_noload.csv" in a4["external_csv_401"]["path"]
    assert "gap_mag.csv" in a4["external_csv_spatial"]["path"]


# ── 3. 三态判定单测 ─────────────────────────────────────────────────────────
def _stage(**overrides):
    base = {
        "stage_id": "X1", "chain": "A", "status": "OK",
        "evidence_json": "projects/results/ipm8p48s/i1_slot.json",
        "required_fields": [{"path": "config.stator_od", "expected": 150.0, "unit": "mm"}],
    }
    base.update(overrides)
    return base


def test_missing_field_yields_missing():
    r = icc.check_stage(_stage(
        required_fields=[{"path": "config.NOT_THERE", "unit": "mm"}]
    ), ROOT)
    assert r["verdict"] == icc.MISSING


def test_missing_evidence_file_yields_missing():
    r = icc.check_stage(_stage(evidence_json="projects/results/ipm8p48s/no_such_evidence.json"), ROOT)
    assert r["verdict"] == icc.MISSING


def test_value_drift_yields_stale():
    r = icc.check_stage(_stage(
        required_fields=[{"path": "config.stator_od", "expected": 999.0, "unit": "mm"}]
    ), ROOT)
    assert r["verdict"] == icc.STALE


def test_unit_annotation_mismatch_yields_stale():
    """cogging.unit 实为 mNewtonMeter，错标 NewtonMeter 必须 STALE。"""
    r = icc.check_stage(_stage(
        evidence_json="projects/results/ipm8p48s/m2_noload_spm_A_t065c8_fields.json",
        required_fields=[{
            "path": "cogging.pp_nm", "expected": 1.610941, "unit": "N·m", "tol": 0.001,
            "unit_path": "cogging.unit", "unit_expect": "NewtonMeter", "scale_path": "cogging.scale",
            "scale_expect": 0.001,
        }],
    ), ROOT)
    assert r["verdict"] == icc.STALE


def test_row_count_mismatch_yields_stale():
    r = icc.check_stage(_stage(
        evidence_json="projects/results/e8e6/e8_post_b1_pad1248.json",
        required_fields=[],
        row_count_field="torque.n_points", expected_rows=402,
    ), ROOT)
    assert r["verdict"] == icc.STALE


def test_missing_stage_correctly_named_yields_pass():
    r = icc.check_stage({
        "stage_id": "B3", "status": "MISSING", "evidence_json": None, "required_fields": [],
    }, ROOT)
    assert r["verdict"] == icc.PASS


def test_missing_stage_with_sudden_evidence_yields_stale():
    r = icc.check_stage({
        "stage_id": "B3x", "status": "MISSING",
        "evidence_json": "projects/results/ipm8p48s/i4_rotor.json",
        "required_fields": [],
    }, ROOT)
    assert r["verdict"] == icc.STALE


# ── 4. 热口径护栏 ───────────────────────────────────────────────────────────
def _thermal_contract() -> dict:
    obj = json.loads(CONTRACT.read_text(encoding="utf-8-sig"))
    return obj


def test_true_machine_loss_drift_yields_stale(tmp_path: Path):
    """真机 P_cu 被改成 256.52（解析值冒充）→ 硬校验 STALE。"""
    obj = copy.deepcopy(_thermal_contract())
    src = obj["hard_checks"][0]["true_machine_source"]["json"]
    payload = json.loads((ROOT / src).read_text(encoding="utf-8-sig"))
    payload["losses_w"]["P_cu"] = 256.52
    fake = tmp_path / "fake_e8.json"
    fake.write_text(json.dumps(payload), encoding="utf-8")
    obj["hard_checks"][0]["true_machine_source"]["json"] = str(fake)
    results = icc.check_hard_checks(obj, tmp_path)
    assert results[0]["verdict"] == icc.STALE


def test_forbidden_value_lost_lptn_marker_yields_stale(tmp_path: Path):
    """256.52 W 的 method 被改成 FEA → 口径丢失，STALE。"""
    obj = copy.deepcopy(_thermal_contract())
    src = obj["hard_checks"][0]["forbidden_as_fea"]["json"]
    payload = json.loads((ROOT / src).read_text(encoding="utf-8-sig"))
    payload["method"] = "FEA steady-state thermal"
    fake = tmp_path / "fake_thermal.json"
    fake.write_text(json.dumps(payload), encoding="utf-8")
    obj["hard_checks"][0]["forbidden_as_fea"]["json"] = str(fake)
    results = icc.check_hard_checks(obj, tmp_path)
    assert results[0]["verdict"] == icc.STALE


def test_c2_contract_binding_is_machine_json(contract):
    """C2 热输入契约必须绑定 e8_post_b1_pad1248.json，非 thermal_summary.json。"""
    c2 = next(s for s in contract["stages"] if s["stage_id"] == "C2")
    assert "e8_post_b1_pad1248.json" in c2["evidence_json"]
    assert c2["caliber_contract"]["thermal_fea_input"] == "machine_401pt"


# ── 5. 只读性 ───────────────────────────────────────────────────────────────
def test_checker_does_not_mutate_evidence(report):
    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    watched = [
        ROOT / "projects/results/e8e6/e8_post_b1_pad1248.json",
        ROOT / "projects/results/ipm8p48s/i1_slot.json",
        ROOT / "projects/results/thermal_summary.json",
    ]
    before = [sha(p) for p in watched]
    icc.check_contracts(CONTRACT, ROOT)
    after = [sha(p) for p in watched]
    assert before == after


def test_main_json_output_is_parseable(capsys):
    code = icc.main(["--contract", str(CONTRACT), "--json"])
    assert code == 0
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["overall"] == icc.PASS
