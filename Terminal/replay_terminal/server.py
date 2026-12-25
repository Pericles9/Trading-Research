"""aiohttp backend. Read-only on the dataset. Bulk data goes out as packed column buffers (lod.pack), metadata as JSON.

Heavy numpy work runs in a thread pool so the event loop (and cancelled requests) stay responsive.
D40: 2025 dates are refused (403) unless the `show_sealed_2025` setting is on; the setting persists in user/settings.json.
"""
from __future__ import annotations

import asyncio
import json
import posixpath
import re
import zlib
import threading
import time
from collections import OrderedDict
from pathlib import Path

import numpy as np
import orjson
from aiohttp import web

from . import config as C
from . import lod
from . import replay
from . import dayinfo
from .tracks import TrackBuilder
from .multiday import DAY_MS, MultiDay
from .day_store import DayStore, FolderIndex, NS
from . import halts as HLT
from . import indicators as IND
from . import userdata as UD
from . import iconset
from . import plotting as PL
from .meta import Catalog, SEALED_FROM, session_start, conditions_dictionary, markers_for, prior_close_for, rth_bounds, session_window
from .mbo_store import MboStore
from .order_life import OrderStore
from .pause_calls import PauseCalls

STATIC = C.APP_DIR / "static"
VENDOR = C.APP_DIR / "vendor"
SETTINGS_PATH = C.USER_DIR / "settings.json"
DEFAULT_SETTINGS = {"show_sealed_2025": False,
                    "exclude_halts": True,           # indicators leave detected halts out (halts.py: certain + probable): rows dropped, durations on the active clock, blank inside
                    "start_prior_close": True,       # ON by default. Replay starts at the regular close of the prior session instead of 04:00 of the calendar day
                    "theme": {}}                     # colour overrides from the theme editor: {key: '#rrggbb'}, keys in THEME_KEYS (static/app/theme.js)
THEME_KEYS = ("bg", "panel", "line", "text", "dim", "accent", "buy", "sell", "chartBg", "chartGrid")


def _json(data, status=200):
    return web.Response(body=orjson.dumps(data, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS),
                        content_type="application/json", status=status)


_IMPORT = re.compile(r"""^\s*(?:import|export)\b[^;'"]*?\bfrom\s*['"](\.[^'"]+)['"]""", re.M)


def module_closure(entry: str) -> list[str]:
    """The URLs of a browser module and everything it imports statically, nearest first."""
    out, todo = [], [entry]
    while todo:
        u = todo.pop(0)
        if u in out:
            continue
        try:
            text = (C.APP_DIR / u.lstrip("/")).read_text(encoding="utf-8")
        except OSError:
            continue
        out.append(u)
        todo += [posixpath.normpath(posixpath.join(posixpath.dirname(u), m)) for m in _IMPORT.findall(text)]
    return out


def load_settings() -> dict:
    try:
        saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return {**DEFAULT_SETTINGS, **{k: v for k, v in saved.items() if k in DEFAULT_SETTINGS}}       # keys this version no longer has are dropped
    except Exception:
        return dict(DEFAULT_SETTINGS)


def save_settings(s: dict) -> None:
    C.USER_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(s, indent=2), encoding="utf-8")


