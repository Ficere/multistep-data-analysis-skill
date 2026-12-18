#!/usr/bin/env python3
"""caseio -- shared input discovery / result-contract mapping for data skills."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import datalib


def find_case_id(case_obj, input_dir):
    if isinstance(case_obj, dict):
        for key in ("case_id", "caseId", "id", "case"):
            v = case_obj.get(key)
            if isinstance(v, (str, int)) and str(v).strip():
                return str(v).strip()
            if isinstance(v, dict):
                for k2 in ("case_id", "id", "name"):
                    if v.get(k2) is not None:
                        return str(v[k2])
    return Path(input_dir).name or "unknown"


def discover(input_dir, work_dir):
    input_dir = Path(input_dir)
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    case_path = input_dir / "case.json"
    case_obj = {}
    case_error = None
    if case_path.exists():
        try:
            case_obj = json.loads(case_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            case_error = str(exc)
            try:
                txt, _ = datalib.read_text(case_path)
                case_obj = json.loads(txt)
            except Exception:
                case_obj = {}
    else:
        case_error = "case.json not found under /input"
    task_path = input_dir / "task.md"
    task_text = ""
    if task_path.exists():
        task_text, _ = datalib.read_text(task_path)

    tables = []
    files = []
    for p in datalib.discover_data_files(input_dir):
        files.append({"name": p.name, "path": str(p), "bytes": p.stat().st_size, "sha256": datalib.sha256_file(p)})
        try:
            tables.extend(datalib.load_file(p))
        except Exception as exc:
            tables.append({"id": p.name, "source": str(p), "name": p.stem, "columns": [], "rows": [],
                           "meta": {"error": str(exc)}})
    # data embedded in case.json (list-of-dicts leaves)
    try:
        embedded = datalib.parse_embedded_tables(case_obj, input_dir)
        for t in embedded:
            t["source"] = str(case_path)
            t["meta"]["embedded"] = True
        tables.extend(embedded)
    except Exception:
        pass

    # keep non-empty tables only, de-duplicate by id
    seen = set()
    clean = []
    for t in tables:
        if not t.get("columns") or not t.get("rows"):
            continue
        tid = t["id"]
        if tid in seen:
            continue
        seen.add(tid)
        clean.append(t)
    tables = clean

    datalib.write_json(work / "tables.json", tables)
    contract = datalib.output_contract_of(case_obj)
    case_id = find_case_id(case_obj, input_dir)
    summary = {
        "case_id": case_id,
        "input_dir": str(input_dir),
        "task_md_present": task_path.exists(),
        "task_md_sha256": datalib.sha256_file(task_path) if task_path.exists() else "",
        "case_json_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
        "case_error": case_error,
        "data_files": files,
        "tables": [{"id": t["id"], "name": t["name"], "source": t["source"],
                    "n_rows": len(t["rows"]), "n_columns": len(t["columns"]),
                    "columns": t["columns"], "meta": t.get("meta", {})} for t in tables],
        "output_contract": contract,
        "input_files": sorted(p.name for p in input_dir.rglob("*") if p.is_file()),
    }
    datalib.write_json(work / "discovery.json", summary)

    # human/agent readable facts
    lines = []
    lines.append(f"# Case discovery\n")
    lines.append(f"- case_id: `{case_id}`")
    lines.append(f"- task.md: {'present' if task_path.exists() else 'MISSING'} ({len(task_text)} chars)")
    lines.append(f"- case.json keys: {', '.join(summary['case_json_keys']) or '(none)'}")
    if case_error:
        lines.append(f"- case.json error: {case_error}")
    lines.append("\n## Output contract (field -> expected filename)\n")
    if contract:
        for k, v in contract.items():
            lines.append(f"- `{k}` -> `{v}`")
    else:
        lines.append("- (no output_contract found; use result.json artifacts map and copy standard deliverables)")
    lines.append("\n## Data tables\n")
    for t in summary["tables"]:
        lines.append(f"- `{t['id']}` ({t['n_rows']} rows x {t['n_columns']} cols) from {t['source']}")
        lines.append(f"  - columns: {', '.join(t['columns'])}")
        if t.get("meta", {}).get("error"):
            lines.append(f"  - ERROR: {t['meta']['error']}")
    lines.append("\n## Input files\n")
    for f in summary["input_files"]:
        lines.append(f"- {f}")
    lines.append("\n## case.json facts (flattened, truncated to 200 items per list)\n")
    if isinstance(case_obj, dict):
        for path, val in datalib.flatten_json(case_obj):
            if path in ("output_contract",):
                continue
            s = json.dumps(val, ensure_ascii=False)
            if len(s) > 600:
                s = s[:600] + "..."
            lines.append(f"- `{path}` = {s}")
    (work / "case_facts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    shutil.copyfile(case_path, work / "case.json") if case_path.exists() else None
    return summary


# ------------------------------------------------------------ contract mapping
def _norm_name(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


CANONICAL_PATTERNS = [
    ("figure_svg", [r"figure.*svg", r"svg", r"vector", r"chart.*svg", r"plot.*svg"]),
    ("figure_png", [r"figure.*png", r"png", r"image", r"bitmap", r"chart.*png", r"plot.*png", r"preview"]),
    ("figure", [r"figure", r"chart", r"plot", r"graph", r"visual", r"diagram"]),
    ("caption", [r"caption", r"legend", r"图注", r"tittle", r"title"]),
    ("report", [r"report", r"analysis", r"summary", r"readme", r"说明", r"memo"]),
    ("stats", [r"stat", r"metric", r"result.*table", r"summary.*table"]),
    ("clean_data", [r"clean", r"processed", r"tidy", r"cleaned"]),
    ("data", [r"data", r"table", r"csv", r"dataset"]),
    ("code", [r"code", r"script", r"notebook", r"source"]),
    ("audit", [r"audit", r"check", r"quality", r"valid", r"verification", r"自检", r"质量"]),
    ("plan", [r"plan", r"spec", r"protocol"]),
    ("result", [r"result"]),
]


def _match_key(key):
    k = _norm_name(key)
    for canonical, pats in CANONICAL_PATTERNS:
        for p in pats:
            if re.search(p, k):
                return canonical
    return None


def resolve_contract(contract, canonical, overrides=None):
    """Map every output_contract field to a produced artifact path.

    canonical: dict like {"figure": "figure.svg", "caption": "figure_caption.md", ...}
    overrides: optional {field: relative path} supplied by the agent.
    Returns {"mapping": {field: path_or_null}, "missing": [...], "based_on": {...}}
    """
    overrides = overrides or {}
    mapping = {}
    missing = []
    based_on = {}
    for field, expected in (contract or {}).items():
        if field in overrides and overrides[field]:
            mapping[field] = overrides[field]
            based_on[field] = "agent_override"
            continue
        cand = None
        # 1) expected filename hint (string or dict with filename/path)
        hint = expected
        if isinstance(expected, dict):
            hint = expected.get("filename") or expected.get("path") or expected.get("file") or expected.get("name")
        if isinstance(hint, str) and hint:
            hbase = Path(hint).name.lower()
            for cname, cpath in canonical.items():
                if cpath and Path(cpath).name.lower() == hbase:
                    cand = cpath
                    based_on[field] = "filename_hint"
                    break
            if cand is None:
                # match by hint token, but only to a canonical slot that fits the field
                field_key = _match_key(field)
                for cname, cpath in canonical.items():
                    if cpath and cname in hint.lower() and (cname == field_key or cname in _norm_name(field)):
                        cand = cpath
                        based_on[field] = "hint_token"
                        break
        # 2) key heuristics
        if cand is None:
            canon_key = _match_key(field)
            if canon_key and canonical.get(canon_key):
                cand = canonical[canon_key]
                based_on[field] = f"key~{canon_key}"
            else:
                for cname, cpath in canonical.items():
                    if cpath and _norm_name(cname) in _norm_name(field):
                        cand = cpath
                        based_on[field] = "canonical_name"
                        break
        if cand is None:
            missing.append(field)
            mapping[field] = None
            based_on[field] = "unmatched"
        else:
            mapping[field] = cand
    return {"mapping": mapping, "missing": missing, "based_on": based_on}
