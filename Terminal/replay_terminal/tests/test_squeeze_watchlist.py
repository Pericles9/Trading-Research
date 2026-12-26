"""The squeeze watchlist strategy: its breakout indicator against a plain loop on real days, replay equivalence on days where it really trades (the synthetic self-test sessions are never on the
watchlist, so it makes no trade there), the frozen list file, and the `include_dropped` option of event sets."""
import numpy as np
import pandas as pd
import pytest

from Terminal.replay_terminal import backtest as B
from Terminal.replay_terminal import indicators as IND
from Terminal.replay_terminal.backtest import events as EV
from Terminal.replay_terminal.backtest.engine import Settings
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.backtest.selftest import equivalence

DAY = 86_400_000.0
MIN = 60_000.0


@pytest.fixture(scope="module")
def app():
    from Terminal.replay_terminal.plotting.load import Loader       # self-tests stay on: a registry loaded without them would leak into the other test files
    return Loader(True).app


def _day(app, tk, d):
    return app.indicator_source(app.multi.layout(tk, d), 0.0, DAY, 1, ()), app.event_context(tk, d)


@pytest.mark.parametrize("tk,d", [("CXAI", "2023-04-13"), ("CADL", "2024-04-04")])
def test_rested_breakout_matches_a_plain_loop(app, tk, d):
    src, cx = _day(app, tk, d)
    f = src.feed(None, 500.0, None, cx)
    t, p, v = f.trades.t, f.trades.col("price"), f.trades.col("size")
    k = (t >= 0) & (t < 16 * 60 * MIN)
    g = pd.DataFrame({"m": (t[k] // MIN).astype(int), "p": p[k], "v": v[k].astype(float)}).groupby("m")
    hi, lo, cl, vo = g.p.max(), g.p.min(), g.p.last(), g.v.sum()
    want, hh, last, rh, cum = {}, None, 0, np.nan, 0.0
    for m in hi.index:
        r = float(m - last) if hh is not None and hi[m] > hh and cl[m] > hh else np.nan
        if hh is None or hi[m] > hh:
            hh, last = hi[m], m
        if 330 <= m < 720:
            rh = np.nanmax([rh, hi[m]])
        cum += (hi[m] + lo[m] + cl[m]) / 3 * vo[m]
        want[m] = (r, cl[m] / cx["prior_close"] - 1, rh / cx["prior_close"] - 1, cum, cl[m])
    grid = np.arange(1, 960) * MIN + 500.0
    got = IND.get("rested_breakout").evaluate(f, grid, {})
    exp = np.array([want.get(m, (np.nan,) * 5) for m in range(959)])
    assert np.isfinite(exp[:, 0]).sum() >= 5
    for j, name in enumerate(("rest", "gain", "rth_high", "dollars", "close")):
        np.testing.assert_allclose(got[name], exp[:, j], rtol=1e-9, err_msg=name)


@pytest.mark.parametrize("tk,d", [("CXAI", "2023-04-13"), ("CADL", "2024-04-04")])
def test_the_strategy_trades_and_a_cut_tape_gives_the_same_trades(app, tk, d):
    src, cx = _day(app, tk, d)
    s = B.get("squeeze_watchlist_breakout")
    st = Settings.from_dict(s.settings)
    full = run_event(src, s, {}, st, context=cx)
    assert full["trades"]
    e, x = full["trades"][0]["entry_t"], full["trades"][0]["exit_t"]
    join = IND.get("rested_breakout") and _join(tk, d)
    assert full["trades"][0]["t_dec"] >= (join + 1) * MIN
    for clock in (e - 1500.0, e + 1.0, (e + x) / 2, x + 1.0):
        assert equivalence(run_event(src, s, {}, st, context=cx, clock_ms=clock), full, clock) == []


def _join(tk, d):
    L = pd.read_csv(EV.DEV_PATH.parents[1] / "Terminal/replay_terminal/indicators/_squeeze_watchlist.csv", keep_default_na=False)
    return int(L[(L.ticker == tk) & (L.date == d)].join_minute.iloc[0])


def _bars(src, cx):
    t = src.feed(None, 500.0, None, cx).trades
    k = (t.t >= 0) & (t.t < 16 * 60 * MIN)
    g = pd.DataFrame({"m": (t.t[k] // MIN).astype(int), "p": t.col("price")[k]}).groupby("m").p
    return g.max(), g.last()


@pytest.mark.parametrize("tk,d", [("CXAI", "2023-04-13"), ("CADL", "2024-04-04")])
def test_a_failed_breakout_is_sold_and_bought_back_only_at_a_new_day_high(app, tk, d):
    src, cx = _day(app, tk, d)
    s = B.get("squeeze_watchlist_breakout")
    st = Settings.from_dict(s.settings)
    hi, cl = _bars(src, cx)
    base, sold, back = (run_event(src, s, q, st, context=cx) for q in ({}, {"fail_exit": True}, {"fail_exit": True, "rebuys": 3}))
    assert run_event(src, s, {"rebuys": 3}, st, context=cx)["trades"] == base["trades"]            # buy-backs need the sale
    assert base["trades"][0]["t_dec"] == sold["trades"][0]["t_dec"] == back["trades"][0]["t_dec"]
    assert back["trades"][0]["exit_reason"] == sold["trades"][0]["exit_reason"] == "signal" and len(back["trades"]) > 1
    assert back["trades"][1]["t_dec"] < min([t["t_dec"] for t in sold["trades"][1:]], default=np.inf)      # without buy-backs only a new rested breakout is bought
    for t in back["trades"]:
        m = int(t["t_dec"] // MIN) - 1                                                            # the closed minute the purchase was decided on
        level = hi[hi.index < m].max()
        assert cl[m] > level
        held = cl[(cl.index > m) & ((cl.index + 1) * MIN < t["exit_t"])]
        if t["exit_reason"] == "signal":
            assert held.iloc[-1] < level and (held.iloc[:-1] >= level).all()
        else:
            assert (held >= level).all()
    e, x = back["trades"][-1]["entry_t"], back["trades"][0]["exit_t"]
    for clock in (x - 1.0, x + 1.0, e - 1500.0, e + 1.0):
        assert equivalence(run_event(src, s, {"fail_exit": True, "rebuys": 3}, st, context=cx, clock_ms=clock), back, clock) == []


def test_a_signal_whose_minute_ends_inside_a_halt_is_not_traded(app):
    src, cx = _day(app, "BTCT", "2024-11-12")
    r = run_event(src, B.get("squeeze_watchlist_breakout"), {}, None, context=cx)
    assert r["trades"] == [] and r["diag"]["halt_blocked"] == 1


def test_a_changed_list_file_is_refused(tmp_path, monkeypatch):
    import sys
    mod = sys.modules[IND.get("squeeze_watchlist")._fn.__module__] if hasattr(IND.get("squeeze_watchlist"), "_fn") else None
    if mod is None:
        pytest.skip("the indicator does not expose its function")
    bad = tmp_path / "_squeeze_watchlist.csv"
    bad.write_bytes(mod.LIST_FILE.read_bytes() + b"ZZZZ,2024-01-02,400,0.5\n")
    monkeypatch.setattr(mod, "LIST_FILE", bad)
    monkeypatch.setattr(mod, "_LISTS", {})
    with pytest.raises(ValueError, match="not the frozen list"):
        mod.watchlist()


def test_include_dropped_adds_only_common_stock_days_and_changes_nothing_when_off(app):
    cat, spec = app.catalog, {"kind": "filter", "date_from": "2023-01-01", "date_to": "2024-12-31"}
    base, more = EV.resolve(spec, cat), EV.resolve({**spec, "include_dropped": True}, cat)
    key = lambda r: {(e["ticker"], e["date"]) for e in r["events"]}
    assert key(base) < key(more) and "n_dropped_added" not in base and not any("dropped" in e for e in base["events"])
    assert more["n_dropped_added"] == len(key(more) - key(base)) == sum(1 for e in more["events"] if e.get("dropped"))
    d = cat.df.set_index(["ticker", "date"])
    for k in key(more) - key(base):
        rows = d.loc[[k]]
        assert not rows.in_scope.any() and rows.instrument_class.isin(EV.COMMON).any()
    tk, day = sorted(key(more) - key(base))[0]
    with pytest.raises(EV.EventSetError):
        EV.resolve({"kind": "list", "events": [f"{tk}:{day}"]}, cat)
    assert EV.resolve({"kind": "list", "events": [f"{tk}:{day}"], "include_dropped": True}, cat)["n_dropped_added"] == 1
    with pytest.raises(EV.Sealed):
        EV.resolve({"kind": "list", "events": [f"{tk}:2025-03-03"], "include_dropped": True}, cat)
    assert max(e["date"] for e in EV.resolve({"kind": "filter", "include_dropped": True}, cat)["events"]) < "2025-01-01"


def test_the_wider_list_holds_every_stock_of_the_list_at_the_same_minute_or_sooner():
    from Terminal.replay_terminal.indicators.rested_breakout import watchlist
    a, b = watchlist(), watchlist(top=40)
    assert len(a) == 2281 and len(b) == 4362
    assert all(k in b and b[k] <= m for k, m in a.items())


def test_the_strategy_reads_the_wider_list_only_when_asked(app):
    from Terminal.replay_terminal.indicators.rested_breakout import watchlist
    a, b = watchlist(), watchlist(top=40)
    tk, d = "CXAI", "2023-04-13"
    src, cx = _day(app, tk, d)
    f = src.feed(None, 500.0, None, cx)
    grid = np.arange(300, 720) * MIN + 500.0
    ind = IND.get("squeeze_watchlist")
    for top, L in ((20, a), (40, b)):
        np.testing.assert_array_equal(ind.evaluate(f, grid, {"delay_min": 0, "source": "research", "top": top})["on"], (f.u(grid) >= (L[tk, d] + 1) * MIN).astype(float))
    s = B.get("squeeze_watchlist_breakout")
    st = Settings.from_dict(s.settings)
    base, same, wide = (run_event(src, s, p, st, context=cx)["trades"] for p in ({}, {"list_top": "20"}, {"list_top": "40"}))
    assert base == same
    assert wide and wide[0]["t_dec"] <= base[0]["t_dec"]


def test_a_day_only_on_the_wider_list_trades_only_with_the_wider_list(app):
    """Goes through the strategy's own expression: a value the indicator does not accept would silently give the default list."""
    from Terminal.replay_terminal.indicators.rested_breakout import watchlist
    k = ("LUCY", "2023-04-11")
    assert k in watchlist(top=40) and k not in watchlist()
    src, cx = _day(app, *k)
    s = B.get("squeeze_watchlist_breakout")
    st = Settings.from_dict(s.settings)
    assert run_event(src, s, {}, st, context=cx)["trades"] == []
    assert len(run_event(src, s, {"list_top": "40"}, st, context=cx)["trades"]) == 1
    with pytest.raises(ValueError):
        watchlist(top=30)


def test_the_live_list_and_the_wider_list_are_separate_choices_and_cannot_be_combined(app):
    """`list` (input dates) and `list_top` (cut) were added side by side. Each reads its own file, and the pair without a file is refused instead of answered with another list."""
    from Terminal.replay_terminal.indicators.rested_breakout import watchlist
    base, live, wide = watchlist(), watchlist("live"), watchlist(top=40)
    assert base == watchlist("research", 20) and base != live and live != wide and len(live) == 1218
    with pytest.raises(ValueError, match="no frozen watchlist"):
        watchlist("live", 40)
    with pytest.raises(ValueError, match="no frozen watchlist"):
        watchlist("other")
    tk, d = next(k for k in live if k in base and base[k] != live[k])
    src, cx = _day(app, tk, d)
    f = src.feed(None, 500.0, None, cx)
    grid = np.arange(0, 720) * MIN + 500.0
    ind = IND.get("squeeze_watchlist")
    for q, L in (({"source": "research", "top": 20}, base), ({"source": "live", "top": 20}, live), ({"source": "research", "top": 40}, wide)):
        np.testing.assert_array_equal(ind.evaluate(f, grid, {"delay_min": 0, **q})["on"], (f.u(grid) >= (L[tk, d] + 1) * MIN).astype(float))
    s = B.get("squeeze_watchlist_breakout")
    with pytest.raises(Exception, match="only for the top 20%"):
        run_event(src, s, {"list": "live", "list_top": "40"}, Settings.from_dict(s.settings), context=cx)


def test_a_list_swapped_in_under_its_key_is_the_one_read(monkeypatch):
    """research/squeeze_live/strategy_pub.py and research/squeeze_wide/published.py score another list by putting it in the cache; under any other key they would silently score the committed one."""
    from Terminal.replay_terminal.indicators import rested_breakout as mod
    own = {"research": {("AAA", "2024-01-02"): 1}, "live": {("BBB", "2024-01-02"): 2}, "research40": {("CCC", "2024-01-02"): 3}}
    monkeypatch.setattr(mod, "_LISTS", dict(own))
    assert (mod.watchlist(), mod.watchlist("live"), mod.watchlist(top=40)) == (own["research"], own["live"], own["research40"])
