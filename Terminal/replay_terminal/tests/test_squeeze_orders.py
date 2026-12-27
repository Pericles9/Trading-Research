"""The order code against the pretend broker: the rules one by one, and a small batch of random faults (the large ones are research/squeeze_live/orders_faults.py)."""
import importlib.util
from pathlib import Path

import pytest

from Terminal.replay_terminal.live.orders import CLOSE, FLAT, MIN, OPEN, Orders, RealQuotes, level
from Terminal.replay_terminal.live.pretend_broker import Pretend
from Terminal.replay_terminal.live.squeeze_signal import Signal

SIG = Signal("A", 0, 0, 0, 0, 0, 0)


class Day:
    """A stock whose bid follows `path` {ms after the start: bid}; one step is half a second."""

    def __init__(self, path=None, t0=400 * MIN, **k):
        self.path, self.t, self.t0, self.off, self.quiet = path or {0: 4.0}, t0, t0, False, False
        self.b = Pretend(lambda _, now: (self.bid(now), self.bid(now) + 0.01), lambda _, now: self.off, **k)
        self.log = []
        self.new()

    def new(self, saved=None, **k):
        self.om = Orders(self.b, lambda **x: self.log.append(x), prefix=f"n{len(self.log)}-")
        return self.om.recover(self.t, saved, **k)

    def bid(self, now):
        return [v for a, v in sorted(self.path.items()) if a <= now - self.t0][-1]

    def go(self, seconds):
        for _ in range(int(seconds * 2)):
            self.t += 500.0
            self.b.advance(self.t)
            for s in self.b.messages():
                self.om.update(s, self.t)
            if not self.quiet and not self.off:
                self.om.quote("A", self.t, self.bid(self.t), self.bid(self.t) + 0.01)
            self.om.tick(self.t)
        return self

    def buy(self):
        self.go(1)
        assert self.om.signal(SIG, self.t)
        return self.go(2)

    @property
    def stop(self):
        s = [s for s in self.b.book.values() if s.kind == "stop" and s.status == "working"]
        assert len(s) <= 1
        return s[0] if s else None

    def sold(self):
        return sum(f[4] for f in self.b.fills if f[3] == "sell")


def test_a_buy_is_2000_dollars_and_has_its_stop_at_once():
    d = Day().buy()
    assert d.b.held == {"A": 498} and d.stop.qty == 498 and d.stop.stop == level(4.01) == 3.0


def test_the_stop_is_raised_and_never_lowered():
    d = Day({0: 4.0, 70_000: 6.0, 200_000: 5.0}).buy().go(180)
    assert d.stop.stop == 4.5
    assert d.go(120).stop.stop == 4.5


def test_25_percent_under_the_highest_bid_sells_everything_once():
    d = Day({0: 4.0, 70_000: 8.0, 90_000: 6.0}, stops_awake=False).buy().go(120)
    assert d.sold() == 498 and d.b.held["A"] == 0 and not d.om.pos and d.stop is None
    assert [x["why"] for x in d.log if x["what"] == "closed"] == ["trail"]
    assert d.om.signal(SIG, d.t)                               # a fresh signal may buy again


def test_out_at_1555():
    d = Day(t0=FLAT - 60_000).buy().go(70)
    assert d.sold() == 498 and d.om.done_pnl == pytest.approx(-4.98)
    assert not d.om.signal(SIG, d.t) and d.log[-1]["why"] == "too late"


def test_no_second_buy_while_held_and_none_without_data_or_in_a_halt():
    d = Day().buy()
    assert not d.om.signal(SIG, d.t) and d.log[-1]["why"] == "held"
    d = Day().go(2)
    d.om.halt("A", d.t)
    assert not d.om.signal(SIG, d.t) and d.log[-1]["why"] == "halted"
    d = Day().go(2)
    d.quiet = True
    d.go(61)
    assert not d.om.signal(SIG, d.t) and d.log[-1]["why"] == "no data" and any("no market data" in a[2] for a in d.om.alarms)


def test_a_halt_is_held_with_the_stop_in_place_and_sold_at_the_reopen():
    d = Day({0: 4.0, 100_000: 2.0}).buy()
    d.off = True
    d.om.halt("A", d.t)
    d.go(200)
    assert d.sold() == 0 and d.stop is not None
    d.off = False
    d.om.resume("A", d.t)
    assert d.go(5).sold() == 498


