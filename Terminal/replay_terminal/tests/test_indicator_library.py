"""The second wave of the indicator library: toolkit pieces (time-weighted mean, equal-volume path, lattice, derived columns, event context, the 2-D heat-map output)
checked against plain loops, and the plug-ins built on them checked against hand calculations of their definitions."""
import asyncio
import math

import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import DAY_MS, H, MIN, RTH_CLOSE, RTH_OPEN, S, Source, slot_start
from Terminal.replay_terminal.indicators.base import HeatMap, Indicator, IndicatorError, Int, Number, Output

CTX = dict(ST.CONTEXT)


@pytest.fixture(scope="module")
def src():
    return ST.synthetic()


def _run(ind_id, src, grid, raw=None, clock=None, lag=0.0, ctx=None):
    return I.run(I.get(ind_id), src, np.asarray(grid, float), raw or {}, clock_ms=clock, lag_ms=lag, context=CTX if ctx is None else ctx)


# ---------------------------------------------------------------- toolkit vs loops
def test_time_weighted_mean_matches_a_loop(src):
    q = src.feed(None, 0.0).quotes
    t, sp = np.asarray(q.t), np.asarray(q.col("spread_bps"))
    g = np.linspace(0.2 * H, 11 * H, 25)
    for w in (30 * S, 300 * S):
        mean, cov = q.tw_mean("spread_bps", g, w, coverage=True)
        for gi, m, c in zip(g, mean, cov):
            ss = math.floor(gi / DAY_MS) * DAY_MS
            a = max(gi - w, ss)
            num = den = 0.0
            rows = np.flatnonzero((t >= ss) & (t <= gi))
            for j, r in enumerate(rows):
                end = t[rows[j + 1]] if j + 1 < rows.size else gi
                lo, hi = max(t[r], a), min(end, gi)
                if hi > lo and math.isfinite(sp[r]):
                    num, den = num + sp[r] * (hi - lo), den + (hi - lo)
            assert (math.isnan(m) and den == 0) or math.isclose(m, num / den, rel_tol=1e-9), (gi, m, num / den if den else None)
            assert math.isclose(c, den / (gi - a), rel_tol=1e-9, abs_tol=1e-12)


def _brute_path(t, px, sz, lo_t, hi_t, nb):
    m = (t >= lo_t) & (t <= hi_t)
    p, z = px[m], sz[m].astype(float)
    B = z.sum() / nb
    val, vol, b, room = np.zeros(nb), np.zeros(nb), 0, B
    for pi, zi in zip(p, z):
        left = zi
        while left > 1e-9 and b < nb:
            take = min(left, room if b < nb - 1 else left)
            val[b] += take * pi
            vol[b] += take
            left -= take
            room -= take
            if room <= 1e-9 and b < nb - 1:
                b, room = b + 1, B
    return val / vol


def test_equal_volume_path_matches_a_loop(src):
    tr = src.feed(None, 0.0).trades
    t, px, sz = np.asarray(tr.t), np.asarray(tr.price, float), np.asarray(tr.size)
    g = np.array([2 * H, 6 * H, 11 * H])
    vp = tr.volume_path(g, 12, since=0.0, min_prints=20)
    for i, gi in enumerate(g):
        want = _brute_path(t, px, sz, 0.0, gi, 12)
        np.testing.assert_allclose(vp["vwap"][i], want, rtol=1e-9)
        assert vp["last"][i] == px[(t <= gi) & (t >= 0)][-1]
    short = tr.volume_path(np.array([1.0]), 12, since=0.0, min_prints=20)
    assert np.isnan(short["vwap"]).all()


def test_lattice_reads_the_last_point_in_the_same_session(src):
    f = src.feed(None, 1500.0)
    lat = f.lattice(60 * S)
    series = np.arange(len(lat), dtype=float)
    g = np.array([-DAY_MS + 3 * MIN + 1500.0, 7 * MIN + 1500.0, 7 * MIN + 1499.0, 3 * H, DAY_MS - 1.0 + 1500.0])
    got = lat.at(series, g)
    for gi, v in zip(g, got):
        u = gi - 1500.0
        j = np.flatnonzero((lat.u <= u) & (lat.slot == slot_start(u)))
        assert v == (series[j[-1]] if j.size else np.nan) or (math.isnan(v) and not j.size)
    cut = src.feed(2 * H, 1500.0).lattice(60 * S)
    assert cut.u.max() <= 2 * H and len(cut) < len(lat)
    with pytest.raises(ValueError):
        lat.at(np.zeros(3), g)
    only = f.lattice(60 * S, slots=[0.0])
    assert (only.slot == 0.0).all()


