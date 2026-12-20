"""Acceptance tests 1 and 2 (PLAN_chart_engine.md): LOD aggregates equal brute force; the clock never leaks."""
import numpy as np
import pandas as pd
import pytest
from Terminal.replay_terminal import lod
from Terminal.replay_terminal.day_store import NS

DAYS = [("ABOS", "2023-05-05"), ("GME", "2021-01-28"), ("CYCN", "2024-07-17")]
rng = np.random.default_rng(7)


def ranges(day, k=6):
    ts = day.trades.cols["ts"]
    out = [(day.t0400, day.t2000)]
    for _ in range(k):
        a = int(rng.integers(ts[0], ts[-1])); span = int(10 ** rng.uniform(6, 10.5))
        out.append((a, min(a + span, day.t2000)))
    return out


@pytest.mark.parametrize("tk,date", DAYS)
def test_trade_aggregates_equal_bruteforce(store, tk, date):
    d = store.get(tk, date); c = d.trades.cols
    side = lod.classify_side(d)
    for t0, t1 in ranges(d):
        h, a = lod.trades_view(d, t0, t1, nbins=600, raw_budget=0, force="agg")
        if h["n_in_view"] == 0:
            continue
        m = (c["ts"] >= t0) & (c["ts"] <= t1)
        df = pd.DataFrame({"b": (c["ts"][m] - d.t0400) // h["bin_ns"], "p": c["price"][m], "s": c["size"][m].astype(float),
                           "buy": np.where(side[m] > 0, c["size"][m], 0.0), "sell": np.where(side[m] < 0, c["size"][m], 0.0)})
        g = df.groupby("b", sort=True)
        exp = pd.DataFrame({"first": g.p.first(), "last": g.p.last(), "lo": g.p.min(), "hi": g.p.max(), "n": g.p.size(),
                            "vol": g.s.sum(), "vbuy": g.buy.sum(), "vsell": g.sell.sum()})
        assert list(a["bin"]) == list(exp.index)
        for col in exp.columns:
            np.testing.assert_allclose(a[col], exp[col].to_numpy(), err_msg=f"{tk} {col}")
        assert int(a["n"].sum()) == h["n_in_view"] == int(m.sum())


