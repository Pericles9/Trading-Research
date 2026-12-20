"""Regimes on the chart: conditions on indicators evaluated on the chart's own feed and returned as episodes to shade. Checked against a brute-force evaluation on the same lattice,
for causality (a feed cut at the clock gives the same episodes as the full feed asked up to the clock), zoom (the range asked for does not change an episode), the confirm / hold
rules, the refusals, and over HTTP on the test dataset."""
import asyncio

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _chart_regime as CR
from Terminal.replay_terminal.indicators import _composite as CP
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H
from Terminal.replay_terminal.plotting import expr as X
from Terminal.replay_terminal.plotting import regime as RG

TK, DATE = "ABOS", "2023-05-05"


@pytest.fixture(scope="module")
def src():
    return ST.synthetic()


def _spec(*conds, **kw):
    return RG.normalize(RG.regime(*conds, **kw))


def _brute(feed, spec, step_s, lo, hi):
    """The same thing with the pieces done by hand: components on the lattice, the conditions, the bands, then the runs."""
    times = np.unique(np.concatenate([np.arange(lo, hi, 4 * H), [hi]]))
    lat = feed.lattice(step_s * 1000.0, for_grid=times)
    k = int(np.searchsorted(lat.u, np.max(feed.u(times)), "right"))
    g, slot = lat.grid[:k], lat.slot[:k]
    tt = np.asarray(feed.trades.t)
    grid = X.Grid(step_s, slot, {"halt": ~lat.active[:k]}, np.searchsorted(tt, lat.u[:k], "right") - np.searchsorted(tt, slot, "left"))
    tpm = I.get("trades_per_min").evaluate(feed, g, I.get("trades_per_min").resolve({}))["value"]
    return g, slot, grid, tpm


def _q(feed, q, lo=0.0, hi=9 * H, step_s=10.0):
    """A threshold on trades_per_min that the synthetic tape really crosses: its q-th percentile over the lattice."""
    return float(np.nanpercentile(_brute(feed, None, step_s, lo, hi)[3], q))


def test_a_value_band_regime_matches_a_brute_force_evaluation_on_the_lattice(src):
    feed = src.feed(None, 0.0)
    lo, hi = 0.0, 9 * H
    cut = _q(feed, 60)
    spec = _spec(RG.between("trades_per_min", cut, None))
    r = CR.run(feed, spec, 10.0, lo, hi)
    g, slot, grid, tpm = _brute(feed, spec, 10.0, lo, hi)
    mask = np.isfinite(tpm) & (tpm >= cut)
    want = [[a, min(b, hi)] for a, b in RG.episodes(mask, g, 10_000.0) if a < hi]
    assert r["episodes"] == want
    assert r["n_on"] == int(mask.sum()) and r["n_window"] == g.size and 0 < r["n_on"] < r["n_window"]
    assert r["coverage"] == pytest.approx(mask.mean()) and r["n_blank"] == int((~np.isfinite(tpm)).sum())
    assert want and all(a < b for a, b in r["episodes"]) and "trades_per_min" in r["text"]


def test_a_rolling_z_regime_in_seconds_and_in_ticks_matches_brute_force(src):
    feed = src.feed(None, 0.0)
    lo, hi = 0.0, 10 * H
    g, slot, grid, tpm = _brute(feed, None, 10.0, lo, hi)
    for window, expr_win in ((900.0, "900"), (200.0, "200t")):
        spec = _spec(RG.zscore("trades_per_min", lo=0.5, **({"window_s": 900.0} if expr_win == "900" else {"window_ticks": 200})))
        r = CR.run(feed, spec, 10.0, lo, hi)
        z = X.apply("rz", [tpm, np.full(tpm.size, window)], grid, ticks=expr_win.endswith("t"))
        mask = np.isfinite(z) & (z >= 0.5)
        assert r["episodes"] == [[a, min(b, hi)] for a, b in RG.episodes(mask, g, 10_000.0) if a < hi], expr_win
        assert r["n_on"] == int(mask.sum()) and r["n_on"] > 0, expr_win
        assert ("prints" in r["text"]) == expr_win.endswith("t")


def test_confirm_and_hold_apply_and_combine_all_any(src):
    feed = src.feed(None, 0.0)
    base = RG.between("trades_per_min", _q(feed, 60), None)
    plain = CR.run(feed, _spec(base), 10.0, 0.0, 9 * H)
    held = CR.run(feed, _spec(base, hold_s=120), 10.0, 0.0, 9 * H)
    confirmed = CR.run(feed, _spec(base, confirm_s=60), 10.0, 0.0, 9 * H)
    assert held["n_on"] >= plain["n_on"] >= confirmed["n_on"] and held["n_on"] > confirmed["n_on"]
    other = RG.between("trades_per_min", None, _q(feed, 80))
    both = CR.run(feed, _spec(base, other), 10.0, 0.0, 9 * H)
    either = CR.run(feed, _spec(base, other, combine="any"), 10.0, 0.0, 9 * H)
    assert both["n_on"] < plain["n_on"] < either["n_on"]


