# Encoding & annotation rules

The renderer implements these rules; this document explains them so the agent can choose
specs and explain choices in the report/caption.

## 1. Channel assignment

| Channel | Used for | Rule |
|---|---|---|
| x position | ordered/continuous variable, or categorical levels | preserve numeric/ordinal order (`order.x` only overrides for a stated reason) |
| y position (or bar length) | the continuous outcome | bars always start at zero; box/scatter/line use a padded data range |
| colour hue | series/group (≤8 levels) | Okabe-Ito colour-blind-safe palette in fixed order; neutral ink for text/axes |
| marker shape / dash | second encoding for series in scatter/line/legend | circle, square, triangle, diamond, triangle-down, cross; line dash for series >1 |
| direct labels | bar/grouped_bar means | printed above the error bar so bar heights can be read in greyscale |
| area / angle | **not used** for magnitude | no pie charts, no 3D, no variable-size symbols for quantitative values |
| position + printed r | heatmap cells | diverging colour (blue–white–red) centred at 0, numeric r printed, `*`/`**`/`***` for p<0.05/0.01/0.001 |

## 2. Axes and scales

- **Labels**: `variable (unit)` for both axes; y label printed horizontally at the top-left of the plot
  (avoids rotated text and clipping); x label centred under tick labels.
- **Zero baseline**: bar/grouped_bar/histogram y starts at 0. If a non-zero baseline is truly required,
  say so in `notes` — the audit/caption will carry the note.
- **Ticks**: "nice" 1/2/2.5/5×10^k ticks (5–6 per axis); ticks and labels come from the same scale; no
  scientific-notation surprises (values ≥10 000 get thousands separators).
- **Log scale**: set `x.log`/`y.log` true only for positive data spanning orders of magnitude; the renderer
  uses powers of ten (1e-2 style labels), the axis label should say "log10" and the caption must explain;
  zero/negative values automatically fall back to linear (check `stats.json` warnings).
- **No dual y axes**: two measures of different scale → separate panels/figures or index them (state
  the transform).

## 3. Error bars and aggregates

- `error.type`: `sd` (default for bars), `sem`, `ci95` (t-based, n≥2), `iqr` (asymmetric, bar spans
  Q1–Q3), `none`. The caption names the exact statistic; an error bar without a definition is a FAIL.
- `aggregate`: mean (default) or median (`bar`/`grouped_bar`/`line`). Use median + IQR for skewed data
  and mention it.
- n is printed under every x category label (`n=..`) and summarised in the caption (`n = 29 to 30 per
  group` or `n = 150`).
- If n=1 in a group, no error bar is drawn for that group; say so.

## 4. Statistical annotations

- 2 groups (`bar`/`box`): automatic Welch t-test (or chosen test); p value on a bracket above the bars and
  the full statistic in the subtitle/caption.
- >2 groups: one-way ANOVA with a skewness/kurtosis screen (`|skew|≤1`, `|excess kurtosis|≤2`); if the
  screen fails, a Kruskal-Wallis robustness check is added; pairwise Welch t-tests with Holm (or BH/
  Bonferroni) adjustment are reported in `stats.json` and the caption.
- Scatter: Pearson r + p, Spearman rho + p, OLS equation + R² on the plot and in the caption.
- Nothing significant? Report the p value as computed; never write "suggestive trend" in the caption
  without the number; the figure annotations are generated from `stats.json` only.

## 5. Colour and greyscale

- Palette order: `#0072B2` blue, `#E69F00` orange, `#009E73` bluish green, `#CC79A7` reddish purple,
  `#D55E00` vermilion, `#56B4E9` sky blue, `#F0E442` yellow, `#000000` black.
- Chosen so adjacent colours differ in hue **and** relative luminance; the audit computes the minimum
  luminance gap among used series and requires a second encoding (direct labels / marker shape / dash)
  when colours are close.
- Box fills are the palette colour mixed 72% toward white with dark ink outlines; median in ink.
- Text/axes/grid use neutral ink (#1a1a1a/#333333/#555555) and light grid (#e3e3e3).
- Heatmap ramp: `#2166ac → #f7f7f7 → #b2182b` with printed values (white text when |r|>0.62).

## 6. Layout and typography

- Physical canvas from `style.width_mm`/`height_mm` (default 90×72 mm, single column; double column up to
  ~180 mm). SVG carries mm units plus a pt viewBox; PNG is generated at `style.dpi` (300).
- Base font `style.font_pt`=8 pt; ticks ~6.9 pt, annotations ~6.5–7.3 pt, all drawn text ≥6 pt (audit).
- Plot margins are computed: left for y tick labels, top for title/subtitle/legend/y label, bottom for
  wrapped x labels + n + x label; legend wraps above the plot when long.
- Category labels wrap to 2 lines; long heatmap row labels truncate with `…` at the left margin; long
  column labels wrap to 3 lines.
- Panel labels/scale bars are out of scope for the 7 chart types; for multi-panel figures, render separate
  figures and combine them in the report (state the order), or use a layout tool at runtime.

## 7. Data-to-ink consistency

Every plotted number is emitted to `<id>_data.csv` and checked by `audit_figure.py`:
bar values = group means; error bars = statistic named in caption; scatter points = raw rows (after
logged prep); fit line = OLS coefficients in `stats.json`; histogram counts = rows per bin; heatmap
cells = Pearson r recomputed pairwise. Any mismatch fails the audit.
