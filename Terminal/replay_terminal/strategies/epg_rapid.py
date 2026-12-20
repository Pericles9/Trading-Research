"""Ported strategy: EPG-Rapid (scanner-epg-momentum, Phase EPG-Rapid R0 / R1), long only.

SOURCE. `scanner-epg-momentum/backtest/CLAUDE.md` (Phase EPG-Rapid C0 to R1) and `backtest/runner_rapid.py`.
Entry: the first moment the EPG gate is open, no later than `max_entry_lag_s` after the gate COULD first open (Cooper's R1 setting: 300 s; later first passes are skipped), one entry per event
by default (first-pass, not every rising edge). Nothing before the scanner hit (the C0 hard floor). Exit: the gate closes (PASS to FAIL), the only exit in EPG-Rapid (EXIT_D and LULD are not in its stack).

LAG CLOCK (a deliberate change). In the research the gate warmed up from an earlier Hawkes anchor, so at the scanner hit it was usually ready and the lag was the wait for the gate to pass. Here the gate's anchor IS the scanner
crossing, so the gate cannot open before `warmup_s` has passed; counting the lag from the crossing would make a 300 s warm-up and a 300 s cap impossible to meet together (the first version of this port made 0 trades on
the dev sample for exactly that reason). The lag is counted from crossing + warm-up, the earliest moment the gate can be open.

NOT PORTED. The original's `rho_fast` Hawkes refit and the Hawkes-crossing anchor (here the stored scanner crossing `tau`). The R1 gate-threshold sweep is the Sweep / Grid tool on `p_open` and `p_close`."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


def _on(a):
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


def _closed(a):
    a = np.asarray(a, dtype=float)
    out = np.zeros(a.size, dtype=bool)
    m = np.isfinite(a)
    out[m] = a[m] < 0.5
    return out


@strategy(id="epg_rapid", name="EPG-Rapid first-pass entry (long)", category="Ported: scanner-epg-momentum",
          params=(Number("p_open", "Gate opens at ratio", 0.65, min=0.1, max=1.0), Number("p_close", "Gate closes below ratio", 0.30, min=0.0, max=0.95),
                  Number("hl_s", "Gate half-life (s)", 300, min=10, max=3600), Int("warmup_s", "Gate warm-up (s)", 300, min=0, max=1800),
                  Int("max_entry_lag_s", "Latest entry after the gate could first open (s)", 300, min=10, max=7200), Int("max_trades", "Entries per event (0 = unlimited)", 1, min=0, max=50),
                  Number("stop_bp", "Stop (bp below entry; 0 = none, as in the research)", 0, min=0, max=5000), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("the scanner's +30% crossing (entry lag and gate anchor)",))
def signals(ctx, p):
    """Long at the first open gate within max_entry_lag_s of the scanner hit; leave when the gate closes."""
    gate = ctx.ind("epg_gate", "gate", hl_s=p["hl_s"], p_open=p["p_open"], p_close=p["p_close"], warmup_s=p["warmup_s"])
    tau = ctx.context.get("tau_ms")
    if tau is None:
        ok = np.zeros(ctx.n, dtype=bool)
    else:
        ready = tau + p["warmup_s"] * 1000.0                          # the earliest moment the gate can be open
        ok = (ctx.g >= tau) & (ctx.g - ready <= p["max_entry_lag_s"] * 1000.0) & ~ctx.halted()
    return Plan(enter=_on(gate) & ok, exit=_closed(gate), exits=Exits(stop_bp=p["stop_bp"] or None), size=Size(notional=p["notional"]), max_trades=p["max_trades"] or None)
