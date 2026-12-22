"""moon_md overnight short (SHORT, multi-day): on the +30% event day, short near the close (entry minute `entry_min` after 15:00, default 15:55) when the last print is at least `gain_min`% above the
prior session's close; hold overnight and cover at settings.hold_exit of the session settings.hold_sessions later (default T+1 15:55), or on a stop / target on the ask watched in regular hours only.
One trade per event. Screened on 2020-22 minute bars first (research/moonshot/moon_md/screen2.py)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy
from Terminal.replay_terminal.indicators._feed import H


@strategy(id="moon_md_overnight", name="moon_md: short the +30% day's close, cover a session or more later", category="Agent",
          params=(Number("gain_min", "Last vs previous close (%)", 50.0, min=-100, max=5000),
                  Number("min_px", "Minimum price ($)", 1.0, min=0, max=1000),
                  Int("entry_min", "Entry minute after 15:00 (55 = 15:55)", 55, min=0, max=59),
                  Number("stop_bp", "Stop on the ask (bp above entry; 0 = none)", 0.0, min=0, max=50000),
                  Number("target_bp", "Target on the ask (bp below entry; 0 = none)", 0.0, min=0, max=10000),
                  Number("notional", "Size ($ per trade)", 2000, min=100, max=1e6)),
          anchors=("previous session's regular close", "15:55 of the event day"), settings={"session": "rth", "hold_sessions": 1, "hold_exit": "15:55"}, sessions_back=1)
def signals(ctx, p):
    """Short in the minute starting at 15:00 + entry_min when the last print is >= gain_min% over the previous close; the hold and its exit time come from the settings."""
    gap = ctx.value("moon_md_sess.gap")
    px = ctx.value("price")
    t0 = 11.0 * H + p["entry_min"] * 60_000.0
    win = (ctx.g >= t0) & (ctx.g < t0 + 60_000.0)
    enter = win & ctx.rth() & ~ctx.halted() & (gap >= p["gain_min"]) & (px >= p["min_px"])
    ex = Exits(stop_bp=p["stop_bp"] or None, target_bp=p["target_bp"] or None)
    return Plan(enter=np.nan_to_num(enter).astype(bool), exits=ex, size=Size(notional=p["notional"]), max_trades=1, side="short")
