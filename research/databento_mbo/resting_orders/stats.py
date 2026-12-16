"""Ticker-clustered statistics for the resting-order study. Every interval resamples whole tickers (D38); nothing here fits a model on the data being read except
the named-term regressions of q3, which are partial-effect summaries (no selection, no tuning)."""
from __future__ import annotations

import numpy as np
import pandas as pd

SEED = 20261215
REPS = 1000


def _codes(s):
    c, u = pd.factorize(s, sort=True)
    return c, u


def rate_by(df: pd.DataFrame, bin_col, y_col: str, w_col: str = "w", reps: int = REPS, seed: int = SEED, min_tickers: int = 5) -> pd.DataFrame:
    """Weighted mean of y_col per bin with a ticker-cluster bootstrap interval. n_rows are unweighted rows, n_orders unique (event, order), n_events, n_tickers.
    Bins with fewer than min_tickers tickers get NaN interval (a handful of names is a handful of observations)."""
    d = df[[bin_col, y_col, w_col, "ticker", "ev", "k"]].dropna(subset=[bin_col, y_col, w_col]) if "k" in df else df[[bin_col, y_col, w_col, "ticker", "ev"]].dropna(subset=[bin_col, y_col, w_col])
    bc, bu = _codes(d[bin_col])
    tc, tu = _codes(d["ticker"])
    T, B = len(tu), len(bu)
    A = np.zeros((T, B)); Wm = np.zeros((T, B))
    np.add.at(A, (tc, bc), (d[w_col] * d[y_col]).to_numpy())
    np.add.at(Wm, (tc, bc), d[w_col].to_numpy())
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        bs = (cnt @ A) / (cnt @ Wm)
    out = pd.DataFrame({"bin": bu, "rate": A.sum(0) / Wm.sum(0)})
    out["lo"] = np.nanpercentile(bs, 2.5, axis=0); out["hi"] = np.nanpercentile(bs, 97.5, axis=0)
    g = d.groupby(bin_col, observed=True)
    out["n_rows"] = g.size().reindex(bu).to_numpy()
    out["n_orders"] = (g.apply(lambda x: x[["ev", "k"]].drop_duplicates().shape[0] if "k" in x else np.nan, include_groups=False).reindex(bu).to_numpy() if "k" in d else np.nan)
    out["n_events"] = g["ev"].nunique().reindex(bu).to_numpy()
    out["n_tickers"] = g["ticker"].nunique().reindex(bu).to_numpy()
    thin = out["n_tickers"] < min_tickers
    out.loc[thin, ["lo", "hi"]] = np.nan
    return out


def stratified_diff(df: pd.DataFrame, group_col: str, strata, y_col: str, w_col: str = "w", reps: int = REPS, seed: int = SEED, min_tickers: int = 5) -> dict:
    """Weighted rate(group True) - rate(group False), standardised over strata with the TRUE group's weight share of the full sample (fixed across resamples).
    Strata are columns of df. Returns dict(diff, lo, hi, rate1, rate0, n1, n0, tickers, strata_used)."""
    d = df.dropna(subset=[y_col, w_col] + list(strata)).copy()
    d["_s"] = d[list(strata)].astype(str).agg("|".join, axis=1)
    g1 = d[group_col].to_numpy().astype(bool)
    sc, su = _codes(d["_s"]); tc, tu = _codes(d["ticker"])
    T, S = len(tu), len(su)
    A1 = np.zeros((T, S)); W1 = np.zeros((T, S)); A0 = np.zeros((T, S)); W0 = np.zeros((T, S))
    y = d[y_col].to_numpy(); w = d[w_col].to_numpy()
    np.add.at(A1, (tc[g1], sc[g1]), (w * y)[g1]); np.add.at(W1, (tc[g1], sc[g1]), w[g1])
    np.add.at(A0, (tc[~g1], sc[~g1]), (w * y)[~g1]); np.add.at(W0, (tc[~g1], sc[~g1]), w[~g1])
    ok = (W1.sum(0) > 0) & (W0.sum(0) > 0)
    om = W1.sum(0) * ok; om = om / om.sum() if om.sum() > 0 else om
    def est(c):
        with np.errstate(invalid="ignore", divide="ignore"):
            r1 = (c @ A1) / (c @ W1); r0 = (c @ A0) / (c @ W0)
        diff = np.where(ok, r1 - r0, 0.0)
        return (np.nansum(np.where(ok, (r1 - r0), 0.0) * om, axis=-1), np.nansum(np.where(ok, r1, 0.0) * om, axis=-1), np.nansum(np.where(ok, r0, 0.0) * om, axis=-1))
    full = est(np.ones(T))
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    bs = est(cnt)[0]
    t1 = len(set(d.loc[g1, "ticker"])); t0 = len(set(d.loc[~g1, "ticker"]))
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    if min(t1, t0) < min_tickers: lo = hi = np.nan
    return dict(diff=float(full[0]), lo=float(lo), hi=float(hi), rate1=float(full[1]), rate0=float(full[2]), n1=int(g1.sum()), n0=int((~g1).sum()),
                tickers1=t1, tickers0=t0, strata_used=int(ok.sum()), strata_total=int(S))


