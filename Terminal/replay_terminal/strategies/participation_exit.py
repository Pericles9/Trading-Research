"""Ported strategy: the participation / exit-overlay counterfactual (research/participation_exit_overlay), long only.

SOURCE. `research/participation_exit_overlay/t1_participation.py` (the participation rule) and `t3_counterfactual_exit.py` (the two exits), `config/participation_exit_overlay.json`.
Entry in both arms: the gap-gated first EPG window (the scanner's +30 % crossing, the gate opens). Exit A (`window`, what EPG does): the gate closes. Exit B (`participation`, what the rebuild would do):
the trailing 10-minute dollar volume has been at or below `mult` (3) x the baseline block B_e for `confirm_min` (10) consecutive minutes, acted on at the confirming instant. Exit B has no other exit
except the end of the session window, a censored hold: report those separately, never pooled with intraday holds (D5).

NOT PORTED. The research's minute-bar construction (`event_minute_bars_v2`) and the exact C ladder {5, 10, 20} (use the Sweep tool on `confirm_min`). B_e is `participation_block`'s: the mean regular-hours
block over up to three earlier sessions (this strategy loads three), as in the research; with fewer sessions the baseline is thin and the indicator says so by being blank. The research measured this on
903 gap-gated entries; that is a population, not a trade list, and this strategy's trades are its own."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Number, Plan, Size, strategy


def _on(a):
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


def _closed(a):
    a = np.asarray(a, dtype=float)
    out = np.zeros(a.size, dtype=bool)
    m = np.isfinite(a)
    out[m] = a[m] < 0.5
    return out


@strategy(id="participation_exit", name="Participation exit overlay: window close vs decay (long)", category="Ported: research/participation_exit_overlay",
          params=(Choice("exit_mode", "Exit on", "participation", [("window", "A: the EPG window closing"), ("participation", "B: participation decay")]),
                  Number("mult", "Participation live above (x B_e)", 3.0, min=0.5, max=20), Int("window_min", "Trailing window (minutes)", 10, min=1, max=60), Int("confirm_min", "Decay must hold (minutes)", 10, min=1, max=60),
                  Number("p_open", "Gate opens at ratio", 0.65, min=0.1, max=1.0), Number("p_close", "Gate closes below ratio", 0.30, min=0.0, max=0.95),
                  Number("gap_pct", "Gap gate: move from the prior close at least (%)", 30, min=1, max=500), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 5}, sessions_back=3,
          anchors=("move from the prior close (the gap gate)", "the scanner's +30% crossing (the gate's anchor)", "B_e: the mean dollar volume of a 10-minute regular-hours block over the earlier sessions"))
def signals(ctx, p):
    """Long at the first EPG window of a +30% name; leave when the window closes (A) or when participation has decayed and stayed decayed (B)."""
    gate = ctx.ind("epg_gate", "gate", p_open=p["p_open"], p_close=p["p_close"])
    on = _on(gate)
    prev = np.concatenate(([False], on[:-1]))
    first_window = np.cumsum(on & ~prev) <= 1
    gap = np.nan_to_num(ctx.ind("gap_from_close"), nan=-1e9) >= p["gap_pct"]
    enter = on & first_window & gap & ~ctx.halted()
    if p["exit_mode"] == "window":
        return Plan(enter=enter, exit=_closed(gate), size=Size(notional=p["notional"]), max_trades=1)
    pb = ctx.ind("participation_block", window_min=p["window_min"])
    low = np.isfinite(pb) & (pb <= p["mult"])
    idx = np.arange(ctx.n)
    run = idx - np.maximum.accumulate(np.where(~low, idx, -1))         # points in the current run of "decayed"
    confirmed = low & (run >= int(round(p["confirm_min"] * 60.0 / ctx.step_s)))
    return Plan(enter=enter, exit=confirmed, exits=Exits(), size=Size(notional=p["notional"]), max_trades=1)
