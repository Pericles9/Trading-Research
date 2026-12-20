"""The indicator toolkit and loader:

* every Stream helper (count, sum, mean, std, max, min, first, last, rate, ema, decayed_sum) and Bars.at against a brute-force read of
  the rows, over several sessions, with windows, session anchors, masks, weights, lag, session_local on and off, cut and uncut;
* the load-time self-test passes every shipped plug-in and catches each kind of broken one (look-ahead, zoom, lag, view, empty day,
  non-determinism, bad output, bad definition);
* the loader: a plug-in folder with good, failing, duplicate and broken files; edits are picked up; a file that stops importing keeps
  serving its last version; a deleted file's indicators go;
* parameters, outputs and the HTTP endpoint across sessions (values before 04:00, 422 for a plug-in that raises)."""
import asyncio
import math
import sys

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H, MIN, RTH_OPEN, S, Source, slot_start
from Terminal.replay_terminal.indicators.base import Choice, Indicator, IndicatorError, Int, Number, Output, Param, Toggle, indicator


@pytest.fixture(scope="module")
def src():
    return ST.synthetic()


def _grid():
    return np.concatenate([np.linspace(-2 * DAY_MS + 1, DAY_MS - 1, 157), [0.0, RTH_OPEN, 5.5 * H + 1.0, -DAY_MS + RTH_OPEN]])


# ---------------------------------------------------------------- brute force
def _rows(T, u, window=None, since=None, local=True, loaded=None):
    """Mask of rows in range for one u, and whether the value is defined."""
    ss = math.floor(u / DAY_MS) * DAY_MS
    ok = loaded is None or ss in loaded
    m = T <= u
    if local:
        m &= T >= ss
    if window is not None:
        m &= T > u - window
    if since is not None:
        m &= T >= ss + since
        ok = ok and u >= ss + since
    return m, ok


def _bf(fn, T, X, grid, lag, **kw):
    out = []
    for g in grid:
        m, ok = _rows(T, g - lag, **kw)
        out.append(fn(m) if ok else np.nan)
    return np.array(out)


def _close(a, b, rtol=1e-9, atol=1e-9):
    a, b = np.asarray(a, float), np.asarray(b, float)
    assert np.array_equal(np.isnan(a), np.isnan(b)), (np.flatnonzero(np.isnan(a) != np.isnan(b))[:5], a, b)
    f = ~np.isnan(a)
    np.testing.assert_allclose(a[f], b[f], rtol=rtol, atol=atol)


CASES = [dict(window=None, since=None, local=True), dict(window=90 * S, since=None, local=True), dict(window=None, since=RTH_OPEN, local=True),
         dict(window=20 * MIN, since=None, local=False), dict(window=5 * S, since=None, local=True)]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("lag", [0.0, 2500.0])
@pytest.mark.parametrize("cut", [None, 5.6 * H])
def test_stream_helpers_match_brute_force(src, case, lag, cut):
    feed = src.feed(None if cut is None else cut - lag, lag)
    tr, qu = feed.trades, feed.quotes
    grid = _grid()
    if cut is not None:
        grid = grid[grid <= cut]
    T, P, Z = np.asarray(tr.t), np.asarray(tr.price, float), np.asarray(tr.size, float)
    kw = dict(window_ms=case["window"], since=case["since"], session_local=case["local"])
    bk = dict(window=case["window"], since=case["since"], local=case["local"], loaded=set(src.slots.tolist()))
    big = Z >= 500
    _close(tr.count(grid, **kw), _bf(lambda m: m.sum(), T, P, grid, lag, **bk))
    _close(tr.count(grid, where=big, **kw), _bf(lambda m: (m & big).sum(), T, P, grid, lag, **bk))
    _close(tr.sum("size", grid, **kw), _bf(lambda m: Z[m].sum(), T, P, grid, lag, **bk))
    _close(tr.mean("price", grid, **kw), _bf(lambda m: P[m].mean() if m.any() else np.nan, T, P, grid, lag, **bk))
    _close(tr.mean("price", grid, weights="size", **kw), _bf(lambda m: (P[m] * Z[m]).sum() / Z[m].sum() if m.any() else np.nan, T, P, grid, lag, **bk))
    # std comes from differences of running totals: accurate to ~1e-8 of the price level (prices here ~4-7 $), far below a tick
    _close(tr.std("price", grid, **kw), _bf(lambda m: P[m].std() if m.any() else np.nan, T, P, grid, lag, **bk), rtol=1e-6, atol=1e-7)
    _close(tr.std("price", grid, weights="size", **kw),
           _bf(lambda m: math.sqrt(np.average((P[m] - np.average(P[m], weights=Z[m])) ** 2, weights=Z[m])) if m.any() else np.nan, T, P, grid, lag, **bk), rtol=1e-6, atol=1e-7)
    _close(tr.max("price", grid, **kw), _bf(lambda m: P[m].max() if m.any() else np.nan, T, P, grid, lag, **bk))
    _close(tr.min("price", grid, **kw), _bf(lambda m: P[m].min() if m.any() else np.nan, T, P, grid, lag, **bk))
    _close(tr.first("price", grid, **kw), _bf(lambda m: P[m][0] if m.any() else np.nan, T, P, grid, lag, **bk))
    _close(tr.last("price", grid, **kw), _bf(lambda m: P[m][-1] if m.any() else np.nan, T, P, grid, lag, **bk))
    _close(tr.max("price", grid, where=big, **kw), _bf(lambda m: P[m & big].max() if (m & big).any() else np.nan, T, P, grid, lag, **bk))
    # quotes: NaN rows (invalid book) are skipped
    QT, SB = np.asarray(qu.t), np.asarray(qu.spread_bps, float)
    ok = ~np.isnan(SB)
    assert (~ok).sum() > 10                                                    # the synthetic book really has invalid quotes
    _close(qu.mean("spread_bps", grid, **kw), _bf(lambda m: SB[m & ok].mean() if (m & ok).any() else np.nan, QT, SB, grid, lag, **bk))
    _close(qu.last("mid", grid, **kw), _bf(lambda m: np.asarray(qu.mid)[m & ok][-1] if (m & ok).any() else np.nan, QT, SB, grid, lag, **bk))