def test_derived_columns_match_loops(src):
    f = src.feed(None, 0.0)
    P, t = np.asarray(f.trades.price, float), np.asarray(f.trades.t)
    m3, k = f.trades.col("px_med3"), np.floor(t / DAY_MS)
    for i in (0, 1, 2, 3, 50, 1000, len(P) - 1):
        win = [P[j] for j in (i, i - 1, i - 2) if j >= 0 and k[j] == k[i]]
        assert m3[i] == (np.median(win) if len(win) == 3 else P[i])
    hi, ht = f.trades.col("hi_raw"), f.trades.col("hi_raw_t")
    for i in (5, 500, len(P) - 1):
        a = np.flatnonzero(k == k[i])
        a = a[a <= i]
        assert hi[i] == P[a].max() and ht[i] == t[a[np.argmax(P[a])]]
    # prevailing mid at each print and the unsigned effective spread
    qt, mid = np.asarray(f.quotes.t), np.asarray(f.quotes.col("mid"))
    ea, ma = f.trades.col("eff_spread_bps"), f.trades.col("mid_at")
    for i in (10, 400, len(P) - 2):
        j = np.flatnonzero(np.isfinite(mid) & (qt <= t[i]) & (qt >= math.floor(t[i] / DAY_MS) * DAY_MS))
        if j.size:
            assert ma[i] == mid[j[-1]] and math.isclose(ea[i], 2 * abs(P[i] - ma[i]) / ma[i] * 1e4, rel_tol=1e-12)
        else:
            assert math.isnan(ma[i])
    # quote columns: microprice, persistence run, touch change time
    q = f.quotes
    bid, ask, bs, as_ = (np.asarray(q.col(c), float) for c in ("bid", "ask", "bsz", "asz"))
    mp, valid = q.col("microprice"), q.col("valid")
    ok = valid & (bs + as_ > 0)
    np.testing.assert_allclose(mp[ok], ((ask * bs + bid * as_) / (bs + as_))[ok], rtol=1e-12)
    imb, run = q.col("imbalance"), q.col("imb_run")
    cur, prev, qk = 0, 0.0, np.floor(qt / DAY_MS)
    for i in range(len(qt)):
        if not np.isfinite(imb[i]):
            assert np.isnan(run[i])
            continue
        sg = np.sign(imb[i])
        cur = cur + 1 if (i > 0 and sg == prev and cur and qk[i] == qk[i - 1]) else 1
        prev = sg
        assert run[i] == sg * cur
    chg = q.col("chg_t")
    vi = np.flatnonzero(valid)
    for a, b in zip(vi[:-1], vi[1:]):
        changed = bid[b] != bid[a] or ask[b] != ask[a] or qk[b] != qk[a]
        assert np.isfinite(chg[b]) == bool(changed)


def test_event_context_reaches_the_feed_and_cut_changes_nothing(src):
    f = src.feed(None, 0.0)
    assert f.prior_close == CTX["prior_close"] and f.context["shares_outstanding"] == CTX["shares_outstanding"]
    assert src.feed(None, 0.0, prior_close=9.0).prior_close == 9.0
    assert src.feed(None, 0.0, context={"tau_ms": 1.0}).context["tau_ms"] == 1.0 and src.feed(None, 0.0).context["tau_ms"] == CTX["tau_ms"]


# ---------------------------------------------------------------- plug-ins against their definitions
def test_participation_and_relative_volume_follow_their_definitions(src):
    tr = src.feed(None, 0.0).trades
    g = np.array([3 * H, 8 * H, 11 * H])
    r = _run("relative_volume", src, g)["v"]
    cur = tr.sum("size", g, since=0.0)
    base = np.vstack([tr.sum("size", g - j * DAY_MS, since=0.0) for j in (1, 2, 3)])
    for i in range(3):
        med = np.nanmedian(base[:, i])
        assert math.isclose(r[i], math.log10(cur[i] / med), rel_tol=1e-9)
    p = _run("participation_block", src, g, {"window_min": 10})["v"]
    t, dollar = np.asarray(tr.t), np.asarray(tr.price, float) * np.asarray(tr.size, float)
    rth = []
    for j in (1, 2):
        ss = -j * DAY_MS
        rth.append(dollar[(t >= ss + RTH_OPEN) & (t <= ss + RTH_CLOSE)].sum())
    be = np.mean(rth) / 39.0
    for gi, v in zip(g, p):
        now = dollar[(t > gi - 10 * MIN) & (t <= gi) & (t >= 0)].sum()
        assert math.isclose(v, now / be, rel_tol=1e-9)


