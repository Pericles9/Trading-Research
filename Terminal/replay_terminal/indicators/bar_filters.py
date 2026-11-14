"""Filters from the research's `Signal Processor`, run on time bars: a Kalman level-and-drift filter, CUSUM, and fractional differencing.

Display versions. The research applied them to flow and intensity features with their own units; here they run on the bar CLOSES (log price), so the noise scales are tied
to the bars' own return variance instead of the research's fixed constants, and none of the research's thresholds are claimed to carry over. Each restarts at every session's
04:00. A bar still forming at the clock is not used.

* Kalman: local level + drift, observation noise R = the exponentially weighted variance of bar returns, process noise = q x R. Level (price pane), drift in bp per bar, and the
  standardised innovation (the research's trigger was |innovation| above 2 sigma).
* CUSUM: two-sided cumulative sum of the standardised bar return minus an allowance k; resets when it passes h. Lines at +h and -h.
* FracDiff: López de Prado's fractional difference of log price (d = 0.45), z-scored over its own recent values; memory-preserving stationarity."""
import numpy as np

from .base import S, Choice, Int, Number, Output, indicator, Overlay

BAR = Choice("bar_s", "Bar", "60", [("10", "10 s"), ("30", "30 s"), ("60", "1 min"), ("300", "5 min")])


def _segments(bars):
    st = np.concatenate(([0], np.flatnonzero(np.diff(bars.session)) + 1)) if len(bars) else np.zeros(0, int)
    return list(zip(st, np.concatenate((st[1:], [len(bars)]))))


def _kalman(feed, p):
    """-> (bars, level price, drift bp/bar, innovation z) per bar, or (None, ...) with fewer than 3 bars."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    n = len(bars)
    if n < 3:
        return None, None, None, None
    x = np.log(bars.close)
    r = bars.diff(x)
    v = bars.ema(np.where(np.isfinite(r), r * r, np.nan), span=p["span"])
    level, drift, z = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for s, e in _segments(bars):
        st = np.array([x[s], 0.0])
        P = np.diag([1e-6, 1e-8])
        for i in range(s, e):
            R = max(v[i], 1e-10) if np.isfinite(v[i]) else 1e-6
            if i > s:
                st = np.array([st[0] + st[1], st[1]])
                P = np.array([[P[0, 0] + 2 * P[0, 1] + P[1, 1], P[0, 1] + P[1, 1]], [P[0, 1] + P[1, 1], P[1, 1]]]) + np.diag([p["q_level"] * R, p["q_drift"] * R])
                S_ = P[0, 0] + R
                innov = x[i] - st[0]
                K = P[:, 0] / S_
                st = st + K * innov
                P = P - np.outer(K, P[0])
                z[i] = innov / np.sqrt(S_)
            level[i], drift[i] = np.exp(st[0]), st[1] * 1e4
    return bars, level, drift, z


_KP = (BAR, Number("q_level", "Level noise (x R)", 0.5, min=0.001, max=10, step=0.1), Number("q_drift", "Drift noise (x R)", 0.01, min=0.0001, max=1, step=0.005),
       Int("span", "Return-variance span (bars)", 30, min=5, max=500))


@indicator(id="kalman_level", selftest="light", name="Kalman level (bars)", pane="price", unit="$", color="#9ad0ff", category="Filters", outputs=(Output("value", "level"),), params=_KP)
def compute(feed, grid, p):
    """Filtered price level of a local-level + drift model on the bar closes."""
    bars, level, _, _ = _kalman(feed, p)
    return np.full(len(grid), np.nan) if bars is None else bars.at(level, grid)


@indicator(id="kalman_trend", selftest="light", name="Kalman drift (bp per bar)", pane="sub", unit="bp/bar", color="#80c0e0", category="Filters", levels=(0,), outputs=(Output("value", "drift"),), params=_KP)
def compute_trend(feed, grid, p):
    """The filter's drift state, in basis points of price per bar."""
    bars, _, drift, _ = _kalman(feed, p)
    return np.full(len(grid), np.nan) if bars is None else bars.at(drift, grid)


@indicator(id="kalman_innovation", overlays=(Overlay("value", "up", 2.0, "surprise up (+2 sigma)", "#3fbf7f"), Overlay("value", "down", -2.0, "surprise down (-2 sigma)", "#ef5b57"),), selftest="light", name="Kalman innovation (sigma)", pane="sub", unit="σ", color="#e0a0a0", category="Filters", levels=(-2, 0, 2),
           outputs=(Output("value", "innovation", style="histogram"),), params=_KP)
