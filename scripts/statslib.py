#!/usr/bin/env python3
"""statslib -- dependency-free descriptive/inferential statistics.

Implements the subset used by the research-data-visualization skill:
descriptive summaries, Welch/Student t, one-way ANOVA, Kruskal-Wallis,
Mann-Whitney U, chi-square, Pearson/Spearman correlation, OLS regression,
multiple-comparison corrections and effect sizes.  p-values come from the
regularised incomplete beta / incomplete gamma functions implemented here
(Numerical Recipes-style continued fractions), so no SciPy is required.
All functions are deterministic and operate on plain Python numbers.
"""

from __future__ import annotations

import math

# --------------------------------------------------------------- special funcs
def _betacf(a, b, x, max_iter=300, eps=3e-14):
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-300:
        d = 1e-300
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a, b, x):
    """Regularised incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if a <= 0 or b <= 0:
        return float("nan")
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gammainc_series(a, x, eps=3e-14, max_iter=500):
    ap = a
    summ = 1.0 / a
    delta = summ
    for _ in range(max_iter):
        ap += 1.0
        delta *= x / ap
        summ += delta
        if abs(delta) < abs(summ) * eps:
            break
    return summ * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gammainc_cf(a, x, eps=3e-14, max_iter=500):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a, x):
    """Regularised upper incomplete gamma Q(a, x)."""
    if x < 0 or a <= 0:
        return float("nan")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gammainc_series(a, x)
    return _gammainc_cf(a, x)


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_sf_two(z):
    return 2.0 * (1.0 - norm_cdf(abs(z)))


def norm_ppf(p):
    """Inverse standard normal CDF (bisection; deterministic)."""
    if p <= 0:
        return float("-inf")
    if p >= 1:
        return float("inf")
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def t_cdf(t, df):
    if df <= 0:
        return float("nan")
    x = df / (df + t * t)
    ib = betainc(df / 2.0, 0.5, x)
    if t >= 0:
        return 1.0 - 0.5 * ib
    return 0.5 * ib


def t_sf_two(t, df):
    if df <= 0:
        return float("nan")
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def t_ppf(p, df):
    if p <= 0 or p >= 1:
        return float("nan")
    lo, hi = -200.0, 200.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def f_sf(f, d1, d2):
    if f <= 0:
        return 1.0
    if d1 <= 0 or d2 <= 0:
        return float("nan")
    return betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * f))


def chi2_sf(x, df):
    if x <= 0:
        return 1.0
    return gammaincc(df / 2.0, x / 2.0)


# ------------------------------------------------------------------ descriptives
def mean(vals):
    return sum(vals) / len(vals) if vals else None


def variance(vals):
    n = len(vals)
    if n < 2:
        return None
    m = mean(vals)
    return sum((x - m) ** 2 for x in vals) / (n - 1)


def sd(vals):
    v = variance(vals)
    return math.sqrt(v) if v is not None else None


def quantile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    if n == 1:
        return float(s[0])
    pos = (n - 1) * q
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return float(s[lo] * (1 - frac) + s[hi] * frac)


def median(vals):
    return quantile(vals, 0.5)


def skewness(vals):
    n = len(vals)
    if n < 3:
        return None
    m = mean(vals)
    s = sd(vals)
    if not s:
        return 0.0
    return sum((x - m) ** 3 for x in vals) / n / (s ** 3)


def kurtosis_excess(vals):
    n = len(vals)
    if n < 4:
        return None
    m = mean(vals)
    s = sd(vals)
    if not s:
        return 0.0
    return sum((x - m) ** 4 for x in vals) / n / (s ** 4) - 3.0


def ci95_mean(vals):
    n = len(vals)
    if n < 2:
        return (None, None)
    m = mean(vals)
    se = sd(vals) / math.sqrt(n)
    tcrit = t_ppf(0.975, n - 1)
    return (m - tcrit * se, m + tcrit * se)


def summarize(vals):
    vals = [float(v) for v in vals if v is not None]
    n = len(vals)
    if n == 0:
        return {"n": 0}
    s = sd(vals)
    m = mean(vals)
    lo, hi = ci95_mean(vals)
    out = {
        "n": n, "mean": m, "sd": s, "sem": (s / math.sqrt(n)) if s is not None else None,
        "median": median(vals), "q1": quantile(vals, 0.25), "q3": quantile(vals, 0.75),
        "min": min(vals), "max": max(vals),
        "ci95_low": lo, "ci95_high": hi,
        "skewness": skewness(vals), "kurtosis_excess": kurtosis_excess(vals),
    }
    return out


# ----------------------------------------------------------------------- tests
def welch_ttest(a, b):
    a = [float(x) for x in a if x is not None]
    b = [float(x) for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"test": "welch_t", "valid": False, "reason": "need n>=2 in each group"}
    m1, m2 = mean(a), mean(b)
    v1, v2 = variance(a), variance(b)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return {"test": "welch_t", "valid": False, "reason": "zero variance in both groups", "n1": n1, "n2": n2}
    t = (m1 - m2) / se
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    p = t_sf_two(t, df)
    d = (m1 - m2) / math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)) if (v1 or v2) else 0.0
    diff = m1 - m2
    se_diff = se
    tcrit = t_ppf(0.975, df)
    return {"test": "welch_t", "valid": True, "statistic": t, "df": df, "p_value": p,
            "mean1": m1, "mean2": m2, "diff": diff, "se_diff": se_diff,
            "ci95_diff": [diff - tcrit * se_diff, diff + tcrit * se_diff],
            "cohens_d": d, "n1": n1, "n2": n2}


def student_ttest(a, b):
    a = [float(x) for x in a if x is not None]
    b = [float(x) for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"test": "student_t", "valid": False, "reason": "need n>=2 in each group"}
    m1, m2 = mean(a), mean(b)
    v1, v2 = variance(a), variance(b)
    sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
    se = math.sqrt(sp2 * (1 / n1 + 1 / n2))
    if se == 0:
        return {"test": "student_t", "valid": False, "reason": "zero variance", "n1": n1, "n2": n2}
    t = (m1 - m2) / se
    df = n1 + n2 - 2
    p = t_sf_two(t, df)
    d = (m1 - m2) / math.sqrt(sp2) if sp2 else 0.0
    tcrit = t_ppf(0.975, df)
    return {"test": "student_t", "valid": True, "statistic": t, "df": df, "p_value": p,
            "mean1": m1, "mean2": m2, "diff": m1 - m2, "se_diff": se,
            "ci95_diff": [m1 - m2 - tcrit * se, m1 - m2 + tcrit * se],
            "cohens_d": d, "n1": n1, "n2": n2}


def anova_oneway(groups):
    """groups: list of lists.  Returns one-way ANOVA result."""
    groups = [[float(x) for x in g if x is not None] for g in groups]
    groups = [g for g in groups if g]
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n - k < 1:
        return {"test": "anova", "valid": False, "reason": "need >=2 groups and residual df"}
    grand = mean([x for g in groups for x in g])
    ssb = sum(len(g) * (mean(g) - grand) ** 2 for g in groups)
    ssw = sum(sum((x - mean(g)) ** 2 for x in g) for g in groups)
    dfb, dfw = k - 1, n - k
    if ssw == 0:
        return {"test": "anova", "valid": False, "reason": "zero within-group variance"}
    msb, msw = ssb / dfb, ssw / dfw
    f = msb / msw
    p = f_sf(f, dfb, dfw)
    eta2 = ssb / (ssb + ssw) if (ssb + ssw) else 0.0
    return {"test": "anova", "valid": True, "statistic": f, "df_between": dfb, "df_within": dfw,
            "p_value": p, "ss_between": ssb, "ss_within": ssw, "eta_squared": eta2,
            "group_means": [mean(g) for g in groups], "group_ns": [len(g) for g in groups]}


def _rank_avg(values):
    """Average ranks (1-based), ties share the mean rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def kruskal_wallis(groups):
    groups = [[float(x) for x in g if x is not None] for g in groups]
    groups = [g for g in groups if g]
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n < 3:
        return {"test": "kruskal_wallis", "valid": False, "reason": "need >=2 groups and n>=3"}
    allv = [x for g in groups for x in g]
    if len(set(allv)) == 1:
        return {"test": "kruskal_wallis", "valid": False, "reason": "all values identical"}
    ranks = _rank_avg(allv)
    pos = 0
    sums = []
    for g in groups:
        sums.append(sum(ranks[pos:pos + len(g)]))
        pos += len(g)
    h = 12.0 / (n * (n + 1)) * sum(s * s / len(g) for s, g in zip(sums, groups)) - 3 * (n + 1)
    # tie correction
    counts = {}
    for v in allv:
        counts[v] = counts.get(v, 0) + 1
    tie = sum(c ** 3 - c for c in counts.values())
    if n > 1 and (n ** 3 - n) - tie > 0:
        h /= (1 - tie / (n ** 3 - n))
    df = k - 1
    p = chi2_sf(h, df)
    eps2 = (h - k + 1) / (n - k) if n > k else None
    return {"test": "kruskal_wallis", "valid": True, "statistic": h, "df": df, "p_value": p,
            "epsilon_squared": eps2, "group_ns": [len(g) for g in groups]}


