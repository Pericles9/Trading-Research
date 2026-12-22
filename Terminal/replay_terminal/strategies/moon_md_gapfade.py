"""moon_md gap fade (SHORT): on a session after the +30% day (run with settings.day_offset = 1..3), short the regular open when it gaps up at least `gap_min`% over the previous session's close,
cover at `flat_at` (default 15:55) or on a stop / target on the ask. One trade per event. Screened on 2020-22 minute bars first (research/moonshot/moon_md/screen2.py, screen3.py)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy
from Terminal.replay_terminal.indicators._feed import RTH_OPEN


@strategy(id="moon_md_gapfade", name="moon_md: short the gap-up open of a session after the +30% day", category="Agent",
          params=(Number("gap_min", "Open gap over the previous close (%)", 15.0, min=0, max=500),
                  Number("min_px", "Minimum price ($)", 1.0, min=0, max=1000),
                  Int("entry_window_s", "Entry only within this many seconds of 09:30", 120, min=1, max=3600),
                  Number("stop_bp", "Stop on the ask (bp above entry; 0 = none)", 0.0, min=0, max=50000),
                  Number("target_bp", "Target on the ask (bp below entry; 0 = none)", 0.0, min=0, max=10000),
                  Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          anchors=("previous session's regular close", "this session's 09:30 open"), settings={"session": "rth", "day_offset": 1}, sessions_back=1)
def signals(ctx, p):
    """Short at the first decision after 09:30 at which the first regular print is >= gap_min% over the previous close (within entry_window_s); flat at 15:55."""
    og = ctx.value("moon_md_sess.open_gap")
    px = ctx.value("price")
    early = (ctx.g >= RTH_OPEN) & (ctx.g < RTH_OPEN + p["entry_window_s"] * 1000.0)
    enter = early & ctx.rth() & ~ctx.halted() & (og >= p["gap_min"]) & (px >= p["min_px"])
    ex = Exits(stop_bp=p["stop_bp"] or None, target_bp=p["target_bp"] or None, flat_at="15:55")
    return Plan(enter=np.nan_to_num(enter).astype(bool), exits=ex, size=Size(notional=p["notional"]), max_trades=1, side="short")
