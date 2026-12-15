"""Volatile-moment long scalp v3 (agent): v2 (agent_scalp_net) trained on every 2020-22 event (scalp_all_2022, step 36 s), on all gated rows, half-year folds.
Target fwd_take_bp_120_t200_retail: the 2-min +2% take trade net of retail fees. Plan: research/vol_scalp_model/PLAN.md v3."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="agent_scalp_all", name="Scalp v3: 2-min +2% take trade net of fees, all 2020-22 events (agent)", dataset="scalp_all_2022", target="fwd_take_bp_120_t200_retail", folds="half",
       embargo_days=5, task="regression", min_train_rows=500, predict_through="2024-12-31")
def fit(X, y, info):
    """Gated rows only, all rows, winsorised target; HistGradientBoosting with conservative depth."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = (X[:, 24] >= 30) & (X[:, 29] >= 5.6) & (X[:, 29] <= 11.75) & (X[:, 28] >= 1.0) & np.isfinite(y)
    idx = np.flatnonzero(ok)[::1]
    Xt, yt = X[idx], y[idx]
    lo, hi = np.percentile(yt, [1, 99])
    yt = np.clip(yt, lo, hi)
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0,
                                      random_state=info["seed"]).fit(Xt, yt)
    return _Trees(m)
