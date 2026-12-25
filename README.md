# lab-paper-reproduction

把"论文图复现 / 原始数据出图 / 课题组端到端科研工作流"固化成一套可验收、可复现的公开标准与 AI Skill 枢纽。

给 Claude / Codex / DSH 一类 agent 以及课题组成员共同使用：从一键初始化科研工作台，到建 case profile、核数据身份、量版式、声明式出图与严格 QA、可选化学结构式 / DIFFaX / 分子筛笼孔 / Blender CIF 三维渲染，最后交出一套**对得上数据与原图**的交付物和完整溯源记录。

> 不是某篇论文的专用脚本。仓库里的 `references/example-profile.md` 是一个已脱敏的实例，只示范"填好之后长什么样"；严禁向任何公开仓库提交未发表数据。

## 它解决什么

论文图复现与课题组协作翻车，很少是因为不会写代码，而是这几件事：

| 典型翻车 | 本技能与工作流怎么处理 |
|---|---|
| 画出来的图"小一号"、字号偏小 | 先定画布，再按"占图高百分比"反算 pt（`style-profile-template.md`） |
| 逐谱归一化，样品间强度关系被抹平 | 明确禁止把归一化当默认美化；XRD 堆叠统一公共倍率 + 常数 offset（`scifig/powder.py`） |
| PeakFit 的 Peak1-4 直接当 S1-S4 | 强制先核对峰列与分量编号的映射 |
| 只交图，说不清哪一列来自哪个文件 | 图-数据-列对应表 + SHA-256 + 来源层级（raw / processed / fit / figure） |
| "看起来像"就改参数 | 有作者拟合时不重拟合；像素相似不算复现 |
| 多版本 Python 分裂、换台电脑跑不起来 | 统一 Python 3.12 虚拟环境 + 零依赖一键启动器 `lab_launcher.py` / `启动组内科研工作台.cmd` |

## 课题组开源生态枢纽

本仓库作为**组内工作流总控入口**，与以下公开仓库和模板配套使用：

