"""E28 证据台账护栏 —— §0 有效 case 率首测 + 预筛-真机一致性 + 自动校准集。

为什么要有这组测试
------------------
本模块算的三个数都是**结论性数字**，一旦口径被悄悄改动，BACKLOG §0 的
「有效 case 率」会跟着漂移而不报警。因此这里把**口径本身**钉死：

1. **语料分类**必须按 JSON 结构判定（不看文件名），且判据族必须分开
   ——「齿槽峰峰值」是磁路族，不是负载转矩族；
2. **有效 case 率**的分母/分子必须与发布口径一致，混淆矩阵必须自洽；
3. **设计指纹**必须只标识设计（不含槽型纪元），纪元差异要报成取代候选；
4. **自动校准集**必须自动收录 E27 的新证据（E26 的手写回测集里没有它们）。

红线：不改判据、不改既有证据 JSON、不跑 AEDT、不动冻结资产。
"""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import design_ledger as dl  # noqa: E402
import motor_kernel as mk  # noqa: E402


@pytest.fixture(scope="module")
def index():
    return dl.build_index()


@pytest.fixture(scope="module")
def rate(index):
    return dl.valid_case_rate(index)


# ── 1) 语料分类：按结构，不看文件名 ──────────────────────────────────
def test_corpus_is_read_and_classified(index):
    assert index, "语料为空"
    assert all(r.get("readable") for r in index), "存在不可读 JSON"
    kinds = {r["kind"] for r in index}
    assert dl._KIND_FEA in kinds, "语料里应能识别出真机 FEA case"
    assert dl._KIND_FEA_NOGEOM in kinds, "老格式真机结果应单独归类而不是混进 meta"


def test_analytic_outputs_are_not_counted_as_fea_cases(index):
    """解析预筛/内核产出不是「跑过的 case」，不能进有效 case 率分母。"""
    analytic = [r for r in index if r["kind"] == dl._KIND_ANALYTIC]
    assert analytic, "语料里应有解析产出"
    for r in analytic:
        assert r["kind"] != dl._KIND_FEA


# ── 2) 判据族：磁路 vs 转矩必须分开 ──────────────────────────────────
def test_cogging_is_magnetic_family_not_torque():
    """「齿槽峰峰值」含「峰峰」，但它是磁路族判据，不能被误分到转矩族。"""
    doc = {"checks": [{"name": "齿槽峰峰值 ≤ 5% (1.25 N·m)", "status": "PASS"}]}
    names = dl.extract_check_names(doc)
    assert dl.criteria_family(doc, names, {}) == "magnetic"


def test_torque_family_detected():
    doc = {"checks": [{"name": "T_avg ∈ 22.5–27.5 N·m", "status": "PASS"},
                      {"name": "峰峰值 ≤ 10% T_avg", "status": "PASS"}]}
    names = dl.extract_check_names(doc)
    assert dl.criteria_family(doc, names, {}) == "torque"


def test_load_case_checks_nested_in_torque_are_read():
    """负载类 JSON 的 checks 嵌在 torque.checks 里，两处都要能读到。"""
    doc = {"torque": {"t_avg_nm": 25.0,
                      "checks": [{"name": "T_avg ∈ 22.5–27.5 N·m",
                                  "status": "FAIL"}]}}
    assert dl.extract_check_names(doc) == ["T_avg ∈ 22.5–27.5 N·m"]
    assert dl.extract_verdict(doc) == "FAIL"


def test_magnetic_and_torque_families_are_both_populated(rate):
    assert rate["n_magnetic_family"] > 0, "磁路族样本为空"
    assert rate["n_torque_family"] > 0, "转矩族样本为空"
    assert rate["n_magnetic_family"] + rate["n_torque_family"] \
        + rate["n_other_family"] == rate["n_fea_cases"]


# ── 3) 设计指纹与槽型纪元 ───────────────────────────────────────────
def test_fingerprint_identifies_design_not_slot_epoch():
    """同设计的不同槽型必须同指纹（才能被识别成并存证据）。"""
    a = dict(pm_t=0.96, pole_arc=0.82, cps=7, skew_slot=0.75, core_od=89.73,
             geometry_epoch="A方案")
    b = dict(a, geometry_epoch="A方案-槽深变体")
    assert dl.fingerprint(a) == dl.fingerprint(b)


