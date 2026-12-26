"""The frozen squeeze score, computed live: raw trades and quotes in, one closed minute at a time, stocks joining the watchlist out.

    sc = Scorer({"CXAI": SlowInputs(prior_close=1.6, shares_outstanding=..., ...), ...})
    sc.trades("CXAI", ts_ms, price, size)        # as they arrive: ms after 04:00 ET, one or many rows, in time order within a stock
    sc.quotes("CXAI", ts_ms, bid, ask, bid_size, ask_size)
    joined = sc.close_minute(334)                # once a minute, when minute 334 (09:34) is over: [Join(ticker, minute, score), ...]

What it is: the score of research/squeeze_stars (25 inputs, boosted trees fitted on 2020-22, cut frozen there) without hindsight in the machinery: a closed minute is all the scorer has, so nothing
later can reach it. A row that arrives for a minute already closed is counted in `late_rows` and left out, never patched in. research/squeeze_live holds the replay against the frozen list.

What the caller must supply, and must date honestly (`SlowInputs`): everything that does not come from today's tape. Unknown = NaN, which the model was trained to take. Short interest counts from its
PUBLICATION (about 14 days after settlement), not its settlement date. It does not connect to any market-data vendor and sends no orders.

The market inputs (`n50`: other stocks up 50% now) count the stocks this scorer is given. The model learned them on the archive, which kept only stocks that rose 30% in regular hours, so give it every
stock that is up, not only the favourites, and expect the live count to differ somewhat."""
from __future__ import annotations

from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path

import numpy as np

NAN = float("nan")
MIN_MS = 60_000.0
N_MIN = 960                                                    # 04:00 to 20:00
RTH0, RTH1 = 330, 720                                          # 09:30 and 16:00, minutes after 04:00
FIRST, LAST = 334, 660                                         # the minutes that are scored: closing 09:35 to 15:01
MIN_PRICE, MIN_DOLLARS, MIN_HIGH = 1.0, 2e6, 1.3
FEATURES = ("so", "sir", "ftd", "pain", "ssr", "fil", "dil", "turn", "rvol", "usd10", "accel", "gain", "dist", "vwap", "gopen", "rest", "nup", "reup", "spread", "tight", "n50", "hot5", "price", "serial", "m")
MODEL_FILE = Path(__file__).with_name("squeeze_model.npz")
Join = namedtuple("Join", "ticker minute score")
Bar = namedtuple("Bar", "high low first last volume first_ms last_ms")


@dataclass
class SlowInputs:
    """What is known about a stock before the session (or, for filings, when it is first up 30%)."""
    prior_close: float = NAN                                   # last regular-hours trade of the prior session (the study's own; not the official close)
    shares_outstanding: float = NAN                            # split-adjusted to today
    short_interest: float = NAN                                # shares, split-adjusted; from publication, not settlement
    fails: float = NAN                                         # published delivery fails, shares
    volume_3d: float = NAN                                     # mean volume of the 3 prior sessions, 04:00-20:00
    filings_24h: float = NAN                                   # SEC filings accepted in the last 24 hours
    offering: float = NAN                                      # 1 when a share-offering filing is in force
    ssr_carried: bool = False                                  # short-sale restriction carried over from yesterday
    doubled_5d: float = NAN                                    # stocks that doubled in the last 5 sessions
    doubled_180d: float = 0.0                                  # 1 when this stock doubled on an earlier day of the last 180


class Model:
    """The frozen boosted trees as plain arrays (no pickle, no library version to match). Gives the same probabilities as the fitted scikit-learn model (test_squeeze_score.py)."""

    def __init__(self, path=MODEL_FILE):
        z = np.load(path, allow_pickle=False)
        if tuple(z["features"].tolist()) != FEATURES:
            raise ValueError("the model file was made for other inputs")
        self.base, self.cut = float(z["base"]), float(z["cut"])
        self.root, self.feat, self.thr, self.left, self.right, self.miss, self.leaf, self.val = (z[k] for k in ("root", "feat", "thr", "left", "right", "miss", "leaf", "val"))

    def score(self, X) -> np.ndarray:
        """Probability-like score of each row (n, 25)."""
        X = np.atleast_2d(np.asarray(X, dtype=np.float32)).astype(np.float64)
        n = len(X)
        at = np.broadcast_to(self.root, (n, len(self.root))).copy()
        row = np.arange(n)[:, None]
        while True:
            leaf = self.leaf[at]
            if leaf.all():
                break
            v = X[row, self.feat[at]]
            go = np.where(np.isnan(v), self.miss[at], v <= self.thr[at])
            at = np.where(leaf, at, np.where(go, self.left[at], self.right[at]))
        return 1.0 / (1.0 + np.exp(-(self.base + self.val[at].sum(1))))


