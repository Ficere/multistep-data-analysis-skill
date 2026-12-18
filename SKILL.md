---
name: multistep-data-analysis
description: 把原始科研表格（CSV/TSV/JSON/SQLite）推进成一份可复核的多步骤分析报告：声明数据集与字段对齐、按规则清洗并逐步记录行数影响、做描述统计/分组比较/相关/回归/列联表/频数/SQL 查询、按数据结构选择并校验统计假设与多重比较、自动生成带 n/误差/检验/可复算数字的报告与图表，最后用独立校验器从清洗后的数据重算关键数字并核对「报告↔结果↔清洗日志↔图表↔输出契约」。适用于「分析这份实验记录/比较几个组/算相关或回归/处理缺失重复异常值/给组会报告/把分析写成可复跑报告」等请求；输出 analysis_report.md、analysis_results.json、cleaning_audit.json、cleaning_impact.csv、report_claims.json、图表、validation.json、result.json（含 case_id 与 output_contract 全部字段）。
---

# 多步骤数据分析：从原始表到可复算的报告

科研数据交给 Agent 时通常不是一道干净的编程题，而是一批原始表格加一句需求。真正的难点是
**多步骤编排且每步都依赖上一步**：导入 → 字段对齐 → 清洗 → 统计假设 → 检验/建模 → 作图 →
报告数字回填。任何一步口径走偏，后面的数字和结论整体失真，而失败又常常只剩下一个结论截图。
本 Skill 把这条链条做成「**声明式分析计划 + 确定性执行 + 报告数字 claim 登记 + 独立重算校验**」：
计划里写清数据、规则、检验与报告范围；脚本执行并记录每一步；报告里每个数字都登记了它来自
`analysis_results.json` 的哪个路径；`validate_outputs.py` 不信任报告和结果，从清洗后的 CSV 重新
计算再对比。

## 何时使用

- 「分析这份数据/比较这几组有没有差异/看一下相关/跑个回归/处理缺失值和重复记录/做个交叉表/
  写份能放进组会材料的报告/把清洗和分析过程记录下来」。
- 输入：`/input/case.json`（case_id、任务/问题、`output_contract` 等）、`/input/task.md`、数据文件
  （`.csv/.tsv/.json/.jsonl/.sqlite/.db/.xlsx`）或 `case.json` 内嵌数组。

**不适用**：实验设计、队列/试验实施、论文正文写作、因果推断（工具变量/倾向评分/中介分析等）、
复杂模型（混合效应、生存分析、GEE、多重插补、SEM）。不做临床/法律/投资决策。

## 不可违反的规则

1. **先读再分析**：完整读 `/input/task.md`、`work/case_facts.md`、`work/data_profile.md`；字段语义、
   单位、分组含义、数据字典以输入材料为准；材料没有的单位/含义不编造，写进 `limitations`。
2. **数据集先声明**：`analysis_plan.json` 的 `datasets` 写明用哪张表（`file.csv`、`file.sqlite:表名`）、
   可选 `rename`（字段对齐）、可选 `sql`（派生表/连接/筛选）。不在计划之外手工复制或改数。
3. **清洗必须显式、可对账**：缺失/重复/异常值/过滤/派生规则写进 `cleaning`，由 `prep.py` 执行并
   逐步记录 `rows_before/rows_after/removed/examples`；**默认 `missing_default: keep`**（不静默丢行），
   `duplicates` 默认空；每次删行/填值/标记都要在报告里说明。分析层再报告 listwise/pairwise 排除数。
4. **分析口径声明**：每个 analysis 写明 `data`、变量、检验类型（或 `auto`）、`alpha`、多重比较校正；
   不得在分析之外手工剔除样本或改数；排除的 n 必须在结果与报告中可见。
