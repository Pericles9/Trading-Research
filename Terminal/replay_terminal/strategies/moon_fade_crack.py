"""moon_fade: short the first crack of a big gapper. Once the regular-hours high is at least gap_min % above the prior close, sell short the first time the last
price is dd_min % below that high (one trade per event); cover after max_hold_s, at flat_at, or on an optional wide stop on the ask. Designed on the 2020-22
legs_dev_2022 screen (research/moonshot/moon_fade/s05_legs_refine.py): first trigger only; re-entries carried nothing."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="moon_fade_crack", name="moon_fade: first-crack short of a big gapper", category="Agent",
          params=(Number("gap_min", "RTH high vs prior close at least (%)", 60, min=10, max=1000),
                  Number("dd_min", "Last at least this far below the RTH high (%)", 10, min=1, max=60),
                  Number("price_min", "Last price at least ($)", 1.0, min=0.0, max=1000),
                  Number("hod_age_max", "RTH high raised within (s); 0 = any", 0, min=0, max=30000),
                  Int("hold_s", "Max hold (s)", 1800, min=30, max=30000),
                  Number("stop_bp", "Stop on the ask (bp above entry); 0 = none", 0, min=0, max=20000)),
          settings={"session": "rth", "step_s": 5},
          anchors=("RTH high vs the prior close (the selection gate of a +30% day; the size of the run being faded)",))
def signals(ctx, p):
    """Short at the first point where the RTH high is >= gap_min % over the prior close and the last price is >= dd_min % below it."""
    gap = ctx.value("agent_rth_state.rth_gap")
    dd = ctx.value("agent_rth_state.dd")
    age = ctx.value("agent_rth_state.since_hod_s")
    px = ctx.value("price")
    ok = ctx.rth() & ~ctx.halted() & (gap >= p["gap_min"]) & (dd <= -p["dd_min"]) & (px >= p["price_min"])
    if p["hod_age_max"] > 0:
        ok = ok & (age <= p["hod_age_max"])
    ex = Exits(stop_bp=(p["stop_bp"] if p["stop_bp"] > 0 else None), max_hold_s=p["hold_s"], flat_at="15:55")
    return Plan(enter=ok, exits=ex, size=Size(notional=5000), side="short", max_trades=1)
