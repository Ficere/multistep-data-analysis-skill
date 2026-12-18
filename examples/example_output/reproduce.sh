#!/usr/bin/env bash
# Reproduce the figures for case SYN-VIZ-01 with the research-data-visualization skill.
# Deterministic: same inputs + figure_spec.json -> same tables, statistics, SVG/PNG and audit result.
set -euo pipefail
SKILL="${SKILL:-/skills/weekly-skill}"
W="${WORK:-/app/work}"
O="${OUT:-/app/output}"
I="${INPUT:-/input}"
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/profile_data.py" --work "$W"
# The agent writes $W/figure_spec.json from templates/figure_spec.template.json after reading
# task.md, case_facts.md and data_profile.md (copy the spec used for this run into $W first).
python3 "$SKILL/scripts/compute_stats.py" --work "$W"
python3 "$SKILL/scripts/render_figure.py" --work "$W"
python3 "$SKILL/scripts/audit_figure.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