def test_event_anchored_plugins(src):
    pc = CTX["prior_close"]
    g = np.array([-DAY_MS + 6 * H, -DAY_MS + RTH_CLOSE + 1000.0, 3 * H, 9 * H])
    tr = src.feed(None, 0.0).trades
    gap = _run("gap_from_close", src, g)["v"]
    assert math.isnan(gap[0])                                                    # the prior close is unknown before 16:00 of its own session
    for gi, v in zip(g[1:], gap[1:]):
        assert math.isclose(v, (tr.last("price", np.array([gi]))[0] / pc - 1) * 100, rel_tol=1e-9)
    lines = _run("prior_close_lines", src, g, {"up_pct": 30, "down_pct": 10})["lines"]
    assert np.isnan(lines["close"][:2]).all() and lines["close"][2] == pc and math.isclose(lines["up"][3], pc * 1.3) and math.isclose(lines["down"][3], pc * 0.9)
    rt = _run("retrace_from_high", src, g, {"guard": False})["v"]
    for gi, v in zip(g, rt):
        a = np.array([gi])
        h, last = tr.last("hi_raw", a)[0], tr.last("price", a)[0]
        if gi < 0:
            assert math.isnan(v)
        elif h > pc:
            assert math.isclose(v, (h - last) / (h - pc), rel_tol=1e-9)
    to = _run("turnover", src, g)["v"]
    assert np.isnan(to[:2]).all() and math.isclose(to[3], tr.sum("size", np.array([9 * H]), since=0.0)[0] / CTX["shares_outstanding"] * 100, rel_tol=1e-9)
    assert np.isnan(_run("turnover", src, g, ctx={"shares_outstanding": None})["v"]).all()     # no share count: nothing drawn


def test_session_high_drawdown_and_since_high(src):
    tr = src.feed(None, 0.0).trades
    g = np.array([2 * H, 5 * H, 10 * H])
    r = _run("session_high", src, g, {"window": "session", "pct": 2.0, "guard": False})["lines"]
    np.testing.assert_allclose(r["high"], tr.last("hi_raw", g), rtol=1e-12)
    np.testing.assert_allclose(r["stop"], r["high"] * 0.98, rtol=1e-12)
    dd = _run("drawdown", src, g, {"window": "session", "guard": False})["v"]
    np.testing.assert_allclose(dd, np.minimum((tr.last("price", g) / r["high"] - 1) * 100, 0), rtol=1e-9)
    sh = _run("since_high", src, g, {"guard": False})["v"]
    np.testing.assert_allclose(sh, (g - tr.last("hi_raw_t", g)) / MIN, rtol=1e-9)
    w = _run("session_high", src, g, {"window": "15", "pct": 1.0, "guard": True})["lines"]["high"]
    np.testing.assert_allclose(w, tr.max("px_med3", g, window_ms=15 * MIN), rtol=1e-12)


def test_volume_accel_and_the_acceleration_ladder(src):
    tr = src.feed(None, 0.0).trades
    t, sz = np.asarray(tr.t), np.asarray(tr.size, float)
    g = np.array([1 * H, 6 * H, 10 * H])
    va = _run("volume_accel", src, g, {"w_s": 5.0, "min_trades": 1})["v"]
    for gi, v in zip(g, va):
        w = 5000.0
        cur = sz[(t > gi - w) & (t <= gi) & (t >= 0)].sum() / w
        old = sz[(t > gi - 3 * w) & (t <= gi - w) & (t >= 0)].sum() / (2 * w)
        assert (math.isnan(v) and not ((t > gi - w) & (t <= gi) & (t >= 0)).any()) or math.isclose(v, (cur - old) * 1000, rel_tol=1e-9, abs_tol=1e-9)
    lad = _run("accel_ladder", src, np.array([5 * H, 5.5 * H + 30e3, 5.5 * H + 61e3, 11 * H]), {"n_min": 5})["lines"]
    assert np.isnan(lad["rung0"][1])                                             # inside the open cross minute: no value
    T = np.asarray(tr.times("distinct_10ms"))
    u, anchor = 11 * H, RTH_OPEN + 60e3
    span = u - anchor
    for k in range(5):
        w = span / 2 ** k
        im = np.searchsorted(T, u - w / 2, "left")
        ia = np.searchsorted(T, u - w, "left")
        hi = np.searchsorted(T, u, "right")
        nr, no = hi - im, im - ia
        lam = (nr + no) / (w / 1000)
        ok = nr >= 5 and no >= 5 and w / 2 >= 10 and w / 2000 >= 2.2568 / lam
        v = lad[f"rung{k}"][3]
        assert (math.isnan(v) and not ok) or math.isclose(v, math.log(nr / no), rel_tol=1e-9)