def ols_boot(X: np.ndarray, y: np.ndarray, tick: np.ndarray, j: int, reps: int = REPS, seed: int = SEED) -> dict:
    """OLS of y on X (X includes the constant). Coefficient j with a ticker-cluster bootstrap built from per-ticker X'X, X'y (exact, fast)."""
    ok = np.isfinite(y) & np.isfinite(X).all(1)
    X, y, tick = X[ok], y[ok], tick[ok]
    tc, tu = pd.factorize(tick, sort=True)
    T, p = len(tu), X.shape[1]
    if T < 5 or len(y) < 50:
        return dict(coef=np.nan, lo=np.nan, hi=np.nan, n=int(len(y)), tickers=int(T))
    XtX = np.zeros((T, p, p)); Xty = np.zeros((T, p))
    order = np.argsort(tc, kind="stable"); tcs = tc[order]; Xs = X[order]; ys = y[order]
    cuts = np.flatnonzero(np.diff(tcs)) + 1
    for t, (xb, yb) in enumerate(zip(np.split(Xs, cuts), np.split(ys, cuts))):
        XtX[t] = xb.T @ xb; Xty[t] = xb.T @ yb
    def solve(c):
        a = np.tensordot(c, XtX, axes=(0, 0)); b = c @ Xty
        try:
            return np.linalg.solve(a + 1e-9 * np.eye(p), b)[j]
        except np.linalg.LinAlgError:
            return np.nan
    full = solve(np.ones(T))
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    bs = np.array([solve(c) for c in cnt])
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return dict(coef=float(full), lo=float(lo), hi=float(hi), n=int(len(y)), tickers=int(T))


def spearman_boot(x: np.ndarray, y: np.ndarray, tick: np.ndarray, reps: int = REPS, seed: int = SEED) -> dict:
    """Spearman rho (pooled ranks, then Pearson from per-ticker sufficient statistics) with a ticker-cluster bootstrap."""
    ok = np.isfinite(x) & np.isfinite(y)
    x, y, tick = x[ok], y[ok], tick[ok]
    if len(x) < 50:
        return dict(rho=np.nan, lo=np.nan, hi=np.nan, n=int(len(x)), tickers=0)
    rx = pd.Series(x).rank().to_numpy(); ry = pd.Series(y).rank().to_numpy()
    tc, tu = pd.factorize(tick, sort=True); T = len(tu)
    if T < 5:
        return dict(rho=np.nan, lo=np.nan, hi=np.nan, n=int(len(x)), tickers=int(T))
    M = np.zeros((T, 6))
    for col, v in enumerate((np.ones_like(rx), rx, ry, rx * ry, rx * rx, ry * ry)):
        np.add.at(M[:, col], tc, v)
    def rho(c):
        s = c @ M; n = s[0]
        cov = s[3] / n - (s[1] / n) * (s[2] / n); vx = s[4] / n - (s[1] / n) ** 2; vy = s[5] / n - (s[2] / n) ** 2
        return cov / np.sqrt(vx * vy) if vx > 0 and vy > 0 else np.nan
    full = rho(np.ones(T))
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    bs = np.array([rho(c) for c in cnt])
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return dict(rho=float(full), lo=float(lo), hi=float(hi), n=int(len(x)), tickers=int(T))


def bin_means(x: np.ndarray, y: np.ndarray, tick: np.ndarray, q: int = 5, reps: int = REPS, seed: int = SEED) -> pd.DataFrame:
    """Mean of y in quantile bins of x (pooled cut points), ticker-cluster bootstrap interval, n per bin."""
    ok = np.isfinite(x) & np.isfinite(y)
    d = pd.DataFrame({"x": x[ok], "y": y[ok], "ticker": tick[ok]})
    if len(d) < 50: return pd.DataFrame()
    d["bin"] = pd.qcut(d["x"], q, labels=False, duplicates="drop")
    d["w"] = 1.0; d["ev"] = d["ticker"]
    out = rate_by(d, "bin", "y", "w", reps=reps, seed=seed)
    out["x_med"] = d.groupby("bin")["x"].median().reindex(out["bin"]).to_numpy()
    return out


def wls_boot_all(X: np.ndarray, y: np.ndarray, w: np.ndarray, tick: np.ndarray, names, reps: int = 500, seed: int = SEED) -> pd.DataFrame:
    """Weighted least squares, every coefficient with a ticker-cluster bootstrap (per-ticker X'WX, X'Wy)."""
    ok = np.isfinite(y) & np.isfinite(w) & np.isfinite(X).all(1)
    X, y, w, tick = X[ok], y[ok], w[ok], tick[ok]
    tc, tu = pd.factorize(tick, sort=True); T = len(tu); p = X.shape[1]
    XtX = np.zeros((T, p, p)); Xty = np.zeros((T, p))
    order = np.argsort(tc, kind="stable"); Xs = X[order]; ys = y[order]; ws = w[order]
    cuts = np.flatnonzero(np.diff(tc[order])) + 1
    for t, (xb, yb, wb) in enumerate(zip(np.split(Xs, cuts), np.split(ys, cuts), np.split(ws, cuts))):
        XtX[t] = (xb * wb[:, None]).T @ xb; Xty[t] = (xb * wb[:, None]).T @ yb
    def solve(c):
        a = np.tensordot(c, XtX, axes=(0, 0)); b = c @ Xty
        try:
            return np.linalg.solve(a + 1e-9 * np.eye(p), b)
        except np.linalg.LinAlgError:
            return np.full(p, np.nan)
    full = solve(np.ones(T))
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    bs = np.array([solve(c) for c in cnt])
    return pd.DataFrame({"term": list(names), "coef": full, "lo": np.nanpercentile(bs, 2.5, axis=0), "hi": np.nanpercentile(bs, 97.5, axis=0),
                         "n_rows": int(len(y)), "n_tickers": int(T)})
