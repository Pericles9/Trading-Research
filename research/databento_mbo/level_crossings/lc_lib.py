"""Level-crossing measurement over the Nasdaq MBO level log and the consolidated tape (config/level_crossings.json is the config of record).

Home: an offline research module, not a Terminal strategy, because this is a measurement study over message-resolution book state aligned to the tape, and
the Terminal's feed.mbo carries only per-second aggregates. Everything book-related is read from the Terminal's own verified rebuild
(Terminal/replay_terminal/mbo_store.py MboStore.track: per-(level, side) size and order count after every message); no book semantics are re-derived here.
Clock: ms after 04:00 ET of the event day. Event times are made monotone with a running maximum (the log is in receive order, stamped with the exchange clock),
which can only make an event known LATER than its own stamp, never earlier.

Nothing here reads which side an aggressor was on. Nasdaq print volume at a price is used as executed volume at that level only.
"""
from __future__ import annotations

import json
import math
import os
import sys
import zlib
from pathlib import Path

import numba as nb
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
for _p in (str(REPO), str(REPO / "Terminal")):          # the day cache pickles refer to the package as `replay_terminal` as well
    if _p not in sys.path:
        sys.path.insert(0, _p)
CFG = json.loads((REPO / "config" / "level_crossings.json").read_text(encoding="utf-8"))
VERSION = 5
OUT = REPO / "results" / "databento_mbo" / "level_crossings" / "artifacts" / "event_rows"
OFF_US = 18_000_000_000
BITS = 37
STEPS = np.array([0.01, 0.05, 0.10, 0.50, 1.0, 5.0, 10.0, 25.0])      # = indicators/_mbo.py STEPS (checked in the test)
H = 3_600_000.0                                                       # ms per hour
LAT_SETS = (0.0, 0.5, 2.0)
PATH_OFFS = (-60, -30, -10, -5, 0, 5, 10, 20, 30, 60, 120, 180, 300)


# ------------------------------------------------------------------------------------------------ numba kernels
@nb.njit(cache=True)
def _rng(px, a, b):
    """Index range [lo, hi) of the sorted level prices with a <= price <= b."""
    return np.searchsorted(px, a - 1e-9), np.searchsorted(px, b + 1e-9, side="right")


@nb.njit(cache=True)
def sweep_band(ET, EK, ES, NK, px, qt, qlo, qhi, qside, qtick, o_idx, o_usd):
    """For each query (sorted by time): the two occupied levels with the most resting $ in level-index range [lo, hi) on `side` (second one at least 3 ticks from the first)."""
    sz = np.zeros(NK, np.int64)
    ne = ET.size
    j = 0
    for i in range(qt.size):
        while j < ne and ET[j] <= qt[i]:
            sz[EK[j]] = ES[j]
            j += 1
        sd = qside[i]
        b1 = 0.0
        i1 = -1
        for l in range(qlo[i], qhi[i]):
            s = sz[2 * l + sd]
            if s > 0:
                v = s * px[l]
                if v > b1:
                    b1 = v
                    i1 = l
        o_idx[i, 0] = i1
        o_usd[i, 0] = b1
        b2 = 0.0
        i2 = -1
        if i1 >= 0:
            for l in range(qlo[i], qhi[i]):
                if abs(px[l] - px[i1]) < 2.999 * qtick[i]:
                    continue
                s = sz[2 * l + sd]
                if s > 0:
                    v = s * px[l]
                    if v > b2:
                        b2 = v
                        i2 = l
        o_idx[i, 1] = i2
        o_usd[i, 1] = b2


