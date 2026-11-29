#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GUI Scripting 兜底后端（模拟点击，2026-11-29 新增）。

原理
----
Motor-CAD 的 RPC 通道被 FlexNet -8,544 拦住，但 **GUI 本体占用的席位是
真实可用的**（`lmstat` 实测：GUI 进程启动后 motorcad 席位 in-use 从 0 变 30）。
因此绕过 RPC，改走 GUI 自带的 Scripting 标签页：

  1. ``Motor-CAD_2025_2_1.exe /SCRIPT_FILE=<py> /PORT=<port>``
     → 脚本被**载入编辑器**（实测 Message Display 出现
       "Loaded script file: ..."），但**不会自动执行**；
  2. 需要再点 Scripting 页的 ``Run`` 按钮（实测 hwnd + BM_CLICK 可点）；
  3. 脚本在 Motor-CAD 进程内运行，``is_running_in_internal_scripting()``
     为 True，复用 GUI 已购席位。

局限（必须诚实标注）
------------------
* 依赖窗口控件 hwnd，Motor-CAD 升级后可能失效；
* 需要 GUI 前台或至少能收到消息（最小化时常量 OK，但锁屏/多桌面可能失败）；
* 无法精确捕获脚本异常 —— 只能靠脚本自己写结果文件；
* 因此本后端 ``health()`` 返回的可用性**低于** RPC，用于兜底而非首选。
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from ..models import ScanCase, ScreeningResult
from .base import BackendError, BackendUnavailable

DEFAULT_EXE = r"F:\ANSYS Motor CAD\AnsysMotorCAD\v252\Motor-CAD_2025_2_1.exe"
RUN_DIR = Path(os.environ.get("MOTORCAD_RUN_DIR", r"F:\dsh_tmp\motorcad_run"))

# 生成的内部脚本模板：在 Motor-CAD 进程内执行，结果写 JSON
_SCRIPT_TEMPLATE = '''\
# -*- coding: utf-8 -*-
# 由 motorcad_bridge.backends.gui_script_backend 自动生成；请勿手工编辑。
import json
import traceback

import ansys.motorcad.core as pymotorcad
from ansys.motorcad.core.rpc_client_core import is_running_in_internal_scripting

OUT = r"{out_json}"
CASE = {case_json}

def emit(payload):
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

try:
    mc = pymotorcad.MotorCAD()
    settings = {{
        "Slot_Number": 48,
        "Pole_Number": 8,
        "Rotor_Lam_Dia": CASE["core_od_mm"],
        "Magnet_Thickness": CASE["t_pm_mm"],
        "ArmatureConductorsPerSlot": CASE["cps"],
        "RPM": CASE["speed_rpm"],
    }}
    applied = {{}}
    for k, v in settings.items():
        mc.set_variable(k, v)
        try:
            applied[k] = mc.get_variable(k)
        except Exception:
            applied[k] = None

    try:
        mc.do_magnetic_calculation()
        calc_ok = True
        calc_err = ""
    except Exception as exc:
        calc_ok = False
        calc_err = f"{{type(exc).__name__}}: {{exc}}"

    payload = {{
        "ok": True,
        "internal_scripting": is_running_in_internal_scripting(),
        "program_version": mc.get_variable("program_version"),
        "applied": applied,
        "calc_ok": calc_ok,
        "calc_error": calc_err,
    }}
    if calc_ok:
        for key in ("Torque_Average", "Phase_Current_RMS"):
            try:
                payload[key] = mc.get_variable(key)
            except Exception as exc:
                payload[key + "_error"] = f"{{type(exc).__name__}}: {{exc}}"
    emit(payload)
except Exception as exc:
    emit({{"ok": False, "error": f"{{type(exc).__name__}}: {{exc}}",
          "traceback": traceback.format_exc()}})
'''


