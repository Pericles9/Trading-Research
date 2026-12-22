"""Signed order flow on the consolidated tape (moonshot, Cooper 2026-12-21 lifted the signing ban): Lee-Ready signed dollar imbalance of the prints, the same for
big prints and for odd lots, the tick-rule imbalance, and Cont-Kukanov-Stoikov order-flow imbalance (OFI) from NBBO changes, all over a trailing window.

Signing (per print, causal): at or above the prevailing ask = buy (+1), at or below the prevailing bid = sell (-1); inside the spread, above the prevailing mid
= buy, below = sell; at the mid, the tick rule (sign of the last non-zero price change this session). The prevailing quote is the last valid NBBO at or before the
print (the feed's bid_at / ask_at / mid_at). The side is a GUESS against the consolidated NBBO, with the usual Lee-Ready error rate; it is not an exchange-reported
side. Imbalances are sum(sign x dollar) / sum(dollar) in [-1, 1]; NaN with no prints. qofi = sum of OFI increments over the window / mean displayed touch depth
(bid size + ask size) over the window, in units of depth."""
import numpy as np

from .base import S, Number, Output, indicator
from ._feed import slot_start


def _signs(tr):
    p = np.asarray(tr.col("price"), dtype=np.float64)
    n = p.size
    if n == 0:
        return p, p
    bd, ak, md = (np.asarray(tr.col(k), dtype=np.float64) for k in ("bid_at", "ask_at", "mid_at"))
    t = np.asarray(tr.t, dtype=np.float64)
    ss = slot_start(t)
    d = np.zeros(n)
    d[1:] = np.diff(p)
    d[1:][ss[1:] != ss[:-1]] = 0.0                                   # no tick across a session boundary
    sg = np.sign(d)
    idx = np.where(sg != 0, np.arange(n), -1)
    idx = np.maximum.accumulate(idx)
    # the last non-zero tick of the same session
    tick = np.where(idx >= 0, sg[np.maximum(idx, 0)], 0.0)
    tick = np.where((idx >= 0) & (ss[np.maximum(idx, 0)] == ss), tick, 0.0)
    with np.errstate(invalid="ignore"):
        s = np.where(p >= ak, 1.0, np.where(p <= bd, -1.0, np.where(p > md, 1.0, np.where(p < md, -1.0, tick))))
    s = np.where(np.isfinite(md), s, tick)
    return s, tick


def _qofi_inc(qu):
    b, a = np.asarray(qu.col("bid"), dtype=np.float64), np.asarray(qu.col("ask"), dtype=np.float64)
    bs, as_ = np.asarray(qu.col("bsz"), dtype=np.float64), np.asarray(qu.col("asz"), dtype=np.float64)
    n = b.size
    e = np.zeros(n)
    if n < 2:
        return e, bs + as_
    ok = (b > 0) & (a >= b) & np.isfinite(b) & np.isfinite(a)
    t = np.asarray(qu.t, dtype=np.float64)
    ss = slot_start(t)
    b0, a0, bs0, as0 = b[:-1], a[:-1], bs[:-1], as_[:-1]
    b1, a1, bs1, as1 = b[1:], a[1:], bs[1:], as_[1:]
    inc = (np.where(b1 >= b0, bs1, 0.0) - np.where(b1 <= b0, bs0, 0.0)
           - np.where(a1 <= a0, as1, 0.0) + np.where(a1 >= a0, as0, 0.0))
    good = ok[1:] & ok[:-1] & (ss[1:] == ss[:-1])
    e[1:] = np.where(good, inc, 0.0)
    return e, np.where(ok, bs + as_, np.nan)


@indicator(id="moon_ml_flow", name="Signed flow (Lee-Ready, OFI)", pane="sub", unit="", color="#5fd0a0", category="Agent", levels=(0,),
           outputs=(Output("lr", "Lee-Ready dollar imbalance"), Output("lr_big", "imbalance, big prints"), Output("lr_odd", "imbalance, odd lots"),
                    Output("tick", "tick-rule imbalance"), Output("qofi", "NBBO OFI / depth"), Output("buy_share", "buy share of prints (count)")),
           params=(Number("window_s", "Window (s)", 60, min=5, max=3600, step=5), Number("big_usd", "Big print ($)", 10000, min=500, max=1e6)))
def compute(feed, grid, p):
    """Signed imbalances over the trailing window as of g - lag."""
    w = p["window_s"] * S
    tr = feed.trades
    s, tick = _signs(tr)
    dol = np.asarray(tr.col("price"), dtype=np.float64) * np.asarray(tr.col("size"), dtype=np.float64)
    sz = np.asarray(tr.col("size"), dtype=np.float64)
    big = (dol >= p["big_usd"]).astype(np.float64)
    odd = (sz < 100).astype(np.float64)
    out = {}
    with np.errstate(invalid="ignore", divide="ignore"):
        for name, wt in (("lr", None), ("lr_big", big), ("lr_odd", odd)):
            dd = dol if wt is None else dol * wt
            num = tr.sum(s * dd, grid, window_ms=w)
            den = tr.sum(dd, grid, window_ms=w)
            out[name] = np.where(den > 0, num / den, np.nan)
        num = tr.sum(tick * dol, grid, window_ms=w)
        den = tr.sum(dol, grid, window_ms=w)
        out["tick"] = np.where(den > 0, num / den, np.nan)
        nb = tr.sum((s > 0).astype(np.float64), grid, window_ms=w)
        nn = tr.count(grid, window_ms=w)
        out["buy_share"] = np.where(nn > 0, nb / nn, np.nan)
        qu = feed.quotes
        e, depth = _qofi_inc(qu)
        osum = qu.sum(e, grid, window_ms=w)
        dm = qu.mean(depth, grid, window_ms=w)
        out["qofi"] = np.where(dm > 0, osum / dm, np.nan)
    return out
