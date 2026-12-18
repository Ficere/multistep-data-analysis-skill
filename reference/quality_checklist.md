# Quality checklist (before delivery)

## A. Inputs and plan

- [ ] Read `/input/task.md`, `work/case_facts.md`, `work/data_profile.md`; fields, units, groups taken
  from the materials (no invented meanings/units).
- [ ] `datasets[].table` exists in discovery; `rename` sources exist; `analyses[].data` refers to a
  declared dataset id.
- [ ] Every task question maps to an analysis (comparison / correlation / regression / contingency /
  frequency / SQL / descriptive); no analysis invented beyond the task without a reason.
- [ ] `report.summary` states the question; `report.limitations` lists any caveat the task implies.

## B. Cleaning and data integrity

- [ ] Missing values: explicit rule (drop/mean/median/group_median/constant/flag) or `keep` default;
  impact count recorded; outcome/group never imputed.
- [ ] Duplicates: explicit `drop_exact`/`drop_by_keys` + keep; or left in with a note.
- [ ] Outliers: flagged (default) or rule + action (remove/winsorize) stated and reported.
- [ ] Filters/derives: recorded; derive failures counted; no row dropped outside the log.
- [ ] Row reconciliation per dataset: rows_in − removed = rows_out = cleaned CSV row count; every step
  `before - removed = after`; `cleaning_impact.csv` row count equals total steps.
- [ ] `cleaning_audit.json` matches `analysis_results.json.cleaning`.
- [ ] Listwise/pairwise exclusions are visible per analysis (`n_used`, `n_total`, `n_excluded`).

## C. Statistics

- [ ] Test chosen by data structure (see statistics_guide.md); 2 groups → Welch t; >2 → ANOVA with
  skew/kurtosis screen and Kruskal-Wallis robustness check if screen fails; pairwise + Holm.
- [ ] Assumption screening numbers reported (skewness, excess kurtosis, variance ratio, VIF, residual
  max); failures listed in limitations.
- [ ] Effect sizes + CIs present (Cohen's d, η², rank-biserial, Cramér's V, R²/adj R², coefficient CIs).
- [ ] Chi-square: expected-small warning surfaced; 2×2 adds Fisher exact.
- [ ] Regression: coefficients table (estimate, SE, t, p, 95% CI), R², adj R², F, residual diagnostics.
- [ ] No causal language; no "marginally significant"; no "no difference" from p > α.
- [ ] Multiple comparisons: method stated when pairwise tests are reported.
- [ ] Correlation: Pearson and Spearman both reported with n per pair; pairwise-complete note.

## D. Report, claims, charts

- [ ] `analysis_report.md` has all sections (Summary, Data, Cleaning, Methods, Figures, Reproducibility,
  Limitations, Outputs); no `{{...}}`/TODO.
- [ ] Every claim in `report_claims.json` resolves, re-derives to the same text and appears in the
  report; no hand edits after generation.
- [ ] Every analysis appears in the summary and methods/result sections with its key numbers.
- [ ] Charts exist for the expected analyses; labels show variable names; n and test p in the bar
  subtitle; scatter annotations match results; captions non-empty.
- [ ] Chart PNGs are 300 dpi (90 mm wide) when `chart_png` is true; SVG is well formed.

## E. Validation and output contract

- [ ] `validate_outputs.py --work $W` → `RESULT: PASS` (fail = 0).
- [ ] `assemble_outputs.py` → `STATUS: ok`; `RESULT: PASS`.
- [ ] `validate_outputs.py --work $W --output $O` → `RESULT: PASS`.
- [ ] `result.json` contains `case_id`, every `output_contract` field with an existing non-empty
  relative filename, `status`, `analyses`, `datasets`, `cleaning`, `charts`, `artifacts`,
  `sources`, `quality`, `uncertainty`, `limitations`, `change_log`.
- [ ] If a contract field is unmapped: add `output_contract_map` and re-run assemble (do not leave
  `contract_missing` non-empty).
- [ ] Failed analyses are listed honestly and status is `partial`; no fabricated success.

## F. Honesty and scope

- [ ] Synthetic/observational data not presented as experimental/causal; limitations cover missingness,
  exclusions, small groups, assumption failures, unmodelled clustering/repeated measures.
- [ ] No fabricated data, units, citations or benchmark scores.
- [ ] Skill package itself is text only (no PNG/PDF/DOCX/XLSX/ZIP); runtime PNGs stay in `/app/output`
  (or work dirs) and are described as previews.
- [ ] Out-of-scope requests (causal inference, mixed models, survival analysis, imputation of outcomes)
  are declined in the report with a rationale, not simulated.
