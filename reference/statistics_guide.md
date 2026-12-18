# Statistics guide (what the engine computes and how to choose)

## 1. Choosing the analysis

| Question shape | Data | Analysis | Test / statistic |
|---|---|---|---|
| how is X distributed? | one or more columns | `descriptive` (+ histogram) | n, mean, SD, SEM, median, Q1/Q3, min/max, 95% CI, skewness, excess kurtosis; counts/proportions |
| do groups differ on Y? | categorical/ordinal group × numeric Y, 2 groups | `group_comparison` | Welch t (default; Student t optional); Mann-Whitney if requested |
| do groups differ on Y? | group × numeric Y, >2 groups | `group_comparison` | one-way ANOVA + skew/kurtosis screen; Kruskal-Wallis robustness check if screen fails; pairwise Welch + Holm |
| are X and Y associated? | two numeric columns | `correlation` | Pearson r + Spearman rho, two-sided p, n |
| how much do predictors explain Y? | numeric outcome + numeric predictors | `regression` | OLS: coefficients (estimate, SE, t, p, 95% CI), R², adj R², F test, VIF, residual skew/max |
| are two categorical variables associated? | two categorical columns | `contingency` | chi-square (min expected warning), Fisher exact for 2×2, Cramér's V, row percentages |
| how many in each category? | categorical columns | `frequency` | counts, proportions of non-missing, missing count |
| custom table/aggregation? | any declared dataset | `sql` | SELECT on in-memory table (dataset id) or read-only SQLite file |

Rules of thumb: ordinal x with many levels → group_comparison on the levels or correlation/regression
if treated as numeric (state the choice); skewed outcome with small groups → report median/IQR and
Mann-Whitney/Kruskal-Wallis (set `test`/`adjust` explicitly); more than one outcome → separate
analyses, adjust for multiple testing and say so.

## 2. Assumptions and how the engine screens them

- **Normality (screen only)**: skewness and excess kurtosis across the pooled values; pass when
  |skew| ≤ 1 and |excess kurtosis| ≤ 2. Not a formal test. Report the numbers; if the screen fails for
  >2 groups, a Kruskal-Wallis test is added automatically. For 2 groups use Mann-Whitney when the
  outcome is strongly skewed or n is small (set `test: "mann_whitney"` and say why).
- **Variance homogeneity**: variance ratio (max/min) added for 2 groups; Welch t is the default
  (does not assume equal variances); a ratio > 4 is listed in limitations.
- **Independence**: assumed; clustered/repeated measures are out of scope — state this in limitations.
- **Linear model**: additive linear effects, independent observations, homoscedastic residuals; VIF
  (multicollinearity; > 5 flagged) and residual skewness / max |standardized residual| (> 3.5 flagged).
- **Chi-square**: expected cell counts checked; `expected_small_warning: true` when min expected < 5,
  reported and listed in limitations; Fisher exact is added for 2×2 tables.
- **Multiple comparisons**: for >2 groups, pairwise Welch t-tests are adjusted with Holm (default),
  BH or Bonferroni (`adjust`). Report the adjusted p and state the method.
- **Correlation**: Pearson is sensitive to outliers/non-linearity; Spearman is always reported beside
  it. Pairwise-complete n differs by pair; report n per pair.
- **Effect sizes**: Cohen's d (t-tests), eta-squared (ANOVA), rank-biserial r (Mann-Whitney),
  Cramér's V (chi-square), R²/adj R² (OLS) are computed and reported.

## 3. Reporting language

Allowed:
- "In the cleaned data (89 of 91 rows), mean strength was 42.8 MPa at 7 days and 51.7 MPa at 90 days;
  one-way ANOVA F(2, 86) = 7.70, p < 0.001, η² = 0.15; pairwise Welch tests with Holm adjustment gave
  7 vs 90 days p_adj < 0.001."
- "Cement content was positively associated with strength (Pearson r = 0.71, p < 0.001, n = 89;
  Spearman rho = 0.67)."
- "The model explained 65% of the variance in strength (R² = 0.647, adjusted R² = 0.638); both cement
  (estimate 0.056, p < 0.001) and age (estimate 0.11, p < 0.001) were positively associated with strength."

Not allowed:
- causal verbs from observational data ("cement increases strength", "age causes higher strength");
- "marginally significant", "approaching significance", "trend toward significance" — report the p;
- "proves", "confirms the hypothesis", "no difference" from a non-significant p (write "no evidence of
  a difference" and give the CI);
- significance stars without the test name; p-values without the test/df;
- hiding excluded rows or quietly switching the sample;
- numbers not produced by `analysis_results.json`.

## 4. Missing data and exclusion

- Decide at the cleaning stage: drop rows (`drop_rows`), impute (`mean`/`median`/`group_median`/
  `constant`) or flag only (`flag_only`); record the rule. **Never impute the outcome or group.**
- Analyses use complete rows for their own variables (listwise for regression; pairwise for
  correlation); the engine reports `n_used`, `n_total`, and the number excluded.
- If missingness is large or patterned, say so; report both the original and analysed n.
- Don't drop groups with small n; report n and note instability.

## 5. Regression diagnostics checklist

1. n_used and n_excluded; df_model/df_resid.
2. R², adjusted R², overall F and p.
3. Coefficient table with SE, t, p, 95% CI (columns printed in report).
4. VIF list (flag > 5); residual skewness and max |standardized residual| (flag > 3.5).
5. Note that linearity/homoscedasticity/independence are assumed, not formally tested.
6. No prediction/extrapolation claims beyond the observed predictor range.
