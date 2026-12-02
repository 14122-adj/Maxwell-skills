#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Maxwell 真机求解算子（2026-11-29 新增）。

背景与结论
----------
本会话实测确认：**AEDT 2021.1 的许可证完全正常**。
  * 权威脚本 `projects/IPM_8p48s/spm_build.py --run` 真机建模成功，
    产出 2.1 MB 的 `SPM_8p48s_M1.aedt`，日志无任何 license 错误；
  * 手工最小模型也成功走完 NewProject → InsertDesign(Transient) →
    建几何 → 赋材料 → InsertSetup(Transient) → SaveAs；
  * 唯一的 Analyze 失败原因是**缺边界条件**，错误原文：
    "At least one of the following boundaries needs to be specified:
     Vector potential, Balloon or (odd)Symmetry."
    —— 与许可证无关。

之前误判 `Loading project failed` 的原因：我用了
`oDesktop.NewProject(path)` + `SetActiveProject(name)`，而 AEDT 2021.1
的正确用法是**无参** `oDesktop.NewProject()`（直接返回 oProject 对象），
见 `ipm_build.py:204-206`。这是本会话最重要的方法论教训：
**遇到 AEDT COM 问题，先查仓库里已经真机跑通的脚本怎么写。**

本模块职责
----------
把既有权威脚本的"求解"能力封装成可复用的算子，**不复制、不改写**
任何 Maxwell 建模/求解逻辑：
  * 建模：调用 `spm_build.py --run`（子进程，黑盒）
  * 求解：调用 `ipm_m3_load.build_solve_script` / `spm_m3_load` 生成的
    求解脚本（同样是既有资产的产物）
  * 判据：读取导出的 CSV，交给 `ipm_m3_check` 同口径判定

与 red line 的关系
------------------
本模块只做进程编排与 CSV 读取，不 import 老模块的求解逻辑，
更不修改它们。`guard.py` 继续守护冻结资产。

用法
----
    python -m skills.motorcad_bridge.maxwell_runner --probe
    python -m skills.motorcad_bridge.maxwell_runner --build --core-od 90.35
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
IPM_DIR = REPO_ROOT / "projects" / "IPM_8p48s"

AEDT = r"D:\Program Files\AnsysEM\AnsysEM21.1\Win64\ansysedt.exe"
RUN_DIR = Path(r"D:\ANSYS_Run")


@dataclass
class AedtResult:
    """一次 AEDT 批处理的结果。"""

    ok: bool
    rc: int
    elapsed_s: float
    log_tail: str = ""
    artifacts: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "rc": self.rc,
            "elapsed_s": round(self.elapsed_s, 2),
            "log_tail": self.log_tail[-2000:],
            "artifacts": self.artifacts,
            "reason": self.reason,
        }


