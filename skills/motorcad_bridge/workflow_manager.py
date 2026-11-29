#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工作流主控（状态机 + 状态文件 + 统一日志，2026-11-29 新增）。

四阶段
------
Phase 1  SCREENING   Motor-CAD 快速扫描（宏观筛选）
Phase 2  EXPORTING   导出 .aedt，交接材料与绕组
Phase 3  VALIDATING  Maxwell 高保真终验（四项硬指标）
Phase 4  FEEDBACK    峰峰超标反哺下一轮扫描

状态流转
--------
::

    PENDING → SCREENING → SCREENED ─┬→ REJECTED
                                    └→ EXPORTING → EXPORTED
                                                  → VALIDATING → PASSED
                                                               → FAILED → FEEDBACK

产物
----
* ``workflow_state.json`` —— 每个 case 的状态与每步历史
* ``logs/YYYYMMDD_workflow.log`` —— 全部运行日志（避免黑盒）

双轨门禁
--------
``run()`` 在**做任何事之前**先跑 Track B 黄金回归（老 Maxwell 架构），
不通过就直接拒绝执行。这是用户红线的机器化：新架构永远不可能在
老基线已经坏掉的情况下"看起来成功"。
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .backends import BackendError, BackendUnavailable, make_backend
from .maxwell_validator import MaxwellValidator
from .models import ScanCase, ScreeningResult, ValidationResult

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE_DIR = REPO_ROOT / "skills" / "motorcad_bridge" / "_state"
DEFAULT_LOG_DIR = REPO_ROOT / "logs"

# 阶段常量（与状态机的边一致）
ST_PENDING = "PENDING"
ST_SCREENING = "SCREENING"
ST_SCREENED = "SCREENED"
ST_REJECTED = "REJECTED"
ST_EXPORTING = "EXPORTING"
ST_EXPORTED = "EXPORTED"
ST_VALIDATING = "VALIDATING"
ST_PASSED = "PASSED"
ST_FAILED = "FAILED"
ST_FEEDBACK = "FEEDBACK"
ST_ERROR = "ERROR"


# ────────────────────────────────────────────────────────────────────
#  日志
# ────────────────────────────────────────────────────────────────────