@pytest.mark.parametrize("tk,date", DAYS)
def test_raw_matches_slice_and_edges_inclusive(store, tk, date):
    d = store.get(tk, date); ts = d.trades.cols["ts"]
    t0, t1 = int(ts[len(ts) // 3]), int(ts[len(ts) // 3 + 50])        # both endpoints are real prints -> included
    h, a = lod.trades_view(d, t0, t1)
    assert h["mode"] == "raw" and h["n"] == len(a["t"]) == int(((ts >= t0) & (ts <= t1)).sum())
    back = d.t0400 + np.rint(a["t"] * 1e6).astype(np.int64)            # ms float round-trips to the exact ns
    assert (back == ts[(ts >= t0) & (ts <= t1)]).all()


@pytest.mark.parametrize("tk,date", DAYS)
def test_mode_switch_conserves_count(store, tk, date):
    d = store.get(tk, date)
    h_raw, _ = lod.trades_view(d, d.t0400, d.t2000, raw_budget=10**9)
    h_agg, a = lod.trades_view(d, d.t0400, d.t2000, raw_budget=0)
    assert h_raw["n_in_view"] == h_agg["n_in_view"] == int(a["n"].sum()) == d.trades.n


def test_bins_are_on_a_fixed_grid(store):
    d = store.get("GME", "2021-01-28")
    h1, a1 = lod.trades_view(d, d.t0400 + 1 * 3600 * NS, d.t0400 + 5 * 3600 * NS, nbins=800, raw_budget=0)
    h2, a2 = lod.trades_view(d, d.t0400 + 2 * 3600 * NS, d.t0400 + 6 * 3600 * NS, nbins=800, raw_budget=0)
    assert h1["bin_ns"] == h2["bin_ns"]                                 # panning keeps bin width and alignment
    common = np.intersect1d(a1["bin"], a2["bin"])[2:-2]                 # skip partial edge bins
    for col in ("first", "last", "lo", "hi", "n", "vol"):
        np.testing.assert_allclose(a1[col][np.isin(a1["bin"], common)], a2[col][np.isin(a2["bin"], common)])


@pytest.mark.parametrize("tk,date", DAYS)
def test_clock_never_leaks(store, tk, date):
    d = store.get(tk, date); ts = d.trades.cols["ts"]
    clock = int(ts[int(len(ts) * 0.4)])
    for force in ("raw", "agg"):
        h, a = lod.trades_view(d, d.t0400, d.t2000, clock_ns=clock, force=force)
        assert h["t1"] == clock
        if force == "raw":
            assert d.t0400 + int(np.rint(a["t"].max() * 1e6)) <= clock
        else:
            assert int(a["n"].sum()) == int((ts <= clock).sum())
            # the max over the response equals the max over ticks <= clock, not the day's max
            assert a["hi"].max() == d.trades.cols["price"][ts <= clock].max()
    hb, b = lod.bars_view(d, d.t0400, d.t2000, 60, clock_ns=clock)
    assert b["h"].max() == d.trades.cols["price"][ts <= clock].max()
    assert int(b["n"].sum()) == int((ts <= clock).sum())
    hq, q = lod.quotes_view(d, d.t0400, d.t2000, clock_ns=clock, raw_budget=10**9)
    if d.quotes.n:
        assert d.t0400 + int(np.rint(q["t"].max() * 1e6)) <= clock


@pytest.mark.parametrize("sec", [1, 10, 60, 300])
def test_bars_equal_bruteforce(store, sec):
    d = store.get("ABOS", "2023-05-05"); c = d.trades.cols
    h, b = lod.bars_view(d, d.t0400, d.t2000, sec)
    df = pd.DataFrame({"b": (c["ts"] - d.t0400) // (h["effective_seconds"] * NS), "p": c["price"], "s": c["size"].astype(float)})
    g = df.groupby("b")
    assert list(b["bar"]) == list(g.size().index)
    np.testing.assert_allclose(b["o"], g.p.first()); np.testing.assert_allclose(b["c"], g.p.last())
    np.testing.assert_allclose(b["h"], g.p.max()); np.testing.assert_allclose(b["l"], g.p.min())
    np.testing.assert_allclose(b["v"], g.s.sum())


def test_quote_aggregate_last_and_carry(store):
    d = store.get("GME", "2021-01-28"); q = d.quotes.cols
    t0 = d.t0400 + 6 * 3600 * NS; t1 = d.t0400 + 9 * 3600 * NS
    h, a = lod.quotes_view(d, t0, t1, nbins=500, raw_budget=0)
    m = (q["ts"] >= t0) & (q["ts"] <= t1)
    assert int(a["n"].sum()) == int(m.sum())
    prev = np.searchsorted(q["ts"], t0, "left") - 1
    assert h["carry"]["bid"] == float(q["bid"][prev])


def test_pack_roundtrip():
    arrs = {"a": np.arange(5, dtype=np.float64), "b": np.arange(3, dtype=np.uint8), "c": np.arange(4, dtype=np.int16)}
    h, out = lod.unpack(lod.pack({"x": 1}, arrs))
    assert h["x"] == 1 and all((out[k] == arrs[k]).all() and out[k].dtype == arrs[k].dtype for k in arrs)
    assert all(h["columns"][i]["offset"] % 8 == 0 for i in range(3))


def test_nearest_prints_respects_clock(store):
    d = store.get("ABOS", "2023-05-05"); ts = d.trades.cols["ts"]
    clock = int(ts[100])
    r = lod.nearest_prints(d, int(ts[500]), 3, clock_ns=clock)
    assert r and max(x["ts_ns"] for x in r) <= clock


def test_quote_spread_aggregates(store):
    d = store.get("GME", "2021-01-28"); q = d.quotes.cols
    t0 = d.t0400 + 6 * 3600 * NS; t1 = d.t0400 + 9 * 3600 * NS
    h, a = lod.quotes_view(d, t0, t1, nbins=500, raw_budget=0)
    m = (q["ts"] >= t0) & (q["ts"] <= t1)
    valid = m & (q["bid"] > 0) & (q["ask"] > 0) & (q["ask"] >= q["bid"])
    df = pd.DataFrame({"b": (q["ts"] - d.t0400) // h["bin_ns"], "s": np.where(valid, q["ask"] - q["bid"], np.nan)})[m]
    g = df.groupby("b")
    np.testing.assert_allclose(a["spr_lo"], g.s.min().to_numpy(), equal_nan=True)
    np.testing.assert_allclose(a["spr_hi"], g.s.max().to_numpy(), equal_nan=True)


# ---------------------------------------------------------------- quote age + replay state (Stage 2)
from Terminal.replay_terminal import replay


def test_quote_age_matches_bruteforce(store):
    d = store.get("ABOS", "2023-05-05"); c = d.trades.cols; q = d.quotes.cols
    side, qage = lod.quote_context(d)
    for i in np.random.default_rng(3).integers(0, d.trades.n, 200):
        j = np.searchsorted(q["ts"], c["ts"][i], "right") - 1
        if j < 0:
            assert np.isnan(qage[i])
        else:
            assert np.isclose(qage[i], (c["ts"][i] - q["ts"][j]) / 1e6, rtol=1e-6, atol=1e-3)   # float32 storage
    assert (qage[~np.isnan(qage)] >= 0).all()                                      # a quote never post-dates its print


def test_raw_trades_ship_qage(store):
    d = store.get("ABOS", "2023-05-05")
    h, a = lod.trades_view(d, d.t0400, d.t2000)
    assert "qage" in a and len(a["qage"]) == len(a["t"])


def test_state_at_is_clipped_at_the_clock(store):
    d = store.get("GME", "2021-01-28"); ts = d.trades.cols["ts"]
    clock = int(ts[len(ts) // 3])
    s = replay.state_at(d, clock, 40)
    assert all(t["t_ms"] * 1e6 + d.t0400 <= clock for t in s["tape"])
    assert s["n_prints"] == int((ts <= clock).sum())
    assert s["quote"]["age_ms"] >= 0 and s["quote"]["ts_ms"] * 1e6 + d.t0400 <= clock
    assert s["volume"] == int(d.trades.cols["size"][ts <= clock].sum())


def test_quote_at_before_first_quote_is_none(store):
    d = store.get("GME", "2021-01-28")
    assert replay.quote_at(d, int(d.quotes.cols["ts"][0]) - 1) is None


def test_step_print_directions(store):
    d = store.get("ABOS", "2023-05-05"); ts = d.trades.cols["ts"]
    t = int(ts[100])
    assert replay.step_print(d, t, +1) == (int(ts[101]) - d.t0400) / 1e6
    assert replay.step_print(d, t, -1) == (int(ts[99]) - d.t0400) / 1e6
    assert replay.step_print(d, int(ts[-1]), +1) is None


def test_quote_age_bins_match_bruteforce_including_empty_bins(store):
    d = store.get("ABOS", "2023-05-05"); q = d.quotes.cols; ts = q["ts"]
    t0 = d.t0400 + int(4.2 * 3600 * NS); t1 = d.t0400 + int(5.5 * 3600 * NS)
    h, a = lod.quotes_view(d, t0, t1, nbins=700, raw_budget=0)
    w = h["bin_ns"]; b0 = h["bin0"]
    assert len(a["age_max"]) >= (t1 - t0) // w                      # dense: one value per bin, empty bins included
    nempty = 0
    for j in range(len(a["age_max"])):
        lo = d.t0400 + (b0 + j) * w; hi = min(lo + w, t1)
        i_in = np.flatnonzero((ts >= max(lo, t0)) & (ts < lo + w) & (ts <= t1))
        cands = []
        for i in i_in:
            if i >= 1:
                cands.append((ts[i] - ts[i - 1]) / 1e6)
        prev = np.searchsorted(ts, hi, "right") - 1
        if prev >= 0:
            cands.append((hi - ts[prev]) / 1e6)
        exp = max(cands) if cands else np.nan
        if len(i_in) == 0:
            nempty += 1
        assert np.isclose(a["age_max"][j], exp, rtol=1e-5, atol=1e-3, equal_nan=True), (j, a["age_max"][j], exp)
    assert nempty > 0, "the test window should contain empty bins (that is the point)"


def test_quote_age_bins_never_use_quotes_after_the_clock(store):
    d = store.get("ABOS", "2023-05-05"); ts = d.quotes.cols["ts"]
    clock = int(ts[len(ts) // 2]) + 7 * NS
    h, a = lod.quotes_view(d, d.t0400 + 4 * 3600 * NS, d.t2000, nbins=700, raw_budget=0, clock_ns=clock)
    last_bin = h["bin0"] + len(a["age_max"]) - 1
    # no age in the response can exceed the time from the first quote of the day to the clock
    assert np.nanmax(a["age_max"]) <= (clock - ts[0]) / 1e6 + 1e-3
    assert (h["bin0"] + len(a["age_max"])) * h["bin_ns"] + d.t0400 >= clock               # the last bin holds the clock
