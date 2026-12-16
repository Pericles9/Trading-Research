"""Round-number run (long): buy a name that is rising toward the next round price while the Nasdaq book shows a light path to it (little resting ask $ between the touch and the
level, measured in units of the last minute's traded $), with room to run (the level is far enough to clear costs); sell into the level (the book's own target) or on a stop / time stop.
The book term is the MBO's unique content: path_x (agent_mbo_levels). Set path_max very large to switch it off (the control: the same momentum-toward-a-level rule with no book read).
Unsigned. Nasdaq book only, only on days the archive bought (blank elsewhere = no entry)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_mbo_level_run", name="Round-number run: light ask path to the level (MBO, agent)", category="Agent",
          params=(Number("rd_min", "Room to the round price at least, bp", 200.0, min=50.0, max=3000.0),
                  Number("rd_max", "Room to the round price at most, bp", 800.0, min=100.0, max=5000.0),
                  Number("path_min", "Ask $ in the path at least, x last-minute traded $ (0 = off)", 0.0, min=0.0, max=1000.0),
                  Number("path_max", "Ask $ in the path at most, x last-minute traded $", 0.5, min=0.0, max=100000.0),
                  Number("roc30_bp", "Mid return over 30 s at least, bp", 30.0, min=-1000.0, max=5000.0),
                  Number("qdev_max", "Nasdaq mid within this many bp of the consolidated mid", 50.0, min=1.0, max=1000.0),
                  Number("arrive_bp", "Sell when within this many bp below the level", 25.0, min=0.0, max=500.0),
                  Number("stop_bp", "Stop below entry, bp", 200.0, min=10.0, max=5000.0),
                  Int("hold_s", "Max hold, s", 300, min=10, max=3600),
                  Number("floor_dpm", "Floor: own $ per minute (5 min)", 50000.0, min=0.0, max=1e8),
                  Number("max_spread_bp", "Floor: time-weighted spread (60 s) at most, bp", 100.0, min=1.0, max=5000.0),
                  Int("gap_s", "Seconds between trades", 120, min=0, max=7200),
                  Int("max_trades", "Trades per event", 5, min=1, max=50),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "rth", "step_s": 5},
          anchors=("move from the prior close (the scanner's +30% membership rule; entry only once the RTH high is already >= 30%)",
                   "round prices (multiples of a ladder step >= 3% of the price): the target level read from where the Nasdaq book rests size; a property of the price grid, not a session anchor"))
def signals(ctx, p):
    """Rising toward a round price, light resting-ask path to it, room to run, above the floors; leave at the level (rd_bp <= arrive), on the stop or the time stop; flat 15:50."""
    tod = ctx.tod
    window = (tod >= 9.5 + 5.0 / 60.0) & (tod <= 15.5)
    gate = ((ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.own_dpm") >= p["floor_dpm"])
            & (ctx.value("spread_tw{window_s=60}") <= p["max_spread_bp"])
            & (np.abs(ctx.value("agent_mbo_levels.qdev")) <= p["qdev_max"])
            & ~ctx.halted())
    rd = ctx.value("agent_mbo_levels.rd_bp")
    path = ctx.value("agent_mbo_levels.path_x")
    room = (rd >= p["rd_min"]) & (rd <= p["rd_max"]) & (path <= p["path_max"])
    if p["path_min"] > 0:
        room &= path >= p["path_min"]
    rising = ctx.value("ret(mid, 30)") * 1e4 >= p["roc30_bp"]
    arrived = rd <= p["arrive_bp"]
    return Plan(enter=window & gate & room & rising,
                exit=arrived,
                exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=p["notional"]), min_gap_s=p["gap_s"], max_trades=p["max_trades"])
