"""Ported strategy: Bivariate Hawkes reactive momentum (v2), the unsigned subset, long only.

SOURCE. `research/Bivariate Strategy.md` (the companion note of `src/signals/bivariate_strategy.py`, whose source is not in this checkout: the defaults below are the note's).
Phase A, catalyst: a sigma-spike (`catalyst_sigma`, 3.5) of both the price's rate of change and the print intensity; the catalyst stays live for `catalyst_s` seconds and remembers its price.
Phase B, entry while a catalyst is live: gate 1 the price is at least `gate1_ratio` (0.98) of the catalyst price; gate 2 the intensity is in the top `top_pctile` percent of its recent past (50);
backside filter: not when the price is falling and the intensity declining. Phase C, exit: the intensity has decayed `peak_decay_pct` (25 %) from its peak since the catalyst, or `time_stop_s` (120 s).

NOT PORTED, and why. The research's intensity is the BUY intensity and its gate 3 is CVD > 0, and the SELL_DOM exit is sell intensity over 3x buy: all need buy/sell trade signing, which this program does
not build. Here the total-print intensity is used and gate 3 and SELL_DOM are absent. The time stop is unconditional (the research's applies only below 1 % profit, which depends on the entry). The peak is
the peak since the catalyst, not since the entry. The velocity-impulse fast path (4 sigma, 5 in a row) is not built. Catalyst timeout (`catalyst_s`) is not stated in the note: 60 s is an assumption."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="bivariate_momentum", name="Bivariate Hawkes momentum v2, unsigned subset (long)", category="Ported: research notes (src/signals)",
          params=(Number("catalyst_sigma", "Catalyst: spike of ROC and intensity above (sigma)", 3.5, min=0.5, max=10), Int("z_window_s", "Sigma window (s)", 900, min=60, max=3600),
                  Number("roc_min", "ROC window (min)", 1.0, min=0.5, max=30), Int("catalyst_s", "Catalyst live for (s)  [assumed]", 60, min=5, max=1800),
                  Number("gate1_ratio", "Gate 1: price / catalyst price at least", 0.98, min=0.5, max=1.5), Number("top_pctile", "Gate 2: intensity percentile at least (%)", 50, min=0, max=100),
                  Number("peak_decay_pct", "Exit: intensity decayed from its peak by (%)", 25, min=1, max=95), Int("time_stop_s", "Time stop (s)", 120, min=5, max=3600),
                  Number("stop_bp", "Stop (bp below entry)", 300, min=5, max=5000), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "all", "step_s": 1})
def signals(ctx, p):
    """Long within catalyst_s of a joint ROC and intensity spike, while the price holds near the catalyst price and the intensity is high; leave when the intensity fades or the clock runs out."""
    n, step = ctx.n, ctx.step_s
    price = ctx.value("price")
    lam = ctx.value("kalman_intensity.lam")
    w, m = int(p["z_window_s"]), p["roc_min"]
    zl = ctx.value(f"rz(kalman_intensity.lam, {w})")
    zr = ctx.value(f"rz(roc_price{{w_min={m:g}}}, {w})")
    pct = ctx.value(f"rpct(kalman_intensity.lam, {w})")
    roc = ctx.value(f"roc_price{{w_min={m:g}}}")
    dlam = ctx.value("diff(kalman_intensity.lam, 10)")
    s = p["catalyst_sigma"]
    spike = (np.nan_to_num(zl, nan=-1e9) > s) & (np.nan_to_num(zr, nan=-1e9) > s)
    idx = np.arange(n)
    last = np.maximum.accumulate(np.where(spike, idx, -1))              # the latest spike at or before each point
    live = (last >= 0) & ((idx - last) * step <= p["catalyst_s"])
    cat_price = np.where(last >= 0, price[np.maximum(last, 0)], np.nan)
    with np.errstate(invalid="ignore"):
        g1 = price >= p["gate1_ratio"] * cat_price
    g2 = np.nan_to_num(pct, nan=-1.0) * 100.0 >= p["top_pctile"]
    backside = (np.nan_to_num(roc, nan=0.0) < 0) & (np.nan_to_num(dlam, nan=0.0) < 0)
    enter = live & g1 & g2 & ~backside & ~ctx.halted()
    # the intensity's running peak since the catalyst (a loop over the grid: the peak restarts at each new spike)
    peak = np.full(n, np.nan)
    cur, prev_last = np.nan, -2
    for i in range(n):
        if last[i] != prev_last:
            cur, prev_last = np.nan, last[i]
        if last[i] >= 0 and np.isfinite(lam[i]):
            cur = lam[i] if not np.isfinite(cur) else max(cur, lam[i])
        peak[i] = cur
    with np.errstate(invalid="ignore"):
        decayed = lam < (1.0 - p["peak_decay_pct"] / 100.0) * peak
    return Plan(enter=enter, exit=np.nan_to_num(decayed, nan=0.0).astype(bool), exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["time_stop_s"]), size=Size(notional=p["notional"]), min_gap_s=30)
