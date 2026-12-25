"""Placeholder quotes (a market maker's token bid and offer far from the market, shown for a moment as a halt starts and as the stock reopens) neither trigger an exit nor fill an order.
The first tape is the shape of BBBY 2023-02-06 15:37:32: a 25% trail was 'hit' by a 100-share 3.15 bid at the instant of the halt and 'filled' at 2.75, one millisecond before the stock reopened at 5.75."""
import numpy as np
import pytest

from Terminal.replay_terminal.backtest.engine import ENGINE_VERSION, PLACEHOLDER_WAIT_MS, Market, Settings, simulate
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size
from Terminal.replay_terminal.indicators._feed import RTH_OPEN
from Terminal.replay_terminal.tests.test_backtest_engine import Fake

T0 = RTH_OPEN + 120_000.0
HALT = (T0 + 60_000.0, T0 + 360_000.0)                                       # a five-minute pause


def play(quotes, exits, halts=(HALT,), side="long", clock=None, enter_at=T0, st=None):
    """quotes: (ms after T0, bid, ask). A steady 5.74 / 5.75 market runs from a minute before T0 (every 0.5 s) to the first given quote."""
    base = [(x, 5.74, 5.75) for x in np.arange(-60_000.0, min(quotes[0][0], 59_000.0), 500.0)]
    q = np.array(base + [tuple(map(float, r)) for r in quotes])
    if clock is not None:
        q = q[q[:, 0] + T0 <= clock]
    n = len(q)
    f = Fake(q[:, 0] + T0, q[:, 1], q[:, 2], np.full(n, 100.0), np.full(n, 100.0), np.ones(n, bool), q[:, 0] + T0, (q[:, 1] + q[:, 2]) / 2, np.full(n, 100.0))
    g = np.arange(T0 - 30_000.0, T0 + 900_000.0, 100.0)
    mk = Market(f, [(a, b, a) for a, b in halts])
    s = Settings.from_dict({"round_trip_bp": 0.0, "round_trip_cents": 0.0, "signal_lag_ms": 0.0, **(st or {})})
    return simulate(Plan(enter=g == enter_at, exits=exits, size=Size(shares=100), side=side), g, mk, s, clock)[0]


REAL = [(360_002.0, 5.75, 5.76), (360_500.0, 5.80, 5.81), (400_000.0, 5.90, 5.91), (800_000.0, 5.90, 5.91)]
BBBY = [(59_999.0, 5.50, 5.75), (60_000.0, 3.15, 6.68), (360_001.0, 2.75, 6.68)] + REAL
STAYS = [(59_000.0, 5.74, 5.75), (360_001.0, 2.75, 6.68), (380_000.0, 5.75, 5.76), (800_000.0, 5.75, 5.76)]


def test_a_halt_edge_placeholder_does_not_hit_the_trail():
    t, = play(BBBY, Exits(trail_bp=2500.0, max_hold_s=600.0))
    assert t["exit_reason"] == "max_hold" and t["exit_px"] == 5.90
    assert t["mae_bp"] > -500


def test_a_short_is_not_stopped_by_the_placeholder_offer():
    t, = play(BBBY, Exits(stop_bp=1000.0, max_hold_s=600.0), side="short")
    assert t["exit_reason"] == "max_hold" and t["exit_px"] == 5.91


@pytest.mark.parametrize("side,px", [("long", 5.75), ("short", 5.76)])
def test_an_order_waiting_for_the_reopen_fills_at_the_first_real_quote(side, px):
    t, = play(BBBY, Exits(max_hold_s=100.0), side=side)                       # the time exit falls inside the halt
    assert t["exit_reopen"] and t["exit_px"] == px and t["exit_t"] == T0 + 360_002.0


def test_an_entry_that_waits_for_the_reopen_does_not_pay_the_placeholder_offer():
    t, = play(BBBY, Exits(max_hold_s=30.0), enter_at=T0 + 59_900.0)
    assert t["entry_reopen"] and t["entry_px"] == 5.76 and t["entry_t"] == T0 + 360_002.0


def test_a_real_collapse_still_stops_the_trade_and_pays_the_low_price():
    q = [(59_999.0, 5.50, 5.75), (60_000.0, 3.15, 6.68), (360_001.0, 2.75, 6.68), (360_002.0, 3.00, 3.02), (361_000.0, 2.90, 2.92), (800_000.0, 2.9, 2.92)]
    t, = play(q, Exits(trail_bp=2500.0, max_hold_s=600.0))
    assert t["exit_reason"] == "trail" and t["exit_trigger_t"] == T0 + 360_002.0 and t["exit_px"] == 3.00


def test_a_wide_market_that_stays_is_the_market():
    """No better quote within the wait: an order pays the wide one, and a stop sees it, at the end of the wait."""
    t, = play(STAYS, Exits(max_hold_s=100.0))
    assert t["exit_px"] == 2.75 and t["exit_t"] == T0 + 360_001.0 + PLACEHOLDER_WAIT_MS
    t, = play(STAYS, Exits(trail_bp=2500.0, max_hold_s=600.0))
    assert t["exit_reason"] == "trail" and t["exit_trigger_t"] == T0 + 360_001.0 + PLACEHOLDER_WAIT_MS and t["exit_px"] == 2.75


def test_an_order_arriving_on_a_placeholder_never_gets_the_better_price_from_before_it():
    q = [(20_000.0, 3.15, 6.68), (20_300.0, 4.50, 4.51), (800_000.0, 4.50, 4.51)]
    t, = play(q, Exits(max_hold_s=19.2), halts=())                            # entry at 500, exit order arrives at 20,200: the old 5.74 bid has gone
    assert t["exit_t"] == T0 + 20_300.0 and t["exit_px"] == 4.50


def test_an_always_wide_stock_is_left_alone():
    """A spread of 20% all day is ordinary for this stock, so nothing is dropped."""
    x = T0 + np.arange(0.0, 100.0) * 1000.0
    o = np.ones(100)
    f = Fake(x, o, 1.22 * o, 100 * o, 100 * o, o.astype(bool), x, 1.1 * o, 100 * o)
    assert np.array_equal(Market(f, None).qt, x)


@pytest.mark.parametrize("ex", [Exits(trail_bp=2500.0, max_hold_s=100.0), Exits(trail_bp=2500.0, max_hold_s=600.0), Exits(trail_bp=400.0, max_hold_s=600.0)])
@pytest.mark.parametrize("quotes", [BBBY, STAYS])
def test_the_run_cut_at_any_clock_agrees_with_the_full_run(ex, quotes):
    full, = play(quotes, ex)
    for c in (60_000.0, 60_500.0, 200_000.0, 360_001.0, 360_001.5, 360_002.0, 360_600.0, 361_001.0, 361_501.0, 362_000.0, 500_000.0, 700_000.0):
        t, = play(quotes, ex, clock=T0 + c)
        if full["exit_t"] <= T0 + c:
            assert t["status"] == "closed" and all(t[k] == full[k] for k in ("exit_t", "exit_px", "exit_reason", "exit_trigger_t"))
        else:
            assert t["status"] == "open"


def test_the_engine_version_says_so():
    assert ENGINE_VERSION != "1"
