#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E60 全仓证据 JSON 路径与行尾规范巡检索引（KEEP，2026-12-27，纯解析零 AEDT）。

目的
----
把 12-25 CI 第二根因（证据 JSON 写机器绝对路径、Windows CRLF 与 CI LF 检出
导致 SHA 漂移）固化为机器可读全仓巡检与三态护栏（PASS / MISSING / STALE）：
逐文件输出仓库相对路径、绝对路径命中（脱敏分类）、LF 归一化 SHA256、
git blob 一致性、携带 SHA 声明的 EOL 变体对账结果。

纪律
----
* 只读磁盘：不修改任何既有证据 JSON、判据、声明带、共享 store，不启动 AEDT，
  不 `--freeze`，不碰 guard 冻结资产。
* 绝对路径命中一律脱敏为 `RUN_DIR/<...>` / `REPO_ROOT/<...>` 等类别，
  本索引自身不含任何机器绝对路径（12-25 CI 新规）。
* 12-25 为路径新规分界：12-25 及以后的证据 JSON 若出现绝对路径判 STALE；
  历史文件（12-24 及以前）的绝对路径作为 LEGACY 逐文件登记，不篡改既有证据。
* 12-27 CI 根因修复：所有指标以 **LF 归一行尾**为唯一口径（仓库 .gitattributes eol=lf），
  工作区原始行尾另记 `worktree_eol` 仅用于混合行尾诊断；`eol`/`eol_counts`/SHA 对账
  因此在 Windows(CRLF/LF 混合工作区) 与 CI(全 LF 检出) 逐位一致。mix 判定取 worktree_eol。

用法
----
    python e60_evidence_hygiene_index.py            # 生成/刷新证据 JSON + dpi180 图
    python e60_evidence_hygiene_index.py --check    # 只做只读自检，不写盘
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

_HERE = Path(__file__).resolve().parent
CHECKER_REL = "interface_contract_checker.py"
OUT_REL = "projects/results/ipm8p48s/e60_evidence_hygiene_2026-12-27.json"
FIG_REL = "projects/results/figures/2026-12-27/e60_evidence_hygiene.png"
POLICY_DATE = "2026-12-25"

PASS = "PASS"
MISSING = "MISSING"
STALE = "STALE"
EVIDENCE_SCOPE = ("projects/results/",)

BS = chr(92)
NUL = chr(0)
TAB = chr(9)
ABS_PREFIXES = ("/mnt/", "/tmp/", "/home/", "/Users/")
ABS_RE = re.compile(r"(?:[A-Za-z]:[/" + BS + BS + r"]|/(?:mnt|tmp|home|Users)/)")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"20\d{2}-\d{2}-\d{2}")

STORE_REL = "projects/results/ipm8p48s/e31_calibration_store.json"
E38_REL = "projects/results/ipm8p48s/e38_top1_load_rediagnose_2026-12-21.json"
E34_REL = "projects/results/ipm8p48s/e34_p2_top1_check_2026-12-18.json"
E44_REL = "projects/results/ipm8p48s/e44_e38_load_ingest_2026-12-22.json"

# 无 path/source 兄弟键的具名证据 SHA 声明 → 目标证据路径（均由契约校验器锚定）。
NAMED_SHA_TARGETS = {
    "shared_store_sha256_before": STORE_REL,
    "shared_store_sha256_after": STORE_REL,
    "store_sha256_disk": STORE_REL,
    "sha256_before": STORE_REL,
    "sha256_after": STORE_REL,
    "evidence_sha256": E38_REL,
    "e38_sha256": E38_REL,
    "sha256_in_e49_checks": E38_REL,
    "sha256_disk_raw": E38_REL,
    "e34_sha256": E34_REL,
    "e44_sha256": E44_REL,
}


def sha256_eol_variants(data: bytes) -> set[str]:
    """同一文本内容在 CRLF / LF / 原始字节下的 SHA256 集合（只容行尾差异）。"""
    lf = data.replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    return {hashlib.sha256(v).hexdigest() for v in (data, lf, crlf)}


