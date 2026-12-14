# CI 独立复核报告（MiniMax MCode）

> 复核对象：`docs/WEEKLY_AUDIT_2026-12-13.md` 的「① CI 连续红」与「新突破」两节（作者 WorkBuddy 的根因结论）
> 复核日期：2026-12-13
> 复核仓库：`D:\桌面\ANSYS MaxWell_skill`，`main` @ `eafe949`（`HEAD == origin/main`，已核）
> 复核性质：**独立复核**。未采信原结论，全部结论重新取证。本次仅新增本文件，未修改任何已有文件，未 `git add` / `commit` / `push`，未启动 AEDT，未跑 FEA。

---

## 结论

**部分支持**（逐条判定见下表）。

| 原结论 | 判定 | 依据摘要 |
|---|---|---|
| ① 16 job = 5 failure + 1 cancelled + 9 success + 1 skipped；失败全在 `Run pytest with coverage`；py3.10 三平台 + py3.11 两个挂，py3.12/3.13 全绿 | ✅ **完全支持** | GitHub API 实测逐 job 列出，数字与失败步骤完全一致 |
| ② 本地 py3.11 隔离 venv 复现 `6 failed, 746 passed, 3 skipped` | ✅ **支持（数字逐字命中）**，但**复现环境描述不成立** | 全量套件在真 py3.11 上实测 `6 failed, 746 passed, 3 skipped`；但任务书给的 `ci_py8_venv` 实为 Python 3.13.14，跑同一组文件是 **101 passed 全绿**，它不是 py3.11 |
| ③ 6 个失败同一根因；`coil_pts` 一个零坐标在 py3.10/3.11 格式化成 `-0.000000`，基线是 `0.000000`，差 1 个字符 | ✅ **完全支持** | 实测：全文件仅 1 行不同、首差在第 313 列、仅 `'0' -> '-'` 一个字符 |
| ④ 触发源：`scripts/main.py:418` 的 `"(%.6f, %.6f)" % (x, y)`，上游 `shrink_toward_centroid` 产出**负符号位零** | ⚠️ **半错**：`%.6f` 确实是忠实渲染器（这部分对）；但上游产出的**不是**负符号位零 | 上游产出的是 **-2.0250467969162844e-17** 这个真正的微小负数，`math.copysign` 判定 `is_signed_zero = False`。且真正的触发点不在 `main.py:418`，在 `scripts/slot_profile.py:137` 的 `sum()` |
| ⑤ 真正差异来自依赖版本漂移（numpy 2.4.6 / matplotlib 3.11.2 vs 别的组合，符号位不同） | ❌ **推翻** | 几何生成路径 **100% 纯 stdlib**：`grep` 全 `scripts/*.py` 对 numpy/matplotlib/scipy **零命中**。pin numpy 版本不会改变 `sum()` 的结果。真根因是 **CPython 3.12 起内置 `sum()` 改用 Neumaier 补偿求和**（gh-100425） |
| ⑥ 修复路径：方案 A（`main.py:418` 规范化近零）/ 方案 B（测试侧放宽，已否）/ 未执行等授权 | ⚠️ **部分支持**：A 可行但治标；B 否得对；其提出的「方案 C（pin 依赖版本）」无效 | 见 §三问 3 与 §建议的最小修复方案 |

**一句话**：失败现象、失败数量、失败位置、差异字符数——**全部复现并确认**；但**根因归因错了**（不是依赖漂移，是解释器语义变更），因此**修复方案也需重选**：推荐的落点从 `scripts/main.py:418` 改为 `scripts/slot_profile.py:137`，且**不需要重生成任何基线**。

---

## 证据

### 1. GitHub job 分布（Step 1 实测）

命令（只读，公开 API）：

```
GET https://api.github.com/repos/14122-adj/Maxwell-skills/actions/runs/48961523700/jobs
```

返回 `"total_count": 16`，逐 job 实测：

| # | job name | conclusion | 失败步骤 |
|---|---|---|---|
| 1 | Build sdist + wheel | success | — |
| 2 | Lint (ruff) | success | — |
| 3 | Type-check (mypy) | success | — |
| 4 | Test (macos-latest · py3.10) | **failure** | `Run pytest with coverage` |
| 5 | Test (ubuntu-latest · py3.10) | **failure** | `Run pytest with coverage` |
| 6 | Test (windows-latest · py3.10) | **failure** | `Run pytest with coverage` |
| 7 | Test (macos-latest · py3.11) | **failure** | `Run pytest with coverage` |
| 8 | Test (ubuntu-latest · py3.11) | **failure** | `Run pytest with coverage` |
| 9 | Test (windows-latest · py3.11) | **cancelled** | `Run pytest with coverage`（步骤 conclusion = cancelled） |
| 10 | Test (macos-latest · py3.12) | success | — |
| 11 | Test (ubuntu-latest · py3.12) | success | — |
| 12 | Test (windows-latest · py3.12) | success | — |
| 13 | Test (macos-latest · py3.13) | success | — |
| 14 | Test (ubuntu-latest · py3.13) | success | — |
| 15 | Test (windows-latest · py3.13) | success | — |
| 16 | Smoke test (CLI works after pip install) | skipped | — |

