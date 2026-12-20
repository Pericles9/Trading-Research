"""Scanner attention long: enter when this name holds a large share of the momentum panel's dollar flow (attention multiple vs an equal share, and its rank),
only while it is on the scanner (session high 30%+ over the prior close) and only above three floors: the market is awake (the panel's $/min against its own
prior-session regular-hours level), the name is liquid (own $/min over 5 min, and a time-weighted spread cap) and the displayed ask covers the order. Leave on
a stop, a trailing stop, a give-back of open profit, a time stop, or when attention / flow decays."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_attention_long", name="Scanner attention long (agent)", category="Agent",
          params=(Number("mult_min", "Enter: attention multiple (x equal share, 5 min) at least", 6.0, min=0.0, max=100.0),
                  Number("mult_max", "Enter: attention multiple at most (0 = no cap)", 0.0, min=0.0, max=1000.0),
                  Number("rank_min", "Enter: rank of own $ among panel names at least", 0.8, min=0.0, max=1.0),
                  Int("min_names", "Panel must hold at least this many other names", 3, min=0, max=200),
                  Number("panel_min_rel", "Floor: panel $/min (5 min) vs prior session RTH mean, at least", 0.1, min=0.0, max=100.0),
                  Number("floor_dpm", "Floor: own $ per minute (5 min) at least", 50000.0, min=0.0, max=1e8),
                  Number("max_spread_bp", "Floor: time-weighted spread (60 s) at most, bp", 100.0, min=1.0, max=5000.0),
                  Number("depth_mult", "Floor: displayed ask $ at least this x the order (0 = off)", 1.0, min=0.0, max=100.0),
                  Number("scanner_pct", "On scanner: session high at least this % over prior close", 30.0, min=0.0, max=500.0),
                  Number("stop_bp", "Stop below entry, bp", 300.0, min=10.0, max=5000.0),
                  Number("trail_bp", "Trailing stop, bp (0 = off)", 0.0, min=0.0, max=5000.0),
                  Number("target_bp", "Profit target, bp (0 = off)", 0.0, min=0.0, max=10000.0),
                  Number("giveback", "Give back this share of peak open profit (0 = off)", 0.0, min=0.0, max=1.0),
                  Int("hold_s", "Max hold, s", 900, min=30, max=14400),
                  Number("exit_mult", "Exit: 1-min attention multiple below (0 = off)", 1.0, min=0.0, max=100.0),
                  Number("exit_floor_frac", "Exit: 1-min own $/min below this x floor (0 = off)", 0.5, min=0.0, max=10.0),
                  Int("max_trades", "Trades per event", 3, min=1, max=50),
                  Int("gap_s", "Seconds between trades", 300, min=0, max=7200),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("move from the prior close (the scanner's +30% membership rule: what puts a name on a top-gainers scanner)",
                   "the prior session's regular-hours panel $/min (the market-wide attention floor's reference: yesterday's normal)"))
def signals(ctx, p):
    """Long while the attention gates and all three floors hold and the name is on the scanner; exit on stop / trail / give-back / target / time / attention decay."""
    mult = ctx.value("agent_attention.mult")
    rank = ctx.value("agent_attention.rank")
    names = ctx.value("agent_attention.n")
    own = ctx.value("agent_attention.own_dpm")
    panel_rel = ctx.value("agent_attention.panel_rel")
    spread = ctx.value("spread_tw{window_s=60}")
    depth = ctx.value("touch_depth.ask{log=false}")
    hi_gap = ctx.value("100 * (session_high.high / prior_close_lines.close - 1)")

    floor = (panel_rel >= p["panel_min_rel"]) & (own >= p["floor_dpm"]) & (spread <= p["max_spread_bp"])
    if p["depth_mult"] > 0:
        floor &= depth >= p["depth_mult"] * p["notional"]
    attn = (mult >= p["mult_min"]) & (rank >= p["rank_min"]) & (names >= p["min_names"])
    if p["mult_max"] > 0:
        attn &= mult <= p["mult_max"]
    enter = floor & attn & (hi_gap >= p["scanner_pct"]) & ~ctx.halted()

    ex = np.zeros(len(ctx.g), dtype=bool)
    if p["exit_mult"] > 0:
        ex |= ctx.value("agent_attention.mult{window_s=60}") < p["exit_mult"]
    if p["exit_floor_frac"] > 0:
        ex |= ctx.value("agent_attention.own_dpm{window_s=60}") < p["exit_floor_frac"] * p["floor_dpm"]

    exits = Exits(stop_bp=p["stop_bp"],
                  trail_bp=p["trail_bp"] if p["trail_bp"] > 0 else None,
                  target_bp=p["target_bp"] if p["target_bp"] > 0 else None,
                  giveback=p["giveback"] if p["giveback"] > 0 else None,
                  max_hold_s=p["hold_s"], flat_at="19:55")
    return Plan(enter=enter, exit=ex, exits=exits, size=Size(notional=p["notional"]),
                min_gap_s=p["gap_s"], max_trades=p["max_trades"])
