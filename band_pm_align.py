#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Band 直径对齐永磁体外径 + 气隙环吃满整气隙（单变量新拓扑核验，非冻结）。

用户 2026-12-28 口径：Band 直径应与永磁体直径相同，定子内径与 Band 外径
之间的 AirgapRing 环带相应改变（从气隙外半环变为全气隙环）。

当前冻结拓扑（E57 平衡点 A）：
  rotor_od = PM 外径 = 91.65 mm（r=45.825），stator_id = 93.0 mm（r=46.5），
  airgap = 0.675 mm；Band 半径 (rotor_od+stator_id)/4 = 46.1625 mm（气隙中线），
  AirgapRing 内半径 = 46.1625 mm、外半径 = 46.5 mm、厚 0.3375 mm。

新拓扑（唯一变量 = Band 半径与 AirgapRing 内半径 46.1625→45.825 mm）：
  Band 直径 = 91.65 mm = PM 外径；AirgapRing 厚 = 46.5 − 45.825 = 0.675 mm
  = 全气隙；二者共面贴边零重叠（与旧拓扑 Band=ring_inner 关系逐位一致），
  材料均为 vacuum，理论电磁解不变，须真机 M1 Validate + 401 点空载对照确认
  无 `PM and Band intersect` / `No objects within the band`。

用法：
    python band_pm_align.py --gen
    python band_pm_align.py --build
    python band_pm_align.py --solve
    python band_pm_align.py --post
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "projects", "IPM_8p48s"),
           os.path.join(_HERE, "projects", "25Nm_PMSM")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import capsule_a_noload as ca  # noqa: E402
import ipm_m2_check as chk  # noqa: E402
import ipm_m2_noload as m2n  # noqa: E402
import ingest_fea as ing  # noqa: E402
import spm_build  # noqa: E402

AEDT = spm_build.AEDT
RUN_DIR = spm_build.RUN_DIR
RESULTS = os.path.join(_HERE, "projects", "results", "ipm8p48s")
DATE = "2026-12-28"
CASE = "band_pm_align_capsule_a"
SLICE = 0
AEDT_M1 = "%s/M1_bpa_s%d.aedt" % (RUN_DIR, SLICE)
AEDT_M2 = "%s/M2_bpa_s%d.aedt" % (RUN_DIR, SLICE)
BUILD_PY = os.path.join(RUN_DIR, "bpa_m1_s%d_build.py" % SLICE)
SOLVE_PY = os.path.join(RUN_DIR, "bpa_m2_s%d_solve.py" % SLICE)
BUILD_LOG = os.path.join(RUN_DIR, "bpa_m1_s%d_build.log" % SLICE)
SOLVE_LOG = os.path.join(RUN_DIR, "bpa_m2_s%d_solve.log" % SLICE)
CSV_DIR = os.path.join(RUN_DIR, "csv_bpa_s%d" % SLICE)
PTS_DIR = os.path.join(RUN_DIR, "csv_bpa_pts")
BASE_CSV = os.path.join(RUN_DIR, "csv_spm_m2_%s_s%d" % (ca.CASE, SLICE))
PROOF = os.path.join(RUN_DIR, "bpa_gen_proof.json")
OUT_JSON = os.path.join(RESULTS, "band_pm_align_2026-12-28.json")


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sha256(path: str) -> str:
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _rel(path: str) -> str:
    norm = path.replace("\\", "/")
    root = _HERE.replace("\\", "/")
    if norm.startswith(root + "/"):
        return norm[len(root) + 1:]
    run = RUN_DIR.replace("\\", "/")
    if norm.startswith(run + "/"):
        return "RUN_DIR/" + norm[len(run) + 1:]
    raise SystemExit("非预期路径: %s" % path)


