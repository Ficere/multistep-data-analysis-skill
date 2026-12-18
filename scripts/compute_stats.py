#!/usr/bin/env python3
"""compute_stats -- validate work/figure_spec.json, apply the logged data
preparation, compute descriptive summaries + statistical tests + regression/
histogram/correlation results for each figure and write work/stats.json."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import datalib
import figspec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    spec_path = work / "figure_spec.json"
    if not spec_path.exists():
        print("ERROR: work/figure_spec.json not found; write it from templates/figure_spec.template.json first")
        sys.exit(2)
    spec_raw = datalib.read_json(spec_path, None)
    tables = datalib.read_json(work / "tables.json", []) or []
    spec, errors, warnings = figspec.normalize_spec(spec_raw, tables)
    all_issues = []
    if errors:
        for e in errors:
            print("ERROR:", e)
        print("RESULT: FAIL (spec errors)")
        sys.exit(1)

    stats_out = {}
    for i, fig in enumerate(spec["figures"], 1):
        table = fig.get("_table")
        if table is None:
            continue
        available = {c for c in table["columns"]}
        missing_cols = [c for c in figspec.fig_columns(fig) if c not in available]
        if missing_cols:
            errors.append(f"{fig['id']}: columns {missing_cols} not in table {table['id']} (columns: {table['columns']})")
            continue
        rows, prep_summary = figspec.prepare_figure(fig, spec.get("data_rules"))
        stats = figspec.compute_figure(fig, rows, i)
        stats["prep"] = prep_summary
        stats["issues"] = [
            {"level": lvl, "code": code, "message": msg}
            for lvl, code, msg in figspec.requirements_check(fig, stats)
        ]
        stats_out[fig["id"]] = stats
        datalib.write_json(work / f"prep_{fig['id']}.json", prep_summary)
        all_issues.extend(stats["issues"])
        print(f"FIGURE {fig['id']} [{fig['chart']}]: table={table['id']} rows_used={len(rows)}/"
              f"{len(table['rows'])} prep_steps={prep_summary['log_entries']}")
        for g in stats.get("groups", [])[:30]:
            if g.get("n"):
                print(f"  group {g.get('x')}: n={g['n']} mean={g['mean']:.4g} sd={g.get('sd') if g.get('sd') is None else round(g['sd'], 4)}")
        tests = stats.get("tests") or {}
        for key in ("primary", "robust_check"):
            t = tests.get(key)
            if t and t.get("valid"):
                print(f"  {t['test']}: statistic={t.get('statistic')} p={t.get('p_value')}")
        if tests.get("pearson", {}).get("valid"):
            print(f"  pearson r={tests['pearson']['r']:.4f} p={tests['pearson']['p_value']:.4g}")
        if tests.get("spearman", {}).get("valid"):
            print(f"  spearman rho={tests['spearman']['rho']:.4f} p={tests['spearman']['p_value']:.4g}")
        for iss in stats["issues"]:
            print(f"  {iss['level'].upper()}: {iss['code']}: {iss['message']}")

    if errors:
        for e in errors:
            print("ERROR:", e)
        print("RESULT: FAIL (column/spec errors)")
        sys.exit(1)
    datalib.write_json(work / "stats.json", {"figures": stats_out,
                                              "warnings": warnings, "generated_note": "deterministic; re-run to reproduce"})
    fails = [i for i in all_issues if i["level"] == "fail"]
    warns = [i for i in all_issues if i["level"] == "warn"]
    print(f"RESULT: {'FAIL' if fails else 'OK'} figures={len(stats_out)} warnings={len(warns)} fails={len(fails)}")
    print("NEXT: run render_figure.py, then audit_figure.py")
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
