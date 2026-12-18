# Analysis report — Synthetic concrete study

- **Case:** `SYN-ANALYSIS-01`
- **Question / task:** How does compressive strength vary with curing age and cement content, and what predicts it?
- **Analyses:** 8 · **Datasets:** 2 · **Charts:** 6

## 1. Summary of findings

- **Data overview**: described 4 column(s), numeric: `cement`, `age`, `strength` over 89 rows.
- **Strength by curing age**: group means of `strength` by `age` — 7: 42.8 (n=29), 28: 46.09 (n=30), 90: 51.71 (n=30). one-way ANOVA: F(2, 86) = 7.696, p < 0.001, eta-squared = 0.1518.
- **Correlations with strength** — `cement` vs `strength`: Pearson r = 0.7075, p < 0.001; Spearman rho = 0.672, p < 0.001; n = 89.
- **Correlations with strength** — `cement` vs `age`: Pearson r = 0.005912, p = 0.956; Spearman rho = 0.006564, p = 0.951; n = 89.
- **Correlations with strength** — `strength` vs `age`: Pearson r = 0.3864, p < 0.001; Spearman rho = 0.3793, p < 0.001; n = 89.
- **Predicting strength from cement and age**: OLS of `strength` on `cement`, `age`: R² = 0.6467, adjusted R² = 0.6385, F = 78.71, p < 0.001, n = 89.
- **Age vs mix composition**: association between `age` and `mix` — chi-square test of independence: chi2(2) = 1.591, p = 0.451, Cramer's V = 0.1337; n = 89.
- **Counts** — `age`: 28: 30 (33.7%), 90: 30 (33.7%), 7: 29 (32.6%); n = 89, missing = 0.
- **Counts** — `mix`: A: 50 (56.2%), B: 39 (43.8%); n = 89, missing = 0.
- **Mean strength by age (SQL)**: SQL query returned 3 row(s) in 3 column(s).
- **Control vs treatment**: group means of `value` by `grp` — ctl: 10.17 (n=18), trt: 12.48 (n=17). Welch two-sample t-test: t(23.05) = -3.495, p = 0.002, difference = -2.309 (95% CI -3.675 to -0.9425), Cohen's d = -1.203.

## 2. Data and field alignment

| dataset | source table | rows in | rows out | removed | columns |
|---|---|---:|---:|---:|---|
| concrete | concrete.csv | 91 | 89 | 2 | cement, age, strength, mix, age_months |
| samples | samples.csv | 40 | 35 | 5 | id, grp, value |

- field renames on `concrete`: `混合类型` → `mix`, `Cement (kg/m3)` → `cement`, `Curing age (days)` → `age`, `Compressive strength (MPa)` → `strength`

## 3. Cleaning and audit

Cleaning rules are applied in the order derive → filters → duplicates → missing → missing_default → outliers. Every step records rows before/after, the rows removed, and example row ids; `cleaning_impact.csv` lists the same steps in machine-readable form.

### `concrete` (91 → 89 rows, 2 removed)

| rule | detail | before | after | removed |
|---|---|---:|---:|---:|
| derive | age_months = age / 30 | 91 | 91 | 0 |
| duplicates | drop_exact on ['cement', 'age', 'strength', 'mix'] keep=first | 91 | 90 | 1 |
| missing | strength: drop_rows | 90 | 89 | 1 |
| missing_default | keep rows with missing values | 89 | 89 | 0 |
| outliers | strength: no iqr outliers at k=3.0 (bounds -7.74..100.5) | 89 | 89 | 0 |

### `samples` (40 → 35 rows, 5 removed)

| rule | detail | before | after | removed |
|---|---|---:|---:|---:|
| filter | id >= 5 | 40 | 35 | 5 |
| missing_default | keep rows with missing values | 35 | 35 | 0 |

## 4. Methods and results

### Data overview (`q1`, descriptive)

**Methods.** Per-column summary: numeric columns use n, mean, SD, SEM, median, Q1/Q3, min/max, t-based 95% CI, skewness and excess kurtosis; categorical columns use counts and proportions. Missing values are counted per column.

| column | type | n | missing | summary |
|---|---|---:|---:|---|
| cement | continuous | 89 | 0 | mean 358.9, SD 114.4, median 364.1, Q1 276, Q3 450.6, min 149, max 533.9, 95% CI [334.8, 383] |
| age | continuous | 89 | 0 | mean 42.06, SD 35.44, median 28, Q1 7, Q3 90, min 7, max 90, 95% CI [34.59, 49.52] |
| strength | continuous | 89 | 0 | mean 46.91, SD 9.486, median 48.24, Q1 38.67, Q3 54.14, min 26.18, max 64.47, 95% CI [44.92, 48.91] |
| mix | categorical | 89 | 0 | A: 50 (56.2%); B: 39 (43.8%) |

