"""Fast and slow EMA of the print price, on TIME (a half-life), not on a number of bars: a print half_life old weighs half as much as
a new one, however many prints came in between. Two outputs drawn over the price; `weights="size"` makes it volume-weighted.

Shows: several outputs (return a dict), dashed line, a Toggle parameter."""
from .base import S, Number, Output, Toggle, indicator


@indicator(id="ema_prints", name="EMA of prints (time)", pane="price", unit="$", color="#35c0d6", category="Price",
           outputs=(Output("fast", "fast"), Output("slow", "slow", dash=True)),
           params=(Number("fast_s", "Fast half-life (s)", 30, min=1, max=3600), Number("slow_s", "Slow half-life (s)", 300, min=1, max=14400),
                   Toggle("by_volume", "Weight by size", False)))
def compute(feed, grid, p):
    """Exponentially time-weighted average of print prices, fast and slow half-lives."""
    w = "size" if p["by_volume"] else None
    tr = feed.trades
    return {"fast": tr.ema("price", grid, half_life_ms=p["fast_s"] * S, weights=w),
            "slow": tr.ema("price", grid, half_life_ms=p["slow_s"] * S, weights=w)}
