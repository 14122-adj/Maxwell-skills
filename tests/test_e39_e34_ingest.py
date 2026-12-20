#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E39 护栏：E34 判别 ingest 回闭环的纯函数与三态判定。"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e39_e34_ingest as e39  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def test_e34_evidence_meets_ingest_schema():
    p = kc.parse_evidence(e39.E34_JSON, name="E34_top1_t096a083c7")
    assert (p["t_pm"], p["pole_arc"], p["cps"], p["skew_slot"]) == (0.96, 0.83, 7, 0.75)
    for q in kc.QUANTITIES:
        assert p["measured"][q] > 0


def test_e34_discrimination_is_confirmed():
    with open(e39.E34_JSON, encoding="utf-8") as fh:
        doc = json.load(fh)
    disc = doc["e34_discrimination"]
    assert disc["verdict"] == "CONFIRMED"
    assert disc["in_band"] is True
    assert disc["band"][0] <= disc["bg_measured_T"] <= disc["band"][1]
    assert disc["bg_measured_T"] == pytest.approx(e39.E34_BG_EXPECTED, abs=1e-9)


def test_build_is_pass_and_delta_consistent():
    out = e39.build()
    assert out["verdict"] == "PASS"
    assert out["delta"]["n_corpus"] == 1
    assert out["before"]["n_corpus"] + 1 == out["after"]["n_corpus"]
    assert out["e34"]["discrimination"]["verdict"] == "CONFIRMED"


def test_h_changed_is_reported():
    out = e39.build()
    assert isinstance(out["delta"]["h_changed"], bool)
    assert out["delta"]["h_before"] == out["before"]["h"]
    assert out["delta"]["h_after"] == out["after"]["h"]


def test_top1_not_moved_and_margin_improved():
    out = e39.build()
    # 单变量 ingest 不应把 Top-1 挪离 E34 设计点
    assert out["after"]["top1"]["design"] == e39.E34_DESIGN
    assert out["delta"]["top1_moved"] is False
    assert (out["after"]["top1"]["min_margin"]
            >= out["before"]["top1"]["min_margin"])


def test_feasible_domain_not_shrunk():
    out = e39.build()
    # ingest 新真机点不应使可行域变小（校准只修偏差，不放宽判据）
    assert out["delta"]["n_feasible"] >= 0
    assert out["after"]["grid"]["calibrated_feasible"] >= \
        out["before"]["grid"]["calibrated_feasible"]


def test_declared_bands_never_widened():
    out = e39.build()
    assert out["guards"]["bands_unchanged"] is True
    assert out["guards"]["guard_bg"] == list(mk.GUARD_BG)
    for q in kc.QUANTITIES:
        assert out["guards"]["declared_bands"][q] == pytest.approx(
            getattr(mk, {"bg": "BG_REL_ERR", "bemf": "BEMF_REL_ERR",
                         "b_tooth": "B_TOOTH_REL_ERR", "b_yoke": "B_YOKE_REL_ERR"}[q]))


def test_shared_store_unchanged():
    out = e39.build()
    assert out["guards"]["shared_store_unchanged"] is True
    assert out["guards"]["temp_store_used"] is True
    assert out["guards"]["shared_store_sha256_before"] == \
        out["guards"]["shared_store_sha256_after"]


def test_e34_not_double_ingested(monkeypatch):
    # 当前共享 store（含 E32 P1）不含 E34 设计点；build 的前置断言据此拒绝重复入库
    corpus = kc.load_corpus()
    e34_key = (0.96, 0.83, 7, 0.75)
    assert e34_key not in {(
        round(p["t_pm"], 4), round(p["pole_arc"], 4),
        int(p["cps"]), round(p["skew_slot"], 4)) for p in corpus}
    # 让 load_corpus 返回一个已含 E34 的语料，build 必须抛"重复 ingest"
    e34_point = e39.kc.parse_evidence(e39.E34_JSON, name="E34_top1_t096a083c7")
    monkeypatch.setattr(e39.kc, "load_corpus", lambda *a, **k: corpus + [e34_point])
    with pytest.raises(AssertionError, match="重复 ingest"):
        e39.build()


def test_no_fea_and_boundaries():
    out = e39.build()
    assert "纯解析" in out["purpose"] or "ingest" in out["purpose"]
    assert any("不是 FEA" in b or "预筛" in b for b in out["boundaries"])
    assert any("E38" in b for b in out["boundaries"])


def test_insertion_note_records_window():
    out = e39.build()
    assert "47min" in out["insertion_note"]
    assert "74min" in out["insertion_note"]
    assert "E38" in out["insertion_note"]
