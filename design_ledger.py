#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E28 —— 证据台账 + §0「有效 case 率」首测 + 预筛-真机一致性审计（纯解析零 AEDT）。

为什么做这一步
--------------
`docs/BACKLOG.md` §0 把「有效 case 率」列为四项能力口径之一，状态是 **未统计**
（自 2026-12-03 起 12 天）。E15–E27 每一个任务都在引用「提升有效 case 率」，
但**没有任何一个环节真的测过它**。同时 E22 的解析磁路预筛接进了
`sweep_motor.py --magnetic-prescreen` / `auto_design.py --magnetic-prescreen`，
但**默认关闭**——因为没人能回答「它到底拦对了几次、误拒了几次、漏放了几次」。

本模块用**仓库里已有的 174 个证据 JSON**（不跑一个新 AEDT 算例）做三件事：

1. **语料自动分类 + 几何指纹**：不看文件名，按 JSON 结构把语料分成
   `fea_case`（真机 FEA 结果）/ `analytic`（解析产出）/ `build_check` /
   `aggregate` / `meta`；对每个 FEA case 抽几何参数并算指纹，识别重复、
   几何纪元（旧槽型 vs A 方案）与被取代关系。解决 BACKLOG E28 说的
   「靠文件命名 + 账本人工维系，已两次吃亏」。
2. **有效 case 率首测**：对每个 FEA case **重放** E22 解析预筛（`e22_prescreen`），
   与真机判据交叉，得到 §0 口径的有效 case 率（预筛后）+ 拦截/误拒/漏检分解
   + 分阶段漏斗。
3. **自动校准集**：把语料里所有可回测的 401 点证据自动挑出来喂给
   `motor_kernel`（**含 E27 的两组新证据**——E26 的回测集里没有它们），
   量化不确定度带的变化。

诚实边界
--------
* 本模块**只读**既有证据 JSON，不写、不改任何既有 JSON，不跑 AEDT。
* 判据全部引用 `ipm_m2_check`，不改判据；几何纪元判定只读 JSON 里的槽型标记。
* 「有效 case 率」的分母/分子口径在 `RATE_DEFINITION` 里写死并随证据一起输出，
  换口径必须改这里并重新发布，不允许事后调口径凑数字。
* 预筛重放**按 E22 现行口径**（斜槽不修正），另给一个斜槽修正版作对照；
  修正版只是**提案**，不改动 `e22_prescreen.py`（E22 已发布、口径由 E24 裁定）。

用法
----
    python design_ledger.py --show           # 打印台账摘要 + 有效 case 率
    python design_ledger.py --run             # 写证据 JSON + 索引 JSON
    python design_ledger.py --plan 3          # 信息增益驱动的下一批 FEA 计划
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_IPM = os.path.join(_HERE, "projects", "IPM_8p48s")
if _IPM not in sys.path:
    sys.path.insert(0, _IPM)

import e19_bg_model_recalib as e19  # noqa: E402
import e22_prescreen as e22  # noqa: E402
import ipm_m2_check as chk  # noqa: E402

RESULTS = os.path.join(_HERE, "projects", "results")
IPM_RESULTS = os.path.join(RESULTS, "ipm8p48s")
INDEX_PATH = os.path.join(IPM_RESULTS, "e28_evidence_index_2026-12-15.json")
REPORT_PATH = os.path.join(IPM_RESULTS, "e28_evidence_ledger_2026-12-15.json")

# ── 语料分类判据（按结构，不看文件名）────────────────────────────────
# 有几何 + 有物理量 → 真机 FEA case
_KIND_FEA = "fea_case"
_KIND_FEA_NOGEOM = "fea_no_geometry"   # 真机物理量但抽不出几何（老格式）
_KIND_ANALYTIC = "analytic"      # 解析内核/预筛产出，无真机物理量
_KIND_BUILD = "build_check"       # 建模/网格/参数检查
_KIND_AGGREGATE = "aggregate"     # 扫参/敏感度/汇总
_KIND_META = "meta"               # 回测/索引/账本/证明

# ── §0 有效 case 率口径（写死，随证据发布；改口径必须重发）───────────
RATE_DEFINITION = dict(
    denominator="语料中判定为 fea_case 且抽出几何(t, arc, cps)的真机 FEA 结果数",
    numerator="其中真机判据 verdict=PASS 的数量（失败留档，不删除、不改判）",
    prescreened_denominator="上述集合中，E22 解析预筛判 feasible=True（值得送 FEA）的数量",
    prescreened_numerator="其中真机判据 verdict=PASS 的数量",
    note="「预筛后」= 先过 E22 解析磁路窗再送 401 点 FEA 的口径，"
         "对应 BACKLOG §0「有效 case 率 ≥70%（解析预筛后）」。"
         "分母只算真跑过的 FEA case，不含解析预筛产出、建模检查、汇总 JSON。",
)

# 槽型纪元：A 方案（Bs1=1.0 / Hs2=16.5 / yoke_min=12.0）之后的几何为当前纪元
_SLOT_A_MARKERS = ("A方案", "A 方案")


# ─────────────────────────────────────────────────────────────────────
#  基础工具
# ─────────────────────────────────────────────────────────────────────
def _dig(obj, path, default=None):
    """按路径取值，任一层缺失返回 default。path 可为 "a.b" 字符串或 ("a","b") 元组。"""
    keys = path.split(".") if isinstance(path, str) else list(path)
    cur = obj
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _num(value):
    """转 float，失败返回 None（不猜、不填）。"""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_num(obj, paths):
    for p in paths:
        v = _num(_dig(obj, p))
        if v is not None:
            return v
    return None