@pytest.mark.parametrize("lag", [0.0, 2500.0])
def test_rate_matches_brute_force(src, lag):
    feed = src.feed(None, lag)
    T, D = np.asarray(feed.trades.t), np.asarray(feed.trades.dollar, float)
    grid = _grid()
    for w in (30 * S, 10 * MIN):
        out = []
        for g in grid:
            u = g - lag
            ss = math.floor(u / DAY_MS) * DAY_MS
            if ss not in set(src.slots.tolist()) or u - ss <= 0:
                out.append(np.nan)
                continue
            m = (T <= u) & (T > u - w) & (T >= ss)
            out.append(D[m].sum() / (min(w, u - ss) / MIN))
        _close(feed.trades.rate(grid, w, values="dollar"), out)


@pytest.mark.parametrize("local", [True, False])
@pytest.mark.parametrize("lag", [0.0, 2500.0])
def test_ema_and_decayed_sum_match_brute_force(src, local, lag):
    feed = src.feed(None, lag)
    T, P, Z = np.asarray(feed.trades.t), np.asarray(feed.trades.price, float), np.asarray(feed.trades.size, float)
    grid = _grid()
    for hl in (0.5 * S, 30 * S, 20 * MIN):
        e, ew, ds = [], [], []
        for g in grid:
            u = g - lag
            ss = math.floor(u / DAY_MS) * DAY_MS
            m = (T <= u) & ((T >= ss) if local else True)
            if ss not in set(src.slots.tolist()):
                e.append(np.nan), ew.append(np.nan), ds.append(np.nan)
                continue
            w = 2.0 ** (-(u - T[m]) / hl)
            r = 2.0 ** (-(T[m].max() - T[m]) / hl) if m.any() else w        # the same weights relative to the newest row: no underflow
            e.append((r * P[m]).sum() / r.sum() if m.any() else np.nan)
            ew.append((r * Z[m] * P[m]).sum() / (r * Z[m]).sum() if m.any() and (r * Z[m]).sum() > 0 else np.nan)
            ds.append(w.sum())
        _close(feed.trades.ema("price", grid, hl, session_local=local), e, rtol=1e-7)
        _close(feed.trades.ema("price", grid, hl, weights="size", session_local=local), ew, rtol=1e-7)
        got = feed.trades.decayed_sum(None, grid, hl, session_local=local)
        exp = np.array(ds)
        f = ~np.isnan(exp)
        np.testing.assert_allclose(got[f], exp[f], rtol=1e-7, atol=1e-300)