5. **检验由数据结构与假设决定**（见 `reference/statistics_guide.md`）：
   - 2 组连续结局 → Welch t（方差不齐稳健）；>2 组 → one-way ANOVA，并做偏度/峰度正态性筛查；
     筛查未过时附 Kruskal-Wallis 稳健性检验；多组两两 Welch + Holm（或指定）校正；
   - 相关 → Pearson + Spearman；回归 → OLS（系数、SE、t、p、95% CI、R²/adj R²、F、VIF、残差）；
   - 分类×分类 → 列联表卡方（期望频数<5 警告；2×2 加 Fisher 精确检验）+ Cramér's V；
   - 频数 → 计数 + 比例（缺失单列）；SQL → 只读查询并说明行数/截断。
6. **不夸大结论**：观测数据只写关联，不写因果；p 值照实报告，不写「边缘显著」；相关不推断因果；
   外推/预测只在模型支持范围内表述；未校正的多重比较要标明。
7. **报告数字必须回填**：`analysis_report.md` 由 `run_pipeline.py` 生成；每个关键数字/表格行登记
   在 `report_claims.json`（含 `source` 结果路径与 `format`）；不手改报告数字——改了会被校验拒绝。
   不要在报告里写没有来自结果文件的数字。
8. **图表与结果同源**：自动图表（分组柱状图含均值±SD、n、检验副标题；相关/回归散点含拟合线与
   注释；直方图；频数柱状图）由 `charts.py` 从结果渲染；轴标签用变量名并在报告说明单位；无单位
   不编造；PNG 为 300 dpi 预览，SVG 为矢量交付物。
9. **独立校验门禁**：`validate_outputs.py` 必须 `RESULT: PASS`（0 fail）才可交付；它重算报告 claim、
   清洗对账、从 `work/cleaned/<id>.csv` 重算均值/SD/n、Pearson r、OLS 系数/R²、列联表、频数，并
   检查图表文字与结果一致。
10. **错误不隐藏**：某个分析失败（如 SQL 报错、列不存在）要记入 `analyses.<id>.status=failed` 与
    `error`，`run_notes.json` 标 `partial`，报告写 "not completed"，`result.json` `status=partial`；
    不删掉失败分析伪装成功。
11. **契约对齐**：`result.json` 必含 `case_id` 与 `output_contract` 的**每个字段**（值为 `/app/output`
    下相对文件名）；无法自动映射时在计划的 `output_contract_map` 里指定 `{field: existing_output_filename}`。
