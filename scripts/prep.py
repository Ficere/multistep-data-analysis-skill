#!/usr/bin/env python3
"""prep -- transparent, logged data preparation rules (shared by the data skills).

Every rule records rows before/after and the affected row indices so a report
can prove no row disappeared silently.  Rules are plain JSON:

    {
      "missing": [{"column": "sepal_length", "action": "mean|median|constant|drop_rows|flag_only|drop_column",
                    "value": 0, "group_by": "species"}],
      "missing_default": "drop_rows" | "keep",
      "duplicates": [{"action": "drop_exact" | "drop_by_keys", "keys": ["id"], "keep": "first"}],
      "outliers": [{"column": "y", "method": "iqr|zscore", "k": 1.5, "action": "flag|remove|winsorize"}],
      "filters": [{"column": "age", "op": "in|not_in|>=|>|<=|<|==|!=|contains|not_null|is_null", "value": ...}],
      "derive": [{"name": "ratio", "expr": "a / b", "unit": ""}]
    }
"""

from __future__ import annotations

import math
import re

import datalib

NUMERIC_OPS = {">=", ">", "<=", "<", "==", "!="}


def _row_id(row, idx):
    for key in ("id", "ID", "row_id", "sample_id", "_row"):
        if key in row and row[key] is not None:
            return row[key]
    return idx


def _match_op(value, op, target):
    if op == "in":
        return value in target if isinstance(target, list) else str(value) in str(target)
    if op == "not_in":
        return value not in target if isinstance(target, list) else str(value) not in str(target)
    if op == "contains":
        return target is not None and str(target).lower() in str(value).lower()
    if op == "not_null":
        return value is not None
    if op == "is_null":
        return value is None
    try:
        a = float(value) if value is not None else None
        b = float(target) if target is not None else None
    except Exception:
        a, b = str(value), str(target)
    if a is None:
        return False
    if op == "==":
        return a == b
    if op == "!=":
        return a != b
    if op == ">=":
        return a >= b
    if op == ">":
        return a > b
    if op == "<=":
        return a <= b
    if op == "<":
        return a < b
    return False


def _quantile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _num(v):
    return datalib.to_number(v)


