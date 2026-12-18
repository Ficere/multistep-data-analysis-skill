# `figure_spec.json` schema

Top level:

```json
{
  "case_id": "optional; defaults to case.json case_id",
  "figures": [ { ...one figure... } ],
  "data_rules": { "...global prep rules merged into every figure..." },
  "notes": ["global limitations/notes appended to every caption"],
  "output_contract_map": { "contract_field": "filename_in_output" }
}
```

A figure object:

| key | type | default | notes |
|---|---|---|---|
| `id` | string | `fig1` | used in file names when there are multiple figures |
| `question` | string | – | the question the figure answers; shown in report/result |
| `intent` | string | `other` | `comparison`, `distribution`, `correlation`, `trend`, `composition`, `relationship`, `other` |
| `chart` | string | **required** | `bar`, `grouped_bar`, `box`, `scatter`, `line`, `histogram`, `heatmap` |
| `table` | string | first table if only one | table id/name from discovery (`file.csv`, `file.sqlite:table`) |
| `x` | object | – | `{column, label, unit?, log?}` — required for bar/grouped_bar/box/scatter/line (and histogram optional for x label) |
| `y` | object | – | `{column, label, unit?, log?}` — required for all except heatmap |
| `group` | object | – | `{column, label?}`; series/colour grouping (grouped_bar, scatter, line, histogram) |
| `series` | list | – | line only: `[{"column": "...", "label": "..."}]` for wide-format multi-line |
| `aggregate` | string | `mean` | `mean` or `median` (bar/grouped_bar/line) |
| `error` | object/string | bar/grouped: `sd`; line: `none` | `{type: sd|sem|ci95|iqr|none}` |
| `stat_test` | object/string | `auto` | `{type, alpha: 0.05, adjust: holm|bh|bonferroni}`; types: auto, welch_t, student_t, mann_whitney, anova, kruskal_wallis, pearson, spearman, none |
| `fit` | string | `linear` | scatter: `linear` or `none` |
| `bins` | int | 20 | histogram |
| `heatmap_columns` | list | all numeric columns | heatmap variables and order |
| `annotate` | object | `{n: true, values: true}` | bar/grouped: n labels + value labels |
| `order` | object | – | `{x: [...], group: [...]}` explicit level order |
| `title` | string | – | optional bold title; otherwise the caption carries the title |
| `caption` | string | auto | override; must still satisfy caption checks |
| `notes` | list | `[]` | extra sentences appended to caption/report/limitations |
| `style` | object | see below | `width_mm` 90, `height_mm` 72, `font_pt` 8, `palette` okabe_ito, `dpi` 300, `formats` ["svg","png"], `grayscale_safe` true, `grid` true |
| `export` | object | `<id>.svg`, `<id>.png`, `<id>_data.csv`, `<id>_caption.md`, `<id>_stats.json` (single figure: `figure.*`) | override file names |
| `data_rules` | object | – | per-figure prep rules (merged over global) |

## `data_rules` (prep.py)

```json
{
  "missing": [
    {"column": "sepal_length", "action": "drop_rows"},
    {"column": "sepal_width", "action": "median"},
    {"column": "petal_width", "action": "group_median", "group_by": "species"},
    {"column": "note", "action": "constant", "value": "unknown"},
    {"column": "extra", "action": "flag_only"},
    {"column": "useless", "action": "drop_column"}
  ],
  "missing_default": "drop_rows",
  "duplicates": [{"action": "drop_exact", "keep": "first"},
                 {"action": "drop_by_keys", "keys": ["id"], "keep": "last"}],
  "outliers": [{"column": "strength", "method": "iqr", "k": 1.5, "action": "flag"}],
  "filters": [{"column": "age", "op": ">=", "value": 28},
              {"column": "species", "op": "in", "value": ["setosa", "versicolor"]}],
  "derive": [{"name": "ratio", "expr": "petal_length / petal_width", "unit": "mm/mm"}]
}
```

- `missing_default: "drop_rows"` drops rows with missing values in the columns used by the figure (after
  per-column rules). Set `"keep"` to keep them (not recommended for plotting: stats ignore None).
- `filters` ops: `in`, `not_in`, `>=`, `>`, `<=`, `<`, `==`, `!=`, `contains`, `not_null`, `is_null`.
- `outliers` methods: `iqr` (k=1.5), `zscore` (k=3); actions: `flag` (default), `remove`, `winsorize`.
- `derive` expressions use column names as variables and + - * / **, `log`, `log10`, `sqrt`, `exp`,
  `abs`, `min`, `max`, `round`, `mean`, `floor`, `ceil`; rows that fail to evaluate become missing.
- Steps are applied in this order: derive → filters → duplicates → missing → missing_default → outliers.
  Every step is logged with rows_before/rows_after/removed/examples in `prep_<id>.json` and the report.

## Per-chart required fields

| chart | required | optional |
|---|---|---|
| bar | x.column, y.column | group (auto-switches to grouped_bar), error, aggregate, stat_test |
| grouped_bar | x.column, y.column, group.column | error, aggregate |
| box | x.column, y.column | stat_test, order.x |
| scatter | x.column, y.column | group, fit, x.log/y.log |
| line | x.column, y.column; or series for wide data | group, series, error, order.x |
| histogram | y.column | x (label/unit for the value axis), bins, group |
| heatmap | table | heatmap_columns |

## Minimal working examples

Single comparison bar (see the quick example in SKILL.md).

Scatter with fit:

```json
{"id": "corr", "intent": "correlation", "chart": "scatter", "table": "wine.csv",
 "x": {"column": "alcohol", "label": "Alcohol", "unit": "% vol"},
 "y": {"column": "malic_acid", "label": "Malic acid", "unit": "g/L"},
 "fit": "linear", "title": "Alcohol vs malic acid"}
```

Heatmap:

```json
{"id": "corr", "intent": "correlation", "chart": "heatmap", "table": "wine.csv",
 "heatmap_columns": ["alcohol", "flavanoids", "proline"]}
```

## `output_contract_map`

If a contract field cannot be matched by name (e.g. `{"visual": "plot_a.svg"}`), add:

```json
"output_contract_map": {"visual": "figure.svg"}
```

The value is the **file name already produced under `/app/output`** (canonical names: `figure.svg`,
`figure.png`, `figure_caption.md`, `figure_report.md`, `figure_audit.md`, `figure_plan.json`,
`reproduce.sh`, `stats.json`/`figure_stats.json`, `figure_data.csv`, `result.json`).