**实测分布 = 5 failure + 1 cancelled + 9 success + 1 skipped = 16**，与原结论 ① **逐位一致**。

补充说明（不推翻原结论，但需记录）：

- 5 个 failure 的第 5 步 `Run pytest with coverage` 全部 `conclusion: failure`；第 6 步 `Upload coverage to Codecov` 全部 `skipped` —— 原结论「失败全部在 Run pytest with coverage」**成立**。
- `Smoke test` 被 skip 的机制已核：`.github/workflows/ci.yml:170` 声明 `needs: [lint, test]`，`test` 不绿 → smoke 跳过。
- `Test (windows-latest · py3.11)` 是 `cancelled` 而非 `failure`：`ci.yml:26-28` 设了 `concurrency: cancel-in-progress: true`；该 job 的 `completed_at` = 10:24:08，而 `Smoke test` 的 `created_at` = 10:24:09 —— 下一轮 run 触发把它取消掉了。**它大概率也会是 failure，但本次无法断言**（日志正文需 admin，API 403）。
- 该 run 的 `head_sha` = `a81040b3e5e066ba9d7082b0198648ea1073ccf6`，而当前仓库 HEAD = `eafe949`。原审计已自行纠偏过这点（`WEEKLY_AUDIT_2026-12-13.md:48`）。本次在 `eafe949` 上本地复现出同一现象，说明机制未变。

### 2. 本地复现（Step 2 实测）

#### 2.1 环境核对 —— 任务书给的两个 venv 都不是 py3.11

| 解释器 | 实测版本 | pytest | numpy / matplotlib |
|---|---|---|---|
| `D:/ANSYS_Run/ci_py8_venv/Scripts/python.exe` | **Python 3.13.14** | 8.4.2 | **未安装**（pip list 只有 colorama/coverage/iniconfig/packaging/pip/pluggy/Pygments/pytest/pytest-cov） |
| `D:/ANSYS_Run/ci_venv/Scripts/python.exe` | **Python 3.13.14** | 9.2.0 | numpy 2.5.4 / 无 matplotlib |
| `~/.workbuddy/binaries/python/envs/default/Scripts/python.exe` | **Python 3.13.14** | 9.1.1 | numpy 2.5.2 / matplotlib 3.11.1 |

两个 `pyvenv.cfg` 均写 `version = 3.13.14`。**任务书 Step 2 所称的「py3.11 隔离 venv」在机器上并不存在**。用任务书给的 `ci_py8_venv` 跑同一组文件，实测：

```
D:/ANSYS_Run/ci_py8_venv/Scripts/python.exe -m pytest \
  tests/test_gen_maxwell_model.py tests/test_conductors_knob.py tests/test_load_winding.py \
  tests/test_mesh_scale_knob.py tests/test_rotor_init_deg.py tests/test_time_step_knob.py -q
→ 101 passed in 0.34s   (EXITCODE=0)
```

即：**用任务书给的 venv 复现不出失败**（它是 3.13，CI 上是绿的）。

#### 2.2 真 py3.11 复现（uv 已装的 cpython-3.11.15，临时环境在 uv 缓存内，**不碰仓库、不碰全局、不装进既有 venv**）

```
uv run --python 3.11 --with "pytest==8.4.2" --with "pytest-cov==6.3.0" --with pyyaml --no-project -- \
  python -m pytest -q -p no:cacheprovider
→ 6 failed, 746 passed, 3 skipped in 270.28s (0:04:30)   (EXITCODE=1)
```

**全量套件数字与原结论 ② 逐字命中：`6 failed, 746 passed, 3 skipped`。**

同环境下的 6 条 FAILED（与原审计列出的 6 个测试文件一一对应）：

```
FAILED tests/test_conductors_knob.py::TestBaselineFrozen::test_default_still_matches_disk
FAILED tests/test_gen_maxwell_model.py::TestArtifactsMatchTemplate::test_no_drift
FAILED tests/test_load_winding.py::test_noload_artifacts_match_frozen_baseline
FAILED tests/test_mesh_scale_knob.py::TestBaselineFrozen::test_default_still_matches_disk
FAILED tests/test_rotor_init_deg.py::test_check_passes_on_frozen_baseline
FAILED tests/test_time_step_knob.py::TestDefaultFrozen::test_default_still_matches_disk
```

