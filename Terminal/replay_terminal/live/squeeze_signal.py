"""The live buy signal of `squeeze_watchlist_breakout` (list = live, every other setting at its default): raw trades, quotes and halt messages in, buy signals out, once a minute.

    day = Live(load("day.json", today))                        # score and signal together, from the morning file
    day.trades("CXAI", ts_ms, price, size)                     # as they arrive: ms after 04:00 ET, in time order within a stock
    day.quotes("CXAI", ts_ms, bid, ask, bid_size, ask_size)
    day.halt("CXAI", ts_ms); day.resume("CXAI", ts_ms)         # official halt messages
    joined, buys = day.close_minute(334, held={"MBOT"})        # when minute 334 (09:34) is over and its last rows have had half a second to arrive

The rule: the stock is on the watchlist; the minute closed above a day high (from 04:00) that had stood at least 20 minutes; up at least 50% on the prior close, at least 30% at the regular-hours high; $2 million
traded; $1 or more; the time-weighted spread of the last minute under 50 bp, seen for at least half of it; the minute closes from 09:35 to 15:01; no halt; not already held. `checks` keeps, for every listed
stock, the figures of the last minute and which conditions failed, so that a signal that did not come can be explained.

Halts, as in the backtest: rows stamped from the start to the end of a halt are left out, and time spent in a halt does not count in the spread's minute. `resume` takes the stamp of the reopening cross (the first
trade after the halt), which is left out too. A halt may be announced late: the closed minutes it touches are then made again. A signal already given stands.

It decides; it sends no orders and connects to nothing."""
from __future__ import annotations

from collections import namedtuple

import numpy as np

from .squeeze_score import MIN_DOLLARS, MIN_MS, MIN_PRICE, NAN, RTH0, RTH1, Scorer

REST_MIN, GAIN, RTH_GAIN, SPREAD_BP, MIN_COVER = 20, 0.5, 0.3, 50.0, 0.5
FIRST_BUY, LAST_BUY = 334, 660                                 # the minutes whose close may buy: closing 09:35 to 15:01
DELAY_MS = 500.0                                               # a minute is closed this long after it ends (the backtest's pipeline delay)
KEEP_QUOTES_MS = 70 * MIN_MS                                   # longer than any pause of k x 5 minutes that is found only when it ends
Signal = namedtuple("Signal", "ticker minute close broken rest gain spread")      # broken: the day high it closed above


