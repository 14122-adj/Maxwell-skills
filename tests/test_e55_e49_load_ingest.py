#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E55 护栏：E49 负载层第二真机点 ingest 回闭环（纯解析零 AEDT）。

覆盖：
1. n=2 负载层（E38 + E49，同设计点）LOO 首次可算 + 数值对账（0.8972% 重复性）；
2. n=1 时 LOO 仍明确 n/a，不编造留一误差；
3. 三态护栏 PASS / MISSING（缺证据/缺字段）/ STALE（数值漂移/共享 store 改/ n≠2）；
4. Kt/Imax 偏置与 Top-1/P1–P3 不迁移；noload 层零漂移；
5. 只读性：共享 store / E38 / E49 / E44 证据 SHA 前后一致；证据 JSON 无机器绝对路径。
"""
from __future__ import annotations

import copy
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import e55_e49_load_ingest as e55  # noqa: E402
import kernel_calibration as kc  # noqa: E402


def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def out() -> dict:
    return e55.build()


def test_n2_verdict_and_tri_state(out):
    assert out["verdict"] == "PASS"
    assert out["tri_state"]["state"] == "PASS"
    assert out["load_layer"]["n_points"] == 2
    assert out["load_layer"]["loo_main"]["status"] == "computed"
    assert out["load_layer"]["residual_key"] == "e34_measured_bemf"


def test_loo_two_points_values(out):
    loo = out["load_layer"]["loo_main"]
    folds = {f["held_out"]: f for f in loo["folds"]}
    assert set(folds) == {"E38_top1_load", "E49_top1_full_loss"}
    assert abs(folds["E38_top1_load"]["err_pct"] - (-0.8892)) < 0.002
    assert abs(folds["E49_top1_full_loss"]["err_pct"] - (0.8972)) < 0.002
    assert abs(loo["max_abs_err_pct"] - 0.8972) < 0.002
    # 同设计点：LOO 预测 = 另一点实测值
    assert abs(folds["E38_top1_load"]["loo_pred_nm"] - 24.9898) < 1e-9
    assert abs(folds["E49_top1_full_loss"]["loo_pred_nm"] - 25.214) < 1e-9
    # 三点预测口径均给出 LOO（同设计点故误差一致）
    for k in e55.RESIDUAL_KEYS:
        assert out["load_layer"]["loo_by_key"][k]["n_points"] == 2
        assert abs(out["load_layer"]["loo_by_key"][k]["max_abs_err_pct"]
                   - loo["max_abs_err_pct"]) < 1e-9


def test_n1_loo_not_fabricated():
    e44 = _load(e55.E44_JSON)
    pt = e44["load_layer_store"]["points"][0]
    st = e55.e55_loo([pt], e55.RESIDUAL_KEY)
    assert st["status"] == "n/a (n=1)"
    assert st["max_abs_err_pct"] is None and st["folds"] == []


def test_kt_bias_and_top1_not_migrated(out):
    b = out["load_layer"]["kt_imax_bias"]
    assert abs(b["factor_e38"] - 25.214 / 25.053973521892708) < 1e-12
    assert abs(b["factor_e49"] - 24.9898 / 25.053973521892708) < 1e-12
    assert abs(b["imax_adj_e38_a"] - 13.481054 / b["factor_e38"]) < 1e-12
    assert abs(b["imax_adj_e49_a"] - 13.481054 / b["factor_e49"]) < 1e-12
    assert b["imax_adj_e38_a"] < 13.481054 < b["imax_adj_e49_a"]
    assert out["selection"]["top1_moved"] is False
    assert out["selection"]["picks_moved"] is False
    assert out["noload_invariant"]["delta_n_corpus"] == 0
    assert out["noload_invariant"]["delta_feasible"] == 0
    assert out["noload_invariant"]["delta_flip"] == 0
    assert out["noload_invariant"]["schema_rejected"] is True
    assert out["guards"]["shared_store_unchanged"] is True
    assert out["guards"]["bands_unchanged"] is True


def test_tri_state_missing():
    e49 = _load(e55.E49_JSON)
    e38 = _load(e55.E38_JSON)
    e44 = _load(e55.E44_JSON)
    assert e55.e55_tri_state(None, e38, e44)["state"] == "MISSING"
    assert e55.e55_tri_state(e49, None, e44)["state"] == "MISSING"
    assert e55.e55_tri_state(e49, e38, None)["state"] == "MISSING"
    broken = copy.deepcopy(e49)
    del broken["torque_four"]
    assert e55.e55_tri_state(broken, e38, e44)["state"] == "MISSING"


def test_tri_state_stale_tamper():
    e49 = _load(e55.E49_JSON)
    e38 = _load(e55.E38_JSON)
    e44 = _load(e55.E44_JSON)
    t = copy.deepcopy(e49)
    t["torque_four"]["t_avg_nm"] = 25.1
    assert e55.e55_tri_state(t, e38, e44)["state"] == "STALE"
    r = copy.deepcopy(e49)
    r["avg_csv_rows"]["tq_load.csv"] = 400
    assert e55.e55_tri_state(r, e38, e44)["state"] == "STALE"
    e = copy.deepcopy(e49)
    e["efficiency"]["upper_bound"] = False
    assert e55.e55_tri_state(e, e38, e44)["state"] == "STALE"
    x = copy.deepcopy(e38)
    x["torque"]["pp_pct"] = 9.9
    assert e55.e55_tri_state(e49, x, e44)["state"] == "STALE"
    d = copy.deepcopy(e49)
    d["design"]["t_pm"] = 0.98
    assert e55.e55_tri_state(d, e38, e44)["state"] == "STALE"
    assert e55.e55_tri_state(e49, e38, e44,
                             shared_store_unchanged=False)["state"] == "STALE"
    assert e55.e55_tri_state(e49, e38, e44, n_points=1)["state"] == "STALE"


def test_evidence_json_relative_paths(out):
    txt = json.dumps(out, ensure_ascii=False)
    for bad in ("D:/", "C:/", "D:\\\\", "C:\\\\"):
        assert bad not in txt, "证据含机器绝对路径: %s" % bad
    p = e55.JSON_PATH
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            disk = fh.read()
        for bad in ("D:/", "C:/", "D:\\\\"):
            assert bad not in disk
        doc = json.loads(disk)
        assert doc["verdict"] == "PASS"
        fig = os.path.join(_HERE, doc["figure"].replace("/", os.sep))
        assert os.path.isfile(fig) and os.path.getsize(fig) > 20000


def test_shared_store_and_evidence_untouched(out):
    g = out["guards"]
    assert g["shared_store_sha256_before"] == g["shared_store_sha256_after"]
    assert os.path.isfile(kc.STORE_PATH)
    assert g["evidence_sha256"]["e49"] and g["evidence_sha256"]["e38"]
    assert out["e49"]["eta_upper_bound"] is True
    assert abs(out["e49"]["eta_pct"] - 95.9152) < 1e-9
    assert abs(out["e49"]["p_cu_w"] - 113.786) < 1e-9
