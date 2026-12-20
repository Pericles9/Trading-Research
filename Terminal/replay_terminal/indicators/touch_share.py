"""Share of prints at the touch: the fraction of recent prints that traded AT the prevailing best bid or best ask, as a time-decayed (EMA) average.

UNSIGNED. A print counts once whether it hit the bid or lifted the ask (the two are not told apart), and a print inside the spread counts as not at the
touch. No buy / sell classification is involved. The quote is the last valid quote at or before the print in the same session; prints with no such quote yet are
skipped (not counted as misses). 100 % means every recent print was at the touch; a print priced inside the spread pulls it down. `or_through` also counts
prints outside the touch (at or below the bid, at or above the ask), which a stale quote produces on a fast tape."""
from .base import S, Choice, Number, Output, indicator


@indicator(id="touch_share", name="Prints at the bid or ask (EMA share)", pane="sub", unit="%", color="#6fb3d9", category="Book", zero_based=True, levels=(50,),
           outputs=(Output("value", "share at the touch"),),
           params=(Number("half_life_s", "EMA half-life (s)", 30, min=1, max=3600),
                   Choice("weight", "Each print counts", "print", [("print", "once"), ("size", "by its size")]),
                   Choice("count", "At the touch means", "at", [("at", "exactly at the bid or ask"), ("or_through", "at, or outside, the bid / ask")])))
def compute(feed, grid, p):
    """100 x the time-decayed mean (half-life) of [print price is at the prevailing bid or ask]."""
    col = "at_or_through" if p["count"] == "or_through" else "at_touch"
    return 100.0 * feed.trades.ema(col, grid, half_life_ms=p["half_life_s"] * S, weights="size" if p["weight"] == "size" else None)