class Book:
    """One stock's day as the buy rule sees it."""

    def __init__(self, prior_close: float):
        self.pc = float(prior_close) if prior_close and np.isfinite(prior_close) and prior_close > 0 else NAN
        self.new_tr, self.new_qu, self.late = [], [], 0        # rows of minutes still open; rows that came after their minute was closed
        self.rows: dict[int, tuple] = {}                       # the trades of each closed minute
        self.qu = tuple(np.zeros(0) for _ in range(3))         # t, bid, ask of recent quotes
        self.halts: list[list] = []                            # [start, end], end = inf while it runs
        self._reset()

    def _reset(self):
        self.high, self.high_at, self.rth_high, self.usd = -1.0, 0, NAN, 0.0
        self.last = None                                       # (minute, close, the high before it, how long that had stood or nan)

    # ---------------------------------------------------------------- halts
    def halt(self, start: float) -> None:
        if self.halts and self.halts[-1][1] == np.inf:
            return                                             # already halted: a second message changes nothing
        if self.halts and start < self.halts[-1][1]:
            raise ValueError("a halt cannot start before the last one ended")
        self.halts.append([float(start), np.inf])
        self._again(start)

    def resume(self, end: float) -> None:
        if not self.halts or self.halts[-1][1] != np.inf:
            raise ValueError("no halt is running")
        if end < self.halts[-1][0]:
            raise ValueError("a halt cannot end before it starts")
        self.halts[-1][1] = float(end)
        self._again(self.halts[-1][0])

    def _again(self, since: float) -> None:
        """The halts changed: make the closed minutes again if any row of them is touched."""
        if any((m + 1) * MIN_MS > since for m in self.rows):
            self._reset()
            for m in sorted(self.rows):
                self._bar(m)

    def _outside(self, t) -> np.ndarray:
        ok = np.ones(len(t), bool)
        for s, e in self.halts:
            ok &= (t < s) | (t > e)
        return ok

    def _active(self, t):
        """The clock that stands still in a halt."""
        t = np.asarray(t, dtype=np.float64)
        return t - sum((np.clip(t - s, 0.0, e - s) for s, e in self.halts), np.zeros(t.shape))

    def halted(self, t: float, now: float | None = None) -> bool:
        """A halt that has begun and not ended at t, or at `now`."""
        return any(s < t <= e or (now is not None and s <= now <= e) for s, e in self.halts)

    # ---------------------------------------------------------------- minutes
    def _take(self, rows, m):
        """(the rows of minute m as one set of columns or None, the rows still to come)."""
        now, later = [], []
        for r in rows:
            k = np.searchsorted(r[0], (m + 1) * MIN_MS, "left")
            if k:
                now.append(tuple(c[:k] for c in r))
            if k < len(r[0]):
                later.append(tuple(c[k:] for c in r))
        if not now:
            return None, later
        c = tuple(np.concatenate(x) for x in zip(*now))
        ok = c[0] >= m * MIN_MS
        self.late += int((~ok).sum())
        return (tuple(x[ok] for x in c) if ok.any() else None), later

    def close(self, m: int) -> None:
        tr, self.new_tr = self._take(self.new_tr, m)
        qu, self.new_qu = self._take(self.new_qu, m)
        self.last = None
        if tr is not None:
            self.rows[m] = tr
            self._bar(m)
        if qu is not None:
            self.qu = tuple(np.concatenate(x) for x in zip(self.qu, qu))
        k = int(np.searchsorted(self.qu[0], (m + 1) * MIN_MS - KEEP_QUOTES_MS, "left")) - 1      # the quote standing at that moment stays
        if k > 0:
            self.qu = tuple(x[k:].copy() for x in self.qu)

    def _bar(self, m: int) -> None:
        t, p, v = self.rows[m]
        ok = self._outside(t)
        if not ok.any():
            self.last = None
            return
        p, v = p[ok], v[ok]
        hi, lo, cl = p.max(), p.min(), p[-1]
        stood = float(m - self.high_at) if hi > self.high and cl > self.high and self.high > 0 else NAN
        self.last = (m, float(cl), self.high, stood)
        if hi > self.high:
            self.high, self.high_at = float(hi), m
        if RTH0 <= m < RTH1:
            self.rth_high = float(hi) if self.rth_high != self.rth_high else max(self.rth_high, float(hi))
        self.usd += (hi + lo + cl) / 3.0 * v.sum()

    def spread(self, u: float) -> float:
        """Mean spread in bp over the minute to u, each quote counting for as long as it stood; nan when a valid quote stood for less than half of it."""
        t, b, a = self.qu
        ok = self._outside(t)
        t, b, a = self._active(t[ok]), b[ok], a[ok]
        end = float(self._active(np.array([u]))[0])
        start = max(end - MIN_MS, 0.0)
        k = max(int(np.searchsorted(t, start, "right")) - 1, 0)          # from the quote standing at the start
        t, b, a = t[k:], b[k:], a[k:]
        if not len(t) or end <= start:
            return NAN
        life = np.diff(np.append(np.clip(t, start, end), end))
        good = (b > 0) & (a >= b) & np.isfinite(b) & np.isfinite(a)
        w = life[good].sum()
        if w <= 0 or w / (end - start) < MIN_COVER:
            return NAN
        return float((20_000.0 * (a[good] - b[good]) / (a[good] + b[good]) * life[good]).sum() / w)

    def check(self, m: int, now: float) -> dict:
        """The figures of the closed minute m and the conditions that failed ('' = buy)."""
        u = (m + 1) * MIN_MS
        out = dict(minute=m, close=NAN, broken=NAN, rest=NAN, gain=NAN, rth_gain=self.rth_high / self.pc - 1.0, dollars=self.usd, spread=NAN)
        if self.halted(u, now):
            return {**out, "failed": "halted"}
        if self.last is None or self.last[0] != m:
            return {**out, "failed": "no trade"}
        _, cl, broken, stood = self.last
        out.update(close=cl, broken=broken, rest=stood, gain=cl / self.pc - 1.0)
        bad = [] if FIRST_BUY <= m <= LAST_BUY else ["time"]
        bad += [k for k, ok in (("no new high after a rest", stood >= REST_MIN), ("gain", out["gain"] >= GAIN), ("regular-hours gain", out["rth_gain"] >= RTH_GAIN), ("dollars", self.usd >= MIN_DOLLARS),
                                ("price", cl >= MIN_PRICE)) if not ok]
        if not bad:                                            # the spread is the only costly figure
            out["spread"] = self.spread(u)
            bad = [] if out["spread"] < SPREAD_BP else ["spread"]
        return {**out, "failed": ", ".join(bad)}