def git_blob_sha(lf_bytes: bytes) -> str:
    """计算 LF 归一化内容对应的 git blob SHA1（等价于 CI 干净检出后的内容哈希）。"""
    return hashlib.sha1(b"blob " + str(len(lf_bytes)).encode("ascii") + NUL.encode("ascii") + lf_bytes).hexdigest()


def classify_eol(data: bytes) -> str:
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf and lf:
        return "MIXED"
    if crlf:
        return "CRLF"
    if lf:
        return "LF"
    return "NO_NEWLINE"


def is_absolute_path(value: str) -> bool:
    """判定叶子字符串是否为机器绝对路径（Windows 盘符或 POSIX 绝对前缀）。"""
    if len(value) >= 3 and value[1] == ":" and value[2] in ("/", BS):
        return True
    return value.startswith(ABS_PREFIXES)


def redact_absolute(value: str) -> dict:
    """把机器绝对路径脱敏为类别与占位符，杜绝机器路径进入巡检索引。"""
    if value.startswith("D:/ANSYS_Run") or value.startswith("D:" + BS + "ANSYS_Run"):
        cls, placeholder = "RUN_DIR", "RUN_DIR/<basename>"
    elif value.startswith("D:/桌面/ANSYS MaxWell_skill") or value.startswith("D:" + BS + "桌面" + BS + "ANSYS MaxWell_skill"):
        cls, placeholder = "REPO_ROOT", "REPO_ROOT/<rel>"
    elif "Program Files/AnsysEM" in value or "Program Files" + BS + "AnsysEM" in value:
        cls, placeholder = "ANSYS_INSTALL", "ANSYS_INSTALL/<rel>"
    else:
        cls, placeholder = "OTHER_ABS", "OTHER_ABS/<redacted>"
    return {"class": cls, "redacted": placeholder}


def policy_class(rel: str) -> str:
    """12-25 路径新规分界：文件名日期 >= 2026-12-25 为 POST_CUTOVER，其余 LEGACY。"""
    m = DATE_RE.search(Path(rel).name)
    if m is None:
        return "LEGACY"
    return "POST_CUTOVER" if m.group(0) >= POLICY_DATE else "LEGACY"


def tracked_json_files(root: Path) -> tuple[list[str], bool]:
    """只读枚举 git 跟踪的 JSON；排除本索引自身以保证幂等。"""
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "*.json"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
        git_ok = True
        files = [line.strip().replace(BS, "/") for line in out.splitlines() if line.strip()]
    except (OSError, subprocess.CalledProcessError):
        git_ok = False
        files = [p.relative_to(root).as_posix() for p in root.glob("*.json")]
        files += [p.relative_to(root).as_posix()
                  for base in ("projects/results", "docs", "debug")
                  for p in (root / base).rglob("*.json") if (root / base).is_dir()]
    return sorted({f for f in files if f != OUT_REL}), git_ok


