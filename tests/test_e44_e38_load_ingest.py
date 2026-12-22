#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E44 护栏：E38 负载四项真机点分层 ingest 回闭环（纯解析零 AEDT）。

覆盖：
1. E38 负载证据四值/csv_rows/design/Imax/E34 核心逐字对账；
2. 空载 schema 闸门：负载 JSON 不得入 noload 残差记忆（不伪造空载四量）；
3. noload 层零漂移纯函数与三态护栏（语料/可行域/翻转/Top-1/margin/LOO 漂移→FAIL）；
4. 负载层残差纯函数与三态护栏（预测替换/符号翻错/分母漂移）；
5. 只读性：共享 store / E38 证据 / 声明带前后一致；E34 判别不重判。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e44_e38_load_ingest as e44  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@pytest.fixture(scope="module")
def out() -> dict:
    return e44.build()


def test_e38_load_evidence_verbatim(out):
    assert out["verdict"] == "PASS"
    assert out["e38"]["four_measured"] == e44.FOUR
    assert out["e38"]["csv_rows"] == [401, 401, 401]
    assert out["e38"]["design"] == {"t_pm": 0.96, "pole_arc": 0.83,
                                    "cps": 7, "skew_slot": 0.75}
    assert abs(out["e38"]["imax_a"] - 13.481054) < 1e-6


def test_noload_schema_rejects_load_json(out):
    assert out["guards"]["noload_schema_rejected"] is True
    assert out["guards"]["noload_schema_error"]
    with open(e44.E38_JSON, encoding="utf-8") as fh:
        doc = json.load(fh)
    assert "flux_density" not in doc and "bemf" not in doc
    with pytest.raises((ValueError, KeyError, TypeError)):
        kc.parse_evidence(e44.E38_JSON)


def test_noload_layer_zero_drift(out):
    inv = out["noload_invariant"]
    assert e44.e44_invariant_ok(inv) is True
    assert inv["delta_n_corpus"] == 0
    assert inv["h_changed"] is False
    assert inv["delta_feasible"] == 0
    assert inv["delta_flip"] == 0
    assert inv["top1_moved"] is False
    assert abs(inv["delta_margin"]) < 1e-12
    assert out["after"]["top1"]["design"] == e44.TOP1
    assert all(inv["loo_within_declared_after"].values())


def test_noload_invariant_guard_corpus_drift(out):
    inv = dict(out["noload_invariant"], delta_n_corpus=1)
    assert e44.e44_invariant_ok(inv) is False


def test_noload_invariant_guard_h_drift(out):
    inv = dict(out["noload_invariant"], h_changed=True)
    assert e44.e44_invariant_ok(inv) is False


def test_noload_invariant_guard_feasible_drift(out):
    inv = dict(out["noload_invariant"], delta_feasible=2)
    assert e44.e44_invariant_ok(inv) is False


def test_noload_invariant_guard_top1_migration(out):
    inv = dict(out["noload_invariant"], top1_moved=True)
    assert e44.e44_invariant_ok(inv) is False
    moved = dict(out["noload_invariant"], delta_margin=0.01)
    assert e44.e44_invariant_ok(moved) is False


def test_noload_invariant_guard_loo_out_of_band(out):
    inv = dict(out["noload_invariant"])
    inv["loo_within_declared_after"] = dict(inv["loo_within_declared_after"], bg=False)
    assert e44.e44_invariant_ok(inv) is False


def test_load_residual_pure_function():
    r = e44.e44_load_residual(24.0, 25.214)
    assert r["residual_nm"] == pytest.approx(1.214)
    assert r["residual_pct"] == pytest.approx(100.0 * 1.214 / 25.214)
    r2 = e44.e44_load_residual(25.214, 25.214)
    assert r2["residual_nm"] == 0.0 and r2["residual_pct"] == 0.0


def test_kt_torque_pure_function():
    # Kt = 3·E/(√2·ω)，母线 BEMF 137.61519375 V 与 Imax 13.481054 A
    t = e44.e44_kt_torque(e44.E34_BEMF_V, e44.IMAX_A)
    assert t == pytest.approx(25.0539735, abs=1e-6)
    assert e44.e44_kt_torque(0.0, e44.IMAX_A) == 0.0


def test_load_layer_store_first_point_and_loo_na(out):
    store = out["load_layer_store"]
    assert store["loo"] == "n/a (n=1)"
    assert len(store["points"]) == 1
    p = store["points"][0]
    assert p["name"] == "E38_top1_load"
    assert p["four_measured"] == e44.FOUR
    assert p["csv_rows"] == [401, 401, 401]
    assert p["noload_discrimination"] == "CONFIRMED"
    with open(e44.E34_JSON, encoding="utf-8") as fh:
        e34 = json.load(fh)
    assert p["noload_source"] == e34["case"]
    assert set(p["residuals"]) == {"static_kernel", "e34_measured_bemf",
                                   "e31_calibrated_bemf"}


def test_shared_store_and_e38_readonly(out):
    assert out["guards"]["shared_store_unchanged"] is True
    assert (out["guards"]["shared_store_sha256_before"]
            == out["guards"]["shared_store_sha256_after"] == _sha(kc.STORE_PATH))
    assert out["guards"]["e38_sha256"] == _sha(e44.E38_JSON)
    assert out["guards"]["temp_store_used"] is True
    e44.build()
    assert _sha(kc.STORE_PATH) == out["guards"]["shared_store_sha256_after"]
    assert _sha(e44.E38_JSON) == out["guards"]["e38_sha256"]


def test_declared_bands_and_discrimination_not_rejudged(out):
    assert out["guards"]["bands_unchanged"] is True
    assert out["guards"]["guard_bg"] == list(mk.GUARD_BG)
    assert out["guards"]["guard_bemf"] == list(mk.GUARD_BEMF)
    assert out["e38"]["e34_core"]["discrimination"] == "CONFIRMED"
    assert out["e38"]["e34_core"]["bg_T"] == pytest.approx(0.737171, abs=1e-6)
    assert any("不是 FEA" in b or "预测" in b for b in out["boundaries"])


def test_e43_and_e39_anchors_consistent(out):
    with open(e44.E43_JSON, encoding="utf-8") as fh:
        e43 = json.load(fh)
    with open(e44.E39_JSON, encoding="utf-8") as fh:
        e39 = json.load(fh)
    assert e43["verdict"] == "PASS" and e39["verdict"] == "PASS"
    assert e43["design_point"] == [0.96, 0.83, 7, 0.75]
    assert e39["after"]["top1"]["design"] == e44.TOP1