def test_excitation_burstiness_regime_and_gate_are_well_formed(src):
    g = np.linspace(0.5 * H, 11.8 * H, 200)
    ex = _run("excitation_ratio", src, g)["v"]
    assert np.isnan(ex[g < 300 * S]).all() and np.nanmin(ex) >= 0 and np.isfinite(ex).sum() > 100
    cv = _run("burstiness_cv", src, g, {"window_s": 1800, "min_gaps": 20, "collapse": "0"})["v"]
    assert np.nanmin(cv) >= 0 and np.isfinite(cv).sum() > 50
    st = _run("intensity_regime", src, g)["lines"]["state"]
    assert set(np.unique(st[np.isfinite(st)])) <= {0.0, 1.0, 2.0} and np.isfinite(st).any()
    ep = _run("epg_gate", src, g, {"anchor": "first"})["lines"]
    r, gate = ep["ratio"], ep["gate"]
    assert np.nanmax(r) <= 1.0 + 1e-9 and set(np.unique(gate[np.isfinite(gate)])) <= {0.0, 1.0}
    assert np.isnan(_run("epg_gate", src, g, {"anchor": "tau"}, ctx={"tau_ms": None})["lines"]["ratio"]).all()
    late = _run("epg_gate", src, g, {"anchor": "tau"}, ctx={"tau_ms": 9 * H})["lines"]["ratio"]
    assert np.isnan(late[g < 9 * H]).all() and np.isfinite(late[g > 9.5 * H]).any()


def test_book_plugins_follow_their_definitions(src):
    q = src.feed(None, 0.0).quotes
    g = np.linspace(1 * H, 11 * H, 40)
    age = _run("quote_age", src, g, {"log": False})["v"]
    np.testing.assert_allclose(age, (g - q.last("chg_t", g)) / S, rtol=1e-9)
    bm = _run("burst_magnitude", src, g, {"w_s": 5.0})["v"]
    want = np.abs(q.last("mid", g) - q.last("mid", g - 5000.0)) / q.last("spread", g, where="valid")
    np.testing.assert_allclose(bm[np.isfinite(want)], want[np.isfinite(want)], rtol=1e-9)
    sw = _run("spread_widening", src, g, {"w_s": 10.0, "unit": "bp"})["v"]
    np.testing.assert_allclose(sw, q.last("spread_bps", g, where="valid") - q.last("spread_bps", g - 10000.0, where="valid"), rtol=1e-9)
    td = _run("touch_depth", src, g, {"log": False})["lines"]
    np.testing.assert_allclose(td["bid"], q.last("bid", g, where="valid") * q.last("bsz", g, where="valid"), rtol=1e-12)
    st = _run("spread_tw", src, g, {"window_s": 60, "unit": "cents", "min_cover": 0.0})["v"]
    np.testing.assert_allclose(st, q.tw_mean("spread", g, 60 * S) * 100, rtol=1e-9)
    ef = _run("effective_spread", src, g, {"window_s": 60, "weight": "print"})["v"]
    np.testing.assert_allclose(ef, src.feed(None, 0.0).trades.mean("eff_spread_bps", g, window_ms=60 * S), rtol=1e-9)
    pers = _run("qi_persistent", src, g, {"n": "3", "half_life_s": 10})["v"]
    np.testing.assert_allclose(pers, q.ema("imb_p3", g, 10 * S), rtol=1e-12)
    assert abs(np.nanmax(np.abs(pers))) <= 1.0


