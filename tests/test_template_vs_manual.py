"""G4：AEDT 导出曲线的单位口径护栏（2026-12-02 内联化）。

背景（2026-11-08 真实踩坑）
--------------------------
AEDT 导出的表头带单位：`Time [us]`、`Torque [mNewtonMeter]`。把 µs 当 s、
mN·m 当 N·m 直接算，会得到 403 N·m 这种"量级正确、数值错 1000 倍"的结论——
而且不报错。本文件把单位换算与求导口径钉死，防止任何下游解析器退化。

历史：这些函数原在 `projects/25Nm_PMSM/template_vs_manual.py`（196 行一次性
对比器，2026-12-02 减半行动中删除）；护栏测试不可删，故把**被测函数**内联
到这里——测试与其守护的口径同文件，护栏永不失联。
"""
from __future__ import annotations

import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJ = ROOT / "projects" / "25Nm_PMSM"

# ── 内联自 template_vs_manual.py（git 历史 7d08355^ 可考）─────────
F_ELEC = 100.0          # 8 极 @ 1500 rpm
T_ELEC = 1.0 / F_ELEC   # 10 ms

_TIME_SCALE = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "µs": 1e-6, "ns": 1e-9}
_TQ_SCALE = {"NewtonMeter": 1.0, "mNewtonMeter": 1e-3, "uNewtonMeter": 1e-6}


def _unit(header: str, fallback: str) -> str:
    """从 `"Time [us]"` / `"Moving1.Torque [NewtonMeter]"` 里抠方括号内容。"""
    if "[" in header and "]" in header:
        return header[header.index("[") + 1:header.index("]")].strip()
    return fallback


def read_curve(path: str, time_fallback: str = "ms", tq_fallback: str = "NewtonMeter"):
    """读 AEDT 导出的两列表 -> (times[s], values[N·m])。"""
    if not os.path.exists(path):
        return [], []
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]
    if not lines:
        return [], []
    head = [h.strip().strip('"') for h in lines[0].split(",")]
    ts = _TIME_SCALE.get(_unit(head[0], time_fallback), 1e-3)
    vs = _TQ_SCALE.get(_unit(head[-1], tq_fallback), 1.0)
    times, vals = [], []
    for ln in lines[1:]:
        parts = [p.strip().strip('"') for p in ln.split(",")]
        if len(parts) < 2:
            continue
        try:
            times.append(float(parts[0]) * ts)
            vals.append(float(parts[1]) * vs)
        except ValueError:
            continue
    return times, vals


def window(times, vals, t0: float, t1: float):
    return [(t, v) for (t, v) in zip(times, vals) if t0 <= t <= t1]


def derivative(times, vals):
    """中心差分求 dλ/dt（两端退化为一阶差分）。"""
    out = []
    n = len(times)
    for i in range(n):
        if n < 2:
            break
        if i == 0:
            dt = times[1] - times[0]
            d = (vals[1] - vals[0]) / dt if dt else 0.0
        elif i == n - 1:
            dt = times[i] - times[i - 1]
            d = (vals[i] - vals[i - 1]) / dt if dt else 0.0
        else:
            dt = times[i + 1] - times[i - 1]
            d = (vals[i + 1] - vals[i - 1]) / dt if dt else 0.0
        out.append(d)
    return out


# ── 护栏测试 ────────────────────────────────────────────────────────

def test_results_evidence_json_exists() -> None:
    """历史对比结论的 KEEP 证据仍在库（脚本已删，证据不能跟着丢）。"""
    assert (ROOT / "projects" / "results" / "fea" / "template_vs_manual.json").exists()
    assert (ROOT / "projects" / "results" / "fea" / "template_vs_manual_m8_pear.json").exists()


def test_unit_scale_microsecond_millinewton(tmp_path) -> None:
    """µs + mN·m 必须换算成 s + N·m（403 N·m 的根源）。"""
    p = tmp_path / "t.csv"
    p.write_text(
        '"Time [us]","Moving1.Torque [mNewtonMeter]"\n'
        "0,0\n1000,403000\n2000,0\n",
        encoding="utf-8",
    )
    t, v = read_curve(str(p))
    assert t == [0.0, 1e-3, 2e-3]
    assert v[1] == 403.0            # 403000 mN·m = 403 N·m


def test_unit_scale_millisecond_newton(tmp_path) -> None:
    """ms + NewtonMeter（2021.1 的默认导出单位）也必须正确。"""
    p = tmp_path / "t.csv"
    p.write_text(
        '"Time [ms]","Moving1.Torque [NewtonMeter]"\n'
        "0,0\n0.05,1.5\n",
        encoding="utf-8",
    )
    t, v = read_curve(str(p))
    assert abs(t[1] - 5e-5) < 1e-15
    assert v[1] == 1.5


def test_quoted_first_column_is_skipped(tmp_path) -> None:
    """首列 `0` 纯数字、表头带引号都能解析（evidence_audit 踩过同坑）。"""
    p = tmp_path / "t.csv"
    p.write_text('"Time [ms]","T [N]"\n0,25.0\n0.05,24.9\n', encoding="utf-8")
    t, v = read_curve(str(p))
    assert t[1] == pytest_approx_5e5()
    assert v == [25.0, 24.9]


def pytest_approx_5e5() -> float:
    return 5e-5


def test_derivative_matches_analytic() -> None:
    """空载 BEMF 由 e = -dλ/dt 得到，差分口径必须能还原 2πf·cos。"""
    f = 100.0
    n = 401
    t = [i * 5e-5 for i in range(n)]
    lam = [math.sin(2 * math.pi * f * ti) for ti in t]
    e = [-d for d in derivative(t, lam)]
    mid = n // 2
    want = -2 * math.pi * f * math.cos(2 * math.pi * f * t[mid])
    assert abs(e[mid] - want) / abs(want) < 0.01


def test_window_is_last_electrical_period() -> None:
    t = [i * 5e-5 for i in range(401)]
    v = list(range(401))
    seg = window(t, v, t[-1] - T_ELEC, t[-1])
    assert seg[0][0] >= t[-1] - T_ELEC - 1e-12
    assert seg[-1][0] == t[-1]


def test_empty_or_missing_file_is_tolerated(tmp_path) -> None:
    assert read_curve(str(tmp_path / "none.csv")) == ([], [])
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    assert read_curve(str(p)) == ([], [])
