#!/usr/bin/env python3
"""selfcheck -- end-to-end synthetic test of the research-data-visualization
skill (no hidden/official case data).  Creates a synthetic study (CSV with
missing values, a duplicate row, a CJK column name + a SQLite table), runs the
documented command sequence, then checks positive results, reproducibility,
negative cases and failure paths.

Usage: python3 scripts/selfcheck.py --work /tmp/viz-selfcheck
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


def run(cmd, expect_ok=True, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if expect_ok and p.returncode != 0:
        print("  command failed:", " ".join(map(str, cmd)))
        print(p.stdout[-2000:])
        print(p.stderr[-2000:])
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
            rows.append({
                "Cement (kg/m3)": round(cement, 1),
                "Curing age (days)": age,
                "Compressive strength (MPa)": round(strength, 2),
                "混合类型": rnd.choice(["A", "B"]),
            })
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
    case = {
        "case_id": "SYN-VIZ-01",
        "question": "Does compressive strength differ across curing ages?",
        "output_contract": {"figure": "figure.svg", "caption": "figure_caption.md",
                            "report": "figure_report.md", "stats": "stats.json",
                            "code": "reproduce.sh", "audit": "figure_audit.md"},
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "task.md").write_text("# Task\nProduce a publication-ready figure comparing compressive strength by curing age, with a standalone caption and reproducible code.\n", encoding="utf-8")


def spec_single():
    return {
        "figures": [{
            "id": "fig1", "question": "Does compressive strength differ across curing ages?",
            "intent": "comparison", "chart": "bar", "table": "concrete.csv",
            "x": {"column": "Curing age (days)", "label": "Curing age", "unit": "days"},
            "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
            "error": {"type": "sd"}, "stat_test": {"type": "auto", "alpha": 0.05, "adjust": "holm"},
            "title": "Compressive strength by curing age",
            "notes": ["Synthetic demo data; strengths are illustrative only."],
            "style": {"width_mm": 90, "height_mm": 72, "font_pt": 8, "palette": "okabe_ito",
                      "formats": ["svg", "png"], "dpi": 300},
            "export": {"svg": "figure.svg", "png": "figure.png", "data": "figure_data.csv",
                       "caption": "figure_caption.md", "stats": "stats.json"},
        }]
    }


def spec_multi():
    return {
        "figures": [
            {"id": "bar", "intent": "comparison", "chart": "bar", "table": "concrete.csv",
             "x": {"column": "Curing age (days)", "label": "Curing age", "unit": "days"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "title": "Strength by age"},
            {"id": "gbar", "intent": "comparison", "chart": "grouped_bar", "table": "concrete.csv",
             "x": {"column": "Curing age (days)", "label": "Curing age", "unit": "days"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "group": {"column": "混合类型", "label": "Mix type"}, "error": {"type": "sem"},
             "stat_test": {"type": "none"}, "title": "Strength by age and mix"},
            {"id": "box", "intent": "distribution", "chart": "box", "table": "concrete.csv",
             "x": {"column": "混合类型", "label": "Mix type"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"}},
            {"id": "scatter", "intent": "correlation", "chart": "scatter", "table": "concrete.csv",
             "x": {"column": "Cement (kg/m3)", "label": "Cement content", "unit": "kg/m3"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "fit": "linear"},
            {"id": "hist", "intent": "distribution", "chart": "histogram", "table": "concrete.csv",
             "x": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "bins": 12},
            {"id": "line", "intent": "trend", "chart": "line", "table": "concrete.csv",
             "x": {"column": "Curing age (days)", "label": "Curing age", "unit": "days"},
             "y": {"column": "Compressive strength (MPa)", "label": "Compressive strength", "unit": "MPa"},
             "group": {"column": "混合类型", "label": "Mix type"}, "error": {"type": "ci95"}},
            {"id": "heat", "intent": "correlation", "chart": "heatmap", "table": "concrete.csv",
             "heatmap_columns": ["Cement (kg/m3)", "Curing age (days)", "Compressive strength (MPa)"]},
            {"id": "sqlbar", "intent": "comparison", "chart": "bar", "table": "study.sqlite:samples",
             "x": {"column": "grp", "label": "Group"},
             "y": {"column": "value", "label": "Value", "unit": "a.u."}},
        ]
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/viz-selfcheck")
    args = ap.parse_args()
    work = Path(args.work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    out = work / "output"
    make_input(inp)
    py = sys.executable

    print("== Step 0: probe / discover / profile")
    p = run([py, str(SCRIPTS / "probe_env.py"), "--work", str(work)])
    check(p.returncode == 0 and (work / "env.json").exists(), "probe_env writes env.json (render backends reported)")
    p = run([py, str(SCRIPTS / "discover_case.py"), "--input", str(inp), "--work", str(work)])
    disc = json.loads((work / "discovery.json").read_text())
    check(disc["case_id"] == "SYN-VIZ-01", "case_id read from case.json")
    ids = {t["id"] for t in disc["tables"]}
    check("concrete.csv" in ids and "study.sqlite:samples" in ids, "CSV and SQLite tables discovered")
    check(set(disc["output_contract"]) == {"figure", "caption", "report", "stats", "code", "audit"}, "output_contract read")
    p = run([py, str(SCRIPTS / "profile_data.py"), "--work", str(work)])
    prof = json.loads((work / "data_profile.json").read_text())["tables"]
    cprof = next(t for t in prof if t["id"] == "concrete.csv")
    miss = {c["name"]: c["n_missing"] for c in cprof["columns"]}
    check(miss.get("Compressive strength (MPa)") == 1, "missing value counted (not silently dropped)")
    check(cprof["exact_duplicate_rows"] == 1, "exact duplicate row detected")
    check(any(c["name"] == "混合类型" and c["type"] == "categorical" for c in cprof["columns"]), "CJK column name parsed and typed")

    print("== Step 1: single figure pipeline")
    (work / "figure_spec.json").write_text(json.dumps(spec_single(), ensure_ascii=False, indent=2), encoding="utf-8")
    for script in ("compute_stats.py", "render_figure.py", "audit_figure.py"):
        p = run([py, str(SCRIPTS / script), "--work", str(work)])
        check(p.returncode == 0, f"{script} exits 0")
    st = json.loads((work / "stats.json").read_text())["figures"]["fig1"]
    check(st["rows_used"] == 89, "missing row and duplicate removed before plotting (89 of 91 used)")
    check(len(st["groups"]) == 3 and [g["x"] for g in st["groups"]] == ["7", "28", "90"], "three curing-age groups with preserved order")
    check(all(g["n"] in (29, 30) for g in st["groups"]), "per-group n computed")
    pr = st["tests"]["primary"]
    check(pr["test"] == "anova" and pr["valid"] and pr["p_value"] < 0.05, "one-way ANOVA computed and significant")
    audit = json.loads((work / "audit.json").read_text())
    check(audit["passed"] and audit["summary"]["fail"] == 0, "audit passes with zero failures")
    p = run([py, str(SCRIPTS / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0, "assemble_outputs exits 0")
    res = json.loads((out / "result.json").read_text())
    check(res["case_id"] == "SYN-VIZ-01" and res["status"] == "ok", "result.json has case_id and status=ok")
    for field in ("figure", "caption", "report", "stats", "code", "audit"):
        fname = res.get(field)
        check(bool(fname) and (out / fname).exists() and (out / fname).stat().st_size > 0, f"output_contract field '{field}' -> existing file {fname!r}")
    svg = (out / "figure.svg").read_text(encoding="utf-8")
    check(svg.lstrip().startswith("<?xml") and 'width="90.00mm"' in svg and "<text" in svg, "SVG is well formed and physically sized in mm")
    png = (out / "figure.png").read_bytes()
    check(png[:8] == b"\x89PNG\r\n\x1a\n", "PNG preview written")
    cap = (out / "figure_caption.md").read_text(encoding="utf-8")
    check("n = 29 to 30 per group" in cap and "ANOVA" in cap and "± 1 SD" in cap, "caption states n, error-bar definition and test")
    rep = (out / "figure_report.md").read_text(encoding="utf-8")
    check("Cleaning log" in rep and "rows out" in rep and "chart choice" in rep.lower(), "report contains cleaning log and chart rationale")
    check(res["quality"]["audit_passed"] is True and res["contract_missing"] == [], "result records audit pass and no missing contract fields")
    check(not any((out / n).suffix.lower() in (".pdf", ".docx", ".pptx", ".xlsx") for n in res["artifacts"]), "no office/binary documents in output")

    print("== Step 2: determinism")
    h_svg = sha(out / "figure.svg")
    h_png = sha(out / "figure.png")
    run([py, str(SCRIPTS / "compute_stats.py"), "--work", str(work)])
    run([py, str(SCRIPTS / "render_figure.py"), "--work", str(work)])
    run([py, str(SCRIPTS / "audit_figure.py"), "--work", str(work)])
    run([py, str(SCRIPTS / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    check(sha(out / "figure.svg") == h_svg and sha(out / "figure.png") == h_png, "re-running the pipeline reproduces identical SVG and PNG bytes")

    print("== Step 3: multi-figure / all chart types + SQLite")
    (work / "figure_spec.json").write_text(json.dumps(spec_multi(), ensure_ascii=False, indent=2), encoding="utf-8")
    for script in ("compute_stats.py", "render_figure.py", "audit_figure.py"):
        p = run([py, str(SCRIPTS / script), "--work", str(work)])
        check(p.returncode == 0, f"multi: {script} exits 0")
    audit = json.loads((work / "audit.json").read_text())
    check(audit["passed"] and audit["summary"]["fail"] == 0, "multi-figure audit passes (bar/grouped_bar/box/scatter/histogram/line/heatmap/sqlite)")
    ms = json.loads((work / "stats.json").read_text())["figures"]
    check(ms["scatter"]["tests"]["pearson"]["valid"] and ms["scatter"]["fit"]["r2"] > 0.3, "scatter Pearson r and OLS R² computed")
    check(ms["line"]["x_numeric"] and all(len(ln["points"]) == 3 for ln in ms["line"]["lines"]), "numeric x line chart aggregates 3 ages for both series")
    check(ms["heat"]["matrix"][0][2] is not None and abs(ms["heat"]["matrix"][0][2]) < 1, "heatmap correlation matrix computed")
    check(ms["sqlbar"]["groups"][0]["x"] == "ctl" and ms["sqlbar"]["groups"][1]["x"] == "trt", "SQLite table drawn as bar chart")
    p = run([py, str(SCRIPTS / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    resm = json.loads((out / "result.json").read_text())
    check(resm["status"] == "ok" and len(resm["figures"]) == 8, "multi-figure result.json lists 8 figures and status=ok")
    capm = (out / resm["caption"]).read_text(encoding="utf-8") if resm.get("caption") else ""
    check(resm["caption"] == "figure_caption.md" and (out / "figure_captions.md").exists()
          and "Figure 1" in capm and "Figure 8" in capm, "multi-figure combined captions copied to the contract filename")
    check(any(n.endswith("heat.svg") for n in resm["artifacts"]) and any(n.endswith("sqlbar.png") for n in resm["artifacts"]), "per-figure SVG/PNG files present")

    print("== Step 4: negative cases")
    # 4a: tamper statistics -> audit must fail
    (work / "figure_spec.json").write_text(json.dumps(spec_single(), ensure_ascii=False, indent=2), encoding="utf-8")
    for script in ("compute_stats.py", "render_figure.py"):
        run([py, str(SCRIPTS / script), "--work", str(work)])
    st_path = work / "stats.json"
    stj = json.loads(st_path.read_text())
    orig = json.loads(st_path.read_text())
    stj["figures"]["fig1"]["groups"][0]["mean"] += 50
    st_path.write_text(json.dumps(stj), encoding="utf-8")
    p = run([py, str(SCRIPTS / "audit_figure.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "stats_mismatch" in p.stdout, "tampered statistics rejected by audit (stats_mismatch)")
    st_path.write_text(json.dumps(orig), encoding="utf-8")
    # 4b: delete SVG -> audit fails
    (work / "render" / "figure.svg").unlink()
    p = run([py, str(SCRIPTS / "audit_figure.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "file_missing" in p.stdout, "missing SVG rejected by audit (file_missing)")
    run([py, str(SCRIPTS / "render_figure.py"), "--work", str(work)])
    # 4c: unknown column -> compute_stats fails
    bad = spec_single()
    bad["figures"][0]["y"]["column"] = "No such column"
    (work / "figure_spec.json").write_text(json.dumps(bad), encoding="utf-8")
    p = run([py, str(SCRIPTS / "compute_stats.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "not in table" in p.stdout, "unknown column rejected by compute_stats")
    # 4d: caption without n -> audit fails caption check
    capbad = spec_single()
    capbad["figures"][0]["caption"] = "Compressive strength by curing age."
    (work / "figure_spec.json").write_text(json.dumps(capbad), encoding="utf-8")
    for script in ("compute_stats.py", "render_figure.py"):
        run([py, str(SCRIPTS / script), "--work", str(work)])
    p = run([py, str(SCRIPTS / "audit_figure.py"), "--work", str(work)], expect_ok=False)
    check(p.returncode != 0 and "caption_complete" in p.stdout, "caption missing n rejected by audit")
    # 4e: contract field that cannot be mapped -> partial with warning
    (work / "figure_spec.json").write_text(json.dumps(spec_single()), encoding="utf-8")
    for script in ("compute_stats.py", "render_figure.py", "audit_figure.py"):
        run([py, str(SCRIPTS / script), "--work", str(work)])
    disc = json.loads((work / "discovery.json").read_text())
    disc["output_contract"]["mystery_artifact"] = "mystery.txt"
    (work / "discovery.json").write_text(json.dumps(disc), encoding="utf-8")
    p = run([py, str(SCRIPTS / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)], expect_ok=False)
    res = json.loads((out / "result.json").read_text())
    check(p.returncode != 0 and res["status"] == "partial" and "mystery_artifact" in res["contract_missing"],
          "unmapped contract field reported honestly as partial with contract_missing")
    # restore contract
    disc["output_contract"].pop("mystery_artifact")
    (work / "discovery.json").write_text(json.dumps(disc), encoding="utf-8")

    print("== Step 5: empty input failure path")
    empty = work / "empty_input"
    empty.mkdir()
    (empty / "case.json").write_text(json.dumps({"case_id": "SYN-EMPTY"}), encoding="utf-8")
    (empty / "task.md").write_text("no data\n", encoding="utf-8")
    w2 = work / "w2"
    run([py, str(SCRIPTS / "discover_case.py"), "--input", str(empty), "--work", str(w2)])
    d2 = json.loads((w2 / "discovery.json").read_text())
    check(d2["case_id"] == "SYN-EMPTY" and d2["tables"] == [], "empty input discovered with zero tables")
    (w2 / "figure_spec.json").write_text(json.dumps(spec_single()), encoding="utf-8")
    p = run([py, str(SCRIPTS / "compute_stats.py"), "--work", str(w2)], expect_ok=False)
    check(p.returncode != 0, "compute_stats refuses to run when the table is missing (no fabricated data)")

    print()
    print(f"RESULT: {'PASS' if PASSED == TOTAL else 'FAIL'} ({PASSED}/{TOTAL} checks)")
    return 0 if PASSED == TOTAL else 1


if __name__ == "__main__":
    raise SystemExit(main())
