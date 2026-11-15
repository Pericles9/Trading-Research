"""LULD proximity: how far the last print is from the reconstructed limit-down and limit-up bands, in percent of the print.

hawkes-ofi-impact's Phase T exit (`LuldProximityExit`) fired when proximity = (price - lower band) / price fell below 2%, in regular hours only, on bands built from the
mean of the last five minutes of prints. This reads the terminal's own band reconstruction (`luld_bands`: re-evaluated every 30 s, the Plan's percentages, Amendment 18
doubling) instead of the research's per-tick mean, so it differs from the research's number by the difference between the two references. Regular hours of the event
day only. A display; the research's own test of this exit (Phase U) cost money on its sample (16 fires, mean -5.97%)."""
import numpy as np

from .base import Choice, Number, Output, Overlay, indicator
from .luld_bands import bands_at

TH = 2.0


@indicator(id="luld_proximity", selftest="light", name="LULD proximity (% to the bands)", pane="sub", unit="%", color="#e07a7a", category="Halts", halts="show",
           outputs=(Output("down", "to limit-down band"), Output("up", "to limit-up band", dash=True)), levels=(TH,), zero_based=True,
           overlays=(Overlay("down", "below", TH, "within 2% of the LULD floor", "#e07a7a"), Overlay("up", "below", TH, "within 2% of the LULD cap", "#e8a050")),
           params=(Choice("tier", "Tier", "2", [("2", "Tier 2 (most small caps)"), ("1", "Tier 1")]),))
def compute(feed, grid, p):
    """Percent of the last print above the lower band (solid) and below the upper band (dashed), regular hours of the event day.

    The research exited a long when the first fell under 2%: the price was within 2% of the limit-down band, where a halt becomes likely. The same 2% line is drawn for
    the upper band, where a rising stock pauses."""
    b = bands_at(feed, grid, p["tier"])
    px = feed.trades.last("price", grid)
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"down": (px - b["lower"]) / px * 100.0, "up": (b["upper"] - px) / px * 100.0}
