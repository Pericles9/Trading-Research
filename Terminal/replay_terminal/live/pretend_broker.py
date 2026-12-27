"""A broker for tests. It fills at the quotes it is given, and misbehaves when told to. Unlike most real ones it lets us sell shares we do not hold, so that a double sale shows.

`price(ticker, now)` -> (bid, ask) or None; `halted(ticker, now)` -> bool. Time moves with `advance(now)`; messages come out of `messages()`. `faults`: {name: value}, read at every step, so a test can switch them on and off:
  reject_buy, reject_sell, reject_stop: how many more of these to refuse     pieces: fill market orders in this many parts, a second apart
  lose: drop messages     double: send every message twice     no_answer: an order arrives but the call fails     down: nothing arrives, every call fails"""
from __future__ import annotations

from dataclasses import asdict

from .orders import FINAL, Broker, OrderState, Unreachable


class Pretend(Broker):
    def __init__(self, price, halted=lambda t, now: False, delay_ms=500.0, stops_awake=True):
        self.price, self.is_halted, self.delay, self.awake = price, halted, delay_ms, stops_awake
        self.now, self.book, self.attached, self.due, self.part = 0.0, {}, {}, {}, {}
        self.held, self.cost, self.out, self.faults, self.fills = {}, {}, [], {}, []
        self.began, self.ended = {}, {}                        # when each order started and stopped working

    # ------------------------------------------------ calls
    def _arrives(self):
        if self.faults.get("down"):
            raise Unreachable
        return not self.faults.get("no_answer")

    def _answer(self, ok):
        if not ok:
            raise Unreachable

    def _refuse(self, what):
        n = self.faults.get(what, 0)
        if n:
            self.faults[what] = n - 1
        return bool(n)

    def submit(self, id, ticker, side, kind, qty, stop=float("nan"), attached=float("nan")):
        ok = self._arrives()
        if id in self.book:
            raise AssertionError("the same order id twice")
        s = self.book[id] = OrderState(id, ticker, side, kind, int(qty), stop=stop)
        q = self.price(ticker, self.now)
        if self._refuse("reject_buy" if side == "buy" else "reject_stop" if kind == "stop" else "reject_sell"):
            s.status, s.note = "rejected", "refused"
        elif kind == "stop" and q and stop >= q[0]:
            s.status, s.note = "rejected", "stop price not under the market"
        elif kind == "market":
            self.due[id] = self.now + self.delay
            self.part[id] = max(1, int(self.faults.get("pieces", 1)))
        if attached == attached:
            self.attached[id] = attached
        self._say(s)
        self._answer(ok)

    def cancel(self, id):
        ok = self._arrives()
        s = self.book.get(id)
        if s and s.status not in FINAL:
            s.status = "cancelled"
            self.due.pop(id, None)
        if s:
            self._say(s)
        self._answer(ok)

    def replace(self, id, qty, stop):
        ok = self._arrives()
        s = self.book.get(id)
        q = self.price(s.ticker, self.now) if s else None
        if s and s.status not in FINAL and id not in self.due and not self._refuse("reject_stop") and not (q and stop >= q[0]):
            s.stop, s.qty = stop, s.filled + int(qty)
        if s:
            self._say(s)
        self._answer(ok)

    def orders(self):
        self._answer(not self.faults.get("down"))
        return {k: OrderState(**asdict(s)) for k, s in self.book.items()}

    def positions(self):
        self._answer(not self.faults.get("down"))
        return {t: (n, self.cost.get(t, float("nan"))) for t, n in self.held.items() if n}

    # ------------------------------------------------ the market
    def _say(self, s):
        self.began.setdefault(s.id, self.now)
        if s.status in FINAL:
            self.ended.setdefault(s.id, self.now)
        if self.faults.get("lose") or self.faults.get("down"):
            return
        self.out += [OrderState(**asdict(s))] * (2 if self.faults.get("double") else 1)

    def messages(self):
        out, self.out = self.out, []
        return out

    def _fill(self, s, n, px):
        t = s.ticker
        s.price = px if not s.filled else (s.price * s.filled + px * n) / (s.filled + n)
        s.filled += n
        if s.side == "buy":
            self.cost[t] = px if not self.held.get(t) else (self.cost[t] * self.held[t] + px * n) / (self.held[t] + n)
        self.held[t] = self.held.get(t, 0) + (n if s.side == "buy" else -n)
        self.fills.append((self.now, s.id, t, s.side, n, px))
        if s.filled >= s.qty:
            s.status = "filled"
            self.due.pop(s.id, None)
        self._say(s)
        lv = self.attached.get(s.id)
        if lv is not None:
            c = self.book.get(s.id + "S")
            if c is None:
                c = self.book[s.id + "S"] = OrderState(s.id + "S", t, "sell", "stop", 0, stop=lv)
            if c.status not in FINAL:
                c.qty = s.filled
                self._say(c)

    def advance(self, now):
        self.now = now
        for s in list(self.book.values()):
            if s.status in FINAL or self.is_halted(s.ticker, now):
                continue
            q = self.price(s.ticker, now)
            if q is None:
                continue
            if s.kind == "stop" and s.id not in self.due and self.awake and s.qty > s.filled and q[0] <= s.stop:
                self.due[s.id], self.part[s.id] = now, max(1, int(self.faults.get("pieces", 1)))
            if now >= self.due.get(s.id, float("inf")):
                left, k = s.qty - s.filled, self.part[s.id]
                n = left if k <= 1 else max(1, left // k)
                self.part[s.id], self.due[s.id] = k - 1, now + 1000.0
                self._fill(s, n, q[1] if s.side == "buy" else q[0])

    def uncovered(self, t) -> int:
        """Shares held that no working stop or sale would sell: what the test judges."""
        n = self.held.get(t, 0)
        return n - sum(s.qty - s.filled for s in self.book.values() if s.ticker == t and s.side == "sell" and s.status not in FINAL) if n > 0 else 0

    def statement(self) -> list[dict]:
        """The day as the broker would report it: every order with its times and fills."""
        return [dict(id=s.id, ticker=s.ticker, side=s.side, kind=s.kind, qty=s.qty, status=s.status, stop=s.stop, began=self.began[s.id], ended=self.ended.get(s.id),
                     fills=[(t, n, px) for t, i, _, _, n, px in self.fills if i == s.id]) for s in self.book.values()]