class Stock:
    """One stock's day, as far as it has gone."""

    def __init__(self, slow: SlowInputs):
        self.slow = slow
        self.hi, self.lo, self.cl, self.vol, self.spr = (np.full(N_MIN, np.nan) for _ in range(5))      # one slot per minute, filled as minutes close
        self.fill = np.full(N_MIN, np.nan)                     # the last price known at each minute
        self.typ, self.cum_usd, self.cum_vol, self.n_tr = np.zeros(N_MIN), np.zeros(N_MIN), np.zeros(N_MIN), np.zeros(N_MIN, int)
        self.day_high = self.rth_high = -1.0
        self.rth_low = np.inf
        self.rth_open = NAN
        self.high_at, self.rested_at = 0, -99                  # minute of the last new high; of the last one after a rest of 20 minutes
        self.n_up, self.reopened_up = 0, 0.0
        self.prev = None                                       # (minute, last_ms) of the last minute with a trade, from 09:20

    def close(self, m: int, bar: Bar | None, spread_bp: float) -> None:
        """Take in the closed minute m (bar None = no trade)."""
        k = m - 1
        last = self.fill[k] if m else NAN
        usd, vol = (self.cum_usd[k], self.cum_vol[k]) if m else (0.0, 0.0)
        n = self.n_tr[k] if m else 0
        self.spr[m] = spread_bp
        if bar is not None:
            self._pause(m, bar)
            self.hi[m], self.lo[m], self.cl[m], self.vol[m] = bar.high, bar.low, bar.last, bar.volume
            self.typ[m] = (bar.high + bar.low + bar.last) / 3.0
            if bar.high > self.day_high:
                if m - self.high_at >= 20 and bar.last > self.day_high:
                    self.rested_at = m
                self.day_high, self.high_at = bar.high, m
            if m >= RTH0:
                self.rth_high, self.rth_low = max(self.rth_high, bar.high), min(self.rth_low, bar.low)
                if self.rth_open != self.rth_open:
                    self.rth_open = bar.first
            last, usd, vol, n = bar.last, usd + self.typ[m] * bar.volume, vol + bar.volume, n + 1
        self.fill[m], self.cum_usd[m], self.cum_vol[m], self.n_tr[m] = last, usd, vol, n

    def _pause(self, m, bar):
        """A trading pause seen at its reopening: a silence of k x 5 minutes (-1 to +8 s) in regular hours, in a stock that traded in at least 5 of the 10 minutes before."""
        if m < 320 or m > RTH1:
            return
        if self.prev is not None:
            a, t = self.prev
            s = (bar.first_ms - t) / 1000.0
            k = round(s / 300.0)
            if 1 <= k <= 12 and -1.0 <= s - 300.0 * k <= 8.0 and a >= RTH0 and m < RTH1 and self.n_tr[a] - self.n_tr[a - 10] >= 5:
                if self.fill[a] > self.fill[a - 5]:
                    self.n_up += 1
                self.reopened_up = float(bar.first > self.fill[a])
        self.prev = (m, bar.last_ms)

    def gain(self, m: int) -> float:
        return self.fill[m] / self.slow.prior_close - 1.0

    def eligible(self, m: int) -> bool:
        return bool(FIRST <= m <= LAST and self.cl[m] == self.cl[m] and self.cl[m] >= MIN_PRICE and self.cum_usd[m] >= MIN_DOLLARS and self.rth_high / self.slow.prior_close >= MIN_HIGH)

    def _median(self, a, b, least):
        w = self.spr[a:b]
        w = w[np.isfinite(w)]
        return float(np.median(w)) if len(w) >= least else NAN

    def inputs(self, m: int, n50: float) -> list:
        """The 25 inputs at the closed minute m, in the order of FEATURES."""
        s, c = self.slow, self.cl[m]
        usd, vol = self.cum_usd, self.cum_vol
        div = lambda a, b: a / b if b else NAN
        under = float(np.nansum(self.vol[:m + 1][self.typ[:m + 1] < c * (1.0 - 1e-6)]))      # a minute traded at one price is not below itself (rounding of the mean of three equal prices)
        s10 = self._median(m - 9, m + 1, 3)
        return [s.shares_outstanding, div(s.short_interest, s.shares_outstanding), div(s.fails, s.shares_outstanding), under / vol[m], float(s.ssr_carried or self.rth_low <= 0.9 * s.prior_close),
             s.filings_24h, s.offering, div(vol[m], s.shares_outstanding), div(vol[m], s.volume_3d), usd[m] - usd[m - 10], div((vol[m] - vol[m - 10]) / 10.0, (vol[m - 10] - vol[m - 40]) / 30.0),
             self.gain(m), c / self.day_high - 1.0, c / (usd[m] / vol[m]) - 1.0, c / self.rth_open - 1.0, float(min(m - self.rested_at, 999)), float(self.n_up), self.reopened_up,
             s10, div(s10, self._median(m - 39, m - 9, 5)), n50, s.doubled_5d, c, s.doubled_180d, float(m)]


