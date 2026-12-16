"""Family D: long when the gated ridge model legd predicts a positive net 15-min cross return, under the common gate."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_legd_model", name="Leg D: gated ridge model long (agent)", category="Agent",
          params=(Number("pred_min", "Enter: model_legd predicted net 15-min bp at least", 0.0, min=-2000.0, max=5000.0),
                  Number("stop_bp", "Stop (bp below entry)", 500.0, min=10.0, max=5000.0),
                  Int("hold_s", "Max hold (s)", 900, min=30, max=7200)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",
                   "the prior session's regular-hours panel $/min",
                   "the regular-hours high and VWAP since 09:30"))
def signals(ctx, p):
    """Common gate (09:35-15:30, rth_gap>=30, panel_rel>=0.1, own $/min>=50k, 60 s spread<=100 bp, ask depth>=notional, not halted) and model_legd >= pred_min."""
    notional = 5000.0
    tod = ctx.tod
    gate = ((tod >= 5.583) & (tod <= 11.5)
            & (ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.panel_rel") >= 0.1)
            & (ctx.value("agent_attention.own_dpm") >= 50000)
            & (ctx.value("spread_tw{window_s=60}") <= 100)
            & (ctx.value("touch_depth.ask{log=false}") >= notional)
            & ~ctx.halted())
    enter = gate & (ctx.value("model_legd") >= p["pred_min"])
    return Plan(enter=enter,
                exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=notional), min_gap_s=300, max_trades=3)