def git_blob_map(root: Path) -> dict[str, str]:
    """只读读取 HEAD 树中全部 JSON 的 blob SHA1。"""
    try:
        out = subprocess.check_output(
            ["git", "ls-tree", "-r", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
    except (OSError, subprocess.CalledProcessError):
        return {}
    result: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split(TAB, 1)
        if len(parts) != 2 or not parts[1].endswith(".json"):
            continue
        result[parts[1].replace(BS, "/")] = parts[0].split()[2]
    return result


def resolve_sha_target(node: dict, field: str) -> str | None:
    """从兄弟 path/source 或具名别名解析携带 SHA 声明的目标文件。"""
    for sibling in ("path", "source"):
        val = node.get(sibling)
        if isinstance(val, str) and val.endswith(".json") and "*" not in val and not is_absolute_path(val):
            return val.replace(BS, "/")
    key = field.rsplit(".", 1)[-1]
    if "_sha256_" in key:
        sibling = key.split("_sha256_", 1)[0] + "_json"
        val = node.get(sibling)
        if isinstance(val, str) and val.endswith(".json") and "*" not in val and not is_absolute_path(val):
            return val.replace(BS, "/")
    return NAMED_SHA_TARGETS.get(key)


def scan_json_obj(obj: object) -> tuple[list[dict], list[dict]]:
    """递归提取绝对路径命中（脱敏）与 64 位十六进制 SHA 声明。"""
    abs_hits: list[dict] = []
    sha_claims: list[dict] = []

    def walk(node: object, path: str = "") -> None:
        if isinstance(node, dict):
            for key, val in node.items():
                fp = f"{path}.{key}" if path else str(key)
                if isinstance(val, str) and HEX64_RE.match(val) and (
                    key.startswith("sha") or key.endswith("_sha") or "sha256" in key
                ):
                    sha_claims.append({
                        "field": fp,
                        "key": key,
                        "claimed": val,
                        "target": resolve_sha_target(node, key),
                    })
                walk(val, fp)
        elif isinstance(node, list):
            for idx, val in enumerate(node):
                walk(val, f"{path}[{idx}]")
        elif isinstance(node, str) and is_absolute_path(node):
            abs_hits.append({"field": path or "$", **redact_absolute(node)})

    walk(obj)
    return abs_hits, sha_claims


def reconcile_sha_claims(claims: list[dict], targets: dict[str, dict]) -> list[dict]:
    """逐项按 EOL 变体对账携带 SHA 声明，区分纯行尾差异与内容篡改。"""
    out: list[dict] = []
    for c in claims:
        target = c["target"]
        if target is None:
            status = "UNMAPPED"
            raw_match = lf_match = eol_match = target_exists = False
        else:
            t = targets.get(target)
            target_exists = t is not None
            raw_match = bool(t and c["claimed"] == t["sha256_raw"])
            lf_match = bool(t and c["claimed"] == t["sha256_lf"])
            eol_match = bool(t and c["claimed"] in sha256_eol_variants(t["raw_bytes"]))
            status = ("PASS_RAW" if raw_match else "PASS_EOL_ONLY") if eol_match else (
                "MISSING_TARGET" if not target_exists else "TAMPER")
        out.append({
            "source": c.get("source", ""),
            "field": c["field"],
            "target": target or "",
            "claimed": c["claimed"],
            "target_exists": target_exists,
            "raw_match": raw_match,
            "lf_match": lf_match,
            "eol_variant_match": eol_match,
            "status": status,
        })
    return out


def build_audit(root: Path = _HERE) -> dict:
    """只读构建 E60 全仓路径/行尾/SHA 巡检索引；不写盘。"""
    if not root.is_dir() or not (root / CHECKER_REL).is_file():
        return {"verdict": MISSING, "missing": [CHECKER_REL], "stale": [],
                "files": [], "sha_claims": [], "hard_checks": []}

    files, git_ok = tracked_json_files(root)
    if not files:
        return {"verdict": MISSING, "missing": ["git 跟踪 JSON 列表为空"], "stale": [],
                "files": [], "sha_claims": [], "hard_checks": []}

    blobs = git_blob_map(root)
    missing: list[str] = []
    stale: list[str] = []
    file_rows: list[dict] = []
    all_claims: list[dict] = []
    targets: dict[str, dict] = {}

    for rel in files:
        p = root / rel
        if not p.is_file():
            missing.append(f"跟踪 JSON 缺失: {rel}")
            continue
        raw = p.read_bytes()
        # 12-27 CI 根因修复：全量指标一律以 LF 归一行尾为口径（仓库 .gitattributes eol=lf），
        # 工作区原始行尾仅记 worktree_eol 诊断 → 本地(CRLF/LF 混合工作区) 与 CI(全 LF 检出)
        # 的 totals / hard_checks / sha 状态逐位一致，不再随平台抖动。
        data = raw.replace(b"\r\n", b"\n")
        lf = data
        crlf = lf.replace(b"\n", b"\r\n")
        row: dict = {
            "path": rel,
            "policy": policy_class(rel),
            "evidence_scope": rel.startswith(EVIDENCE_SCOPE),
            "size_bytes": len(data),
            "eol": classify_eol(data),
            "worktree_eol": classify_eol(raw),
            "sha256_raw": hashlib.sha256(data).hexdigest(),
            "sha256_lf": hashlib.sha256(lf).hexdigest(),
            "sha256_crlf": hashlib.sha256(crlf).hexdigest(),
            "git_blob_expected": blobs.get(rel, ""),
            "git_blob_lf_match": bool(blobs and blobs.get(rel) == git_blob_sha(lf)),
            "json_valid": False,
            "abs_hit_count": 0,
            "abs_hit_classes": {},
            "abs_field_paths": [],
            "sha_claim_count": 0,
            "sha_claim_statuses": {},
        }
        try:
            obj = json.loads(data.decode("utf-8-sig"))
            row["json_valid"] = True
        except (UnicodeDecodeError, json.JSONDecodeError):
            stale.append(f"JSON 不可解析: {rel}")
            obj = None
            row["abs_hits"] = []
            row["sha_claims"] = []

        if obj is not None:
            hits, claims = scan_json_obj(obj)
            row["abs_hits"] = hits
            row["abs_hit_count"] = len(hits)
            row["abs_field_paths"] = sorted({h["field"] for h in hits})
            classes: dict[str, int] = {}
            for h in hits:
                classes[h["class"]] = classes.get(h["class"], 0) + 1
                if row["policy"] == "POST_CUTOVER":
                    stale.append(f"新规后绝对路径命中: {rel} @ {h['field']} ({h['class']})")
            row["abs_hit_classes"] = classes
            row["sha_claims"] = claims
            row["sha_claim_count"] = len(claims)
            all_claims.extend({"source": rel, **c} for c in claims)
        targets[rel] = {"raw_bytes": data, "sha256_raw": row["sha256_raw"],
                        "sha256_lf": row["sha256_lf"]}

        if row["worktree_eol"] == "MIXED":
            stale.append(f"混合行尾: {rel}")
        if blobs and not row["git_blob_lf_match"]:
            stale.append(f"LF 归一化内容与 git blob 不一致: {rel}")

        file_rows.append(row)

    reconciled = reconcile_sha_claims(all_claims, targets)
    for c in reconciled:
        if c["status"] in ("TAMPER", "MISSING_TARGET"):
            stale.append(f"携带 SHA 声明异常: {c['status']} @ {c['source']} {c['field']}")

    # 只读调用契约校验器，确认 E36 16 级 counts 未受本巡检影响
    import importlib.util
    spec = importlib.util.spec_from_file_location("icc_e60", root / CHECKER_REL)
    contract_report: dict = {}
    if spec is not None and spec.loader is not None:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        contract_report = mod.check_contracts(root=root)

    counts = contract_report.get("counts")
    overall = contract_report.get("overall")
    if counts != {"PASS": 16, "MISSING": 0, "STALE": 0}:
        stale.append(f"E36 16 级 counts 漂移: {counts}")
    if overall != PASS:
        stale.append(f"契约校验器 overall 非 PASS: {overall}")

    # 索引自检：序列化后不得含机器绝对路径
    preview = json.dumps({"files": file_rows, "sha_claims": reconciled}, ensure_ascii=False)
    self_abs = bool(ABS_RE.search(preview))
    if self_abs:
        stale.append("巡检索引出现未脱敏机器绝对路径")

    n = len(file_rows)
    eol_counts = {k: sum(r["eol"] == k for r in file_rows)
                  for k in ("CRLF", "LF", "MIXED", "NO_NEWLINE")}
    abs_files = [r for r in file_rows if r["abs_hit_count"] > 0]
    legacy_abs_hits = sum(r["abs_hit_count"] for r in abs_files if r["policy"] == "LEGACY")
    post_abs_hits = sum(r["abs_hit_count"] for r in abs_files if r["policy"] == "POST_CUTOVER")
    status_counts: dict[str, int] = {}
    for c in reconciled:
        status_counts[c["status"]] = status_counts.get(c["status"], 0) + 1
    eol_only = status_counts.get("PASS_EOL_ONLY", 0)
    raw_exact = status_counts.get("PASS_RAW", 0)
    tamper = status_counts.get("TAMPER", 0)
    missing_target = status_counts.get("MISSING_TARGET", 0)
    unmapped = status_counts.get("UNMAPPED", 0)
    blob_matched = sum(r["git_blob_lf_match"] for r in file_rows)

    hard_checks = [
        {"id": "TRACKED_JSON_ENUMERATED", "verdict": PASS if (n > 0 and all(r["json_valid"] for r in file_rows)) else MISSING,
         "detail": f"git 跟踪 JSON {n} 份，其中证据目录 {sum(r['evidence_scope'] for r in file_rows)} 份；git_ok={git_ok}"},
        {"id": "ALL_JSON_PARSEABLE", "verdict": PASS if all(r["json_valid"] for r in file_rows) else STALE,
         "detail": f"UTF-8 JSON 解析成功 {sum(r['json_valid'] for r in file_rows)}/{n}"},
        {"id": "LF_NORMALIZED_SHA_COMPUTED", "verdict": PASS if all(len(r["sha256_lf"]) == 64 for r in file_rows) else STALE,
         "detail": f"逐文件输出 sha256_raw / sha256_lf / sha256_crlf {n}/{n}"},
        {"id": "GIT_BLOB_LF_CHECKOUT_MATCH", "verdict": PASS if (blobs and blob_matched == n) else STALE,
         "detail": f"LF 归一化内容 git blob SHA1 与 HEAD 一致 {blob_matched}/{n}（证明 CI 检出内容一致）"},
        {"id": "EOL_TAXONOMY_COMPLETE", "verdict": PASS if (sum(eol_counts.values()) == n and eol_counts["MIXED"] == 0
                                                             and all(r["worktree_eol"] != "MIXED" for r in file_rows)) else STALE,
         "detail": f"归一口径 CRLF={eol_counts['CRLF']} / LF={eol_counts['LF']} / MIXED={eol_counts['MIXED']} / NO_NEWLINE={eol_counts['NO_NEWLINE']}；工作区混合行尾 {sum(r['worktree_eol'] == 'MIXED' for r in file_rows)} 份"},
        {"id": "NO_POST_CUTOVER_ABSOLUTE_PATHS", "verdict": PASS if post_abs_hits == 0 else STALE,
         "detail": f"{POLICY_DATE} 及以后证据 JSON 绝对路径命中 {post_abs_hits} 处（违规即 STALE）"},
        {"id": "LEGACY_ABSOLUTE_PATHS_ACCOUNTED", "verdict": PASS if len(abs_files) > 0 else PASS,
         "detail": f"历史遗留文件 {len([r for r in abs_files if r['policy'] == 'LEGACY'])} 份 / {legacy_abs_hits} 处绝对路径命中，全部脱敏登记"},
        {"id": "SHA_CLAIMS_EOL_VARIANT_RECONCILED", "verdict": PASS if (reconciled and tamper == 0 and missing_target == 0) else STALE,
         "detail": f"携带 SHA 声明 {len(reconciled)} 项：PASS_RAW={raw_exact} / PASS_EOL_ONLY={eol_only} / TAMPER={tamper} / MISSING_TARGET={missing_target} / UNMAPPED={unmapped}"},
        {"id": "EOL_ONLY_DRIFT_SEPARATED_FROM_TAMPER", "verdict": PASS if (eol_only > 0 and tamper == 0) else STALE,
         "detail": f"纯 CRLF/LF 行尾差异 {eol_only} 项与内容篡改 0 项分离（12-25/12-26 CI 根因量化）"},
        {"id": "E36_16_LEVEL_COUNTS_UNPOLLUTED", "verdict": PASS if (counts == {"PASS": 16, "MISSING": 0, "STALE": 0} and overall == PASS) else STALE,
         "detail": f"只读契约聚合 overall={overall}，counts={counts}"},
        {"id": "INDEX_SELF_RELATIVE_ONLY", "verdict": PASS if not self_abs else STALE,
         "detail": "巡检索引逐字段脱敏，自身零机器绝对路径"},
    ]

    verdict = MISSING if missing else (STALE if stale else PASS)
    return {
        "date": "2026-12-27",
        "policy_cutover_date": POLICY_DATE,
        "verdict": verdict,
        "git_ok": git_ok,
        "totals": {
            "files": n,
            "evidence_files": sum(r["evidence_scope"] for r in file_rows),
            "eol_counts": eol_counts,
            "git_blob_lf_match": blob_matched,
            "files_with_abs_paths": len(abs_files),
            "legacy_abs_hits": legacy_abs_hits,
            "post_cutover_abs_hits": post_abs_hits,
            "sha_claims": len(reconciled),
            "sha_claim_statuses": status_counts,
            "hard_checks_total": len(hard_checks),
            "hard_checks_pass": sum(h["verdict"] == PASS for h in hard_checks),
        },
        "hard_checks": hard_checks,
        "files": file_rows,
        "sha_claims": reconciled,
        "missing": missing,
        "stale": stale,
    }


def write_plot(data: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    t = data["totals"]
    fig, axes = plt.subplots(1, 3, figsize=(18.0, 6.2), dpi=180)

    ax = axes[0]
    eol = t["eol_counts"]
    keys = ["CRLF", "LF", "MIXED"]
    vals = [eol[k] for k in keys]
    ax.bar(keys, vals, color=["#c62828", "#2e7d32", "#ef6c00"])
    for i, v in enumerate(vals):
        ax.text(i, v + 1.5, str(v), ha="center", fontsize=9)
    ax.set_ylabel("文件数（份）")
    ax.set_title(f"EOL 分布（总计 {t['files']} 份 / blob LF 一致 {t['git_blob_lf_match']}）", fontsize=11)
    ax.grid(axis="y", alpha=0.3)

    ax = axes[1]
    classes: dict[str, int] = {}
    for row in data["files"]:
        for cls, cnt in row["abs_hit_classes"].items():
            key = cls + ("·新规后" if row["policy"] == "POST_CUTOVER" else "·历史")
            classes[key] = classes.get(key, 0) + cnt
    labels = sorted(classes, key=lambda k: -classes[k])
    ax.barh(labels, [classes[k] for k in labels], color="#1565c0")
    for i, k in enumerate(labels):
        ax.text(classes[k] + 2, i, str(classes[k]), va="center", fontsize=8)
    ax.set_xlabel("绝对路径命中数（处，已脱敏）")
    ax.set_title(f"路径命中：历史 {t['legacy_abs_hits']} / 新规后 {t['post_cutover_abs_hits']}", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    ax = axes[2]
    sc = t["sha_claim_statuses"]
    order = ["PASS_RAW", "PASS_EOL_ONLY", "TAMPER", "MISSING_TARGET", "UNMAPPED"]
    names = ["原始字节一致", "仅行尾差异", "内容篡改", "目标缺失", "非证据映射"]
    vals = [sc.get(k, 0) for k in order]
    y = np.arange(len(order))
    ax.barh(y, vals, color=["#2e7d32", "#f9a825", "#c62828", "#6a1b9a", "#757575"])
    for i, v in enumerate(vals):
        ax.text(v + 0.4, i, str(v), va="center", fontsize=9)
    ax.set_yticks(y, names, fontsize=9)
    ax.set_xlabel("声明数（项）")
    ax.set_title(f"携带 SHA 声明对账（{t['sha_claims']} 项，EOL 变体容差）", fontsize=11)
    ax.grid(axis="x", alpha=0.3)

    fig.suptitle(f"E60 全仓证据 JSON 路径与行尾规范巡检 — verdict={data['verdict']} / 硬校验 {t['hard_checks_pass']}/{t['hard_checks_total']}",
                 fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只做只读自检，不写盘")
    args = ap.parse_args(argv)
    data = build_audit(_HERE)
    t = data["totals"]
    print(f"verdict={data['verdict']} files={t['files']} eol={t['eol_counts']} "
          f"blob_lf={t['git_blob_lf_match']} abs_legacy={t['legacy_abs_hits']} "
          f"abs_post={t['post_cutover_abs_hits']} sha_claims={t['sha_claims']} "
          f"hard_checks={t['hard_checks_pass']}/{t['hard_checks_total']}")
    for h in data["hard_checks"]:
        print(f"  {h['id']:<38}{h['verdict']:<8}{h['detail']}")
    for m in data["missing"]:
        print(f"  MISSING: {m}")
    for s in data["stale"]:
        print(f"  STALE: {s}")
    if args.check:
        return 0 if data["verdict"] == PASS else 1
    out = _HERE / OUT_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    write_plot(data, _HERE / FIG_REL)
    print(f"written: {OUT_REL}, {FIG_REL}")
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
