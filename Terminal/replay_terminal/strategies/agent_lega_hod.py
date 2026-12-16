"""Family A: breakout to a new regular-hours high after a base (long only). Enter when a new RTH high has just printed (<= 10 s ago) after the prior
high stood at least base_s, price above the RTH VWAP and prints at/above their own pace, under the common gate (rth_gap >= 30 selection-clean,
attention floors, spread cap, ask depth covers the order, no halt, 09:35-15:30). Exit on stop, max hold, lost VWAP (optional), flat 15:50."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_lega_hod", name="Leg A: new RTH high after a base (agent)", category="Agent",
          params=(Int("base_s", "Prior RTH high stood at least, s", 300, min=10, max=7200),
                  Number("stop_bp", "Stop below entry, bp", 400.0, min=10.0, max=5000.0),
                  Int("hold_s", "Max hold, s", 1800, min=30, max=14400),
                  Int("use_vwap_exit", "Exit when price loses RTH VWAP (0/1)", 1, min=0, max=1)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",
                   "the prior session's regular-hours panel $/min (market-wide attention floor)",
                   "the regular-hours high and VWAP since 09:30"))
def signals(ctx, p):
    """New RTH high after a base, above VWAP, prints at own pace, under the common gate; stop / hold / lost-VWAP / 15:50 exits."""
    notional = 5000.0
    tod = ctx.tod
    window = (tod >= 5.0 + 35.0 / 60.0) & (tod <= 11.5)
    gate = ((ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.panel_rel") >= 0.1)
            & (ctx.value("agent_attention.own_dpm") >= 50000)
            & (ctx.value("spread_tw{window_s=60}") <= 100)
            & (ctx.value("touch_depth.ask{log=false}") >= notional)
            & ~ctx.halted())
    since = ctx.value("agent_rth_state.since_hod_s")
    since_lag = ctx.value("lag(agent_rth_state.since_hod_s, 15)")
    vwd = ctx.value("agent_rth_state.vwap_dist")
    tacc = ctx.value("agent_attention_flow.tpm_accel")
    setup = (since <= 10) & (since_lag >= p["base_s"]) & (vwd > 0) & (tacc >= 0)
    enter = window & gate & setup
    ex = (vwd < 0) if p["use_vwap_exit"] == 1 else None
    exits = Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50")
    return Plan(enter=enter, exit=ex, exits=exits, size=Size(notional=notional), min_gap_s=300, max_trades=3)
