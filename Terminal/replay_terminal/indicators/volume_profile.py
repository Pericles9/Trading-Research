"""Running volume profile: the distribution of volume over price, its high-volume nodes (HVN), the POC, and the room to the next node in spreads.

`volume_profile` DRAWS the profile on the price chart: a histogram of volume per price bin along the right edge (bars of the top-`hvn_top`% bins in a brighter shade), a
dashed line and a faint band through every high-volume node across the chart, and a solid line at the POC (the most-traded bin). It is the profile as of the right edge of the
view (the clock in Replay), of the session so far, the regular session so far, or the last 30 / 60 minutes; halts are left out. The two lines over time (POC, the nearest HVN above the last
print, updated every minute) are kept as the indicator's outputs.

The Hawkes/OFI work's Phase M built a running profile from the event's ticks; high-volume nodes (HVN) were the buckets in the top 20% of the non-empty ones, and
the distance from the mid to the nearest HVN above it, in spreads, was a candidate feature (its rank correlation with outcomes was weak, rho +0.105). Here the
profile is the session's prints since 04:00 in log-price bins of `bin_pct` percent, updated every minute. `volume_profile` (over the price) draws the POC and the
nearest HVN above the last price; `hvn_clearance` (sub-pane) is (that HVN - last price) / spread, blank with no HVN above or no valid quote. Display only."""
import numpy as np

from .base import RTH_OPEN, S, Choice, Number, Output, Toggle, indicator, slot_start

STEP_MS = 60 * S


def _profile(feed, grid, p):
    """-> (lattice, poc price, nearest HVN price above the last print, last print price) at each minute, per session."""
    tr = feed.trades
    lat = feed.lattice(STEP_MS, for_grid=grid)
    n = len(lat)
    poc, hvn, last = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    if not n or not len(tr):
        return lat, poc, hvn, last
    t, px, sz = np.asarray(tr.t), np.asarray(tr.price, float), np.asarray(tr.size, float)
    w = p["bin_pct"] / 100.0
    ok = np.isfinite(px) & (px > 0)
    bins = np.where(ok, np.floor(np.log(np.where(ok, px, 1.0)) / w), 0).astype(np.int64)
    for slot in np.unique(lat.slot):
        sel = np.flatnonzero(lat.slot == slot)
        a, b = np.searchsorted(t, [slot, slot + 57_600_000.0], "left")
        if b <= a or not ok[a:b].any():
            continue
        lo_bin, hi_bin = bins[a:b][ok[a:b]].min(), bins[a:b][ok[a:b]].max()
        vol = np.zeros(hi_bin - lo_bin + 2)
        i0, have = a, False
        for k in sel:
            i1 = int(np.searchsorted(t, lat.u[k], "right"))
            if i1 > i0:                                                    # new prints this minute: update the profile and what is read from it
                m = ok[i0:i1]
                vol += np.bincount(bins[i0:i1][m] - lo_bin, weights=sz[i0:i1][m], minlength=vol.size)[: vol.size]
                i0 = i1
                if vol.max() > 0:
                    thr = np.percentile(vol[vol > 0], 100.0 - p["hvn_top"])
                    v_last, v_poc = px[i0 - 1], np.exp((int(vol.argmax()) + lo_bin + 0.5) * w)
                    cur = int(np.floor(np.log(v_last) / w)) - lo_bin
                    above = np.flatnonzero((vol >= thr) & (np.arange(vol.size) > cur))
                    v_hvn = np.exp((int(above[0]) + lo_bin + 0.5) * w) if above.size else np.nan
                    have = True
            if have:
                last[k], poc[k], hvn[k] = v_last, v_poc, v_hvn
    return lat, poc, hvn, last


_BIN = Number("bin_pct", "Price bin (% of price)", 0.5, min=0.1, max=5, step=0.1)
_TOP = Number("hvn_top", "High-volume node: top % of bins", 20, min=5, max=50, step=5)
_SPAN = Choice("span", "Profile of", "session", [("session", "the session so far (04:00 -)"), ("rth", "regular hours so far (09:30 -)"), ("30", "the last 30 minutes"), ("60", "the last 60 minutes")])


