"""Regression and association statistics for the relationship plots: pure numpy / scipy, no plotting.

Every estimator takes paired 1-D arrays with NO missing values (the Dataset drops incomplete rows and reports how many) and returns plain numbers / arrays.

Serial dependence is the thing to respect: points on a 10 s grid inside one session are strongly autocorrelated, so a textbook OLS standard error is far too small. Here:
  * `ols` reports a Newey-West (HAC) standard error and a pointwise confidence band built from it, not the iid one;
  * `n_eff` is the autocorrelation-adjusted sample size (Bartlett, lag-1 of the series that matters), reported next to n everywhere;
  * `bootstrap_slope` resamples moving BLOCKS within an event, or whole EVENTS when there are enough of them (ticker-clustered uncertainty, D38).
Robust alternatives for heavy tails (this universe's default): Theil-Sen, Huber, quantile regression. A fit is a description of the cloud, not a forecast."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

try:                                                   # scipy is in the project venv; the module still imports without it (rank statistics then use numpy)
    from scipy import stats as _st
except Exception:                                      # noqa: BLE001
    _st = None


# ---------------------------------------------------------------------------------------------------------- results
@dataclass
class Fit:
    """One fitted line / curve. `predict(x)` evaluates it; `band(x)` gives a pointwise (lo, hi) interval when the method has one."""
    method: str
    coef: np.ndarray                                   # highest power first for poly, [intercept, slope] otherwise via .slope / .intercept
    n: int
    slope: float = float("nan")
    intercept: float = float("nan")
    slope_se: float = float("nan")
    slope_ci: tuple = (float("nan"), float("nan"))
    r2: float = float("nan")
    n_eff: float = float("nan")
    extra: dict = field(default_factory=dict)
    _pred: object = None
    _band: object = None

    def predict(self, x):
        return self._pred(np.asarray(x, float))

    def band(self, x):
        return None if self._band is None else self._band(np.asarray(x, float))

    def summary(self) -> dict:
        d = {"method": self.method, "n": self.n, "n_eff": round(self.n_eff, 1) if np.isfinite(self.n_eff) else None, "slope": self.slope, "intercept": self.intercept,
             "slope_se": self.slope_se, "slope_ci": list(self.slope_ci), "r2": self.r2}
        d.update(self.extra)
        return d


# ---------------------------------------------------------------------------------------------------------- dependence
def acf(x, nlags: int) -> np.ndarray:
    """Sample autocorrelation at lags 0..nlags (biased estimator, as usual for ACF plots); NaN past the data."""
    x = np.asarray(x, float)
    x = x - x.mean()
    n = x.size
    d = float(np.dot(x, x))
    out = np.full(nlags + 1, np.nan)
    if n < 2 or d <= 0:
        return out
    for k in range(min(nlags, n - 1) + 1):
        out[k] = np.dot(x[: n - k], x[k:]) / d
    return out


def n_eff(x, y=None) -> float:
    """Autocorrelation-adjusted sample size n (1 - r) / (1 + r), r = the product of the two series' lag-1 autocorrelations (Bartlett's approximation for the sampling
    variance of a correlation of two AR(1) series); with one series, its own lag-1. Never above n, never below 2."""
    x = np.asarray(x, float)
    n = x.size
    if n < 4:
        return float(n)
    r1 = acf(x, 1)[1]
    r = r1 if y is None else r1 * acf(np.asarray(y, float), 1)[1]
    if not np.isfinite(r):
        return float(n)
    r = min(max(r, 0.0), 0.999)
    return float(max(2.0, n * (1 - r) / (1 + r)))


def newey_west_se(X: np.ndarray, resid: np.ndarray, lags: int | None = None) -> np.ndarray:
    """HAC (Newey-West, Bartlett kernel) covariance of the OLS coefficients for design X (n, k) and residuals. lags default floor(4 (n/100)^(2/9))."""
    n, k = X.shape
    L = int(lags if lags is not None else math.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    L = max(0, min(L, n - 2))
    Xu = X * resid[:, None]
    S = Xu.T @ Xu / n
    for l in range(1, L + 1):
        w = 1.0 - l / (L + 1.0)
        G = Xu[l:].T @ Xu[:-l] / n
        S += w * (G + G.T)
    XtXi = np.linalg.inv(X.T @ X / n)
    return XtXi @ S @ XtXi / n


# ---------------------------------------------------------------------------------------------------------- estimators
def _t_crit(df: float, level: float = 0.95) -> float:
    if _st is not None:
        return float(_st.t.ppf(0.5 + level / 2, max(df, 1.0)))
    return 1.96


def ols(x, y, degree: int = 1, level: float = 0.95, hac: bool = True) -> Fit:
    """Ordinary least squares polynomial fit with HAC standard errors and a pointwise confidence band for the MEAN of y given x. degree 1 is the straight line."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = x.size
    xm, xs = x.mean(), x.std() or 1.0
    z = (x - xm) / xs                                                         # conditioned design: high powers stay well-scaled
    X = np.vander(z, degree + 1, increasing=True)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    tss = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(res @ res) / tss if tss > 0 else float("nan")
    cov = newey_west_se(X, res) if (hac and n > degree + 3) else (np.linalg.inv(X.T @ X) * float(res @ res) / max(n - degree - 1, 1))
    ne = n_eff(res)
    tc = _t_crit(max(ne - degree - 1, 1.0), level)

    def pred(xn):
        return np.vander((xn - xm) / xs, degree + 1, increasing=True) @ beta

    def band(xn):
        V = np.vander((xn - xm) / xs, degree + 1, increasing=True)
        se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", V, cov, V), 0.0))
        m = V @ beta
        return m - tc * se, m + tc * se
    f = Fit("ols" if degree == 1 else f"poly{degree}", beta, n, r2=r2, n_eff=ne, _pred=pred, _band=band)
    if degree == 1:
        f.slope, f.intercept = float(beta[1] / xs), float(beta[0] - beta[1] * xm / xs)
        f.slope_se = float(math.sqrt(max(cov[1, 1], 0.0)) / xs)
        f.slope_ci = (f.slope - tc * f.slope_se, f.slope + tc * f.slope_se)
    return f


