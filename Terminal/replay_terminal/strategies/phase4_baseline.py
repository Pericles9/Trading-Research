"""Ported strategy: the Phase 4 campaign backtest's Baseline, with its Campaign "vector check" as an option (research/phase_4_campaign/build_campaign.py), long only.

SOURCE. `simulate_trade_baseline` and `simulate_trade_campaign` in `research/phase_4_campaign/build_campaign.py` (constants FLIP end 09:45, SIM_END_ET 10:30, a 2.0x ATR(14) stop).
Baseline: enter at the first decision after 09:45 ET, stop `atr_mult` x the 14-bar ATR measured at 09:45, flat at 10:30. One trade per event. With `vector_check` on (the Campaign's entry): wait up to
`window_min` minutes after 09:45 for the price to be above the VWAP, and skip the event if it never is.

NOT PORTED, and why. The Filtered and Campaign arms select the top 25 % of events by the XGBoost regime score of Phase 3 (a model file that is not part of this tool) and the Campaign's vector check also
requires CVD > 0, which needs buy/sell trade signing and is not built; the Campaign's pyramiding (+50 % at +2 % on gap rank 1) and elastic leash (stop width by regime score) need that score and the
gap rank across events. Position size is a fixed notional, not 2 % of capital. DAY ANCHORS (D5): the clock times 09:45 and 10:30 are the research's, named here; this is not a burst-relative strategy."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, Toggle, strategy
from Terminal.replay_terminal.indicators._feed import RTH_OPEN, S


def _hhmm(minutes_after_open):
    t = 9 * 60 + 30 + int(minutes_after_open)
    return f"{t // 60:02d}:{t % 60:02d}"


@strategy(id="phase4_baseline", name="Phase 4 baseline: enter at 09:45, 2x ATR stop (long)", category="Ported: research/phase_4_campaign",
          params=(Int("entry_min", "Enter this many minutes after 09:30", 15, min=0, max=240), Int("end_min", "Flat this many minutes after 09:30", 60, min=5, max=380),
                  Number("atr_mult", "Stop: ATR multiples below entry", 2.0, min=0.5, max=10), Toggle("vector_check", "Campaign entry: wait for the price above the VWAP", False),
                  Int("window_min", "Vector-check window (minutes)", 5, min=1, max=60), Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          settings={"session": "rth", "step_s": 5},
          anchors=("clock time 09:45 ET (the research's FLIP end)", "clock time 10:30 ET (the research's SIM_END_ET)"))
def signals(ctx, p):
    """Long at the first decision after the entry time (optionally only once the price is above the VWAP), stop at atr_mult x the ATR at the entry time, flat at the end time."""
    t0 = RTH_OPEN + p["entry_min"] * 60 * S
    after = (ctx.g >= t0) & ~ctx.halted()
    stop_bp = None
    i0 = int(np.searchsorted(ctx.g, t0, "left"))
    if i0 < ctx.n:
        atr = ctx.ind("atr_bars", unit="pct")[i0]                    # the ATR at the entry time: known before any entry (an entry is never earlier)
        if np.isfinite(atr) and atr > 0:
            stop_bp = float(p["atr_mult"] * atr * 100.0)
    enter = after
    if p["vector_check"]:
        price, vw = ctx.value("price"), ctx.ind("vwap", start="premarket")
        with np.errstate(invalid="ignore"):
            enter = after & (price > vw) & (ctx.g <= t0 + p["window_min"] * 60 * S)
    return Plan(enter=enter, exits=Exits(stop_bp=stop_bp, flat_at=_hhmm(p["end_min"])), size=Size(notional=p["notional"]), max_trades=1)