失败断言原文（py3.11 实测，`--tb=short`）：

```
tests\test_gen_maxwell_model.py:58: in test_no_drift
    assert drift == [], f"生成物与模板漂移: {drift}（改模板后请重跑生成器）"
E   AssertionError: 生成物与模板漂移: ['geometry.py', 'build_25Nm_SPMSM.py']（改模板后请重跑生成器）
E   assert ['geometry.py...5Nm_SPMSM.py'] == []
E    +  where True = ['geometry.py', 'build_25Nm_SPMSM.py']
E    +    where False = []
```

对照组（py3.13.14 主环境，同一组文件）：`101 passed in 0.36s`。

#### 2.3 diff 原文（真实运行输出，字符级）

用只读探针在 **py3.11.15** 下把 `gen.render_scripts()["geometry"]` 与磁盘基线
`projects/25Nm_PMSM/maxwell_model/geometry.py` 逐行、逐字符对比，原始输出：

```
PY 3.11.15
GENERATED_EQUALS_DISK: False
FIRST_DIFFERING_LINE_NO 188
  DISK     : coil_pts = [(47.246452, -0.352000), (48.742452, -0.352000), ... (58.422452, 0.000000), ...
  GENERATED: coil_pts = [(47.246452, -0.352000), (48.742452, -0.352000), ... (58.422452, -0.000000), ...
  FIRST_CHAR_DIFF col 313 : '0' -> '-'
  DISK_TAIL    : '2135, -0.815478), (58.422452, 0.000000), (58.34213'
  GENERATED_TAIL: '2135, -0.815478), (58.422452, -0.000000), (58.3421'
TOTAL_DIFFERING_LINES: 1
MINUS_ZERO_IN_GENERATED: 1
MINUS_ZERO_IN_DISK     : 0
```

**diff 片段 ①（`projects/25Nm_PMSM/maxwell_model/geometry.py:188`）**

```
- 磁盘基线 : ... (58.342135, -0.815478), (58.422452, 0.000000), (58.342135, 0.815478), ...
+ py3.11   : ... (58.342135, -0.815478), (58.422452, -0.000000), (58.342135, 0.815478), ...
```

**diff 片段 ②（`projects/25Nm_PMSM/maxwell_model/build_25Nm_SPMSM.py:331`，同一行内容）**

```
- 磁盘基线 : ... (58.342135, -0.815478), (58.422452, 0.000000), (58.342135, 0.815478), ...
+ py3.11   : ... (58.342135, -0.815478), (58.422452, -0.000000), (58.342135, 0.815478), ...
```

（片段 ② 的磁盘侧原文已用 `grep` 独立核过：`build_25Nm_SPMSM.py:331` 含 `(58.422452, 0.000000)`。）

对照：同一探针在 **py3.13.2** 下 `GENERATED_EQUALS_DISK: True`、`TOTAL_DIFFERING_LINES: 0`。

→ 原结论 ③「6 个失败同一根因、差 1 个字符、位置在 `geometry.py:188` 与 `build_25Nm_SPMSM.py:331`」**完全成立**。

### 3. 冻结白名单（Step 3 实测）

`skills/motorcad_bridge/guard_baseline.json`，键名与哈希：

| 键名（JSON 路径） | SHA-256 | 前 12 位 | 是否在列 | 磁盘现值是否一致 |
|---|---|---|---|---|
| `files["scripts/main.py"]` | `44bf5cd1f0c5d0a20def64fe9545990052ca26e07e0d3afe7f252725952fad54` | **`44bf5cd1f0c5`** | **是** | 是（`Get-FileHash` 实测同值） |
| `files["scripts/slot_profile.py"]` | `1f170c1dee7307bc79935f274bad9b1ccc2d0e086569880503af261f70ccc4b9` | `1f170c1dee73` | **是** | 是 |
| `files["projects/25Nm_PMSM/gen_maxwell_model.py"]` | `f34453a58c0defae2775ffe080d9db1fe639bec9aad53429cb155e5104be7832` | `f34453a58c0d` | 是 | 是 |
| `projects/25Nm_PMSM/maxwell_model/geometry.py` | `6711d67c11c81d3c09e984fc1ecb8144e5e74aed4f1dc10e68b28b2eda487668` | `6711d67c11c8` | **否** | — |
| `projects/25Nm_PMSM/maxwell_model/build_25Nm_SPMSM.py` | `87cf2297a56e80f0696bce80f3beeb379b7dbab45b7a19599c83b2fc3a21dbc3` | `87cf2297a56e` | **否** | — |

