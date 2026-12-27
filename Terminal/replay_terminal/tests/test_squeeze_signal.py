"""The live buy rule gives the figures the backtest's own indicators give, minute by minute, with and without halts; nothing after the closed minute can matter; late news is handled."""
import numpy as np
import pytest

from Terminal.replay_terminal.indicators import _feed as F
from Terminal.replay_terminal.indicators import rested_breakout as RB
from Terminal.replay_terminal.indicators import spread_tw as SP
from Terminal.replay_terminal.live import squeeze_score as Q
from Terminal.replay_terminal.live import squeeze_signal as G

MIN = 60_000.0
PC = 1.5
HALTS = [(341.2 * MIN, 346.25 * MIN), (400.0 * MIN, 405.01 * MIN), (430.5 * MIN, 445.6 * MIN)]


def _tape(seed, n=30_000):
    r = np.random.default_rng(seed)
    t = np.sort(np.round(r.uniform(0, 670 * MIN, n), 3))
    p = np.round(2.0 * np.exp(np.cumsum(r.normal(4e-5, 2e-3, n))), 2)
    tq = np.sort(np.round(r.uniform(0, 670 * MIN, n // 3), 3))
    mid = p[np.clip(np.searchsorted(t, tq) - 1, 0, None)]
    w = r.choice([0.0, 0.01, 0.02, 0.05, -0.01], len(tq))                       # -0.01: crossed, not a valid quote
    b = np.where(r.random(len(tq)) < 0.02, 0.0, np.round(mid - 0.01, 2))        # 0: one-sided
    return (t, p, r.integers(1, 900, n).astype(float)), (tq, b, np.round(mid - 0.01 + w, 2))


def _source(tr, qu, halts):
    one = np.ones(len(qu[0]))
    return F.Source(dict(t=tr[0], price=tr[1], size=tr[2]), dict(t=qu[0], bid=qu[1], ask=qu[2], bsz=one, asz=one), [0.0], ["d"], [(s, e, s) for s, e in halts])


def _run(tr, qu, halts, upto=661, late=False, listed=("A",), held=()):
    s = G.Signals({"A": PC})
    s.trades("A", *tr), s.quotes("A", *qu)
    seen, buys, rows = {}, [], []
    for m in range(upto):
        now = (m + 1) * MIN + G.DELAY_MS
        for k, (a, b) in enumerate(halts):
            if k not in seen and (b if late else a) <= now:
                s.halt("A", a)
                seen[k] = 0
            if seen.get(k) == 0 and b <= now:
                s.resume("A", b)
                seen[k] = 1
        buys += s.close_minute(m, listed, held)
        rows.append({**s.checks.get("A", {}), "sp": s.books["A"].spread((m + 1) * MIN)})
    return s, buys, rows


@pytest.mark.parametrize("seed,halts", [(1, []), (2, HALTS), (3, HALTS), (4, HALTS[:1])])
def test_every_figure_equals_the_backtests(seed, halts):
    tr, qu = _tape(seed)
    src = _source(tr, qu, halts)
    fd = src.feed(None, 500.0, None, {"prior_close": PC})
    grid = np.arange(1, 662) * MIN + 500.0
    a = RB.compute.compute(fd, grid, {})
    sp = SP.compute.compute(fd, grid, dict(window_s=60, unit="bp", min_cover=0.5))
    hal = fd.halted(grid)
    _, buys, rows = _run(tr, qu, halts)
    n = 0
    for m, r in enumerate(rows):
        assert (r["failed"] == "halted") or not hal[m], m
        if r["failed"] == "halted":
            continue
        for mine, theirs in (("close", "close"), ("rest", "rest"), ("gain", "gain")):
            assert r[mine] == pytest.approx(a[theirs][m], rel=1e-9, nan_ok=True), (m, mine)
        if np.isfinite(r["close"]):
            assert r["dollars"] == pytest.approx(a["dollars"][m], rel=1e-9) and r["rth_gain"] == pytest.approx(a["rth_high"][m], rel=1e-9, nan_ok=True)
        assert r["sp"] == pytest.approx(sp[m], rel=1e-6, abs=1e-6, nan_ok=True), m
        n += 1
    assert n > 600
    u = np.arange(1, 662) * MIN
    with np.errstate(invalid="ignore"):
        want = (sp < 50) & (u >= 335 * MIN) & (u <= 661 * MIN) & ~hal & (a["rest"] >= 20) & (a["gain"] >= 0.5) & (a["rth_high"] >= 0.3) & (a["dollars"] >= 2e6) & (a["close"] >= 1.0)
    assert [b.minute for b in buys] == np.flatnonzero(want).tolist()


def _breakout(spread=0.005, at=400, size=5_000.0):
    """Flat at 3.00 from 04:00, a close at 3.10 in minute `at`."""
    t = np.arange(0, at + 5) * MIN + 1_000.0
    p = np.where(np.arange(at + 5) >= at, 3.10, 3.00)
    return (t, p, np.full(len(t), size)), (t, p - spread / 2, p + spread / 2)


def _one(tr, qu, upto=402, **k):
    s, buys, _ = _run(tr, qu, k.pop("halts", []), upto, **k)
    return s, [b.minute for b in buys]


def test_a_rested_breakout_buys_once_at_its_own_close():
    s, b = _one(*_breakout())
    assert b == [400] and s.checks["A"]["failed"].startswith("no new high")


def test_each_condition_can_stop_it():
    ok = _breakout()
    assert _one(*_breakout(spread=0.03))[1] == []                                    # 97 bp
    assert _one(*_breakout(size=100.0))[1] == []                                     # too few dollars
    assert _one(*ok, listed=())[1] == []
    s, b = _one(*ok, held={"A"}, upto=401)
    assert b == [] and s.checks["A"]["failed"] == "held"
    s, b = _one(*ok, halts=[(400.5 * MIN, 410 * MIN)], upto=401)
    assert b == [] and s.checks["A"]["failed"] == "halted"
    s, b = _one(*ok, halts=[(401 * MIN + 200.0, 410 * MIN)], upto=401)               # begins between the minute's end and the decision
    assert b == [] and s.checks["A"]["failed"] == "halted"
    assert _one(*_breakout(at=300), upto=302)[1] == [] and _one(*_breakout(at=661), upto=663)[1] == []      # before 09:35, after 15:01


def test_an_unknown_prior_close_never_buys():
    for pc in (float("nan"), 0.0, None):
        s = G.Signals({"A": pc})
        tr, qu = _breakout()
        s.trades("A", *tr), s.quotes("A", *qu)
        assert not [b for m in range(402) for b in s.close_minute(m, ["A"])]
        assert "gain" in s.checks["A"]["failed"] or "no new high" in s.checks["A"]["failed"]


def test_rows_after_the_closed_minute_change_nothing():
    tr, qu = _tape(5)
    k, q = tr[0] < 420 * MIN, qu[0] < 420 * MIN
    a = _run(tr, qu, HALTS[:1], 420)[2]
    b = _run(tuple(c[k] for c in tr), tuple(c[q] for c in qu), HALTS[:1], 420)[2]
    assert str(a) == str(b)


def test_a_halt_announced_only_at_its_end_ends_in_the_same_state():
    tr, qu = _tape(6)
    a, b = _run(tr, qu, HALTS, 500)[2], _run(tr, qu, HALTS, 500, late=True)[2]
    assert str(a[460:]) == str(b[460:])


def test_a_late_row_is_counted_not_used():
    s = G.Signals({"A": PC})
    s.close_minute(0, [])
    s.trades("A", 30_000.0, 9.0, 100)
    s.close_minute(1, ["A"])
    assert s.late_rows == 1 and s.books["A"].high == -1.0
    with pytest.raises(ValueError):
        s.close_minute(5, [])


def test_a_stock_that_turns_up_late_catches_up():
    tr, qu = _breakout()
    s = G.Signals({"B": PC})
    for m in range(400):
        s.close_minute(m, [])
    s.add("A", PC)
    s.trades("A", *tr), s.quotes("A", *qu)
    s.catch_up("A")
    assert [b.ticker for b in s.close_minute(400, ["A", "B"])] == ["A"]


def test_score_and_signal_run_on_one_stream():
    m = Q.Model()
    m.cut = 0.0                                                                      # everything scored joins
    d = G.Live({"A": Q.SlowInputs(PC, 5e6, 6e5, 3e3, 1e6, 1, 0, False, 4, 0.0)}, m)
    tr, qu = _breakout()
    d.trades("A", *tr), d.quotes("A", *qu, np.full(len(qu[0]), 1.0), np.full(len(qu[0]), 1.0))
    joined, buys = [], []
    for k in range(402):
        j, b = d.close_minute(k)
        joined += j
        buys += b
    assert joined[0].minute == 334 and [b.minute for b in buys] == [400]
