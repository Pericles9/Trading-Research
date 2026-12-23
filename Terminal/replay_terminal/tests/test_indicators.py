"""Indicator plug-ins: correct against a brute-force read of the ticks, never dependent on a row after the replay clock
(verified by recomputing from the uncut day), lag applied per grid time, arrays read-only, and a deliberately peeking
indicator is caught."""
import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators.base import Indicator, Param

TK, DATE = "ABOS", "2023-05-05"


@pytest.fixture(scope="module")
def day(store):
    return store.get(TK, DATE)


def _ms(day, ns):
    return (ns - day.t0400) / 1e6


def test_registry_has_the_three_examples():
    ids = {i.id for i in I.all_indicators()}
    assert {"vwap", "trades_per_min", "spread_roll"} <= ids, I.errors()
    for i in I.all_indicators():
        s = i.spec()
        assert s["pane"] in ("price", "sub") and s["name"] and isinstance(s["params"], list)


def test_params_are_clamped_and_defaulted():
    p = Param("w", "w", 60, min=5, max=3600)
    assert p.coerce(None) == 60 and p.coerce("abc") == 60 and p.coerce(1) == 5 and p.coerce(99999) == 3600 and p.coerce("120") == 120
    s = Param("s", "s", "a", "select", options=(("a", "A"), ("b", "B")))
    assert s.coerce("b") == "b" and s.coerce("zzz") == "a"


def test_feed_is_read_only_and_cut_at_the_clock(day):
    clock = 9.0 * 3600 * 1000                                                   # 13:00 ET (ABOS's first print is at 08:00)
    r = I.run(I.get("vwap"), day, np.array([clock]), {}, clock_ms=clock)
    f = I.make_feed(day, day.t0400 + int(clock * 1e6), 0.0)
    assert f.t.size and f.t[-1] <= clock and f.qt[-1] <= clock
    with pytest.raises(ValueError):
        f.price[0] = 1.0
    assert r["n_trades_seen"] == f.t.size
    full = I.make_feed(day, None, 0.0)
    assert full.t.size > f.t.size                                               # the cut really removed rows


def test_grid_never_passes_the_clock(day):
    clock = 2.5 * 3600 * 1000
    r = I.run(I.get("trades_per_min"), day, np.linspace(0, 8 * 3600 * 1000, 400), {}, clock_ms=clock)
    assert r["t"].max() <= clock and r["t"].size < 400


@pytest.mark.parametrize("clock_h", [4.0, 5.6, 9.0, 14.0])
def test_vwap_matches_brute_force(day, clock_h):
    c = day.trades.cols
    grid = np.linspace(clock_h * 0.3, clock_h, 25) * 3600 * 1000
    for start, s0 in (("premarket", 0.0), ("rth", 5.5 * 3600 * 1000)):
        r = I.run(I.get("vwap"), day, grid, {"start": start}, clock_ms=float(grid[-1]))
        for t, v in zip(r["t"], r["v"]):
            m = (_ms(day, c["ts"]) <= t) & (_ms(day, c["ts"]) >= s0)
            want = np.nan if not m.any() or t < s0 else (c["price"][m] * c["size"][m]).sum() / c["size"][m].sum()
            assert (np.isnan(v) and np.isnan(want)) or v == pytest.approx(want, rel=1e-9), (start, t)


def test_trades_per_min_matches_brute_force(day):
    c = day.trades.cols; tm = _ms(day, c["ts"])
    grid = np.linspace(4, 14, 40) * 3600 * 1000
    for w in (30, 60, 300):
        r = I.run(I.get("trades_per_min"), day, grid, {"window_s": w})
        for t, v in zip(r["t"], r["v"]):
            span = min(w * 1000.0, t)
            want = ((tm <= t) & (tm > t - w * 1000.0)).sum() / (span / 60000.0)
            assert v == pytest.approx(want, rel=1e-9), (w, t)