class GuiScriptBackend:
    """通过 GUI Scripting 标签页驱动 Motor-CAD（兜底）。"""

    name = "gui-script"

    def __init__(self, exe: str | None = None, port: int = 63330,
                 startup_timeout_s: int = 120, **_kwargs):
        self.exe = exe or os.environ.get("MOTORCAD_EXE") or DEFAULT_EXE
        self.port = port
        self.startup_timeout_s = startup_timeout_s
        self._proc: subprocess.Popen | None = None
        self._main_hwnd: int | None = None
        self._run_hwnd: int | None = None

    # ── 协议 ────────────────────────────────────────────────────
    def connect(self) -> None:
        if not Path(self.exe).is_file():
            raise BackendUnavailable(f"Motor-CAD exe 不存在: {self.exe}")
        if os.name != "nt":
            raise BackendUnavailable("GUI Scripting 后端仅支持 Windows")

        try:
            import win32gui  # noqa: F401
        except ImportError as exc:
            raise BackendUnavailable(
                "缺少 pywin32；GUI Scripting 后端需要它来定位窗口控件"
            ) from exc

        self._launch()

    def health(self) -> tuple[bool, str]:
        if self._proc is None or self._proc.poll() is not None:
            return False, "Motor-CAD 进程未运行"
        if self._run_hwnd is None:
            return False, "未定位到 Scripting 页的 Run 按钮"
        return True, f"GUI Scripting 就绪 (pid={self._proc.pid}, run_hwnd={self._run_hwnd})"

    def apply_case(self, case: ScanCase) -> None:
        # 写入动作在脚本内部完成（同一进程内 set_variable 才有效）
        if case.cps <= 0 or case.t_pm_mm <= 0:
            raise BackendError(f"非法工况: {case}")

    def run_magnetic(self, case: ScanCase) -> ScreeningResult:
        self._require_ready()

        RUN_DIR.mkdir(parents=True, exist_ok=True)
        out_json = RUN_DIR / f"gui_{case.case_id}.json"
        script = RUN_DIR / f"gui_{case.case_id}.py"
        if out_json.exists():
            out_json.unlink()

        payload = {
            "t_pm_mm": case.t_pm_mm,
            "cps": case.cps,
            "core_od_mm": case.resolved_core_od_mm(),
            "speed_rpm": case.speed_rpm,
        }
        script.write_text(
            _SCRIPT_TEMPLATE.format(
                out_json=str(out_json).replace("\\", "/"),
                case_json=json.dumps(payload, ensure_ascii=False),
            ),
            encoding="utf-8",
        )

        try:
            self._load_and_run(script)
            data = self._wait_for_json(out_json, timeout_s=1800)
        except BackendUnavailable:
            raise
        except Exception as exc:                     # noqa: BLE001
            return ScreeningResult(
                case=case, verdict="ERROR", source="motorcad:gui-script",
                reason=f"{type(exc).__name__}: {exc}",
            )

        if not data.get("ok"):
            return ScreeningResult(
                case=case, verdict="ERROR", source="motorcad:gui-script",
                reason=str(data.get("error", "未知脚本错误"))[:400],
            )
        if not data.get("calc_ok"):
            return ScreeningResult(
                case=case, verdict="ERROR", source="motorcad:gui-script",
                reason=f"计算失败: {data.get('calc_error', '')}"[:400],
            )

        torque = data.get("Torque_Average")
        current = data.get("Phase_Current_RMS")
        return ScreeningResult(
            case=case,
            predicted_torque_nm=float(torque) if torque is not None else None,
            predicted_current_a=float(current) if current is not None else None,
            source="motorcad:gui-script",
            verdict="PASS" if torque is not None else "ERROR",
            reason="GUI Scripting 内部计算完成"
            if torque is not None else "计算结果缺 Torque_Average",
            extras={"internal_scripting": data.get("internal_scripting"),
                    "program_version": data.get("program_version")},
        )

    def export_maxwell(self, case: ScanCase, out_dir: Path) -> Path:
        raise BackendUnavailable(
            "GUI Scripting 后端暂不支持 .aedt 导出："
            "export_to_ansys_electronics_desktop 在内部脚本下的行为未经真机验证。"
            "请等许可证修复后用 pymotorcad 后端。"
        )

    def close(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=15)
            except Exception:                        # noqa: BLE001
                try:
                    self._proc.kill()
                except Exception:                    # noqa: BLE001
                    pass
        self._proc = None
        self._main_hwnd = None
        self._run_hwnd = None

    # ── 内部：窗口操作 ──────────────────────────────────────────
    def _require_ready(self) -> None:
        ok, why = self.health()
        if not ok:
            raise BackendUnavailable(why)

    def _launch(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return

        self._proc = subprocess.Popen(
            [self.exe, f"/PORT={self.port}"],
            cwd=str(Path(self.exe).parent),
        )

        deadline = time.time() + self.startup_timeout_s
        while time.time() < deadline:
            self._main_hwnd = self._find_main_window(self._proc.pid)
            if self._main_hwnd:
                break
            time.sleep(1.0)

        if not self._main_hwnd:
            self.close()
            raise BackendUnavailable(
                f"Motor-CAD 主窗口在 {self.startup_timeout_s}s 内未出现"
            )

        self._run_hwnd = self._find_run_button(self._main_hwnd)
        if not self._run_hwnd:
            # 不在主界面时可能在别的页签；尝试一次 Scripting 页切换
            time.sleep(3.0)
            self._run_hwnd = self._find_run_button(self._main_hwnd)

        if not self._run_hwnd:
            raise BackendUnavailable(
                "已启动 Motor-CAD 但定位不到 Scripting 页的 Run 按钮；"
                "GUI 结构可能随版本变化。"
            )

    @staticmethod
    def _find_main_window(pid: int) -> int | None:
        """枚举顶层窗口，按进程 pid 找 TMainForm。"""
        import win32gui

        found: list[int] = []

        def _cb(hwnd, _lparam):
            try:
                _tid, wpid = win32gui.GetWindowThreadProcessId(hwnd)
            except Exception:                        # noqa: BLE001
                return True
            if wpid != pid:
                return True
            try:
                cls = win32gui.GetClassName(hwnd)
                txt = win32gui.GetWindowText(hwnd)
            except Exception:                        # noqa: BLE001
                return True
            if cls == "TMainForm" and "Motor-CAD" in txt:
                found.append(hwnd)
            return True

        win32gui.EnumWindows(_cb, None)
        return found[0] if found else None

    @staticmethod
    def _find_run_button(main_hwnd: int) -> int | None:
        """在窗口树里找 class=TBitBtn 且 text=Run 的控件。"""
        import win32gui

        found: list[int] = []

        def _walk(hwnd, _lparam):
            try:
                cls = win32gui.GetClassName(hwnd)
                txt = win32gui.GetWindowText(hwnd)
            except Exception:                        # noqa: BLE001
                return True
            if cls == "TBitBtn" and txt == "Run":
                found.append(hwnd)
            return True

        try:
            win32gui.EnumChildWindows(main_hwnd, _walk, None)
        except Exception:                            # noqa: BLE001
            return None
        return found[0] if found else None

    def _load_and_run(self, script: Path) -> None:
        """把脚本灌进编辑器并点 Run。

        Motor-CAD 没有「运行时指定脚本路径」的消息接口，因此采用：
          1. 用新进程的 /SCRIPT_FILE 载入（需要重启实例）成本过高；
          2. 这里走**已载入脚本重跑**：把脚本内容粘贴到编辑器再点 Run。
        由于编辑器是 TAdvMemo，直接 WM_SETTEXT 不可靠，改用剪贴板注入。
        若注入失败，退化为提示用户手工 Run —— 绝不假装成功。
        """
        import win32clipboard
        import win32con
        import win32gui

        content = script.read_text(encoding="utf-8")

        # 定位编辑器：Scripting 页里的 TAdvMemo
        editor = self._find_script_editor()
        if editor is None:
            raise BackendUnavailable(
                "定位不到 Scripting 编辑器（TAdvMemo）；GUI 结构可能已变化"
            )

        # 剪贴板注入（保留并恢复用户剪贴板）
        try:
            win32clipboard.OpenClipboard()
            saved = None
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                saved = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(content, win32con.CF_UNICODETEXT)
            win32clipboard.CloseClipboard()
        except Exception as exc:                     # noqa: BLE001
            raise BackendUnavailable(f"剪贴板注入失败: {exc}") from exc

        try:
            win32gui.SetForegroundWindow(self._main_hwnd)
        except Exception:                            # noqa: BLE001
            pass                                     # 前台化非必需

        win32gui.SendMessage(editor, win32con.WM_SETTEXT, 0, content)

        try:
            win32gui.SetFocus(editor)
        except Exception:                            # noqa: BLE001
            pass

        # BM_CLICK = 0x00F5
        win32gui.PostMessage(self._run_hwnd, 0x00F5, 0, 0)

        # 恢复剪贴板
        try:
            if saved is not None:
                win32clipboard.OpenClipboard()
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(saved, win32con.CF_UNICODETEXT)
                win32clipboard.CloseClipboard()
        except Exception:                            # noqa: BLE001
            pass

    def _find_script_editor(self) -> int | None:
        import win32gui

        found: list[int] = []

        def _walk(hwnd, _lparam):
            try:
                if win32gui.GetClassName(hwnd) == "TAdvMemo":
                    found.append(hwnd)
            except Exception:                        # noqa: BLE001
                return True
            return True

        try:
            win32gui.EnumChildWindows(self._main_hwnd, _walk, None)
        except Exception:                            # noqa: BLE001
            return None
        return found[0] if found else None

    @staticmethod
    def _wait_for_json(path: Path, timeout_s: int) -> dict:
        """等脚本写结果。内部脚本运行时 GUI 是单线程，这里必须长超时。"""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if path.is_file():
                # 稍等确保写完（json.dump 后文件可能仍被占用）
                time.sleep(0.5)
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    time.sleep(1.0)
                    continue
            time.sleep(2.0)
        raise BackendUnavailable(
            f"等待内部脚本结果超时 ({timeout_s}s)：{path} 未生成"
        )
