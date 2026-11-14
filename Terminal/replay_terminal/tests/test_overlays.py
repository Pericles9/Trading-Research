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
