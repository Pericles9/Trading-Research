"""Leg-ignition long: enter when a scanner name is GAINING attention (its share of the panel's dollar flow over the last minute against the last 15 minutes),
its prints are accelerating against its own 15-minute pace, and its price is rising (60 s and 5 min returns), optionally only at a breakout (within a few
percent of its session high), and only above the attention floors (the market is awake vs the prior session, own $/min, spread cap, ask depth covers the order).
Leave on a stop, a trailing stop, a time stop, or when the ignition has faded (prints back under their own pace)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_ignition_long", name="Leg ignition: attention gain x print acceleration x ROC (agent)", category="Agent",
          params=(Number("gain_min", "Attention gain ln(share 60s / 15m) at least", 0.5, min=-5.0, max=5.0),
                  Number("tacc_min", "Print acceleration ln(60s / 15m pace) at least", 0.5, min=-5.0, max=5.0),
                  Number("rank_min", "Rank of both among scanner names at least (0 = off)", 0.0, min=0.0, max=1.0),
                  Number("roc60_bp", "Mid return over 60 s at least, bp", 100.0, min=-1000.0, max=5000.0),
                  Number("roc300_bp", "Mid return over 5 min at least, bp (-10000 = off)", -10000.0, min=-10000.0, max=10000.0),
                  Number("near_high_pct", "Within this % of the session high (0 = off)", 0.0, min=0.0, max=100.0),
                  Number("panel_min_rel", "Floor: panel $/min vs prior session RTH mean", 0.1, min=0.0, max=100.0),
                  Number("floor_dpm", "Floor: own $ per minute (5 min)", 50000.0, min=0.0, max=1e8),
                  Number("max_spread_bp", "Floor: time-weighted spread (60 s) at most, bp", 100.0, min=1.0, max=5000.0),
                  Number("depth_mult", "Floor: displayed ask $ at least this x the order (0 = off)", 1.0, min=0.0, max=100.0),
                  Number("scanner_pct", "On scanner: session high at least this % over prior close", 30.0, min=0.0, max=500.0),
                  Number("stop_bp", "Stop below entry, bp", 300.0, min=10.0, max=5000.0),
                  Number("trail_bp", "Trailing stop, bp (0 = off)", 0.0, min=0.0, max=5000.0),
                  Int("hold_s", "Max hold, s", 900, min=30, max=14400),
                  Number("fade_tacc", "Exit when print acceleration falls below (-10 = off)", -10.0, min=-10.0, max=5.0),
                  Int("max_trades", "Trades per event", 3, min=1, max=50),
                  Int("gap_s", "Seconds between trades", 300, min=0, max=7200),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("move from the prior close (the scanner's +30% membership rule)",
                   "the prior session's regular-hours panel $/min (the market-wide attention floor's reference)",
                   "the session high so far (breakout filter, optional)"))
def signals(ctx, p):
    """Ignition (attention gain, print acceleration, positive ROC) above the floors, on the scanner; exit on stop / trail / time / fade."""
    gain = ctx.value("agent_attention_flow.gain")
    tacc = ctx.value("agent_attention_flow.tpm_accel")
    r60 = ctx.value("ret(mid, 60)") * 1e4
    r300 = ctx.value("ret(mid, 300)") * 1e4
    hi_gap = ctx.value("100 * (session_high.high / prior_close_lines.close - 1)")
    floor = ((ctx.value("agent_attention.panel_rel") >= p["panel_min_rel"])
             & (ctx.value("agent_attention.own_dpm") >= p["floor_dpm"])
             & (ctx.value("spread_tw{window_s=60}") <= p["max_spread_bp"]))
    if p["depth_mult"] > 0:
        floor &= ctx.value("touch_depth.ask{log=false}") >= p["depth_mult"] * p["notional"]
    ign = (gain >= p["gain_min"]) & (tacc >= p["tacc_min"]) & (r60 >= p["roc60_bp"])
    if p["roc300_bp"] > -10000:
        ign &= r300 >= p["roc300_bp"]
    if p["rank_min"] > 0:
        ign &= (ctx.value("agent_attention_flow.gain_rank") >= p["rank_min"]) & (ctx.value("agent_attention_flow.tpm_rank") >= p["rank_min"])
    if p["near_high_pct"] > 0:
        ign &= ctx.value("drawdown") >= -p["near_high_pct"]
    enter = floor & ign & (hi_gap >= p["scanner_pct"]) & ~ctx.halted()
    ex = None
    if p["fade_tacc"] > -10:
        ex = tacc < p["fade_tacc"]
    exits = Exits(stop_bp=p["stop_bp"], trail_bp=p["trail_bp"] if p["trail_bp"] > 0 else None,
                  max_hold_s=p["hold_s"], flat_at="19:55")
    return Plan(enter=enter, exit=ex, exits=exits, size=Size(notional=p["notional"]), min_gap_s=p["gap_s"], max_trades=p["max_trades"])
