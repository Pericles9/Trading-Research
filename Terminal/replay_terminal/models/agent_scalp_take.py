"""Volatile-moment long scalp (agent): predicts the take-profit trade's return before fees, fwd_take_bp_120_t200 = buy at the ask 500 ms after the decision; +200 bp if
the bid reaches ask x 1.02 within 120 s, else bid at 120 s over the entry ask. Gradient-boosted trees on the 43 quote/print state features of scalp_take_2022 (no trade
signing), trained only on gated rows (rth_gap >= 30, 09:36-15:45, price >= $1), every 3rd row, target winsorised at 1/99%. Plan: research/vol_scalp_model/PLAN.md."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="agent_scalp_take", name="Scalp: 2-min +2% take-profit trade return (agent)", dataset="scalp_take_2022", target="fwd_take_bp_120_t200", folds="year",
       embargo_days=5, task="regression", min_train_rows=500, predict_through="2024-12-31")
def fit(X, y, info):
    """Gated rows only, every 3rd, winsorised target; HistGradientBoosting with conservative depth."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = (X[:, 24] >= 30) & (X[:, 29] >= 5.6) & (X[:, 29] <= 11.75) & (X[:, 28] >= 1.0) & np.isfinite(y)
    idx = np.flatnonzero(ok)[::3]
    Xt, yt = X[idx], y[idx]
    lo, hi = np.percentile(yt, [1, 99])
    yt = np.clip(yt, lo, hi)
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0,
                                      random_state=info["seed"]).fit(Xt, yt)
    return _Trees(m)