def profile_at(feed, u_grid, p):
    """The volume profile as of the grid time `u_grid` (rows stamped at or before u = u_grid - lag): per log-price bin of `bin_pct` percent, its price range and volume; the
    high-volume bins (top `hvn_top`% of the non-empty ones) merged into NODES (adjacent bins are one node); the POC. None when there is nothing to show."""
    tr = feed.trades
    u = float(u_grid) - feed.lag_ms
    slot = float(slot_start(u))
    if slot not in set(feed.sessions.tolist()) or not len(tr):
        return None
    t = np.asarray(tr.t)
    hi_i = int(np.searchsorted(t, u, "right"))
    lo_i = int(np.searchsorted(t, slot, "left"))
    if p["span"] == "rth":
        lo_i = max(lo_i, int(np.searchsorted(t, slot + RTH_OPEN, "left")))
    elif p["span"] in ("30", "60"):
        lo_i = max(lo_i, int(np.searchsorted(np.asarray(tr.ta), float(feed.active(u)) - int(p["span"]) * 60 * S, "right")))
    if hi_i <= lo_i:
        return None
    px, sz = np.asarray(tr.price, float)[lo_i:hi_i], np.asarray(tr.size, float)[lo_i:hi_i]
    ok = np.isfinite(px) & (px > 0) & np.isfinite(sz) & (sz > 0)
    if not ok.any():
        return None
    w = p["bin_pct"] / 100.0
    bins = np.floor(np.log(px[ok]) / w).astype(np.int64)
    b0 = int(bins.min())
    vol = np.bincount(bins - b0, weights=sz[ok])
    thr = np.percentile(vol[vol > 0], 100.0 - p["hvn_top"])
    hvn = (vol >= thr) & (vol > 0)
    idx = np.arange(vol.size)
    nodes = []
    for a_, b_ in _merge(*_runs(hvn)):                       # high-volume bins one empty bin apart are one node
        sl = slice(a_, b_ + 1)
        centre = np.exp((np.average(idx[sl] + b0 + 0.5, weights=vol[sl])) * w)
        nodes.append({"lo": float(np.exp((a_ + b0) * w)), "hi": float(np.exp((b_ + 1 + b0) * w)), "price": float(centre), "vol": float(vol[sl].sum())})
    poc = int(np.argmax(vol))
    return {"lo": np.exp((idx + b0) * w), "hi": np.exp((idx + b0 + 1) * w), "vol": vol, "hvn": hvn.astype(np.int8), "poc": poc, "nodes": nodes,
            "poc_price": float(np.exp((poc + b0 + 0.5) * w)), "total": float(vol.sum()), "n_prints": int(ok.sum()), "as_of_ms": u, "span": p["span"], "hvn_top": p["hvn_top"]}


def _merge(first, last, gap=1):
    """Join runs separated by at most `gap` bins."""
    out = []
    for a_, b_ in zip(first.tolist(), last.tolist()):
        if out and a_ - out[-1][1] <= gap + 1:
            out[-1][1] = b_
        else:
            out.append([a_, b_])
    return out


def _runs(mask):
    """(first, last) index of every run of True in a boolean array."""
    m = np.concatenate(([False], mask, [False]))
    d = np.diff(m.astype(np.int8))
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1


@indicator(id="volume_profile", selftest="light", name="Volume profile: distribution, HVN nodes, POC", pane="price", unit="$", color="#a0c0ff", category="Price path",
           outputs=(Output("poc", "POC"), Output("hvn", "next HVN above", dash=True)), profile=profile_at,
           params=(_BIN, _TOP, _SPAN, Toggle("show_profile", "Draw the distribution (bars at the right edge)", True), Toggle("show_nodes", "Draw the high-volume nodes (lines and bands)", True),
                   Number("width_pct", "Distribution width (% of the chart)", 22, min=8, max=60, step=2)))
def compute(feed, grid, p):
    """Price of the most-traded bin so far, and of the nearest high-volume bin above the last print (the lines over time); the chart carries the distribution itself."""
    lat, poc, hvn, _ = _profile(feed, grid, p)
    return {"poc": lat.at(poc, grid), "hvn": lat.at(hvn, grid)}


@indicator(id="hvn_clearance", selftest="light", name="Room to the next HVN (spreads)", pane="sub", unit="x spread", color="#90b0e0", category="Price path", zero_based=True,
           outputs=(Output("value", "(HVN - last) / spread"),), params=(_BIN, _TOP))
def compute_clear(feed, grid, p):
    """(nearest HVN above the last print - last print) / the latest valid spread."""
    lat, _, hvn, last = _profile(feed, grid, p)
    gap = lat.at(hvn - last, grid)
    spr = feed.quotes.last("spread", grid, where="valid")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(spr > 0, gap / spr, np.nan)


@indicator(id="poc_distance", selftest="light", name="Distance from the POC (%)", pane="sub", unit="%", color="#a0c0ff", category="Price path",
           outputs=(Output("value", "(last - POC) / last"),), levels=(0.0,), params=(_BIN, _TOP))
def compute_poc_dist(feed, grid, p):
    """How far the last print is from the price of the most volume so far, in percent of the print (positive: above it).

    The research's poc_distance_pct (Phase M burst feature). The POC is the volume profile's most-traded bin of the session so far, recomputed each minute."""
    lat, poc, _, last = _profile(feed, grid, p)
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"value": lat.at((last - poc) / last * 100.0, grid)}
