"""Tradeable-setup filter Q (hawkes-ofi-impact core/filters/setup_filter.py): is this name liquid and naturally active right now?

Four scores on one-minute bars, each the bar's value against the session's own slowly forgotten average (rho 0.985 per bar):
  range   the bar's high - low over its close, against 0.60 x its average       (is price moving?)
  volume  shares in the bar against 0.30 x their average                         (are participants present?)
  thin    1 - tau / (2.5 x average tau), tau = range x mid price / dollar volume (is a handful of shares moving price? low = thin)
  body    |close - open| / range, against 0.40 x its average                     (is there directional commitment?)
Q is the geometric mean of the four, smoothed with 0.90 per bar (Q-tilde). The research qualified a name once Q-tilde stayed at or above 0.65 for 15 bars (0.75 in
the first 65 bars while the averages settle). Bars with no prints are skipped, as in the research; a bar counts when it has closed. The `qualified` line is the causal
reading of the research's retrospective test: 1 while the last 15 bars were all above the threshold of their time. It is a filter on activity, not a signal."""
import numpy as np

from .base import S, Int, Number, Output, Overlay, indicator

RHO_SLOW, RHO_FAST = 0.985, 0.90
C_RANGE, C_VOL, C_THIN, C_BODY = 0.60, 0.30, 2.50, 0.40
WARMUP_BARS, WARMUP_THRESHOLD = 65, 0.75


def scores(o, h, l, c, v, dv):
    """The four scores, Q and Q-tilde for one session's bars (the research's _compute_setup_signals)."""
    n = len(o)
    rs, vs, ts, bs, q, qt = (np.empty(n) for _ in range(6))
    mu_r = mu_v = mu_tau = mu_b = 0.0
    cur = 0.5
    for i in range(n):
        rng = h[i] - l[i]
        r_t = rng / c[i] if c[i] > 0 else 0.0
        mu_r = r_t if i == 0 else RHO_SLOW * mu_r + (1 - RHO_SLOW) * r_t
        d = mu_r * C_RANGE
        rs[i] = min(r_t / d, 1.0) if d > 1e-15 else 1.0
        mu_v = v[i] if i == 0 else RHO_SLOW * mu_v + (1 - RHO_SLOW) * v[i]
        d = mu_v * C_VOL
        vs[i] = min(v[i] / d, 1.0) if d > 1e-15 else 1.0
        tau = (rng * (h[i] + l[i]) / 2.0) / dv[i] if dv[i] > 0 and rng > 0 else (mu_tau if mu_tau > 0 else 0.0)
        mu_tau = tau if i == 0 else RHO_SLOW * mu_tau + (1 - RHO_SLOW) * tau
        d = mu_tau * C_THIN
        ts[i] = max(1.0 - tau / d, 0.0) if d > 1e-15 else 1.0
        b_t = abs(c[i] - o[i]) / rng if rng > 1e-10 else 0.0
        mu_b = b_t if i == 0 else RHO_SLOW * mu_b + (1 - RHO_SLOW) * b_t
        d = mu_b * C_BODY
        bs[i] = min(b_t / d, 1.0) if d > 1e-15 else 1.0
        prod = rs[i] * vs[i] * ts[i] * bs[i]
        q[i] = prod ** 0.25 if prod > 0 else 0.0
        cur = RHO_FAST * cur + (1 - RHO_FAST) * q[i]
        qt[i] = cur
    return rs, vs, ts, bs, q, qt


@indicator(id="setup_filter", selftest="light", name="Tradeable-setup filter Q (range, volume, thinness, body)", pane="sub", unit="0-1", color="#6fb3d9", category="Participation",
           outputs=(Output("q", "Q-tilde"), Output("range", "range", dash=True, width=1.0), Output("volume", "volume", dash=True, width=1.0),
                    Output("thin", "thinness", dash=True, width=1.0), Output("body", "body", dash=True, width=1.0), Output("qualified", "qualified", style="step")),
           levels=(0.65,), y_range=(-0.05, 1.1),
           overlays=(Overlay("qualified", "above", 0.5, "setup qualified (Q-tilde >= threshold for the last bars)", "#6fb3d9"),),
           params=(Number("threshold", "Qualify at Q-tilde >=", 0.65, min=0.3, max=0.95, step=0.05), Int("sustain", "... for this many bars", 15, min=1, max=60)))
def compute(feed, grid, p):
    """Q-tilde, the geometric mean of four activity scores on one-minute bars (solid), the four scores (dashed), and whether the name qualifies (step).

    Range, volume, thinness and body are each 0-1 against the session's own running averages; Q is their geometric mean, so any one near zero pulls it down. The research
    required 15 bars at or above 0.65 (0.75 in the first 65). Each value is that of the last bar closed by the time shown."""
    bars = feed.trades.bars(60 * S)
    n = len(bars)
    out = {k: np.full(n, np.nan) for k in ("q", "range", "volume", "thin", "body", "qualified")}
    dv = bars.vwap * bars.volume
    for s, e in bars._segments(True):
        if e - s < 1:
            continue
        sl = slice(s, e)
        rs, vs, ts, bs, _, qt = scores(bars.open[sl], bars.high[sl], bars.low[sl], bars.close[sl], bars.volume[sl], np.nan_to_num(dv[sl]))
        out["q"][sl], out["range"][sl], out["volume"][sl], out["thin"][sl], out["body"][sl] = qt, rs, vs, ts, bs
        thr = np.where(np.arange(e - s) < WARMUP_BARS, max(WARMUP_THRESHOLD, p["threshold"]), p["threshold"])
        above = (qt >= thr).astype(np.int64)
        run = np.zeros(e - s, np.int64)
        for i in range(e - s):
            run[i] = run[i - 1] + 1 if (above[i] and i) else (1 if above[i] else 0)
        out["qualified"][sl] = (run >= p["sustain"]).astype(float)
    return {k: bars.at(v, grid) for k, v in out.items()}
