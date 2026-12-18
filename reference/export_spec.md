# Export specification

## Canvas

- `style.width_mm` × `style.height_mm` (default **90 × 72 mm** — single journal column). Typical values:
  single column 85–90 mm, 1.5 column 120–140 mm, double column 170–180 mm; heights 55–140 mm.
- `style.dpi` = **300** (minimum for the PNG preview). The SVG is vector and resolution-independent;
  physical size is stored in `width`/`height` attributes in mm plus a pt viewBox.
- `style.formats`: `["svg", "png"]` by default; set `["svg"]` if only vector output is needed (e.g. to
  keep an example package text-only). At least one format is required.
- SVG width/height/size are checked against `style`; PNG pixel dimensions are checked against
  `mm/25.4 × dpi` (within 2 px).

## Typography

- Font family (SVG): `Arial, Helvetica, 'Noto Sans CJK SC', 'PingFang SC', 'Microsoft YaHei', sans-serif`
  — a declared sans-serif stack with CJK fallbacks; no embedded subsetting is needed for SVG.
- Base size `style.font_pt` (default **8 pt**; minimum recommended 7 pt). Tick labels = 0.86×base,
  legend/subtitle = 0.86×base, value labels ≥0.95×0.86×base, heatmap cell text ≥0.95×0.86×base.
  The audit fails any drawn text < 6 pt and warns on base < 7 pt.
- One line weight hierarchy: title bold 1.12×base, axis labels bold base, ticks/annotations regular.
- Line widths: axes 0.6 pt, error bars/whiskers 0.8 pt, grid 0.35 pt, fit line 1.1 pt, bar edges 0.35 pt.
- No rotated text (axis label horizontal at top-left). CJK characters are supported in SVG; the PNG
  fallback rasteriser uses an embedded 5×7 ASCII font and transliterates common symbols (ρ→rho, ±→+/−,
  ²→^2). If a caption/figure must show CJK in the PNG preview, use English axis labels and give the
  Chinese name in the caption/report.

## Colour

- Declared palette only (Okabe-Ito / grey_ordered) plus neutral ink/grid and the diverging heatmap ramp;
  the audit lists colours outside the allowed set as warnings.
- Greyscale: direct value labels on bars; marker shapes + dash patterns for scatter/line series; box
  plots distinguished by x labels/fills; heatmap by printed values. Luminance gaps are reported.

## PNG preview

- Generated in pure Python: display-list → 2× supersampled RGB buffer → box-filter downsample → zlib
  PNG. Deterministic bytes for a given spec/data (no timestamps or random ids in the image).
- ASCII text is drawn with the embedded bitmap font; descenders of g/j/p/q/y are supported.
- The PNG is a preview of the same display list as the SVG (identical geometry/colours), so it cannot
  drift from the vector deliverable.

## What to export where

| file | content |
|---|---|
| `<id>.svg` | vector figure (publication deliverable) |
| `<id>.png` | 300 dpi preview (runtime artefact; binary — **never place binary files inside the Skill package itself**) |
| `<id>_data.csv` | plotted values (x, series, n, value, error bounds / points / bin edges / r matrix) |
| `<id>_caption.md` | standalone caption |
| `<id>_stats.json` | full statistics used to draw (groups/tests/fit/heatmap + prep log) |
| `figure_report.md` | report: questions, cleaning, chart choice, results tables, reproducibility, audit, limits |
| `figure_audit.md` | human-readable audit summary |
| `figure_plan.json` | resolved spec used (no internal objects) |
| `reproduce.sh` | exact command sequence |
| `result.json` | case_id + output_contract fields + artifacts/provenance/uncertainty |

## Package vs runtime artefacts

- **Skill package (`/app/submission` → `outputs/`) must contain text only** (≤50 files, ≤500 KB each,
  ≤2 MB total, no symlinks). Never put PNG/PDF/DOCX/XLSX/ZIP in it; put synthetic PNG previews under
  `work/` if needed and reference only text/SVG in `examples/`.
- Runtime outputs under `/app/output` may be binary (PNG) — the platform retains them independently of
  the JSON validity.

## Pre-export checks (audit)

1. canvas width/height in sensible range; SVG physical width matches; PNG signature and pixel width match.
2. all text ≥ 6 pt, base ≥ 7 pt.
3. all files exist and are non-empty; SVG parses as text and contains no `NaN`.
4. every colour comes from the palette/neutrals (or diverging ramp for heatmap).
5. caption has number/variables/n/definition; figure data CSV row count matches the recomputed stats.
6. contract files (renamed copies) exist for every `output_contract` field.
