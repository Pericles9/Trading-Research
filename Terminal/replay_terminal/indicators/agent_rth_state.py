"""Regular-hours state: the regular-hours high so far against the prior close (the archive selects days whose regular-hours high reached +30%, so an entry is free
of that selection only once this is already >= 30), the last price's distance below that high, its distance from the regular-hours VWAP, and the seconds since
the high was last raised. Highs are confirmed: a 1-second sample counts only at the lower of itself and the sample before, so one stray print cannot set a high.
NaN before 09:30 and after 16:00."""
import numpy as np

from .base import RTH_CLOSE, RTH_OPEN, S, Output, indicator


@indicator(id="agent_rth_state", name="Agent RTH state (selection gate, HOD, VWAP)", pane="sub", unit="% / s", color="#8fd16a", category="Agent",
           selftest="light",
           outputs=(Output("rth_gap", "RTH high so far vs prior close, %"),
                    Output("dd", "last vs RTH high, % (<= 0)"),
                    Output("vwap_dist", "last vs RTH VWAP, %"),
                    Output("since_hod_s", "seconds since the RTH high was raised")))
def compute(feed, grid, p):
    """1-second lattice of last prices in the regular session; confirmed running high, its age; RTH VWAP from the prints."""
    out = {k: np.full(len(grid), np.nan) for k in ("rth_gap", "dd", "vwap_dist", "since_hod_s")}
    pc = feed.context.get("prior_close") if hasattr(feed, "context") and feed.context else None
    lat = feed.lattice(1 * S, for_grid=grid)
    if not len(lat):
        return out
    px = feed.trades.last("price", lat.grid)
    tod = lat.u - lat.slot
    n = len(lat)
    hi = np.full(n, np.nan)
    age = np.full(n, np.nan)
    h, t_h, prev, slot = np.nan, np.nan, np.nan, None
    for i in range(n):
        if lat.slot[i] != slot:
            h, t_h, prev, slot = np.nan, np.nan, np.nan, lat.slot[i]
        if tod[i] < RTH_OPEN or tod[i] > RTH_CLOSE:
            prev = np.nan
            continue
        p_i = px[i]
        if np.isfinite(p_i) and np.isfinite(prev):
            c = min(p_i, prev)
            if not np.isfinite(h) or c > h:
                h, t_h = c, lat.u[i]
        prev = p_i if np.isfinite(p_i) else prev
        hi[i] = h
        age[i] = (lat.u[i] - t_h) / 1000.0 if np.isfinite(t_h) else np.nan
    hi_g = lat.at(hi, grid)
    age_g = lat.at(age, grid)
    last = feed.trades.last("price", grid)
    vw = feed.trades.mean("price", grid, since=RTH_OPEN, weights="size")
    tod_g = feed.time_of_day(grid)
    in_rth = (tod_g >= RTH_OPEN) & (tod_g <= RTH_CLOSE)
    with np.errstate(invalid="ignore", divide="ignore"):
        if pc and np.isfinite(pc) and pc > 0:
            out["rth_gap"] = np.where(in_rth, 100.0 * (hi_g / pc - 1.0), np.nan)
        out["dd"] = np.where(in_rth, np.minimum(100.0 * (last / hi_g - 1.0), 0.0), np.nan)
        out["vwap_dist"] = np.where(in_rth, 100.0 * (last / vw - 1.0), np.nan)
        out["since_hod_s"] = np.where(in_rth, age_g, np.nan)
    return out
