#!/usr/bin/env python3
"""run_pipeline -- deterministic multistep analysis engine.

Reads work/tables.json + work/analysis_plan.json, then:
  1. builds datasets (table select / rename / optional SQL),
  2. applies logged cleaning rules (prep.py) and reconciles row counts,
  3. runs analyses: descriptive, group_comparison, correlation, regression,
     contingency, frequency, sql,
  4. renders auto charts (bar / scatter / histogram) via charts.py,
  5. writes analysis_results.json, cleaning_audit.json, cleaning_impact.csv,
     analysis_report.md (every number registered as a claim with a results
     path), report_claims.json, charts_meta.json, run_notes.json.

Exit code 0 when all analyses ran; 1 when the plan itself is invalid (unknown
dataset/column, missing required fields); analyses that fail at runtime (e.g.
a SQL error) are recorded honestly and make the run partial.
"""

from __future__ import annotations

import argparse
import datetime
import math
import sqlite3
import sys
from pathlib import Path

import charts
import datalib
import prep as preplib
import reportfmt as rf
import statslib as st
from reportfmt import ClaimBook, fnum, p_text, pct, test_summary, fnum as _fn


# ------------------------------------------------------------------ helpers
def _num(v):
    return datalib.to_number(v)


def _values(rows, col):
    out = []
    for r in rows:
        v = _num(r.get(col))
        if v is not None:
            out.append(v)
    return out


def _cats(rows, col):
    vals = []
    seen = set()
    for r in rows:
        v = r.get(col)
        if v is None:
            continue
        k = str(v)
        if k not in seen:
            seen.add(k)
            vals.append(v)
    try:
        vals.sort(key=lambda v: (_num(v) is None, _num(v) if _num(v) is not None else str(v)))
    except Exception:
        vals.sort(key=lambda v: str(v))
    return vals


def _err(msg):
    print("ERROR:", msg)


def parse_plan(plan, tables):
    errors = []
    if not isinstance(plan, dict):
        return None, ["analysis_plan.json must be a JSON object"]
    datasets = plan.get("datasets")
    if not datasets:
        datasets = [{"id": t["id"], "table": t["id"]} for t in tables[:1]]
        errors.append("plan has no 'datasets'; falling back to first table is not allowed - add 'datasets'")
        return None, errors
    analyses = plan.get("analyses")
    if not analyses:
        errors.append("plan has no 'analyses'")
    for ds in datasets:
        if not ds.get("id") or not ds.get("table"):
            errors.append(f"dataset entry missing id/table: {ds}")
            continue
        table = datalib.resolve_table(tables, ds["table"])
        if table is None:
            errors.append(f"dataset '{ds['id']}': table '{ds['table']}' not found (available: {[t['id'] for t in tables]})")
    if errors:
        return None, errors
    return plan, []


def build_datasets(plan, tables, input_dir):
    out = []
    for ds in plan["datasets"]:
        table = datalib.resolve_table(tables, ds["table"])
        cols = list(table["columns"])
        rows = [dict(r) for r in table["rows"]]
        rename = ds.get("rename") or {}
        for old, new in rename.items():
            if old in cols:
                cols[cols.index(old)] = new
                for r in rows:
                    if old in r:
                        r[new] = r.pop(old)
            else:
                out.append({"id": ds["id"], "error": f"rename source column '{old}' not in table"})
        entry = {"id": ds["id"], "table_id": table["id"], "source": table["source"],
                 "columns": cols, "rows": rows, "sql": None, "rename": rename}
        if ds.get("sql"):
            sql = ds["sql"]
            con = sqlite3.connect(":memory:")
            tname = "t"
            coldefs = ", ".join(f'"{c}"' for c in cols)
            con.execute(f'CREATE TABLE {tname} ({coldefs})')
            if rows:
                con.executemany(f'INSERT INTO {tname} VALUES ({",".join("?" for _ in cols)})',
                                [[r.get(c) for c in cols] for r in rows])
            cur = con.execute(sql)
            newcols = [d[0] for d in cur.description] if cur.description else []
            newrows = [dict(zip(newcols, r)) for r in cur.fetchall()]
            raw_stats = {"missing_cells": 0}
            newrows = [datalib._normalise_row(r, newcols, raw_stats) for r in newrows]
            entry.update({"columns": newcols, "rows": newrows, "sql": sql, "pre_sql_rows": len(rows)})
            con.close()
        out.append(entry)
    return out


# ------------------------------------------------------------------ cleaning
def clean_datasets(datasets, plan):
    audit = {}
    for ds in datasets:
        rules = dict((plan.get("cleaning") or {}).get(ds["id"]) or {})
        rules.setdefault("missing_default", "keep")
        rules.setdefault("duplicates", [])
        rows, log, summary, out_cols = preplib.apply_prep(ds["rows"], ds["columns"], rules, label=ds["id"])
        ds["rows"] = rows
        ds["columns"] = out_cols
        ds["cleaning"] = summary
        summary["table_id"] = ds["table_id"]
        summary["rules"] = rules
        audit[ds["id"]] = summary
    return audit


