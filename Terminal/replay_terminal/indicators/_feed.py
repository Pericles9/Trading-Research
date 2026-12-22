"""What an indicator reads: the Feed (a `trades` and a `quotes` Stream, cut at the replay clock) and its causal helpers.

Axis. Times are float64 ms since 04:00 ET of the EVENT day, the chart's own axis. Sessions sit in fixed 16 h slots laid end to end
(slot k = [k * DAY_MS, (k + 1) * DAY_MS); k = -1 is the prior session, its 16:00 close at -4 h). Nights and weekends are not on the
axis. A slot's 04:00 is `slot_start(t)`; "session-relative" times (RTH_OPEN = 09:30 = 5.5 h) are ms after it.

Causality. Every helper takes a grid of times g and answers from the rows stamped at or before u = g - lag (the lag is the pipeline
latency the user asked for), so the value at g can never depend on a later row. In Replay the Feed is also physically cut at the clock
minus the lag: rows after it are not in any array. Every array a plug-in can reach is read-only.

Sessions. Helpers are SESSION-LOCAL by default: windows, anchors, EMAs and bar recursions restart at 04:00 of the session holding u,
so a value never depends on which earlier sessions the server happened to load (that depends on the chart's view). A plug-in that wants
memory across sessions passes session_local=False and declares `sessions_back=N` on its Indicator so the server loads N more sessions.
A grid time in a session that is not loaded (no data for that name) gives NaN.

NaN rows are skipped by every helper (a quote with bid <= 0 or a crossed book has NaN `mid` / `spread_bps`), so a mean over "spread_bps"
is already a mean over valid quotes.

This module is infrastructure: the loader never treats it as a plug-in (leading underscore). Plug-ins import from `.base`.
"""
from __future__ import annotations

import math
import threading
import warnings
from collections import OrderedDict

import numpy as np

S, MIN, H = 1_000.0, 60_000.0, 3_600_000.0
DAY_MS = 57_600_000.0                       # one session slot: 04:00-20:00
RTH_OPEN, RTH_CLOSE = 5.5 * H, 12.0 * H     # 09:30 and 16:00, session-relative (ms after 04:00)
TOUCH_TOL = 1e-5                            # $: a print is "at" the bid or ask when within this of it (half the finest tick, $0.0001)
MIN_HALF_LIFE_MS = 100.0
_LN2 = math.log(2.0)
_CHUNK = 500.0                              # e-folding times per EMA chunk: exp(500) ~ 1e217 stays far from overflow
_BLOCK = 256                                # rows per block of the range-max / range-min structure
LN10 = math.log(10.0)
EULER_GAMMA = 0.5772156649015329
HG_SIGMA = 16.0                             # bins per kernel width in the half-Gaussian helpers
HG_TRUNC = 4.0                              # the kernel is cut at this many widths (and a session needs this much history first)
HG_MIN_MS, HG_MAX_MS = 500.0, 3_600_000.0   # scale range of the half-Gaussian helpers
HG_NEFF_COEF = math.sqrt(math.pi)           # n_eff = HG_NEFF_COEF * scale * rate for the one-sided kernel
HG_NORM = math.sqrt(math.pi / 2.0)          # integral of the one-sided kernel exp(-u^2 / 2 s^2), u >= 0, in units of s
_HG_Z = (np.arange(int(HG_SIGMA * HG_TRUNC) + 1) + 0.5) / HG_SIGMA      # lag of tap j, in kernel widths (bin midpoints)
_HG_K0 = np.exp(-0.5 * _HG_Z ** 2)                                       # kernel
_HG_K2 = _HG_K0 * _HG_Z ** 2                                             # kernel * z^2  (the d/dln s partner)
_HG_KH = np.exp(-_HG_Z ** 2)                                             # squared kernel (for n_eff)


def _ro(a):
    v = np.asarray(a).view()
    v.flags.writeable = False
    return v


def _nbytes(v) -> int:
    if isinstance(v, np.ndarray):
        return int(v.nbytes)
    if isinstance(v, dict):
        return sum(_nbytes(x) for x in v.values())
    if isinstance(v, (tuple, list)):
        return sum(_nbytes(x) for x in v)
    return 64


def slot_start(u):
    """04:00 (axis ms) of the session slot holding each time."""
    return np.floor(np.asarray(u, dtype=np.float64) / DAY_MS) * DAY_MS


def _f64(a):
    return np.asarray(a, dtype=np.float64)


class Warp:
    """The ACTIVE CLOCK: real time minus the time spent inside halts. A(x) = x - (halted time in [04:00 of x's session, x]), so a session slot keeps its
    own 04:00 and `slot_start(A(x)) == slot_start(x)`. Every duration an indicator measures (a window of 60 s, a half-life, a kernel width, the time since a
    print) is taken on this clock, so a five-minute pause is not five minutes of silence. With no halts it is the identity (the same array comes back).
    `starts`/`ends`: halt intervals in axis ms, disjoint; a halt is the closed interval [start, end] (the reopen cross sits at `end`)."""

    def __init__(self, starts=(), ends=()):
        s, e = _f64(starts).ravel(), _f64(ends).ravel()
        o = np.argsort(s, kind="stable")
        self.s, self.e = s[o], e[o]
        self.n = int(self.s.size)
        self.slot = slot_start(self.s)
        d = self.e - self.s
        cum = np.zeros(self.n)
        for i in range(1, self.n):
            cum[i] = cum[i - 1] + d[i - 1] if self.slot[i] == self.slot[i - 1] else 0.0
        self.cum = cum

    def _k(self, x):
        k = np.searchsorted(self.s, x, "right") - 1
        kk = np.maximum(k, 0)
        return k, kk, (k >= 0) & (self.slot[kk] == slot_start(x))

    def A(self, x):
        """Active time at real time(s) x (inside a halt it is frozen at the halt's start)."""
        x = _f64(x)
        if not self.n:
            return x
        _, kk, same = self._k(x)
        done = np.where(same, self.cum[kk] + np.clip(x - self.s[kk], 0.0, self.e[kk] - self.s[kk]), 0.0)
        return x - done

    def inv(self, y):
        """The real time at which the active clock read y (the earliest such time; the inverse of A where A is strictly increasing)."""
        y = _f64(y)
        if not self.n:
            return y
        a = self.s - self.cum                                         # the active time at which each halt happens (increasing across slots too)
        k = np.searchsorted(a, y, "left")                             # halts that happened strictly before y on the active clock
        kk = np.maximum(k - 1, 0)
        d = self.e - self.s
        before = np.where((k > 0) & (self.slot[kk] == slot_start(y)), self.cum[kk] + d[kk], 0.0)
        return y + before

    def inside(self, x):
        """True where the market was halted at real time x: start < x <= end (the reopen cross itself is the first moment it is not)."""
        x = _f64(x)
        if not self.n:
            return np.zeros(x.shape, dtype=bool)
        _, kk, same = self._k(x)
        return same & (x > self.s[kk]) & (x <= self.e[kk])


NO_WARP = Warp()


# ---------------------------------------------------------------------------------------------------------- derived columns
def _trade_dollar(b):
    return _f64(b.column("price")) * _f64(b.column("size"))


def _q_valid(b):
    bid, ask = _f64(b.column("bid")), _f64(b.column("ask"))
    return (bid > 0) & (ask >= bid) & np.isfinite(bid) & np.isfinite(ask)


def _q_mid(b):
    ok = b.column("valid")
    return np.where(ok, (_f64(b.column("bid")) + _f64(b.column("ask"))) / 2.0, np.nan)


def _q_spread(b):
    ok = b.column("valid")
    return np.where(ok, _f64(b.column("ask")) - _f64(b.column("bid")), np.nan)


def _q_spread_bps(b):
    m = b.column("mid")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(m > 0, b.column("spread") / m * 1e4, np.nan)


def _q_imbalance(b):
    bs, as_ = _f64(b.column("bsz")), _f64(b.column("asz"))
    den = bs + as_
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, (bs - as_) / den, np.nan)


def _session_bounds(t):
    k = np.floor(t / DAY_MS)
    st = np.concatenate(([0], np.flatnonzero(np.diff(k)) + 1)) if t.size else np.zeros(0, np.int64)
    return st, np.concatenate((st[1:], [t.size]))


def _px_med3(b):
    """Median of the last three prints of the session (the print itself, then the two before it): a single bad print never shows."""
    P = _f64(b.column("price"))
    out = P.copy()
    if P.size >= 3:
        out[2:] = np.median(np.vstack([P[2:], P[1:-1], P[:-2]]), axis=0)
        k = np.floor(b.t / DAY_MS)
        bad = k[2:] != k[:-2]
        out[2:][bad] = P[2:][bad]
    return out


def _cummax(b, col):
    """(running maximum of a column since the session's 04:00, the time it was first reached), per row."""
    def build():
        P, t = _f64(b.column(col)), b.t
        hi, ht = np.full(P.size, np.nan), np.full(P.size, np.nan)
        for s, e in zip(*_session_bounds(t)):
            x = np.where(np.isfinite(P[s:e]), P[s:e], -np.inf)
            cm = np.maximum.accumulate(x)
            new = np.concatenate(([True], cm[1:] > cm[:-1]))
            idx = np.maximum.accumulate(np.where(new, np.arange(e - s), 0))
            hi[s:e], ht[s:e] = np.where(np.isfinite(cm), cm, np.nan), t[s:e][idx]
        return hi, ht
    return b.memo(("cummax", col), build)


