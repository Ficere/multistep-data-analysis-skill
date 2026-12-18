#!/usr/bin/env python3
"""figspec -- shared figure-spec normalisation, data preparation, statistics,
caption construction and self-requirements checks for the visualization skill."""

from __future__ import annotations

import datetime
import math
from pathlib import Path

import datalib
import prep as preplib
import statslib as st

CHARTS = ["bar", "grouped_bar", "box", "scatter", "line", "histogram", "heatmap"]
INTENTS = ["comparison", "distribution", "correlation", "trend", "composition", "relationship", "other"]
DEFAULT_STYLE = {
    "width_mm": 90.0, "height_mm": 72.0, "font_pt": 8.0, "palette": "okabe_ito", "dpi": 300,
    "formats": ["svg", "png"], "grayscale_safe": True, "grid": True,
}
FORBIDDEN = {
    "composition": ["pie_for_unordered_comparison", "3d_chart"],
    "comparison": ["truncated_axis_without_note", "area_encoding_for_magnitude", "dual_axis_default"],
    "correlation": ["bar_chart_of_means", "pie_chart"],
    "trend": ["bar_chart_for_time_series", "unordered_line"],
    "distribution": ["pie_chart", "mean_only_bar_without_error"],
}


def _num(v):
    return datalib.to_number(v)


def default_export_names(fig_id, multiple, existing=None):
    ex = existing or {}
    prefix = "" if not multiple else f"{fig_id}_"
    base = {
        "svg": f"{prefix}figure.svg" if not multiple else f"{fig_id}.svg",
        "png": f"{prefix}figure.png" if not multiple else f"{fig_id}.png",
        "data": f"{prefix}figure_data.csv" if not multiple else f"{fig_id}_data.csv",
        "caption": f"{prefix}figure_caption.md" if not multiple else f"{fig_id}_caption.md",
        "stats": f"{prefix}figure_stats.json" if not multiple else f"{fig_id}_stats.json",
    }
    if multiple:
        base["svg"] = f"{fig_id}.svg"
        base["png"] = f"{fig_id}.png"
    base.update({k: v for k, v in ex.items() if v})
    return base


def normalize_spec(spec, tables):
    """Fill defaults; return (spec, errors, warnings)."""
    errors, warnings = [], []
    if not isinstance(spec, dict):
        return {"figures": []}, ["figure_spec.json must be a JSON object"], []
    figures = spec.get("figures")
    if not figures:
        errors.append("figure_spec.json has no 'figures' list")
        figures = []
    multiple = len(figures) > 1
    norm = []
    for i, fig in enumerate(figures):
        fig = dict(fig)
        fig.setdefault("id", f"fig{i+1}")
        if not fig.get("chart"):
            errors.append(f"{fig['id']}: missing 'chart'")
        elif fig["chart"] not in CHARTS:
            errors.append(f"{fig['id']}: unknown chart '{fig['chart']}' (allowed: {', '.join(CHARTS)})")
        fig.setdefault("intent", "other")
        fig["style"] = {**DEFAULT_STYLE, **(fig.get("style") or {})}
        fig["export"] = default_export_names(fig["id"], multiple, fig.get("export"))
        fig["annotate"] = {"n": True, "values": True, "stats": "auto", **(fig.get("annotate") or {})}
        fig.setdefault("stat_test", {"type": "auto", "alpha": 0.05, "adjust": "holm"})
        if isinstance(fig.get("stat_test"), str):
            fig["stat_test"] = {"type": fig["stat_test"], "alpha": 0.05, "adjust": "holm"}
        chart = fig.get("chart")
        if chart in ("bar", "grouped_bar") and fig.get("group"):
            if chart == "bar":
                fig["chart"] = "grouped_bar"
                warnings.append(f"{fig['id']}: 'bar' with a group column is drawn as grouped_bar")
        if chart in ("bar", "grouped_bar"):
            fig.setdefault("aggregate", "mean")
            fig.setdefault("error", {"type": "sd"})
            if isinstance(fig["error"], str):
                fig["error"] = {"type": fig["error"]}
        if chart == "line":
            fig.setdefault("aggregate", "mean")
            fig.setdefault("error", {"type": "none"})
            if isinstance(fig["error"], str):
                fig["error"] = {"type": fig["error"]}
        if chart == "scatter":
            fig.setdefault("fit", "linear")
        if chart == "histogram":
            fig.setdefault("bins", 20)
        # resolve table
        ref = fig.get("table")
        table = datalib.resolve_table(tables, ref) if ref else (tables[0] if len(tables) == 1 else None)
        if table is None:
            errors.append(f"{fig['id']}: cannot resolve table '{ref}' (available: {[t['id'] for t in tables]})")
        else:
            fig["_table"] = table
        norm.append(fig)
    out = {"case_id": spec.get("case_id"), "figures": norm,
           "output_contract_map": spec.get("output_contract_map") or {},
           "data_rules": spec.get("data_rules") or {},
           "notes": spec.get("notes") or []}
    return out, errors, warnings


