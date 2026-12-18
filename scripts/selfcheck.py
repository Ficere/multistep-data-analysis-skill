#!/usr/bin/env python3
"""selfcheck -- end-to-end synthetic test of the multistep-data-analysis skill.

Builds a synthetic study (91-row CSV with missing value, duplicate row and CJK
column name + a 40-row SQLite table), writes an analysis plan with cleaning,
descriptive, group comparison, correlation, regression, contingency, frequency
and SQL analyses, runs the documented pipeline, then checks numbers,
reproducibility, negative cases and failure paths.

Usage: python3 scripts/selfcheck.py --work /tmp/analysis-selfcheck
Expected final line: RESULT: PASS (N/N checks)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
TOTAL = 0
PASSED = 0
FAILS = []


def check(cond, msg):
    global TOTAL, PASSED
    TOTAL += 1
    if cond:
        PASSED += 1
        print(f"  ok   {msg}")
    else:
        FAILS.append(msg)
        print(f"  FAIL {msg}")


def run(cmd, expect_ok=True):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if expect_ok and p.returncode != 0:
        print("  command failed:", " ".join(map(str, cmd)))
        print(p.stdout[-2500:])
        print(p.stderr[-2500:])
    return p


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def make_input(inp):
    inp.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(7)
    rows = []
    for age in (7, 28, 90):
        for i in range(30):
            cement = rnd.uniform(140, 540)
            strength = 20 + 0.06 * cement + 0.11 * age + rnd.gauss(0, 6)
            rows.append({"Cement (kg/m3)": round(cement, 1), "Curing age (days)": age,
                         "Compressive strength (MPa)": round(strength, 2), "混合类型": rnd.choice(["A", "B"])})
    rows[3]["Compressive strength (MPa)"] = ""
    rows.append(dict(rows[0]))
    cols = list(rows[0].keys())
    with open(inp / "concrete.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    con = sqlite3.connect(inp / "study.sqlite")
    con.execute("CREATE TABLE samples (id INTEGER, grp TEXT, value REAL)")
    con.executemany("INSERT INTO samples VALUES (?,?,?)",
                    [(i, "ctl" if i % 2 else "trt", round(rnd.gauss(10 if i % 2 else 12, 2), 2)) for i in range(40)])
    con.commit()
    con.close()
    case = {"case_id": "SYN-ANALYSIS-01",
            "question": "How does compressive strength vary with curing age and cement content?",
            "output_contract": {"report": "analysis_report.md", "figure": "figure.svg",
                                "stats": "stats.json", "code": "reproduce.sh", "audit": "analysis_audit.md"}}
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "task.md").write_text("# Task\nAnalyse the concrete study: clean the data transparently, compare strength across curing ages, relate cement content to strength, fit a regression, and report everything with reproducible numbers.\n", encoding="utf-8")


def make_plan(bad_sql=False, extra_contract=False):
    analyses = [
        {"id": "q1", "type": "descriptive", "data": "concrete", "columns": ["cement", "age", "strength", "mix"],
         "title": "Data overview", "chart": "histogram", "hist_column": "strength", "bins": 12},
        {"id": "q2", "type": "group_comparison", "data": "concrete", "outcome": "strength", "group": "age",
         "title": "Strength by curing age"},
        {"id": "q3", "type": "correlation", "data": "concrete", "columns": ["cement", "strength", "age"],
         "title": "Correlations with strength"},
        {"id": "q4", "type": "regression", "data": "concrete", "outcome": "strength",
         "predictors": ["cement", "age"], "title": "Predicting strength from cement and age"},
        {"id": "q5", "type": "contingency", "data": "concrete", "row": "age", "col": "mix",
         "title": "Age vs mix composition"},
        {"id": "q6", "type": "frequency", "data": "concrete", "columns": ["age", "mix"], "title": "Counts"},
        {"id": "q7", "type": "sql", "data": "concrete",
         "sql": "SELECT age, AVG(strength) AS mean_strength, COUNT(*) AS n FROM concrete GROUP BY age ORDER BY age",
         "title": "Mean strength by age (SQL)"},
        {"id": "q8", "type": "group_comparison", "data": "samples", "outcome": "value", "group": "grp",
         "title": "Control vs treatment"},
    ]
    if bad_sql:
        analyses.append({"id": "q9", "type": "sql", "data": "concrete", "sql": "SELECT nope FROM missing_table",
                         "title": "Broken SQL"})
    plan = {
        "datasets": [
            {"id": "concrete", "table": "concrete.csv",
             "rename": {"混合类型": "mix", "Cement (kg/m3)": "cement", "Curing age (days)": "age",
                        "Compressive strength (MPa)": "strength"}},
            {"id": "samples", "table": "study.sqlite:samples"},
        ],
        "cleaning": {
            "concrete": {
                "missing": [{"column": "strength", "action": "drop_rows"}],
                "missing_default": "keep",
                "duplicates": [{"action": "drop_exact", "keys": ["cement", "age", "strength", "mix"], "keep": "first"}],
                "outliers": [{"column": "strength", "method": "iqr", "k": 3.0, "action": "flag"}],
                "derive": [{"name": "age_months", "expr": "age / 30"}],
            },
            "samples": {"filters": [{"column": "id", "op": ">=", "value": 5}]},
        },
        "analyses": analyses,
        "report": {"title": "Synthetic concrete study",
                   "summary": "How does compressive strength vary with curing age and cement content, and what predicts it?",
                   "limitations": ["Synthetic demo data (not an official case); no causal claim."]},
        "figures": "auto",
    }
    if extra_contract:
        plan["output_contract_map"] = {}
    return plan


def write_plan(work, plan):
    (work / "analysis_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/analysis-selfcheck")
    args = ap.parse_args()
    work = Path(args.work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    out = work / "output"
    make_input(inp)
    py = sys.executable
    S = lambda name: str(SCRIPTS / name)

    print("== Step 0: probe / discover / profile")
    p = run([py, S("probe_env.py"), "--work", str(work)])
    check(p.returncode == 0 and (work / "env.json").exists(), "probe_env writes env.json")
    p = run([py, S("discover_case.py"), "--input", str(inp), "--work", str(work)])
    disc = json.loads((work / "discovery.json").read_text())
    check(disc["case_id"] == "SYN-ANALYSIS-01", "case_id read from case.json")
    ids = {t["id"] for t in disc["tables"]}
    check("concrete.csv" in ids and "study.sqlite:samples" in ids, "CSV and SQLite tables discovered")
    p = run([py, S("profile_data.py"), "--work", str(work)])
    prof = json.loads((work / "data_profile.json").read_text())["tables"]
    cprof = next(t for t in prof if t["id"] == "concrete.csv")
    miss = {c["name"]: c["n_missing"] for c in cprof["columns"]}
    check(miss.get("Compressive strength (MPa)") == 1 and cprof["exact_duplicate_rows"] == 1,
          "profile counts the missing value and exact duplicate row")
    check(any(c["name"] == "混合类型" for c in cprof["columns"]), "CJK column name preserved through discovery/profile")

    print("== Step 1: run pipeline (positive)")
    write_plan(work, make_plan())
    p = run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)])
    check(p.returncode == 0, "run_pipeline exits 0")
    res = json.loads((work / "analysis_results.json").read_text())
    A = res["analyses"]
    clean = res["cleaning"]
    check(clean["concrete"]["rows_in"] == 91 and clean["concrete"]["rows_out"] == 89 and clean["concrete"]["rows_removed_total"] == 2,
          "concrete cleaned 91 -> 89 rows (1 missing outcome + 1 exact duplicate)")
    check(clean["samples"]["rows_in"] == 40 and clean["samples"]["rows_out"] == 35, "samples filter id>=5 applied (40 -> 35)")
    check(any(s["rule"] == "derive" and s.get("failed_rows") == 0 for s in clean["concrete"]["steps"]), "derive step logged with failed_rows")
    check(all(s["rows_before"] - s.get("removed", 0) == s["rows_after"] for s in clean["concrete"]["steps"]),
          "every cleaning step reconciles rows_before - removed = rows_after")
    q2 = A["q2"]["result"]
    check([g["x"] for g in q2["groups"]] == ["7", "28", "90"] and [g["n"] for g in q2["groups"]] == [29, 30, 30],
          "q2 groups/n = 7/28/90 -> 29/30/30")
    check(abs(q2["groups"][0]["mean"] - 42.799655) < 0.01 and abs(q2["groups"][2]["mean"] - 51.713333) < 0.01,
          "q2 group means recomputed correctly (42.80 / 51.71)")
    pr = q2["tests"]["primary"]
    check(pr["test"] == "anova" and pr["valid"] and abs(pr["p_value"] - 0.0008417276298878285) < 1e-9,
          "q2 one-way ANOVA statistic/p matches independent expectation")
    check(len(q2["tests"]["pairwise"]) == 3 and all("p_adj" in t for t in q2["tests"]["pairwise"]),
          "q2 three pairwise Welch tests with Holm-adjusted p")
    q3 = A["q3"]["result"]
    check(q3["pairs"][0]["x"] == "cement" and q3["pairs"][0]["y"] == "strength" and abs(q3["pairs"][0]["r"] - 0.7075) < 0.01,
          "q3 cement-strength Pearson r ~ 0.71")
    q4 = A["q4"]["result"]
    check(q4["valid"] and abs(q4["r2"] - 0.6467019586668337) < 1e-9 and q4["n_used"] == 89,
          "q4 OLS R^2 = 0.6467 on n = 89 with two predictors")
    check(q4["coefficients"][0]["name"] == "intercept" and [c["name"] for c in q4["coefficients"][1:]] == ["cement", "age"],
          "q4 coefficient table names intercept + predictors")
    q5 = A["q5"]["result"]
    check(q5["n_used"] == 89 and q5["chi_square"]["valid"], "q5 contingency table n=89 with chi-square")
    q7 = A["q7"]["result"]
    check(q7["row_count"] == 3 and [r["age"] for r in q7["rows"]] == [7, 28, 90], "q7 SQL grouped query returned 3 age rows")
    q8 = A["q8"]["result"]
    check(len(q8["groups"]) == 2 and q8["tests"]["primary"]["test"] == "welch_t" and q8["n_used"] == 35,
          "q8 SQLite table compared with Welch t-test (n=35 after filter)")
    check((work / "charts" / "q1.svg").exists() and (work / "charts" / "q2.png").exists() and (work / "charts" / "q8.svg").exists(),
          "auto charts written (histogram q1, bar q2, bar q8)")
    meta = json.loads((work / "charts_meta.json").read_text())["charts"]
    check({"q1", "q2", "q3", "q4", "q6", "q8"} <= set(meta), "charts cover descriptive-histogram, comparisons, correlations, regression, frequency")

    print("== Step 2: validation gate")
    p = run([py, S("validate_outputs.py"), "--work", str(work)])
    check(p.returncode == 0, "validate_outputs passes on clean run")
    val = json.loads((work / "validation.json").read_text())
    check(val["passed"] and val["fail"] == 0 and val["pass"] >= 45, f"validation reports pass={val.get('pass')} warn={val.get('warn')} fail={val.get('fail')}")
    claims = json.loads((work / "report_claims.json").read_text())["claims"]
    check(len(claims) >= 40, f"{len(claims)} report claims registered with results paths")
    report = (work / "analysis_report.md").read_text(encoding="utf-8")
    check("42.8" in report and "R² = 0.6467" in report and "one-way ANOVA" in report, "report contains key numbers/test")
    check("{{" not in report and "TODO" not in report, "report has no unresolved placeholders")

    print("== Step 3: assemble and final gate")
    p = run([py, S("assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0, "assemble_outputs exits 0")
    rjson = json.loads((out / "result.json").read_text())
    check(rjson["case_id"] == "SYN-ANALYSIS-01" and rjson["status"] == "ok", "result.json case_id + status=ok")
    for field in ("report", "figure", "stats", "code", "audit"):
        fn = rjson.get(field)
        check(bool(fn) and (out / fn).exists() and (out / fn).stat().st_size > 0, f"contract field '{field}' -> {fn!r} exists")
    check((out / "analysis_report.md").read_text(encoding="utf-8").startswith("# Analysis report"), "report copied (not a binary/renamed SVG)")
    check((out / "clean_concrete.csv").read_text(encoding="utf-8").count("\n") == 90, "clean_concrete.csv has 89 data rows + header")
    check((out / "cleaning_impact.csv").exists() and (out / "figure_captions.md").exists(), "cleaning_impact.csv and figure_captions.md written")
    check(len(rjson["analyses"]) == 8 and all(a["status"] == "ok" for a in rjson["analyses"]), "result.json lists 8 successful analyses")
    check(rjson["quality"]["validation_passed"] is True and not rjson["contract_missing"], "quality validation passed, no missing contract fields")
    p = run([py, S("validate_outputs.py"), "--work", str(work), "--output", str(out)])
    val2 = json.loads((work / "validation.json").read_text())
    check(p.returncode == 0 and val2["passed"] and val2["fail"] == 0, "final validate_outputs --output passes (contract + results)")

    print("== Step 4: determinism")
    h_report = sha(work / "analysis_report.md")
    h_results = sha(work / "analysis_results.json")
    h_svg = sha(work / "charts" / "q2.svg")
    run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)])
    check(sha(work / "analysis_report.md") == h_report and sha(work / "analysis_results.json") == h_results and sha(work / "charts" / "q2.svg") == h_svg,
          "re-running the pipeline reproduces identical report, results and chart bytes")

    print("== Step 5: negative cases")
    # 5a tamper a report number
    orig_report = (work / "analysis_report.md").read_text(encoding="utf-8")
    (work / "analysis_report.md").write_text(orig_report.replace("42.8", "42.9", 1), encoding="utf-8")
    p = run([py, S("validate_outputs.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "report_claims" in p.stdout, "tampered report number rejected (report_claims)")
    (work / "analysis_report.md").write_text(orig_report, encoding="utf-8")
    # 5b tamper results mean
    orig_res = (work / "analysis_results.json").read_text(encoding="utf-8")
    j = json.loads(orig_res)
    j["analyses"]["q2"]["result"]["groups"][0]["mean"] += 5
    (work / "analysis_results.json").write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
    p = run([py, S("validate_outputs.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and ("report_claims" in p.stdout or "stats_q2" in p.stdout), "tampered results rejected by validate_outputs")
    (work / "analysis_results.json").write_text(orig_res, encoding="utf-8")
    # 5c tamper cleaning audit rows_out
    orig_clean = (work / "cleaning_audit.json").read_text(encoding="utf-8")
    cj = json.loads(orig_clean)
    cj["datasets"]["concrete"]["rows_out"] = 88
    (work / "cleaning_audit.json").write_text(json.dumps(cj, ensure_ascii=False, indent=2), encoding="utf-8")
    p = run([py, S("validate_outputs.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and ("cleaning_audit_consistency" in p.stdout or "cleaning_reconciles" in p.stdout or "cleaned_rows" in p.stdout),
          "tampered cleaning audit rejected")
    (work / "cleaning_audit.json").write_text(orig_clean, encoding="utf-8")
    # 5d delete a chart
    (work / "charts" / "q2.png").rename(work / "charts" / "q2.png.bak")
    p = run([py, S("validate_outputs.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "chart_q2_files" in p.stdout, "missing chart file rejected")
    (work / "charts" / "q2.png.bak").rename(work / "charts" / "q2.png")
    # 5e unknown column -> plan error
    bad = make_plan()
    bad["analyses"][1]["outcome"] = "no_such_column"
    write_plan(work, bad)
    p = run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and any(a["status"] == "failed" for a in json.loads((work / "analysis_results.json").read_text())["analyses"].values()),
          "unknown analysis column recorded as failed analysis")
    # 5f unknown dataset -> plan error exit 1
    bad = make_plan()
    bad["datasets"].append({"id": "ghost", "table": "ghost.csv"})
    write_plan(work, bad)
    p = run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)], expect_ok=False)
    check(p.returncode == 1 and "not found" in p.stdout, "unknown dataset rejected with exit code 1")
    # 5g bad SQL -> pipeline partial (exit 3) and honest failed analysis
    write_plan(work, make_plan(bad_sql=True))
    p = run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)], expect_ok=False)
    notes = json.loads((work / "run_notes.json").read_text())
    check(p.returncode == 3 and notes["status"] == "partial" and any(f["id"] == "q9" for f in notes["failed_analyses"]),
          "broken SQL analysis recorded honestly (partial, exit 3), rest still computed")
    run([py, S("validate_outputs.py"), "--work", str(work)])
    p = run([py, S("assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)], expect_ok=False)
    rj = json.loads((out / "result.json").read_text())
    check(p.returncode == 2 and rj["status"] == "partial" and any(a["status"] == "failed" for a in rj["analyses"]),
          "partial run assembled with status=partial and failed analysis listed")
    # 5h unmapped contract field -> partial + contract_missing + final gate fails
    write_plan(work, make_plan())
    run([py, S("run_pipeline.py"), "--input", str(inp), "--work", str(work)])
    run([py, S("validate_outputs.py"), "--work", str(work)])
    disc = json.loads((work / "discovery.json").read_text())
    disc["output_contract"]["mystery_output"] = "mystery.txt"
    (work / "discovery.json").write_text(json.dumps(disc), encoding="utf-8")
    p = run([py, S("assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)], expect_ok=False)
    rj = json.loads((out / "result.json").read_text())
    check(p.returncode == 2 and rj["status"] == "partial" and "mystery_output" in rj["contract_missing"],
          "unmapped contract field -> partial + contract_missing")
    p = run([py, S("validate_outputs.py"), "--work", str(work), "--output", str(out)], expect_ok=False)
    check(p.returncode != 0 and "contract_mystery_output" in p.stdout, "final gate rejects unmapped contract field")
    disc["output_contract"].pop("mystery_output")
    (work / "discovery.json").write_text(json.dumps(disc), encoding="utf-8")
    run([py, S("validate_outputs.py"), "--work", str(work)])
    p = run([py, S("assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0, "restored run assembles with status ok again")
    p = run([py, S("validate_outputs.py"), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0, "restored run passes the final gate again")

    print("== Step 6: empty input failure path")
    empty = work / "empty_input"
    empty.mkdir()
    (empty / "case.json").write_text(json.dumps({"case_id": "SYN-EMPTY"}), encoding="utf-8")
    (empty / "task.md").write_text("no data\n", encoding="utf-8")
    w2 = work / "w2"
    run([py, S("discover_case.py"), "--input", str(empty), "--work", str(w2)])
    write_plan(w2, make_plan())
    p = run([py, S("run_pipeline.py"), "--input", str(empty), "--work", str(w2)], expect_ok=False)
    check(p.returncode == 1 and "not found" in p.stdout, "empty input: plan validation fails without fabricating data")

    print()
    print(f"RESULT: {'PASS' if PASSED == TOTAL else 'FAIL'} ({PASSED}/{TOTAL} checks)")
    return 0 if PASSED == TOTAL else 1


if __name__ == "__main__":
    raise SystemExit(main())