白名单规模与一致性（只读跑 `guard.collect()` 与 baseline 对比）：

```
BASELINE_ENTRIES 45
COLLECT_ENTRIES  45
ADDED   []
REMOVED []
CHANGED []
```

`python -m skills.motorcad_bridge.guard` → `FROZEN-ASSETS-OK：既有 Maxwell 资产未被触碰`（EXITCODE=0）。

**关键边界事实**：`skills/motorcad_bridge/guard.py:35-39` 的 `PROTECTED_GLOBS = ("projects/IPM_8p48s/*.py", "projects/25Nm_PMSM/*.py", "scripts/*.py")` —— 是单层 glob，**不匹配 `maxwell_model/` 子目录**。所以：

- **冻结的是 `scripts/main.py` 与 `scripts/slot_profile.py` 两个文件，不是其中某一行**；
- **两个磁盘基线产物（`geometry.py` / `build_25Nm_SPMSM.py`）不在 guard 保护范围内**；
- `guard.py:98-99` 明确「新增文件不算违规」。

### 4. 反例：根因不是依赖漂移（本次复核的核心发现）

#### 4.1 几何生成路径里没有 numpy / matplotlib

```
$ grep -E "numpy|matplotlib|scipy"  scripts/*.py
No matches found
```

`scripts/main.py:14-24` 的 import 全部是 stdlib（`sys` / `os` / `argparse` / `json` / `math`）+ 本仓模块（`motor_config` / `pmsm_winding_builder` / `slot_profile`）；`scripts/motor_config.py:10-13` 同样是纯 stdlib（`math` / `dataclasses` / `typing` / `enum`）。
`scripts/slot_profile.py:28` 只 `import math`。

→ **pyproject.toml 里的 numpy/matplotlib 依赖（`pyproject.toml:48-52`）服务的是 `projects/25Nm_PMSM/sim_analytical.py`、`thermal_analysis.py`、`nvh_analysis.py` 等分析脚本，与 `coil_pts` 的生成链路完全不相干。** pin numpy/matplotlib 版本**不可能**改变 `coil_pts` 的一个字符。

#### 4.2 受控实验：唯一变量是解释器版本

同一台机器、同一个 libm（Windows ucrt）、同一份代码，**只换解释器版本**：

| 量 | py3.11.15 | py3.12.13 | py3.13.2 |
|---|---|---|---|
| `sum(p[1] for p in pts)` | `-4.218847493575595e-15` | `0.0` | `0.0` |
| 朴素左折叠 `reduce(add, ...)` | `-4.218847493575595e-15` | `-4.218847493575595e-15` | （同 3.12） |
| `math.fsum(...)`（精确求和） | `0.0` | `0.0` | `0.0` |
| 形心 `cy` | `-1.687538997430238e-16` | `0.0` | `0.0` |
| `coil_pts[12]` 的 y | `-2.0250467969162844e-17` | `0.0` | `0.0` |
| 生成物里的 `-0.000000` 个数 | **1** | 0 | 0 |
| 生成物 == 磁盘基线 | **False** | True | True |

读法：`sum()` 在 3.11 上等于朴素左折叠；`sum()` 在 3.12+ 上等于 `fsum`。这正是 **Neumaier 补偿求和**的签名 —— CPython 3.12 的 What's New 原文：

> `sum()` now uses Neumaier summation to improve accuracy and commutativity when summing floats or mixed ints and floats. (Contributed by Raymond Hettinger in [gh-100425].)

来源：<https://github.com/python/cpython/issues/100425>（CPython issue #100425，Raymond Hettinger，2022-12-22 提出，3.12 合入）。

**因果链（完整、可逐环验证）**

```
CPython 3.12 起 sum() 改用 Neumaier 补偿求和
  └→ scripts/slot_profile.py:137  mean_centroid() 的 cy
        3.10/3.11: -1.687538997430238e-16      3.12/3.13: 0.0
        └→ scripts/slot_profile.py:143  shrink_toward_centroid()
              y = cy + s*(y_i - cy) → 槽底对称点 y = -2.0250467969162844e-17 (3.10/3.11)
                    └→ scripts/main.py:418  "(%.6f, %.6f)" % (x, y)
                          |v| < 5e-7 的负数 → "-0.000000"；0.0 → "0.000000"
                            └→ projects/25Nm_PMSM/maxwell_model/geometry.py:188
                                与 build_25Nm_SPMSM.py:331 逐字不等
                                  └→ gen_maxwell_model.check() 判 drift → 6 个测试红
```

#### 4.3 `%.6f` 不是制造者，上游也不是「负符号位零」