def mann_whitney(a, b):
    a = [float(x) for x in a if x is not None]
    b = [float(x) for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 1 or n2 < 1:
        return {"test": "mann_whitney", "valid": False, "reason": "empty group"}
    allv = a + b
    ranks = _rank_avg(allv)
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    u = min(u1, u2)
    n = n1 + n2
    mu = n1 * n2 / 2.0
    counts = {}
    for v in allv:
        counts[v] = counts.get(v, 0) + 1
    tie = sum(c ** 3 - c for c in counts.values())
    var = n1 * n2 / 12.0 * ((n + 1) - (tie / (n * (n - 1)) if n > 1 else 0))
    if var <= 0:
        return {"test": "mann_whitney", "valid": False, "reason": "zero variance"}
    z = (u - mu) / math.sqrt(var)
    p = norm_sf_two(z)
    # rank-biserial effect size
    r_rb = 1 - 2 * u / (n1 * n2)
    return {"test": "mann_whitney", "valid": True, "statistic": u, "u1": u1, "u2": u2,
            "z": z, "p_value": p, "rank_biserial": r_rb, "n1": n1, "n2": n2}


def chi_square(rows_table):
    """rows_table: list of rows (lists), 2D contingency table. Returns chi2 result."""
    table = [[float(x) for x in row] for row in rows_table]
    r, c = len(table), len(table[0]) if table else 0
    if r < 2 or c < 2:
        return {"test": "chi_square", "valid": False, "reason": "need >=2x2 table"}
    total = sum(sum(row) for row in table)
    if total <= 0:
        return {"test": "chi_square", "valid": False, "reason": "empty table"}
    row_sums = [sum(row) for row in table]
    col_sums = [sum(table[i][j] for i in range(r)) for j in range(c)]
    chi2 = 0.0
    min_expected = float("inf")
    for i in range(r):
        for j in range(c):
            exp = row_sums[i] * col_sums[j] / total
            if exp <= 0:
                return {"test": "chi_square", "valid": False, "reason": "zero expected cell"}
            min_expected = min(min_expected, exp)
            chi2 += (table[i][j] - exp) ** 2 / exp
    df = (r - 1) * (c - 1)
    p = chi2_sf(chi2, df)
    k = min(r, c)
    v = math.sqrt(chi2 / (total * (k - 1))) if k > 1 else None
    return {"test": "chi_square", "valid": True, "statistic": chi2, "df": df, "p_value": p,
            "cramers_v": v, "n": total, "min_expected": min_expected,
            "expected_small_warning": min_expected < 5}


def fisher_exact_2x2(table):
    """Two-sided Fisher exact test for a 2x2 table [[a,b],[c,d]]."""
    a, b = table[0]
    c, d = table[1]
    a, b, c, d = int(a), int(b), int(c), int(d)
    n1 = a + b
    n2 = c + d
    k = a + c
    n = n1 + n2

    def prob(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)

    obs = prob(a)
    lo = max(0, k - n2)
    hi = min(k, n1)
    p = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= obs + 1e-12)
    return {"test": "fisher_exact", "valid": True, "p_value": min(1.0, p), "n": n}


