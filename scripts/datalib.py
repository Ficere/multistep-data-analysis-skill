#!/usr/bin/env python3
"""datalib -- dependency-free table ingestion, profiling and serialisation.

Part of the research-data-visualization skill.  Only Python 3 stdlib is used.
Tables are plain dicts:

    {"id": "concrete.csv", "source": "/input/concrete.csv", "name": "concrete",
     "columns": ["cement", ...], "rows": [{"cement": 540.0, ...}, ...],
     "meta": {"format": "csv", "encoding": "utf-8", ...}}

Missing values are represented as ``None`` (JSON ``null``) and additionally
counted per column so nothing is silently dropped.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nil", "-", "--", "?", "#n/a", "missing"}
INT_RE = re.compile(r"^[+-]?\d+$")
FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$")
DATA_SUFFIXES = {".csv", ".tsv", ".txt", ".tab", ".json", ".jsonl", ".ndjson", ".sqlite", ".sqlite3", ".db", ".xlsx"}


# --------------------------------------------------------------------------- io
def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path, obj, indent=2):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, sort_keys=False)
        fh.write("\n")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def read_text(path) -> tuple[str, str]:
    """Decode a text file trying utf-8-sig, utf-8, gb18030, latin-1."""
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8-replace"


# ------------------------------------------------------------------- value typing
def is_missing_token(v) -> bool:
    return isinstance(v, str) and v.strip().lower() in MISSING_TOKENS


def parse_value(v, keep_missing_tokens=False):
    """Return (value, was_missing).  Numeric strings become int/float."""
    if v is None:
        return None, True
    if isinstance(v, bool):
        return v, False
    if isinstance(v, (int, float)):
        if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
            return None, True
        return v, False
    if isinstance(v, str):
        s = v.strip()
        if s.lower() in MISSING_TOKENS:
            return None, True
        if INT_RE.match(s) and not (len(s) > 1 and s[0] == "0" and s[1].isdigit()):
            try:
                return int(s), False
            except Exception:
                return s, False
        if FLOAT_RE.match(s):
            try:
                return float(s), False
            except Exception:
                return s, False
        return s, False
    return v, False


def to_number(v):
    """Best-effort numeric coercion used by statistics/plots."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        if s == "" or s.lower() in MISSING_TOKENS:
            return None
        if FLOAT_RE.match(s):
            try:
                return float(s)
            except Exception:
                return None
    return None


def infer_type(values) -> str:
    """Classify a column as 'continuous', 'categorical', 'datetime', 'text', 'boolean'."""
    non_null = [v for v in values if v is not None]
    n = len(non_null)
    if n == 0:
        return "empty"
    if all(isinstance(v, bool) for v in non_null):
        return "boolean"
    nums = [to_number(v) for v in non_null]
    if all(x is not None for x in nums):
        return "continuous"
    strs = [str(v) for v in non_null]
    if all(DATE_RE.match(s) for s in strs):
        return "datetime"
    uniq = len(set(strs))
    if uniq <= max(20, int(0.5 * n)):
        return "categorical"
    return "text"


# --------------------------------------------------------------------- table load
def _normalise_row(row, columns, stats):
    out = {}
    for col in columns:
        key = col if col in row else _match_key(row, col)
        if key is None:
            out[col] = None
            stats["missing_cells"] = stats.get("missing_cells", 0) + 1
            continue
        val, miss = parse_value(row[key])
        out[col] = val
        if miss:
            stats["missing_cells"] = stats.get("missing_cells", 0) + 1
    return out


def _match_key(row, col):
    """Case/whitespace-insensitive column lookup for messy headers."""
    target = re.sub(r"\s+", " ", str(col).strip()).lower()
    for k in row.keys():
        if re.sub(r"\s+", " ", str(k).strip()).lower() == target:
            return k
    return None


def load_csv_file(path):
    text, enc = read_text(path)
    sample = text[:4096]
    suffix = Path(path).suffix.lower()
    if suffix == ".tsv":
        delim = "\t"
    else:
        try:
            delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except Exception:
            delim = ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows_raw = [r for r in reader if any(c.strip() for c in r)]
    if not rows_raw:
        return None
    header = [str(h).strip() or f"col_{i+1}" for i, h in enumerate(rows_raw[0])]
    # de-duplicate header names
    seen = {}
    cols = []
    for h in header:
        if h in seen:
            seen[h] += 1
            cols.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            cols.append(h)
    stats = {"missing_cells": 0}
    records = []
    ragged = 0
    for r in rows_raw[1:]:
        if len(r) != len(cols):
            ragged += 1
            r = (r + [""] * len(cols))[: len(cols)]
        records.append(_normalise_row(dict(zip(cols, r)), cols, stats))
    table = {
        "id": Path(path).name,
        "source": str(path),
        "name": Path(path).stem,
        "columns": cols,
        "rows": records,
        "meta": {"format": "csv", "encoding": enc, "delimiter": delim, "ragged_rows": ragged,
                 "raw_missing_tokens": stats["missing_cells"]},
    }
    return table


