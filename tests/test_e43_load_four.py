#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E43 负载四项契约校验测试（2026-12-21，纯解析零 AEDT）。

覆盖：
1. 证据 JSON 结构 + E38 四项真机实值逐字对账（25.214/3.3428/0.6993/1.3638、
   csv_rows 401×3、design (0.96,0.83,7,0.75)、Imax 13.481054、SHA）；
2. 纯函数：数值归一化拒 bool、四项字段缺失返回 None、判据窗、401 行护栏、
   防 E31 预测冒充真机、设计点四元组；
3. 三态判定：真实 PASS / 四值漂移 / 越窗 / 字段名变体 / 5 点凑数 / 设计点漂移 /
   预测冒充真机 / E34 判别被重判 / 文档锚点漂移 / prescreen BEMF 分叉 → STALE；
   证据缺失或 torque 字段缺失 → MISSING；
4. E36 16 级 + E37 + E40 + E41 + E42 不污染，overall=PASS；
5. 只读性：check_contracts/check_load_four 前后 E38 证据与 DAILY doc SHA 一致。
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

EVIDENCE = ROOT / "projects/results/ipm8p48s/e43_load_four_contract_2026-12-21.json"
E38_JSON = ROOT / icc.E43_E38_JSON
PRE_JSON = ROOT / icc.E43_PRESCREEN_JSON
DOC = ROOT / icc.E43_DAILY_DOC


@pytest.fixture(scope="module")
def ev() -> dict:
    return json.loads(EVIDENCE.read_text(encoding="utf-8-sig"))


@pytest.fixture(scope="module")
def lf() -> dict:
    return icc.check_load_four(ROOT)


def _fake_root(tmp_path: Path, mutate=None, doc_mutate=None, pre_mutate=None) -> Path:
    """复制 E38/pre-screen/DAILY 到 tmp_path，可选改写供校验器读取。"""
    src = json.loads(E38_JSON.read_text(encoding="utf-8-sig"))
    if mutate:
        mutate(src)
    p = tmp_path / icc.E43_E38_JSON
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8", newline="\n")
    pre = json.loads(PRE_JSON.read_text(encoding="utf-8-sig"))
    if pre_mutate:
        pre_mutate(pre)
    pp = tmp_path / icc.E43_PRESCREEN_JSON
    pp.parent.mkdir(parents=True, exist_ok=True)
    pp.write_text(json.dumps(pre, ensure_ascii=False), encoding="utf-8", newline="\n")
    d = tmp_path / icc.E43_DAILY_DOC
    d.parent.mkdir(parents=True, exist_ok=True)
    text = DOC.read_text(encoding="utf-8-sig")
    if doc_mutate:
        text = doc_mutate(text)
    d.write_text(text, encoding="utf-8", newline="\n")
    return tmp_path


# ── 1. 证据结构与实值对账 ────────────────────────────────────────────────────
def test_evidence_exists_and_verdict(ev):
    assert EVIDENCE.is_file()
    assert ev["case"] == "E43_load_four_contract" and ev["stage"] == "E43"
    assert ev["date"] == "2026-12-21"
    assert ev["verdict"] == icc.PASS and not ev["issues"]
    assert ev["boundaries"]["overall"] == icc.PASS


def test_four_values_verbatim(ev, lf):
    assert lf["four"] == ev["four_values"]
    assert lf["four"] == {"t_avg_nm": 25.214, "pp_pct": 3.3428,
                          "main_harmonic_pct": 0.6993, "jump_max_pct": 1.3638}


def test_rows_design_imax_verbatim(ev, lf):
    assert lf["rows"] == [401, 401, 401]
    assert lf["design"] == [0.96, 0.83, 7, 0.75]
    assert abs(lf["imax_a"] - 13.481054) < 1e-6
    assert ev["csv_rows"] == [401, 401, 401]
    assert ev["design_point"] == [0.96, 0.83, 7, 0.75]


def test_hard_checks_all_pass(ev, lf):
    assert len(lf["hard_checks"]) == 9
    assert all(h["verdict"] == icc.PASS for h in lf["hard_checks"])
    assert ev["hard_checks"] == lf["hard_checks"]


def test_evidence_sha_match(ev, lf):
    """证据 SHA 行尾归一化比对（.gitattributes eol=lf vs Windows CRLF）。"""
    disk = hashlib.sha256(E38_JSON.read_bytes()).hexdigest()
    assert lf["evidence_sha256"] == disk
    assert ev["evidence_sha256"] in icc._sha256_eol_variants(E38_JSON.read_bytes())


def test_doc_anchors(ev, lf):
    assert lf["doc_anchors"]["verdict"] == icc.PASS
    assert not lf["doc_anchors"]["missing"]
    assert icc.E43_ANCHOR_T in DOC.read_text(encoding="utf-8-sig")


# ── 2. 纯函数 ────────────────────────────────────────────────────────────────
def test_num_rejects_bool():
    assert icc._e43_num(True) is None
    assert icc._e43_num(False) is None
    assert icc._e43_num("25.214") is None
    assert icc._e43_num(25.214) == 25.214


