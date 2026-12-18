---
name: research-data-visualization
description: 把原始科研数据表（CSV/TSV/JSON/SQLite，宽表或长表、含缺失/重复/中文列名）变成可投稿的科研图件：先做类型识别与清洗留痕，再按分析目的与数据结构推荐图型（比较/分布/相关/趋势/构成），用色觉友好且灰度可读的编码绘制 SVG+300 dpi PNG，自动生成带 n、单位、误差线定义与统计检验的独立图注，并做「数据↔统计↔图形↔图注」一致性审计和导出规格核验。适用于「根据这份数据画一张能投稿的图/比较各组/看相关或趋势/画分布并写图注/检查图与数据是否一致/按期刊栏宽导出」等请求；输出 figure.svg、figure.png、figure_data.csv、figure_caption.md、figure_report.md、figure_audit.md、result.json（含 case_id 与 output_contract 全部字段）。
---

# 科研数据可视化：图上的每个元素都能回到原始数据

把一批原始表格变成**一张能被复核、能直接进入投稿/正式报告的图件**：先确认数据口径（缺失、重复、
异常值怎么处理并留痕），再判断该用什么图型、怎样编码，补齐坐标轴/单位/图例/误差线/样本量/统计
标注，写出能脱离正文独立读懂的图注，最后按期刊栏宽导出并做一遍「数据↔统计↔图形↔图注」审计。

## 何时使用

- 「把这份数据画成图/画一张可投稿的图/比较这几个组/看看变量之间的相关/画分布/画趋势图/画热图」。
- 「写图注/图例说明/补误差线和显著性标注/统一配色/检查图与数据是否一致/按单栏 90 mm 导出 300 dpi」。
- 输入：`/input/case.json`（case_id、任务/问题、`output_contract` 等）、`/input/task.md`，以及 `/input`
  下的数据文件（`.csv/.tsv/.json/.jsonl/.sqlite/.db/.xlsx`）或 `case.json` 内嵌的列表数据。

**不适用**：实验设计、统计方法创新、论文正文写作、图像后期美化；不做交互式网页仪表盘。不替代
领域专家判断（相关不等于因果；图注只陈述数据允许的结论）。

## 不可违反的规则

1. **先读再画**：必须完整读 `/input/task.md` 与 `work/case_facts.md`/`work/data_profile.md`；列名、
   单位、分组含义以输入材料为准。材料没有写的单位不要编；在 `limitations` 说明「单位未给出」。
2. **不预置、不编造**：图上的每个数值都必须由 `compute_stats.py` 从原始表重新算出；缺数据就报告
   缺什么，不用示例数据、不手填数字、不改数据。
3. **统计口径可复算**：清理规则写进 `figure_spec.json` 的 `data_rules`，由脚本执行并记录
   rows_in/rows_out/影响行数；不要在脚本之外手工删行。
4. **图型匹配数据结构**（见 `reference/chart_selection.md`）：
   - 比较几组的连续变量 → `bar`（均值/中位数 + 误差线）或 `box`（看分布与离群值）；
   - 两个连续变量 → `scatter`（+ 拟合线与 r/R²）；**禁止**用组均值柱状图回答相关问题；
   - 时间/有序 x → `line`；**禁止**把时间序列画成并列柱；
   - 连续变量分布 → `histogram`（标明分箱宽度）；多变量相关 → `heatmap`（打印 r 值与散度色标）；
   - 构成（部分/整体）→ 避免无序类别的饼图；用堆叠/分组柱或表格，并在文字中说明。
5. **坐标轴诚实**：柱状图从 0 起（脚本强制）；截断轴必须写 `notes` 说明；对数轴在轴标注写明
   （输入 `x.log`/`y.log` 时脚本用 10 的幂刻度并标注）；不得用面积/角度夸大差异；默认不要双 y 轴。
6. **编码可读**：多系列用 Okabe-Ito 色觉友好配色，并叠加**第二编码**（柱顶数值标签、不同点形/线型），
   保证灰度打印仍可区分；文字基字号 ≥7 pt（实际绘制 ≥6 pt）；类别 >8 个时改 grouped_bar/heatmap/
   拆图并在报告说明。
7. **标注齐全**：坐标轴写「变量名（单位）」；误差线类型（SD/SEM/95% CI/IQR）在图注写明；每组 n
   显示在 x 轴下方并在图注给出范围；有检验时把检验名、统计量、自由度、p 值写进副标题/图注。
   没有误差线就明说「no error bars」。