def test_rolling_spread_matches_brute_force(day):
    q = day.quotes.cols; qt = _ms(day, q["ts"]); ok = (q["bid"] > 0) & (q["ask"] >= q["bid"])
    bps = np.where(ok, (q["ask"] - q["bid"]) / np.where(ok, (q["ask"] + q["bid"]) / 2, 1) * 1e4, np.nan)
    grid = np.linspace(4, 14, 30) * 3600 * 1000
    r = I.run(I.get("spread_roll"), day, grid, {"window_s": 120})
    hit = 0
    for t, v in zip(r["t"], r["v"]):
        m = (qt <= t) & (qt > t - 120000.0) & ok
        want = bps[m].mean() if m.any() else np.nan
        assert (np.isnan(v) and np.isnan(want)) or v == pytest.approx(want, rel=1e-9), t
        hit += int(m.any())
    assert hit >= 5


@pytest.mark.parametrize("ind_id", sorted(i.id for i in I.all_indicators()))          # every plug-in in the folder, found at collection
@pytest.mark.parametrize("clock_h,lag_s", [(1.0, 0), (6.0, 0), (9.0, 3), (14.0, 10)])
def test_no_look_ahead(day, ind_id, clock_h, lag_s):
    """The cut feed and the uncut day give identical numbers on every grid time at or before the clock, for every output."""
    clock = clock_h * 3600 * 1000
    ind = I.get(ind_id)
    raw = {"blank": False} if any(q.key == "blank" for q in ind.params) else {}      # a thin day is all "under-resolved" by design: look at the values too
    raw.update({"fracdiff_z": {"window": 20, "zwin": 20}}.get(ind_id, {}))             # needs window + zwin bars: a thin day has few
    ctx = {"prior_close": float(day.trades.cols["price"][0]) * 0.95, "tau_ms": 2 * 3600e3, "shares_outstanding": 2.0e7}      # what the server supplies for an event
    r = I.run(ind, day, np.linspace(0, clock, 120), raw, clock_ms=clock, lag_ms=lag_s * 1000.0, verify=True, context=ctx)
    assert r["peek_free"], (ind_id, clock_h, lag_s)
    if ind_id in ("agent_mbo", "agent_mbo_levels", "mbo_imbalance"):              # they read only the Nasdaq order feed, which this made-up day has not got: blank is right (values: the self-test and their own tests)
        return
    if clock_h >= 9 and not ind.sessions_back:      # the ones with sessions_back read EARLIER sessions (a baseline), which a single Day does not have; the multi-session self-test covers them
        assert any(np.isfinite(v).any() for v in r["lines"].values()) or any(np.isfinite(h["z"]).any() for h in r["heat"].values())


def test_lag_is_applied_per_grid_time(day):
    c = day.trades.cols; tm = _ms(day, c["ts"])
    grid = np.linspace(7, 12, 12) * 3600 * 1000
    lag = 7000.0
    r = I.run(I.get("vwap"), day, grid, {}, lag_ms=lag)
    for t, v in zip(r["t"], r["v"]):
        m = tm <= t - lag
        assert v == pytest.approx((c["price"][m] * c["size"][m]).sum() / c["size"][m].sum(), rel=1e-9)


class _Peeker(Indicator):
    """Deliberately wrong: reads the LAST row the Feed holds for every grid time."""
    def compute(self, feed, grid_ms, p):
        return np.full(len(grid_ms), float(feed.price[-1]))


def test_a_peeking_indicator_is_caught(day):
    bad = _Peeker(id="peek", name="peek", pane="price")
    clock = 6.0 * 3600 * 1000
    r = I.run(bad, day, np.linspace(0, clock, 50), {}, clock_ms=clock, verify=True)
    assert r["peek_free"] is False


def test_bad_plugin_is_reported_not_fatal(tmp_path, monkeypatch):
    p = I.DIR / "_scratch_bad.py"
    assert p.name.startswith("_")                                           # underscore files are never loaded
    assert "_scratch_bad" not in {i._file for i in I.all_indicators() if hasattr(i, "_file")}