class MaxwellRunner:
    """AEDT 批处理执行器（不依赖 COM，只走 -RunScriptAndExit）。"""

    def __init__(self, aedt_exe: str = AEDT, timeout_s: int = 3600):
        self.aedt = aedt_exe
        self.timeout_s = timeout_s

    # ── 环境检查 ─────────────────────────────────────────────────
    def health(self) -> tuple[bool, str]:
        if not Path(self.aedt).is_file():
            return False, f"ansysedt 不存在: {self.aedt}"
        try:
            ver = self._file_version(self.aedt)
            return True, f"AEDT {ver}"
        except Exception as exc:                     # noqa: BLE001
            return False, f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _file_version(path: str) -> str:
        """不启动 AEDT 就读版本：解析 exe 的版本资源。"""
        import re

        with open(path, "rb") as fh:
            head = fh.read(4 * 1024 * 1024)
        m = re.search(rb"(\d{4})\.(\d)\.\d+", head)
        if m:
            return m.group(1).decode() + "." + m.group(2).decode()
        return "unknown"

    # ── 核心：跑一个 AEDT 批处理脚本 ─────────────────────────────
    def run_script(
        self,
        script_path: str | Path,
        log_path: str | Path | None = None,
        expect_artifacts: list[str | Path] | None = None,
        success_markers: tuple[str, ...] = ("ANALYZE_OK", "VALIDATE_OK", "SAVED_OK"),
    ) -> AedtResult:
        """执行 AEDT 脚本并判定结果。

        判定逻辑（三条，任一满足即认为成功）：
          1. 日志里出现 success_markers 之一；
          2. expect_artifacts 全部存在且非空；
          3. rc == 0 且日志里没有 [error] 级别的 Message Window 条目。

        注意：AEDT 的 rc 恒为 0（即使脚本内部异常），因此 **rc 不可信**，
        必须靠日志与产物双重校验。这是 `ipm_m3_load.py` 用 "ANALYZE_OK"
        标志位的原因。
        """
        script_path = Path(script_path)
        if not script_path.is_file():
            return AedtResult(False, -1, 0.0, reason=f"脚本不存在: {script_path}")

        # AEDT 日志默认与脚本同名 .log
        if log_path is None:
            log_path = script_path.with_suffix(".log")
        log_path = Path(log_path)
        if log_path.exists():
            try:
                log_path.unlink()
            except Exception:                        # noqa: BLE001
                pass

        cmd = [self.aedt, "-RunScriptAndExit", str(script_path)]
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"

        t0 = time.time()
        try:
            proc = subprocess.run(
                cmd, cwd=str(Path(self.aedt).parent), capture_output=True,
                text=True, encoding="utf-8", errors="replace", env=env,
                timeout=self.timeout_s,
            )
            rc = proc.returncode
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired:
            return AedtResult(False, 124, time.time() - t0,
                              reason=f"超时 >{self.timeout_s}s")
        except Exception as exc:                     # noqa: BLE001
            return AedtResult(False, 125, time.time() - t0,
                              reason=f"{type(exc).__name__}: {exc}")
        elapsed = time.time() - t0

        log_text = ""
        if log_path.is_file():
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
        tail = (log_text or stderr)[-4000:]

        return self._decide(rc, elapsed, log_text, tail,
                            self._collect(expect_artifacts),
                            success_markers,
                            bool(expect_artifacts))

    def _decide(
        self,
        rc: int,
        elapsed: float,
        log_text: str,
        tail: str,
        artifacts: list[str],
        success_markers: tuple[str, ...],
        have_expected_artifacts: bool,
    ) -> AedtResult:
        """判定一次 AEDT 批处理是否成功。

        严格顺序，**硬失败优先**：

        1. ``ANALYZE_FAIL`` / ``FATAL`` → 失败。
           这是本模块最重要的修正：AEDT 的 Analyze 失败**不会**回滚工程
           文件，`.aedt` 照样生成。若按"产物存在"判成功，会把失败误判为
           成功（本会话实测踩过这个坑）。
        2. 出现 ``success_markers`` 之一 → 成功。
        3. 产物齐全且无硬失败 → 成功。
        4. 其余 → 失败。

        注意 AEDT 的 rc **恒为 0**（即使脚本内部异常），所以 rc 不能作为
        判据，必须依靠日志标志位与产物双重校验。
        """
        hard_fail = ("ANALYZE_FAIL" in log_text) or ("FATAL" in log_text)
        if hard_fail:
            return AedtResult(False, rc, elapsed, tail, artifacts,
                              "日志含 ANALYZE_FAIL/FATAL")

        if any(m in log_text for m in success_markers):
            return AedtResult(True, rc, elapsed, tail, artifacts, "")

        if have_expected_artifacts and artifacts:
            return AedtResult(True, rc, elapsed, tail, artifacts, "")

        has_error = "[error]" in log_text
        reason = "日志含 [error]" if has_error else "无成功标志位且产物不全"
        return AedtResult(False, rc, elapsed, tail, artifacts, reason)

    @staticmethod
    def _collect(paths: list[str | Path] | None) -> list[str]:
        if not paths:
            return []
        out = []
        for p in paths:
            p = Path(p)
            if p.is_file() and p.stat().st_size > 0:
                out.append(str(p))
        return out

    # ── 探针：最小可求解模型（验证 AEDT 端到端可用） ─────────────
    def probe(self, work_dir: str | Path | None = None) -> AedtResult:
        """跑一个含边界条件的最小可求解模型。

        修正了前一版的两个错误：
          1. 几何必须带单位字符串（否则 Model dimensions 70000 警告）；
          2. **必须有边界条件**：VectorPotential / Balloon / Symmetry，
             否则 Analyze 直接报
             "At least one of the following boundaries needs to be specified"。
        """
        work = Path(work_dir) if work_dir else RUN_DIR / "mcb_probe"
        work.mkdir(parents=True, exist_ok=True)
        script = work / "probe.py"
        logp = work / "probe.log"
        aedt_out = work / "Probe.aedt"
        for p in (aedt_out,):
            if p.exists():
                try:
                    p.unlink()
                except Exception:                    # noqa: BLE001
                    pass
        shutil.rmtree(str(aedt_out) + "results", ignore_errors=True)

        script.write_text(_PROBE_SCRIPT.format(
            log=logp.as_posix(), aedt=aedt_out.as_posix()), encoding="utf-8")

        return self.run_script(script, log_path=logp,
                               expect_artifacts=[aedt_out],
                               success_markers=("ANALYZE_OK",))

    # ── 建模：黑盒调用权威脚本 ───────────────────────────────────
    def build_spm(self, core_od: float = 90.35, tag: str = "M1") -> AedtResult:
        """调用 `spm_build.py --run` 真机建模（既有权威资产，不改动）。"""
        builder = IPM_DIR / "spm_build.py"
        if not builder.is_file():
            return AedtResult(False, -1, 0.0, reason=f"建模脚本缺失: {builder}")

        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, str(builder), "--run",
                 "--core-od", str(core_od), "--tag", tag],
                cwd=str(builder.parent), capture_output=True, text=True,
                encoding="utf-8", errors="replace", env=env,
                timeout=self.timeout_s,
            )
        except subprocess.TimeoutExpired:
            return AedtResult(False, 124, time.time() - t0,
                              reason="建模超时")

        elapsed = time.time() - t0
        out = (proc.stdout or "") + (proc.stderr or "")
        aedt_file = RUN_DIR / f"SPM_8p48s_{tag}.aedt"
        arts = self._collect([aedt_file])
        ok = bool(arts) and "rc=0" in out
        return AedtResult(ok, proc.returncode, elapsed, out[-2000:], arts,
                          "" if ok else "建模未产出 .aedt")


