"""Ported strategy: Scanner x EPG x LULD momentum (scanner-epg-momentum, Phases S to D), long only.

SOURCE. `scanner-epg-momentum/backtest/CLAUDE.md` (entry and exit stacks), `backtest/config/phase_d.json` (watermark, re-entry) and `backtest/runner.py` (the rolling intra-window high).
Entry: the EPG participation gate opens (a rising edge) and the move from the prior close is at least `gap_pct` (queued: if the gap is met later inside the same window the entry happens then).
A later window re-enters only while the setup filter qualifies (Phase B), and not when the price is more than `watermark_pct` below the window's own running high (Phase D).
Exit: the gate closes (the research's primary exit; 100 % of Phase S exits). Optional: the lower LULD band within `luld_pct` of the price in regular hours (abandoned by the research on 2026-06-20, off by default).

NOT PORTED, and why. EXIT_D (the Hawkes buy/sell intensity imbalance) and the CVD backside filter need buy/sell trade signing, which this program does not build. The gate's anchor here is the stored scanner
crossing (`tau`), not the Hawkes crossing the original fires on. The watermark uses the price on the decision grid, not every print. The original's fills were the next trade price; here fills cross the spread."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, Toggle, strategy


def _on(a):
    """True where a >= 0.5 (blank counts as False)."""
    return np.nan_to_num(np.asarray(a, dtype=float), nan=0.0) > 0.5


def _closed(a):
    """True where the gate reads a real 0 (a blank is not a close)."""
    a = np.asarray(a, dtype=float)
    out = np.zeros(a.size, dtype=bool)
    m = np.isfinite(a)
    out[m] = a[m] < 0.5
    return out


def _window_high(price, on):
    """Running high of the price inside each run of True in `on` (blank outside a run)."""
    out = np.full(price.size, np.nan)
    hi, prev = np.nan, False
    for i in range(price.size):
        if on[i]:
            if not prev:
                hi = np.nan
            p = price[i]
            if np.isfinite(p):
                hi = p if not np.isfinite(hi) else max(hi, p)
            out[i] = hi
        prev = bool(on[i])
    return out


@strategy(id="epg_momentum", name="Scanner x EPG momentum (long)", category="Ported: scanner-epg-momentum",
          params=(Number("p_open", "Gate opens at ratio", 0.65, min=0.1, max=1.0), Number("p_close", "Gate closes below ratio", 0.30, min=0.0, max=0.95),
                  Number("hl_s", "Gate half-life (s)", 300, min=10, max=3600), Int("warmup_s", "Gate warm-up (s)", 300, min=0, max=1800),
                  Number("gap_pct", "Gap gate: move from the prior close at least (%; 0 = off)", 30, min=0, max=500),
                  Toggle("reentry", "Allow re-entry in a later window (needs the setup filter)", True),
                  Number("watermark_pct", "Block entries this far below the window high (%; 0 = off)", 2.0, min=0, max=50),
                  Toggle("luld_exit", "Exit near the lower LULD band (RTH)", False), Number("luld_pct", "LULD proximity (% of price)", 2.0, min=0.1, max=20),
                  Number("stop_bp", "Stop (bp below entry; 0 = none, as in the research)", 0, min=0, max=5000), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 5},
          anchors=("move from the prior close (gap gate)", "the scanner's +30% crossing (the gate's anchor)"))
def signals(ctx, p):
    """Long when the EPG participation gate opens and the name is up at least gap_pct from the prior close; leave when the gate closes."""
    gate = ctx.ind("epg_gate", "gate", hl_s=p["hl_s"], p_open=p["p_open"], p_close=p["p_close"], warmup_s=p["warmup_s"])
    on = _on(gate)
    prev = np.concatenate(([False], on[:-1]))
    window = np.cumsum(on & ~prev)                                  # which PASS window this point is in (1 = the first)
    ok = ~ctx.halted()
    if p["gap_pct"] > 0:
        gap = ctx.ind("gap_from_close")
        ok &= np.nan_to_num(gap, nan=-1e9) >= p["gap_pct"]
    sf = _on(ctx.ind("setup_filter", "qualified"))
    ok &= (window <= 1) | (sf if p["reentry"] else np.zeros_like(sf))
    if p["watermark_pct"] > 0:
        price = ctx.value("price")
        hi = _window_high(price, on)
        with np.errstate(invalid="ignore", divide="ignore"):
            dd = (hi - price) / hi
        ok &= ~(np.nan_to_num(dd, nan=0.0) > p["watermark_pct"] / 100.0)
    exit_ = _closed(gate)
    if p["luld_exit"]:
        near = np.nan_to_num(ctx.ind("luld_proximity", "down"), nan=1e9) < p["luld_pct"]
        exit_ = exit_ | (near & ctx.rth())
    return Plan(enter=on & ok, exit=exit_, exits=Exits(stop_bp=p["stop_bp"] or None), size=Size(notional=p["notional"]))