def fig_columns(fig):
    cols = []
    for key in ("x", "y", "group"):
        v = fig.get(key)
        if isinstance(v, dict) and v.get("column"):
            cols.append(v["column"])
    for s in fig.get("series") or []:
        if isinstance(s, dict) and s.get("column"):
            cols.append(s["column"])
    if fig.get("chart") == "heatmap":
        hc = fig.get("heatmap_columns")
        if hc:
            cols.extend(hc)
        else:
            cols.extend([c for c in fig["_table"]["columns"] if datalib.infer_type([r.get(c) for r in fig["_table"]["rows"]]) == "continuous"])
    if fig.get("chart") in ("bar", "grouped_bar", "box", "scatter", "line", "histogram") and not fig.get("x") and fig["chart"] != "histogram":
        pass
    return [c for c in cols if c]


def prepare_figure(fig, data_rules_global=None):
    table = fig["_table"]
    cols = fig_columns(fig)
    rules = {}
    if data_rules_global:
        rules.update(data_rules_global)
    rules.update(fig.get("data_rules") or {})
    if "missing_default" not in rules:
        rules["missing_default"] = "drop_rows"
    if "duplicates" not in rules:
        rules["duplicates"] = [{"action": "drop_exact", "keys": cols, "keep": "first"}]
    rows, log, summary, out_cols = preplib.apply_prep(table["rows"], table["columns"], rules, label=table["id"])
    summary["table_rows_total"] = len(table["rows"])
    summary["table_id"] = table["id"]
    summary["used_columns"] = cols
    return rows, summary


# --------------------------------------------------------------------- compute
def _category_key(v):
    if v is None:
        return ("N", 0)
    n = _num(v)
    if n is not None:
        return ("N", n)
    return ("S", str(v))


def sorted_categories(values, order=None):
    uniq = []
    seen = set()
    for v in values:
        k = str(v)
        if k not in seen:
            seen.add(k)
            uniq.append(v)
    if order:
        order_map = {str(o): i for i, o in enumerate(order)}
        uniq.sort(key=lambda v: (order_map.get(str(v), 10 ** 6), _category_key(v)))
    else:
        try:
            uniq.sort(key=_category_key)
        except Exception:
            uniq.sort(key=lambda v: str(v))
    return uniq


def _group_summary(vals, error_type):
    vals = [float(v) for v in vals if v is not None]
    s = st.summarize(vals)
    if s["n"] == 0:
        return s
    err = {"type": error_type or "none"}
    if error_type == "sd":
        err.update({"low": s["mean"] - (s["sd"] or 0), "high": s["mean"] + (s["sd"] or 0)})
    elif error_type == "sem":
        se = s["sem"] or 0
        err.update({"low": s["mean"] - se, "high": s["mean"] + se})
    elif error_type == "ci95":
        err.update({"low": s["ci95_low"], "high": s["ci95_high"]})
    elif error_type == "iqr":
        err.update({"low": s["q1"], "high": s["q3"]})
    else:
        err.update({"low": s["mean"], "high": s["mean"]})
    s["error"] = err
    return s


