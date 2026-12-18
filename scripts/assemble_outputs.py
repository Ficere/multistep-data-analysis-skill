#!/usr/bin/env python3
"""assemble_outputs -- copy rendered figures/data/captions into /app/output,
generate figure_report.md, figure_audit.md, reproduce.sh, figure_plan.json and
result.json (case_id + every output_contract field + provenance/uncertainty),
and verify the submission contract.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import caseio
import datalib
import figspec
import statslib as st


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
    render_dir = work / "render"
    out.mkdir(parents=True, exist_ok=True)

    discovery = datalib.read_json(work / "discovery.json", {}) or {}
    spec_raw = datalib.read_json(work / "figure_spec.json", None)
    tables = datalib.read_json(work / "tables.json", []) or []
    stats_all = (datalib.read_json(work / "stats.json", {}) or {}).get("figures", {})
    render_meta = (datalib.read_json(work / "render_meta.json", {}) or {}).get("figures", {})
    audit = datalib.read_json(work / "audit.json", {}) or {}
    if spec_raw is None:
        print("ERROR: work/figure_spec.json missing; nothing to assemble")
        return 1
    spec, errors, warnings = figspec.normalize_spec(spec_raw, tables)
    case_id = spec.get("case_id") or discovery.get("case_id") or "unknown"
    contract = discovery.get("output_contract") or {}

    copied = {}
    figure_entries = []
    contract_warnings = []

    def copy_artifact(src, dst_name):
        src = Path(src)
        dst = out / dst_name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied[dst_name] = {"sha256": datalib.sha256_file(dst), "bytes": dst.stat().st_size}

    # copy figure artifacts
    for idx, fig in enumerate(spec["figures"], 1):
        fid = fig["id"]
        rmeta = render_meta.get(fid)
        if not rmeta:
            continue
        for kind, fname in (rmeta.get("files") or {}).items():
            src = render_dir / fname
            if src.exists():
                copy_artifact(src, fname)
        entry = {"id": fid, "question": fig.get("question"), "chart": fig["chart"], "intent": fig.get("intent"),
                 "files": rmeta.get("files", {}), "caption": (rmeta.get("caption") or "").strip(),
                 "rows_used": (stats_all.get(fid) or {}).get("rows_used"),
                 "key_results": key_results(fig, stats_all.get(fid) or {})}
        figure_entries.append(entry)

    single = len(spec["figures"]) == 1
    first_meta = render_meta.get(spec["figures"][0]["id"], {}) if spec["figures"] else {}
    first_stats = stats_all.get(spec["figures"][0]["id"], {}) if spec["figures"] else {}

    # canonical artifacts
    canonical = {}
    if single and first_meta:
        f = first_meta["files"]
        canonical["figure_svg"] = f.get("svg")
        canonical["figure_png"] = f.get("png")
        canonical["figure"] = f.get("svg") or f.get("png")
        canonical["caption"] = f.get("caption")
        canonical["clean_data"] = f.get("data")
        canonical["data"] = f.get("data")
        canonical["stats"] = f.get("stats")
    else:
        # combined captions file
        caps = []
        for idx, fe in enumerate(figure_entries, 1):
            caps.append(fe["caption"] + "\n")
        (out / "figure_captions.md").write_text("\n---\n\n".join(caps), encoding="utf-8")
        copied["figure_captions.md"] = {"sha256": datalib.sha256_file(out / "figure_captions.md"), "bytes": (out / "figure_captions.md").stat().st_size}
        canonical["caption"] = "figure_captions.md"
        if figure_entries:
            canonical["figure_svg"] = figure_entries[0]["files"].get("svg")
            canonical["figure_png"] = figure_entries[0]["files"].get("png")
            canonical["figure"] = figure_entries[0]["files"].get("svg") or figure_entries[0]["files"].get("png")
            canonical["clean_data"] = figure_entries[0]["files"].get("data")
            canonical["data"] = figure_entries[0]["files"].get("data")
            canonical["stats"] = figure_entries[0]["files"].get("stats")

    # plan / reproduce / audit report / report
    clean_spec = {"case_id": case_id, "figures": [], "data_rules": spec.get("data_rules") or {},
                  "notes": spec.get("notes") or []}
    for fig in spec["figures"]:
        clean_spec["figures"].append({k: v for k, v in fig.items() if not k.startswith("_")})
    datalib.write_json(out / "figure_plan.json", clean_spec)
    copied["figure_plan.json"] = {"sha256": datalib.sha256_file(out / "figure_plan.json"), "bytes": (out / "figure_plan.json").stat().st_size}
    canonical["plan"] = "figure_plan.json"

    reproduce = build_reproduce_sh(case_id)
    (out / "reproduce.sh").write_text(reproduce, encoding="utf-8")
    copied["reproduce.sh"] = {"sha256": datalib.sha256_file(out / "reproduce.sh"), "bytes": (out / "reproduce.sh").stat().st_size}
    canonical["code"] = "reproduce.sh"

    audit_md = audit_markdown(audit)
    (out / "figure_audit.md").write_text(audit_md, encoding="utf-8")
    copied["figure_audit.md"] = {"sha256": datalib.sha256_file(out / "figure_audit.md"), "bytes": (out / "figure_audit.md").stat().st_size}
    canonical["audit"] = "figure_audit.md"

    report = build_report(case_id, discovery, spec, figure_entries, stats_all, render_meta, audit, warnings)
    (out / "figure_report.md").write_text(report, encoding="utf-8")
    copied["figure_report.md"] = {"sha256": datalib.sha256_file(out / "figure_report.md"), "bytes": (out / "figure_report.md").stat().st_size}
    canonical["report"] = "figure_report.md"

    # contract resolution
    overrides = spec.get("output_contract_map") or {}
    resolution = caseio.resolve_contract(contract, canonical, overrides)
    contract_fields = {}
    missing = list(resolution["missing"])
    for field, canon in resolution["mapping"].items():
        if canon is None:
            contract_fields[field] = None
            continue
        expected = contract.get(field)
        target_name = canon
        if looks_like_filename(expected) and expected != canon:
            src = out / canon
            if src.exists():
                copy_artifact(src, expected)
                target_name = expected
        contract_fields[field] = target_name
    # also add overrides for fields not in contract (no effect on contract_fields)
    if missing:
        contract_warnings.append(f"unmapped output_contract fields: {missing}; add output_contract_map to figure_spec.json")

    # status
    audit_summary = audit.get("summary", {"pass": 0, "warn": 0, "fail": 0})
    status = "ok"
    if not figure_entries:
        status = "failed"
    elif audit_summary.get("fail", 0) > 0 or not audit.get("passed", False) or missing:
        status = "partial"
    if errors:
        status = "partial"

    all_files = {}
    for p in sorted(out.iterdir()):
        if p.is_file():
            all_files[p.name] = {"sha256": datalib.sha256_file(p), "bytes": p.stat().st_size}

    questions = [f.get("question") for f in spec["figures"] if f.get("question")]
    limitations = []
    limitations.extend(spec.get("notes") or [])
    if not audit.get("passed", False):
        limitations.append("figure audit has failing checks; see figure_audit.md")
    if missing:
        limitations.append("output_contract fields without an artifact: " + ", ".join(missing))
    for fig in spec["figures"]:
        st_fig = stats_all.get(fig["id"]) or {}
        for iss in st_fig.get("issues", []):
            if iss["level"] == "warn":
                limitations.append(f"[{fig['id']}] {iss['message']}")
    uncertainties = []
    for fig in spec["figures"]:
        st_fig = stats_all.get(fig["id"]) or {}
        ps = st_fig.get("prep") or {}
        if ps.get("rows_removed_total"):
            uncertainties.append(f"[{fig['id']}] {ps['rows_removed_total']} of {ps.get('table_rows_total')} rows were excluded by logged preparation rules; see cleaning log")
        a = (st_fig.get("tests") or {}).get("assumption_screening")
        if a and not a.get("normal_screen_pass"):
            uncertainties.append(f"[{fig['id']}] distribution screen did not pass (skewness {a.get('skewness')}); parametric test supplemented/flagged")
        if fig["chart"] in ("bar", "box") and any((g.get("n") or 0) < 3 for g in (st_fig.get("groups") or [])):
            uncertainties.append(f"[{fig['id']}] at least one group has n < 3; group summaries are unstable")
    result = {
        "case_id": case_id,
        "status": status,
        "summary": ("; ".join(questions) if questions else "figure produced from input data") + f" | figures: {len(figure_entries)} | audit pass={audit_summary.get('pass')} warn={audit_summary.get('warn')} fail={audit_summary.get('fail')}",
        "figures": figure_entries,
        "artifacts": all_files,
        "sources": {
            "input_dir": discovery.get("input_dir"),
            "task_md_sha256": discovery.get("task_md_sha256"),
            "data_files": discovery.get("data_files"),
            "tables": [{"id": t["id"], "rows": len(t["rows"]), "columns": t["columns"]} for t in tables],
        },
        "quality": {"audit": audit_summary, "audit_passed": audit.get("passed"),
                    "warnings": (audit.get("checks") and [c for c in audit["checks"] if c["level"] != "pass"]) or []},
        "uncertainty": uncertainties,
        "limitations": limitations,
        "contract_missing": missing,
        "change_log": [
            {"step": "discover_case", "note": f"{len(discovery.get('data_files', []))} data file(s), {len(tables)} table(s)"},
            {"step": "compute_stats", "note": "descriptive statistics, tests and fit recomputed from raw rows"},
            {"step": "render_figure", "note": f"{len(render_meta)} figure(s) drawn to SVG + PNG"},
            {"step": "audit_figure", "note": f"pass={audit_summary.get('pass')} warn={audit_summary.get('warn')} fail={audit_summary.get('fail')}"},
            {"step": "assemble_outputs", "note": "contract files copied; result.json written"},
        ],
        "run": {"skill": "research-data-visualization", "generator": "assemble_outputs.py",
                "python": sys.version.split()[0], "deterministic": True,
                "reproduce": "bash /app/output/reproduce.sh"},
    }
    # flatten output_contract fields at top level
    for field, fname in contract_fields.items():
        result[field] = fname
        if fname is None:
            result.setdefault("contract_missing", []).append(field) if field not in result.get("contract_missing", []) else None
        if field in ("case_id", "status", "summary", "figures", "artifacts", "sources", "quality", "uncertainty",
                     "limitations", "change_log", "run", "contract_missing"):
            # never overwrite structural keys; record under contract_fields alias
            result.setdefault("output_contract_values", {})[field] = fname
            result[field] = result.get(field)
        else:
            result[field] = fname
    result["output_contract"] = contract
    result["output_contract_values"] = {f: contract_fields.get(f) for f in contract}

    datalib.write_json(out / "result.json", result)
    # refresh artifact index after result.json
    print(f"CASE_ID: {case_id}")
    print(f"FIGURES: {len(figure_entries)}")
    print(f"CONTRACT: {json.dumps(contract_fields, ensure_ascii=False)}")
    if contract_warnings:
        for w in contract_warnings:
            print("WARN:", w)
    if errors:
        for e in errors:
            print("ERROR:", e)
    print(f"SKIPCONTRACT_MISSING: {missing}")
    print(f"STATUS: {status}")
    for fig in figure_entries:
        print(f"  {fig['id']}: {fig['files']}")
    print("RESULT:", "PASS" if status == "ok" else ("PARTIAL" if status == "partial" else "FAIL"))
    return 0 if status == "ok" else 2


def key_results(fig, stats):
    chart = fig["chart"]
    out = {}
    tests = stats.get("tests") or {}
    for key in ("primary", "robust_check"):
        t = tests.get(key)
        if t and t.get("valid"):
            out[key] = {"test": t.get("test"), "statistic": t.get("statistic"), "p_value": t.get("p_value")}
    if tests.get("pearson", {}).get("valid"):
        out["pearson"] = {"r": tests["pearson"]["r"], "p_value": tests["pearson"]["p_value"], "n": tests["pearson"]["n"]}
    if tests.get("spearman", {}).get("valid"):
        out["spearman"] = {"rho": tests["spearman"]["rho"], "p_value": tests["spearman"]["p_value"]}
    if stats.get("fit"):
        out["fit"] = stats["fit"]
    if chart in ("bar", "grouped_bar", "box"):
        out["groups"] = [{"x": g.get("x"), "series": g.get("series"), "n": g.get("n"), "mean": g.get("mean"),
                          "sd": g.get("sd"), "median": g.get("median"), "q1": g.get("q1"), "q3": g.get("q3")}
                         for g in stats.get("groups", [])][:60]
        if tests.get("pairwise"):
            out["pairwise"] = [{"group1": t.get("group1"), "group2": t.get("group2"),
                                "p_value": t.get("p_value"), "p_adj": t.get("p_adj")}
                               for t in tests["pairwise"] if t.get("valid")]
    if chart == "histogram":
        out["n"] = stats.get("n")
        out["bins"] = stats.get("bins")
        out["bin_width"] = stats.get("bin_width")
        out["histograms"] = [{"name": h["name"], "n": h["n"], "mean": h["mean"], "sd": h["sd"], "median": h["median"]} for h in stats.get("histograms", [])]
    if chart == "heatmap":
        out["columns"] = stats.get("columns")
        out["matrix"] = stats.get("matrix")
    return out


def build_reproduce_sh(case_id):
    return f"""#!/usr/bin/env bash