class Signals:
    """The buy rule for every stock. Feed rows, then close each minute once, in order, from 0 (04:00) on."""

    def __init__(self, prior_close: dict[str, float]):
        self.books = {t: Book(p) for t, p in prior_close.items()}
        self.minute = -1
        self.checks: dict[str, dict] = {}

    def add(self, ticker: str, prior_close: float) -> None:
        """A stock that turns up during the day: call this, feed its rows and halts since 04:00, then `catch_up`."""
        self.books[ticker] = Book(prior_close)

    def catch_up(self, ticker: str) -> None:
        for m in range(self.minute + 1):
            self.books[ticker].close(m)

    def trades(self, ticker, ts_ms, price, size) -> None:
        self.books[ticker].new_tr.append(Scorer._cols(ts_ms, price, size))

    def quotes(self, ticker, ts_ms, bid, ask, bid_size=None, ask_size=None) -> None:
        self.books[ticker].new_qu.append(Scorer._cols(ts_ms, bid, ask))

    def halt(self, ticker, ts_ms) -> None:
        self.books[ticker].halt(ts_ms)

    def resume(self, ticker, ts_ms) -> None:
        self.books[ticker].resume(ts_ms)

    @property
    def late_rows(self) -> int:
        return sum(b.late for b in self.books.values())

    def close_minute(self, m: int, listed, held=()) -> list[Signal]:
        """Close minute m for every stock and return the buys among the `listed` ones (listed at this very close counts) that are not `held`."""
        if m != self.minute + 1:
            raise ValueError(f"minutes close in order: expected {self.minute + 1}, got {m}")
        self.minute = m
        for b in self.books.values():
            b.close(m)
        out, now = [], (m + 1) * MIN_MS + DELAY_MS
        for t in sorted(listed):
            c = self.checks[t] = self.books[t].check(m, now)
            if not c["failed"] and t in held:
                c["failed"] = "held"
            if not c["failed"]:
                out.append(Signal(t, m, c["close"], c["broken"], c["rest"], c["gain"], c["spread"]))
        return out


class Live:
    """The score and the buy rule on one stream of rows."""

    def __init__(self, slow: dict, model=None):
        self.score = Scorer(slow, model)
        self.signal = Signals({t: s.prior_close for t, s in slow.items()})

    def add(self, ticker, slow) -> None:
        self.score.add(ticker, slow)
        self.signal.add(ticker, slow.prior_close)

    def catch_up(self, ticker) -> None:
        self.score.catch_up(ticker)
        self.signal.catch_up(ticker)

    def trades(self, ticker, *cols) -> None:
        self.score.trades(ticker, *cols)
        self.signal.trades(ticker, *cols)

    def quotes(self, ticker, *cols) -> None:
        self.score.quotes(ticker, *cols)
        self.signal.quotes(ticker, *cols)

    def halt(self, ticker, ts_ms) -> None:
        self.signal.halt(ticker, ts_ms)

    def resume(self, ticker, ts_ms) -> None:
        self.signal.resume(ticker, ts_ms)

    def close_minute(self, m: int, held=()) -> tuple[list, list[Signal]]:
        """(stocks that join the watchlist now, buys now)."""
        joined = self.score.close_minute(m)
        return joined, self.signal.close_minute(m, self.score.joined, held)
