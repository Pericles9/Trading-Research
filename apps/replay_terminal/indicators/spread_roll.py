"""Rolling spread: mean quoted spread, in basis points of the mid, over the trailing window.

This is the QUOTED spread, a description of the book. The research standard for costs is the effective spread (cross the
spread); this pane is for seeing when the book is wide or tight, not for pricing a trade.
Only quotes with 0 < bid <= ask count. Two prefix sums over the quotes the Feed holds (spread bps and a valid flag) indexed
by `feed.n_quotes`, so the value at t uses only quotes stamped at or before t - lag."""
import numpy as np

from .base import Indicator, Param


class RollingSpread(Indicator):
    def compute(self, feed, grid_ms, p):
        g = np.asarray(grid_ms, dtype=np.float64)
        out = np.full(len(g), np.nan)
        if feed.qt.size == 0:
            return out
        w = float(p["window_s"]) * 1000.0
        bid, ask = feed.bid.astype(np.float64), feed.ask.astype(np.float64)
        ok = (bid > 0) & (ask >= bid)
        mid = np.where(ok, (bid + ask) / 2.0, 1.0)
        bps = np.where(ok, (ask - bid) / mid * 1e4, 0.0)
        cb = np.concatenate(([0.0], np.cumsum(bps)))
        cn = np.concatenate(([0.0], np.cumsum(ok.astype(np.float64))))
        a, b = feed.n_quotes(g), feed.n_quotes(g - w)
        n = cn[a] - cn[b]
        m = n > 0
        out[m] = (cb[a] - cb[b])[m] / n[m]
        return out


INDICATOR = RollingSpread(
    id="spread_roll", name="Rolling spread (bps)", pane="sub", unit="bps", color="#d97bf2",
    params=(Param("window_s", "Window (seconds)", 60, min=5, max=3600),),
    doc="Mean quoted spread in bps of the mid over the trailing window (quotes with 0 < bid <= ask only).")
