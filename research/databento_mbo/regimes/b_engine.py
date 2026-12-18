"""b_engine.py: vectorised ticker-cluster bootstrap engine for the level-crossings regime re-read (agent B).

Core object: a 'Sample' = rows of one slice for one statistic, with integer ticker codes, two arm masks (hv = heavy / high, em = empty / low),
an outcome vector, a stratum code (matched statistics) and a level code per axis. `diff_levels` returns, for every level, the arm difference
(weights = arm-1 counts when matched, exactly as lc_analysis.matched_diff) for each bootstrap replicate in one matrix product.
The weight matrix recipe is lc_analysis's: rng = default_rng(seed); W = multinomial(T, 1/T, size=reps) over np.unique ticker codes, so with the study's
seed and reps a pooled run reproduces the committed intervals bit for bit.
"""
from __future__ import annotations

import numpy as np

SEED = 20261215
REPS = 1000


def make_W(ticker_codes_T: int, reps: int = REPS, seed: int = SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.multinomial(ticker_codes_T, np.ones(ticker_codes_T) / ticker_codes_T, size=reps).astype(np.float64)


def codes(tickers) -> tuple[np.ndarray, int]:
    u, inv = np.unique(np.asarray(tickers).astype(str), return_inverse=True)
    return inv, len(u)


def _agg(tc, lvl, cell, mask, v, T, L, C):
    ok = mask & (lvl >= 0) & np.isfinite(v)
    key = (tc[ok] * L + lvl[ok]) * C + cell[ok]
    n = T * L * C
    S = np.bincount(key, weights=v[ok], minlength=n).reshape(T, L * C)
    N = np.bincount(key, minlength=n).reshape(T, L * C).astype(np.float64)
    return S, N


def diff_levels(tc, T, lvl, L, hv, em, v, cell=None, C=1, W=None, min_cell=5, matched=True):
    """Arm-1 minus arm-2 mean of v per level. Returns (B x L) for the weight matrix W (B x T); W = ones((1, T)) gives the point estimate.
    matched=True: strata `cell`, weights = arm-1 counts, cells need >= min_cell of each arm (lc_analysis.matched_diff).
    matched=False: plain difference of the two arm means (cell must be all zeros, C = 1), each arm needs >= min_cell rows."""
    if cell is None:
        cell = np.zeros(len(tc), np.int64)
        C = 1
    Sh, Nh = _agg(tc, lvl, cell, hv, v, T, L, C)
    Se, Ne = _agg(tc, lvl, cell, em, v, T, L, C)
    B = W.shape[0]
    SH, CH, SE, CE = (W @ Sh).reshape(B, L, C), (W @ Nh).reshape(B, L, C), (W @ Se).reshape(B, L, C), (W @ Ne).reshape(B, L, C)
    good = (CH >= min_cell) & (CE >= min_cell)
    with np.errstate(invalid="ignore", divide="ignore"):
        dlt = SH / CH - SE / CE
    wt = np.where(good, CH, 0.0)
    num = np.where(good, dlt * wt, 0.0).sum(2)
    den = wt.sum(2)
    with np.errstate(invalid="ignore", divide="ignore"):
        est = np.where(den > 0, num / den, np.nan)
    return est


def arm_means(tc, T, lvl, L, mask, v, W):
    """Mean of v over `mask` per level (B x L) and the count per level (B x L)."""
    S, N = _agg(tc, lvl, np.zeros(len(tc), np.int64), mask, v, T, L, 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (W @ S) / (W @ N), W @ N


def pct_ci(E):
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanpercentile(E, 2.5, axis=0), np.nanpercentile(E, 97.5, axis=0)


# ------------------------------------------------------------------------------------------------ heterogeneity statistics
def spearman_rows(E, nmin=2):
    """Spearman of the level index (in order) vs the estimate, per row of E (B x L), over the finite entries; NaN if fewer than nmin finite."""
    B, L = E.shape
    valid = np.isfinite(E)
    nv = valid.sum(1)
    x = np.where(valid, E, np.inf)
    # rank of each valid entry among valid entries (average ties)
    less = np.zeros((B, L))
    eq = np.zeros((B, L))
    for j in range(L):
        vj = valid[:, j:j + 1]
        less += vj * (x[:, j:j + 1] < x)
        eq += vj * (x[:, j:j + 1] == x)
    r = less + (eq + 1.0) / 2.0
    r = np.where(valid, r, np.nan)
    # index rank among valid entries: position among valid levels in order
    pos = np.cumsum(valid, axis=1).astype(float)
    pos = np.where(valid, pos, np.nan)
    rm = np.nanmean(r, 1, keepdims=True)
    pm = np.nanmean(pos, 1, keepdims=True)
    num = np.nansum((r - rm) * (pos - pm), 1)
    den = np.sqrt(np.nansum((r - rm) ** 2, 1) * np.nansum((pos - pm) ** 2, 1))
    with np.errstate(invalid="ignore", divide="ignore"):
        rho = np.where(den > 0, num / den, 0.0)
    return np.where(nv >= nmin, rho, np.nan)


def pair_diff(E, hi, lo):
    return E[:, hi] - E[:, lo]


def boot_p(stat_boot):
    """Two-sided percentile-bootstrap p of 'statistic = 0': (2*min(k_le, k_ge) + 1) / (B + 1), B = number of valid replicates."""
    s = stat_boot[np.isfinite(stat_boot)]
    B = len(s)
    if B == 0:
        return np.nan, 0
    k_le = int((s <= 0).sum())
    k_ge = int((s >= 0).sum())
    return min(1.0, (2 * min(k_le, k_ge) + 1) / (B + 1)), B