12. **只写 `/app/output`**：中间产物在 `/app/work`；不写账号/密钥；不联网；不执行破坏性 SQL（只读）。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、数据文件（CSV/TSV/JSON/JSONL/SQLite/xlsx 可选） |
| 工作目录 | `/app/work`（`tables.json`、`data_profile.md`、`analysis_plan.json`、`cleaned/`、`charts/`、`analysis_results.json`、`analysis_report.md`、`report_claims.json`、`validation.json`） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求 / 900 秒 / 每次 16384 token；先跑通主链路再补分析 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 核心产物 | `analysis_results.json`（全部分析结果）、`analysis_report.md`（报告）、`report_claims.json`、`cleaning_audit.json`、`cleaning_impact.csv`、`clean_<dataset>.csv`、`charts/<id>.svg|png|_data.csv`、`validation.json`、`figure_captions.md`、`analysis_audit.md`、`reproduce.sh`、`result.json` |
| 状态 | `ok`（全部分析完成 + 校验通过 + 契约齐全）｜`partial`（有分析失败/校验 fail/契约缺字段）｜`failed`（无分析结果） |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（2 条命令）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_case.py" --input "$I" --work "$W"
```

记下 `CASE_ID`、`OUTPUT_CONTRACT`（字段→期望文件名）、`TABLES`（表 id、行列、列名）。完整读
`/input/task.md`（每个案例的具体问题/检查点/字段口径通常写在这里）与 `$W/case_facts.md`。

### Step 1 — 数据画像

```bash
python3 "$SKILL/scripts/profile_data.py" --work "$W"
```

读 `$W/data_profile.md`：每列类型、缺失数、唯一值、范围、重复行、类别计数。确定：
- 分析对象是哪张表（`concrete.csv` / `study.sqlite:samples`）；字段如何映射成易读的分析名（`rename`）；
- 缺失/重复/离群值怎么处理（规则要能解释，不是默认丢弃）；哪些行会被过滤；
- 任务问的是比较、相关、回归、交叉表还是频数/SQL；每个问题的变量、分组、检验。

### Step 2 — 写分析计划 `$W/analysis_plan.json`

从 `$SKILL/templates/analysis_plan.template.json` 复制后按实际数据改写。最小示例：

```json
{
  "datasets": [
    {"id": "concrete", "table": "concrete.csv",
     "rename": {"Cement (kg/m3)": "cement", "Curing age (days)": "age",
                "Compressive strength (MPa)": "strength", "混合类型": "mix"}}
  ],
  "cleaning": {
    "concrete": {
      "missing": [{"column": "strength", "action": "drop_rows"}],
      "missing_default": "keep",
      "duplicates": [{"action": "drop_exact", "keys": ["cement", "age", "strength", "mix"], "keep": "first"}],
      "outliers": [{"column": "strength", "method": "iqr", "k": 3.0, "action": "flag"}]
    }
  },
  "analyses": [
    {"id": "q1", "type": "descriptive", "data": "concrete", "columns": ["cement", "age", "strength", "mix"],
     "title": "Data overview", "chart": "histogram", "hist_column": "strength", "bins": 12},
    {"id": "q2", "type": "group_comparison", "data": "concrete", "outcome": "strength", "group": "age",
     "title": "Strength by curing age"},
    {"id": "q3", "type": "correlation", "data": "concrete", "columns": ["cement", "strength", "age"],
     "title": "Correlations with strength"},
    {"id": "q4", "type": "regression", "data": "concrete", "outcome": "strength",
     "predictors": ["cement", "age"], "title": "Predicting strength from cement and age"},
    {"id": "q5", "type": "contingency", "data": "concrete", "row": "age", "col": "mix",
     "title": "Age vs mix composition"},
    {"id": "q6", "type": "frequency", "data": "concrete", "columns": ["age", "mix"], "title": "Counts"},
    {"id": "q7", "type": "sql", "data": "concrete",
     "sql": "SELECT age, AVG(strength) AS mean_strength, COUNT(*) AS n FROM concrete GROUP BY age ORDER BY age",
     "title": "Mean strength by age (SQL)"}
  ],
  "report": {"title": "Concrete study", "summary": "How does compressive strength vary with curing age and cement content?",
             "limitations": ["Observational data; no causal claim."]},
  "figures": "auto"
}
```

字段说明（完整见 `reference/analysis_plan_schema.md`）：

| 字段 | 说明 |
|---|---|
| `datasets[].id` | 分析里引用的数据集名（报告/结果键） |
| `datasets[].table` | discovery 的表 id/name（`concrete.csv`、`study.sqlite:samples`），**必须存在** |
| `datasets[].rename` | `{原列名: 新列名}` 字段对齐（原列名不存在在报告中标注） |
| `datasets[].sql` | 可选：在该表的内存 SQLite 副本上执行 SELECT（表名为 `t`），派生新数据集 |
| `cleaning.<id>` | 清洗规则（见下）；未写的列不处理（`missing_default: keep` 为默认） |
| `analyses[].type` | `descriptive`｜`group_comparison`｜`correlation`｜`regression`｜`contingency`｜`frequency`｜`sql` |
| `group_comparison` | `outcome`（数值列）、`group`（分组列）、可选 `test`（`auto`/`welch_t`/`student_t`/`mann_whitney`/`anova`/`kruskal_wallis`/`none`）、`alpha`、`adjust`（`holm`/`bh`/`bonferroni`） |
| `correlation` | `columns`（≥2 个数值列；两两 Pearson + Spearman；第一对用于散点图） |
| `regression` | `outcome`、`predictors`（≥1 个数值列，列表首个用于散点图） |
| `contingency` | `row`、`col`（分类列；卡方 + 2×2 Fisher + Cramér's V） |
| `frequency` | `columns`（默认全部列）→ 计数/比例/缺失 |
| `sql` | `sql`（SELECT）；`data`（在该数据集上查询）或 `sqlite`（输入目录下数据库相对路径，只读） |
| `descriptive` | `columns`（默认全部）；`chart: histogram` + `hist_column`/`bins` 时出直方图 |
| `report` | `title`、`summary`（任务问题/结论概述）、`limitations`（额外限制，写入报告） |
| `figures` | `"auto"`（默认：comparison→柱状图、correlation/regression→散点、frequency≤12 类→柱状图、histogram）或 `{analysis_id: "histogram"|false}` |
| `output_contract_map` | 顶层：`{contract_field: 已产出的文件名}`，契约字段名无法自动匹配时用 |

**清洗规则（`cleaning.<id>`）**：

```json
{
  "missing": [{"column": "x", "action": "drop_rows|mean|median|group_median|constant|flag_only|drop_column",
               "value": 0, "group_by": "g"}],
  "missing_default": "keep",
  "duplicates": [{"action": "drop_exact|drop_by_keys", "keys": ["..."], "keep": "first|last"}],
  "outliers": [{"column": "y", "method": "iqr|zscore", "k": 1.5, "action": "flag|remove|winsorize"}],
  "filters": [{"column": "age", "op": ">=|>|<=|<|==|!=|in|not_in|contains|not_null|is_null", "value": 28}],
  "derive": [{"name": "age_months", "expr": "age / 30"}]
}
```

执行顺序：derive → filters → duplicates → missing → missing_default → outliers；每步记录
rows_before/after/removed/examples/filled/flagged。

### Step 3 — 运行分析管道

```bash
python3 "$SKILL/scripts/run_pipeline.py" --input "$I" --work "$W"
```

输出与检查：

- `DATASET <id>: rows_in -> rows_out`：每张表的清洗行数是否合理；`ANALYSIS <id>: ok …` 或 `FAILED - 原因`；
- `RESULT: PASS`（全部分析完成）或 `PARTIAL`（有失败分析，退出码 3）；
- 看 `$W/analysis_report.md` 的 Summary/Results 是否符合任务问题；数字不对先回查 `analysis_plan.json`
  （列名/type/rename/cleaning）或原材料，**不要改报告或结果文件**；
- 常见失败：列名写错（`columns not found`）→ 看 `data_profile.md`；清洗后某列变成空/全缺失 →
  调整 `missing` 规则；`regression` 奇异（共线/常量列）→ 换预测变量或说明不可估计；SQL 语法/表名错 →
  表名为数据集 id（或 `sqlite` 模式下的实际表名），列名用清洗后的名字。

### Step 4 — 校验门禁（工作区）

```bash
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
```

必须 `RESULT: PASS`。常见 `FAIL` 与修法：

| 报错 | 修法 |
|---|---|
| `report_claims` | 报告被手改或数字与结果不一致：重跑 `run_pipeline.py` 重新生成报告；改规则后也要重跑 |
| `stats_<id>`（均值/SD/r/OLS/列联表/频数不一致） | 结果与清洗 CSV 不一致：重跑 pipeline；不要手改 `analysis_results.json` |
| `cleaning_reconciles_*` / `cleaned_rows_*` / `cleaning_audit_consistency` | 行数对不上：检查 `cleaning` 规则与 `cleaning_audit.json`（重跑生成） |
| `chart_<id>` / `chart_<id>_files` | 图表与结果不一致或文件缺失：重跑 pipeline（图表随结果自动重生成） |
| `plan_coverage` / `analysis_<id>_in_report` | 计划中的分析没有执行或没进报告：检查 `analyses[].id` 唯一、type 合法 |
| `report_placeholders` | 报告含 `{{...}}`/TODO：重跑生成，勿手写 |

### Step 5 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `STATUS: ok`（`RESULT: PASS`）才算完成。检查：

- `ls -l "$O"`：`analysis_report.md`、`analysis_results.json`、`cleaning_audit.json`、
  `cleaning_impact.csv`、`report_claims.json`、`clean_<id>.csv`、`charts`、`figure_captions.md`、
  `analysis_audit.md`、`reproduce.sh`、`result.json` 及契约字段对应文件；
- `result.json`：`case_id`、每个 `output_contract` 字段（非空相对文件名）、`analyses`（每个分析的
  关键结果）、`datasets`、`cleaning`、`charts`、`artifacts`（sha256/bytes）、`sources`、`quality`、
  `uncertainty`、`limitations`、`change_log`；
- 若 `STATUS: partial`：看 `MISSING_CONTRACT_FIELDS` 与 `analysis_audit.md`，补 `output_contract_map`
  或修失败分析后重跑 Step 3–5。

### Step 6 — 最终门禁（含契约）

```bash
python3 "$SKILL/scripts/validate_outputs.py" --work "$W" --output "$O"
```

必须 `RESULT: PASS`（同时核对 `result.json` 的 case_id、契约字段文件存在、status、artifacts）。

### Step 7 — 收尾与异常

| 情况 | 处置 |
|---|---|
| 缺失值 | 在 `cleaning.missing` 写明处置（drop/mean/median/group_median/constant/flag_only）并报告影响；默认 `keep`，不要静默删 |
| 重复记录 | 明确 `duplicates`（exact/keys + keep）；报告里写清删了多少行、按什么键 |
| 异常值 | 默认 `flag` 保留；`remove`/`winsorize` 必须说明规则与影响；box/qq 思路不够时说明未做正式离群检验 |
| 列名不一致/中文列名 | 用 `rename` 映射；未映射的原列名会在报告中标注；不要猜列含义 |
| 类型混杂（数值列含文本） | `data_profile.md` 显示该列为 text/categorical；用 `derive` 生成数值列或 `filters` 排除，报告写清 |
| 组样本量小/不平衡 | 保留并报告 n；n<3 写入 limitations；不删除小组 |
| 正态性/方差假设不满足 | 报告筛查结果（偏度/峰度/方差比）并附 Kruskal-Wallis 或 Welch；写清采用的是哪条路径 |
| 回归共线/奇异 | OLS 返回不可估计原因；报告中说明，换预测变量或改用相关分析；VIF>5 写入 limitations |
| SQL 失败 | 分析记为 `failed`（不隐藏），`run_notes.json`/`result.json` 标 `partial`，报告写 "not completed"；其余分析继续 |
| 多表/跨表 | 在 `datasets` 里分别声明；需要连接时用 `sql`（建库时输入表名 `t`）或 SQLite 文件 `sqlite` 路径；跨库连接在 sqlite 中 JOIN 后查询 |
| 宽表 vs 长表 | 长表用 `group` 列分组；宽表可为每个测量列分别建 analysis 或 `derive` 转长表（pipeline 不做 melt） |
| case.json 无 output_contract | 用 `result.json.artifacts` 列出全部产物，仍按标准文件名输出；`contract_missing` 为空 |
| 空输入/表不存在 | `run_pipeline.py` 校验计划并退出 1，不虚构数据；`assemble` 可输出 `status=failed` 的诚实 result |
| 时间不足 | 先跑通 1–2 个核心分析 + 报告 + 校验 + 组装（`status=ok`），再追加；失败的分析如实保留为 partial |
| 中文/编码 | 自动尝试 utf-8-sig/utf-8/gb18030/latin-1；图表 PNG 只含 ASCII（中文列名可在 rename 时用英文并在报告注明） |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 3 条命令；read 读 `task.md`、`case_facts.md`、`data_profile.md`（1–3 次）；
- 写 `analysis_plan.json` 1 次；`run_pipeline` → `validate` → `assemble` → `validate --output` 各 1 次；
  按报错改计划重跑（pipeline 是确定性的、秒级）；
- 不要手写报告/结果 JSON/图表数据——都由脚本生成；报告已含摘要、方法、表格、限制。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work/_selfcheck
```

