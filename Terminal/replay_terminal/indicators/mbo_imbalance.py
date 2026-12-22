"""Nasdaq order imbalance as config/imbalance_when_where.json defines it, and the leg state of legs.py. It predicts the next second to five minutes but never by more than the spread
(results/databento_mbo/imbalance/REPORT.md). NASDAQ ONLY: the exchange's own reported side against its own book; blank on days the archive did not buy."""
import numpy as np

from .. import legs as LG
from .base import S, Number, Output, indicator

STRONG = 0.6
KINDS = ("add", "pull", "move", "fill")


def _ratio(a, b):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(b > 0, a / b, np.nan)


@indicator(id="mbo_imbalance", name="Nasdaq order imbalance", pane="sub", unit="", category="Agent",
           params=(Number("shift_s", "Read the signal this many seconds earlier (a control; 0 = now)", 0, min=0, max=7200),),
           outputs=(Output("take10", "net buying, last 10 s: (asks lifted - bids hit) / both"), Output("flow60", "order flow, last 60 s: placed minus pulled, moved and filled, bids against asks"),
                    Output("depth", "resting bids against asks within 1%"), Output("agree", "1 all three strongly buying, -1 all three strongly selling, else 0"),
                    Output("phase", "0 none, 1 leg up, 2 pause, 3 pullback (legs.py, 08:00-16:00)")))
def compute(feed, grid, p):
    """Every value as of u = g - lag - shift, from rows stamped at or before it."""
    m = feed.orders
    g = grid - p["shift_s"] * S
    w = lambda c, s: m.sum(c, g, window_ms=s * S)
    has = (m.count(g) > 0) & (feed.time_of_day(grid) >= p["shift_s"] * S)      # an earlier reading never reaches into the night before
    a, b = w("fill_a", 10), w("fill_b", 10)
    take = _ratio(a - b, a + b)
    x = {s: [w(f"{k}_{s}", 60) for k in KINDS] for s in "ba"}
    net = {s: v[0] - v[1] - v[2] - v[3] for s, v in x.items()}
    flow = _ratio(net["b"] - net["a"], sum(x["b"]) + sum(x["a"]))
    db, da = m.last("dep_b", g), m.last("dep_a", g)
    depth = _ratio(db - da, db + da)
    with np.errstate(invalid="ignore"):
        agree = np.where((take > STRONG) & (flow > STRONG) & (depth > STRONG), 1.0, np.where((take <= -STRONG) & (flow <= -STRONG) & (depth <= -STRONG), -1.0, 0.0))
    u = feed.u(grid) - p["shift_s"] * S
    day0 = float(feed.sessions[-1]) if len(feed.sessions) else 0.0
    phase = np.full(len(grid), np.nan)
    t = m.t - day0
    if t.size and u.size:
        end = int(min(max(np.floor((float(np.max(u)) - day0) / 1000.0), LG.START_S), LG.END_S))      # to the last decision, not the last row: a quiet minute still ends a leg
        s, mid = LG.grid_mid(t, m.col("bid"), m.col("ask"), LG.START_S, end, LG.PARAMS["max_spread"])
        state = LG.run(mid)[0]
        j = np.floor((u - day0) / 1000.0).astype(np.int64) - LG.START_S
        ok = (j >= 0) & (j <= LG.END_S - LG.START_S)
        phase[ok] = state[np.minimum(j[ok], state.size - 1)]
    return {"take10": np.where(has, take, np.nan), "flow60": np.where(has, flow, np.nan), "depth": np.where(has, depth, np.nan), "agree": np.where(has, agree, np.nan), "phase": np.where(has, phase, np.nan)}
