# SUBMISSION — 多步骤数据分析：从原始表到可复算的报告

## 好任务

**真实问题**：科研数据交给 Agent 时通常是一批原始表格加一句需求。真正难的是**多步骤编排**——导入、
字段核对、清洗、统计假设、检验/建模、作图、报告回填，每一步依赖上一步；任何一步口径走偏，后面的
数字和结论整体失真。现有 Agent 的典型失败是：任务边界不清（不知道用哪张表、算哪一列）；换一份同
结构数据就跑不动；清洗时静默丢行、说不清删了多少行按什么规则；统计检验不看前提、不做多重比较校正；
报告里的数字是手抄的，与结果对不上；失败时只剩一句结论，无法定位哪一步坏了；结果进不了真实科研
流程，科研人员还得自己重做一遍。

**为什么值得做**：一份能进入组会/投稿/内部评审的分析报告必须同时满足：每一步口径显式可查（清洗
规则与行数影响、排除的 n、假设筛查结果）；数字可回算（报告里的数与结果文件、清洗后的数据一致）；
同一输入换人按记录重跑得到同样结果；失败和限制不被掩盖。本 Skill 把「声明式分析计划 → 确定性
清洗/统计/图表 → 报告数字 claim 登记 → 独立重算校验 → 契约组装」固化为可重复流程。

**边界**：不做实验设计、因果推断、复杂模型（混合效应、生存分析、多重插补、SEM）、机器学习与
论文写作；观测数据只报告关联不推断因果；不预置任何正式案例答案。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、12 条不可违反规则、
运行契约、Step 0–7 工作流、计划 schema、清洗规则、异常表、限制、文件分工）。平台把 Skill 装到
`/skills/weekly-skill`，Agent 在 `/input/case.json` + `/input/task.md` + 数据上执行，写 `/app/output`，
`result.json` 含 `case_id` 与全部 `output_contract` 字段。只依赖 Python 3 标准库。

**文件清单**（56 个文本文件，约 600 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、硬规则、计划示例、分析类型表、清洗规则、异常处理、限制 |
| `scripts/probe_env.py` | Python/库探测 |
| `scripts/discover_case.py` | 扫描 `/input`：case_id、task.md、`output_contract`、CSV/TSV/JSON/JSONL/SQLite 表 + 内嵌数组 |
| `scripts/profile_data.py` | 列类型/缺失/重复/范围/类别/图型建议 → `data_profile.md` |
| `scripts/datalib.py` | 读表（CSV/TSV/JSON/JSONL/SQLite/xlsx 可选）、类型推断、画像、契约解析 |
| `scripts/prep.py` | 透明清洗引擎：缺失（drop/mean/median/group_median/constant/flag/drop_column）、重复（exact/keys）、离群（IQR/z-score；flag/remove/winsorize）、过滤、派生；逐步行数对账 |
| `scripts/statslib.py` | 仅标准库统计：描述统计、Welch/Student t、单因素 ANOVA、Kruskal-Wallis、Mann-Whitney、卡方、Fisher、Pearson/Spearman、OLS（系数/SE/t/p/CI、R²/adj R²、F、VIF、残差）、Holm/BH/Bonferroni、Cohen's d/η²/rank-biserial/Cramér's V |
| `scripts/run_pipeline.py` | 核心：数据集（选择/rename/SQL 派生）→ 清洗 → 7 类分析（descriptive / group_comparison / correlation / regression / contingency / frequency / sql）→ 自动图表 → 报告（claim 登记）→ `analysis_results.json`/`cleaning_audit.json`/`cleaning_impact.csv`/`charts_meta.json`/`run_notes.json`；计划/分析失败如实记录 |
| `scripts/reportfmt.py` | 数字/表格行格式化器 + `ClaimBook` + 路径解析（run 与 validate 共用） |
| `scripts/charts.py` | 自动图表：柱状图（均值±SD、n、检验副标题）、散点（OLS 线+注释）、直方图、折线；SVG + 300 dpi PNG + 数据 CSV |
| `scripts/validate_outputs.py` | **独立校验门禁**：报告 claim 重推导、清洗行数对账、从 `cleaned/*.csv` 重算均值/SD/n、Pearson r、OLS 系数/R²、列联表、频数、图表文字与结果一致、契约字段 → `validation.json` |
| `scripts/assemble_outputs.py` | 复制产物、生成 `figure_captions.md`/`analysis_audit.md`/`reproduce.sh`、契约映射、`result.json` |
| `scripts/caseio.py` | 输入发现与 `output_contract` 字段→产物映射 |
| `scripts/figlib.py` | 小型矢量画布（SVG + 2× 超采样内置 PNG） |
| `scripts/selfcheck.py` | 合成案例端到端自检（54 项，含负例与部分交付） |
| `reference/*.md` | 计划 schema、统计指南（检验选择/假设/效应量/措辞）、报告与数字回填、质量检查表 |
| `templates/analysis_plan.template.json` | 分析计划模板 |
| `examples/` | 合成输入与实际输出（仅文本；SVG 保留，PNG 因包内禁二进制而省略） |