def _tables_from_json_obj(obj, base_name, out, depth=0, path=""):
    """Extract list-of-dicts leaves from arbitrary JSON as tables."""
    if depth > 4:
        return
    if isinstance(obj, list):
        dicts = [x for x in obj if isinstance(x, dict)]
        if obj and len(dicts) == len(obj):
            cols = []
            for d in dicts:
                for k in d.keys():
                    if k not in cols:
                        cols.append(k)
            stats = {"missing_cells": 0}
            rows = [_normalise_row(d, cols, stats) for d in dicts]
            name = path or base_name
            out.append({
                "id": f"{base_name}:{name}" if path else base_name,
                "source": base_name,
                "name": name,
                "columns": cols,
                "rows": rows,
                "meta": {"format": "json", "json_path": path, "raw_missing_tokens": stats["missing_cells"]},
            })
            return
        for i, item in enumerate(obj):
            _tables_from_json_obj(item, base_name, out, depth + 1, path or f"item{i}")
        return
    if isinstance(obj, dict):
        # a dict of equal-length columns is also a table
        if obj and all(isinstance(v, list) for v in obj.values()) and len({len(v) for v in obj.values()}) == 1:
            cols = list(obj.keys())
            n = len(next(iter(obj.values())))
            stats = {"missing_cells": 0}
            rows = [_normalise_row({c: obj[c][i] for c in cols}, cols, stats) for i in range(n)]
            name = path or base_name
            out.append({
                "id": f"{base_name}:{name}" if path else base_name,
                "source": base_name, "name": name, "columns": cols, "rows": rows,
                "meta": {"format": "json", "json_path": path, "raw_missing_tokens": stats["missing_cells"]},
            })
            return
        for k, v in obj.items():
            _tables_from_json_obj(v, base_name, out, depth + 1, f"{path}.{k}" if path else str(k))


def load_json_file(path):
    text, enc = read_text(path)
    p = Path(path)
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        records = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except Exception:
                continue
        tables = []
        _tables_from_json_obj(records, p.name, tables)
        return tables
    try:
        obj = json.loads(text)
    except Exception as exc:
        return [{"id": p.name, "source": str(path), "name": p.stem, "columns": [], "rows": [],
                 "meta": {"format": "json", "error": f"JSON parse error: {exc}"}}]
    tables = []
    _tables_from_json_obj(obj, p.name, tables)
    return tables


def load_sqlite_file(path, max_rows=None):
    tables = []
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
    except Exception as exc:
        return [{"id": Path(path).name, "source": str(path), "name": Path(path).stem, "columns": [], "rows": [],
                 "meta": {"format": "sqlite", "error": str(exc)}}]
    try:
        cur = con.cursor()
        cur.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('table','view') ORDER BY name")
        objs = cur.fetchall()
        for obj in objs:
            name = obj["name"]
            if name.startswith("sqlite_"):
                continue
            try:
                cur.execute(f'SELECT * FROM "{name}"')
                cols = [d[0] for d in cur.description]
                raw = cur.fetchall()
                stats = {"missing_cells": 0}
                rows = []
                for r in raw[:max_rows] if max_rows else raw:
                    rows.append(_normalise_row({c: r[i] for i, c in enumerate(cols)}, cols, stats))
                tables.append({
                    "id": f"{Path(path).name}:{name}",
                    "source": str(path), "name": name, "columns": cols, "rows": rows,
                    "meta": {"format": "sqlite", "table": name, "sql": obj["sql"],
                             "row_count_full": len(raw), "raw_missing_tokens": stats["missing_cells"]},
                })
            except Exception as exc:
                tables.append({"id": f"{Path(path).name}:{name}", "source": str(path), "name": name,
                               "columns": [], "rows": [], "meta": {"format": "sqlite", "error": str(exc)}})
    finally:
        con.close()
    return tables


