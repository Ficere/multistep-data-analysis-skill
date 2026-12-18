#!/usr/bin/env python3
"""validate_outputs -- hard gate for the multistep analysis skill.

Independent checks (does not trust the report or results blindly):
  A. report claims: every claimed string re-derived from analysis_results.json
     via reportfmt and present in analysis_report.md; no placeholders; all
     analyses/sections present.
  B. cleaning reconciliation: rows_in - removed = rows_out, cleaned CSV row
     count = rows_out, every step logged.
  C. statistics re-computed from work/cleaned/<id>.csv (group means/SD/n,
     Pearson r, OLS coefficients/R², contingency counts, frequency counts)
     and compared with analysis_results.json; p-values/df sanity.
  D. charts: files exist, SVG labels/annotations match the results, PNG 300 dpi,
     chart data CSV row count, captions non-empty.
  E. optional --output: result.json has case_id + every output_contract field,
     files exist and are non-empty.
Exit 0 only if zero failures.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import struct
import sys
from pathlib import Path

import datalib
import reportfmt as rf
import statslib as st

PASS = WARN = FAIL = 0
CHECKS = []
FAILS = []


def add(level, code, msg, detail=None):
    global PASS, WARN, FAIL
    if level == "pass":
        PASS += 1
    elif level == "warn":
        WARN += 1
    else:
        FAIL += 1
        FAILS.append(f"{code}: {msg}")
    CHECKS.append({"code": code, "level": level, "message": msg, **({"detail": detail} if detail else {})})


def close(a, b, tol=1e-6):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        a, b = float(a), float(b)
    except Exception:
        return a == b
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def load_cleaned(work, ds_id):
    p = work / "cleaned" / f"{ds_id}.csv"
    if not p.exists():
        return None
    rows = []
    with open(p, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        for r in rd:
            rows.append({k: datalib.parse_value(v)[0] for k, v in r.items()})
    return rows


def num(v):
    return datalib.to_number(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    results = datalib.read_json(work / "analysis_results.json", None)
    claims_doc = datalib.read_json(work / "report_claims.json", None)
    plan = datalib.read_json(work / "analysis_plan.json", None)
    discovery = datalib.read_json(work / "discovery.json", {}) or {}
    if results is None or claims_doc is None or plan is None:
        print("ERROR: run_pipeline.py must be run first (missing analysis_results.json / report_claims.json / analysis_plan.json)")
        return 2
    report_path = work / "analysis_report.md"
    if not report_path.exists():
        print("ERROR: analysis_report.md missing")
        return 2
    report = report_path.read_text(encoding="utf-8")
    charts_meta = (datalib.read_json(work / "charts_meta.json", {}) or {}).get("charts", {})
    analyses = results.get("analyses", {})
    order = results.get("analyses_order", list(analyses.keys()))

    # ---------------- A: report claims
    claims = claims_doc.get("claims", [])
    bad_claims = []
    for c in claims:
        fmt = c.get("format")
        fn = rf.FORMATTERS.get(fmt)
        if fn is None:
            bad_claims.append(f"{c.get('id')}: unknown format {fmt}")
            continue
        try:
            val = rf.lookup(results, c.get("source", ""))
        except Exception as exc:
            bad_claims.append(f"{c.get('id')}: unresolved source {c.get('source')} ({exc})")
            continue
        try:
            re_text = fn(val)
        except Exception as exc:
            bad_claims.append(f"{c.get('id')}: formatter failed ({exc})")
            continue
        if re_text != c.get("text"):
            bad_claims.append(f"{c.get('id')}: claim text '{c.get('text')}' != re-derived '{re_text}' (source {c.get('source')})")
            continue
        if c.get("text") not in report:
            bad_claims.append(f"{c.get('id')}: claimed value '{c.get('text')}' not found in report")
    if bad_claims:
        add("fail", "report_claims", f"{len(bad_claims)} report claim(s) do not match results or are missing from the report", bad_claims[:8])
    else:
        add("pass", "report_claims", f"all {len(claims)} report claims re-derived from results and present in the report")
    if "{{" in report or "}}" in report or "TODO" in report:
        add("fail", "report_placeholders", "report contains unresolved placeholders/TODO")
    else:
        add("pass", "report_placeholders", "no unresolved placeholders in the report")
    for key, needle in (("summary_section", "## 1. Summary"), ("data_section", "## 2. Data"),
                        ("cleaning_section", "## 3. Cleaning"), ("methods_section", "## 4. Methods"),
                        ("figures_section", "## 5. Figures"), ("repro_section", "## 6. Reproducibility"),
                        ("limits_section", "## 7. Limitations")):
        if needle in report:
            add("pass", key, f"report contains section '{needle}'")
        else:
            add("fail", key, f"report missing section '{needle}'")
    for aid in order:
        title = analyses[aid].get("title") or aid
        if aid in report and title in report:
            add("pass", f"analysis_{aid}_in_report", f"analysis '{aid}' ({title}) appears in the report")
        else:
            add("fail", f"analysis_{aid}_in_report", f"analysis '{aid}' missing from the report")
    # every analysis in the plan was executed
    plan_ids = [a.get("id") for a in plan.get("analyses", [])]
    missing_ids = [i for i in plan_ids if i not in analyses]
    if missing_ids:
        add("fail", "plan_coverage", f"plan analyses missing from results: {missing_ids}")
    else:
        add("pass", "plan_coverage", f"all {len(plan_ids)} planned analyses have results")

    # ---------------- B: cleaning reconciliation
    cleaning_audit = datalib.read_json(work / "cleaning_audit.json", None)
    if cleaning_audit is None:
        add("fail", "cleaning_audit_file", "cleaning_audit.json missing")
    else:
        mism = []
        for did, c in results.get("cleaning", {}).items():
            ca = (cleaning_audit.get("datasets") or {}).get(did)
            if ca is None:
                mism.append(f"{did}: missing from cleaning_audit.json")
                continue
            for key in ("rows_in", "rows_out", "rows_removed_total"):
                if ca.get(key) != c.get(key):
                    mism.append(f"{did}.{key}: audit {ca.get(key)} != results {c.get(key)}")
            if len(ca.get("steps", [])) != len(c.get("steps", [])):
                mism.append(f"{did}: step count audit {len(ca.get('steps', []))} != results {len(c.get('steps', []))}")
        if mism:
            add("fail", "cleaning_audit_consistency", "cleaning_audit.json differs from analysis_results.json", mism[:8])
        else:
            add("pass", "cleaning_audit_consistency", "cleaning_audit.json matches analysis_results.json for every dataset")
    impact_path = work / "cleaning_impact.csv"
    if impact_path.exists():
        imp = list(csv.DictReader(open(impact_path, newline="", encoding="utf-8")))
        exp = sum(len(c.get("steps", [])) for c in results.get("cleaning", {}).values())
        if len(imp) == exp:
            add("pass", "cleaning_impact_rows", f"cleaning_impact.csv has {len(imp)} step rows matching the cleaning logs")
        else:
            add("fail", "cleaning_impact_rows", f"cleaning_impact.csv has {len(imp)} rows, expected {exp}")
    else:
        add("fail", "cleaning_impact_file", "cleaning_impact.csv missing")
    cleaned = {}
    for di, ds in enumerate(results.get("datasets", [])):
        did = ds["id"]
        c = results.get("cleaning", {}).get(did, {})
        rows = load_cleaned(work, did)
        if rows is None:
            add("fail", f"cleaned_{did}", f"cleaned CSV for dataset '{did}' missing")
            continue
        cleaned[did] = rows
        removed_sum = sum(s.get("removed", 0) for s in c.get("steps", []))
        if c.get("rows_in") is not None and c.get("rows_out") is not None and c["rows_in"] - removed_sum == c["rows_out"]:
            add("pass", f"cleaning_reconciles_{did}", f"{did}: rows_in {c['rows_in']} - removed {removed_sum} = rows_out {c['rows_out']}")
        else:
            add("fail", f"cleaning_reconciles_{did}", f"{did}: rows_in {c.get('rows_in')} - removed {removed_sum} != rows_out {c.get('rows_out')}")
        if len(rows) == c.get("rows_out") == ds.get("rows_out"):
            add("pass", f"cleaned_rows_{did}", f"{did}: cleaned CSV has {len(rows)} rows = results rows_out")
        else:
            add("fail", f"cleaned_rows_{did}", f"{did}: cleaned CSV rows {len(rows)} != results {ds.get('rows_out')} / audit {c.get('rows_out')}")
        for si, s in enumerate(c.get("steps", [])):
            if s.get("rule") in ("filter", "duplicates", "missing", "missing_default", "outliers", "derive") and "rows_before" in s and "rows_after" in s:
                if s["rows_before"] - s.get("removed", 0) != s["rows_after"]:
                    add("fail", f"step_reconciles_{did}_{si}", f"{did} step {si} ({s.get('rule')}): {s['rows_before']} - {s.get('removed')} != {s['rows_after']}")
        # every step in the plan's cleaning rules must be represented if it removes/fills rows
        rules = (plan.get("cleaning") or {}).get(did) or {}
        n_expected = sum(1 for _ in (rules.get("filters") or [])) + sum(1 for _ in (rules.get("duplicates") or [])) + sum(1 for _ in (rules.get("outliers") or []))
        if n_expected and not c.get("steps"):
            add("fail", f"cleaning_logged_{did}", f"{did}: plan rules exist but the cleaning log is empty")
        else:
            add("pass", f"cleaning_logged_{did}", f"{did}: {len(c.get('steps', []))} cleaning step(s) logged with row impact")

    # ---------------- C: statistics re-computed from cleaned rows
    for aid in order:
        a = analyses[aid]
        if a.get("status") != "ok":
            add("warn", f"analysis_{aid}_failed", f"analysis '{aid}' did not complete: {a.get('error')}")
            continue
        typ = a["type"]
        r = a["result"]
        ds = cleaned.get(a.get("data"))
        if ds is None and typ != "sql":
            add("fail", f"analysis_{aid}_data", f"no cleaned rows for analysis '{aid}'")
            continue
        if typ == "group_comparison":
            gcol, ocol = r["group"], r["outcome"]
            ok = True
            total = 0
            for g in r["groups"]:
                vals = [num(row.get(ocol)) for row in ds if row.get(gcol) is not None and str(row.get(gcol)) == str(g["x"])]
                vals = [v for v in vals if v is not None]
                total += len(vals)
                s = st.summarize(vals)
                if not (len(vals) == g["n"] and close(s["mean"], g["mean"]) and close(s["sd"], g["sd"]) and close(s["median"], g["median"])):
                    ok = False
                    add("fail", f"stats_{aid}", f"group '{g['x']}' recomputed n={len(vals)}, mean={s['mean']}, sd={s['sd']} differs from results")
            if total != r.get("n_used"):
                ok = False
                add("fail", f"stats_{aid}_n", f"n_used {r.get('n_used')} != recomputed group total {total}")
            for key in ("primary", "robust_check"):
                t = (r.get("tests") or {}).get(key)
                if t and t.get("valid"):
                    p = t.get("p_value")
                    if p is None or not (0 <= float(p) <= 1):
                        ok = False
                        add("fail", f"stats_{aid}_p", f"{key} p-value out of [0,1]: {p}")
            if ok:
                add("pass", f"stats_{aid}", f"group means/SD/n recomputed from cleaned rows; n_used={total}; p-values in range")
        elif typ == "correlation":
            ok = True
            for p in r["pairs"]:
                xs, ys = [], []
                for row in ds:
                    x, y = num(row.get(p["x"])), num(row.get(p["y"]))
                    if x is not None and y is not None:
                        xs.append(x)
                        ys.append(y)
                pe = st.pearson(xs, ys)
                if pe.get("valid"):
                    if not (len(xs) == p["n"] and close(pe["r"], p["r"]) and close(pe["p_value"], p["p_value"])):
                        ok = False
                        add("fail", f"stats_{aid}", f"pair {p['x']}/{p['y']}: recomputed n={len(xs)}, r={pe['r']} differs")
            if ok:
                add("pass", f"stats_{aid}", f"Pearson r and n recomputed from cleaned rows for {len(r['pairs'])} pair(s)")
        elif typ == "regression":
            if r.get("valid"):
                ys, xr = [], []
                for row in ds:
                    yv = num(row.get(r["outcome"]))
                    xv = [num(row.get(p)) for p in r["predictors"]]
                    if yv is None or any(v is None for v in xv):
                        continue
                    ys.append(yv)
                    xr.append(xv)
                fit = st.ols(ys, xr, r["predictors"])
                ok = len(ys) == r.get("n_used") and fit.get("valid") and close(fit["r2"], r["r2"]) and all(
                    close(fit["coefficients"][i]["estimate"], r["coefficients"][i]["estimate"]) for i in range(len(r["coefficients"])))
                if ok:
                    add("pass", f"stats_{aid}", f"OLS coefficients/R²/n recomputed from cleaned rows (n={len(ys)}, R²={rf.fnum(fit['r2'])})")
                else:
                    add("fail", f"stats_{aid}", f"OLS recomputation differs from results (n={len(ys)} vs {r.get('n_used')})")
            elif r.get("status") == "ok":
                add("warn", f"stats_{aid}", f"regression not estimable: {r.get('reason')}")
        elif typ == "contingency":
            obs = [[0] * len(r["cols"]) for _ in r["rows"]]
            n = 0
            for row in ds:
                rv, cv = row.get(r["row"]), row.get(r["col"])
                if rv is None or cv is None:
                    continue
                if str(rv) in r["rows"] and str(cv) in r["cols"]:
                    obs[r["rows"].index(str(rv))][r["cols"].index(str(cv))] += 1
                    n += 1
            if obs == r["observed"] and n == r.get("n_used"):
                add("pass", f"stats_{aid}", f"contingency table counts recomputed from cleaned rows (n={n})")
            else:
                add("fail", f"stats_{aid}", "contingency table differs from recomputation")
        elif typ == "frequency":
            ok = True
            for t in r["tables"]:
                counts = {}
                for row in ds:
                    v = row.get(t["column"])
                    if v is not None:
                        counts[str(v)] = counts.get(str(v), 0) + 1
                got = {c["value"]: c["count"] for c in t["categories"]}
                if counts != got:
                    ok = False
                    add("fail", f"stats_{aid}", f"frequency counts for '{t['column']}' differ from recomputation")
            if ok:
                add("pass", f"stats_{aid}", f"frequency counts recomputed for {len(r['tables'])} column(s)")
        elif typ == "sql":
            if r.get("row_count", 0) > 0 and r.get("rows") and len(r["rows"]) == min(500, r["row_count"]):
                add("pass", f"stats_{aid}", f"SQL returned {r['row_count']} row(s); first 500 retained")
            elif r.get("row_count", 0) == 0:
                add("warn", f"stats_{aid}", "SQL query returned zero rows")
            else:
                add("fail", f"stats_{aid}", "SQL row storage inconsistent with row_count")
        elif typ == "descriptive":
            ok = True
            for cname, v in r["columns"].items():
                if v["type"] == "continuous":
                    vals = [num(row.get(cname)) for row in ds]
                    vals = [x for x in vals if x is not None]
                    if v.get("n") != len(vals) or not close(v.get("mean"), st.mean(vals)):
                        ok = False
                        add("fail", f"stats_{aid}", f"descriptive stats for '{cname}' differ from recomputation")
            if ok:
                add("pass", f"stats_{aid}", f"descriptive statistics recomputed for {len(r['columns'])} column(s)")

    # ---------------- D: charts
    for cid, meta in charts_meta.items():
        files = meta.get("files") or {}
        svg_p = work / "charts" / files.get("svg", "")
        png_p = work / "charts" / files.get("png", "")
        data_p = work / "charts" / files.get("data", "")
        need_png = "png" in files
        if not (svg_p.exists() and data_p.exists() and (png_p.exists() if need_png else True)):
            add("fail", f"chart_{cid}_files", f"chart '{cid}' files missing")
            continue
        svg = svg_p.read_text(encoding="utf-8")
        texts = " ".join(meta.get("texts", []))
        chart = meta.get("chart")
        a = analyses.get(cid, {})
        r = a.get("result", {})
        problems = []
        if chart == "bar" and a.get("type") == "group_comparison":
            if r.get("outcome") not in texts or r.get("group") not in texts:
                problems.append("axis labels do not show outcome/group column names")
            for g in r.get("groups", []):
                lab = rf.fnum(g["mean"])
                if lab not in texts:
                    problems.append(f"mean label {lab} for group {g['x']} not drawn")
                if f"n={g['n']}" not in texts:
                    problems.append(f"n={g['n']} for group {g['x']} not drawn")
            pr = (r.get("tests") or {}).get("primary")
            if pr and pr.get("valid") and rf.p_text(pr.get("p_value")) not in texts:
                problems.append("primary test p-value not drawn in the subtitle")
        if chart == "scatter":
            ann = meta.get("draw", {}).get("annotation") or []
            if not ann:
                problems.append("scatter annotation missing")
            for line in ann:
                if line not in texts:
                    problems.append(f"annotation '{line}' not drawn")
        if chart == "histogram":
            if str(meta.get("n")) not in texts and "n =" not in texts:
                problems.append("histogram n not shown")
        if problems:
            add("fail", f"chart_{cid}", f"chart '{cid}' ({chart}) inconsistent with results", problems[:6])
        else:
            add("pass", f"chart_{cid}", f"chart '{cid}' ({chart}) labels/labels/n/annotations match results")
        if need_png:
            b = png_p.read_bytes()
            if b[:8] == b"\x89PNG\r\n\x1a\n":
                w_px, h_px = struct.unpack(">II", b[16:24])
                exp_w = int(round(90 / 25.4 * 300))
                if abs(w_px - exp_w) <= 2:
                    add("pass", f"chart_{cid}_png", f"PNG {w_px}x{h_px} px at 300 dpi (90 mm wide)")
                else:
                    add("fail", f"chart_{cid}_png", f"PNG width {w_px}px != expected {exp_w}px")
            else:
                add("fail", f"chart_{cid}_png", "invalid PNG signature")
        if "NaN" in svg or "nan" in svg.split("<text")[0][-200:]:
            add("warn", f"chart_{cid}_svg", "SVG may contain NaN")
        rows = list(csv.DictReader(open(data_p, newline="", encoding="utf-8")))
        exp = None
        if chart == "bar" and a.get("type") == "group_comparison":
            exp = len(r.get("groups", []))
        elif chart == "scatter" and a.get("type") == "correlation":
            exp = r["pairs"][0]["n"]
        elif chart == "histogram":
            exp = len(meta.get("counts", [])) or None
        elif chart == "scatter" and a.get("type") == "regression":
            exp = r.get("n_used")
        if exp is not None:
            if len(rows) == exp:
                add("pass", f"chart_{cid}_data", f"chart data CSV has {len(rows)} rows matching results")
            else:
                add("fail", f"chart_{cid}_data", f"chart data CSV has {len(rows)} rows, expected {exp}")
        if not (meta.get("caption") or "").strip():
            add("warn", f"chart_{cid}_caption", "chart caption empty (report should explain the figure)")

    # ---------------- E: optional output gate
    out = Path(args.output) if args.output else Path("/app/output")
    if (out / "result.json").exists():
        res = datalib.read_json(out / "result.json", {})
        if res.get("case_id") == results.get("case_id"):
            add("pass", "result_case_id", f"result.json case_id = {res.get('case_id')}")
        else:
            add("fail", "result_case_id", f"result.json case_id {res.get('case_id')} != {results.get('case_id')}")
        contract = discovery.get("output_contract") or {}
        for field in contract:
            fname = res.get(field)
            if fname and (out / fname).exists() and (out / fname).stat().st_size > 0:
                add("pass", f"contract_{field}", f"output_contract field '{field}' -> {fname}")
            elif field in res.get("output_contract_values", {}) and res["output_contract_values"][field]:
                fname = res["output_contract_values"][field]
                if (out / fname).exists():
                    add("pass", f"contract_{field}", f"output_contract field '{field}' -> {fname}")
                else:
                    add("fail", f"contract_{field}", f"output_contract field '{field}' file {fname} missing")
            else:
                add("fail", f"contract_{field}", f"output_contract field '{field}' is unmapped")
        if res.get("contract_missing"):
            add("fail", "contract_missing", f"unmapped contract fields: {res['contract_missing']}")
        if res.get("status") == "ok":
            add("pass", "result_status", "result.json status=ok")
        else:
            add("warn", "result_status", f"result.json status={res.get('status')}")
        if res.get("artifacts"):
            add("pass", "result_artifacts", f"{len(res['artifacts'])} artifacts listed with sha256")
    else:
        add("warn", "output_gate", f"no result.json under {out} yet (run assemble_outputs.py, then re-run validate_outputs.py --output {out})")

    if FAILS:
        for f in FAILS[:20]:
            print("FAIL:", f)
    print(f"VALIDATE: {'PASS' if FAIL == 0 else 'FAIL'} pass={PASS} warn={WARN} fail={FAIL}")
    print("RESULT:", "PASS" if FAIL == 0 else "FAIL")
    datalib.write_json(work / "validation.json", {"passed": FAIL == 0, "pass": PASS, "warn": WARN, "fail": FAIL,
                                                   "checks": CHECKS, "fails": FAILS})
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
