"""Orders for the live squeeze strategy: buy on a signal, keep a stop at the broker, sell once, survive faults and restarts. It talks to a broker object and connects to nothing itself.

    om = Orders(broker, log=write)                             # `broker`: the five calls of `Broker` below; pretend_broker.Pretend is one
    om.recover(now, saved)                                     # always first: positions and orders come from the broker, `saved` (om.state()) only adds the highest bid
    om.signal(sig, now)                                        # a squeeze_signal.Signal
    om.quote("CXAI", now, bid, ask); om.halt("CXAI", now); om.resume("CXAI", now)
    om.heard(now)                                              # any market data, or the feed's heartbeat
    om.tick(now)                                               # at least twice a second: everything that waits, retries or watches the clock happens here
    om.kill(now)                                               # sell everything and buy nothing more

Times are ms after 04:00 ET. The rules are research/squeeze_live/DEMO_RULES.md. How it stays right when messages are lost, doubled or late:
  * What we hold is never counted from messages. Each order has ONE number, the shares filled so far, which can only rise; the position is the sum over orders. A message seen twice changes nothing.
  * An order we heard nothing about is ASKED for, never sent again blindly. Open orders and positions are read from the broker every 10 s; where the two disagree twice in a row, the broker is right.
  * A sale leaves only when no stop is open any more, for the shares then left. So the same share is never offered twice.
  * Whenever shares are held and no sale can go out (a halt, a pause between tries), the stop belongs at the broker."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass, field

MIN = 60_000.0
OPEN, FLAT, CLOSE = 330 * MIN, 715 * MIN, 720 * MIN            # 09:30, 15:55, 16:00
TRAIL, NOTIONAL = 0.25, 2000.0
MAX_LOSS = 2320.0                                              # from the account's highest point: no more buys
ASK_MS, POLL_MS, DEAD_MS = 3_000.0, 10_000.0, 15_000.0         # ask about a silent order; read the broker's books; an order the broker has never heard of
RETRY_MS, REST_MS = 5_000.0, 30_000.0
NAKED_MS, SILENT_MS, STALE_MS = 45_000.0, 60_000.0, 60_000.0
ENTRY_LIFE_MS = 30_000.0                                       # a buy still open after this is cancelled
FINAL = ("filled", "cancelled", "rejected")


@dataclass
class OrderState:
    """What the broker says about one order. `filled` is the total so far, `price` its average."""
    id: str
    ticker: str
    side: str                                                  # buy | sell
    kind: str                                                  # market | stop
    qty: int
    status: str = "working"                                    # working | filled | cancelled | rejected
    filled: int = 0
    price: float = float("nan")
    stop: float = float("nan")
    note: str = ""


class Unreachable(Exception):
    """The broker did not answer. The order may or may not have arrived."""


class Broker:
    """What the order code needs from a broker. Every call may raise Unreachable."""

    def submit(self, id: str, ticker: str, side: str, kind: str, qty: int, stop: float = float("nan"), attached: float = float("nan")) -> None:
        """`attached`: a stop that the broker itself places, under the id `id` + 'S', for what the buy has filled."""
        raise NotImplementedError

    def cancel(self, id: str) -> None:
        raise NotImplementedError

    def replace(self, id: str, qty: int, stop: float) -> None:
        """Change an open stop in one step: the old one stands until the new one does. `qty` = shares still to sell."""
        raise NotImplementedError

    def orders(self) -> dict[str, OrderState]:
        """Every order of today, open or not."""
        raise NotImplementedError

    def positions(self) -> dict[str, tuple[int, float]]:
        """{ticker: (shares, average price)}"""
        raise NotImplementedError


class RealQuotes:
    """Drops the token quotes left as a halt starts or ends, by the backtest's rule: a spread of at least 5% of the middle and 10 times the median of the 100 quotes before it, for at most a second."""

    def __init__(self):
        self.rel, self.since, self.held = deque(maxlen=100), None, None

    def take(self, now, bid, ask):
        """The quote when it is a market, else None."""
        r = (ask - bid) / ((ask + bid) / 2.0)
        token = False
        if r >= 0.05 and len(self.rel) >= 20:
            s = sorted(self.rel)
            n = len(s)
            token = r >= 10.0 * ((s[n // 2] + s[(n - 1) // 2]) / 2.0)
        self.rel.append(r)
        if not token:
            self.since = self.held = None
            return bid, ask
        if self.since is None:
            self.since = now
        self.held = (bid, ask)
        return (bid, ask) if now - self.since >= 1000.0 else None

    def stood(self, now):
        """The token quote that is still there after a second: it is the market then."""
        if self.held is not None and now - self.since >= 1000.0:
            q, self.held = self.held, None
            return q
        return None

    def halt(self):
        self.since = self.held = None


@dataclass
class Order:
    s: OrderState
    role: str                                                  # entry | stop | exit
    sent: float                                                # when we sent it
    known: bool = False                                        # the broker has confirmed it exists
    asked: float = -math.inf                                   # when we last asked about it
    cancel: float = -math.inf                                  # when we last asked to cancel it
    change: float = -math.inf                                  # when we last asked to change it

    @property
    def open(self):
        return self.s.status not in FINAL

    @property
    def left(self):
        return self.s.qty - self.s.filled


@dataclass
class Position:
    ticker: str
    base: int = 0                                              # shares that no order we know accounts for (after a restart, or when the broker disagrees)
    base_price: float = float("nan")
    orders: dict = field(default_factory=dict)
    peak: float = 0.0                                          # highest bid since the buy; the fill price at least
    leave: str = ""                                            # why it is being sold
    not_before: float = -math.inf
    sells_refused: int = 0
    stops_refused: int = 0
    stop_after: float = -math.inf
    naked: float | None = None                                 # since when shares are held without a stop or a sale
    odd: int = 0                                               # times in a row the broker's books said otherwise

    @property
    def qty(self) -> int:
        return self.base + sum(o.s.filled * (1 if o.s.side == "buy" else -1) for o in self.orders.values())

    def of(self, role):
        return [o for o in self.orders.values() if o.role == role and o.open]


def level(peak: float) -> float:
    """The stop price 25% under the peak, rounded down to a price an exchange takes."""
    x = peak * (1.0 - TRAIL)
    return math.floor(x * 100 + 1e-7) / 100 if x >= 1.0 else math.floor(x * 1e4 + 1e-7) / 1e4


class Orders:
    def __init__(self, broker: Broker, log=None, prefix: str = ""):
        self.b, self.write, self.prefix = broker, log or (lambda **k: None), prefix
        self.pos: dict[str, Position] = {}
        self.last: dict[str, tuple] = {}                       # ticker: (time, bid, ask)
        self.real: dict[str, RealQuotes] = {}
        self.halted: dict[str, float] = {}
        self.stopped = ""                                      # why no new buy may go out
        self.done_pnl, self.top_pnl = 0.0, 0.0
        self.alarms: list[tuple] = []
        self._said: dict[tuple, float] = {}
        self._heard, self._polled, self._n = -math.inf, -math.inf, 0
        self.silent = False

    # ---------------------------------------------------------------- outside events
    def heard(self, now):
        self._heard = max(self._heard, now)

    def signal(self, sig, now) -> bool:
        """Send the buy. False, with the reason in the log, when a rule forbids it."""
        t = sig.ticker
        q = self.last.get(t)
        why = (self.stopped or ("held" if t in self.pos else "") or ("halted" if t in self.halted else "") or ("too late" if now >= FLAT else "") or ("no data" if now - self._heard > SILENT_MS else "")
               or ("no quote" if q is None or now - q[0] > STALE_MS else ""))
        if why:
            self.write(now=now, what="buy not sent", ticker=t, why=why)
            return False
        n = max(1, int(NOTIONAL // q[2]))
        p = self.pos[t] = Position(t)
        self._send(p, "entry", "buy", "market", n, now, attached=level(q[2]))
        return True

    def quote(self, t, now, bid, ask):
        self.heard(now)
        if t in self.halted or not (bid > 0 and ask >= bid):
            return
        r = self.real.get(t)
        if r is None:
            r = self.real[t] = RealQuotes()
        q = r.take(now, bid, ask)
        if q:
            self._market(t, now, *q)

    def _market(self, t, now, bid, ask):
        self.last[t] = (now, bid, ask)
        p = self.pos.get(t)
        if p is None or p.qty <= 0:
            return
        if bid > p.peak:
            p.peak = bid
        if not p.leave and bid <= p.peak * (1.0 - TRAIL):
            self._leave(p, "trail", now)
            self._manage(p, now)

    def halt(self, t, now):
        self.halted.setdefault(t, now)
        if t in self.real:
            self.real[t].halt()
        self.write(now=now, what="halt", ticker=t)

    def resume(self, t, now):
        self.halted.pop(t, None)
        self.write(now=now, what="resume", ticker=t)

    def kill(self, now):
        self.stopped = "kill switch"
        self.write(now=now, what="kill switch")
        for p in self.pos.values():
            self._leave(p, "kill", now)
        self.tick(now)

    def update(self, s: OrderState, now):
        """An order message, in any order, any number of times."""
        p = self.pos.get(s.ticker)
        o = p.orders.get(s.id) if p else None
        if o is None:
            if p is not None and s.id.endswith("S") and s.id[:-1] in p.orders:      # the stop the broker attached to our buy
                o = p.orders[s.id] = Order(OrderState(**{**asdict(s), "filled": 0, "status": "working"}), "stop", now)
            else:
                return                                         # an old order of a closed position: the 10-second reading finds anything that matters
        self._take(p, o, s, now)
        self._manage(p, now)

    # ---------------------------------------------------------------- the broker's answers
    def _take(self, p, o, s, now):
        was, had = o.s.status, o.s.filled
        o.known = True
        if s.filled > had:
            o.s.filled, o.s.price = s.filled, s.price
            self.write(now=now, what="filled", ticker=p.ticker, id=o.s.id, role=o.role, shares=s.filled, of=o.s.qty, price=s.price)
            if o.role == "entry":
                p.peak = max(p.peak, s.price)
        if o.open:
            if s.status in FINAL:
                o.s.status, o.s.note = s.status, s.note
                if s.status == "rejected" and was != "rejected":
                    self._refused(p, o, now)
            if s.kind == "stop" and s.stop == s.stop:
                o.s.stop, o.s.qty = s.stop, s.qty

    def _refused(self, p, o, now):
        self.write(now=now, what="rejected", ticker=p.ticker, id=o.s.id, role=o.role, note=o.s.note)
        if o.role == "exit":
            p.sells_refused += 1
            k = p.sells_refused % 3
            p.not_before = now if k == 1 else now + (RETRY_MS if k == 2 else REST_MS)
            if k == 0:
                self.alarm(now, p.ticker, "sale rejected three times")
        elif o.role == "stop":
            p.stops_refused += 1
            p.stop_after = now + (0 if p.stops_refused == 1 else RETRY_MS)
            p.not_before = min(p.not_before, now + RETRY_MS)   # no rest between sales without a stop
            if p.stops_refused >= 3:
                self.alarm(now, p.ticker, "stop rejected three times")

    def _call(self, now, f, *a, **k):
        try:
            return True, f(*a, **k)
        except Unreachable:
            self.alarm(now, "", "broker does not answer")
            return False, None

    def _send(self, p, role, side, kind, qty, now, **k):
        self._n += 1
        id = f"{self.prefix}{p.ticker}-{int(now)}-{self._n}-{role[0]}"
        o = p.orders[id] = Order(OrderState(id, p.ticker, side, kind, qty, "sent", stop=k.get("stop", float("nan"))), role, now)
        self.write(now=now, what="order", ticker=p.ticker, id=id, role=role, side=side, kind=kind, qty=qty, why=p.leave if role == "exit" else "", **k)
        self._call(now, self.b.submit, id, p.ticker, side, kind, qty, **k)      # unreachable: it may have arrived all the same, so it stays 'sent' and is asked for

    def _cancel(self, o, now):
        if now - o.cancel >= ASK_MS:
            o.cancel = now
            self.write(now=now, what="cancel", ticker=o.s.ticker, id=o.s.id, role=o.role)
            self._call(now, self.b.cancel, o.s.id)

    def _read(self, now):
        """The broker's books against ours."""
        self._polled = now
        ok, his = self._call(now, self.b.orders)
        ok2, held = self._call(now, self.b.positions) if ok else (False, None)
        if not ok2:
            return
        for s in his.values():
            p = self.pos.get(s.ticker)
            if p is not None and (s.id in p.orders or s.id[:-1] in p.orders):
                if s.id not in p.orders:
                    p.orders[s.id] = Order(OrderState(**{**asdict(s), "filled": 0, "status": "working"}), "stop", now)
                self._take(p, p.orders[s.id], s, now)
        for p in self.pos.values():
            for o in p.orders.values():
                o.asked = now
                if o.open and o.s.id not in his and now - o.sent > DEAD_MS:
                    o.s.status, o.s.note = "rejected", "never arrived"
                    self._refused(p, o, now)
        for t in set(held) | set(self.pos):
            n, avg = held.get(t, (0, float("nan")))
            p = self.pos.get(t)
            if p is None:
                if n:
                    self.alarm(now, t, f"the broker holds {n} shares we did not know of")
                    p = self.pos[t] = Position(t, base=n, base_price=avg, peak=avg)
                continue
            p.odd = p.odd + 1 if n != p.qty else 0
            if p.odd >= 2:
                self.alarm(now, t, f"the broker holds {n} shares, we counted {p.qty}")
                p.base += n - p.qty
                p.base_price = avg
                p.odd = 0

    # ---------------------------------------------------------------- the clock
    def tick(self, now):
        for t, r in self.real.items():
            q = r.stood(now)
            if q and t not in self.halted:
                self._market(t, now, *q)
        quiet = now - self._heard > SILENT_MS
        if quiet and not self.silent and OPEN <= now < CLOSE:
            self.alarm(now, "", "no market data for 60 seconds")
        self.silent = quiet
        waiting = any(o.open and (now - max(o.sent, o.asked) > ASK_MS) and (not o.known or max(o.cancel, o.change) > o.asked) for p in self.pos.values() for o in p.orders.values())
        if now - self._polled >= POLL_MS or waiting:
            self._read(now)
        for p in list(self.pos.values()):
            if now >= FLAT:
                self._leave(p, "flat_at", now)
            self._manage(p, now)

    def _leave(self, p, why, now):
        if not p.leave:
            p.leave = why
            self.write(now=now, what="leave", ticker=p.ticker, why=why, peak=p.peak, bid=self.last.get(p.ticker, (0, float("nan")))[1])

    def _manage(self, p, now):
        """Bring the broker's orders in line with what should be there now."""
        q, entry, stops, exits = p.qty, p.of("entry"), p.of("stop"), p.of("exit")
        for o in entry:
            if p.leave or now - o.sent > ENTRY_LIFE_MS:
                self._cancel(o, now)
        if q <= 0:
            if q < 0:
                self.stopped = self.stopped or "sold more than we held"
                self.alarm(now, p.ticker, f"short {-q} shares")
            if not entry:
                for o in stops + exits:
                    self._cancel(o, now)
                if q == 0 and not stops and not exits:
                    self._closed(p, now)
            p.naked = None
            return
        covered = sum(o.left for o in stops + exits if o.known) >= q
        p.naked = None if covered else now if p.naked is None else p.naked
        if p.naked is not None and now - p.naked > NAKED_MS:
            self.alarm(now, p.ticker, "held without a stop for 45 seconds")
            self._leave(p, "no stop", now)
        if exits:
            return                                             # a sale is working (or we are asking whether it is)
        if p.leave and p.ticker not in self.halted and now >= p.not_before and now >= OPEN and now < CLOSE:
            if entry:
                return                                         # its cancel first: shares may still arrive
            if stops:
                for o in stops:
                    self._cancel(o, now)
                return
            self._send(p, "exit", "sell", "market", q, now)
            return
        if now >= CLOSE:
            self.alarm(now, p.ticker, f"{q} shares held after the close: sell at the next open")
        if p.peak <= 0 or not OPEN <= now < CLOSE:             # outside regular hours a stop does not work
            p.naked = None
            return
        want = level(p.peak)
        if p.leave and p.ticker in self.last:                  # the price may be through the level already, and a stop above the market is refused
            want = min(want, level(self.last[p.ticker][1] * 0.98 / (1.0 - TRAIL)))
        if not stops:
            if now >= p.stop_after and not entry:
                self._send(p, "stop", "sell", "stop", q, now, stop=want)
            return
        for o in stops[1:]:
            self._cancel(o, now)
        o = stops[0]
        if o.known and not entry and o.cancel < o.sent and (o.left != q or (want > o.s.stop + 1e-9 and int(now // MIN) > int(max(o.change, o.sent) // MIN))) and now - o.change >= ASK_MS:
            o.change = now
            self.write(now=now, what="move stop", ticker=p.ticker, id=o.s.id, qty=q, stop=max(want, o.s.stop))
            self._call(now, self.b.replace, o.s.id, q, max(want, o.s.stop))

    def _closed(self, p, now):
        cost = p.base * p.base_price if p.base else 0.0
        got = sum(o.s.filled * o.s.price * (1 if o.s.side == "sell" else -1) for o in p.orders.values() if o.s.filled)
        pnl = got - cost if got == got and cost == cost else 0.0
        self.done_pnl += pnl
        self.top_pnl = max(self.top_pnl, self.done_pnl)
        del self.pos[p.ticker]
        self.write(now=now, what="closed", ticker=p.ticker, pnl=round(pnl, 2), why=p.leave or "stop at the broker")
        if self.top_pnl - self.done_pnl > MAX_LOSS and not self.stopped:
            self.stopped = "loss limit"
            self.alarm(now, "", f"down ${self.top_pnl - self.done_pnl:.0f} from the highest point: no more buys")

    def alarm(self, now, ticker, text):
        """At most once a minute for the same thing."""
        k = (ticker, text)
        if now - self._said.get(k, -math.inf) >= MIN:
            self._said[k] = now
            self.alarms.append((now, ticker, text))
            self.write(now=now, what="ALARM", ticker=ticker, text=text)

    # ---------------------------------------------------------------- restarts
    def state(self) -> dict:
        """What a restart cannot learn from the broker. Save it after every change."""
        return dict(peaks={t: p.peak for t, p in self.pos.items() if p.peak > 0}, leave={t: p.leave for t, p in self.pos.items() if p.leave}, stopped=self.stopped, done=self.done_pnl, top=self.top_pnl)

    def recover(self, now, saved: dict | None = None, carried: bool = False) -> bool:
        """Start from the broker's books. False when it does not answer: call again. `carried`: a new day; whatever is held is left over from a halt into the close and is sold at the open."""
        ok, his = self._call(now, self.b.orders)
        ok2, held = self._call(now, self.b.positions) if ok else (False, None)
        if not ok2:
            return False
        saved = saved or {}
        self.pos, self._polled = {}, now
        self.stopped, self.done_pnl, self.top_pnl = saved.get("stopped", ""), saved.get("done", 0.0), saved.get("top", 0.0)
        names = {t for t, (n, _) in held.items() if n} | {s.ticker for s in his.values() if s.status not in FINAL}
        for t in names:
            n, avg = held.get(t, (0, float("nan")))
            p = self.pos[t] = Position(t, base_price=avg)
            for s in his.values():
                if s.ticker == t and s.status not in FINAL:
                    p.orders[s.id] = Order(OrderState(**asdict(s)), "entry" if s.side == "buy" else "stop" if s.kind == "stop" else "exit", now, known=True)
            p.base = n - p.qty
            stops = [o.s.stop for o in p.of("stop")]
            p.peak = max([saved.get("peaks", {}).get(t, 0.0)] + [x / (1.0 - TRAIL) for x in stops] + ([avg] if avg == avg else []))
            if carried and n:
                self._leave(p, "left from yesterday", now)
            elif saved.get("leave", {}).get(t):
                p.leave = saved["leave"][t]
            for o in p.of("entry"):
                self._cancel(o, now)                           # a buy that was under way at a crash is not continued
        self.write(now=now, what="restart", held={t: n for t, (n, _) in held.items()}, open=[s.id for s in his.values() if s.status not in FINAL])
        return True