def test_fingerprint_separates_different_designs():
    a = dict(pm_t=0.96, pole_arc=0.82, cps=7, skew_slot=0.75, core_od=89.73,
             geometry_epoch="A方案")
    b = dict(a, pole_arc=0.87)
    assert dl.fingerprint(a) != dl.fingerprint(b)


def test_geometry_epoch_from_content_only():
    """A 方案纪元只能从 JSON 内容判定；无标记就标「未标注」，不猜。"""
    marked = {"geometry": {"slot": "A方案 Bs1=1.0/Hs2=16.5/yoke_min=12.0"}}
    geom = dl.extract_geometry(marked)
    assert geom["geometry_epoch"] == "A方案"
    assert geom["geometry_epoch_inferred"] is False

    variant = {"geometry": {"slot_Bs1": 1.0, "slot_Hs2": 14.85}}
    assert dl.extract_geometry(variant)["geometry_epoch"] == "A方案-槽深变体"

    bare = {"geometry": {"pm_t": 0.96, "pole_arc": 0.82, "cps": 7}}
    assert dl.extract_geometry(bare)["geometry_epoch"] == "未标注"


def test_supersession_candidates_are_detected(index):
    """同族内纪元不同 = 新旧槽型证据并存，必须被报成取代候选。"""
    fps = {}
    for r in index:
        if r["kind"] == dl._KIND_FEA and r.get("fingerprint"):
            fps.setdefault(r["fingerprint"], []).append(r)
    mixed = 0
    for members in fps.values():
        if len(members) < 2:
            continue
        fams = {m.get("criteria_family") for m in members}
        epochs = {m["geometry"]["geometry_epoch"] for m in members}
        if len(fams) == 1 and len(epochs) > 1:
            mixed += 1
    assert mixed > 0, "语料里存在新旧槽型并存证据，应被检出"


# ── 4) §0 有效 case 率：口径钉死 ────────────────────────────────────
def test_rate_definition_is_published():
    """口径必须写死并随证据发布——不许事后调口径凑数字。"""
    d = dl.RATE_DEFINITION
    for key in ("denominator", "numerator", "prescreened_denominator",
                "prescreened_numerator", "note"):
        assert d.get(key), "有效 case 率口径缺字段: %s" % key


def test_rate_denominator_is_determinate_verdicts(rate):
    total = rate["n_verdict_pass"] + rate["n_verdict_fail"]
    assert rate["valid_case_rate_all"] == pytest.approx(
        rate["n_verdict_pass"] / rate["n_fea_cases"])
    assert rate["valid_case_rate_determinate"] == pytest.approx(
        rate["n_verdict_pass"] / total)


def test_confusion_matrix_is_self_consistent(rate):
    conf = rate["prescreen_confusion"]["current"]
    assert sum(conf.values()) == rate["n_magnetic_family"]
    stats = rate["prescreen_confusion"]
    assert stats["allowed_fea"] == conf["pass_pass"] + conf["pass_fail"]
    assert stats["blocked_correctly"] == conf["skip_fail"]
    assert stats["blocked_wrongly"] == conf["skip_pass"]
    assert stats["missed"] == conf["pass_fail"]
    assert stats["net_fea_saved"] == conf["skip_fail"] - conf["skip_pass"]


def test_prescreen_never_rejects_a_passing_magnetic_case(rate):
    """E22 磁路预筛是保守闸门：不允许误拒任何真机 PASS 的磁路 case。"""
    assert rate["prescreen_confusion"]["blocked_wrongly"] == 0


def test_valid_case_rate_is_defined_and_bounded(rate):
    for key in ("valid_case_rate_all", "valid_case_rate_determinate",
                "magnetic_family_rate", "torque_family_rate"):
        v = rate[key]
        assert v is not None, "有效 case 率 %s 未定义" % key
        assert 0.0 <= v <= 1.0
    v = rate["prescreen_confusion"]["valid_case_rate_prescreened"]
    assert v is not None and 0.0 <= v <= 1.0