8. **图注独立可读**：编号（Figure N.）、变量与单位、样本量、聚合方式、误差线定义、统计检验、
   数据准备说明；不允许占位符/TODO。可自定义 `caption`，但审计会检查必需要素。
9. **导出合规**：宽度/高度用毫米（默认 90×72 mm 单栏），矢量 SVG + 300 dpi PNG；字体不嵌入位图
   （SVG 用通用无衬线 + CJK 回退链）；不得在图中放原始数据表中没有的数字。
10. **审计门禁**：`audit_figure.py` 必须 `RESULT: PASS`（0 fail）才可交付；有 warn 要在报告里
    列出并说明处理；审计自己重算统计，不信任已有 `stats.json`。
11. **契约对齐**：`result.json` 必含 `case_id` 与 `output_contract` 的**每个字段**（值为 `/app/output`
    下的相对文件名）；字段无法自动映射时在 `figure_spec.json` 加 `output_contract_map: {field: filename}`，
    不要留空（会记 `partial` 并在 `contract_missing` 列出）。
12. **只写 `/app/output`**：工作产物在 `/app/work`；`/app/output` 只放最终图件、数据、图注、报告、
    结果与契约要求的文件；不得写账号/密钥；不联网。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、数据文件（CSV/TSV/JSON/JSONL/SQLite；xlsx 需 openpyxl） |
| 工作目录 | `/app/work`（`tables.json`、`data_profile.md`、`figure_spec.json`、`stats.json`、`audit.json`、`render/`…） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求 / 900 秒 / 每次 16384 token；先出可用图件再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 核心输出 | 每个图：`<id>.svg`、`<id>.png`（300 dpi 内置光栅）、`<id>_data.csv`、`<id>_caption.md`、`<id>_stats.json`；单图时默认 `figure.svg`/`figure.png`/`figure_data.csv`/`figure_caption.md`/`stats.json` |
| 总装输出 | `figure_report.md`、`figure_audit.md`、`figure_plan.json`、`reproduce.sh`、`result.json`（+ 契约要求的文件名） |
| 状态 | `ok`（图件+审计通过+契约齐全）｜`partial`（有图但审计 fail/契约字段缺失）｜`failed`（无图可出） |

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

记下：`CASE_ID`、`OUTPUT_CONTRACT`（字段→期望文件名）、`TABLES`（每张表的 id/行列/列名）。
读 `/input/task.md`（每案的检查重点与图注要求往往写在这里）和 `$W/case_facts.md`。

### Step 1 — 数据画像

```bash
python3 "$SKILL/scripts/profile_data.py" --work "$W"
```

读 `$W/data_profile.md`：每列类型、缺失数、唯一值、范围、重复行、类别计数，以及数据驱动的图型
建议（`suggested_charts.json`）。确认：问题要比较/相关/分布/趋势的对象是什么；x、y、分组列分别是
哪一列；单位在列名/任务说明里怎么写；哪些行会因缺失/重复/离群值被排除。

### Step 2 — 写图件规格 `$W/figure_spec.json`

从 `$SKILL/templates/figure_spec.template.json` 复制后按实际数据改写。最小单图示例：

```json
{
  "figures": [{
    "id": "fig1",
    "question": "Does compressive strength differ across curing ages?",
    "intent": "comparison",
    "chart": "bar",
    "table": "concrete.csv",
    "x": {"column": "Curing age (days)", "label": "Curing age", "unit": "days"},
    "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
    "error": {"type": "sd"},
    "stat_test": {"type": "auto", "alpha": 0.05, "adjust": "holm"},
    "title": "Compressive strength by curing age",
    "style": {"width_mm": 90, "height_mm": 72, "font_pt": 8, "formats": ["svg", "png"], "dpi": 300},
    "export": {"svg": "figure.svg", "png": "figure.png", "data": "figure_data.csv", "caption": "figure_caption.md", "stats": "stats.json"}
  }]
}
```

字段说明（完整见 `reference/figure_spec_schema.md`）：

