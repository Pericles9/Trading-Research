"""One trading day: the score, the buy rule and the orders on one stream, with everything written to a journal. The same class runs live, without orders (a pretend broker) and in the evening replay.

    r = Runner(slow, broker, journal.append)
    r.start(now)
    r.trades("CXAI", ts, price, size); r.quotes("CXAI", ts, bid, ask, bid_size, ask_size)      # ts: ms after 04:00 ET, stamped by the market
    r.halt("CXAI", ts); r.resume("CXAI", ts)
    r.tick(now)                                                # at least twice a second; closes each minute half a second after it ends

`play` runs a whole recorded day through it. Nothing here connects to anything."""
from __future__ import annotations

import numpy as np

from .orders import CLOSE, Orders
from .pretend_broker import Pretend
from .squeeze_score import LAST, MIN_MS
from .squeeze_signal import DELAY_MS, Live

STEP_MS = 500.0


class Runner:
    def __init__(self, slow: dict, broker, write=None, saved: dict | None = None, prefix: str = "", model=None):
        self.write = write or (lambda x: None)
        self.live, self.broker, self.saved = Live(slow, model), broker, saved
        self.om = Orders(broker, lambda **k: self.write(k), prefix)
        self.now = 0.0

    def start(self, now) -> bool:
        self.now = now
        return self.om.recover(now, self.saved)

    # ---------------------------------------------------------------- market data
    def trades(self, t, ts, price, size):
        self.live.trades(t, ts, price, size)

    def quotes(self, t, ts, bid, ask, bid_size, ask_size):
        self.live.quotes(t, ts, bid, ask, bid_size, ask_size)
        if t in self.om.pos:                                   # only a held stock is watched quote by quote
            for x in zip(np.atleast_1d(ts).tolist(), np.atleast_1d(bid).tolist(), np.atleast_1d(ask).tolist()):
                self.om.quote(t, *x)
                self.answers(x[0])

    def halt(self, t, ts):
        self.live.halt(t, ts)
        self.om.halt(t, ts)

    def resume(self, t, ts):
        self.live.resume(t, ts)
        self.om.resume(t, ts)

    # ---------------------------------------------------------------- the clock
    def answers(self, now):
        for s in self.broker.messages():
            self.om.update(s, now)

    def tick(self, now):
        self.now = now
        self.answers(now)
        while self.live.signal.minute < LAST and now >= (self.live.signal.minute + 2) * MIN_MS + DELAY_MS:
            self._minute(self.live.signal.minute + 1, now)
        self.om.tick(now)
        self.answers(now)

    def _minute(self, m, now):
        joined, buys = self.live.close_minute(m, held=self.om.pos)
        for j in joined:
            self.write(dict(now=now, what="joined", ticker=j.ticker, minute=j.minute, score=j.score))
        for s in buys:
            self.write(dict(now=now, what="signal", ticker=s.ticker, minute=s.minute, close=s.close, broken=s.broken, rest=s.rest, gain=s.gain, spread=s.spread))
            self._recent(s.ticker, now)
            self.om.signal(s, now)
        if m == LAST:
            self.write(dict(now=now, what="scored", scores={t: v for t, v in self.live.score.scores.items()}, late=self.live.signal.late_rows))

    def _recent(self, t, now):
        """The order code has not followed this stock yet: give it the last quotes."""
        b = self.live.signal.books[t]
        parts = [b.qu] + [q for q in b.new_qu]
        ts, bid, ask = (np.concatenate(x) for x in zip(*parts))
        ok = (ts <= now) & b._outside(ts) & (bid > 0) & (ask >= bid)
        for x in zip(ts[ok][-150:].tolist(), bid[ok][-150:].tolist(), ask[ok][-150:].tolist()):
            self.om.quote(t, *x)