@nb.njit(cache=True)
def sweep_state(ET, EK, ES, EN, NK, px, qt, qP, qlev, qside, qm, qu, qthr, qtick, out):
    """Book state around one level at query time (sorted). side 1 = ask level (price rises toward it), 0 = bid level. Columns of `out`:
    0 S_P shares, 1 N_P orders, 2 same-side $ within 1% beyond the mid, 3 within 2%, 4 occupied levels within 2%, 5 share of those (excl. P) with less $ than P,
    6 median $ of those, 7 same-side $ in the band beyond P up to exp(u), 8 price of the first level beyond P with $ >= thr within 4u (nan none),
    9 opposite-side $ within 1% on the other side of the mid, 10 shares one tick beyond P, 11 shares one tick short of P, 12 Nasdaq-side best price (nan none)."""
    sz = np.zeros(NK, np.int64)
    cn = np.zeros(NK, np.int64)
    ne = ET.size
    j = 0
    for i in range(qt.size):
        while j < ne and ET[j] <= qt[i]:
            sz[EK[j]] = ES[j]
            cn[EK[j]] = EN[j]
            j += 1
        sd = qside[i]
        d = 1.0 if sd == 1 else -1.0
        P = qP[i]
        m = qm[i]
        u = qu[i]
        l = qlev[i]
        sP = 0.0
        if l >= 0:
            out[i, 0] = sz[2 * l + sd]
            out[i, 1] = cn[2 * l + sd]
            sP = out[i, 0] * px[l]
        else:
            out[i, 0] = 0.0
            out[i, 1] = 0.0
        for q in range(2, 13):
            out[i, q] = np.nan
        # depth beyond the mid on the wall's side
        a1, b1 = (m, m * 1.01) if sd == 1 else (m * 0.99, m)
        a2, b2 = (m, m * 1.02) if sd == 1 else (m * 0.98, m)
        lo, hi = _rng(px, a1, b1)
        t = 0.0
        for k in range(lo, hi):
            t += sz[2 * k + sd] * px[k]
        out[i, 2] = t
        lo, hi = _rng(px, a2, b2)
        t = 0.0
        nocc = 0
        for k in range(lo, hi):
            if sz[2 * k + sd] > 0:
                nocc += 1
        vals = np.empty(nocc)
        c = 0
        less = 0
        for k in range(lo, hi):
            s = sz[2 * k + sd]
            if s > 0:
                v = s * px[k]
                t += v
                vals[c] = v
                c += 1
                if k != l and v < sP:
                    less += 1
        out[i, 3] = t
        out[i, 4] = nocc
        if nocc > 0:
            out[i, 5] = less / nocc
            out[i, 6] = np.median(vals)
        # beyond P
        lim = P * math.exp(d * u)
        a3, b3 = (P, lim) if sd == 1 else (lim, P)
        lo, hi = _rng(px, a3, b3)
        t = 0.0
        for k in range(lo, hi):
            if k != l:
                t += sz[2 * k + sd] * px[k]
        out[i, 7] = t
        lim4 = P * math.exp(d * 4.0 * u)
        a4, b4 = (P, lim4) if sd == 1 else (lim4, P)
        lo, hi = _rng(px, a4, b4)
        if sd == 1:
            for k in range(lo, hi):
                if k != l and sz[2 * k + 1] * px[k] >= qthr[i] and px[k] > P + 1e-9:
                    out[i, 8] = px[k]
                    break
        else:
            for k in range(hi - 1, lo - 1, -1):
                if k != l and sz[2 * k] * px[k] >= qthr[i] and px[k] < P - 1e-9:
                    out[i, 8] = px[k]
                    break
        # opposite side
        a5, b5 = (m * 0.99, m) if sd == 1 else (m, m * 1.01)
        lo, hi = _rng(px, a5, b5)
        t = 0.0
        for k in range(lo, hi):
            t += sz[2 * k + 1 - sd] * px[k]
        out[i, 9] = t
        # neighbours one tick either side of P
        tk = qtick[i]
        for dd in range(2):
            pp = P + (tk if dd == 0 else -tk)
            kk = np.searchsorted(px, pp - 1e-9)
            if kk < px.size and abs(px[kk] - pp) < 1e-7:
                out[i, 10 + (0 if (dd == 0) == (sd == 1) else 1)] = sz[2 * kk + sd]
            else:
                out[i, 10 + (0 if (dd == 0) == (sd == 1) else 1)] = 0.0


@nb.njit(cache=True)
def sweep_path(ET, EK, ES, NK, px, qt, qa, qb, qside, out):
    """Same-side resting $ with price in [qa, qb] at each (time-sorted) query: the resting size lying BETWEEN the touch and a level (callers pass bounds that exclude the level)."""
    sz = np.zeros(NK, np.int64)
    ne = ET.size
    j = 0
    for i in range(qt.size):
        while j < ne and ET[j] <= qt[i]:
            sz[EK[j]] = ES[j]
            j += 1
        lo = np.searchsorted(px, qa[i] - 1e-9)
        hi = np.searchsorted(px, qb[i] + 1e-9, side="right")
        t = 0.0
        for k in range(lo, hi):
            t += sz[2 * k + qside[i]] * px[k]
        out[i] = t


@nb.njit(cache=True)
def flows(comp, ES_s, EK_s, keys, t0, t1):
    """Per query (level key, window (t0, t1] in composite units): $-free share flows at that key: decreases, increases, min size, n events, size at t0."""
    n = keys.size
    out = np.zeros((n, 5))
    for i in range(n):
        k = np.int64(keys[i])
        a = np.searchsorted(comp, (k << BITS) | t0[i], side="right")
        b = np.searchsorted(comp, (k << BITS) | t1[i], side="right")
        prev = 0.0
        if a > 0 and (comp[a - 1] >> BITS) == k:
            prev = ES_s[a - 1]
        out[i, 4] = prev
        mn = prev
        dec = 0.0
        inc = 0.0
        for j in range(a, b):
            s = ES_s[j]
            if s < prev:
                dec += prev - s
            else:
                inc += s - prev
            if s < mn:
                mn = s
            prev = s
        out[i, 0] = dec
        out[i, 1] = inc
        out[i, 2] = mn
        out[i, 3] = b - a
    return out


