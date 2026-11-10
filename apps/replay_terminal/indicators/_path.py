"""Shared pieces of the price-path plug-ins (underscore: not a plug-in).

The chop-regime work measured every moment on the PATH SO FAR of its clock segment, cut into equal-share-volume buckets (`Stream.volume_path`): the
largest rise from a low to a later high (the leg), how much of it has been given back, and how efficient the path is. Here the range is a choice (the
session since 04:00, since 09:30, or the trailing 15 / 60 minutes) and the buckets are VWAPs of trade prints (the research preferred the quote midpoint
where it had one). A path needs at least `min_prints` prints; before that the plug-ins are blank."""
import numpy as np

from .base import RTH_OPEN, S, Choice, Int, Toggle

SPAN = ("session", "since 04:00"), ("rth", "since 09:30"), ("15", "last 15 min"), ("60", "last 60 min")


def span_param(default="session"):
    return Choice("span", "Path over", default, list(SPAN), doc="The prints the equal-volume path is built from, up to the clock.")


def buckets_param(default=32):
    return Int("buckets", "Equal-volume buckets", default, min=8, max=128)


def prints_param(default=64):
    return Int("min_prints", "Min prints", default, min=10, max=5000)


def guard_param(default=True):
    return Toggle("guard", "Ignore single-print spikes", default,
                  doc="Uses the median of the last three prints for the price (a lone bad print, as one 4-share print at $11.48 on a $6.63 stock, never shows).")


def path(feed, grid, p):
    """The equal-volume path for each grid time: dict from Stream.volume_path."""
    s = p["span"]
    kw = {"since": 0.0} if s == "session" else {"since": RTH_OPEN} if s == "rth" else {"window_ms": float(s) * 60 * S, "since": 0.0}
    return feed.trades.volume_path(grid, p["buckets"], min_prints=p["min_prints"], **kw)


def leg(vp):
    """Per grid time: the largest rise from a bucket to a later one on the log VWAP path. -> dict of arrays: rise (log), i_lo, i_hi, giveback, noise."""
    with np.errstate(invalid="ignore", divide="ignore"):
        lp = np.log(vp["vwap"])
        m, nb = lp.shape
        runmin = np.minimum.accumulate(lp, axis=1)
        rise = lp[:, 1:] - runmin[:, :-1]
        rmax = np.nanmax(np.where(np.isfinite(rise), rise, -np.inf), axis=1)
        rmax = np.where(np.isfinite(rmax), rmax, np.nan)
    ok = np.isfinite(rmax) & (rmax > 1e-9)
    i_hi = np.zeros(m, dtype=np.int64)
    i_lo = np.zeros(m, dtype=np.int64)
    noise = np.full(m, np.nan)
    gb = np.full(m, np.nan)
    for i in np.flatnonzero(ok):
        j = int(np.flatnonzero(rise[i] >= rmax[i] - 1e-9)[0]) + 1          # earliest bucket reaching the largest rise
        lo = int(np.flatnonzero(lp[i, :j] <= lp[i, :j].min() + 1e-9)[0])   # earliest low before it
        r = np.diff(lp[i])[lo:j]
        i_hi[i], i_lo[i] = j, lo
        noise[i] = float(np.sqrt((r * r).sum()))
        last = vp["last"][i]
        if last > 0:
            gb[i] = (lp[i, j] - np.log(last)) / (lp[i, j] - lp[i, lo])
    return {"rise": np.where(ok, rmax, np.nan), "i_lo": i_lo, "i_hi": i_hi, "giveback": np.where(ok, gb, np.nan), "noise": np.where(ok, noise, np.nan), "ok": ok}
