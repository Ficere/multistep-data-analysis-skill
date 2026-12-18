#!/usr/bin/env bash
# Reproduce the analysis for case SYN-ANALYSIS-01 with the multistep-data-analysis skill.
# Deterministic: same inputs + analysis_plan.json -> same cleaned rows, statistics, charts, report and audit.
set -euo pipefail
SKILL="${SKILL:-/skills/weekly-skill}"
W="${WORK:-/app/work}"
O="${OUT:-/app/output}"
I="${INPUT:-/input}"
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/profile_data.py" --work "$W"
# The agent writes $W/analysis_plan.json from templates/analysis_plan.template.json after reading
# task.md, case_facts.md and data_profile.md (keep a copy of the plan used for this run in $W).
python3 "$SKILL/scripts/run_pipeline.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_outputs.py" --work "$W" --output "$O"
