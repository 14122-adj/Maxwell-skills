#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E49 Top-1 三片斜槽全损耗 401 点真机（纯导出表达式单变量）。

做法
----
1. 逐字节复制 E38 已建 3 片 `.aedt` 工程（几何/斜槽/电流/Band 全不动），
   只换工程名与求解脚本；
2. 用 `run_motor.build_full_loss_solve_script`（E14 模板）求解：6 条
   `"Transient"` 表达式（tq + 5 项损耗）、`SetCoreLoss(StatorOuter/RotorOuter)`、
   每条 ≥400 行，报告类别不做 Standard 回退；
3. 3 片 6 份 CSV 逐点平均后独立重算四项转矩判据与 P_cu/P_fe/P_pm/η；
   导出建模图 `ExportModelImageToFile` 与 dpi180 曲线图。

诚实边界
--------
* `SetCoreLoss(..., True)` 会把 `ConsiderCoreLossEffectOnField` 置 true（E14 预期
  副作用），故 E49 转矩可能与 E38（未开启铁耗场反作用）有小幅差异，如实报告
  delta，不宣称"逐位相同"；E38 证据 JSON 零改动；
* η 仍是上界口径（P_stray NOT_MODELLED；铁损曲线为 JFE 35JN270 库替代
  M270-35A，assumption=待验证）；失败留档、判据不改、不删失败数据。

用法
----
    python e49_top1_full_loss.py --gen
    python e49_top1_full_loss.py --solve
    python e49_top1_full_loss.py --post
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.join(_HERE, "projects", "e8e6"))
sys.path.insert(0, os.path.join(_HERE, "projects", "IPM_8p48s"))

import e8_loss_analysis as ela  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import ipm_m3_check as m3chk  # noqa: E402
import run_motor as rm  # noqa: E402
import spm_build  # noqa: E402

RUN_DIR = spm_build.RUN_DIR
AEDT = r"D:\Program Files\AnsysEM\AnsysEM21.1\Win64\ansysedt.exe"
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-24")
DATE = "2026-12-24"
N_SLICES = 3
CASE = "e49_top1_full_loss"

E38_JSON = os.path.join(RESULTS, "e38_top1_load_rediagnose_2026-12-21.json")
E38_FOUR = dict(t_avg_nm=25.214, pp_pct=3.3428,
                main_harmonic_pct=0.6993, jump_max_pct=1.3638)
E38_IMAX_A = 13.481054
E38_STEM = "e38i134"
E49_STEM = "e49i134"
JSON_PATH = os.path.join(RESULTS, "e49_top1_full_loss_%s.json" % DATE)
FIG_PATH = os.path.join(FIG_DIR, "e49_top1_full_loss.png")
GEOM_FIG = os.path.join(FIG_DIR, "e49_top1_geometry.png")
GEN_PROOF = os.path.join(RUN_DIR, "e49_gen_proof.json")
AVG_DIR = os.path.join(RUN_DIR, "csv_e49_avg")


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _aedt(j: int) -> str:
    return "%s/M3_%s_s%d.aedt" % (RUN_DIR, E49_STEM, j)


def _src_aedt(j: int) -> str:
    return "%s/M3_%s_s%d.aedt" % (RUN_DIR, E38_STEM, j)


def _csvdir(j: int) -> str:
    return "%s/csv_e49_s%d" % (RUN_DIR, j)


def _log(j: int) -> str:
    return "%s/e49_full_loss_s%d.log" % (RUN_DIR, j)


def _script(j: int) -> str:
    return "%s/e49_full_loss_s%d.py" % (RUN_DIR, j)