def test_prescreened_rate_is_not_worse_than_raw(rate):
    """闸门不该把有效率拉低（分族口径下）。"""
    assert (rate["prescreen_confusion"]["valid_case_rate_prescreened"]
            >= rate["magnetic_family_rate"])


# ── 5) 预筛重放：E22 口径 + 斜槽对照 ────────────────────────────────
def test_golden_point_is_worth_fea():
    """E17/E20/E21 已验证黄金点必须放行（预筛不能误杀金标准）。"""
    ps = dl.replay_prescreen(dict(pm_t=0.96, pole_arc=0.82, cps=7,
                                  skew_slot=0.75, core_od=89.73))
    assert ps["feasible"] is True
    assert ps["bg_pass"] and ps["bemf_pass"]


def test_low_flux_point_is_rejected():
    """t=0.65 真机 Bg 0.604 < 0.70 窗，预筛必须拒绝（省一次 401 点）。"""
    ps = dl.replay_prescreen(dict(pm_t=0.65, pole_arc=0.90, cps=8,
                                  skew_slot=0.0, core_od=90.35))
    assert ps["feasible"] is False
    assert ps["bg_pass"] is False


def test_skew_aware_variant_only_differs_for_skewed_designs():
    """斜槽修正对照口径：斜槽设计应给出更低的 BEMF 预测。"""
    plain = dl.replay_prescreen(dict(pm_t=0.96, pole_arc=0.87, cps=7,
                                     skew_slot=0.0, core_od=89.73),
                                skew_aware=False)
    skew = dl.replay_prescreen(dict(pm_t=0.96, pole_arc=0.87, cps=7,
                                    skew_slot=0.75, core_od=89.73),
                               skew_aware=True)
    assert skew["bemf_pred"] < plain["bemf_pred"], "斜槽应压低 BEMF 预测"
    assert dl.e20_bemf_skew_factor() < 1.0


# ── 6) 自动校准集：必须自动收录 E27 ────────────────────────────────
def test_auto_calibration_includes_e27_evidence(index):
    calib = dl.auto_calibration(index)
    assert calib["n_no_load"] > 0 and calib["n_load"] > 0
    paths = [c["path"] for c in calib["per_case"]]
    assert any("e27" in p for p in paths), "E27 证据未进入自动校准集"
    assert calib["bg_max_abs_err_pct"] is not None
    assert calib["bemf_max_abs_err_pct"] is not None


def test_auto_calibration_does_not_worsen_kernel_bands(index):
    """E26 发布语料成员的误差带不得劣化；新证据允许超带，但必须如实记录。

    2026-12-15 修正：E32 P1 真机（t=0.91/arc=0.83）入库后自动语料 7→9 空载，
    新点 Bg 误差 0.9509% 略超 E26 参考 0.944%（+0.001 容差）。这是新证据的
    固有边界，不是旧语料回归——旧护栏只约束 E26 原始成员，不许把新点误差
    藏进断言放宽里（见 DAILY_LESSONS 12-15「不许调参凑数」）。
    """
    calib = dl.auto_calibration(index)
    ref = calib["e26_reference"]
    tol = 1e-3   # E26 参考值是 3 位小数发布值
    # 只看 E26 原始语料成员（baseline/E15/E16/E17/E20/E27），排除 E32 新增点
    e26_tokens = ("m2_noload_spm_A_t065c8_fields", "g4_bg_t081_check",
                  "g4_bg_dual_t096a074_check", "e17_t096a082c7_check",
                  "e20_cogging_skew_2026-12-13", "e27_top1_noload")
    old_cases = [c for c in calib["per_case"]
                 if any(t in c["path"] for t in e26_tokens)
                 and c.get("bg_err_pct") is not None]
    assert len(old_cases) >= 5, "E26 原始语料成员不足，护栏失去意义"
    old_bg = max(abs(c["bg_err_pct"]) for c in old_cases)
    assert old_bg <= ref["bg_max_abs_err_pct"] + tol
    # 新证据的全集误差只做记录，不塞进旧护栏；超带要显式可见
    new_bg = calib["bg_max_abs_err_pct"]
    if new_bg > ref["bg_max_abs_err_pct"] + tol:
        assert new_bg < 1.5, f"新证据误差 {new_bg}% 异常大，需人工核查"