@pytest.mark.parametrize("cut", [None, 5.6 * H + 123.0])
def test_bars_and_bars_at_match_brute_force(src, cut):
    lag = 1500.0
    feed = src.feed(None if cut is None else cut - lag, lag)
    T, P, Z = np.asarray(feed.trades.t), np.asarray(feed.trades.price, float), np.asarray(feed.trades.size, float)
    bars = feed.trades.bars(60 * S)
    assert bars.n > 100
    if cut is not None:
        assert bars.t_end.max() <= cut - lag                                    # a bar still forming at the cut is not there
    sl = slot_start(T)
    k = np.floor((T - sl) / (60 * S))
    for i in range(0, bars.n, 37):
        m = (sl == bars.session[i]) & (k == np.floor((bars.t_start[i] - bars.session[i]) / (60 * S)))
        assert bars.open[i] == P[m][0] and bars.close[i] == P[m][-1] and bars.high[i] == P[m].max() and bars.low[i] == P[m].min()
        assert bars.volume[i] == Z[m].sum() and bars.count[i] == m.sum()
    grid = _grid()
    if cut is not None:
        grid = grid[grid <= cut]
    got = bars.at(bars.close, grid)
    for g, v in zip(grid, got):
        u = g - lag
        done = (bars.t_end <= u) & (bars.session == math.floor(u / DAY_MS) * DAY_MS)
        assert (np.isnan(v) and not done.any()) or v == bars.close[np.flatnonzero(done)[-1]]
    e = bars.ema(bars.close, span=10)
    d = bars.diff(bars.close)
    first = np.concatenate(([True], np.diff(bars.session) != 0))
    assert np.isnan(d[first]).all() and np.allclose(d[~first], (bars.close[1:] - bars.close[:-1])[~first[1:]])
    assert np.all(e[first] == bars.close[first])                               # each session's EMA starts at its first close


def test_feed_arrays_are_read_only_and_cut(src):
    f = src.feed(5 * H, 0.0)
    for a in (f.trades.price, f.trades.t, f.quotes.mid, f.price, f.qt, f.trades.bars(60 * S).close):
        with pytest.raises(ValueError):
            a[0] = 1.0
    assert f.trades.t.max() <= 5 * H and f.quotes.t.max() <= 5 * H
    with pytest.raises(AttributeError):
        f.trades.nope
    with pytest.raises(ValueError):
        f.trades.mean(np.ones(3), np.array([1.0]))                              # per-row values must match the rows
    with pytest.raises(ValueError):
        f.trades.ema("price", np.array([1.0]), 10.0)                            # half-life below the floor


def test_session_local_values_do_not_depend_on_loaded_earlier_sessions():
    full, only = ST.synthetic(), ST.synthetic(slots=(0.0,))
    g = np.linspace(0, DAY_MS - 1, 400)
    a, b = full.feed(None, 0), only.feed(None, 0)
    for fn in (lambda f: f.trades.std("price", g, window_ms=300 * S, weights="size"), lambda f: f.trades.ema("price", g, 60 * S),
               lambda f: f.quotes.mean("spread_bps", g, since=RTH_OPEN), lambda f: f.trades.bars(60 * S).at(f.trades.bars(60 * S).close, g)):
        assert np.array_equal(fn(a), fn(b), equal_nan=True)                    # bitwise


def test_a_tiny_cache_budget_changes_nothing(monkeypatch):
    """With the cache budget at one byte every structure is evicted as soon as another is built; the numbers must not change."""
    from Terminal.replay_terminal.indicators import _feed
    g = _grid()
    calls = lambda f: [f.trades.std("price", g, window_ms=300 * S, weights="size"), f.trades.ema("price", g, 60 * S), f.trades.max("price", g, window_ms=60 * S),
                       f.quotes.mean("spread_bps", g, since=RTH_OPEN), f.trades.rate(g, 60 * S, values="dollar"), f.trades.last("price", g)]
    want = calls(ST.synthetic().feed(5 * H, 1000.0))
    monkeypatch.setattr(_feed._Base, "BUDGET", 1)
    s = ST.synthetic()
    got = calls(s.feed(5 * H, 1000.0))
    assert len(s.tr.cache) <= 1 and len(s.qu.cache) <= 1
    for a, b in zip(want, got):
        assert np.array_equal(a, b, equal_nan=True)


# ---------------------------------------------------------------- the self-test
def test_every_shipped_plugin_passes_its_self_test():
    inds = I.all_indicators()
    assert {"vwap", "trades_per_min", "spread_roll", "ema_prints", "price_bands", "rsi_bars", "dollar_volume", "book_imbalance"} <= {i.id for i in inds}, I.errors()
    assert not I.errors(), I.errors()
    for ind in inds:
        fails, _ = ST.check(ind)
        assert not fails, (ind.id, fails)


def _mk(fn, **kw):
    return Indicator(**{"id": "t", "name": "t", "pane": "sub", **kw}, compute=fn)


