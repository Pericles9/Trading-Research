"""Volatile-moment long scalp v4 (agent): v3's learner on the MBO-covered 2020-22 events (scalp_mbo_2022), all 64 features = v3's 50 + 14 agent_mbo
Nasdaq-book features. Target fwd_take_bp_120_t200_retail. Compared with agent_scalp_mbo0 (same events, v3's 50 only). Plan: research/vol_scalp_model/PLAN.md v4."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="agent_scalp_mbo", name="Scalp v4: 2-min +2% take net of fees, with the Nasdaq book (agent)", dataset="scalp_mbo_2022", target="fwd_take_bp_120_t200_retail", folds="half",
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