class App:
    def __init__(self):
        self.catalog = Catalog()
        self.store = DayStore(FolderIndex(), max_days=12)           # up to 7 sessions of a name are held for the multi-day chart
        self.multi = MultiDay(self.store, self.store.folders)
        self.settings = load_settings()
        self.cond_names = conditions_dictionary()
        self.minute_bars = dayinfo.MinuteBars()
        self.tracks = TrackBuilder(self.store.folders)
        self.mbo = MboStore()                                   # purchased Nasdaq MBO event-days (data/databento_mbo); a chart layer, display only
        self.orders = OrderStore(self.mbo)                      # the same days order by order: the order map, the queue and the leg / pause strip (order_life.py)
        self.pause_calls = PauseCalls()
        self._fcache: OrderedDict = OrderedDict()              # (ticker, date, codes) -> (source Day, filtered Day); print filters, 2 kept
        self._flock = threading.Lock()
        self._isrc: OrderedDict = OrderedDict()                # indicator Sources (see indicator_source)
        self._ilock = threading.Lock()
        self._ctx: dict = {}                                    # (ticker, date) -> event context for indicators
        self._halts: OrderedDict = OrderedDict()                # (ticker, date) -> (source Day, [Halt]); see halts_for
        self.multi.filtered = self.fday
        self._cal_rows: dict = {}                               # (show sealed, in scope only) -> calendar rows; the catalog never changes while the server runs
        threading.Thread(target=self.calendar, args=(True,), daemon=True, name="calendar-warmup").start()       # also builds the exchange calendar (seconds) before the first page asks
        threading.Thread(target=self.minute_bars.warm, daemon=True).start()      # first DuckDB query costs ~30 s; pay it off the request path
        threading.Thread(target=lambda: __import__("Terminal.replay_terminal.indicators._hawkes", fromlist=["_kernels"])._kernels(), daemon=True).start()   # compile the Hawkes kernels now, not in the first request

    def calendar(self, in_scope_only: bool) -> list:
        """The day list of the calendar strip: events per day, purchased MBO days (`n_mbo`), and events whose ticks are on this machine (`n_ticks`)."""
        show = bool(self.settings["show_sealed_2025"])
        key = (show, in_scope_only)
        rows = self._cal_rows.get(key)
        if rows is None:
            session_start("2024-01-03")                         # the exchange calendar's first use is slow: here, not in a page's request
            rows = self.catalog.calendar(show, in_scope_only=in_scope_only)
            have = {(t, d) for t, v in self.store.folders.by_ticker.items() for d, _ in v}
            c = self.catalog.df[self.catalog.df.in_scope.astype(bool)]
            nt: dict = {}
            for t, d in zip(c.ticker, c.date):
                if (t, d) in have:
                    nt[d] = nt.get(d, 0) + 1
            for r in rows:
                r["n_ticks"] = nt.get(r["d"], 0)
            self._cal_rows[key] = rows
        nm = self.mbo.n_by_date()                               # 2025 only appears when the sealed setting shows it
        return [{**r, "n_mbo": nm.get(r["d"], 0)} for r in rows]

    def fday(self, tk: str, date: str, cx=()):
        """The day with every print carrying one of the condition codes `cx` hidden (the plain day when cx is empty)."""
        day = self.store.get(tk, date)
        if not cx:
            return day
        key = (tk, date, tuple(cx))
        with self._flock:
            ent = self._fcache.get(key)
            if ent and ent[0] is day:
                self._fcache.move_to_end(key)
                return ent[1]
        fd = lod.filter_trades(day, cx)
        with self._flock:
            self._fcache[key] = (day, fd)
            while len(self._fcache) > 2:
                self._fcache.popitem(last=False)
        return fd

    def event_context(self, tk: str, date: str) -> dict:
        """Per-event facts an indicator may read (feed.context): the tick-derived prior RTH close, the +30% crossing time (ms on the axis,
        0 = 04:00 of the event day), and the SEC cover-page share count as of before t0 (F1; never the vendor float, D27)."""
        key = (tk, date)
        with self._ilock:
            hit = self._ctx.get(key)
        if hit is not None:
            return hit
        ev = self.catalog.event(tk, date) or {}

        def num(x):
            try:
                x = float(x)
            except (TypeError, ValueError):
                return None
            return x if np.isfinite(x) else None
        ctx = {"prior_close": num(prior_close_for(self.catalog, self.store, tk, date).get("price")),
               "shares_outstanding": num(ev.get("shs_shares_outstanding"))}
        tau = num(ev.get("tau_ns"))
        ctx["tau_ms"] = None if tau is None else (int(tau) - session_window(date)[2]) / 1e6
        df = self.catalog.df
        prior = sorted({str(x) for x in df[(df.ticker == tk) & (df.date < date) & df.in_scope.astype(bool)].date.dropna()})
        ctx.update({"ticker": tk, "date": date, "prior_events": prior, "first_seen": not prior})     # earlier in-scope events of this name (dates only: known before the day)
        with self._ilock:
            self._ctx[key] = ctx
        return ctx

    def halts_for(self, tk: str, date: str) -> list:
        """The halts of one session (halts.py), from the UNFILTERED day (a print filter must not hide the reopen cross). Cached per loaded day."""
        day = self.store.get(tk, date)
        key = (tk, date)
        with self._ilock:
            ent = self._halts.get(key)
            if ent is not None and ent[0] is day:
                self._halts.move_to_end(key)
                return ent[1]
        hs = HLT.detect(day.trades.cols, day.quotes.cols if day.quotes.n else None, rth_bounds(date), end_ns=day.t2000) if day.trades.n >= 2 else []
        with self._ilock:
            self._halts[key] = (day, hs)
            while len(self._halts) > 24:
                self._halts.popitem(last=False)
        return hs

    def indicator_source(self, lay, lo_ms: float, hi_ms: float, sessions_back: int, cx=()):
        """The uncut rows indicators read: the sessions whose slot overlaps [lo_ms, hi_ms] plus `sessions_back` earlier ones, on the
        chart axis. Built once per (name, day, filter, sessions) and kept (2), so its prefix sums and caches are reused by every
        request while the clock plays (each stream's caches are capped, see _feed._Base.BUDGET); rebuilt when a day is reloaded."""
        sess = [s for s in lay.sessions if s["off_ms"] < max(hi_ms, lo_ms + 1.0) and s["off_ms"] + DAY_MS > lo_ms]   # a window ending exactly at 20:00 does not pull in the next session
        if not sess:
            sess = [lay.at(hi_ms)]
        i0 = lay.sessions.index(sess[0])
        sess = lay.sessions[max(0, i0 - int(sessions_back)): i0] + sess
        days = self.multi.days(lay, sess, cx)
        skip = bool(self.settings.get("exclude_halts"))
        key = (lay.ticker, lay.date, tuple(cx), tuple(s["date"] for s in sess), skip)
        with self._ilock:
            ent = self._isrc.get(key)
            if ent and all(a is b for a, b in zip(ent[0], (days[s["date"]] for s in sess))):
                self._isrc.move_to_end(key)
                return ent[1]
        hl = [self.halts_for(lay.ticker, s["date"]) for s in sess] if skip else None
        src = IND.Source.from_days([(days[s["date"]], float(s["off_ms"])) for s in sess], [s["date"] for s in sess], hl)
        from .indicators import _market as MK
        show = bool(self.settings.get("show_sealed_2025"))
        src.market = MK.Provider({float(s["off_ms"]): s["date"] for s in sess if show or s["date"] < SEALED_FROM}, self.catalog.df, lay.ticker)   # feed.market: the other names of each session (2025 only when shown)
        from .indicators import _mbo as MB
        src.mbo = MB.Provider({float(s["off_ms"]): s["date"] for s in sess}, lay.ticker)   # feed.mbo: the Nasdaq book of each session the archive bought (never 2025)
        with self._ilock:
            self._isrc[key] = (tuple(days[s["date"]] for s in sess), src)
            while len(self._isrc) > 2:
                self._isrc.popitem(last=False)
        return src

    def sealed_blocked(self, date: str) -> bool:
        return date >= SEALED_FROM and not self.settings.get("show_sealed_2025")