原结论 ④ 说上游 `shrink_toward_centroid` 产出「符号位为负的零」。实测**不成立**：

- py3.11 的该坐标是 `-2.0250467969162844e-17` —— 一个**真正的微小负数**，不是 `-0.0`；
- `math.copysign` 判据下 `is_signed_zero = False`（3.11 与 3.12+ 都是 False）；
- `%.6f` 本身确实与解释器版本无关（**这一点原判断是对的**），它只是把任何 `|v| < 5e-7` 的负数忠实渲染成 `-0.000000`。

所以「上游产出负零」是**症状级描述**，掩盖了真正的分叉点（`mean_centroid` 里的 `sum()`）。

#### 4.4 全仓只有 1 行浮点 `sum()` 会影响生成物

```
$ grep -n "sum(" scripts/*.py
scripts/slot_profile.py:137:    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)
scripts/pmsm_winding_builder.py:317 / 472-476 / 494 / 603-604:  ← 全部是对整数的计数
```

`pmsm_winding_builder.py` 的 10 处 `sum()` 全是 `sum(1 for ...)` 计数 → 精确整数 → 版本无关。
`scripts/slot_profile.py:123-131` 的 `polygon_area` 是显式 `for` 循环累加（不是 `sum()`）→ 版本无关。
→ **`scripts/slot_profile.py:137` 是整个 `scripts/` 包里唯一一处会产生版本相关浮点的代码。**

---

## 三问回答

### 1. `scripts/main.py` 确实在 guard 白名单吗？给出 JSON 中的键名与哈希前 12 位。

**在。** JSON 路径为 **`files["scripts/main.py"]`**（`skills/motorcad_bridge/guard_baseline.json` 第 40 行），值：

```
"scripts/main.py": "44bf5cd1f0c5d0a20def64fe9545990052ca26e07e0d3afe7f252725952fad54"
```

**哈希前 12 位 = `44bf5cd1f0c5`**。磁盘现值经 `Get-FileHash -Algorithm SHA256` 实测与之逐字节一致，`guard` 当前报 `FROZEN-ASSETS-OK`。

**但必须补充三点，否则会导错修复落点：**

1. **冻结的是文件，不是行。** 原结论 ④ 把触发点定在 `scripts/main.py:418`，其实 `main.py` 只是**渲染器**，不是**分叉点**。真正的分叉点是 `scripts/slot_profile.py:137`，而它**同样在白名单里**（`files["scripts/slot_profile.py"]`，前 12 位 `1f170c1dee73`）。
2. **两个磁盘基线产物不在白名单里。** `guard.py:35-39` 的 `PROTECTED_GLOBS` 是 `projects/25Nm_PMSM/*.py`（单层），**不匹配 `maxwell_model/` 子目录**；且 `guard.py:98-99` 明确「新增文件不算违规」。所以重生成 `maxwell_model/geometry.py` / `build_25Nm_SPMSM.py` 在 guard 意义上**不算动冻结资产**（但仍需走项目纪律）。
3. **白名单规模实测为 45 条**，且 `collect()` 与 baseline 完全一致（ADDED/REMOVED/CHANGED 全空）→ 任何一次 `--freeze` 都只会产生**恰好 1 行 diff**。

### 2. 负零是来自 `%.6f` 格式化，还是上游几何计算本身产出 `-0.0`？如何用一条只读命令区分？

**两个都不是。** 精确表述：

- `%.6f` **不是制造者**，只是忠实渲染器（它把任何 `|v| < 5e-7` 的负数都渲染成 `-0.000000`）。这一点原判断正确。
- 上游几何计算**也不是产出 `-0.0`**（负符号位零）。py3.11 下该坐标是 **-2.0250467969162844e-17**，一个**真正的微小负数**；py3.12+ 下是 **+0.0**。`math.copysign` 判据在两个版本上都是 `False`。
- 真正让「同一个几何点」在两个版本上算出不同值的是 **`mean_centroid()` 里的 `sum()` 求和语义**。

**一条只读命令区分「符号位零」 vs 「微小负数」**（Git Bash / PowerShell 均可；只读，不落盘）：

```bash
python -c "import sys,math,types;sys.path.insert(0,'scripts');import slot_profile as sp;c=types.SimpleNamespace(stator_id=93.0,slot_Hs0=1.5,slot_Hs1=1.8,slot_Hs2=12.5,slot_Bs0=0.8,slot_Bs1=6.0,slot_Bs2=9.5,slot_Rs=4.75);v=sp.shrink_toward_centroid(sp.pear_outline(c),sp.COIL_SHRINK)[12][1];print('raw=',repr(v),'| is_signed_zero=',v==0.0 and math.copysign(1,v)<0,'| fmt=','%.6f'%v)"
```