def compute_innov(feed, grid, p):
    """(bar close - predicted level) / sqrt(innovation variance)."""
    bars, _, _, z = _kalman(feed, p)
    return np.full(len(grid), np.nan) if bars is None else bars.at(z, grid)


@indicator(id="cusum_bars", overlays=(Overlay("up", "up", 4.0, "CUSUM up alarm", "#3fbf7f"), Overlay("down", "down", -4.0, "CUSUM down alarm", "#ef5b57"),), name="CUSUM of bar returns", pane="sub", unit="σ", color="#e0c070", category="Filters", levels=(-4, 0, 4),
           outputs=(Output("up", "S+"), Output("down", "S-", dash=True)),
           params=(BAR, Number("k", "Allowance k (sigma)", 0.5, min=0.0, max=3, step=0.1), Number("h", "Resets past h (sigma)", 4.0, min=1, max=20, step=0.5),
                   Int("span", "Return-sd span (bars)", 60, min=10, max=1000)))
def compute_cusum(feed, grid, p):
    """Standardised bar return z = r / (EW sd of earlier returns); S+ = max(0, S+ + z - k), S- likewise; both reset to 0 past h. S- is drawn negative."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    n = len(bars)
    if n < 3:
        return {"up": np.full(len(grid), np.nan), "down": np.full(len(grid), np.nan)}
    r = bars.diff(np.log(bars.close))
    sd = np.sqrt(bars.ema(np.where(np.isfinite(r), r * r, np.nan), span=p["span"]))
    sdp = np.concatenate(([np.nan], sd[:-1]))                                  # the sd BEFORE this bar
    sdp = np.where(np.concatenate(([True], bars.session[1:] != bars.session[:-1])), np.nan, sdp)
    up, dn = np.full(n, np.nan), np.full(n, np.nan)
    for s, e in _segments(bars):
        sp = sm = 0.0
        for i in range(s, e):
            if not (np.isfinite(r[i]) and sdp[i] > 0):
                continue
            z = r[i] / sdp[i]
            sp, sm = max(0.0, sp + z - p["k"]), max(0.0, sm - z - p["k"])
            up[i], dn[i] = sp, -sm
            if sp > p["h"]:
                sp = 0.0
            if sm > p["h"]:
                sm = 0.0
    return {"up": bars.at(up, grid), "down": bars.at(dn, grid)}


@indicator(id="fracdiff_z", overlays=(Overlay("value", "up", 2.0, "z crosses +2", "#3fbf7f"), Overlay("value", "down", -2.0, "z crosses -2", "#ef5b57"),), name="Fractional difference z-score", pane="sub", unit="σ", color="#c090e0", category="Filters", levels=(-2, 0, 2),
           outputs=(Output("value", "z"),),
           params=(BAR, Number("d", "Order d", 0.45, min=0.05, max=0.95, step=0.05), Int("window", "Weights window (bars)", 100, min=10, max=500),
                   Int("zwin", "z-score window (bars)", 100, min=20, max=500)))
def compute_frac(feed, grid, p):
    """z-score of sum_k w_k ln(close_(t-k)) with w_0 = 1, w_k = -w_(k-1) (d - k + 1) / k over a fixed window."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    n = len(bars)
    if n < 3:
        return np.full(len(grid), np.nan)
    K = int(p["window"])
    w = np.ones(K)
    for k in range(1, K):
        w[k] = -w[k - 1] * (p["d"] - k + 1) / k
    x = np.log(bars.close)
    v = np.full(n, np.nan)
    z = np.full(n, np.nan)
    for s, e in _segments(bars):
        if e - s >= K:
            conv = np.convolve(x[s:e], w)[K - 1: e - s]                         # entry i = sum_k w_k x_(i-k) for i >= K - 1
            v[s + K - 1: e] = conv
            m, sd = bars.rolling(np.where(np.arange(n) >= s + K - 1, v, np.nan), p["zwin"], "mean"), bars.rolling(np.where(np.arange(n) >= s + K - 1, v, np.nan), p["zwin"], "std")
            with np.errstate(invalid="ignore", divide="ignore"):
                zz = np.where(sd > 0, (v - m) / sd, np.nan)
            ok = (np.arange(n) >= s + K + p["zwin"] - 2) & (np.arange(n) < e)
            z[ok] = zz[ok]
    return bars.at(z, grid)