def theil_sen(x, y, max_pairs: int = 400_000, seed: int = 0, level: float = 0.95) -> Fit:
    """Theil-Sen: the median of pairwise slopes (median intercept); resistant to ~29% contamination. Pairs are sampled (seeded) beyond `max_pairs`. The interval is the
    pairwise-slope quantile range, which ignores serial dependence, so read it as a spread of slopes, not a confidence interval."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = x.size
    rng = np.random.default_rng(seed)
    if n * (n - 1) // 2 <= max_pairs:
        i, j = np.triu_indices(n, 1)
    else:
        i, j = rng.integers(0, n, max_pairs), rng.integers(0, n, max_pairs)
    dx = x[j] - x[i]
    ok = dx != 0
    sl = (y[j] - y[i])[ok] / dx[ok]
    slope = float(np.median(sl)) if sl.size else float("nan")
    icpt = float(np.median(y - slope * x))
    lo, hi = np.quantile(sl, [(1 - level) / 2, 0.5 + level / 2]) if sl.size else (float("nan"),) * 2
    res = y - (icpt + slope * x)
    tss = float(np.sum((y - y.mean()) ** 2))
    f = Fit("theilsen", np.array([icpt, slope]), n, slope=slope, intercept=icpt, slope_ci=(float(lo), float(hi)), n_eff=n_eff(res),
            r2=1.0 - float(res @ res) / tss if tss > 0 else float("nan"), extra={"pairs": int(sl.size)})
    f._pred = lambda xn: icpt + slope * xn
    return f


def huber(x, y, c: float = 1.345, iters: int = 50) -> Fit:
    """Huber M-estimator by IRLS (scale from the MAD): quadratic near the line, linear in the tails, so a few extreme prints cannot drag the slope."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    X = np.column_stack([np.ones_like(x), x])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    for _ in range(iters):
        r = y - X @ beta
        s = 1.4826 * np.median(np.abs(r - np.median(r))) or 1e-12
        u = np.abs(r) / (c * s)
        w = np.where(u <= 1, 1.0, 1.0 / u)
        W = X * w[:, None]
        nb = np.linalg.solve(X.T @ W, W.T @ y)
        if np.max(np.abs(nb - beta)) < 1e-10 * (1 + np.max(np.abs(beta))):
            beta = nb
            break
        beta = nb
    res = y - X @ beta
    tss = float(np.sum((y - y.mean()) ** 2))
    f = Fit("huber", beta, x.size, slope=float(beta[1]), intercept=float(beta[0]), n_eff=n_eff(res), r2=1.0 - float(res @ res) / tss if tss > 0 else float("nan"))
    f._pred = lambda xn: beta[0] + beta[1] * xn
    return f


