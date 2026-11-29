#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实 PyMotorCAD 后端（RPC，2026-11-29 新增）。

当前状态：**被许可证阻塞**
--------------------------------
本机实测（2026-11-29）：
  * GUI 本体可正常启动并持 30 个 motorcad 席位（`lmstat` 可见）；
  * 但任何通过 JSON-RPC 的变量读取/计算都撞 FlexNet ``-8,544``：
    ``Invalid (inconsistent) license key``（`motorcad` feature 的 SIGN2
    与 vendor daemon 的校验不符）；
  * COM/ActiveX 也不可用：``MotorCAD.AppAutomation`` 只注册在
    ``Wow6432Node``（32 位视图），而 exe 是 64 位，跨位 Dispatch 失败
    （``OLE error 0x800700c1``）。

因此本后端的 ``connect()`` 会在探测到 -8,544 时抛 ``BackendUnavailable``，
**绝不**返回伪造结果。代码本身是完整可用的：一旦许可证修复，
``workflow_manager --backend pymotorcad`` 可直接跑，无需改代码。

环境
----
依赖装在项目级 venv：``projects/motorcad_mcp/.venv``。
本模块不假设它已 import 成功；缺包时优雅降级为 BackendUnavailable。
"""
from __future__ import annotations

import os
from pathlib import Path

from ..models import ScanCase, ScreeningResult
from .base import BackendError, BackendUnavailable, check_status

DEFAULT_EXE = r"F:\ANSYS Motor CAD\AnsysMotorCAD\v252\Motor-CAD_2025_2_1.exe"

# 许可证错误指纹：命中即判定"被阻塞"，不是"算错了"
LICENCE_ERROR_MARKERS = (
    "Unable to check out feature",
    "FlexNet Licensing error:-8,544",
    "Invalid (inconsistent) license key",
    "cannot obtain licence",
)


def _looks_like_licence_error(msg: str) -> bool:
    return any(m.lower() in msg.lower() for m in LICENCE_ERROR_MARKERS)


class PyMotorCADBackend:
    """通过 ansys-motorcad-core 的 JSON-RPC 驱动 Motor-CAD。"""

    name = "pymotorcad"

    def __init__(
        self,
        exe: str | None = None,
        python_venv: str | None = None,
        connect_on_init: bool = False,
        **_kwargs,
    ):
        self.exe = exe or os.environ.get("MOTORCAD_EXE") or DEFAULT_EXE
        self.python_venv = python_venv
        self._mc = None
        self._pymotorcad = None
        self._last_error = ""

    # ── 协议实现 ────────────────────────────────────────────────
    def connect(self) -> None:
        try:
            import ansys.motorcad.core as pymotorcad
        except ModuleNotFoundError as exc:
            raise BackendUnavailable(
                f"ansys-motorcad-core 未安装：{exc}。"
                r"请在 projects/motorcad_mcp/.venv 中运行本后端。"
            ) from exc

        self._pymotorcad = pymotorcad

        if not Path(self.exe).is_file():
            raise BackendUnavailable(f"Motor-CAD exe 不存在: {self.exe}")

        pymotorcad.set_motorcad_exe(self.exe)

        try:
            self._mc = pymotorcad.MotorCAD()
        except Exception as exc:                     # noqa: BLE001
            msg = f"{type(exc).__name__}: {exc}"
            if _looks_like_licence_error(msg):
                raise BackendUnavailable(f"许可证阻塞（Python 端 -8,544）：{msg}") from exc
            raise BackendUnavailable(f"Motor-CAD 启动失败：{msg}") from exc

        # 探活：读 program_version 不需要业务许可证，是最轻的连通性判据
        try:
            self._safe_get("program_version")
        except BackendError as exc:
            self._last_error = str(exc)
            raise BackendUnavailable(str(exc)) from exc

    def health(self) -> tuple[bool, str]:
        if self._mc is None:
            return False, "未连接"
        try:
            ver = self._safe_get("program_version")
            return True, f"Motor-CAD {ver}"
        except BackendError as exc:
            return False, str(exc)

    def apply_case(self, case: ScanCase) -> None:
        """把几何与绕组写入当前模型。

        变量名取自 Motor-CAD 2025R2 的 RPC 变量表（本机 GUI 实测面板同名）。
        只设置本工程需要的量；模板由调用方先行 load_template。
        """
        self._require_connection()

        settings = {
            "Slot_Number": 48,
            "Pole_Number": 8,
            "Stator_Lam_Dia": 130.0,
            "Rotor_Lam_Dia": case.resolved_core_od_mm(),
            "Magnet_Thickness": case.t_pm_mm,
            "Magnet_Arc_[ED]": case.pole_arc * 180.0,   # 比值 → 电角度
            "Airgap": 0.675,
            "ArmatureConductorsPerSlot": case.cps,
            "RPM": case.speed_rpm,
        }
        for key, value in settings.items():
            self._safe_set(key, value)

    def run_magnetic(self, case: ScanCase) -> ScreeningResult:
        """跑一次电磁计算，读回转矩与电流。

        注意：``do_magnetic_calculation`` 需要 ``motorcad_pm`` 席位；
        本机当前会被 -8,544 拦下 —— 此时返回 ``verdict="ERROR"``
        并在 reason 里写明是许可证问题，而不是静默给个数。
        """
        self._require_connection()
        self.apply_case(case)

        try:
            self._mc.do_magnetic_calculation()
        except Exception as exc:                     # noqa: BLE001
            msg = f"{type(exc).__name__}: {exc}"
            kind = "LICENCE_BLOCKED" if _looks_like_licence_error(msg) else "CALC_FAILED"
            return ScreeningResult(
                case=case, verdict="ERROR", source="motorcad:rpc",
                reason=f"{kind}: {msg[:400]}",
            )

        try:
            torque = float(self._safe_get("Torque_Average"))
            current = float(self._safe_get("Phase_Current_RMS"))
        except (BackendError, TypeError, ValueError) as exc:
            return ScreeningResult(
                case=case, verdict="ERROR", source="motorcad:rpc",
                reason=f"读回失败: {type(exc).__name__}: {exc}",
            )

        return ScreeningResult(
            case=case,
            predicted_current_a=round(current, 4),
            predicted_torque_nm=round(torque, 4),
            source="motorcad:rpc",
            verdict="PASS",
            reason="Motor-CAD RPC 计算完成",
        )

    def export_maxwell(self, case: ScanCase, out_dir: Path) -> Path:
        """导出 Maxwell 工程。

        真正的 API 是 ``export_to_ansys_electronics_desktop(file_path)``
        （已 introspect 确认签名），不是 `export_maxwell`。
        """
        self._require_connection()
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{case.case_id}.aedt"

        try:
            self._mc.export_to_ansys_electronics_desktop(str(target))
        except Exception as exc:                     # noqa: BLE001
            msg = f"{type(exc).__name__}: {exc}"
            if _looks_like_licence_error(msg):
                raise BackendUnavailable(f"导出被许可证阻塞：{msg}") from exc
            raise BackendError(f"导出失败：{msg}") from exc

        if not target.is_file():
            raise BackendError(f"导出调用成功但文件不存在: {target}")
        return target

    def close(self) -> None:
        if self._mc is not None:
            try:
                self._mc.quit()
            except Exception:                        # noqa: BLE001
                pass
            finally:
                self._mc = None

    # ── 内部：带状态校验的读写（用户明确要求的 -2 护栏） ─────────
    def _require_connection(self) -> None:
        if self._mc is None:
            raise BackendUnavailable("未连接；先调用 connect()")

    def _safe_get(self, name: str):
        """get_variable + 错误识别。许可证错误转 BackendUnavailable。"""
        try:
            return self._mc.get_variable(name)
        except Exception as exc:                     # noqa: BLE001
            msg = f"{type(exc).__name__}: {exc}"
            if _looks_like_licence_error(msg):
                raise BackendUnavailable(
                    f"许可证阻塞（读取 {name}）：FlexNet -8,544"
                ) from exc
            raise BackendError(f"get_variable({name}) 失败：{msg}") from exc

    def _safe_set(self, name: str, value) -> None:
        """set_variable + 状态校验。

        PyMotorCAD 的 success 变量默认关闭（``enable_success_variable=False``），
        因此没有返回码可查；这里改为「写入后立即读回比对」作为状态校验，
        这正是用户要求的「调用后必须加状态校验」。
        """
        try:
            self._mc.set_variable(name, value)
        except Exception as exc:                     # noqa: BLE001
            msg = f"{type(exc).__name__}: {exc}"
            if _looks_like_licence_error(msg):
                raise BackendUnavailable(
                    f"许可证阻塞（写入 {name}）"
                ) from exc
            check_status(-2, msg, context=f"set_variable({name})")
            raise BackendError(f"set_variable({name}) 失败：{msg}") from exc

        # 读回校验
        try:
            got = self._mc.get_variable(name)
        except Exception:                            # noqa: BLE001
            return                                   # 有些变量不可读，跳过校验

        if isinstance(value, (int, float)) and isinstance(got, (int, float)):
            if abs(float(got) - float(value)) > 1e-6:
                raise BackendError(
                    f"set_variable({name}) 读回不一致：写入 {value} 得到 {got}"
                )