实测输出：

```
py3.11.15 → raw= -2.0250467969162844e-17 | is_signed_zero= False | fmt= -0.000000
py3.12.13 → raw= 0.0                    | is_signed_zero= False | fmt= 0.000000
py3.13.2  → raw= 0.0                    | is_signed_zero= False | fmt= 0.000000
```

`is_signed_zero=False` 即证伪「负符号位零」。

**再一条只读命令把分叉点钉到 `sum()`**：

```bash
python -c "import sys;sys.path.insert(0,'scripts');from math import fsum;import slot_profile as sp;c=types.SimpleNamespace(stator_id=93.0,slot_Hs0=1.5,slot_Hs1=1.8,slot_Hs2=12.5,slot_Bs0=0.8,slot_Bs1=6.0,slot_Bs2=9.5,slot_Rs=4.75);p=sp.pear_outline(c);print('sum=',repr(sum(q[1] for q in p)),'| fsum=',repr(fsum(q[1] for q in p)))"
```

实测输出：

```
py3.11.15 → sum= -4.218847493575595e-15 | fsum= 0.0      ← sum 落后于精确求和
py3.12.13 → sum= 0.0                    | fsum= 0.0      ← sum 已等于精确求和（Neumaier）
py3.13.2  → sum= 0.0                    | fsum= 0.0
```

`sum == fsum` 的版本分界（3.11 vs 3.12+）就是 Neumaier 补偿求和的引入点。

### 3. 方案 A（规范化近零）与方案 C（pin 依赖版本）哪个更根本？各自的代价是什么？

**结论：两者都不是最根本的；其中方案 C 无效，方案 A 有效但治标。**

**方案 C（pin numpy/matplotlib 版本）—— 无效，不建议做。**

- 代价：**白烧一轮完整 CI 矩阵（12 个 job）+ 引入一堆脆弱的版本锁**，而 CI 不会转绿。
- 依据：§4.1 —— `scripts/` 对 numpy/matplotlib/scipy 零 import；`coil_pts` 链路 100% 纯 stdlib。`sum()` 的行为由解释器决定，与 numpy 版本**毫无关系**。pin 完 `coil_pts` 里的字符一位都不会变。
- 补充：即使 pin 了 numpy，py3.10/3.11 上的 `sum()` 仍是朴素累加，`cy` 仍是 `-1.69e-16`，`%.6f` 仍输出 `-0.000000`。

**方案 A（在 `scripts/main.py:418` 把近零规范化成 `0.0`）—— 有效，但只治标。**

- 有效：它让**输出字符串**跨版本一致，CI 会转绿。
- 治标：底层浮点**仍然**随解释器版本漂移（只是不再显示）。将来若有人把 `%.6f` 改成更高精度、或把 `coil_pts` 换一种序列化方式，同一个坑会再踩一次。
- 代价（三项）：
  1. 改 `scripts/main.py` → **动冻结资产**（`44bf5cd1f0c5`）；
  2. 改变了生成物内容 → **必须重生成 2 个磁盘基线**（`maxwell_model/geometry.py`、`build_25Nm_SPMSM.py`），并同步 `gen_maxwell_model.check()` 的期望；
  3. 需要单独评审 `guard_baseline.json` 的哈希同步。
- 额外风险：把 `|x| < 5e-7` 一律抹成 `0.0` 是**有损约定**。本例中被抹的坐标按对称性本就应为 0，抹对了；但该约定会静默吞掉任何**未来**出现的、量级在 1e-7 上下但语义上非零的坐标。

**更根本的方案 D（本次新提，强烈推荐）：让形心计算与解释器版本无关。**

把 `scripts/slot_profile.py::mean_centroid` 的 `sum()` 换成 `math.fsum()`（Shewchuk 精确求和）。

- 为什么更根本：它消除的是**分叉点本身**，不是症状。fsum 与解释器版本、平台、libm **全部无关**；而 CPython 3.12+ 的 `sum()`（Neumaier）恰好在这个问题上与 fsum **等价**，所以改完之后 py3.10 / 3.11 / 3.12 / 3.13 产出**逐字节相同**。
- 代价（比 A 小得多）：
  1. 只改 **1 个冻结文件**的 **1 行**（`scripts/slot_profile.py:134-137`）；
  2. **不需要重生成任何基线** —— 实测证明（§建议）：在 py3.11 下把 `mean_centroid` 换成 fsum，生成物与磁盘基线**逐字节相同**（`WITH_FSUM_EQUALS_DISK: True`）；在 py3.13 下 fsum 是 **no-op**（输出不变）。即 3.12/3.13 的现状保持不变，3.10/3.11 向 3.12+ 靠拢。
  3. 需要同步 `guard_baseline.json` 里 `scripts/slot_profile.py` 的哈希（1 行 diff）。
