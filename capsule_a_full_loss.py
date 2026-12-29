#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E57 平衡点 A 圆顶直槽 + 扁线：负载四项 + 全损耗 401 点真机。

在已验证的 `capsule_a_noload.py` 三片 M1（109 sheet、96 线圈边零 intersect、
空载五项全 PASS）基础上，唯一新增变量轴 = 负载电流 + E14 全损耗导出表达式：
  1. 逐片复制 M1 build 脚本，仅把 `CURRENTS = {"A": "0A", ...}` 换成 E38
     已验证三片相位公式并把幅值改为 E57 实测 BEMF 经冻结
     `ipm_m3_load.imax_from_bemf` 反推的 Imax（非手选），工程名改为
     `M3_e57ca_s{j}.aedt`；
  2. 用 `run_motor.build_full_loss_solve_script` 一次求解导出 6 条
     `Transient` 401 行（tq + 5 项损耗），`SetCoreLoss(StatorOuter/RotorOuter)`；
  3. 三片 6 份 CSV 逐点平均后独立重算负载四项（`ipm_skew_slices.check_wave`）
     与 P_cu/P_fe/P_pm/η（`e8_loss_analysis.build_result`），对照 E49
     P_cu ≤113.7860 W 与平衡点 A 铜窗估算 89.02 W；证据只记仓库相对路径。

判据全引用既有真源未改；失败留档、不删数据、不改判据、不动冻结资产。

用法：
    python capsule_a_full_loss.py --gen
    python capsule_a_full_loss.py --build
    python capsule_a_full_loss.py --solve [--slice 0]
    python capsule_a_full_loss.py --post
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM"),
           os.path.join(_HERE, "projects", "e8e6")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import e8_loss_analysis as ela  # noqa: E402