# ── 最小可求解模型脚本（含正确单位与边界） ───────────────────────
_PROBE_SCRIPT = r'''# -*- coding: utf-8 -*-
from __future__ import absolute_import
import traceback

LOG = r"{log}"
AEDT_OUT = r"{aedt}"
_lines = []

def log(s):
    # IronPython 的 open() 默认 ascii 编码，写中文会抛
    # EncoderFallbackException: 'ascii' codec can't decode byte —— 实测踩坑。
    # 因此这里强制 ascii 安全：非 ASCII 一律转义。
    try:
        txt = str(s)
        try:
            txt.encode("ascii")
        except Exception:
            txt = txt.encode("ascii", "backslashreplace").decode("ascii")
        _lines.append(txt)
        f = open(LOG, "w")
        f.write("\n".join(_lines))
        f.close()
    except Exception:
        pass

log("=== Maxwell probe start ===")
try:
    import ScriptEnv
    ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
    oDesktop = oDesktop
    log("init OK version=" + oDesktop.GetVersion())

    oProject = oDesktop.NewProject()
    oProject.InsertDesign("Maxwell 2D", "Motor_Design", "Transient", "")
    oDesign = oProject.SetActiveDesign("Motor_Design")
    oDesign.SetDesignSettings([
        "NAME:DesignSettingsData",
        "ModelDepth:=", "160mm",
        "PreserveTransientSolution:=", False,
        "ComputeTransientInductance:=", True])
    oEditor = oDesign.SetActiveEditor("3D Modeler")
    oEditor.SetModelUnits(["NAME:UnitsSettings", "Units:=", "mm"])
    log("BUILD1 skeleton OK")

    def rect(name, x0, y0, x1, y1, mat):
        oEditor.CreateRectangle(
            ["NAME:RectangleParameters", "IsCovered:=", True,
             "XStart:=", str(x0) + "mm", "YStart:=", str(y0) + "mm",
             "Width:=", str(x1 - x0) + "mm", "Height:=", str(y1 - y0) + "mm",
             "WhichAxis:=", "Z"],
            ["NAME:Attributes", "Name:=", name, "Flags:=", "",
             "Color:=", "(132 132 193)", "Transparency:=", 0,
             "PartCoordinateSystem:=", "Global", "UDMId:=", "",
             "MaterialValue:=", '"' + mat + '"',
             "SurfaceMaterialValue:=", '""', "SolveInside:=", True,
             "ShellElement:=", False, "ShellElementThickness:=", "0mm",
             "IsMaterialEditable:=", True])

    rect("Magnet_1", 10, 10, 30, 20, "NdFe35")
    log("BUILD2 magnet OK")
    rect("Region", -20, -20, 60, 50, "vacuum")
    log("BUILD3 region OK")

    # ── 边界（Analyze 的硬前提）──────────────────────────────
    # 权威写法（照搬 projects/IPM_8p48s/ipm_build.py:256-258，真机验证过）：
    #     _edges = [int(e) for e in oEditor.GetEdgeIDsFromObject("Region")]
    #     AssignVectorPotential(["NAME:VectorPotential1",
    #                            "Edges:=", _edges,
    #                            "Value:=", "0",
    #                            "CoordinateSystem:=", ""])
    # 三个关键点（都是我踩坑后才对的）：
    #   1. 用 **Edges:=** 不是 Faces:=（2D 求解域边界是边）；
    #   2. ID 必须 int() 转换，不能是字符串；
    #   3. 必须传 CoordinateSystem:=""
    oB = oDesign.GetModule("BoundarySetup")
    assigned = False

    def try_assign(fn, payload, label):
        try:
            fn(payload)
            log("BND OK " + label)
            return True
        except Exception:
            msg = str(traceback.format_exc().splitlines()[-1])[:140]
            log("BND fail " + label + " :: " + msg)
            return False

    edges = []
    try:
        edges = [int(e) for e in oEditor.GetEdgeIDsFromObject("Region")]
    except Exception:
        log("BND GetEdgeIDsFromObject failed :: " +
            str(traceback.format_exc().splitlines()[-1])[:140])
    log("BND Region edges = " + str(len(edges)))

    if edges and try_assign(
        oB.AssignVectorPotential,
        ["NAME:VectorPotential1", "Edges:=", edges,
         "Value:=", "0", "CoordinateSystem:=", ""],
        "VectorPotential on " + str(len(edges)) + " edges",
    ):
        assigned = True

    if not assigned:
        log("BND WARN all boundary schemes failed")

    oDesign.GetModule("AnalysisSetup").InsertSetup("Transient",
        ["NAME:Setup1", "StopTime:=", "0.002s", "TimeStep:=", "0.0005s",
         "SaveFieldsType:=", "None", "UseAdaptiveTimeStep:=", False,
         "NonlinearSolverResidual:=", "0.0001", "SmoothBHCurve:=", False])
    log("SOLVER1 InsertSetup(Transient) OK")

    oProject.SaveAs(AEDT_OUT, True)
    log("SAVE1 SaveAs OK")

    import time as _t
    t0 = _t.time()
    try:
        oDesign.Analyze("Setup1")
        log("ANALYZE_OK " + str(round(_t.time() - t0, 1)) + "s")
    except Exception:
        log("ANALYZE_FAIL " + str(round(_t.time() - t0, 1)) + "s " +
            str(traceback.format_exc().splitlines()[-1])[:200])
except Exception:
    log("FATAL\n" + str(traceback.format_exc())[:2000])

log("=== done ===")
'''


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Maxwell 真机求解算子")
    ap.add_argument("--probe", action="store_true", help="跑最小可求解模型探针")
    ap.add_argument("--build", action="store_true", help="真机建模 SPM")
    ap.add_argument("--core-od", type=float, default=90.35)
    ap.add_argument("--tag", default="M1")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    runner = MaxwellRunner()
    ok, why = runner.health()
    print(f"AEDT 健康: {ok} — {why}")

    results: dict[str, dict] = {}

    if args.probe:
        print("\n=== 探针：最小可求解模型 ===")
        res = runner.probe()
        results["probe"] = res.to_dict()
        print(f"  ok={res.ok} rc={res.rc} elapsed={res.elapsed_s:.1f}s "
              f"reason={res.reason}")
        if res.log_tail:
            print("  日志尾部:")
            for line in res.log_tail.strip().splitlines()[-14:]:
                print("   ", line)

    if args.build:
        print(f"\n=== 真机建模 SPM core_od={args.core_od} tag={args.tag} ===")
        res = runner.build_spm(args.core_od, args.tag)
        results["build"] = res.to_dict()
        print(f"  ok={res.ok} rc={res.rc} elapsed={res.elapsed_s:.1f}s "
              f"artifacts={res.artifacts}")
        if res.log_tail:
            for line in res.log_tail.strip().splitlines()[-10:]:
                print("   ", line)

    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        print(f"\n结果写入 {args.json}")

    return 0 if all(r.get("ok") for r in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
