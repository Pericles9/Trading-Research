"""The scale space itself: a time x width colour map of one measure of the print stream under the causal half-Gaussian kernel.

Each column is a moment, each row a kernel width (seconds, log axis: narrow at the bottom). Read down a column to see how the picture changes with the window you
look through. The measures are the ones the scale-field work built: ln print rate; the concentration dL/dln s (blue: weight piled on the newest prints, a cluster ending now;
red: the nearest prints are far behind, a lull); n_eff (how many prints each cell rests on); the interval channel (mean log10 gap); and the Poisson departure D.
Cells where the kernel holds fewer than 8 effective prints are left blank ("blank where under-resolved"), so the lower edge of the colour IS the resolution floor, and the
white curve is s_min (= 4.51 / rate, from the 20 most recent prints), which that edge should follow. Every cell is causal (read at the last bin edge before the moment, from
rows before it) and every width costs a convolution, so a name's first request takes seconds on a busy day. Display only (D22 / D23 / D26): nothing here is a detector."""
import numpy as np

from . import _scale as sc
from .base import EULER_GAMMA, HG_NEFF_COEF, LN10, S, Choice, HeatMap, Int, Number, Output, indicator

LABELS = {"conc": "dL/dln s", "lograte": "ln prints/s", "neff": "log10 n_eff", "interval": "mean log10 gap (s)", "div": "D (decades)"}
RANGES = {"conc": (-1.0, 3.0, "div"), "lograte": (-2.0, 6.0, "seq"), "neff": (0.0, 3.5, "seq"), "interval": (-4.0, 1.0, "seq"), "div": (-0.6, 0.6, "div")}


def axis(p):
    lo = float(p["lo_s"])
    return np.geomspace(lo, max(float(p["hi_s"]), lo * 2.0), int(p["rows"]))


def scale(p):
    vmin, vmax, pal = RANGES[p["measure"]]
    return vmin, vmax, pal, LABELS[p["measure"]]


@indicator(id="scale_space_map", name="Scale space (time x width map)", pane="sub", unit="", color="#e8e8f0", category="Scale-space", selftest="light",
           selftest_params={"lo_s": 4.0, "hi_s": 64.0, "rows": 5},
           outputs=(Output("floor", "s_min", style="scale", width=1.5), Output("map", "scale space")),
           heatmap=HeatMap("map", axis, scale, unit="s", log=True, weight=2.6),
           params=(Choice("measure", "Show", "conc", [("conc", "concentration dL/dln s"), ("lograte", "ln print rate"), ("neff", "n_eff (log10)"),
                                                      ("interval", "mean log10 gap"), ("div", "Poisson departure D")]),
                   Number("lo_s", "Narrowest width (seconds)", 1.0, min=0.5, max=300, step=0.5), Number("hi_s", "Widest width (seconds)", 600.0, min=2, max=3600, step=10),
                   Int("rows", "Widths", 20, min=6, max=40), sc.collapse(), sc.blank()))
def compute(feed, grid, p):
    """One column per grid time, one row per width: the chosen measure, blank where the kernel is under-resolved."""
    where, gap = sc.cols(p)
    tr, mn, rows = feed.trades, sc.neff_min(p), axis(p)
    cols = []
    for s in rows:
        ms = float(s) * 1000.0
        with np.errstate(divide="ignore", invalid="ignore"):
            if p["measure"] == "conc":
                z = tr.kernel_concentration(grid, ms, where=where, min_neff=mn)
            elif p["measure"] == "lograte":
                z = np.log(tr.kernel_rate(grid, ms, where=where, min_neff=mn))
            elif p["measure"] == "neff":
                z = np.log10(tr.kernel_neff(grid, ms, where=where))
            elif p["measure"] == "interval":
                z = tr.kernel_mean(grid, ms, gap, min_neff=mn)
            else:
                z = tr.kernel_mean(grid, ms, gap, min_neff=mn) + np.log(tr.kernel_rate(grid, ms, where=where, min_neff=mn, per_ms=S)) / LN10 + EULER_GAMMA / LN10
        cols.append(z)
    rate = tr.adaptive_rate(grid, 20, where=where)
    with np.errstate(divide="ignore", invalid="ignore"):
        floor = 8.0 / (HG_NEFF_COEF * rate)
    return {"floor": floor, "map": np.stack(cols, axis=1)}
