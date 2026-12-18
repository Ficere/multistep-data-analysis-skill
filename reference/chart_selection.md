# Chart selection matrix

Pick the chart from **(a) the analysis question / intent** and **(b) the data structure**
(how many variables, their types, whether x is ordered). State the reason in one sentence
in the report; name the alternative you rejected.

## 1. Intent × data structure

| Intent | Data structure | Recommended | Also acceptable | Avoid (why) |
|---|---|---|---|---|
| comparison | categorical group × continuous outcome | `bar` (mean/median + SD/SEM/CI95 error bar, n per group); 2 groups print p bracket, >2 print omnibus test | `box` (see spread/outliers), `grouped_bar` for 2 factors | pie chart (angle/area exaggerate for unordered categories); mean-only bar without error bar or n |
| comparison | 2 categorical factors × continuous | `grouped_bar` (shared zero baseline, legend + direct values) | `box` per x with colour for group | stacked bars (hard to compare inner segments); 3D |
| distribution | continuous × group | `box` (median/IQR/whiskers + outliers; y label with unit) | `bar` of mean ± SD if only means are asked; strip/dot if n small | pie chart; bar without error bars; hiding outliers silently |
| distribution | single continuous | `histogram` (state bins and bin width; n) | box | pie chart; 3–4 bins |
| correlation | 2 continuous | `scatter` + OLS line + r/R² annotation | `scatter` alone (state r), Spearman noted when skewed | bar chart of group means (binning away variation); pie |
| correlation | ≥3 continuous | `heatmap` of Pearson r (print r values, diverging scale centred at 0, `*` for p<0.05) | pair of scatter panels | multiple dual-axis plots |
| trend | ordered x (time/age/dose) × continuous | `line` (markers, optional error bars; multi-series via `group` or `series`) | scatter + fit for association-only claims | bar chart for time series; unordered line (sort x!) |
| composition | parts of a whole | grouped/stacked bar or table (state totals) | labeled bar | pie for >4 unordered slices; 3D; dual axis |
| relationship | group differences + association | bar/box + scatter separately | | combining unrelated measures on two y axes |

## 2. Decision procedure (use in this order)

1. **What is the question word?** compare/差异 → comparison; relate/相关/影响 → correlation;
   how spread → distribution; over time/age → trend; share/构成 → composition.
2. **What is the outcome type?** continuous → summary charts (bar/box/line/histogram);
   categorical → frequency bar / heatmap of counts (not supported as a chart type here, use bar of counts
   via `derive` or report a table; state it in limitations).
3. **Is x ordered?** numeric/time/ordinal → line or scatter; unordered categories → bar/box (sort by
   value mean or a stated order; never sort categories randomly).
4. **How many groups?** 1–8 → colour + labels fine; >8 → grouped_bar/heatmap/limit and say so; small n
   per group → box or show points.
5. **Write down the rejected alternative** (e.g. "a pie chart would encode magnitude by angle and cannot
   show the SD or n; a truncated y-axis would exaggerate the 4.9 MPa difference").

## 3. Data-structure pitfalls

- **Numeric-looking categories**: curing age 7/28/90 is ordinal; a bar chart is fine when compared as
  levels, a line is better when showing the trend over age. Keep the numeric order (the script sorts).
- **Wide vs long**: long table → `group` column splits series; wide table (several measurement columns)
  → `series` in `line`, otherwise derive/aggregate per column into separate figures.
- **Missingness**: rows missing on x/y/group are dropped by default and logged; if missingness is large or
  patterned, say so in the caption/limitations (e.g. "12% of rows lacked outcome; complete-case analysis").
- **Unbalanced groups**: show n per group under the axis; do not hide small groups; note unequal n.
- **Outliers**: default `flag` keeps all data; box plot shows them as points. Removing outliers requires a
  rule in `data_rules` (`outliers`) and must be stated in the caption/limitations.
- **Duplicates**: exact duplicate rows are removed by default (logged); if the survey legitimately repeats
  values, explain in `notes` and set `duplicates: []` with a reason.
- **Units**: take them from the column name / task.md; if absent, omit the unit and record it in
  `limitations` — never invent one.

## 4. Quick examples

- "Does strength differ across curing ages?" → `bar` (mean ± SD, n, ANOVA + pairwise Holm); alternative
  `box`; avoid pie / mean bar without error.
- "Relationship between cement content and strength?" → `scatter` + OLS + Pearson/Spearman; avoid bar.
- "Distribution of wine alcohol?" → `histogram` (bins=12–20, n, bin width); avoid pie.
- "Compare alcohol across wine classes?" → `box` (distributions) or `bar` (mean ± SD); avoid pie.
- "Correlation among 13 wine variables?" → `heatmap` with r values and stars; avoid 13 scatter panels
  without summary.
- "Trend of iris petal length over an ordered index?" → `line` with series by species; avoid bars.
