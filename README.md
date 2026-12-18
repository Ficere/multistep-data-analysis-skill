# multistep-data-analysis-skill

Agent Skill that turns raw scientific tables into a **traceable, re-computable multi-step analysis
report**: declared datasets & field alignment → logged cleaning → descriptive / group-comparison /
correlation / regression / contingency / frequency / SQL analyses → auto charts → report whose every
number is registered as a claim → independent validator that recomputes statistics from the cleaned
CSV rows → output-contract assembly.

- Entry point: [`SKILL.md`](SKILL.md) (YAML frontmatter `name`/`description`, rules, workflow, failure table).
- Self-check (synthetic case, stdlib only): `python3 scripts/selfcheck.py --work /tmp/analysis-selfcheck`
  → `RESULT: PASS (54/54 checks)`.
- Example: [`examples/synthetic_case`](examples/synthetic_case) → [`examples/example_output`](examples/example_output).
- Only Python 3 standard library is required; outputs are deterministic (identical bytes on re-run).

## What it guarantees

- Cleaning is explicit and reconciled: every step records rows before/after, removed rows and examples;
  `rows_in − removed = rows_out = cleaned CSV row count`; missing rows are kept by default (never
  silently dropped); each analysis reports `n_used`, `n_total`, excluded rows.
- Tests follow data structure and assumptions: Welch t (2 groups), one-way ANOVA with skew/kurtosis
  screen + Kruskal-Wallis robustness check (screen fails) + pairwise Welch with Holm (>2 groups),
  Pearson + Spearman, OLS with coefficient CIs/R²/adj R²/F/VIF/residual diagnostics, chi-square with
  expected-cell warning + Fisher for 2×2, counts/proportions, read-only SQL.
- Every number in `analysis_report.md` is registered in `report_claims.json` with a path into
  `analysis_results.json`; `validate_outputs.py` re-derives every claim, recomputes means/SD/n, Pearson r,
  OLS coefficients/R², contingency and frequency tables from `cleaned/*.csv`, and rejects tampered
  reports, results, cleaning logs or charts.
- Failed analyses (e.g. broken SQL) are recorded honestly (`status=partial`), not hidden.
- `result.json` carries `case_id`, every `output_contract` field, key analysis results, artifacts with
  sha256, sources, uncertainty, limitations and change log.

## License

MIT (see `LICENSE`).
