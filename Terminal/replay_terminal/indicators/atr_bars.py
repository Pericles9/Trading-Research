"""Average true range and Amihud illiquidity, on time bars.

`atr_bars`: Wilder's ATR (smoothing 1/n) of the true range max(high - low, |high - previous close|, |low - previous close|), in dollars or as a percent of the close;
restarts each session. `amihud_bars`: the mean over n bars of |bar return| per dollar traded (basis points per $1M): how much the price moved per dollar that changed hands
(the regime notebook's liquidity-shock ingredient). Both are ordinary bar statistics."""
import numpy as np

from .base import S, Choice, Int, Output, Toggle, indicator

BAR = Choice("bar_s", "Bar", "60", [("10", "10 s"), ("30", "30 s"), ("60", "1 min"), ("300", "5 min")])


@indicator(id="atr_bars", name="ATR (bars, Wilder)", pane="sub", unit="", color="#e0b060", category="Oscillators", zero_based=True,
           outputs=(Output("value", "ATR"),),
           params=(Int("n", "Bars", 14, min=2, max=200), BAR, Choice("unit", "Unit", "pct", [("pct", "% of the close"), ("usd", "$")])))
def compute(feed, grid, p):
    """Wilder-smoothed true range of the bars closed by the clock."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    if len(bars) < 2:
        return np.full(len(grid), np.nan)
    pc = np.concatenate(([np.nan], bars.close[:-1]))
    pc = np.where(np.concatenate(([True], bars.session[1:] != bars.session[:-1])), np.nan, pc)          # no previous close across sessions
    tr = np.nanmax(np.vstack([bars.high - bars.low, np.abs(bars.high - pc), np.abs(bars.low - pc)]), axis=0)
    atr = bars.ema(tr, alpha=1.0 / p["n"])
    with np.errstate(invalid="ignore", divide="ignore"):
        return bars.at(atr / bars.close * 100.0 if p["unit"] == "pct" else atr, grid)


@indicator(id="amihud_bars", name="Amihud illiquidity (bars)", pane="sub", unit="bp / $M", color="#d07a60", category="Oscillators", zero_based=True,
           outputs=(Output("value", "|ret| per $M"),),
           params=(Int("n", "Bars averaged", 30, min=3, max=500), BAR, Toggle("log", "Plot log10", True)))
def compute_amihud(feed, grid, p):
    """Mean over the last n bars of |close-to-close log return| x 1e4 / (dollars traded in the bar / 1e6)."""
    bars = feed.trades.bars(int(p["bar_s"]) * S)
    if len(bars) < 3:
        return np.full(len(grid), np.nan)
    r = bars.diff(np.log(bars.close))
    dollars = bars.vwap * bars.volume
    with np.errstate(invalid="ignore", divide="ignore"):
        a = np.where(dollars > 0, np.abs(r) * 1e4 / (dollars / 1e6), np.nan)
    m = bars.rolling(a, int(p["n"]), "mean")
    with np.errstate(invalid="ignore", divide="ignore"):
        return bars.at(np.log10(m) if p["log"] else m, grid)
