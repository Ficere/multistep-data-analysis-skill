# SUBMISSION — 科研数据可视化：图上的每个元素都能回到原始数据

## 好任务

**真实问题**：科研图件最常见的失败不是「画不出来」，而是**图与数据对不上**：把无序分类的比较画
成饼图，把时间序列画成并列柱；坐标轴截断基线或把对数轴当线性轴；误差线不写清是 SD、SEM 还是
95% CI，不写 n；配色在灰度打印或色觉障碍读者眼中不可区分；图注脱离正文读不懂；清洗时静默丢行，
换一台机器重跑得到另一张图。审稿人和读者无法从图上看出结论是否来自数据。

**为什么值得做**：一张图要进入投稿或正式报告，必须同时满足三点：图形选择与数据结构/分析目的
匹配；图上每个数值、误差线、坐标轴与统计标注都能从原始表复算并逐元素核对；从原始数据到成图的
链条能被他人按记录独立重跑。现有绘图 Agent 常在「生成一张漂亮的图」后停下，没有把清洗口径、
统计检验、图注定义、灰度/色盲可读性和导出规格串成可复核的门禁。本 Skill 把这条链条固化为
「数据画像 → 声明式图件规格 → 确定性统计/渲染 → 图注 → 独立审计 → 契约组装」的可重复流程。

**边界**：不做实验设计、统计方法创新、论文正文写作与图像后期美化；不做交互仪表盘；相关不等于因果；
统计检验覆盖比较/相关/简单 OLS，不对重复测量/混合模型/生存分析作承诺。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、12 条不可违反规则、
运行契约、Step 0–7 工作流、异常表、限制、文件分工）。平台把 Skill 装到 `/skills/weekly-skill`，
Agent 在 `/input/case.json` + `/input/task.md` + 数据文件上按 `SKILL.md` 执行，产物写 `/app/output`，
`result.json` 含 `case_id` 与全部 `output_contract` 字段。只依赖 Python 3 标准库。

**文件清单**（42 个文本文件，约 460 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、硬规则、图型选择表、spec 字段、异常处理、限制 |
| `scripts/probe_env.py` | Python/库/字体/渲染后端探测 |
| `scripts/discover_case.py` | 扫描 `/input`：case_id、task.md、`output_contract`、CSV/TSV/JSON/JSONL/SQLite 表 + case.json 内嵌数组 → `tables.json`/`discovery.json`/`case_facts.md` |
| `scripts/profile_data.py` | 列类型/缺失/重复/范围/类别/图型建议 → `data_profile.md`/`.json`/`suggested_charts.json` |
| `scripts/datalib.py` | 读表（CSV/TSV/JSON/JSONL/SQLite/xlsx 可选）、类型推断、画像、契约解析、JSON 展平 |
| `scripts/prep.py` | 透明清洗：缺失/重复/离群/过滤/派生，逐步 `rows_before/after/removed/examples` 与行数对账 |
| `scripts/statslib.py` | 仅标准库统计：描述统计、Welch/Student t、单因素 ANOVA、Kruskal-Wallis、Mann-Whitney、卡方、Fisher、Pearson/Spearman、OLS（系数/CI/VIF/残差）、Holm/BH/Bonferroni、Cohen's d/η²/rank-biserial |
| `scripts/figspec.py` | spec 规范化、清洗调用、分组统计/检验/拟合/直方图/相关矩阵、**自动图注**（n、误差线定义、检验、数据准备）、需求检查 |
| `scripts/figlib.py` | 小型矢量画布：SVG（mm 物理尺寸）+ 2× 超采样内置 PNG（5×7 点阵字体、ASCII 转写、OKabe-Ito 调色板、灰度亮度函数） |
| `scripts/render_figure.py` | 7 种图型：bar / grouped_bar / box / scatter / line / histogram / heatmap；布局、nice 刻度、对数轴、误差线、图例、数值标签、p 括号/副标题、热图色标与星号 |
| `scripts/compute_stats.py` | 校验 spec → 清洗 → 统计/检验 → `stats.json`、`prep_<id>.json` |
| `scripts/audit_figure.py` | **独立重算**并审计：数据↔统计↔图形↔图注↔文件（26 类检查） |
| `scripts/assemble_outputs.py` | 复制图件、生成报告/审计摘要/计划/`reproduce.sh`、契约映射、`result.json` |
| `scripts/caseio.py` | 输入发现与 `output_contract` 字段→产物映射（文件名提示/键名启发式/Agent 覆盖） |
| `scripts/selfcheck.py` | 合成案例端到端自检（48 项，含负例与空输入） |
| `reference/*.md` | 图型选择矩阵、编码规则、图注指南、导出规格、质量检查表、spec schema |
| `templates/figure_spec.template.json` | 声明式图件规格起点 |
| `examples/` | 合成输入与运行输出（仅文本；SVG 保留，PNG 因包内禁二进制而省略） |

