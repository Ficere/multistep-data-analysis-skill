#!/usr/bin/env python3
"""figlib -- a small vector canvas with SVG and dependency-free PNG backends.

The skill draws every figure onto one display list; the SVG and PNG backends
render the *same* primitives, so the preview cannot drift from the vector
figure.  No third-party packages are required.  Coordinates are in points
(1 pt = 1/72 inch); the canvas knows its physical width/height in millimetres
and exports SVG in mm plus PNG at a requested DPI.  Text uses an embedded
5x7 bitmap font for the PNG fallback (ASCII; non-ASCII glyphs are reported
as missing and remain available in the SVG).
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

# ------------------------------------------------------------------ colour utils
def hex_to_rgb(color):
    if color is None:
        return None
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (0, 0, 0)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def luminance(color):
    """WCAG relative luminance (0..1)."""
    rgb = hex_to_rgb(color)
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def gray_value(color):
    rgb = hex_to_rgb(color)
    return round(0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2])


def mix(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex([a[i] * (1 - t) + b[i] * t for i in range(3)])


def is_cjk(ch):
    o = ord(ch)
    return (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x3000 <= o <= 0x30FF
            or 0xFF00 <= o <= 0xFFEF or 0xAC00 <= o <= 0xD7AF)


def text_width(s, size, weight="normal"):
    w = 0.0
    for ch in s:
        if is_cjk(ch):
            w += size * 1.0
        elif ch in "il.,:;'|! ":
            w += size * 0.30
        elif ch in "mwMW@":
            w += size * 0.82
        elif ch.isupper():
            w += size * 0.64
        else:
            w += size * 0.55
    return w * (1.04 if weight == "bold" else 1.0)


def wrap_text(s, max_width, size, weight="normal", max_lines=None):
    """Greedy wrap that handles CJK characters without spaces."""
    tokens = []
    buf = ""
    for ch in s:
        if ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(" ")
        elif is_cjk(ch):
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        else:
            buf += ch
    if buf:
        tokens.append(buf)
    lines = []
    cur = ""
    for tok in tokens:
        trial = cur + tok
        if text_width(trial, size, weight) <= max_width or not cur.strip():
            cur = trial
        else:
            lines.append(cur.rstrip())
            cur = "" if tok == " " else tok
    if cur.strip():
        lines.append(cur.rstrip())
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip(" .") + "..."
    return lines


# ASCII fallbacks used by the PNG preview for glyphs missing from the 5x7 font
TRANSLIT = {
    "ρ": "rho", "η": "eta", "α": "alpha", "β": "beta", "μ": "u", "µ": "u", "σ": "sigma",
    "²": "^2", "³": "^3", "±": "+/-", "×": "x", "·": "*", "−": "-", "–": "-", "—": "-",
    "≤": "<=", "≥": ">=", "≈": "~", "°": "deg", "’": "'", "‘": "'", "“": '"', "”": '"',
    "…": "...", "→": "->", "←": "<-", "‰": "permille",
}


def transliterate(s):
    out = []
    for ch in s:
        if ord(ch) < 128:
            out.append(ch)
        elif ch in TRANSLIT:
            out.append(TRANSLIT[ch])
        elif ch in _FONT:
            out.append(ch)
        else:
            out.append("")
    return "".join(out)


# ------------------------------------------------------------------- 5x7 font
_FONT = {
    " ": ["00000"] * 7,
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '"': ["01010", "01010", "01010", "00000", "00000", "00000", "00000"],
    "#": ["01010", "01010", "11111", "01010", "11111", "01010", "01010"],
    "$": ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    "%": ["11001", "11001", "00010", "00100", "01000", "10011", "10011"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "*": ["00000", "00100", "10101", "01110", "10101", "00100", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ",": ["00000", "00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "00100", "00100"],
    "/": ["00001", "00001", "00010", "00100", "01000", "10000", "10000"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    ";": ["00000", "00000", "00100", "00100", "00000", "00100", "00100", "01000"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    "@": ["01110", "10001", "00001", "01101", "10101", "10101", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "10001", "11001", "10101", "10011", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "[": ["01110", "01000", "01000", "01000", "01000", "01000", "01110"],
    "\\": ["10000", "10000", "01000", "00100", "00010", "00001", "00001"],
    "]": ["01110", "00010", "00010", "00010", "00010", "00010", "01110"],
    "^": ["00100", "01010", "10001", "00000", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "`": ["01000", "00100", "00010", "00000", "00000", "00000", "00000"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "11110", "10001", "10001", "10001", "11110"],
    "c": ["00000", "00000", "01110", "10000", "10000", "10001", "01110"],
    "d": ["00001", "00001", "01111", "10001", "10001", "10001", "01111"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "f": ["00110", "01001", "01000", "11100", "01000", "01000", "01000"],
    "g": ["00000", "00000", "01110", "10001", "10001", "10001", "01111", "00001", "01110"],
    "h": ["10000", "10000", "11110", "10001", "10001", "10001", "10001"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "j": ["00010", "00000", "00110", "00010", "00010", "00010", "00010", "10010", "01100"],
    "k": ["10000", "10000", "10010", "10100", "11000", "10100", "10010"],
    "l": ["01100", "00100", "00100", "00100", "00100", "00100", "01110"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10101", "10101"],
    "n": ["00000", "00000", "11110", "10001", "10001", "10001", "10001"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "p": ["00000", "00000", "11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "q": ["00000", "00000", "01111", "10001", "10001", "01111", "00001", "00001", "00001"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
    "t": ["01000", "01000", "11100", "01000", "01000", "01001", "00110"],
    "u": ["00000", "00000", "10001", "10001", "10001", "10011", "01101"],
    "v": ["00000", "00000", "10001", "10001", "10001", "01010", "00100"],
    "w": ["00000", "00000", "10001", "10001", "10101", "10101", "01010"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "y": ["00000", "00000", "10001", "10001", "10001", "01111", "00001", "00001", "01110"],
    "z": ["00000", "00000", "11111", "00010", "00100", "01000", "11111"],
    "{": ["00010", "00100", "00100", "01000", "00100", "00100", "00010"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    "}": ["01000", "00100", "00100", "00010", "00100", "00100", "01000"],
    "~": ["00000", "00000", "01000", "10101", "00010", "00000", "00000"],
}


# ------------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, width_pt, height_pt, background="#ffffff"):
        self.w = float(width_pt)
        self.h = float(height_pt)
        self.background = background
        self.prims = []
        self.missing_glyphs = set()

    # --- primitives
    def rect(self, x, y, w, h, fill=None, stroke=None, sw=0.5, dash=None, opacity=1.0):
        self.prims.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill,
                           "stroke": stroke, "sw": sw, "dash": dash, "opacity": opacity})

    def line(self, x1, y1, x2, y2, stroke="#000000", sw=0.5, dash=None, opacity=1.0):
        self.prims.append({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                           "stroke": stroke, "sw": sw, "dash": dash, "opacity": opacity})

    def polyline(self, pts, stroke="#000000", sw=0.8, dash=None, opacity=1.0):
        self.prims.append({"t": "polyline", "pts": [(float(x), float(y)) for x, y in pts],
                           "stroke": stroke, "sw": sw, "dash": dash, "opacity": opacity})

    def polygon(self, pts, fill=None, stroke=None, sw=0.5, opacity=1.0):
        self.prims.append({"t": "polygon", "pts": [(float(x), float(y)) for x, y in pts],
                           "fill": fill, "stroke": stroke, "sw": sw, "opacity": opacity})

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=0.5, opacity=1.0):
        self.prims.append({"t": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill,
                           "stroke": stroke, "sw": sw, "opacity": opacity})

    def text(self, x, y, s, size=8, color="#000000", anchor="start", weight="normal", opacity=1.0):
        if not s:
            return
        for ch in s:
            if ord(ch) >= 128 and ch not in TRANSLIT and ch != "\n":
                self.missing_glyphs.add(ch)
        self.prims.append({"t": "text", "x": x, "y": y, "s": s, "size": size, "color": color,
                           "anchor": anchor, "weight": weight, "opacity": opacity})

    # --- SVG
    def to_svg(self, width_mm=None, height_mm=None, title="", desc=""):
        wmm = width_mm if width_mm else self.w / 72.0 * 25.4
        hmm = height_mm if height_mm else self.h / 72.0 * 25.4
        out = []
        out.append('<?xml version="1.0" encoding="UTF-8"?>')
        out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{wmm:.2f}mm" height="{hmm:.2f}mm" '
                   f'viewBox="0 0 {self.w:.2f} {self.h:.2f}" role="img">')
        if title:
            out.append(f"<title>{_esc(title)}</title>")
        if desc:
            out.append(f"<desc>{_esc(desc)}</desc>")
        out.append(f'<rect x="0" y="0" width="{self.w:.2f}" height="{self.h:.2f}" fill="{self.background}"/>')
        out.append('<g font-family="Arial, Helvetica, \'Noto Sans CJK SC\', \'PingFang SC\', \'Microsoft YaHei\', sans-serif" '
                   'stroke-linecap="butt" stroke-linejoin="miter" shape-rendering="geometricPrecision">')
        for p in self.prims:
            t = p["t"]
            if t == "rect":
                attrs = [f'x="{p["x"]:.2f}"', f'y="{p["y"]:.2f}"', f'width="{p["w"]:.2f}"', f'height="{p["h"]:.2f}"']
                attrs.append(f'fill="{p["fill"]}"' if p["fill"] else 'fill="none"')
                if p["stroke"]:
                    attrs += [f'stroke="{p["stroke"]}"', f'stroke-width="{p["sw"]:.2f}"']
                    if p["dash"]:
                        attrs.append(f'stroke-dasharray="{p["dash"]}"')
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<rect " + " ".join(attrs) + "/>")
            elif t == "line":
                attrs = [f'x1="{p["x1"]:.2f}"', f'y1="{p["y1"]:.2f}"', f'x2="{p["x2"]:.2f}"', f'y2="{p["y2"]:.2f}"',
                         f'stroke="{p["stroke"]}"', f'stroke-width="{p["sw"]:.2f}"']
                if p["dash"]:
                    attrs.append(f'stroke-dasharray="{p["dash"]}"')
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<line " + " ".join(attrs) + "/>")
            elif t == "polyline":
                pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in p["pts"])
                attrs = [f'points="{pts}"', 'fill="none"', f'stroke="{p["stroke"]}"', f'stroke-width="{p["sw"]:.2f}"']
                if p["dash"]:
                    attrs.append(f'stroke-dasharray="{p["dash"]}"')
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<polyline " + " ".join(attrs) + "/>")
            elif t == "polygon":
                pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in p["pts"])
                attrs = [f'points="{pts}"']
                attrs.append(f'fill="{p["fill"]}"' if p["fill"] else 'fill="none"')
                if p["stroke"]:
                    attrs += [f'stroke="{p["stroke"]}"', f'stroke-width="{p["sw"]:.2f}"']
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<polygon " + " ".join(attrs) + "/>")
            elif t == "circle":
                attrs = [f'cx="{p["cx"]:.2f}"', f'cy="{p["cy"]:.2f}"', f'r="{p["r"]:.2f}"']
                attrs.append(f'fill="{p["fill"]}"' if p["fill"] else 'fill="none"')
                if p["stroke"]:
                    attrs += [f'stroke="{p["stroke"]}"', f'stroke-width="{p["sw"]:.2f}"']
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<circle " + " ".join(attrs) + "/>")
            elif t == "text":
                anchor = {"start": "start", "middle": "middle", "end": "end"}[p["anchor"]]
                attrs = [f'x="{p["x"]:.2f}"', f'y="{p["y"]:.2f}"', f'font-size="{p["size"]:.2f}"',
                         f'fill="{p["color"]}"', f'text-anchor="{anchor}"']
                if p["weight"] == "bold":
                    attrs.append('font-weight="700"')
                if p["opacity"] != 1.0:
                    attrs.append(f'opacity="{p["opacity"]:.3f}"')
                out.append("<text " + " ".join(attrs) + ">" + _esc(p["s"]) + "</text>")
        out.append("</g></svg>")
        return "\n".join(out) + "\n"

    # --- PNG
    def to_png(self, dpi=300, background=None, supersample=2):
        W0 = max(1, int(round(self.w / 72.0 * dpi)))
        H0 = max(1, int(round(self.h / 72.0 * dpi)))
        ss = max(1, int(supersample))
        W, H = W0 * ss, H0 * ss
        scale = W / self.w
        bg = hex_to_rgb(background or self.background)
        buf = bytearray(bg) * (W * H)
        for p in self.prims:
            _png_prim(p, buf, W, H, scale)
        if ss > 1:
            # box-filter downsample ss x ss -> 1 for antialiasing
            out = bytearray(W0 * H0 * 3)
            inc = 3 * ss
            n = ss * ss
            for y0 in range(H0):
                base = (y0 * ss) * W * 3
                row_out = y0 * W0 * 3
                for x0 in range(W0):
                    r = g = b = 0
                    off = base + x0 * ss * 3
                    for sy in range(ss):
                        off_y = off + sy * W * 3
                        for sx in range(ss):
                            o = off_y + sx * 3
                            r += buf[o]
                            g += buf[o + 1]
                            b += buf[o + 2]
                    o2 = row_out + x0 * 3
                    out[o2] = r // n
                    out[o2 + 1] = g // n
                    out[o2 + 2] = b // n
            buf = out
            W, H = W0, H0
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw.extend(buf[y * stride:(y + 1) * stride])
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        png += chunk(b"IEND", b"")
        return png


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


# --------------------------------------------------------------- PNG rasteriser
def _blend(buf, idx, rgb, alpha=1.0):
    if alpha >= 0.999:
        buf[idx] = rgb[0]
        buf[idx + 1] = rgb[1]
        buf[idx + 2] = rgb[2]
    else:
        for k in range(3):
            buf[idx + k] = int(buf[idx + k] * (1 - alpha) + rgb[k] * alpha)


def _put(buf, W, H, x, y, rgb, alpha=1.0):
    if 0 <= x < W and 0 <= y < H:
        _blend(buf, (y * W + x) * 3, rgb, alpha)


def _fill_span(buf, W, H, y, x0, x1, rgb, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(round(x0)))
    x1 = min(W - 1, int(round(x1)))
    for x in range(x0, x1 + 1):
        _put(buf, W, H, x, y, rgb, alpha)


def _fill_rect(buf, W, H, x0, y0, x1, y1, rgb, alpha=1.0):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    for y in range(max(0, int(round(ya))), min(H - 1, int(round(yb))) + 1):
        _fill_span(buf, W, H, y, xa, xb, rgb, alpha)


def _line_px(buf, W, H, x0, y0, x1, y1, rgb, thick=1.0, alpha=1.0, dash=None):
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    r = max(0.5, thick / 2.0)
    dist = 0.0
    on = True
    dash_len = 0.0
    dash_idx = 0
    segments = [float(v) for v in dash.split(",")] if dash else None
    while True:
        if on:
            if r <= 0.6:
                _put(buf, W, H, x0, y0, rgb, alpha)
            else:
                rr = int(math.ceil(r))
                for oy in range(-rr, rr + 1):
                    for ox in range(-rr, rr + 1):
                        if ox * ox + oy * oy <= r * r + 0.25:
                            _put(buf, W, H, x0 + ox, y0 + oy, rgb, alpha)
        if segments:
            dash_len += 1.0
            if dash_len >= segments[dash_idx % len(segments)]:
                dash_len = 0.0
                dash_idx += 1
                on = not on
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy


def _fill_polygon(buf, W, H, pts, rgb, alpha=1.0):
    if len(pts) < 3:
        return
    ys = [p[1] for p in pts]
    y_min = max(0, int(math.floor(min(ys))))
    y_max = min(H - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y_min, y_max + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _fill_span(buf, W, H, y, xs[i], xs[i + 1], rgb, alpha)


def _stroke_poly(buf, W, H, pts, rgb, thick, alpha=1.0, closed=False, dash=None):
    pts = [(int(round(x)), int(round(y))) for x, y in pts]
    for i in range(len(pts) - 1):
        _line_px(buf, W, H, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], rgb, thick, alpha, dash)
    if closed and len(pts) > 1:
        _line_px(buf, W, H, pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], rgb, thick, alpha, dash)


def _draw_text_png(buf, W, H, x, y, s, size_pt, rgb, scale, anchor, weight):
    """Draw text with the 5x7 bitmap font.  y is the baseline."""
    s = transliterate(s)
    px_size = size_pt * scale
    gscale = max(1, int(round(px_size * 0.72 / 7.0)))
    adv = 6 * gscale
    total = sum(adv if ord(ch) < 128 else 2 * adv for ch in s)
    start_x = x * scale
    if anchor == "middle":
        start_x -= total / 2.0
    elif anchor == "end":
        start_x -= total
    base_y = y * scale
    cx = int(round(start_x))
    for ch in s:
        if ord(ch) >= 128:
            cx += 2 * adv
            continue
        glyph = _FONT.get(ch, _FONT["?"])
        seven = 7
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    x0 = cx + col * gscale
                    y0 = int(round(base_y - seven * gscale)) + row * gscale
                    _fill_rect(buf, W, H, x0, y0, x0 + gscale - 1, y0 + gscale - 1, rgb)
                    if weight == "bold":
                        _fill_rect(buf, W, H, x0 + 1, y0, x0 + gscale, y0 + gscale - 1, rgb)
        cx += adv


def _png_prim(p, buf, W, H, scale):
    t = p["t"]
    alpha = p.get("opacity", 1.0)
    if t == "rect":
        x0, y0 = p["x"] * scale, p["y"] * scale
        x1, y1 = (p["x"] + p["w"]) * scale, (p["y"] + p["h"]) * scale
        if p["fill"]:
            _fill_rect(buf, W, H, x0, y0, x1, y1, hex_to_rgb(p["fill"]), alpha)
        if p["stroke"] and p["sw"] > 0:
            col = hex_to_rgb(p["stroke"])
            th = max(1.0, p["sw"] * scale)
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            _stroke_poly(buf, W, H, pts, col, th, alpha, closed=True, dash=p.get("dash"))
    elif t == "line":
        _line_px(buf, W, H, p["x1"] * scale, p["y1"] * scale, p["x2"] * scale, p["y2"] * scale,
                 hex_to_rgb(p["stroke"]), max(1.0, p["sw"] * scale), alpha, p.get("dash"))
    elif t == "polyline":
        pts = [(x * scale, y * scale) for x, y in p["pts"]]
        _stroke_poly(buf, W, H, pts, hex_to_rgb(p["stroke"]), max(1.0, p["sw"] * scale), alpha, dash=p.get("dash"))
    elif t == "polygon":
        pts = [(x * scale, y * scale) for x, y in p["pts"]]
        if p["fill"]:
            _fill_polygon(buf, W, H, pts, hex_to_rgb(p["fill"]), alpha)
        if p["stroke"]:
            _stroke_poly(buf, W, H, pts, hex_to_rgb(p["stroke"]), max(1.0, p["sw"] * scale), alpha, closed=True)
    elif t == "circle":
        cx, cy, r = p["cx"] * scale, p["cy"] * scale, p["r"] * scale
        if p["fill"]:
            col = hex_to_rgb(p["fill"])
            rr = int(math.ceil(r))
            for oy in range(-rr, rr + 1):
                for ox in range(-rr, rr + 1):
                    if ox * ox + oy * oy <= r * r + 0.5:
                        _put(buf, W, H, int(round(cx)) + ox, int(round(cy)) + oy, col, alpha)
        if p["stroke"]:
            col = hex_to_rgb(p["stroke"])
            th = max(1.0, p["sw"] * scale * 0.5 + 0.8)
            steps = max(12, int(2 * math.pi * r))
            pts = [(cx + (r) * math.cos(2 * math.pi * i / steps), cy + (r) * math.sin(2 * math.pi * i / steps)) for i in range(steps + 1)]
            _stroke_poly(buf, W, H, pts, col, th, alpha)
    elif t == "text":
        _draw_text_png(buf, W, H, p["x"], p["y"], p["s"], p["size"], hex_to_rgb(p["color"]),
                       scale, p["anchor"], p["weight"])


# ------------------------------------------------------------------ palettes
# Okabe-Ito colour-blind-safe palette, ordered so adjacent entries differ in
# relative luminance as well (helps greyscale print and direct labels).
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#D55E00", "#56B4E9", "#F0E442", "#000000"]
OKABE_NAMES = ["blue", "orange", "bluish green", "reddish purple", "vermilion", "sky blue", "yellow", "black"]

# A greyscale-ordered palette: luminance is monotonically decreasing.
GREY_ORDERED = ["#000000", "#333333", "#555555", "#777777", "#999999", "#BBBBBB"]

PALETTES = {
    "okabe_ito": OKABE_ITO,
    "grey_ordered": GREY_ORDERED,
    "default": OKABE_ITO,
}


def palette_colors(name):
    return list(PALETTES.get(name or "default", OKABE_ITO))


def save_svg(canvas, path, title="", desc=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canvas.to_svg(title=title, desc=desc), encoding="utf-8")


def save_png(canvas, path, dpi=300):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canvas.to_png(dpi=dpi))
