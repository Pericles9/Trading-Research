"""moon_fade: short a premarket gapper into the regular open. At the first decision point at or after open_s seconds past 09:30, if the last price is at least
pc_min % above the prior close (so the +30% selection is already met, free of hindsight) and the day's high so far (from 04:00) is at least hi_min % above it,
sell short at the bid; cover after hold_s, at 15:55, or on an optional stop on the ask. One trade per event."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="moon_fade_open", name="moon_fade: open short of a premarket gapper", category="Agent",
          params=(Number("pc_min", "Last vs prior close at least (%)", 35, min=0, max=1000),
                  Number("hi_min", "Day high so far vs prior close at least (%)", 50, min=0, max=2000),
                  Number("price_min", "Last price at least ($)", 1.0, min=0.0, max=1000),
                  Int("open_s", "Seconds after 09:30 to act", 5, min=0, max=3600),
                  Int("hold_s", "Max hold (s)", 1800, min=30, max=30000),
                  Number("stop_bp", "Stop on the ask (bp above entry); 0 = none", 0, min=0, max=20000)),
          settings={"session": "rth", "step_s": 5},
          anchors=("prior close (the +30% selection gate and the size of the premarket gap being faded)", "the regular open (09:30: the moment premarket gappers meet the full market)"))
def signals(ctx, p):
    """Short once, at the first point at or after 09:30 + open_s, when the gap and the premarket high clear their floors."""
    pc = ctx.value("moon_fade_state.pc_gain")
    hi = ctx.value("moon_fade_state.hi_gain")
    px = ctx.value("price")
    t0 = 5.5 + p["open_s"] / 3600.0
    win = (ctx.tod >= t0) & (ctx.tod < t0 + 60.0 / 3600.0)
    ok = win & ctx.rth() & ~ctx.halted() & (pc >= p["pc_min"]) & (hi >= p["hi_min"]) & (px >= p["price_min"])
    ex = Exits(stop_bp=(p["stop_bp"] if p["stop_bp"] > 0 else None), max_hold_s=p["hold_s"], flat_at="15:55")
    return Plan(enter=ok, exits=ex, size=Size(notional=5000), side="short", max_trades=1)
