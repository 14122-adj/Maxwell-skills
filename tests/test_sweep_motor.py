"""sweep_motor.py 护栏测试 —— BACKLOG B4 批量扫参框架。

验收口径：一次调用跑 N≥8 组合，自动出汇总表，失败不中断后续。
"""
from __future__ import annotations

import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import sweep_motor  # noqa: E402


def test_parse_list_dedup_and_order():
    assert sweep_motor.parse_list("0.65, 0.50, 0.65", float) == [0.65, 0.50]
    assert sweep_motor.parse_list("8,10,8", int) == [8, 10]
    assert sweep_motor.parse_list("0.9", float) == [0.9]


def test_sweep_eight_combos_all_generated(tmp_path):
    """N=8 组合一次调用全跑完，汇总表可溯源。"""
    rows = sweep_motor.sweep([0.50, 0.65], [8, 10], [0.85, 0.90],
                             "t8", do_run=False)
    assert len(rows) == 8
    assert all(r["status"] == "GENERATED" for r in rows)
    assert all(r["checks_pass"] == 8 for r in rows)
    s = sweep_motor.summarize(rows)
    assert s["total"] == 8
    assert s["status_counts"]["GENERATED"] == 8
    assert s["effective_case_rate"] == 1.0


def test_sweep_rejected_does_not_stop_queue(tmp_path):
    """几何越界组合被 REJECTED，但后续组合继续跑完。"""
    rows = sweep_motor.sweep([0.65], [8], [0.90], "trej",
                             bs2_list=[0.6, 3.5, 6.0], hs2_list=[16.5])
    assert len(rows) == 3
    assert [r["status"] for r in rows] == ["REJECTED", "GENERATED", "REJECTED"]
    assert rows[0]["failures"] == ["槽面积 ≥ 铜耗所需"]
    assert rows[2]["failures"] == ["齿宽最小处 B_t ≤ 上限"]
    s = sweep_motor.summarize(rows)
    assert s["effective_case_rate"] == round(1 / 3, 4)
    assert s["rejected"] == 2


def test_write_outputs_json_csv(tmp_path):
    rows = sweep_motor.sweep([0.65], [8], [0.90], "tout", do_run=False)
    jp = str(tmp_path / "s.json")
    cp = str(tmp_path / "s.csv")
    payload = sweep_motor.write_outputs(rows, jp, cp)
    with open(jp, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["summary"] == payload["summary"]
    assert len(d["rows"]) == 1
    with open(cp, encoding="utf-8", newline="") as fh:
        r = list(csv.DictReader(fh))
    assert len(r) == 1
    assert r[0]["status"] == "GENERATED"


def test_summary_counts_errors(tmp_path):
    rows = [
        dict(index=0, status="GENERATED"),
        dict(index=1, status="REJECTED"),
        dict(index=2, status="SOLVE_FAIL"),
        dict(index=3, status="GEN_ERROR"),
    ]
    s = sweep_motor.summarize(rows)
    assert s["accepted"] == 1
    assert s["rejected"] == 1
    assert s["errors"] == 2
    assert s["effective_case_rate"] == 0.25