def load_xlsx_file(path):
    """Optional: only works when openpyxl is installed; otherwise reported as unsupported."""
    try:
        from openpyxl import load_workbook  # type: ignore
    except Exception:
        return [{"id": Path(path).name, "source": str(path), "name": Path(path).stem, "columns": [], "rows": [],
                 "meta": {"format": "xlsx", "error": "openpyxl not installed; convert to CSV/TSV/SQLite first"}}]
    tables = []
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            data = list(ws.iter_rows(values_only=True))
            if not data:
                continue
            cols = [str(c) if c is not None else f"col_{i+1}" for i, c in enumerate(data[0])]
            stats = {"missing_cells": 0}
            rows = [_normalise_row(dict(zip(cols, r)), cols, stats) for r in data[1:] if r is not None]
            tables.append({"id": f"{Path(path).name}:{ws.title}", "source": str(path), "name": ws.title,
                           "columns": cols, "rows": rows, "meta": {"format": "xlsx", "sheet": ws.title}})
    except Exception as exc:
        tables.append({"id": Path(path).name, "source": str(path), "name": Path(path).stem, "columns": [], "rows": [],
                       "meta": {"format": "xlsx", "error": str(exc)}})
    return tables


def load_file(path):
    suffix = Path(path).suffix.lower()
    if suffix in (".csv", ".tsv", ".tab", ".txt"):
        t = load_csv_file(path)
        return [t] if t else []
    if suffix in (".json", ".jsonl", ".ndjson"):
        return load_json_file(path)
    if suffix in (".sqlite", ".sqlite3", ".db"):
        return load_sqlite_file(path)
    if suffix == ".xlsx":
        return load_xlsx_file(path)
    return []


def discover_data_files(input_dir):
    """Return sorted list of data files under input_dir (non-recursive + one level)."""
    out = []
    root = Path(input_dir)
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in DATA_SUFFIXES and not p.name.startswith("."):
            if p.name in ("case.json",):
                continue
            out.append(p)
    return out


def write_csv(path, columns, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in columns])


def write_table_csv(table, path):
    write_csv(path, table["columns"], table["rows"])


# ---------------------------------------------------------------------- profiling
def quantile(sorted_vals, q):
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = (n - 1) * q
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac)


def column_profile(values, name):
    n = len(values)
    non_null = [v for v in values if v is not None]
    missing = n - len(non_null)
    typ = infer_type(values)
    prof = {"name": name, "type": typ, "n": n, "n_missing": missing,
            "missing_rate": round(missing / n, 4) if n else None,
            "n_unique": len({str(v) for v in non_null})}
    if typ == "continuous":
        nums = sorted(float(to_number(v)) for v in non_null if to_number(v) is not None)
        if nums:
            mean = sum(nums) / len(nums)
            var = sum((x - mean) ** 2 for x in nums) / max(1, len(nums) - 1)
            prof.update({
                "min": nums[0], "max": nums[-1], "mean": round(mean, 6),
                "sd": round(var ** 0.5, 6), "median": round(quantile(nums, 0.5), 6),
                "q1": round(quantile(nums, 0.25), 6), "q3": round(quantile(nums, 0.75), 6),
                "n_zero": sum(1 for x in nums if x == 0),
            })
    else:
        counts = {}
        for v in non_null:
            key = str(v)
            counts[key] = counts.get(key, 0) + 1
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        prof["top_values"] = [{"value": k, "count": c} for k, c in top]
        if typ in ("categorical", "boolean"):
            prof["categories"] = [k for k, _ in sorted(counts.items())]
    return prof


def profile_table(table, max_rows_for_dup=5000):
    rows = table["rows"]
    cols = table["columns"]
    n = len(rows)
    profiles = [column_profile([r.get(c) for r in rows], c) for c in cols]
    exact_dups = 0
    if 0 < n <= max_rows_for_dup:
        seen = set()
        for r in rows:
            key = tuple({"True": "1", "False": "0"}.get(str(r.get(c)), json.dumps(r.get(c), ensure_ascii=False, sort_keys=True)) for c in cols)
            if key in seen:
                exact_dups += 1
            else:
                seen.add(key)
    return {
        "id": table["id"], "name": table["name"], "source": table["source"],
        "n_rows": n, "n_columns": len(cols), "columns": profiles,
        "exact_duplicate_rows": exact_dups if n <= max_rows_for_dup else None,
        "complete_rows": sum(1 for r in rows if all(r.get(c) is not None for c in cols)),
        "meta": table.get("meta", {}),
        "sample_rows": rows[:3],
    }


