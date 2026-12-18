# Figure caption guide

A caption must be readable **without the main text**. The renderer auto-generates one; if you
override `caption`, the audit still requires the elements below.

## Required elements

1. **Number + what is shown**: `**Figure N.** <outcome> (<unit>) by <factor> (<unit>)...`
2. **Encoding definition**: what the marks mean — "Bars show the mean; error bars are ± 1 SD";
   "Boxes show median and IQR; whiskers 1.5×IQR; points beyond are individual observations";
   "Points are individual observations; the dashed line is the OLS fit (y = a + b·x, R² = ...)",
   "Histogram with 20 bins (bin width 3.5)", "Cells show Pearson r (pairwise complete observations)...".
3. **Sample size**: `n = 150 observations` or `n = 29 to 30 per group` (also shown under the axis),
   and for scatter/heatmap the n or pairwise n range.
4. **Statistical result** (when a test is shown): test name, statistic/df, p (and effect size where
   computed), e.g. `One-way ANOVA: F(2, 86) = 7.70, p < 0.001, η² = 0.15; pairwise Welch t-tests
   (Holm-adjusted): ...`; `Pearson r = 0.71, p < 0.001 (n = 89); Spearman ρ = 0.67`.
5. **Data provenance / preparation**: table id, rows used of total, that missing/duplicate/outlier rules
   are logged; if rows were excluded, state how many and why (e.g. "89 of 91 rows used; one row lacked
   the outcome and one exact duplicate was removed (complete-case)").
6. **Notes / limits**: any sample caveat in `notes` (e.g. units missing, observational data, unequal n,
   truncated axis note).

## Auto-generated patterns (current)

- **bar / grouped_bar**: "Bars show the mean with error bars (± 1 SD). n = 29 to 30 per group (shown
  under the axis labels)." + test sentence + data sentence.
- **box**: "Boxes show the median and interquartile range (Q1–Q3); whiskers extend to 1.5×IQR; points
  beyond are individual observations." + test + n + data.
- **scatter**: "Points are individual observations; the line is the least-squares fit (y = a + b·x,
  R² = ...). n = 89 observations." + Pearson/Spearman.
- **histogram**: "Histogram with 12 bins (bin width 4.1). n = 88 observations."
- **line**: "Points are group means aggregated from n = 10 to 19 observations; error bars show 95% CI
  (t-based)."
- **heatmap**: "Cells show Pearson r (pairwise complete observations); color scale is centered at 0 and
  spans −1 to 1. Pairwise n ranges from 88 to 89."

## Good examples

> **Figure 2.** Relationship between cement content (kg/m³) and compressive strength (MPa).
>
> Points are individual observations; the line is the ordinary least-squares fit (y = 25.9 + 0.059·x,
> R² = 0.50). n = 89 observations.
>
> Pearson r = 0.71, p < 0.001 (n = 89). Spearman ρ = 0.67, p < 0.001.
>
> Data: `concrete.csv`; 89 of 91 rows used after logged data preparation (missing/duplicate/outlier rules
> are recorded in the cleaning log).

> **Figure 1.** Compressive strength (MPa) by curing age (days).
>
> Bars show the mean with error bars (± 1 SD). n = 29 to 30 per group (shown under the axis labels).
>
> One-way ANOVA: F(2, 86) = 7.70, p < 0.001, η² = 0.15. Pairwise Welch t-tests (Holm-adjusted): 7 vs 28:
> p_adj = 0.15; 7 vs 90: p_adj = 0.001; 28 vs 90: p_adj = 0.12. Normality screen: skewness = 0.12, excess
> kurtosis = −0.21 (passed).
>
> Data: `concrete.csv`; 89 of 91 rows used after logged data preparation.

## What to avoid

- "Figure 1. Results." (no variables, no encoding, no n)
- "Error bars represent error." (undefined statistic)
- "p < 0.05" without the test and statistic; significance stars without a legend
- captions that claim causality ("cement increases strength") from observational data
- numbers in the caption that are not produced by `stats.json` (the audit compares values/recomputation)
- unresolved placeholders (`{{n}}`, TODO)

## Overriding the caption

```json
"caption": "Compressive strength (MPa) by curing age (days). Bars are group means; error bars are ± 1 SD; n = 29–30 per group (shown under the axis). One-way ANOVA F(2, 86) = 7.70, p < 0.001. 89 of 91 rows used (one missing outcome, one exact duplicate; logged)."
```

Keep `image`/`table` numbering consistent with `id` order when writing multiple `caption` overrides;
`audit_figure.py` checks the `Figure N` prefix, the variables, `n = ...`, and the error-bar definition.