def test_a_halt_into_the_close_is_sold_at_the_next_open():
    d = Day(t0=FLAT - 60_000).buy()
    d.off = True
    d.om.halt("A", d.t)
    d.go(400)
    assert d.sold() == 0 and any("after the close" in a[2] for a in d.om.alarms)
    d.off, d.t, d.t0 = False, OPEN - 10_000, OPEN - 10_000
    d.new(d.om.state(), carried=True)
    assert d.go(9).sold() == 0 and d.go(5).sold() == 498


def test_three_rejected_sales_raise_an_alarm_put_the_stop_back_and_try_again():
    d = Day(t0=FLAT - 60_000).buy()
    d.b.faults["reject_sell"] = 3
    d.go(70)
    assert d.sold() == 0 and d.stop.qty == 498 and any("sale rejected" in a[2] for a in d.om.alarms)
    assert d.go(40).sold() == 498


def test_a_refused_sale_after_a_fall_is_covered_by_a_stop_under_the_market():
    d = Day({0: 4.0, 70_000: 2.5}, stops_awake=False).buy()
    d.b.faults["reject_sell"] = 3
    d.go(80)
    assert d.sold() == 0 and d.stop.stop == 2.45 and d.go(40).sold() == 498


def test_a_position_that_gets_no_stop_is_sold():
    d = Day()
    d.go(1)
    d.b.held, d.b.cost = {"A": 100}, {"A": 4.0}
    d.b.faults["reject_stop"] = 99
    d.new()
    d.go(60)
    assert d.sold() == 100 and d.b.held["A"] == 0


def test_after_a_restart_the_broker_is_believed_and_the_highest_bid_is_remembered():
    path = {0: 4.0, 70_000: 8.0, 72_000: 7.0}
    d = Day(path).buy().go(75)                                 # the peak of 8 came after the last raise of the stop
    d.new(d.om.state())
    assert d.om.pos["A"].qty == 498 and d.om.pos["A"].peak == 8.0
    d.go(70)
    assert d.stop.stop == 6.0
    d = Day(path).buy().go(75)
    d.b.held["A"] = 0                                          # sold behind our back
    d.b.cancel(d.stop.id)
    d.new(d.om.state())
    assert not d.om.pos


def test_shares_we_did_not_know_of_are_protected():
    d = Day().go(1)
    d.b.held, d.b.cost = {"A": 70}, {"A": 4.0}
    d.go(15)
    assert d.stop.qty == 70 and any("did not know" in a[2] for a in d.om.alarms)


def test_the_same_message_twice_changes_nothing():
    d = Day().buy()
    s = next(s for s in d.b.book.values() if s.side == "buy")
    for _ in range(3):
        d.om.update(s, d.t)
    assert d.om.pos["A"].qty == 498


def test_the_switch_sells_everything_and_buys_nothing_more():
    d = Day().buy()
    d.om.kill(d.t)
    assert d.go(3).sold() == 498 and not d.om.signal(SIG, d.t) and d.log[-1]["why"] == "kill switch"
    d.new(d.om.state())
    assert not d.om.signal(SIG, d.t)                           # also after a restart


def test_a_large_loss_stops_the_buying():
    d = Day()
    d.go(1)
    d.om.top_pnl, d.om.done_pnl = 2319.0, 0.0
    d.om.signal(SIG, d.t)
    d.go(2)
    d.om.pos["A"].leave = "test"
    d.go(3)
    assert d.om.stopped == "loss limit" and not d.om.signal(SIG, d.t)


def test_token_quotes_at_a_halt_are_not_a_market():
    r = RealQuotes()
    for k in range(100):
        assert r.take(k * 10.0, 5.0, 5.01)
    assert r.take(2000.0, 3.0, 7.0) is None and r.stood(2500.0) is None
    assert r.stood(3000.0) == (3.0, 7.0)                       # still there after a second: it is the market
    assert r.take(3100.0, 5.0, 5.01)


def test_random_faults():
    p = Path(__file__).resolve().parents[3] / "research/squeeze_live/orders_faults.py"
    spec = importlib.util.spec_from_file_location("orders_faults", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    bad = [(s, b) for s in range(60) for b in [m.afternoon(s)[1]] if b]
    assert not bad
