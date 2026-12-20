"""Flash-flush reversal: on a name whose regular-hours high has already reached +30% over the prior close (the archive's selection, so nothing here trades
on it before it is met), buy a fast collapse - the price at least flush_pct under the regular-hours VWAP while the regular-hours high is less than
hod_window_s old - and hold it for the bounce (hold_s), with only a wide disaster stop. Above the attention floors (market awake vs the prior session,
own $/min, spread cap, ask depth covers the order). Long only."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_flush_reversal", name="Flash-flush reversal (agent)", category="Agent",
          params=(Number("flush_pct", "Price at least this % under the RTH VWAP", 10.0, min=0.0, max=90.0),
                  Int("hod_window_s", "RTH high set within the last (s)", 3600, min=60, max=23400),
                  Number("stop_bp", "Disaster stop, bp", 1500.0, min=10.0, max=9000.0),
                  Int("hold_s", "Hold, s", 600, min=30, max=14400),
                  Number("panel_min_rel", "Floor: panel $/min vs prior session RTH mean", 0.1, min=0.0, max=100.0),
                  Number("floor_dpm", "Floor: own $ per minute (5 min)", 50000.0, min=0.0, max=1e8),
                  Number("max_spread_bp", "Floor: time-weighted spread (60 s) at most, bp", 100.0, min=1.0, max=5000.0),
                  Number("depth_mult", "Floor: displayed ask $ at least this x the order", 1.0, min=0.0, max=100.0),
                  Int("max_trades", "Trades per event", 3, min=1, max=50),
                  Int("gap_s", "Seconds between trades", 300, min=0, max=7200),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met before any entry)",
                   "the regular-hours VWAP and high since 09:30 (the flush is measured against them)",
                   "the prior session's regular-hours panel $/min (market-wide attention floor)"))
def signals(ctx, p):
    """Gate + floors; price flush_pct under the RTH VWAP within hod_window_s of the RTH high; 09:35-15:30; hold hold_s with a disaster stop."""
    gate = ((ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.panel_rel") >= p["panel_min_rel"])
            & (ctx.value("agent_attention.own_dpm") >= p["floor_dpm"])
            & (ctx.value("spread_tw{window_s=60}") <= p["max_spread_bp"])
            & (ctx.tod >= 5.5 + 5 / 60) & (ctx.tod <= 11.5) & ~ctx.halted())
    if p["depth_mult"] > 0:
        gate &= ctx.value("touch_depth.ask{log=false}") >= p["depth_mult"] * p["notional"]
    flush = ((ctx.value("agent_rth_state.vwap_dist") <= -p["flush_pct"])
             & (ctx.value("agent_rth_state.since_hod_s") <= p["hod_window_s"]))
    return Plan(enter=gate & flush, exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=p["notional"]), min_gap_s=p["gap_s"], max_trades=p["max_trades"])