def test_touch_share_counts_prints_at_the_prevailing_bid_or_ask(src):
    # hand-built tape: quote 10.00 x 10.02 from t=1000, re-quoted 10.01 x 10.03 at t=5000
    tt = np.array([500.0, 1500, 2000, 2500, 3000, 3500, 4000, 5500, 6000, 6500])
    pp = np.array([10.00, 10.00, 10.02, 10.01, 9.99, 10.03, 10.0049, 10.03, 10.01, 10.02])
    sz = np.array([100, 100, 300, 100, 100, 100, 100, 200, 100, 100])
    #                  no quote  at   at   in  thru(low) thru(hi) in   at   at   in
    want_at = [np.nan, 1, 1, 0, 0, 0, 0, 1, 1, 0]
    want_thr = [np.nan, 1, 1, 0, 1, 1, 0, 1, 1, 0]
    qd = {"t": np.array([1000.0, 5000.0]), "bid": np.array([10.00, 10.01]), "ask": np.array([10.02, 10.03]),
          "bsz": np.array([5, 5], np.int64), "asz": np.array([5, 5], np.int64)}
    s2 = Source({"t": tt, "price": pp, "size": sz}, qd, [0.0])
    f = s2.feed(None, 0.0)
    np.testing.assert_array_equal(f.trades.col("at_touch"), want_at)
    np.testing.assert_array_equal(f.trades.col("at_or_through"), want_thr)
    # the quote that prevails is the one in force at the print, never a later one (t=5500 sees 10.01 x 10.03; t=4000 still sees 10.00 x 10.02)
    np.testing.assert_array_equal(f.trades.col("bid_at"), [np.nan] + [10.00] * 6 + [10.01] * 3)
    g = np.array([1600.0, 2200.0, 3700.0, 6700.0])
    for count, want in (("at", want_at), ("or_through", want_thr)):
        for w in ("print", "size"):
            hl = 2000.0
            got = _run("touch_share", s2, g, {"half_life_s": hl / S, "weight": w, "count": count})["v"]
            for gi, v in zip(g, got):
                m = (tt <= gi) & np.isfinite(want)
                k = 2.0 ** (-(gi - tt[m]) / hl) * (sz[m] if w == "size" else 1.0)
                assert math.isclose(v, 100.0 * (k * np.asarray(want, float)[m]).sum() / k.sum(), rel_tol=1e-9), (count, w, gi, v)
    # the fixture day: a share is a share
    g2 = np.linspace(1 * H, 11 * H, 40)
    got = _run("touch_share", src, g2, {})["v"]
    assert np.nanmin(got) >= 0.0 and np.nanmax(got) <= 100.0