class Tape:
    """Raw rows of one stock, held only until their minute closes."""

    def __init__(self):
        self.tr, self.qu, self.late = [], [], 0

    @staticmethod
    def _take(rows, m):
        """(rows of minute m, rows still to come): `rows` is a list of column tuples in time order."""
        now, later = [], []
        for r in rows:
            k = np.searchsorted(r[0], (m + 1) * MIN_MS, "left")
            if k:
                now.append(tuple(c[:k] for c in r))
            if k < len(r[0]):
                later.append(tuple(c[k:] for c in r))
        return now, later

    def close(self, m):
        lo = m * MIN_MS
        now, self.tr = self._take(self.tr, m)
        bar = None
        if now:
            t, p, v = (np.concatenate(c) for c in zip(*now))
            ok = t >= lo
            self.late += int((~ok).sum())
            if ok.any():
                t, p, v = t[ok], p[ok], v[ok]
                bar = Bar(float(p.max()), float(p.min()), float(p[0]), float(p[-1]), float(v.sum()), float(t[0]), float(t[-1]))
        now, self.qu = self._take(self.qu, m)
        spread = NAN
        if now:
            t, b, a, bs, az = (np.concatenate(c) for c in zip(*now))
            ok = t >= lo
            self.late += int((~ok).sum())
            t, b, a, bs, az = t[ok], b[ok], a[ok], bs[ok], az[ok]
            good = (b > 0) & (a >= b) & (bs > 0) & (az > 0)
            life = np.diff(np.append(t, (m + 1) * MIN_MS))     # each quote of the minute counts for as long as it stood, to the minute's end at the latest
            w = life[good].sum()
            if w > 0:
                spread = float((20_000.0 * (a[good] - b[good]) / (a[good] + b[good]) * life[good]).sum() / w)
        return bar, spread


class Scorer:
    """Every stock of the day. Feed rows, then close each minute once, in order, from 0 (04:00) on."""

    def __init__(self, slow: dict[str, SlowInputs], model: Model | None = None):
        self.model = model or Model()
        self.stocks = {t: Stock(s) for t, s in slow.items()}
        self.tapes = {t: Tape() for t in slow}
        self.minute = -1                                       # the last closed minute
        self.joined: dict[str, Join] = {}
        self.scores: dict[str, float] = {}                     # latest score of each stock scored so far

    def add(self, ticker: str, slow: SlowInputs) -> None:
        """A stock that turns up during the day must bring its whole day so far: call this, feed its rows since 04:00, then `catch_up`."""
        self.stocks[ticker], self.tapes[ticker] = Stock(slow), Tape()

    def catch_up(self, ticker: str) -> None:
        for m in range(self.minute + 1):
            self.stocks[ticker].close(m, *self.tapes[ticker].close(m))

    @staticmethod
    def _cols(*c):
        c = tuple(np.atleast_1d(np.asarray(x, dtype=np.float64)) for x in c)
        if len(c[0]) > 1 and (np.diff(c[0]) < 0).any():
            raise ValueError("rows must be in time order")
        return c

    def trades(self, ticker, ts_ms, price, size) -> None:
        self.tapes[ticker].tr.append(self._cols(ts_ms, price, size))

    def quotes(self, ticker, ts_ms, bid, ask, bid_size, ask_size) -> None:
        self.tapes[ticker].qu.append(self._cols(ts_ms, bid, ask, bid_size, ask_size))

    @property
    def late_rows(self) -> int:
        return sum(t.late for t in self.tapes.values())

    def close_minute(self, m: int) -> list[Join]:
        """Close minute m for every stock, score the eligible ones and return those that join the watchlist now."""
        if m != self.minute + 1:
            raise ValueError(f"minutes close in order: expected {self.minute + 1}, got {m}")
        return self.close_bars(m, {t: tape.close(m) for t, tape in self.tapes.items()})

    def close_bars(self, m: int, bars: dict) -> list[Join]:
        """The same from ready one-minute bars: {ticker: (Bar or None, spread in bp)}."""
        self.minute = m
        for t, s in self.stocks.items():
            s.close(m, *bars.get(t, (None, NAN)))
        if not FIRST <= m <= LAST:
            return []
        up = {t: s.gain(m) >= 0.5 for t, s in self.stocks.items()}
        n_up = sum(up.values())
        who = [t for t, s in self.stocks.items() if s.eligible(m)]
        if not who:
            return []
        with np.errstate(divide="ignore", invalid="ignore"):
            X = np.array([self.stocks[t].inputs(m, n_up - up[t]) for t in who], dtype=np.float64)
        X[~np.isfinite(X)] = np.nan
        out = []
        for t, v in zip(who, self.model.score(X)):
            self.scores[t] = float(v)
            if v >= self.model.cut and t not in self.joined:
                self.joined[t] = Join(t, m, float(v))
                out.append(self.joined[t])
        return out
