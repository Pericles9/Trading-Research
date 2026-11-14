"""Overlays: what an indicator marks on the price chart (shaded stretches, crossing triangles), declared per plug-in and drawn from the values it already returned."""
import numpy as np
import pytest

from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.indicators import _selftest as ST
from Terminal.replay_terminal.indicators._feed import H
from Terminal.replay_terminal.indicators.base import Indicator, Output, Overlay


def test_declared_overlays_are_valid_and_reach_the_spec():
    declared = {i.id: i for i in I.all_indicators() if i.overlays}
    assert {"intensity_regime", "epg_gate", "cusum_bars", "rsi_bars", "retrace_from_high", "drawdown", "print_gap", "flow_zscore"} <= set(declared)
    for ind in declared.values():
        assert ind.problems() == [] and [o["output"] for o in ind.spec()["overlays"]] == [o.output for o in ind.overlays]
        assert {o.output for o in ind.overlays} <= {x.key for x in ind.outputs} and all(o.op in ("above", "below", "up", "down") for o in ind.overlays)


def test_the_scale_space_indicators_mark_nothing_on_the_chart():
    """D22 / D23 / D26: they are displays, not signals; a marker on the price would read as one."""
    for ind in I.all_indicators():
        if ind.id.startswith("scale_") or ind.id in ("adaptive_rate",):
            assert not ind.overlays, ind.id


def test_a_malformed_overlay_is_rejected():
    mk = lambda ov: Indicator(id="x_ov", name="x", compute=lambda f, g, p: g * 0.0, outputs=(Output("value", "v"),), overlays=ov)
    assert mk((Overlay("value", "up", 1.0, "ok"),)).problems() == []
    assert any("no such output" in m for m in mk((Overlay("nope", "up", 1.0),)).problems())
    assert any("op must be" in m for m in mk((Overlay("value", "sideways", 1.0),)).problems())
    assert any("finite" in m for m in mk((Overlay("value", "up", float("nan")),)).problems())
    assert any("colour" in m for m in mk((Overlay("value", "up", 1.0, "", "red"),)).problems())
    assert any("Overlay objects" in m for m in mk(("up",)).problems())


def test_run_returns_the_price_at_each_time_only_for_indicators_with_overlays():
    src = ST.synthetic()
    g = np.linspace(5.6 * H, 11 * H, 60)
    with_ov = I.run(I.get("rsi_bars"), src, g, {}, context=ST.CONTEXT)
    assert "px" in with_ov and len(with_ov["px"]) == len(g)
    last = src.feed(None, 0.0).trades.last("price", g)
    assert np.allclose(np.nan_to_num(with_ov["px"]), np.nan_to_num(np.round(last, 6)))
    assert "px" not in I.run(I.get("trades_per_min"), src, g, {}, context=ST.CONTEXT)
    # replay: still the price as of the clock, never after it
    cut = I.run(I.get("rsi_bars"), src, g, {}, clock_ms=8 * H, context=ST.CONTEXT)
    assert len(cut["px"]) == len(cut["t"]) and cut["t"].max() <= 8 * H


# ---------------------------------------------------------------- the volume profile (distribution + high-volume nodes) drawn on the chart
def test_profile_matches_a_brute_force_histogram_and_its_nodes():
    from Terminal.replay_terminal.indicators.volume_profile import profile_at
    src = ST.synthetic()
    ind = I.get("volume_profile")
    p = ind.resolve({})
    u = 9.0 * H
    feed = src.feed(None, 0.0)
    P = profile_at(feed, u, p)
    t, px, sz = np.asarray(feed.trades.t), np.asarray(feed.trades.price, float), np.asarray(feed.trades.size, float)
    m = (t >= 0.0) & (t <= u)
    w = p["bin_pct"] / 100.0
    b = np.floor(np.log(px[m]) / w).astype(int)
    ref = np.bincount(b - b.min(), weights=sz[m])
    assert np.allclose(P["vol"], ref) and P["total"] == pytest.approx(sz[m].sum()) and P["n_prints"] == int(m.sum())
    assert np.all(P["hi"] > P["lo"]) and np.allclose(P["hi"][:-1], P["lo"][1:])                     # contiguous log-price bins
    thr = np.percentile(ref[ref > 0], 100 - p["hvn_top"])
    assert np.array_equal(P["hvn"].astype(bool), (ref >= thr) & (ref > 0))
    assert P["poc"] == int(np.argmax(ref)) and P["lo"][P["poc"]] <= P["poc_price"] <= P["hi"][P["poc"]]
    for nd in P["nodes"]:                                                                            # every node lies on high-volume bins and between its edges
        assert nd["lo"] < nd["price"] < nd["hi"] and nd["vol"] > 0
    assert sum(nd["vol"] for nd in P["nodes"]) >= ref[P["hvn"].astype(bool)].sum() - 1e-6          # nodes cover every high-volume bin (merged ones add the gap bin)
    assert len(P["nodes"]) <= int(P["hvn"].sum())


def test_profile_spans_halts_and_the_empty_cases():
    from Terminal.replay_terminal.indicators.volume_profile import profile_at
    src = ST.synthetic()
    ind = I.get("volume_profile")
    base = ind.resolve({})
    feed = src.feed(None, 0.0)
    whole, rth = profile_at(feed, 11 * H, base), profile_at(feed, 11 * H, {**base, "span": "rth"})
    assert rth["total"] < whole["total"] and rth["n_prints"] < whole["n_prints"]
    last30 = profile_at(feed, 11 * H, {**base, "span": "30"})
    assert last30["total"] < rth["total"]
    assert profile_at(ST.synthetic(rows=False).feed(None, 0.0), 11 * H, base) is None
    assert profile_at(feed, 30 * H, base) is None                                                    # a time in a session that is not loaded
    hs = ST.synthetic(halts=True)
    assert profile_at(hs.feed(None, 0.0), 11 * H, base)["n_prints"] < whole["n_prints"]               # the halted rows are not in it


def test_run_carries_the_profile_cut_at_the_clock_and_it_is_peek_free():
    src = ST.synthetic()
    g = np.linspace(5.6 * H, 11 * H, 60)
    r = I.run(I.get("volume_profile"), src, g, {}, clock_ms=8 * H, context=ST.CONTEXT, verify=True)
    assert r["peek_free"] is True and r["profile"]["as_of_ms"] == pytest.approx(r["t"][-1]) and r["t"][-1] <= 8 * H
    assert I.run(I.get("trades_per_min"), src, g, {}, context=ST.CONTEXT).get("profile") is None
    assert I.get("volume_profile").spec()["profile"] is True and I.get("vwap").spec()["profile"] is False
