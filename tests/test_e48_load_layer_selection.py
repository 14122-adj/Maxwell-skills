#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E48 护栏：负载层残差记忆接入闭环选点（纯解析零 AEDT）。

覆盖：
1. E38/E44/E34 真机值逐字对账，负载因子与残差独立重算；
2. 前后对照：noload 零漂移、LOO=n/a (n=1) 不编造、Top-1/P1-P3 不迁移、
   Imax 与固定 Imax 下 T_avg 偏置按因子精确缩放；
3. 三态护栏 STALE：因子/残差符号/声明带/GUARD_*/共享 store/schema 隔离/
   选点漂移/LOO 伪造 → 拒收；
4. MISSING：E44 负载层记忆缺失或空点集 → 报错；
5. 只读性：共享 store 与 E44/E38/E34 证据 SHA 前后一致。
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e48_load_layer_selection as e48  # noqa: E402
import kernel_calibration as kc  # noqa: E402
import motor_kernel as mk  # noqa: E402


@pytest.fixture(scope="module")
def out() -> dict:
    return e48.build()


def test_verdict_and_factor_verbatim(out):
    assert out["verdict"] == "PASS"
    ll = out["load_layer"]
    assert ll["n_points"] == 1
    assert ll["residual_key"] == "e34_measured_bemf"
    assert abs(ll["residual_nm"] - 0.16002647810729087) < 1e-9
    assert abs(ll["residual_pct"] - 0.6346731106024069) < 1e-9
    assert abs(ll["factor"] - 25.214 / 25.053973521892708) < 1e-12
    assert abs(ll["t_pred_at_e38_imax_nm"] - 25.053973521892708) < 1e-9
    assert abs(ll["t_adjusted_at_e38_imax_nm"] - 25.214) < 1e-9


def test_load_factor_recompute_and_positive_guard(out):
    e44 = e48._read(e48.E44_JSON)
    f = e48.e48_load_factor(e44["load_layer_store"]["points"][0])
    assert abs(f["factor"] - out["load_layer"]["factor"]) < 1e-12
    assert abs(f["measured_nm"] - f["pred_nm"] - f["residual_nm"]) < 1e-12
    bad = dict(e44["load_layer_store"]["points"][0])
    bad["residuals"] = {"e34_measured_bemf": {"pred_nm": 0.0, "measured_nm": 25.214}}
    with pytest.raises(ValueError):
        e48.e48_load_factor(bad)


def test_adjust_candidate_math_and_guard(out):
    factor = out["load_layer"]["factor"]
    adj = e48.e48_adjust_candidate(_FakePred(13.491821307808893, 25.0, 0.113288), factor)
    assert abs(adj["imax_load_adj_a"] - 13.491821307808893 / factor) < 1e-9
    assert abs(adj["t_load_adj_at_noload_imax_nm"] - 25.0 * factor) < 1e-9
    assert adj["delta_imax_a"] < 0 and adj["delta_t_pred_nm"] > 0
    with pytest.raises(ValueError):
        e48.e48_adjust_candidate(_FakePred(13.5, 25.0, 0.1), -1.0)


class _FakePred:
    """最小 Prediction 替身（仅用于纯函数算术护栏）。"""
    def __init__(self, imax_a, torque_nm, min_margin):
        self.design = mk.Design(0.96, 0.83, 7, 0.75)
        self.imax_a = imax_a
        self.torque_nm = torque_nm
        self.min_margin = min_margin
        self.verdict = "PASS"


