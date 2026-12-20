"""Session VWAP: the volume-weighted average price of every print since the start (04:00 or 09:30 of the session), as of each time.

One helper call: `mean` over the prints since a session-relative anchor, weighted by size."""
from .base import RTH_OPEN, Choice, indicator


@indicator(id="vwap", name="Session VWAP", pane="price", unit="$", color="#e0a526", category="Price",
           params=(Choice("start", "Starts at", "premarket", [("premarket", "04:00 (whole session)"), ("rth", "09:30 (regular open)")]),))
def compute(feed, grid, p):
    """Volume-weighted average price of every print since the start, as of each time."""
    return feed.trades.mean("price", grid, since=0.0 if p["start"] == "premarket" else RTH_OPEN, weights="size")
