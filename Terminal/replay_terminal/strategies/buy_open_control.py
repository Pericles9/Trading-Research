"""Control strategy: buy at the regular open, hold for a fixed time. No signal at all: what the cost stack and the market do to an uninformed entry.

Use it as the baseline a signal strategy has to beat (CLAUDE.md Control Standard: a negative control for any "real exceeds null" claim)."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Plan, Size, Number, strategy


@strategy(id="buy_open_control", name="Control: buy the open, hold N minutes", category="Controls",
          params=(Int("hold_min", "Hold (minutes)", 30, min=1, max=390), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          anchors=("session open (09:30 ET)",), settings={"session": "rth"})
def signals(ctx, p):
    """One entry per event at the first decision point of the regular session; leave after hold_min minutes."""
    return Plan(enter=ctx.rth() & ~ctx.halted(), exits=Exits(max_hold_s=p["hold_min"] * 60.0), size=Size(notional=p["notional"]), max_trades=1)
