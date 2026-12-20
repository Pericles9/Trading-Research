"""Price levels in the Nasdaq order book (feed.mbo level columns, _mbo.py v3): how far the nearest round price is, what rests on it, how much resting ask $ lies between
the touch and it (in units of the last minute's traded $, so 'how long the tape needs to clear the path'), and the largest wall each side. Distances are against the
consolidated mid, so a Nasdaq book that sits away from the NBBO is flagged by `qdev` rather than hidden. Unsigned. NASDAQ ONLY, and only on days the archive bought."""
import numpy as np

from .base import S, Number, Output, indicator


@indicator(id="agent_mbo_levels", name="Agent book levels: round number, walls, path (MBO)", pane="sub", unit="bp / x", category="Agent",
           outputs=(Output("rd_bp", "bp from the consolidated mid up to the round price above the Nasdaq ask"),
                    Output("r_usd", "$ resting exactly on that round price"),
                    Output("path_x", "ask $ between the touch and the round price, in units of the last minute's traded $"),
                    Output("wall_bp", "bp up to the largest ask $ level within 3%"),
                    Output("wall_x", "that wall's $, in units of the last minute's traded $"),
                    Output("sup_bp", "bp down to the largest bid $ level within 3%"),
                    Output("sup_x", "that bid wall's $, in units of the last minute's traded $"),
                    Output("near_bp", "bp to the nearest round price either side (arrival distance)"),
                    Output("qdev", "Nasdaq mid vs consolidated mid, bp")),
           params=(Number("flow_s", "Traded-$ window (s)", 60, min=10, max=600),))
def compute(feed, grid, p):
    m = feed.mbo
    last = lambda c: m.last(c, grid)
    mid = feed.quotes.last("mid", grid, where="valid")
    flow = feed.trades.sum("dollar", grid, window_ms=p["flow_s"] * S)
    b1, a1 = last("bid1"), last("ask1")
    ar, br, aw, bw = last("ar_px"), last("br_px"), last("awall_px"), last("bwall_px")
    with np.errstate(invalid="ignore", divide="ignore"):
        up = (ar / mid - 1.0) * 1e4
        dn = (1.0 - br / mid) * 1e4
        out = {"rd_bp": up, "r_usd": last("ar_usd"), "path_x": last("ar_path") / flow,
               "wall_bp": (aw / mid - 1.0) * 1e4, "wall_x": last("awall_usd") / flow,
               "sup_bp": (1.0 - bw / mid) * 1e4, "sup_x": last("bwall_usd") / flow,
               "near_bp": np.fmin(np.abs(up), np.abs(dn)),
               "qdev": ((b1 + a1) / 2.0 / mid - 1.0) * 1e4}
    has = m.count(grid) > 0
    return {k: np.where(has & np.isfinite(v), v, np.nan) for k, v in out.items()}