def iter_json_roots(roots=None):
    """遍历证据目录下的全部 JSON（只读）。

    **排除本模块自己的产物**：否则每重跑一次 --run，台账就会把自己的输出
    JSON 吃进语料，语料数与分类分布逐次漂移（实测 174 → 176）。
    """
    roots = roots or [RESULTS]
    self_outputs = {os.path.abspath(REPORT_PATH), os.path.abspath(INDEX_PATH)}
    for root in roots:
        for dirpath, _dirnames, filenames in os.walk(root):
            for fn in sorted(filenames):
                if not fn.endswith(".json"):
                    continue
                full = os.path.abspath(os.path.join(dirpath, fn))
                if full in self_outputs:
                    continue
                yield full


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ─────────────────────────────────────────────────────────────────────
#  1) 语料分类 + 几何抽取 + 指纹
# ─────────────────────────────────────────────────────────────────────
def classify(doc: dict) -> str:
    """按 JSON 结构分类，不看文件名。"""
    if not isinstance(doc, dict):
        return _KIND_META
    has_phys = (
        isinstance(doc.get("flux_density"), dict)
        or _num(_dig(doc, "bemf.phase_rms_mean")) is not None
        or _num(_dig(doc, "torque.t_avg_nm")) is not None
    )
    has_geom = (
        _num(_dig(doc, "geometry.pm_t")) is not None
        or _num(_dig(doc, "pm_t")) is not None
    )
    if has_phys and has_geom:
        return _KIND_FEA
    if has_phys:
        return _KIND_FEA_NOGEOM
    if "kernel" in doc or "spec" in doc or "front" in doc or "points" in doc:
        return _KIND_ANALYTIC
    if isinstance(doc.get("cases"), list) or isinstance(doc.get("results"), list) \
            or isinstance(doc.get("rows"), list) or "sensitivity" in doc:
        return _KIND_AGGREGATE
    if "checks" in doc and not has_phys:
        return _KIND_BUILD
    return _KIND_META


def geometry_epoch(doc: dict, geom: dict) -> tuple:
    """槽型几何纪元：(纪元, 是否推断)。

    纪元只从 JSON **内容**判定，优先级：
      1. `geometry.slot` 含「A方案」→ A方案（E15/E16/E17/E20/E27 都带这个标记）
      2. `geometry.slot_Bs1/slot_Hs2` 存在 → A方案（Bs1=1.0/Hs2=16.5）；
         若 Hs2≠16.5 → A方案-槽深变体（E18 改槽深 Hs2=14.85）
      3. `case` 标识含 `ascheme` → A方案（**推断**：负载类 JSON 无槽型字段，
         只能从 case 标识串读；推断位如实标记，不当作实测槽型）
      4. 都没有 → 未标注（不猜是旧是新）
    """
    slot = str(geom.get("slot_marker") or "")
    if "A方案" in slot or "A 方案" in slot:
        return "A方案", False
    bs1 = _num(_dig(doc, "geometry.slot_Bs1"))
    hs2 = _num(_dig(doc, "geometry.slot_Hs2"))
    if bs1 is not None or hs2 is not None:
        if bs1 == 1.0 and hs2 == 16.5:
            return "A方案", False
        return "A方案-槽深变体", False
    if "ascheme" in str(doc.get("case") or "").lower():
        return "A方案", True
    return "未标注", False


def extract_geometry(doc: dict) -> dict:
    """抽几何参数（缺失即 None，不推断）。"""
    g = doc.get("geometry") if isinstance(doc.get("geometry"), dict) else {}
    t = _first_num(doc, [("geometry", "pm_t"), ("pm_t",), ("design", "t_pm")])
    arc = _first_num(doc, [("geometry", "pole_arc"), ("pole_arc",),
                           ("design", "pole_arc")])
    cps = _first_num(doc, [("geometry", "cps"), ("cps",), ("design", "cps")])
    core_od = _first_num(doc, [("geometry", "core_od"), ("core_od",)])
    skew = _first_num(doc, [("skew_slot",), ("geometry", "skew_slot"),
                            ("skew", "slot")])
    slot = _dig(doc, "geometry.slot") or _dig(doc, "slot") or ""
    epoch, inferred = geometry_epoch(doc, dict(slot_marker=slot))
    return dict(
        pm_t=t, pole_arc=arc, cps=cps, core_od=core_od,
        skew_slot=0.0 if skew is None else skew,
        slot_marker=str(slot) or None,
        geometry_epoch=epoch,
        geometry_epoch_inferred=inferred,
    )