BROKEN = {
    "LOOK-AHEAD": _mk(lambda f, g, p: np.full(len(g), float(f.trades.price[-1]) if len(f.trades) else np.nan)),
    "ZOOM": _mk(lambda f, g, p: np.nancumsum(f.trades.count(g, window_ms=60 * S))),
    "LAG": _mk(lambda f, g, p: np.where(np.asarray(g) - slot_start(g) >= RTH_OPEN, f.trades.count(g, session_local=True), np.nan)),
    "VIEW": _mk(lambda f, g, p: f.trades.mean("price", g, window_ms=2 * DAY_MS, session_local=False)),
    "EMPTY": _mk(lambda f, g, p: np.full(len(g), float(f.trades.price[0]))),
    "NONDETERMINISTIC": _mk(lambda f, g, p: f.trades.count(g) + np.random.random(len(g))),
    "OUTPUT": _mk(lambda f, g, p: np.zeros(len(g) + 1)),
    "CRASH": _mk(lambda f, g, p: 1 / 0),
}


@pytest.mark.parametrize("kind", list(BROKEN))
def test_self_test_catches_each_kind_of_broken_plugin(kind):
    fails, _ = ST.check(BROKEN[kind])
    assert fails and fails[0].startswith(kind), (kind, fails)


def test_view_is_fine_when_sessions_back_is_declared():
    ok = _mk(lambda f, g, p: f.trades.mean("price", g, window_ms=0.5 * DAY_MS, session_local=False), sessions_back=1)
    assert not ST.check(ok)[0]


def test_definition_problems_are_reported():
    bad = Indicator(id="Bad Id", name="", pane="left", color="red", params=(Int("w", "w", 5, min=10),),
                    outputs=(Output("a"), Output("a", style="wiggle")), fills=(("a", "zz"),), y_range=(1, 0), compute=lambda f, g, p: g)
    msg = " | ".join(bad.problems())
    for s in ("id", "name is empty", "pane", "colour", "default 5", "share a key", "style", "fill", "y_range"):
        assert s in msg, s


def test_outputs_are_normalised(src):
    f, g = src.feed(None, 0), np.linspace(0, H, 5)
    two = Indicator(id="two", name="two", outputs=(Output("a"), Output("b")), compute=lambda f, g, p: (g, np.full(len(g), np.inf)))
    r = two.evaluate(f, g, {})
    assert set(r) == {"a", "b"} and np.isnan(r["b"]).all()                     # +-inf -> NaN
    with pytest.raises(IndicatorError):
        Indicator(id="x", name="x", outputs=(Output("a"), Output("b")), compute=lambda f, g, p: g).evaluate(f, g, {})
    with pytest.raises(IndicatorError):
        Indicator(id="x", name="x", outputs=(Output("a"),), compute=lambda f, g, p: {"b": g}).evaluate(f, g, {})
    one = Indicator(id="x", name="x", compute=lambda f, g, p: f.trades.t[:len(g)])
    assert one.evaluate(f, g, {})["value"].flags.writeable                     # a copy, never a view of the feed


def test_parameter_kinds():
    assert Int("n", "n", 14, min=2, max=50).coerce("7.6") == 8 and Int("n", "n", 14, min=2).coerce("1") == 2
    t = Toggle("on", "on", False)
    assert t.coerce("true") is True and t.coerce("0") is False and t.coerce("maybe") is False and t.coerce(True) is True
    c = Choice("s", "s", "a", ["a", ("b", "Bee")])
    assert c.options == (("a", "a"), ("b", "Bee")) and c.coerce("b") == "b" and c.coerce("z") == "a"
    n = Number("x", "x", 2, min=0.5, max=5, step=0.5)
    assert n.coerce("nan") == 2.0 and n.coerce(9) == 5 and n.spec()["step"] == 0.5
    assert Param("w", "w", 60, min=5, max=3600).coerce("120") == 120


def test_decorator_takes_the_docstring():
    @indicator(id="d", name="D")
    def compute(feed, grid, p):
        """First paragraph
        continues here.

        Not this one."""
        return feed.trades.count(grid)
    assert compute.doc == "First paragraph continues here." and isinstance(compute, Indicator)


# ---------------------------------------------------------------- the loader
GOOD = '''from .base import indicator, S
@indicator(id="{id}", name="{name}", pane="sub")
def compute(feed, grid, p):
    return feed.trades.count(grid, window_ms=60 * S)
'''
PEEK = '''import numpy as np
from .base import indicator
@indicator(id="{id}", name="peeker", pane="sub")
def compute(feed, grid, p):
    return np.full(len(grid), float(feed.trades.price.max()) if len(feed.trades) else np.nan)
'''