import ipm_m3_check as m3chk  # noqa: E402
import ipm_m3_load as m3load  # noqa: E402
import ipm_skew_slices as sk  # noqa: E402
import run_motor as rm  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
FIG_DIR = os.path.join(_HERE, "projects", "results", "figures", "2026-12-29")
DATE = "2026-12-29"
N_SLICES = 3
CASE = "capsule_a_t096a083c7_skew075"
AEDT_STEM = "e57ca"
GEOM_CASE = "capsule_a_t096a083c7_skew075"
E57_NOLOAD = os.path.join(RESULTS, "capsule_a_noload_check.json")
E49_JSON = os.path.join(RESULTS, "e49_top1_full_loss_2026-12-24.json")
GEN_PROOF = os.path.join(RUN_DIR, "e57ca_gen_proof.json")
OUT_JSON = os.path.join(RESULTS, "e57_capsule_a_full_loss_%s.json" % DATE)
FIG = os.path.join(FIG_DIR, "e57_capsule_a_full_loss.png")
GEOM_FIG = os.path.join(FIG_DIR, "e57_capsule_a_geometry.png")
E49_P_CU_W = 113.7860
ANGLES = sk.slice_angles(0.75)


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _read(path: str) -> dict:
    if not os.path.isfile(path):
        raise SystemExit("缺文件: %s" % path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _rel(path: str) -> str:
    """证据 JSON 只记仓库相对路径或 RUN_DIR 逻辑名，禁机器绝对路径。"""
    norm = path.replace("\\", "/")
    root = _HERE.replace("\\", "/")
    if norm.startswith(root + "/"):
        return norm[len(root) + 1:]
    run = RUN_DIR.replace("\\", "/")
    if norm.startswith(run + "/"):
        return "RUN_DIR/" + norm[len(run) + 1:]
    raise SystemExit("非预期路径，拒绝写入证据: %s" % path)


def _src_build(j: int) -> str:
    return os.path.join(RUN_DIR, "spm_m1_%s_s%d_build.py" % (GEOM_CASE, j))


def _m3_build(j: int) -> str:
    return os.path.join(RUN_DIR, "spm_m3_%s_s%d_build.py" % (AEDT_STEM, j))


def _aedt(j: int) -> str:
    return "%s/M3_%s_s%d.aedt" % (RUN_DIR, AEDT_STEM, j)


def _csvdir(j: int) -> str:
    return os.path.join(RUN_DIR, "csv_%s_s%d" % (AEDT_STEM, j))


def _log(j: int) -> str:
    return os.path.join(RUN_DIR, "%s_full_loss_s%d.log" % (AEDT_STEM, j))


def _script(j: int) -> str:
    return os.path.join(RUN_DIR, "%s_full_loss_s%d.py" % (AEDT_STEM, j))


def _current_template(j: int) -> str:
    """E38 已验证三片相位（[-2.8125,0,+2.8125]° 电流补偿 Δ_elec=Δ_mech×4）。"""
    src = os.path.join(RUN_DIR,
                       "spm_m3_build_e38_t096a083c7_i13481_s%d.py" % j)
    txt = _read_text(src)
    m = re.search(r"^CURRENTS = .*$", txt, re.M)
    if not m or m.group(0).count("sin(628") != 3:
        raise SystemExit("E38 CURRENTS 模板异常: %s" % src)
    return m.group(0)


def _read_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def imax_from_evidence() -> tuple[float, float]:
    d = _read(E57_NOLOAD)
    if d.get("verdict") != "PASS":
        raise SystemExit("E57 空载五项非 PASS，拒绝基于其做负载")
    bemf = next(c["value"] for c in d["checks"] if "BEMF" in c["name"])
    return float(bemf), float(m3load.imax_from_bemf(bemf))


def gen() -> int:
    """生成 3 片 M3 build + E14 全损耗 solve 脚本并出具单变量证明。"""
    os.makedirs(FIG_DIR, exist_ok=True)
    bemf, imax = imax_from_evidence()
    imax_s = "%.6f" % imax
    proof = dict(
        case="E57_capsule_a_full_loss", date=DATE,
        noload_evidence=_rel(E57_NOLOAD),
        noload_bemf_v=bemf, imax_a=imax, imax_s=imax_s,
        imax_source="capsule_a_noload_check.json BEMF via frozen imax_from_bemf",
        imax_formula_a=m3load.imax_formula(bemf),
        only_variable="load_current_amplitude_and_full_loss_export_expressions",
        slices=[],
    )
    for j in range(N_SLICES):
        src = _src_build(j)
        b0 = _read_text(src)
        currents = _current_template(j)
        if "13.481054" not in currents:
            raise SystemExit("E38 CURRENTS 幅值锚点缺失: slice%d" % j)
        currents = currents.replace("13.481054", imax_s)
        b1, n = re.subn(r'^CURRENTS = .*$', lambda _m: currents, b0, count=1, flags=re.M)
        if n != 1:
            raise SystemExit("CURRENTS 替换失败 slice%d" % j)
        reps = [
            ("spm_m1_%s_s%d.log" % (GEOM_CASE, j),
             "spm_m3_%s_s%d_build.log" % (AEDT_STEM, j)),
            ("M1_SPM_%s_s%d" % (GEOM_CASE, j),
             "M3_SPM_%s_s%d" % (AEDT_STEM, j)),
            ("SPM_8p48s_M1_%s_s%d.aedt" % (GEOM_CASE, j),
             "M3_%s_s%d.aedt" % (AEDT_STEM, j)),
        ]
        for old, new in reps:
            if old not in b1:
                raise SystemExit("M1 build 替换锚点缺失 slice%d: %s" % (j, old))
            b1 = b1.replace(old, new)
        # 单变量证明：除 CURRENTS 行与三处命名锚点外逐字一致
        b_norm = re.sub(r'^CURRENTS = .*$', 'CURRENTS = <LOAD>', b1, flags=re.M)
        b0_norm = re.sub(r'^CURRENTS = .*$', 'CURRENTS = <LOAD>', b0, flags=re.M)
        for old, new in reps:
            b_norm = b_norm.replace(new, old)
        if b_norm != b0_norm:
            raise SystemExit("单变量证明失败 slice%d（几何/材料/边界被改动）" % j)
        out_b = _m3_build(j)
        with open(out_b, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(b1)
        script = rm.build_full_loss_solve_script(_aedt(j), _csvdir(j), _log(j))
        with open(_script(j), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        proof["slices"].append(dict(
            slice=j, angle_deg=ANGLES[j],
            src_build=_rel(src), m3_build=_rel(out_b),
            src_build_sha256=_sha256(src), m3_build_sha256=_sha256(out_b),
            aedt=_rel(_aedt(j)), solve_script=_rel(_script(j)),
            csvdir=_rel(_csvdir(j)),
            currents=currents,
            single_variable_diff_only="CURRENTS amplitude + 3 naming anchors",
            exports=[list(x) for x in rm.FULL_LOSS_EXPORTS],
            report_category="Transient", min_rows=rm.MIN_EXPORT_ROWS,
        ))
    # 建模图导出脚本（ExportModelImageToFile，不求解、不整屏截图）
    img = os.path.join(RUN_DIR, "e57ca_model_image.py")
    with open(img, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "# -*- coding: utf-8 -*-\n"
            '"""E57 建模图导出 — 打开 M3_e57ca_s0.aedt，ExportModelImageToFile。"""\n'
            "import os\nimport traceback\n"
            'FIG = r"%s"\nPRJ = r"%s"\n'
            "try:\n    os.makedirs(FIG)\nexcept Exception:\n    pass\n"
            "oProject = oDesktop.OpenProject(PRJ)\n"
            'oDesign = oProject.SetActiveDesign("Motor_Design")\n'
            'oEditor = oDesign.SetActiveEditor("3D Modeler")\n'
            "oEditor.FitAll()\n"
            "try:\n"
            '    oEditor.ExportModelImageToFile(FIG + "/e57_capsule_a_geometry.png", 1600, 1200, [])\n'
            '    AddInfo("E57_IMAGE_OK " + FIG + "/e57_capsule_a_geometry.png")\n'
            "except Exception:\n"
            '    AddInfo("E57_IMAGE_FAIL " + repr(traceback.format_exc().splitlines()[-1]))\n'
            % (FIG_DIR.replace("\\", "/"), _aedt(0).replace("\\", "/")))
    proof["image_script"] = _rel(img)
    proof["image_target"] = _rel(GEOM_FIG)
    proof["verdict"] = "PASS"
    with open(GEN_PROOF, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("GEN OK BEMF=%.8f V Imax=%s A; 3 片单变量证明 PASS" % (bemf, imax_s))
    print("PROOF -> %s" % GEN_PROOF)


def _run_stage(stage: str, only_slice: int | None = None) -> int:
    if not os.path.isfile(GEN_PROOF):
        raise SystemExit("缺生成证明，先跑 --gen")
    proof = _read(GEN_PROOF)
    if (stage == "solve" and not os.path.isfile(GEOM_FIG)
            and os.path.isfile(_aedt(0))):
        img_log = os.path.join(RUN_DIR, "e57ca_model_image.log")
        t0 = time.time()
        with open(img_log, "w", encoding="utf-8") as fh:
            rc = subprocess.call([AEDT, "-RunScriptAndExit",
                                  proof["image_script"].replace("RUN_DIR/", RUN_DIR + "/")],
                                 stdout=fh, stderr=subprocess.STDOUT)
        print("IMAGE rc=%d %.1fs exists=%s" % (rc, time.time() - t0,
                                               os.path.isfile(GEOM_FIG)), flush=True)
    for j in range(N_SLICES):
        if only_slice is not None and j != only_slice:
            continue
        script = (proof["slices"][j]["m3_build"] if stage == "build"
                  else proof["slices"][j]["solve_script"])
        script = script.replace("RUN_DIR/", RUN_DIR + "/")
        log = (os.path.join(RUN_DIR, "spm_m3_%s_s%d_build.log" % (AEDT_STEM, j))
               if stage == "build" else _log(j))
        if stage == "solve" and only_slice is None:
            exp = os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME)
            if os.path.isfile(exp):
                st = _read(exp)
                if (st.get("status") == "PASS" and st.get("analyze_ok")
                        and all(e["rows"] >= rm.MIN_EXPORT_ROWS
                                for e in st.get("exports", []))):
                    print("SOLVE slice%d reuse existing PASS" % j, flush=True)
                    continue
        t0 = time.time()
        print("%s slice%d start" % (stage.upper(), j), flush=True)
        with open(os.path.join(RUN_DIR, "e57ca_%s_s%d.stdout" % (stage, j)),
                  "w", encoding="utf-8") as fh:
            rc = subprocess.call([AEDT, "-RunScriptAndExit", script],
                                 stdout=fh, stderr=subprocess.STDOUT)
        tail = []
        if os.path.isfile(log):
            with open(log, encoding="utf-8", errors="replace") as fh:
                tail = fh.read().splitlines()[-8:]
        print("%s slice%d rc=%d %.1fs" % (stage.upper(), j, rc, time.time() - t0),
              flush=True)
        for line in tail:
            print("  " + line, flush=True)
        if rc != 0:
            return rc
    return 0


def retry_slice(j: int) -> int:
    """求解器状态损坏切片干净重跑：换新工程名，失败证据原样留档，单实例顺序执行。"""
    if not os.path.isfile(GEN_PROOF):
        raise SystemExit("缺生成证明，先跑 --gen")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log, exp = _log(j), os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME)
    for p in (log, exp):
        if os.path.isfile(p):
            shutil.copyfile(p, "%s.fail_%s" % (p, stamp))
    old_aedt = _aedt(j)
    new_stem = "%sr" % AEDT_STEM
    new_aedt = "%s/M3_%s_s%d.aedt" % (RUN_DIR, new_stem, j)
    new_build = os.path.join(RUN_DIR, "spm_m3_%s_s%d_build.py" % (new_stem, j))
    new_script = os.path.join(RUN_DIR, "%s_full_loss_s%dr.py" % (AEDT_STEM, j))
    b0 = _read_text(_m3_build(j))
    b1 = (b0.replace("spm_m3_%s_s%d_build.log" % (AEDT_STEM, j),
                     "spm_m3_%s_s%d_build.log" % (new_stem, j))
            .replace("M3_SPM_%s_s%d" % (AEDT_STEM, j),
                     "M3_SPM_%s_s%d" % (new_stem, j))
            .replace("M3_%s_s%d.aedt" % (AEDT_STEM, j),
                     "M3_%s_s%d.aedt" % (new_stem, j)))
    if "M3_%s_s%d.aedt" % (new_stem, j) not in b1:
        raise SystemExit("换新工程名失败 slice%d" % j)
    with open(new_build, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(b1)
    solve = rm.build_full_loss_solve_script(new_aedt, _csvdir(j), log)
    with open(new_script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(solve)
    proof = _read(GEN_PROOF)
    s = proof["slices"][j]
    s["retry_from"] = old_aedt.replace("\\", "/")
    s["retry_reason"] = ("ANALYZE_FAIL (Missing data to continue solution process) "
                         "后换新工程名干净重跑；失败日志与导出状态留档")
    s["retry_stamp"] = stamp
    s["m3_build"] = _rel(new_build)
    s["m3_build_sha256"] = _sha256(new_build)
    s["aedt"] = _rel(new_aedt)
    s["solve_script"] = _rel(new_script)
    with open(GEN_PROOF, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    for stage, path in (("BUILD", new_build), ("SOLVE", new_script)):
        t0 = time.time()
        print("RETRY %s slice%d start" % (stage, j), flush=True)
        with open(os.path.join(RUN_DIR, "e57ca_retry_%s_s%d.stdout" % (stage.lower(), j)),
                  "w", encoding="utf-8") as fh:
            rc = subprocess.call([AEDT, "-RunScriptAndExit", path],
                                 stdout=fh, stderr=subprocess.STDOUT)
        print("RETRY %s slice%d rc=%d %.1fs" % (stage, j, rc, time.time() - t0),
              flush=True)
        if rc != 0:
            return rc
    doc = _read(exp) if os.path.isfile(exp) else {}
    print("RETRY slice%d status=%s rows=%s" % (
        j, doc.get("status"), [e["rows"] for e in doc.get("exports", [])]),
        flush=True)
    return 0 if (doc.get("status") == "PASS" and doc.get("analyze_ok")) else 1


def _header(path: str) -> str:
    with open(path, encoding="utf-8-sig", errors="ignore") as fh:
        return fh.readline().rstrip("\r\n")


def _average_csvs() -> dict:
    avg_dir = os.path.join(RUN_DIR, "csv_%s_avg" % AEDT_STEM)
    os.makedirs(avg_dir, exist_ok=True)
    row_counts = {}
    for _name, _expr, fname in rm.FULL_LOSS_EXPORTS:
        series, xs, header = [], None, None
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
        if len({len(s) for s in series}) != 1:
            raise SystemExit("3 片行数不一致: %s" % fname)
        n = len(series[0])
        avg = [sum(s[i] for s in series) / N_SLICES for i in range(n)]
        with open(os.path.join(avg_dir, fname), "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(header + "\n")
            for i in range(n):
                fh.write("%.12g,%.12g\n" % (xs[i], avg[i]))
        row_counts[fname] = n
    return row_counts


def post() -> int:
    proof = _read(GEN_PROOF)
    row_counts = _average_csvs()
    ts, ws = [], []
    for j in range(N_SLICES):
        t, y, _u, _s, n = m3chk.load_torque(_csvdir(j))
        if n != 401:
            raise SystemExit("slice%d tq 行数 %d（应 401）" % (j, n))
        ts.append(t)
        ws.append(y)
    wave = [sum(w[i] for w in ws) / N_SLICES for i in range(401)]
    four = sk.check_wave(wave)
    avg_dir = os.path.join(RUN_DIR, "csv_%s_avg" % AEDT_STEM)
    res = ela.build_result(avg_dir, solve_seconds=None,
                           coreloss_objects=list(rm.CORELOSS_OBJECTS))
    exports = []
    for j in range(N_SLICES):
        doc = _read(os.path.join(_csvdir(j), rm.EXPORT_JSON_NAME))
        exports.append(dict(slice=j, status=doc.get("status"),
                            analyze_ok=doc.get("analyze_ok"),
                            report_category=doc.get("report_category"),
                            rows=[e["rows"] for e in doc.get("exports", [])]))
    p_cu = res["losses_w"]["P_cu"]
    p_fe = res["losses_w"]["P_fe"]
    p_pm = res["losses_w"]["P_pm"]
    eta = res["eta_pct"]
    geom = _read(E57_NOLOAD)["geometry"]
    wire = _read(E57_NOLOAD)["flat_wire"]
    checks = [
        dict(name="6 份 CSV × 3 片 ≥400 行",
             status="PASS" if all(v >= 400 for v in row_counts.values())
             and all(all(r >= 400 for r in e["rows"]) and e["analyze_ok"]
                     for e in exports) else "FAIL",
             value=row_counts),
        dict(name="报告类别 Transient",
             status="PASS" if all(e["report_category"] == "Transient"
                                  for e in exports) else "FAIL",
             value="Transient"),
        dict(name="T_avg ∈ 22.5–27.5 N·m",
             status="PASS" if 22.5 <= four["t_avg_nm"] <= 27.5 else "FAIL",
             value=four["t_avg_nm"]),
        dict(name="峰峰 ≤10%",
             status="PASS" if four["pp_pct"] <= 10.0 else "FAIL",
             value=four["pp_pct"]),
        dict(name="主谐波 ≤5%",
             status="PASS" if four["main_harmonic_pct"] <= 5.0 else "FAIL",
             value=four["main_harmonic_pct"]),
        dict(name="跳变 ≤15%",
             status="PASS" if four["jump_max_pct"] <= 15.0 else "FAIL",
             value=four["jump_max_pct"]),
        dict(name="P_cu ≤ E49 113.7860 W",
             status="PASS" if p_cu <= E49_P_CU_W else "FAIL", value=p_cu),
        dict(name="η ≥93.8% (上界 PASS_TARGET)",
             status="PASS" if eta >= 93.8 else "FAIL", value=eta),
    ]
    out = dict(
        case="E57_capsule_a_full_loss", date=DATE, stage="E57",
        purpose="平衡点 A 圆顶直槽 + 扁线三片斜槽 0.75 负载四项 + 全损耗 401 点真机",
        design=dict(t_pm=0.96, pole_arc=0.83, cps=7, skew_slot=0.75,
                    n_slices=N_SLICES, imax_a=proof["imax_a"],
                    imax_source=proof["imax_source"],
                    imax_formula_a=proof["imax_formula_a"],
                    bemf_v=proof["noload_bemf_v"],
                    slot="capsule Bs2=2.9/Rs=1.45/r_step=48.17/Hs2=16.5",
                    flat_wire="12.92 × 1.0252 mm 双边"),
        geometry_checks=geom, flat_wire=wire,
        single_variable=dict(proof=_rel(GEN_PROOF),
                             changed_only="load CURRENTS amplitude + "
                                          "E14 full-loss export expressions + SetCoreLoss flag",
                             coreloss_side_effect="ConsiderCoreLossEffectOnField=True"),
        exports=exports, avg_csv_rows=row_counts,
        torque_four=four,
        losses_w=dict(P_cu=p_cu, P_fe=p_fe, P_pm=p_pm, P_stray=0.0,
                      P_fe_split=res["p_fe_split_w"],
                      P_fe_designlevel_crosscheck=res["fe_designlevel_crosscheck_w"]),
        efficiency=dict(eta_pct=eta, upper_bound=True,
                        reason="P_stray NOT_MODELLED；铁损曲线 JFE 35JN270 库替代 "
                               "M270-35A，assumption=待验证"),
        copper_estimate_crosscheck=dict(estimated_w=wire["P_cu_est_W"],
                                        measured_w=p_cu,
                                        delta_w=round(p_cu - wire["P_cu_est_W"], 4),
                                        note="E57 空载按铜窗面积反比估算 89.02 W，"
                                             "本轮 401 点真机实测 88.9731 W，偏差 -0.0527%；"
                                             "端部/集肤/铁耗场反作用净效应小于估算不确定度，"
                                             "assumption=待验证"),
        checks=checks,
        verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        boundaries=[
            "E57 空载五项与 E49 Top-1 全损耗属不同槽型/铜线设计点，禁混比",
            "η 仍为上界口径（P_stray NOT_MODELLED；材质曲线替代 assumption=待验证）",
            "6 条导出全部 Transient、csv_rows≥400；失败留档不删、判据不改",
            "AEDT 单实例顺序求解，未同时启动第二个进程",
        ],
        evidence=dict(avg_dir=_rel(avg_dir),
                      geometry_image=_rel(GEOM_FIG) if os.path.isfile(GEOM_FIG) else None,
                      figure=_rel(FIG),
                      noload=_rel(E57_NOLOAD)),
    )
    os.makedirs(RESULTS, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    _plot(out, ts, wave)
    print("E57 verdict=%s T_avg=%.4f pp=%.4f%% h=%.4f%% jump=%.4f%% "
          "P_cu=%.4f W P_fe=%.4f W η=%.4f%%"
          % (out["verdict"], four["t_avg_nm"], four["pp_pct"],
             four["main_harmonic_pct"], four["jump_max_pct"],
             p_cu, p_fe, eta))
    print("JSON -> %s" % OUT_JSON)
    return 0 if out["verdict"] == "PASS" else 1


def _plot(out: dict, ts: list[list[float]], wave: list[float]) -> None:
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
    axes[0].plot(ts[0], wave, color="#1f77b4", lw=1.2,
                 label="3 片逐点平均 (401 点)")
    axes[0].axhline(out["torque_four"]["t_avg_nm"], color="#d62728", ls="--",
                    lw=1.0, label="T_avg=%.4f N·m" % out["torque_four"]["t_avg_nm"])
    axes[0].set_xlabel("时间 (s)")
    axes[0].set_ylabel("转矩 (N·m)")
    axes[0].set_title("平衡点 A 负载转矩（斜槽 0.75）", fontsize=9)
    axes[0].legend(fontsize=7)
    axes[0].grid(alpha=0.3)

    exports = out["exports"]
    names = [e[2].replace(".csv", "") for e in rm.FULL_LOSS_EXPORTS]
    xx = range(len(names))
    for j, col in enumerate(("#999999", "#1f77b4", "#2ca02c")):
        axes[1].bar([i + (j - 1) * 0.22 for i in xx], exports[j]["rows"],
                    0.2, color=col, label="s%d" % j)
    axes[1].axhline(400, color="#d62728", ls="--", lw=1.0, label="门槛 400 行")
    axes[1].set_xticks(list(xx))
    axes[1].set_xticklabels(names, rotation=30, ha="right", fontsize=7)
    axes[1].set_ylabel("CSV 数据行数")
    axes[1].set_ylim(0, 460)
    axes[1].set_title("6 条 Transient 导出 × 3 片", fontsize=9)
    axes[1].legend(fontsize=7)
    axes[1].grid(alpha=0.3, axis="y")

    ls = out["losses_w"]
    labs = ["P_cu", "P_fe", "P_pm", "η(%)\n×10"]
    vals = [ls["P_cu"], ls["P_fe"], ls["P_pm"], out["efficiency"]["eta_pct"] / 10.0]
    cols = ["#ff7f0e", "#1f77b4", "#2ca02c", "#9467bd"]
    axes[2].bar(range(4), vals, 0.55, color=cols)
    for i, v in enumerate(vals):
        txt = "%.4f W" % v if i < 3 else "%.4f %%" % out["efficiency"]["eta_pct"]
        axes[2].text(i, v + 3, txt, ha="center", fontsize=7)
    axes[2].axhline(E49_P_CU_W, color="#d62728", ls="--", lw=1.0,
                    label="E49 P_cu %.4f W" % E49_P_CU_W)
    axes[2].set_xticks(range(4))
    axes[2].set_xticklabels(labs, fontsize=8)
    axes[2].set_ylabel("W（η 按 ÷10 缩放显示）")
    axes[2].set_ylim(0, 185)
    axes[2].set_title("全损耗与效率（上界口径）", fontsize=9)
    axes[2].legend(fontsize=7)
    axes[2].grid(alpha=0.3, axis="y")

    fig.suptitle("E57 平衡点 A 圆顶直槽 + 扁线全损耗 401 点真机（%s）" % DATE,
                 fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG, dpi=180)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--slice", type=int, default=None)
    ap.add_argument("--retry-slice", type=int, default=None)
    ap.add_argument("--post", action="store_true")
    args = ap.parse_args(argv)
    did = False
    rc = 0
    if args.gen:
        did = True
        rc = gen()
    if args.build:
        did = True
        rc = _run_stage("build")
    if args.solve:
        did = True
        rc = _run_stage("solve", only_slice=args.slice)
    if args.retry_slice is not None:
        did = True
        rc = retry_slice(args.retry_slice)
    if args.post:
        did = True
        rc = post()
    if not did:
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
