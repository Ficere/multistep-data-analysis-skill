#!/usr/bin/env python3
"""reportfmt -- deterministic formatting of result values and the claim
registry shared by run_pipeline.py (writes claims) and validate_outputs.py
(re-derives each claimed string from analysis_results.json and requires it in
the report).  Keeping formatting in one module means a number in the report
cannot drift from the number in the results.
"""

from __future__ import annotations

import math

import statslib as st


def fnum(v, digits=4):
    if v is None:
        return "NA"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    try:
        x = float(v)
    except Exception:
        return str(v)
    if x != x or x in (float("inf"), float("-inf")):
        return "NA"
    if x == 0:
        return "0"
    if abs(x) >= 1000:
        return f"{x:,.1f}"
    return f"{x:.{digits}g}"


def p_text(p):
    if p is None:
        return "p = NA"
    try:
        p = float(p)
    except Exception:
        return f"p = {p}"
    if p != p:
        return "p = NA"
    if p < 0.001:
        return "p < 0.001"
    return f"p = {p:.3f}"


def pct(x):
    if x is None:
        return "NA"
    return f"{100.0 * float(x):.1f}%"


def test_summary(t):
    name = st.TEST_LABELS.get(t.get("test"), t.get("test"))
    if t.get("test") in ("welch_t", "student_t"):
        return f"{name}: t({fnum(t.get('df'), 4)}) = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}, difference = {fnum(t.get('diff'))} (95% CI {fnum(t.get('ci95_diff', [None, None])[0])} to {fnum(t.get('ci95_diff', [None, None])[1])}), Cohen's d = {fnum(t.get('cohens_d'))}"
    if t.get("test") == "mann_whitney":
        return f"{name}: U = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}, rank-biserial r = {fnum(t.get('rank_biserial'))}"
    if t.get("test") == "anova":
        return f"{name}: F({t.get('df_between')}, {t.get('df_within')}) = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}, eta-squared = {fnum(t.get('eta_squared'))}"
    if t.get("test") == "kruskal_wallis":
        return f"{name}: H({t.get('df')}) = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}"
    if t.get("test") == "pearson":
        return f"{name}: r = {fnum(t.get('r'))}, {p_text(t.get('p_value'))} (n = {t.get('n')})"
    if t.get("test") == "spearman":
        return f"{name}: rho = {fnum(t.get('rho'))}, {p_text(t.get('p_value'))} (n = {t.get('n')})"
    if t.get("test") == "chi_square":
        return f"{name}: chi2({t.get('df')}) = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}, Cramer's V = {fnum(t.get('cramers_v'))}"
    if t.get("test") == "fisher_exact":
        return f"{name}: {p_text(t.get('p_value'))}"
    return f"{name}: {t}"


def group_row(g):
    return (f"| {g.get('x')} | {g.get('n')} | {fnum(g.get('mean'))} | {fnum(g.get('sd'))} | "
            f"{fnum(g.get('median'))} | {fnum(g.get('q1'))} | {fnum(g.get('q3'))} | {fnum(g.get('min'))} | {fnum(g.get('max'))} |")


def coef_row(c):
    return (f"| {c.get('name')} | {fnum(c.get('estimate'))} | {fnum(c.get('se'))} | {fnum(c.get('t'))} | "
            f"{p_text(c.get('p_value'))} | [{fnum(c.get('ci95_low'))}, {fnum(c.get('ci95_high'))}] |")


def freq_row(c):
    return f"| {c.get('value')} | {c.get('count')} | {pct(c.get('proportion'))} |"


def corr_row(p):
    return f"| {p.get('x')} | {p.get('y')} | {p.get('n')} | {fnum(p.get('r'))} | {p_text(p.get('p_value'))} | {fnum(p.get('rho'))} | {p_text(p.get('rho_p'))} |"


def dataset_row(d):
    return f"| {d.get('id')} | {d.get('table_id')} | {d.get('rows_in')} | {d.get('rows_out')} | {d.get('rows_removed_total')} | {', '.join(d.get('columns') or [])} |"


def clean_step_row(s):
    detail = str(s.get("detail", "")).replace("|", "\\|")
    return f"| {s.get('rule')} | {detail} | {s.get('rows_before')} | {s.get('rows_after')} | {s.get('removed')} |"


def _group_means_text(groups):
    return ", ".join(f"{g['x']}: {fnum(g['mean'])} (n={g['n']})" for g in groups)


def _corr_sentence(p):
    return f"Pearson r = {fnum(p['r'])}, {p_text(p['p_value'])}"


def _r2_text(v):
    return f"R² = {fnum(v)}"


def _chi_text(t):
    return f"chi2({t.get('df')}) = {fnum(t.get('statistic'))}, {p_text(t.get('p_value'))}"


def _freq_top(cats):
    return ", ".join(f"{c['value']}: {c['count']} ({pct(c['proportion'])})" for c in cats[:6])


def _pairwise_sentence(t):
    return f"{t['group1']} vs {t['group2']}: difference = {fnum(t.get('diff'))}, {p_text(t.get('p_value'))}, adjusted {p_text(t.get('p_adj'))}"


def _fisher_text(t):
    return f"Fisher exact test (2×2): {p_text(t.get('p_value'))}"


FORMATTERS = {
    "group_means_text": _group_means_text,
    "corr_sentence": _corr_sentence,
    "r2_text": _r2_text,
    "chi_text": _chi_text,
    "freq_top": _freq_top,
    "pairwise_sentence": _pairwise_sentence,
    "fisher_text": _fisher_text,
    "str": lambda v: str(v),
    "int": lambda v: str(int(v)),
    "num": lambda v: fnum(v),
    "f2": lambda v: f"{float(v):.2f}",
    "p": lambda v: p_text(v),
    "pct": lambda v: pct(v),
    "group_row": group_row,
    "coef_row": coef_row,
    "freq_row": freq_row,
    "corr_row": corr_row,
    "test_summary": test_summary,
    "dataset_row": dataset_row,
    "clean_step_row": clean_step_row,
}


class ClaimBook:
    def __init__(self):
        self.claims = []
        self._n = 0

    def claim(self, text, source, fmt, note=""):
        """Record a claim: `text` must appear in the report and must equal
        FORMATTERS[fmt](lookup(results, source)) when re-derived."""
        self._n += 1
        self.claims.append({"id": f"c{self._n}", "text": text, "source": source, "format": fmt, "note": note})
        return text

    def claim_value(self, value, source, fmt, note=""):
        """Format a value now, register it and return the text for the report."""
        text = FORMATTERS[fmt](value)
        return self.claim(text, source, fmt, note)


def lookup(obj, path):
    """Resolve a dotted path with [i] indexes, e.g. results.q2.result.groups[0]."""
    cur = obj
    for part in path.replace("[", ".[").split("."):
        if part == "":
            continue
        if part.startswith("[") and part.endswith("]"):
            idx = int(part[1:-1])
            cur = cur[idx]
        else:
            cur = cur[part]
    return cur
