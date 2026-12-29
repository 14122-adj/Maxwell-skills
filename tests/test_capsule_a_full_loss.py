#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E57 平衡点 A 负载四项 + 全损耗护栏测试（纯解析、CI 可移植）。"""
from __future__ import annotations

import json
import os
import re
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "projects", "IPM_8p48s"))

import capsule_a_full_loss as cal  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import run_motor as rm  # noqa: E402

HAS_EXT = all(
    os.path.isfile(p)
    for p in (cal._src_build(0), cal._src_build(1), cal._src_build(2),
              cal.GEN_PROOF)
)


def test_design_constants_and_imax_frozen():
    bemf, imax = cal.imax_from_evidence()
    assert abs(bemf - 137.65490044384856) < 1e-9
    assert abs(imax - m3load.imax_from_bemf(bemf)) < 1e-12
    assert abs(imax - 13.477214626314026) < 1e-9
    assert cal.ANGLES == sk.slice_angles(0.75) == [-2.8125, 0.0, 2.8125]
    assert cal.E49_P_CU_W == 113.7860
    assert len(rm.FULL_LOSS_EXPORTS) == 6
    assert rm.MIN_EXPORT_ROWS >= 400


def test_evidence_noload_pass_and_checks_subset():
    d = cal._read(cal.E57_NOLOAD)
    assert d["verdict"] == "PASS"
    assert len(d["checks"]) == 5
    assert all(c["status"] == "PASS" for c in d["checks"])
    assert d["csv_rows"]["tq_noload.csv"] == 401
    assert d["geometry"]["status"] == "PASS"
    assert "P_cu 估算" in d["flat_wire"]["assumption"]


def test_rel_repo_path_and_absolute_rejection(tmp_path):
    assert cal._rel(os.path.join(cal._HERE, "docs", "BACKLOG.md")).endswith("docs/BACKLOG.md")
    assert cal._rel(os.path.join(cal.RUN_DIR, "e57ca_gen_proof.json")) == "RUN_DIR/e57ca_gen_proof.json"
    with pytest.raises(SystemExit):
        cal._rel("D:/somewhere/else/file.json")


@pytest.mark.skipif(not HAS_EXT, reason="外部 401 点 FEA 产物不在 CI 检出中")
def test_gen_proof_single_variable_and_phases():
    proof = cal._read(cal.GEN_PROOF)
    assert proof["verdict"] == "PASS"
    assert proof["only_variable"] == "load_current_amplitude_and_full_loss_export_expressions"
    assert abs(proof["imax_a"] - 13.477214626314026) < 1e-9
    assert len(proof["slices"]) == 3
    for j, s in enumerate(proof["slices"]):
        b0 = cal._read_text(cal._src_build(j))
        b1 = cal._read_text(cal._m3_build(j))
        lines = [ln for ln in b1.splitlines() if ln.startswith("CURRENTS = ")]
        assert len(lines) == 1
        assert lines[0].count("13.477215") == 3
        assert lines[0].count("sin(628") == 3
        assert "0A" not in lines[0]
        b1n = re.sub(r'^CURRENTS = .*$', 'CURRENTS = <LOAD>', b1, flags=re.M)
        b0n = re.sub(r'^CURRENTS = .*$', 'CURRENTS = <LOAD>', b0, flags=re.M)
        for old, new in (
            ("spm_m1_%s_s%d.log" % (cal.GEOM_CASE, j),
             "spm_m3_%s_s%d_build.log" % (cal.AEDT_STEM, j)),
            ("M1_SPM_%s_s%d" % (cal.GEOM_CASE, j),
             "M3_SPM_%s_s%d" % (cal.AEDT_STEM, j)),
            ("SPM_8p48s_M1_%s_s%d.aedt" % (cal.GEOM_CASE, j),
             "M3_%s_s%d.aedt" % (cal.AEDT_STEM, j)),
        ):
            b1n = b1n.replace(new, old)
        assert b1n == b0n
        assert s["single_variable_diff_only"] == "CURRENTS amplitude + 3 naming anchors"
        assert s["report_category"] == "Transient"
        assert s["min_rows"] == 400


@pytest.mark.skipif(not os.path.isfile(cal.OUT_JSON),
                    reason="E57 真机证据尚未生成")
def test_post_evidence_relative_paths_and_criteria():
    d = cal._read(cal.OUT_JSON)
    assert d["case"] == "E57_capsule_a_full_loss"
    assert d["date"] == cal.DATE
    assert d["verdict"] == "PASS"
    assert len(d["checks"]) == 8
    assert all(c["status"] == "PASS" for c in d["checks"])
    assert len(d["exports"]) == 3
    assert all(e["report_category"] == "Transient" for e in d["exports"])
    assert all(all(r >= 400 for r in e["rows"]) for e in d["exports"])
    assert d["torque_four"]["status"] == "PASS"
    assert d["efficiency"]["upper_bound"] is True
    assert d["losses_w"]["P_cu"] <= cal.E49_P_CU_W
    with open(cal.OUT_JSON, encoding="utf-8") as fh:
        raw = fh.read()
    assert "D:/桌面" not in raw and "D:/ANSYS_Run" not in raw
    assert json.loads(raw)["evidence"]["figure"].startswith("projects/results/figures/")
