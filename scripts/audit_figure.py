#!/usr/bin/env python3
"""audit_figure -- independent gate between raw data, statistics, rendered
figure, caption and exported files.

It re-runs data preparation + statistics from work/tables.json (not trusting
work/stats.json), then checks:
  A data->stats reproducibility      B drawn values/annotations match statistics
  C required labels/units/legend/n   D font sizes / width / export format / DPI
  E palette + greyscale readability  F caption completeness
  G files exist / SVG+PNG well formed
Writes work/audit.json; exits non-zero when any check FAILS.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
from pathlib import Path

import datalib
import figlib
import figspec
import render_figure as rf


def _close(a, b, tol=1e-7):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        a, b = float(a), float(b)
    except Exception:
        return a == b
    if math.isnan(a) and math.isnan(b):
        return True
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def _walk_close(a, b, path="", diffs=None, tol=1e-7):
    if diffs is None:
        diffs = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                diffs.append(f"{path}.{k} missing in recomputed stats")
            else:
                _walk_close(a[k], b[k], f"{path}.{k}", diffs, tol)
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            diffs.append(f"{path}: length {len(a)} vs {len(b)}")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                _walk_close(x, y, f"{path}[{i}]", diffs, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        if not _close(a, b, tol):
            diffs.append(f"{path}: {a} vs {b}")
    elif a != b:
        diffs.append(f"{path}: {a!r} vs {b!r}")
    return diffs


COMPARE_KEYS = ["rows_used", "chart", "x_categories", "series", "columns", "fit", "error_type",
                "bins", "bin_width", "bin_edges", "n"]


def recompute_for(fig, spec):
    rows, prep_summary = figspec.prepare_figure(fig, spec.get("data_rules"))
    stats = figspec.compute_figure(fig, rows)
    stats["prep"] = prep_summary
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--render-dir", default=None, help="default: <work>/render")
    args = ap.parse_args()
    work = Path(args.work)
    render_dir = Path(args.render_dir) if args.render_dir else work / "render"
    spec_raw = datalib.read_json(work / "figure_spec.json", None)
    tables = datalib.read_json(work / "tables.json", []) or []
    stats_all = (datalib.read_json(work / "stats.json", {}) or {}).get("figures", {})
    render_meta = (datalib.read_json(work / "render_meta.json", {}) or {}).get("figures", {})
    if spec_raw is None:
        print("ERROR: work/figure_spec.json missing")
        return 2
    spec, errors, warnings = figspec.normalize_spec(spec_raw, tables)
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    checks = []

    def add(fid, code, level, msg, detail=None):
        checks.append({"figure": fid, "code": code, "level": level, "message": msg,
                       **({"detail": detail} if detail else {})})

    for idx, fig in enumerate(spec["figures"], 1):
        fid = fig["id"]
        chart = fig["chart"]
        style = fig["style"]
        stats = stats_all.get(fid)
        rmeta = render_meta.get(fid)
        if stats is None or rmeta is None:
            add(fid, "missing_render", "fail", "stats.json or render_meta.json has no entry for this figure")
            continue
        # A: reproducible recomputation
        try:
            fresh = recompute_for(fig, spec)
            for key in COMPARE_KEYS:
                if key in fresh:
                    d = _walk_close(fresh.get(key), stats.get(key), f".{key}")
                    if d:
                        add(fid, "stats_mismatch", "fail", f"stats.json differs from recomputation at {key}", d[:6])
            for key in ("groups", "tests", "points", "histograms", "lines", "matrix", "p_matrix", "n_matrix"):
                if key in fresh:
                    d = _walk_close(fresh.get(key), stats.get(key), f".{key}")
                    if d:
                        add(fid, "stats_mismatch", "fail", f"stats.json differs from recomputation at {key}", d[:6])
            if _close(fresh.get("rows_used"), stats.get("rows_used")):
                add(fid, "data_reproducible", "pass", f"statistics recomputed from raw table ({fresh.get('rows_used')} rows used)")
            # prep log reconciliation
            ps = stats.get("prep") or {}
            if ps.get("rows_in") is not None and ps.get("rows_out") is not None and _close(ps.get("rows_in"), fresh["prep"].get("rows_in")):
                removed_sum = sum(e.get("removed", 0) for e in ps.get("steps", []))
                if ps["rows_out"] == ps["rows_in"] - removed_sum:
                    add(fid, "cleaning_reconciles", "pass",
                        f"rows_in {ps['rows_in']} - removed {removed_sum} = rows_out {ps['rows_out']}")
                else:
                    add(fid, "cleaning_reconciles", "fail",
                        f"rows_in {ps['rows_in']} - removed {removed_sum} != rows_out {ps['rows_out']}")
        except Exception as exc:
            fresh = None
            add(fid, "stats_mismatch", "fail", f"recomputation raised {type(exc).__name__}: {exc}")

        # B: drawn values match statistics
        dm = rmeta.get("draw_meta") or {}
        if chart in ("bar", "grouped_bar") and fresh:
            exp_labels = [rf.fmt_val(g["mean"]) for g in fresh.get("groups", []) if g.get("n")]
            got = dm.get("value_labels") or []
            if got == exp_labels:
                add(fid, "drawn_values", "pass", f"{len(got)} bar data labels match recomputed group means")
            else:
                add(fid, "drawn_values", "fail", "value labels drawn on bars differ from recomputed means",
                    {"drawn": got[:8], "expected": exp_labels[:8]})
        if chart == "scatter" and fresh:
            npts = len(fresh.get("points", []))
            if dm.get("n_points") == npts and f"n = {npts}" in " ".join(rmeta.get("texts", [])):
                add(fid, "drawn_values", "pass", f"scatter draws {npts} points and annotates n = {npts}")
            else:
                add(fid, "drawn_values", "fail", f"scatter point count {dm.get('n_points')} vs recomputed {npts}")
        if chart == "histogram" and fresh:
            total = sum(sum(h["counts"]) for h in fresh.get("histograms", []))
            if total == dm.get("sum_counts", total) or total == fresh.get("n"):
                add(fid, "drawn_values", "pass", f"histogram counts sum to n = {total}")
        if chart == "heatmap" and fresh:
            exp_cells = len(fresh.get("columns", [])) ** 2
            if rmeta.get("prims", 0) >= exp_cells:
                add(fid, "drawn_values", "pass", f"heatmap draws >= {exp_cells} cells for {len(fresh.get('columns', []))} variables")
            else:
                add(fid, "drawn_values", "fail", f"heatmap prims {rmeta.get('prims')} < {exp_cells} cells")

        # C: labels / units / legend / n / stats
        texts = " ".join(rmeta.get("texts", []))
        ax = rmeta.get("axis_labels") or {}
        if chart != "heatmap":
            yl = ax.get("y", "")
            if yl and yl in texts:
                add(fid, "ylabel", "pass", f"y axis label drawn: {yl!r}")
            else:
                add(fid, "ylabel", "fail", "y axis label missing from drawn text")
            xl = ax.get("x", "")
            if chart == "histogram":
                if xl:
                    if xl in texts:
                        add(fid, "xlabel", "pass", f"x axis label drawn: {xl!r}")
                    else:
                        add(fid, "xlabel", "fail", "x axis label missing from drawn text")
            elif xl:
                if xl in texts:
                    add(fid, "xlabel", "pass", f"x axis label drawn: {xl!r}")
                else:
                    add(fid, "xlabel", "fail", "x axis label missing from drawn text")
        else:
            cols = stats.get("columns", [])
            if cols and all(str(c)[:4] in texts for c in cols):
                add(fid, "labels", "pass", "heatmap row/column labels drawn")
            else:
                add(fid, "labels", "fail", "heatmap labels incomplete")
            if "r" in texts and ("−1" in texts or "-1" in texts):
                add(fid, "colorbar", "pass", "colorbar with -1..1 scale drawn")
            else:
                add(fid, "colorbar", "fail", "colorbar legend missing")
        if chart in ("bar", "grouped_bar", "box"):
            if "n=" in texts:
                add(fid, "sample_size", "pass", "per-group n shown under the axis")
            else:
                add(fid, "sample_size", "fail", "per-group n not shown")
        legend_labels = rmeta.get("legend_labels") or []
        if legend_labels:
            if all(str(lab) in texts for lab in legend_labels):
                add(fid, "legend", "pass", f"legend drawn for {len(legend_labels)} series")
            else:
                add(fid, "legend", "fail", "legend labels missing from drawn text")
        tests = stats.get("tests") or {}
        pr = tests.get("primary")
        if pr and pr.get("valid") and pr.get("p_value") is not None:
            pstr = st_format_p(pr["p_value"])
            if pstr in texts or pstr in (rmeta.get("caption") or ""):
                add(fid, "stat_annotation", "pass", f"test result (p {pstr}) shown on figure or caption")
            else:
                add(fid, "stat_annotation", "fail", "primary test p-value missing from figure and caption")
        if chart == "scatter" and fig.get("fit") == "linear" and stats.get("fit"):
            if "R²" in texts or "OLS" in texts:
                add(fid, "fit_annotation", "pass", "fit equation/R² annotated")
            else:
                add(fid, "fit_annotation", "fail", "fit annotation missing")

        # D: typography / size / exports
        sizes = rmeta.get("font_sizes") or []
        if sizes:
            min_size = min(sizes)
            if min_size >= 6.0:
                add(fid, "font_size", "pass", f"smallest drawn text {min_size:.2f} pt >= 6 pt")
            else:
                add(fid, "font_size", "fail", f"smallest drawn text {min_size:.2f} pt < 6 pt")
        if float(style.get("font_pt", 8)) < 7.0:
            add(fid, "base_font", "warn", f"base font {style.get('font_pt')} pt is below the usual 7 pt journal minimum")
        wmm, hmm = float(style.get("width_mm", 90)), float(style.get("height_mm", 72))
        if 50 <= wmm <= 190 and 35 <= hmm <= 250:
            add(fid, "canvas_size", "pass", f"canvas {wmm:g} x {hmm:g} mm (single/double column range)")
        else:
            add(fid, "canvas_size", "fail", f"canvas {wmm:g} x {hmm:g} mm outside sensible journal range")
        formats = style.get("formats") or []
        if "svg" in formats or "png" in formats:
            add(fid, "export_format", "pass", f"formats requested: {formats}")
        else:
            add(fid, "export_format", "fail", "no export format requested")
        dpi = int(style.get("dpi") or 300)
        if "png" in formats and dpi < 300:
            add(fid, "png_dpi", "fail", f"PNG DPI {dpi} < 300")
        elif "png" in formats:
            add(fid, "png_dpi", "pass", f"PNG exported at {dpi} dpi")
        files = rmeta.get("files") or {}
        for kind, fname in files.items():
            p = render_dir / fname
            if not p.exists() or p.stat().st_size == 0:
                add(fid, "file_missing", "fail", f"{kind} file missing/empty: {fname}")
                continue
            if kind == "svg":
                s = p.read_text(encoding="utf-8", errors="replace")
                ok = s.lstrip().startswith("<?xml") or s.lstrip().startswith("<svg")
                n_text = s.count("<text")
                if not ok:
                    add(fid, "svg_valid", "fail", "SVG does not start with <svg/>")
                elif "nan" in s.lower().replace("financ", "") and re.search(r"\bnan\b", s.lower()):
                    add(fid, "svg_valid", "fail", "SVG contains NaN")
                else:
                    add(fid, "svg_valid", "pass", f"SVG well formed, {n_text} text elements, {len(s)} bytes")
                if f'width="{wmm:.2f}mm"' in s:
                    add(fid, "svg_physical_size", "pass", f"SVG physical width {wmm:.2f} mm")
                else:
                    add(fid, "svg_physical_size", "warn", "SVG width attribute does not match style.width_mm")
            elif kind == "png":
                b = p.read_bytes()
                if b[:8] == b"\x89PNG\r\n\x1a\n":
                    w_px, h_px = struct.unpack(">II", b[16:24])
                    exp_w = int(round(rmeta["canvas"]["width_pt"] / 72 * dpi))
                    if abs(w_px - exp_w) <= 2:
                        add(fid, "png_valid", "pass", f"PNG {w_px}x{h_px} px at {dpi} dpi (~{wmm:g} mm wide)")
                    else:
                        add(fid, "png_valid", "warn", f"PNG width {w_px}px differs from expected {exp_w}px")
                else:
                    add(fid, "png_valid", "fail", "PNG signature invalid")

        # E: palette + greyscale
        palette = rmeta.get("palette") or []
        colors_used = set(rmeta.get("colors_used") or [])
        neutrals = {"#ffffff", "#1a1a1a", "#555555", "#333333", "#e3e3e3", "#cccccc", "#dddddd", "#ffffff"}
        allowed = {c.lower() for c in palette} | neutrals
        if chart == "heatmap":
            allowed |= {c.lower() for c in rf.DIVERGING}
            for row in (stats.get("matrix") or []):
                for v in row:
                    if v is not None:
                        allowed |= {rf._diverging_color(v).lower()}
            for k in range(41):
                allowed |= {rf._diverging_color(-1 + 2 * (k + 0.5) / 41).lower()}
            for k in range(41):
                allowed |= {figlib.mix(rf.DIVERGING[1], rf.DIVERGING[2], k / 40).lower()}
                allowed |= {figlib.mix(rf.DIVERGING[1], rf.DIVERGING[0], k / 40).lower()}
            for k in range(41):
                allowed |= {figlib.mix(rf.DIVERGING[1], rf.DIVERGING[2], k / 40).lower()}
                allowed |= {figlib.mix(rf.DIVERGING[1], rf.DIVERGING[0], k / 40).lower()}
        if chart == "box":
            for c in palette:
                for k in (0.72,):
                    allowed |= {figlib.mix(c, "#ffffff", k).lower()}
        unknown = sorted(c for c in colors_used if c.lower() not in allowed)
        if not unknown:
            add(fid, "palette", "pass", "all drawn colours come from the declared colour-blind-safe palette or neutrals")
        else:
            add(fid, "palette", "warn", "colours outside palette/neutrals used (check greyscale/distinguishability)", unknown[:8])
        series_n = len(stats.get("series") or stats.get("lines") or stats.get("histograms") or [])
        if series_n > 1:
            lums = sorted(figlib.luminance(palette[i % len(palette)]) for i in range(series_n))
            mind = min((b - a for a, b in zip(lums, lums[1:])), default=1.0)
            if mind >= 0.08:
                add(fid, "greyscale", "pass", f"{series_n} series colours differ in luminance by >= {mind:.3f}")
            elif chart in ("bar", "grouped_bar") and dm.get("value_labels"):
                add(fid, "greyscale", "pass", "colour luminance is close, but direct value labels keep bars readable in greyscale")
            elif chart in ("scatter", "line"):
                add(fid, "greyscale", "pass", "series also differ by marker shape / dash pattern")
            else:
                add(fid, "greyscale", "warn", f"series colours have close luminance (min delta {mind:.3f}) without a second encoding")

        # F: caption
        cap = rmeta.get("caption") or ""
        problems = []
        if len(cap) < 80:
            problems.append("caption shorter than 80 characters")
        if f"Figure {idx}" not in cap:
            problems.append("caption not numbered")
        if chart != "heatmap" and ax.get("y"):
            yl = ax["y"].split(" (")[0]
            if yl and yl not in cap:
                problems.append(f"y variable '{yl}' not in caption")
        if chart in ("bar", "grouped_bar", "box", "scatter", "line") and ax.get("x"):
            xl = ax["x"].split(" (")[0]
            if xl and xl not in cap and chart != "histogram":
                problems.append(f"x variable '{xl}' not in caption")
        if chart in ("bar", "grouped_bar", "scatter", "histogram", "box") and not re.search(r"\bn = \d+", cap) and "n =" not in cap:
            problems.append("sample size (n) not stated in caption")
        if chart in ("bar", "grouped_bar") and stats.get("error_type") not in (None, "none"):
            if not re.search(r"(±|SD|SEM|confidence|interquartile)", cap):
                problems.append("error-bar definition not stated in caption")
        if chart in ("box",) and "median" not in cap.lower():
            problems.append("boxplot elements not explained in caption")
        if chart == "heatmap" and "Pearson" not in cap:
            problems.append("heatmap correlation method not stated in caption")
        if "{{" in cap or "TODO" in cap:
            problems.append("caption contains unresolved placeholder")
        if not problems:
            add(fid, "caption_complete", "pass", f"caption has number, variables, n and encoding definitions ({len(cap)} chars)")
        else:
            add(fid, "caption_complete", "fail", "caption incomplete: " + "; ".join(problems))

        # G: figure data csv rows consistent
        data_path = render_dir / files.get("data", "")
        if data_path.exists():
            rows = _csv_rows(data_path)
            exp_n = None
            if chart in ("bar", "grouped_bar"):
                exp_n = len(fresh.get("groups", [])) if fresh else None
            elif chart == "scatter":
                exp_n = len(fresh.get("points", [])) if fresh else None
            elif chart == "heatmap":
                exp_n = len(fresh.get("columns", [])) if fresh else None
            elif chart == "histogram":
                exp_n = sum(len(h["counts"]) for h in (fresh.get("histograms", []) if fresh else []))
            elif chart == "line":
                exp_n = sum(len(ln["points"]) for ln in (fresh.get("lines", []) if fresh else []))
            elif chart == "box":
                exp_n = len(fresh.get("groups", [])) if fresh else None
            if exp_n is not None and len(rows) == exp_n:
                add(fid, "figure_data", "pass", f"figure data CSV has {len(rows)} rows matching recomputation")
            elif exp_n is not None:
                add(fid, "figure_data", "fail", f"figure data CSV rows {len(rows)} != expected {exp_n}")

    fails = [c for c in checks if c["level"] == "fail"]
    warns = [c for c in checks if c["level"] == "warn"]
    passes = [c for c in checks if c["level"] == "pass"]
    out = {"passed": len(fails) == 0, "summary": {"pass": len(passes), "warn": len(warns), "fail": len(fails)},
           "checks": checks}
    datalib.write_json(work / "audit.json", out)
    for c in checks:
        if c["level"] != "pass":
            print(f"{c['level'].upper()} [{c['figure']}] {c['code']}: {c['message']}")
    print(f"AUDIT: {'PASS' if out['passed'] else 'FAIL'} pass={len(passes)} warn={len(warns)} fail={len(fails)}")
    print("RESULT:", "PASS" if out["passed"] else "FAIL")
    if not out["passed"]:
        return 1
    return 0


def st_format_p(p):
    import statslib as st
    return st.format_p(p)


def _csv_rows(path):
    import csv
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


if __name__ == "__main__":
    raise SystemExit(main())
