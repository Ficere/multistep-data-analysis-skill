#!/usr/bin/env python3
"""discover_case -- scan /input, load case.json/task.md, extract data tables
(CSV/TSV/JSON/JSONL/SQLite, plus arrays embedded in case.json) and write
work/discovery.json + work/case_facts.md + work/tables.json.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import caseio
import datalib


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    summary = caseio.discover(args.input, args.work)
    print(f"CASE_ID: {summary['case_id']}")
    print(f"TASK_MD: {'present' if summary['task_md_present'] else 'MISSING'}")
    print(f"OUTPUT_CONTRACT: {summary['output_contract']}")
    print(f"TABLES: {len(summary['tables'])}")
    for t in summary["tables"]:
        print(f"  - {t['id']}: {t['n_rows']} rows x {t['n_columns']} cols :: {', '.join(t['columns'])}")
        if t.get("meta", {}).get("error"):
            print(f"    ERROR: {t['meta']['error']}")
    print("FILES:", ", ".join(summary["input_files"]))
    print("RESULT: OK discovery written to", str(Path(args.work) / "discovery.json"))
    print("NEXT: read /input/task.md and work/case_facts.md, then run profile_data.py")


if __name__ == "__main__":
    main()
