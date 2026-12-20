"""RSI on time bars (Wilder): closes of fixed bars aligned to 04:00, average gain over average loss with Wilder smoothing
(alpha = 1/n), restarted each session.

Shows the BAR path: build bars, compute any bar-level series with numpy (recursions are fine: a bar still forming at the clock is not
in the arrays), then read it on the grid with `bars.at`, which returns the last bar that had closed by g - lag. Fixed scale and
reference levels for the pane."""
import numpy as np

from .base import S, Choice, Int, indicator, Overlay


@indicator(id="rsi_bars", overlays=(Overlay("value", "above", 70.0, "RSI > 70", "#e0a526"), Overlay("value", "below", 30.0, "RSI < 30", "#5c9aff"),), name="RSI (bars)", pane="sub", unit="", color="#ef8f57", category="Oscillators",
           levels=(30, 50, 70), y_range=(0, 100),
           params=(Int("n", "Bars", 14, min=2, max=200), Choice("bar_s", "Bar", "60", [("10", "10 s"), ("30", "30 s"), ("60", "1 min"), ("300", "5 min")])))
def compute(feed, grid, p):
    """Wilder RSI of bar closes (bars aligned to 04:00, restarted each session)."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    if len(bars) == 0:
        return np.full(len(grid), np.nan)
    ch = bars.diff(bars.close)
    up, dn = bars.ema(np.where(ch > 0, ch, 0.0), alpha=1 / p["n"]), bars.ema(np.where(ch < 0, -ch, 0.0), alpha=1 / p["n"])
    with np.errstate(invalid="ignore", divide="ignore"):
        rsi = np.where(up + dn > 0, 100.0 * up / (up + dn), 50.0)
    rsi[np.isnan(ch)] = np.nan                                       # each session's first bar has no change yet
    return bars.at(rsi, grid)
