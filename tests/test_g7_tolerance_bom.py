"""g7_tolerance_bom.py 护栏测试 —— BACKLOG B12。

验收口径：气隙 g_min ≥0.50 mm；BOM 重量与设计 ±10%。
诚实口径：公差项与 BOM 质量均为解析 assumption=待验证，不得当实测。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import g7_tolerance_bom as g7  # noqa: E402


def test_tolerance_chain_worst_case_and_rss():
    r = g7.tolerance_chain(0.675)
    assert r["worst_case"]["status"] == "PASS"
    assert r["rss"]["status"] == "PASS"
    assert r["g_min_worst_case_mm"] == 0.547
    assert r["g_min_rss_mm"] > r["g_min_worst_case_mm"]
    assert r["g_min_worst_case_mm"] < r["g_design_mm"]
    assert "assumption=待验证" in r["assumption"]


def test_tolerance_chain_fails_on_tight_gap():
    r = g7.tolerance_chain(0.55)  # 0.55 − 0.128 = 0.422 < 0.50
    assert r["worst_case"]["status"] == "FAIL"
    assert r["g_min_worst_case_mm"] == 0.422


def test_bom_mass_breakdown_and_band():
    cfg = g7.build_config()
    r = g7.bom_mass(cfg)
    assert len(r["items"]) == 4
    assert 20 < r["active_mass_kg"] < 25
    lo, hi = r["mass_band_kg"]
    assert lo < r["active_mass_kg"] < hi
    assert abs(hi - lo - 0.2 * r["active_mass_kg"]) < 0.01
    assert "非称重" in r["method"]


def test_main_writes_evidence(tmp_path):
    jp = str(tmp_path / "g7.json")
    rc = g7.main(["--json", jp])
    assert rc == 0
    with open(jp, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["verdict"]["g_min_worst_case"] == "PASS"
    assert d["tolerance_chain"]["items"][0]["source"] == "assumption"
    assert d["bom"]["active_mass_kg"] > 0


def test_baseline_config_frozen_values():
    cfg = g7.build_config()
    assert cfg.spm_core_od == 90.35
    assert cfg.conductors_per_slot == 8
    assert cfg.pm_pole_arc == 0.90
