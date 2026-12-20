"""Volatile-moment long scalp v4 CONTROL (agent): agent_scalp_mbo without the 14 Nasdaq-book features (v3's 50 only), same events and learner, so the
difference between the two is what the book adds. Plan: research/vol_scalp_model/PLAN.md v4."""
import numpy as np

from .base import model


class _Trees:
    def __init__(self, m):
        self.m = m

    def predict(self, X):
        return self.m.predict(np.asarray(X, dtype=float))


@model(id="agent_scalp_mbo0", name="Scalp v4 control: same events, no book features (agent)", dataset="scalp_mbo_2022", target="fwd_take_bp_120_t200_retail", folds="half",
       embargo_days=5, task="regression", min_train_rows=500, predict_through="2024-12-31",
       features=["spread_bps", "spread_tw{window_s=60}", "spread_widening", "agent_mid_vol", "book_imbalance{half_life_s=1}", "book_imbalance{half_life_s=10}", "microprice_tilt", "qi_persistent", "touch_depth.bid", "touch_depth.ask", "quote_age", "quote_refresh", "print_gap", "trades_per_min", "excitation_ratio", "burstiness_cv", "ret(mid, 5)", "ret(mid, 30)", "ret(mid, 120)", "ret(mid, 600)", "burst_magnitude", "rv_ratio", "effective_spread", "touch_share", "agent_rth_state.rth_gap", "agent_rth_state.dd", "agent_rth_state.vwap_dist", "agent_rth_state.since_hod_s", "price", "tod", "agent_tape_mix.odd_share", "agent_tape_mix.big_share", "jump_share", "luld_proximity.up", "luld_proximity.down", "dollar_volume", "drawdown", "roc_price", "rpct(agent_mid_vol, 1800)", "ret(mid, 60)", "rz(trades_per_min, 1800)", "rpct(price, 1800)", "rpct(spread_bps, 1800)", "agent_attention.share", "agent_attention.mult", "agent_attention.rank", "agent_attention.n", "agent_attention_flow.gain", "agent_attention_flow.gain_rank", "agent_attention_flow.tpm_accel"])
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