| 字段 | 说明 |
|---|---|
| `chart` | `bar`｜`grouped_bar`｜`box`｜`scatter`｜`line`｜`histogram`｜`heatmap` |
| `intent` | `comparison`｜`distribution`｜`correlation`｜`trend`｜`composition`｜`relationship`｜`other` |
| `table` | discovery 里的表 id/name（如 `concrete.csv`、`study.sqlite:samples`） |
| `x`/`y` | `{"column": 列名, "label": 轴标题, "unit": 单位(可省), "log": false}`；**column 必须与列名完全一致** |
| `group` | 可选；series/颜色分组列（grouped_bar、scatter、line 长表、histogram 叠加） |
| `series` | 可选；line 宽表的多条 y 列：`[{"column": "...", "label": "..."}]` |
| `aggregate` | bar/grouped_bar/line 用 `mean`（默认）或 `median` |
| `error` | `{"type": "sd"｜"sem"｜"ci95"｜"iqr"｜"none"}`（bar 默认 sd；line 默认 none） |
| `stat_test` | `{"type": "auto"｜"welch_t"｜"student_t"｜"mann_whitney"｜"anova"｜"kruskal_wallis"｜"pearson"｜"spearman"｜"none", "alpha": 0.05, "adjust": "holm"｜"bh"｜"bonferroni"}` |
| `fit` | scatter 用 `linear`（默认）或 `none` |
| `bins` | histogram 分箱数（默认 20） |
| `heatmap_columns` | heatmap 的数值列（缺省用全部数值列） |
| `data_rules` | 清洗规则，如 `{"missing": [{"column": "x", "action": "drop_rows"}], "missing_default": "drop_rows", "duplicates": [{"action": "drop_exact", "keys": ["x","y","group"]}], "outliers": [{"column": "y", "method": "iqr", "k": 1.5, "action": "flag"}], "filters": [{"column": "age", "op": ">=", "value": 28}], "derive": [{"name": "ratio", "expr": "a / b"}]}` |
| `annotate` | `{"n": true, "values": true}`（默认都开） |
| `title`/`caption`/`notes` | 可选；`caption` 覆盖自动图注（仍须含 n/变量/误差线定义，否则审计 fail） |
| `style` | `width_mm`(90)、`height_mm`(72)、`font_pt`(8)、`palette`(`okabe_ito`/`grey_ordered`)、`dpi`(300)、`formats`(`["svg","png"]`)、`grayscale_safe`(true)、`grid`(true) |
| `export` | 文件名覆盖：`svg`/`png`/`data`/`caption`/`stats` |
| `order` | `{"x": [...], "group": [...]}` 显式类别顺序 |
| `output_contract_map` | 顶层字段：`{contract_field: relative_filename}`，用于契约字段名无法自动匹配时 |

**图型选择速查**（详见 `reference/chart_selection.md`）：

| 问题/数据 | 用 | 不要用 |
|---|---|---|
| 类别组 × 连续变量（均值比较） | `bar` + 误差线 + n；2 组画 p 括号，>2 组画 omnibus p | 饼图；无误差线的均值柱 |
| 类别组 × 连续变量（看分布/离群） | `box`（+ 统计检验） | 只有均值的柱状图 |
| 连续 × 连续 | `scatter` + 拟合线 + r/R² | 组均值柱状图 |
| 有序 x（年龄/时间）× 连续 | `line`（多系列用 `group` 或 `series`） | 并列柱/无序线 |
| 连续变量分布 | `histogram`（写分箱宽度） | 饼图；过少分箱 |
| ≥2 连续变量的相关矩阵 | `heatmap`（打印 r 值，0 居中散度色标） | 多张双轴图 |
| 构成/部分-整体 | 堆叠柱/表格（本技能用 grouped_bar + 说明） | 无序类别饼图；3D |

### Step 3 — 计算统计量

```bash
python3 "$SKILL/scripts/compute_stats.py" --work "$W"
```

输出 `$W/stats.json` 与 `$W/prep_<id>.json`。逐项核对：

- 分组统计：n、mean、sd、sem、median、Q1/Q3、min/max、误差线上下界；
- 检验：2 组 → Welch t；>2 组 → one-way ANOVA（并做偏度/峰度正态性筛查；未过则附
  Kruskal-Wallis 稳健性检查），两两 Welch + Holm 校正；scatter → Pearson + Spearman + OLS；
- 警告（`WARN`）：`y_unit` 未给单位、类别过多、单类别柱状图（fail）等；按提示改 spec 后重跑。

### Step 4 — 渲染图件

```bash
python3 "$SKILL/scripts/render_figure.py" --work "$W"
```

在 `$W/render/` 生成 SVG/PNG/数据 CSV/图注/统计 JSON 与 `$W/render_meta.json`。脚本用内置确定性
矢量/光栅渲染器（仅标准库）：SVG 是发表级矢量交付物；PNG 为 300 dpi 预览（内嵌点阵字体，非 ASCII
字形在 SVG 中完整保留）。

### Step 5 — 审计门禁

```bash
python3 "$SKILL/scripts/audit_figure.py" --work "$W"
```

必须 `RESULT: PASS`。常见 `FAIL` 与修法：

