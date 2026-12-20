"""Participation: dollar volume of the trailing window over the average regular-hours block of the earlier sessions.

The fundamental-exploration / exit-overlay work called participation "live" when the trailing 10-minute dollar volume reached C = 3 times B_e, the
mean dollar volume per 10-minute regular-hours block (39 per day) over the prior sessions. Here B_e is that mean over up to three earlier sessions
of the chart, and the line is the trailing window's dollar volume (scaled to a 10-minute block) over B_e. The faint line is 3."""
import numpy as np

from .base import DAY_MS, RTH_CLOSE, RTH_OPEN, S, Int, Output, indicator, slot_start, Overlay


@indicator(id="participation_block", overlays=(Overlay("value", "up", 3.0, "participation live (3x B_e)", "#4cc0e0"),), name="Participation: $ volume vs average RTH block", pane="sub", unit="x", color="#4cc0e0", category="Participation",
           outputs=(Output("value", "x B_e"),), levels=(1, 3), zero_based=True, sessions_back=3,
           params=(Int("window_min", "Window (minutes)", 10, min=1, max=60),))
def compute(feed, grid, p):
    """(dollars in the trailing window, scaled to 10 minutes) / (mean dollars per 10-minute RTH block of the earlier sessions)."""
    tr = feed.trades
    w = p["window_min"] * 60 * S
    now = tr.sum("dollar", grid, window_ms=w) * (10.0 / p["window_min"])
    ss = slot_start(np.asarray(grid) - feed.lag_ms)
    days = []
    for j in (1, 2, 3):                                                          # each earlier session's regular-hours dollars, at its 16:00
        g = ss - j * DAY_MS + RTH_CLOSE + feed.lag_ms
        days.append(tr.sum("dollar", g, since=RTH_OPEN))
    base = np.vstack(days)
    with np.errstate(invalid="ignore", divide="ignore"):
        n = np.isfinite(base).sum(axis=0)
        be = np.where(n > 0, np.nansum(base, axis=0) / np.maximum(n, 1) / 39.0, np.nan)
        return np.where(be > 0, now / be, np.nan)
