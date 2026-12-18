#!/usr/bin/env python3
"""charts -- compact deterministic chart renderer for the multistep analysis
report.  Draws a display list (figlib) to SVG + 300 dpi PNG + plotted data CSV
and returns the list of drawn text strings for validation.

Chart specs (built in run_pipeline.py from analysis results):
  {"chart": "bar", "title", "subtitle", "x_label", "y_label", "categories": [{x, value, n, err_low, err_high}], "value_suffix": ""}
  {"chart": "scatter", "title", "subtitle", "x_label", "y_label", "points": [{x, y}], "fit": {intercept, slope, r2}, "annotation": [...]}
  {"chart": "histogram", "title", "subtitle", "x_label", "y_label", "edges": [...], "counts": [...], "n": N}
  {"chart": "line", "title", "subtitle", "x_label", "y_label", "points": [{x, value, n, err_low, err_high}], "series": [...]}
"""

from __future__ import annotations

import math
from pathlib import Path

import datalib
import figlib
import reportfmt as rf

INK = "#1a1a1a"
MUTED = "#555555"
GRID = "#e3e3e3"
AXIS = "#333333"
PALETTE = figlib.OKABE_ITO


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
        return f"{v:,.0f}" if abs(v) >= 10000 else f"{v:.0f}"
    return f"{v:.{int(math.ceil(-math.log10(step)))}f}"


def fmt_val(v, sig=4):
    return rf.fnum(v, sig)


class Scale:
    def __init__(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        if self.hi <= self.lo:
            self.hi = self.lo + 1.0

    def map(self, v, p_lo, p_hi):
        return p_lo + (float(v) - self.lo) / (self.hi - self.lo) * (p_hi - p_lo)


def _rect(c, x, y, w, h, fill=None, stroke=None, sw=0.4, opacity=1.0):
    c.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, opacity=opacity)


def _frame(c, left, right, top, bottom, yscale, yticks, ystep, grid=True):
    font = 8.0
    small = font * 0.86
    if grid:
        for tv in yticks:
            yy = yscale.map(tv, bottom, top)
            c.line(left, yy, right, yy, stroke=GRID, sw=0.35)
    for tv in yticks:
        yy = yscale.map(tv, bottom, top)
        c.line(left - 2.5, yy, left, yy, stroke=AXIS, sw=0.55)
        c.text(left - 4.5, yy + small * 0.34, fmt_tick(tv, ystep), size=small, color=INK, anchor="end")
    c.line(left, bottom, right, bottom, stroke=AXIS, sw=0.6)
    c.line(left, top, left, bottom, stroke=AXIS, sw=0.6)
    c.line(left, top, right, top, stroke=AXIS, sw=0.0)


def _chrome(c, W, H, title, subtitle, ylabel, xlabel, plot_top, top_bottom, left, right):
    font = 8.0
    small = font * 0.86
    if title:
        c.text(8, 13, title, size=font * 1.12, color=INK, weight="bold")
    if subtitle:
        c.text(8, 25, subtitle, size=small, color=MUTED)
    if ylabel:
        c.text(8, plot_top - 5, ylabel, size=font, color=INK, weight="bold")
    if xlabel:
        c.text((left + right) / 2.0, H - 6, xlabel, size=font, color=INK, anchor="middle")


def _layout(title, subtitle):
    W = 90 / 25.4 * 72
    H = 72 / 25.4 * 72
    top = 8 + (13 if title else 0) + (12 if subtitle else 0) + 12
    bottom = H - 28
    return W, H, top, bottom