### Strength by curing age (`q2`, group_comparison)

**Methods.** Outcome `strength` grouped by `age` (3 groups, n = 89 of 89 rows with a numeric outcome). Descriptive statistics per group; group comparison: 2 groups → Welch t-test (or the requested test); >2 groups → one-way ANOVA with a skewness/kurtosis normality screen and Kruskal-Wallis robustness check if the screen fails, plus pairwise Welch t-tests with holm adjustment. Alpha = 0.05.

| group | n | mean | SD | median | Q1 | Q3 | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 7 | 29 | 42.8 | 8.767 | 43.04 | 37.56 | 50.22 | 26.18 | 55.95 |
| 28 | 30 | 46.09 | 9.113 | 48.74 | 37.56 | 52.88 | 26.22 | 61.02 |
| 90 | 30 | 51.71 | 8.621 | 51.23 | 46.16 | 58.86 | 30.87 | 64.47 |

- one-way ANOVA: F(2, 86) = 7.696, p < 0.001, eta-squared = 0.1518
- pairwise 7 vs 28: difference = -3.295, p = 0.162, adjusted p = 0.162
- pairwise 7 vs 90: difference = -8.914, p < 0.001, adjusted p < 0.001
- pairwise 28 vs 90: difference = -5.619, p = 0.017, adjusted p = 0.034
- assumption screen: skewness = -0.2853, excess kurtosis = -0.8137, passed = True (screen only; not a formal normality test)

### Correlations with strength (`q3`, correlation)

**Methods.** For every pair of columns, rows with both values numeric are used (pairwise complete). Pearson r (linear association) and Spearman rho (rank association) with two-sided p-values from t approximations.

| x | y | n | Pearson r | p | Spearman rho | p |
|---|---|---:|---:|---|---:|---|
| cement | strength | 89 | 0.7075 | p < 0.001 | 0.672 | p < 0.001 |
| cement | age | 89 | 0.005912 | p = 0.956 | 0.006564 | p = 0.951 |
| strength | age | 89 | 0.3864 | p < 0.001 | 0.3793 | p < 0.001 |

Correlation is not causation; pairwise complete observations differ per pair (see n).

### Predicting strength from cement and age (`q4`, regression)

**Methods.** Ordinary least squares with intercept: `strength` ~ `cement` + `age`; listwise complete rows (n = 89 of 89; 0 excluded). Two-sided t tests for coefficients, 95% t-based CIs, overall F test, R² and adjusted R², VIF for multicollinearity, residual skewness and max |standardized residual|.

- R² = 0.6467; adjusted R² = 0.6385; F(2, 86) = 78.71, p < 0.001; residual RMSE = 5.703
- residual skewness = -0.4664; max |standardized residual| = 2.51; VIF = ['1.175', '2.002']

| term | estimate | SE | t | p | 95% CI |
|---|---:|---:|---:|---|---|
| intercept | 21.63 | 2.123 | 10.19 | p < 0.001 | [17.41, 25.85] |
| cement | 0.05846 | 0.005313 | 11 | p < 0.001 | [0.0479, 0.06903] |
| age | 0.1023 | 0.01716 | 5.964 | p < 0.001 | [0.06821, 0.1364] |

### Age vs mix composition (`q5`, contingency)

**Methods.** Contingency table of `age` × `mix` on rows with both values (n = 89). Chi-square test of independence (expected cell counts checked; min expected < 5 gives a warning; Fisher exact test added for 2×2); Cramér's V effect size.

| age \ mix | A | B | row total |
|---|---:|---:|---:|
| 7 | 19 | 10 | 29 |
| 28 | 16 | 14 | 30 |
| 90 | 15 | 15 | 30 |

- chi-square test of independence: chi2(2) = 1.591, p = 0.451, Cramer's V = 0.1337

### Counts (`q6`, frequency)

**Methods.** Counts and proportions of non-missing values per column; missing values counted separately.

#### `age` (n = 89, missing = 0)

| value | count | proportion |
|---|---:|---:|
| 28 | 30 | 33.7% |
| 90 | 30 | 33.7% |
| 7 | 29 | 32.6% |

#### `mix` (n = 89, missing = 0)

| value | count | proportion |
|---|---:|---:|
| A | 50 | 56.2% |
| B | 39 | 43.8% |

### Mean strength by age (SQL) (`q7`, sql)

**Methods.** SQL query executed against the supplied data: `SELECT age, AVG(strength) AS mean_strength, COUNT(*) AS n FROM concrete GROUP BY age ORDER BY age`. Rows returned: 3 (showing up to 3).

