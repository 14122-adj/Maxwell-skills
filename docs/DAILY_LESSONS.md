# 每日经验（Daily Lessons）

> 用户 2026-12-02 20:30 要求：「每次总结成经验，周检的时候把这些每日遇到的问题和新的突破写进 github 里」。
>
> **规则**：
> - 每天追加一段，格式固定四段（问题 / 根因 / 突破 / 对 skill 的影响）。
> - 只写当天真实发生的事；数字必须有 CSV/JSON 证据路径。
> - 根因未查清就写"未定位"+ 下一步验证方法，**不许编造**。
> - 解析推断不得写成结论。
> - 本文件是周检 `docs/WEEKLY_AUDIT_*.md` 的原料，周检必须汇总并 push 到 GitHub。

---

## 2026-12-02

### 问题
- 接手 DeepSeek/Hermes 的 `feature/motorcad_integration` 分支交接书时，其中三处状态描述与实际不符：
  1. 称"基线 tag v1.0_maxwell_stable 在 main @ `2c75bbd`"——实际 `main` @ `086ff4d`，tag 指向 `9d2db98`，`2c75bbd` 是 feature 头。
  2. 未给出 feature 与 main 的领先/落后关系。
  3. 交接书 P3 写"当前约定不上传 GitHub"，但用户 11-29 已给条件性 push 授权。
- 我自己在 11-29 首轮核查时也判断错了一次：说"feature 落后 main 5 个提交"，实际是**领先 5、落后 0**。

### 根因
- 交接书作者凭印象写分支状态，未跑 `git rev-list --left-right --count main...HEAD`。
- 我用 `git log --oneline --all` 目测提交顺序，把"main 的提交出现在列表下方"误读成落后；
  正确做法是直接跑 `--left-right --count` 拿数字。

### 突破
- **A 方案（槽型消台阶）已通过全部硬门禁**：
  - P0 磁路：真机 M2 场探针实测 `B_yoke = 1.1572 T` ≤ 1.45 T **PASS**（原解析估算 1.3615 T，偏差 −15%）
    证据：commit `1d5de9b`
  - P1 电磁：A 方案 5 组槽型 401 点全绿，STALE 全解除
    证据：commit `a71f110`
  - feature 已 push：`6f7f37b` == `origin/feature/motorcad_integration`，领先 main 11 提交、落后 0
- **3D 建模代价已量化**（本轮新算，用于定阶段）：
  2D 网格 68k 单元；8 极 48 槽缩 1/8 模型（45°）+ 沿 Z 拉伸 160 mm、Z 向 10–20 层
  ⇒ 3D 粗估 70 万–140 万单元；3D Transient 单步约为 2D 的 20–50×
  ⇒ **401 点 3D 瞬态在本机一天内跑不完**，必须阶段化。
- `ExportModelImageToFile(<path>, <width>)` 官方签名确认（`MaxwellScriptingGuide.pdf` P434）：
  支持 bmp/gif/jpeg/tiff/wrl，`width` 像素（0=默认）。截图存档可用此 API，不依赖整屏截屏。

### 对 skill 的影响
- 每日任务新增两条**长期要求**：截图存档（`projects/results/figures/YYYY-MM-DD/`）+ 每日经验（本文件）。
- 周检新增三组监督：
  - **G13** 3D 阶段门禁（1/8 模型、阶段 A 定义、与 2D B_yoke 1.1572 T 对照、Magnetostatic 转矩不得当瞬态、阶段 C 限 100 点）
  - **G14** 截图存档（路径规范、`ExportModelImageToFile` 真实性、禁止 ImageGrab 冒充、缺失须说明）
  - **G15** 每日经验→周检汇总并 push GitHub（三节必含：每日问题汇总 / 新突破 / 对 skill 的改进）
- **分工红线固化**：push 只到当前 feature 分支；`merge main` 不自动执行，需用户明确指令。
- license 红线重申：根目录 `100`（lmcksum 输出，含 SERVER/ISSUER/SIGN2）不移动、不删除、不修复；`git ls-files | grep '^100$'` 必须为空。

---