@nb.njit(cache=True)
def _at(qt, arr, t):
    j = np.searchsorted(qt, t, side="right") - 1
    return arr[j] if j >= 0 else np.nan


@nb.njit(cache=True)
def first_contact(qt, qbid, qask, g, K, P, side):
    """First lattice second k in 1..K (time g + k s) at which the last valid consolidated quote has best ask >= P (ask side) / best bid <= P (bid side); -1 if none.
    Sampling on a 1 s lattice removes millisecond NBBO flicker; the same rule is applied to every sample."""
    for k in range(1, K + 1):
        j = np.searchsorted(qt, g + k * 1000.0, side="right") - 1
        if j < 0:
            continue
        if side == 1:
            if qask[j] >= P - 1e-9:
                return k
        else:
            if qbid[j] <= P + 1e-9:
                return k
    return -1


@nb.njit(cache=True)
def resolve(qt, qmid, qbid, qask, tc, P, u, side, bx, ry, Wk, holdk, hold_x, hs, out):
    """First-passage race from the CONTACT mid m_c, on a 1 s lattice (v1 revision: thresholds are relative to m_c, not to the level price, because in wide-spread names
    the half spread exceeds half a volatility unit and a level-relative reject fires on the contact quote itself; the 1 s lattice removes ms quote flicker).
    Signed log price (up = toward and through the level): break = first lattice second with L >= L_c + bx*u; reject = first with L <= L_c - ry*u; hold: L(t_b + holdk s) >= L_c + hold_x*u.
    out: 0 class (0 held, 1 failed, 2 reject, 3 stall, 4 censored), 1 ms from contact to resolution, 2 retest (L back at or below L_c in (t_b+hold, t_b+70 s]),
    3..5 follow-through (L(t_b+h) - L_c)/u for h in hs, 6..8 the same in bp, 9..11 cross return bp for h in hs (ask side only), 12 entry ask, 13 mid at contact."""
    sgn = 1.0 if side == 1 else -1.0
    n = qt.size
    tlast = qt[n - 1]
    m0 = _at(qt, qmid, tc)
    Lc = sgn * math.log(m0)
    lb = Lc + bx * u
    lr = Lc - ry * u
    lh = Lc + hold_x * u
    kb = -1
    kr = -1
    for k in range(1, Wk + 1):
        L = sgn * math.log(_at(qt, qmid, tc + k * 1000.0))
        if L >= lb:
            kb = k
            break
        if L <= lr:
            kr = k
            break
    for q in range(14):
        out[q] = np.nan
    out[13] = m0
    if kb >= 0:
        tb = tc + kb * 1000.0
        if tb + holdk * 1000.0 > tlast:
            out[0] = 4
        else:
            Lh = sgn * math.log(_at(qt, qmid, tb + holdk * 1000.0))
            out[1] = kb * 1000.0
            if Lh >= lh:
                out[0] = 0
                rt = 0.0
                for k2 in range(holdk + 1, 71):
                    if sgn * math.log(_at(qt, qmid, tb + k2 * 1000.0)) <= Lc:
                        rt = 1.0
                        break
                out[2] = rt
            else:
                out[0] = 1
            for q in range(3):
                tt = tb + hs[q] * 1000.0
                if tt <= tlast:
                    v = sgn * math.log(_at(qt, qmid, tt)) - Lc
                    out[3 + q] = v / u
                    out[6 + q] = v * 1e4
    elif kr >= 0:
        out[0] = 2
        out[1] = kr * 1000.0
    else:
        if tc + Wk * 1000.0 > tlast:
            out[0] = 4
        else:
            out[0] = 3
            out[1] = Wk * 1000.0
    if side == 1:
        t_in = tc + 1000.0
        a_in = _at(qt, qask, t_in)
        if a_in == a_in:
            out[12] = a_in
            for q in range(3):
                te = t_in + hs[q] * 1000.0
                if te <= tlast:
                    b_out = _at(qt, qbid, te)
                    out[9 + q] = (b_out / a_in - 1.0) * 1e4