| 报错 | 修法 |
|---|---|
| `stats_mismatch` | 不要手改 `stats.json`；改 `figure_spec.json` 后重跑 compute_stats→render |
| `caption_complete` | 图注缺少编号/变量/n/误差线定义/方法，或含占位符；补 `caption` 或让自动图注工作 |
| `ylabel`/`xlabel` | `x.label`/`y.label` 为空或列名写错；回 `data_profile.md` 核对列名 |
| `legend`/`sample_size`/`stat_annotation` | 多系列缺图例、n 未显示、检验 p 未出现：检查 spec 与统计是否被跳过（`stat_test.type=none`） |
| `font_size`/`canvas_size`/`png_dpi` | 基字号 <7 pt、画布过小/过大、DPI<300；改 `style` |
| `palette`/`greyscale` | 使用了调色板外颜色或亮度接近又无第二编码；改用内置调色板/加数值标签/改图型 |
| `file_missing`/`svg_valid`/`png_valid` | 重新 render；检查 export 文件名 |
| `stats_mismatch`（重算异常） | 数据列类型不符：回 profile 核对（数值列里混了文本） |

### Step 6 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS`（`STATUS: ok`）才算完成。检查：

- `ls -l "$O"`：图件（SVG/PNG）、`figure_data.csv`、`figure_caption.md`、`figure_report.md`、
  `figure_audit.md`、`figure_plan.json`、`reproduce.sh`、`result.json` 及契约字段对应文件存在非空；
- `result.json`：`case_id`、每个 `output_contract` 字段（值为相对文件名）、`figures`（含 caption 与
  key_results）、`artifacts`（sha256/bytes）、`sources`、`quality`、`uncertainty`、`limitations`、
  `change_log`；
- 若 `STATUS: partial`：看 `SKIPCONTRACT_MISSING` 与 `figure_audit.md`；补 `output_contract_map` 或
  修审计 fail 后重跑 Step 5–6。

**多图**：`figures` 放多张即自动用 `<id>.svg`/`<id>.png` 命名；契约的 `caption` 会映射到合并的
`figure_captions.md` 并复制为契约文件名。

### Step 7 — 收尾与异常

| 情况 | 处置 |
|---|---|
| 缺值/重复/离群值 | 在 `data_rules` 明示规则；默认 drop missing + drop exact duplicates，离群值默认 `flag` 保留并在 `limitations` 说明；不要手工删 |
| 某组 n 很小（<3） | 保留图但 `limitations` 写明不稳定；不要删组 |
| y 列混入文本/单位 | `profile_data.md` 会显示类型为 text/categorical；在 spec 里换正确数值列，或在 `derive` 里生成数值列（如 `value`），不得猜数 |
| 类别太多（>8） | 改 `grouped_bar`/`heatmap`/分面图或只画前 N 并说明；不要硬塞可读性差的柱 |
| 缺单位 | 不编造单位：`label` 只写变量名，`limitations` 记「单位未在输入中给出」 |
| 数据为空/无表 | `compute_stats` 会报错退出；`assemble_outputs` 输出 `status=failed` 的诚实 `result.json`，不虚构图 |
| SQLite 多表 | `table` 写 `file.sqlite:表名`；跨表连接先在 SQLite 里 JOIN 导出 CSV 或用 `derive`/`filters` 处理 |
| 宽表 vs 长表 | 长表用 `group` 列分系列；宽表（多个 y 列）在 line 用 `series`，其余图用 `derive` 转长表或分别出图 |
| 中文/乱码 | 脚本自动试 utf-8-sig/utf-8/gb18030/latin-1；图内中文在 SVG 正常，PNG 预览会缺字（`render_meta.missing_glyphs` 记录）→ 可在 label 用英文并在图注给出中文名 |
| 审计 fail 但时间紧 | 先把已通过的图与 `result.json` 写到 `/app/output`（`partial`），在 `limitations` 写未完成项；继续修 spec 重跑 |
| xlsx 无法读取 | `openpyxl` 不在时 `discover_case` 报告错误；用运行时 Python 转 CSV 或直接用随包 CSV/SQLite |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 3 条命令各跑一次；用 read 读 `task.md`、`case_facts.md`、`data_profile.md`（1–3 次）；
- 写 `figure_spec.json` 1 次（write），`compute_stats` → `render_figure` → `audit_figure` 各 1 次；
  失败按报错改 1–2 次；`assemble_outputs` 1 次；
