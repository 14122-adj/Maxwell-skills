#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Maxwell 侧黑盒验证器（适配器模式，2026-11-29 新增）。

红线
----
**绝不** import 老模块的求解/建模逻辑，**绝不**复制判据算法。只做两件事：
  1. 以子进程方式调用 ``projects/IPM_8p48s/spm_skew_slices.py --post``；
  2. 读回它写出的 JSON，转成 ``ValidationResult``。

为什么用子进程而不是 import
--------------------------
``spm_skew_slices.py`` 在成功收尾处 ``print("  ✔ %s" % path)``，在 GBK 控制台
下会抛 ``UnicodeEncodeError``（本次实测触发）。子进程方式让我们用
``PYTHONIOENCODING=utf-8`` 规避，**无需改动老代码**——改它就是破红线。

离线 vs 真机
------------
``mode="offline-post"`` 复用 ``D:/ANSYS_Run/csv_spm_m3_*/`` 已归档 CSV，
秒级完成，适合 CI 门禁。
``mode="fresh-run"`` 会真正驱动 ansysedt 重算 401 点 × 3 切片（约 1 小时），
仅供 Phase 3 终验使用。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .models import ValidationResult, evaluate_four_criteria

REPO_ROOT = Path(__file__).resolve().parents[2]
SKEW_SCRIPT = REPO_ROOT / "projects" / "IPM_8p48s" / "spm_skew_slices.py"
RESULTS_DIR = REPO_ROOT / "projects" / "results" / "ipm8p48s"

# 冻结基线的黄金数值（来源：projects/results/ipm8p48s/
# spm_m3_skew_spm_t045_skew075.json，2026-11-27 I34 CLOSED）。
# 口径声明（2026-12-01 I43）：GOLDEN 只作**数值复现基准**（验证双轨桥接/--post
# 后处理链路是否逐位复现冻结基线），**不作几何性能基准**。该基线为旧槽型
# t=0.45/cps=10，A 方案（Bs1=1.0/Hs2=16.5/yoke_min=12.0）几何已变更，
# 不得用 GOLDEN 数值论证 A 方案的转矩/脉动性能；后者须引用 I40 新槽型实测。
GOLDEN_CASE = "spm_t045_skew075"
GOLDEN = {
    "t_avg_nm": 25.0004,
    "pp_pct": 3.6022,
    "main_harmonic_pct": 1.0432,
    "jump_pct": 1.6277,
}
GOLDEN_TOL_ABS = 0.1          # T_avg 允许 ±0.1 N·m
GOLDEN_TOL_REL_PCT = 0.1      # 其余三项允许 ±0.1%

# 已归档的 Maxwell 斜槽证据（case_id → 证据描述）。
# 只有这里登记过的 case 才能做「离线复算判定」；其余必须真机跑 401 点。
# **新增条目必须来自真实求解结果，不得手填。**
# 每条必须带全参数：--post 会用这些参数重算并生成 CSV 目录名，
# 参数错一个就会找不到 CSV（实测踩坑）。
# 2026-12-01 I43：5 组全部标 stale=True —— 本 dict 登记的 case 均为
# **A 方案前旧槽型**（Bs1=1.5/Hs2=13.5/yoke=15）求解结果。A 方案几何已变，
# 这些 JSON 只能用于「数值复现/回归」，不得当 A 方案几何性能引用。
# 2026-12-02 I44：5 组 A 方案新槽型证据已全部真机重跑（每片 401 点 × 3 切片），
# 通过各条目的 `ascheme_case` 字段指向；旧 `case` 仍指旧槽型 JSON 并保持
# stale=True（回归/复现用途，不得当 A 方案性能）。A 方案取证一律用 ascheme_case。
KNOWN_EVIDENCE: dict[str, dict] = {
    "t045_cps10": {
        "case": "spm_t045_skew075",   # 冻结基线，I34 CLOSED
        "core_od": 90.75, "cps": 10, "imax": 13.856,
        "stale": True,
        "ascheme_case": "spm_t045_cps10_skew075_ascheme",  # I44 A 方案新槽型证据
    },
    "t065_cps8": {
        "case": "spm_t065c8_skew075",  # I35 新基线（旧槽型口径）
        "core_od": 90.35, "cps": 8, "imax": 13.978,
        "stale": True,
        "ascheme_case": "spm_t065c8_skew075_ascheme",  # I44 A 方案新槽型证据
    },
    # ── 2026-11-29 新增：真机 401 点 × 3 切片，四组补齐矩阵 ──
    # 数据来源全部是真机 FEA（ANALYZE_OK + Normal completion），非解析推导；
    # 但均为 A 方案前旧槽型，2026-12-01 起统一标 stale=True。
    "t065_cps10": {
        "case": "spm_t065cps10_skew075",
        "core_od": 90.35, "cps": 10, "imax": 11.182,
        "stale": True,
        "ascheme_case": "spm_t065cps10_skew075_ascheme",  # I44 A 方案新槽型证据
    },
    "t090_cps8": {
        "case": "spm_t090cps8_skew075",
        "core_od": 89.85, "cps": 8, "imax": 11.993,
        "stale": True,
        "ascheme_case": "spm_t090cps8_skew075_ascheme",  # I44 A 方案新槽型证据
    },
    "t090_cps10": {
        "case": "spm_t090cps10_skew075",
        "core_od": 89.85, "cps": 10, "imax": 9.594,
        "stale": True,
        "ascheme_case": "spm_t090cps10_skew075_ascheme",  # I44 A 方案新槽型证据
    },
}