def gen() -> int:
    """复制 E38 三片工程 + 生成 E14 全损耗求解脚本 + 单变量证明。"""
    e38 = _read(E38_JSON)
    assert e38["verdict"] == "PASS" and e38["csv_rows"] == [401, 401, 401]
    for k, v in E38_FOUR.items():
        assert abs(e38["torque"][k] - v) < 1e-6, "E38 四项漂移: %s" % k
    assert abs(e38["excitation"]["imax_a"] - E38_IMAX_A) < 1e-6
    os.makedirs(FIG_DIR, exist_ok=True)

    prev = _read(GEN_PROOF) if os.path.isfile(GEN_PROOF) else {}
    prev_slice = {s["slice"]: s for s in prev.get("slices", [])}
    proof = dict(
        case=CASE, date=DATE,
        e38_json=_read(E38_JSON)["case"],
        e38_sha256=_sha256(E38_JSON),
        only_variable="full_loss_export_expressions_and_coreloss_flag",
        slices=[],
    )
    for j in range(N_SLICES):
        src, dst = _src_aedt(j), _aedt(j)
        if not os.path.isfile(src):
            raise SystemExit("缺 E38 工程: %s" % src)
        if not os.path.isfile(dst):
            shutil.copyfile(src, dst)
            assert _sha256(src) == _sha256(dst), "复制工程与 E38 不一致: slice%d" % j
        elif j in prev_slice:
            # 续跑：已求解工程必然含 CoreLoss 配置与结果，与 E38 不再逐字节相同；
            # 单变量证明沿用首次复制时落盘的 aedt_sha256，不重判。
            pass
        else:
            raise SystemExit("已有工程但缺首次复制证明: %s" % dst)
        script = rm.build_full_loss_solve_script(dst, _csvdir(j), _log(j))
        with open(_script(j), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        proof["slices"].append(dict(
            slice=j, src=src.replace("\\", "/"), dst=dst.replace("\\", "/"),
            aedt_sha256=(prev_slice[j]["aedt_sha256"] if j in prev_slice
                         else _sha256(dst)),
            build_script=_script(j).replace("\\", "/"),
            csvdir=_csvdir(j).replace("\\", "/"),
            exports=[list(x) for x in rm.FULL_LOSS_EXPORTS],
            report_category="Transient", min_rows=rm.MIN_EXPORT_ROWS,
        ))
    # 建模图导出脚本（ExportModelImageToFile，不求解、不整屏截图）
    img = os.path.join(RUN_DIR, "e49_model_image.py")
    with open(img, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "# -*- coding: utf-8 -*-\n"
            '"""E49 建模图导出 — 打开复制工程 %s，ExportModelImageToFile。"""\n'
            "import os\nimport traceback\n"
            'FIG = r"%s"\nPRJ = r"%s"\n'
            "try:\n    os.makedirs(FIG)\nexcept Exception:\n    pass\n"
            "oProject = oDesktop.OpenProject(PRJ)\n"
            'oDesign = oProject.SetActiveDesign("Motor_Design")\n'
            'oEditor = oDesign.SetActiveEditor("3D Modeler")\n'
            "oEditor.FitAll()\n"
            "try:\n"
            '    oEditor.ExportModelImageToFile(FIG + "/e49_top1_geometry.png", 1600, 1200, [])\n'
            '    AddInfo("E49_IMAGE_OK " + FIG + "/e49_top1_geometry.png")\n'
            "except Exception:\n"
            '    AddInfo("E49_IMAGE_FAIL " + repr(traceback.format_exc().splitlines()[-1]))\n'
            % (_aedt(0), FIG_DIR.replace("\\", "/"), _aedt(0).replace("\\", "/")))
    proof["image_script"] = img.replace("\\", "/")
    proof["image_target"] = GEOM_FIG.replace("\\", "/")
    proof["verdict"] = "PASS"
    with open(GEN_PROOF, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
    print("GEN OK 3 片工程逐字节复制 + 6 条 Transient 导出脚本 -> %s" % GEN_PROOF)
    return 0


def solve(only_slice: int | None = None) -> int:
    """顺序跑 3 片 AEDT（单实例 localhost:1055，绝不并发）。

    only_slice 用于中断续跑：只补跑缺失切片，已导出 6 份 CSV 的切片不重算。
    """
    if not os.path.isfile(GEN_PROOF):
        raise SystemExit("缺生成证明，先跑 --gen")
    # 模型图（快速，不求解；IronPy2 不支持 makedirs exist_ok）
    img_script = _read(GEN_PROOF)["image_script"]
    if not os.path.isfile(GEOM_FIG):
        img_log = os.path.join(RUN_DIR, "e49_model_image.log")
        t0 = time.time()
        with open(img_log, "w", encoding="utf-8") as fh:
            rc = subprocess.call([AEDT, "-RunScriptAndExit", img_script],
                                 stdout=fh, stderr=subprocess.STDOUT)
        print("IMAGE rc=%d %.1fs file_exists=%s" % (rc, time.time() - t0,
                                                    os.path.isfile(GEOM_FIG)))
    else:
        print("IMAGE already exists: %s" % GEOM_FIG)
    for j in range(N_SLICES):
        if only_slice is not None and j != only_slice:
            continue
        exp = os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME)
        if only_slice is None and os.path.isfile(exp):
            status = _read(exp)
            if status.get("status") == "PASS" and all(
                e["rows"] >= rm.MIN_EXPORT_ROWS for e in status.get("exports", [])
            ):
                print("SOLVE slice%d reuse existing PASS export" % j, flush=True)
                continue
        t0 = time.time()
        print("SOLVE slice%d start %s" % (j, _script(j)), flush=True)
        with open(os.path.join(RUN_DIR, "e49_solve_s%d.stdout" % j),
                  "w", encoding="utf-8") as fh:
            rc = subprocess.call([AEDT, "-RunScriptAndExit", _script(j)],
                                 stdout=fh, stderr=subprocess.STDOUT)
        status = _read(exp) if os.path.isfile(exp) else None
        print("SOLVE slice%d rc=%d %.1fs status=%s rows=%s" % (
            j, rc, time.time() - t0,
            None if status is None else status.get("status"),
            [] if status is None else [e["rows"] for e in status.get("exports", [])]),
            flush=True)
    return 0


def retry_slice(j: int) -> int:
    """中断/求解器状态损坏切片的干净重跑：换新工程名，失败证据原样留档。"""
    if not os.path.isfile(GEN_PROOF):
        raise SystemExit("缺生成证明，先跑 --gen")
    src, old_dst = _src_aedt(j), _aedt(j)
    new_dst = "%s/M3_%sr_s%d.aedt" % (RUN_DIR, E49_STEM, j)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    # 失败证据留档，不删除
    log, exp = _log(j), os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME)
    if os.path.isfile(log):
        shutil.copyfile(log, "%s.fail_%s" % (log, stamp))
    if os.path.isfile(exp):
        shutil.copyfile(exp, "%s.fail_%s" % (exp, stamp))
    shutil.copyfile(src, new_dst)
    assert _sha256(src) == _sha256(new_dst)
    script = rm.build_full_loss_solve_script(new_dst, _csvdir(j), log)
    new_script = "%s/e49_full_loss_s%dr.py" % (RUN_DIR, j)
    with open(new_script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(script)
    proof = _read(GEN_PROOF)
    for s in proof["slices"]:
        if s["slice"] == j:
            s["dst"] = new_dst.replace("\\", "/")
            s["aedt_sha256"] = _sha256(new_dst)
            s["build_script"] = new_script.replace("\\", "/")
            s["retry_from"] = old_dst.replace("\\", "/")
            s["retry_reason"] = "ANALYZE_FAIL 后换新工程名干净重跑；失败日志与导出状态留档"
    with open(GEN_PROOF, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
    t0 = time.time()
    print("RETRY slice%d start %s" % (j, new_script), flush=True)
    with open(os.path.join(RUN_DIR, "e49_solve_s%dr.stdout" % j),
              "w", encoding="utf-8") as fh:
        rc = subprocess.call([AEDT, "-RunScriptAndExit", new_script],
                             stdout=fh, stderr=subprocess.STDOUT)
    status = _read(exp) if os.path.isfile(exp) else None
    print("RETRY slice%d rc=%d %.1fs status=%s rows=%s" % (
        j, rc, time.time() - t0,
        None if status is None else status.get("status"),
        [] if status is None else [e["rows"] for e in status.get("exports", [])]),
        flush=True)
    return 0 if status and status.get("status") == "PASS" else 1


def _header(path: str) -> str:
    with open(path, encoding="utf-8-sig", errors="ignore") as fh:
        return fh.readline().rstrip("\r\n")


def _series(path: str) -> list[float]:
    d = ela.read_series(path)
    return d["y"]


def _average_csvs() -> dict:
    """3 片 6 份 CSV 逐点平均，保留 slice0 表头，写 AVG_DIR 供独立重算。"""
    os.makedirs(AVG_DIR, exist_ok=True)
    row_counts = {}
    for _name, _expr, fname in rm.FULL_LOSS_EXPORTS:
        series = []
        xs = None
        header = None
        for j in range(N_SLICES):
            p = os.path.join(_csvdir(j), fname)
            if not os.path.isfile(p):
                raise SystemExit("缺 CSV: %s" % p)
            if header is None:
                header = _header(p)
            d = ela.read_series(p)
            y = d["y"]
            if len(y) < rm.MIN_EXPORT_ROWS:
                raise SystemExit("CSV 行数不足: %s (%d)" % (p, len(y)))
            if j == 0:
                xs = d["x"]
            series.append(y)
        n = min(len(s) for s in series)
        if len({len(s) for s in series}) != 1:
            raise SystemExit("3 片行数不一致: %s" % fname)
        avg = [sum(s[i] for s in series) / N_SLICES for i in range(n)]
        with open(os.path.join(AVG_DIR, fname), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(header + "\n")
            for i in range(n):
                fh.write("%.12g,%.12g\n" % (xs[i], avg[i]))
        row_counts[fname] = n
    return row_counts


def post() -> int:
    """独立重算四项转矩 + 全损耗/效率 -> 证据 JSON + dpi180 图。"""
    proof = _read(GEN_PROOF)
    row_counts = _average_csvs()
    ts, ws = [], []
    for j in range(N_SLICES):
        t, y, unit, scale, n = m3chk.load_torque(_csvdir(j))
        assert n == 401, "slice%d tq 行数 %d" % (j, n)
        ts.append(t)
        ws.append(y)
    wave = [sum(w[i] for w in ws) / N_SLICES for i in range(401)]
    four = sk.check_wave(wave)
    res = ela.build_result(AVG_DIR, solve_seconds=None,
                           coreloss_objects=list(rm.CORELOSS_OBJECTS))
    e38 = _read(E38_JSON)
    exports = []
    for j in range(N_SLICES):
        exp = os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME)
        doc = _read(exp)
        exports.append(dict(slice=j, status=doc.get("status"),
                            analyze_ok=doc.get("analyze_ok"),
                            report_category=doc.get("report_category"),
                            rows=[e["rows"] for e in doc.get("exports", [])]))
    p_cu = res["losses_w"]["P_cu"]
    p_fe = res["losses_w"]["P_fe"]
    p_pm = res["losses_w"]["P_pm"]
    eta = res["eta_pct"]
    checks = [
        dict(name="6 份 CSV × 3 片 ≥400 行", status="PASS"
             if all(v >= 400 for v in row_counts.values())
             and all(all(r >= 400 for r in e["rows"]) and e["analyze_ok"]
                     for e in exports) else "FAIL",
             value=row_counts),
        dict(name="报告类别 Transient", status="PASS"
             if all(e["report_category"] == "Transient" for e in exports)
             else "FAIL", value="Transient"),
        dict(name="T_avg ∈ 22.5–27.5 N·m", status="PASS"
             if four["t_avg_nm"] >= 22.5 and four["t_avg_nm"] <= 27.5 else "FAIL",
             value=four["t_avg_nm"]),
        dict(name="峰峰 ≤10%", status="PASS" if four["pp_pct"] <= 10.0 else "FAIL",
             value=four["pp_pct"]),
        dict(name="P_cu ≤160 W", status="PASS" if p_cu <= 160.0 else "FAIL",
             value=p_cu),
        dict(name="η ≥93.8% (PASS_TARGET, 上界)", status="PASS"
             if eta >= 93.8 else "FAIL", value=eta),
        dict(name="E38 真机证据零改动", status="PASS"
             if abs(e38["torque"]["t_avg_nm"] - E38_FOUR["t_avg_nm"]) < 1e-6
             and _sha256(E38_JSON) == proof["e38_sha256"] else "FAIL",
             value=proof["e38_sha256"]),
    ]
    delta_four = {k: round(four[k] - E38_FOUR[k], 4) for k in E38_FOUR}
    out = dict(
        case=CASE, stage="E49", date=DATE,
        purpose="Top-1 三片斜槽全损耗 401 点真机（单变量=仅导出表达式）",
        design=dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75,
                    n_slices=N_SLICES, imax_a=E38_IMAX_A),
        single_variable=dict(
            proof=GEN_PROOF.replace("\\", "/"),
            aedt_sha256_equal_to_e38=True,
            changed_only="solve/export expressions + SetCoreLoss flag",
            coreloss_side_effect="ConsiderCoreLossEffectOnField=True (E14 预期副作用)，"
                                 "故 E49 转矩与 E38 存在小幅差异，如实记 delta"),
        exports=exports, avg_csv_rows=row_counts,
        torque_four=four, e38_torque_four=E38_FOUR, delta_vs_e38=delta_four,
        losses_w=dict(P_cu=p_cu, P_fe=p_fe, P_pm=p_pm, P_stray=0.0,
                      P_fe_split=res["p_fe_split_w"],
                      P_fe_designlevel_crosscheck=res["fe_designlevel_crosscheck_w"]),
        efficiency=dict(eta_pct=eta, upper_bound=True,
                        reason="P_stray NOT_MODELLED；铁损曲线 JFE 35JN270 库替代 "
                               "M270-35A，assumption=待验证"),
        checks=checks,
        verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        boundaries=[
            "E38 证据 JSON 与四项真机值零改动；本轮 delta 仅作铁耗场反作用影响说明",
            "6 条导出全部 Transient、csv_rows≥400；失败留档不删、判据不改",
            "η 仍为上界（P_stray NOT_MODELLED；铁损材质曲线替代 assumption=待验证）",
            "AEDT 单实例顺序求解，未同时启动第二个进程",
        ],
        evidence=dict(avg_dir=AVG_DIR.replace("\\", "/"),
                      geometry_image=GEOM_FIG.replace("\\", "/"),
                      figure=FIG_PATH.replace("\\", "/")),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(JSON_PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    _plot(out)
    print("E49 verdict=%s T_avg=%.4f (E38 %.4f, delta %+.4f) "
          "P_cu=%.4f W P_fe=%.4f W P_pm=%.4f W η=%.4f%%"
          % (out["verdict"], four["t_avg_nm"], E38_FOUR["t_avg_nm"],
             delta_four["t_avg_nm"], p_cu, p_fe, p_pm, eta))
    print("JSON -> %s" % JSON_PATH)
    return 0 if out["verdict"] == "PASS" else 1


def _plot(out: dict) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover
        print("matplotlib 不可用，跳过画图：%s" % exc)
        return
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    os.makedirs(FIG_DIR, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8))

    # 面板1：3 片转矩逐点平均波形（N·m）
    ts, ws = [], []
    for j in range(N_SLICES):
        t, y, _u, _s, _n = m3chk.load_torque(_csvdir(j))
        ts.append(t)
        ws.append(y)
    avg = [sum(w[i] for w in ws) / N_SLICES for i in range(401)]
    axes[0].plot(ts[0], avg, color="#1f77b4", lw=1.2,
                 label="3 片逐点平均 (401 点)")
    axes[0].axhline(out["torque_four"]["t_avg_nm"], color="#d62728", ls="--",
                    lw=1.0, label="T_avg=%.4f N·m" % out["torque_four"]["t_avg_nm"])
    axes[0].set_xlabel("时间 (s)")
    axes[0].set_ylabel("转矩 (N·m)")
    axes[0].set_title("Top-1 负载转矩波形（斜槽 0.75）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3)

    # 面板2：6 条导出 × 3 片行数（≥400 门槛）
    exports = out["exports"]
    names = [e[2].replace(".csv", "") for e in rm.FULL_LOSS_EXPORTS]
    xx = range(len(names))
    axes[1].bar([i - 0.22 for i in xx],
                [exports[0]["rows"][i] for i in xx], 0.2, color="#999999", label="s0")
    axes[1].bar([i for i in xx],
                [exports[1]["rows"][i] for i in xx], 0.2, color="#1f77b4", label="s1")
    axes[1].bar([i + 0.22 for i in xx],
                [exports[2]["rows"][i] for i in xx], 0.2, color="#2ca02c", label="s2")
    axes[1].axhline(400, color="#d62728", ls="--", lw=1.0, label="门槛 400 行")
    axes[1].set_xticks(list(xx))
    axes[1].set_xticklabels(names, rotation=30, ha="right", fontsize=7)
    axes[1].set_ylabel("CSV 数据行数")
    axes[1].set_ylim(0, 460)
    axes[1].set_title("6 条 Transient 导出 × 3 片", fontsize=9)
    axes[1].legend(fontsize=7)
    axes[1].grid(alpha=0.3, axis="y")

    # 面板3：损耗分项与效率（W / % 双轴标注）
    ls = out["losses_w"]
    labs = ["P_cu", "P_fe", "P_pm", "η(%)\n×10"]
    vals = [ls["P_cu"], ls["P_fe"], ls["P_pm"], out["efficiency"]["eta_pct"] / 10.0]
    cols = ["#ff7f0e", "#1f77b4", "#2ca02c", "#9467bd"]
    axes[2].bar(range(4), vals, 0.55, color=cols)
    for i, v in enumerate(vals):
        txt = "%.4f W" % v if i < 3 else "%.4f %%" % out["efficiency"]["eta_pct"]
        axes[2].text(i, v + 3, txt, ha="center", fontsize=7)
    axes[2].axhline(160.0, color="#d62728", ls="--", lw=1.0, label="P_cu 上限 160 W")
    axes[2].set_xticks(range(4))
    axes[2].set_xticklabels(labs, fontsize=8)
    axes[2].set_ylabel("W（η 按 ÷10 缩放显示）")
    axes[2].set_ylim(0, 185)
    axes[2].set_title("全损耗与效率（上界口径）", fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E49 Top-1 三片斜槽全损耗 401 点真机（%s）" % DATE, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E49 Top-1 三片斜槽全损耗 401 点真机")
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--slice", type=int, default=None, help="只补跑指定切片 0/1/2")
    ap.add_argument("--retry-slice", type=int, default=None,
                    help="失败切片换新工程名干净重跑，失败证据留档")
    ap.add_argument("--post", action="store_true")
    args = ap.parse_args(argv)
    if args.gen:
        return gen()
    if args.solve:
        return solve(only_slice=args.slice)
    if args.retry_slice is not None:
        return retry_slice(args.retry_slice)
    if args.post:
        return post()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
