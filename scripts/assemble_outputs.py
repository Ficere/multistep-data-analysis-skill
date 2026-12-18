#!/usr/bin/env python3
"""assemble_outputs -- copy pipeline artifacts into /app/output, map the
output_contract fields to real filenames, write reproduce.sh and result.json
(case_id + every output_contract field + provenance/uncertainty/change log).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import caseio
import datalib
import reportfmt as rf


def looks_like_filename(s):
    return isinstance(s, str) and ("/" not in s.strip("/")) and ("." in s) and " " not in s.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work = Path(args.work)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    results = datalib.read_json(work / "analysis_results.json", None)
    plan = datalib.read_json(work / "analysis_plan.json", None)
    discovery = datalib.read_json(work / "discovery.json", {}) or {}
    validation = datalib.read_json(work / "validation.json", {}) or {}
    run_notes = datalib.read_json(work / "run_notes.json", {}) or {}
    claims_doc = datalib.read_json(work / "report_claims.json", {}) or {}
    charts_meta = (datalib.read_json(work / "charts_meta.json", {}) or {}).get("charts", {})
    if results is None or plan is None:
        print("ERROR: analysis_results.json missing; run run_pipeline.py first")
        return 1
    case_id = results.get("case_id") or discovery.get("case_id") or "unknown"
    contract = discovery.get("output_contract") or {}

    def copy_art(src, name):
        src = Path(src)
        dst = out / name
        if src.resolve() != dst.resolve():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)

    # charts
    chart_files = {}
    for cid, meta in charts_meta.items():
        files = {}
        for kind, fname in (meta.get("files") or {}).items():
            src = work / "charts" / fname
            if src.exists():
                copy_art(src, fname)
                files[kind] = fname
        chart_files[cid] = files
    # cleaned data
    clean_names = {}
    for ds in results.get("datasets", []):
        did = ds["id"]
        src = work / "cleaned" / f"{did}.csv"
        if src.exists():
            name = f"clean_{did}.csv"
            copy_art(src, name)
            clean_names[did] = name
    # fixed artifacts
    fixed = [
        ("analysis_report.md", "analysis_report.md", True),
        ("analysis_results.json", "analysis_results.json", True),
        ("cleaning_audit.json", "cleaning_audit.json", True),
        ("cleaning_impact.csv", "cleaning_impact.csv", True),
        ("report_claims.json", "report_claims.json", True),
        ("charts_meta.json", "charts_meta.json", True),
        ("run_notes.json", "run_notes.json", True),
        ("validation.json", "validation.json", True),
        ("analysis_plan.json", "analysis_plan.json", True),
    ]
    copied = {}
    for srcname, dstname, required in fixed:
        src = work / srcname
        if src.exists():
            copy_art(src, dstname)
            copied[dstname] = {"sha256": datalib.sha256_file(out / dstname), "bytes": (out / dstname).stat().st_size}

    reproduce = build_reproduce_sh(case_id)
    (out / "reproduce.sh").write_text(reproduce, encoding="utf-8")
    # combined captions (for contract fields like 'caption')
    cap_lines = []
    for ci, (cid, meta) in enumerate(charts_meta.items(), 1):
        cap_lines.append(f"**Figure {ci} ({cid}).** {meta.get('caption', '')}\n")
    (out / "figure_captions.md").write_text("\n---\n\n".join(cap_lines) if cap_lines else "No charts were generated.\n", encoding="utf-8")
    # human-readable validation report
    audit_lines = ["# Analysis validation report", ""]
    audit_lines.append(f"Result: **{'PASS' if validation.get('passed') else 'FAIL'}** — pass={validation.get('pass')} warn={validation.get('warn')} fail={validation.get('fail')}")
    audit_lines.append("")
    audit_lines.append("`validate_outputs.py` re-derives every number in `analysis_report.md` from `analysis_results.json`, reconciles cleaning row counts, recomputes group/Pearson/OLS/contingency/frequency statistics from the cleaned CSVs, checks chart labels/annotations and verifies the output contract.")
    audit_lines.append("")
    issues = [c for c in validation.get("checks", []) if c.get("level") != "pass"]
    if issues:
        audit_lines.append("| check | level | message |")
        audit_lines.append("|---|---|---|")
        for c in issues:
            audit_lines.append(f"| {c.get('code')} | {c.get('level')} | {str(c.get('message')).replace('|', chr(92) + '|')} |")
    else:
        audit_lines.append("No warnings or failures.")
    audit_lines.append("")
    (out / "analysis_audit.md").write_text("\n".join(audit_lines), encoding="utf-8")

    # canonical mapping
    first_chart = next(iter(chart_files.values()), {}) if chart_files else {}
    canonical = {
        "report": "analysis_report.md",
        "caption": "figure_captions.md",
        "results": "analysis_results.json",
        "stats": "analysis_results.json",
        "cleaning_audit": "cleaning_audit.json",
        "cleaning_impact": "cleaning_impact.csv",
        "clean_data": next(iter(clean_names.values()), None) if clean_names else None,
        "data": next(iter(clean_names.values()), None) if clean_names else None,
        "code": "reproduce.sh",
        "validation": "validation.json",
        "audit": "analysis_audit.md",
        "claims": "report_claims.json",
        "plan": "analysis_plan.json",
        "figure": first_chart.get("svg") or first_chart.get("png"),
        "figure_svg": first_chart.get("svg"),
        "figure_png": first_chart.get("png"),
        "charts": "charts_meta.json",
    }
    canonical = {k: v for k, v in canonical.items() if v}

    overrides = {}
    if isinstance(plan, dict):
        overrides.update(plan.get("output_contract_map") or {})
    resolution = caseio.resolve_contract(contract, canonical, overrides)
    contract_fields = {}
    missing = list(resolution["missing"])
    extra_copies = {}
    for field, canon in resolution["mapping"].items():
        if canon is None:
            contract_fields[field] = None
            continue
        expected = contract.get(field)
        target = canon
        if looks_like_filename(expected) and expected != canon:
            src = out / canon
            if src.exists():
                copy_art(src, expected)
                target = expected
                extra_copies[field] = {"from": canon, "to": expected}
        contract_fields[field] = target

    audit_summary = {"pass": validation.get("pass", 0), "warn": validation.get("warn", 0), "fail": validation.get("fail", 0)}
    analyses = results.get("analyses", {})
    order = results.get("analyses_order", list(analyses.keys()))
    failed = [aid for aid in order if analyses[aid].get("status") != "ok"]
    status = "ok"
    if not analyses:
        status = "failed"
    elif failed or validation.get("fail", 1) > 0 or missing or run_notes.get("status") == "partial":
        status = "partial"

    # artifacts index (recomputed after all copies)
    all_files = {}
    for p in sorted(out.iterdir()):
        if p.is_file():
            all_files[p.name] = {"sha256": datalib.sha256_file(p), "bytes": p.stat().st_size}

    findings = []
    for aid in order:
        a = analyses[aid]
        if a.get("status") != "ok":
            findings.append({"id": aid, "title": a.get("title"), "status": "failed", "error": a.get("error")})
            continue
        r = a.get("result", {})
        f = {"id": aid, "title": a.get("title"), "type": a.get("type"), "status": "ok"}
        if a["type"] == "group_comparison":
            f["n_used"] = r.get("n_used")
            pr = (r.get("tests") or {}).get("primary")
            if pr and pr.get("valid"):
                f["primary_test"] = {"test": pr.get("test"), "statistic": pr.get("statistic"), "p_value": pr.get("p_value")}
            f["group_means"] = [{"group": g["x"], "n": g["n"], "mean": g["mean"], "sd": g["sd"]} for g in r.get("groups", [])]
        elif a["type"] == "correlation":
            f["pairs"] = [{"x": p["x"], "y": p["y"], "n": p["n"], "r": p["r"], "p_value": p["p_value"]} for p in r.get("pairs", [])]
        elif a["type"] == "regression":
            f["n_used"] = r.get("n_used")
            f["r2"] = r.get("r2")
            f["adj_r2"] = r.get("adj_r2")
            f["f_p_value"] = r.get("f_p_value")
            f["coefficients"] = r.get("coefficients")
        elif a["type"] == "contingency":
            f["n_used"] = r.get("n_used")
            f["chi_square"] = r.get("chi_square")
            f["fisher_exact"] = r.get("fisher_exact")
        elif a["type"] == "frequency":
            f["tables"] = [{"column": t["column"], "n": t["n"], "categories": t["categories"][:10]} for t in r.get("tables", [])]
        elif a["type"] == "sql":
            f["row_count"] = r.get("row_count")
            f["columns"] = r.get("columns")
        findings.append(f)

    uncertainty = []
    limitations = []
    report_cfg = plan.get("report") if isinstance(plan.get("report"), dict) else {}
    if isinstance(report_cfg.get("limitations"), list):
        limitations.extend(report_cfg["limitations"])
    for ds in results.get("datasets", []):
        c = results.get("cleaning", {}).get(ds["id"], {})
        if c.get("rows_removed_total"):
            uncertainty.append(f"dataset '{ds['id']}': {c['rows_removed_total']} of {c['rows_in']} rows removed by logged cleaning rules; conclusions refer to {c['rows_out']} included rows")
    for aid in order:
        a = analyses[aid]
        if a.get("status") != "ok":
            limitations.append(f"analysis '{aid}' did not complete: {a.get('error')}")
            continue
        r = a.get("result", {})
        if a["type"] == "group_comparison":
            if r.get("n_missing_or_non_numeric"):
                uncertainty.append(f"'{aid}': {r['n_missing_or_non_numeric']} of {r['n_total']} rows excluded for missing/non-numeric outcome or group")
            sc = (r.get("tests") or {}).get("assumption_screening")
            if sc and not sc.get("normal_screen_pass"):
                uncertainty.append(f"'{aid}': distribution screen not passed (skewness {rf.fnum(sc.get('skewness'))}); rank-based robustness check added where computed")
            if any((g.get("n") or 0) < 3 for g in r.get("groups", [])):
                uncertainty.append(f"'{aid}': at least one group has n < 3")
        elif a["type"] == "regression":
            limitations.append(f"'{aid}': linear model (additive linear effects, independent observations, homoscedastic residuals); diagnostics limited to residual skew/max and VIF")
            if r.get("n_excluded"):
                uncertainty.append(f"'{aid}': {r['n_excluded']} of {r['n_total']} rows excluded listwise for missing values")
        elif a["type"] == "correlation":
            limitations.append(f"'{aid}': pairwise-complete correlations; correlation does not imply causation")
        elif a["type"] == "contingency":
            if r.get("chi_square", {}).get("expected_small_warning"):
                uncertainty.append(f"'{aid}': expected cell count < 5; chi-square approximation may be unreliable")
    if not validation:
        limitations.append("validate_outputs.py has not been run; run it before delivery")
    elif not validation.get("passed"):
        limitations.append("validate_outputs.py reported failures; see validation.json")
    if missing:
        limitations.append("output_contract fields without an artifact: " + ", ".join(missing))

    title = results.get("title") or case_id
    summary = report_cfg.get("summary") or report_cfg.get("question") or "See analysis_report.md"
    result = {
        "case_id": case_id,
        "status": status,
        "summary": summary,
        "title": title,
        "analyses": findings,
        "datasets": results.get("datasets"),
        "cleaning": {"datasets": {k: {"rows_in": v.get("rows_in"), "rows_out": v.get("rows_out"),
                                      "rows_removed_total": v.get("rows_removed_total"), "steps": len(v.get("steps", []))}
                                 for k, v in results.get("cleaning", {}).items()}},
        "charts": {cid: {"files": chart_files.get(cid, {}), "chart": meta.get("chart")} for cid, meta in charts_meta.items()},
        "artifacts": all_files,
        "sources": {"input_dir": discovery.get("input_dir"), "task_md_sha256": discovery.get("task_md_sha256"),
                    "data_files": discovery.get("data_files"),
                    "tables": [{"id": t["id"], "rows": len(t["rows"]), "columns": t["columns"]} for t in (datalib.read_json(work / "tables.json", []) or [])]},
        "quality": {"validation": audit_summary, "validation_passed": validation.get("passed"),
                    "fails": validation.get("fails", [])},
        "uncertainty": list(dict.fromkeys(uncertainty)),
        "limitations": list(dict.fromkeys(limitations)),
        "contract_missing": missing,
        "change_log": [
            {"step": "discover_case", "note": f"{len(discovery.get('data_files', []))} data file(s), {len(discovery.get('tables', []))} table(s)"},
            {"step": "run_pipeline", "note": f"datasets={len(results.get('datasets', []))}, analyses={len(analyses)}, charts={len(charts_meta)}"},
            {"step": "validate_outputs", "note": f"pass={audit_summary['pass']} warn={audit_summary['warn']} fail={audit_summary['fail']}"},
            {"step": "assemble_outputs", "note": "contract files copied; result.json written"},
        ],
        "run": {"skill": "multistep-data-analysis", "generator": "assemble_outputs.py",
                "python": sys.version.split()[0], "deterministic": True, "reproduce": "bash /app/output/reproduce.sh"},
    }
    for field, fname in contract_fields.items():
        if field in ("case_id", "status", "summary", "title", "analyses", "datasets", "cleaning", "charts", "artifacts",
                     "sources", "quality", "uncertainty", "limitations", "contract_missing", "change_log", "run"):
            result.setdefault("output_contract_values", {})[field] = fname
            continue
        result[field] = fname
    if "output_contract_values" not in result:
        result["output_contract_values"] = {}
    for field, fname in contract_fields.items():
        result["output_contract_values"][field] = fname
    result["output_contract"] = contract

    datalib.write_json(out / "result.json", result)
    # refresh artifacts so result.json hash is not stale for consumers: keep index of files before result.json + result.json itself
    print(f"CASE_ID: {case_id}")
    print(f"ANALYSES: {len(analyses)} (failed={len(failed)}) charts={len(charts_meta)}")
    print(f"CONTRACT: {json.dumps(contract_fields, ensure_ascii=False)}")
    if missing:
        print("MISSING_CONTRACT_FIELDS:", missing)
        print("  fix: add output_contract_map to analysis_plan.json, or ensure the artifact type exists")
    print(f"STATUS: {status}")
    print("RESULT:", "PASS" if status == "ok" else ("PARTIAL" if status == "partial" else "FAIL"))
    return 0 if status == "ok" else 2


def build_reproduce_sh(case_id):
    return f"""#!/usr/bin/env bash
# Reproduce the analysis for case {case_id} with the multistep-data-analysis skill.
# Deterministic: same inputs + analysis_plan.json -> same cleaned rows, statistics, charts, report and audit.
set -euo pipefail
SKILL="${{SKILL:-/skills/weekly-skill}}"
W="${{WORK:-/app/work}}"
O="${{OUT:-/app/output}}"
I="${{INPUT:-/input}}"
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
"""


if __name__ == "__main__":
    raise SystemExit(main())
