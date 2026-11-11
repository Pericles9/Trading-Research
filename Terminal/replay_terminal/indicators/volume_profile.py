"""Running volume profile: the price of most volume so far (POC), the nearest high-volume node above the price, and the room to it in spreads.

The Hawkes/OFI work's Phase M built a running profile from the event's ticks; high-volume nodes (HVN) were the buckets in the top 20% of the non-empty ones, and
the distance from the mid to the nearest HVN above it, in spreads, was a candidate feature (its rank correlation with outcomes was weak, rho +0.105). Here the
profile is the session's prints since 04:00 in log-price bins of `bin_pct` percent, updated every minute. `volume_profile` (over the price) draws the POC and the
nearest HVN above the last price; `hvn_clearance` (sub-pane) is (that HVN - last price) / spread, blank with no HVN above or no valid quote. Display only."""
import numpy as np

from .base import S, Number, Output, indicator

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
                    thr = np.percentile(vol[vol > 0], 80.0)
                    v_last, v_poc = px[i0 - 1], np.exp((int(vol.argmax()) + lo_bin + 0.5) * w)
                    cur = int(np.floor(np.log(v_last) / w)) - lo_bin
                    above = np.flatnonzero((vol >= thr) & (np.arange(vol.size) > cur))
                    v_hvn = np.exp((int(above[0]) + lo_bin + 0.5) * w) if above.size else np.nan
                    have = True
            if have:
                last[k], poc[k], hvn[k] = v_last, v_poc, v_hvn
    return lat, poc, hvn, last


_BIN = Number("bin_pct", "Price bin (% of price)", 0.5, min=0.1, max=5, step=0.1)


@indicator(id="volume_profile", selftest="light", name="Volume profile: POC and next HVN above", pane="price", unit="$", color="#a0c0ff", category="Price path",
           outputs=(Output("poc", "POC"), Output("hvn", "next HVN above", dash=True)), params=(_BIN,))
def compute(feed, grid, p):
    """Price of the most-traded bin so far, and of the nearest top-20% bin above the last print."""
    lat, poc, hvn, _ = _profile(feed, grid, p)
    return {"poc": lat.at(poc, grid), "hvn": lat.at(hvn, grid)}


@indicator(id="hvn_clearance", selftest="light", name="Room to the next HVN (spreads)", pane="sub", unit="x spread", color="#90b0e0", category="Price path", zero_based=True,
           outputs=(Output("value", "(HVN - last) / spread"),), params=(_BIN,))
def compute_clear(feed, grid, p):
    """(nearest HVN above the last print - last print) / the latest valid spread."""
    lat, _, hvn, last = _profile(feed, grid, p)
    gap = lat.at(hvn - last, grid)
    spr = feed.quotes.last("spread", grid, where="valid")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(spr > 0, gap / spr, np.nan)