def test_quote_refresh_counts_refreshes_over_minutes_or_over_the_last_prints(src):
    # hand-built quote tape: t=1000 first quote, 1000 again (size only, same stamp), 2000 price moves, 3500 size only, 4000 ask moves,
    # 6000 crossed (invalid), 7000 both move
    qt = np.array([1000.0, 1000, 2000, 3500, 4000, 6000, 7000])
    bid = np.array([10.00, 10.00, 10.01, 10.01, 10.01, 10.05, 10.02])
    ask = np.array([10.02, 10.02, 10.02, 10.02, 10.03, 10.00, 10.04])
    bsz = np.array([5, 9, 5, 7, 5, 5, 5], np.int64)
    tt = np.array([500.0, 1500, 2000, 2500, 3000, 3500, 4000, 5500, 6000, 6500, 7000])
    s2 = Source({"t": tt, "price": np.full(tt.size, 10.01), "size": np.full(tt.size, 100)},
                {"t": qt, "bid": bid, "ask": ask, "bsz": bsz, "asz": np.full(qt.size, 5, np.int64)}, [0.0])
    valid = (bid > 0) & (ask >= bid)
    chg = np.zeros(qt.size, bool)
    last = None
    for i in np.flatnonzero(valid):
        chg[i] = last is None or (bid[i], ask[i]) != last
        last = (bid[i], ask[i])
    first_stamp = valid & np.concatenate(([True], qt[1:] != qt[:-1]))
    flags = {"update": valid, "price": chg, "stamp": first_stamp}
    assert [int(flags[k].sum()) for k in ("update", "price", "stamp")] == [6, 4, 5]
    g = np.array([900.0, 1200, 2100, 3100, 4200, 5000, 6200, 7000, 7600])
    w = 0.05 * MIN                                                     # 3 s
    for how, m in flags.items():
        got = _run("quote_refresh", s2, g, {"unit": "min", "window_min": 0.05, "count": how})["v"]
        for gi, v in zip(g, got):
            n = int((m & (qt > gi - w) & (qt <= gi)).sum())
            assert math.isclose(v, n / (min(w, gi) / MIN), rel_tol=1e-9), (how, "min", gi, v, n)
        for X in (2, 3):
            got = _run("quote_refresh", s2, g, {"unit": "trades", "window_trades": X, "count": how})["v"]
            for gi, v in zip(g, got):
                seen = tt[tt <= gi]
                if seen.size < X + 1:
                    assert math.isnan(v), (how, X, gi, v)               # fewer than X+1 prints so far: undefined, not diluted
                    continue
                t_lo = seen[-X - 1]
                n = int((m & (qt > t_lo) & (qt <= gi)).sum())
                assert math.isclose(v, n / ((gi - t_lo) / MIN), rel_tol=1e-9), (how, "trades", X, gi, v, n)
    # a quiet lag shifts the evaluation time, never the window's content: value at g with lag L == value at g - L without
    a = _run("quote_refresh", s2, g + 500.0, {"unit": "trades", "window_trades": 3}, lag=500.0)["v"]
    b = _run("quote_refresh", s2, g, {"unit": "trades", "window_trades": 3})["v"]
    np.testing.assert_allclose(a, b, rtol=1e-12, equal_nan=True)
    # the fixture day: a rate is never negative, and the busiest definition is never below the stricter ones
    g2 = np.linspace(1 * H, 11 * H, 40)
    u = _run("quote_refresh", src, g2, {"count": "update"})["v"]
    pr = _run("quote_refresh", src, g2, {"count": "price"})["v"]
    sm = _run("quote_refresh", src, g2, {"count": "stamp"})["v"]
    assert np.nanmin(pr) >= 0.0 and np.all(pr[np.isfinite(pr)] <= u[np.isfinite(pr)] + 1e-9) and np.all(sm[np.isfinite(sm)] <= u[np.isfinite(sm)] + 1e-9)


@pytest.mark.parametrize("halts", [False, True])
def test_quote_refresh_never_uses_rows_after_the_clock_in_any_mode(halts):
    # every unit x definition, on tapes with and without trading halts (the library self-test runs the halts tape on defaults only): the value at a time
    # before the clock is the same whether the rows after the clock are present or not
    s = ST.synthetic(halts=halts)
    for params in ({"unit": u, "count": c, "window_min": w, "window_trades": n}
                   for u, w, n in (("min", 0.1, 100), ("min", 3.0, 100), ("trades", 1.0, 5), ("trades", 1.0, 400)) for c in ("update", "price", "stamp")):
        for clock in ST.CLOCKS[1:]:
            for lag in ST.LAGS:
                g = np.linspace(clock - 2.0 * H, clock, 150)
                g = g[g >= -DAY_MS]
                cut = _run("quote_refresh", s, g, params, clock=clock, lag=lag)["v"]
                full = _run("quote_refresh", s, g, params, lag=lag)["v"]
                # inside a halt that the cut cannot know yet (learned only at its reopen, after the clock) the uncut run blanks the value and the replay cannot:
                # not comparable (the library self-test makes the same exemption). Everywhere else the two must be identical.
                outside = ~s.warp.inside(g - lag)
                np.testing.assert_allclose(cut[outside], full[outside], rtol=1e-12, equal_nan=True, err_msg=f"{params} clock={clock} lag={lag} halts={halts}")
                assert outside.sum() > 100                                  # the comparison is not vacuous