**关键设计（逐条对照 rubric）**：

- **实际效果·任务完成度**：不是给建议，而是真的产出**可投稿图件**——矢量 SVG + 300 dpi PNG +
  绘图数据 CSV + 独立图注 + 报告 + 审计；7 种图型覆盖比较/分布/相关/趋势/相关矩阵。
- **实际效果·正确性**：所有图上数字来自 `compute_stats.py` 对原始表的重算；`audit_figure.py`
  **不信任 `stats.json`**，用原始表重跑清洗与统计再对比；柱高/误差线/散点数/直方图计数/热图矩阵
  与 `figure_data.csv` 逐项核对；柱状图强制零基线；对数轴用 10 的幂刻度；统计检验由 spec 决定，
  p 值只出现在 `stats.json` 与自动标注中，不能手写。
- **实际效果·完整性**：坐标轴「变量（单位）」、图例、误差线定义、每组 n、统计标注、色标/星号、
  图注、导出规格、清洗日志、来源 sha256、限制/不确定性全部落盘。
- **实际效果·可核验性**：`result.json` 记录输入文件 sha256、表与行数、每个图的 key_results、
  artifacts（sha256/bytes）、change_log、reproduce.sh 命令序列；同一输入重跑 SVG/PNG 字节一致。
- **使用增益**：把「读题 → 选图 → 清洗 → 统计 → 画图 → 写图注 → 自查」压缩为 6 条可复制命令
  + 一份 JSON 规格；审计直接指出缺什么（`stats_mismatch`/`caption_complete`/`ylabel`/`file_missing`…），
  减少重画、格式调整、人工核对与返工。
- **创新增益**：(1) **数据↔统计↔图↔图注的独立审计门禁**（重算而非自查）；(2) **色觉友好 + 灰度
  第二编码**：Okabe-Ito 调色板 + 直接数值标签/点形/线型，审计计算亮度差并在需要时断言第二编码；
  (3) **自动生成可审计图注**：从 `stats.json` 取 n、误差线定义、检验统计量/自由度/p/效应量；
  (4) **仅标准库的矢量+光栅双后端**：同一显示列表输出 SVG 与 300 dpi PNG，无 matplotlib/cairo
  依赖，确定性可复现；(5) **透明清洗规则引擎**：缺失/重复/离群/过滤/派生逐步记录行数与受影响行，
  rows_in − removed = rows_out 由审计核对。
- **可靠体验**：中英文触发词；声明式 spec（最小只需 `chart/table/x/y`）；CSV/TSV/JSON/JSONL/SQLite
  （多表）+ case.json 内嵌数组；CJK 列名/编码回退（utf-8-sig/utf-8/gb18030/latin-1）；异常表覆盖
  缺值、少样本、类型混杂、缺单位、类别过多、空表、SQLite 多表、宽/长表、中文乱码、xlsx 不可读、
  审计失败与时间不足的部分交付；`status` 只有 `ok/partial/failed`，未映射契约字段如实记
  `contract_missing`。
- **生态贡献**：`SKILL.md` + 6 份 reference + 模板 + 合成示例 + 48 项自检；脚本无案例硬编码，
  换数据/换问题只需改 spec；公开 GitHub 仓库。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/profile_data.py" --work "$W"
