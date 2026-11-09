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
MIN_HALF_LIFE_MS = 100.0
_LN2 = math.log(2.0)
_CHUNK = 500.0                              # e-folding times per EMA chunk: exp(500) ~ 1e217 stays far from overflow
_BLOCK = 256                                # rows per block of the range-max / range-min structure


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


TRADE_DERIVED = {"dollar": _trade_dollar}
QUOTE_DERIVED = {"valid": _q_valid, "mid": _q_mid, "spread": _q_spread, "spread_bps": _q_spread_bps, "imbalance": _q_imbalance}
TRADE_COLUMNS = ("price", "size", "dollar")
QUOTE_COLUMNS = ("bid", "ask", "bsz", "asz", "valid", "mid", "spread", "spread_bps", "imbalance")


class _Base:
    """One UNCUT stream (every loaded row) with its caches. Never handed to a plug-in: a Stream exposes only the rows up to its cut.
    Every cached structure is forward-only (prefix sums, forward fills, recursions) or is only ever read at rows below the cut, so a
    value computed through it equals the value computed from the cut rows alone (the self-test checks this for every plug-in)."""

    BUDGET = 320 * 2**20                     # bytes of cached columns / sums per stream; least recently used entries go first

    def __init__(self, t, cols: dict, derive: dict, names: tuple):
        self.t = _f64(t)
        self.cols = {k: np.asarray(v) for k, v in cols.items()}
        self.n = int(self.t.size)
        self.derive, self.names = derive, names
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
      trades: t, price, size, dollar (= price * size)
      quotes: t, bid, ask, bsz, asz, valid (0 < bid <= ask), mid, spread, spread_bps (NaN unless valid), imbalance ((bsz-asz)/(bsz+asz))

    `values` / `weights` / `where` arguments take a column name (fast: cached) or an array with one entry per row (`len(stream)`).
    Range arguments, shared by the windowed helpers:
      window_ms   rows stamped in (u - window_ms, u]
      since       session-relative anchor (ms after 04:00 of u's session; RTH_OPEN = 09:30): rows in [anchor, u]; NaN while u < anchor
      session_local   (default True) never reach back past 04:00 of u's session
    """

    def __init__(self, base: _Base, k: int, lag_ms: float, slots: np.ndarray, as_of_ms):
        self._b, self.n, self.lag_ms, self._slots, self._as_of = base, int(k), float(lag_ms), slots, as_of_ms
        self.t = _ro(base.t[: self.n])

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
            lo = np.maximum(lo, np.searchsorted(t, u - w, "right"))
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
        span = np.minimum(float(window_ms), u - slot_start(u))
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
            t = self._b.t if full else self.t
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
            with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
                mag = np.exp(np.log(np.abs(nj)) - (u[ok] - ref[j[ok]]) / tau)     # in log space: a huge total times a tiny decay does not underflow to 0
            out[ok] = np.where(nj == 0, 0.0, np.sign(nj) * mag)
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
class Source:
    """Every row of the loaded sessions on the chart axis, uncut; built once per (ticker, day, print filter, sessions) and cached by
    the server. `slots`: 04:00 (axis ms) of each loaded session. Plug-ins never see a Source, only Feeds cut from it."""

    def __init__(self, trades: dict, quotes: dict, slots, dates=()):
        self.tr = _Base(trades["t"], {k: trades[k] for k in ("price", "size")}, TRADE_DERIVED, ("t",) + TRADE_COLUMNS)
        self.qu = _Base(quotes["t"], {k: quotes[k] for k in ("bid", "ask", "bsz", "asz")}, QUOTE_DERIVED, ("t",) + QUOTE_COLUMNS)
        self.slots = np.sort(_f64(list(slots)))
        self.dates = list(dates)

    @classmethod
    def from_days(cls, parts, dates=()):
        """parts: [(Day, axis offset ms of its 04:00)] in axis order."""
        e_i, e_f = np.zeros(0, np.int64), np.zeros(0, np.float64)
        tr = {k: [] for k in ("t", "price", "size")}
        qu = {k: [] for k in ("t", "bid", "ask", "bsz", "asz")}
        for day, off in parts:
            if day.trades.n:
                c = day.trades.cols
                tr["t"].append((c["ts"] - day.t0400) / 1e6 + off)
                tr["price"].append(c["price"])
                tr["size"].append(c["size"])
            if day.quotes.n:
                c = day.quotes.cols
                qu["t"].append((c["ts"] - day.t0400) / 1e6 + off)
                for k in ("bid", "ask", "bsz", "asz"):
                    qu[k].append(c[k])

        def cat(lst, empty):
            return lst[0] if len(lst) == 1 else (np.concatenate(lst) if lst else empty)
        trades = {k: cat(v, e_f if k in ("t", "price") else e_i) for k, v in tr.items()}
        quotes = {k: cat(v, e_f if k in ("t", "bid", "ask") else e_i) for k, v in qu.items()}
        return cls(trades, quotes, [off for _, off in parts], dates)

    def feed(self, as_of_ms=None, lag_ms: float = 0.0) -> "Feed":
        return Feed(self, as_of_ms, lag_ms)


class Feed:
    """What `compute(feed, grid, p)` receives.

      feed.trades, feed.quotes   Streams (rows up to the cut, read-only, with the causal helpers)
      feed.u(grid)               grid - lag: the time each value is computed AS OF
      feed.session_start(grid)   04:00 (axis ms) of the session holding u;  feed.time_of_day(grid): ms after it
      feed.lag_ms, feed.as_of_ms (None = not cut: Hindsight), feed.sessions (loaded sessions' 04:00), feed.dates
      Older names, still supported: feed.t / price / size (trades), feed.qt / bid / ask / bsz / asz (quotes), feed.n_trades(grid),
      feed.n_quotes(grid) (rows stamped at or before each g - lag).
    """

    def __init__(self, src: Source, as_of_ms, lag_ms: float, prior_close=None):
        lag = float(lag_ms)
        kt = src.tr.n if as_of_ms is None else int(np.searchsorted(src.tr.t, as_of_ms, "right"))
        kq = src.qu.n if as_of_ms is None else int(np.searchsorted(src.qu.t, as_of_ms, "right"))
        self.lag_ms, self.as_of_ms, self.prior_close = lag, as_of_ms, prior_close
        self.sessions = _ro(src.slots)
        self.dates = tuple(src.dates)
        self.trades = Stream(src.tr, kt, lag, src.slots, as_of_ms)
        self.quotes = Stream(src.qu, kq, lag, src.slots, as_of_ms)
        self.t, self.price, self.size = self.trades.t, self.trades.col("price"), self.trades.col("size")
        self.qt = self.quotes.t
        self.bid, self.ask, self.bsz, self.asz = (self.quotes.col(k) for k in ("bid", "ask", "bsz", "asz"))

    def u(self, grid):
        return _f64(grid) - self.lag_ms

    def session_start(self, grid):
        return slot_start(self.u(grid))

    def time_of_day(self, grid):
        u = self.u(grid)
        return u - slot_start(u)

    def n_trades(self, grid_ms) -> np.ndarray:
        """For each time in `grid_ms`: how many trades are stamped at or before (time - lag)."""
        return np.searchsorted(self.t, _f64(grid_ms) - self.lag_ms, side="right")

    def n_quotes(self, grid_ms) -> np.ndarray:
        return np.searchsorted(self.qt, _f64(grid_ms) - self.lag_ms, side="right")