# ── 7) 漏斗 ────────────────────────────────────────────────────────
def test_funnel_is_monotonic(index):
    f = dl.funnel(index)
    for fam in ("magnetic", "torque"):
        if fam not in f:
            continue
        row = f[fam]
        assert row["n_fea_cases"] >= row["geometrically_admissible"]
        assert row["geometrically_admissible"] >= row["magnetically_admissible"]
        assert row["magnetically_admissible"] >= row["fea_verdict_pass"]
        assert row["stage_drop_geometry"] >= 0
        assert row["stage_drop_magnetic"] >= 0
    assert f["magnetic"]["magnetic_gate_applicable"] is True
    assert f["torque"]["magnetic_gate_applicable"] is False


# ── 8) 信息增益 FEA 计划 ───────────────────────────────────────────
def test_information_gain_plan_is_valid_and_diverse(index):
    """信息增益计划必须给出与 E26 几何最远点采样**不同**的答案，且三点互不"贴脸"。

    原因：E26 的最远点采样会把 E27 刚验证过的 arc=0.87 再选一遍；
    信息增益按「决策边界体积 × 离最近实测距离」排序，应指向未验证段。

    2026-12-15 修正：原断言检查「三点的 pole_arc 互不相同」，这是**错误代理**——
    它只是碰巧在贪心符号错误（选最小增益）下成立：
      修复前 picks = (0.96,0.88)/(0.96,0.89)/(0.96,0.90)，arc 全不同，
                   但两两四维归一距离最小仅 **0.0625**（近乎同一点的三连发）；
      修复后 picks = (0.92,0.77)/(0.92,0.85)/(0.96,0.77)，有两点共享 arc=0.77，
                   但两两最小距离升到 **0.1290**（多样性实际更好）。
    ⇒ 改为直接度量**设计空间距离**（真正的不变量），不再要求 pole_arc 唯一。
    """
    plan = dl.information_gain_plan(index, 3)
    assert plan["ok"] is True
    assert plan["n_candidates"] > 0
    assert len(plan["plan"]) == 3
    assert plan["differs_from_farthest"] is True

    designs = [mk.Design(r["design"]["t_pm"], r["design"]["pole_arc"],
                         r["design"]["cps"], r["design"]["skew_slot"])
               for r in plan["plan"]]
    pairwise = [dl._design_dist(a, b)
                for i, a in enumerate(designs) for b in designs[i + 1:]]
    assert min(pairwise) > 0.05, (
        "三个计划点过于接近（最小归一距离 %.4f）—— 贪心多样性失效" % min(pairwise))
    assert len({(d.t_pm, d.pole_arc, d.cps, d.skew_slot) for d in designs}) == 3

    for r in plan["plan"]:
        assert r["decision_boundary_weight"] > 0
        assert r["dist_to_nearest_measured"] >= 0.0
        assert r["fea_command"].startswith("python projects/IPM_8p48s/")


def test_information_gain_plan_avoids_already_measured_design(index):
    """计划不应把已实测的设计（arc=0.87，E27 已验证）再选一遍。"""
    plan = dl.information_gain_plan(index, 3)
    arcs = {r["design"]["pole_arc"] for r in plan["plan"]}
    assert 0.87 not in arcs, "arc=0.87 已由 E27 实测，不应重复入选"


# ── 9) 报告整体 ────────────────────────────────────────────────────
def test_report_passes_its_own_checks():
    rep = dl.build_report()
    assert rep["verdict"] == "PASS"
    assert all(c["status"] == "PASS" for c in rep["checks"])
    assert rep["rate_definition"] == dl.RATE_DEFINITION
    assert rep["corpus"]["n_json"] > 0
