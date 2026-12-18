#!/usr/bin/env python3
"""profile_data -- column types, missingness, duplicates, ranges and chart
suggestions for every table discovered by discover_case.py."""

from __future__ import annotations

import argparse
from pathlib import Path

import datalib


def profile_markdown(profiles, suggestions):
    lines = ["# Data profile", ""]
    for prof, sug in zip(profiles, suggestions):
        lines.append(f"## `{prof['id']}`  ({prof['n_rows']} rows x {prof['n_columns']} columns)")
        lines.append("")
        lines.append(f"- source: `{prof['source']}`")
        lines.append(f"- complete rows: {prof['complete_rows']} / {prof['n_rows']}")
        if prof.get("exact_duplicate_rows") is not None:
            lines.append(f"- exact duplicate rows: {prof['exact_duplicate_rows']}")
        lines.append("")
        lines.append("| column | type | n | missing | unique | summary |")
        lines.append("|---|---|---:|---:|---:|---|")
        for c in prof["columns"]:
            if c["type"] == "continuous" and "mean" in c:
                summ = f"min {c['min']:.4g}, median {c['median']:.4g}, mean {c['mean']:.4g}, max {c['max']:.4g}, sd {c['sd']:.4g}"
            elif c.get("top_values"):
                summ = "levels: " + ", ".join(f"{t['value']} ({t['count']})" for t in c["top_values"][:5])
            else:
                summ = ""
            lines.append(f"| `{c['name']}` | {c['type']} | {c['n']} | {c['n_missing']} | {c['n_unique']} | {summ} |")
        lines.append("")
        if sug:
            lines.append("Suggested figures (data-driven; confirm against the task question):")
            lines.append("")
            for s in sug:
                lines.append(f"- **{s['chart']}** -- {s['why']}")
                if s.get("forbid"):
                    lines.append(f"  - avoid: {s['forbid']}")
            lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    tables = datalib.read_json(work / "tables.json", []) or []
    profiles, suggestions = [], []
    for t in tables:
        prof = datalib.profile_table(t)
        profiles.append(prof)
        suggestions.append(datalib.suggest_chart(prof))
    datalib.write_json(work / "data_profile.json", {"tables": profiles})
    datalib.write_json(work / "suggested_charts.json", suggestions)
    md = profile_markdown(profiles, suggestions)
    (work / "data_profile.md").write_text(md + "\n", encoding="utf-8")
    for prof, sug in zip(profiles, suggestions):
        print(f"TABLE {prof['id']}: {prof['n_rows']} rows x {prof['n_columns']} cols, complete={prof['complete_rows']}, "
              f"exact_dups={prof.get('exact_duplicate_rows')}")
        for c in prof["columns"]:
            print(f"  - {c['name']}: {c['type']} n={c['n']} missing={c['n_missing']} unique={c['n_unique']}")
    print("RESULT: OK data_profile.md / data_profile.json / suggested_charts.json written")
    print("NEXT: read /input/task.md and work/data_profile.md, then write work/figure_spec.json")


if __name__ == "__main__":
    main()