@pytest.fixture()
def plugdir(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "DIR", tmp_path)
    monkeypatch.setattr(I, "_files", {})
    monkeypatch.setattr(I, "_registry", {})
    I.__path__.append(str(tmp_path))
    yield tmp_path
    I.__path__.remove(str(tmp_path))
    for k in [k for k in sys.modules if k.startswith("Terminal.replay_terminal.indicators.tl_")]:
        del sys.modules[k]


def _write(d, name, text):
    p = d / f"{name}.py"
    p.write_text(text, encoding="utf-8")
    return p


def test_loader_registers_rejects_and_explains(plugdir):
    _write(plugdir, "tl_good", GOOD.format(id="tl_a", name="A"))
    _write(plugdir, "tl_peek", PEEK.format(id="tl_p"))
    _write(plugdir, "tl_dup", GOOD.format(id="tl_a", name="A again"))
    _write(plugdir, "tl_syntax", "def broken(:\n")
    _write(plugdir, "tl_none", "x = 1\n")
    _write(plugdir, "_tl_private", GOOD.format(id="tl_private", name="never"))
    ids = {i.id for i in I.all_indicators()}
    assert ids == {"tl_a"} and I.get("tl_a")._file == "tl_dup"                 # files load in name order: tl_dup claims the id first
    err = I.errors()
    assert err["tl_peek:tl_p"].startswith("LOOK-AHEAD")
    assert "DUPLICATE ID" in err["tl_good:tl_a"] and "tl_dup.py" in err["tl_good:tl_a"]
    assert "SyntaxError" in err["tl_syntax"] and "defines no indicator" in err["tl_none"]
    assert not any("private" in k for k in err)


def test_loader_follows_edits_keeps_last_good_version_and_drops_deleted(plugdir):
    p = _write(plugdir, "tl_live", GOOD.format(id="tl_live", name="First"))
    assert I.get("tl_live").name == "First"
    v1 = I.get("tl_live").version
    _write(plugdir, "tl_live", GOOD.format(id="tl_live", name="Second name"))
    assert I.get("tl_live").name == "Second name" and I.get("tl_live").version != v1
    _write(plugdir, "tl_live", "this is not python at all !!\n")
    assert I.get("tl_live").name == "Second name"                               # a broken save keeps the last version that loaded
    st = [r for r in I.status() if r["file"] == "tl_live"]
    assert any(not r["ok"] and r.get("stale") for r in st)
    _write(plugdir, "tl_live", PEEK.format(id="tl_live"))
    assert I.get("tl_live") is None and I.errors()["tl_live:tl_live"].startswith("LOOK-AHEAD")   # a version that fails its self-test is withdrawn
    p.unlink()
    assert I.get("tl_live") is None and not [r for r in I.status() if r["file"] == "tl_live"]


# ---------------------------------------------------------------- HTTP, across sessions
def _with_client(coro):
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app

    async def go():
        async with TestClient(TestServer(make_app())) as cl:
            return await coro(cl)
    return asyncio.run(go())


def test_http_indicator_covers_the_prior_session_and_reports_errors(monkeypatch):
    TK, DATE = "ABOS", "2023-05-05"
    I.all_indicators()
    boom = Indicator(id="boom", name="boom", compute=lambda f, g, p: {}["nope"])
    monkeypatch.setitem(I._registry, "boom", boom)

    async def body(cl):
        r = await (await cl.get(f"/api/indicator?id=trades_per_min&ticker={TK}&date={DATE}&t0={-4 * H}&t1={DAY_MS}&n=400")).json()
        t, v = np.array(r["t"]), np.array([np.nan if x is None else x for x in r["v"]])
        assert t.min() < 0 and np.isfinite(v[t < 0]).any() and len(r["sessions"]) == 2       # yesterday's after-hours has values
        assert set(r["lines"]) == {"value"}
        b = await (await cl.get(f"/api/indicator?id=price_bands&ticker={TK}&date={DATE}&t0=0&t1={DAY_MS}&n=200&clock={9 * H}&verify=1")).json()
        assert set(b["lines"]) == {"upper", "mid", "lower"} and b["peek_free"] is True and max(b["t"]) <= 9 * H
        e = await cl.get(f"/api/indicator?id=boom&ticker={TK}&date={DATE}")
        assert e.status == 422 and "KeyError" in (await e.json())["error"]
        lst = await (await cl.get("/api/indicators")).json()
        sp = {s["id"]: s for s in lst["indicators"]}
        assert sp["price_bands"]["fills"] == [["upper", "lower"]] and sp["rsi_bars"]["y_range"] == [0, 100] and lst["status"]
    _with_client(body)