合成案例（自造 91 行混凝土强度 CSV 含缺失/重复/中文列名 + 40 行 SQLite 表）：8 个分析（描述、
分组比较 Welch/ANOVA、相关、回归、列联表、频数、SQL、第二数据集 Welch）、6 张自动图表、
清洗对账、报告 claim 校验、结果重算、确定性重跑、负例（改报告数字、改结果均值、改清洗日志、
删图表、未知列、未知数据集、坏 SQL 部分交付、未映射契约字段）与空输入。预期
`RESULT: PASS (54/54 checks)`；样例见 `examples/`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/库探测 → `work/env.json` |
| `scripts/discover_case.py` | 扫描 `/input`：case_id、task.md、`output_contract`、数据表（CSV/TSV/JSON/JSONL/SQLite/内嵌数组） |
| `scripts/profile_data.py` | 列类型/缺失/重复/范围/类别/图型建议 → `data_profile.md` |
| `scripts/datalib.py` | 读表、类型推断、画像、契约解析、JSON 展平 |
| `scripts/prep.py` | 透明清洗规则引擎（缺失/重复/离群/过滤/派生），逐步行数对账 |
| `scripts/statslib.py` | 仅标准库统计：描述统计、Welch/Student t、ANOVA、Kruskal-Wallis、Mann-Whitney、卡方、Fisher、Pearson/Spearman、OLS（系数/CI/VIF/残差）、Holm/BH/Bonferroni、效应量 |
| `scripts/run_pipeline.py` | 核心：数据集构建（选择/rename/SQL）→ 清洗 → 7 类分析 → 自动图表 → 报告（claim 登记）→ `analysis_results.json`/`cleaning_audit.json`/`cleaning_impact.csv`/`cleaning_impact`/`charts_meta.json`/`run_notes.json` |
| `scripts/reportfmt.py` | 数字/表格行格式化与 claim 注册表（run 与 validate 共用，保证报告↔结果格式一致） |
| `scripts/charts.py` | 自动图表渲染：柱状图（均值±SD、n、检验副标题）、散点图（OLS 线 + 注释）、直方图、折线；SVG + 300 dpi PNG + 数据 CSV |
| `scripts/validate_outputs.py` | 独立校验门禁：报告 claim 重推导、清洗对账、从清洗 CSV 重算统计、图表一致性、契约/结果检查 → `validation.json` |
| `scripts/assemble_outputs.py` | 复制产物、生成 `figure_captions.md`/`analysis_audit.md`/`reproduce.sh`、契约映射、`result.json` |
| `scripts/caseio.py` | 输入发现与 `output_contract` 字段→产物映射 |
| `scripts/figlib.py` | 小型矢量画布（SVG + 2× 超采样内置 PNG） |
| `scripts/selfcheck.py` | 合成案例端到端自检（54 项） |
| `reference/analysis_plan_schema.md` | 计划字段、7 类分析必填项与输出结构、清洗规则 |
| `reference/statistics_guide.md` | 检验选择树、假设校验、效应量、报告措辞与禁止表述 |
| `reference/report_template.md` | 报告章节与数字回填规则 |
| `reference/quality_checklist.md` | 交付前检查表（对应校验项） |
| `templates/analysis_plan.template.json` | 计划模板 |
| `examples/synthetic_case/`、`examples/example_output/` | 合成输入与实际输出（仅文本；运行期 PNG 在包外） |

## 限制

- 分析类型限于 7 类（描述/分组比较/相关/回归/列联表/频数/SQL）；不做混合模型、生存分析、多重插补、
  倾向评分、因果推断、时间序列建模、聚类/分类机器学习。
- 正态性用偏度/峰度阈值筛查（不是正式检验），方差齐性用方差比提示；更严格的需求请在报告中说明
  未覆盖。
- 统计结果的正确性依赖计划里的字段映射与清洗规则；映射错会传导（校验只能保证结果、报告、清洗
  日志、图表彼此一致，不能替你判断列义）。因此必须回 `task.md`/`case_facts.md` 核对。
- 报告由模板生成（固定章节）；如需额外叙述，可在 `report.summary`/`limitations` 写，或改模板后
  重跑。图表 PNG 预览用内嵌点阵字体（ASCII 转写），非 ASCII 字形只在 SVG 中完整。
- 不预置任何正式案例答案；3 个固定案例在平台运行时由本 Skill 从 `/input` 实时分析生成。
