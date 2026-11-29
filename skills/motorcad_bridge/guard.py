#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""既有 Maxwell 资产的只读性门禁（冻结资产保护，2026-11-29 新增）。

职责
----
为 ``projects/IPM_8p48s/`` 与 ``scripts/`` 下的**已冻结**源码记录 SHA-256，
在任何改动后校验它们未被触碰。这是「老代码一行不删」这条红线的机器化。

为什么不只靠 git
----------------
git 能发现已提交的改动，但：
  1. 开发期 ``git add`` 之前的改动容易被忽略；
  2. 本包只被要求在 feature 分支工作，若有人误在 main 上改，git 不报警；
  3. 需要一个**运行时**断言，让 workflow 在启动时就拒绝在污染环境下跑。

白名单来源
----------
``guard_baseline.json`` 由 ``python -m skills.motorcad_bridge.guard --freeze``
生成，随后纳入版本控制。冻结动作本身只在基线确认后执行一次。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = Path(__file__).resolve().parent / "guard_baseline.json"

# 被保护的范围：这些目录下的 .py 一律不许改（新增文件不算违规，
# 但新增文件也不在白名单里，所以不会被误判）。
PROTECTED_GLOBS = (
    "projects/IPM_8p48s/*.py",
    "projects/25Nm_PMSM/*.py",
    "scripts/*.py",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect() -> dict[str, str]:
    """返回 {相对路径(posix): sha256}，按路径排序保证可复现。"""
    out: dict[str, str] = {}
    for pattern in PROTECTED_GLOBS:
        for path in sorted(REPO_ROOT.glob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            out[rel] = sha256_file(path)
    return dict(sorted(out.items()))


def freeze(dest: Path = BASELINE_PATH) -> dict[str, str]:
    """写入白名单快照。基线确认后只应执行一次。"""
    snap = collect()
    payload = {
        "_comment": (
            "既有 Maxwell 资产 SHA-256 白名单。由 "
            "`python -m skills.motorcad_bridge.guard --freeze` 生成。"
            "变更此文件等同于允许修改冻结资产，必须单独评审。"
        ),
        "frozen_at_tag": "v1.0_maxwell_stable",
        "files": snap,
    }
    dest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return snap


def verify(baseline_path: Path = BASELINE_PATH) -> tuple[bool, list[str]]:
    """校验冻结资产未变。返回 (是否通过, 问题描述列表)。"""
    if not baseline_path.is_file():
        return False, [f"白名单不存在: {baseline_path}（先跑 --freeze）"]

    payload = json.loads(baseline_path.read_text(encoding="utf-8"))
    expected: dict[str, str] = payload.get("files", {})
    actual = collect()

    problems: list[str] = []

    for rel, want in expected.items():
        got = actual.get(rel)
        if got is None:
            problems.append(f"MISSING  {rel}（冻结资产被删除或改名）")
        elif got != want:
            problems.append(f"MODIFIED {rel}（sha256 {want[:12]}… → {got[:12]}…）")

    # 新增文件不算违规（允许在同一目录加新脚本），但要显式提示，
    # 以免有人把改造代码塞进老目录假装"只是新增"。
    added = sorted(set(actual) - set(expected))
    for rel in added:
        problems.append(f"ADDED    {rel}（新增文件，请确认不属改造）")

    return (not problems), problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="既有 Maxwell 资产只读性门禁")
    ap.add_argument("--freeze", action="store_true", help="生成白名单快照")
    ap.add_argument("--baseline", default=str(BASELINE_PATH))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    baseline = Path(args.baseline)

    if args.freeze:
        snap = freeze(baseline)
        if not args.quiet:
            print(f"已冻结 {len(snap)} 个文件 → {baseline}")
        return 0

    ok, problems = verify(baseline)
    if not args.quiet:
        if ok:
            print("FROZEN-ASSETS-OK：既有 Maxwell 资产未被触碰")
        else:
            print("FROZEN-ASSETS-VIOLATION：")
            for p in problems:
                print("  " + p)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