def suggest_chart(profiles):
    """Heuristic chart suggestions from column types (used in data_profile.md)."""
    numeric = [p["name"] for p in profiles["columns"] if p["type"] == "continuous"]
    cat = [p["name"] for p in profiles["columns"] if p["type"] in ("categorical", "boolean")]
    dt = [p["name"] for p in profiles["columns"] if p["type"] == "datetime"]
    out = []
    if cat and numeric:
        out.append({"chart": "bar", "why": f"compare {numeric[0]} across categories of {cat[0]} (mean/median + SD/CI error bars; show n per group)",
                    "forbid": "pie chart for comparing numeric magnitudes; truncated y-axis without note"})
        if len(cat) >= 2:
            out.append({"chart": "grouped_bar", "why": f"compare {numeric[0]} across {cat[0]} and {cat[1]}"})
        out.append({"chart": "box", "why": f"show the full distribution of {numeric[0]} per {cat[0]} group (median/IQR/outliers)"})
    if len(numeric) >= 2:
        out.append({"chart": "scatter", "why": f"relationship between {numeric[0]} and {numeric[1]}: scatter + optional linear fit + r/R^2; never a bar chart of means"})
        if len(numeric) >= 3:
            out.append({"chart": "heatmap", "why": "correlation matrix of numeric columns (show r values; diverging palette centered at 0)"})
    if dt and numeric:
        out.append({"chart": "line", "why": f"trend of {numeric[0]} over {dt[0]} (ordered x, markers, optional error bars)"})
    if numeric:
        out.append({"chart": "histogram", "why": f"distribution of {numeric[0]} (bins with counts; state bin width)"})
    if not out:
        out.append({"chart": "bar", "why": "counts of categorical columns; do not use pie for unordered category comparison"})
    return out


def parse_embedded_tables(case_obj, input_dir):
    """Also expose list-of-dicts arrays embedded in case.json as tables."""
    tables = []
    _tables_from_json_obj(case_obj, "case.json", tables)
    # drop scalar-heavy pseudo tables with <2 columns
    return [t for t in tables if len(t.get("columns", [])) >= 1 and t.get("rows")]


def table_index(tables):
    idx = {}
    for t in tables:
        idx[t["id"]] = t
        idx.setdefault(t["name"], t)
    return idx


def resolve_table(tables, ref):
    """Find table by id, name or source basename (exact or case-insensitive)."""
    if ref is None:
        return None
    ref_s = str(ref)
    idx = table_index(tables)
    if ref_s in idx:
        return idx[ref_s]
    low = ref_s.lower()
    for t in tables:
        for cand in (t["id"], t["name"], Path(t["source"]).name, Path(t["source"]).stem):
            if str(cand).lower() == low:
                return t
    for t in tables:
        if low in t["id"].lower():
            return t
    return None


def flatten_json(obj, prefix=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(flatten_json(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            for i, item in enumerate(obj):
                if i < 200:
                    out.extend(flatten_json(item, f"{prefix}[{i}]"))
            if len(obj) > 200:
                out.append((prefix, f"<{len(obj)} items; truncated>"))
        else:
            out.append((prefix, obj if len(str(obj)) < 400 else f"<{len(obj)} items>"))
    else:
        out.append((prefix, obj))
    return out


def output_contract_of(case_obj):
    """Find the output_contract mapping in case.json (dict field->filename or list)."""
    if not isinstance(case_obj, dict):
        return {}
    for key in ("output_contract", "outputContract", "outputs_contract", "outputs"):
        val = case_obj.get(key)
        if isinstance(val, dict):
            return val
        if isinstance(val, list):
            out = {}
            for item in val:
                if isinstance(item, dict):
                    name = item.get("field") or item.get("key") or item.get("name")
                    fn = item.get("filename") or item.get("path") or item.get("file") or item.get("value")
                    if name:
                        out[str(name)] = fn
                elif isinstance(item, str):
                    out[item] = None
            return out
    # nested
    for key in ("contract", "output", "requirements"):
        val = case_obj.get(key)
        if isinstance(val, dict):
            sub = output_contract_of(val)
            if sub:
                return sub
    return {}


if __name__ == "__main__":
    # tiny CLI: profile a file
    for p in sys.argv[1:]:
        for t in load_file(p):
            prof = profile_table(t)
            print(json.dumps(prof, ensure_ascii=False, indent=2)[:4000])