def evidence_case_for(case_id: str) -> dict | None:
    """把 ScanCase.case_id 映射到已归档证据的描述。无证据返回 None。"""
    return KNOWN_EVIDENCE.get(case_id)


@dataclass
class PostrunParams:
    """调用 spm_skew_slices.py --post 所需的全部参数。"""

    case: str
    skew: float = 0.75
    core_od: float = 90.75
    pole_arc: float = 0.90
    cps: int = 10
    imax: float = 13.856


class MaxwellValidator:
    """既有 Maxwell 资产的黑盒包装。"""

    def __init__(self, python_exe: str | None = None, timeout_s: int = 600):
        self.python_exe = python_exe or sys.executable
        self.timeout_s = timeout_s

    # ── 底层：子进程调用 + JSON 读回 ───────────────────────────────
    def _run_post(self, p: PostrunParams) -> tuple[int, str, str]:
        """跑一次 --post，返回 (rc, stdout, stderr)。"""
        if not SKEW_SCRIPT.is_file():
            return 127, "", f"脚本不存在: {SKEW_SCRIPT}"

        cmd = [
            self.python_exe,
            str(SKEW_SCRIPT),
            "--post",
            "--case", p.case,
            "--skew", str(p.skew),
            "--core-od", str(p.core_od),
            "--pole-arc", str(p.pole_arc),
            "--cps", str(p.cps),
            "--imax", str(p.imax),
        ]
        env = dict(os.environ)
        # 老脚本末尾的 ✔ 在 GBK 下会崩；用 utf-8 规避而不改老代码。
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(SKEW_SCRIPT.parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                env=env,
            )
            return proc.returncode, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired:
            return 124, "", f"超时 >{self.timeout_s}s"
        except Exception as exc:                     # noqa: BLE001
            return 125, "", f"{type(exc).__name__}: {exc}"

    def _read_result_json(self, case: str) -> dict | None:
        path = RESULTS_DIR / f"spm_m3_skew_{case}.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:                            # noqa: BLE001
            return None

    # ── 对外：验证一个既有 case ────────────────────────────────────
    def validate_existing_case(
        self,
        p: PostrunParams,
        mode: str = "offline-post",
        allow_writes: bool = False,
    ) -> ValidationResult:
        """复算并判读一个已存在的 case。

        Parameters
        ----------
        mode : "offline-post" 只读已归档 CSV；"fresh-run" 未实现（Phase 3）
        allow_writes : 是否允许覆盖 results/ 下的 JSON。默认 False，
                       此时若目标 case 已存在则**不重算**，直接读现有 JSON，
                       以免污染冻结基线文件。
        """
        json_path = RESULTS_DIR / f"spm_m3_skew_{p.case}.json"

        if mode == "fresh-run":
            return ValidationResult(
                case_id=p.case,
                verdict="ERROR",
                source="maxwell:fresh-run",
                reason="fresh-run 尚未实现（Phase 3 任务）；当前仅支持 offline-post",
            )

        if mode != "offline-post":
            return ValidationResult(
                case_id=p.case,
                verdict="ERROR",
                reason=f"未知 mode: {mode}",
            )

        # 不写模式且文件已存在 → 直接读，不动冻结资产。
        if not allow_writes and json_path.is_file():
            data = self._read_result_json(p.case)
            if data is not None:
                return self._to_result(p.case, data, source="maxwell:offline-post(readonly)")

        rc, out, err = self._run_post(p)

        data = self._read_result_json(p.case)
        if data is None:
            return ValidationResult(
                case_id=p.case,
                verdict="ERROR",
                source="maxwell:offline-post",
                reason=(
                    f"rc={rc}，未产出结果 JSON。\n"
                    f"stdout尾: {out[-500:]}\nstderr尾: {err[-500:]}"
                ),
                evidence_paths=[str(json_path)],
            )

        return self._to_result(p.case, data, source="maxwell:offline-post")

    @staticmethod
    def _to_result(case_id: str, data: dict, source: str) -> ValidationResult:
        tq = data.get("torque", {})
        t_avg = tq.get("t_avg_nm")
        pp = tq.get("pp_pct")
        h = tq.get("main_harmonic_pct")
        j = tq.get("jump_max_pct")

        if None in (t_avg, pp, h, j):
            return ValidationResult(
                case_id=case_id,
                verdict="ERROR",
                source=source,
                reason=f"结果 JSON 缺字段: torque={tq}",
            )

        # 用本包的独立判定，同时保留原始 checks 以便与老模块交叉校验
        own_checks = evaluate_four_criteria(t_avg, pp, h, j)
        verdict = "PASS" if all(c["status"] == "PASS" for c in own_checks) else "FAIL"

        return ValidationResult(
            case_id=case_id,
            t_avg_nm=t_avg,
            pp_pct=pp,
            main_harmonic_pct=h,
            main_harmonic_order=tq.get("main_harmonic_order"),
            jump_pct=j,
            checks=own_checks,
            verdict=verdict,
            source=source,
            evidence_paths=[str(RESULTS_DIR / f"spm_m3_skew_{case_id}.json")],
        )

    # ── Track B 黄金回归 ──────────────────────────────────────────
    def validate_trackB_golden(self) -> ValidationResult:
        """强制走老架构复算冻结基线，用于双轨门禁的 B 轨。

        只读模式：若基线 JSON 已在库中则直接读取，不重算、不覆盖。
        这样 CI 秒级完成，且绝不产生对冻结文件的写入。
        """
        p = PostrunParams(case=GOLDEN_CASE)
        return self.validate_existing_case(p, mode="offline-post", allow_writes=False)

    def validate_case_by_evidence(self, case_id: str) -> ValidationResult:
        """按 case_id 找已归档证据并判定。

        找不到证据时返回 ``verdict="PENDING_FEA"``，**不是** ERROR —— 因为
        这不是失败，而是「还没跑真机」。区分这两者很重要：把待执行标成
        失败会掩盖真实进度，把失败标成待执行会掩盖缺陷。
        """
        ev = evidence_case_for(case_id)
        if ev is None:
            return ValidationResult(
                case_id=case_id,
                verdict="PENDING_FEA",
                source="maxwell:offline-post",
                reason=(
                    "该 case 没有已归档的 Maxwell 斜槽证据；"
                    "需真机跑 401 点 × 3 切片（Phase 3 真机任务）"
                ),
            )

        evidence_name = ev["case"]
        res = self.validate_existing_case(
            PostrunParams(
                case=evidence_name,
                core_od=ev["core_od"],
                cps=ev["cps"],
                imax=ev["imax"],
            ),
            mode="offline-post",
            allow_writes=False,
        )
        # case_id 保留调用方的逻辑 id，但记录证据名
        res.case_id = case_id
        res.evidence_paths = [
            str(RESULTS_DIR / f"spm_m3_skew_{evidence_name}.json")
        ]
        return res

    def assert_golden(self, res: ValidationResult) -> list[str]:
        """把结果与冻结黄金值比对，返回问题列表（空=通过）。"""
        problems: list[str] = []
        if res.verdict == "ERROR":
            return [f"Track B 复算失败: {res.reason}"]
        if res.verdict != "PASS":
            problems.append(f"Track B 四项判据未全 PASS: {res.checks}")

        pairs = [
            ("t_avg_nm", res.t_avg_nm, GOLDEN["t_avg_nm"], GOLDEN_TOL_ABS),
            ("pp_pct", res.pp_pct, GOLDEN["pp_pct"], None),
            ("main_harmonic_pct", res.main_harmonic_pct, GOLDEN["main_harmonic_pct"], None),
            ("jump_pct", res.jump_pct, GOLDEN["jump_pct"], None),
        ]
        for name, got, want, abs_tol in pairs:
            if got is None:
                problems.append(f"{name} 缺失（期望 {want}）")
                continue
            if abs_tol is not None:
                if abs(got - want) > abs_tol:
                    problems.append(f"{name}={got} 偏离黄金值 {want} ±{abs_tol}")
            else:
                rel = abs(got - want) / abs(want) * 100.0 if want else 1e9
                if rel > GOLDEN_TOL_REL_PCT:
                    problems.append(
                        f"{name}={got} 偏离黄金值 {want} 达 {rel:.4f}%（上限 {GOLDEN_TOL_REL_PCT}%）"
                    )
        return problems