def fingerprint(geom: dict) -> str:
    """设计指纹：同指纹 = 同一**设计**（t/arc/cps/skew/core_od）。

    指纹**不含**槽型纪元：同设计的「新槽型版」与「旧槽型版」应当同指纹，
    这样它们才会被识别成一组并存证据（取代关系待裁定）——BACKLOG E28 说的
    「旧槽型证据与新几何混放」。纪元是独立属性，比对在重复组层面做。
    """
    parts = [
        "t=%.4f" % geom["pm_t"] if geom["pm_t"] is not None else "t=?",
        "arc=%.4f" % geom["pole_arc"] if geom["pole_arc"] is not None else "arc=?",
        "cps=%s" % (int(geom["cps"]) if geom["cps"] is not None else "?"),
        "skew=%.4f" % geom["skew_slot"],
        "cod=%.4f" % geom["core_od"] if geom["core_od"] is not None else "cod=?",
    ]
    raw = "|".join(parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def extract_check_names(doc: dict) -> list:
    """判据项名清单：顶层 checks 或（老格式）torque.checks。"""
    checks = doc.get("checks")
    if not isinstance(checks, list):
        checks = _dig(doc, "torque.checks")
    if not isinstance(checks, list):
        return []
    return [str(c.get("name", "")) for c in checks if isinstance(c, dict)]


_MAGNETIC_KEYS = ("Bg", "BEMF", "齿槽", "B_tooth", "B_yoke")
_TORQUE_KEYS = ("T_avg", "峰峰", "主谐波", "跳变")


def criteria_family(doc: dict, names: list, measured: dict) -> str:
    """判据族：magnetic（空载磁路）/ torque（负载转矩）/ unknown。

    **必须分族**：E22 的解析预筛是**空载磁路**判据（Bg/BEMF 窗），
    把它套在**负载转矩**判据族上比较是范畴错误——一个设计可以磁路出窗
    而负载转矩合格。混在一起统计会把「误拒」算成假的。
    """
    joined = " ".join(names)
    has_mag = any(k in joined for k in _MAGNETIC_KEYS)
    has_tq = any(k in joined for k in ("T_avg", "主谐波", "跳变"))
    # 「齿槽峰峰值」是**磁路族**（齿槽转矩），不是负载转矩脉动 —— 不能用 "峰峰"
    # 直接判转矩族，否则空载磁路 case 会被误分到转矩族。
    if "峰峰" in joined and "齿槽" not in joined:
        has_tq = True
    if has_mag and not has_tq:
        return "magnetic"
    if has_tq and not has_mag:
        return "torque"
    if has_mag and has_tq:
        return "mixed"
    if measured.get("bg_t") is not None or measured.get("bemf_v") is not None:
        return "magnetic"
    if measured.get("t_avg_nm") is not None:
        return "torque"
    return "unknown"


def extract_verdict(doc: dict) -> str:
    """真机判据结论：显式 verdict/status 优先，其次由 checks 推导。

    负载类 JSON 的 checks 嵌在 `torque.checks` 里（老格式在顶层），两处都看。
    """
    for key in ("verdict", "status", "p0_verdict"):
        v = doc.get(key)
        if isinstance(v, str) and v:
            return v.upper()
    checks = doc.get("checks")
    if not isinstance(checks, list):
        checks = _dig(doc, "torque.checks")
    if isinstance(checks, list) and checks:
        states = [str(c.get("status", "")).upper() for c in checks
                  if isinstance(c, dict)]
        if any(s == "FAIL" for s in states):
            return "FAIL"
        if states:
            return "PASS"
    return "UNKNOWN"


def build_index(roots=None) -> list:
    """扫描证据语料，产出台账记录（含分类、几何、指纹、真机量、判据）。"""
    records = []
    for path in iter_json_roots(roots):
        rel = os.path.relpath(path, _HERE).replace("\\", "/")
        try:
            doc = load_json(path)
        except (OSError, ValueError):
            records.append(dict(path=rel, kind=_KIND_META, readable=False,
                                note="JSON 不可读"))
            continue
        kind = classify(doc)
        rec = dict(path=rel, kind=kind, readable=True,
                   case=doc.get("case") or doc.get("stage") or
                   os.path.splitext(os.path.basename(rel))[0],
                   date=doc.get("date") or _date_from_name(rel),
                   verdict=extract_verdict(doc),
                   n_checks=len(doc.get("checks") or [])
                   if isinstance(doc.get("checks"), list) else 0)
        if kind in (_KIND_FEA, _KIND_FEA_NOGEOM):
            geom = extract_geometry(doc)
            rec["geometry"] = geom
            rec["fingerprint"] = fingerprint(geom) if kind == _KIND_FEA else None
            rec["measured"] = dict(
                bg_t=_first_num(doc, [("flux_density", "gap", "b_max")]),
                bemf_v=_first_num(doc, [("bemf", "phase_rms_mean")]),
                cogging_nm=_first_num(doc, [("cogging", "pp_nm"),
                                            ("torque", "pp_nm")]),
                b_tooth_t=_first_num(doc, [("flux_density", "tooth", "b_max")]),
                b_yoke_t=_first_num(doc, [("flux_density", "yoke", "b_max")]),
                t_avg_nm=_first_num(doc, [("torque", "t_avg_nm")]),
                pp_pct=_first_num(doc, [("torque", "pp_pct")]),
                imax_a=_first_num(doc, [("imax",), ("excitation", "current_A")]),
            )
            rec["has_geometry"] = (geom["pm_t"] is not None
                                   and geom["pole_arc"] is not None
                                   and geom["cps"] is not None)
            names = extract_check_names(doc)
            rec["check_names"] = names
            rec["criteria_family"] = criteria_family(doc, names, rec["measured"])
        records.append(rec)
    records.sort(key=lambda r: r["path"])
    return records


def _date_from_name(rel: str):
    """从文件名里取 YYYY-MM-DD（没有就 None，不猜）。"""
    for token in rel.replace("/", " ").replace("\\", " ").split():
        if len(token) == 10 and token[4] == "-" and token[7] == "-":
            try:
                int(token[:4]); int(token[5:7]); int(token[8:10])
                return token
            except ValueError:
                continue
    return None


# ─────────────────────────────────────────────────────────────────────
#  2) 预筛重放 + 有效 case 率
# ─────────────────────────────────────────────────────────────────────
def replay_prescreen(geom: dict, skew_aware: bool = False) -> dict:
    """按 E22 现行口径重放解析磁路预筛。

    `skew_aware=True` 时额外乘上 E20 实测斜槽因子（bg×0.998059 / BEMF×0.981332），
    用于**量化 E22 对斜槽设计的系统性偏差**——这是对照口径，不改 E22 本体。
    """
    t, arc, cps = geom["pm_t"], geom["pole_arc"], int(geom["cps"])
    pred = e22.predict(t, arc, cps)
    bg, bemf = pred["bg"], pred["bemf"]
    if skew_aware and geom["skew_slot"] > 0:
        bg *= e20_bg_skew_factor()
        bemf *= e20_bemf_skew_factor()
    bg_ok = chk.BG_RANGE[0] <= bg <= chk.BG_RANGE[1]
    bemf_ok = chk.BEMF_RANGE[0] <= bemf <= chk.BEMF_RANGE[1]
    return dict(bg_pred=bg, bemf_pred=bemf,
                bg_pass=bg_ok, bemf_pass=bemf_ok,
                feasible=bool(bg_ok and bemf_ok))


def e20_bg_skew_factor() -> float:
    """E20 实测斜槽因子：Bg(E20)/Bg(E17)。"""
    return 0.73552285256 / 0.7369334422353472


def e20_bemf_skew_factor() -> float:
    """E20 实测斜槽因子：BEMF(E20)/BEMF(E17)。"""
    return 136.9481897542156 / 139.5534059809195


def _confusion(cases: list, skew_aware: bool) -> dict:
    """给定 case 子集，统计「预筛放行/拦截 × 真机 PASS/FAIL」混淆矩阵。"""
    conf = {"pass_pass": 0, "pass_fail": 0, "skip_pass": 0, "skip_fail": 0}
    for r in cases:
        ps = replay_prescreen(r["geometry"], skew_aware=skew_aware)
        key = ("pass_" if ps["feasible"] else "skip_") + \
              ("pass" if r["verdict"] == "PASS" else
               ("fail" if r["verdict"] == "FAIL" else "unknown"))
        conf[key] = conf.get(key, 0) + 1
    return conf


def _confusion_stats(conf: dict) -> dict:
    """从混淆矩阵导出闸门性能指标。"""
    allowed = conf["pass_pass"] + conf["pass_fail"]
    rejected = conf["skip_pass"] + conf["skip_fail"]
    n_fail_total = conf["pass_fail"] + conf["skip_fail"]
    return dict(
        current=conf,
        allowed_fea=allowed,
        rejected_fea=rejected,
        blocked_correctly=conf["skip_fail"],
        blocked_wrongly=conf["skip_pass"],
        missed=conf["pass_fail"],
        reject_precision=(conf["skip_fail"] / rejected) if rejected else None,
        recall_of_failures=(conf["skip_fail"] / n_fail_total)
        if n_fail_total else None,
        net_fea_saved=conf["skip_fail"] - conf["skip_pass"],
        valid_case_rate_prescreened=(conf["pass_pass"] / allowed)
        if allowed else None,
    )


def valid_case_rate(index: list) -> dict:
    """§0 有效 case 率 + 预筛混淆矩阵（**按判据族分开**）+ 分阶段漏斗。

    为什么分族：E22 解析预筛判的是**空载磁路**窗（Bg/BEMF）；负载转矩 case
    的判据是 T_avg/峰峰/主谐波/跳变。把磁路闸门套在转矩判据上算「误拒」是
    范畴错误——磁路出窗的设计照样可以负载转矩合格。两族分开统计，数字才有意义。
    """
    cases = [r for r in index
             if r["kind"] == _KIND_FEA and r.get("has_geometry")]
    n_total = len(cases)
    n_pass = sum(1 for r in cases if r["verdict"] == "PASS")
    n_fail = sum(1 for r in cases if r["verdict"] == "FAIL")
    n_unknown = n_total - n_pass - n_fail
    n_nogeom = sum(1 for r in index if r["kind"] == _KIND_FEA_NOGEOM)

    # 当前几何纪元（A 方案之后）子集
    cur = [r for r in cases if r["geometry"]["geometry_epoch"].startswith("A方案")]
    cur_pass = sum(1 for r in cur if r["verdict"] == "PASS")

    mag = [r for r in cases if r.get("criteria_family") == "magnetic"]
    tq = [r for r in cases if r.get("criteria_family") == "torque"]
    other = [r for r in cases
             if r.get("criteria_family") not in ("magnetic", "torque")]

    conf = _confusion(mag, skew_aware=False)
    conf_skew = _confusion(mag, skew_aware=True)
    stats = _confusion_stats(conf)
    stats_skew = _confusion_stats(conf_skew)

    rows = []
    for r in cases:
        g = r["geometry"]
        ps = replay_prescreen(g, skew_aware=False)
        ps2 = replay_prescreen(g, skew_aware=True)
        rows.append(dict(
            path=r["path"], case=r["case"], date=r["date"],
            verdict=r["verdict"], geometry_epoch=g["geometry_epoch"],
            criteria_family=r.get("criteria_family"),
            fingerprint=r["fingerprint"],
            design=dict(pm_t=g["pm_t"], pole_arc=g["pole_arc"], cps=g["cps"],
                        skew_slot=g["skew_slot"]),
            prescreen=dict(bg_pred=ps["bg_pred"], bemf_pred=ps["bemf_pred"],
                           feasible=ps["feasible"]),
            prescreen_skew_aware=dict(bg_pred=ps2["bg_pred"],
                                      bemf_pred=ps2["bemf_pred"],
                                      feasible=ps2["feasible"]),
            measured=r["measured"],
        ))

    def _rate(num, den):
        return (num / den) if den else None

    return dict(
        n_fea_cases=n_total,
        n_verdict_pass=n_pass, n_verdict_fail=n_fail,
        n_verdict_unknown=n_unknown,
        n_fea_without_geometry=n_nogeom,
        n_magnetic_family=len(mag), n_torque_family=len(tq),
        n_other_family=len(other),
        valid_case_rate_all=_rate(n_pass, n_total),
        valid_case_rate_determinate=_rate(n_pass, n_pass + n_fail),
        valid_case_rate_current_epoch=_rate(cur_pass, len(cur)) if cur else None,
        n_current_epoch=len(cur),
        magnetic_family_rate=_rate(
            sum(1 for r in mag if r["verdict"] == "PASS"), len(mag)),
        torque_family_rate=_rate(
            sum(1 for r in tq if r["verdict"] == "PASS"), len(tq)),
        prescreen_confusion=dict(
            current=conf, skew_aware=conf_skew,
            allowed_fea=stats["allowed_fea"],
            allowed_fea_skew=stats_skew["allowed_fea"],
            rejected_fea=stats["rejected_fea"],
            blocked_correctly=stats["blocked_correctly"],
            blocked_wrongly=stats["blocked_wrongly"],
            missed=stats["missed"],
            reject_precision=stats["reject_precision"],
            recall_of_failures=stats["recall_of_failures"],
            net_fea_saved=stats["net_fea_saved"],
            valid_case_rate_prescreened=stats["valid_case_rate_prescreened"],
            valid_case_rate_prescreened_skew=stats_skew["valid_case_rate_prescreened"],
        ),
        rows=rows,
    )


def funnel(index: list) -> dict:
    """分阶段漏斗，**按判据族分开**：几何 → 磁路 → FEA → 判据 PASS。

    磁路闸门（E22 解析预筛）只对**磁路族**有意义；转矩族的磁路阶段不适用，
    磁路计数等于几何计数。否则两个族混在一起会得到非单调的假漏斗。
    """
    cases = [r for r in index
             if r["kind"] == _KIND_FEA and r.get("has_geometry")]
    out = {}
    for fam in ("magnetic", "torque", "other"):
        sub = [r for r in cases if r.get("criteria_family") == fam]
        if not sub:
            continue
        geom_ok = mag_ok = fea_pass = 0
        for r in sub:
            g = r["geometry"]
            ps = replay_prescreen(g)
            if g["pm_t"] is not None and 0.30 <= g["pm_t"] <= 2.50 \
                    and g["pole_arc"] is not None \
                    and 0.50 <= g["pole_arc"] <= 0.95:
                geom_ok += 1
            # 磁路闸门只对磁路族适用；转矩族此阶段不适用（记为放行）
            if fam != "magnetic" or ps["feasible"]:
                mag_ok += 1
            if r["verdict"] == "PASS":
                fea_pass += 1
        out[fam] = dict(
            n_fea_cases=len(sub),
            geometrically_admissible=geom_ok,
            magnetically_admissible=mag_ok,
            fea_verdict_pass=fea_pass,
            stage_drop_geometry=len(sub) - geom_ok,
            stage_drop_magnetic=geom_ok - mag_ok,
            stage_drop_fea=mag_ok - fea_pass,
            magnetic_gate_applicable=(fam == "magnetic"),
        )
    out["n_fea_cases"] = len(cases)
    return out


# ─────────────────────────────────────────────────────────────────────
#  3) 自动校准集（含 E27 —— E26 回测集里没有它们）
# ─────────────────────────────────────────────────────────────────────
def auto_calibration(index: list) -> dict:
    """从语料自动挑出可回测的 401 点证据，量化内核误差带。

    与 `kernel_backtest.py` 的区别：不是手写 6+3 个文件名，而是**按结构自动挑**，
    因此 E27 新增的两组证据会自动进入校准集（E26 的回测集里没有它们）。
    """
    no_load, load = [], []
    for r in index:
        if r["kind"] != _KIND_FEA or not r.get("has_geometry"):
            continue
        g = r["geometry"]
        m = r["measured"]
        if m["bg_t"] is not None and m["bemf_v"] is not None:
            no_load.append((r, g, m))
        elif m["t_avg_nm"] is not None and m["imax_a"] is not None:
            load.append((r, g, m))

    import motor_kernel as mk
    bg_errs, bemf_errs = [], []
    per_case = []
    for r, g, m in no_load:
        p = mk.predict(mk.Design(g["pm_t"], g["pole_arc"], int(g["cps"]),
                                 g["skew_slot"]), imax=1.0)
        bg_err = (p.bg_t / m["bg_t"] - 1) * 100
        bemf_err = (p.bemf_v / m["bemf_v"] - 1) * 100
        bg_errs.append(abs(bg_err))
        bemf_errs.append(abs(bemf_err))
        per_case.append(dict(path=r["path"], case=r["case"], date=r["date"],
                             bg_err_pct=bg_err, bemf_err_pct=bemf_err))
    tq_errs = []
    for r, g, m in load:
        p = mk.predict(mk.Design(g["pm_t"], g["pole_arc"], int(g["cps"]),
                                 g["skew_slot"]), imax=m["imax_a"])
        err = (p.torque_nm / m["t_avg_nm"] - 1) * 100
        tq_errs.append(abs(err))
        per_case.append(dict(path=r["path"], case=r["case"], date=r["date"],
                             torque_err_pct=err))

    e26 = dict(bg_max_abs_err_pct=0.944, bemf_max_abs_err_pct=1.602,
                torque_max_abs_err_pct=2.247, n_no_load=6, n_load=3)
    return dict(
        n_no_load=len(no_load), n_load=len(load),
        bg_max_abs_err_pct=max(bg_errs) if bg_errs else None,
        bemf_max_abs_err_pct=max(bemf_errs) if bemf_errs else None,
        torque_max_abs_err_pct=max(tq_errs) if tq_errs else None,
        e26_reference=e26,
        delta_vs_e26=dict(
            bg=(max(bg_errs) if bg_errs else None),
            bemf=(max(bemf_errs) if bemf_errs else None),
            torque=(max(tq_errs) if tq_errs else None),
        ),
        per_case=per_case,
        note="自动校准集按 JSON 结构挑出，不手写文件名；"
             "口径与 kernel_backtest.py 一致（误差=预测/真机−1）。"
             "E26 回测集为手写 6 空载 + 3 负载，E27 的 1 空载 + 1 负载不在其中。",
    )


# ─────────────────────────────────────────────────────────────────────
#  4) 信息增益驱动的 FEA 计划（取代几何最远点采样）
# ─────────────────────────────────────────────────────────────────────
def information_gain_plan(index: list, n: int = 3) -> dict:
    """挑下一批最值得送 FEA 的点：按**决策边界信息增益**排序，不按几何最远点。

    判据翻转权重 w(d)：若 d 处的模型偏差被真机证伪（真值落到带外），
    有多少个候选设计的判定会跟着翻转 —— 这就是 d 所代表的「边界体积」。
    期望增益 = w(d) × P(真值落到带外)。
    P(带外) 由校准集残差分布估出（半带宽外仍有残差的概率）。
    """
    import motor_kernel as mk
    import design_spec as ds

    calib = auto_calibration(index)
    residuals = [abs(c["bg_err_pct"]) for c in calib["per_case"]
                 if "bg_err_pct" in c] + \
                [abs(c["bemf_err_pct"]) for c in calib["per_case"]
                 if "bemf_err_pct" in c]
    residuals.sort()
    p_out = 0.0
    for c in calib["per_case"]:
        for key, half in (("bg_err_pct", mk.BG_REL_ERR * 100),
                          ("bemf_err_pct", mk.BEMF_REL_ERR * 100)):
            if key in c and abs(c[key]) > half:
                p_out += 1
    n_obs = max(1, len(residuals))
    p_out = p_out / n_obs

    spec = ds.Spec()
    preds, stats = ds.enumerate_designs(spec)
    if not preds:
        return dict(ok=False, note="无可行候选（检查 Spec 或 --explore）")

    # 已实测设计（来自台账）：用于算「离证据有多远」——模型最不可信的地方
    measured_designs = []
    for r in index:
        if r["kind"] != _KIND_FEA or not r.get("has_geometry"):
            continue
        g = r["geometry"]
        if g["pm_t"] is None or g["pole_arc"] is None:
            continue
        measured_designs.append(mk.Design(g["pm_t"], g["pole_arc"],
                                           int(g["cps"]), g["skew_slot"]))

    # 每个候选的「判定翻转权重」：若该处偏差被证伪，有多少候选的判定会跟着翻
    scored = []
    for p in preds:
        flip = 0
        for q in preds:
            if q is p:
                continue
            if _binding_check(p) == _binding_check(q) and ds._norm_dist(p, q) < 0.25:
                flip += 1
        d_meas = min((_design_dist(p.design, m) for m in measured_designs),
                     default=0.0)
        half_bemf = p.bemf_v * mk.BEMF_REL_ERR
        half_bg = p.bg_t * mk.BG_REL_ERR
        scored.append(dict(pred=p, weight=flip, dist_to_measured=d_meas,
                            band_half_rel=min(half_bemf / p.bemf_v,
                                               half_bg / p.bg_t) if p.bg_t else 0.0))
    # 信息增益 = 决策边界体积 × 离实测证据的距离（模型最不可信处最该测）
    for s in scored:
        s["info_gain"] = s["weight"] * (1.0 + s["dist_to_measured"])

    # 贪心：每轮取「信息增益 × 与已选点的多样性」，避免选出一串几乎相同的点
    picked, remaining = [], list(scored)
    while remaining and len(picked) < n:
        def _key(s):
            div = min((ds._norm_dist(s["pred"], q["pred"]) for q in picked),
                      default=1.0)
            return s["info_gain"] * (1.0 + div)
        nxt = max(remaining, key=_key)
        remaining.remove(nxt)
        picked.append(nxt)

    plan = []
    for s in picked:
        p = s["pred"]
        plan.append(dict(
            design=dict(t_pm=p.design.t_pm, pole_arc=p.design.pole_arc,
                        cps=p.design.cps, skew_slot=p.design.skew_slot),
            binding_check=_binding_check(p),
            decision_boundary_weight=s["weight"],
            dist_to_nearest_measured=s["dist_to_measured"],
            info_gain=s["info_gain"],
            predicted=dict(bg_t=p.bg_t, bemf_v=p.bemf_v, imax_a=p.imax_a,
                           min_margin=p.min_margin, eta=p.eta),
            fea_command=ds._cmd(p),
        ))
    far = ds.fea_plan(preds, n)
    return dict(
        ok=True,
        n_candidates=len(preds),
        n_measured_designs=len(measured_designs),
        p_outside_band=p_out,
        plan=plan,
        farthest_point_baseline=[dict(
            design=dict(t_pm=p.design.t_pm, pole_arc=p.design.pole_arc,
                        cps=p.design.cps, skew_slot=p.design.skew_slot),
            min_margin=p.min_margin) for p in far],
        differs_from_farthest=any(
            abs(plan[i]["design"]["pole_arc"]
                - far[i].design.pole_arc) > 1e-9
            or abs(plan[i]["design"]["t_pm"] - far[i].design.t_pm) > 1e-9
            for i in range(min(len(plan), len(far)))),
        note="信息增益 = 决策边界权重 × (1 + 离最近实测设计的归一距离)；"
             "权重=同绑定约束且归一距离<0.25 的候选数；"
             "实测设计来自台账里已跑过的 FEA case。贪心选取时再乘多样性因子，"
             "避免选出一串几乎相同的点。对照组是 E26 的几何最远点采样。",
    )


def _design_dist(a, b) -> float:
    """两个设计向量的归一距离（与 design_spec._norm_dist 同一口径）。"""
    dt = (a.t_pm - b.t_pm) / 0.31
    da = (a.pole_arc - b.pole_arc) / 0.16
    dc = (a.cps - b.cps) / 2.0
    ds = (a.skew_slot - b.skew_slot) / 0.75
    return math.sqrt(dt * dt + da * da + dc * dc + ds * ds)


def _binding_check(p) -> str:
    """该候选的绑定约束（裕度最小的检查项）。"""
    worst = None
    for c in p.checks:
        if worst is None or c["margin"] < worst["margin"]:
            worst = c
    return worst["name"] if worst else "?"


# ─────────────────────────────────────────────────────────────────────
#  报告
# ─────────────────────────────────────────────────────────────────────
def build_report() -> dict:
    index = build_index()
    rate = valid_case_rate(index)
    fn = funnel(index)
    calib = auto_calibration(index)
    kinds = {}
    for r in index:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    fingerprints = {}
    for r in index:
        if r["kind"] == _KIND_FEA and r.get("fingerprint"):
            fingerprints.setdefault(r["fingerprint"], []).append(r)
    # 同一设计有两条以上证据时，要分清两种**完全不同**的现象：
    #   (a) 跨判据族并存 = 同一设计的空载 + 负载两族证据（正常，不是新旧混放）
    #   (b) 同族内纪元不同 = 同一设计的新旧槽型并存（真问题，取代关系待裁定）
    cross_family, supersession = [], []
    for fp, members in fingerprints.items():
        if len(members) < 2:
            continue
        by_family = {}
        for m in members:
            by_family.setdefault(m.get("criteria_family", "unknown"), []).append(m)
        entry = dict(fingerprint=fp,
                     design=dict(pm_t=members[0]["geometry"]["pm_t"],
                                 pole_arc=members[0]["geometry"]["pole_arc"],
                                 cps=members[0]["geometry"]["cps"],
                                 skew_slot=members[0]["geometry"]["skew_slot"]),
                     paths=[m["path"] for m in members],
                     cases=[m["case"] for m in members],
                     epochs=sorted({m["geometry"]["geometry_epoch"] for m in members}),
                     families=sorted(by_family))
        if len(by_family) > 1:
            entry["kind"] = "cross_family_same_design"
            cross_family.append(entry)
        else:
            fam = list(by_family)[0]
            entry["family"] = fam
            if len(entry["epochs"]) > 1:
                entry["kind"] = "same_family_mixed_geometry_epoch"
                entry["needs_supersession_ruling"] = True
                supersession.append(entry)
            else:
                entry["kind"] = "same_family_same_epoch"
    dupes = dict(cross_family=cross_family, supersession_candidates=supersession)

    conf = rate["prescreen_confusion"]
    checks = [
        dict(name="语料全部可读", value=sum(1 for r in index if r.get("readable")),
             limit=len(index),
             status="PASS" if all(r.get("readable") for r in index) else "FAIL"),
        dict(name="FEA case 可抽几何", value=rate["n_fea_cases"], limit=1,
             status="PASS" if rate["n_fea_cases"] > 0 else "FAIL"),
        dict(name="有效 case 率有定义（分母>0）",
             value=rate["valid_case_rate_all"], limit=">0",
             status="PASS" if rate["valid_case_rate_all"] is not None else "FAIL"),
        dict(name="预筛混淆矩阵自洽",
             value=sum(conf["current"].values()), limit=rate["n_magnetic_family"],
             status="PASS" if sum(conf["current"].values()) == rate["n_magnetic_family"]
             else "FAIL"),
        dict(name="自动校准集含 E27 证据",
             value=sum(1 for c in calib["per_case"] if "e27" in c["path"]),
             limit=1,
             status="PASS" if any("e27" in c["path"] for c in calib["per_case"])
             else "FAIL"),
    ]
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    return dict(
        case="E28_evidence_ledger",
        date=date.today().isoformat(),
        stage="证据台账 + §0 有效 case 率首测 + 预筛-真机一致性审计（纯解析零 AEDT）",
        rate_definition=RATE_DEFINITION,
        corpus=dict(n_json=len(index), by_kind=kinds,
                    n_fea_case=rate["n_fea_cases"],
                    n_fea_without_geometry=rate["n_fea_without_geometry"],
                    n_duplicate_designs=len(cross_family) + len(supersession),
                    n_cross_family_same_design=len(cross_family),
                    n_supersession_candidates=len(supersession),
                    duplicates=dupes),
        valid_case_rate=dict(
            all=rate["valid_case_rate_all"],
            determinate=rate["valid_case_rate_determinate"],
            n_fea_cases=rate["n_fea_cases"],
            current_epoch=rate["valid_case_rate_current_epoch"],
            n_current_epoch=rate["n_current_epoch"],
            magnetic_family_rate=rate["magnetic_family_rate"],
            torque_family_rate=rate["torque_family_rate"],
            n_magnetic_family=rate["n_magnetic_family"],
            n_torque_family=rate["n_torque_family"],
            n_other_family=rate["n_other_family"],
            n_fea_without_geometry=rate["n_fea_without_geometry"],
            prescreened=conf["valid_case_rate_prescreened"],
            prescreened_skew_aware=conf["valid_case_rate_prescreened_skew"],
            n_verdict_pass=rate["n_verdict_pass"],
            n_verdict_fail=rate["n_verdict_fail"],
            n_verdict_unknown=rate["n_verdict_unknown"],
        ),
        prescreen_audit=dict(
            confusion_current=conf["current"],
            confusion_skew_aware=conf["skew_aware"],
            blocked_correctly=conf["blocked_correctly"],
            blocked_wrongly=conf["blocked_wrongly"],
            missed=conf["missed"],
            reject_precision=conf["reject_precision"],
            recall_of_failures=conf["recall_of_failures"],
            net_fea_saved=conf["net_fea_saved"],
            allowed_fea=conf["allowed_fea"],
        ),
        funnel=fn,
        auto_calibration=calib,
        rows=rate["rows"],
        checks=checks,
        verdict=verdict,
        note="只读既有证据 JSON，未跑 AEDT、未改任何既有 JSON、未改判据、"
             "未动冻结资产。预筛重放按 E22 现行口径；斜槽修正版仅作对照提案，"
             "是否改 E22 本体由 E24 裁定。",
    )


def print_report(rep: dict) -> None:
    c = rep["corpus"]
    print("语料 %d 个 JSON：%s" % (c["n_json"], c["by_kind"]))
    print("FEA case %d 个（几何可抽）" % c["n_fea_case"])
    print("  同设计多证据组 %d：跨族(空载+负载) %d，同族纪元不同 %d（取代关系待裁定）" %
          (c["n_duplicate_designs"], c["n_cross_family_same_design"],
           c["n_supersession_candidates"]))
    v = rep["valid_case_rate"]
    print("\n§0 有效 case 率（首次量化）")
    print("  全部 FEA case      : %s  (%d PASS / %d 判据可定，共 %d 个 case)" % (
        _pct(v["all"]), v["n_verdict_pass"],
        v["n_verdict_pass"] + v["n_verdict_fail"], v["n_fea_cases"]))
    print("  ├ 磁路族(空载)     : %s  (%d 个 case)" % (
        _pct(v["magnetic_family_rate"]), v["n_magnetic_family"]))
    print("  └ 转矩族(负载)     : %s  (%d 个 case)" % (
        _pct(v["torque_family_rate"]), v["n_torque_family"]))
    print("  预筛后（E22 现行，磁路族）: %s" % _pct(v["prescreened"]))
    print("  预筛后（斜槽修正对照）    : %s" % _pct(v["prescreened_skew_aware"]))
    a = rep["prescreen_audit"]
    print("\n预筛-真机一致性（仅磁路族，n=%d）" % v["n_magnetic_family"])
    print("  拦截正确(FAIL 且被拦) = %d" % a["blocked_correctly"])
    print("  误拒  (PASS 却被拦) = %d" % a["blocked_wrongly"])
    print("  漏检  (FAIL 却放行) = %d" % a["missed"])
    print("  放行 FEA 数 = %d，净省 FEA = %+d" % (a["allowed_fea"],
                                               a["net_fea_saved"]))
    f = rep["funnel"]
    print("\n漏斗（按判据族）")
    for fam in ("magnetic", "torque"):
        if fam not in f:
            continue
        row = f[fam]
        print("  %-9s 几何 %d → 磁路 %d → FEA PASS %d（共 %d）" %
              (fam, row["geometrically_admissible"], row["magnetically_admissible"],
               row["fea_verdict_pass"], row["n_fea_cases"]))
    cal = rep["auto_calibration"]
    print("\n自动校准集：%d 空载 + %d 负载" % (cal["n_no_load"], cal["n_load"]))
    print("  Bg max %.3f%% / BEMF max %.3f%% / T max %.3f%%（E26 参考：0.944/1.602/2.247）" %
          (cal["bg_max_abs_err_pct"] or -1, cal["bemf_max_abs_err_pct"] or -1,
           cal["torque_max_abs_err_pct"] or -1))
    print("\n判据：")
    for ch in rep["checks"]:
        print("  [%s] %-28s 实测=%s 限值=%s" %
              (ch["status"], ch["name"], ch["value"], ch["limit"]))
    print("verdict = %s" % rep["verdict"])


def _pct(x):
    return "n/a" if x is None else "%.1f%%" % (x * 100)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E28 证据台账 + 有效 case 率首测")
    ap.add_argument("--show", action="store_true", help="打印台账摘要")
    ap.add_argument("--run", action="store_true", help="写证据 JSON + 索引 JSON")
    ap.add_argument("--plan", type=int, default=0,
                    help="信息增益驱动的 FEA 计划点数")
    args = ap.parse_args(argv)

    rep = build_report()
    print_report(rep)
    if args.plan:
        plan = information_gain_plan(build_index(), args.plan)
        print("\n信息增益 FEA 计划：")
        for i, row in enumerate(plan.get("plan", []), 1):
            d = row["design"]
            print("  %d. t=%.2f arc=%.2f cps=%d skew=%.2f  边界权重=%d  %s" %
                  (i, d["t_pm"], d["pole_arc"], d["cps"], d["skew_slot"],
                   row["decision_boundary_weight"], row["binding_check"]))
            print("     " + row["fea_command"])
        print("  与 E26 最远点采样是否不同: %s" % plan.get("differs_from_farthest"))
    if args.run:
        os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
        index = build_index()
        rep["fea_plan_information_gain"] = information_gain_plan(index, 3)
        with open(REPORT_PATH, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
        with open(INDEX_PATH, "w", encoding="utf-8") as fh:
            json.dump(dict(case="E28_evidence_index", date=date.today().isoformat(),
                           n=len(index), records=index),
                      fh, ensure_ascii=False, indent=2)
        print("\n证据: %s" % REPORT_PATH)
        print("索引: %s" % INDEX_PATH)
    return 0 if rep["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
