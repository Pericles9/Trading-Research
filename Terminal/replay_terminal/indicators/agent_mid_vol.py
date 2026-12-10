"""Mid volatility, one-minute scale: the standard deviation of one-second log changes of the valid quote midpoint over the trailing window, times sqrt(60).
It is the volatility the passive-liquidity study scaled its bids by (research/agent_passive_liquidity/PREREG.md, 'Entry order': sigma). A fraction, not bp (0.01 = 1% per minute).
Blank until the window holds at least 40% of its seconds with a valid midpoint on both ends."""
import numpy as np

from .base import Number, Output, indicator


@indicator(id="agent_mid_vol", name="Mid volatility, 1-minute (fraction)", pane="sub", unit="fraction / min", color="#7aa6d8", category="Agent", zero_based=True,
           outputs=(Output("value", "sigma"),), params=(Number("window_s", "Window (s)", 300, min=30, max=3600),))
def compute(feed, grid, p):
    """std of 1 s log mid changes over the trailing window, x sqrt(60), on a 1 s lattice (zoom-free), read back at the grid."""
    lat = feed.lattice(1000.0, for_grid=grid)
    if not lat.grid.size:
        return np.full(np.asarray(grid).size, np.nan)
    mid = np.asarray(feed.quotes.last("mid", lat.grid, where="valid"), dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        lm = np.log(mid)
    dl = np.diff(lm, prepend=np.nan)
    same = np.concatenate([[False], np.asarray(lat.slot)[1:] == np.asarray(lat.slot)[:-1]])
    dl = np.where(same, dl, np.nan)                                  # no change across a session boundary
    ok = np.isfinite(dl)
    x = np.where(ok, dl, 0.0)
    w = int(round(p["window_s"]))
    c0 = np.concatenate([[0.0], np.cumsum(ok)])
    c1 = np.concatenate([[0.0], np.cumsum(x)])
    c2 = np.concatenate([[0.0], np.cumsum(x * x)])
    i = np.arange(1, dl.size + 1)
    j = np.maximum(i - w, 0)
    n = c0[i] - c0[j]
    s1, s2 = c1[i] - c1[j], c2[i] - c2[j]
    with np.errstate(invalid="ignore", divide="ignore"):
        var = np.maximum(s2 / w - (s1 / w) ** 2, 0.0)
        sig = np.sqrt(var) * np.sqrt(60.0)
    sig = np.where((n >= 0.4 * w) & (i >= w), sig, np.nan)
    same_session_window = np.concatenate([np.zeros(min(w, dl.size), bool), np.asarray(lat.slot)[w:] == np.asarray(lat.slot)[:-w]]) if dl.size > w else np.zeros(dl.size, bool)
    sig = np.where(same_session_window, sig, np.nan)
    return lat.at(sig, grid)