# ------------------------------------------------------------------------------------------------ one event day
class Day:
    """The tape and the level log of one event day, on the Terminal axis."""

    def __init__(self, ticker: str, date: str, ds, ms, feed_mod, session_window):
        self.ticker, self.date = ticker, date
        day = ds.get(ticker, date)
        f = feed_mod.make_feed(day, None, 500.0)
        q, tr = f.quotes, f.trades
        v = q.col("valid").astype(bool)
        self.qt = np.asarray(q.t, np.float64)[v]
        self.qbid = np.asarray(q.col("bid"), np.float64)[v]
        self.qask = np.asarray(q.col("ask"), np.float64)[v]
        self.qmid = np.asarray(q.col("mid"), np.float64)[v]
        o = np.argsort(self.qt, kind="stable")
        self.qt, self.qbid, self.qask, self.qmid = self.qt[o], self.qbid[o], self.qask[o], self.qmid[o]
        self.tt = np.asarray(tr.t, np.float64)
        self.tp = np.asarray(tr.col("price"), np.float64)
        self.ts = np.asarray(tr.col("size"), np.float64)
        self.cum_usd = np.r_[0.0, np.cumsum(self.tp * self.ts)]
        self.halt1 = f.halted(np.arange(0.0, 17 * H, 1000.0)).astype(np.int64)
        self.halt_cum = np.r_[0, np.cumsum(self.halt1)]
        trk = ms.track(ticker, date)
        if trk is None:
            raise FileNotFoundError(f"no MBO for {ticker} {date}")
        t0400 = session_window(date)[2]
        self.t0400 = t0400
        ev_ta = np.maximum.accumulate(trk["ev_t"])
        self.ev_ms = (ev_ta - t0400) / 1e6                                  # axis ms, monotone
        self.EK, self.ES, self.EN = trk["ev_key"].astype(np.int64), trk["ev_sz"].astype(np.int64), trk["ev_n"].astype(np.int64)
        self.px = np.asarray(trk["lvl_px"], np.float64)
        self.NK = int(self.px.size) * 2
        us = np.round(self.ev_ms * 1e3).astype(np.int64) + OFF_US
        comp = (self.EK << BITS) | us
        o = np.argsort(comp, kind="stable")
        self.comp, self.ES_s, self.EK_s, self.EN_s = comp[o], self.ES[o], self.EK[o], self.EN[o]
        # Nasdaq touch rows (any-size best bid / ask) and prints (price, size only)
        ts_ = np.maximum.accumulate(trk["t_ns"])
        self.nt = (ts_ - t0400) / 1e6
        self.nbid, self.nask = trk["bid"], trk["ask"]
        o = np.argsort(trk["tr_t"], kind="stable")
        self.pt = (trk["tr_t"][o] - t0400) / 1e6
        self.ppx = trk["tr_px"][o]
        self.psz = trk["tr_sz"][o].astype(np.float64)
        # 1 s lattice of the consolidated mid, its log returns, and the confirmed running high (as agent_rth_state: a sample counts at the lower of itself and the one before)
        grid = np.arange(0.0, 17 * H, 1000.0)
        j = np.searchsorted(self.qt, grid, side="right") - 1
        mid1 = np.where(j >= 0, self.qmid[np.clip(j, 0, None)], np.nan)
        self.mid1 = mid1
        r = np.full(grid.size, np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            r[1:] = np.log(mid1[1:] / mid1[:-1])
        ok = np.isfinite(r)
        self.r2c = np.r_[0.0, np.cumsum(np.where(ok, r * r, 0.0))]
        self.rnc = np.r_[0, np.cumsum(ok)]
        conf = np.fmin(mid1, np.r_[np.nan, mid1[:-1]])
        self.hod = np.maximum.accumulate(np.where(np.isfinite(conf), conf, 0.0))
        self.prints_cum = np.r_[0, np.arange(1, self.tt.size + 1)]

    # -- tape helpers (all take axis-ms times)
    def mid_at(self, t):
        j = np.searchsorted(self.qt, t, side="right") - 1
        return np.where(j >= 0, self.qmid[np.clip(j, 0, None)], np.nan)

    def ask_at(self, t):
        j = np.searchsorted(self.qt, t, side="right") - 1
        return np.where(j >= 0, self.qask[np.clip(j, 0, None)], np.nan)

    def bid_at(self, t):
        j = np.searchsorted(self.qt, t, side="right") - 1
        return np.where(j >= 0, self.qbid[np.clip(j, 0, None)], np.nan)

    def flow(self, t, w_ms=60_000.0):
        """Consolidated traded $ in (t - w, t]."""
        a = np.searchsorted(self.tt, t - w_ms, side="right")
        b = np.searchsorted(self.tt, t, side="right")
        return self.cum_usd[b] - self.cum_usd[a]

    def nprints(self, t, w_ms):
        a = np.searchsorted(self.tt, t - w_ms, side="right")
        b = np.searchsorted(self.tt, t, side="right")
        return (b - a).astype(np.float64)

    def vol_u(self, t):
        """sigma_1s over the 300 s up to t, times sqrt(60) (NaN with < 120 valid seconds)."""
        k = np.floor(np.asarray(t) / 1000.0).astype(np.int64)
        k = np.clip(k, 301, self.r2c.size - 2)
        s2 = self.r2c[k + 1] - self.r2c[k - 299]
        n = self.rnc[k + 1] - self.rnc[k - 299]
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(n >= 120, np.sqrt(s2 / np.maximum(n, 1)) * math.sqrt(60.0), np.nan)

    def hod_at(self, t):
        k = np.clip(np.floor(np.asarray(t) / 1000.0).astype(np.int64), 0, self.hod.size - 1)
        return self.hod[k]

    def halted_between(self, t0, t1):
        a = np.clip(np.floor(np.asarray(t0) / 1000.0).astype(np.int64), 0, self.halt_cum.size - 2)
        b = np.clip(np.floor(np.asarray(t1) / 1000.0).astype(np.int64) + 1, 0, self.halt_cum.size - 1)
        return (self.halt_cum[b] - self.halt_cum[a]) > 0

    def nasdaq_mid_at(self, t):
        j = np.searchsorted(self.nt, t, side="right") - 1
        jj = np.clip(j, 0, None)
        b, a = self.nbid[jj], self.nask[jj]
        ok = (j >= 0) & np.isfinite(b) & np.isfinite(a)
        return np.where(ok, 0.5 * (b + a), np.nan), np.where(j >= 0, a, np.nan), np.where(j >= 0, b, np.nan)

    # -- level helpers
    def level_index(self, P):
        P = np.asarray(P, np.float64)
        j = np.searchsorted(self.px, P - 5e-7)
        jj = np.clip(j, 0, self.px.size - 1)
        ok = (j < self.px.size) & (np.abs(self.px[jj] - P) < 5e-7)
        return np.where(ok, jj, -1)

    def size_at(self, lev, side, t):
        """Resting shares and orders at (level index, side) at axis-ms time t (events known at or before t). Vectorised."""
        lev = np.asarray(lev, np.int64)
        key = 2 * lev + np.asarray(side, np.int64)
        us = np.round(np.asarray(t, np.float64) * 1e3).astype(np.int64) + OFF_US
        c = (key << BITS) | np.clip(us, 0, (1 << BITS) - 1)
        pos = np.searchsorted(self.comp, c, side="right") - 1
        pp = np.clip(pos, 0, self.comp.size - 1)
        ok = (lev >= 0) & (pos >= 0) & ((self.comp[pp] >> BITS) == key)
        return np.where(ok, self.ES_s[pp], 0).astype(np.float64), np.where(ok, self.EN_s[pp], 0).astype(np.float64)

    def nasdaq_vol_at(self, P, t0, t1):
        """Nasdaq print shares at exactly price P in [t0, t1] (price and size only)."""
        a = np.searchsorted(self.pt, t0, side="left")
        b = np.searchsorted(self.pt, t1, side="right")
        if b <= a:
            return 0.0
        m = np.abs(self.ppx[a:b] - P) < 5e-7
        return float(self.psz[a:b][m].sum())


def tick_of(P):
    return np.where(np.asarray(P) >= 1.0, 0.01, 0.0001)


def is_round(P):
    P = np.asarray(P, np.float64)
    out = np.zeros(P.shape, bool)
    for i, p in np.ndenumerate(P):
        if not np.isfinite(p) or p <= 0:
            continue
        step = 25.0
        for s in STEPS:
            if s >= 0.03 * p:
                step = s
                break
        r = p / step
        out[i] = abs(r - round(r)) * step < 0.5 * (0.01 if p >= 1 else 0.0001)
    return out


def phase_of(t_ms):
    h = np.asarray(t_ms) / H + 4.0
    return np.where(h < 9.5, "pre", np.where(h < 10.0, "open", "mid"))


def price_bucket(P):
    P = np.asarray(P)
    return np.where(P < 1, "lt1", np.where(P < 3, "1to3", np.where(P < 10, "3to10", np.where(P < 50, "10to50", "ge50"))))


# ------------------------------------------------------------------------------------------------ the pipeline for one event
def designations(seed_key: tuple) -> np.ndarray:
    pre = np.arange(3.0 * H, 5.4167 * H + 1, 60_000.0)               # 07:00-09:25
    rth = np.arange(5.5833 * H, 11.5 * H + 1, 60_000.0)               # 09:35-15:30
    return np.concatenate([pre, rth])


def run_event(D: Day, lat_s: float = 0.5) -> pd.DataFrame:
    fr, co = CFG["frame"], CFG["contact_and_outcomes"]
    rng = np.random.default_rng([CFG["slices"]["seed"], zlib.crc32(D.ticker.encode()), int(D.date.replace("-", ""))])
    lat = lat_s * 1000.0
    g = designations((D.ticker, D.date))
    ts_ = g - lat
    m = D.mid_at(ts_)
    ask = D.ask_at(ts_)
    bid = D.bid_at(ts_)
    u = D.vol_u(ts_)
    tk = tick_of(m)
    u = np.maximum(u, 3 * tk / m)
    ok = np.isfinite(m) & np.isfinite(u) & np.isfinite(ask) & np.isfinite(bid) & (m > 0)
    # exclusion bookkeeping at the designation level
    excl = {"n_designations": int(g.size), "n_no_quote_or_vol": int((~ok).sum())}
    g, ts_, m, ask, bid, u, tk = g[ok], ts_[ok], m[ok], ask[ok], bid[ok], u[ok], tk[ok]
    if g.size == 0:
        return pd.DataFrame()
    bx0, bx1 = fr["band_u"]
    rows = []
    for side in (1, 0):
        sg = 1.0 if side == 1 else -1.0
        near = np.exp(sg * bx0 * u) * m
        far = np.exp(sg * bx1 * u) * m
        lo_p, hi_p = (near, far) if side == 1 else (far, near)
        # a level must sit at least one tick beyond the consolidated touch at designation
        if side == 1:
            lo_p = np.maximum(lo_p, ask + tk)
        else:
            hi_p = np.minimum(hi_p, bid - tk)
        good = hi_p > lo_p + tk
        lo_i = np.searchsorted(D.px, lo_p - 1e-9)
        hi_i = np.searchsorted(D.px, hi_p + 1e-9, side="right")
        o_idx = np.full((g.size, 2), -1, np.int64)
        o_usd = np.zeros((g.size, 2))
        sweep_band(D.ev_ms, D.EK, D.ES, D.NK, D.px, ts_, lo_i.astype(np.int64), hi_i.astype(np.int64), np.full(g.size, side, np.int64), tk, o_idx, o_usd)
        for i in np.flatnonzero(good):
            cand = {}
            for r_ in range(2):
                if o_idx[i, r_] >= 0:
                    cand[round(float(D.px[o_idx[i, r_]]), 4)] = "peak"
            nt = int(round((hi_p[i] - lo_p[i]) / tk[i]))
            for _ in range(fr["sampled_per_designation"]["random"]):
                P = round(float(lo_p[i] + rng.integers(0, nt + 1) * tk[i]), 4)
                if lo_p[i] - 1e-9 <= P <= hi_p[i] + 1e-9:
                    cand.setdefault(P, "random")
            for P, kind in cand.items():
                rows.append((i, side, P, kind))
    if not rows:
        return pd.DataFrame()
    ri = np.array([r[0] for r in rows])
    side = np.array([r[1] for r in rows], np.int64)
    P = np.array([r[2] for r in rows])
    kind = np.array([r[3] for r in rows])
    df = pd.DataFrame({"ticker": D.ticker, "date": D.date, "g": g[ri], "side": side, "P": P, "kind": kind,
                       "m_g": m[ri], "ask_g": ask[ri], "bid_g": bid[ri], "u": u[ri], "tick": tk[ri]})
    sg = np.where(df.side == 1, 1.0, -1.0)
    df["d_u"] = sg * np.log(df.P / df.m_g) / df.u
    df["phase_g"] = phase_of(df.g.values)
    df["bucket"] = price_bucket(df.m_g.values)
    lev = D.level_index(df.P.values)
    df["lev"] = lev
    S_g, N_g = D.size_at(lev, df.side.values, df.g.values - lat)
    df["S_g"], df["N_g"] = S_g, N_g
    # resting $ between the consolidated touch and the level at designation (the path the price has to clear)
    o_ = np.argsort(df.g.values, kind="stable")
    tkv = df.tick.values
    sgv = df.side.values
    qa = np.where(sgv == 1, df.ask_g.values, df.P.values + tkv)
    qb = np.where(sgv == 1, df.P.values - tkv, df.bid_g.values)
    pg = np.zeros(len(df))
    sweep_path(D.ev_ms, D.EK, D.ES, D.NK, D.px, (df.g.values - lat)[o_], qa[o_], qb[o_], sgv.astype(np.int64)[o_], pg)
    inv_ = np.empty_like(o_)
    inv_[o_] = np.arange(o_.size)
    df["path_g"] = np.where(qb >= qa, pg[inv_], 0.0)
    df["flow_g"] = D.flow(df.g.values - lat)
    # ---- contact detection on the consolidated quotes
    qt = D.qt
    K = int(fr["arrival_window_s"])
    kc = np.full(len(df), -1, np.int64)
    gv, Pv, sv = df.g.values, df.P.values, df.side.values.astype(np.int64)
    for k in range(len(df)):
        kc[k] = first_contact(qt, D.qbid, D.qask, gv[k], K, Pv[k], int(sv[k]))
    ic = kc
    df["contact"] = ic >= 0
    df["t_c"] = np.where(ic >= 0, gv + ic * 1000.0, np.nan)
    c = df.contact.values
    # ---- outcomes for contacts
    res = np.full((len(df), 14), np.nan)
    hs = np.array(co["forward_cross_return"]["h_s"], np.float64)
    for k in np.flatnonzero(c):
        resolve(qt, D.qmid, D.qbid, D.qask, float(df.t_c.values[k]), df.P.values[k], df.u.values[k], int(df.side.values[k]), co["break_x_u"], co["reject_y_u"],
                int(co["resolution_window_s"]), int(co["hold_s"]), co["hold_x_u"], hs, res[k])
    for j, name in enumerate(["cls", "t_res_ms", "retest", "ft10_u", "ft60_u", "ft300_u", "ft10_bp", "ft60_bp", "ft300_bp", "yx10_bp", "yx60_bp", "yx300_bp", "ask_in", "mid_c"]):
        df[name] = res[:, j]
    tcv = np.where(c, df.t_c.values, np.nan)
    # signed mid path around contact, in u (up = toward and through the level): for the event-time charts
    sg_all = np.where(df.side.values == 1, 1.0, -1.0)
    mc0 = D.mid_at(np.where(c, tcv, 0.0))
    for off in PATH_OFFS:
        mo = D.mid_at(np.where(c, tcv + off * 1000.0, 0.0))
        with np.errstate(invalid="ignore", divide="ignore"):
            df[f"path{off:+d}"] = np.where(c, sg_all * np.log(mo / mc0) / df.u.values, np.nan)
    df["spread_c_bp"] = np.where(c, (D.ask_at(tcv) - D.bid_at(tcv)) / np.where(c, df.m_g.values, 1.0) * 1e4, np.nan)
    df["halt_win"] = c & D.halted_between(np.where(c, df.g.values, 0.0), np.where(c, tcv + 310_000.0, 0.0))
    # ---- book state at contact, for each latency, and the heaviness quantities
    cidx = np.flatnonzero(c)
    if cidx.size:
        sub = df.iloc[cidx]
        tc = sub.t_c.values
        for L in LAT_SETS:
            S, N = D.size_at(sub.lev.values, sub.side.values, tc - L * 1000.0)
            fl = D.flow(tc - L * 1000.0)
            tag = {0.0: "0", 0.5: "05", 2.0: "2"}[L]
            df.loc[df.index[cidx], f"S_c_{tag}"] = S
            df.loc[df.index[cidx], f"flow_c_{tag}"] = fl
            if L == 0.5:
                df.loc[df.index[cidx], "N_c"] = N
        # placebo: the same level, 900 s earlier
        S_pl, _ = D.size_at(sub.lev.values, sub.side.values, tc - lat - 900_000.0)
        df.loc[df.index[cidx], "S_c_placebo"] = S_pl
        # sweep for the aggregates at tc - lat
        ts_c = tc - lat
        o = np.argsort(ts_c, kind="stable")
        mc = D.mid_at(ts_c)
        uc = sub.u.values
        thr = D.flow(ts_c)
        out = np.zeros((cidx.size, 13))
        so = sub.iloc[o]
        sweep_state(D.ev_ms, D.EK, D.ES, D.EN, D.NK, D.px, ts_c[o], so.P.values, so.lev.values.astype(np.int64), so.side.values.astype(np.int64),
                    mc[o], uc[o], thr[o], so.tick.values, out)
        inv = np.empty_like(o)
        inv[o] = np.arange(o.size)
        out = out[inv]
        names = ["S_P", "N_P", "dep1", "dep2", "n_occ2", "pct_book", "med2", "beyond", "next_heavy_px", "opp1", "S_hi", "S_lo", "_"]
        for j, nm in enumerate(names[:-1]):
            df.loc[df.index[cidx], nm] = out[:, j]
        df.loc[df.index[cidx], "m_c"] = mc
        nm_mid, nask, nbid = D.nasdaq_mid_at(ts_c)
        df.loc[df.index[cidx], "qdev_bp"] = (nm_mid / mc - 1.0) * 1e4
        df.loc[df.index[cidx], "nasdaq_ask"] = nask
        df.loc[df.index[cidx], "nasdaq_bid"] = nbid
        # context at the state time
        df.loc[df.index[cidx], "flow60"] = thr
        f900 = D.flow(ts_c, 900_000.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            df.loc[df.index[cidx], "act_rel"] = np.where(f900 > 0, thr / (f900 / 15.0), np.nan)
        mprev = D.mid_at(ts_c - 30_000.0)
        sgc = np.where(sub.side.values == 1, 1.0, -1.0)
        df.loc[df.index[cidx], "approach30_u"] = sgc * np.log(mc / mprev) / uc
        n10 = D.nprints(ts_c, 10_000.0)
        n300 = D.nprints(ts_c, 300_000.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            df.loc[df.index[cidx], "tir"] = np.where(n300 > 0, n10 / (n300 / 30.0), np.nan)
        a_c, b_c = D.ask_at(ts_c), D.bid_at(ts_c)
        df.loc[df.index[cidx], "spread_bp"] = (a_c - b_c) / mc * 1e4
        df.loc[df.index[cidx], "above_hod"] = sub.P.values >= D.hod_at(ts_c) * (1 - 1e-4)
        df.loc[df.index[cidx], "phase_c"] = phase_of(tc)
        # message-level flows at the level around contact, and Nasdaq print volume at the level
        keyv = 2 * sub.lev.values.astype(np.int64) + sub.side.values.astype(np.int64)
        usf = lambda t: np.clip(np.round(np.asarray(t) * 1e3).astype(np.int64) + OFF_US, 0, (1 << BITS) - 1)
        has = sub.lev.values >= 0
        for nm, a_off, b_off in (("pre", -10_000.0, 0.0), ("c10", 0.0, 10_000.0), ("c60", 0.0, 60_000.0), ("w", -10_000.0, 10_000.0)):
            fo = flows(D.comp, D.ES_s, D.EK_s, np.where(has, keyv, 0), usf(tc + a_off), usf(tc + b_off))
            fo[~has] = 0.0
            df.loc[df.index[cidx], f"dec_{nm}"] = fo[:, 0]
            df.loc[df.index[cidx], f"inc_{nm}"] = fo[:, 1]
            df.loc[df.index[cidx], f"min_{nm}"] = fo[:, 2]
        for nm, a_off, b_off in (("c10", 0.0, 10_000.0), ("c60", 0.0, 60_000.0), ("w", -10_000.0, 10_000.0)):
            df.loc[df.index[cidx], f"nvol_{nm}"] = [D.nasdaq_vol_at(p, t + a_off, t + b_off) for p, t in zip(sub.P.values, tc)]
        for off in (-30, -10, -2, 0, 2, 10, 60):
            S_o, _ = D.size_at(sub.lev.values, sub.side.values, tc + off * 1000.0)
            df.loc[df.index[cidx], f"S_t{off:+d}"] = S_o
        # post-break: air pocket and next heavy level at t_break - latency (held breaks only)
        held = np.flatnonzero((sub.cls.values == 0))
        if held.size:
            tb = tc[held] + sub.t_res_ms.values[held]
            ts_b = tb - lat
            o = np.argsort(ts_b, kind="stable")
            sb = sub.iloc[held].iloc[o]
            mb = D.mid_at(ts_b[o])
            thr_b = D.flow(ts_b[o])
            outb = np.zeros((held.size, 13))
            sweep_state(D.ev_ms, D.EK, D.ES, D.EN, D.NK, D.px, ts_b[o], sb.P.values, sb.lev.values.astype(np.int64), sb.side.values.astype(np.int64),
                        mb, sb.u.values, thr_b, sb.tick.values, outb)
            inv = np.empty_like(o)
            inv[o] = np.arange(o.size)
            outb = outb[inv]
            ix = df.index[cidx][held]
            df.loc[ix, "air_beyond"] = outb[:, 7]
            df.loc[ix, "air_flow"] = thr_b[inv]
            df.loc[ix, "next_heavy_px_b"] = outb[:, 8]
    df["round"] = is_round(df.P.values)
    df["lat_s"] = lat_s
    df["year"] = int(D.date[:4])
    df.attrs["excl"] = excl
    return df


def event_rows(ticker: str, date: str, ds, ms, feed_mod, session_window, force: bool = False) -> pd.DataFrame:
    """Cached rows of one event day (parquet), deterministic. 2025 is refused; 2024 needs LC_ALLOW_2024=1 (the one-time final read)."""
    y = int(date[:4])
    if y >= 2025:
        raise PermissionError("2025 is sealed (D40)")
    if y == 2024 and os.environ.get("LC_ALLOW_2024") != "1":
        raise PermissionError("2024 is the held-out final slice: set LC_ALLOW_2024=1 only for the single frozen read")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{ticker}_{date}_v{VERSION}.parquet"
    if f.exists() and not force:
        return pd.read_parquet(f)
    D = Day(ticker, date, ds, ms, feed_mod, session_window)
    df = run_event(D)
    tmp = f.with_suffix(f".{os.getpid()}.tmp")
    df.to_parquet(tmp)
    os.replace(tmp, f)
    return df
