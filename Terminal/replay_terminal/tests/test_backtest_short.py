"""The short side (Plan(side="short")): checked against a reflected tape and against hand-built quote paths.

Reflection: shorting a tape is the same per-share P&L as buying the tape reflected about a level M (p -> 2M - p: the bid becomes the ask and vice versa, the spread is kept). With exits that are times or
signals (no bp thresholds, which are relative to a different entry price on the reflected tape), every trade must match: times, and cents per share."""
import numpy as np

from Terminal.replay_terminal.backtest.engine import Market, Settings, simulate
from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size, StrategyError, Limit
from Terminal.replay_terminal.indicators._feed import H, RTH_OPEN

from test_backtest_engine import Fake, tape

SEC = 1000.0


def reflect(arrs, M):
    qt, bid, ask, bsz, asz, valid, tt, tp, ts = arrs
    return (qt, 2 * M - ask, 2 * M - bid, asz, bsz, valid, tt, 2 * M - tp, ts)


def test_short_equals_long_on_the_reflected_tape():
    for seed in range(6):
        arrs, H3 = tape(seed, halts=[(RTH_OPEN + 1.2 * H, RTH_OPEN + 1.2 * H + 300 * SEC, RTH_OPEN + 1.2 * H + 1000.0)] if seed % 2 else ())
        M = 20.0
        g = np.arange(RTH_OPEN, RTH_OPEN + 3 * H, 5 * SEC)
        rng = np.random.default_rng(seed)
        enter, ex_sig = rng.random(g.size) < 0.03, rng.random(g.size) < 0.01
        exits = Exits(max_hold_s=float(rng.choice([30, 120, 600])), flat_at="12:00")
        st = Settings.from_dict({"step_s": 5.0})
        sh, _ = simulate(Plan(enter=enter, exit=ex_sig, exits=exits, size=Size(shares=100), side="short"), g, Market(Fake(*arrs), H3), st)
        lo, _ = simulate(Plan(enter=enter, exit=ex_sig, exits=exits, size=Size(shares=100)), g, Market(Fake(*reflect(arrs, M)), H3), st)
        assert len(sh) == len(lo) and len(sh) > 5
        for a, b in zip(sh, lo):
            assert a["side"] == "short"
            for k in ("entry_t", "exit_t", "exit_reason"):
                assert a[k] == b[k]
            assert np.isclose(a["entry_px"], 2 * M - b["entry_px"]) and np.isclose(a["exit_px"], 2 * M - b["exit_px"])
            assert np.isclose(a["net_cents"], b["net_cents"]) and np.isclose(a["pnl_usd"], b["pnl_usd"])
            assert np.isclose(a["gross_cents"], b["gross_cents"])


def _mk(path_bid, path_ask, t0=RTH_OPEN + 60 * SEC):
    n = len(path_bid)
    qt = t0 + np.arange(n) * SEC
    z = np.full(n, 100.0)
    return Market(Fake(qt, np.asarray(path_bid, float), np.asarray(path_ask, float), z, z, np.ones(n, bool), qt.copy(), (np.asarray(path_bid) + np.asarray(path_ask)) / 2, z), [])


def _one(mk, exits, st=None):
    g = np.arange(RTH_OPEN + 60 * SEC, RTH_OPEN + 200 * SEC, SEC)
    enter = np.zeros(g.size, bool)
    enter[0] = True
    tr, _ = simulate(Plan(enter=enter, exits=exits, size=Size(shares=100), side="short"), g, mk, st or Settings.from_dict({"order_latency_ms": 0.0}))
    return tr[0]


def test_short_stop_target_trail_fire_on_the_ask():
    bid = [9.99] * 3 + [10.20, 10.40, 10.60] + [10.60] * 50
    ask = [10.00] * 3 + [10.21, 10.41, 10.61] + [10.61] * 50
    t = _one(_mk(bid, ask), Exits(stop_bp=300))                       # entry at the bid 9.99; the ask 10.41 is 4.2% above: stop at the first ask >= 10.29
    assert t["exit_reason"] == "stop" and t["entry_px"] == 9.99 and t["exit_px"] == 10.41 and t["net_bp"] < 0
    bid = [9.99] * 3 + [9.50, 9.00, 9.20, 9.40] + [9.40] * 50
    ask = [10.00] * 3 + [9.51, 9.01, 9.21, 9.41] + [9.41] * 50
    t = _one(_mk(bid, ask), Exits(target_bp=500))                     # the ask must fall to 9.99 * 0.95 = 9.4905: 9.01
    assert t["exit_reason"] == "target" and t["exit_px"] == 9.01 and np.isclose(t["net_cents"], 98.0)
    t = _one(_mk(bid, ask), Exits(trail_bp=200))                      # trough 9.01, trail fires at an ask >= 9.1902: 9.21
    assert t["exit_reason"] == "trail" and t["exit_px"] == 9.21 and t["mfe_bp"] > 0 and t["net_bp"] > 0


def test_short_costs_locate_and_borrow():
    bid = [9.99] * 60
    ask = [10.00] * 60
    t0 = _one(_mk(bid, ask), Exits(max_hold_s=10))
    t1 = _one(_mk(bid, ask), Exits(max_hold_s=10), Settings.from_dict({"order_latency_ms": 0.0, "locate_cents": 2.0, "borrow_apr": 3.0}))
    assert np.isclose(t0["net_cents"], -1.0) and np.isclose(t1["net_cents"], -3.0)     # intraday: locate only, no borrow


def test_short_refuses_resting_orders():
    import pytest
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(3, bool), side="short", limit=Limit()).validate(3)
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(3, bool), side="short", exits=Exits(take_bp=50)).validate(3)
    with pytest.raises(StrategyError):
        Plan(enter=np.zeros(3, bool), side="sideways").validate(3)