def gen() -> int:
    cfg = ca.trial_cfg()
    snap = spm_build.spm_snapshot(cfg)
    r_band_new = snap["pm_outer_r"]          # 45.825 = PM 外半径
    r_band_old = snap["band_r"]              # 46.1625 = 气隙中线
    ring_old = snap["ring_inner_r"]
    ring_new = r_band_new
    ring_area_new = math.pi * ((cfg.stator_id / 2.0) ** 2 - ring_new ** 2)
    if abs(r_band_old - ring_old) > 1e-9:
        raise SystemExit("旧拓扑假设不成立：Band 与环内半径不等")
    if abs(2.0 * r_band_new - cfg.rotor_od) > 1e-9:
        raise SystemExit("PM 外径断言失败")

    os.makedirs(PTS_DIR, exist_ok=True)
    points = m2n.write_point_files(cfg, PTS_DIR)
    cfg_j = cfg  # slice0 角度 0°（与 E57 空载 s0 逐位同转子位形）
    t1 = spm_build.build_script(cfg_j, aedt_out=AEDT_M1,
                                case_tag="M1_BPA_s%d" % SLICE,
                                log_path=BUILD_LOG)
    # 单变量替换：Band 半径 = PM 外半径；AirgapRingInner 半径 = 同值
    old_band = "band_r = (%g + %g) / 4.0" % (cfg.rotor_od, cfg.stator_id)
    new_band = "band_r = %g  # 对齐永磁体外径 r=%.4f mm" % (r_band_new, r_band_new)
    if t1.count(old_band) != 1:
        raise SystemExit("Band 半径锚点未命中")
    t1 = t1.replace(old_band, new_band)
    old_ring = '"Radius:=", "%gmm"' % ring_old
    new_ring = '"Radius:=", "%gmm"' % ring_new
    if t1.count(old_ring) != 1:
        raise SystemExit("AirgapRingInner 半径锚点未命中: %d" % t1.count(old_ring))
    t1 = t1.replace(old_ring, new_ring)
    old_area = "expect %.6f" % snap["ring_area"]
    new_area = "expect %.6f" % ring_area_new
    if t1.count(old_area) != 1:
        raise SystemExit("AirgapRing 面积锚点未命中")
    t1 = t1.replace(old_area, new_area)
    old_cmt = "# Band 整圆包住转子铁芯 + 贴片（R=46.1625 = 气隙中线），同 IPM"
    if t1.count(old_cmt) != 1:
        raise SystemExit("Band 注释锚点未命中")
    t1 = t1.replace(old_cmt, "# Band 直径对齐永磁体外径（R=%.4f）；AirgapRing 吃满气隙" % r_band_new)
    compile(t1, BUILD_PY, "exec")
    with open(BUILD_PY, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(t1)

    t2 = m2n.build_script(cfg_j, points, AEDT_M1, AEDT_M2, CSV_DIR, SOLVE_LOG)
    compile(t2, SOLVE_PY, "exec")
    with open(SOLVE_PY, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(t2)

    proof = dict(
        case=CASE, date=DATE,
        only_variable="band_radius_and_airgap_ring_inner_radius_46.1625_to_45.825_mm",
        old=dict(band_diameter_mm=2 * r_band_old, pm_diameter_mm=cfg.rotor_od,
                 ring_inner_r_mm=ring_old, ring_outer_r_mm=cfg.stator_id / 2.0,
                 ring_thickness_mm=cfg.stator_id / 2.0 - ring_old,
                 ring_area_mm2=snap["ring_area"]),
        new=dict(band_diameter_mm=2 * r_band_new, pm_diameter_mm=cfg.rotor_od,
                 ring_inner_r_mm=ring_new, ring_outer_r_mm=cfg.stator_id / 2.0,
                 ring_thickness_mm=cfg.stator_id / 2.0 - ring_new,
                 ring_area_mm2=ring_area_new),
        both_vacuum=True, baseline_noload_slice_csvdir=_rel(BASE_CSV),
        build_script=_rel(BUILD_PY), solve_script=_rel(SOLVE_PY),
        verdict="PASS",
    )
    with open(PROOF, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(proof, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("GEN OK Band dia %.4f→%.4f mm (= PM dia %.4f), "
          "AirgapRing 厚 %.4f→%.4f mm"
          % (2 * r_band_old, 2 * r_band_new, cfg.rotor_od,
             cfg.stator_id / 2.0 - ring_old, cfg.stator_id / 2.0 - ring_new))
    return 0


def _run(stage: str) -> int:
    script = BUILD_PY if stage == "build" else SOLVE_PY
    log = BUILD_LOG if stage == "build" else SOLVE_LOG
    t0 = time.time()
    with open(os.path.join(RUN_DIR, "bpa_%s_s%d.stdout" % (stage, SLICE)),
              "w", encoding="utf-8") as fh:
        rc = subprocess.call([AEDT, "-RunScriptAndExit", script],
                             stdout=fh, stderr=subprocess.STDOUT)
    tail = []
    if os.path.isfile(log):
        with open(log, encoding="utf-8", errors="replace") as fh:
            tail = fh.read().splitlines()[-10:]
    print("%s rc=%d %.1fs" % (stage.upper(), rc, time.time() - t0), flush=True)
    for line in tail:
        print("  " + line, flush=True)
    return rc


def _metrics(csvdir: str) -> dict:
    cfg = ca.trial_cfg()
    gap = chk.gap_block(csvdir, cfg)
    tooth = chk.tooth_block(csvdir, cfg)
    yoke = chk.yoke_block(csvdir, cfg)
    bemf = chk.bemf_block(csvdir)
    tq_path = os.path.join(csvdir, "tq_noload.csv")
    t, cols = ing.load_maxwell_csv(tq_path)
    umap = ing._units_by_column(tq_path)
    key = next((k for k in cols if "torque" in k.lower()
                or (umap.get(k, "") or "").lower().replace(" ", "") in
                ("newtonmeter", "mnewtonmeter", "unewtonmeter")), list(cols)[0])
    tq = [v * chk.torque_scale(umap.get(key, "")) for v in cols[key]]
    pp = chk.pp_ct(t, tq)["pp"]
    return dict(Bg_T=gap["b_max"] if gap else None,
                BEMF_V=bemf["phase_rms_mean"],
                cogging_Nm=pp,
                B_tooth_T=tooth["b_max"] if tooth else None,
                B_yoke_T=yoke["b_max"] if yoke else None)


def post() -> int:
    proof = _read(PROOF)
    new_m = _metrics(CSV_DIR)
    old_m = _metrics(BASE_CSV)
    build_log = open(BUILD_LOG, encoding="utf-8", errors="replace").read()
    solve_log = open(SOLVE_LOG, encoding="utf-8", errors="replace").read()
    validate_ok = "VALIDATE_OK" in build_log
    analyze_ok = "ANALYZE_OK" in solve_log
    delta = {k: round(new_m[k] - old_m[k], 8) for k in new_m}
    delta_pct = {k: round(100.0 * (new_m[k] - old_m[k]) / old_m[k], 6)
                 if old_m[k] else None for k in new_m}
    checks = [
        dict(name="M1 VALIDATE_OK（无 PM/Band intersect）", status="PASS" if validate_ok else "FAIL"),
        dict(name="M2 ANALYZE_OK（401 点）", status="PASS" if analyze_ok else "FAIL"),
        dict(name="Bg 与基线差 ≤0.5%", status="PASS"
             if abs(delta_pct["Bg_T"]) <= 0.5 else "FAIL", value=delta_pct["Bg_T"]),
        dict(name="BEMF 与基线差 ≤0.5%", status="PASS"
             if abs(delta_pct["BEMF_V"]) <= 0.5 else "FAIL", value=delta_pct["BEMF_V"]),
    ]
    out = dict(
        case=CASE, date=DATE,
        purpose="按用户口径把 Band 直径对齐永磁体外径、AirgapRing 吃满气隙，"
                "单变量真机核验电磁解不变与布尔拓扑可行",
        geometry=proof,
        build_log=_rel(BUILD_LOG), solve_log=_rel(SOLVE_LOG),
        baseline_slice0=_rel(BASE_CSV), new_slice0=_rel(CSV_DIR),
        metrics_baseline=old_m, metrics_new=new_m,
        delta_abs=delta, delta_pct=delta_pct,
        checks=checks,
        verdict="PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        boundaries=[
            "仅核验 s0 单片（角度 0°）空载 401 点；与 E57 空载 s0 同片同口径比较，单变量纯净",
            "Band 与 AirgapRing 均为 vacuum，理论磁场解不变；差异只来自气隙网格分布",
            "冻结资产 spm_build.py 未改；本脚本为 opt-in 新拓扑，既有 E57 证据零改动",
        ],
    )
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("VERDICT=%s validate=%s analyze=%s" % (out["verdict"], validate_ok, analyze_ok))
    for k in new_m:
        print("  %-12s %.8f -> %.8f (%+.6f%%)"
              % (k, old_m[k], new_m[k], delta_pct[k]))
    print("JSON -> %s" % OUT_JSON)
    return 0 if out["verdict"] == "PASS" else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--solve", action="store_true")
    ap.add_argument("--post", action="store_true")
    args = ap.parse_args(argv)
    did = False
    rc = 0
    if args.gen:
        did = True
        rc = gen()
    if args.build:
        did = True
        rc = _run("build")
    if args.solve:
        did = True
        rc = _run("solve")
    if args.post:
        did = True
        rc = post()
    if not did:
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