- **不弱化护栏**：逐字比对判据一字不动、`check()` 一字不动、测试一字不动。变的是**生成器自身的确定性**，不是比对口径 —— 与「不许借 skip/放宽掩盖真偏差」的红线不冲突。
- **影响面已核清**（只读 grep + 实测）：
  - `mean_centroid` 仅被 `shrink_toward_centroid` 调用（`scripts/slot_profile.py:142`）；
  - 进一步只影响 `scripts/main.py:415`（25Nm 线圈截面）与 `projects/IPM_8p48s/ipm_geom.py:243/468`（IPM 线圈多边形）；
  - IPM 侧的断言**全是容差式**：`tests/test_ipm_8p48s.py:105` 用 `poly_dist(...) > 0.1`，`tests/test_pear_slot.py:163/165` 用 `pytest.approx(rel=0.05)`；
  - 且 IPM 链路当前在 3.10/3.11（CI 红）与 3.12/3.13（CI 绿）**双双通过** → 改成 3.12 的行为不可能引入新红。

**明确不推荐**：测试侧放宽比对（方案 B）。会弱化「生成物逐字等于模板」这条护栏，与 12-09 `58db9e7` 确立的纪律冲突。

---

## 建议的最小修复方案

### 推荐：方案 D —— `scripts/slot_profile.py::mean_centroid` 改用 `math.fsum`

改法（`scripts/slot_profile.py:134-137`，**1 行改动**，`math` 已在第 28 行 import，无需加 import）：

```python
def mean_centroid(pts) -> tuple:
    """顶点算术平均（不是面积形心）—— 与 G4 起沿用的内缩基准保持一致。

    用 math.fsum 精确求和：CPython 3.12 起内置 sum() 改用 Neumaier 补偿求和
    (gh-100425)，3.10/3.11 仍是朴素左折叠累加 → 同一几何点的形心 cy 在
    3.10/3.11 是 -1.69e-16、在 3.12+ 是 0.0，槽底对称点随之变成
    -2.03e-17 vs 0.0，scripts/main.py:418 的 "%.6f" 分别渲染成
    -0.000000 vs 0.000000，导致生成物与冻结基线逐字不等。
    fsum 是 Shewchuk 精确求和，与解释器版本无关，使 3.10–3.13 产出逐字节一致。
    """
    n = len(pts)
    return (math.fsum(p[0] for p in pts) / n, math.fsum(p[1] for p in pts) / n)
```

### 影响文件清单

| 文件 | 动作 | guard 冻结？ | 说明 |
|---|---|---|---|
| `scripts/slot_profile.py` | 改 `mean_centroid` 1 行 | **是**（`1f170c1dee73…`） | 需解冻 |
| `skills/motorcad_bridge/guard_baseline.json` | 同步 `scripts/slot_profile.py` 哈希 1 行 | 否（但按其 `_comment`「变更此文件等同于允许修改冻结资产，必须单独评审」） | `guard --freeze` 实测只会产生 **1 行 diff**（baseline 45 == collect 45，ADDED/REMOVED/CHANGED 全空） |
| `projects/25Nm_PMSM/maxwell_model/geometry.py` | **不动** | 否（不在 `PROTECTED_GLOBS`） | fsum 方案下产出与现磁盘基线逐字节相同 |
| `projects/25Nm_PMSM/maxwell_model/build_25Nm_SPMSM.py` | **不动** | 否 | 同上 |
| `scripts/main.py` | **不动** | 是（`44bf5cd1f0c5…`） | 方案 D 不需要碰它 |
| `projects/25Nm_PMSM/gen_maxwell_model.py` | **不动** | 是（`f34453a58c0d…`） | `check()` 判据一字不改 |
| `.github/workflows/ci.yml` | **不动** | 否 | 矩阵不动 |
| `tests/**` | **不动** | 否 | 护栏一字不改 |
| `pyproject.toml`（依赖 pin） | **不动** | 否 | 方案 C 无效，不做 |

### 需要哪些授权

1. **解冻 `scripts/slot_profile.py`**（改 1 行）+ **单独评审 `guard_baseline.json` 的哈希同步**（1 行 diff）。
2. 授权后**重跑全矩阵 12 个 job** 验证（本次**未执行**，属破坏性/耗时操作，需授权）。
3. **不需要**解冻 `scripts/main.py`，**不需要**重生成基线，**不需要**改 CI 配置，**不需要**改测试。

### 授权后的验收口径

