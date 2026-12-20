"""Example strategy: a regime built from two conditions gates the entry, and a regime ending is the exit.

Shows: ctx.regime (conditions on indicators, the same spec the chart's Regimes menu builds), an exit driven by a signal, and combining it with a time stop."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy
from Terminal.replay_terminal.plotting import regime as R


@strategy(id="regime_gate", name="Regime gate (long, exit when it ends)", category="Examples",
          params=(Number("z", "Activity z-score above", 1.0, min=-3.0, max=10.0), Int("confirm_s", "Regime must hold (s)", 30, min=0, max=600),
                  Int("hold_s", "Max hold (s)", 600, min=10, max=7200), Number("stop_bp", "Stop (bp below entry)", 150, min=5, max=2000), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "rth"})
def signals(ctx, p):
    """Long while trades-per-minute is more than z standard deviations above its trailing 15 minutes (held for confirm_s); leave when that stops being true."""
    on = ctx.regime(R.regime(R.zscore("trades_per_min", lo=p["z"], window_s=900), confirm_s=p["confirm_s"]))
    ok = ctx.rth() & ~ctx.halted()
    return Plan(enter=ok & on, exit=~on, exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:55"), size=Size(notional=p["notional"]), min_gap_s=60)