def apply_prep(rows, columns, rules=None, label="table"):
    """Return (new_rows, log, summary, column_units)."""
    rules = rules or {}
    rows = [dict(r) for r in rows]
    initial_count = len(rows)
    columns = list(columns)
    log = []

    def entry(rule, detail, before, after, examples=None, extra=None):
        e = {"rule": rule, "detail": detail, "rows_before": before, "rows_after": after,
             "removed": before - after, "examples": examples or []}
        if extra:
            e.update(extra)
        log.append(e)

    # -- derive first (so later rules can use derived columns)
    for d in rules.get("derive") or []:
        name = d.get("name")
        expr = d.get("expr")
        if not name or not expr:
            continue
        before = len(rows)
        env = {"abs": abs, "min": min, "max": max, "round": round, "sum": sum, "pow": pow,
               "log": math.log, "ln": math.log, "log10": math.log10, "sqrt": math.sqrt,
               "exp": math.exp, "floor": math.floor, "ceil": math.ceil,
               "mean": lambda *a: sum(a) / len(a) if a else None}
        failed = 0
        examples = []
        for i, r in enumerate(rows):
            local = {k: (v if v is not None else float("nan")) for k, v in r.items()}
            local = {**env, **local}
            try:
                v = eval(expr, {"__builtins__": {}}, local)  # noqa: S307 - plan-authored arithmetic
                if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                    v = None
            except Exception:
                v = None
                failed += 1
            r[name] = v
            if v is None and len(examples) < 5:
                examples.append({"_row": _row_id(r, i), "expr": expr})
        if name not in columns:
            columns.append(name)
        entry("derive", f"{name} = {expr}", before, before, examples=examples,
              extra={"failed_rows": failed})
        log[-1]["removed"] = 0

    # -- filters
    for f in rules.get("filters") or []:
        col, op, target = f.get("column"), f.get("op", "=="), f.get("value")
        if col not in columns:
            entry("filter", f"SKIPPED missing column {col}", len(rows), len(rows))
            continue
        before_rows = rows
        kept = [r for r in rows if _match_op(r.get(col), op, target)]
        rows = kept
        ex = [{"_row": _row_id(r, i), col: r.get(col)} for i, r in enumerate(before_rows) if not _match_op(r.get(col), op, target)][:5]
        entry("filter", f"{col} {op} {target!r}", len(before_rows), len(rows), ex)

    # -- duplicates
    for d in rules.get("duplicates") or []:
        action = d.get("action", "drop_exact")
        keys = d.get("keys") or columns
        keys = [k for k in keys if k in columns]
        if not keys:
            continue
        keep = d.get("keep", "first")
        before = len(rows)
        out = []
        seen = {}
        dropped = []
        seq = rows if keep == "first" else list(reversed(rows))
        for i, r in enumerate(seq):
            k = tuple(_freeze(r.get(c)) for c in keys)
            if k in seen:
                dropped.append(r)
            else:
                seen[k] = True
                out.append(r)
        if keep == "last":
            out = list(reversed(out))
        dropped_ids = [{"_row": _row_id(r, 0), **{c: r.get(c) for c in keys[:3]}} for r in dropped[:5]]
        rows = out
        entry("duplicates", f"{action} on {keys} keep={keep}", before, len(rows), dropped_ids)

    # -- missing
    default_policy = rules.get("missing_default", "drop_rows")
    per_col = {}
    for spec in rules.get("missing") or []:
        per_col[spec.get("column")] = spec
    col_order = sorted(per_col.keys(), key=lambda c: list(columns).index(c) if c in columns else 999)
    for col in col_order:
        spec = per_col[col]
        action = spec.get("action", "flag_only")
        if col not in columns:
            continue
        before = len(rows)
        miss_idx = [i for i, r in enumerate(rows) if r.get(col) is None]
        if not miss_idx:
            continue
        if action == "drop_rows":
            ex = [{"_row": _row_id(rows[i], i)} for i in miss_idx[:5]]
            rows = [r for i, r in enumerate(rows) if i not in set(miss_idx)]
            entry("missing", f"{col}: drop_rows", before, len(rows), ex)
        elif action == "drop_column":
            columns.remove(col)
            entry("missing", f"{col}: drop_column", before, before, extra={"column_removed": col})
            log[-1]["removed"] = 0
        elif action in ("mean", "median"):
            vals = [_num(r.get(col)) for r in rows if r.get(col) is not None]
            vals = [v for v in vals if v is not None]
            if not vals:
                entry("missing", f"{col}: {action} impossible (no numeric values); left missing", before, before)
                log[-1]["removed"] = 0
                continue
            fill = sum(vals) / len(vals) if action == "mean" else _quantile(vals, 0.5)
            for i in miss_idx:
                rows[i][col] = fill
            entry("missing", f"{col}: fill {action} = {round(fill, 6)}", before, before,
                  examples=[{"_row": _row_id(rows[i], i)} for i in miss_idx[:5]],
                  extra={"filled": len(miss_idx), "fill_value": fill})
            log[-1]["removed"] = 0
        elif action == "group_median":
            gcol = spec.get("group_by")
            groups = {}
            if gcol and gcol in columns:
                for r in rows:
                    if r.get(col) is not None:
                        groups.setdefault(str(r.get(gcol)), []).append(_num(r.get(col)))
            global_vals = [v for vs in groups.values() for v in vs if v is not None]
            global_fill = _quantile([v for v in global_vals if v is not None], 0.5) if global_vals else None
            n_filled = 0
            for i in miss_idx:
                g = str(rows[i].get(gcol)) if gcol else None
                vals = [v for v in groups.get(g, []) if v is not None]
                fill = _quantile(vals, 0.5) if vals else global_fill
                if fill is not None:
                    rows[i][col] = fill
                    n_filled += 1
            entry("missing", f"{col}: fill group_median by {gcol}", before, before,
                  examples=[{"_row": _row_id(rows[i], i)} for i in miss_idx[:5]],
                  extra={"filled": n_filled, "unfilled": len(miss_idx) - n_filled})
            log[-1]["removed"] = 0
        elif action == "constant":
            val = spec.get("value")
            for i in miss_idx:
                rows[i][col] = val
            entry("missing", f"{col}: fill constant = {val!r}", before, before,
                  examples=[{"_row": _row_id(rows[i], i)} for i in miss_idx[:5]],
                  extra={"filled": len(miss_idx), "fill_value": val})
            log[-1]["removed"] = 0
        elif action == "flag_only":
            entry("missing", f"{col}: {len(miss_idx)} missing values flagged, not modified", before, before,
                  examples=[{"_row": _row_id(rows[i], i)} for i in miss_idx[:5]],
                  extra={"flagged": len(miss_idx)})
            log[-1]["removed"] = 0
        else:
            entry("missing", f"{col}: unknown action {action}", before, before)
            log[-1]["removed"] = 0

    # default missing policy for any remaining columns not explicitly handled
    if default_policy == "drop_rows":
        involved = list(columns)
        before = len(rows)
        bad = [i for i, r in enumerate(rows) if any(r.get(c) is None for c in involved)]
        ex = [{"_row": _row_id(rows[i], i), "missing": [c for c in involved if rows[i].get(c) is None][:5]} for i in bad[:5]]
        rows = [r for i, r in enumerate(rows) if i not in set(bad)]
        entry("missing_default", f"drop rows with missing values in used columns {involved[:8]}", before, len(rows), ex)
    elif default_policy == "keep":
        before = len(rows)
        bad = [i for i, r in enumerate(rows) if any(r.get(c) is None for c in columns)]
        entry("missing_default", "keep rows with missing values", before, before,
              examples=[{"_row": _row_id(rows[i], i)} for i in bad[:5]], extra={"flagged": len(bad)})
        log[-1]["removed"] = 0

    # -- outliers
    for spec in rules.get("outliers") or []:
        col = spec.get("column")
        if col not in columns:
            continue
        method = spec.get("method", "iqr")
        action = spec.get("action", "flag")
        k = float(spec.get("k", 1.5 if method == "iqr" else 3.0))
        vals = [_num(r.get(col)) for r in rows if r.get(col) is not None]
        vals = [v for v in vals if v is not None]
        if len(vals) < 4:
            continue
        if method == "iqr":
            q1, q3 = _quantile(vals, 0.25), _quantile(vals, 0.75)
            iqr = q3 - q1
            lo, hi = q1 - k * iqr, q3 + k * iqr
        else:
            m = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) if len(vals) > 1 else 0
            lo, hi = m - k * sd, m + k * sd
        before = len(rows)
        out_idx = [i for i, r in enumerate(rows) if _num(r.get(col)) is not None and (_num(r.get(col)) < lo or _num(r.get(col)) > hi)]
        if not out_idx:
            entry("outliers", f"{col}: no {method} outliers at k={k} (bounds {lo:.4g}..{hi:.4g})", before, before,
                  extra={"flagged": 0, "bounds": [lo, hi]})
            log[-1]["removed"] = 0
            continue
        ex = [{"_row": _row_id(rows[i], i), col: rows[i].get(col)} for i in out_idx[:5]]
        if action == "remove":
            rows = [r for i, r in enumerate(rows) if i not in set(out_idx)]
            entry("outliers", f"{col}: remove {method} outliers k={k}", before, len(rows), ex,
                  extra={"removed_rows": len(out_idx), "bounds": [lo, hi]})
        elif action == "winsorize":
            for i in out_idx:
                v = _num(rows[i].get(col))
                rows[i][col] = lo if v < lo else hi
            entry("outliers", f"{col}: winsorize {method} outliers to [{lo:.4g}, {hi:.4g}]", before, before, ex,
                  extra={"winsorized": len(out_idx), "bounds": [lo, hi]})
            log[-1]["removed"] = 0
        else:
            entry("outliers", f"{col}: flag {method} outliers k={k} (kept in data)", before, before, ex,
                  extra={"flagged": len(out_idx), "bounds": [lo, hi]})
            log[-1]["removed"] = 0

    summary = {
        "label": label,
        "rows_in": initial_count,
        "rows_out": len(rows),
        "rows_removed_total": initial_count - len(rows),
        "columns_out": columns,
        "log_entries": len(log),
        "steps": log,
    }
    return rows, log, summary, columns


def _freeze(v):
    if isinstance(v, float) and v != v:
        return "NaN"
    return jsonable(v)


def jsonable(v):
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)


def clean_log_markdown(summary, title="Cleaning log"):
    lines = [f"# {title}", ""]
    lines.append(f"Rows in: {summary.get('rows_in')} -> rows out: {summary.get('rows_out')}; steps: {summary.get('log_entries')}")
    lines.append("")
    lines.append("| # | rule | detail | before | after | removed |")
    lines.append("|---:|---|---|---:|---:|---:|")
    for i, e in enumerate(summary.get("steps", []), 1):
        detail = str(e.get("detail", "")).replace("|", "\\|")
        lines.append(f"| {i} | {e.get('rule')} | {detail} | {e.get('rows_before')} | {e.get('rows_after')} | {e.get('removed')} |")
    lines.append("")
    return "\n".join(lines)