def test_noload_zero_drift_and_no_migration(out):
    inv = out["invariants"]
    assert e48.e48_invariants_ok(inv) is True
    assert inv["delta_n_corpus"] == 0 and inv["h_changed"] is False
    assert inv["delta_feasible"] == 0 and inv["delta_flip"] == 0
    assert inv["top1_moved"] is False and inv["picks_moved"] is False
    assert abs(inv["delta_margin"]) < 1e-12
    assert all(inv["loo_within_declared_after"].values())
    assert out["before"]["grid"]["calibrated_feasible"] == 113
    assert abs(out["before"]["top1"]["min_margin"] - 0.113288) < 1e-6
    assert out["before"]["top1"]["design"] == e48.TOP1
    assert [p["design"] for p in out["before"]["acquisition"]] == \
           [p["design"] for p in out["after"]["acquisition"]]
    assert abs(inv["load_delta_imax_pct"] + 0.6346731106024069) < 1e-9


def test_loo_explicit_na_not_fabricated(out):
    assert out["load_layer"]["loo"]["status"] == "n/a (n=1)"
    assert out["guards"]["no_fabricated_loo"] is True
    assert e48.e48_loo_state([{}])["status"] == "n/a (n=1)"
    two = e48.e48_loo_state([{}, {}])
    assert two["status"] == "insufficient_design_diversity"
    assert not any("err" in k or "pct" in k for k in two)


def test_guards_readonly_and_schema_separation(out):
    g = out["guards"]
    assert e48.e48_guards_ok(g) is True
    assert g["shared_store_unchanged"] is True
    assert g["bands_unchanged"] is True
    assert g["noload_schema_separated"] is True
    assert g["e38_sha256"] == e48._sha256(e48.E38_JSON)
    assert g["e44_sha256"] == e48._sha256(e48.E44_JSON)
    assert g["e34_sha256"] == e48._sha256(e48.E34_JSON)


def test_ranking_stable_guard_detects_drift(out):
    a = out["before"]["acquisition"]
    b = [dict(r) for r in a]
    assert e48.e48_ranking_stable(a, b) is True
    b[0] = dict(b[0], min_margin=b[0]["min_margin"] + 0.01)
    assert e48.e48_ranking_stable(a, b) is False
    b = [dict(r) for r in a]
    b[1] = dict(b[1], design=dict(b[1]["design"], pole_arc=0.82))
    assert e48.e48_ranking_stable(a, b) is False


@pytest.mark.parametrize("field,value", [
    ("delta_n_corpus", 1), ("h_changed", True), ("delta_feasible", 1),
    ("delta_flip", 1), ("top1_moved", True), ("picks_moved", True),
    ("delta_margin", 0.001), ("load_factor", -1.0),
])
def test_invariants_stale_guard(out, field, value):
    inv = dict(out["invariants"], **{field: value})
    assert e48.e48_invariants_ok(inv) is False


def test_invariants_stale_guard_loo(out):
    inv = dict(out["invariants"])
    inv["loo_within_declared_after"] = {q: False for q in kc.QUANTITIES}
    assert e48.e48_invariants_ok(inv) is False


@pytest.mark.parametrize("field,value", [
    ("bands_unchanged", False), ("shared_store_unchanged", False),
    ("noload_schema_separated", False), ("no_fabricated_loo", False),
    ("shared_store_sha256_after", "0" * 64), ("load_residual_key", "static_kernel"),
])
def test_guards_stale_guard(out, field, value):
    g = dict(out["guards"], **{field: value})
    assert e48.e48_guards_ok(g) is False


def test_guard_bg_widening_rejected(out):
    g = dict(out["guards"])
    assert g["guard_bg"] == list(mk.GUARD_BG)
    assert g["guard_bemf"] == list(mk.GUARD_BEMF)
    assert g["guard_bg"] != [0.60, 0.95]


def test_missing_load_store_rejected(tmp_path, monkeypatch):
    """E44 负载层记忆缺失 / 空点集 → MISSING（显式抛出，不静默 PASS）。"""
    empty = dict(e48._read(e48.E44_JSON))
    empty["load_layer_store"] = dict(empty["load_layer_store"], points=[])
    path = tmp_path / "e44_empty.json"
    path.write_text(__import__("json").dumps(empty, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(e48, "E44_JSON", str(path))
    with pytest.raises(AssertionError):
        e48.build()
