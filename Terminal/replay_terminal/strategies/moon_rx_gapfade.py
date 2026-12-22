"""moon_rx gap fade (SHORT): short the open of a name that opened at least gap_min % above its prior close, cover by 15:55.
Discovery screen (2020-22, minute paths, research/moonshot/moon_rx/screen4.py): short return to the close rises with the opening gap."""
from Terminal.replay_terminal.backtest.strategy import Exits, Number, Plan, Size, strategy


@strategy(id="moon_rx_gapfade", name="moon_rx: gap fade short (open gap >= X%, hold to 15:55)", category="Agent",
          params=(Number("gap_min", "Open gap at least (%)", 60.0, min=0.0, max=1000.0),
                  Number("gap_max", "Open gap below (%)", 100000.0, min=0.0, max=100000.0),
                  Number("enter_from_min", "Enter from (minutes after 09:30)", 1.0, min=0.0, max=300.0),
                  Number("enter_to_min", "Enter until (minutes after 09:30)", 15.0, min=0.0, max=390.0),
                  Number("stop_bp", "Stop: ask rises this far above entry (bp, 0 = none)", 0.0, min=0.0, max=100000.0),
                  Number("target_bp", "Target: ask falls this far below entry (bp, 0 = none)", 0.0, min=0.0, max=9900.0),
                  Number("hold_min", "Max hold (minutes, 0 = to flat_at)", 0.0, min=0.0, max=390.0),
                  Number("notional", "Size ($ per trade)", 2000.0, min=100.0, max=1e6)),
          anchors=("session open (09:30 ET): the opening gap is the first regular-hours print against the prior close",
                   "prior close: the selection reference of the archive (+30% events)"),
          settings={"session": "rth", "step_s": 5})
def signals(ctx, p):
    """Enter short once per event inside the entry window when the open gap qualifies; exits by stop / target / hold / 15:55."""
    gap = ctx.value("moon_rx_ctx.open_gap")
    mins = ctx.value("moon_rx_ctx.mins_open")
    enter = ctx.rth() & ~ctx.halted() & (gap >= p["gap_min"]) & (gap < p["gap_max"]) & (mins >= p["enter_from_min"]) & (mins < p["enter_to_min"])
    ex = Exits(stop_bp=p["stop_bp"] or None, target_bp=p["target_bp"] or None,
               max_hold_s=(p["hold_min"] * 60.0) or None, flat_at="15:55")
    return Plan(enter=enter, exits=ex, size=Size(notional=p["notional"]), max_trades=1, side="short")