- 不要手写报告/图注/统计表——都由脚本生成；不要逐行在对话里复述数据。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work/_selfcheck
```

合成案例（自造 91 行混凝土强度 CSV，含缺失、重复行、中文列名 `混合类型` + SQLite `study.sqlite`）：
单图柱状图全流程、确定性重跑（SVG/PNG 字节一致）、8 图全图型（bar/grouped_bar/box/scatter/histogram/
line/heatmap/来自 SQLite 的 bar）、负例（篡改统计量、删 SVG、未知列、图注缺 n、未映射契约字段）与空
输入失败路径。预期 `RESULT: PASS (48/48 checks)`；样例输入/输出见 `examples/`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/库/字体/渲染后端探测 → `work/env.json` |
| `scripts/discover_case.py` | 扫描 `/input`：case_id、task.md、output_contract、数据表（CSV/TSV/JSON/JSONL/SQLite/内嵌数组）→ `tables.json`/`discovery.json`/`case_facts.md` |
| `scripts/profile_data.py` | 列类型/缺失/重复/范围/类别/图型建议 → `data_profile.json`、`data_profile.md`、`suggested_charts.json` |
| `scripts/datalib.py` | 读表、类型推断、画像、契约解析、JSON 展平 |
| `scripts/prep.py` | 透明清洗规则：缺失/重复/离群/过滤/派生，逐步 rows_before/after 与受影响行 |
| `scripts/statslib.py` | 仅标准库统计：描述统计、Welch/Student t、ANOVA、Kruskal-Wallis、Mann-Whitney、卡方、Pearson/Spearman、OLS、Holm/BH/Bonferroni、效应量 |
| `scripts/figspec.py` | 规格规范化、清洗调用、分组汇总/检验/拟合/直方图/相关矩阵、自动图注、需求检查 |
| `scripts/figlib.py` | 小型矢量画布：SVG + 2× 超采样内置 PNG（点阵字体/ASCII 转写）、Okabe-Ito 调色板 |
| `scripts/render_figure.py` | 7 种图型渲染（布局、刻度、误差线、图例、数值标签、p 括号/副标题、热图色标）→ `render/` + `render_meta.json` |
| `scripts/compute_stats.py` | 校验 spec → 清洗 → 统计/检验 → `stats.json`、`prep_<id>.json` |
| `scripts/audit_figure.py` | 独立重算 + 数据↔统计↔图形↔图注↔文件 审计 → `audit.json` |
| `scripts/assemble_outputs.py` | 复制图件、生成报告/审计摘要/计划/reproduce.sh、契约映射、`result.json` |
| `scripts/caseio.py` | 输入发现与 output_contract 字段→产物映射 |
| `scripts/selfcheck.py` | 合成案例端到端自检（48 项） |
| `reference/chart_selection.md` | 意图 × 数据结构 → 图型矩阵、禁用图型与理由 |
| `reference/encoding_rules.md` | 位置/长度/颜色/形状/分面编码、双编码与灰度规则、刻度与对数轴 |
| `reference/caption_guide.md` | 图注要素清单与范例（比较/相关/分布/热图/折线） |
| `reference/export_spec.md` | 栏宽、字号、线宽、SVG/PNG、字体、色标与导出检查 |
| `reference/quality_checklist.md` | 交付前检查表（对应审计项） |
| `reference/figure_spec_schema.md` | `figure_spec.json` 字段、默认值、各图型必填项 |
| `templates/figure_spec.template.json` | 单图/多图起点模板 |
| `examples/synthetic_case/` | 合成输入（CSV+SQLite+case.json+task.md，标注示例） |
| `examples/example_output/` | 合成案例的实际输出（仅文本，含 SVG；PNG 预览因包内禁二进制而省略） |

## 限制

- 内置渲染器面向静态统计图（7 种图型）；不做地图/网络/3D/动画/分面拼图；需要时拆成多张图或用
  `series`/`group` 表达。
- PNG 预览用内嵌 5×7 点阵字体（2× 超采样抗锯齿），ASCII 可读，非 ASCII 字形只在 SVG 中渲染完整；
  正式投稿请使用 SVG（或运行时环境中带 CJK 字体的工具再光栅化）。
- 统计检验覆盖两组/多组均值与秩检验、相关、简单线性回归（显式/隐式正态性筛查用偏度峰度阈值，
  不是正式正态性检验）；复杂设计（重复测量、混合模型、生存分析）需在报告中说明未覆盖。
- 相关不代表因果；分组比较基于观测数据时不能声称随机化结论。
- 审计验证内部一致性（数据↔统计↔图形↔图注）与版式规范，不能替代领域评审对「所问问题与图型是否
  匹配」的最终判断。
- 不预置任何正式案例答案；3 个固定案例在平台运行时由本 Skill 从 `/input` 实时生成图件。
