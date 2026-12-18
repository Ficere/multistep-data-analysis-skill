# Report structure and number back-filling

`run_pipeline.py` writes `analysis_report.md` from a fixed template with these sections:

1. **Header** — case id, question/objective (`report.summary`), counts of analyses/datasets/charts.
2. **1. Summary of findings** — one bullet per analysis with its key numbers (group means and n;
   primary test statistic/p; correlation r/rho/p/n; R²/F/p; chi-square; frequency top categories;
   SQL row count). Failed analyses appear as "not completed — <error>".
3. **2. Data and field alignment** — dataset table (id, source table, rows in/out/removed, columns),
   rename mapping, SQL-derived datasets, source file sha256 table in section 6.
4. **3. Cleaning and audit** — per dataset: rows in → out, removed; step table
   (`| rule | detail | before | after | removed |`). Every step comes from `cleaning_audit.json`.
5. **4. Methods and results** — per analysis: methods paragraph (what was computed and why), results
   tables (group table, correlation table, coefficient table, contingency table with row totals,
   frequency table, SQL rows), test lines, assumption screening, pairwise comparisons.
6. **5. Figures** — chart files + captions (generated from the chart spec/results).
7. **6. Reproducibility** — commands (`reproduce.sh`), input sha256 table, explanation of the
   claim registry.
8. **7. Limitations and uncertainty** — auto-detected (excluded rows, small groups, failed screening,
   variance ratio, listwise exclusion, VIF, residuals, small expected cells, SQL truncation, failed
   analyses) + `report.limitations`.
9. **8. Outputs** — list of artifacts and `result.json` fields.

## Number back-filling (claims)

Every number or table row placed in the report goes through `ClaimBook` in `run_pipeline.py`:

```json
{"id": "c7", "text": "| 28 | 30 | 46.09 | 8.811 | 45.2 | 40.05 | 52.3 | 31.4 | 65.1 |",
 "source": "analyses.q2.result.groups[1]", "format": "group_row"}
```

`report_claims.json` stores all claims. `validate_outputs.py` does three things for each claim:
1. resolves `source` in `analysis_results.json` (dotted path, `[i]` for lists);
2. re-formats the value with the same formatter (`reportfmt.FORMATTERS[format]`);
3. requires the re-derived string to equal the claim text **and** to appear in the report.

Consequences:
- editing a number in `analysis_report.md` breaks the claim → validation FAILS;
- editing `analysis_results.json` breaks either the claim text or the recomputation from cleaned CSVs
  → validation FAILS;
- the only supported way to change a number is to change the plan (data/cleaning/analysis) and re-run
  the pipeline, which regenerates results, claims, report and charts together.

Formats: `str`, `int`, `num` (4 significant digits), `f2`, `p` (`p < 0.001` / `p = 0.123`), `pct`
(55.6%), `group_row`, `coef_row`, `freq_row`, `corr_row`, `test_summary`, `group_means_text`,
`corr_sentence`, `r2_text`, `chi_text`, `freq_top`, `pairwise_sentence`, `fisher_text`,
`dataset_row`, `clean_step_row`.

## Customising the prose

- Put the question/objective in `report.summary` (one or two sentences) and extra caveats in
  `report.limitations` (list). Both appear in the report and in `result.json` (`summary`,
  `limitations`).
- Do not hand-edit `analysis_report.md` after generation. If a structural change is required, edit
  the plan (`report`, analyses) and re-run.
