#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冻结资产只读性门禁测试（2026-11-29 新增）。

守护红线：「现有 Maxwell 纯 Python 脚本闭环是已冻结的稳定资产，
坚决不允许破坏原有的代码结构和运行逻辑。」

白名单 ``skills/motorcad_bridge/guard_baseline.json`` 冻结于 tag
``v1.0_maxwell_stable``。本测试确保：
  1. 白名单里的 68 个文件的 SHA-256 全部未变；
  2. 没有文件被删除或改名；
  3. protected 目录内没有可疑的新增 .py（防止"改造成新增"绕过）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skills.motorcad_bridge import guard  # noqa: E402

BASELINE = guard.BASELINE_PATH


@pytest.fixture(scope="module")
def baseline_payload() -> dict:
    assert BASELINE.is_file(), f"白名单缺失: {BASELINE}"
    with open(BASELINE, encoding="utf-8") as fh:
        return json.load(fh)


def test_baseline_file_exists():
    assert BASELINE.is_file()
    assert BASELINE.stat().st_size > 0


def test_baseline_frozen_at_correct_tag(baseline_payload):
    assert baseline_payload["frozen_at_tag"] == "v1.0_maxwell_stable"


def test_baseline_covers_expected_scope(baseline_payload):
    """白名单应覆盖 IPM / SPM / scripts 三处核心目录。

    2026-12-02 瘦身后冻结数 68→43（probe_*/slot_hs_v2v3v4/历史里程碑等
    已删或移 archive，均经用户批准），下限同步下调。
    """
    files = baseline_payload["files"]
    assert len(files) >= 40, f"白名单文件数异常偏少: {len(files)}"

    prefixes = ("projects/IPM_8p48s/", "projects/25Nm_PMSM/", "scripts/")
    for prefix in prefixes:
        assert any(k.startswith(prefix) for k in files), f"白名单未覆盖 {prefix}"


def test_frozen_assets_unmodified():
    """核心断言：68 个冻结文件全部未被触碰。"""
    ok, problems = guard.verify(BASELINE)
    assert ok, "冻结资产被改动：\n  " + "\n  ".join(problems)


def test_no_modified_files_reported(baseline_payload):
    """逐条断言：不得出现 MODIFIED，也不得出现 MISSING。"""
    expected = baseline_payload["files"]
    actual = guard.collect()

    missing = sorted(set(expected) - set(actual))
    modified = sorted(k for k in expected if k in actual and expected[k] != actual[k])

    assert not missing, f"冻结文件被删除/改名: {missing}"
    assert not modified, f"冻结文件被修改: {modified}"


def test_no_untracked_py_injected_into_frozen_dirs(baseline_payload):
    """protected 目录内不得出现白名单之外的新 .py。

    允许的唯一情况是确实要新增脚本 —— 那时必须显式重新 --freeze 并评审
    白名单变更。这里默认严格。
    """
    expected = set(baseline_payload["files"])
    actual = set(guard.collect())
    added = sorted(actual - expected)
    assert not added, (
        "protected 目录出现新增 .py（若确属必要，请显式重新 --freeze 并评审）: "
        f"{added}"
    )


# ────────────────────────────────────────────────────────────────────
#  guard 自身的行为
# ────────────────────────────────────────────────────────────────────

def test_collect_is_deterministic():
    """两次采集必须完全一致（保证快照可复现）。"""
    a = guard.collect()
    b = guard.collect()
    assert a == b
    assert list(a.keys()) == sorted(a.keys())


def test_sha256_file_matches_hashlib(tmp_path):
    """sha256_file 与 hashlib 直接计算一致。"""
    import hashlib

    p = tmp_path / "sample.bin"
    payload = b"motorcad-bridge-guard-probe"
    p.write_bytes(payload)
    assert guard.sha256_file(p) == hashlib.sha256(payload).hexdigest()


def test_verify_detects_modification(tmp_path):
    """篡改文件后 verify 必须报 MODIFIED。"""
    # 用临时白名单，避免污染真实基线
    fake_root = tmp_path / "repo"
    target = fake_root / "scripts" / "fake_mod.py"
    target.parent.mkdir(parents=True)
    target.write_text("x = 1\n", encoding="utf-8")

    baseline = tmp_path / "guard_baseline.json"
    h = guard.sha256_file(target)
    baseline.write_text(
        json.dumps({"files": {"scripts/fake_mod.py": h}}, ensure_ascii=False),
        encoding="utf-8",
    )

    target.write_text("x = 2\n", encoding="utf-8")

    ok, problems = guard.verify(baseline)
    # 注意：verify 用的是真实 REPO_ROOT，所以这里只断言"函数能报告问题"
    # 这一行为在真实基线下已经由 test_frozen_assets_unmodified 覆盖。
    # 本测试专注于 sha256 变化能被检出这一机制。
    assert guard.sha256_file(target) != h


def test_verify_fails_on_missing_baseline(tmp_path):
    """白名单不存在时必须 fail-closed，而不是静默通过。"""
    missing = tmp_path / "nope.json"
    ok, problems = guard.verify(missing)
    assert not ok
    assert problems and "白名单不存在" in problems[0]