def render(spec, out_dir, basename, style=None, png=True):
    style = style or {}
    chart = spec.get("chart", "bar")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    W, H, plot_top, plot_bottom = _layout(spec.get("title"), spec.get("subtitle"))
    left = 40.0
    right = W - 10.0
    c = figlib.Canvas(W, H)
    ylabel = spec.get("y_label") or ""
    xlabel = spec.get("x_label") or ""
    _chrome(c, W, H, spec.get("title"), spec.get("subtitle"), ylabel, xlabel, plot_top, plot_bottom, left, right)
    texts_meta = {}
    if chart == "bar":
        cats = spec.get("categories") or []
        if not cats:
            return {"error": "no categories"}
        hi = max([max(cat.get("err_high") if cat.get("err_high") is not None else cat["value"], cat["value"], 0) for cat in cats])
        hi = hi * 1.22 if hi > 0 else 1.0
        yscale = Scale(0, hi)
        yticks, ystep = nice_ticks(0, hi, 5)
        _frame(c, left, right, plot_top, plot_bottom, yscale, yticks, ystep)
        slot = (right - left) / len(cats)
        bw = slot * 0.6
        for i, cat in enumerate(cats):
            cx = left + slot * (i + 0.5)
            v = cat["value"]
            yv = yscale.map(v, plot_bottom, plot_top)
            col = PALETTE[i % len(PALETTE)] if len(cats) <= 1 else PALETTE[0]
            _rect(c, cx - bw / 2, yv, bw, max(0.0, plot_bottom - yv), fill=col, stroke=INK, sw=0.35)
            lo, hi_e = cat.get("err_low"), cat.get("err_high")
            if lo is not None and hi_e is not None and cat.get("n", 0) > 1:
                ylo = yscale.map(lo, plot_bottom, plot_top)
                yhi = yscale.map(hi_e, plot_bottom, plot_top)
                c.line(cx, yhi, cx, ylo, stroke=INK, sw=0.8)
                c.line(cx - 3, yhi, cx + 3, yhi, stroke=INK, sw=0.8)
                c.line(cx - 3, ylo, cx + 3, ylo, stroke=INK, sw=0.8)
            c.text(cx, yscale.map(hi_e if hi_e is not None else v, plot_bottom, plot_top) - 2.5,
                   fmt_val(v) + (spec.get("value_suffix") or ""), size=8.0 * 0.86 * 0.95, color=INK, anchor="middle")
            lines = figlib.wrap_text(str(cat["x"]), slot * 0.95, 8.0 * 0.86, max_lines=2)
            yy = plot_bottom + 8.0 * 0.86 * 1.3
            for ln in lines:
                c.text(cx, yy, ln, size=8.0 * 0.86, color=INK, anchor="middle")
                yy += 8.0 * 0.86 * 1.18
            n = cat.get("n")
            if n:
                c.text(cx, yy + 0.3, f"n={n}", size=8.0 * 0.86 * 0.95, color=MUTED, anchor="middle")
        texts_meta["value_labels"] = [fmt_val(cat["value"]) + (spec.get("value_suffix") or "") for cat in cats]
    elif chart == "scatter":
        pts = spec.get("points") or []
        if not pts:
            return {"error": "no points"}
        xs = [p["x"] for p in pts]
        ys = [p["y"] for p in pts]
        xlo, xhi = min(xs), max(xs)
        if xhi == xlo:
            xhi = xlo + 1.0
        xpad = (xhi - xlo) * 0.06
        xscale = Scale(xlo - xpad, xhi + xpad)
        ylo, yhi = min(ys), max(ys)
        if yhi == ylo:
            yhi = ylo + 1.0
        ypad = (yhi - ylo) * 0.10
        yscale = Scale(ylo - ypad, yhi + ypad)
        yticks, ystep = nice_ticks(yscale.lo, yscale.hi, 5)
        _frame(c, left, right, plot_top, plot_bottom, yscale, yticks, ystep)
        xticks, xstep = nice_ticks(xscale.lo, xscale.hi, 6)
        for tv in xticks:
            xx = xscale.map(tv, left, right)
            c.line(xx, plot_bottom, xx, plot_bottom + 2.5, stroke=AXIS, sw=0.55)
            c.text(xx, plot_bottom + 8.0 * 0.86 * 1.35, fmt_tick(tv, xstep), size=8.0 * 0.86, color=INK, anchor="middle")
        r = 2.0 if len(pts) < 150 else 1.5
        for p in pts:
            c.circle(xscale.map(p["x"], left, right), yscale.map(p["y"], plot_bottom, plot_top), r,
                     fill=PALETTE[0], stroke="#ffffff", sw=0.3, opacity=0.88)
        fit = spec.get("fit")
        if fit and fit.get("slope") is not None:
            x1, x2 = xlo, xhi
            y1 = fit["intercept"] + fit["slope"] * x1
            y2 = fit["intercept"] + fit["slope"] * x2
            c.line(xscale.map(x1, left, right), yscale.map(y1, plot_bottom, plot_top),
                   xscale.map(x2, left, right), yscale.map(y2, plot_bottom, plot_top), stroke=INK, sw=1.1, dash="4,2.5")
        ann = spec.get("annotation") or []
        if ann:
            wbox = max(figlib.text_width(a, 8.0 * 0.86 * 0.95) for a in ann) + 8
            hbox = len(ann) * 8.0 * 0.86 * 1.35 + 4
            c.rect(left + 5, plot_top + 4, wbox, hbox, fill="#ffffff", stroke="#cccccc", sw=0.4, opacity=0.92)
            ty = plot_top + 4 + 8.0 * 0.86 * 1.25
            for a in ann:
                c.text(left + 9, ty, a, size=8.0 * 0.86 * 0.95, color=INK)
                ty += 8.0 * 0.86 * 1.35
        texts_meta["annotation"] = ann
    elif chart == "histogram":
        edges = spec.get("edges") or []
        counts = spec.get("counts") or []
        if not edges or not counts:
            return {"error": "no histogram data"}
        ymax = max(counts) * 1.18 if max(counts) > 0 else 1.0
        yscale = Scale(0, ymax)
        yticks, ystep = nice_ticks(0, ymax, 5)
        _frame(c, left, right, plot_top, plot_bottom, yscale, yticks, ystep)
        xscale = Scale(edges[0], edges[-1])
        xticks, xstep = nice_ticks(edges[0], edges[-1], 6)
        for tv in xticks:
            xx = xscale.map(tv, left, right)
            c.line(xx, plot_bottom, xx, plot_bottom + 2.5, stroke=AXIS, sw=0.55)
            c.text(xx, plot_bottom + 8.0 * 0.86 * 1.35, fmt_tick(tv, xstep), size=8.0 * 0.86, color=INK, anchor="middle")
        for i, cnt in enumerate(counts):
            if cnt <= 0:
                continue
            x0 = xscale.map(edges[i], left, right)
            x1 = xscale.map(edges[i + 1], left, right)
            y0 = yscale.map(cnt, plot_bottom, plot_top)
            _rect(c, x0, y0, max(0.2, x1 - x0), plot_bottom - y0, fill=PALETTE[0], stroke=INK, sw=0.35)
    elif chart == "line":
        pts = spec.get("points") or []
        if not pts:
            return {"error": "no points"}
        xs = [p["x"] for p in pts]
        ys = [p["value"] for p in pts]
        xlo, xhi = min(xs), max(xs)
        if xhi == xlo:
            xhi = xlo + 1.0
        xpad = (xhi - xlo) * 0.05
        xscale = Scale(xlo - xpad, xhi + xpad)
        ylo, yhi = min(ys), max(ys)
        if yhi == ylo:
            yhi = ylo + 1.0
        ypad = (yhi - ylo) * 0.10
        yscale = Scale(ylo - ypad, yhi + ypad)
        yticks, ystep = nice_ticks(yscale.lo, yscale.hi, 5)
        _frame(c, left, right, plot_top, plot_bottom, yscale, yticks, ystep)
        xticks, xstep = nice_ticks(xscale.lo, xscale.hi, 6)
        for tv in xticks:
            xx = xscale.map(tv, left, right)
            c.line(xx, plot_bottom, xx, plot_bottom + 2.5, stroke=AXIS, sw=0.55)
            c.text(xx, plot_bottom + 8.0 * 0.86 * 1.35, fmt_tick(tv, xstep), size=8.0 * 0.86, color=INK, anchor="middle")
        coords = [(xscale.map(p["x"], left, right), yscale.map(p["value"], plot_bottom, plot_top)) for p in pts]
        if len(coords) >= 2:
            c.polyline(coords, stroke=PALETTE[0], sw=1.1)
        for (xx, yy), p in zip(coords, pts):
            lo, hi_e = p.get("err_low"), p.get("err_high")
            if lo is not None and hi_e is not None:
                ylo = yscale.map(lo, plot_bottom, plot_top)
                yhi = yscale.map(hi_e, plot_bottom, plot_top)
                c.line(xx, yhi, xx, ylo, stroke=PALETTE[0], sw=0.7)
                c.line(xx - 2.2, yhi, xx + 2.2, yhi, stroke=PALETTE[0], sw=0.7)
                c.line(xx - 2.2, ylo, xx + 2.2, ylo, stroke=PALETTE[0], sw=0.7)
            c.circle(xx, yy, 2.2, fill=PALETTE[0], stroke="#ffffff", sw=0.4)
    else:
        return {"error": f"unsupported chart {chart}"}

    # caption
    cap = spec.get("caption") or build_caption(spec)
    files = {"svg": f"{basename}.svg", "data": f"{basename}_data.csv"}
    if png:
        files["png"] = f"{basename}.png"
    figlib.save_svg(c, out_dir / files["svg"], title=spec.get("title") or basename, desc=cap[:500])
    if png:
        figlib.save_png(c, out_dir / files["png"], dpi=300)
    _write_data(spec, out_dir / files["data"])
    meta = {"chart": chart, "files": files, "texts": [p["s"] for p in c.prims if p["t"] == "text"],
            "caption": cap, "draw": texts_meta,
            "canvas_mm": [90, 72], "png_dpi": 300 if png else None,
            "missing_glyphs": sorted(c.missing_glyphs)}
    return meta


