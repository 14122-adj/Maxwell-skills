"""run_motor.py 护栏测试 —— BACKLOG B3 参数化建模 CLI。

验收口径（BACKLOG B3）：
- 6 组参数全可传；
- 非法组合被拒并打印哪一项/实测/限值；
- 合法组合能生成脚本；
- 8 项几何校验前置，baseline 8/8 PASS 且数值可溯源。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import run_motor  # noqa: E402


def _v(**over):
    v = run_motor.defaults()
    v.update(over)
    return v


def test_six_groups_cover_all_params():
    """6 组覆盖 SPECS 全部参数，无遗漏、无重复。"""
    groups = set(run_motor.GROUPS)
    assert groups == {"stator", "slot", "winding", "rotor", "execute", "validate"}
    covered = [k for k, s in run_motor.SPECS.items() if s.group in groups]
    assert sorted(covered) == sorted(run_motor.SPECS)
    # 覆盖条数：定子6 + 槽型8 + 绕组5 + 转子5 + 执行7 + 校验3 = 34
    assert len(run_motor.SPECS) == 34


def test_defaults_match_frozen_baseline():
    """默认参数 = §7.6 冻结基线（core_od 90.35 / tpm 0.65 / cps 8 / arc 0.90）。"""
    cfg = run_motor.build_config(run_motor.defaults())
    assert cfg.stator_od == 150.0
    assert cfg.stator_id == 93.0
    assert cfg.airgap == 0.675
    assert cfg.stack_length == 160.0
    assert cfg.spm_core_od == pytest.approx(90.35, abs=1e-9)  # 91.65 − 2×0.65
    assert cfg.conductors_per_slot == 8
    assert cfg.pm_pole_arc == pytest.approx(0.90)
    assert cfg.slot_Bs1 == pytest.approx(1.0)
    assert cfg.slot_Hs2 == pytest.approx(16.5)
    assert cfg.yoke_min == pytest.approx(12.0)


def test_baseline_geometry_check_all_pass_with_traceable_numbers():
    """baseline 8 项全 PASS；关键数值与 ipm_geom.derive_slot 逐位对齐。"""
    cfg = run_motor.build_config(run_motor.defaults())
    g = run_motor.validate_geometry(cfg, run_motor.defaults())
    assert g["status"] == "PASS"
    assert len(g["checks"]) == 8
    assert all(c["status"] == "PASS" for c in g["checks"])
    # 与既有 derive_slot 的 baseline 证据逐位对齐（area 47.886 / B_yoke 1.3615）
    assert g["derived"]["slot_area_mm2"] == 47.886
    assert g["derived"]["B_yoke"] == 1.3615
    assert g["dims"] == dict(Bs0=1.0, Hs0=0.5, Bs1=1.0, Hs1=6.0,
                             Bs2=3.5, Rs=1.75, Hs2=16.5)
    assert g["rs_source"] == "auto=Bs2/2"


def test_invalid_rs_rejected_with_item_and_limit():
    """Rs 破坏相切 → FAIL 且打印哪一项/实测/限值，不是静默修正。"""
    cfg = run_motor.build_config(_v(Rs=2.2))
    g = run_motor.validate_geometry(cfg, _v(Rs=2.2))
    bad = [c for c in g["checks"] if c["status"] == "FAIL"]
    assert g["status"] == "FAIL"
    assert len(bad) == 1
    assert bad[0]["name"] == "Rs = Bs2/2 相切"
    assert bad[0]["value"] == 2.2
    assert bad[0]["limit"] == 1.75
    assert g["rs_source"] == "explicit"


@pytest.mark.parametrize("over,bad_name", [
    (dict(Bs2=0.6), "槽面积 ≥ 铜耗所需"),
    (dict(Hs2=20.0), "轭厚 ≥ yoke_min"),
    (dict(Bs2=6.0), "齿宽最小处 B_t ≤ 上限"),
])
def test_single_parameter_violations_rejected(over, bad_name):
    """单变量越界被拒，判据名精确，不牵连其它项。"""
    v = _v(**over)
    g = run_motor.validate_geometry(run_motor.build_config(v), v)
    assert g["status"] == "FAIL"
    assert bad_name in [c["name"] for c in g["checks"] if c["status"] == "FAIL"]


def test_explicit_rs_equal_half_bs2_passes():
    """显式给 Rs=Bs2/2 合法（不强制走自动）。"""
    v = _v(Bs2=3.8, Rs=1.9)
    g = run_motor.validate_geometry(run_motor.build_config(v), v)
    tangency = [c for c in g["checks"] if c["name"] == "Rs = Bs2/2 相切"][0]
    assert tangency["status"] == "PASS"
    assert g["rs_source"] == "explicit"


def test_range_check_catches_bad_values():
    """区间检查先于几何校验：poles 非偶数、槽数不足、越界数值被拒。"""
    assert any("非偶数" in p for p in run_motor._range_check(_v(poles=7)))
    # 键名必须与 SPECS 一致（连字符），否则 update 不会覆盖基线值
    assert any("下限" in p for p in run_motor._range_check(_v(**{"stator-od": 1.0})))
    assert run_motor._range_check(_v()) == []


def test_cli_check_only_baseline_rc0():
    """CLI --check-only baseline rc=0；非法 Rs rc=2。"""
    assert run_motor.main(["--case", "t_base", "--check-only", "--quiet"]) == 0
    assert run_motor.main(["--case", "t_bad", "--Rs", "2.2",
                           "--check-only", "--quiet"]) == 2


def test_generate_script_points_match_actual_dims(tmp_path):
    """合法组合生成脚本：SLOT_PTS 与传入尺寸推导的关键点逐位一致。"""
    v = _v(case="t_gen", Bs2=3.0, Rs=1.5)
    cfg = run_motor.build_config(v)
    g = run_motor.validate_geometry(cfg, v)
    assert g["status"] == "PASS"  # 3.0/1.5 在判据内
    ev = run_motor.generate(cfg, v, g)
    assert ev["derive_expect"]["consistent"] is True
    assert ev["derive_expect"]["points_match"] is True
    assert ev["derive_expect"]["script_points"] == 11
    assert ev["geometry"]["slot_dims"]["Bs2"] == 3.0
    assert ev["geometry"]["slot_dims"]["Rs"] == 1.5
    assert os.path.isfile(ev["outputs"]["script"])
    # 生成物 Python 语法可编译
    with open(ev["outputs"]["script"], encoding="utf-8") as fh:
        compile(fh.read(), ev["outputs"]["script"], "exec")


def test_generate_baseline_evidence_json_schema(tmp_path):
    """证据 JSON 含 6 组参数 + 8 项校验 + derive_expect 三字段。"""
    v = _v(case="t_schema")
    cfg = run_motor.build_config(v)
    ev = run_motor.generate(cfg, v, run_motor.validate_geometry(cfg, v))
    assert sorted(ev["param_groups"]) == sorted(run_motor.GROUPS)
    assert len(ev["geometry_check"]["checks"]) == 8
    de = ev["derive_expect"]
    assert {"derive_slot_area_mm2", "script_polyline_area_mm2",
            "actual_check_area_mm2", "points_match", "consistent"} <= set(de)


def test_parser_exposes_all_six_groups():
    """argparse 暴露 6 组全部 35 项（带连字符的 dest 下划线化）。"""
    ap = run_motor.build_parser()
    help_text = ap.format_help()
    for name in run_motor.SPECS:
        assert "--" + name in help_text
    for g in run_motor.GROUPS:
        assert g in help_text


# ---- E14 (2026-12-07) solve 模板护栏 ------------------------------------

# 6 组各取一个代表 case，锁住 generate() 产出的建模脚本 SHA-256。
# E14 只改 solve 模板（根目录非冻结文件）；冻结的 spm_build/ipm_geom/slot_profile
# 不动，因此这 6 份脚本必须逐字不变。哈希来自 12-07 开工前基线。
LOCKED_BUILD_SHA = {
    "baseline": "171cc4a9fafa56e14960e6dadf3ae52d248e76ac53e139a04ca4095c0b886553",
    "stator": "9ae0c1e613bddf35c8ce76501295e8ff52826979a3cbd214c3c26fe712e43fbc",
    "slot": "f986d35bb6b1b17f0b46982bae6581fa3d95310afb2d7a06a2784adadd1c9a67",
    "winding": "be933b7e05c141f7592eeddf5239b43903ab43198ce3ee53ab7f78b8c1207373",
    "rotor": "1f6c1b014ca438e66e13c05fa76618d9e97c64f006816cf8a2dd1a51ef1f9d61",
    "execute": "9d5d07190f0c1bec5c9769eb766a28f6565f6d2da4db2995c4ed743de4ec7c90",
}
GROUP_OVERRIDES = {
    "baseline": {}, "stator": {"stator-od": 160.0},
    "slot": {"Bs2": 3.0, "Rs": 1.5}, "winding": {"cps": 10},
    "rotor": {"tpm": 0.55}, "execute": {"imax": 14.0},
}


@pytest.mark.parametrize("group", sorted(LOCKED_BUILD_SHA))
def test_six_group_build_scripts_byte_identical(group):
    """6 组参数脚本逐字不变（E14 只动 solve 模板，不动冻结资产）。"""
    v = _v(**GROUP_OVERRIDES[group])
    v["case"] = "guard_" + group
    cfg = run_motor.build_config(v)
    geom = run_motor.validate_geometry(cfg, v)
    assert geom["status"] == "PASS"
    ev = run_motor.generate(cfg, v, geom)
    with open(ev["outputs"]["script"], encoding="utf-8") as fh:
        text = fh.read()
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == LOCKED_BUILD_SHA[group]


def test_full_loss_exports_contract():
    """6 条导出表达式与文件名一一对应，最小行数 400，无 Standard 降级。"""
    exprs = tuple(e for _n, e, _f in run_motor.FULL_LOSS_EXPORTS)
    files = tuple(f for _n, _e, f in run_motor.FULL_LOSS_EXPORTS)
    assert exprs == ("Moving1.Torque", "StrandedLoss", "SolidLoss",
                     "CoreLoss", "CoreLoss(StatorOuter)", "CoreLoss(RotorOuter)")
    assert files == ("tq_load.csv", "stranded_loss.csv", "solid_loss.csv",
                     "core_loss_total.csv", "core_loss_stator.csv", "core_loss_rotor.csv")
    assert run_motor.MIN_EXPORT_ROWS == 400
    assert run_motor.CORELOSS_OBJECTS == ("StatorOuter", "RotorOuter")


def test_solve_template_contains_all_constraints():
    """模板：全 Transient、SetCoreLoss 前置、逐条 ≥400 校验、可编译。"""
    text = run_motor.build_full_loss_solve_script("A.aedt", "csvdir", "solve.log")
    compile(text, "e14_solve.py", "exec")
    assert '"Standard"' not in text
    assert 'rep.CreateReport(name, "Transient", "Rectangular Plot",' in text
    assert "oB.SetCoreLoss(IRON, True)" in text
    assert text.index("oB.SetCoreLoss(IRON, True)") < text.index('oDesign.Analyze("Setup1")')
    assert "n >= 400" in text and '"rows<400"' in text
    for _n, expr, fname in run_motor.FULL_LOSS_EXPORTS:
        assert repr(expr) in text
        assert repr(fname) in text
    assert repr(run_motor.EXPORT_JSON_NAME) in text


class _FakeBoundary:
    def __init__(self):
        self.coreloss = None

    def GetCoreLossEffect(self, name):
        return True

    def GetCoreLossEffectOnField(self):
        return True

    def SetCoreLoss(self, objects, flag):
        self.coreloss = (list(objects), flag)


class _FakeReport:
    def __init__(self, rows):
        self.rows = rows
        self.expr = None

    def CreateReport(self, name, category, plot, spec, ctx, x_axis, y_axis, opts):
        assert category == "Transient"
        self.expr = y_axis[1][0]

    def ExportToFile(self, name, path, *extra):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('"Time [ms]","%s [unit]"\n' % self.expr)
            for i in range(self.rows):
                fh.write("%s,%s\n" % (i * 0.05, 1.0))


def _mock_execute_solve(text, tmp_path, rows):
    boundary = _FakeBoundary()
    report = _FakeReport(rows)

    class _Design:
        def GetModule(self, name):
            return boundary if name == "BoundarySetup" else report

        def Analyze(self, setup):
            assert setup == "Setup1"

    class _Project:
        def SetActiveDesign(self, name):
            assert name == "Motor_Design"
            return _Design()

        def Save(self):
            pass

    class _Desktop:
        def OpenProject(self, path):
            return _Project()

    csvdir = str(tmp_path)
    text = text.replace('CSVDIR = r"csvdir"', 'CSVDIR = r"' + csvdir + '"')
    exec(compile(text, "e14_solve.py", "exec"), {"oDesktop": _Desktop()})
    with open(os.path.join(csvdir, run_motor.EXPORT_JSON_NAME), encoding="utf-8") as fh:
        return json.load(fh), boundary


def test_solve_template_mock_401_rows_all_pass(tmp_path):
    """模拟 6 份 401 点 CSV：全部 PASS，且 CoreLoss 在 Analyze 前分配。"""
    text = run_motor.build_full_loss_solve_script("A.aedt", "csvdir", str(tmp_path / "log"))
    payload, boundary = _mock_execute_solve(text, tmp_path, 401)
    assert payload["status"] == "PASS"
    assert payload["analyze_ok"] is True
    assert payload["report_category"] == "Transient"
    assert boundary.coreloss == (["StatorOuter", "RotorOuter"], True)
    assert len(payload["exports"]) == 6
    assert all(e["rows"] == 401 and e["status"] == "PASS" for e in payload["exports"])


def test_solve_template_mock_short_rows_fail(tmp_path):
    """模拟导出不足 400 行：逐条 FAIL，绝不静默当成功。"""
    text = run_motor.build_full_loss_solve_script("A.aedt", "csvdir", str(tmp_path / "log"))
    payload, _b = _mock_execute_solve(text, tmp_path, 5)
    assert payload["status"] == "FAIL"
    assert all(e["rows"] == 5 and e["reason"] == "rows<400" for e in payload["exports"])