**关键设计（逐条对照 rubric）**：

- **实际效果·任务完成度**：真的走完整条链——数据发现 → 字段映射 → 清洗 → 描述/比较/相关/回归/
  列联/频数/SQL → 图表 → 报告 → 校验 → 契约交付；不是给一段分析建议。
- **实际效果·正确性**：所有数字由确定性引擎从清洗后的行算出；`validate_outputs.py` **不信任报告
  和结果**——从 `work/cleaned/<id>.csv` 重算分组均值/SD/n、Pearson r、OLS 系数与 R²、列联表、频数
  并对比；测试统计量用自实现的 t/F/卡方/正态分布函数，不依赖 SciPy。
- **实际效果·完整性**：每个分析给出方法、结果表、假设筛查、排除的 n、效应量；报告含数据对齐、
  清洗日志、图表、可复现命令、限制与不确定性；`result.json` 提供机器可读的关键结果。
- **实际效果·可核验性**：报告里每个数字/表格行都在 `report_claims.json` 登记 `source`（结果路径）与
  `format`；校验重推导并确认出现在报告中。改报告数字或改结果都会被拒绝；清洗每步
  `before − removed = after`，数据集 `rows_in − removed = rows_out = cleaned CSV 行数`。
- **使用增益**：把「读题 → 字段映射 → 清洗 → 统计 → 图表 → 报告 → 自查」压缩为 5 条可复制命令 +
  一份 JSON 计划；报告自动生成且数字可回填；校验直接指出哪一步不一致（report_claims / stats_* /
  cleaning_reconciles / chart_*），减少人工核对、改代码、补字段与重跑。
- **创新增益**：(1) **报告数字 claim 登记 + 独立重算校验**（不是自述「已核对」）；(2) **清洗行数
  对账**（逐步 before/after/removed、examples、rows_in−removed=rows_out）；(3) **默认不静默丢行**
  （missing_default=keep）并把 listwise/pairwise 排除数写进每个分析；(4) **分析计划声明式**：
  字段对齐/SQL 派生/清洗/检验/报告范围全部在一个可审阅 JSON 里；(5) **零第三方依赖**的统计函数、
  矢量+光栅图表与确定性输出（重跑字节一致）。
- **可靠体验**：中英文触发词；7 类分析覆盖常见科研表格任务；CSV/TSV/JSON/JSONL/SQLite（多表/
  只读 SQL）/case.json 内嵌数组；CJK 列名与编码回退；异常表覆盖缺值、重复、离群、类型混杂、
  小样本、正态/方差假设、共线、SQL 失败、多表、宽/长表、空输入、契约缺字段、时间不足；
  `status` 只有 `ok/partial/failed`，失败分析如实列出。
- **生态贡献**：`SKILL.md` + 4 份 reference + 模板 + 合成示例 + 54 项自检；无案例硬编码；换数据/
  换问题只需改计划 JSON；公开 GitHub 仓库。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/profile_data.py" --work "$W"
