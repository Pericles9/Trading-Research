"""Build indicator Sources from disk for the plotting layer, with the SAME code the terminal server uses (server.App.indicator_source / event_context / halts_for), so the
values plotted here are the values on the chart. The App is made without its constructor, which would start the minute-bar and kernel warm-up threads."""
from __future__ import annotations

import threading
from collections import OrderedDict

from ..day_store import DayStore, FolderIndex
from ..indicators._feed import DAY_MS
from ..meta import Catalog
from ..multiday import MultiDay
from ..server import App, load_settings



class Loader:
    def __init__(self, exclude_halts: bool | None = None):
        a = App.__new__(App)
        a.catalog = Catalog()
        a.store = DayStore(FolderIndex(), max_days=12)
        a.multi = MultiDay(a.store, a.store.folders)
        a.settings = dict(load_settings())
        if exclude_halts is not None:
            a.settings["exclude_halts"] = exclude_halts
        a._fcache, a._flock = OrderedDict(), threading.Lock()
        a._isrc, a._ilock, a._ctx, a._halts = OrderedDict(), threading.Lock(), {}, OrderedDict()
        a.multi.filtered = a.fday
        self.app = a

    def source(self, ticker: str, date: str, sessions_back: int = 3):
        """(Source, context) for one event: its own session plus up to `sessions_back` earlier ones (baselines such as lambda_ref read them)."""
        a = self.app
        lay = a.multi.layout(ticker.upper(), date)
        src = a.indicator_source(lay, 0.0, DAY_MS, sessions_back)
        return src, a.event_context(ticker.upper(), date)
