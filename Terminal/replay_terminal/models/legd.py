"""Legd (family D): ridge regression (alpha=10) of the 15-min net cross return on 10 a-priori features, trained only on rows passing the common gate.

Features (cols 0-9): attention mult, panel_rel, log own $/min, attention-flow gain, tpm acceleration, RTH drawdown, VWAP distance, 60 s and 300 s mid return, 60 s
time-weighted spread. Cols 10-11 (rth_gap, ask touch depth) are gate columns only: they filter training rows and are never inputs to the regression. Target winsorised at
its 2nd / 98th percentiles within the fold's gated training rows; features standardised on the same rows. Deliberately simple and heavily regularised."""
import numpy as np

from .base import model

_LOG_DPM_MIN = float(np.log(50000.0))
_NFEAT = 10


def _gate(X):
    return (X[:, 10] >= 30) & (X[:, 1] >= 0.1) & (X[:, 2] >= _LOG_DPM_MIN) & (X[:, 9] <= 100)


class _GatedRidge:
    """Standardise cols 0-9, ridge; predict row by row (no batch dependence)."""

    def __init__(self, mu, sd, ridge, n_gated, lo, hi):
        self.mu, self.sd, self.ridge = mu, sd, ridge
        self.n_gated, self.lo, self.hi = n_gated, lo, hi

    def predict(self, X):
        X = np.asarray(X, dtype=np.float64)
        Z = (X[:, :_NFEAT] - self.mu) / self.sd
        return self.ridge.predict(Z)


@model(id="legd", name="Leg D ridge (gated, winsorised)", dataset="legd_ds", target="fwd_cross_bp_900", folds="year", embargo_days=5,
       task="regression", min_train_rows=300)
def fit(X, y, info):
    """Ridge (alpha=10) on gated rows: winsorise y at p2/p98, standardise the 10 features, fit."""
    from sklearn.linear_model import Ridge
    g = _gate(X)
    if g.sum() < 100:                          # too few gated rows: fall back to all rows rather than fit on noise
        g = np.ones(len(y), bool)
    Xg, yg = X[g][:, :_NFEAT], y[g]
    lo, hi = np.percentile(yg, [2, 98])
    yw = np.clip(yg, lo, hi)
    mu = Xg.mean(axis=0)
    sd = Xg.std(axis=0)
    sd[sd <= 0] = 1.0
    r = Ridge(alpha=10.0).fit((Xg - mu) / sd, yw)
    return _GatedRidge(mu, sd, r, int(g.sum()), float(lo), float(hi))
