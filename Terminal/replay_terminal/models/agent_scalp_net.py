"""Volatile-moment long scalp v2 (agent): predicts the 2-min +2% take-profit trade NET of retail fees (fwd_take_bp_120_t200_retail) from the 43 v1 features plus 7
cross-name panel features on scalp_net_2022 (3,000 events of 2020-22, step 15 s). Same learner and gating as v1 (agent_scalp_take). Plan: research/vol_scalp_model/PLAN.md v2."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="agent_scalp_net", name="Scalp v2: 2-min +2% take trade, net of retail fees (agent)", dataset="scalp_net_2022", target="fwd_take_bp_120_t200_retail", folds="year",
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