def quantile_fit(x, y, q: float = 0.5, iters: int = 200) -> Fit:
    """Linear quantile regression (check loss) by IRLS: the q-th conditional quantile of y as a straight line in x. q = 0.1 / 0.5 / 0.9 draws a conditional spread, so
    a fan opening to the right shows variance growing with x rather than a shifting mean."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    X = np.column_stack([np.ones_like(x), x])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    for _ in range(iters):
        r = y - X @ beta
        w = np.where(r >= 0, q, 1 - q) / np.maximum(np.abs(r), 1e-8)
        W = X * w[:, None]
        try:
            nb = np.linalg.solve(X.T @ W, W.T @ y)
        except np.linalg.LinAlgError:
            break
        if np.max(np.abs(nb - beta)) < 1e-9 * (1 + np.max(np.abs(beta))):
            beta = nb
            break
        beta = nb
    f = Fit(f"q{q:g}", beta, x.size, slope=float(beta[1]), intercept=float(beta[0]), n_eff=n_eff(y - X @ beta), extra={"q": q})
    f._pred = lambda xn: beta[0] + beta[1] * xn
    return f


def fit(method: str, x, y, **kw) -> Fit:
    """Dispatch by name: ols | poly2 | poly3 | theilsen | huber | q10 | q50 | q90 (any 'q<percent>')."""
    m = method.lower()
    if m == "ols":
        return ols(x, y, **kw)
    if m.startswith("poly"):
        return ols(x, y, degree=int(m[4:] or 2), **kw)
    if m in ("theilsen", "theil-sen", "ts"):
        return theil_sen(x, y, **kw)
    if m == "huber":
        return huber(x, y)
    if m.startswith("q") and m[1:].replace(".", "").isdigit():
        return quantile_fit(x, y, float(m[1:]) / 100.0)
    raise ValueError(f"unknown fit method '{method}' (ols, poly2, poly3, theilsen, huber, q10, q50, q90)")


# ---------------------------------------------------------------------------------------------------------- association
def rank(a) -> np.ndarray:
    a = np.asarray(a, float)
    if _st is not None:
        return _st.rankdata(a)
    o = np.argsort(a, kind="mergesort")
    r = np.empty(a.size)
    r[o] = np.arange(1, a.size + 1)
    return r


def pearson(x, y) -> float:
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.size < 3 or x.std() == 0 or y.std() == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x, y) -> float:
    return pearson(rank(x), rank(y))


def kendall(x, y, max_n: int = 4000, seed: int = 0) -> float:
    """Kendall tau-b (subsampled to max_n pairs of points for speed)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.size > max_n:
        i = np.random.default_rng(seed).choice(x.size, max_n, replace=False)
        x, y = x[i], y[i]
    if _st is not None and x.size > 2:
        return float(_st.kendalltau(x, y).statistic)
    return float("nan")


