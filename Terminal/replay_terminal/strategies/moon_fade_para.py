"""moon_fade: short a parabolic leg. Once the RTH high is at least gap_min % over the prior close, sell short the first time the mid has risen at least
r_min (fraction) over the last win_s seconds, or the last price is at least vwap_min % above the RTH VWAP (0 = off); cover after hold_s, at 15:55 or on an
optional stop on the ask. One trade per event (first trigger only)."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="moon_fade_para", name="moon_fade: parabolic-leg short", category="Agent",
          params=(Number("gap_min", "RTH high vs prior close at least (%)", 40, min=10, max=1000),
                  Number("r_min", "Mid rise over the last 300 s at least (fraction); 0 = off", 0.15, min=0, max=5),
                  Number("vwap_min", "Last vs RTH VWAP at least (%); 0 = off", 0, min=0, max=500),
                  Number("price_min", "Last price at least ($)", 1.0, min=0.0, max=1000),
                  Int("hold_s", "Max hold (s)", 1800, min=30, max=30000),
                  Number("stop_bp", "Stop on the ask (bp above entry); 0 = none", 0, min=0, max=20000)),
          settings={"session": "rth", "step_s": 5},
          anchors=("RTH high vs the prior close (the selection gate of a +30% day)", "RTH VWAP (session-anchored mean price: the extension being faded)"))
def signals(ctx, p):
    """Short at the first point where the run is parabolic (300 s mid rise) or extended above RTH VWAP, after the gap gate."""
    gap = ctx.value("agent_rth_state.rth_gap")
    vw = ctx.value("agent_rth_state.vwap_dist")
    r = ctx.value("ret(mid, 300)")
    px = ctx.value("price")
    trig = (r >= p["r_min"]) if p["r_min"] > 0 else (vw >= p["vwap_min"])
    if p["r_min"] > 0 and p["vwap_min"] > 0:
        trig = trig & (vw >= p["vwap_min"])
    ok = ctx.rth() & ~ctx.halted() & (gap >= p["gap_min"]) & trig & (px >= p["price_min"])
    ex = Exits(stop_bp=(p["stop_bp"] if p["stop_bp"] > 0 else None), max_hold_s=p["hold_s"], flat_at="15:55")
    return Plan(enter=ok, exits=ex, size=Size(notional=5000), side="short", max_trades=1)
