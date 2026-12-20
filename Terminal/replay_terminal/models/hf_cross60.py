"""HF microstructure: 60 s crossing return (agent). Multivariate ceiling check for the active-HF screen: can any combination of the 38 quote/print state features (no trade
signing) pick 5 s decision points whose buy-at-ask / sell-at-bid return over 60 s is positive? Gradient-boosted trees, trained only on gated rows (rth_gap >= 30, 09:36-15:45),
target winsorised at 1/99%, every 3rd row to limit autocorrelation and cost. Univariate deciles found no positive cell (hf_micro_2022)."""
import numpy as np

from .base import model


class _Gated:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="hf_cross60", name="HF microstructure: 60 s crossing return (agent)", dataset="hf_micro_2022", target="fwd_cross_bp_60", folds="year", embargo_days=5,
       task="regression", min_train_rows=500)
def fit(X, y, info):
    """Gated rows only, every 3rd, winsorised target; HistGradientBoosting with conservative depth."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = (X[:, 24] >= 30) & (X[:, 29] >= 5.6) & (X[:, 29] <= 11.75) & np.isfinite(y)
    idx = np.flatnonzero(ok)[::3]
    Xt, yt = X[idx], y[idx]
    lo, hi = np.percentile(yt, [1, 99])
    yt = np.clip(yt, lo, hi)
    m = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=500, l2_regularization=1.0,
                                      random_state=info["seed"]).fit(Xt, yt)
    return _Gated(m)