def test_it_never_reads_past_the_clock_and_never_claims_a_moment_after_it(src):
    spec = _spec(RG.zscore("trades_per_min", lo=0.0, window_s=900.0), RG.between("trades_per_min", 0.0, None), hold_s=30)
    for clock, lag in ((5.5 * H + 61_000.0, 0.0), (7.0 * H, 2_500.0)):
        cut = CR.run(src.feed(clock - lag, lag), spec, 10.0, 0.0, clock)
        full = CR.run(src.feed(None, lag), spec, 10.0, 0.0, clock)
        assert cut["episodes"] == full["episodes"] and cut["n_on"] == full["n_on"], (clock, lag)
        assert cut["episodes"] and max(b for _, b in cut["episodes"]) <= clock
    # a later clock only adds to what was already known: every earlier episode keeps its start, and its end can only have grown
    early = CR.run(src.feed(None, 0.0), spec, 10.0, 0.0, 7 * H)["episodes"]
    late = CR.run(src.feed(None, 0.0), spec, 10.0, 0.0, 9 * H)["episodes"]
    starts = {a for a, _ in late}
    assert all(a in starts for a, b in early if b < 7 * H)


def test_the_range_asked_for_does_not_change_an_episode(src):
    feed = src.feed(None, 0.0)
    spec = _spec(RG.between("trades_per_min", _q(feed, 60), None))
    a = CR.run(feed, spec, 10.0, 0.0, 9 * H)["episodes"]
    b = CR.run(feed, spec, 10.0, 3 * H, 9 * H)["episodes"]                   # a view that starts later still sees the same episodes (the lattice starts at each session's 04:00)
    assert a == b
    lag = CR.run(src.feed(None, 3_000.0), spec, 10.0, 0.0, 9 * H)
    assert lag["n_on"] > 0                                                      # the chart's lag applies: it is run as of g - lag


def test_several_sessions_each_get_a_lattice(src):
    spec = _spec(RG.between("trades_per_min", _q(src.feed(None, 0.0), 60), None))
    r = CR.run(src.feed(None, 0.0), spec, 30.0, -2 * DAY_MS, 9 * H)
    days = {int(np.floor(a / DAY_MS)) for a, _ in r["episodes"]}
    assert {-2, -1, 0} <= days
    assert r["n_window"] > 3 * 100 and r["n_on"] > 0


def test_a_regime_that_cannot_run_is_refused_with_the_reason(src):
    feed = src.feed(None, 0.0)
    with pytest.raises(CP.CompositeError, match="future"):
        CR.run(feed, _spec(RG.between("z(trades_per_min)", 0.0, None)), 10.0, 0.0, 9 * H)
    with pytest.raises(CP.CompositeError, match="unknown indicator"):
        CR.run(feed, _spec(RG.between("no_such_indicator", 0.0, None)), 10.0, 0.0, 9 * H)
    empty = CR.run(ST.synthetic(rows=False).feed(None, 0.0), _spec(RG.between("trades_per_min", 1.0, None)), 10.0, 0.0, 9 * H)
    assert empty["episodes"] == [] and empty["n_on"] == 0


def test_a_regime_may_use_a_composite_and_a_state_indicator(src):
    c = CP.build({"name": "tpm x2", "expr": "trades_per_min * 2", "id": "tpm2"})
    I._registry["tpm2"] = c
    try:
        cut = _q(src.feed(None, 0.0), 60)
        r = CR.run(src.feed(None, 0.0), _spec(RG.between("tpm2", 2 * cut, None)), 10.0, 0.0, 9 * H)
        base = CR.run(src.feed(None, 0.0), _spec(RG.between("trades_per_min", cut, None)), 10.0, 0.0, 9 * H)
        assert r["episodes"] == base["episodes"] and r["n_on"] > 0
    finally:
        I._registry.pop("tpm2", None)
    st = CR.run(src.feed(None, 0.0), _spec(RG.states("intensity_regime", 2, 1)), 10.0, 0.0, 9 * H)
    assert st["n_window"] > 0 and st["n_on"] + st["n_blank"] <= st["n_window"] + st["n_blank"]


# ---------------------------------------------------------------------------------------------------------- over HTTP
def _with_client(body):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await body(cl)
    return asyncio.run(go())


def test_the_chart_regime_endpoint_returns_episodes_cuts_them_at_the_clock_and_refuses_what_it_cannot_run(store):
    spec = RG.regime(RG.zscore("trades_per_min", lo=0.0, window_s=600.0))

    async def body(cl):
        base = {"ticker": TK, "date": DATE, "spec": spec, "t0": 0, "t1": DAY_MS, "step_s": 20}
        r = await cl.post("/api/regime_chart", json=base)
        j = await r.json()
        assert r.status == 200 and j["episodes"] and j["n_on"] > 0 and j["n_window"] > j["n_on"] and "z-score of trades_per_min" in j["text"]
        assert all(0 <= a < b <= DAY_MS for a, b in j["episodes"]) and j["step_s"] == 20
        clock = float(np.median([b for _, b in j["episodes"]]))
        rc = await (await cl.post("/api/regime_chart", json={**base, "clock": clock})).json()
        assert rc["episodes"] and max(b for _, b in rc["episodes"]) <= clock and rc["hi_ms"] == clock
        assert rc["n_window"] < j["n_window"]
        # the part of the day before the clock is the same episodes, whichever way it was asked (no look-ahead through the endpoint)
        assert [e for e in j["episodes"] if e[1] < clock - 20_000] == [e for e in rc["episodes"] if e[1] < clock - 20_000]
        lagged = await (await cl.post("/api/regime_chart", json={**base, "lag": 5000})).json()
        assert lagged["n_window"] == j["n_window"]
        for bad, status in (({"spec": RG.regime(RG.between("z(trades_per_min)", 0.0, None))}, 422), ({"spec": RG.regime(RG.between("nope", 0.0, None))}, 422),
                            ({"spec": {"conditions": []}}, 422), ({"ticker": ""}, 400)):
            r = await cl.post("/api/regime_chart", json={**base, **bad})
            assert r.status == status and (await r.json())["error"], bad
    _with_client(body)
