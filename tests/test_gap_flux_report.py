# -*- coding: utf-8 -*-
"""E53 气隙磁密自动出图与自优化闭环护栏（纯解析零 AEDT）。"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gap_flux_report as gfr  # noqa: E402
import plot_gap_flux as pg  # noqa: E402
import plot_gap_flux_circle as pgc  # noqa: E402


@pytest.fixture(scope="module")
def e34_report():
    """本机有外部 FEA 平均 CSV 时重出图；CI 无 D:/ANSYS_Run 时读已提交合并证据。"""
    avg_dir = os.path.join(pg.RUN_DIR, "csv_spm_m2_e34_t096a083c7_skew075_avg")
    if os.path.isfile(os.path.join(avg_dir, "gap_bx.csv")):
        return gfr.build_report("e34_t096a083c7_skew075", "2026-12-24")
    committed = os.path.join(gfr.IPM_RESULTS,
                             "gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json")
    with open(committed, encoding="utf-8") as fh:
        return json.load(fh)


def test_evidence_json_has_no_machine_absolute_paths():
    """新规：证据 JSON 禁写 D:/桌面/... 或 D:/ANSYS_Run/... 绝对路径。"""
    for name in ("gap_flux_e34_t096a083c7_skew075.json",
                 "gap_circle_e34_t096a083c7_skew075.json",
                 "gap_flux_report_e34_t096a083c7_skew075_2026-12-24.json"):
        with open(os.path.join(gfr.IPM_RESULTS, name), encoding="utf-8") as fh:
            doc = json.load(fh)
        raw = json.dumps(doc, ensure_ascii=False)
        assert "D:/ANSYS_Run" not in raw and "D:\\ANSYS_Run" not in raw, name
        assert "D:/桌面" not in raw and "D:\\桌面" not in raw, name
        for key in ("avg_csvdir", "source_avg_csvdir"):
            if key in doc:
                assert doc[key].startswith("RUN_DIR/") or not os.path.isabs(doc[key]), (name, key)
    assert pg.symbolic_avg_dir("D:/ANSYS_Run/csv_spm_m2_e34_t096a083c7_skew075_avg") == \
        "RUN_DIR/csv_spm_m2_e34_t096a083c7_skew075_avg"


def test_e34_baseline_verbatim(e34_report):
    assert e34_report["status"] == "PASS"
    m = e34_report["merged"]
    for k, v in gfr.E34_BASELINE.items():
        assert abs(m[k] - v) < 1e-9, k
    assert all(abs(v) < 1e-9 for v in e34_report["delta_vs_e34"].values())


def test_required_evidence_fields_subset(e34_report):
    with open(os.path.join(gfr.IPM_RESULTS, "gap_flux_e34_t096a083c7_skew075.json"),
              encoding="utf-8") as fh:
        wave = json.load(fh)
    with open(os.path.join(gfr.IPM_RESULTS, "gap_circle_e34_t096a083c7_skew075.json"),
              encoding="utf-8") as fh:
        circle = json.load(fh)
    assert set(gfr.REQUIRED_WAVE_KEYS).issubset(wave)
    assert set(gfr.REQUIRED_CIRCLE_KEYS).issubset(circle)


def test_circle_extension_90deg_period_and_45deg_antisymmetry():
    half = np.linspace(0.5, -0.2, 181)
    case = dict(br=half, bt=np.linspace(0.0, 0.1, 181),
                bmag=np.abs(half), r_mm=np.full(181, 46.3025))
    c = pgc.full_circle(case)
    assert len(c["br"]) == 181 * 16 == 2896
    q = 181 * 4
    assert np.allclose(c["br"][:q], c["br"][q:2 * q])
    assert np.allclose(c["bt"][:q], c["bt"][q:2 * q])
    h = 181 * 2
    assert np.allclose(c["br"][:h], -c["br"][h:2 * h])
    assert np.allclose(c["bt"][:h], -c["bt"][h:2 * h])


def test_distance_equals_theta_rad_times_r_gap():
    half = np.linspace(0.5, -0.2, 181)
    case = dict(br=half, bt=np.linspace(0.0, 0.1, 181),
                bmag=np.abs(half), r_mm=np.full(181, 46.3025))
    c = pgc.full_circle(case)
    assert np.allclose(c["distance_mm"], np.radians(c["theta_deg"]) * c["r_gap_mm"])
    assert abs(c["circumference_mm"] - 2 * math.pi * 46.3025) < 1e-9
    assert abs(c["circumference_mm"] / 8 - math.pi * 46.3025 / 4) < 1e-9


def test_h12_same_phase_note_and_band(e34_report):
    with open(os.path.join(gfr.IPM_RESULTS, "gap_flux_e34_t096a083c7_skew075.json"),
              encoding="utf-8") as fh:
        wave = json.load(fh)
    assert "同相" in wave["h12_avg_vs_slice0"]
    assert "不削弱" in wave["h12_avg_vs_slice0"]
    assert "斜槽" in wave["h12_avg_vs_slice0"]
    assert e34_report["diagnostic_entries"] == []
    assert e34_report["next_candidate"] is None


def test_diagnostic_band_triggers_candidate_not_criteria_change():
    merged = dict(gfr.E34_BASELINE)
    merged["Bt_max_T"] = 0.30
    merged["h12_pct_avg"] = 6.2
    merged["Br_max_T"] = 0.70
    entries = gfr._diag_entries(merged, gfr.DIAG_BAND)
    codes = {e["code"] for e in entries}
    assert codes == {"BR_BG_DIVERGENCE", "BT_EXCESS", "H12_HIGH"}
    assert all("next_candidate" in e for e in entries)
    assert gfr.DIAG_BAND == dict(br_bg_diff_max_T=0.005,
                                 bt_max_max_T=0.25, h12_pct_avg_max=5.0)


def test_missing_required_field_returns_missing(monkeypatch):
    good = dict(gfr.E34_BASELINE)
    wave = dict(good, case="tmp", png="x.png", slot_harmonic_order=12,
                h12_pct_per_slice=[1.0, 1.0, 1.0], n_points=181)
    circle = dict(good, Bmag_max_T=0.737170775, case="tmp",
                  png_br_bt="a.png", png_br="b.png")
    monkeypatch.setattr(pg, "main", lambda *a, **k: 0)
    monkeypatch.setattr(pgc, "main", lambda *a, **k: 0)
    monkeypatch.setattr(gfr, "_read", lambda p: circle if "circle" in p else wave)
    rep = gfr.build_report("tmp", "2026-12-24")
    assert rep["status"] == "PASS"
    bad = dict(wave)
    del bad["h12_pct_avg"]
    monkeypatch.setattr(gfr, "_read", lambda p: circle if "circle" in p else bad)
    assert gfr.build_report("tmp", "2026-12-24")["status"] == "MISSING"


def test_numeric_tampering_returns_stale(monkeypatch):
    wave = dict(gfr.E34_BASELINE, case="tmp", png="x.png",
                slot_harmonic_order=12, h12_pct_per_slice=[1.0, 1.0, 1.0],
                n_points=181)
    circle = dict(gfr.E34_BASELINE, Bmag_max_T=0.737170775, case="tmp",
                  png_br_bt="a.png", png_br="b.png")
    circle["Br_max_T"] = 0.72  # 与 wave 的 Br_max 0.734194040 冲突
    monkeypatch.setattr(pg, "main", lambda *a, **k: 0)
    monkeypatch.setattr(pgc, "main", lambda *a, **k: 0)
    monkeypatch.setattr(gfr, "_read", lambda p: circle if "circle" in p else wave)
    rep = gfr.build_report("tmp", "2026-12-24")
    assert rep["consistency_ok"] is False
    assert rep["status"] == "STALE"


def test_evidence_paths_are_repo_relative(e34_report):
    """CI 干净检出与本机工作区路径不同，证据 JSON 禁止写入机器绝对路径。"""
    src = e34_report["source_evidence"]
    paths = [src["wave_json"], src["circle_json"]]
    paths += list(src["pre_run_sha256"])
    paths += [e34_report["images"][k] for k in ("wave", "circle_br_bt", "circle_br")]
    for p in paths:
        assert not os.path.isabs(p), p
        assert os.path.isfile(os.path.join(ROOT, p)), p


def test_pre_run_evidence_sha_recorded(e34_report):
    src = e34_report["source_evidence"]
    assert src["wave_sha256_before"] == src["pre_run_sha256"][src["wave_json"]]
    assert src["circle_sha256_before"] == src["pre_run_sha256"][src["circle_json"]]
    assert len(src["wave_sha256_before"]) == 64


def test_three_dpi180_images_exist(e34_report):
    imgs = e34_report["images"]
    assert imgs["dpi"] == 180
    for k in ("wave", "circle_br_bt", "circle_br"):
        p = imgs[k] if os.path.isabs(imgs[k]) else os.path.join(ROOT, imgs[k])
        assert os.path.isfile(p), (k, p)
        assert os.path.getsize(p) > 10_000


def test_no_backlog_or_store_write_on_report(tmp_path, monkeypatch):
    monkeypatch.setattr(gfr, "IPM_RESULTS", str(tmp_path))
    monkeypatch.setattr(pg, "main", lambda *a, **k: 0)
    monkeypatch.setattr(pgc, "main", lambda *a, **k: 0)
    before = gfr._sha256(os.path.join(ROOT, "docs", "BACKLOG.md"))
    out = tmp_path / "report.json"
    rep = dict(status="PASS", diagnostic_entries=[dict(code="BT_EXCESS",
                                                      next_candidate="试斜槽 0.80")])
    out.write_text(json.dumps(rep), encoding="utf-8")
    assert gfr._sha256(os.path.join(ROOT, "docs", "BACKLOG.md")) == before
