# 课题组端到端可复现科研工作流 SOP

> **适用对象**：课题组全体成员与配套 AI Agent。  
> **核心目标**：用统一的 Python 3.12 环境、声明式出图引擎与严格的溯源/QA 规范，打通从**科研图表、化学结构式、DIFFaX 层错 XRD 模拟、CIF 三维刚体出图到分子筛 SOD 笼孔拓扑识别**的完整可复现链路，同时确保**公开代码与未发表数据严格物理隔离**。

---

## 1. 公开工具生态总览

| 仓库 / 模块 | 许可 | 职责定位 |
|---|---|---|
| [`qwe4559999/scifig-chemistry-charts`](https://github.com/qwe4559999/scifig-chemistry-charts) (`v2.3.0`) | MIT | **核心科研出图、工作台与零依赖 MCP**：声明式 Matplotlib 引擎、9 类化学图型 SOP、`editing.py`、`powder.py`、`qa.py`、白底前端、`desktop.py` 及 stdio MCP 服务 `scifig-mcp`（9 工具 + `.mcp.json` + `scifig agent-setup`） |
| `scifig-chemistry-charts/addons/` *(可选内置插件)* | MIT / Apache-2.0（见 `THIRD_PARTY_NOTICES.md`） | 三个按需装配模块：`zeolite-cages`（零依赖 JS/Python SOD 拓扑）、`chem-editor`（Ketcher 3.21 + `cdxml.js`）、`diffax-runner`（薄封装层，不含上游受版权保护源码） |
| [`qwe4559999/lab-paper-reproduction`](https://github.com/qwe4559999/lab-paper-reproduction) | MIT | **组内工作流与 AI Skill 枢纽**：总控 `SKILL.md`、本 SOP、只读盘点与版式指纹脚本、一键启动器 `lab_launcher.py`、通用 Blender CIF 模板 `templates/blender-cif/` |
| [`qwe4559999/scopus-mcp`](https://github.com/qwe4559999/scopus-mcp) *(可选)* | MIT | Elsevier Scopus 文献检索、摘要与作者画像 MCP，供 Agent 核对参考文献 |

---

## 2. 统一开发环境初始化（规避多版本 Python 分裂）

> **常见踩坑警示**：同一台电脑上若同时存在多个 Python 解释器（例如默认 `python` 为 3.13 仅装了 RDKit，而 `py -3.12` 装了 Matplotlib），极易出现“能画图但缺少晶体/化学库”的环境分裂。**务必统一在单一 Python 3.12 虚拟环境（`.venv`）内运行全部 Python 工具。**

### 2.1 一键自动初始化（推荐）

使用仓库自带的零第三方依赖启动器（纯 Python 3.9+ 标准库）：

```powershell
# Windows：双击仓库根目录 启动组内科研工作台.cmd，或在终端执行：
.\启动组内科研工作台.cmd --check
.\启动组内科研工作台.cmd --data-dir D:\MyLabData

# 若在国内无代理环境下首次拉取，可指定 GitHub 镜像并同步拉取 Skill 仓库：
.\启动组内科研工作台.cmd --mirror https://ghproxy.net/ --also-skills

# macOS / Linux：
python3 scripts/lab_launcher.py --check
python3 scripts/lab_launcher.py --data-dir ~/MyLabData
```

启动器会自动完成：
1. 查找或自动克隆 `scifig-chemistry-charts` 至 `~/LabTools/scifig-chemistry-charts`；
2. 检测 `uv`（优先）或 `py -3.12` / `python3`，创建 `<repo>/.venv` 并执行一次 `pip install -e .`（通过 `pyproject.toml` 哈希缓存实现后续秒开）；
3. 自动发现并按需启用 `addons/` 中的可选插件（缺少可选工具链时优雅降级，绝不崩溃）；
4. 通过 `--data-dir` 将个人本地私有数据目录挂载到 `SCIFIG_DATA_DIR` / `SCIFIG_WORKSPACE`，不污染 Git 仓库。

### 2.2 手动安装核心与可选扩展依赖

```powershell
git clone https://github.com/qwe4559999/scifig-chemistry-charts.git
cd scifig-chemistry-charts
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 核心绘图与工作台（matplotlib/numpy/pandas/scipy/pillow/openpyxl/xlrd/olefile/pymupdf）
pip install -e .

# 按需安装扩展包（建议组内一次装齐）
pip install rdkit                     # 流 B：SMILES 规范化与结构式往返核对
pip install ase gemmi                 # 流 D/E：晶体结构双库独立回读复验
pip install pytest playwright         # 开发回归测试
python -m playwright install chromium
```

### 2.3 伴生工具链（按需安装）

| 适用流程 | 工具要求 | 配置要点 |
|---|---|---|
| **流 B（结构式）** / **流 E（SOD 笼孔）** | **Node.js 20+ LTS** | `zeolite-cages` 零外部依赖，启动器自动执行 `node build.cjs`；`chem-editor` 首次加 `--build-chem`（或手动 `npm ci --legacy-peer-deps && npm run build`） |
| **流 C（DIFFaX 模拟）** | **`gfortran 13+`** + **自备上游 DIFFaX 1.812** | 按上游版权要求自行获取 `DIFFaX.f`、`DIFFaX.inc`、`DIFFaX.par`、`data.sfc` 放入 `addons/diffax-runner/source/`（绝不从公开 GitHub 分发） |
| **流 D（Blender 3D 出图）** | **Blender 4.2+ / 5.x**（OPTIX GPU 或 CPU） | 未加入系统 `PATH` 时设置环境变量 `BLENDER_BIN=/path/to/blender` |
| **AI Agent / MCP 接入（可选）** | Antigravity / Claude Code / Codex / Cursor / Gemini CLI | ① 一句话让 Agent 安装 `scifig-chemistry-charts` 并注册 `scifig-mcp`；② 一行命令 `pip install git+https://github.com/qwe4559999/scifig-chemistry-charts.git && scifig agent-setup`（Claude Code：`claude mcp add scifig -- scifig-mcp`）；③ 零依赖 `.mcp.json` 已内置仓库根目录，暴露 9 个轻量 MCP 工具（`scifig_doctor`、`scifig_list_templates`、`scifig_probe_data`、`scifig_blind_plot`、`scifig_render_spec`、`scifig_qa_check`、`scifig_micro_edit`、`scifig_analyze_cages`、`scifig_diffax_status`）。不用 Agent 也可直接独立运行启动器或 CLI。 |

---

## 3. 五条标准可复现业务流（Flows A–E）

### 流 A：科研图表绘制与严格质检（SciFigStudio + `lab-paper-reproduction`）

- **输入**：原始仪器导出表（`.csv` / `.xlsx` / `.txt`）或已验证汇总表；先复制 `references/case-profile-template.md` 登记样品别名、物理量列与单位。
- **操作**：
  ```powershell
  # 1. 只读盘点输入文件、表头与 SHA-256 指纹
  python scripts/inventory_inputs.py <外部数据目录> --out inventory.json

  # 2. 启动工作台（或无头 CLI 渲染与 QA）
  python scripts/lab_launcher.py --data-dir <外部数据目录>
  scifig render <spec.json> --out <out_dir>
  scifig qa <spec.json>

  # 3. 核验版式比例指纹
  python scripts/style_fingerprint.py <out.png> [--ref <原图.png>]
  ```
- **科学红线**：
  - 数据身份优先于画风；核清列与峰分量映射，**严禁将逐谱自归一化当作默认美化**。
  - 有作者拟合曲线时不擅自重拟合；平滑不是拟合，纵向偏移不是基线校正。
- **验收指标**：`qa.json` 严格通过（`strict_pass: true`、`text_overlap_count: 0`、`out_of_bounds_count: 0`、`legend_data_overlap_count: 0`）；出版默认 `600 dpi`、`Times New Roman`；刻度 3.0–3.5% 图高、轴标题 5.7–6.2% 图高。
- **交付件**：`<fig>.json`、`<fig>.{png,svg,pdf}`、`<fig>.provenance.json`、`<fig>.qa.json`。

---

### 流 B：化学结构式与 `.cdxml` 双向编辑（`addons/chem-editor`）

- **输入**：工作底稿 `.ket` 或协作者提供的 `.cdx` / `.cdxml` 文件。
- **操作**：
  ```powershell
  # 首次构建并启动结构式标签页
  python scripts/lab_launcher.py --build-chem --start structure
  # 无头 CDXML 箭头引用与 SupersededBy 审计（纯 Node 零依赖）
  node addons/chem-editor/cdxml-audit.mjs sample.cdxml --json
  ```
  编辑原子/键/反应式后，同步保存 `.ket`（可继续编辑底稿）、`.cdxml`（ChemDraw 交换文件）和 `.svg`（论文矢量图）。
- **科学红线**：
  - ChemDraw 另存反应式时会将反应步骤箭头改为引用 `graphic` 并通过 `SupersededBy` 指向新箭头节点；必须通过 `cdxml.js` 追踪完整引用链并排查断链/循环引用，禁止仅按初始对象 ID 读取。
  - 用于软件测试的临时取代基结构不得混入正式催化实验目录。
- **验收指标**：用 RDKit 生成保留立体化学的规范化 SMILES，反应物与产物逐一核对一致；`step-audit.json` 无断链、无循环引用。
- **交付件**：`.ket`、`.cdxml` / `.cdx`、`.svg`、审计与比对记录。

---

### 流 C：分子筛堆垛层错 DIFFaX 在线计算与复核（`addons/diffax-runner`）

- **输入**：用户自备放入 `addons/diffax-runner/source/` 的 DIFFaX 1.812 源码，堆垛概率 `p`（`0.01–0.99`）、扫描范围 `scan.dif`、伪 Voigt 展宽参数（`U, V, W, η`）、波长 `λ`，以及可选外部实测 XRD 文本（仅作局部谱形对照）。
- **操作**：
  ```powershell
  python scripts/lab_launcher.py --start diffax --data-dir <外部XRD目录>
  ```
  在左侧「计算」面板填写参数后点击「计算并绘图」，完成后下载包含完整输入与日志的 `.zip` 归档包。
- **科学红线**：
  - **`p` 是层间同向堆垛转移概率，不得直接解释为实验样品的相含量百分比**。
  - **堆叠谱必须采用统一公共缩放倍率**（`common_scale = 1 / max(all)`）+ 等距纵向偏移，严禁逐条曲线 0–1 归一化而扭曲不同 `p` 之间的相对峰强。
  - 仅在显式标明的局部窗口谱形对照图中允许按窗口各自最大值归一化，且必须在图注中明示“仅比较峰位与谱形，未拟合”。
  - 展宽参数必须满足 Caglioti 正定性检验（`U tan²θ + V tanθ + W > 0`）。
- **验收指标**：模拟谱与历史基准参考谱逐点三列误差为 `0`；生成的声明式图件全部通过 `scifig qa`（`0` 重叠、`0` 越界）。
- **交付件**：完整 `results.zip`（`.dat`、`scan.dif`、`patterns.csv`、`unbroadened.csv`、`job.json`、日志）及图件四件套。

---

### 流 D：CIF → Blender 三维刚体出图与几何复验（`templates/blender-cif/`）

- **输入**：原始晶体结构文件（`.cif` / `.vasp` / `CONTCAR`）。
- **操作**：
  1. **输入锁死与双库回读**：计算源结构 `SHA-256`，分别用 `ASE` 与 `Gemmi` 独立读取比对坐标，确认无格式转译漂移。
  2. **对称展开或连通清理**：对含空间群对称性的 CIF 先展开为完整 `P 1` 晶胞；若需移除客体/溶剂用于示意图展示，按明确元素对截断与连通分量清理，保存为未重新弛豫的 `*-clean.cif` 并注明“仅作展示清理”。
  3. **纯刚体变换与 Cycles 正交渲染**：基于 [templates/blender-cif/studio.py](../templates/blender-cif/studio.py) 施加纯右手系旋转与统一比例尺缩放，输出透明 RGBA PNG、`.blend` 源文件及 2D 原子屏幕投影坐标 JSON。
  4. **后验 `.blend` 刚体审计**：
     ```powershell
     & $env:BLENDER_BIN --background --python templates/blender-cif/verify_blend.py -- `
       --blend-dir ./blends --render-dir ./renders --source ./sample.vasp
     ```
- **科学红线**：
  - **严禁非均匀缩放或手工拖动单个原子位置**：全部场景必须保持刚体变换（`det(R) > 0.99999`）。
  - 去除客体/隐藏端氧的展示副本不可冒充重新优化的裸表面构型；示意性高亮位点数不得解读为真实实验负载量。
- **验收指标**：`ASE` vs `Gemmi` 坐标差 `< 1.5e-5 Å`；`verify_blend.py` SVD 复验全部通过（`det(R) > 0.99999`、原子残差 `< 4e-6 Å`、键长偏差 `< 4e-6 Å`、无外部未打包贴图或外链库）。
- **交付件**：清理后结构文件、`.blend` 源文件、透明高清 `.png`、2D 原子地标 `.json`、`verify_blend` 核验报告与可编辑 `.svg`。

---

### 流 E：CIF → 分子筛 SOD 笼孔拓扑识别与孔口量距（`addons/zeolite-cages`）

- **输入**：显式 **`P 1` 正交晶胞** `.cif` 或 `.vasp`（占用率 `1.0`、纯硅骨架 + 可选客体原子；公开演示使用内置合成 IZA 样本 `test-sod.vasp`）。
- **操作**：
  ```powershell
  cd addons/zeolite-cages
  # 1. 运行全量算法不变性回归测试（多截断、原点平移、扩胞、异常输入拒绝）
  node check.cjs
  # 无头 JSON 结构分析（供脚本与 MCP 工具调用）
  node analyze.cjs test-sod.vasp --period abc --json

  # 2. 生成离线交互查看器（默认使用公开 test-sod.vasp；分析私有结构时通过 --input 指定外部路径）
  node build.cjs
  # 或分析外部私有结构（输出也放到外部目录！）：
  node build.cjs --input D:\MyLabData\sample.cif --out D:\MyLabData\sod-viewer.html

  # 3. 独立 Python 脚本交叉复核对位氧间距与环极差
  python ring_check.py --input test-sod.vasp
  ```
- **科学红线**：
  - **客体原子不参与骨架拓扑建图**：先以 `1.10 Å < d(Si, O) < 1.90 Å` 建立 `Si–O–Si` 桥氧图、提取无捷径 4R/6R 环面并完成 24-T 截角八面体装配，**之后**再按 `d(M, O) < 2.30 Å` 将客体位点归属到环面。
  - **严格区分几何核间距与有效孔径**：对位桥氧空隙 `gap = d(O–O) - 2 × 1.35 Å` 仅反映静态骨架几何，未计入金属原子遮挡、非平面翘曲与底物动力学半径，**不可直接等同于有效孔径或底物可达性结论**。
- **验收指标**：`node check.cjs` 全绿；环面计数闭环校验通过（`独立环面数 + 共享面数 = 笼数 × 14`）；JS 与独立 Python 复核对位氧间距最大偏差 `< 1.1e-6 Å`。
- **交付件**：离线交互 HTML、BOM UTF-8 CSV（笼中心、环面、共享关系、环口量距）、单笼 `P 1` CIF 与回归日志。

---

## 4. 组内统一交付与溯源硬规则（6 条）

1. **原始数据只读并锁哈希**：任何脚本不得原地改写原始仪器导出或 DFT 输出；交付目录必须附带输入文件 `SHA-256` 清单（`inventory.json` 或 `.provenance.json`）。
2. **一图四件套交付**：每张正文或 SI 图必须成套提交：`spec.json`（或源码脚本）+ 矢量稿（`.svg` / `.pdf`）+ `600 dpi` 位图（`.png`）+ 质检与溯源记录（`.qa.json` + `.provenance.json`）。
3. **禁止无依据的视觉修饰**：禁止把逐谱自归一化、平滑滤波、非刚体拉伸当作默认美化；任何裁剪、去客体或局部窗口归一化必须在图注与记录中显式声明。
4. **双工具交叉复核关键数字**：进入论文正文的关键结构距离、坐标变换与峰位数据，至少经两套独立工具链交叉验证（`ASE` + `Gemmi`、JS + Python、Fortran 复算 + 参考谱）。
5. **公开代码与私有数据物理隔离**：所有未发表晶体结构、内部实验 XRD/光谱、受版权保护的第三方源码（如 DIFFaX 1.812）只保存在外部本地/课题组内网目录，通过 `--data-dir` 挂载；**公开仓库一律使用公开 IZA 结构或合成演示数据**。
6. **推送必过自检门禁**：任何面向公开仓库的提交或发版前，必须通过自动化测试（`unittest`/`pytest`、`node check.cjs`、`py_compile`）以及下方第 5 节的推送前防泄漏检查。

---

## 5. 开源合规与推送前自检门禁

### 5.1 严禁提交至公开仓库的文件类别

- **受版权保护的上游源码**：`DIFFaX.f`、`DIFFaX.inc`、`DIFFaX.par`、`data.sfc`（无开源再分发许可，必须由用户自行获取）。
- **未发表原始与派生数据**：课题组未发表 `.cif`/`.vasp` 坐标、内联了私有坐标的离线 HTML、内部实验 XRD 原始扫描（`.TXT`/`.csv`）、论文手稿原图与 `.blend` 渲染成品。
- **第三方构建产物与本地轮子**：`node_modules/`、`dist/`、`.venv/`、预编译本地 `.whl`（依赖一律声明在 `pyproject.toml` / `package.json`）。
- **个人路径与内部目录名**：任何包含个人用户名路径或本地绝对盘符路径的硬编码。

### 5.2 推送前快速扫描（PowerShell / Git）

在待推送仓库根目录执行（任意一条命中非预期输出即阻断推送）：

```powershell
# 1. 检查是否误跟踪受版权源码、构建产物或大型二进制文件
git ls-files | Select-String -Pattern '(DIFFaX\.(f|inc|par)|data\.sfc|workbench_runs|\.blend$|\.mp4$|^(node_modules|dist|build|\.venv|__pycache__)/)'

# 2. 检查已跟踪文本是否残留个人绝对路径
git grep -n -E '([A-Za-z]:\\Users\\|/Users/[^/]+/|/home/[^/]+/)'

# 3. 核对许可证与第三方声明文件存在
Test-Path LICENSE
```