def test_path_plugins_use_the_equal_volume_path(src):
    tr = src.feed(None, 0.0).trades
    g = np.array([3 * H, 9 * H])
    vp = tr.volume_path(g, 16, since=0.0, min_prints=30)
    lp = np.log(vp["vwap"])
    er = _run("efficiency_ratio", src, g, {"span": "session", "buckets": 16, "min_prints": 30})["lines"]
    r = np.diff(lp, axis=1)
    np.testing.assert_allclose(er["er"], np.abs(r.sum(1)) / np.abs(r).sum(1), rtol=1e-9)
    nz = _run("path_noise", src, g, {"span": "session", "buckets": 16, "min_prints": 30})["v"]
    np.testing.assert_allclose(nz, np.sqrt((r * r).sum(1)) * 1e4, rtol=1e-9)
    js = _run("jump_share", src, g, {"span": "session", "buckets": 16, "min_prints": 30})["v"]
    rv, bv = (r * r).sum(1), math.pi / 2 * 15 / 14 * (np.abs(r[:, 1:]) * np.abs(r[:, :-1])).sum(1)
    np.testing.assert_allclose(js, 1 - bv / rv, rtol=1e-9)
    lg = _run("leg_giveback", src, g, {"span": "session", "buckets": 16, "min_prints": 30})["lines"]
    for i in range(2):                                                          # the leg: the largest rise from any bucket to a later one
        best, hi_i = -1, 0
        for a in range(16):
            for b in range(a + 1, 16):
                if lp[i, b] - lp[i, a] > best + 1e-12:
                    best, hi_i, lo_i = lp[i, b] - lp[i, a], b, a
        if best > 1e-9:
            assert math.isclose(lg["giveback"][i], (lp[i, hi_i] - math.log(vp["last"][i])) / (lp[i, hi_i] - lp[i, lo_i]), rel_tol=1e-9)
    ls = _run("leg_size", src, g, {"span": "session", "buckets": 16, "min_prints": 30, "unit": "bp"})["v"]
    assert np.all(ls[np.isfinite(ls)] >= 0)


def test_luld_percentages_follow_the_plan():
    from Terminal.replay_terminal.indicators.luld_bands import pct_for
    t = lambda h, m: RTH_OPEN + (h - 9.5) * H + m * MIN                         # time of day for a clock time
    assert pct_for(10.0, 10.0, "2", RTH_OPEN + 3 * H, True) == 0.10 and pct_for(10.0, 10.0, "1", RTH_OPEN + 3 * H, True) == 0.05
    assert pct_for(2.0, 2.0, "2", RTH_OPEN + 3 * H, True) == 0.20 and math.isclose(pct_for(0.5, 0.5, "2", RTH_OPEN + 3 * H, True), 0.30)   # lesser of $0.15 / 75%
    assert pct_for(10.0, 10.0, "2", t(15, 40), True) == 0.10                     # Tier 2 above $3: no closing doubling since Amendment 18
    assert pct_for(10.0, 3.0, "2", t(15, 40), True) == 0.20                      # a reference AT $3.00 doubles
    assert pct_for(10.0, 10.0, "1", t(15, 40), True) == 0.10                     # Tier 1 always doubles then
    assert pct_for(10.0, 10.0, "2", RTH_OPEN + 5 * MIN, True) == 0.10 and pct_for(10.0, 10.0, "2", RTH_OPEN + 5 * MIN, False) == 0.20   # the opening window existed before 2020-02-24
    assert pct_for(10.0, 10.0, "2", t(15, 40), False) == 0.20


def test_luld_bands_track_the_reference_with_one_percent_hysteresis(src):
    g = np.array([RTH_OPEN - 1000.0, RTH_OPEN + 40 * S, RTH_OPEN + 2 * H, RTH_CLOSE + 1000.0])
    lines = _run("luld_bands", src, g, {"tier": "2"})["lines"]
    assert np.isnan(lines["ref"][[0, 3]]).all() and np.isfinite(lines["ref"][1:3]).all()
    pc = CTX["prior_close"]
    for k in (1, 2):
        pct = (lines["upper"][k] / lines["ref"][k]) - 1
        assert math.isclose(pct, 0.10, rel_tol=1e-9) or math.isclose(pct, 0.20, rel_tol=1e-9)
        assert math.isclose(1 - lines["lower"][k] / lines["ref"][k], pct, rel_tol=1e-9)
    assert lines["ref"][1] == pc or abs(lines["ref"][1] / pc - 1) >= 0.01                # the reference moves only on a 1% change


def test_ordinary_plugins_run_on_every_session(src):
    g = np.linspace(-1.9 * DAY_MS, 0.99 * DAY_MS, 150)
    for k in ("flow_zscore", "roc_price", "print_gap", "atr_bars", "amihud_bars", "cost_noise", "microprice_tilt", "kalman_level", "kalman_trend", "kalman_innovation",
              "cusum_bars", "fracdiff_z", "volume_profile", "hvn_clearance", "trades_per_min"):
        r = _run(k, src, g, {"window": 20, "zwin": 20} if k == "fracdiff_z" else {})
        vals = np.concatenate([np.asarray(v, float) for v in r["lines"].values()])
        assert np.isfinite(vals).any(), k
    tpm = _run("trades_per_min", src, g, {"window_s": 60, "count": "distinct_10ms"})["v"]
    raw = _run("trades_per_min", src, g, {"window_s": 60, "count": "raw"})["v"]
    assert np.all(tpm[np.isfinite(tpm)] <= raw[np.isfinite(raw)] + 1e-9)


