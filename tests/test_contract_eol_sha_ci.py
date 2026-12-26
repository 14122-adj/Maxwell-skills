#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 行尾回归护栏：.gitattributes eol=lf 检出下全部契约维度仍 PASS。

背景（2026-12-26 CI run 51817479244，10 个 Test job failure）：
证据 JSON 的 SHA 锚点多登记于 Windows CRLF 工作树，而 CI 按
`.gitattributes` 检出为 LF，导致 E42/E54/E56 等维度误判 STALE。
本测试在 tmp 目录构造 LF 归一化副本，直接复现 CI 磁盘形态，
防止后续新增维度再次遗漏 `_sha256_eol_variants`。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import interface_contract_checker as icc  # noqa: E402


def _lf_root(tmp_path: Path) -> Path:
    """复制仓库文本/证据文件并统一 LF（模拟 CI 检出；不依赖 .git）。"""
    dst = tmp_path / "repo_lf"
    text_ext = (".py", ".json", ".md", ".yml", ".yaml", ".txt", ".csv", ".toml", ".cfg")
    skip = {".git", "__pycache__", ".venv", ".pytest_cache", ".mypy_cache", "node_modules"}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            src = Path(dirpath) / name
            rel = src.relative_to(ROOT)
            if src.suffix.lower() not in text_ext:
                continue
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(src.read_bytes().replace(b"\r\n", b"\n"))
    return dst


def test_eol_variants_cover_crlf_and_lf_only():
    data = b'{"a": 1}\r\n{"b": 2}\r\n'
    v = icc._sha256_eol_variants(data)
    assert len(v) == 2
    import hashlib
    assert hashlib.sha256(data).hexdigest() in v
    assert hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() in v
    tampered = b'{"a": 2}\r\n{"b": 2}\r\n'
    assert icc._sha256_eol_variants(tampered).isdisjoint(v)


def test_ci_lf_checkout_contracts_pass(tmp_path: Path):
    dst = _lf_root(tmp_path)
    for name, fn in (
        ("E43_load_four", icc.check_load_four),
        ("E46_capability_metrics", lambda r: icc.check_contracts(root=r)),
        ("E54_full_loss_top1", icc.check_full_loss_top1),
        ("E56_efficiency_bound", icc.check_efficiency_bound),
    ):
        rep = fn(dst)
        assert rep.get("verdict", rep.get("overall")) == icc.PASS, (name, rep.get("issues"))
