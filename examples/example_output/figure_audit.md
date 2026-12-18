# Figure audit

Result: **PASS** — pass=29 warn=0 fail=0

Checks re-run data preparation and statistics from the raw table and compare them with the drawn figures, captions, colour palette, typography and exported files.

| figure | check | level | message |
|---|---|---|---|
| - | - | - | no warnings or failures |

## Checks performed

- data -> statistics reproducibility (`stats.json` equals a fresh recomputation from `tables.json`)
- cleaning-log reconciliation (rows_in - removed = rows_out)
- drawn bar labels / point counts / histogram totals / heatmap cells vs recomputed statistics
- axis labels with units, legend for multiple series, per-group n, statistical annotation
- minimum font size (>= 6 pt drawn, base >= 7 pt), canvas width/height in mm, export formats, PNG DPI (>= 300)
- colour-blind-safe palette membership and greyscale distinguishability (luminance / direct labels / markers)
- standalone caption (number, variables, n, error-bar definition, method, no placeholders)
- exported files exist and are non-empty; SVG well formed; PNG signature/DPI; figure data CSV row count
