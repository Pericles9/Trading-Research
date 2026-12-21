"""Bid absorption on the Nasdaq book (config/mbo_absorption.json): over a trailing window, Nasdaq fills of resting bids against the dollars that sat at the
Nasdaq best bid when the window opened, and whether that bid held. SIGNED flow from the exchange's own reported side against the same exchange's book (Cooper,
2026-12-20); never mixed with consolidated prints. NASDAQ ONLY, and blank on days the archive did not buy."""
import warnings

import numpy as np

from .base import S, Output, indicator

WINDOWS = (5, 10, 30)


def _outs():
    o = []
    for w in WINDOWS:
        o += [Output(f"r{w}", f"Nasdaq bid fills / best-bid $ at window start, {w} s"),
              Output(f"held{w}", f"1 if the Nasdaq best bid never went below its start, {w} s"),
              Output(f"broke{w}", f"1 if the Nasdaq best bid ended below its start, {w} s")]
    o += [Output("bq_start10", "shares at the Nasdaq best bid at the 10 s window start"),
          Output("book_ok", "1 if the Nasdaq book is valid (bid < ask) now and at the 10 s window start"),
          Output("nq_dev", "Nasdaq mid vs consolidated mid, bp"),
          Output("since_tau_s", "seconds since the event's +30% crossing (blank before it)"),
          Output("vol60", "std of 1 s consolidated mid log returns over 60 s, bp"),
          Output("nq_fill_usd", "Nasdaq displayed fills, both sides, $ in the last 1 s"),
          Output("cons_usd", "consolidated traded $, last 1 s"),
          Output("live", "1 where the day has a Nasdaq book (blank inside halts)")]
    return tuple(o)


@indicator(id="agent_mbo_absorption", name="Agent Nasdaq bid absorption", pane="sub", unit="", category="Agent", outputs=_outs())
def compute(feed, grid, p):
    """Every value as of u = g - lag. Window rows are those stamped in (u - w, u]; the window's start state is the last row at or before u - w."""
    m = feed.mbo
    n = len(grid)
    has = m.count(grid) > 0
    out = {}
    b_now, a_now = m.last("bid1", grid), m.last("ask1", grid)
    with np.errstate(invalid="ignore", divide="ignore"):
        for w in WINDOWS:
            g0 = grid - w * S
            b0, bq0 = m.last("bid1", g0), m.last("bq1", g0)
            usd0 = b0 * bq0
            fills = m.sum("fill_b", grid, window_ms=w * S)
            lo = m.min("bid1", grid, window_ms=w * S)
            ok = has & np.isfinite(b0) & (bq0 >= 100) & (usd0 > 0)
            out[f"r{w}"] = np.where(ok, fills / usd0, np.nan)
            low = np.fmin(lo, b_now)
            out[f"held{w}"] = np.where(ok & np.isfinite(b_now), (low >= b0 - 1e-9).astype(float), np.nan)
            out[f"broke{w}"] = np.where(ok & np.isfinite(b_now), (b_now < b0 - 1e-9).astype(float), np.nan)
            if w == 10:
                a0 = m.last("ask1", g0)
                out["bq_start10"] = np.where(has, bq0, np.nan)
                out["book_ok"] = np.where(has, ((b0 < a0) & (b_now < a_now)).astype(float), np.nan)
        cmid = feed.quotes.last("mid", grid, where="valid")
        out["nq_dev"] = np.where(has, ((b_now + a_now) / 2.0 / cmid - 1.0) * 1e4, np.nan)
        tau = feed.context.get("tau_ms")
        u = feed.u(grid)
        if tau is None or not np.isfinite(tau):
            out["since_tau_s"] = np.full(n, np.nan)
        else:
            out["since_tau_s"] = np.where(u >= tau, (u - tau) / 1000.0, np.nan)
        mids = np.vstack([np.log(feed.quotes.last("mid", grid - k * S, where="valid")) for k in range(61)])
        r = mids[:-1] - mids[1:]
        good = np.isfinite(r).sum(axis=0) >= 30
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            sd = np.nanstd(r, axis=0)
        out["vol60"] = np.where(good, sd * 1e4, np.nan)
        f = m.sum("fill_b", grid, window_ms=S) + m.sum("fill_a", grid, window_ms=S)
        out["nq_fill_usd"] = np.where(has, f, np.nan)
        out["cons_usd"] = feed.trades.sum("dollar", grid, window_ms=S)
        out["live"] = np.where(has, 1.0, np.nan)
    return {k: np.where(np.isfinite(v), v, np.nan) for k, v in out.items()}
