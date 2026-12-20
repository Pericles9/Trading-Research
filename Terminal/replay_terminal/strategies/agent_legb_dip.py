"""Family B: dip-and-turn in the scanner's dominant name. Long the next leg after a pullback in a name that already holds a large share of
panel attention (attention multiple >= mult_min), once the regular-hours high is already +30% over the prior close (selection-clean), the price
sits dip_min..30% below that high, and the mid turns up (15 s log return >= 0.3% while the 5 min return is still negative). Common gate: market-wide
panel floor, own $/min floor, spread cap, ask depth covers the order, no halt, entries 09:35-15:30. Exits: stop, max hold, structure broken
(more than 35% below the RTH high), flat 15:50."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_legb_dip", name="Leg B: dip-and-turn in the dominant name (agent)", category="Agent",
          params=(Number("dip_min", "Enter: at least this % below the RTH high", 5.0, min=0.0, max=30.0),
                  Number("mult_min", "Enter: attention multiple (x equal share, 5 min) at least", 3.0, min=0.0, max=100.0),
                  Number("stop_bp", "Stop below entry, bp", 500.0, min=10.0, max=5000.0),
                  Int("hold_s", "Max hold, s", 1800, min=30, max=14400)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",
                   "the prior session's regular-hours panel $/min (market-wide attention floor)",
                   "the regular-hours high and VWAP since 09:30"))
def signals(ctx, p):
    """Long on an up-turn after a 5-30% pullback from the RTH high in a name holding a dominant share of panel attention."""
    notional = 5000.0
    gap = ctx.value("agent_rth_state.rth_gap")
    dd = ctx.value("agent_rth_state.dd")
    mult = ctx.value("agent_attention.mult")
    panel_rel = ctx.value("agent_attention.panel_rel")
    own = ctx.value("agent_attention.own_dpm")
    spread = ctx.value("spread_tw{window_s=60}")
    depth = ctx.value("touch_depth.ask{log=false}")
    r15 = ctx.value("ret(mid, 15)")
    r300 = ctx.value("ret(mid, 300)")
    tod = np.asarray(ctx.tod)

    window = (tod >= 5.0 + 35.0 / 60.0) & (tod <= 11.5)
    gate = ((gap >= 30) & (panel_rel >= 0.1) & (own >= 50000) & (spread <= 100)
            & (depth >= notional) & ~ctx.halted() & window)
    dominant = mult >= p["mult_min"]
    pullback = (dd >= -30) & (dd <= -p["dip_min"])
    turn = (r15 >= 0.003) & (r300 < 0)
    enter = gate & dominant & pullback & turn

    ex = dd < -35
    exits = Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50")
    return Plan(enter=enter, exit=ex, exits=exits, size=Size(notional=notional),
                min_gap_s=300, max_trades=3)