# 读 task.md / case_facts.md / data_profile.md，写 $W/analysis_plan.json（见 templates/）
python3 "$SKILL/scripts/run_pipeline.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_outputs.py" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、实际输出 `examples/example_output/`（`case_id=SYN-ANALYSIS-01`，
**仅为示例**，非平台固定案例）。

**适用条件**：表格数据 + 一个或多个分析问题（比较/相关/回归/交叉表/频数/自定义 SQL）；数据可为
CSV/TSV/JSON/JSONL/SQLite 或 case.json 内嵌数组。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work/_selfcheck` → **`RESULT: PASS (54/54 checks)`**：
   - 发现并画像 91 行 CSV（1 个缺失、1 行完全重复、中文列名 `混合类型`）+ 40 行 SQLite 表；
   - 清洗：concrete 91 → 89（派生 `age_months`、删 1 行完全重复、删 1 行缺失结局），samples 40 → 35
     （`id >= 5` 过滤）；每步 `rows_before − removed = rows_after`；`cleaning_audit.json` 与结果一致；
   - 分析：`q2` 组均值 42.80/46.09/51.71（n=29/30/30），ANOVA F(2,86)=7.696、p<0.001（η²=0.1518），
     两两 Welch + Holm；`q3` cement–strength r=0.7075；`q4` OLS R²=0.6467、n=89、系数表含截距+2
     预测变量；`q5` χ² 列联表 n=89；`q7` SQL 分组查询 3 行；`q8` SQLite 组 Welch t（n=35）；
   - 报告：`analysis_report.md` 含 43 条 claim（全部可重推导）、关键数字与检验、清洗日志、限制；
   - 校验：`validate_outputs.py` → `pass=48 warn=1 fail=0`；组装后最终门禁 `pass=52 fail=0`；
   - 组装：`status=ok`，契约字段（report/figure/stats/code/audit）均映射到非空文件，
     `clean_concrete.csv` 89 数据行，`cleaning_impact.csv`、`figure_captions.md`、`analysis_audit.md`
     齐备；
   - 确定性：重跑 pipeline，报告 / 结果 / 图表字节完全一致；
   - 负例：改报告数字 → `report_claims` 拒绝；改结果均值 → `report_claims`/`stats_q2` 拒绝；改
     `cleaning_audit.json` rows_out → `cleaning_audit_consistency`/`cleaning_reconciles` 拒绝；删
     图表 → `chart_q2_files`；未知列 → 该分析记为 failed；未知数据集 → 退出码 1；坏 SQL → 退出码 3
     + `partial` + 失败分析列在报告与 `result.json`；未映射契约字段 → `partial` + `contract_missing`
     + 最终门禁拒绝；空输入 → 计划校验失败，不虚构数据。
2. **示例运行**：`examples/synthetic_case` → `examples/example_output`（`chart_png: false` 保持纯文本）：
   8 个分析、6 张 SVG 图表，校验 `pass=52 fail=0`，`result.json` `status=ok`。
3. **SHA 可核验**：`result.json.artifacts` 记录每个输出文件 sha256 与 bytes；输入文件 sha256 记录在
   报告与 `sources` 中。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地「基础 Agent vs Skill Agent」对照——该对照由平台在固定案例 × 3 次重复上产生；本包提供
  可复跑流程、合成自检与可复算的证据链。
- 隐藏案例的字段含义/单位/问题需由 Agent 读题后写入 `analysis_plan.json`；映射或规则错误会传导到
  结果、报告与图表（校验保证彼此一致，不能替你判断列义），因此必须回 `task.md`/`case_facts.md`
  核对；`profile_data.md` 与报告限制段会暴露类型/缺失/小样本等问题。
- 分析类型限于 7 类；混合模型、生存分析、多重插补、倾向评分、因果推断、时间序列、ML 不在范围内。
- 正态性用偏度/峰度阈值筛查（非正式检验），方差齐性用方差比提示；更严格的需求需在报告说明未覆盖。
- 图表 PNG 预览用内嵌点阵字体（ASCII 转写），非 ASCII 字形只在 SVG 中完整；`chart_png: false` 可
  只出 SVG。
- 报告章节固定；额外叙述通过 `report.summary` / `report.limitations` 注入，或改模板后重跑。