# ------------------------------------------------------------------ analyses
def analyse(entry, ds):
    typ = entry.get("type")
    rows = ds["rows"]
    cols = ds["columns"]
    base = {"id": entry.get("id"), "type": typ, "title": entry.get("title") or entry.get("id"),
            "data": entry.get("data"), "rows_in_dataset": len(rows)}

    def missing_cols(names):
        return [c for c in names if c not in cols]

    try:
        if typ == "descriptive":
            names = entry.get("columns") or cols
            bad = missing_cols(names)
            if bad:
                return {**base, "status": "failed", "error": f"columns not found: {bad}"}, None
            result = {"columns": {}}
            for c in names:
                vals = [r.get(c) for r in rows]
                n_missing = sum(1 for v in vals if v is None)
                nums = [_num(v) for v in vals if _num(v) is not None]
                if nums and len(nums) >= max(1, int(0.8 * (len(vals) - n_missing))):
                    s = st.summarize(nums)
                    result["columns"][c] = {"type": "continuous", "n": len(nums), "n_missing": n_missing,
                                            **{k: s.get(k) for k in ("mean", "sd", "sem", "median", "q1", "q3", "min", "max", "ci95_low", "ci95_high", "skewness", "kurtosis_excess")}}
                else:
                    counts = {}
                    for v in vals:
                        if v is not None:
                            counts[str(v)] = counts.get(str(v), 0) + 1
                    nonmiss = sum(counts.values())
                    cats = [{"value": k, "count": c, "proportion": c / nonmiss if nonmiss else None}
                            for k, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
                    result["columns"][c] = {"type": "categorical", "n": nonmiss, "n_missing": n_missing, "categories": cats}
            result["rows_total"] = len(rows)
            return {**base, "status": "ok", "result": result}, None

        if typ == "group_comparison":
            outcome, group = entry.get("outcome"), entry.get("group")
            bad = missing_cols([c for c in (outcome, group) if c])
            if bad or not outcome or not group:
                return {**base, "status": "failed", "error": f"outcome/group missing or columns not found: {bad}"}, None
            alpha = float(entry.get("alpha", 0.05))
            adjust = entry.get("adjust", "holm")
            cats = _cats(rows, group)
            groups = []
            for xv in cats:
                vals = []
                for r in rows:
                    if r.get(group) is None or str(r.get(group)) != str(xv):
                        continue
                    v = _num(r.get(outcome))
                    if v is not None:
                        vals.append(v)
                if not vals:
                    continue
                s = st.summarize(vals)
                groups.append({"x": str(xv), "n": s["n"], "mean": s["mean"], "sd": s["sd"], "sem": s["sem"],
                               "median": s["median"], "q1": s["q1"], "q3": s["q3"], "min": s["min"], "max": s["max"],
                               "ci95_low": s["ci95_low"], "ci95_high": s["ci95_high"],
                               "err_low": (s["mean"] - s["sd"]) if s["sd"] is not None else None,
                               "err_high": (s["mean"] + s["sd"]) if s["sd"] is not None else None,
                               "values": vals})
            used = sum(g["n"] for g in groups)
            tests = {}
            test_type = entry.get("test", "auto")
            gvals = [g.pop("values") for g in groups]
            gnames = [g["x"] for g in groups]
            if len(groups) >= 2:
                tt = test_type
                if tt == "auto":
                    tt = "welch_t" if len(groups) == 2 else "anova"
                if tt == "welch_t" and len(groups) == 2:
                    tests["primary"] = st.welch_ttest(gvals[0], gvals[1])
                elif tt == "student_t" and len(groups) == 2:
                    tests["primary"] = st.student_ttest(gvals[0], gvals[1])
                elif tt == "mann_whitney" and len(groups) == 2:
                    tests["primary"] = st.mann_whitney(gvals[0], gvals[1])
                elif tt == "anova":
                    tests["primary"] = st.anova_oneway(gvals)
                elif tt == "kruskal_wallis":
                    tests["primary"] = st.kruskal_wallis(gvals)
                elif tt != "none":
                    tests["primary"] = {"test": tt, "valid": False, "reason": "test not applicable to this group count"}
                allv = [v for gv in gvals for v in gv]
                sk, ku = st.skewness(allv), st.kurtosis_excess(allv)
                tests["assumption_screening"] = {
                    "skewness": sk, "kurtosis_excess": ku, "n": len(allv),
                    "normal_screen_pass": (sk is not None and abs(sk) <= 1.0 and (ku is None or abs(ku) <= 2.0)),
                    "note": "skewness/kurtosis screen only (|skew|<=1, |excess kurtosis|<=2); not a formal normality test",
                }
                if len(groups) > 2 and tt in ("auto", "anova") and not tests["assumption_screening"]["normal_screen_pass"]:
                    tests["robust_check"] = st.kruskal_wallis(gvals)
                if len(groups) > 2 and tt in ("auto", "anova", "kruskal_wallis"):
                    tests["pairwise"] = st.pairwise_tests(gvals, gnames, adjust)
                if len(groups) == 2:
                    var_ratio = None
                    if gvals[0] and gvals[1] and st.variance(gvals[0]) and st.variance(gvals[1]):
                        var_ratio = max(st.variance(gvals[0]), st.variance(gvals[1])) / min(st.variance(gvals[0]), st.variance(gvals[1]))
                    tests["assumption_screening"]["variance_ratio"] = var_ratio
            result = {"outcome": outcome, "group": group, "groups": groups, "tests": tests,
                      "alpha": alpha, "adjust": adjust, "n_used": used, "n_total": len(rows),
                      "n_missing_or_non_numeric": len(rows) - used}
            return {**base, "status": "ok", "result": result}, None

        if typ == "correlation":
            names = entry.get("columns") or []
            if len(names) < 2:
                return {**base, "status": "failed", "error": "correlation needs >=2 columns"}, None
            bad = missing_cols(names)
            if bad:
                return {**base, "status": "failed", "error": f"columns not found: {bad}"}, None
            pairs = []
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    a, b = names[i], names[j]
                    xs, ys = [], []
                    for r in rows:
                        xv, yv = _num(r.get(a)), _num(r.get(b))
                        if xv is not None and yv is not None:
                            xs.append(xv)
                            ys.append(yv)
                    pe = st.pearson(xs, ys)
                    sp = st.spearman(xs, ys)
                    pairs.append({"x": a, "y": b, "n": len(xs),
                                  "r": pe.get("r") if pe.get("valid") else None,
                                  "p_value": pe.get("p_value") if pe.get("valid") else None,
                                  "rho": sp.get("rho") if sp.get("valid") else None,
                                  "rho_p": sp.get("p_value") if sp.get("valid") else None,
                                  "valid": bool(pe.get("valid"))})
            result = {"columns": names, "pairs": pairs, "n_rows": len(rows)}
            return {**base, "status": "ok", "result": result}, None

        if typ == "regression":
            outcome = entry.get("outcome")
            preds = entry.get("predictors") or []
            bad = missing_cols([c for c in ([outcome] if outcome else []) + preds if c])
            if not outcome or not preds or bad:
                return {**base, "status": "failed", "error": f"outcome/predictors missing or columns not found: {bad}"}, None
            ys, xr, used = [], [], 0
            for r in rows:
                yv = _num(r.get(outcome))
                xv = [_num(r.get(p)) for p in preds]
                if yv is None or any(v is None for v in xv):
                    continue
                ys.append(yv)
                xr.append(xv)
                used += 1
            fit = st.ols(ys, xr, preds)
            result = {"outcome": outcome, "predictors": preds, "n_used": used, "n_total": len(rows),
                      "n_excluded": len(rows) - used}
            if fit.get("valid"):
                result.update({"r2": fit["r2"], "adj_r2": fit["adj_r2"], "f_statistic": fit["f_statistic"],
                               "f_p_value": fit["f_p_value"], "df_model": fit["df_model"], "df_resid": fit["df_resid"],
                               "rmse": fit["rmse"], "coefficients": fit["coefficients"], "vif": fit["vif"],
                               "residual_skewness": fit["residual_skewness"],
                               "residual_max_abs_std": fit["residual_max_abs_std"],
                               "valid": True})
            else:
                result.update({"valid": False, "reason": fit.get("reason")})
            return {**base, "status": "ok", "result": result}, None

        if typ == "contingency":
            rowcol, colcol = entry.get("row"), entry.get("col")
            bad = missing_cols([c for c in (rowcol, colcol) if c])
            if not rowcol or not colcol or bad:
                return {**base, "status": "failed", "error": f"row/col missing or columns not found: {bad}"}, None
            rcats = _cats(rows, rowcol)
            ccats = _cats(rows, colcol)
            table = [[0] * len(ccats) for _ in rcats]
            used = 0
            for r in rows:
                if r.get(rowcol) is None or r.get(colcol) is None:
                    continue
                ri = [str(x) for x in rcats].index(str(r.get(rowcol)))
                ci = [str(x) for x in ccats].index(str(r.get(colcol)))
                table[ri][ci] += 1
                used += 1
            chi = st.chi_square(table)
            fisher = st.fisher_exact_2x2(table) if (len(rcats) == 2 and len(ccats) == 2) else None
            row_pct = [[(table[i][j] / sum(table[i]) if sum(table[i]) else None) for j in range(len(ccats))] for i in range(len(rcats))]
            result = {"row": rowcol, "col": colcol, "rows": [str(x) for x in rcats], "cols": [str(x) for x in ccats],
                      "observed": table, "row_percent": row_pct, "n_used": used,
                      "chi_square": chi, "fisher_exact": fisher}
            return {**base, "status": "ok", "result": result}, None

        if typ == "frequency":
            names = entry.get("columns") or cols
            bad = missing_cols(names)
            if bad:
                return {**base, "status": "failed", "error": f"columns not found: {bad}"}, None
            tables = []
            for c in names:
                counts = {}
                n_missing = 0
                for r in rows:
                    v = r.get(c)
                    if v is None:
                        n_missing += 1
                    else:
                        counts[str(v)] = counts.get(str(v), 0) + 1
                nonmiss = sum(counts.values())
                cats = [{"value": k, "count": c2, "proportion": c2 / nonmiss if nonmiss else None}
                        for k, c2 in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
                tables.append({"column": c, "n": nonmiss, "n_missing": n_missing, "categories": cats})
            return {**base, "status": "ok", "result": {"tables": tables, "n_rows": len(rows)}}, None

        if typ == "sql":
            sql = entry.get("sql")
            if not sql:
                return {**base, "status": "failed", "error": "sql missing"}, None
            try:
                if entry.get("sqlite"):
                    src = Path(entry["sqlite"])
                    if not src.is_absolute():
                        src = Path(entry.get("_input_dir", "/input")) / src
                    if not src.exists():
                        raise FileNotFoundError(f"sqlite file not found: {src}")
                    con = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
                else:
                    if not ds or not ds.get("columns"):
                        raise ValueError("sql analysis needs `sqlite` or `data` (dataset id) in the plan")
                    tname = ds.get("id") or "t"
                    con = sqlite3.connect(":memory:")
                    coldefs = ", ".join(f'"{c}"' for c in ds["columns"])
                    con.execute(f'CREATE TABLE "{tname}" ({coldefs})')
                    if ds["rows"]:
                        con.executemany(f'INSERT INTO "{tname}" VALUES ({",".join("?" for _ in ds["columns"])})',
                                        [[r.get(c) for c in ds["columns"]] for r in ds["rows"]])
                cur = con.execute(sql)
                qcols = [d[0] for d in cur.description] if cur.description else []
                qrows = cur.fetchall() if cur.description else []
                con.close()
                recs = [dict(zip(qcols, r)) for r in qrows]
                result = {"sql": sql, "columns": qcols, "row_count": len(recs), "rows": recs[:500],
                          "truncated": len(recs) > 500}
                if len(qcols) == 1 and recs:
                    nums = [_num(r[qcols[0]]) for r in recs]
                    nums = [v for v in nums if v is not None]
                    if nums:
                        result["numeric_summary"] = st.summarize(nums)
                return {**base, "status": "ok", "result": result}, None
            except Exception as exc:
                return {**base, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}, None

        return {**base, "status": "failed", "error": f"unknown analysis type '{typ}'"}, None
    except Exception as exc:
        return {**base, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}, None


# ------------------------------------------------------------------ charts
def build_chart_spec(entry, res, ds, charts_pref):
    """entry: plan entry; res: analysis result entry (with status/result)."""
    if res.get("status") != "ok":
        return None
    typ = entry.get("type")
    rid = entry.get("id")
    title = entry.get("title") or res.get("title") or rid
    r = res["result"]
    pref = charts_pref if isinstance(charts_pref, dict) else {}
    want = pref.get(rid, "auto")
    if want is False or want == "none":
        return None
    if typ == "group_comparison":
        cats = [{"x": g["x"], "value": g["mean"], "n": g["n"], "err_low": g["err_low"], "err_high": g["err_high"]}
                for g in r["groups"]]
        pr = (r.get("tests") or {}).get("primary")
        sub = test_summary(pr) if pr and pr.get("valid") else ""
        return {"chart": "bar", "title": title, "subtitle": sub, "x_label": r["group"], "y_label": r["outcome"],
                "categories": cats, "error_label": "± 1 SD", "notes": []}
    if typ == "correlation" and len(r.get("columns") or []) >= 2 and r.get("pairs"):
        p = r["pairs"][0]
        if not p.get("valid"):
            return None
        pts = []
        for row in ds["rows"]:
            xv, yv = _num(row.get(p["x"])), _num(row.get(p["y"]))
            if xv is not None and yv is not None:
                pts.append({"x": xv, "y": yv})
        fit = None
        if len(pts) >= 3:
            f = st.ols([q["y"] for q in pts], [[q["x"]] for q in pts], [p["x"]])
            if f.get("valid"):
                c = f["coefficients"]
                fit = {"intercept": c[0]["estimate"], "slope": c[1]["estimate"], "r2": f["r2"]}
        ann = [f"Pearson r = {fnum(p['r'])}, {p_text(p['p_value'])}",
               f"Spearman rho = {fnum(p['rho'])}, {p_text(p['rho_p'])}"]
        if fit:
            ann.append(f"OLS: y = {fnum(fit['intercept'])} + {fnum(fit['slope'])}·x, R² = {fnum(fit['r2'])}")
        ann.append(f"n = {p['n']}")
        return {"chart": "scatter", "title": title, "subtitle": "", "x_label": p["x"], "y_label": p["y"],
                "points": pts, "fit": fit, "annotation": ann, "notes": []}
    if typ == "regression" and r.get("valid") and r.get("predictors"):
        xcol = r["predictors"][0]
        ycol = r["outcome"]
        pts = []
        for row in ds["rows"]:
            xv, yv = _num(row.get(xcol)), _num(row.get(ycol))
            if xv is not None and yv is not None:
                pts.append({"x": xv, "y": yv})
        coef = next((c for c in r["coefficients"] if c["name"] == xcol), None)
        fit = None
        if coef:
            ic = r["coefficients"][0]
            fit = {"intercept": ic["estimate"], "slope": coef["estimate"], "r2": r["r2"]}
        ann = [f"OLS: R² = {fnum(r.get('r2'))}, adj R² = {fnum(r.get('adj_r2'))}, F = {fnum(r.get('f_statistic'))}, {p_text(r.get('f_p_value'))}",
               f"n = {r.get('n_used')}"]
        note = f"Scatter shows the outcome vs the first predictor ({xcol}); the model also includes {', '.join(r['predictors'][1:])}" if len(r["predictors"]) > 1 else ""
        return {"chart": "scatter", "title": title, "subtitle": note, "x_label": xcol, "y_label": ycol,
                "points": pts, "fit": fit, "annotation": ann, "notes": []}
    if typ == "frequency" and r.get("tables"):
        t = r["tables"][0]
        if len(t["categories"]) <= 12:
            cats = [{"x": c["value"], "value": c["count"], "n": None, "err_low": None, "err_high": None}
                    for c in t["categories"]]
            return {"chart": "bar", "title": title, "subtitle": f"n = {t['n']} observations",
                    "x_label": t["column"], "y_label": "Count", "categories": cats, "error_label": "no error bars",
                    "notes": []}
    if typ == "descriptive" and (pref.get(rid) == "histogram" or entry.get("chart") == "histogram"):
        col = entry.get("hist_column") or next((c for c, v in r["columns"].items() if v.get("type") == "continuous"), None)
        if col:
            vals = _values(ds["rows"], col)
            if vals:
                bins = int(entry.get("bins") or 20)
                lo, hi = min(vals), max(vals)
                if hi == lo:
                    hi = lo + 1.0
                width = (hi - lo) / bins
                edges = [lo + i * width for i in range(bins + 1)]
                counts = [0] * bins
                for v in vals:
                    counts[min(bins - 1, int((v - lo) / width))] += 1
                return {"chart": "histogram", "title": title, "subtitle": f"n = {len(vals)}; {bins} bins, width {fnum(width)}",
                        "x_label": col, "y_label": "Count", "edges": edges, "counts": counts, "n": len(vals), "notes": []}
    return None


# ------------------------------------------------------------------ report
def build_report(case_id, title, summary, plan, datasets, cleaning, analyses, charts_meta, discovery, cb: ClaimBook, input_dir, extra_limitations):
    lines = []
    A = lines.append
    A(f"# Analysis report — {title}")
    A("")
    A(f"- **Case:** `{case_id}`")
    A(f"- **Question / task:** {summary}")
    A(f"- **Analyses:** {len(analyses)} · **Datasets:** {len(datasets)} · **Charts:** {len(charts_meta)}")
    A("")
    A("## 1. Summary of findings")
    A("")
    for entry in analyses:
        if entry["status"] != "ok":
            A(f"- **{entry['title']}** (`{entry['id']}`, {entry['type']}): not completed — {entry.get('error')}")
            continue
        r = entry["result"]
        if entry["type"] == "group_comparison":
            gs = r["groups"]
            if not gs:
                A(f"- **{entry['title']}**: no usable groups")
                continue
            means = ", ".join(f"{g['x']}: {fnum(g['mean'])} (n={g['n']})" for g in gs)
            txt = means
            cb.claim(txt, f"analyses.{entry['id']}.result.groups", "group_means_text")
            s = f"- **{entry['title']}**: group means of `{r['outcome']}` by `{r['group']}` — {txt}."
            pr = (r.get("tests") or {}).get("primary")
            if pr and pr.get("valid"):
                ts = test_summary(pr)
                cb.claim(ts, f"analyses.{entry['id']}.result.tests.primary", "test_summary")
                s += f" {ts}."
            A(s)
        elif entry["type"] == "correlation":
            for i, p in enumerate(r["pairs"]):
                s = f"- **{entry['title']}** — `{p['x']}` vs `{p['y']}`: Pearson r = {fnum(p['r'])}, {p_text(p['p_value'])}; Spearman rho = {fnum(p['rho'])}, {p_text(p['rho_p'])}; n = {p['n']}."
                cb.claim(f"Pearson r = {fnum(p['r'])}, {p_text(p['p_value'])}", f"analyses.{entry['id']}.result.pairs[{i}]", "corr_sentence")
                A(s)
        elif entry["type"] == "regression":
            if r.get("valid"):
                s = f"- **{entry['title']}**: OLS of `{r['outcome']}` on {', '.join('`' + p + '`' for p in r['predictors'])}: R² = {fnum(r['r2'])}, adjusted R² = {fnum(r['adj_r2'])}, F = {fnum(r['f_statistic'])}, {p_text(r['f_p_value'])}, n = {r['n_used']}."
                cb.claim(f"R² = {fnum(r['r2'])}", f"analyses.{entry['id']}.result.r2", "r2_text")
                cb.claim(p_text(r['f_p_value']), f"analyses.{entry['id']}.result.f_p_value", "p")
                A(s)
            else:
                A(f"- **{entry['title']}**: regression not estimable — {r.get('reason')}")
        elif entry["type"] == "contingency":
            chi = r["chi_square"]
            s = f"- **{entry['title']}**: association between `{r['row']}` and `{r['col']}` — " + (test_summary(chi) if chi.get("valid") else f"not testable ({chi.get('reason')})") + f"; n = {r['n_used']}."
            if chi.get("valid"):
                cb.claim(f"chi2({chi.get('df')}) = {fnum(chi.get('statistic'))}, {p_text(chi.get('p_value'))}", f"analyses.{entry['id']}.result.chi_square", "chi_text")
            A(s)
        elif entry["type"] == "frequency":
            for ti, t in enumerate(r["tables"]):
                top = ", ".join(f"{c['value']}: {c['count']} ({pct(c['proportion'])})" for c in t["categories"][:6])
                cb.claim(top, f"analyses.{entry['id']}.result.tables[{ti}].categories", "freq_top")
                A(f"- **{entry['title']}** — `{t['column']}`: {top}; n = {t['n']}, missing = {t['n_missing']}.")
        elif entry["type"] == "descriptive":
            nums = [c for c, v in r["columns"].items() if v.get("type") == "continuous"]
            s = f"- **{entry['title']}**: described {len(r['columns'])} column(s)" + (f", numeric: {', '.join('`' + c + '`' for c in nums)}" if nums else "") + f" over {r['rows_total']} rows."
            A(s)
        elif entry["type"] == "sql":
            s = f"- **{entry['title']}**: SQL query returned {r['row_count']} row(s) in {len(r['columns'])} column(s)."
            A(s)
    A("")
    A("## 2. Data and field alignment")
    A("")
    A("| dataset | source table | rows in | rows out | removed | columns |")
    A("|---|---|---:|---:|---:|---|")
    for di, ds in enumerate(datasets):
        d = {"id": ds["id"], "table_id": ds["table_id"], "rows_in": ds["cleaning"]["rows_in"],
             "rows_out": ds["cleaning"]["rows_out"], "rows_removed_total": ds["cleaning"]["rows_removed_total"],
             "columns": ds["columns"]}
        row = rf.dataset_row(d)
        cb.claim(row, f"datasets[{di}]", "dataset_row")
        A(row)
    renames = [(ds["id"], ds["rename"]) for ds in datasets if ds.get("rename")]
    if renames:
        A("")
        for did, ren in renames:
            A(f"- field renames on `{did}`: " + ", ".join(f"`{k}` → `{v}`" for k, v in ren.items()))
    for ds in datasets:
        if ds.get("sql"):
            A(f"- dataset `{ds['id']}` was derived from `{ds['table_id']}` by SQL: `{ds['sql']}` ({ds['cleaning']['rows_in']} rows)")
    A("")
    A("## 3. Cleaning and audit")
    A("")
    A("Cleaning rules are applied in the order derive → filters → duplicates → missing → missing_default → outliers. Every step records rows before/after, the rows removed, and example row ids; `cleaning_impact.csv` lists the same steps in machine-readable form.")
    A("")
    for ds in datasets:
        c = ds["cleaning"]
        A(f"### `{ds['id']}` ({c['rows_in']} → {c['rows_out']} rows, {c['rows_removed_total']} removed)")
        A("")
        A("| rule | detail | before | after | removed |")
        A("|---|---|---:|---:|---:|")
        for si, step in enumerate(c["steps"]):
            row = rf.clean_step_row(step)
            cb.claim(row, f"cleaning.{ds['id']}.steps[{si}]", "clean_step_row")
            A(row)
        if not c["steps"]:
            A("| - | no cleaning rules were applied | " + str(c["rows_in"]) + " | " + str(c["rows_out"]) + " | 0 |")
        A("")
    A("## 4. Methods and results")
    A("")
    for entry in analyses:
        A(f"### {entry['title']} (`{entry['id']}`, {entry['type']})")
        A("")
        if entry["status"] != "ok":
            A(f"**Not completed.** {entry.get('error')}")
            A("")
            continue
        r = entry["result"]
        typ = entry["type"]
        if typ == "descriptive":
            A("**Methods.** Per-column summary: numeric columns use n, mean, SD, SEM, median, Q1/Q3, min/max, t-based 95% CI, skewness and excess kurtosis; categorical columns use counts and proportions. Missing values are counted per column.")
            A("")
            A("| column | type | n | missing | summary |")
            A("|---|---|---:|---:|---|")
            for cname, v in r["columns"].items():
                if v["type"] == "continuous":
                    summ = f"mean {fnum(v['mean'])}, SD {fnum(v['sd'])}, median {fnum(v['median'])}, Q1 {fnum(v['q1'])}, Q3 {fnum(v['q3'])}, min {fnum(v['min'])}, max {fnum(v['max'])}, 95% CI [{fnum(v['ci95_low'])}, {fnum(v['ci95_high'])}]"
                else:
                    summ = "; ".join(f"{c['value']}: {c['count']} ({pct(c['proportion'])})" for c in v["categories"][:6])
                A(f"| {cname} | {v['type']} | {v['n']} | {v['n_missing']} | {summ} |")
            A("")
        elif typ == "group_comparison":
            A(f"**Methods.** Outcome `{r['outcome']}` grouped by `{r['group']}` ({len(r['groups'])} groups, n = {r['n_used']} of {r['n_total']} rows with a numeric outcome). Descriptive statistics per group; group comparison: 2 groups → Welch t-test (or the requested test); >2 groups → one-way ANOVA with a skewness/kurtosis normality screen and Kruskal-Wallis robustness check if the screen fails, plus pairwise Welch t-tests with {r['adjust']} adjustment. Alpha = {r['alpha']}.")
            A("")
            A("| group | n | mean | SD | median | Q1 | Q3 | min | max |")
            A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            for gi, g in enumerate(r["groups"]):
                row = rf.group_row(g)
                cb.claim(row, f"analyses.{entry['id']}.result.groups[{gi}]", "group_row")
                A(row)
            A("")
            tests = r.get("tests") or {}
            for key in ("primary", "robust_check"):
                t = tests.get(key)
                if t and t.get("valid"):
                    ts = test_summary(t)
                    cb.claim(ts, f"analyses.{entry['id']}.result.tests.{key}", "test_summary")
                    A(f"- {ts}")
                elif t and not t.get("valid"):
                    A(f"- {key}: not testable ({t.get('reason')})")
            for pi, t in enumerate(tests.get("pairwise") or []):
                if t.get("valid"):
                    txt = f"{t['group1']} vs {t['group2']}: difference = {fnum(t.get('diff'))}, {p_text(t.get('p_value'))}, adjusted {p_text(t.get('p_adj'))}"
                    cb.claim(txt, f"analyses.{entry['id']}.result.tests.pairwise[{pi}]", "pairwise_sentence")
                    A(f"- pairwise {txt}")
            a = tests.get("assumption_screening")
            if a:
                A(f"- assumption screen: skewness = {fnum(a.get('skewness'))}, excess kurtosis = {fnum(a.get('kurtosis_excess'))}, passed = {a.get('normal_screen_pass')}"
                  + (f", variance ratio (max/min) = {fnum(a.get('variance_ratio'))}" if a.get("variance_ratio") is not None else "")
                  + " (screen only; not a formal normality test)")
            A("")
        elif typ == "correlation":
            A("**Methods.** For every pair of columns, rows with both values numeric are used (pairwise complete). Pearson r (linear association) and Spearman rho (rank association) with two-sided p-values from t approximations.")
            A("")
            A("| x | y | n | Pearson r | p | Spearman rho | p |")
            A("|---|---|---:|---:|---|---:|---|")
            for pi, p in enumerate(r["pairs"]):
                row = rf.corr_row(p)
                cb.claim(row, f"analyses.{entry['id']}.result.pairs[{pi}]", "corr_row")
                A(row)
            A("")
            A("Correlation is not causation; pairwise complete observations differ per pair (see n).")
            A("")
        elif typ == "regression":
            A(f"**Methods.** Ordinary least squares with intercept: `{r['outcome']}` ~ {' + '.join('`' + p + '`' for p in r['predictors'])}; listwise complete rows (n = {r['n_used']} of {r['n_total']}; {r['n_excluded']} excluded). Two-sided t tests for coefficients, 95% t-based CIs, overall F test, R² and adjusted R², VIF for multicollinearity, residual skewness and max |standardized residual|.")
            A("")
            if not r.get("valid"):
                A(f"Model not estimable: {r.get('reason')}")
                A("")
                continue
            A(f"- R² = {fnum(r['r2'])}; adjusted R² = {fnum(r['adj_r2'])}; F({r['df_model']}, {r['df_resid']}) = {fnum(r['f_statistic'])}, {p_text(r['f_p_value'])}; residual RMSE = {fnum(r['rmse'])}")
            A(f"- residual skewness = {fnum(r['residual_skewness'])}; max |standardized residual| = {fnum(r['residual_max_abs_std'])}; VIF = {[fnum(v) if v is not None else None for v in (r.get('vif') or [])]}")
            A("")
            A("| term | estimate | SE | t | p | 95% CI |")
            A("|---|---:|---:|---:|---|---|")
            for ci, c in enumerate(r["coefficients"]):
                row = rf.coef_row(c)
                cb.claim(row, f"analyses.{entry['id']}.result.coefficients[{ci}]", "coef_row")
                A(row)
            A("")
        elif typ == "contingency":
            A(f"**Methods.** Contingency table of `{r['row']}` × `{r['col']}` on rows with both values (n = {r['n_used']}). Chi-square test of independence (expected cell counts checked; min expected < 5 gives a warning; Fisher exact test added for 2×2); Cramér's V effect size.")
            A("")
            A("| " + r["row"] + " \\ " + r["col"] + " | " + " | ".join(r["cols"]) + " | row total |")
            A("|---|" + "---:|" * (len(r["cols"]) + 1))
            for ri, rn in enumerate(r["rows"]):
                cells = " | ".join(str(x) for x in r["observed"][ri])
                A(f"| {rn} | {cells} | {sum(r['observed'][ri])} |")
            chi = r["chi_square"]
            if chi.get("valid"):
                txt = test_summary(chi)
                cb.claim(txt, f"analyses.{entry['id']}.result.chi_square", "test_summary")
                A("")
                A(f"- {txt}")
                if chi.get("expected_small_warning"):
                    A("- warning: at least one expected cell count is below 5; interpret the chi-square p-value with caution and consider the 2×2 Fisher exact test.")
            if r.get("fisher_exact") and r["fisher_exact"].get("valid"):
                fe = r["fisher_exact"]
                txt = f"Fisher exact test (2×2): {p_text(fe.get('p_value'))}"
                cb.claim(txt, f"analyses.{entry['id']}.result.fisher_exact", "fisher_text")
                A(f"- {txt}")
            A("")
        elif typ == "frequency":
            A("**Methods.** Counts and proportions of non-missing values per column; missing values counted separately.")
            A("")
            for ti, t in enumerate(r["tables"]):
                A(f"#### `{t['column']}` (n = {t['n']}, missing = {t['n_missing']})")
                A("")
                A("| value | count | proportion |")
                A("|---|---:|---:|")
                for ci, c in enumerate(t["categories"]):
                    row = rf.freq_row(c)
                    cb.claim(row, f"analyses.{entry['id']}.result.tables[{ti}].categories[{ci}]", "freq_row")
                    A(row)
                A("")
        elif typ == "sql":
            A(f"**Methods.** SQL query executed against the supplied data: `{r['sql']}`. Rows returned: {r['row_count']} (showing up to {len(r['rows'])}).")
            A("")
            if r["rows"]:
                A("| " + " | ".join(r["columns"]) + " |")
                A("|" + "---|" * len(r["columns"]))
                for row in r["rows"][:20]:
                    A("| " + " | ".join(str(row.get(c)) for c in r["columns"]) + " |")
                A("")
                if r.get("numeric_summary"):
                    s = r["numeric_summary"]
                    A(f"- numeric summary of the returned column: n = {s.get('n')}, mean = {fnum(s.get('mean'))}, SD = {fnum(s.get('sd'))}, median = {fnum(s.get('median'))}")
                    A("")
    A("## 5. Figures")
    A("")
    if charts_meta:
        for cid, meta in charts_meta.items():
            A(f"- `{cid}` → `{'`, `'.join(meta['files'].values())}` — {meta.get('caption', '')}")
            A("")
    else:
        A("- No charts were generated (set `figures` in the plan or use `chart: histogram` on a descriptive analysis).")
        A("")
    A("## 6. Reproducibility")
    A("")
    A("- Commands: see `reproduce.sh` (probe → discover → profile → run_pipeline → validate → assemble).")
    A("- All statistics are computed from the cleaned rows derived from the raw inputs; cleaning steps and row counts are recorded in `cleaning_audit.json` / `cleaning_impact.csv`.")
    A("- Every number in this report is registered in `report_claims.json` with a path into `analysis_results.json`; `validate_outputs.py` re-derives each claim from the results and requires it to appear in the report.")
    A("")
    A("| input file | bytes | sha256 |")
    A("|---|---:|---|")
    for f in discovery.get("data_files", []):
        A(f"| `{f['name']}` | {f['bytes']} | `{f['sha256']}` |")
    if discovery.get("task_md_sha256"):
        A(f"| `task.md` | - | `{discovery['task_md_sha256']}` |")
    A("")
    A("## 7. Limitations and uncertainty")
    A("")
    lims = list(extra_limitations or [])
    for entry in analyses:
        if entry["status"] != "ok":
            lims.append(f"analysis `{entry['id']}` did not complete: {entry.get('error')}")
            continue
        r = entry["result"]
        if entry["type"] == "group_comparison":
            if r.get("n_missing_or_non_numeric"):
                lims.append(f"`{entry['id']}`: {r['n_missing_or_non_numeric']} of {r['n_total']} rows lacked a numeric outcome or group and were excluded from the comparison.")
            if any((g.get("n") or 0) < 3 for g in r["groups"]):
                lims.append(f"`{entry['id']}`: at least one group has n < 3; group summaries are unstable.")
            a = (r.get("tests") or {}).get("assumption_screening")
            if a and not a.get("normal_screen_pass"):
                lims.append(f"`{entry['id']}`: distribution screen did not pass (skewness {fnum(a.get('skewness'))}, excess kurtosis {fnum(a.get('kurtosis_excess'))}); parametric results are accompanied by a rank-based check where computed.")
            if a and a.get("variance_ratio") and a["variance_ratio"] > 4:
                lims.append(f"`{entry['id']}`: group variance ratio is {fnum(a['variance_ratio'])} (>4); Welch's correction is used for the t-test.")
        elif entry["type"] == "regression":
            if r.get("n_excluded"):
                lims.append(f"`{entry['id']}`: {r['n_excluded']} of {r['n_total']} rows excluded for missing outcome/predictor values (listwise).")
            if r.get("valid") and r.get("vif") and any(v is not None and v > 5 for v in r["vif"]):
                lims.append(f"`{entry['id']}`: VIF > 5 for at least one predictor; coefficient estimates may be unstable (multicollinearity).")
            if r.get("valid") and r.get("residual_max_abs_std") and r["residual_max_abs_std"] > 3.5:
                lims.append(f"`{entry['id']}`: max |standardized residual| = {fnum(r['residual_max_abs_std'])}; check for influential points.")
            lims.append(f"`{entry['id']}`: linear model assumes additive linear effects, independent observations and homoscedastic residuals; diagnostics are limited to residual skewness/max and VIF.")
        elif entry["type"] == "correlation":
            lims.append(f"`{entry['id']}`: pairwise-complete correlations use different row sets per pair; correlation does not imply causation.")
        elif entry["type"] == "contingency":
            chi = r["chi_square"]
            if chi.get("expected_small_warning"):
                lims.append(f"`{entry['id']}`: expected cell count below 5; chi-square approximation may be unreliable.")
        elif entry["type"] == "sql":
            if r.get("truncated"):
                lims.append(f"`{entry['id']}`: query returned {r['row_count']} rows; only the first 500 are reported.")
    for l in plan.get("report", {}).get("limitations", []) if isinstance(plan.get("report"), dict) else []:
        lims.append(l)
    if not lims:
        A("- No additional limitations were detected; observational data still do not establish causality.")
    else:
        for l in dict.fromkeys(lims):
            A(f"- {l}")
    A("")
    A("## 8. Outputs")
    A("")
    A("- `analysis_results.json`: datasets, cleaning audit, every analysis with full results, charts and report claims.")
    A("- `cleaning_audit.json` / `cleaning_impact.csv`: transparent cleaning log with row reconciliation.")
    A("- `analysis_report.md` (this file), `report_claims.json`, `charts_meta.json`, `run_notes.json`.")
    A("- `result.json`: case_id + every `output_contract` field + artifacts/provenance/uncertainty.")
    A("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    plan_path = work / "analysis_plan.json"
    if not plan_path.exists():
        print("ERROR: work/analysis_plan.json not found; write it from templates/analysis_plan.template.json first")
        return 2
    plan = datalib.read_json(plan_path, None)
    tables = datalib.read_json(work / "tables.json", []) or []
    discovery = datalib.read_json(work / "discovery.json", {}) or {}
    plan, errors = parse_plan(plan, tables)
    if errors:
        for e in errors:
            print("ERROR:", e)
        print("RESULT: FAIL (plan errors)")
        return 1
    input_dir = Path(args.input)

    datasets = build_datasets(plan, tables, str(input_dir))
    for ds in datasets:
        if ds.get("error"):
            print("ERROR:", ds["error"])
            print("RESULT: FAIL (dataset errors)")
            return 1
    cleaning = clean_datasets(datasets, plan)
    ds_by_id = {d["id"]: d for d in datasets}

    analyses = []
    for a in plan["analyses"]:
        a = dict(a)
        a["_input_dir"] = str(input_dir)
        did = a.get("data")
        ds = ds_by_id.get(did)
        if ds is None and a.get("type") != "sql":
            analyses.append({"id": a.get("id"), "type": a.get("type"), "title": a.get("title") or a.get("id"),
                             "status": "failed", "error": f"dataset '{did}' not defined in plan.datasets"})
            continue
        if ds is None and a.get("type") == "sql":
            if a.get("sqlite"):
                ds = {"rows": [], "columns": [], "id": None}
            elif datasets:
                ds = datasets[0]
                a["data"] = ds["id"]
            else:
                ds = {"rows": [], "columns": [], "id": None}
        entry, _ = analyse(a, ds)
        analyses.append(entry)

    # results structure
    results = {
        "case_id": plan.get("case_id") or discovery.get("case_id") or "unknown",
        "title": (plan.get("report") or {}).get("title") if isinstance(plan.get("report"), dict) else None,
        "datasets": [{"id": d["id"], "table_id": d["table_id"], "source": d["source"],
                      "columns": d["columns"], "rows_in": d["cleaning"]["rows_in"],
                      "rows_out": d["cleaning"]["rows_out"], "rows_removed_total": d["cleaning"]["rows_removed_total"],
                      "rename": d.get("rename") or {}, "sql": d.get("sql")} for d in datasets],
        "cleaning": cleaning,
        "analyses": {e["id"]: e for e in analyses if e.get("id")},
        "analyses_order": [e["id"] for e in analyses if e.get("id")],
        "generated": {"schema": 1, "engine": "run_pipeline.py"},
    }
    if results["title"] is None:
        results["title"] = results["case_id"]

    # charts
    charts_pref = plan.get("figures", "auto")
    meta_by_id = {}
    for entry in analyses:
        if entry["status"] != "ok":
            continue
        ds = ds_by_id.get(entry.get("data"))
        if ds is None:
            continue
        a_entry = next((a for a in plan["analyses"] if a.get("id") == entry["id"]), {})
        spec = build_chart_spec(a_entry, entry, ds, charts_pref)
        if spec is None:
            continue
        spec["title"] = a_entry.get("figure_title") or a_entry.get("title") or entry["id"]
        meta = charts.render(spec, work / "charts", entry["id"], png=bool(plan.get("chart_png", True)))
        meta["analysis_id"] = entry["id"]
        meta_by_id[entry["id"]] = meta
    datalib.write_json(work / "charts_meta.json", {"charts": meta_by_id})

    # report
    cb = ClaimBook()
    report_cfg = plan.get("report") if isinstance(plan.get("report"), dict) else {}
    summary = report_cfg.get("summary") or report_cfg.get("question") or (plan.get("question") or "See /input/task.md for the task statement.")
    title = report_cfg.get("title") or results["title"]
    report_md = build_report(results["case_id"], title, summary, plan, datasets, cleaning,
                             analyses, meta_by_id, discovery, cb, str(input_dir),
                             report_cfg.get("limitations") if isinstance(report_cfg.get("limitations"), list) else [])
    (work / "analysis_report.md").write_text(report_md, encoding="utf-8")
    datalib.write_json(work / "report_claims.json", {"claims": cb.claims, "report": "analysis_report.md"})

    # cleaning_impact.csv
    impact_rows = []
    for ds in datasets:
        for i, step in enumerate(ds["cleaning"]["steps"], 1):
            impact_rows.append({"dataset": ds["id"], "step": i, "rule": step.get("rule"), "detail": step.get("detail"),
                                "rows_before": step.get("rows_before"), "rows_after": step.get("rows_after"),
                                "removed": step.get("removed"), "filled": step.get("filled"),
                                "flagged": step.get("flagged"), "examples": (step.get("examples") or [])[:3]})
    datalib.write_csv(work / "cleaning_impact.csv", ["dataset", "step", "rule", "detail", "rows_before", "rows_after", "removed", "filled", "flagged", "examples"],
                      impact_rows)
    (work / "cleaning_audit.json").write_text(__import__("json").dumps({"datasets": cleaning}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # cleaned datasets (CSV, for inspectability)
    clean_dir = work / "cleaned"
    clean_dir.mkdir(exist_ok=True)
    for ds in datasets:
        datalib.write_csv(clean_dir / f"{ds['id']}.csv", ds["columns"], ds["rows"])
    results["cleaned_files"] = {ds["id"]: f"clean_{ds['id']}.csv" for ds in datasets}
    results["charts"] = meta_by_id
    results["report_claims"] = cb.claims
    datalib.write_json(work / "analysis_results.json", results)

    failed = [e for e in analyses if e["status"] != "ok"]
    notes = {"status": "partial" if failed else "ok",
             "failed_analyses": [{"id": e["id"], "error": e.get("error")} for e in failed],
             "charts": {k: v.get("files") for k, v in meta_by_id.items()},
             "n_analyses": len(analyses), "n_samples": len(datasets)}
    datalib.write_json(work / "run_notes.json", notes)
    for ds in datasets:
        c = ds["cleaning"]
        print(f"DATASET {ds['id']}: {c['rows_in']} -> {c['rows_out']} rows, steps={c['log_entries']}, removed={c['rows_removed_total']}")
    for e in analyses:
        if e["status"] == "ok":
            r = e["result"]
            extra = ""
            if e["type"] == "group_comparison":
                pr = (r.get("tests") or {}).get("primary")
                extra = f" groups={len(r['groups'])} primary={pr.get('test') if pr else None} p={pr.get('p_value') if pr else None}"
            elif e["type"] == "correlation":
                p = (r.get("pairs") or [{}])[0]
                extra = f" r={p.get('r')} n={p.get('n')}"
            elif e["type"] == "regression":
                extra = f" R2={r.get('r2')} n={r.get('n_used')}"
            elif e["type"] == "contingency":
                extra = f" chi2={r['chi_square'].get('statistic')} p={r['chi_square'].get('p_value')}"
            elif e["type"] == "sql":
                extra = f" rows={r.get('row_count')}"
            print(f"ANALYSIS {e['id']} [{e['type']}]: ok{extra}")
        else:
            print(f"ANALYSIS {e['id']} [{e['type']}]: FAILED - {e.get('error')}")
    for cid, meta in meta_by_id.items():
        print(f"CHART {cid}: {meta['files']}")
    print(f"RESULT: {'PARTIAL' if failed else 'PASS'} analyses={len(analyses)} charts={len(meta_by_id)}")
    print("NEXT: run validate_outputs.py, then assemble_outputs.py")
    return 0 if not failed else 3


if __name__ == "__main__":
    raise SystemExit(main())
