"""moon_ml (moonshot 2026-12-21): gradient-boosted forecast of the 5-minute MID move (fwd_mid_bp_300, gross, both directions) from consolidated-tape signed flow
(Lee-Ready, tick rule, NBBO OFI at 10/60/300 s) plus book, price-path and state features. Dataset moon_ml_flow_2023 (1,500 sampled 2023 events, 20 s RTH rows).
Quarter walk-forward, ticker-blocked folds chosen by the harness; predict_through 2024-12-31, so every 2024 prediction comes from a fit on 2023 rows only
(2024 = the confirmation slice; 2020-22 tick folders are not on disk). Trained on rows with price >= $1 and rth_gap >= 30% (x32, x31)."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="moon_ml_gb_mid", name="moon_ml GB 5-min mid forecast (agent)", dataset="moon_ml_flow_2023", target="fwd_mid_bp_300", folds="quarter",
       embargo_days=5, task="regression", min_train_rows=20000, allow_nan=True, predict_through="2024-12-31")
def fit(X, y, info):
    """Rows with price >= 1 and rth_gap >= 30 and a finite target; target winsorised 1-99%; HistGradientBoosting (NaN-aware)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(y) & (X[:, 32] >= 1.0) & (X[:, 31] >= 30.0)
    Xt, yt = X[ok], y[ok]
    lo, hi = np.percentile(yt, [1, 99])
    yt = np.clip(yt, lo, hi)
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0,
                                      random_state=info["seed"]).fit(Xt, yt)
    return _Trees(m)
