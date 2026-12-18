# Examples (synthetic, not official cases)

`synthetic_case/` contains a self-made demo input, not one of the platform's fixed cases:

- `concrete.csv` — 91 rows × 4 columns: cement content, curing age (7/28/90 days), compressive strength
  and a mix-type column with a CJK header (`混合类型`); one outcome value is missing and one exact
  duplicate row is present so the cleaning log has something real to record.
- `case.json` — `case_id = SYN-VIZ-01` and an `output_contract` mapping fields to expected file names.
- `task.md` — the question ("compare compressive strength across curing ages") and caption requirement.

`example_output/` is the actual output of running the documented pipeline on that input (SVG-only run so
that this package stays text-only; a normal run also emits 300 dpi PNG previews):

| file | what to look at |
|---|---|
| `figure.svg`, `correlation.svg` | vector figures (bar with mean ± SD, n, ANOVA/pairwise text; scatter with OLS line and r/R²) |
| `figure_caption.md`, `correlation_caption.md`, `figure_captions.md` | standalone captions (number, variables, n, error definition, tests) |
| `figure_data.csv`, `correlation_data.csv` | exactly the plotted values (group means/error bounds; scatter points) |
| `stats.json` | group summaries, ANOVA, pairwise Holm-adjusted Welch tests, normality screen, OLS |
| `figure_audit.md` | audit result: pass=29, warn=0, fail=0 |
| `figure_report.md` | question, cleaning log, chart rationale, results tables, reproducibility, limits |
| `figure_plan.json`, `reproduce.sh` | resolved spec and exact commands |
| `result.json` | case_id + contract fields + artifacts/provenance/uncertainty |

Reproduce from the package root:

```bash
python3 scripts/discover_case.py --input examples/synthetic_case --work /tmp/viz-example
python3 scripts/profile_data.py --work /tmp/viz-example
# copy examples/example_output/figure_plan.json to /tmp/viz-example/figure_spec.json
python3 scripts/compute_stats.py --work /tmp/viz-example
python3 scripts/render_figure.py --work /tmp/viz-example
python3 scripts/audit_figure.py --work /tmp/viz-example
python3 scripts/assemble_outputs.py --input examples/synthetic_case --work /tmp/viz-example --output /tmp/viz-example-out
```

The two example figures answer: (1) "Does compressive strength differ across curing ages?" —
means 42.8/46.1/51.7 MPa, n = 29/30/30, one-way ANOVA F(2, 86) = 7.70, p < 0.001; (2) "Is cement
content associated with compressive strength?" — Pearson r = 0.71, p < 0.001, OLS R² = 0.50 (n = 89).
No platform score is claimed.
