"""Nasdaq order-book state from Databento MBO (feed.mbo; _mbo.py): band imbalances, wall build / erosion, cancel and add intensity, order size, message rate,
and the Nasdaq mid against the consolidated mid. Unsigned: no output uses which side a fill was on. NASDAQ ONLY, and only on the days the archive bought (blank otherwise)."""
import numpy as np

from .base import S, Output, indicator


@indicator(id="agent_mbo", name="Agent Nasdaq book (MBO)", pane="sub", unit="", category="Agent",
           outputs=(Output("imb1", "bid-ask depth imbalance within 1%"), Output("imb2", "imbalance within 2%"), Output("imb5", "imbalance within 5%"),
                    Output("imbq", "imbalance of the best-level queues"), Output("ask_chg", "log ask depth (2%) now vs 60 s ago"),
                    Output("bid_chg", "log bid depth (2%) now vs 60 s ago"), Output("can_a", "ask cancels / ask depth (2%), 30 s"),
                    Output("can_b", "bid cancels / bid depth (2%), 30 s"), Output("add_a", "ask adds / ask depth (2%), 30 s"),
                    Output("add_b", "bid adds / bid depth (2%), 30 s"), Output("osz_a", "log mean ask order $ within 2%"),
                    Output("msg_rz", "log messages per s (10 s) minus its 30 min mean"), Output("depth", "log total depth within 2%"),
                    Output("nq_dev", "Nasdaq mid vs consolidated mid, bp")))
def compute(feed, grid, p):
    """Book columns as of g - lag (last row), flows summed over trailing windows of rows; blank where the day has no MBO."""
    m = feed.mbo
    last = lambda c, g=grid: m.last(c, g)
    db1, da1, db2, da2, db5, da5 = (last(c) for c in ("db1", "da1", "db2", "da2", "db5", "da5"))
    bq, aq, na2 = last("bq1"), last("aq1"), last("na2")
    b1, a1 = last("bid1"), last("ask1")
    w = 30 * S
    with np.errstate(invalid="ignore", divide="ignore"):
        imb = lambda b, a: (b - a) / (b + a)
        out = {"imb1": imb(db1, da1), "imb2": imb(db2, da2), "imb5": imb(db5, da5), "imbq": imb(bq, aq),
               "ask_chg": np.log((da2 + 1.0) / (last("da2", grid - 60 * S) + 1.0)), "bid_chg": np.log((db2 + 1.0) / (last("db2", grid - 60 * S) + 1.0)),
               "can_a": m.sum("can_a", grid, window_ms=w) / da2, "can_b": m.sum("can_b", grid, window_ms=w) / db2,
               "add_a": m.sum("add_a", grid, window_ms=w) / da2, "add_b": m.sum("add_b", grid, window_ms=w) / db2,
               "osz_a": np.log(da2 / na2), "depth": np.log(db2 + da2),
               "msg_rz": np.log1p(m.sum("msgs", grid, window_ms=10 * S) / 10.0) - np.log1p(m.sum("msgs", grid, window_ms=1800 * S) / 1800.0),
               "nq_dev": ((b1 + a1) / 2.0 / feed.quotes.last("mid", grid, where="valid") - 1.0) * 1e4}
    has = m.count(grid) > 0
    return {k: np.where(has & np.isfinite(v), v, np.nan) for k, v in out.items()}
