#!/usr/bin/env python3
"""probe_env -- report Python/library/font capabilities before running the skill."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import sys
from pathlib import Path

LIBS = ["numpy", "pandas", "scipy", "matplotlib", "PIL", "openpyxl", "yaml"]
BINARIES = ["python3", "pdftotext", "rsvg-convert", "inkscape", "convert", "sqlite3"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    libs = {}
    for name in LIBS:
        try:
            mod = importlib.import_module(name)
            libs[name] = getattr(mod, "__version__", "available")
        except Exception:
            libs[name] = None
    info = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "cwd": os.getcwd(),
        "libs": libs,
        "binaries": {b: shutil.which(b) for b in BINARIES},
        "cjk_font_candidates": [
            p for p in [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/PingFang.ttc",
                "/System/Library/Fonts/STHeiti Light.ttc",
            ] if Path(p).exists()
        ],
        "render_backends": ["builtin-svg", "builtin-png"],
    }
    info["notes"] = [
        "Core scripts use only the Python standard library; SVG is always produced.",
        "PNG previews use the built-in rasteriser (ASCII labels) at the requested DPI; CJK text stays in SVG.",
        "If pandas/scipy/matplotlib exist they may be used for optional cross-checks, never required.",
    ]
    (work / "env.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("RESULT: OK env.json written")


if __name__ == "__main__":
    main()
