"""Family C, VWAP reclaim (long): a scanner name that has already met the +30% selection rule in regular hours, whose mid spent the last two minutes on average
at least dip_pct below its regular-hours VWAP, and is now back above the VWAP with prints accelerating and attention present. Common gate (identical across
families): 09:35-15:30 entries, rth_gap >= 30, panel/own $ floors, spread cap, ask depth covers the order, no halt. Exit on stop, time, or a fall back
under the VWAP."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_legc_vwap", name="Family C: VWAP reclaim with participation (agent)", category="Agent",
          params=(Number("dip_pct", "Was below VWAP: 120 s mean vwap_dist at most -this, %", 1.0, min=0.0, max=50.0),
                  Number("stop_bp", "Stop below entry, bp", 400.0, min=10.0, max=5000.0),
                  Int("hold_s", "Max hold, s", 1800, min=30, max=14400),
                  Number("mult_min", "Attention multiple at least", 1.0, min=0.0, max=100.0)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",
                   "the prior session's regular-hours panel $/min (market-wide attention floor)",
                   "the regular-hours high and VWAP since 09:30"))
def signals(ctx, p):
    """VWAP reclaim after a dip under it, with print acceleration and attention, under the common gate; exit on stop / time / back under VWAP."""
    notional = 5000.0
    tod = ctx.tod
    window = (tod >= 5.0 + 35.0 / 60.0) & (tod <= 11.5)
    gate = (window
            & (ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.panel_rel") >= 0.1)
            & (ctx.value("agent_attention.own_dpm") >= 50000)
            & (ctx.value("spread_tw{window_s=60}") <= 100)
            & (ctx.value("touch_depth.ask{log=false}") >= notional)
            & ~ctx.halted())
    vd = ctx.value("agent_rth_state.vwap_dist")
    vd_roll = ctx.value("roll(agent_rth_state.vwap_dist, 120)")
    tacc = ctx.value("agent_attention_flow.tpm_accel")
    mult = ctx.value("agent_attention.mult")
    sig = (vd_roll <= -p["dip_pct"]) & (vd >= 0.2) & (tacc >= 0) & (mult >= p["mult_min"])
    enter = gate & sig
    ex = vd < -0.5
    exits = Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50")
    return Plan(enter=enter, exit=ex, exits=exits, size=Size(notional=notional), min_gap_s=300, max_trades=3)