| 组件 | 定位 | 入口 / 用法 |
|---|---|---|
| **[`qwe4559999/scifig-chemistry-charts`](https://github.com/qwe4559999/scifig-chemistry-charts) (`v2.3.0`)** | 声明式科研绘图核心引擎 + 白底交互式 GUI 工作台 + **零依赖 stdio MCP 服务（`scifig-mcp`）** 与可选 `addons/` 插件 | 见下方“3 种超轻量接入方式”，或 `scripts/lab_launcher.py` 一键启动 |
| **本仓库 (`lab-paper-reproduction`)** | 组内总控 AI Skill、可复现 SOP（流 A–E）、一键启动器与通用 Blender CIF 模板 | `SKILL.md`、`docs/group-workflow.md`、`templates/blender-cif/` |
| **[`qwe4559999/scopus-mcp`](https://github.com/qwe4559999/scopus-mcp)** *(可选)* | Elsevier Scopus 文献检索、摘要与作者画像 MCP | 供 AI Agent 辅助文献核对与引文溯源 |

## 两种出图模式

| | 复现模式（有原图） | 新图模式（只有数据） |
|---|---|---|
| 版式依据 | 从原图逐项量 | `references/style-profile-template.md` 的默认值 |
| 关键动作 | 提风格 profile → 复画 → 两列对照 | 定画布 → 算字号 → 出图 → 自检比例 |
| 验收 | 与原图 Δ ≤ 0.3 个百分点，或逐项人工确认 | 刻度 3.0-3.5% 图高、轴标题 5.7-6.2% 图高 |

## 快速开始（3 种超轻量用法）

### 方式一：一句话 Prompt 接入任意 Agent（Antigravity / Claude Code / Codex / Cursor / Gemini CLI）

```text
请安装 https://github.com/qwe4559999/scifig-chemistry-charts（pip install -e .），注册零依赖 MCP 服务 scifig-mcp 并加载 SKILL.md，完成后运行 scifig doctor 验证。
```

### 方式二：一行命令接入零依赖 MCP（无需 fastmcp/pydantic）

```bash
pip install git+https://github.com/qwe4559999/scifig-chemistry-charts.git && scifig agent-setup

# Claude Code 一行注册：
claude mcp add scifig -- scifig-mcp

# 通用 .mcp.json（已内置于 scifig-chemistry-charts 根目录）：
# {"mcpServers": {"scifig": {"command": "scifig-mcp", "args": []}}}
```

内置 **9 个轻量 MCP 工具**（`scifig_doctor`、`scifig_list_templates`、`scifig_probe_data`、`scifig_blind_plot`、`scifig_render_spec`、`scifig_qa_check`、`scifig_micro_edit`、`scifig_analyze_cages`、`scifig_diffax_status`），以及补齐的无头 CLI（`scifig blind`、`scifig workbench --start`、`scifig mcp`、`scifig agent-setup`、`node addons/zeolite-cages/analyze.cjs`、`node addons/chem-editor/cdxml-audit.mjs`）。

### 方式三：完全独立使用（不依赖任何 Agent）

纯 Python 3.9+ 标准库一键启动，自动查找或克隆 `scifig-chemistry-charts`、创建 Python 3.12 `.venv`、发现可选插件并安全挂载外部本地数据目录：

```powershell
# Windows：双击 启动组内科研工作台.cmd，或在终端运行：
.\启动组内科研工作台.cmd --check
.\启动组内科研工作台.cmd --data-dir D:\MyLabData

# 国内网络可使用 GitHub 镜像加速首次拉取：
.\启动组内科研工作台.cmd --mirror https://ghproxy.net/ --also-skills

# macOS / Linux：
python3 scripts/lab_launcher.py --check
python3 scripts/lab_launcher.py --data-dir ~/MyLabData
```

也可直接运行 `scifig workbench` 或 `scifig blind`。

### 安装本仓库总控 AI Skill

```bash
git clone https://github.com/qwe4559999/lab-paper-reproduction.git
cp -r lab-paper-reproduction ~/.dsh/skills/lab-paper-reproduction     # 或 ~/.claude/skills/
```

然后在对话里调用 `/lab-paper-reproduction`，或直接把 `SKILL.md` 喂给 agent。

最小流程：

1. 复制 `references/case-profile-template.md` → `references/<case>.md`，填样品别名、图-数据-列、单位、待核问题。
2. `python scripts/inventory_inputs.py <数据目录> --out inventory.json` —— 只读盘点文件 / 表头 / SHA。
3. 复现模式：从原图量风格；新图模式：按 `style-profile-template.md` 定画布与字号，并用 `scifig-chemistry-charts v2.3.0` 出图与质检。
4. 出图后用 `python scripts/style_fingerprint.py out.png [--ref 原图.png]` 自检版式比例。
5. 按 `references/figure-qa-checklist.md` 与 `docs/group-workflow.md` 逐项验收，交 PNG/SVG/PDF + provenance + 未决问题。

## 目录

```
lab-paper-reproduction/
  SKILL.md                          # 主流程（给 agent 读）
  启动组内科研工作台.cmd              # Windows 一键启动器包装脚本
  docs/
    group-workflow.md               # 组内端到端可复现 SOP（流 A–E、Python 3.12 环境、QA 与防泄漏规范）
  references/
    case-profile-template.md        # 每篇论文先复制这一份
    example-profile.md              # 已脱敏的填好示例
    style-profile-template.md       # 无原图时的默认版式（画布/字号/线宽/填充）
    figure-qa-checklist.md          # 逐项验收清单
    plot-recipes.md                 # 渐变填充、引线、轴标题、图例重排的代码片段
  scripts/
    lab_launcher.py                 # 零依赖跨平台一键启动器（自动拉取、建 venv、发现插件、挂载外部数据）
    inventory_inputs.py             # 只读盘点：文件 / 表头 / SHA
    style_fingerprint.py            # 量版式比例，可与原图两列对比
    figure_geometry.py              # 图例 / 断口 / 说明文字对齐小工具
    check_peak_export.py            # PeakFit 八列检查（可选）
  templates/
    blender-cif/
      studio.py                     # 通用 Blender Cycles PBR 正交软箱渲染库与 CLI 模板
      verify_blend.py               # 通用 .blend SVD 刚体变换与渲染完整性审计脚本
      README.md                     # CIF → Blender 三维刚体出图与复验说明
  LICENSE
```

## 设计原则

- **数据身份优先于画风**：先确认这一列是什么，再谈配色。
- **比例优先于绝对字号**：先定画布，再按占图高百分比算 pt。
- **公开代码与私有数据物理隔离**：未发表数据只放外部本地目录，通过 `--data-dir` 挂载，绝不入库。
- 先找数值，不要看到图就截图；只有截图时标"参考图复用"，不要写成"数值重建"。
- 平滑不是拟合，偏移不是基线校正，平涂不是填充，刚体渲染严禁非均匀拉伸。
- 一个入口 + 每篇论文一个 profile，不是一堆脚本的拼盘。

## 已验证 / 局限

- 在一个真实的 Cu-MAZ 体系上做过完整试点（Fig1-Fig6 + SI），版式比例复核到 0.2-0.3 个百分点内。
- `style_fingerprint.py` 只适用于"规则矩形面板 + 有边框"的图；断轴很多、面板框不完整的图会给出不可信提示，按 checklist 手工量。
- 光谱读取（`.spa` 等）依赖 `spectrochempy-omnic`，PDF 预览依赖 `pypdfium2`，晶体结构双库复核依赖 `ase` 与 `gemmi`，**不在本仓库内**，需要按需安装。
- DIFFaX 1.812 源码受上游版权保护，**绝不随仓库分发**，需按 `docs/group-workflow.md` 指引自行获取。
- 欢迎用你自己的论文来提 issue / PR 补通用规则或模板（**请勿上传未发表数据**）。

## 许可

MIT，见 [LICENSE](LICENSE)。