# 读 task.md / case_facts.md / data_profile.md，写 $W/figure_spec.json（见 templates/）
python3 "$SKILL/scripts/compute_stats.py" --work "$W"
python3 "$SKILL/scripts/render_figure.py" --work "$W"
python3 "$SKILL/scripts/audit_figure.py" --work "$W"          # 必须 RESULT: PASS
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`（91 行混凝土强度 CSV，含缺失、重复行、中文列名）、实际输出
`examples/example_output/`（`case_id=SYN-VIZ-01`，**仅为示例**，非平台固定案例）。

**适用条件**：任意表格数据 + 一个可视化问题；数据可为 CSV/TSV/JSON/JSONL/SQLite 或 case.json
内嵌数组；x 可为数值/类别/日期（字符串）。**不适用**：地图、网络图、3D、动画、分面拼图（可拆多图）。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work/_selfcheck` → **`RESULT: PASS (48/48 checks)`**：
   - 发现 91 行 CSV + 40 行 SQLite（`study.sqlite:samples`）两张表，`case_id`/6 个契约字段读取正确；
   - 画像：1 个缺失值被计数、1 行完全重复被识别、中文列名 `混合类型` 正确推断为 categorical；
   - 单图：89/91 行进入绘图（1 缺失 + 1 重复的日志可对账），3 组 n=29/30/30，均值 42.8/46.1/51.7 MPa，
     one-way ANOVA F(2,86)=7.70、p<0.001（η²=0.15），两两 Welch + Holm 校正；
   - 审计：`PASS`（pass=29, warn=0, fail=0，示例）；`result.json` `status=ok`，6 个契约字段均映射到
     非空文件；SVG 物理宽度 90 mm；PNG 预览 1063×850 px（300 dpi）；图注含 `n = 29 to 30 per group`、
     `± 1 SD`、ANOVA；报告含 Cleaning log 与图型理由；
   - 确定性：重跑全流程 SVG 与 PNG **字节完全一致**；
   - 8 图全图型：bar / grouped_bar / box / scatter（Pearson r=0.71、OLS R²=0.50）/ histogram / line
     （数值 x 两组各 3 点、95% CI 误差线）/ heatmap（r 矩阵 + 星号 + 色标）/ 来自 SQLite 的 bar，审计
     全通过，`result.json` 列出 8 图并合并图注到契约文件名；
   - 负例：篡改 `stats.json` 均值 → `stats_mismatch`；删 SVG → `file_missing`；未知列 → compute_stats
     非零退出；图注缺 n → `caption_complete` fail；未映射契约字段 → `status=partial` +
     `contract_missing`；空输入 → 零表、拒绝计算（不虚构数据）。
2. **示例运行**：`examples/synthetic_case` → `examples/example_output`（2 图，SVG-only）：
   审计 `pass=29 warn=0 fail=0`，`result.json` `status=ok`；见 `examples/example_output/`。
3. **SHA 可核验**：`result.json.artifacts` 记录每个输出文件 sha256 与 bytes；输入文件 sha256 记录在
   报告与 `sources` 中。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地「基础 Agent vs Skill Agent」对照——该对照由平台在固定案例 × 3 次重复上产生；本包提供
  可复跑流程、合成自检与可复算的证据链。
- 隐藏案例的字段名/单位/问题需由 Agent 读题后写入 `figure_spec.json`：映射错误（例如把类别列当
  数值列）会传到统计与图；`profile_data.md`、审计与报告的限制段会暴露问题，但最终仍需回到
  `task.md` 核对。
- PNG 预览的内置点阵字体不含 CJK 字形（SVG 含完整中文）；正式投稿以 SVG 为准，或在运行时环境中
  用带 CJK 字体的工具再光栅化。
- 统计覆盖比较、相关与简单 OLS；正态性用偏度/峰度阈值筛查（非正式检验）；重复测量、混合模型、
  生存分析、因果推断不在范围内。
- 审计验证内部一致性与版式规范，不能替代领域评审对「问题与图型是否匹配」的最终判断。
