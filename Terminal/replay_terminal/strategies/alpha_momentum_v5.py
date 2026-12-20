"""Ported strategy: AlphaMomentum v5 (the production Hawkes strategy), the unsigned subset, long only.

SOURCE. `research/Alpha Config.md` (the companion note of `src/signals/alpha_config.py`, whose source is not in this checkout: the values below are the note's defaults).
Entry: the catalyst gate (the price is more than `gap_pct` above the prior close), the branching ratio at least `alpha_min` (0.35) and the trade frequency at least `freq_mult` (2x) its own baseline.
Exits: a hard stop `hard_stop_pct` (10 %), a trailing stop `trail_pct` (5 %), a time stop `time_stop_s` (600 s), and the alpha collapse (branching ratio below `alpha_exit`, 0.30).

NOT PORTED, and why. The CVD velocity gate (2.2 sigma) needs buy/sell trade signing, which this program does not build. The blow-off exit (15 % intensity decay from the peak since entry), the 45 s
expectation-gap exit and the reaper (120 s with under 0.5 % profit) depend on state since the entry, which a plan cannot express. The anti-chase cap (`entry_cap_pct`) is not defined in the note (a % from
"base"), so it is not guessed. The branching ratio is the terminal's rolling fit, not the strategy's own 10 s refit over 60 s."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="alpha_momentum_v5", name="AlphaMomentum v5, unsigned subset (long)", category="Ported: research notes (src/signals)",
          params=(Number("gap_pct", "Catalyst: move from the prior close above (%)", 30, min=1, max=500), Number("alpha_min", "Entry: branching ratio at least", 0.35, min=0.0, max=1.0),
                  Number("alpha_exit", "Exit: branching ratio below", 0.30, min=0.0, max=1.0), Number("freq_mult", "Entry: trade frequency at least (x baseline)", 2.0, min=0.5, max=20),
                  Number("trail_pct", "Trailing stop (%)", 5, min=0.5, max=50), Number("hard_stop_pct", "Hard stop (%)", 10, min=0.5, max=50), Int("time_stop_s", "Time stop (s)", 600, min=10, max=7200),
                  Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 2},
          anchors=("move from the prior close (the catalyst gate)",))
def signals(ctx, p):
    """Long on a catalyst-sized move with a branching ratio and trade frequency above their floors; leave on the stops, the clock, or an alpha collapse."""
    gap = np.nan_to_num(ctx.ind("gap_from_close"), nan=-1e9) >= p["gap_pct"]
    n = ctx.ind("hawkes_branching", "n")
    freq = np.nan_to_num(ctx.ind("excitation_ratio", what="prints"), nan=-1e9) >= p["freq_mult"]
    enter = gap & freq & (np.nan_to_num(n, nan=-1e9) >= p["alpha_min"]) & ~ctx.halted()
    collapse = np.nan_to_num(n, nan=1e9) < p["alpha_exit"]
    return Plan(enter=enter, exit=collapse, exits=Exits(stop_bp=p["hard_stop_pct"] * 100.0, trail_bp=p["trail_pct"] * 100.0, max_hold_s=p["time_stop_s"]), size=Size(notional=p["notional"]), min_gap_s=30)