def main(argv: list[str] | None = None) -> int:
    """CLI：跑 Track B 黄金回归，打印结果。"""
    import argparse

    ap = argparse.ArgumentParser(description="Track B 黄金回归（Maxwell 冻结基线）")
    ap.add_argument("--case", default=GOLDEN_CASE)
    ap.add_argument("--allow-writes", action="store_true",
                    help="允许重算并覆盖 results/ 下的 JSON（默认禁止）")
    args = ap.parse_args(argv)

    v = MaxwellValidator()
    if args.case == GOLDEN_CASE and not args.allow_writes:
        res = v.validate_trackB_golden()
        problems = v.assert_golden(res)
    else:
        res = v.validate_existing_case(
            PostrunParams(case=args.case), allow_writes=args.allow_writes
        )
        problems = [] if res.verdict == "PASS" else [res.verdict]

    print("=" * 70)
    print(f"Track B case={res.case_id} source={res.source} verdict={res.verdict}")
    print(f"  T_avg={res.t_avg_nm}  pp={res.pp_pct}%  "
          f"h{res.main_harmonic_order}={res.main_harmonic_pct}%  jump={res.jump_pct}%")
    for c in res.checks:
        print(f"  [{c['status']}] {c['name']:<26} {c['value']}")
    if problems:
        print("\nGOLDEN-CHECK-FAIL：")
        for p in problems:
            print("  " + p)
        return 1
    print("\nGOLDEN-CHECK-OK：与冻结基线一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
