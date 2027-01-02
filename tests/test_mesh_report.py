# -*- coding: utf-8 -*-
"""E70 网格剖分报告（mesh_report.py）护栏测试（纯解析，零 AEDT）。"""
from __future__ import annotations

import json
import pathlib
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import mesh_report as mr  # noqa: E402

SAMPLE = """Maxwell 2D Mesh Statistics
  Project:           demo_proj
  Design:            Motor_Design
  Solution setup:    Setup1

Total number of mesh elements: 1234
            | Num Elements  | Min edge length  | Max edge length  | RMS edge length  |   Min elem area  |   Max elem area  |  Mean elem area  | Std Devn (area)  |
     Region |          100  |      6.2836e-05  |       0.0130964  |      0.00161596  |     2.61815e-09  |     5.87804e-05  |     1.07006e-06  |     3.72841e-06  |
StatorOuter |          500  |      6.2836e-05  |      0.00523826  |      0.00104911  |     3.32795e-09  |     1.07366e-05  |     4.39564e-07  |     9.72454e-07  |
 RotorOuter |           80  |     0.000167188  |       0.0117442  |      0.00207234  |     2.84924e-08  |     3.68239e-05  |     1.73113e-06  |     4.13126e-06  |
      PM_01 |           20  |     0.000120333  |      0.00076721  |     0.000427125  |     9.77098e-09  |     1.59049e-07  |      6.7818e-08  |     4.00689e-08  |
       Band |          200  |     1.19969e-05  |          0.0075  |     0.000451912  |     3.84871e-10  |      2.4357e-05  |     8.66854e-08  |     7.88918e-07  |
 AirgapRing |          300  |     8.33348e-05  |     0.000337707  |     0.000149653  |     3.51257e-09  |     3.15583e-08  |     9.65451e-09  |     3.97151e-09  |
   Coil_T01 |           17  |     0.000685875  |      0.00303919  |      0.00161811  |     4.49248e-07  |     1.99067e-06  |     9.31291e-07  |      5.1796e-07  |
   Coil_B01 |           17  |      0.00054573  |      0.00303919  |      0.00129909  |     3.57453e-07  |     1.99067e-06  |       6.026e-07  |     4.62233e-07  |
"""


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_parse_meshstats_total_and_rows(tmp_path):
    st = mr.parse_meshstats(_write(tmp_path, "s.txt", SAMPLE))
    assert st["total_elements"] == 1234
    assert len(st["per_object"]) == 8
    assert st["meta"]["project"] == "demo_proj"
    ag = [r for r in st["per_object"] if r["object"] == "AirgapRing"][0]
    assert ag["num_elements"] == 300
    assert ag["rms_edge_mm"] == pytest.approx(0.149653, abs=1e-9)


def test_group_of_mapping():
    assert mr.group_of("PM_01") == "PM"
    assert mr.group_of("Coil_T01") == "Coil"
    assert mr.group_of("AirgapRing") == "AirgapRing"
    assert mr.group_of("StatorOuter") == "Stator"
    assert mr.group_of("OtherThing") == "Other"


def test_group_summary_counts(tmp_path):
    st = mr.parse_meshstats(_write(tmp_path, "s.txt", SAMPLE))
    gs = mr.group_summary(st["per_object"])
    assert gs["PM"]["n_objects"] == 1
    assert gs["Coil"]["num_elements"] == 34
    assert gs["AirgapRing"]["rms_edge_weighted_mm"] == pytest.approx(0.149653, abs=1e-6)


def test_judge_pass_and_fail_band_limit(tmp_path):
    st = mr.parse_meshstats(_write(tmp_path, "s.txt", SAMPLE))
    ops = {k: dict(enabled=True, max_length_mm=v[1], expected_max_length_mm=v[1], objects=v[0])
           for k, v in mr.EXPECTED_LENGTH_OPS.items()}
    verd = mr.judge(st, ops, ring_thickness_mm=0.3375)
    assert verd["overall_pass"] is True
    # 层数 0.3375/0.149653 ≈ 2.255
    layer = [c for c in verd["checks"] if c["name"].startswith("AirgapRing 径向层数")][0]
    assert layer["value"] >= 2.0

    bad = dict(ops)
    bad["Mesh_Band"] = dict(enabled=True, max_length_mm=0.5, expected_max_length_mm=0.25, objects="Band")
    assert mr.judge(st, bad, 0.3375)["overall_pass"] is False

    missing = {k: v for k, v in ops.items() if k != "Mesh_PM"}
    assert mr.judge(st, missing, 0.3375)["overall_pass"] is False


def test_evidence_json_present_and_relative():
    p = os.path.join(mr.IPM_RESULTS, "mesh_report_capsule_a_s0_2027-01-02.json")
    if not os.path.isfile(p):
        pytest.skip("mesh 证据未生成")
    d = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
    assert d["verdict"] == "PASS"
    assert d["mesh"]["total_elements"] == 58922
    assert d["airgap_layers"]["layers"] == pytest.approx(2.2297, abs=1e-3)
    assert "D:/" not in json.dumps(d, ensure_ascii=False)
    assert d["figure"].startswith("projects/results/figures/")