def make_app() -> web.Application:
    A = App()
    routes = web.RouteTableDef()
    run = lambda fn, *a: asyncio.get_running_loop().run_in_executor(None, fn, *a)

    def q(req, name, cast=str, default=None):
        v = req.query.get(name)
        return default if v in (None, "") else cast(v)

    def day_args(req):
        tk, date = q(req, "ticker"), q(req, "date")
        if not tk or not date:
            raise web.HTTPBadRequest(text="ticker and date required")
        if A.sealed_blocked(date):
            raise web.HTTPForbidden(text=json.dumps({"error": "sealed", "detail": "2025 is sealed (D40); enable show_sealed_2025"}),
                                    content_type="application/json")
        return tk.upper(), date

    def cx_of(req):
        """`cx=3,7`: condition codes whose prints are hidden (print filter). Sorted, deduplicated, at most 64."""
        raw = req.query.get("cx", "")
        try:
            return tuple(sorted({int(x) for x in raw.split(",") if x.strip() != ""}))[:64]
        except ValueError:
            raise web.HTTPBadRequest(text="cx must be a comma list of integers")

    def window(req, day):
        """t0/t1/clock arrive as float ms since 04:00 ET and become exact ns here."""
        ms = lambda name, dflt: day.t0400 + int(round(float(req.query[name]) * 1e6)) if name in req.query else dflt
        t0, t1 = ms("t0", day.t0400), ms("t1", day.t2000)
        clock = ms("clock", None) if "clock" in req.query else None
        return max(t0, day.t0400), min(t1, day.t2000), clock

    @routes.get("/api/icons")
    async def get_icons(req):
        """The static/icons folder as {name: {vb, body}} (iconset.py); read on every request, so a dropped-in file shows on reload."""
        return _json(iconset.bundle(STATIC / "icons"))

    @routes.get("/api/settings")
    async def get_settings(req):
        return _json(A.settings)

    @routes.post("/api/settings")
    async def post_settings(req):
        body = await req.json()
        for k in DEFAULT_SETTINGS:
            if k in body:
                if k == "theme":
                    t = body[k] if isinstance(body[k], dict) else {}
                    A.settings[k] = {tk: v for tk, v in t.items() if tk in THEME_KEYS and isinstance(v, str) and len(v) == 7 and v[0] == "#"
                                     and all(ch in "0123456789abcdefABCDEF" for ch in v[1:])}
                else:
                    A.settings[k] = bool(body[k])
        save_settings(A.settings)
        return _json(A.settings)

    @routes.get("/api/calendar")
    async def calendar(req):
        scope_all = q(req, "scope", default="in") == "all"
        days = await run(A.calendar, not scope_all)
        return _json({"days": days, "show_sealed_2025": A.settings["show_sealed_2025"]})

    @routes.get("/api/events")
    async def events(req):
        date = q(req, "date")
        if A.sealed_blocked(date):
            return _json({"error": "sealed"}, 403)
        in_scope = q(req, "in_scope", default="0") == "1"

        def work():
            evs = A.catalog.events(date, A.settings["show_sealed_2025"], in_scope_only=in_scope)
            for r in evs:
                r["has_mbo"] = A.mbo.has(r["ticker"], date)     # a purchased Nasdaq MBO day (the Events panel's "MBO only" filter)
                r["has_ticks"] = A.store.has_ticks(r["ticker"], date)        # can it be drawn at all on this machine?
            return {"date": date, **session_start(date), "events": evs, "n_mbo": sum(1 for r in evs if r["has_mbo"])}
        return _json(await run(work))

    @routes.get("/api/day")
    async def day_meta(req):
        tk, date = day_args(req)

        def work():
            day = A.store.get(tk, date)
            prior = prior_close_for(A.catalog, A.store, tk, date)
            rb = rth_bounds(date)
            mk = markers_for(A.catalog, day, prior, A.halts_for(tk, date))
            for m in mk:                                   # ms since 04:00 ET for the chart (ns ints exceed JS 2^53)
                m["t_ms"] = (m["t_ns"] - day.t0400) / 1e6
                if "t_end_ns" in m:
                    m["t_end_ms"] = (m["t_end_ns"] - day.t0400) / 1e6
                if "known_ns" in m:
                    m["known_ms"] = (m["known_ns"] - day.t0400) / 1e6
            lay = A.multi.layout(tk, date)
            sessions = []
            for sx in lay.sessions:
                rb2 = rth_bounds(sx["date"])
                sessions.append({"date": sx["date"], "k": sx["k"], "off_ms": sx["off_ms"], "t0400_ns_s": sx["t0400_ns_s"], "n_trades": sx["n_trades"],
                                 "data_ms": sx["data_ms"], "rth_ms": None if rb2 is None else [sx["off_ms"] + (rb2[0] - sx["t0400_ns"]) / 1e6, sx["off_ms"] + (rb2[1] - sx["t0400_ns"]) / 1e6]})
            tm = day.meta.get("trades") or {}
            data_ms = None
            if tm.get("first_ts") is not None:
                data_ms = [(tm["first_ts"] - day.t0400) / 1e6, (tm["last_ts"] - day.t0400) / 1e6]
            return {"data_ms": data_ms, "ticker": tk, "date": date, "t0400_ns": day.t0400, "t0400_ns_s": str(day.t0400), "t2000_ns": day.t2000,
                    "rth_ms": None if rb is None else [(rb[0] - day.t0400) / 1e6, (rb[1] - day.t0400) / 1e6],
                    "day_ms": (day.t2000 - day.t0400) / 1e6, "trades": day.meta.get("trades"), "quotes": day.meta.get("quotes"),
                    "prior_close": prior, "markers": mk, "sessions": sessions, "axis_ms": [lay.lo, lay.hi],
                    "event": A.catalog.event(tk, date), "sealed_day": date >= SEALED_FROM, "start": session_start(date),
                    "mbo": A.mbo.info(tk, date)}
        return _json(await run(work))

    @routes.get("/api/mbo")
    async def mbo(req):
        """Nasdaq MBO top of book for one event-day (mbo_store.py): rows of {t ms, bid, ask, rbid, rask (round-lot), bsz, asz} in [t0, t1],
        clipped at `clock` before anything else. The sealed-year check is day_args' (the same as every other data route)."""
        tk, date = day_args(req)

        def work():
            h, a = A.mbo.view(tk, date, q(req, "t0", float, 0.0), q(req, "t1", float, DAY_MS), q(req, "clock", float),
                              q(req, "nbins", int, 2048), q(req, "raw_budget", int, 120_000))
            h["req"] = q(req, "seq", int)
            return lod.pack(h, a)
        return web.Response(body=await run(work), content_type="application/octet-stream")

    def gz(res) -> web.Response:
        """A packed MBO body (body, ms spent computing it), gzip level 1 when it is big enough to matter (the dense heat raster is mostly runs of equal bytes:
        3.8 MB -> tens of kB); the browser inflates it natively. `Server-Timing` says what the server spent, so a slow answer can be told from a slow machine."""
        body, ms = res
        t = time.perf_counter()
        hd = {}
        if len(body) >= 4096:
            co = zlib.compressobj(1, zlib.DEFLATED, 31)
            body = co.compress(body) + co.flush(); hd["Content-Encoding"] = "gzip"
        hd["Server-Timing"] = f"calc;dur={ms:.1f}, gzip;dur={(time.perf_counter() - t) * 1000:.1f}"
        return web.Response(body=body, content_type="application/octet-stream", headers=hd)

    @routes.get("/api/mbo/heat")
    async def mbo_heat(req):
        """The Bookmap-style layer at full resolution: a dense byte raster out[row, col] = 2 * q + side (q = log-quantised resting size, side 1 = ask) of Nasdaq
        resting size for [t0, t1] ms x [p0, p1] price, columns on the fixed 1-2-5 ladder at most `px_ms` wide, rows one tick or `rows_px`-many (mbo_store.MboStore.heat).
        `agg` = peak | mean. Pass `bin_ns`, `h`, `p0`, `ny` to extend a picture already held on its own grid. Clipped at `clock` before aggregation."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            p0, p1 = q(req, "p0", float), q(req, "p1", float)
            if p0 is None or p1 is None or not (p1 > p0 > 0):
                raise web.HTTPBadRequest(text="p0 < p1, both > 0, required")
            hh, ny = q(req, "h", float), q(req, "ny", int)
            if (hh is None) != (ny is None):
                raise web.HTTPBadRequest(text="h and ny go together")
            if hh is not None and not (hh > 0 and 1 <= ny <= 4000):
                raise web.HTTPBadRequest(text="h > 0 and 1 <= ny <= 4000")
            agg = q(req, "agg", default="peak")
            if agg not in ("peak", "mean"):
                raise web.HTTPBadRequest(text="agg is peak or mean")
            h, a = A.mbo.heat(tk, date, q(req, "t0", float, 0.0), q(req, "t1", float, DAY_MS), p0, p1, q(req, "clock", float),
                              px_ms=q(req, "px_ms", float), rows_px=q(req, "rows_px", int), bin_ns=q(req, "bin_ns", int), h=hh, ny=ny, agg=agg)
            h["req"] = q(req, "seq", int)
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/trades")
    async def mbo_trades(req):
        """Nasdaq prints (MBO action T) with the exchange-reported aggressor side, raw up to `budget`, else summed per (bin_ns, row_h, side); clipped at `clock` first."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            h, a = A.mbo.trades(tk, date, q(req, "t0", float, 0.0), q(req, "t1", float, DAY_MS), q(req, "clock", float), min(q(req, "budget", int, 4000), 50000),
                                q(req, "bin_ns", int), q(req, "row_h", float))
            h["req"] = q(req, "seq", int)
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/book")
    async def mbo_book(req):
        """Nasdaq book at time `t` ms (clipped at `clock`): per price level in [p0, p1] the resting size and order count on each side."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            p0, p1 = q(req, "p0", float, 0.0), q(req, "p1", float, 1e9)
            h, a = A.mbo.book(tk, date, q(req, "t", float, 0.0), p0, p1, q(req, "clock", float))
            h["req"] = q(req, "seq", int)
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/ladder")
    async def mbo_ladder(req):
        """The L2 panel's feed: the Nasdaq L3 book summed per price level at time `t` ms (clipped at `clock` first), the `depth` best levels of each side
        nearest the touch first, with whole-book totals, the best round-lot prices and the last Nasdaq print (mbo_store.MboStore.ladder)."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            h, a = A.mbo.ladder(tk, date, q(req, "t", float, 0.0), q(req, "depth", int, 15), q(req, "clock", float))
            h["req"] = q(req, "seq", int)
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/orders")
    async def mbo_orders(req):
        """The order map: every displayed Nasdaq order that rested in [t0, t1] ms x [p0, p1], as it stood at `clock` (one that ended later is still resting),
        plus the prints that met no displayed order (order_life.OrderStore.orders). Over `budget`, the ones with the most shares x time; the header says n of n_match."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            p0, p1 = q(req, "p0", float), q(req, "p1", float)
            show = q(req, "show", default="all")
            if p0 is None or p1 is None or not p1 > p0:
                raise web.HTTPBadRequest(text="p0 < p1 required")
            if show not in ("all", "filled", "pulled", "moved", "resting"):
                raise web.HTTPBadRequest(text="show is all, filled, pulled, moved or resting")
            h, a = A.orders.orders(tk, date, q(req, "t0", float, 0.0), q(req, "t1", float, DAY_MS), p0, p1, q(req, "clock", float), budget=min(max(q(req, "budget", int, 20000), 1), 60000),
                                   min_sz=q(req, "min_sz", int, 0), min_life_ms=q(req, "min_life", float, 0.0), show=show)
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/flow")
    async def mbo_flow(req):
        """Per-bin order flow near the touch, split into added / filled / moved / pulled by side, with the touch and the resting depth (order_life.OrderStore.flow)."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            h, a = A.orders.flow(tk, date, q(req, "t0", float, 0.0), q(req, "t1", float, DAY_MS), q(req, "clock", float), bins=min(max(q(req, "bins", int, 400), 10), 2000))
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/queue")
    async def mbo_queue(req):
        """The orders resting at time `t` (clipped at `clock`), front of the queue first, for the best `depth` levels of each side (order_life.OrderStore.queue)."""
        tk, date = day_args(req)

        def work():
            t_start = time.perf_counter()
            h, a = A.orders.queue(tk, date, q(req, "t", float, 0.0), min(max(q(req, "depth", int, 10), 1), 60), q(req, "clock", float), recent_ms=min(max(q(req, "recent", float, 5000.0), 100.0), 600000.0))
            return lod.pack(h, a), (time.perf_counter() - t_start) * 1000
        return gz(await run(work))

    @routes.get("/api/mbo/legs")
    async def mbo_legs(req):
        """Leg up / pause / pullback as known at `clock` (legs.py; the definition the leg study uses)."""
        tk, date = day_args(req)
        return _json(await run(lambda: A.orders.legs(tk, date, q(req, "clock", float))))

    @routes.get("/api/mbo/pauses")
    async def mbo_pauses(req):
        """Random pauses to call by eye, without how they ended, and the score so far (pause_calls.py)."""
        return _json(await run(lambda: A.pause_calls.listing(A.sealed_blocked)))

    @routes.post("/api/mbo/pauses/call")
    async def mbo_pause_call(req):
        """{id, call: up | down, clock_ms}: records the call (the first one stands) and only then says how the pause ended."""
        try:
            b = await req.json()
            return _json(await run(lambda: A.pause_calls.call(str(b["id"]), b["call"], float(b["clock_ms"]))))
        except KeyError as e:
            raise web.HTTPNotFound(text=f"unknown or missing: {e}")
        except (ValueError, TypeError) as e:
            raise web.HTTPBadRequest(text=str(e))

    @routes.get("/api/mbo/events")
    async def mbo_events(req):
        """Every purchased Nasdaq MBO event-day (all dates), joined to the event catalog. 2025 rows only when the sealed setting shows them."""
        def work():
            show = bool(A.settings.get("show_sealed_2025"))
            cat = A.catalog.visible(show)
            ev = {(r.ticker, r.date): r for r in cat.itertuples(index=False)}
            out, hidden = [], 0
            for r in A.mbo.rows():
                if A.sealed_blocked(r["date"]):
                    hidden += 1
                    continue
                e = ev.get((r["ticker"], r["date"]))
                num = lambda x: None if x is None or x != x else float(x)
                out.append({**r, "year": int(r["date"][:4]), "momentum_pct": None if e is None else num(e.momentum_pct),
                            "seg": None if e is None else e.tau_session_segment, "in_scope": None if e is None else bool(e.in_scope),
                            "quotes": None if e is None else bool(e.quotes_ingested)})
            return {"events": out, "n": len(out), "n_hidden_sealed": hidden, "total_cost_usd": round(sum(x["cost_usd"] or 0 for x in out), 4),
                    "total_records": int(sum(x["records"] for x in out))}
        return _json(await run(work))

    @routes.get("/api/halts")
    async def halts(req):
        """The halts of one session (halts.py), every tier, with the evidence each rests on. Times are ns ints as strings and ms since 04:00."""
        tk, date = day_args(req)

        def work():
            day = A.store.get(tk, date)
            return {"ticker": tk, "date": date, "codes_available": HLT.codes_available(day.trades.cols) if day.trades.n else False,
                    "halts": [{**h.as_dict(), "start_ms": (h.start_ns - day.t0400) / 1e6, "end_ms": (h.end_ns - day.t0400) / 1e6,
                               "known_ms": (h.known_ns - day.t0400) / 1e6, "start_ns": str(h.start_ns), "end_ns": str(h.end_ns), "known_ns": str(h.known_ns),
                               "last_print_ns": str(h.last_print_ns), "reopen_ns": str(h.reopen_ns), "excluded": h.excluded} for h in A.halts_for(tk, date)]}
        return _json(await run(work))

    @routes.get("/api/fundamentals")
    async def fundamentals(req):
        tk, date = day_args(req)
        f = await run(A.catalog.fundamentals, tk, date)
        return _json({"ticker": tk, "date": date, "card": dayinfo.readable_fundamentals(f, date), "available": f is not None})

    @routes.get("/api/moves")
    async def moves(req):
        """% move vs the tick-derived prior close at the clock for every event on a date (minute resolution)."""
        date = q(req, "date")
        if A.sealed_blocked(date):
            return _json({"error": "sealed"}, 403)
        clock = q(req, "clock", float, 0.0)

        def work():
            evs = A.catalog.events(date, A.settings["show_sealed_2025"])
            priors = {e["ticker"]: e["prior_close_exact"] for e in evs if e.get("prior_close_exact") is not None}
            return A.minute_bars.moves(date, clock, priors, completed_only=q(req, "replay", default="0") == "1")
        return _json({"date": date, "clock_ms": clock, "moves": await run(work)})

    @routes.get("/api/tracks")
    async def tracks(req):
        """Per-second last price + cumulative volume for a list of tickers on a date (tick-derived; see tracks.py).
        Packed: header {tickers:[{t, s0, n}]} and columns p<i> (price f32), v<i> (cumulative volume f32), c<i> (cumulative prints u32), d<i> (cumulative dollar volume f64).
        s0 may be negative: the prior session from its regular close (see tracks.py PREFIX); ds0 = first second of the event day's own prints."""
        date = q(req, "date")
        if A.sealed_blocked(date):
            return _json({"error": "sealed"}, 403)
        tks = [t.upper() for t in (q(req, "tickers", default="") or "").split(",") if t][:40]

        def work():
            res = A.tracks.many(tks, date)
            hdr, arrs = {"date": date, "tickers": []}, {}
            for i, tk in enumerate(tks):
                tr = res.get(tk)
                if tr is None:
                    hdr["tickers"].append({"t": tk, "s0": 0, "n": 0})
                    continue
                hdr["tickers"].append({"t": tk, "s0": tr["s0"], "ds0": tr["ds0"], "n": int(len(tr["price"])), "i": i})
                arrs[f"p{i}"] = tr["price"]; arrs[f"v{i}"] = tr["vol"]; arrs[f"c{i}"] = tr["cnt"]; arrs[f"d{i}"] = tr["dol"]
            return lod.pack(hdr, arrs)
        return web.Response(body=await run(work), content_type="application/octet-stream")

    # ---- layouts (user/layouts/*.json): saved by name, one default, export/import are plain JSON
    @routes.get("/api/layouts")
    async def layouts(req):
        return _json(dayinfo.list_layouts())

    @routes.get("/api/layouts/{name}")
    async def layout_get(req):
        d = dayinfo.read_layout(req.match_info["name"])
        return _json(d, 200) if d is not None else _json({"error": "not found"}, 404)

    @routes.put("/api/layouts/{name}")
    async def layout_put(req):
        name = req.match_info["name"]
        if not dayinfo.valid_layout_name(name):
            return _json({"error": "invalid layout name"}, 400)
        dayinfo.write_layout(name, await req.json())
        return _json(dayinfo.list_layouts())

    @routes.delete("/api/layouts/{name}")
    async def layout_delete(req):
        ok = dayinfo.delete_layout(req.match_info["name"])
        return _json(dayinfo.list_layouts(), 200 if ok else 404)

    @routes.post("/api/layouts-default")
    async def layout_default(req):
        body = await req.json()
        name = body.get("name")
        if name is not None and dayinfo.read_layout(name) is None:
            return _json({"error": "not found"}, 404)
        dayinfo.set_default_layout(name)
        return _json(dayinfo.list_layouts())

    def lod_endpoint(kind):
        async def handler(req):
            tk, date = day_args(req)

            def work():
                lay = A.multi.layout(tk, date)
                if lay.multi:                                    # several sessions on one broken axis (see multiday.py)
                    t0, t1 = q(req, "t0", float, lay.lo), q(req, "t1", float, lay.hi)
                    clock = q(req, "clock", float)
                    nb, bud = q(req, "nbins", int, 2048), q(req, "raw_budget", int, lod.RAW_BUDGET)
                    if kind == "trades":
                        h, a = A.multi.trades(lay, t0, t1, nb, bud, clock, q(req, "force"), q(req, "margin", float, 0.0), cx_of(req))
                    elif kind == "quotes":
                        h, a = A.multi.quotes(lay, t0, t1, nb, bud, clock, q(req, "margin", float, 0.0))
                    else:
                        h, a = A.multi.bars(lay, t0, t1, q(req, "seconds", int, 60), q(req, "max_bars", int, 8000), clock, cx_of(req))
                    h["req"] = q(req, "seq", int)
                    return lod.pack(h, a)
                day = A.store.get(tk, date) if kind == "quotes" else A.fday(tk, date, cx_of(req))
                t0, t1, clock = window(req, day)
                nb = q(req, "nbins", int, 2048)
                if kind == "trades":
                    h, a = lod.trades_view(day, t0, t1, nb, q(req, "raw_budget", int, lod.RAW_BUDGET), clock, q(req, "force"), q(req, "margin", float, 0.0))
                elif kind == "quotes":
                    h, a = lod.quotes_view(day, t0, t1, nb, q(req, "raw_budget", int, lod.RAW_BUDGET), clock, q(req, "margin", float, 0.0))
                else:
                    h, a = lod.bars_view(day, t0, t1, q(req, "seconds", int, 60), q(req, "max_bars", int, 8000), clock)
                h["req"] = q(req, "seq", int)
                return lod.pack(h, a)
            return web.Response(body=await run(work), content_type="application/octet-stream")
        return handler

    for k in ("trades", "quotes", "bars"):
        routes.get(f"/api/lod/{k}")(lod_endpoint(k))

    @routes.get("/api/print")
    async def print_(req):
        tk, date = day_args(req)

        def work():
            tm = float(req.query["t"])
            sx = A.multi.layout(tk, date).at(tm)
            day = A.fday(tk, sx["date"], cx_of(req))
            t = day.t0400 + int(round((tm - sx["off_ms"]) * 1e6))
            clock = day.t0400 + int(round((float(req.query["clock"]) - sx["off_ms"]) * 1e6)) if "clock" in req.query else None
            return lod.nearest_prints(day, t, q(req, "k", int, 5), clock)
        return _json({"prints": await run(work)})

    @routes.get("/api/state")
    async def state(req):
        """The replay clock's view of one ticker-day: last price, quote + quote age, tape. Clipped at the clock."""
        tk, date = day_args(req)

        def work():
            clk = float(req.query["clock"])
            lay = A.multi.layout(tk, date)
            sx = next(x for x in lay.sessions if x["k"] == 0) if 0 <= clk <= DAY_MS else lay.at(clk)      # a clock in the prior session's slot reads THAT session
            day = A.store.get(tk, sx["date"])
            clock = day.t0400 + int(round((clk - sx["off_ms"]) * 1e6))
            return replay.state_at(day, min(max(clock, day.t0400), day.t2000), q(req, "n", int, 40))
        return _json(await run(work))

    @routes.get("/api/quote")
    async def quote(req):
        tk, date = day_args(req)

        def work():
            tm = float(req.query["t"])
            sx = A.multi.layout(tk, date).at(tm)
            day = A.store.get(tk, sx["date"])
            qt = replay.quote_at(day, day.t0400 + int(round((tm - sx["off_ms"]) * 1e6)))
            if qt and qt.get("ts_ms") is not None:
                qt["ts_ms"] += sx["off_ms"]                                   # back onto the shared axis
            return qt
        return _json({"quote": await run(work)})

    @routes.get("/api/step")
    async def step(req):
        """Next/previous print time (ms) relative to `from` (ms). Replay mode never steps past the clock."""
        tk, date = day_args(req)

        def work():
            fm = float(req.query["from"])
            sx = A.multi.layout(tk, date).at(fm)
            day = A.fday(tk, sx["date"], cx_of(req))
            r = replay.step_print(day, day.t0400 + int(round((fm - sx["off_ms"]) * 1e6)), q(req, "dir", int, 1))
            return None if r is None else r + sx["off_ms"]
        return _json({"t_ms": await run(work)})

    # ---- indicator plug-ins (Terminal/replay_terminal/indicators/*.py; the interface never hands them rows after the clock)
    @routes.get("/api/indicators")
    async def indicators_list(req):
        s = await run(IND.snapshot)                               # (re)loading a changed file self-tests it: off the event loop; `loading` = more are coming, ask again
        return _json({**s, "indicators": [i.spec() for i in s["indicators"]]})

    @routes.get("/api/indicator")
    async def indicator(req):
        """Values of one indicator on a grid over the chart's axis (every session the chart shows: the prior session from its close
        with the start setting, all of them in All days). The server loads the sessions the grid touches (from g - lag) plus the
        indicator's `sessions_back`. Replay (`clock`) cuts the grid and the feed at the clock; `lag` (ms) is the pipeline latency
        applied to every value; `verify=1` also recomputes from the uncut sessions (`peek_free`). A plug-in that raises gives 422 with
        the error, never a 500."""
        tk, date = day_args(req)
        ind = await run(IND.get, q(req, "id") or "")
        if ind is None:
            return _json({"error": "unknown indicator", "errors": IND.errors()}, 404)
        raw = {k[2:]: v for k, v in req.query.items() if k.startswith("p_")}
        cx = cx_of(req)

        def work():
            lay = A.multi.layout(tk, date)
            t0 = max(q(req, "t0", float, 0.0), lay.lo)
            t1 = min(q(req, "t1", float, DAY_MS), lay.hi)
            n = min(max(q(req, "n", int, 600), 2), 4000)
            grid = np.linspace(t0, t1, n) if t1 > t0 else np.array([t0])
            clock = q(req, "clock", float)
            lag = max(q(req, "lag", float, 0.0), 0.0)
            src = A.indicator_source(lay, t0 - lag, t1 if clock is None else min(t1, clock), ind.sessions_back, cx)
            res = IND.run(ind, src, grid, raw, clock_ms=clock, lag_ms=lag, verify=q(req, "verify") == "1", context=A.event_context(tk, date))
            return {"id": ind.id, "name": ind.name, "pane": ind.pane, "unit": ind.unit, "params": res["params"], "t": res["t"], "v": res["v"],
                    "lines": res["lines"], "heat": res.get("heat") or {}, "clock_ms": clock, "lag_ms": lag, "n_trades_seen": res["n_trades_seen"],
                    "compute_ms": round(res["compute_ms"], 2), "sessions": src.dates, "peek_free": res.get("peek_free"), "px": res.get("px"), "profile": res.get("profile")}
        try:
            return _json(await run(work))
        except Exception as e:                                         # noqa: BLE001  (a plug-in may raise anything; report it, keep serving)
            import traceback
            tb = traceback.extract_tb(e.__traceback__)
            mine = [f for f in tb if "indicators" in f.filename.replace("\\", "/")]
            at = f" (at {mine[-1].filename.replace(chr(92), '/').split('/')[-1]}:{mine[-1].lineno})" if mine else ""
            return _json({"error": f"{type(e).__name__}: {e}{at}"}, 422)

    # ---- composite indicators (user/composites.json): an expression over other indicators, offered like any plug-in (indicators/_composite.py)
    @routes.get("/api/composites")
    async def composites_list(req):
        from .indicators import _composite as CP
        from .plotting import expr as X

        def work():
            IND.refresh()
            errs = {r["id"]: r["message"] for r in IND.status() if r["file"] == "composites" and not r["ok"]}
            return {"composites": [{"id": k, "definition": v, "ok": k not in errs, "message": errs.get(k, "")} for k, v in CP.read().items()],
                    "functions": {k: {"sig": v[0], "causal": v[1], "doc": v[2]} for k, v in X.FUNC_DOCS.items() if v[1]}, "builtins": list(X.BUILTINS)}
        return _json(await run(work))

    # ---- backtests: strategies (strategies/*.py) played against an event's quotes and prints (backtest/)
    from .backtest.routes import add_routes as _bt_routes
    _bt_routes(routes, A, run, _json)

    # ---- regimes on the chart: conditions on indicators -> the episodes to shade (indicators/_chart_regime.py); same feed, clock and lag as the chart's indicators
    @routes.post("/api/regime_chart")
    async def regime_chart(req):
        """Body: {ticker, date, spec (plotting/regime.py), t0, t1 (the axis, ms), clock?, lag?, step_s?, cx?}. Returns {episodes: [[from_ms, to_ms], ...], coverage, n_on, n_window, n_blank,
        text, step_s, compute_ms}. In Replay (`clock`) the feed is cut at clock - lag and no episode extends past the clock. 422 + the reason for a regime that cannot run."""
        from .indicators import _chart_regime as CR, _composite as CP
        from .plotting import expr as PXE, regime as RG
        b = await req.json()
        tk, date = str(b.get("ticker") or "").upper(), str(b.get("date") or "")
        if not tk or not date:
            return _json({"error": "ticker and date required"}, 400)
        if A.sealed_blocked(date):
            return _json({"error": "sealed", "detail": "2025 is sealed (D40); enable show_sealed_2025"}, 403)
        raw_cx = b.get("cx") or []
        try:
            cx = tuple(sorted({int(x) for x in (raw_cx.split(",") if isinstance(raw_cx, str) else raw_cx) if str(x).strip() != ""}))[:64]
        except (TypeError, ValueError):
            return _json({"error": "cx must be a list of integers"}, 400)

        def work():
            spec = RG.normalize(b.get("spec"))
            if spec is None:
                raise ValueError("the regime has no conditions")
            lay = A.multi.layout(tk, date)
            t0, t1 = max(float(b.get("t0", lay.lo)), lay.lo), min(float(b.get("t1", lay.hi)), lay.hi)
            clock = None if b.get("clock") is None else float(b["clock"])
            lag = max(float(b.get("lag") or 0.0), 0.0)
            hi = t1 if clock is None else min(t1, clock)
            if hi <= t0:
                return {"episodes": [], "coverage": 0.0, "n_on": 0, "n_window": 0, "n_blank": 0, "text": RG.describe(spec), "step_s": float(b.get("step_s") or 5.0), "hi_ms": hi, "compute_ms": 0.0}
            src = A.indicator_source(lay, t0 - lag, hi, CR.sessions_back(spec), cx)
            feed = IND.Feed(src, None if clock is None else clock - lag, lag, None, A.event_context(tk, date))
            return CR.run(feed, spec, float(b.get("step_s") or 5.0), t0, hi)
        try:
            return _json(await run(work))
        except (ValueError, CP.CompositeError, PXE.ExprError) as e:
            return _json({"error": str(e)}, 422)

    @routes.get("/api/composites/docs")
    async def composites_docs(req):
        """The documentation popup's content: the guide, functions, builtins, runnable examples, and every indicator that can be a building block."""
        from .indicators import _composite as CP
        return _json(await run(CP.docs))

    @routes.post("/api/composites")
    async def composites_save(req):
        """Body: a definition {name, expr, id?, pane?, unit?, color?, step_s?, levels?}. `check: true` validates and self-tests without saving. 422 + the reasons when it
        cannot be offered (unknown indicator, a hindsight function, a look-ahead found by the self-test, ...)."""
        from .indicators import _composite as CP
        body = await req.json()
        only_check = bool(body.pop("check", False)) if isinstance(body, dict) else False

        def work():
            if only_check:
                c, fails = CP.check(body)
                if c is None:
                    raise CP.CompositeError("\n".join(fails))
            else:
                c = CP.save(body)
            IND.refresh()
            return {"saved": not only_check, "id": c.id, "definition": c.definition, "windowed": c.windowed, "deps": list(c.deps), "sessions_back": c.sessions_back}
        try:
            return _json(await run(work))
        except CP.CompositeError as e:
            return _json({"error": str(e)}, 422)

    @routes.delete("/api/composites/{id}")
    async def composites_delete(req):
        from .indicators import _composite as CP

        def work():
            ok = CP.delete(req.match_info["id"])
            IND.refresh()
            return ok
        try:
            return _json({"ok": True}) if await run(work) else _json({"error": "not found"}, 404)
        except CP.CompositeError as e:
            return _json({"error": str(e)}, 409)

    # ---- annotations and bookmarks (user/annotations.json, user/bookmarks.json)
    def _ann_args(req):
        tk, date = q(req, "ticker"), q(req, "date")
        if not tk or not date:
            raise web.HTTPBadRequest(text="ticker and date required")
        return tk.upper(), date

    @routes.get("/api/annotations")
    async def ann_list(req):
        tk, date = _ann_args(req)
        try:
            return _json({"annotations": UD.list_annotations(tk, date)})
        except ValueError as e:
            return _json({"error": str(e)}, 400)

    @routes.post("/api/annotations")
    async def ann_add(req):
        tk, date = _ann_args(req)
        try:
            return _json({"annotation": UD.add_annotation(tk, date, await req.json())})
        except ValueError as e:
            return _json({"error": str(e)}, 400)

    @routes.patch("/api/annotations/{id}")
    async def ann_update(req):
        tk, date = _ann_args(req)
        a = UD.update_annotation(tk, date, req.match_info["id"], await req.json())
        return _json({"annotation": a}) if a else _json({"error": "not found"}, 404)

    @routes.delete("/api/annotations/{id}")
    async def ann_delete(req):
        tk, date = _ann_args(req)
        return _json({"ok": True}) if UD.delete_annotation(tk, date, req.match_info["id"]) else _json({"error": "not found"}, 404)

    @routes.get("/api/bookmarks")
    async def bm_list(req):
        return _json({"bookmarks": UD.list_bookmarks()})

    @routes.post("/api/bookmarks")
    async def bm_add(req):
        try:
            return _json({"bookmark": UD.add_bookmark(await req.json())})
        except ValueError as e:
            return _json({"error": str(e)}, 400)

    @routes.patch("/api/bookmarks/{id}")
    async def bm_update(req):
        b = UD.update_bookmark(req.match_info["id"], await req.json())
        return _json({"bookmark": b}) if b else _json({"error": "not found"}, 404)

    @routes.delete("/api/bookmarks/{id}")
    async def bm_delete(req):
        return _json({"ok": True}) if UD.delete_bookmark(req.match_info["id"]) else _json({"error": "not found"}, 404)

    @routes.get("/api/conditions")
    async def conditions(req):
        return _json(A.cond_names)

    @routes.get("/")
    async def index(req):
        """index.html plus a preload line for every module main.js reaches: the browser then fetches them together instead of finding them one import level at a time."""
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        links = "".join(f'<link rel="modulepreload" href="{u}">\n' for u in module_closure("/static/app/main.js"))
        return web.Response(text=html.replace("</head>", links + "</head>", 1), content_type="text/html")

    # ---- relationship plots (plotting/): a page in its own browser tab, drawn from the same indicator engine as the chart
    @routes.get("/plots")
    async def plots_page(req):
        return web.FileResponse(STATIC / "plots.html")

    @routes.get("/vendor-plotly/plotly.min.js")
    async def plotly_js(req):
        """Plotly.js from the installed plotly package (offline; the version that matches the figures the server writes)."""
        import plotly
        return web.FileResponse(Path(plotly.__file__).parent / "package_data" / "plotly.min.js")

    @routes.get("/api/plots/meta")
    async def plots_meta(req):
        from .plotting import expr as PX
        from .plotting.views import CHOICES, VIEWS

        def plain(v):
            return list(v) if isinstance(v, (tuple, list)) else v
        views = [{"name": n, "question": v["question"], "failure": v["failure"], "doc": v["doc"], "keys": list(v["keys"]), "grid": v["grid"],
                  "defaults": {k: plain(d) for k, d in v["defaults"].items()}} for n, v in VIEWS.items()]
        order = ["regplot", "binned", "resid", "qq", "acf", "leadlag", "matrix", "rolling", "forest", "dist"]
        views.sort(key=lambda v: order.index(v["name"]) if v["name"] in order else 99)
        inds = (await run(IND.snapshot))["indicators"]
        return _json({"views": views, "choices": CHOICES, "builtins": list(PX.BUILTINS), "functions": [{"name": k, "sig": s, "causal": c, "doc": d} for k, (s, c, d) in PX.FUNC_DOCS.items()],
                      "indicators": [{"id": i.id, "name": i.name, "category": i.category, "outputs": [o.key for o in i.outputs], "params": [{"key": p.key, "default": p.default, "kind": p.kind}
                                                                                                                                 for p in i.params]} for i in inds],
                      "states": PL.regime.state_info(inds), "state_names": {k: {str(i): n for i, n in v.items()} for k, v in PL.regime.STATE_NAMES.items()},
                      "sealed": A.settings["show_sealed_2025"]})

    plot_sets: OrderedDict = OrderedDict()                       # recent plot datasets, so changing a view or a fit does not recompute the indicators
    plot_lock = threading.Lock()

    class Sealed(Exception):
        pass

    def plot_request(b: dict) -> dict:
        """The part of a /api/plot or /api/regime body that picks the sample: events, grid, replay clock, filters, crop, regime. Raises ValueError (400) or Sealed (403)."""
        evs = []
        for e in b.get("events") or []:
            tk, _, d = str(e).partition(":")
            tk, d = tk.strip().upper(), d.strip()
            if not tk or not d:
                raise ValueError(f"event '{e}' must be TICKER:YYYY-MM-DD")
            if A.sealed_blocked(d):
                raise Sealed("2025 is sealed (D40); enable show_sealed_2025")
            evs.append((tk, d))
        if not evs:
            raise ValueError("add at least one event (TICKER:YYYY-MM-DD)")
        if len(evs) > 40:
            raise ValueError("at most 40 events per plot")
        step = min(max(float(b.get("step") or 10), 1.0), 600.0)
        lag = max(float(b.get("lag") or 0), 0.0)
        until = b.get("until")
        until = None if until in (None, "") else float(until)
        if len(evs) * (57_600.0 / step) > 800_000:
            raise ValueError("too many grid points (events x day / step): raise the step or use fewer events")
        ranges = {k: tuple(None if x in (None, "") else float(x) for x in v) for k, v in (b.get("ranges") or {}).items()}
        crop = b.get("crop")
        crop = None if not crop else tuple(None if x in (None, "") else float(x) for x in crop)
        if crop and crop[0] is not None and crop[1] is not None and crop[1] <= crop[0]:
            raise ValueError("the crop must end after it starts")
        if b.get("stop_at_crop") and crop and crop[1] is not None:
            until = crop[1] if until is None else min(until, crop[1])             # nothing after the end of the crop is read (the replay-clock rule)
        regime = PL.regime.normalize(b.get("regime"))
        return {"evs": evs, "step": step, "lag": lag, "until": until, "ranges": ranges, "crop": crop, "regime": regime, "session": str(b.get("session") or "all"),
                "key": (tuple(evs), step, lag, until, bool(A.settings.get("exclude_halts")))}

    def plot_dataset(q: dict):
        with plot_lock:
            ds = plot_sets.get(q["key"])
            if ds is None:
                ds = PL.Dataset.from_app(A, q["evs"], step_s=q["step"], lag_ms=q["lag"], until_ms=q["until"])
                plot_sets[q["key"]] = ds
                while len(plot_sets) > 4:
                    plot_sets.popitem(last=False)
            else:
                plot_sets.move_to_end(q["key"])
        return ds

    @routes.post("/api/plot")
    async def plot_api(req):
        """One chart. Body: {events: ["MLGO:2024-02-08", ...], session, step, lag, until, ranges: {expr: [lo, hi]}, crop: [from_ms, to_ms], stop_at_crop, regime: {...}, view, opts}.
        Returns {figure, meta: {caption, stats, n, ...}}. `until` (ms on the axis) cuts everything at the replay clock: nothing after it is read."""
        try:
            b = await req.json()
        except Exception:                                          # noqa: BLE001
            return _json({"error": "body must be JSON"}, 400)
        try:
            q = plot_request(b)
            view, opts = str(b.get("view")), dict(b.get("opts") or {})
            opts = {k: v for k, v in opts.items() if v not in (None, "", [])}
        except Sealed as e:
            return _json({"error": "sealed", "detail": str(e)}, 403)
        except (ValueError, TypeError) as e:
            return _json({"error": str(e)}, 400)

        def work():
            import time as _t
            t0 = _t.perf_counter()
            ds = plot_dataset(q)
            o, spec, tbl, res, h, cap = PL.build(view, ds, session=q["session"], ranges=q["ranges"] or None, crop=q["crop"], regime=q["regime"], **opts)
            meta = {"caption": cap, "stats": PL.render._clean(res.stats), "n": res.n, "hash": h, "question": spec["question"], "failure": spec["failure"], "notes": res.notes,
                    "hindsight": tbl.hindsight, "compute_ms": round((_t.perf_counter() - t0) * 1000, 1), "opts": PL.render._clean(o)}
            return b'{"figure":' + res.fig.to_json().encode() + b',"meta":' + orjson.dumps(meta) + b"}"
        try:
            return web.Response(body=await run(work), content_type="application/json")
        except Exception as e:                                         # noqa: BLE001  (a bad expression, a blank column, a plug-in that raises: say what, keep serving)
            import traceback
            traceback.print_exc()
            return _json({"error": f"{type(e).__name__}: {e}"}, 422)

    @routes.post("/api/regime")
    async def regime_api(req):
        """When is each event in the regime? Same body as /api/plot without view / opts. Returns {events: {"TICKER DATE": {episodes: [[from_ms, to_ms], ...], coverage, n_on,
        n_window, n_blank}}, total: {coverage, episodes, text, hindsight}}: the page shades the episodes on the chart."""
        try:
            b = await req.json()
        except Exception:                                          # noqa: BLE001
            return _json({"error": "body must be JSON"}, 400)
        try:
            q = plot_request(b)
            if q["regime"] is None:
                raise ValueError("no regime: give at least one condition")
        except Sealed as e:
            return _json({"error": "sealed", "detail": str(e)}, 403)
        except (ValueError, TypeError) as e:
            return _json({"error": str(e)}, 400)

        def work():
            import time as _t
            t0 = _t.perf_counter()
            out = plot_dataset(q).regime(q["regime"], session=q["session"], crop=q["crop"])
            tot = out.pop("_all")
            tot["compute_ms"] = round((_t.perf_counter() - t0) * 1000, 1)
            return orjson.dumps({"events": out, "total": tot, "spec": q["regime"]})
        try:
            return web.Response(body=await run(work), content_type="application/json")
        except Exception as e:                                         # noqa: BLE001
            import traceback
            traceback.print_exc()
            return _json({"error": f"{type(e).__name__}: {e}"}, 422)

    @web.middleware
    async def no_stale_assets(request, handler):
        """Revalidate every page asset (ETag) so a reload always runs the current code: a browser may otherwise reuse a module
        from its heuristic cache for hours after the file changed."""
        resp = await handler(request)
        if request.path.startswith(("/static/", "/vendor/")) or request.path == "/":
            resp.headers["Cache-Control"] = "no-cache"
        return resp

    app = web.Application(client_max_size=1 << 20, middlewares=[no_stale_assets])
    app.add_routes(routes)
    app.router.add_static("/static/", STATIC, show_index=False)
    app.router.add_static("/vendor/", VENDOR, show_index=False)
    app["A"] = A
    return app