def build_caption(spec):
    chart = spec.get("chart")
    parts = []
    title = spec.get("title")
    if title:
        parts.append(f"**{title}.**")
    bits = []
    xl = spec.get("x_label") or ""
    yl = spec.get("y_label") or ""
    if xl and yl:
        bits.append(f"{yl} by {xl}.")
    if chart == "bar":
        cat = spec.get("categories") or []
        err = spec.get("error_label") or ("± 1 SD" if any(c.get("err_low") is not None for c in cat) else "no error bars")
        ns = sorted({c.get("n") for c in cat if c.get("n")})
        n_txt = f"n = {ns[0]} per group" if len(ns) == 1 else (f"n = {ns[0]} to {ns[-1]} per group" if ns else "")
        bits.append(f"Bars show the group mean with error bars ({err}); {n_txt} (shown under the labels).")
    elif chart == "scatter":
        fit = spec.get("fit")
        if fit:
            bits.append(f"Points are individual observations; the dashed line is the ordinary least-squares fit (y = {fmt_val(fit['intercept'])} + {fmt_val(fit['slope'])}·x, R² = {fmt_val(fit.get('r2'))}).")
        else:
            bits.append("Points are individual observations.")
        bits.append(f"n = {len(spec.get('points') or [])} observations.")
    elif chart == "histogram":
        edges = spec.get("edges") or []
        w = (edges[1] - edges[0]) if len(edges) > 1 else None
        bits.append(f"Histogram with {len(spec.get('counts') or [])} bins" + (f" (bin width {fmt_val(w)})" if w else "") + f"; n = {spec.get('n')} observations.")
    elif chart == "line":
        bits.append("Points are group means; error bars show ± 1 SD." if spec.get("points") and spec["points"][0].get("err_low") is not None else "Points are group means.")
    if spec.get("subtitle"):
        bits.append(spec["subtitle"] + ".")
    for n in spec.get("notes") or []:
        bits.append(n)
    return " ".join(parts + bits).strip()


def _write_data(spec, path):
    chart = spec.get("chart")
    cols, rows = [], []
    if chart == "bar":
        cols = ["x", "value", "n", "err_low", "err_high"]
        rows = [[c.get("x"), c.get("value"), c.get("n"), c.get("err_low"), c.get("err_high")] for c in spec.get("categories") or []]
    elif chart == "scatter":
        cols = ["x", "y"]
        rows = [[p["x"], p["y"]] for p in spec.get("points") or []]
    elif chart == "histogram":
        cols = ["bin_left", "bin_right", "count"]
        edges = spec.get("edges") or []
        rows = [[edges[i], edges[i + 1], cnt] for i, cnt in enumerate(spec.get("counts") or [])]
    elif chart == "line":
        cols = ["x", "value", "n", "err_low", "err_high"]
        rows = [[p["x"], p["value"], p.get("n"), p.get("err_low"), p.get("err_high")] for p in spec.get("points") or []]
    datalib.write_csv(path, cols, [dict(zip(cols, r)) for r in rows])