def _agg_value(vals):
    vals = [float(v) for v in vals if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def _group_values(rows, col, filter_col=None, filter_val=None):
    out = []
    for r in rows:
        if filter_col is not None and str(r.get(filter_col)) != str(filter_val):
            continue
        v = _num(r.get(col))
        if v is not None:
            out.append(v)
    return out


def _xlabel(fig, which="x"):
    node = fig.get(which) or {}
    label = node.get("label") or node.get("column") or which
    unit = node.get("unit") or ""
    return label, unit


def _series_specs(fig, rows):
    """Return list of (series_name, accessor) for the figure."""
    chart = fig["chart"]
    group = fig.get("group")
    if chart == "grouped_bar" and group:
        vals = [r.get(group["column"]) for r in rows]
        cats = sorted_categories(vals, (fig.get("order") or {}).get("group"))
        return [("series", c) for c in cats], [str(c) for c in cats]
    if chart == "scatter":
        if group:
            vals = [r.get(group["column"]) for r in rows]
            cats = sorted_categories(vals, (fig.get("order") or {}).get("group"))
            return [("series", c) for c in cats], [str(c) for c in cats]
        return [("series", None)], ["data"]
    if chart == "line":
        series = fig.get("series")
        if group and not series:
            vals = [r.get(group["column"]) for r in rows]
            cats = sorted_categories(vals, (fig.get("order") or {}).get("group"))
            return [("series", c) for c in cats], [str(c) for c in cats]
        if series:
            names = [s.get("label") or s.get("column") for s in series]
            return [("series", None)] * len(series), names
        return [("series", None)], ["data"]
    if chart == "histogram":
        if group:
            vals = [r.get(group["column"]) for r in rows]
            cats = sorted_categories(vals, (fig.get("order") or {}).get("group"))
            return [("series", c) for c in cats], [str(c) for c in cats]
        return [("series", None)], ["data"]
    return [("series", None)], ["data"]


def compute_figure(fig, rows, fig_index=1):
    """Compute everything the renderer, caption and report need from prepared rows."""
    chart = fig["chart"]
    warnings = []
    out = {"figure_id": fig["id"], "chart": chart, "intent": fig.get("intent"), "question": fig.get("question"),
           "table_id": fig["_table"]["id"], "rows_used": len(rows), "warnings": warnings}
    xcol = (fig.get("x") or {}).get("column")
    ycol = (fig.get("y") or {}).get("column")
    group = fig.get("group")
    gcol = group.get("column") if isinstance(group, dict) else None
    alpha = float((fig.get("stat_test") or {}).get("alpha", 0.05))
    test_type = (fig.get("stat_test") or {}).get("type", "auto")
    adjust = (fig.get("stat_test") or {}).get("adjust", "holm")

    if chart in ("bar", "grouped_bar", "box"):
        if not xcol or not ycol:
            warnings.append("x/y column missing")
            return out
        xcats = sorted_categories([r.get(xcol) for r in rows], (fig.get("order") or {}).get("x"))
        series_specs, series_names = _series_specs(fig, rows)
        err_type = ((fig.get("error") or {}).get("type") if isinstance(fig.get("error"), dict) else None) or "sd"
        groups = []
        for si, (_, sv) in enumerate(series_specs):
            for xv in xcats:
                vals = []
                for r in rows:
                    if str(r.get(xcol)) != str(xv):
                        continue
                    if sv is not None and gcol and str(r.get(gcol)) != str(sv):
                        continue
                    v = _num(r.get(ycol))
                    if v is not None:
                        vals.append(v)
                s = _group_summary(vals, None if chart == "box" else err_type)
                if chart == "box" and vals:
                    q1, q3 = s["q1"], s["q3"]
                    iqr = (q3 - q1) if (q1 is not None and q3 is not None) else 0.0
                    lo_f, hi_f = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                    inside = [v for v in vals if lo_f <= v <= hi_f]
                    s["whisker_low"] = min(inside) if inside else q1
                    s["whisker_high"] = max(inside) if inside else q3
                    s["outliers"] = [v for v in vals if v < lo_f or v > hi_f]
                s["x"] = str(xv)
                s["x_raw"] = xv
                s["series"] = series_names[si] if len(series_names) > 1 else None
                groups.append(s)
        out["groups"] = groups
        out["x_categories"] = [str(c) for c in xcats]
        out["series"] = series_names
        out["error_type"] = None if chart == "box" else err_type
        # tests on x categories (only for single series)
        tests = {}
        if len(series_names) == 1 and len(xcats) >= 2:
            gvals = [_group_values(rows, ycol, xcol, xv) for xv in xcats]
            gnames = [str(c) for c in xcats]
            tt = test_type
            if tt == "auto":
                tt = "welch_t" if len(xcats) == 2 else "anova"
            if tt == "welch_t" and len(xcats) == 2:
                tests["primary"] = st.welch_ttest(gvals[0], gvals[1])
            elif tt == "student_t" and len(xcats) == 2:
                tests["primary"] = st.student_ttest(gvals[0], gvals[1])
            elif tt == "mann_whitney" and len(xcats) == 2:
                tests["primary"] = st.mann_whitney(gvals[0], gvals[1])
            elif tt == "anova":
                tests["primary"] = st.anova_oneway(gvals)
            elif tt == "kruskal_wallis":
                tests["primary"] = st.kruskal_wallis(gvals)
            elif tt != "none":
                warnings.append(f"stat_test '{tt}' not applicable to {len(xcats)} x groups; skipped")
            if len(xcats) > 2 and tt in ("anova", "kruskal_wallis", "auto"):
                # assumption screening
                allvals = [v for gv in gvals for v in gv]
                sk, ku = st.skewness(allvals), st.kurtosis_excess(allvals)
                tests["assumption_screening"] = {
                    "skewness": sk, "kurtosis_excess": ku,
                    "n": len(allvals),
                    "normal_screen_pass": (sk is not None and abs(sk) <= 1.0 and (ku is None or abs(ku) <= 2.0)),
                    "note": "skew/kurtosis screen only (|skew|<=1 and |excess kurtosis|<=2); not a formal normality test",
                }
                if tt == "auto" and sk is not None and abs(sk) > 1.0:
                    tests["robust_check"] = st.kruskal_wallis(gvals)
                    warnings.append("skewness screen failed; Kruskal-Wallis added as a robustness check")
                tests["pairwise"] = st.pairwise_tests(gvals, gnames, adjust)
            tests["alpha"] = alpha
            tests["adjust"] = adjust
        out["tests"] = tests
        return out

    if chart == "scatter":
        if not xcol or not ycol:
            warnings.append("x/y column missing")
            return out
        pts = [(_num(r.get(xcol)), _num(r.get(ycol)), (str(r.get(gcol)) if gcol else None)) for r in rows]
        pts = [p for p in pts if p[0] is not None and p[1] is not None]
        out["points"] = [{"x": p[0], "y": p[1], "group": p[2]} for p in pts]
        out["x_values"] = [p[0] for p in pts]
        out["y_values"] = [p[1] for p in pts]
        tests = {}
        if test_type in ("auto", "pearson"):
            tests["pearson"] = st.pearson(out["x_values"], out["y_values"])
        if test_type in ("auto", "spearman"):
            tests["spearman"] = st.spearman(out["x_values"], out["y_values"])
        if fig.get("fit") == "linear" and len(pts) >= 3:
            f = st.ols(out["y_values"], [[p[0]] for p in pts], [xcol])
            if f.get("valid"):
                tests["ols"] = {k: v for k, v in f.items() if k not in ("predictions", "residuals")}
                c = f["coefficients"]
                out["fit"] = {"intercept": c[0]["estimate"], "slope": c[1]["estimate"],
                              "intercept_ci": [c[0]["ci95_low"], c[0]["ci95_high"]],
                              "slope_ci": [c[1]["ci95_low"], c[1]["ci95_high"]],
                              "r2": f["r2"], "slope_p": c[1]["p_value"]}
            else:
                tests["ols"] = f
        out["tests"] = tests
        out["series"] = sorted({p[2] for p in pts if p[2] is not None})
        return out

    if chart == "line":
        if not xcol or not ycol:
            warnings.append("x/y column missing")
            return out
        x_is_num = all(_num(r.get(xcol)) is not None for r in rows if r.get(xcol) is not None)
        if x_is_num:
            xs = sorted({float(_num(r.get(xcol))) for r in rows if _num(r.get(xcol)) is not None})
        else:
            xs = [str(c) for c in sorted_categories([r.get(xcol) for r in rows], (fig.get("order") or {}).get("x"))]
        series = fig.get("series")

        def same_x(row_val, xv):
            if row_val is None:
                return False
            if x_is_num:
                nv = _num(row_val)
                return nv is not None and float(nv) == float(xv)
            return str(row_val) == str(xv)
        err_type = ((fig.get("error") or {}).get("type") if isinstance(fig.get("error"), dict) else None) or "none"
        lines = []
        if series:
            for s in series:
                col = s.get("column")
                pts = []
                for xv in xs:
                    vals = [_num(r.get(col)) for r in rows if same_x(r.get(xcol), xv)]
                    vals = [v for v in vals if v is not None]
                    summary = _group_summary(vals, err_type)
                    if summary["n"]:
                        summary["x"] = xv
                        summary["series"] = s.get("label") or col
                        pts.append(summary)
                lines.append({"name": s.get("label") or col, "points": pts})
            out["series"] = [s.get("label") or s.get("column") for s in series]
        elif gcol:
            series_specs, series_names = _series_specs(fig, rows)
            for si, (_, sv) in enumerate(series_specs):
                pts = []
                for xv in xs:
                    vals = []
                    for r in rows:
                        if not same_x(r.get(xcol), xv):
                            continue
                        if str(r.get(gcol)) != str(sv):
                            continue
                        v = _num(r.get(ycol))
                        if v is not None:
                            vals.append(v)
                    summary = _group_summary(vals, err_type)
                    if summary["n"]:
                        summary["x"] = xv
                        summary["series"] = series_names[si]
                        pts.append(summary)
                lines.append({"name": series_names[si], "points": pts})
            out["series"] = series_names
        else:
            pts = []
            for xv in xs:
                vals = [_num(r.get(ycol)) for r in rows if same_x(r.get(xcol), xv)]
                vals = [v for v in vals if v is not None]
                summary = _group_summary(vals, err_type)
                if summary["n"]:
                    summary["x"] = xv
                    summary["series"] = None
                    pts.append(summary)
            lines.append({"name": fig.get("_ylabel") or ycol, "points": pts})
            out["series"] = [ycol]
        out["lines"] = lines
        out["x_categories"] = xs if not x_is_num else None
        out["x_numeric"] = x_is_num
        out["error_type"] = err_type
        tests = {}
        if series and len(series) == 2 and test_type in ("auto", "pearson", "spearman"):
            c1, c2 = series[0].get("column"), series[1].get("column")
            xs1 = [_num(r.get(c1)) for r in rows]
            xs2 = [_num(r.get(c2)) for r in rows]
            tests["pearson"] = st.pearson(xs1, xs2)
        out["tests"] = tests
        return out

    if chart == "histogram":
        if not ycol:
            warnings.append("y column missing")
            return out
        bins = int(fig.get("bins") or 20)
        series_specs, series_names = _series_specs(fig, rows)
        allvals = []
        series_data = []
        for si, (_, sv) in enumerate(series_specs):
            vals = []
            for r in rows:
                if sv is not None and gcol and str(r.get(gcol)) != str(sv):
                    continue
                v = _num(r.get(ycol))
                if v is not None:
                    vals.append(v)
            series_data.append(vals)
            allvals.extend(vals)
        if not allvals:
            warnings.append("no numeric values for histogram")
            return out
        lo, hi = min(allvals), max(allvals)
        if hi == lo:
            hi = lo + 1.0
        width = (hi - lo) / bins
        edges = [lo + i * width for i in range(bins + 1)]
        out["bins"] = bins
        out["bin_edges"] = edges
        out["bin_width"] = width
        out["series"] = series_names
        hist_series = []
        for si, vals in enumerate(series_data):
            counts = [0] * bins
            for v in vals:
                idx = min(bins - 1, int((v - lo) / width))
                counts[idx] += 1
            hist_series.append({"name": series_names[si], "counts": counts, "n": len(vals),
                                "mean": st.mean(vals), "sd": st.sd(vals), "median": st.median(vals)})
        out["histograms"] = hist_series
        out["n"] = len(allvals)
        out["tests"] = {}
        return out

    if chart == "heatmap":
        hc = fig.get("heatmap_columns")
        if not hc:
            hc = [c for c in fig["_table"]["columns"]
                  if datalib.infer_type([r.get(c) for r in fig["_table"]["rows"]]) == "continuous"]
        hc = [c for c in hc if c in fig["_table"]["columns"]]
        out["columns"] = hc
        mat, pmat, nmat = [], [], []
        for a in hc:
            row, prow, nrow = [], [], []
            for b in hc:
                pairs = [(_num(r.get(a)), _num(r.get(b))) for r in rows]
                pairs = [(u, v) for u, v in pairs if u is not None and v is not None]
                if a == b:
                    row.append(1.0)
                    prow.append(0.0)
                    nrow.append(len(pairs))
                else:
                    res = st.pearson([p[0] for p in pairs], [p[1] for p in pairs])
                    row.append(res.get("r") if res.get("valid") else None)
                    prow.append(res.get("p_value") if res.get("valid") else None)
                    nrow.append(len(pairs))
            mat.append(row)
            pmat.append(prow)
            nmat.append(nrow)
        out["matrix"] = mat
        out["p_matrix"] = pmat
        out["n_matrix"] = nmat
        out["tests"] = {"method": "pearson", "pairs": sum(1 for i in range(len(hc)) for j in range(i + 1, len(hc)))}
        return out

    warnings.append(f"unsupported chart {chart}")
    return out


def _fmt(v, sig=3):
    if v is None:
        return "NA"
    if isinstance(v, float):
        if v != v:
            return "NA"
        if v == 0:
            return "0"
        if abs(v) >= 1000:
            return f"{v:,.0f}"
        if abs(v) >= 100:
            return f"{v:.1f}"
        return f"{v:.{max(1, sig - 1)}g}" if abs(v) < 10 else f"{v:.{sig}g}"
    return str(v)


def stars(p):
    if p is None:
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def caption_text(fig, stats, fig_number=1, prep_summary=None):
    """Build the standalone caption (markdown).  Returns markdown string."""
    xl, xu = _xlabel(fig, "x")
    yl, yu = _xlabel(fig, "y")
    chart = fig["chart"]
    n_used = stats.get("rows_used")
    parts = []
    if fig.get("caption"):
        parts.append(f"**Figure {fig_number}.** {fig['caption']}")
    else:
        if chart == "scatter":
            t = f"**Figure {fig_number}.** Relationship between {xl}" + (f" ({xu})" if xu else "") + f" and {yl}" + (f" ({yu})" if yu else "") + "."
            parts.append(t)
        elif chart == "histogram":
            t = f"**Figure {fig_number}.** Distribution of {yl}" + (f" ({yu})" if yu else "") + "."
            parts.append(t)
        elif chart == "heatmap":
            parts.append(f"**Figure {fig_number}.** Correlation matrix of {len(stats.get('columns', []))} variables.")
        elif chart == "box":
            t = f"**Figure {fig_number}.** Distribution of {yl}" + (f" ({yu})" if yu else "") + f" across {xl}" + (f" ({xu})" if xu else "") + "."
            parts.append(t)
        else:
            t = f"**Figure {fig_number}.** {yl}" + (f" ({yu})" if yu else "") + f" by {xl}" + (f" ({xu})" if xu else "")
            if fig.get("group"):
                gl = fig["group"].get("label") or fig["group"].get("column")
                t += f", grouped by {gl}"
            parts.append(t + ".")
    # encoding / error bar definitions and n
    enc = []
    if chart in ("bar", "grouped_bar"):
        agg = fig.get("aggregate", "mean")
        agg_label = {"mean": "mean", "median": "median", "sum": "sum", "count": "count"}.get(agg, agg)
        et = stats.get("error_type") or "none"
        if et == "none":
            enc.append(f"Bars show the {agg_label} per group (no error bars).")
        else:
            et_label = {"sd": "± 1 SD", "sem": "± 1 SEM", "ci95": "95% confidence interval (t-based)", "iqr": "interquartile range (Q1–Q3)"}.get(et, et)
            enc.append(f"Bars show the {agg_label} with error bars ({et_label}).")
    elif chart == "box":
        enc.append("Boxes show the median and interquartile range (Q1–Q3); whiskers extend to 1.5×IQR; points beyond are individual observations.")
    elif chart == "histogram":
        enc.append(f"Histogram with {stats.get('bins')} bins (bin width {_fmt(stats.get('bin_width'))}).")
    elif chart == "scatter":
        if fig.get("fit") == "linear" and stats.get("fit"):
            f = stats["fit"]
            enc.append(f"Points are individual observations; the line is the ordinary least-squares fit (y = {_fmt(f['intercept'])} + {_fmt(f['slope'])}·x, R² = {_fmt(f['r2'])}).")
        else:
            enc.append("Points are individual observations.")
    elif chart == "heatmap":
        enc.append("Cells show Pearson r (pairwise complete observations); color scale is centered at 0 and spans −1 to 1.")
    ns = []
    if chart in ("bar", "grouped_bar", "box"):
        ns = sorted({g.get("n") for g in stats.get("groups", []) if g.get("n")})
        if len(ns) == 1:
            enc.append(f"n = {ns[0]} per group.")
        elif ns:
            enc.append(f"n = {min(ns)} to {max(ns)} per group (shown under the axis labels).")
    elif chart == "line":
        ns = sorted({p.get("n") for ln in stats.get("lines", []) for p in ln["points"] if p.get("n")})
        if ns:
            enc.append(f"Points are group means aggregated from n = {min(ns)} to {max(ns)} observations" if min(ns) != max(ns) else f"Points are group means aggregated from n = {min(ns)} observations")
            enc[-1] += "; error bars show " + {"sd": "± 1 SD", "sem": "± 1 SEM", "ci95": "95% CI", "none": "no error bar"}.get(stats.get("error_type") or "none", "no error bar") + "."
    elif chart == "histogram":
        enc.append(f"n = {stats.get('n')} observations.")
    elif chart == "scatter":
        enc.append(f"n = {n_used} observations.")
    elif chart == "heatmap":
        ns = sorted({n for row in stats.get("n_matrix", []) for n in row if n})
        if ns:
            enc.append(f"Pairwise n ranges from {min(ns)} to {max(ns)}.")
    parts.extend(enc)
    # statistical annotations
    tests = stats.get("tests") or {}
    stat_bits = []
    if tests.get("primary") and tests["primary"].get("valid"):
        pr = tests["primary"]
        name = st.TEST_LABELS.get(pr["test"], pr["test"])
        if pr["test"] in ("welch_t", "student_t"):
            stat_bits.append(f"{name}: t({pr['df']:.1f}) = {_fmt(pr['statistic'])}, p {st.format_p(pr['p_value'])}; difference = {_fmt(pr['diff'])} (95% CI {_fmt(pr['ci95_diff'][0])} to {_fmt(pr['ci95_diff'][1])}), Cohen's d = {_fmt(pr['cohens_d'])}.")
        elif pr["test"] == "mann_whitney":
            stat_bits.append(f"{name}: U = {_fmt(pr['statistic'])}, p {st.format_p(pr['p_value'])}; rank-biserial r = {_fmt(pr['rank_biserial'])}.")
        elif pr["test"] == "anova":
            stat_bits.append(f"{name}: F({pr['df_between']}, {pr['df_within']}) = {_fmt(pr['statistic'])}, p {st.format_p(pr['p_value'])}, η² = {_fmt(pr['eta_squared'])}.")
        elif pr["test"] == "kruskal_wallis":
            stat_bits.append(f"{name}: H({pr['df']}) = {_fmt(pr['statistic'])}, p {st.format_p(pr['p_value'])}.")
    if tests.get("robust_check") and tests["robust_check"].get("valid"):
        rc = tests["robust_check"]
        stat_bits.append(f"Kruskal-Wallis robustness check: H({rc['df']}) = {_fmt(rc['statistic'])}, p {st.format_p(rc['p_value'])}.")
    if tests.get("pairwise"):
        pw = [t for t in tests["pairwise"] if t.get("valid")]
        if pw:
            bits = [f"{t['group1']} vs {t['group2']}: p_adj = {st.format_p(t.get('p_adj', t.get('p_value')))}" for t in pw[:8]]
            stat_bits.append(f"Pairwise Welch t-tests ({tests.get('adjust', 'holm')}-adjusted): " + "; ".join(bits) + ".")
    if tests.get("assumption_screening"):
        a = tests["assumption_screening"]
        stat_bits.append(f"Normality screen: skewness = {_fmt(a['skewness'])}, excess kurtosis = {_fmt(a['kurtosis_excess'])} ({'passed' if a['normal_screen_pass'] else 'not passed'}).")
    if chart == "scatter":
        pe = tests.get("pearson")
        sp = tests.get("spearman")
        if pe and pe.get("valid"):
            stat_bits.append(f"Pearson r = {_fmt(pe['r'])}, p {st.format_p(pe['p_value'])} (n = {pe['n']}).")
        if sp and sp.get("valid"):
            stat_bits.append(f"Spearman ρ = {_fmt(sp['rho'])}, p {st.format_p(sp['p_value'])}.")
    parts.extend(stat_bits)
    if prep_summary:
        parts.append(f"Data: `{prep_summary.get('table_id')}`; {prep_summary.get('rows_out')} of {prep_summary.get('table_rows_total')} rows used after logged data preparation (missing/duplicate/outlier rules are recorded in the cleaning log).")
    if fig.get("notes"):
        parts.append(" ".join(str(x) for x in fig["notes"]))
    return "\n\n".join(parts).strip() + "\n"


def requirements_check(fig, stats):
    """Return list of (level, code, message)."""
    issues = []
    chart = fig["chart"]
    xl, xu = _xlabel(fig, "x")
    yl, yu = _xlabel(fig, "y")
    if chart in ("bar", "grouped_bar", "box", "scatter", "line"):
        if not (fig.get("x") or {}).get("label"):
            issues.append(("warn", "x_label", "x label not set; falling back to the column name"))
        if not (fig.get("y") or {}).get("label"):
            issues.append(("warn", "y_label", "y label not set; falling back to the column name"))
    if chart in ("bar", "grouped_bar", "box", "scatter", "line", "histogram"):
        if not yu and chart != "box":
            issues.append(("warn", "y_unit", f"no unit given for y ('{yl}'); caption/axis will omit the unit -- add y.unit if the source defines one"))
    if fig.get("intent") == "composition" and chart == "bar":
        issues.append(("warn", "intent_chart", "composition intent: prefer stacked/grouped bars or a table; a plain bar of absolute values hides parts of the whole"))
    if chart == "bar" and len(stats.get("x_categories") or []) > 8:
        issues.append(("warn", "too_many_categories", f"{len(stats.get('x_categories'))} categories on the x axis: consider grouped bars, a heatmap or a table; rotate labels/limit categories"))
    if chart in ("bar", "grouped_bar") and len(stats.get("x_categories") or []) == 1:
        issues.append(("fail", "single_category", "a bar chart needs at least two categories"))
    if chart == "histogram" and int(fig.get("bins") or 20) < 5:
        issues.append(("warn", "few_bins", "fewer than 5 bins hides the distribution shape"))
    if fig["style"].get("formats") and "svg" not in fig["style"]["formats"] and "png" not in fig["style"]["formats"]:
        issues.append(("fail", "no_format", "style.formats must include svg and/or png"))
    return issues