# ---------------------------------------------------------------- the heat map
def test_heat_map_output_is_validated_and_split_from_the_lines(src):
    ind = I.get("scale_space_map")
    assert ind.heatmap is not None and ind.spec()["heatmap"]["key"] == "map" and ind.spec()["outputs"][0]["style"] == "scale"
    p = ind.resolve({"lo_s": 2, "hi_s": 64, "rows": 6, "measure": "lograte", "blank": False})
    g = np.linspace(0.5 * H, 6 * H, 40)
    r = I.run(ind, src, g, p, clock_ms=None, context=CTX)
    h = r["heat"]["map"]
    assert "map" not in r["lines"] and set(r["lines"]) == {"floor"} and np.asarray(h["z"]).shape == (40, 6) and len(h["axis"]) == 6 and h["palette"] == "seq"
    f = src.feed(None, 0.0).trades
    for j, s in enumerate(np.geomspace(2, 64, 6)):
        want = np.log(f.kernel_rate(g, s * 1000.0, where="distinct", min_neff=0.0))
        np.testing.assert_allclose(np.asarray(h["z"], float)[:, j], np.round(want, 4), rtol=1e-9, equal_nan=True)
    cut = I.run(ind, src, g, p, clock_ms=3 * H, verify=True, context=CTX)
    assert cut["peek_free"] is True and np.asarray(cut["heat"]["map"]["z"]).shape[0] == int((g <= 3 * H).sum())
    bad = Indicator(id="hm_bad", name="x", compute=lambda f, gg, pp: {"a": np.zeros(len(gg)), "m": np.zeros((len(gg), 3))}, outputs=(Output("a"), Output("m")),
                    heatmap=HeatMap("m", lambda pp: np.arange(4.0), lambda pp: (0, 1, "seq", "x")))
    with pytest.raises(IndicatorError):
        bad.evaluate(src.feed(None, 0.0), g, {})
    first = Indicator(id="hm_first", name="x", compute=lambda f, gg, pp: np.zeros(len(gg)), outputs=(Output("m"),), heatmap=HeatMap("m", lambda pp: np.arange(3.0), lambda pp: (0, 1, "seq", "x")))
    assert any("first output" in x for x in first.problems())


def test_a_light_self_test_uses_the_declared_cheap_parameters():
    ind = I.get("scale_space_map")
    v = ST.variants(ind)
    assert len(v) == 1 and v[0]["lo_s"] == 4.0 and v[0]["rows"] == 6


def test_http_serves_event_context_and_heat_maps():
    from aiohttp.test_utils import TestClient, TestServer
    from Terminal.replay_terminal.server import make_app
    TK, DATE = "ABOS", "2023-05-05"

    async def body():
        async with TestClient(TestServer(make_app())) as cl:
            r = await (await cl.get(f"/api/indicator?id=gap_from_close&ticker={TK}&date={DATE}&t0=0&t1={DAY_MS}&n=200")).json()
            assert "error" not in r and any(v is not None for v in r["v"]), r          # the server supplied the stored prior close
            r = await (await cl.get(f"/api/indicator?id=scale_space_map&ticker={TK}&date={DATE}&t0=0&t1={DAY_MS}&n=120&p_rows=6&p_lo_s=2&p_hi_s=64&verify=1")).json()
            assert "error" not in r and r["peek_free"] is True
            h = r["heat"]["map"]
            assert len(h["z"]) == 120 and len(h["z"][0]) == 6 and len(h["axis"]) == 6 and h["vmin"] < h["vmax"] and "map" not in r["lines"]
            ctx_ids = ["epg_gate", "turnover", "retrace_from_high", "prior_close_lines", "luld_bands"]
            for k in ctx_ids:
                r = await (await cl.get(f"/api/indicator?id={k}&ticker={TK}&date={DATE}&t0=0&t1={DAY_MS}&n=150")).json()
                assert "error" not in r, (k, r)
    asyncio.run(body())