def test_four_from_torque_missing_field():
    assert icc.e43_four_from_torque(None) is None
    assert icc.e43_four_from_torque({"t_avg_nm": 25.214}) is None
    full = {k: v for k, v in zip(icc.E43_FOUR_KEYS,
                                 (25.214, 3.3428, 0.6993, 1.3638))}
    assert icc.e43_four_from_torque(full) == full
    full["pp_pct"] = "bad"
    assert icc.e43_four_from_torque(full) is None


def test_four_in_criteria_window():
    good = dict(zip(icc.E43_FOUR_KEYS, (25.214, 3.3428, 0.6993, 1.3638)))
    assert icc.e43_four_in_criteria(good) is True
    assert icc.e43_four_in_criteria(None) is False
    bad = dict(good, pp_pct=12.0)
    assert icc.e43_four_in_criteria(bad) is False
    bad = dict(good, t_avg_nm=30.0)
    assert icc.e43_four_in_criteria(bad) is False


def test_rows_ok_guard():
    assert icc.e43_rows_ok([401, 401, 401]) is True
    assert icc.e43_rows_ok((401, 401, 401)) is True
    assert icc.e43_rows_ok([5, 5, 5]) is False  # 5 点凑数
    assert icc.e43_rows_ok([401, 401]) is False
    assert icc.e43_rows_ok([401, 401, 400]) is False


def test_design_tuple():
    g = {"t_pm": 0.96, "pole_arc": 0.83, "cps": 7}
    s = {"slot": 0.75}
    assert icc.e43_design_tuple(g, s) == (0.96, 0.83, 7, 0.75)
    assert icc.e43_design_tuple({"t_pm": 0.96}, s) is None
    assert icc.e43_design_tuple(g, None) is None


def test_not_prescreen_guard():
    exc = {"imax_a": 13.481054}
    core = {"bemf_v": 137.61519375449498}
    assert icc.e43_not_prescreen(exc, core) is True
    # E31 预测冒充真机 -> 拒
    assert icc.e43_not_prescreen(exc, {"bemf_v": 137.1832}) is False
    # Imax 漂移 -> 拒
    assert icc.e43_not_prescreen({"imax_a": 13.545548}, core) is False


# ── 3. 三态判定 ──────────────────────────────────────────────────────────────
def test_real_pass(tmp_path):
    assert icc.check_load_four(_fake_root(tmp_path))["verdict"] == icc.PASS


def test_four_drift_stale(tmp_path):
    def m(d):
        d["torque"]["t_avg_nm"] = 24.0
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_out_of_window_stale(tmp_path):
    def m(d):
        d["torque"]["pp_pct"] = 12.0
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_check_name_variant_stale(tmp_path):
    def m(d):
        d["checks"][0]["name"] = "T_avg 25"
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_5pt_padding_stale(tmp_path):
    def m(d):
        d["csv_rows"] = [5, 5, 5]
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_design_drift_stale(tmp_path):
    def m(d):
        d["geometry"]["pole_arc"] = 0.82  # 退回 E21 黄金点
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_prescreen_as_fea_stale(tmp_path):
    def m(d):
        d["e34Core"]["bemf_v"] = 137.1832  # E31 预测冒充真机
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_e34_rejudged_stale(tmp_path):
    def m(d):
        d["e34Core"]["discrimination"] = "PARTIAL"
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_baseline_drift_stale(tmp_path):
    def m(d):
        d["comparison_baselines_nm"]["E21"] = 99.0
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.STALE


def test_doc_anchor_drift_stale(tmp_path):
    def dm(t):
        return t.replace(icc.E43_ANCHOR_T, "T_avg 已改")
    assert icc.check_load_four(_fake_root(tmp_path, doc_mutate=dm))["verdict"] == icc.STALE


def test_prescreen_bemf_fork_stale(tmp_path):
    def pm(d):
        d["inputs"]["bemf_v"] = 136.0
    assert icc.check_load_four(_fake_root(tmp_path, pre_mutate=pm))["verdict"] == icc.STALE


def test_missing_evidence(tmp_path):
    assert icc.check_load_four(tmp_path)["verdict"] == icc.MISSING


def test_missing_torque_field(tmp_path):
    def m(d):
        del d["torque"]["jump_max_pct"]
    assert icc.check_load_four(_fake_root(tmp_path, mutate=m))["verdict"] == icc.MISSING


# ── 4/5. 维度不污染 + 只读 ──────────────────────────────────────────────────
def test_other_dims_not_polluted():
    rep = icc.check_contracts()
    assert rep["counts"] == {icc.PASS: 16, icc.MISSING: 0, icc.STALE: 0}
    assert rep["overall"] == icc.PASS
    assert rep["geometry_linkage"]["verdict"] == icc.PASS
    assert rep["bg_discrimination"]["verdict"] == icc.PASS
    assert rep["pareto_linkage"]["verdict"] == icc.PASS
    assert rep["ingest_migration"]["verdict"] == icc.PASS
    assert rep["load_four"]["verdict"] == icc.PASS


def test_readonly_sha():
    before = hashlib.sha256(E38_JSON.read_bytes()).hexdigest()
    doc_before = hashlib.sha256(DOC.read_bytes()).hexdigest()
    icc.check_load_four(ROOT)
    icc.check_contracts()
    assert hashlib.sha256(E38_JSON.read_bytes()).hexdigest() == before
    assert hashlib.sha256(DOC.read_bytes()).hexdigest() == doc_before
