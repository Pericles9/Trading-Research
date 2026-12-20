"""Ported strategy: hawkes-ofi-impact Phase E runner, the unsigned part, long only.

SOURCE. `hawkes-ofi-impact/backtest/runner.py` (module docstring and defaults), `docs/Scanner-Hawkes-OFI Impact.md` (Full Signal Stack, Exit Logic) and `config/exit_params.json`.
Entry: the EPG gate is open, Gate 3 fires (the mid has risen by more than `k` spreads in `w_s` seconds; the research used |move| and a separate OFI sign, here the sign of the mid move is the direction),
and optionally the setup filter qualifies. Repeatable, one position at a time. Exits: EXIT_1 a hard stop `stop_bp` (75 bp), EXIT_4 a time stop `hold_s` (90 s), EXIT_2 the Hawkes excitation E(t)
decaying below `e_exit` (1.2, "near equilibrium").

NOT PORTED, and why. The OFI direction gate (Phase E / J2's sell-ratio gate at 0.525) and EXIT_5 (post-entry OFI) need buy/sell trade signing, which this program does not build. EXIT_3 (volume
acceleration against E's peak since entry) is a no-op in the research itself (Phase D: degenerate with K = 1). The Phase H dynamic stop (gamma 1.5 x spread, floor 0.3 %) depends on the entry's spread, which a
plan cannot express: the stop here is the fixed 75 bp. EXIT_2's 5 s floor after entry (Phase J1) needs the entry time, which a signal exit does not have; instead an entry needs E above `e_exit`, so the signal
is not already true at the fill. E(t) here is the terminal's fixed-parameter excitation (the research refit its Hawkes parameters online every 50 prints)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, Toggle, strategy


def _on(a):
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


@strategy(id="hawkes_gate3", name="Hawkes Gate 3 burst entry (long, unsigned)", category="Ported: hawkes-ofi-impact",
          params=(Toggle("use_epg", "Require the EPG gate open", True), Toggle("use_sf", "Require the setup filter", False),
                  Number("k", "Gate 3: mid move above (spreads)", 0.25, min=0.0, max=10), Number("w_s", "Gate 3 window (s)", 5, min=1, max=60),
                  Toggle("exit2", "EXIT_2: leave when E(t) decays", True), Number("e_exit", "E(t) below (EXIT_2) / above (entry)", 1.2, min=1.0, max=10),
                  Number("stop_bp", "EXIT_1: stop (bp below entry)", 75, min=5, max=2000), Int("hold_s", "EXIT_4: max hold (s)", 90, min=5, max=3600),
                  Int("max_trades", "Entries per event (0 = unlimited)", 0, min=0, max=500), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 1},
          anchors=("the scanner's +30% crossing (the EPG gate's anchor)",))
def signals(ctx, p):
    """Long on a burst (the mid up more than k spreads in w_s seconds) inside an open EPG window; leave on the stop, the time stop, or when the excitation has decayed."""
    ok = ~ctx.halted()
    if p["use_epg"]:
        ok &= _on(ctx.ind("epg_gate", "gate"))
    if p["use_sf"]:
        ok &= _on(ctx.ind("setup_filter", "qualified"))
    ok &= np.nan_to_num(ctx.ind("burst_magnitude", w_s=p["w_s"]), nan=-1e9) > p["k"]
    exit_ = None
    if p["exit2"]:
        e = ctx.ind("hawkes_excitation", "e")
        ok &= np.nan_to_num(e, nan=-1e9) > p["e_exit"]
        exit_ = np.nan_to_num(e, nan=1e9) < p["e_exit"]
    return Plan(enter=ok, exit=exit_, exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"]), size=Size(notional=p["notional"]), edge=False, max_trades=p["max_trades"] or None)