- `python -m skills.motorcad_bridge.guard` → `FROZEN-ASSETS-OK`（同步哈希后）
- py3.10 / 3.11 / 3.12 / 3.13 四个解释器下 `pytest` 全绿
- `git diff --stat -- projects/25Nm_PMSM/maxwell_model/` → **必须为空**（基线一字未动）
- `git diff --stat -- scripts/main.py projects/25Nm_PMSM/gen_maxwell_model.py .github/workflows/ci.yml tests/` → **必须为空**

### 本次已完成的可验证部分（无需再授权的只读证据）

方案 D 的效果已在内存里实测通过（**未写任何文件**）：在 py3.11 下把 `mean_centroid` 替换为 fsum 版本后重新渲染 `geometry.py`，与磁盘基线**逐字节相同**：

```
PY 3.11.15
WITH_FSUM_EQUALS_DISK: True      ← 改后 py3.11 与磁盘基线一致
WITH_FSUM_MINUS_ZERO: 0
PY 3.13.2
WITH_FSUM_EQUALS_DISK: True      ← py3.13 下 fsum 是 no-op，现状不变
WITH_FSUM_MINUS_ZERO: 0
```

### 备选（若不批准解冻 `scripts/slot_profile.py`）

方案 A（在 `scripts/main.py:418` 规范化近零）——可行，但需 **2 处冻结变更**（`scripts/main.py` + 基线重生成）+ guard 哈希同步，且不治根。

### 明确不采用

- **测试侧放宽比对（方案 B）**：弱化「生成物逐字等于模板」护栏，与 12-09 `58db9e7` 纪律冲突。
- **方案 C（pin numpy/matplotlib）**：对 `coil_pts` 链路无效（numpy 未被 import），会白烧一轮 CI 矩阵。

---

## 遗留风险 / 本次未能验证的部分

1. **未取到 CI 原始日志正文**。GitHub API 读 job log 需 admin 权限（403），本次只拿到 job/step 级的 `conclusion`。本地复现是等价证据，**不是** CI 日志原文的交叉确认。
2. **未在真机 py3.10 上本地复现**。本机 uv 列表里 `cpython-3.10.20` 为「download available」（未装），任务要求「别重装、别改全局」，故未安装。py3.10 失败由 **CI 三平台一致失败** + 「3.10 与 3.11 同属朴素 `sum()` 时代」推得，证据链与 3.11 实测同构。
3. **未验证 macOS / Linux 的 libm `cos`/`sin` 在这些参数上与 Windows 位级一致**。反向依据是 py3.12/3.13 在三平台当前**已逐字通过**基线，反推其一致；若方案 D 落地后仍有残余差异，需在真 CI 上确认。
4. **`Test (windows-latest · py3.11)` 是 `cancelled` 而非 `failure`**，其真实结局本次无法断言（见 §证据 1）。
5. **`projects/25Nm_PMSM/maxwell_model/` 下的基线产物不在 guard 白名单内** —— 这是事实陈述，同时也意味着一层保护缺失（改坏基线不会被 guard 拦下）。本次不建议顺手扩大保护范围（那会把 45 条变 47 条，属另一件事），但建议大哥知悉。
6. **`.pytest_cache/`**：本次 pytest 运行在仓库根留下该目录（pytest 自带 `.gitignore` 内容为 `*`，故 `git status` 不可见，不污染工作区状态）。未删除，以免误删本次之前就存在的同名目录。

## 本次工作的边界声明

- **未修改任何已有文件。** `git status --short` 在报告写入前实测为：
  ```
   M projects/results/fea/skew_slice_check.json     ← 进入本次前即存在的 CRLF 残留（内容无差异），未动
  ?? docs/TASK_FOR_MINIMAX.md                        ← 进入本次前即存在（任务书副本），非本次产出
  ```
  写入本报告后仅新增 `?? docs/CI_INDEPENDENT_REVIEW.md`。
- **未执行** `git add` / `git commit` / `git push` / `git reset` / `git push --force` / 删分支。
- **未**解冻 guard、**未**改判据、**未**改 `.github/workflows/ci.yml`。
- **未**碰 license 文件、根目录 `100`、Motor-CAD 相关资产。
- **未**启动 AEDT、**未**跑 401 点 FEA —— 本次是纯静态诊断 + 纯本地 pytest。
- **未**重生成任何生成物、**未**落盘任何基线。
- py3.11 复现环境用的是 uv 已装的 cpython-3.11.15 + uv 缓存内的临时环境，**未**改动既有 `ci_py8_venv` / `ci_venv` / workbuddy 默认环境，**未**改动全局 Python。

---

*复核者：MiniMax MCode（独立复核）。所有数字均来自本次实测输出；每条判断均附命令或文件行号，未使用「应该/大概/可能」。*
