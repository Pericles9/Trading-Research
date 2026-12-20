"""Example strategy: buy when the print intensity bursts, leave on a stop, a trail, a target or a time.

Shows: an indicator through ctx.value (a causal rolling z-score), gating on the regular session and on halts, and the exit rules."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="intensity_burst", name="Intensity burst (long)", category="Examples",
          params=(Number("z", "Entry: z-score of the print intensity above", 1.5, min=0.0, max=10.0), Int("window_s", "z-score window (s)", 900, min=60, max=3600),
                  Number("stop_bp", "Stop (bp below entry)", 100, min=5, max=2000), Number("trail_bp", "Trailing stop (bp below the high)", 80, min=5, max=2000),
                  Number("target_bp", "Target (bp above entry)", 300, min=10, max=5000), Int("hold_s", "Max hold (s)", 300, min=10, max=7200), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "rth"})
def signals(ctx, p):
    """Long when the Kalman print intensity is more than z standard deviations above its trailing window, in the regular session and outside halts."""
    z = ctx.value(f"rz(kalman_intensity, {int(p['window_s'])})")
    ok = ctx.rth() & ~ctx.halted()
    return Plan(enter=ok & (z > p["z"]),
                exits=Exits(stop_bp=p["stop_bp"], trail_bp=p["trail_bp"], target_bp=p["target_bp"], max_hold_s=p["hold_s"], flat_at="15:55"),
                size=Size(notional=p["notional"]), min_gap_s=30)
