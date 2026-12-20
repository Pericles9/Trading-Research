"""Relationship plots for indicators, price outcomes and anything else the terminal can compute: regression plots, binned distributions, residual diagnostics, lead / lag,
scatter matrices, rolling relationships, slope forests. Standalone offline Plotly files, one chart per file, each with its caption, n, and an honest uncertainty.

    from Terminal.replay_terminal.plotting import plot, plot_many, Dataset, view
    plot("regplot", events=[("MLGO", "2024-02-08")], x="hawkes_excitation", y="fwd(price, 60)", session="rth", fits=("ols", "theilsen"), fan=True)

Layers (each usable alone):  expr.py (what you plot: expressions over indicators, builtins and transforms)  ->  data.py (Dataset -> Table on a common grid)  ->
fits.py (estimators: HAC OLS, Theil-Sen, Huber, quantile, bootstrap, n_eff)  ->  views.py (a registry of views: `@view`)  ->  render.py (plot / plot_many).
Command line:  python -m Terminal.replay_terminal.plotting --help"""
from . import expr, fits, regime
from .data import Dataset, Table
from .render import OUT, Chart, build, plot, plot_many
from .views import VIEWS, Result, view

__all__ = ["plot", "plot_many", "build", "Dataset", "Table", "Chart", "VIEWS", "view", "Result", "expr", "fits", "regime", "OUT"]