| age | mean_strength | n |
|---|---|---|
| 7 | 42.79965517241379 | 29 |
| 28 | 46.09433333333333 | 30 |
| 90 | 51.71333333333334 | 30 |

### Control vs treatment (`q8`, group_comparison)

**Methods.** Outcome `value` grouped by `grp` (2 groups, n = 35 of 35 rows with a numeric outcome). Descriptive statistics per group; group comparison: 2 groups → Welch t-test (or the requested test); >2 groups → one-way ANOVA with a skewness/kurtosis normality screen and Kruskal-Wallis robustness check if the screen fails, plus pairwise Welch t-tests with holm adjustment. Alpha = 0.05.

| group | n | mean | SD | median | Q1 | Q3 | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ctl | 18 | 10.17 | 1.211 | 10.24 | 9.442 | 11 | 8.02 | 12.41 |
| trt | 17 | 12.48 | 2.456 | 12.5 | 10.64 | 14.49 | 7.96 | 16.17 |

- Welch two-sample t-test: t(23.05) = -3.495, p = 0.002, difference = -2.309 (95% CI -3.675 to -0.9425), Cohen's d = -1.203
- assumption screen: skewness = 0.5109, excess kurtosis = -0.6098, passed = True, variance ratio (max/min) = 4.114 (screen only; not a formal normality test)

## 5. Figures

- `q1` → `q1.svg`, `q1_data.csv` — **Data overview.** Count by strength. Histogram with 12 bins (bin width 3.191); n = 89 observations. n = 89; 12 bins, width 3.191.

- `q2` → `q2.svg`, `q2_data.csv` — **Strength by curing age.** strength by age. Bars show the group mean with error bars (± 1 SD); n = 29 to 30 per group (shown under the labels). one-way ANOVA: F(2, 86) = 7.696, p < 0.001, eta-squared = 0.1518.

- `q3` → `q3.svg`, `q3_data.csv` — **Correlations with strength.** strength by cement. Points are individual observations; the dashed line is the ordinary least-squares fit (y = 25.86 + 0.05865·x, R² = 0.5006). n = 89 observations.

- `q4` → `q4.svg`, `q4_data.csv` — **Predicting strength from cement and age.** strength by cement. Points are individual observations; the dashed line is the ordinary least-squares fit (y = 21.63 + 0.05846·x, R² = 0.6467). n = 89 observations. Scatter shows the outcome vs the first predictor (cement); the model also includes age.

- `q6` → `q6.svg`, `q6_data.csv` — **Counts.** Count by age. Bars show the group mean with error bars (no error bars);  (shown under the labels). n = 89 observations.

- `q8` → `q8.svg`, `q8_data.csv` — **Control vs treatment.** value by grp. Bars show the group mean with error bars (± 1 SD); n = 17 to 18 per group (shown under the labels). Welch two-sample t-test: t(23.05) = -3.495, p = 0.002, difference = -2.309 (95% CI -3.675 to -0.9425), Cohen's d = -1.203.

## 6. Reproducibility

- Commands: see `reproduce.sh` (probe → discover → profile → run_pipeline → validate → assemble).
- All statistics are computed from the cleaned rows derived from the raw inputs; cleaning steps and row counts are recorded in `cleaning_audit.json` / `cleaning_impact.csv`.
- Every number in this report is registered in `report_claims.json` with a path into `analysis_results.json`; `validate_outputs.py` re-derives each claim from the results and requires it to appear in the report.

| input file | bytes | sha256 |
|---|---:|---|
| `concrete.csv` | 1668 | `03e5197f6f963929e8276a1d8919731e995100c867ba744d798eebd4d00eba95` |
| `samples.csv` | 550 | `a92a84b58096c910c585b3652bcbdd654abf6ffa3d6b87d7103f7e01e68f46c4` |
| `task.md` | - | `7b408ead73b647500acf481e35e6046e93469ff2ba750c154c67f7ac56764edc` |

## 7. Limitations and uncertainty

- Synthetic demo data (not an official case); no causal claim.
- `q3`: pairwise-complete correlations use different row sets per pair; correlation does not imply causation.
- `q4`: linear model assumes additive linear effects, independent observations and homoscedastic residuals; diagnostics are limited to residual skewness/max and VIF.
- `q8`: group variance ratio is 4.114 (>4); Welch's correction is used for the t-test.

## 8. Outputs

- `analysis_results.json`: datasets, cleaning audit, every analysis with full results, charts and report claims.
- `cleaning_audit.json` / `cleaning_impact.csv`: transparent cleaning log with row reconciliation.
- `analysis_report.md` (this file), `report_claims.json`, `charts_meta.json`, `run_notes.json`.
- `result.json`: case_id + every `output_contract` field + artifacts/provenance/uncertainty.
