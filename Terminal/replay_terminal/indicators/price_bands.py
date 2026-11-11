"""Rolling price bands: the mean print price over the trailing window, plus and minus k standard deviations (Bollinger-style, on a
TIME window of prints, not on bars). Optionally size-weighted.

Shows: three outputs, a shaded band between two of them (`fills`), a Number with a step."""
from .base import S, Choice, Int, Number, Output, indicator


@indicator(id="price_bands", name="Price bands (mean ± k·sd)", pane="price", unit="$", color="#b388ff", category="Price",
           outputs=(Output("upper", "upper", width=1), Output("mid", "mean"), Output("lower", "lower", width=1)),
           fills=(("upper", "lower"),),
           params=(Int("window_s", "Window (seconds)", 300, min=10, max=7200), Number("k", "Width (sd)", 2.0, min=0.5, max=5, step=0.5),
                   Choice("weight", "Each print counts", "print", [("print", "once"), ("size", "by its size")])))
def compute(feed, grid, p):
    """Mean print price over the trailing window, plus and minus k standard deviations."""
    w = "size" if p["weight"] == "size" else None
    tr, win = feed.trades, p["window_s"] * S
    m = tr.mean("price", grid, window_ms=win, weights=w)
    sd = tr.std("price", grid, window_ms=win, weights=w)
    return {"upper": m + p["k"] * sd, "mid": m, "lower": m - p["k"] * sd}
