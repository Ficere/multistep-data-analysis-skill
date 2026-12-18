# Examples (synthetic, not official cases)

`synthetic_case/` is a self-made demo input, not one of the platform's fixed cases:

- `concrete.csv` — 91 rows × 4 columns (cement content, curing age 7/28/90 days, compressive strength,
  a mix-type column with a CJK header `混合类型`); one outcome is missing and one row is an exact duplicate.
- `samples.csv` — 40 rows (id, grp, value) exported from the same synthetic SQLite table used in the
  self-check, so the example stays text-only (no `.sqlite` binary in the package).
- `case.json` — `case_id = SYN-ANALYSIS-01` and an `output_contract` mapping.
- `task.md` — the analysis request.

`example_output/` is the actual output of running the documented pipeline on that input with
`chart_png: false` (SVG-only run so the package stays text-only; a normal run also emits 300 dpi PNG
previews):

| file | what to look at |
|---|---|
| `analysis_report.md` | report: summary bullets, data/rename table, cleaning log, methods + results tables, limitations |
| `analysis_results.json` | machine-readable results for all 8 analyses (group stats/ANOVA, correlations, OLS, chi-square, frequencies, SQL rows, second-dataset Welch t) |
| `cleaning_audit.json`, `cleaning_impact.csv` | transparent cleaning log: 91→89 (derive, 1 duplicate, 1 missing outcome), 40→35 (filter id≥5) |
| `clean_concrete.csv`, `clean_samples.csv` | cleaned rows the statistics were computed from |
| `report_claims.json` | every reported number/table row with its results path + formatter |
| `q1.svg` (histogram), `q2.svg` (mean±SD bars, ANOVA subtitle), `q3.svg`/`q4.svg` (scatter + OLS line + annotations), `q6.svg`, `q8.svg` | auto-generated figures |
| `figure_captions.md`, `report_claims.json` | chart captions and the claim registry behind every reported number (audit = `validation.json`/`analysis_audit.md` are regenerated at run time and omitted here) |
| `analysis_plan.json`, `reproduce.sh` | the exact plan and commands |
| `result.json` | case_id + contract fields + analyses summary + artifacts/provenance/uncertainty |

Key results shown: strength by age 42.8 / 46.09 / 51.71 MPa (n = 29/30/30), one-way ANOVA
F(2, 86) = 7.696, p < 0.001, η² = 0.1518, pairwise Welch + Holm; Pearson r = 0.7075 for cement vs
strength (n = 89); OLS R² = 0.6467, adjusted R² = 0.6385, F = 78.71 (n = 89); chi-square age×mix
χ²(2) = 1.591, p = 0.451; SQL returns mean strength per age; ctl vs trt Welch t(23.05) = −3.495,
p = 0.002. No platform score is claimed.

Reproduce from the package root:

```bash
python3 scripts/discover_case.py --input examples/synthetic_case --work /tmp/analysis-example
python3 scripts/profile_data.py --work /tmp/analysis-example
cp examples/example_output/analysis_plan.json /tmp/analysis-example/analysis_plan.json
python3 scripts/run_pipeline.py --input examples/synthetic_case --work /tmp/analysis-example
python3 scripts/validate_outputs.py --work /tmp/analysis-example
python3 scripts/assemble_outputs.py --input examples/synthetic_case --work /tmp/analysis-example --output /tmp/analysis-example-out
python3 scripts/validate_outputs.py --work /tmp/analysis-example --output /tmp/analysis-example-out
```
