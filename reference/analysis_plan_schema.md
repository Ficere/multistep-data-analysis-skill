# `analysis_plan.json` schema

Top level:

```json
{
  "case_id": "optional; defaults to case.json case_id",
  "datasets": [ {"id": "ds1", "table": "table id", "rename": {}, "sql": null} ],
  "cleaning": { "<dataset id>": { ...rules... } },
  "analyses": [ { "id": "q1", "type": "...", "data": "ds1", ... } ],
  "report": { "title": "...", "summary": "...", "limitations": [] },
  "figures": "auto",
  "chart_png": true,
  "output_contract_map": {}
}
```

## datasets

| key | required | notes |
|---|---|---|
| `id` | yes | name used in `analyses[].data`, result keys, report |
| `table` | yes | table id/name from discovery: `concrete.csv`, `study.sqlite:samples`, JSON table id |
| `rename` | no | `{source column: analysis name}`; applies before cleaning; missing source → error |
| `sql` | no | SELECT executed on an in-memory SQLite copy of the (renamed) table named `t`; the result columns become the dataset columns |

A dataset with `sql` is derived after rename and before cleaning; its `rows_in` is the SQL result size.
If several SQLite tables are needed in one query, declare the dataset against the SQLite table that
contains them (the whole table is loaded as `t`) or create the join in a `sql` analysis with `sqlite`.

## cleaning (per dataset)

Order: `derive` → `filters` → `duplicates` → `missing` → `missing_default` → `outliers`.
Defaults: `missing_default: "keep"`, `duplicates: []`, no outliers rule.

```json
{
  "missing": [{"column": "x", "action": "drop_rows|mean|median|group_median|constant|flag_only|drop_column",
               "value": 0, "group_by": "g"}],
  "missing_default": "keep",
  "duplicates": [{"action": "drop_exact|drop_by_keys", "keys": ["id"], "keep": "first|last"}],
  "outliers": [{"column": "y", "method": "iqr|zscore", "k": 1.5, "action": "flag|remove|winsorize"}],
  "filters": [{"column": "age", "op": ">=|>|<=|<|==|!=|in|not_in|contains|not_null|is_null", "value": 28}],
  "derive": [{"name": "age_months", "expr": "age / 30", "unit": "months"}]
}
```

- `derive` expressions: column names as variables, operators `+ - * / **`, functions `log`, `log10`,
  `sqrt`, `exp`, `abs`, `min`, `max`, `round`, `mean`, `floor`, `ceil`; failing rows become missing and
  are counted (`failed_rows`).
- `missing`: `drop_rows` removes rows with missing in that column; `mean`/`median`/`group_median`
  (needs `group_by`) fill numeric values; `constant` fills `value`; `flag_only` keeps and counts;
  `drop_column` removes the column.
- `missing_default`: `"keep"` (default, never silently drop) or `"drop_rows"` (drop rows missing any
  used column).
- `duplicates`: `drop_exact` (all columns or `keys`) or `drop_by_keys`; `keep` first/last.
- `outliers`: `iqr` (k=1.5 default) or `zscore` (k=3 default); `flag` (default, keep + count),
  `remove`, `winsorize` (clip to bounds).
- Every step logs `rows_before`, `rows_after`, `removed`, `filled`/`flagged`, `examples`; the audit
  requires `rows_before - removed == rows_after` per step.

## analyses

Common: `id` (unique), `type`, `data` (dataset id), `title` (report heading; optional `figure_title`),
optional `chart`/`hist_column`/`bins` for descriptive histograms.

### descriptive
`columns` (default all). Numeric columns → n, mean, SD, SEM, median, Q1, Q3, min, max, 95% CI,
skewness, excess kurtosis; categorical → counts/proportions; missing per column. With
`"chart": "histogram"`, `hist_column`, `bins` (default 20) a histogram chart is rendered.

### group_comparison
`outcome` (numeric), `group` (categorical/ordinal), `test`: `auto` (default) | `welch_t` | `student_t` |
`mann_whitney` | `anova` | `kruskal_wallis` | `none`; `alpha` (0.05); `adjust`: `holm` | `bh` |
`bonferroni`.
Outputs: per-group n/mean/SD/SEM/median/Q1/Q3/min/max/CI95/err_low/err_high; primary test; assumption
screening (skewness, excess kurtosis, `normal_screen_pass`, variance ratio); Kruskal-Wallis robustness
check when the screen fails for >2 groups; pairwise Welch tests with adjusted p; `n_used`, `n_total`,
`n_missing_or_non_numeric`.

### correlation
`columns` (≥2 numeric). Outputs `pairs`: for each pair `{x, y, n, r, p_value, rho, rho_p, valid}` using
pairwise-complete rows. Chart: scatter of the first pair with Pearson/Spearman/OLS annotations.

### regression
`outcome`, `predictors` (≥1 numeric). OLS with intercept on listwise-complete rows. Outputs: `n_used`,
`n_total`, `n_excluded`, `r2`, `adj_r2`, `f_statistic`, `f_p_value`, `df_model`, `df_resid`, `rmse`,
`coefficients` (name, estimate, se, t, p_value, ci95_low, ci95_high), `vif`, `residual_skewness`,
`residual_max_abs_std`, `valid`/`reason`. Chart: scatter of outcome vs the first predictor with OLS
fit + R²/F annotation.

### contingency
`row`, `col` (categorical). Outputs: `rows`, `cols`, `observed`, `row_percent`, `n_used`, `chi_square`
(statistic, df, p_value, cramers_v, min_expected, expected_small_warning), `fisher_exact` for 2×2.

### frequency
`columns` (default all). Outputs per column: `categories` [{value, count, proportion}] sorted by count,
`n`, `n_missing`. Chart: bar of counts for the first column when it has ≤12 categories.

### sql
`sql` (SELECT or WITH), optional `data` (dataset id → in-memory table named by the dataset id) or
`sqlite` (path relative to `/input`, opened read-only). Outputs: `columns`, `row_count`, first 500 rows
(`truncated` flag), `numeric_summary` when a single numeric column is returned. SQL errors make the
analysis `status: "failed"` with `error`; the run becomes `partial` and the report says "not completed".

## report and figures

- `report.title` (used in report heading/title), `report.summary` (question/objective, shown in
  report and `result.json.summary`), `report.limitations` (extra bullets appended to limitations).
- `figures`: `"auto"` (default) renders charts for group_comparison (bar), correlation/regression
  (scatter), frequency (bar ≤12 categories), descriptive with `chart: histogram`; map to override:
  `{"q1": "histogram", "q2": false}`; `false` disables all.
- `chart_png`: `true` (default) emits 300 dpi PNG previews next to SVG; set `false` for text-only runs.

## output_contract_map

If a contract field cannot be mapped by filename hint or key name (e.g. `{"visual": "plot.svg"}`),
add `"output_contract_map": {"visual": "figure.svg"}` where the value is a file name already produced
in `/app/output` (canonical names: `analysis_report.md`, `analysis_results.json`,
`cleaning_audit.json`, `cleaning_impact.csv`, `clean_<id>.csv`, `figure_captions.md`,
`analysis_audit.md`, `reproduce.sh`, `validation.json`, `<chart>.svg`, `<chart>.png`).
