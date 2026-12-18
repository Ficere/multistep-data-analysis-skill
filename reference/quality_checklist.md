# Quality checklist (before delivery)

Each line corresponds to an audit or assemble check; tick all before finishing.

## A. Inputs and data handling

- [ ] Read `/input/task.md`, `work/case_facts.md`, `work/data_profile.md`; question, variables, groups,
  units taken from the materials (no invented units).
- [ ] `table`, `x.column`, `y.column`, `group.column` match the discovered column names exactly.
- [ ] Missing values: rule explicit in `data_rules` or default drop-rows; count recorded.
- [ ] Duplicates: `drop_exact` default logged, or `duplicates: []` with a reason in `notes`.
- [ ] Outliers: flagged (default) or rule+action stated; no silent removal.
- [ ] Row reconciliation: rows_in − removed = rows_out in every prep log.
- [ ] `case_id` matches case.json (or discovery fallback); `output_contract` read.

## B. Chart choice and statistics

- [ ] Chart matches intent & data structure (see chart_selection.md); rejected alternative can be named.
- [ ] Bars start at 0; log axes labelled and explained; no dual axis; no pie for comparison.
- [ ] Aggregation (mean/median) and error type chosen and stated; error bar unnamed → FAIL.
- [ ] Group n shown and stated; unbalanced/small n noted.
- [ ] Test chosen (auto or explicit), p/statistic/df/effect size in `stats.json`; normality screen
  failure flagged and robustness check added when applicable; multiple comparisons adjusted.
- [ ] Correlation/regression: Pearson + Spearman + OLS R² present; no causal language.
- [ ] Stats recomputed from raw rows by `compute_stats.py` (no hand-edited `stats.json`).

## C. Figure elements (audit)

- [ ] `data_reproducible`: stats equal a fresh recomputation.
- [ ] `drawn_values`: bar labels/point count/histogram total/heatmap cells match recomputation.
- [ ] `xlabel` / `ylabel` contain variable + unit (unit optional only if absent in source, noted).
- [ ] `legend` present whenever >1 series; `sample_size` n shown for bar/grouped_bar/box.
- [ ] `stat_annotation`: test p appears on the figure or in the caption.
- [ ] `fit_annotation` for scatter with fit.
- [ ] `colorbar` for heatmap (−1..1, r label).
- [ ] `font_size` ≥ 6 pt drawn (base ≥ 7 pt); `canvas_size` plausible mm; `export_format` & `png_dpi` ≥ 300.
- [ ] `svg_valid` (starts with XML/SVG, no NaN), `png_valid` (signature, size), `file_missing` none.
- [ ] `palette` / `greyscale`: only declared colours; second encoding for close-luminance series.

## D. Caption, report, contract

- [ ] `caption_complete`: number, variables, n, encoding/error definition, method, no placeholder.
- [ ] Figure data CSV has the expected row count.
- [ ] `figure_report.md` contains question, cleaning log, chart rationale, results table, audit outcome,
  uncertainty/limitations.
- [ ] `result.json`: `case_id`, every `output_contract` field (non-null relative filename), `status`,
  `figures`, `artifacts`, `sources`, `quality`, `uncertainty`, `limitations`, `change_log`.
- [ ] Contract files exist under `/app/output` (renamed copies when the contract expects a different name).
- [ ] `audit_figure.py` printed `RESULT: PASS`; `assemble_outputs.py` printed `RESULT: PASS` (status ok).

## E. Honesty

- [ ] No fabricated data/units/citations; limitations list missing units, excluded rows, small groups,
  distribution-screen failures, out-of-scope analyses.
- [ ] Observational data not described as causal; partial outputs labelled `partial` with limits.
- [ ] Skill package itself contains text only (no PNG/PDF/DOCX/XLSX/ZIP); runtime PNGs stay in `/app/output`.
