"""Ported strategy: Scanner x VWAP v1 (scanner-epg-momentum live strategy `scanner_vwap`), long only.

SOURCE. `scanner-epg-momentum/live/strategy.json` (`scanner_vwap` block, marked HEURISTIC / UNVALIDATED by its own authors) and `live/signals/scanner_vwap.py`.
Armed once the name has cleared the scanner's gap (+30 % from the prior close) and the setup filter qualifies it. Entry: the first one-minute bar close strictly above the running VWAP.
Exit: a bar close below the VWAP (`bar_close`), or any print below it (`tick`, the live setting), or a hard stop `hard_stop_pct` below the entry. One shot per session.
The VWAP restarts at 09:30 (the live `per_bucket` anchor: pre-market and regular hours are separate buckets) or runs from 04:00 (`session`).

NOT PORTED. The live order logic (marketable limits, the 5 s cancel, the dead-man switch). The decision grid is `step_s` (5 s); bar closes are the grid points on a whole minute."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Number, Plan, Size, strategy
from Terminal.replay_terminal.indicators._feed import RTH_OPEN


def _on(a):
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


@strategy(id="scanner_vwap", name="Scanner x VWAP v1 (long)", category="Ported: scanner-epg-momentum",
          params=(Number("gap_pct", "Scanner gap: move from the prior close at least (%)", 30, min=1, max=500), Choice("anchor", "VWAP anchor", "per_bucket", [("per_bucket", "restarts at 09:30"), ("session", "from 04:00")]),
                  Choice("exit_mode", "Exit below the VWAP on", "tick", [("tick", "any print (live setting)"), ("bar_close", "a one-minute bar close")]),
                  Number("hard_stop_pct", "Hard stop (% below entry)", 12, min=0.5, max=50), Choice("sf_gate", "Setup filter gate", "on", [("on", "required (live setting)"), ("off", "not required")]),
                  Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("move from the prior close (the scanner gap)", "VWAP anchored at 04:00 or 09:30"))
def signals(ctx, p):
    """Long at the first minute close above the VWAP after the scanner hit and the setup filter; leave below the VWAP or on the hard stop; once per event."""
    price = ctx.value("price")
    v_pre, v_rth = ctx.ind("vwap", start="premarket"), ctx.ind("vwap", start="rth")
    vw = np.where(ctx.g >= RTH_OPEN, v_rth, v_pre) if p["anchor"] == "per_bucket" else v_pre
    bar = np.isclose(np.mod(ctx.u, 60_000.0), 0.0)
    hit = np.maximum.accumulate(np.nan_to_num(ctx.ind("gap_from_close"), nan=-1e9) >= p["gap_pct"])      # latched: the scanner has seen it
    armed = hit & (_on(ctx.ind("setup_filter", "qualified")) if p["sf_gate"] == "on" else True)
    with np.errstate(invalid="ignore"):
        above, below = price > vw, price < vw
    below = below & bar if p["exit_mode"] == "bar_close" else below
    return Plan(enter=armed & above & bar & ~ctx.halted(), exit=below, exits=Exits(stop_bp=p["hard_stop_pct"] * 100.0), size=Size(notional=p["notional"]), max_trades=1)