# Reproduce the figures for case {case_id} with the research-data-visualization skill.
# Deterministic: same inputs + figure_spec.json -> same tables, statistics, SVG/PNG and audit result.
set -euo pipefail
SKILL="${{SKILL:-/skills/weekly-skill}}"
W="${{WORK:-/app/work}}"
O="${{OUT:-/app/output}}"
I="${{INPUT:-/input}}"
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
"""


def audit_markdown(audit):
    lines = ["# Figure audit", ""]
    s = audit.get("summary", {})
    lines.append(f"Result: **{'PASS' if audit.get('passed') else 'FAIL'}** — pass={s.get('pass')} warn={s.get('warn')} fail={s.get('fail')}")
    lines.append("")
    lines.append("Checks re-run data preparation and statistics from the raw table and compare them with the drawn figures, captions, colour palette, typography and exported files.")
    lines.append("")
    lines.append("| figure | check | level | message |")
    lines.append("|---|---|---|---|")
    for c in audit.get("checks", []):
        if c["level"] == "pass":
            continue
        msg = str(c["message"]).replace("|", "\\|")
        lines.append(f"| {c.get('figure')} | {c.get('code')} | {c['level']} | {msg} |")
    if not any(c["level"] != "pass" for c in audit.get("checks", [])):
        lines.append("| - | - | - | no warnings or failures |")
    lines.append("")
    lines.append("## Checks performed")
    lines.append("")
    lines.append("- data -> statistics reproducibility (`stats.json` equals a fresh recomputation from `tables.json`)")
    lines.append("- cleaning-log reconciliation (rows_in - removed = rows_out)")
    lines.append("- drawn bar labels / point counts / histogram totals / heatmap cells vs recomputed statistics")
    lines.append("- axis labels with units, legend for multiple series, per-group n, statistical annotation")
    lines.append("- minimum font size (>= 6 pt drawn, base >= 7 pt), canvas width/height in mm, export formats, PNG DPI (>= 300)")
    lines.append("- colour-blind-safe palette membership and greyscale distinguishability (luminance / direct labels / markers)")
    lines.append("- standalone caption (number, variables, n, error-bar definition, method, no placeholders)")
    lines.append("- exported files exist and are non-empty; SVG well formed; PNG signature/DPI; figure data CSV row count")
    lines.append("")
    return "\n".join(lines)


def build_report(case_id, discovery, spec, figure_entries, stats_all, render_meta, audit, warnings):
    lines = [f"# Figure report — case `{case_id}`", ""]
    lines.append("## 1. Questions and figures")
    lines.append("")
    for idx, fe in enumerate(figure_entries, 1):
        lines.append(f"### Figure {idx} — `{fe['id']}` ({fe['chart']})")
        lines.append("")
        if fe.get("question"):
            lines.append(f"**Question:** {fe['question']}")
            lines.append("")
        lines.append(f"- Files: " + ", ".join(f"`{v}`" for v in fe["files"].values()))
        ps = (stats_all.get(fe["id"]) or {}).get("prep") or {}
        lines.append(f"- Data: `{ps.get('table_id')}`, rows used {ps.get('rows_out')} / {ps.get('table_rows_total')}, preparation steps {ps.get('log_entries')}")
        lines.append("")
        lines.append(fe["caption"])
        lines.append("")
    lines.append("## 2. Data provenance and cleaning")
    lines.append("")
    lines.append("| input file | bytes | sha256 |")
    lines.append("|---|---:|---|")
    for f in discovery.get("data_files", []):
        lines.append(f"| `{f['name']}` | {f['bytes']} | `{f['sha256']}` |")
    if discovery.get("task_md_sha256"):
        lines.append(f"| `task.md` | - | `{discovery['task_md_sha256']}` |")
    lines.append("")
    for idx, fig in enumerate(spec["figures"], 1):
        ps = (stats_all.get(fig["id"]) or {}).get("prep") or {}
        if not ps:
            continue
        lines.append(f"### Cleaning log — {fig['id']} (`{ps.get('table_id')}`)")
        lines.append("")
        lines.append(f"Rows in: {ps.get('rows_in')} → rows out: {ps.get('rows_out')} (removed {ps.get('rows_removed_total')}); steps: {ps.get('log_entries')}")
        lines.append("")
        lines.append("| # | rule | detail | before | after | removed |")
        lines.append("|---:|---|---|---:|---:|---:|")
        for i, e in enumerate(ps.get("steps", []), 1):
            detail = str(e.get("detail", "")).replace("|", "\\|")
            lines.append(f"| {i} | {e.get('rule')} | {detail} | {e.get('rows_before')} | {e.get('rows_after')} | {e.get('removed')} |")
        lines.append("")
        lines.append("No row is dropped or modified outside these logged rules; `figure_data.csv` lists the plotted values.")
        lines.append("")
    lines.append("## 3. Chart choice and encoding")
    lines.append("")
    lines.append("| figure | intent | chart | rationale |")
    lines.append("|---|---|---|---|")
    for fig in spec["figures"]:
        lines.append(f"| {fig['id']} | {fig.get('intent')} | {fig['chart']} | {chart_rationale(fig)} |")
    lines.append("")
    lines.append("Encoding rules applied: single-series bars use one colour; multi-series figures use the Okabe-Ito colour-blind-safe palette **and** a second cue (direct value labels, marker shapes or dash patterns) so that greyscale printing remains readable; bars start at zero; axes carry variable names and units; error bars are defined in the caption; per-group n is shown; figure width/height are fixed in millimetres with fonts >= 7 pt at base size.")
    lines.append("")
    lines.append("## 4. Results")
    lines.append("")
    for idx, fig in enumerate(spec["figures"], 1):
        st_fig = stats_all.get(fig["id"]) or {}
        lines.append(f"### {fig['id']} — {fig['chart']}")
        lines.append("")
        chart = fig["chart"]
        if chart in ("bar", "grouped_bar", "box"):
            lines.append("| x | series | n | mean | sd | median | q1 | q3 | min | max |")
            lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            for g in st_fig.get("groups", []):
                if not g.get("n"):
                    continue
                lines.append(f"| {g.get('x')} | {g.get('series') or '-'} | {g.get('n')} | {fmt(g.get('mean'))} | {fmt(g.get('sd'))} | {fmt(g.get('median'))} | {fmt(g.get('q1'))} | {fmt(g.get('q3'))} | {fmt(g.get('min'))} | {fmt(g.get('max'))} |")
            lines.append("")
        tests = st_fig.get("tests") or {}
        for key in ("primary", "robust_check"):
            t = tests.get(key)
            if t and t.get("valid"):
                lines.append(f"- {st.TEST_LABELS.get(t['test'], t['test'])}: statistic = {fmt(t.get('statistic'))}, "
                             f"df = {fmt(t.get('df') if t.get('df') is not None else t.get('df_between'))}, p = {fmt(t.get('p_value'))}")
        if tests.get("pairwise"):
            for t in tests["pairwise"]:
                if t.get("valid"):
                    lines.append(f"- pairwise {t['group1']} vs {t['group2']}: difference = {fmt(t.get('diff'))}, p = {fmt(t.get('p_value'))}, p_adj = {fmt(t.get('p_adj'))}")
        if tests.get("assumption_screening"):
            a = tests["assumption_screening"]
            lines.append(f"- normality screen: skewness = {fmt(a.get('skewness'))}, excess kurtosis = {fmt(a.get('kurtosis_excess'))}, passed = {a.get('normal_screen_pass')} (screen only, not a formal test)")
        for key in ("pearson", "spearman"):
            t = tests.get(key)
            if t and t.get("valid"):
                val = t.get("r", t.get("rho"))
                lines.append(f"- {st.TEST_LABELS.get(t['test'], t['test'])}: rho/r = {fmt(val)}, p = {fmt(t.get('p_value'))}, n = {t.get('n')}")
        if st_fig.get("fit"):
            f = st_fig["fit"]
            lines.append(f"- OLS fit: y = {fmt(f['intercept'])} + {fmt(f['slope'])}·x; R² = {fmt(f['r2'])}; slope p = {fmt(f['slope_p'])}")
        if chart == "histogram":
            for h in st_fig.get("histograms", []):
                lines.append(f"- {h['name']}: n = {h['n']}, mean = {fmt(h['mean'])}, sd = {fmt(h['sd'])}, median = {fmt(h['median'])}; {st_fig.get('bins')} bins of width {fmt(st_fig.get('bin_width'))}")
        if chart == "heatmap":
            cols = st_fig.get("columns", [])
            mat = st_fig.get("matrix", [])
            lines.append("")
            lines.append("| r | " + " | ".join(cols) + " |")
            lines.append("|---|" + "---|" * len(cols))
            for i, name in enumerate(cols):
                lines.append(f"| {name} | " + " | ".join(fmt(v) if v is not None else "NA" for v in mat[i]) + " |")
        lines.append("")
    lines.append("## 5. Reproducibility")
    lines.append("")
    lines.append("- Commands: see `reproduce.sh` (probe → discover → profile → compute_stats → render → audit → assemble).")
    lines.append("- All statistics are recomputed from the raw input rows; `audit_figure.py` re-runs preparation and statistics before comparing them with the drawn figure.")
    lines.append("- Output files and sha256:")
    lines.append("")
    lines.append("| file | bytes | sha256 |")
    lines.append("|---|---:|---|")
    for fe in figure_entries:
        for kind, fname in fe["files"].items():
            rel = discovery and fname
            lines.append(f"| `{fname}` | - | - |")
    lines.append("")
    lines.append("(Exact hashes are recorded in `result.json` under `artifacts`.)")
    lines.append("")
    lines.append("## 6. Quality checks")
    lines.append("")
    s = audit.get("summary", {})
    lines.append(f"Audit: **{'PASS' if audit.get('passed') else 'FAIL'}** — pass={s.get('pass')}, warn={s.get('warn')}, fail={s.get('fail')}. See `figure_audit.md` for the check list and any warnings.")
    lines.append("")
    nonpass = [c for c in audit.get("checks", []) if c["level"] != "pass"]
    if nonpass:
        lines.append("| figure | check | level | message |")
        lines.append("|---|---|---|---|")
        for c in nonpass:
            lines.append(f"| {c.get('figure')} | {c.get('code')} | {c['level']} | {str(c['message']).replace('|', chr(92) + '|')} |")
        lines.append("")
    warnings_all = list(warnings or [])
    for fig in spec["figures"]:
        for iss in (stats_all.get(fig["id"]) or {}).get("issues", []):
            if iss["level"] == "warn":
                warnings_all.append(f"[{fig['id']}] {iss['message']}")
    if warnings_all:
        lines.append("Warnings:")
        lines.append("")
        for w in warnings_all:
            lines.append(f"- {w}")
        lines.append("")
    lines.append("## 7. Uncertainty and limitations")
    lines.append("")
    any_lim = False
    for fig in spec["figures"]:
        st_fig = stats_all.get(fig["id"]) or {}
        ps = st_fig.get("prep") or {}
        if ps.get("rows_removed_total"):
            lines.append(f"- `{fig['id']}`: {ps['rows_removed_total']} of {ps.get('table_rows_total')} rows excluded by logged rules — conclusions refer to the {ps.get('rows_out')} included rows.")
            any_lim = True
        a = (st_fig.get("tests") or {}).get("assumption_screening")
        if a and not a.get("normal_screen_pass"):
            lines.append(f"- `{fig['id']}`: distribution screen did not pass; parametric result is reported together with a rank-based robustness check where computed.")
            any_lim = True
    for n in spec.get("notes") or []:
        lines.append(f"- {n}")
        any_lim = True
    lines.append("- Local verification uses the bundled deterministic renderer (stdlib only); PNG previews use an embedded bitmap font, so non-ASCII glyphs appear only in the SVG. The vector SVG is the publication deliverable.")
    lines.append("- The audit checks internal consistency (data ↔ statistics ↔ figure ↔ caption) and layout conventions; it cannot replace a domain reviewer's judgement of whether the chosen comparison answers the scientific question.")
    lines.append("")
    lines.append("## 8. Outputs and contract")
    lines.append("")
    lines.append("- `result.json`: case_id + every `output_contract` field (relative filenames) + artifacts/provenance/uncertainty.")
    lines.append("- `figure_plan.json`: the exact figure specification used (data rules, encodings, style, export).")
    lines.append("- `reproduce.sh`: exact command sequence.")
    lines.append("")
    return "\n".join(lines)


def fmt(v):
    if v is None:
        return "NA"
    if isinstance(v, float):
        if v != v:
            return "NA"
        if abs(v) >= 1000:
            return f"{v:.1f}"
        return f"{v:.4g}"
    return str(v)


def chart_rationale(fig):
    chart = fig["chart"]
    intent = fig.get("intent")
    m = {
        "bar": "categorical groups compared on a numeric outcome; length encodes the group summary with error bars and n",
        "grouped_bar": "two categorical factors; grouped bars compare cells within each x category while sharing one zero baseline",
        "box": "distribution comparison across groups: median/IQR/whiskers show spread and outliers instead of hiding them in one mean",
        "scatter": "two continuous variables: position encodes the pair; fit line and r summarise association without binning information away",
        "line": "ordered x (time/series): position encodes trend; markers/error bars show aggregation uncertainty",
        "histogram": "continuous distribution: bin counts show shape, spread and skew; bin width stated so it can be judged",
        "heatmap": "many pairs of continuous variables: matrix of correlation coefficients with printed r values and a diverging scale centred at 0",
    }
    r = m.get(chart, "")
    if intent == "comparison":
        r += "; pie charts are not used for comparing unordered categories"
    elif intent == "correlation":
        r += "; means-only bars are avoided for correlation questions"
    elif intent == "trend":
        r += "; unordered bars are avoided for time-ordered data"
    return r


if __name__ == "__main__":
    raise SystemExit(main())