def _setup_logger(log_dir: Path) -> logging.Logger:
    """按 log_dir 返回独立 logger。

    关键：不用全局单例 logger。若多个 WorkflowManager 指向不同 log_dir
    （测试里极常见），单例会导致 handler 只挂在第一个目录上，后续实例
    的日志写不进去。这里用 log_dir 派生的名字天然隔离。
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    logfile = log_dir / f"{stamp}_workflow.log"

    name = f"motorcad_bridge.{log_dir.resolve()}"
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        fh = logging.FileHandler(logfile, encoding="utf-8")
        fh.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"
        ))
        logger.addHandler(fh)

        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("%(levelname)-7s %(message)s"))
        logger.addHandler(sh)
    return logger


# ────────────────────────────────────────────────────────────────────
#  状态记录
# ────────────────────────────────────────────────────────────────────

@dataclass
class CaseState:
    case_id: str
    case: ScanCase
    state: str = ST_PENDING
    screening: dict[str, Any] | None = None
    validation: dict[str, Any] | None = None
    aedt_path: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""

    def transition(self, new_state: str, **detail: Any) -> None:
        self.history.append({
            "ts": datetime.now().isoformat(timespec="seconds"),
            "from": self.state,
            "to": new_state,
            "detail": detail,
        })
        self.state = new_state

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "case": self.case.to_dict(),
            "state": self.state,
            "screening": self.screening,
            "validation": self.validation,
            "aedt_path": self.aedt_path,
            "error": self.error,
            "history": self.history,
        }


class WorkflowManager:
    """四阶段电机设计筛选工作流。"""

    def __init__(
        self,
        backend: str = "mock",
        state_dir: Path | str | None = None,
        log_dir: Path | str | None = None,
        export_dir: Path | str | None = None,
        require_trackB: bool = True,
        backend_kwargs: dict[str, Any] | None = None,
    ):
        self.backend_kind = backend
        self.state_dir = Path(state_dir) if state_dir else DEFAULT_STATE_DIR
        self.log_dir = Path(log_dir) if log_dir else DEFAULT_LOG_DIR
        self.export_dir = Path(export_dir) if export_dir else self.state_dir / "exported"
        self.require_trackB = require_trackB
        self.backend_kwargs = backend_kwargs or {}

        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.log = _setup_logger(self.log_dir)

        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.state_path = self.state_dir / "workflow_state.json"
        self.cases: dict[str, CaseState] = {}
        self.backend = None
        self._backend_ready = False
        self.trackB: ValidationResult | None = None
        self.feedback: list[dict[str, Any]] = []

    # ── 后端生命周期 ─────────────────────────────────────────────
    def ensure_backend(self) -> Any:
        """惰性构造后端。各 phase 可独立调用（便于测试与分步执行）。"""
        if self._backend_ready and self.backend is not None:
            return self.backend

        self.backend = make_backend(self.backend_kind, **self.backend_kwargs)
        self.backend.connect()
        ok, why = self.backend.health()
        self.log.info("后端就绪：%s — %s", self.backend.name, why)
        self._backend_ready = True
        return self.backend

    # ── 状态持久化 ───────────────────────────────────────────────
    def save_state(self) -> None:
        payload = {
            "run_id": self.run_id,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "git_tag": "v1.0_maxwell_stable",
            "backend": self.backend_kind,
            "track_b": (self.trackB.to_dict() if self.trackB else None),
            "cases": [c.to_dict() for c in self.cases.values()],
            "feedback": self.feedback,
        }
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        tmp.replace(self.state_path)

    # ── 门禁 ─────────────────────────────────────────────────────
    def gate_trackB(self) -> bool:
        """双轨门禁 B：老 Maxwell 架构必须先把冻结基线跑对。"""
        self.log.info("=" * 68)
        self.log.info("GATE  Track B 黄金回归（老架构，只读）")
        validator = MaxwellValidator()
        try:
            res = validator.validate_trackB_golden()
        except Exception as exc:                     # noqa: BLE001
            self.log.error("Track B 执行异常: %s", exc)
            self.trackB = ValidationResult(
                case_id="trackB", verdict="ERROR",
                reason=f"{type(exc).__name__}: {exc}",
            )
            return False

        self.trackB = res
        problems = validator.assert_golden(res)

        if problems:
            self.log.error("Track B 未通过：")
            for p in problems:
                self.log.error("  %s", p)
            return False

        self.log.info("Track B PASS  T_avg=%s N·m  pp=%s%%  h%s=%s%%  jump=%s%%",
                      res.t_avg_nm, res.pp_pct, res.main_harmonic_order,
                      res.main_harmonic_pct, res.jump_pct)
        return True

    def close(self) -> None:
        """释放后端与日志句柄。

        必须调用（或配合 ``with`` 使用）：Windows 上 FileHandler 不关闭
        会锁住日志文件，导致临时目录无法删除（实测 PermissionError）。
        """
        try:
            if self.backend is not None:
                self.backend.close()
        except Exception:                            # noqa: BLE001
            pass
        self._backend_ready = False

        for h in list(self.log.handlers):
            try:
                h.close()
                self.log.removeHandler(h)
            except Exception:                        # noqa: BLE001
                pass

    def __enter__(self) -> WorkflowManager:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # ── Phase 1 ──────────────────────────────────────────────────
    def phase1_screen(self, cases: Iterable[ScanCase]) -> None:
        self.log.info("=" * 68)
        self.log.info("PHASE 1  Motor-CAD 快速扫描（backend=%s）", self.backend_kind)

        self.ensure_backend()

        for case in cases:
            cs = CaseState(case_id=case.case_id, case=case)
            self.cases[case.case_id] = cs
            cs.transition(ST_SCREENING)

            try:
                res = self.backend.run_magnetic(case)
            except BackendUnavailable as exc:
                res = ScreeningResult(case=case, verdict="ERROR",
                                      source=f"{self.backend_kind}:unavailable",
                                      reason=str(exc))
            except BackendError as exc:
                res = ScreeningResult(case=case, verdict="ERROR",
                                      source=self.backend_kind, reason=str(exc))
            except Exception as exc:                 # noqa: BLE001
                res = ScreeningResult(
                    case=case, verdict="ERROR", source=self.backend_kind,
                    reason=f"{type(exc).__name__}: {exc}",
                )

            cs.screening = res.to_dict()

            if res.verdict == "ERROR":
                cs.error = res.reason
                cs.transition(ST_ERROR, reason=res.reason)
                self.log.error("  %-12s ERROR  %s", cs.case_id, res.reason[:160])
            elif res.verdict == "FAIL_TEMP":
                cs.transition(ST_REJECTED, reason=res.reason)
                self.log.warning("  %-12s REJECT %s", cs.case_id, res.reason[:160])
            else:
                cs.transition(ST_SCREENED, verdict=res.verdict)
                self.log.info(
                    "  %-12s SCREENED  I=%.3f A  BEMF=%.2f V  T=%.3f N·m  ΔT≈%.1f K  %s",
                    cs.case_id,
                    res.predicted_current_a or 0.0,
                    res.bemf_rms_v or 0.0,
                    res.predicted_torque_nm or 0.0,
                    res.winding_temp_rise_k or 0.0,
                    res.verdict,
                )

            self.save_state()

    # ── Phase 2 ──────────────────────────────────────────────────
    def phase2_export(self, top_n: int = 3) -> None:
        self.log.info("=" * 68)
        self.log.info("PHASE 2  导出候选（top %d）", top_n)

        candidates = [c for c in self.cases.values()
                      if c.state in (ST_SCREENED,)]
        # 排序：优先 PASS，再按电流接近 10–15 A 区间（用户的易控目标）
        def rank(c: CaseState):
            cur = (c.screening or {}).get("predicted_current_a") or 1e9
            in_band = 10.0 <= cur <= 15.0
            return ((c.screening or {}).get("verdict") != "PASS", not in_band, cur)

        candidates.sort(key=rank)

        self.ensure_backend()

        for cs in candidates[:top_n]:
            cs.transition(ST_EXPORTING)
            try:
                path = self.backend.export_maxwell(cs.case, self.export_dir)
                cs.aedt_path = str(path)
                cs.transition(ST_EXPORTED, aedt=str(path))
                self.log.info("  %-12s EXPORTED %s", cs.case_id, path)
            except BackendUnavailable as exc:
                # 后端不具备导出能力（如 mock）属**预期能力边界**，
                # 不是失败：退回 SCREENED，让 Phase 3 仍能用已有证据判定。
                cs.transition(ST_SCREENED, export_skipped=str(exc)[:200])
                self.log.warning("  %-12s 导出跳过（后端能力边界）：%s",
                                 cs.case_id, str(exc)[:120])
            except BackendError as exc:
                # 真正的导出失败（有几何却导不出）才记 ERROR
                cs.error = str(exc)
                cs.transition(ST_ERROR, reason=str(exc))
                self.log.error("  %-12s 导出失败：%s", cs.case_id, str(exc)[:140])
            except Exception as exc:                 # noqa: BLE001
                cs.error = f"{type(exc).__name__}: {exc}"
                cs.transition(ST_ERROR, reason=cs.error)
                self.log.error("  %-12s 导出异常：%s", cs.case_id, cs.error[:140])
            self.save_state()

    # ── Phase 3 ──────────────────────────────────────────────────
    def phase3_validate(self, validate_case_ids: Iterable[str] | None = None) -> None:
        """Maxwell 高保真终验。

        注意：只有当 case 对应**已归档的 Maxwell 证据**时才能离线判定。
        新导出的 .aedt 需要真正跑 401 点，属 Phase 3 真机任务，当前
        会被显式标记为待执行，而不是伪造一个 PASS。
        """
        self.log.info("=" * 68)
        self.log.info("PHASE 3  Maxwell 高保真终验")

        validator = MaxwellValidator()
        targets = list(validate_case_ids) if validate_case_ids else [
            c.case_id for c in self.cases.values() if c.state in (ST_EXPORTED, ST_SCREENED)
        ]

        for cid in targets:
            cs = self.cases.get(cid)
            if cs is None:
                continue
            cs.transition(ST_VALIDATING)

            res = validator.validate_case_by_evidence(cid)
            cs.validation = res.to_dict()

            if res.verdict == "PASS":
                cs.transition(ST_PASSED, t_avg=res.t_avg_nm, pp_pct=res.pp_pct)
                self.log.info("  %-12s PASSED   T_avg=%s N·m  pp=%s%%  h%s=%s%%",
                              cid, res.t_avg_nm, res.pp_pct,
                              res.main_harmonic_order, res.main_harmonic_pct)
            elif res.verdict == "PENDING_FEA":
                # 待执行 ≠ 失败；保持 SCREENED 以便后续真机补跑
                cs.transition(ST_SCREENED, note="PENDING_FEA")
                cs.error = res.reason
                self.log.warning("  %-12s PENDING_FEA（尚无真机证据）", cid)
            elif res.verdict == "ERROR":
                cs.transition(ST_ERROR, reason=res.reason)
                self.log.error("  %-12s ERROR  %s", cid, res.reason[:160])
            else:
                cs.transition(ST_FAILED, reason=res.reason)
                self.log.warning("  %-12s FAILED  %s", cid, res.reason[:140])
                self._maybe_feedback(cs, res)
            self.save_state()

    # ── Phase 4 ──────────────────────────────────────────────────
    def _maybe_feedback(self, cs: CaseState, res: ValidationResult) -> None:
        """峰峰超标 → 记录为下一轮扫描的惩罚项（不直接打回重扫）。"""
        if res.pp_pct is None or res.pp_pct <= 10.0:
            return
        entry = {
            "case_id": cs.case_id,
            "t_pm_mm": cs.case.t_pm_mm,
            "cps": cs.case.cps,
            "pole_arc": cs.case.pole_arc,
            "pp_pct": res.pp_pct,
            "penalty": {
                "next_scan_hint": "提高斜槽槽距或降低极弧",
                "excess_pct": round(res.pp_pct - 10.0, 4),
            },
            "ts": datetime.now().isoformat(timespec="seconds"),
        }
        self.feedback.append(entry)
        cs.transition(ST_FEEDBACK, pp_pct=res.pp_pct)
        self.log.info("  %-12s FEEDBACK  峰峰 %s%% 超限 %.4f pt，已记入反馈队列",
                      cs.case_id, res.pp_pct, res.pp_pct - 10.0)

    # ── 总控 ─────────────────────────────────────────────────────
    def run(
        self,
        cases: Iterable[ScanCase],
        top_n: int = 3,
        do_export: bool = True,
        do_validate: bool = True,
    ) -> dict[str, Any]:
        started = time.time()
        self.log.info("#" * 68)
        self.log.info("# Motor-CAD ⇄ Maxwell 桥接工作流  run_id=%s", self.run_id)
        self.log.info("# backend=%s  require_trackB=%s", self.backend_kind,
                      self.require_trackB)
        self.log.info("#" * 68)

        # 门禁先行：老基线坏了就什么都不做
        if self.require_trackB and not self.gate_trackB():
            self.save_state()
            self.log.error("中止：Track B 门禁未通过，拒绝执行新架构流程。")
            return self.summary(ok=False, reason="TRACK_B_GATE_FAILED")

        # 构造后端
        try:
            self.ensure_backend()
        except BackendUnavailable as exc:
            self.log.error("后端不可用：%s", exc)
            self.save_state()
            return self.summary(ok=False, reason=f"BACKEND_UNAVAILABLE: {exc}")
        except Exception as exc:                     # noqa: BLE001
            self.log.error("后端构造异常：%s", exc)
            self.save_state()
            return self.summary(ok=False, reason=f"BACKEND_ERROR: {exc}")

        try:
            self.phase1_screen(cases)
            if do_export:
                self.phase2_export(top_n=top_n)
            if do_validate:
                self.phase3_validate()
        except Exception as exc:                     # noqa: BLE001
            self.log.error("工作流异常终止：%s", traceback.format_exc())
            self.save_state()
            return self.summary(ok=False, reason=f"{type(exc).__name__}: {exc}")
        finally:
            try:
                if self.backend is not None:
                    self.backend.close()
            except Exception:                        # noqa: BLE001
                pass

        self.save_state()
        elapsed = time.time() - started
        self.log.info("完成，用时 %.1fs，state=%s", elapsed, self.state_path)
        return self.summary(ok=True)

    def summary(self, ok: bool, reason: str = "") -> dict[str, Any]:
        counts: dict[str, int] = {}
        for cs in self.cases.values():
            counts[cs.state] = counts.get(cs.state, 0) + 1
        return {
            "ok": ok,
            "reason": reason,
            "run_id": self.run_id,
            "backend": self.backend_kind,
            "track_b_pass": bool(self.trackB and self.trackB.verdict == "PASS"),
            "state_counts": counts,
            "feedback": len(self.feedback),
            "state_path": str(self.state_path),
        }


# ────────────────────────────────────────────────────────────────────
#  CLI
# ────────────────────────────────────────────────────────────────────

def _parse_matrix(spec: str) -> list[ScanCase]:
    """解析 "0.65,0.90x8,10" → 4 个 ScanCase。

    也支持 "t_pm:cps" 显式对，如 "0.65:8,0.90:10"。
    """
    if ":" in spec:
        out = []
        for part in spec.split(","):
            t, c = part.split(":")
            out.append(ScanCase(t_pm_mm=float(t), cps=int(c)))
        return out

    thicknesses, cpss = spec.split("x")
    return [
        ScanCase(t_pm_mm=float(t), cps=int(c))
        for t in thicknesses.split(",")
        for c in cpss.split(",")
    ]


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Motor-CAD ⇄ Maxwell 桥接工作流")
    ap.add_argument("--backend", default="mock",
                    choices=["mock", "pymotorcad", "gui-script", "auto"])
    ap.add_argument("--matrix", default="0.65,0.90x8,10",
                    help="扫描矩阵，默认 0.65,0.90 x 8,10（4 组）")
    ap.add_argument("--top-n", type=int, default=3)
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--no-validate", action="store_true")
    ap.add_argument("--skip-trackB", action="store_true",
                    help="跳过硬门禁（仅调试用，正式流程禁用）")
    args = ap.parse_args(argv)

    cases = _parse_matrix(args.matrix)
    mgr = WorkflowManager(
        backend=args.backend,
        require_trackB=not args.skip_trackB,
    )
    result = mgr.run(
        cases,
        top_n=args.top_n,
        do_export=not args.no_export,
        do_validate=not args.no_validate,
    )

    print()
    print("=" * 70)
    print(f"工作流结果: ok={result['ok']}  reason={result['reason'] or '-'}")
    print(f"  Track B: {'PASS' if result['track_b_pass'] else 'FAIL'}")
    print(f"  状态分布: {result['state_counts']}")
    print(f"  反馈条目: {result['feedback']}")
    print(f"  状态文件: {result['state_path']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
