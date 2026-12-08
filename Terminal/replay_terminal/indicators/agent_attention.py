"""Scanner attention: this name's share of the dollar flow across the day's momentum-name panel over a trailing window, as a share, as a multiple of an equal
share (share x names), and as a rank among the other names; plus the absolute levels (own $/min, whole-panel $/min, and the panel against the prior session's
regular-hours level) used as attention floors. The panel is the other momentum names of the day, each only from when its selection was knowable (post-event
names from 04:00, event-day names from their +30% crossing), so every cross-name value is conditional on the archive's selection (A13). Own flow is this
name's own prints; the panel's are 1-second bars (lag <= 1 s)."""
import numpy as np

from .base import DAY_MS, RTH_CLOSE, RTH_OPEN, S, Number, Output, indicator


@indicator(id="agent_attention", name="Agent scanner attention (share of panel $)", pane="sub", unit="", color="#f0a35e", category="Agent",
           outputs=(Output("share", "own $ / (own + panel $) over the window"),
                    Output("mult", "share x names (1 = an equal share)"),
                    Output("rank", "share of other names with less $ in the window (0-1)"),
                    Output("n", "other names in the panel"),
                    Output("own_dpm", "own $ per minute over the window"),
                    Output("panel_dpm", "own + panel $ per minute over the window"),
                    Output("panel_rel", "panel $/min now / the prior session's mean regular-hours panel $/min")),
           sessions_back=1,
           params=(Number("window_s", "Window (s)", 300, min=10, max=3600, step=10),))
def compute(feed, grid, p):
    """Own $ and every other panel name's $ over the trailing window, as of g - lag; share, equal-share multiple, rank, panel size, own and total $/min, and the panel vs the prior session."""
    m = feed.market
    w = p["window_s"] * S
    own = feed.trades.sum("dollar", grid, window_ms=w)
    mat = m.matrix("dollar", grid, window_ms=w, include_self=False)
    av = m.available(grid)
    if mat.shape[1]:
        fin = np.isfinite(mat)
        k = fin.sum(axis=1).astype(np.float64)
        others = np.where(fin, mat, 0.0).sum(axis=1)
        below = (fin & (np.where(fin, mat, np.inf) < own[:, None])).sum(axis=1).astype(np.float64)
    else:
        k = np.zeros(len(grid))
        others = np.zeros(len(grid))
        below = np.zeros(len(grid))
    tot = own + others
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(tot > 0, own / tot, np.nan)
        mult = share * (k + 1.0)
        rank = np.where(k > 0, below / np.maximum(k, 1.0), np.nan)
    per_min = p["window_s"] / 60.0
    own_dpm = own / per_min
    panel_dpm = tot / per_min
    for a in (share, mult, rank, panel_dpm):
        a[~av] = np.nan
    # Market-wide attention against its own recent normal: the prior session's regular-hours panel $ per minute (entirely in the past at every u).
    g_prev = feed.session_start(grid) - DAY_MS + RTH_CLOSE + feed.lag_ms
    prev_tot = m.reduce("dollar", g_prev, how="sum", window_ms=float(RTH_CLOSE - RTH_OPEN), include_self=False)
    with np.errstate(invalid="ignore", divide="ignore"):
        prev_dpm = prev_tot / ((RTH_CLOSE - RTH_OPEN) / 60000.0)
        panel_rel = np.where(prev_dpm > 0, (others / per_min) / prev_dpm, np.nan)
    panel_rel[~av] = np.nan
    kk = k.copy()
    kk[~av] = np.nan
    return {"share": share, "mult": mult, "rank": rank, "n": kk, "own_dpm": own_dpm, "panel_dpm": panel_dpm, "panel_rel": panel_rel}
