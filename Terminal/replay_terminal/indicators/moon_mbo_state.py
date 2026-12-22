"""moon_mbo day state + Nasdaq signed flow (moonshot search, 2026-12-21). Day state from the consolidated mid (valid quotes, spread < 15%) since 04:00 of the
event day: run-up from the day's low, drawdown from the day's high, seconds since that high, 300 s return. Nasdaq book (feed.mbo, NASDAQ ONLY, exchange-reported
fill side against its own book): bid absorption (Nasdaq fills of resting bids over 10 s / $ within 1% on the bid at the window start, counted only when the
Nasdaq best bid did not fall over the window), the mirror on the ask, and the Nasdaq buy-aggressor imbalance over 30 s. Every value as of u = g - lag."""
import numpy as np

from .base import S, Output, indicator


@indicator(id="moon_mbo_state", name="moon_mbo day state + Nasdaq flow", pane="sub", unit="", category="Agent",
           outputs=(Output("ru_lod", "consolidated mid vs its low since 04:00, bp"), Output("dd_hod", "consolidated mid vs its high since 04:00, bp (<= 0)"),
                    Output("hod_age", "seconds since the mid's high since 04:00"), Output("ret300", "consolidated mid return over 300 s, bp"),
                    Output("absorb_b10", "Nasdaq bid fills 10 s / Nasdaq bid $ within 1% at window start, 0 if the Nasdaq bid fell"),
                    Output("absorb_a10", "Nasdaq ask fills 10 s / Nasdaq ask $ within 1% at window start, 0 if the Nasdaq ask rose"),
                    Output("tsi30", "Nasdaq (ask fills - bid fills) / (sum), 30 s"), Output("since_tau", "seconds since the +30% crossing (blank before)")))
def compute(feed, grid, p):
    q = feed.quotes
    n = len(grid)
    good = q.valid.astype(bool) & (np.nan_to_num(q.spread_bps, nan=1e9) < 1500.0)
    out = {}
    with np.errstate(invalid="ignore", divide="ignore"):
        mid = q.last("mid", grid, where=good)
        hi = q.max("mid", grid, where=good)
        lo = q.min("mid", grid, where=good)
        out["ru_lod"] = (mid / lo - 1.0) * 1e4
        out["dd_hod"] = (mid / hi - 1.0) * 1e4
        # time of the high: the last good row whose mid equals the running high, found per grid point by a causal running max over rows
        t = q.t
        mv = np.where(good, q.mid, -np.inf)
        ss = feed.session_start(grid)
        import pandas as pd
        sess = np.sort(np.asarray(list(feed.sessions), dtype=float)) if len(feed.sessions) else np.zeros(1)
        sid = np.searchsorted(sess, t, side="right") - 1
        run = pd.Series(mv).groupby(sid).cummax().values
        idx = np.where((mv >= run) & np.isfinite(mv), np.arange(len(t)), -1)
        last_hi = pd.Series(idx).groupby(sid).cummax().values
        thi = np.where(last_hi >= 0, t[np.clip(last_hi, 0, None)], np.nan) if len(t) else np.zeros(0)
        u = feed.u(grid)
        j = np.searchsorted(t, u, side="right") - 1
        th = np.where(j >= 0, thi[np.clip(j, 0, None)], np.nan) if len(t) else np.full(n, np.nan)
        th = np.where(th >= ss, th, np.nan)
        out["hod_age"] = (u - th) / 1000.0
        out["ret300"] = (mid / q.last("mid", grid - 300 * S, where=good) - 1.0) * 1e4
        m = feed.mbo
        has = m.count(grid) > 0
        g0 = grid - 10 * S
        b0, a0 = m.last("bid1", g0), m.last("ask1", g0)
        db0, da0 = m.last("db1", g0), m.last("da1", g0)
        fb, fa = m.sum("fill_b", grid, window_ms=10 * S), m.sum("fill_a", grid, window_ms=10 * S)
        bmin = np.fmin(m.min("bid1", grid, window_ms=10 * S), m.last("bid1", grid))
        amax = np.fmax(m.max("ask1", grid, window_ms=10 * S), m.last("ask1", grid))
        out["absorb_b10"] = np.where(has & np.isfinite(b0), np.where(bmin >= b0 - 1e-9, fb / (db0 + 1.0), 0.0), np.nan)
        out["absorb_a10"] = np.where(has & np.isfinite(a0), np.where(amax <= a0 + 1e-9, fa / (da0 + 1.0), 0.0), np.nan)
        fa30, fb30 = m.sum("fill_a", grid, window_ms=30 * S), m.sum("fill_b", grid, window_ms=30 * S)
        out["tsi30"] = np.where(has, (fa30 - fb30) / (fa30 + fb30), np.nan)
        tau = feed.context.get("tau_ms")
        if tau is None or not np.isfinite(tau):
            out["since_tau"] = np.full(n, np.nan)
        else:
            out["since_tau"] = np.where(u >= tau, (u - tau) / 1000.0, np.nan)
    return {k: np.where(np.isfinite(v), v, np.nan) for k, v in out.items()}