# ---------------------------------------------------------------------------------------------------------- bootstrap
def blocks(n: int, group: np.ndarray | None, block: int, rng) -> np.ndarray:
    """One bootstrap resample of row indices: whole GROUPS (events) when `group` has at least 5 distinct values, else moving blocks of `block` rows."""
    if group is not None:
        ug = np.unique(group)
        if ug.size >= 5:
            idx = {g: np.flatnonzero(group == g) for g in ug}
            pick = rng.choice(ug, ug.size, replace=True)
            return np.concatenate([idx[g] for g in pick])
    block = max(1, min(block, n))
    nb = int(math.ceil(n / block))
    starts = rng.integers(0, max(1, n - block + 1), nb)
    return (starts[:, None] + np.arange(block)[None, :]).ravel()[:n]


def bootstrap_slope(x, y, group=None, method: str = "ols", B: int = 400, level: float = 0.95, seed: int = 0) -> dict:
    """Percentile interval for the slope by a block / cluster bootstrap. Returns {lo, hi, B, scheme, block}. The block length is n_eff-based (n / n_eff, at least 5)
    so that a strongly autocorrelated series resamples in longer pieces."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = x.size
    ug = None if group is None else np.unique(group)
    scheme = "events" if (ug is not None and ug.size >= 5) else "blocks"
    block = int(max(5, round(n / max(n_eff(y - np.polyval(np.polyfit(x, y, 1), x)), 2.0)) * 2))
    rng = np.random.default_rng(seed)
    sl = []
    for _ in range(B):
        i = blocks(n, group, block, rng)
        xs, ys = x[i], y[i]
        if xs.std() == 0:
            continue
        if method == "ols":
            c = np.cov(xs, ys, bias=True)
            sl.append(c[0, 1] / c[0, 0])
        else:
            sl.append(fit(method, xs, ys).slope)
    if len(sl) < 20:
        return {"lo": float("nan"), "hi": float("nan"), "B": len(sl), "scheme": scheme, "block": block}
    lo, hi = np.quantile(sl, [(1 - level) / 2, 0.5 + level / 2])
    return {"lo": float(lo), "hi": float(hi), "B": len(sl), "scheme": scheme, "block": block}


# ---------------------------------------------------------------------------------------------------------- binning, lags, rolling
def quantile_bins(x, k: int):
    """Equal-count bins of x: returns (bin index per point 0..k-1, edges). Duplicated edges collapse, so fewer than k bins can come back."""
    x = np.asarray(x, float)
    edges = np.unique(np.quantile(x, np.linspace(0, 1, k + 1)))
    if edges.size < 2:
        return np.zeros(x.size, int), edges
    idx = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, edges.size - 2)
    return idx, edges


def lagged_corr(x, y, t, step_ms: float, max_lag: int, session=None, method: str = "spearman"):
    """Correlation of x(t) with y(t + k step) for k = -max_lag..max_lag over a regular grid, never pairing across sessions. Positive k: x LEADS y by k steps.
    Returns (lags, corr, n per lag)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    lags = np.arange(-max_lag, max_lag + 1)
    cor, ns = np.full(lags.size, np.nan), np.zeros(lags.size, int)
    sess = np.zeros(x.size) if session is None else np.asarray(session)
    f = spearman if method == "spearman" else pearson
    for q, k in enumerate(lags):
        if k >= 0:
            a, b, sa, sb = x[: x.size - k], y[k:], sess[: x.size - k], sess[k:]
        else:
            a, b, sa, sb = x[-k:], y[: y.size + k], sess[-k:], sess[: y.size + k]
        ok = np.isfinite(a) & np.isfinite(b) & (sa == sb)
        ns[q] = int(ok.sum())
        if ns[q] >= 10:
            cor[q] = f(a[ok], b[ok])
    return lags, cor, ns
