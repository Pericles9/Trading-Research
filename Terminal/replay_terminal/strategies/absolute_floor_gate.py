"""Ported strategy: the relative-momentum v2 absolute floor in front of the EPG entry (research/relative_momentum_v2), long only.

SOURCE. `research/relative_momentum_v2/common.py` (`absolute_floor`, `price_filter`, the threshold derivation) and `config/relative_momentum_v2.json` (window 600 s; the reference rungs).
Entry: the gap-gated first EPG window (as in v1-T0) at a moment when the tape passes the floor over the trailing `window_s`: at least `min_prints` prints, at least `intended_size / 0.05` dollars traded
(5 % participation cap), at least `min_quotes` NBBO updates, mean spread no wider than `max_spread_bp`, displayed depth at least `min_depth_usd`, and (optional price filter, reported on its own in the
research) a last price of at least $0.02512 x 10000 / `max_cost_bp`. Exit: the gate closes.

NOT PORTED, and why. The floor's venue count (at least 2 executing venues) needs exchange ids, which the 2025 tape does not carry. The research took MEDIAN spread and depth over the window; here the spread is
the window mean and the depth is the latest quote's (displayed size x price, not multiplied by the research's round-lot census, so it reads low). The ranker and the cross-section (v0 gate 2: the highest score among
concurrently live candidates) and v1's gate 1 (a percentile over all earlier candidates, pooled across events) are state across EVENTS: a single-event plan cannot express them, so they are not here."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, Toggle, strategy


def _on(a):
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


def _closed(a):
    a = np.asarray(a, dtype=float)
    out = np.zeros(a.size, dtype=bool)
    m = np.isfinite(a)
    out[m] = a[m] < 0.5
    return out


@strategy(id="absolute_floor_gate", name="Absolute floor before EPG entry (long)", category="Ported: research/relative_momentum_v2",
          params=(Int("window_s", "Floor window (s)", 600, min=60, max=3600), Int("min_prints", "Floor: prints at least", 50, min=1, max=5000), Int("min_quotes", "Floor: NBBO updates at least", 25, min=1, max=5000),
                  Number("max_spread_bp", "Floor: spread no wider than (bp)", 1000, min=10, max=10000), Number("min_depth_usd", "Floor: depth at the touch at least ($)", 100, min=0, max=1e6),
                  Number("intended_size_usd", "Intended size for the notional floor ($, / 0.05)", 1250, min=100, max=1e6),
                  Toggle("price_filter", "Price filter: last price at least 0.02512 x 10000 / cost bp", True), Number("max_cost_bp", "Price filter: max per-share cost (bp)", 100, min=10, max=1000),
                  Number("p_open", "Gate opens at ratio", 0.65, min=0.1, max=1.0), Number("p_close", "Gate closes below ratio", 0.30, min=0.0, max=0.95),
                  Number("gap_pct", "Gap gate: move from the prior close at least (%)", 30, min=1, max=500), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("move from the prior close (the gap gate)", "the scanner's +30% crossing (the gate's anchor)"))
def signals(ctx, p):
    """Long at the first EPG window of a +30% name, only when the tape over the last window_s passes the absolute floor; leave when the window closes."""
    w = int(p["window_s"])
    per = w / 60.0
    gate = ctx.ind("epg_gate", "gate", p_open=p["p_open"], p_close=p["p_close"])
    on = _on(gate)
    prev = np.concatenate(([False], on[:-1]))
    first_window = np.cumsum(on & ~prev) <= 1
    gap = np.nan_to_num(ctx.ind("gap_from_close"), nan=-1e9) >= p["gap_pct"]
    nan = lambda a, v: np.nan_to_num(np.asarray(a, dtype=float), nan=v)       # noqa: E731  (blank fails a "must be at least" and a "must be at most" alike)
    prints = nan(ctx.ind("trades_per_min", window_s=w), -1.0) * per
    dollars = nan(ctx.ind("dollar_volume", window_s=w), -1.0) * per
    quotes = nan(ctx.ind("quote_refresh", unit="min", window_min=per, count="update"), -1.0) * per
    spread = nan(ctx.ind("spread_roll", window_s=w), 1e18)
    depth = nan(ctx.ind("touch_depth", "bid", log=False), -1.0) + nan(ctx.ind("touch_depth", "ask", log=False), -1.0)
    floor = ((prints >= p["min_prints"]) & (dollars >= p["intended_size_usd"] / 0.05) & (quotes >= p["min_quotes"]) & (spread <= p["max_spread_bp"]) & (depth >= p["min_depth_usd"]))
    if p["price_filter"]:
        floor &= nan(ctx.value("price"), -1.0) >= 0.02512 * 10000.0 / p["max_cost_bp"]
    return Plan(enter=on & first_window & gap & floor & ~ctx.halted(), exit=_closed(gate), exits=Exits(), size=Size(notional=p["notional"]), max_trades=1)
