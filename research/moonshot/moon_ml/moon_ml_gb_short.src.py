"""moon_ml (moonshot 2026-12-21): gradient-boosted short edge, 5-minute short round trip net of retail fees (target fwd_short_cross_bp_300_retail), on consolidated-tape signed
flow (Lee-Ready, tick rule, NBBO OFI at 10/60/300 s) plus book, price-path and state features (dataset moon_ml_flow_2022: 2,000 sampled 2020-22 events, 20 s RTH
rows). Half-year walk-forward, ticker-blocked folds by the harness; predicts through 2024 from 2020-22 training rows only (2023-24 is the confirmation slice)."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="moon_ml_gb_short", name="moon_ml GB short 5-min edge (agent)", dataset="moon_ml_flow_2022", target="fwd_short_cross_bp_300_retail", folds="half",
       embargo_days=5, task="regression", min_train_rows=20000, allow_nan=True, predict_through="2024-12-31")
def fit(X, y, info):
    """Finite target, winsorised 1-99%; HistGradientBoosting (handles NaN), conservative leaves."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(y)
    Xt, yt = X[ok], y[ok]
    lo, hi = np.percentile(yt, [1, 99])
    yt = np.clip(yt, lo, hi)
    m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=1000, l2_regularization=1.0,
                                      random_state=info["seed"]).fit(Xt, yt)
    return _Trees(m)