def pearson(x, y):
    pairs = [(float(a), float(b)) for a, b in zip(x, y) if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return {"test": "pearson", "valid": False, "reason": "need n>=3"}
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = mean(xs), mean(ys)
    sxx = sum((a - mx) ** 2 for a in xs)
    syy = sum((b - my) ** 2 for b in ys)
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    if sxx == 0 or syy == 0:
        return {"test": "pearson", "valid": False, "reason": "zero variance"}
    r = sxy / math.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    if abs(r) >= 1.0:
        p = 0.0
    else:
        t = r * math.sqrt((n - 2) / (1 - r * r))
        p = t_sf_two(t, n - 2)
    return {"test": "pearson", "valid": True, "r": r, "p_value": p, "n": n,
            "ci95_low": None, "ci95_high": None}


def spearman(x, y):
    pairs = [(float(a), float(b)) for a, b in zip(x, y) if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return {"test": "spearman", "valid": False, "reason": "need n>=3"}
    rx = _rank_avg([p[0] for p in pairs])
    ry = _rank_avg([p[1] for p in pairs])
    res = pearson(rx, ry)
    res["test"] = "spearman"
    res["rho"] = res.pop("r", None)
    return res


# ------------------------------------------------------------------- regression
def _solve(mat, vec):
    """Gaussian elimination with partial pivoting; returns solution or None."""
    n = len(vec)
    a = [row[:] + [vec[i]] for i, row in enumerate(mat)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-12:
            return None
        a[col], a[piv] = a[piv], a[col]
        pv = a[col][col]
        for j in range(col, n + 1):
            a[col][j] /= pv
        for r in range(n):
            if r != col and a[r][col] != 0:
                f = a[r][col]
                for j in range(col, n + 1):
                    a[r][j] -= f * a[col][j]
    return [a[i][n] for i in range(n)]


def _invert(mat):
    n = len(mat)
    inv = [[0.0] * n for _ in range(n)]
    for j in range(n):
        e = [0.0] * n
        e[j] = 1.0
        col = _solve(mat, e)
        if col is None:
            return None
        for i in range(n):
            inv[i][j] = col[i]
    return inv


def ols(y, x_rows, names=None):
    """Ordinary least squares with intercept.  x_rows: list of feature lists."""
    y = [float(v) for v in y]
    n = len(y)
    k = len(x_rows[0]) if x_rows else 0
    names = list(names) if names else [f"x{i+1}" for i in range(k)]
    if n < k + 2:
        return {"test": "ols", "valid": False, "reason": "need n >= k+2"}
    X = [[1.0] + [float(v) for v in row] for row in x_rows]
    p = k + 1
    xtx = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(p)]
    inv = _invert(xtx)
    if inv is None:
        return {"test": "ols", "valid": False, "reason": "singular design matrix (collinear predictors or constant)"}
    beta = [sum(inv[a][b] * xty[b] for b in range(p)) for a in range(p)]
    yhat = [sum(beta[j] * X[i][j] for j in range(p)) for i in range(n)]
    resid = [y[i] - yhat[i] for i in range(n)]
    sse = sum(r * r for r in resid)
    ybar = mean(y)
    sst = sum((v - ybar) ** 2 for v in y)
    df_res = n - p
    if df_res <= 0:
        return {"test": "ols", "valid": False, "reason": "no residual degrees of freedom"}
    mse = sse / df_res
    if mse == 0:
        return {"test": "ols", "valid": False, "reason": "perfect fit (zero residual variance)"}
    cov = [[inv[a][b] * mse for b in range(p)] for a in range(p)]
    se = [math.sqrt(max(0.0, cov[j][j])) for j in range(p)]
    tv = [beta[j] / se[j] if se[j] > 0 else float("nan") for j in range(p)]
    pv = [t_sf_two(t, df_res) for t in tv]
    tcrit = t_ppf(0.975, df_res)
    r2 = 1 - sse / sst if sst > 0 else None
    adj = 1 - (1 - r2) * (n - 1) / df_res if r2 is not None else None
    f = ((sst - sse) / k) / mse if k > 0 else None
    fp = f_sf(f, k, df_res) if (f is not None and f > 0) else None
    # VIF for each predictor (requires >=2 predictors)
    vif = []
    if k >= 2:
        for j in range(k):
            others = [row[:j] + row[j + 1:] for row in x_rows]
            sub = ols(y, others, None)
            if sub.get("valid") and sub.get("r2") is not None and sub["r2"] < 1:
                vif.append(round(1.0 / (1.0 - sub["r2"]), 4))
            else:
                vif.append(None)
    coef = []
    for j in range(p):
        coef.append({
            "name": "intercept" if j == 0 else names[j - 1],
            "estimate": beta[j], "se": se[j], "t": tv[j], "p_value": pv[j],
            "ci95_low": beta[j] - tcrit * se[j], "ci95_high": beta[j] + tcrit * se[j],
        })
    return {"test": "ols", "valid": True, "n": n, "k": k, "r2": r2, "adj_r2": adj,
            "f_statistic": f, "f_p_value": fp, "df_model": k, "df_resid": df_res,
            "rmse": math.sqrt(mse), "coefficients": coef, "vif": vif,
            "residual_skewness": skewness(resid), "residual_max_abs_std": max(abs(r) / math.sqrt(mse) for r in resid),
            "predictions": yhat, "residuals": resid}


# ---------------------------------------------------------- multiple comparisons
def adjust_pvalues(pvals, method="holm"):
    """Return adjusted p-values for a list of raw p-values."""
    pvals = [float(p) if p is not None else 1.0 for p in pvals]
    m = len(pvals)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    if method == "bonferroni":
        for i in range(m):
            adj[i] = min(1.0, pvals[i] * m)
        return adj
    if method == "bh":
        running = 1.0
        for rank in range(m - 1, -1, -1):
            i = order[rank]
            val = pvals[i] * m / (rank + 1)
            running = min(running, val)
            adj[i] = min(1.0, running)
        return adj
    # Holm step-down (default)
    running = 0.0
    for rank, i in enumerate(order):
        val = pvals[i] * (m - rank)
        running = max(running, min(1.0, val))
        adj[i] = running
    return adj


def pairwise_tests(groups, group_names, correction="holm"):
    """All pairwise Welch tests with adjusted p-values. groups: list of value lists."""
    out = []
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            res = welch_ttest(groups[i], groups[j])
            res["group1"] = group_names[i]
            res["group2"] = group_names[j]
            out.append(res)
    raw = [r.get("p_value", None) if r.get("valid") else None for r in out]
    valid_idx = [i for i, p in enumerate(raw) if p is not None]
    adj = adjust_pvalues([raw[i] for i in valid_idx], correction) if valid_idx else []
    for k, i in enumerate(valid_idx):
        out[i]["p_adj"] = adj[k]
    return out


def format_p(p):
    if p is None:
        return "NA"
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


TEST_LABELS = {
    "welch_t": "Welch two-sample t-test",
    "student_t": "Student two-sample t-test",
    "anova": "one-way ANOVA",
    "kruskal_wallis": "Kruskal-Wallis test",
    "mann_whitney": "Mann-Whitney U test",
    "pearson": "Pearson correlation",
    "spearman": "Spearman rank correlation",
    "chi_square": "chi-square test of independence",
    "fisher_exact": "Fisher exact test",
    "ols": "ordinary least-squares regression",
}