def _q_micro(b):
    bid, ask, bs, as_ = (_f64(b.column(k)) for k in ("bid", "ask", "bsz", "asz"))
    den = bs + as_
    ok = b.column("valid") & (den > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(ok, (ask * bs + bid * as_) / den, np.nan)


def _q_micro_tilt(b):
    m, mp = b.column("mid"), b.column("microprice")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(m > 0, (mp - m) / m * 1e4, np.nan)


def _q_chg_t(b):
    """Stamp of each valid quote at which the best bid or ask PRICE differed from the previous valid quote (and each session's first valid
    quote); NaN elsewhere. `last("chg_t")` is the time the touch last moved."""
    t = b.t
    out = np.full(t.size, np.nan)
    idx = np.flatnonzero(b.column("valid"))
    if idx.size:
        bid, ask, k = _f64(b.column("bid"))[idx], _f64(b.column("ask"))[idx], np.floor(t[idx] / DAY_MS)
        chg = np.ones(idx.size, bool)
        chg[1:] = (bid[1:] != bid[:-1]) | (ask[1:] != ask[:-1]) | (k[1:] != k[:-1])
        out[idx[chg]] = t[idx[chg]]
    return out


def _q_imb_run(b):
    """Signed length of the current run of same-sign imbalance updates (+3: three bid-heavy updates in a row), restarting each session."""
    imb, t = _f64(b.column("imbalance")), b.t
    out = np.full(t.size, np.nan)
    idx = np.flatnonzero(np.isfinite(imb))
    if idx.size:
        sg, k = np.sign(imb[idx]), np.floor(t[idx] / DAY_MS)
        new = np.ones(idx.size, bool)
        new[1:] = (sg[1:] != sg[:-1]) | (k[1:] != k[:-1])
        run = np.arange(idx.size) - np.maximum.accumulate(np.where(new, np.arange(idx.size), 0)) + 1
        out[idx] = sg * run
    return out


def _q_imb_persist(n):
    def f(b):
        imb, run = _f64(b.column("imbalance")), b.column("imb_run")
        return np.where(np.isfinite(imb), np.where(np.abs(run) >= n, imb, 0.0), np.nan)
    return f


def _collapse_keep(b, tol_ms: float):
    """The prints kept when ties are collapsed: the first print of each run of identical stamps (tol 0), and with a tolerance also
    dropping a print that follows the last KEPT print by less than tol_ms (a dead time, restarted every session)."""
    def build():
        t = b.t
        keep = np.ones(t.size, bool)
        if t.size > 1:
            keep[1:] = t[1:] != t[:-1]
        if tol_ms > 0 and t.size > 1:
            idx = np.flatnonzero(keep)
            tt = t[idx]
            new = np.concatenate(([True], (np.diff(tt) >= tol_ms) | (np.diff(np.floor(tt / DAY_MS)) != 0)))   # starts a chain: always kept
            out = new.copy()
            tl, last, chain = tt.tolist(), 0.0, -1
            head = np.maximum.accumulate(np.where(new, np.arange(tt.size), 0)).tolist()     # index of each print's chain start
            for i in np.flatnonzero(~new).tolist():
                if head[i] != chain:
                    chain, last = head[i], tl[head[i]]
                if tl[i] - last >= tol_ms:
                    out[i] = True
                    last = tl[i]
            keep = np.zeros(t.size, bool)
            keep[idx[out]] = True
        return keep
    return b.memo(("keep", float(tol_ms)), build)


def _collapse_cols(sfx: str, tol_ms: float):
    def distinct(b):
        return _collapse_keep(b, tol_ms)

    def log_gap(b):
        t = b.ta
        out = np.full(t.size, np.nan)
        k = np.flatnonzero(_collapse_keep(b, tol_ms))
        if k.size > 1:
            tt = t[k]
            same = np.diff(np.floor(tt / DAY_MS)) == 0                 # no gap across a session boundary
            with np.errstate(divide="ignore", invalid="ignore"):
                lg = np.log10(np.diff(tt) / 1000.0)
            out[k[1:][same]] = lg[same]
        return out

    def gap_s(b):
        out = np.full(b.t.size, np.nan)
        k = np.flatnonzero(_collapse_keep(b, tol_ms))
        if k.size > 1:
            tt = b.ta[k]
            same = np.diff(np.floor(tt / DAY_MS)) == 0
            out[k[1:][same]] = (np.diff(tt) / 1000.0)[same]
        return out
    return {"distinct" + sfx: distinct, "log_gap" + sfx: log_gap, "gap_s" + sfx: gap_s}


COLLAPSE_TOLERANCES = (("", 0.0), ("_1ms", 1.0), ("_10ms", 10.0), ("_100ms", 100.0))
TRADE_DERIVED = {"dollar": _trade_dollar, "px_med3": _px_med3,
                 "hi_raw": lambda b: _cummax(b, "price")[0], "hi_raw_t": lambda b: _cummax(b, "price")[1],
                 "hi_m3": lambda b: _cummax(b, "px_med3")[0], "hi_m3_t": lambda b: _cummax(b, "px_med3")[1]}
for _sfx, _tol in COLLAPSE_TOLERANCES:
    TRADE_DERIVED.update(_collapse_cols(_sfx, _tol))
PERSIST_RUNS = (2, 3, 5, 10)
QUOTE_DERIVED = {"valid": _q_valid, "mid": _q_mid, "spread": _q_spread, "spread_bps": _q_spread_bps, "imbalance": _q_imbalance,
                 "microprice": _q_micro, "micro_tilt_bps": _q_micro_tilt, "chg_t": _q_chg_t, "imb_run": _q_imb_run,
                 **{f"imb_p{n}": _q_imb_persist(n) for n in PERSIST_RUNS}}
TRADE_COLUMNS = (("price", "size", "dollar", "px_med3", "hi_raw", "hi_raw_t", "hi_m3", "hi_m3_t")
                 + tuple(f"{c}{s}" for s, _ in COLLAPSE_TOLERANCES for c in ("distinct", "log_gap", "gap_s")))
QUOTE_COLUMNS = ("bid", "ask", "bsz", "asz", "valid", "mid", "spread", "spread_bps", "imbalance", "microprice", "micro_tilt_bps", "chg_t", "imb_run",
                 *(f"imb_p{n}" for n in PERSIST_RUNS))


class _Base:
    """One UNCUT stream (every loaded row) with its caches. Never handed to a plug-in: a Stream exposes only the rows up to its cut.
    Every cached structure is forward-only (prefix sums, forward fills, recursions) or is only ever read at rows below the cut, so a
    value computed through it equals the value computed from the cut rows alone (the self-test checks this for every plug-in)."""

    BUDGET = 640 * 2**20                     # bytes of cached columns / sums per stream; least recently used entries go first

    def __init__(self, t, cols: dict, derive: dict, names: tuple):
        self.t = _f64(t)
        self.ta = self.t                                              # the rows' ACTIVE times (halted time removed); the same array when there are no halts
        self.cols = {k: np.asarray(v) for k, v in cols.items()}
        self.n = int(self.t.size)
        self.derive, self.names = dict(derive), tuple(names)          # a copy: a Source may add cross-stream columns
        self.cache: OrderedDict = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        for k, v in self.cols.items():
            if v.shape != self.t.shape:
                raise ValueError(f"column {k} has {v.shape} rows, times have {self.t.shape}")

    def column(self, name: str):
        if name == "t":
            return _ro(self.t)
        if name in self.cols:
            return _ro(self.cols[name])
        if name not in self.derive:
            raise KeyError(f"no column '{name}' (have: {', '.join(self.names)})")
        return self.memo(("col", name), lambda: _ro(self.derive[name](self)))

    def memo(self, key, fn):
        """A cached structure (built on first use). The cache is bounded: when it passes BUDGET bytes the least recently used entries
        are dropped (and rebuilt if asked for again), so a busy day with many indicators cannot grow without limit."""
        with self._lock:
            hit = self.cache.get(key)
            if hit is not None:
                self.cache.move_to_end(key)
                return hit
        val = fn()                                                  # built outside the lock: other indicators keep reading meanwhile
        size = _nbytes(val)
        with self._lock:
            if key not in self.cache:
                self.cache[key] = val
                self._bytes += size
                while self._bytes > self.BUDGET and len(self.cache) > 1:
                    _, old = self.cache.popitem(last=False)
                    self._bytes -= _nbytes(old)
            return self.cache.get(key, val)


# ---------------------------------------------------------------------------------------------------------- range max / min
def _range_struct(x: np.ndarray, op, fill: float):
    n = x.size
    nb = max(1, -(-n // _BLOCK))
    X = np.full(nb * _BLOCK, fill)
    X[:n] = x
    X = X.reshape(nb, _BLOCK)
    pre = op.accumulate(X, axis=1).ravel()                       # op of the block from its start to each row
    suf = op.accumulate(X[:, ::-1], axis=1)[:, ::-1].ravel()     # op of the block from each row to its end
    st = [op.reduce(X, axis=1)]                                  # sparse table over block results
    j = 1
    while (1 << j) <= nb:
        prev, h = st[-1], 1 << (j - 1)
        st.append(op(prev[:-h], prev[h:]))
        j += 1
    return {"x": np.append(x, fill), "pre": pre, "suf": suf, "st": st}


def _range_query(s, lo, hi, op, fill):
    """op over rows [lo, hi) for each query with lo < hi; uses only rows inside each range."""
    a, b = lo, hi - 1
    ba, bb = a // _BLOCK, b // _BLOCK
    out = np.empty(a.size)
    same = ba == bb
    if same.any():
        idx = np.empty(2 * int(same.sum()), dtype=np.int64)
        idx[0::2], idx[1::2] = a[same], hi[same]
        out[same] = op.reduceat(s["x"], idx)[0::2]
    d = ~same
    if d.any():
        r = op(s["suf"][a[d]], s["pre"][b[d]])
        L, R = ba[d] + 1, bb[d] - 1
        has = L <= R
        if has.any():
            ln = (R - L + 1)[has]
            j = np.floor(np.log2(ln)).astype(np.int64)
            mid = np.full(ln.size, fill)
            for jj in np.unique(j):
                m = j == jj
                tab = s["st"][jj]
                Lm, Rm = L[has][m], R[has][m]
                mid[m] = op(tab[Lm], tab[Rm - (1 << int(jj)) + 1])
            r[has] = op(r[has], mid)
        out[d] = r
    return out


# ---------------------------------------------------------------------------------------------------------- stream
class Stream:
    """The rows of one side (trades or quotes) up to the cut, read-only, with causal helpers evaluated on a grid of times.

    Columns (also attributes: `feed.trades.price`):
      trades: t, price, size, dollar (= price * size); distinct (first print of each run of identical stamps), log_gap (log10 of the
              seconds since the previous distinct print, NaN on the others and at each session's first); the same two with a dead-time
              collapse: distinct_1ms / _10ms / _100ms and log_gap_1ms / _10ms / _100ms (a print within the tolerance of the last kept
              print is dropped). Pass them as `where="distinct"` / `values="log_gap"` to the kernel and rate helpers.
      quotes: t, bid, ask, bsz, asz, valid (0 < bid <= ask), mid, spread, spread_bps (NaN unless valid), imbalance ((bsz-asz)/(bsz+asz))

    `values` / `weights` / `where` arguments take a column name (fast: cached) or an array with one entry per row (`len(stream)`).
    Range arguments, shared by the windowed helpers:
      window_ms   rows stamped in (u - window_ms, u]
      since       session-relative anchor (ms after 04:00 of u's session; RTH_OPEN = 09:30): rows in [anchor, u]; NaN while u < anchor
      session_local   (default True) never reach back past 04:00 of u's session
    """

    def __init__(self, base: _Base, k: int, lag_ms: float, slots: np.ndarray, as_of_ms, warp: Warp = NO_WARP):
        self._b, self.n, self.lag_ms, self._slots, self._as_of, self._w = base, int(k), float(lag_ms), slots, as_of_ms, warp
        self.t = _ro(base.t[: self.n])
        self.ta = _ro(base.ta[: self.n])                            # the same rows on the active clock (halts removed): what every duration is measured on

    def __len__(self):
        return self.n

    def __repr__(self):
        return f"<Stream {self.n} rows; columns: {', '.join(self.columns)}>"

    @property
    def columns(self):
        return self._b.names

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self.col(name)
        except KeyError as e:
            raise AttributeError(str(e)) from None

    def col(self, x):
        """A column (by name) or an array of per-row values, read-only, cut at the clock."""
        if isinstance(x, str):
            return self._b.column(x)[: self.n]
        a = np.asarray(x)
        if a.shape != (self.n,):
            raise ValueError(f"per-row values must have one entry per row of this stream ({self.n}), got shape {a.shape}")
        return a

    # ---------------------------------------------------------------- ranges
    def u(self, grid):
        g = _f64(grid)
        if g.ndim != 1:
            raise ValueError("grid must be a 1-D array of times")
        return g - self.lag_ms

    def _range(self, grid, window_ms=None, since=None, session_local=True, rows=()):
        for x in rows:                                              # per-row arrays are checked up front, not only when a range is non-empty
            if x is not None:
                self.col(x)
        u = self.u(grid)
        t = self.t
        hi = np.searchsorted(t, u, "right")
        ss = slot_start(u)
        ok = np.isin(ss, self._slots)                              # a session that is not loaded has no data: NaN, not zero
        lo = np.searchsorted(t, ss, "left") if session_local else np.zeros_like(hi)
        if window_ms is not None:
            w = float(window_ms)
            if not w > 0:
                raise ValueError("window_ms must be > 0")
            lo = np.maximum(lo, np.searchsorted(self.ta, self._w.A(u) - w, "right"))      # a window is W of ACTIVE time: halts do not count
        if since is not None:
            a = ss + float(since)
            lo = np.maximum(lo, np.searchsorted(t, a, "left"))
            ok &= u >= a
        return np.minimum(lo, hi), hi, ok, u

    # ---------------------------------------------------------------- per-row terms and prefix sums
    def _named(self, *xs):
        return all(x is None or isinstance(x, str) for x in xs)

    def _vals(self, x, full):
        if isinstance(x, str):
            v = self._b.column(x)
            return _f64(v if full else v[: self.n])
        return _f64(self.col(x))

    def _mask(self, values, weights, where, full):
        n = self._b.n if full else self.n
        m = np.ones(n, dtype=bool)
        X = W = None
        if values is not None:
            X = self._vals(values, full)
            m &= np.isfinite(X)
        if weights is not None:
            W = self._vals(weights, full)
            m &= np.isfinite(W)
        if where is not None:
            wm = self._b.column(where) if isinstance(where, str) else self.col(where)
            wm = np.asarray(wm[: n] if isinstance(where, str) else wm)
            m &= wm.astype(bool)
        return X, W, m

    def _prefix(self, kind, values=None, weights=None, where=None):
        """Cumulative sums with a leading 0 (P[i] = sum over rows < i). kind: 'n' (valid rows) or 'x'. Global, for counts (exact in
        float64) and for ranges that may cross sessions (session_local=False)."""
        def build(full):
            X, _, m = self._mask(values, weights, where, full)
            terms = m.astype(np.float64) if kind == "n" else np.where(m, X, 0.0)
            return np.concatenate(([0.0], np.cumsum(terms)))
        if self._named(values, weights, where):
            return self._b.memo(("pre", kind, values, weights, where), lambda: build(True))[: self.n + 1]
        return build(False)

    def _first_rows(self, full, per_session=True):
        """True at the first row of each session (rows are in time order, sessions in slot order); only row 0 when not per_session."""
        def build():
            t = self._b.t
            if not t.size:
                return np.zeros(0, bool)
            if not per_session:
                f = np.zeros(t.size, bool)
                f[0] = True
                return f
            return np.concatenate(([True], np.diff(np.floor(t / DAY_MS)) != 0))
        f = self._b.memo(("first_rows", per_session), build)
        return f if full else f[: self.n]

    def _local(self, kind, values=None, weights=None, where=None, per_session=True):
        """INCLUSIVE cumulative sums of the kind's terms, restarting at each session's first row (or only at row 0): 'x', 'w', 'wx' or
        'wxx' (squares centred on the segment's first valid value; that centre per row is returned too). Restarting per session keeps
        the sums small and makes a session's numbers bitwise identical whatever earlier sessions are loaded."""
        def build(full):
            X, W, m = self._mask(values, weights, where, full)
            w = W if W is not None else 1.0
            if kind == "x":
                terms = np.where(m, X, 0.0)
            elif kind == "w":
                terms = np.where(m, w, 0.0) * np.ones(m.size)
            elif kind == "wx":
                terms = np.where(m, X * w, 0.0)
            else:
                terms = None
            first = self._first_rows(full, per_session)
            starts = np.concatenate((np.flatnonzero(first), [m.size]))
            out = np.empty(m.size)
            centre = np.zeros(m.size) if kind == "wxx" else None
            for s, e in zip(starts[:-1], starts[1:]):
                if kind == "wxx":
                    ms = m[s:e]
                    c = X[s:e][ms][0] if ms.any() else 0.0
                    d = X[s:e] - c
                    seg = np.where(ms, d * d * (W[s:e] if W is not None else 1.0), 0.0)
                    centre[s:e] = c
                else:
                    seg = terms[s:e]
                out[s:e] = np.cumsum(seg)
            return (out, centre) if kind == "wxx" else out
        if self._named(values, weights, where):
            r = self._b.memo(("loc", kind, values, weights, where, per_session), lambda: build(True))
            return (r[0][: self.n], r[1][: self.n]) if kind == "wxx" else r[: self.n]
        return build(False)

    def _between(self, kind, lo, hi, values=None, weights=None, where=None, local=True):
        """Sum of the kind's terms over rows [lo, hi) for each range (0 when empty); for 'wxx' also the centre used and the size of
        the running totals subtracted (their rounding bounds the result's).
        local: the range lies inside one session (session_local helpers), so per-session sums are used."""
        out = np.zeros(lo.size)
        cen, big = np.zeros(lo.size), np.zeros(lo.size)            # 'wxx': the centre, and the size of the running totals subtracted
        q = hi > lo
        if q.any():
            C = self._local(kind, values, weights, where, per_session=local)
            if kind == "wxx":
                C, centre = C
            first = self._first_rows(False, per_session=local)
            lq, hq = lo[q], hi[q]
            before = np.where(first[lq], 0.0, C[np.maximum(lq - 1, 0)])
            out[q] = C[hq - 1] - before
            if kind == "wxx":
                cen[q] = centre[lq]
                big[q] = np.abs(C[hq - 1]) + np.abs(before)
        return (out, cen, big) if kind == "wxx" else out

    def _ffill(self, values, where):
        """Index of the last valid row at or before each row (-1 before the first)."""
        def build(full):
            _, _, m = self._mask(values, None, where, full)
            return np.maximum.accumulate(np.where(m, np.arange(m.size), -1))
        if self._named(values, where):
            return self._b.memo(("ff", values, where), lambda: build(True))[: self.n]
        return build(False)

    # ---------------------------------------------------------------- helpers
    def count(self, grid, window_ms=None, since=None, where=None, session_local=True):
        """Number of rows (where `where` holds) in the range, as of each grid time."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (where,))
        P = self._prefix("n", where=where) if where is not None else None
        out = (P[hi] - P[lo]) if P is not None else (hi - lo).astype(np.float64)
        return np.where(ok, out, np.nan)

    def sum(self, values, grid, window_ms=None, since=None, where=None, session_local=True):
        """Sum of `values` over the rows in the range (NaN values skipped; 0 when the range is empty)."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, where))
        return np.where(ok, self._between("x", lo, hi, values, None, where, session_local), np.nan)

    def mean(self, values, grid, window_ms=None, since=None, weights=None, where=None, session_local=True):
        """(Weighted) mean of `values` over the rows in the range; NaN when it holds no valid row. VWAP = mean("price", weights="size")."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, weights, where))
        num = self._between("wx", lo, hi, values, weights, where, session_local)
        d = self._between("w", lo, hi, values, weights, where, session_local)
        with np.errstate(invalid="ignore", divide="ignore"):
            out = num / d
        return np.where(ok & (d > 0), out, np.nan)

    def std(self, values, grid, window_ms=None, since=None, weights=None, where=None, session_local=True):
        """(Weighted) population standard deviation of `values` over the rows in the range; NaN when it holds no valid row."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, weights, where))
        d = self._between("w", lo, hi, values, weights, where, session_local)
        num = self._between("wx", lo, hi, values, weights, where, session_local)
        sq, c, big = self._between("wxx", lo, hi, values, weights, where, session_local)
        with np.errstate(invalid="ignore", divide="ignore"):
            m1 = num / d - c                                        # mean, measured from the same centre as the squares
            var = sq / d - m1 * m1
            # the sums are differences of running totals; a variance below their rounding (a window of one print, or of equal prints)
            # is 0, not the 1e-8 left over from subtracting two large totals
            var = np.where(var <= 1e-13 * big / d, 0.0, var)
        return np.where(ok & (d > 0), np.sqrt(np.maximum(var, 0.0)), np.nan)

    def _extreme(self, op, fill, values, grid, window_ms, since, where, session_local):
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, where))
        out = np.full(lo.size, np.nan)
        q = ok & (hi > lo)
        if not q.any():
            return out

        def build(full):
            X, _, m = self._mask(values, None, where, full)
            return _range_struct(np.where(m, X, fill), op, fill)
        s = self._b.memo(("rng", op.__name__, values, where), lambda: build(True)) if self._named(values, where) else build(False)
        r = _range_query(s, lo[q], hi[q], op, fill)
        r[np.isinf(r)] = np.nan                                     # only invalid rows in the range
        out[q] = r
        return out

    def max(self, values, grid, window_ms=None, since=None, where=None, session_local=True):
        """Largest valid value in the range (NaN when none)."""
        return self._extreme(np.maximum, -np.inf, values, grid, window_ms, since, where, session_local)

    def min(self, values, grid, window_ms=None, since=None, where=None, session_local=True):
        """Smallest valid value in the range (NaN when none)."""
        return self._extreme(np.minimum, np.inf, values, grid, window_ms, since, where, session_local)

    def last(self, values, grid, window_ms=None, since=None, where=None, session_local=True):
        """Value of the latest valid row in the range (the last price, the last valid mid); NaN when none."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, where))
        ff = self._ffill(values, where)
        out = np.full(lo.size, np.nan)
        j = np.where(hi > 0, ff[np.maximum(hi - 1, 0)] if ff.size else -1, -1)
        q = ok & (j >= lo) & (j >= 0)
        if q.any():
            out[q] = self._vals(values, False)[j[q]]
        return out

    def first(self, values, grid, window_ms=None, since=None, where=None, session_local=True):
        """Value of the earliest valid row in the range (the window's open); NaN when none."""
        lo, hi, ok, _ = self._range(grid, window_ms, since, session_local, (values, where))
        Pn = self._prefix("n", values, where=where)
        out = np.full(lo.size, np.nan)
        q = ok & (Pn[hi] > Pn[lo])
        if q.any():
            j = np.searchsorted(Pn, Pn[lo[q]] + 1, "left") - 1
            out[q] = self._vals(values, False)[j]
        return out

    def rate(self, grid, window_ms, per_ms=MIN, values=None, where=None):
        """Rows (or the sum of `values`) per `per_ms` over the trailing window, session-local. Early in a session the denominator is
        the time since its 04:00, so the first minutes are not diluted."""
        lo, hi, ok, u = self._range(grid, window_ms, None, True, (values, where))
        if values is not None:
            tot = self._between("x", lo, hi, values, None, where, True)
        elif where is not None:
            P = self._prefix("n", where=where)
            tot = P[hi] - P[lo]
        else:
            tot = (hi - lo).astype(np.float64)
        span = np.minimum(float(window_ms), self._w.A(u) - slot_start(u))
        with np.errstate(invalid="ignore", divide="ignore"):
            out = tot / (span / float(per_ms))
        return np.where(ok & (span > 0), out, np.nan)

    def _decay(self, values, weights, where, half_life_ms, session_local):
        """Per row (num, den, ref): exponentially decayed sums of w*x and w over the rows so far, in units of exp((t - ref) / tau),
        restarting at each session (session_local) and rebased every _CHUNK e-folding times so nothing overflows."""
        hl = float(half_life_ms)
        if not hl >= MIN_HALF_LIFE_MS:
            raise ValueError(f"half_life_ms must be >= {MIN_HALF_LIFE_MS:g}")
        tau = hl / _LN2

        def build(full):
            X, W, m = self._mask(values, weights, where, full)
            t = self._b.ta if full else self.ta
            n = t.size
            xw = np.where(m, (X if X is not None else 1.0) * (W if W is not None else 1.0), 0.0)
            ww = np.where(m, W if W is not None else 1.0, 0.0)
            num, den, ref = np.empty(n), np.empty(n), np.empty(n)
            if n == 0:
                return num, den, ref
            span = _CHUNK * tau
            if session_local:
                sl = slot_start(t)
                key = np.floor(t / DAY_MS) * 1e7 + np.floor((t - sl) / span)        # (slot index, chunk) as one exact float
            else:
                key = np.floor((t - t[0]) / span)
            cuts = np.flatnonzero(np.diff(key)) + 1
            bounds = np.concatenate(([0], cuts, [n]))
            cn = cd = 0.0
            prev_ref = prev_slot = None
            for s, e in zip(bounds[:-1], bounds[1:]):
                if session_local:
                    sl0 = float(slot_start(t[s]))
                    R = sl0 + math.floor((t[s] - sl0) / span) * span
                    if prev_slot is None or sl0 != prev_slot:
                        cn = cd = 0.0
                    else:
                        f = math.exp(-(R - prev_ref) / tau)
                        cn, cd = cn * f, cd * f
                    prev_slot = sl0
                else:
                    R = float(t[0]) + math.floor((t[s] - t[0]) / span) * span
                    if prev_ref is not None:
                        f = math.exp(-(R - prev_ref) / tau)
                        cn, cd = cn * f, cd * f
                g = np.exp((t[s:e] - R) / tau)
                a = np.cumsum(xw[s:e] * g) + cn
                b = np.cumsum(ww[s:e] * g) + cd
                num[s:e], den[s:e], ref[s:e] = a, b, R
                cn, cd, prev_ref = float(a[-1]), float(b[-1]), R
            return num, den, ref
        if self._named(values, weights, where):
            num, den, ref = self._b.memo(("decay", values, weights, where, hl, session_local), lambda: build(True))
            return num[: self.n], den[: self.n], ref[: self.n], tau
        return (*build(False), tau)

    def _last_row(self, grid, session_local):
        u = self.u(grid)
        j = np.searchsorted(self.t, u, "right") - 1
        ss = slot_start(u)
        ok = np.isin(ss, self._slots) & (j >= 0)
        if session_local:
            ok &= j >= np.searchsorted(self.t, ss, "left")
        return u, j, ok

    def ema(self, values, grid, half_life_ms, weights=None, where=None, session_local=True):
        """Time-decayed mean of `values`: each row weighs 2^(-age / half_life) (times `weights`), so a row half_life_ms old counts
        half as much as a new one. Irregular rows need no resampling. NaN before the first valid row of the session."""
        num, den, _, _ = self._decay(values, weights, where, half_life_ms, session_local)
        _, j, ok = self._last_row(grid, session_local)
        out = np.full(j.size, np.nan)
        if ok.any():
            d = den[j[ok]]
            with np.errstate(invalid="ignore", divide="ignore"):
                out[ok] = np.where(d > 0, num[j[ok]] / d, np.nan)
        return out

    def decayed_sum(self, values, grid, half_life_ms, where=None, session_local=True):
        """Sum of `values` (or of 1 per row when None) with each row decayed by 2^(-age / half_life): a smooth intensity
        (rows per half-life, roughly) that keeps decaying between rows."""
        num, _, ref, tau = self._decay(values, None, where, half_life_ms, session_local)
        u, j, ok = self._last_row(grid, session_local)
        out = np.where(np.isin(slot_start(u), self._slots), 0.0, np.nan)
        if ok.any():
            nj = num[j[ok]]
            ua = self._w.A(u)
            with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
                mag = np.exp(np.log(np.abs(nj)) - (ua[ok] - ref[j[ok]]) / tau)     # in log space: a huge total times a tiny decay does not underflow to 0
            out[ok] = np.where(nj == 0, 0.0, np.sign(nj) * mag)
        return out

    # ---------------------------------------------------------------- the causal half-Gaussian kernel (scale-space instrument)
    def _valid_times(self, where, active=False):
        """Stamps of the rows (where `where` holds) up to the cut, in time order (active=True: on the active clock, for durations)."""
        pick = (lambda b: b.ta) if active else (lambda b: b.t)
        if where is None:
            return self.ta if active else self.t
        if isinstance(where, str):
            full = self._b.memo(("vt", where, active), lambda: _ro(pick(self._b)[np.asarray(self._b.column(where)).astype(bool)]))
            return full[: int(self._prefix("n", where=where)[self.n])]
        return (self.ta if active else self.t)[np.asarray(self.col(where)).astype(bool)]

    def adaptive_rate(self, grid, k=20, where=None, per_ms=S):
        """Rows per `per_ms` (default per second) over the span of the k most recent rows: k / (u - stamp of the (k+1)-th most recent).
        The window shrinks when the tape is busy and stretches when it is quiet, so it is always about k rows wide. NaN until the
        session holds k+1 rows. Never reaches back past 04:00 of u's session."""
        k = int(k)
        if k < 2:
            raise ValueError("k must be >= 2")
        u0 = self.u(grid)
        ss = slot_start(u0)
        ok = np.isin(ss, self._slots)
        u = u0 if self._as_of is None else np.minimum(u0, float(self._as_of))
        ok &= slot_start(u) == ss
        u = self._w.A(u)
        vt = self._valid_times(where, active=True)
        out = np.full(u0.size, np.nan)
        if not vt.size:
            return out
        i = np.searchsorted(vt, u, "right")
        lo = i - k
        ok &= lo >= 0
        t_lo = vt[np.clip(lo, 0, vt.size - 1)]
        ok &= t_lo >= ss
        span = u - t_lo
        ok &= span > 0
        out[ok] = k / span[ok] * float(per_ms)
        return out

    def _hg_setup(self, grid, scale_ms):
        scale = float(scale_ms)
        if not HG_MIN_MS <= scale <= HG_MAX_MS:
            raise ValueError(f"scale must be between {HG_MIN_MS / S:g} and {HG_MAX_MS / S:g} seconds")
        dt = scale / HG_SIGMA
        u0 = self.u(grid)
        ss = slot_start(u0)
        ok = np.isin(ss, self._slots)
        u = u0 if self._as_of is None else np.minimum(u0, float(self._as_of))
        ok &= slot_start(u) == ss
        u = self._w.A(u)                                         # bins are on the active clock: a halt is not a stretch of empty bins
        k = np.floor((u - ss) / dt).astype(np.int64)             # the last bin edge at or before u: only rows BEFORE it are used
        ok &= k * dt > HG_TRUNC * scale                          # needs four kernel widths of this session behind it
        return scale, dt, k, ss, ok

    def _hg_part(self, slot, scale, values, where, part):
        """Per session, one kernel sum of the row counts at every bin RIGHT edge: S0 (kernel), S2 (kernel * z^2), Sh (squared kernel), and
        X0 (kernel * values) when `values` is given. Entry j is the field at edge j + 1, built from bins 0..j only. Bins sit on a lattice
        anchored at 04:00 of the session, so the numbers do not depend on the grid, the zoom or which other sessions are loaded."""
        def counts(full):
            t = self._b.ta if full else self.ta
            X, _, m = self._mask(values, None, where, full)
            a, b = np.searchsorted(t, [slot, slot + DAY_MS], "left")
            rows = np.flatnonzero(m[a:b]) + a
            idx = np.floor((t[rows] - slot) / (scale / HG_SIGMA)).astype(np.int64)
            n = int(idx.max()) + 1 if idx.size else 0
            cnt = np.bincount(idx, minlength=n).astype(np.float64)
            return cnt, (np.bincount(idx, weights=X[rows], minlength=n) if values is not None else None)

        def build(full):
            cnt, cx = (self._b.memo(("hgc", float(slot), scale, values, where), lambda: counts(True)) if full else counts(False))
            src, kern = (cx, _HG_K0) if part == "X0" else (cnt, {"S0": _HG_K0, "S2": _HG_K2, "Sh": _HG_KH}[part])
            out = np.convolve(src, kern) if src.size else np.zeros(0)
            out.flags.writeable = False
            return out
        if self._named(values, where):
            return self._b.memo(("hgp", float(slot), scale, values, where, part), lambda: build(True))
        return build(False)

    def _hg_get(self, grid, scale_ms, values, where, parts):
        scale, dt, k, ss, ok = self._hg_setup(grid, scale_ms)
        out = {p: np.zeros(k.size) for p in parts}
        for slot in np.unique(ss[ok]):
            sel = ok & (ss == slot)
            j = k[sel] - 1                                        # the field at edge k is entry k - 1 (entries past the data are 0)
            for p in parts:
                a = self._hg_part(float(slot), scale, values, where, p)
                v = np.zeros(j.size)
                inr = (j >= 0) & (j < a.size)
                v[inr] = a[j[inr]]
                out[p][sel] = v
        return out, scale, ok

    def kernel_neff(self, grid, scale_ms, values=None, where=None):
        """Effective number of rows under the one-sided half-Gaussian kernel of width `scale_ms` (u in [0, 4 widths], weight
        exp(-u^2 / 2 s^2)): (sum w)^2 / sum w^2. About sqrt(pi) * s * rate. With `values`, the rows are those with a finite value (the
        interval channel). Below ~8 the kernel holds too little data to read: the resolution floor s >= 4.51 / rate.

        Evaluated at the last bin edge (bins of scale/8 anchored at 04:00) at or before u, from rows before that edge only, so it is
        exactly causal and lags u by at most scale/8. NaN until the session holds 4 widths of history."""
        a, _, ok = self._hg_get(grid, scale_ms, values, where, ("S0", "Sh"))
        with np.errstate(invalid="ignore", divide="ignore"):
            n = a["S0"] ** 2 / a["Sh"]
        return np.where(ok & (a["Sh"] > 0), n, np.nan)

    def kernel_rate(self, grid, scale_ms, where=None, min_neff=8.0, per_ms=S):
        """Rows per `per_ms` (default per second) smoothed with the causal half-Gaussian of width `scale_ms` (see kernel_neff for the
        evaluation rule). NaN where the kernel holds fewer than min_neff effective rows (0 disables that blanking)."""
        a, scale, ok = self._hg_get(grid, scale_ms, None, where, ("S0", "Sh"))
        with np.errstate(invalid="ignore", divide="ignore"):
            neff = a["S0"] ** 2 / a["Sh"]
        good = ok & (a["S0"] > 0) & (a["Sh"] > 0) & (neff >= float(min_neff))
        return np.where(good, a["S0"] / (HG_NORM * scale) * float(per_ms), np.nan)

    def kernel_concentration(self, grid, scale_ms, where=None, min_neff=8.0):
        """d ln(rate) / d ln(scale) of kernel_rate = E_w[z^2] - 1 with z = lag / scale: -1 when all the weight sits at zero lag (a
        cluster centred on now), 0 for a steady rate, positive when the nearest rows are far behind. Bounded below by -1 (it saturates)."""
        a, _, ok = self._hg_get(grid, scale_ms, None, where, ("S0", "S2", "Sh"))
        with np.errstate(invalid="ignore", divide="ignore"):
            neff = a["S0"] ** 2 / a["Sh"]
            out = a["S2"] / a["S0"] - 1.0
        return np.where(ok & (a["S0"] > 0) & (a["Sh"] > 0) & (neff >= float(min_neff)), out, np.nan)

    def kernel_mean(self, grid, scale_ms, values, where=None, min_neff=8.0):
        """Kernel-weighted mean of `values` over the rows with a finite value (e.g. "log_gap": the interval channel). NaN where those
        rows hold fewer than min_neff effective rows."""
        a, _, ok = self._hg_get(grid, scale_ms, values, where, ("S0", "Sh", "X0"))
        with np.errstate(invalid="ignore", divide="ignore"):
            neff = a["S0"] ** 2 / a["Sh"]
            out = a["X0"] / a["S0"]
        return np.where(ok & (a["S0"] > 0) & (a["Sh"] > 0) & (neff >= float(min_neff)), out, np.nan)

    def _hg_lattice(self, slot, scale, where, min_neff, lookback_ms, q):
        """Trailing quantile of kernel_rate over the last W lattice samples (the lattice spaced so a lookback holds about 60), per session."""
        def build():
            dt = scale / HG_SIGMA
            step = max(1, int(round(lookback_ms / dt / 60.0)))
            w = max(2, int(math.ceil(lookback_ms / (step * dt))))
            a0, ah = self._hg_part(slot, scale, None, where, "S0"), self._hg_part(slot, scale, None, where, "Sh")
            # past the last row's kernel tail every sample is empty, and a window is empty w samples later: nothing to compute beyond
            n = min(int(DAY_MS / dt // step) + 2, int(a0.size // step) + w + 2)
            edge = np.arange(n, dtype=np.int64) * step                       # bin-edge index of each lattice sample

            def gather(a):
                v, j = np.zeros(n), edge - 1
                inr = (j >= 0) & (j < a.size)
                v[inr] = a[j[inr]]
                return v
            s0, sh = gather(a0), gather(ah)
            with np.errstate(invalid="ignore", divide="ignore"):
                neff = s0 ** 2 / sh
            good = (edge * dt > HG_TRUNC * scale) & (s0 > 0) & (sh > 0) & (neff >= float(min_neff))
            v = np.where(good, s0 / (HG_NORM * scale), np.nan)
            win = np.lib.stride_tricks.sliding_window_view(np.concatenate((np.full(w, np.nan), v)), w)[1:n + 1]
            srt = np.sort(win, axis=1)                                       # NaNs sort last
            c = np.isfinite(win).sum(axis=1)
            pos = np.maximum(c - 1, 0) * q                                   # linear-interpolated quantile of the c finite samples
            lo = np.floor(pos).astype(np.int64)
            hi = np.minimum(lo + 1, np.maximum(c - 1, 0))
            ii = np.arange(n)
            qs = srt[ii, lo] * (1.0 - (pos - lo)) + srt[ii, hi] * (pos - lo)
            qs[c < 30] = np.nan
            qs.flags.writeable = False
            return step, qs
        key = ("hgq", float(slot), scale, where, float(min_neff), float(lookback_ms), float(q))
        return self._b.memo(key, build) if self._named(where) else build()

    def kernel_rate_quantile(self, grid, scale_ms, q=0.9, lookback_ms=300_000.0, where=None, min_neff=8.0, per_ms=S):
        """The q-quantile of kernel_rate over the lookback BEFORE u (sampled on a lattice of about 60 points; needs 30 valid samples),
        in the same units as kernel_rate, so kernel_rate / kernel_rate_quantile > 1 means 'above its own recent q-quantile'."""
        if not 0.0 < q < 1.0:
            raise ValueError("q must be in (0, 1)")
        scale, dt, k, ss, ok = self._hg_setup(grid, scale_ms)
        out = np.full(k.size, np.nan)
        for slot in np.unique(ss[ok]):
            sel = ok & (ss == slot)
            step, qs = self._hg_lattice(float(slot), scale, where, min_neff, float(lookback_ms), float(q))
            jh = np.maximum((k[sel] - 1) // step, 0)                 # newest lattice sample strictly before the bin edge
            inr = jh < qs.size                                       # past the lattice every window is empty: NaN
            v = np.full(jh.size, np.nan)
            v[inr] = qs[jh[inr]] * float(per_ms)
            out[sel] = v
        return out

    def times(self, where=None, active=False):
        """Stamps of the rows (where `where` holds) up to the cut, read-only, in time order. active=True: on the active clock (halts removed), for
        measuring durations between rows and times."""
        return _ro(self._valid_times(where, active))

    def scan(self, key, fn):
        """A FORWARD-ONLY recursion over the rows, built once for the whole loaded day and read at the rows up to the cut. `fn(t, ta, price, size, slots, sub)` gets
        every loaded row (trades only) and returns {name: array with one entry per row}; entry i may depend on rows 0..i and on EARLIER sessions only, never on
        later rows, so the prefix equals what the cut rows alone would give (the self-test checks this like any other look-ahead). `sub(key, thunk)` memoises a
        shared first stage the same way. `key` (hashable) must
        name everything fn depends on. Use it for per-print filters and state machines (a Kalman rate, a Hawkes intensity) that are too slow to rerun per request."""
        b = self._b

        def sub(k, thunk):                                          # a second memoised build inside fn (a shared first stage), full length
            return b.memo(("scan", k), lambda: {n: _ro(np.asarray(v)) for n, v in thunk().items()})
        full = b.memo(("scan", key), lambda: {k: _ro(np.asarray(v)) for k, v in fn(b.t, b.ta, _f64(b.column("price")), _f64(b.column("size")), self._slots, sub).items()})
        return {k: v[: self.n] for k, v in full.items()}

    # ---------------------------------------------------------------- time-weighted mean of a step function
    def _tw(self, values):
        def build(full):
            X, _, m = self._mask(values, None, None, full)
            t = self._b.ta if full else self.ta
            n = t.size
            g, w = np.where(m, X if X is not None else 0.0, 0.0), m.astype(np.float64)
            Nl, Dl = np.zeros(n), np.zeros(n)
            for s0, e0 in zip(*_session_bounds(t)):                          # restart per session: bitwise independent of earlier ones
                dur = np.zeros(e0 - s0)
                dur[:-1] = np.diff(t[s0:e0])
                Nl[s0 + 1:e0] = np.cumsum(g[s0:e0] * dur)[:-1]
                Dl[s0 + 1:e0] = np.cumsum(w[s0:e0] * dur)[:-1]
            return Nl, Dl, g, w
        if self._named(values):
            r = self._b.memo(("tw", values), lambda: build(True))
            return tuple(a[: self.n] for a in r)
        return build(False)

    def tw_mean(self, values, grid, window_ms, coverage=False):
        """TIME-weighted mean of a step function over the trailing window: each row's value lasts until the next row, and a row whose
        value is NaN drops its time from both the sum and the denominator (the research spread rule). Session-local; NaN when no valid
        time. coverage=True also returns the share of the window covered by valid rows."""
        w = float(window_ms)
        if not w > 0:
            raise ValueError("window_ms must be > 0")
        Nl, Dl, g, ww = self._tw(values)
        u0 = self.u(grid)
        ss = slot_start(u0)
        ok = np.isin(ss, self._slots)
        u = self._w.A(u0)                                            # on the active clock: a held quote does not age through a halt
        a = np.maximum(u - w, ss)
        first = np.searchsorted(self.ta, ss, "left")

        def F(x):
            if not self.n:
                return np.zeros(x.size), np.zeros(x.size)
            j = np.searchsorted(self.ta, x, "right") - 1
            good = (j >= first) & (j >= 0)
            jj = np.maximum(j, 0)
            d = x - self.ta[jj]
            return np.where(good, Nl[jj] + g[jj] * d, 0.0), np.where(good, Dl[jj] + ww[jj] * d, 0.0)
        nu, du = F(u)
        na, da = F(a)
        dd = du - da
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.where(ok & (dd > 0), (nu - na) / dd, np.nan)
            cov = np.where(ok & (u > a), dd / (u - a), np.nan)
        return (mean, cov) if coverage else mean

    # ---------------------------------------------------------------- equal-volume path
    def volume_path(self, grid, n_buckets=32, window_ms=None, since=None, min_prints=64):
        """The range's prints cut into n_buckets of EQUAL SHARE VOLUME (a print straddling an edge is split across the buckets at its own
        price). For each grid time returns the path so far as arrays of shape (len(grid), n_buckets): `vwap` (bucket VWAP) and `t_end`
        (stamp of the last print in the bucket), plus `volume`, `last` (last price) and `n` (prints), all NaN where the range holds
        fewer than min_prints prints or no volume. Trades only (price, size). Session-local; the path depends on the time, not the grid."""
        nb = int(n_buckets)
        if nb < 2:
            raise ValueError("n_buckets must be >= 2")
        lo, hi, ok, _ = self._range(grid, window_ms, since, True)
        cv, cd = self._local("x", "size"), self._local("wx", "price", "size")
        first = self._first_rows(False, True)
        px, ts = _f64(self.col("price")), self.t
        m = lo.size
        out = {"vwap": np.full((m, nb), np.nan), "t_end": np.full((m, nb), np.nan), "volume": np.full(m, np.nan),
               "last": np.full(m, np.nan), "n": np.full(m, np.nan)}
        for i in np.flatnonzero(ok & (hi - lo >= max(int(min_prints), 1))):
            a, b = int(lo[i]), int(hi[i])
            v0 = 0.0 if first[a] else cv[a - 1]
            d0 = 0.0 if first[a] else cd[a - 1]
            tot = cv[b - 1] - v0
            out["n"][i], out["last"][i] = b - a, px[b - 1]
            if not tot > 0:
                continue
            edges = np.arange(1, nb + 1) * (tot / nb)
            edges[-1] = tot
            idx = a + np.minimum(np.searchsorted(cv[a:b], edges + v0, "left"), b - a - 1)       # searches the cumulative sums in place: O(buckets log n)
            fv = (cd[idx] - d0) - ((cv[idx] - v0) - edges) * px[idx]                        # cumulative value up to each edge, the straddling print at its own price
            out["vwap"][i] = np.diff(np.concatenate(([0.0], fv))) / (tot / nb)
            out["t_end"][i], out["volume"][i] = ts[idx], tot
        return out

    def bars(self, bar_ms, price=None, size=None) -> "Bars":
        """Fixed time buckets aligned to 04:00 of each session (only buckets holding rows). Only bars that have CLOSED by the cut are
        included. price defaults to "price" (trades) / "mid" (quotes); size to "size" (trades) / none (quotes)."""
        return Bars(self, float(bar_ms), price, size)


# ---------------------------------------------------------------------------------------------------------- bars
class Bars:
    """Bars of one stream: t_start, t_end, open, high, low, close, volume, count, vwap, session (its slot's 04:00), all read-only,
    one entry per bar, oldest first. Compute any bar-level series with numpy over these arrays (recursions included), then read it
    on the grid with `bars.at(series, grid)`: the value of the last bar that had CLOSED by u = g - lag. A bar still forming at the
    cut is not in the arrays, so nothing here can see past the clock.
    """

    def __init__(self, stream: Stream, bar_ms: float, price, size):
        if not bar_ms >= 1000.0:
            raise ValueError("bar_ms must be >= 1000 (one second)")
        quotes = "mid" in stream.columns
        price = price or ("mid" if quotes else "price")
        size = size if size is not None else (None if quotes else "size")
        self.bar_ms, self._stream, self.lag_ms = bar_ms, stream, stream.lag_ms
        b = stream._b

        def build():
            t = b.t
            P = _f64(b.column(price))
            V = _f64(b.column(size)) if size else np.zeros(t.size)
            ok = np.isfinite(P)
            t, P, V = t[ok], P[ok], np.where(np.isfinite(V[ok]), V[ok], 0.0)
            if t.size == 0:
                z = np.zeros(0)
                return {k: z for k in ("t_start", "t_end", "open", "high", "low", "close", "volume", "count", "vwap", "session")}
            sl = slot_start(t)
            k = np.floor((t - sl) / bar_ms)
            key = np.floor(t / DAY_MS) * 1e7 + k                                 # (slot index, bucket) as one exact float
            st = np.concatenate(([0], np.flatnonzero(np.diff(key)) + 1))
            en = np.concatenate((st[1:], [t.size]))
            ts = sl[st] + k[st] * bar_ms
            vol = np.add.reduceat(V, st)
            pv = np.add.reduceat(P * V, st)
            with np.errstate(invalid="ignore", divide="ignore"):
                vw = np.where(vol > 0, pv / vol, np.nan)
            return {"t_start": ts, "t_end": np.minimum(ts + bar_ms, sl[st] + DAY_MS), "open": P[st], "close": P[en - 1],
                    "high": np.maximum.reduceat(P, st), "low": np.minimum.reduceat(P, st), "volume": vol,
                    "count": (en - st).astype(np.float64), "vwap": vw, "session": sl[st]}
        full = b.memo(("bars", bar_ms, price, size), build)
        m = int(np.searchsorted(full["t_end"], stream._as_of, "right")) if stream._as_of is not None else full["t_end"].size
        for k, v in full.items():
            setattr(self, k, _ro(v[:m]))
        self.n = m

    def __len__(self):
        return self.n

    def _check(self, series):
        a = _f64(series)
        if a.shape != (self.n,):
            raise ValueError(f"a bar series must have one entry per bar ({self.n}), got shape {a.shape}")
        return a

    def at(self, series, grid, session_local=True):
        """Value of `series` at the last bar that closed at or before u = g - lag (NaN before the first; with session_local, NaN until
        a bar of u's own session has closed)."""
        a = self._check(series)
        u = _f64(grid) - self.lag_ms
        j = np.searchsorted(self.t_end, u, "right") - 1
        ok = (j >= 0) & np.isin(slot_start(u), self._stream._slots)
        if session_local and self.n:
            ok &= np.where(j >= 0, self.session[np.maximum(j, 0)] == slot_start(u), False)
        out = np.full(u.size, np.nan)
        if self.n:
            out[ok] = a[j[ok]]
        return out

    def _segments(self, session_local):
        if not session_local or self.n == 0:
            return [(0, self.n)]
        st = np.concatenate(([0], np.flatnonzero(np.diff(self.session)) + 1))
        return list(zip(st, np.concatenate((st[1:], [self.n]))))

    def ema(self, series, span=None, alpha=None, session_local=True):
        """Bar-by-bar EMA (alpha = 2 / (span + 1), or the given alpha; Wilder smoothing is alpha = 1 / n), seeded with the first value
        of each session. NaN inputs carry the previous value."""
        a = self._check(series)
        if alpha is None:
            if not span or span < 1:
                raise ValueError("give span >= 1 or alpha in (0, 1]")
            alpha = 2.0 / (float(span) + 1.0)
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        out = np.full(self.n, np.nan)
        for s, e in self._segments(session_local):
            prev = math.nan
            for i in range(s, e):
                x = float(a[i])
                if not math.isnan(x):
                    prev = x if math.isnan(prev) else prev + alpha * (x - prev)
                out[i] = prev
        return out

    def diff(self, series, session_local=True):
        """Change from the previous bar (NaN at each session's first bar when session_local)."""
        a = self._check(series)
        out = np.full(self.n, np.nan)
        for s, e in self._segments(session_local):
            if e - s > 1:
                out[s + 1:e] = a[s + 1:e] - a[s:e - 1]
        return out

    def rolling(self, series, n, how="mean", session_local=True):
        """Rolling mean / sum / max / min / std over the last n bars (NaN until n bars of the session exist)."""
        a = self._check(series)
        n = int(n)
        if n < 1:
            raise ValueError("n must be >= 1")
        f = {"mean": np.nanmean, "sum": np.nansum, "max": np.nanmax, "min": np.nanmin, "std": np.nanstd}.get(how)
        if f is None:
            raise ValueError("how must be mean, sum, max, min or std")
        out = np.full(self.n, np.nan)
        for s, e in self._segments(session_local):
            if e - s >= n:
                w = np.lib.stride_tricks.sliding_window_view(a[s:e], n)
                with np.errstate(all="ignore"), warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)          # an all-NaN window is NaN, said once here
                    out[s + n - 1:e] = f(w, axis=1)
        return out


# ---------------------------------------------------------------------------------------------------------- source and feed
FILL_EVIDENCE_COLUMNS = ("xch", "fq", "pts")
FILL_ALLOWED_CODES = (14, 37, 41)        # ISO, odd lot, trade-through exempt (41 only together with 14): the only conditions a print that fills a resting order may carry
FILL_TRF_EXCHANGE = 4                    # FINRA TRF / ADF: off-exchange prints, which are not evidence that a displayed order was filled (an internaliser matches a better bid itself)


def _fill_evidence(day) -> dict:
    """Per print, what the engine's resting-order fill models need (engine.py, 'Resting orders'); not part of the indicator column menu.
      xch  1 an exchange print, 0 an off-exchange (TRF) print, -1 venue unknown (a tape without exchange ids, e.g. 2025)
      fq   1 when the print can be fill evidence: a timely live execution (halts.timely_trades), no condition outside FILL_ALLOWED_CODES (41 only with 14), no code >= 64
      pts  the participant (execution) time in ms after the day's 04:00 when the tape carries one, else NaN (from_days adds the axis offset): a print that executed before an
           order existed cannot have filled it"""
    from .. import halts as HLT                                        # local: halts imports nothing from here, but keep the import graph flat
    c = day.trades.cols
    n = c["ts"].size
    ex = c.get("exch")
    if ex is None or not np.asarray(ex).size or not np.any(np.asarray(ex) != 0):
        xch = np.full(n, -1, np.int64)
    else:
        xch = (np.asarray(ex) != FILL_TRF_EXCHANGE).astype(np.int64)
    if "cond" not in c:
        return {"xch": xch, "fq": np.ones(n, np.int64), "pts": np.full(n, np.nan)}
    rth = (int(day.t0400 + 5.5 * 3600e9), int(day.t0400 + 12 * 3600e9))
    ok = HLT.timely_trades(c, rth)
    cond = np.asarray(c["cond"]).astype(np.uint64)
    allowed = np.uint64(sum(1 << b for b in FILL_ALLOWED_CODES))
    ok &= (cond & ~allowed) == 0
    ok &= ~(((cond & np.uint64(1 << 41)) != 0) & ((cond & np.uint64(1 << 14)) == 0))
    for r in getattr(day.trades, "spill", {}) or {}:
        if 0 <= int(r) < n:
            ok[int(r)] = False
    p = c.get("pts")
    pts = np.full(n, np.nan)
    if p is not None and np.asarray(p).size == n:
        p = np.asarray(p, dtype=np.int64)
        has = p > 0
        pts[has] = (p[has] - day.t0400) / 1e6
    return {"xch": xch, "fq": ok.astype(np.int64), "pts": pts}


def _drop_inside(d: dict, warp: Warp) -> dict:
    """The rows of a column dict that are NOT inside a halt (the closed interval [start, end])."""
    t = _f64(d["t"])
    if not t.size:
        return d
    k = np.searchsorted(warp.s, t, "right") - 1
    inside = (k >= 0) & (t <= warp.e[np.maximum(k, 0)])
    if not inside.any():
        return d
    keep = ~inside
    return {name: np.asarray(v)[keep] for name, v in d.items()}


class Source:
    """Every row of the loaded sessions on the chart axis, uncut; built once per (ticker, day, print filter, sessions) and cached by
    the server. `slots`: 04:00 (axis ms) of each loaded session. Plug-ins never see a Source, only Feeds cut from it."""

    def __init__(self, trades: dict, quotes: dict, slots, dates=(), halts=None, drop_rows: bool = True):
        """halts: rows of (start, end, known) in axis ms, one per halt to leave out of every calculation (see Warp). With drop_rows the trades and
        quotes stamped inside a halt (start <= t <= end: late reports, the pause-state quotes, the reopen cross) are not in the source at all."""
        H = np.asarray(halts if halts is not None else [], dtype=np.float64).reshape(-1, 3)
        self.halts = H[np.argsort(H[:, 0], kind="stable")] if len(H) else H
        self.warp = Warp(self.halts[:, 0], self.halts[:, 1]) if len(H) else NO_WARP
        if self.warp.n and drop_rows:
            trades, quotes = _drop_inside(trades, self.warp), _drop_inside(quotes, self.warp)
        self.tr = _Base(trades["t"], {k: trades[k] for k in ("price", "size") + FILL_EVIDENCE_COLUMNS if k in trades}, TRADE_DERIVED, ("t",) + TRADE_COLUMNS)
        self.qu = _Base(quotes["t"], {k: quotes[k] for k in ("bid", "ask", "bsz", "asz")}, QUOTE_DERIVED, ("t",) + QUOTE_COLUMNS)
        if self.warp.n:
            self.tr.ta, self.qu.ta = self.warp.A(self.tr.t), self.warp.A(self.qu.t)
        self.slots = np.sort(_f64(list(slots)))
        self.dates = list(dates)
        self.context: dict = {}
        qb = self.qu

        def mid_at(b):
            """The valid quote midpoint prevailing at each print (the last valid quote at or before it, same session): causal."""
            mid = _f64(qb.column("mid"))
            ok = np.flatnonzero(np.isfinite(mid))
            out = np.full(b.t.size, np.nan)
            if ok.size and b.t.size:
                j = np.searchsorted(qb.t[ok], b.t, "right") - 1
                good = (j >= 0) & (qb.t[ok][np.maximum(j, 0)] >= slot_start(b.t))
                out[good] = mid[ok][j[good]]
            return out

        def eff_spread_bps(b):
            with np.errstate(invalid="ignore", divide="ignore"):
                return 2.0 * np.abs(_f64(b.column("price")) - b.column("mid_at")) / b.column("mid_at") * 1e4
        def quote_side_at(side):
            def f(b):
                """The best bid (or ask) of the valid quote prevailing at each print (same rule as mid_at): causal."""
                mid, px = _f64(qb.column("mid")), _f64(qb.column(side))
                ok = np.flatnonzero(np.isfinite(mid))
                out = np.full(b.t.size, np.nan)
                if ok.size and b.t.size:
                    j = np.searchsorted(qb.t[ok], b.t, "right") - 1
                    good = (j >= 0) & (qb.t[ok][np.maximum(j, 0)] >= slot_start(b.t))
                    out[good] = px[ok][j[good]]
                return out
            return f

        def touch_flag(through):
            def f(b):
                """1.0 when the print is AT the prevailing best bid or best ask (within TOUCH_TOL), else 0.0; NaN without a prevailing valid quote.
                through=True: also 1.0 when it is outside the touch (at or below the bid, at or above the ask). UNSIGNED: bid and ask are not told apart."""
                p, bd, ak = _f64(b.column("price")), b.column("bid_at"), b.column("ask_at")
                with np.errstate(invalid="ignore"):
                    if through:
                        hit = (p <= bd + TOUCH_TOL) | (p >= ak - TOUCH_TOL)
                    else:
                        hit = (np.abs(p - bd) <= TOUCH_TOL) | (np.abs(p - ak) <= TOUCH_TOL)
                return np.where(np.isfinite(bd) & np.isfinite(ak), hit.astype(np.float64), np.nan)
            return f
        self.tr.derive.update({"mid_at": mid_at, "eff_spread_bps": eff_spread_bps, "bid_at": quote_side_at("bid"), "ask_at": quote_side_at("ask"),
                               "at_touch": touch_flag(False), "at_or_through": touch_flag(True)})
        self.tr.names = self.tr.names + ("mid_at", "eff_spread_bps", "bid_at", "ask_at", "at_touch", "at_or_through")

    @classmethod
    def from_days(cls, parts, dates=(), halts=None):
        """parts: [(Day, axis offset ms of its 04:00)] in axis order. halts: one list of halts.Halt per part (or None): the ones with `.excluded`
        are left out of every calculation (rows inside them are dropped, durations are measured on the active clock, outputs inside them are blank)."""
        e_i, e_f = np.zeros(0, np.int64), np.zeros(0, np.float64)
        tr = {k: [] for k in ("t", "price", "size") + FILL_EVIDENCE_COLUMNS}
        qu = {k: [] for k in ("t", "bid", "ask", "bsz", "asz")}
        for day, off in parts:
            if day.trades.n:
                c = day.trades.cols
                tr["t"].append((c["ts"] - day.t0400) / 1e6 + off)
                tr["price"].append(c["price"])
                tr["size"].append(c["size"])
                for k, v in _fill_evidence(day).items():
                    tr[k].append(v + off if k == "pts" else v)
            if day.quotes.n:
                c = day.quotes.cols
                qu["t"].append((c["ts"] - day.t0400) / 1e6 + off)
                for k in ("bid", "ask", "bsz", "asz"):
                    qu[k].append(c[k])

        def cat(lst, empty):
            return lst[0] if len(lst) == 1 else (np.concatenate(lst) if lst else empty)
        trades = {k: cat(v, e_f if k in ("t", "price", "pts") else e_i) for k, v in tr.items()}
        quotes = {k: cat(v, e_f if k in ("t", "bid", "ask") else e_i) for k, v in qu.items()}
        rows = []
        for (day, off), hs in zip(parts, halts or [None] * len(parts)):
            for h in hs or ():
                if getattr(h, "excluded", False):
                    rows.append(((h.start_ns - day.t0400) / 1e6 + off, (h.end_ns - day.t0400) / 1e6 + off, (h.known_ns - day.t0400) / 1e6 + off))
        return cls(trades, quotes, [off for _, off in parts], dates, rows)

    def feed(self, as_of_ms=None, lag_ms: float = 0.0, prior_close=None, context=None, halt_clock="auto") -> "Feed":
        return Feed(self, as_of_ms, lag_ms, prior_close, context, halt_clock)


class Feed:
    """What `compute(feed, grid, p)` receives.

      feed.trades, feed.quotes   Streams (rows up to the cut, read-only, with the causal helpers)
      feed.u(grid)               grid - lag: the time each value is computed AS OF
      feed.session_start(grid)   04:00 (axis ms) of the session holding u;  feed.time_of_day(grid): ms after it
      feed.lag_ms, feed.as_of_ms (None = not cut: Hindsight), feed.sessions (loaded sessions' 04:00), feed.dates
      Older names, still supported: feed.t / price / size (trades), feed.qt / bid / ask / bsz / asz (quotes), feed.n_trades(grid),
      feed.n_quotes(grid) (rows stamped at or before each g - lag).
    """

    def __init__(self, src: Source, as_of_ms, lag_ms: float, prior_close=None, context=None, halt_clock="auto"):
        lag = float(lag_ms)
        self.context = {**getattr(src, "context", {}), **(context or {})}                 # per-event facts: prior_close, tau_ms, shares_outstanding
        if prior_close is None:
            prior_close = self.context.get("prior_close")
        kt = src.tr.n if as_of_ms is None else int(np.searchsorted(src.tr.t, as_of_ms, "right"))
        kq = src.qu.n if as_of_ms is None else int(np.searchsorted(src.qu.t, as_of_ms, "right"))
        self.lag_ms, self.as_of_ms, self.prior_close = lag, as_of_ms, prior_close
        self.sessions = _ro(src.slots)
        self.dates = tuple(src.dates)
        # halts: only those KNOWN by the cut (a halt is learned from its first pause-state quote, or at the reopen); one still running ends at the cut
        hk = as_of_ms if (isinstance(halt_clock, str) and halt_clock == "auto") else halt_clock
        H = getattr(src, "halts", None)
        if H is not None and len(H):
            h = H if hk is None else H[(H[:, 2] <= hk) & (H[:, 0] <= hk)].copy()
            if hk is not None and len(h):
                h[:, 1] = np.minimum(h[:, 1], hk)
        else:
            h = np.zeros((0, 3))
        self.halts = _ro(h)
        self.warp = Warp(h[:, 0], h[:, 1]) if len(h) else NO_WARP
        self.trades = Stream(src.tr, kt, lag, src.slots, as_of_ms, self.warp)
        self.quotes = Stream(src.qu, kq, lag, src.slots, as_of_ms, self.warp)
        self.t, self.price, self.size = self.trades.t, self.trades.col("price"), self.trades.col("size")
        self.qt = self.quotes.t
        self.bid, self.ask, self.bsz, self.asz = (self.quotes.col(k) for k in ("bid", "ask", "bsz", "asz"))
        self._src = src
        self._market = None
        self._mbo = self._orders = None
        self._models: dict = {}

    @property
    def market(self):
        """The other names trading on this date, cut at the same clock (see _market.py: who is in it and from when, and the selection it inherits)."""
        if self._market is None:
            from ._market import Market
            prov = getattr(self._src, "market", None)
            self._market = Market(prov, self.sessions.tolist(), self.as_of_ms, self.lag_ms, getattr(prov, "own_ticker", None))
        return self._market

    @property
    def mbo(self):
        """The Nasdaq order book (Databento MBO), one row per second that had messages, stamped at the second's end, cut at the same clock and lag as the
        trades (see _mbo.py for the columns and what NASDAQ ONLY means). Empty on a day the archive did not buy."""
        if self._mbo is None:
            from . import _mbo as MB
            self._mbo = self._book_stream("mbo", MB.COLS)
        return self._mbo

    @property
    def orders(self):
        """The same Nasdaq messages read order by order (order_life.py): one row per second that had messages, with the flow near the best price split into placed / filled / moved / pulled
        by side, in $, and the resting $ within 1% of it. Stamped at the second's end and cut exactly like feed.mbo. Empty on a day the archive did not buy."""
        if self._orders is None:
            from . import _orders as OR
            self._orders = self._book_stream("orders", OR.COLS)
        return self._orders

    def _book_stream(self, name: str, cols: tuple):
        src = self._src
        base = getattr(src, f"_{name}_base", None)
        if base is None:
            prov = getattr(src, name, None)
            rows = prov.rows() if prov is not None else {"t": np.zeros(0), **{c: np.zeros(0) for c in cols}}
            if src.warp.n:
                rows = _drop_inside(rows, src.warp)
            base = _Base(rows["t"], {c: rows[c] for c in cols}, {}, ("t",) + tuple(cols))
            if src.warp.n:
                base.ta = src.warp.A(base.t)
            setattr(src, f"_{name}_base", base)
        k = base.n if self.as_of_ms is None else int(np.searchsorted(base.t, self.as_of_ms, "right"))
        return Stream(base, k, self.lag_ms, src.slots, self.as_of_ms, self.warp)

    def model(self, model_id: str):
        """A fitted model (models/), chosen for this event's date and ticker so that it was trained only on earlier dates and other tickers; see models/__init__.py."""
        if model_id not in self._models:
            from ..models import view
            self._models[model_id] = view(model_id, self)
        return self._models[model_id]

    def u(self, grid):
        return _f64(grid) - self.lag_ms

    def active(self, x):
        """Active-clock time of real axis time(s) x: x minus the time spent inside halts (this session, up to x). Durations between two times
        are `feed.active(b) - feed.active(a)`; with no halts this is x itself."""
        return self.warp.A(x)

    def back(self, grid, w_ms):
        """A grid time (like `grid`, lag included) that is `w_ms` of ACTIVE time earlier than each grid time: where a plug-in reads 'the value W ago'
        (`grid - w` would count a halt as time that passed)."""
        u = self.u(grid)
        return self.warp.inv(self.warp.A(u) - float(w_ms)) + self.lag_ms

    def since_start(self, grid):
        """Active milliseconds since 04:00 of the session holding u = g - lag (the age of the session, halts not counted)."""
        u = self.u(grid)
        return self.warp.A(u) - slot_start(u)

    def halted(self, grid):
        """True where the market was halted at u = g - lag (a halt known by the cut; the values there are blank unless the indicator opts out)."""
        return self.warp.inside(self.u(grid))

    def session_start(self, grid):
        return slot_start(self.u(grid))

    def time_of_day(self, grid):
        u = self.u(grid)
        return u - slot_start(u)

    def lattice(self, step_ms, slots=None, for_grid=None) -> "Lattice":
        """A fixed lattice of times (every step_ms from each loaded session's 04:00, up to the cut) for state machines and other
        recursions: compute a series on `lat.grid` with the helpers, run any loop over it, then read it at the chart's grid with
        `lat.at(series, grid)`. The value at a time is that of the last lattice point at or before it in the same session, so it does not
        depend on the grid or the zoom. `slots`: only these sessions' 04:00s (e.g. [0.0] for the event day); `for_grid`: only the sessions that a
        grid of chart times falls in (a chart showing one day does not pay for the others)."""
        if for_grid is not None:
            g = np.asarray(for_grid, dtype=np.float64) - self.lag_ms
            slots = np.unique(slot_start(g)) if slots is None else [x for x in slots if x in set(slot_start(g).tolist())]
        return Lattice(self, float(step_ms), slots)

    def n_trades(self, grid_ms) -> np.ndarray:
        """For each time in `grid_ms`: how many trades are stamped at or before (time - lag)."""
        return np.searchsorted(self.t, _f64(grid_ms) - self.lag_ms, side="right")

    def n_quotes(self, grid_ms) -> np.ndarray:
        return np.searchsorted(self.qt, _f64(grid_ms) - self.lag_ms, side="right")


class Lattice:
    """Lattice points in u-time (the time values are computed AS OF) for each loaded session up to the cut. `u`: the points; `grid`: u + lag,
    what to pass to the Stream helpers so each value is computed as of u; `slot`: each point's session 04:00."""

    def __init__(self, feed: Feed, step_ms: float, slots=None):
        if not step_ms >= 1000.0:
            raise ValueError("step_ms must be >= 1000")
        self.step_ms, self.lag_ms, self._slots = step_ms, feed.lag_ms, np.sort(_f64(feed.sessions))
        want = None if slots is None else {float(x) for x in slots}
        parts = []
        for sl in self._slots:
            if want is not None and float(sl) not in want:
                continue
            u = sl + np.arange(int(DAY_MS // step_ms)) * step_ms
            parts.append(u if feed.as_of_ms is None else u[u <= feed.as_of_ms])
        self.u = np.concatenate(parts) if parts else np.zeros(0)
        self.grid = self.u + feed.lag_ms
        self.slot = slot_start(self.u)
        self.active = ~feed.warp.inside(self.u)                       # False at the lattice points inside a halt: a loop should hold its state there

    def __len__(self):
        return self.u.size

    def at(self, series, grid):
        """The series' value at the last lattice point at or before u = g - lag in u's own session (NaN before the session's first)."""
        a = _f64(series)
        if a.shape != self.u.shape:
            raise ValueError(f"a lattice series must have one entry per lattice point ({self.u.size}), got shape {a.shape}")
        u = _f64(grid) - self.lag_ms
        j = np.searchsorted(self.u, u, "right") - 1
        jj = np.maximum(j, 0)
        ok = (j >= 0) & np.isin(slot_start(u), self._slots)
        if self.u.size:
            ok &= self.slot[jj] == slot_start(u)
        out = np.full(u.size, np.nan)
        if self.u.size:
            out[ok] = a[jj[ok]]
        return out
