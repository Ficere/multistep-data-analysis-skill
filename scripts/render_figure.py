#!/usr/bin/env python3
"""render_figure -- draw publication-style SVG + PNG figures from
work/figure_spec.json + work/stats.json using figlib (stdlib only).

Supported charts: bar, grouped_bar, box, scatter, line, histogram, heatmap.
Every drawn number (bar height, error bar, point, fit line, annotation) comes
from work/stats.json, which is recomputed from the raw table; render_meta.json
records every text string and colour used so audit_figure.py can verify the
figure against the data and the caption.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import datalib
import figlib
import figspec
import statslib as st

INK = "#1a1a1a"
MUTED = "#555555"
GRID = "#e3e3e3"
AXIS = "#333333"
DIVERGING = ["#2166ac", "#f7f7f7", "#b2182b"]
MARKERS = ["circle", "square", "triangle", "diamond", "triangle_down", "cross"]


# ------------------------------------------------------------------- scales
def nice_ticks(lo, hi, target=5):
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return [0, 1], 1.0
    if hi <= lo:
        hi = lo + 1.0
    raw = (hi - lo) / max(1, target)
    mag = 10 ** math.floor(math.log10(raw))
    norm = raw / mag
    for m in (1, 2, 2.5, 5, 10):
        if norm <= m:
            step = m * mag
            break
    ticks = []
    t = math.ceil(lo / step - 1e-9) * step
    while t <= hi + step * 1e-6:
        ticks.append(round(t, 10))
        t += step
    if len(ticks) < 2:
        ticks = [lo, hi]
    return ticks, step


def fmt_tick(v, step):
    if step >= 1:
        if abs(v) >= 10000:
            return f"{v:,.0f}"
        return f"{v:.0f}"
    d = int(math.ceil(-math.log10(step)))
    return f"{v:.{d}f}"


def log_ticks(lo, hi):
    lo = max(lo, 1e-12)
    hi = max(hi, lo * 1.0001)
    e0, e1 = math.floor(math.log10(lo)), math.ceil(math.log10(hi))
    exps = list(range(e0, e1 + 1))
    if len(exps) > 7:
        step = int(math.ceil(len(exps) / 6))
        exps = exps[::step]
    return [10.0 ** e for e in exps]


class Scale:
    def __init__(self, lo, hi, log=False):
        self.log = bool(log)
        self.lo = float(lo)
        self.hi = float(hi)
        if log:
            self.lo = max(self.lo, 1e-12)
            self.hi = max(self.hi, self.lo * 1.0001)
            self.tlo = math.log10(self.lo)
            self.thi = math.log10(self.hi)
        else:
            if self.hi <= self.lo:
                self.hi = self.lo + 1.0
            self.tlo = self.lo
            self.thi = self.hi

    def t(self, v):
        if self.log:
            return math.log10(max(v, 1e-12))
        return v

    def map(self, v, p_lo, p_hi):
        return p_lo + (self.t(v) - self.tlo) / (self.thi - self.tlo) * (p_hi - p_lo)


def fmt_val(v, sig=3):
    if v is None:
        return "NA"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if abs(v) >= 100:
        return f"{v:.1f}"
    if abs(v) >= 10:
        return f"{v:.2g}" if abs(v) >= 99.5 else f"{v:.1f}"
    return f"{v:.2g}"


# ------------------------------------------------------------------ markers
def draw_marker(c, shape, x, y, r, color, stroke="#ffffff", sw=0.4):
    if shape == "square":
        c.rect(x - r * 0.9, y - r * 0.9, r * 1.8, r * 1.8, fill=color, stroke=stroke, sw=sw)
    elif shape == "triangle":
        c.polygon([(x, y - r * 1.15), (x - r, y + r * 0.85), (x + r, y + r * 0.85)], fill=color, stroke=stroke, sw=sw)
    elif shape == "triangle_down":
        c.polygon([(x, y + r * 1.15), (x - r, y - r * 0.85), (x + r, y - r * 0.85)], fill=color, stroke=stroke, sw=sw)
    elif shape == "diamond":
        c.polygon([(x, y - r * 1.25), (x + r, y), (x, y + r * 1.25), (x - r, y)], fill=color, stroke=stroke, sw=sw)
    elif shape == "cross":
        c.line(x - r, y - r, x + r, y + r, stroke=color, sw=1.1)
        c.line(x - r, y + r, x + r, y - r, stroke=color, sw=1.1)
    else:
        c.circle(x, y, r, fill=color, stroke=stroke, sw=sw)


# ------------------------------------------------------------------- layout
def measure_layout(fig, stats, subtitle, legend_items):
    style = fig["style"]
    W = style["width_mm"] / 25.4 * 72.0
    H = style["height_mm"] / 25.4 * 72.0
    font = float(style.get("font_pt") or 8.0)
    small = font * 0.86
    title = fig.get("title") or ""
    top = 6.0
    title_h = 0.0
    if title:
        title_h = font * 1.75
    sub_h = 0.0
    if subtitle:
        sub_h = small * 1.75
    legend_h = 0.0
    legend_rows = []
    if legend_items:
        avail = W - 16
        row, row_w = [], 0.0
        for label, color, marker in legend_items:
            iw = 13 + figlib.text_width(label, small) + 10
            if row and row_w + iw > avail:
                legend_rows.append(row)
                row, row_w = [], 0.0
            row.append((label, color, marker))
            row_w += iw
        if row:
            legend_rows.append(row)
        legend_h = len(legend_rows) * (small * 1.55) + 3
    ylabel_h = 0.0
    chart = fig["chart"]
    if chart != "heatmap":
        ylabel_h = font * 1.6
    top += title_h + sub_h + legend_h + ylabel_h
    bottom = 4.0 + font * 1.5 + 6.0  # tick labels + x label
    if chart in ("bar", "grouped_bar", "box"):
        bottom += font * 1.25  # n labels
    if chart == "heatmap":
        bottom = 4.0 + font * 1.4 * 2
    plot_top = top
    plot_bottom = H - bottom
    if plot_bottom - plot_top < 40:
        plot_bottom = plot_top + max(40.0, H * 0.45)
    return {"W": W, "H": H, "font": font, "small": small, "top": top, "plot_top": plot_top,
            "plot_bottom": plot_bottom, "legend_rows": legend_rows, "title": title,
            "title_h": title_h, "sub_h": sub_h, "legend_h": legend_h, "ylabel_h": ylabel_h}


def draw_chrome(c, fig, stats, lay, subtitle, legend_items, ylabel_text, xlabel_text, yinfo, xinfo):
    font = lay["font"]
    small = lay["small"]
    W = lay["W"]
    title = lay["title"]
    y = 10.0
    if title:
        c.text(8, y + font * 1.05, title, size=font * 1.12, color=INK, weight="bold")
        y += lay["title_h"]
    if subtitle:
        c.text(8, y + small * 1.0, subtitle, size=small, color=MUTED)
        y += lay["sub_h"]
    # legend
    if lay["legend_rows"]:
        for row in lay["legend_rows"]:
            x = 8.0
            for label, color, marker in row:
                if marker:
                    draw_marker(c, marker, x + 4.5, y + small * 0.45, 2.6, color)
                else:
                    c.rect(x, y - small * 0.05, 8, small * 0.9, fill=color)
                c.text(x + 12, y + small * 0.95, label, size=small, color=INK)
                x += 13 + figlib.text_width(label, small) + 10
            y += small * 1.55
        y += 3
    if ylabel_text and fig["chart"] != "heatmap":
        c.text(8, lay["plot_top"] - font * 0.45, ylabel_text, size=font, color=INK, weight="bold")
    if xlabel_text and fig["chart"] != "heatmap":
        cx = (yinfo["left"] + yinfo["right"]) / 2.0
        c.text(cx, lay["H"] - 5.5, xlabel_text, size=font, color=INK, anchor="middle")


def axis_frame(c, fig, lay, left, right, xinfo, yinfo, yscale, xscale, yticks, ystep, xticks=None, xstep=None, grid=True):
    font = lay["font"]
    small = lay["small"]
    c.rect(left, yinfo["top"], right - left, yinfo["bottom"] - yinfo["top"], fill=None, stroke=None)
    if grid:
        for tv in yticks:
            yy = yinfo["top"] + (yinfo["bottom"] - yinfo["top"]) * 0  # placeholder
            yy = yscale.map(tv, yinfo["bottom"], yinfo["top"])
            c.line(left, yy, right, yy, stroke=GRID, sw=0.35)
    # y ticks and labels
    for tv in yticks:
        yy = yscale.map(tv, yinfo["bottom"], yinfo["top"])
        c.line(left - 2.5, yy, left, yy, stroke=AXIS, sw=0.55)
        lab = f"{tv:.0f}" if yscale.log and abs(math.log10(tv) - round(math.log10(tv))) < 1e-9 else fmt_tick(tv, ystep)
        if yscale.log:
            e = int(round(math.log10(tv)))
            lab = f"10^{e}" if abs(e) > 0 else "1"
            lab = f"1e{e:+d}" if e != 0 else "1"
        c.text(left - 4.5, yy + small * 0.34, lab, size=small, color=INK, anchor="end")
    # x axis line
    c.line(left, yinfo["bottom"], right, yinfo["bottom"], stroke=AXIS, sw=0.6)
    c.line(left, yinfo["top"], left, yinfo["bottom"], stroke=AXIS, sw=0.6)


# ------------------------------------------------------------------- charts
def _subtitle_for(fig, stats):
    chart = fig["chart"]
    tests = stats.get("tests") or {}
    bits = []
    if chart in ("bar", "grouped_bar", "box"):
        pr = tests.get("primary")
        if pr and pr.get("valid"):
            name = st.TEST_LABELS.get(pr["test"], pr["test"])
            if pr["test"] in ("welch_t", "student_t"):
                bits.append(f"{name}: t({pr['df']:.1f}) = {fmt_val(pr['statistic'])}, p {st.format_p(pr['p_value'])}")
            elif pr["test"] == "anova":
                bits.append(f"{name}: F({pr['df_between']}, {pr['df_within']}) = {fmt_val(pr['statistic'])}, p {st.format_p(pr['p_value'])}")
            elif pr["test"] == "kruskal_wallis":
                bits.append(f"{name}: H({pr['df']}) = {fmt_val(pr['statistic'])}, p {st.format_p(pr['p_value'])}")
            elif pr["test"] == "mann_whitney":
                bits.append(f"{name}: U = {fmt_val(pr['statistic'])}, p {st.format_p(pr['p_value'])}")
    elif chart == "scatter":
        pe = tests.get("pearson")
        if pe and pe.get("valid"):
            bits.append(f"Pearson r = {fmt_val(pe['r'])}, p {st.format_p(pe['p_value'])}; n = {pe['n']}")
    elif chart == "histogram":
        bits.append(f"n = {stats.get('n')}; {stats.get('bins')} bins, width {fmt_val(stats.get('bin_width'))}")
    elif chart == "heatmap":
        bits.append("Pearson r (pairwise complete); scale −1 to 1")
    return "; ".join(bits)


def draw_bar(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    groups = [g for g in stats.get("groups", []) if g.get("n")]
    if not groups:
        return {"error": "no data to draw"}
    xcats = stats.get("x_categories", [])
    series = stats.get("series", ["data"])
    ns = len(series)
    grouped = ns > 1
    et = stats.get("error_type") or "none"
    yvals, highs, lows = [], [], []
    for g in groups:
        yvals.append(g["mean"])
        err = g.get("error") or {}
        highs.append(err.get("high") if err.get("high") is not None else g["mean"])
        lows.append(err.get("low") if err.get("low") is not None else g["mean"])
    if grouped:
        ymax = max(highs) if highs else 1.0
        ymin = 0.0
    else:
        ymax = max(highs) if highs else 1.0
        ymin = 0.0
    ymax = ymax * 1.22 if ymax > 0 else 1.0
    yscale = Scale(ymin, ymax, log=bool((fig.get("y") or {}).get("log")))
    yticks, ystep = (log_ticks(yscale.lo, yscale.hi) if yscale.log else nice_ticks(yscale.lo, yscale.hi, 5))
    axis_frame(c, fig, lay, left, right, {}, yinfo, yscale, None, yticks, ystep, grid=fig["style"].get("grid", True))
    slot = (right - left) / max(1, len(xcats))
    inner = slot * 0.72
    bw = inner / max(1, ns)
    label_bars = len(groups) <= 24
    for xi, xcat in enumerate(xcats):
        cx = left + slot * (xi + 0.5)
        n_total = 0
        for si, sname in enumerate(series):
            g = None
            for cand in groups:
                if str(cand.get("x")) == str(xcat) and (cand.get("series") == sname or not grouped):
                    g = cand
                    break
            if g is None or not g.get("n"):
                continue
            n_total += g["n"]
            bx = cx - inner / 2.0 + si * bw
            v = g["mean"]
            err = g.get("error") or {}
            lo = err.get("low") if err.get("low") is not None else v
            hi = err.get("high") if err.get("high") is not None else v
            yv = yscale.map(v, yinfo["bottom"], yinfo["top"])
            yb = yinfo["bottom"]
            col = colors[si % len(colors)]
            c.rect(bx + bw * 0.08, yv, bw * 0.84, max(0.0, yb - yv), fill=col, stroke=INK, sw=0.35)
            if et != "none" and g["n"] > 1:
                yhi = yscale.map(hi, yinfo["bottom"], yinfo["top"])
                ylo = yscale.map(lo, yinfo["bottom"], yinfo["top"])
                mx = bx + bw * 0.5
                c.line(mx, yhi, mx, ylo, stroke=INK, sw=0.8)
                cap = min(4.0, bw * 0.28)
                c.line(mx - cap, yhi, mx + cap, yhi, stroke=INK, sw=0.8)
                c.line(mx - cap, ylo, mx + cap, ylo, stroke=INK, sw=0.8)
            if label_bars and fig["annotate"].get("values", True):
                top_y = yscale.map(hi if et != "none" else v, yinfo["bottom"], yinfo["top"])
                c.text(bx + bw * 0.5, top_y - 2.2, fmt_val(v), size=small * 0.92, color=INK, anchor="middle")
        # x tick label(s)
        max_w = slot * 0.96
        label = str(xcat)
        lines = figlib.wrap_text(label, max_w, small, max_lines=2)
        yy = yinfo["bottom"] + small * 1.25
        for ln in lines:
            c.text(cx, yy, ln, size=small, color=INK, anchor="middle")
            yy += small * 1.18
        if fig["annotate"].get("n", True) and n_total:
            if fig.get("chart") == "box" or grouped:
                c.text(cx, yy + 0.2, f"n={n_total}", size=small * 0.95, color=MUTED, anchor="middle")
            else:
                c.text(cx, yy + 0.2, f"n={n_total}", size=small * 0.95, color=MUTED, anchor="middle")
    # 2-group bracket
    tests = stats.get("tests") or {}
    pr = tests.get("primary")
    if pr and pr.get("valid") and len(xcats) == 2 and not grouped:
        v1 = max(g["error"].get("high", g["mean"]) if g.get("error") else g["mean"] for g in groups if str(g.get("x")) == str(xcats[0]))
        v2 = max(g["error"].get("high", g["mean"]) if g.get("error") else g["mean"] for g in groups if str(g.get("x")) == str(xcats[1]))
        ytop = yscale.map(max(v1, v2), yinfo["bottom"], yinfo["top"])
        ybr = ytop - 9.0
        x1 = left + slot * 0.5
        x2 = left + slot * 1.5
        c.line(x1, ybr, x2, ybr, stroke=INK, sw=0.6)
        c.line(x1, ybr, x1, ybr + 3.5, stroke=INK, sw=0.6)
        c.line(x2, ybr, x2, ybr + 3.5, stroke=INK, sw=0.6)
        lab = f"p {st.format_p(pr.get('p_value'))}"
        c.text((x1 + x2) / 2.0, ybr - 2.0, lab, size=small * 0.95, color=INK, anchor="middle")
    return {"n_bars": len(groups), "bar_positions": [round(left + slot * (i + 0.5), 2) for i in range(len(xcats))],
            "value_labels": [fmt_val(g["mean"]) for g in groups]}


def draw_box(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    groups = [g for g in stats.get("groups", []) if g.get("n")]
    if not groups:
        return {"error": "no data"}
    xcats = stats.get("x_categories", [])
    ymax = max(g["max"] for g in groups)
    ymin = min(g["min"] for g in groups)
    span = ymax - ymin if ymax > ymin else 1.0
    yscale = Scale(ymin - 0.08 * span, ymax + 0.14 * span)
    yticks, ystep = nice_ticks(yscale.lo, yscale.hi, 5)
    axis_frame(c, fig, lay, left, right, {}, yinfo, yscale, None, yticks, ystep, grid=fig["style"].get("grid", True))
    slot = (right - left) / max(1, len(xcats))
    half = min(slot * 0.22, 16.0)
    for xi, xcat in enumerate(xcats):
        g = next((cand for cand in groups if str(cand.get("x")) == str(xcat)), None)
        if g is None:
            continue
        cx = left + slot * (xi + 0.5)
        col = colors[xi % len(colors)]
        fill = figlib.mix(col, "#ffffff", 0.72)
        q1, q3, med = g["q1"], g["q3"], g["median"]
        iqr = q3 - q1
        lo_w = g["min"]
        hi_w = g["max"]
        # whiskers computed on the full value distribution are approximated from summary when possible
        yq1 = yscale.map(q1, yinfo["bottom"], yinfo["top"])
        yq3 = yscale.map(q3, yinfo["bottom"], yinfo["top"])
        ymed = yscale.map(med, yinfo["bottom"], yinfo["top"])
        wlo = g.get("whisker_low", g.get("min"))
        whi = g.get("whisker_high", g.get("max"))
        ylo = yscale.map(wlo, yinfo["bottom"], yinfo["top"])
        yhi = yscale.map(whi, yinfo["bottom"], yinfo["top"])
        c.rect(cx - half, yq3, half * 2, yq1 - yq3, fill=fill, stroke=INK, sw=0.7)
        c.line(cx - half, ymed, cx + half, ymed, stroke=INK, sw=1.2)
        c.line(cx, yhi, cx, yq3, stroke=INK, sw=0.8)
        c.line(cx, yq1, cx, ylo, stroke=INK, sw=0.8)
        c.line(cx - half * 0.55, yhi, cx + half * 0.55, yhi, stroke=INK, sw=0.8)
        c.line(cx - half * 0.55, ylo, cx + half * 0.55, ylo, stroke=INK, sw=0.8)
        for ov in g.get("outliers") or []:
            yo = yscale.map(ov, yinfo["bottom"], yinfo["top"])
            c.circle(cx, yo, 1.5, fill=INK, stroke=None)
        lines = figlib.wrap_text(str(xcat), slot * 0.96, small, max_lines=2)
        yy = yinfo["bottom"] + small * 1.25
        for ln in lines:
            c.text(cx, yy, ln, size=small, color=INK, anchor="middle")
            yy += small * 1.18
        if fig["annotate"].get("n", True):
            c.text(cx, yy + 0.2, f"n={g['n']}", size=small * 0.95, color=MUTED, anchor="middle")
    return {"n_boxes": len(groups)}


def ylo_whisker(g):
    iqr = (g["q3"] - g["q1"]) if g.get("q3") is not None else 0
    return g["q1"] - 1.5 * iqr


def yhi_whisker(g):
    iqr = (g["q3"] - g["q1"]) if g.get("q3") is not None else 0
    return g["q3"] + 1.5 * iqr


def draw_scatter(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    pts = stats.get("points") or []
    if not pts:
        return {"error": "no points"}
    xs = [p["x"] for p in pts]
    ys = [p["y"] for p in pts]
    xlog = bool((fig.get("x") or {}).get("log"))
    ylog = bool((fig.get("y") or {}).get("log"))
    if xlog and min(xs) <= 0:
        xlog = False
    if ylog and min(ys) <= 0:
        ylog = False
    xlo, xhi = min(xs), max(xs)
    if xhi == xlo:
        xhi = xlo + 1.0
    xpad = (xhi - xlo) * 0.06
    xscale = Scale(xlo - xpad, xhi + xpad, log=xlog)
    ylo, yhi = min(ys), max(ys)
    if yhi == ylo:
        yhi = ylo + 1.0
    ypad = (yhi - ylo) * 0.10
    yscale = Scale(ylo - ypad, yhi + ypad, log=ylog)
    if xscale.log:
        xticks = log_ticks(xscale.lo, xscale.hi)
        xstep = 1.0
    else:
        xticks, xstep = nice_ticks(xscale.lo, xscale.hi, 6)
    if yscale.log:
        yticks = log_ticks(yscale.lo, yscale.hi)
        ystep = 1.0
    else:
        yticks, ystep = nice_ticks(yscale.lo, yscale.hi, 5)
    axis_frame(c, fig, lay, left, right, {}, yinfo, yscale, xscale, yticks, ystep, grid=fig["style"].get("grid", True))
    # x ticks
    for tv in xticks:
        xx = xscale.map(tv, left, right)
        c.line(xx, yinfo["bottom"], xx, yinfo["bottom"] + 2.5, stroke=AXIS, sw=0.55)
        if xscale.log:
            e = int(round(math.log10(tv)))
            lab = "1" if e == 0 else f"1e{e:+d}"
        else:
            lab = fmt_tick(tv, xstep)
        c.text(xx, yinfo["bottom"] + small * 1.35, lab, size=small, color=INK, anchor="middle")
    series = stats.get("series") or []
    multi = len(series) > 1
    r = 2.1 if len(pts) < 150 else 1.6
    for p in pts:
        gi = series.index(p["group"]) if (multi and p.get("group") in series) else 0
        xx = xscale.map(p["x"], left, right)
        yy = yscale.map(p["y"], yinfo["bottom"], yinfo["top"])
        col = colors[gi % len(colors)]
        if multi:
            draw_marker(c, MARKERS[gi % len(MARKERS)], xx, yy, r, col, stroke="#ffffff", sw=0.3)
        else:
            c.circle(xx, yy, r, fill=col, stroke="#ffffff", sw=0.3, opacity=0.88)
    # fit line
    fit = stats.get("fit")
    if fig.get("fit") == "linear" and fit:
        x1, x2 = xlo, xhi
        y1 = fit["intercept"] + fit["slope"] * x1
        y2 = fit["intercept"] + fit["slope"] * x2
        if (not ylog or min(y1, y2) > 0) and (not xlog or min(x1, x2) > 0):
            c.line(xscale.map(x1, left, right), yscale.map(y1, yinfo["bottom"], yinfo["top"]),
                   xscale.map(x2, left, right), yscale.map(y2, yinfo["bottom"], yinfo["top"]),
                   stroke=INK, sw=1.1, dash="4,2.5")
    # annotation box
    tests = stats.get("tests") or {}
    ann = []
    pe = tests.get("pearson")
    sp = tests.get("spearman")
    if pe and pe.get("valid"):
        ann.append(f"Pearson r = {fmt_val(pe['r'])}, p {st.format_p(pe['p_value'])}")
    if sp and sp.get("valid"):
        ann.append(f"Spearman ρ = {fmt_val(sp['rho'])}, p {st.format_p(sp['p_value'])}")
    if fit and fit.get("r2") is not None:
        ann.append(f"OLS: y = {fmt_val(fit['intercept'])} + {fmt_val(fit['slope'])}·x, R² = {fmt_val(fit['r2'])}")
    ann.append(f"n = {len(pts)}")
    if ann:
        wbox = max(figlib.text_width(a, small * 0.95) for a in ann) + 8
        hbox = len(ann) * small * 1.35 + 4
        bx = left + 5
        by = yinfo["top"] + 4
        c.rect(bx, by, wbox, hbox, fill="#ffffff", stroke="#cccccc", sw=0.4, opacity=0.92)
        ty = by + small * 1.25
        for a in ann:
            c.text(bx + 4, ty, a, size=small * 0.95, color=INK)
            ty += small * 1.35
    return {"n_points": len(pts), "annotation": ann}


def draw_line(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    lines = stats.get("lines") or []
    if not lines:
        return {"error": "no lines"}
    x_numeric = stats.get("x_numeric")
    xcats = stats.get("x_categories")
    all_pts = [p for ln in lines for p in ln["points"]]
    if not all_pts:
        return {"error": "no points"}
    ylog = bool((fig.get("y") or {}).get("log"))
    ylo = min(p["min"] for p in all_pts)
    yhi = max(p["max"] for p in all_pts)
    if ylog and ylo <= 0:
        ylog = False
    span = yhi - ylo if yhi > ylo else 1.0
    yscale = Scale(ylo - 0.08 * span, yhi + 0.12 * span, log=ylog)
    yticks, ystep = (log_ticks(yscale.lo, yscale.hi) if ylog else nice_ticks(yscale.lo, yscale.hi, 5))
    axis_frame(c, fig, lay, left, right, {}, yinfo, yscale, None, yticks, ystep, grid=fig["style"].get("grid", True))
    et = stats.get("error_type") or "none"
    if x_numeric:
        xs = sorted({float(p["x"]) for p in all_pts})
        xlo, xhi = xs[0], xs[-1]
        if xhi == xlo:
            xhi = xlo + 1.0
        xpad = (xhi - xlo) * 0.05
        xscale = Scale(xlo - xpad, xhi + xpad)
        xticks, xstep = nice_ticks(xscale.lo, xscale.hi, 6)
        for tv in xticks:
            xx = xscale.map(tv, left, right)
            c.line(xx, yinfo["bottom"], xx, yinfo["bottom"] + 2.5, stroke=AXIS, sw=0.55)
            c.text(xx, yinfo["bottom"] + small * 1.35, fmt_tick(tv, xstep), size=small, color=INK, anchor="middle")

        def xpos(v):
            return xscale.map(float(v), left, right)
    else:
        xs = [str(c) for c in (xcats or [])]
        slot = (right - left) / max(1, len(xs))

        def xpos(v):
            return left + slot * (xs.index(str(v)) + 0.5) if str(v) in xs else left

        for i, xv in enumerate(xs):
            xx = left + slot * (i + 0.5)
            c.line(xx, yinfo["bottom"], xx, yinfo["bottom"] + 2.5, stroke=AXIS, sw=0.55)
            lns = figlib.wrap_text(str(xv), slot * 0.95, small, max_lines=2)
            yy = yinfo["bottom"] + small * 1.35
            for ln in lns:
                c.text(xx, yy, ln, size=small, color=INK, anchor="middle")
                yy += small * 1.18
    for si, ln in enumerate(lines):
        col = colors[si % len(colors)]
        pts = ln["points"]
        coords = [(xpos(p["x"]), yscale.map(p["mean"], yinfo["bottom"], yinfo["top"])) for p in pts]
        if len(coords) >= 2:
            c.polyline(coords, stroke=col, sw=1.1, dash=(None if si == 0 else "3,2"))
        for (xx, yy), p in zip(coords, pts):
            if et != "none" and p.get("n", 0) > 1:
                err = p.get("error") or {}
                hi = err.get("high", p["mean"])
                lo = err.get("low", p["mean"])
                if ylog and (hi <= 0 or lo <= 0):
                    pass
                else:
                    yhi_px = yscale.map(hi, yinfo["bottom"], yinfo["top"])
                    ylo_px = yscale.map(lo, yinfo["bottom"], yinfo["top"])
                    c.line(xx, yhi_px, xx, ylo_px, stroke=col, sw=0.7)
                    c.line(xx - 2.2, yhi_px, xx + 2.2, yhi_px, stroke=col, sw=0.7)
                    c.line(xx - 2.2, ylo_px, xx + 2.2, ylo_px, stroke=col, sw=0.7)
            draw_marker(c, MARKERS[si % len(MARKERS)] if len(lines) > 1 else "circle", xx, yy, 2.2, col)
    return {"n_series": len(lines), "n_points": len(all_pts)}


def draw_histogram(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    hs = stats.get("histograms") or []
    if not hs:
        return {"error": "no histogram data"}
    bins = stats.get("bins") or 20
    edges = stats.get("bin_edges")
    ymax = max(max(h["counts"]) for h in hs) * 1.18
    yscale = Scale(0, ymax)
    yticks, ystep = nice_ticks(0, ymax, 5)
    axis_frame(c, fig, lay, left, right, {}, yinfo, yscale, None, yticks, ystep, grid=fig["style"].get("grid", True))
    lo, hi = edges[0], edges[-1]
    xscale = Scale(lo, hi)
    xticks, xstep = nice_ticks(lo, hi, 6)
    for tv in xticks:
        xx = xscale.map(tv, left, right)
        c.line(xx, yinfo["bottom"], xx, yinfo["bottom"] + 2.5, stroke=AXIS, sw=0.55)
        c.text(xx, yinfo["bottom"] + small * 1.35, fmt_tick(tv, xstep), size=small, color=INK, anchor="middle")
    for si, h in enumerate(hs):
        col = colors[si % len(colors)]
        for bi, cnt in enumerate(h["counts"]):
            if cnt <= 0:
                continue
            x0 = xscale.map(edges[bi], left, right)
            x1 = xscale.map(edges[bi + 1], left, right)
            y0 = yscale.map(cnt, yinfo["bottom"], yinfo["top"])
            op = 0.85 if len(hs) == 1 else 0.5
            c.rect(x0, y0, max(0.2, x1 - x0), yinfo["bottom"] - y0, fill=col, stroke=INK if len(hs) == 1 else col,
                   sw=0.35, opacity=op)
    return {"n_hist": len(hs), "max_count": max(max(h["counts"]) for h in hs)}


def _diverging_color(v):
    if v is None:
        return "#dddddd"
    v = max(-1.0, min(1.0, v))
    if v >= 0:
        return figlib.mix(DIVERGING[1], DIVERGING[2], v)
    return figlib.mix(DIVERGING[1], DIVERGING[0], -v)


def draw_heatmap(c, fig, stats, lay, left, right, yinfo, colors):
    font, small = lay["font"], lay["small"]
    cols = stats.get("columns") or []
    mat = stats.get("matrix") or []
    n = len(cols)
    if n == 0:
        return {"error": "no columns"}
    cb_w = 34.0
    grid_left = left + 6
    grid_right = right - cb_w - 14
    grid_top = yinfo["top"]
    grid_bottom = yinfo["bottom"]
    cell = min((grid_right - grid_left) / n, (grid_bottom - grid_top) / n)
    gw = cell * n
    gh = cell * n
    gx = grid_left + ((grid_right - grid_left) - gw) / 2.0
    gy = grid_top + ((grid_bottom - grid_top) - gh) / 2.0
    for i in range(n):
        for j in range(n):
            v = mat[i][j]
            x = gx + j * cell
            y = gy + i * cell
            c.rect(x, y, cell, cell, fill=_diverging_color(v), stroke="#ffffff", sw=0.8)
            if v is not None and cell >= 13:
                p = stats.get("p_matrix", [[None] * n for _ in range(n)])[i][j]
                txt = f"{v:.2f}" if i != j else "1"
                if i != j and p is not None and p < 0.05:
                    txt += "*" if p >= 0.01 else ("**" if p >= 0.001 else "***")
                col_txt = "#ffffff" if abs(v) > 0.62 else INK
                c.text(x + cell / 2.0, y + cell / 2.0 + small * 0.32, txt, size=small * 0.95, color=col_txt, anchor="middle")
    # row labels
    for i, name in enumerate(cols):
        lab = str(name)
        avail = gx - 5 - 2.0
        ell_w = figlib.text_width("…", small)
        if figlib.text_width(lab, small) > avail:
            while figlib.text_width(lab, small) + ell_w > avail and len(lab) > 4:
                lab = lab[:-1]
            lab = lab.rstrip(" (") + "…"
        c.text(gx - 3, gy + i * cell + cell / 2.0 + small * 0.32, lab, size=small, color=INK, anchor="end")
    # column labels (wrapped, up to 3 lines)
    for j, name in enumerate(cols):
        lines = figlib.wrap_text(str(name), cell - 2, small * 0.9, max_lines=3)
        yy = gy + gh + small * 1.2
        for ln in lines:
            c.text(gx + j * cell + cell / 2.0, yy, ln, size=small * 0.9, color=INK, anchor="middle")
            yy += small * 1.1
    # colorbar
    cb_x = gx + gw + 12
    cb_w_bar = 7.0
    steps = 40
    for s in range(steps):
        v = -1 + 2 * (s + 0.5) / steps
        yy = gy + gh - (s + 1) * gh / steps
        c.rect(cb_x, yy, cb_w_bar, gh / steps + 0.3, fill=_diverging_color(v), stroke=None)
    c.rect(cb_x, gy, cb_w_bar, gh, fill=None, stroke=AXIS, sw=0.4)
    for tv in (-1, -0.5, 0, 0.5, 1):
        yy = gy + gh - (tv + 1) / 2.0 * gh
        c.line(cb_x + cb_w_bar, yy, cb_x + cb_w_bar + 2, yy, stroke=AXIS, sw=0.4)
        c.text(cb_x + cb_w_bar + 3.5, yy + small * 0.32, f"{tv:g}".replace("-", "−"), size=small * 0.88, color=INK)
    c.text(cb_x + cb_w_bar / 2.0, gy - 3, "r", size=small, color=INK, anchor="middle")
    return {"nf": n, "cell_pt": cell}


# ----------------------------------------------------------------- driver
def render_one(fig, stats, idx, work, output_dir):
    style = fig["style"]
    chart = fig["chart"]
    palette = figlib.palette_colors(style.get("palette"))
    colors = palette
    subtitle = _subtitle_for(fig, stats)
    xl, xu = figspec._xlabel(fig, "x")
    yl, yu = figspec._xlabel(fig, "y")
    xlabel_text = f"{xl}" + (f" ({xu})" if xu else "") if chart not in ("heatmap", "histogram") else (
        f"{xl}" + (f" ({xu})" if xu else "") if chart == "histogram" and fig.get("x") else "")
    ylabel_text = f"{yl}" + (f" ({yu})" if yu else "") if chart != "heatmap" else ""
    # legend items
    legend_items = []
    if chart in ("bar", "grouped_bar", "box"):
        series = stats.get("series") or []
        if len(series) > 1:
            legend_items = [(s, colors[i % len(colors)], None) for i, s in enumerate(series)]
    elif chart == "scatter":
        series = stats.get("series") or []
        if len(series) > 1:
            legend_items = [(s, colors[i % len(colors)], MARKERS[i % len(MARKERS)]) for i, s in enumerate(series)]
    elif chart == "line":
        lines = stats.get("lines") or []
        if len(lines) > 1:
            legend_items = [(ln["name"], colors[i % len(colors)], MARKERS[i % len(MARKERS)]) for i, ln in enumerate(lines)]
    elif chart == "histogram":
        hs = stats.get("histograms") or []
        if len(hs) > 1:
            legend_items = [(h["name"], colors[i % len(colors)], None) for i, h in enumerate(hs)]
    lay = measure_layout(fig, stats, subtitle, legend_items)
    c = figlib.Canvas(lay["W"], lay["H"])
    # compute margins
    small = lay["small"]
    if chart == "heatmap":
        cols_h = stats.get("columns") or []
        max_lab = max([figlib.text_width(str(c), lay["small"]) for c in cols_h] or [40.0])
        left = min(max(52.0, lay["W"] * 0.45), max_lab * 0.95 + 18.0)
    else:
        # estimate max y tick label width
        left = 34.0
        if chart in ("bar", "grouped_bar", "box", "line", "scatter", "histogram"):
            left = 34.0
    right = lay["W"] - 10.0
    yinfo = {"top": lay["plot_top"], "bottom": lay["plot_bottom"], "left": left, "right": right}
    # chrome (needs yinfo for x label)
    draw_chrome(c, fig, stats, lay, subtitle, legend_items, ylabel_text, xlabel_text, yinfo, None)
    if chart in ("bar", "grouped_bar"):
        meta = draw_bar(c, fig, stats, lay, left, right, yinfo, colors)
    elif chart == "box":
        meta = draw_box(c, fig, stats, lay, left, right, yinfo, colors)
    elif chart == "scatter":
        meta = draw_scatter(c, fig, stats, lay, left, right, yinfo, colors)
    elif chart == "line":
        meta = draw_line(c, fig, stats, lay, left, right, yinfo, colors)
    elif chart == "histogram":
        meta = draw_histogram(c, fig, stats, lay, left, right, yinfo, colors)
    elif chart == "heatmap":
        meta = draw_heatmap(c, fig, stats, lay, left, right, yinfo, colors)
    else:
        meta = {"error": f"unsupported chart {chart}"}
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exp = fig["export"]
    files = {}
    formats = style.get("formats") or ["svg", "png"]
    title = fig.get("title") or f"Figure: {yl}" + (f" by {xl}" if xl != "x" else "")
    desc = (fig.get("question") or "") + " " + (figspec.caption_text(fig, stats, idx).replace("**", "").strip()[:600])
    if "svg" in formats:
        p = out_dir / exp["svg"]
        figlib.save_svg(c, p, title=title, desc=desc)
        files["svg"] = exp["svg"]
    if "png" in formats:
        p = out_dir / exp["png"]
        figlib.save_png(c, p, dpi=int(style.get("dpi") or 300))
        files["png"] = exp["png"]
    # figure data csv
    write_figure_data(fig, stats, out_dir / exp["data"])
    files["data"] = exp["data"]
    caption_md = figspec.caption_text(fig, stats, idx, stats.get("prep"))
    (out_dir / exp["caption"]).write_text(caption_md, encoding="utf-8")
    files["caption"] = exp["caption"]
    datalib.write_json(out_dir / exp["stats"], stats)
    files["stats"] = exp["stats"]
    # render meta
    texts = [p["s"] for p in c.prims if p["t"] == "text"]
    colors_used = sorted({p.get(k) for p in c.prims for k in ("fill", "stroke", "color") if p.get(k)})
    rmeta = {
        "figure_id": fig["id"], "chart": chart, "files": files,
        "canvas": {"width_pt": c.w, "height_pt": c.h, "width_mm": style["width_mm"], "height_mm": style["height_mm"],
                   "png_dpi": int(style.get("dpi") or 300), "png_px": [int(round(c.w / 72 * int(style.get("dpi") or 300))), int(round(c.h / 72 * int(style.get("dpi") or 300)))] if "png" in formats else None},
        "texts": texts, "colors_used": colors_used, "palette": palette[:8],
        "font_sizes": sorted({p["size"] for p in c.prims if p["t"] == "text"}),
        "subtitle": subtitle, "axis_labels": {"x": xlabel_text, "y": ylabel_text},
        "legend_labels": [it[0] for it in legend_items], "prims": len(c.prims),
        "missing_glyphs": sorted(c.missing_glyphs), "draw_meta": meta,
        "caption": caption_md.strip(), "drawn": {"title": fig.get("title")},
    }
    return rmeta, caption_md


def write_figure_data(fig, stats, path):
    chart = fig["chart"]
    cols, rows = [], []
    if chart in ("bar", "grouped_bar", "box"):
        cols = ["x", "series", "n", "value", "error_low", "error_high"]
        if chart == "box":
            cols = ["x", "n", "min", "q1", "median", "q3", "max"]
            for g in stats.get("groups", []):
                rows.append([g.get("x"), g.get("n"), g.get("min"), g.get("q1"), g.get("median"), g.get("q3"), g.get("max")])
        else:
            for g in stats.get("groups", []):
                err = g.get("error") or {}
                rows.append([g.get("x"), g.get("series"), g.get("n"), g.get("mean"), err.get("low"), err.get("high")])
    elif chart == "scatter":
        cols = ["x", "y", "group"]
        rows = [[p["x"], p["y"], p.get("group")] for p in stats.get("points", [])]
    elif chart == "line":
        cols = ["series", "x", "n", "value", "error_low", "error_high"]
        for ln in stats.get("lines", []):
            for p in ln["points"]:
                err = p.get("error") or {}
                rows.append([ln["name"], p.get("x"), p.get("n"), p.get("mean"), err.get("low"), err.get("high")])
    elif chart == "histogram":
        cols = ["series", "bin_left", "bin_right", "count"]
        edges = stats.get("bin_edges", [])
        for h in stats.get("histograms", []):
            for i, c in enumerate(h.get("counts", [])):
                rows.append([h["name"], edges[i], edges[i + 1], c])
    elif chart == "heatmap":
        cols = stats.get("columns", [])
        for i, name in enumerate(cols):
            row = [name] + stats.get("matrix", [])[i]
            rows.append(row)
        cols = ["column"] + cols
    datalib.write_csv(path, cols, [dict(zip(cols, r)) for r in rows])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    out_dir = Path(args.output) if args.output else work / "render"
    spec_raw = datalib.read_json(work / "figure_spec.json", None)
    tables = datalib.read_json(work / "tables.json", []) or []
    stats_all = (datalib.read_json(work / "stats.json", {}) or {}).get("figures", {})
    if spec_raw is None:
        print("ERROR: work/figure_spec.json missing")
        return 2
    spec, errors, warnings = figspec.normalize_spec(spec_raw, tables)
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1
    metas = {}
    for idx, fig in enumerate(spec["figures"], 1):
        stats = stats_all.get(fig["id"])
        if stats is None:
            print(f"ERROR: no stats for {fig['id']}; run compute_stats.py first")
            return 1
        rmeta, caption_md = render_one(fig, stats, idx, work, out_dir)
        metas[fig["id"]] = rmeta
        print(f"RENDERED {fig['id']} [{fig['chart']}]: files={rmeta['files']} texts={len(rmeta['texts'])} "
              f"size={rmeta['canvas']['width_mm']}x{rmeta['canvas']['height_mm']}mm png_dpi={rmeta['canvas']['png_dpi']}")
        if rmeta["missing_glyphs"]:
            print(f"  note: PNG preview lacks glyphs {rmeta['missing_glyphs']} (available in SVG)")
    datalib.write_json(work / "render_meta.json", {"figures": metas, "warnings": warnings})
    print("RESULT: OK rendered", len(metas), "figure(s) ->", out_dir)
    print("NEXT: run audit_figure.py, then assemble_outputs.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