def play(slow: dict, tapes: dict, halts: dict | None = None, stops_awake: bool = True, model=None, until: float = CLOSE + 60_000.0, change=None):
    """Run a recorded day. `tapes`: {ticker: ((ts, price, size), (ts, bid, ask, bid size, ask size))}; `halts`: {ticker: [(start, end, known)]}. -> (journal, the pretend broker).
    `change(runner, now)`: called before every step, for tests that break something."""
    from ..backtest.engine import Market
    halts = {t: sorted(h) for t, h in (halts or {}).items()}
    tapes = {t: (tuple(np.asarray(c, dtype=np.float64) for c in a), tuple(np.asarray(c, dtype=np.float64) for c in b)) for t, (a, b) in tapes.items()}
    books: dict = {}

    def book(t):
        """The backtest's own market for this stock (its rules for token quotes and reopenings)."""
        if t not in books:
            a, q = tapes[t]
            books[t] = Market(_Rows(a, q, halts.get(t, [])), np.array(halts.get(t, []), dtype=np.float64).reshape(-1, 3))
        return books[t]

    def price(t, now):
        mk = book(t)
        if mk.halt_end_at(now) is not None or mk.in_gap(now):
            return None
        j = int(np.searchsorted(mk.qt, now, "right")) - 1
        return (float(mk.bid[j]), float(mk.ask[j])) if j >= 0 and mk.qt[j] > max([x for x in mk.he if x <= now], default=-1.0) else None

    journal: list = []
    b = Pretend(price, lambda t, now: book(t).halt_end_at(now) is not None, stops_awake=stops_awake)
    r = Runner(slow, b, journal.append, model=model)
    r.start(0.0)
    at = {t: [0, 0] for t in tapes}
    news = sorted([(max(k, s), 0, t, s) for t, h in halts.items() for s, e, k in h] + [(e, 1, t, e) for t, h in halts.items() for s, e, k in h])
    nk, now = 0, 0.0

    def due(upto):
        while b.due and min(b.due.values()) < upto:
            d = min(b.due.values())
            b.advance(d)
            r.answers(d)
            if b.due and min(b.due.values()) <= d:             # waits for a real quote
                break

    while now < until:
        nxt = (np.floor((now - DELAY_MS) / MIN_MS) + 1) * MIN_MS + DELAY_MS
        now = float(min(nxt, (np.floor(now / STEP_MS) + 1) * STEP_MS if r.om.pos else np.inf, news[nk][0] if nk < len(news) and news[nk][0] > now else np.inf, until))
        said = []                                              # a step ends at each halt message, so that rows and messages keep their order
        while nk < len(news) and news[nk][0] <= now:
            said.append(news[nk])
            nk += 1
        side = "left" if any(x[1] == 0 for x in said) else "right"
        for t, (a, q) in tapes.items():
            i, k = at[t][0], int(np.searchsorted(a[0], now, side))
            if k > i:
                r.trades(t, *(c[i:k] for c in a))
            j, z = at[t][1], int(np.searchsorted(q[0], now, side))
            if z > j:
                if t in r.om.pos:
                    r.live.quotes(t, *(c[j:z] for c in q))
                    for x in range(j, z):
                        due(q[0][x])
                        b.now = float(q[0][x])
                        if stops_awake and r.om.pos.get(t):
                            b.advance(b.now)
                        r.om.quote(t, b.now, float(q[1][x]), float(q[2][x]))
                        r.answers(b.now)
                else:
                    r.quotes(t, *(c[j:z] for c in q))
            at[t] = [k, z]
        for x in said:
            (r.resume if x[1] else r.halt)(x[2], x[3])
        due(now)
        b.advance(now)
        r.om.heard(now)
        if change:
            change(r, now)
        r.tick(now)
    return journal, b


class _Rows:
    """Just enough of a Feed for the backtest's Market: valid quotes outside halts."""

    def __init__(self, a, q, halts):
        keep = np.ones(len(q[0]), bool)
        for s, e, _ in halts:
            keep &= (q[0] < s) | (q[0] > e)
        c = {k: v[keep] for k, v in zip(("t", "bid", "ask", "bsz", "asz"), q)}
        c["valid"] = (c["bid"] > 0) & (c["ask"] >= c["bid"])
        self.quotes, self.trades = _Cols(c), _Cols(dict(t=a[0], price=a[1], size=a[2]))


class _Cols:
    def __init__(self, c):
        self.c, self.t = c, c["t"]

    def col(self, k):
        return self.c[k]
