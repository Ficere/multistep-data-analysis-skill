# Analysis validation report

Result: **PASS** — pass=44 warn=1 fail=0

`validate_outputs.py` re-derives every number in `analysis_report.md` from `analysis_results.json`, reconciles cleaning row counts, recomputes group/Pearson/OLS/contingency/frequency statistics from the cleaned CSVs, checks chart labels/annotations and verifies the output contract.

| check | level | message |
|---|---|---|
| output_gate | warn | no result.json under /app/output yet (run assemble_outputs.py, then re-run validate_outputs.py --output /app/output) |
