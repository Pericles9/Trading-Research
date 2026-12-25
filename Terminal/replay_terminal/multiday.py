"""Multi-session ("all 7 days") chart data on ONE continuous axis.

Axis: float64 ms measured from 04:00 ET of the EVENT day (the same unit every panel already uses). Each trading session that
has trades for the ticker occupies a fixed 16 h slot (04:00-20:00) and slots are laid end to end: nights and weekends are
skipped (a "broken axis", like a daily chart), so session k starts at k * DAY_MS (k < 0 = before the event day). Because
every slot is a multiple of 16 h, a bin grid anchored at 04:00 of any session lines up with the grid of every other session
as long as the bin width divides 16 h; widths are therefore limited to 1-2-5 x 10^k ns values that do (largest 200 s).

Queries are answered per session with the existing single-day LOD functions and merged: raw prints concatenate (time shifted
by the session offset), aggregates share one bin width and bin indices are shifted by offset/width. The raw-vs-aggregate
decision is made on the TOTAL visible count, so what is drawn does not change character at a session boundary.
Replay: the window is clipped at the clock first, so sessions after the clock contribute nothing and the session holding the
clock is clipped inside the single-day function, exactly as before.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import config as C
from . import lod
from .day_store import NS, DayStore, FolderIndex, _read_side, session_window

DAY_MS = 57_600_000
DAY_NS = DAY_MS * 1_000_000
AXIS_WINDOW = 3                       # sessions either side of the event day (the T-3 .. T+3 collection window)
_POOL = ThreadPoolExecutor(max_workers=4)


def _cal():
    import exchange_calendars as xcals
    return xcals.get_calendar("XNYS")


def window_dates(date: str, n: int = AXIS_WINDOW) -> list[str]:
    """The XNYS sessions from n before to n after `date` (just [date] when it is not a session)."""
    try:
        cal = _cal()
        import pandas as pd
        d = pd.Timestamp(date)
        sess = cal.sessions
        i = int(sess.searchsorted(d))
        if i >= len(sess) or sess[i] != d:
            return [date]
        return [s.strftime("%Y-%m-%d") for s in sess[max(0, i - n): i + n + 1]]
    except Exception:
        return [date]


class Layout:
    """The ordered sessions of one (ticker, event date) with their axis offsets."""

    def __init__(self, ticker: str, date: str, sessions: list[dict]):
        self.ticker, self.date, self.sessions = ticker, date, sessions

    @property
    def lo(self) -> float:
        return self.sessions[0]["off_ms"]

    @property
    def hi(self) -> float:
        return self.sessions[-1]["off_ms"] + DAY_MS

    @property
    def multi(self) -> bool:
        return len(self.sessions) > 1

    def at(self, t_ms: float) -> dict:
        """The session whose slot holds axis time t (the nearest one when t falls outside every slot)."""
        for s in self.sessions:
            if s["off_ms"] <= t_ms < s["off_ms"] + DAY_MS:
                return s
        return self.sessions[0] if t_ms < self.lo else self.sessions[-1]


def count_session(d, s, a_ms, b_ms, side):
    """Records of one session inside the axis window (the single-day aggregators are not exercised on empty windows)."""
    side = d.trades if side == "trades" else d.quotes
    if not side.n:
        return 0
    ts = side.cols["ts"]
    a = min(max(d.t0400 + int(round((a_ms - s["off_ms"]) * 1e6)), d.t0400), d.t2000)
    b = min(max(d.t0400 + int(round((b_ms - s["off_ms"]) * 1e6)), d.t0400), d.t2000)
    return int(np.searchsorted(ts, b, "right") - np.searchsorted(ts, a, "left"))


class MultiDay:
    def __init__(self, store: DayStore, folders: FolderIndex):
        self.store, self.folders = store, folders
        self._counts: dict[tuple, dict[str, tuple[int, int | None, int | None]]] = {}
        self._layouts: dict[tuple, Layout] = {}
        self.filtered = None            # optional (ticker, date, codes) -> Day with those condition codes' prints hidden (set by the server)

    # ------------------------------------------------------------ layout
    def _file_counts(self, folder: str, dates: list[str]) -> dict[str, tuple[int, int | None, int | None]]:
        """{date: (n_trades, first_ts, last_ts)} inside 04:00-20:00 for each date, from ONE read of the timestamp column."""
        fns = [fn for fn in ("trades.parquet", "trades_repair_1c.parquet") if os.path.exists(os.path.join(C.FILTERED_DIR, folder, fn))]
        sig = (folder, tuple((fn, os.stat(os.path.join(C.FILTERED_DIR, folder, fn)).st_size, os.stat(os.path.join(C.FILTERED_DIR, folder, fn)).st_mtime_ns) for fn in fns))
        have = self._counts.get(sig)
        if have is not None and all(d in have for d in dates):
            return have
        lo = min(session_window(d)[0] for d in dates)
        hi = max(session_window(d)[1] for d in dates)
        t, _ = _read_side(folder, "trades", ["sip_timestamp"], lo, hi)
        out = dict(have or {})
        ts = np.sort(t["sip_timestamp"].to_numpy()) if t is not None else np.zeros(0, np.int64)
        for d in dates:
            _, _, a, b = session_window(d)
            i0, i1 = int(np.searchsorted(ts, a, "left")), int(np.searchsorted(ts, b, "left"))
            out[d] = (i1 - i0, int(ts[i0]) if i1 > i0 else None, int(ts[i1 - 1]) if i1 > i0 else None)
        self._counts[sig] = out
        return out

    def layout(self, ticker: str, date: str) -> Layout:
        key = (ticker, date)
        if key in self._layouts:
            return self._layouts[key]
        dates = window_dates(date)
        by_folder: dict[str, list[str]] = {}
        for d in dates:
            f = self.folders.pick(ticker, d, "trades")
            if f:
                by_folder.setdefault(f, []).append(d)
        counts: dict[str, tuple] = {}
        for f, ds in by_folder.items():
            counts.update(self._file_counts(f, ds))
        for d in dates:                                             # no source folder: a processed copy in the day cache still counts
            if d not in counts:
                counts[d] = self.store.cached_span(ticker, d)
        present = [d for d in dates if counts.get(d, (0,))[0] > 0 or d == date]
        k0 = present.index(date)
        sessions = []
        for i, d in enumerate(present):
            _, _, t0400, t2000 = session_window(d)
            n, first, last = counts.get(d, (0, None, None))
            k = i - k0
            off = k * DAY_MS
            sessions.append({"date": d, "k": k, "off_ms": off, "t0400_ns": t0400, "t0400_ns_s": str(t0400), "t2000_ns": t2000, "n_trades": int(n),
                             "data_ms": None if first is None else [off + (first - t0400) / 1e6, off + (last - t0400) / 1e6]})
        lay = Layout(ticker, date, sessions)
        self._layouts[key] = lay
        return lay

    # ------------------------------------------------------------ days
    def days(self, lay: Layout, sess: list[dict], cx=()) -> dict[str, object]:
        """Load (in parallel) the Day objects of the given sessions (with the prints of the condition codes `cx` hidden)."""
        get = (lambda t, d: self.filtered(t, d, cx)) if cx and self.filtered else self.store.get
        futs = {s["date"]: _POOL.submit(get, lay.ticker, s["date"]) for s in sess}
        return {d: f.result() for d, f in futs.items()}

    @staticmethod
    def _overlap(lay: Layout, t0: float, t1: float) -> list[dict]:
        """Sessions whose slot overlaps [t0, t1]; a window that merely touches a neighbouring slot (e.g. exactly one session
        wide) does not pull that neighbour in. A zero-width window falls back to the slot that holds it."""
        out = [s for s in lay.sessions if s["off_ms"] < t1 and s["off_ms"] + DAY_MS > t0]
        return out or [s for s in lay.sessions if s["off_ms"] <= t1 <= s["off_ms"] + DAY_MS][:1]

    @staticmethod
    def _local(day, s: dict, t_ms: float) -> int:
        """axis ms -> epoch ns inside this session's day, clipped to its 04:00-20:00."""
        ns = day.t0400 + int(round((t_ms - s["off_ms"]) * 1e6))
        return min(max(ns, day.t0400), day.t2000)

    @staticmethod
    def _bin_ns(window_ns: float, nbins: int) -> int:
        """Smallest 1-2-5 x 10^k ns width >= span/nbins that divides one 16 h slot (so grids of all sessions coincide)."""
        need = max(1.0, window_ns / max(1, nbins))
        cands = sorted(m * 10 ** e for e in range(0, 12) for m in (1, 2, 5) if DAY_NS % (m * 10 ** e) == 0)
        for w in cands:
            if w >= need:
                return int(w)
        return int(cands[-1])

    # ------------------------------------------------------------ views
    def _plan(self, lay, kind, t0, t1, clock_ms, margin, budget, count_fn, cx=()):
        """Clip at the clock, find the sessions, decide raw/agg on the visible total, and extend by the margin inside those sessions."""
        t0, t1 = max(t0, lay.lo), min(t1, lay.hi)
        if clock_ms is not None:
            t1 = min(t1, clock_ms)
        sess = self._overlap(lay, t0, t1) if t1 >= t0 else []
        days = self.days(lay, sess, cx) if sess else {}
        return t0, t1, sess, days

    def trades(self, lay: Layout, t0: float, t1: float, nbins: int, budget: int, clock_ms, force, margin: float, cx=()):
        t0, t1, sess, days = self._plan(lay, "trades", t0, t1, clock_ms, margin, budget, None, cx)
        ev = next(s for s in lay.sessions if s["k"] == 0)
        hdr = {"kind": "trades", "ticker": lay.ticker, "date": lay.date, "t0400_ns_s": ev["t0400_ns_s"], "clock_ms": clock_ms, "multi": True}
        if not sess:
            return {**hdr, "t0": t0, "t1": t1, "t0_ms": t0, "t1_ms": t1, "mode": "raw", "n": 0, "n_in_view": 0}, {}

        def count(a, b):
            n = 0
            for s in sess:
                d = days[s["date"]]
                if d.trades.n and a <= s["off_ms"] + DAY_MS and b >= s["off_ms"]:
                    ts = d.trades.cols["ts"]
                    n += int(np.searchsorted(ts, self._local(d, s, b), "right") - np.searchsorted(ts, self._local(d, s, a), "left"))
            return n
        n_in = count(t0, t1)
        mode = force or ("raw" if n_in <= budget else "agg")
        e0, e1 = t0, t1                                         # margin: stay inside the sessions already loaded and before the clock
        if margin > 0:
            m = (t1 - t0) * margin
            e0, e1 = max(sess[0]["off_ms"], t0 - m), min(sess[-1]["off_ms"] + DAY_MS, t1 + m)
            if clock_ms is not None:
                e1 = min(e1, clock_ms)
            if mode == "raw" and count(e0, e1) > 2 * budget:
                e0, e1 = t0, t1
        parts, ns = [], 0
        w = self._bin_ns((e1 - e0) * 1e6, nbins) if mode == "agg" else None
        for s in sess:
            d = days[s["date"]]
            if mode == "agg" and not count_session(d, s, e0, e1, "trades"):
                continue
            lc = None if clock_ms is None else self._local(d, s, clock_ms)
            h, a = lod.trades_view(d, self._local(d, s, e0), self._local(d, s, e1), nbins, budget if mode == "raw" else 0, lc, mode, 0.0, bin_ns=w)
            if h["n"] == 0 or not a:
                continue
            parts.append((s, h, a))
            ns += h["n"]
        out_h = {**hdr, "t0": e0, "t1": e1, "t0_ms": e0, "t1_ms": e1, "mode": mode, "n": ns, "n_in_view": n_in}
        if mode == "raw":
            if not parts:
                return out_h, {}
            names = parts[0][2].keys()
            arr = {k: np.concatenate([a[k] for _, _, a in parts]) for k in names}
            arr["t"] = np.concatenate([a["t"] + s["off_ms"] for s, _, a in parts])
            return out_h, arr
        if not parts:
            return {**out_h, "n": 0, "bin_ms": w / 1e6, "bin0": 0}, {}
        arr = {}
        for k in parts[0][2].keys():
            arr[k] = np.concatenate([a[k] for _, _, a in parts])
        arr["bin"] = np.concatenate([a["bin"].astype(np.int64) + (s["off_ms"] * 1_000_000) // w for s, _, a in parts]).astype(np.int32)
        return {**out_h, "bin_ns": int(w), "bin_ms": w / 1e6, "bin0": int(arr["bin"][0])}, arr

    def quotes(self, lay: Layout, t0: float, t1: float, nbins: int, budget: int, clock_ms, margin: float):
        t0, t1, sess, days = self._plan(lay, "quotes", t0, t1, clock_ms, margin, budget, None)
        ev = next(s for s in lay.sessions if s["k"] == 0)
        hdr = {"kind": "quotes", "ticker": lay.ticker, "date": lay.date, "t0400_ns_s": ev["t0400_ns_s"], "clock_ms": clock_ms, "multi": True}
        if not sess:
            return {**hdr, "t0": t0, "t1": t1, "t0_ms": t0, "t1_ms": t1, "mode": "raw", "n": 0}, {}

        def count(a, b):
            n = 0
            for s in sess:
                d = days[s["date"]]
                if d.quotes.n and a <= s["off_ms"] + DAY_MS and b >= s["off_ms"]:
                    ts = d.quotes.cols["ts"]
                    n += int(np.searchsorted(ts, self._local(d, s, b), "right") - np.searchsorted(ts, self._local(d, s, a), "left"))
            return n
        n_in = count(t0, t1)
        mode = "raw" if n_in <= budget else "agg"
        e0, e1 = t0, t1
        if margin > 0:
            m = (t1 - t0) * margin
            e0, e1 = max(sess[0]["off_ms"], t0 - m), min(sess[-1]["off_ms"] + DAY_MS, t1 + m)
            if clock_ms is not None:
                e1 = min(e1, clock_ms)
            if mode == "raw" and count(e0, e1) > 2 * budget:
                e0, e1 = t0, t1
        w = self._bin_ns((e1 - e0) * 1e6, nbins) if mode == "agg" else None
        parts, ns = [], 0
        for s in sess:
            d = days[s["date"]]
            if not d.quotes.n or (mode == "agg" and not count_session(d, s, e0, e1, "quotes")):
                continue
            lc = None if clock_ms is None else self._local(d, s, clock_ms)
            h, a = lod.quotes_view(d, self._local(d, s, e0), self._local(d, s, e1), nbins, (10 ** 12) if mode == "raw" else -1, lc, 0.0, bin_ns=w)
            if not a or h.get("n", 0) == 0 and mode == "raw":
                continue
            parts.append((s, h, a)); ns += h["n"]
        out_h = {**hdr, "t0": e0, "t1": e1, "t0_ms": e0, "t1_ms": e1, "mode": mode, "n": ns, "n_in_view": n_in}
        if not parts:
            return (out_h, {}) if mode == "raw" else ({**out_h, "bin_ms": w / 1e6, "bin0": 0, "carry": None}, {})
        if mode == "raw":
            arr = {k: np.concatenate([a[k] for _, _, a in parts]) for k in parts[0][2].keys() if k != "t"}
            arr["t"] = np.concatenate([a["t"] + s["off_ms"] for s, _, a in parts])
            return out_h, arr
        # aggregate: sparse columns concatenate with shifted bin indices; the dense age column is laid on one global bin grid
        sparse = [k for k in parts[0][2].keys() if k not in ("age_max", "bin")]
        arr = {k: np.concatenate([a[k] for _, _, a in parts]) for k in sparse}
        arr["bin"] = np.concatenate([a["bin"].astype(np.int64) + (s["off_ms"] * 1_000_000) // w for s, _, a in parts]).astype(np.int32)
        starts = [h["bin0"] + (s["off_ms"] * 1_000_000) // w for s, h, _ in parts]
        ends = [st + len(a["age_max"]) for st, (_, _, a) in zip(starts, parts)]
        g0, g1 = min(starts), max(ends)
        dense = np.full(g1 - g0, np.nan, dtype=np.float32)
        for st, (_, _, a) in zip(starts, parts):
            dense[st - g0: st - g0 + len(a["age_max"])] = a["age_max"]
        arr["age_max"] = dense
        return {**out_h, "bin_ns": int(w), "bin_ms": w / 1e6, "bin0": int(g0), "carry": parts[0][1].get("carry")}, arr

    def bars(self, lay: Layout, t0: float, t1: float, seconds: int, max_bars: int, clock_ms, cx=()):
        t0, t1, sess, days = self._plan(lay, "bars", t0, t1, clock_ms, 0.0, 0, None, cx)
        ev = next(s for s in lay.sessions if s["k"] == 0)
        eff = seconds
        while (t1 - t0) / (eff * 1000) > max_bars and eff < 3600:
            eff = next((s for s in (10, 60, 300, 900, 1800, 3600) if s > eff), 3600)
        hdr = {"kind": "bars", "ticker": lay.ticker, "date": lay.date, "t0400_ns_s": ev["t0400_ns_s"], "t0": t0, "t1": t1, "t0_ms": t0, "t1_ms": t1,
               "seconds": seconds, "effective_seconds": eff, "clock_ms": clock_ms, "multi": True}
        w = eff * NS
        parts = []
        for s in sess:
            d = days[s["date"]]
            lc = None if clock_ms is None else self._local(d, s, clock_ms)
            h, a = lod.bars_view(d, self._local(d, s, t0), self._local(d, s, t1), seconds, max_bars, lc, eff=eff)
            if h.get("n", 0) and a:
                parts.append((s, h, a))
        if not parts:
            return {**hdr, "n": 0, "bar_ms": w / 1e6, "bar0": 0}, {}
        arr = {k: np.concatenate([a[k] for _, _, a in parts]) for k in parts[0][2].keys() if k != "bar"}
        arr["bar"] = np.concatenate([a["bar"].astype(np.int64) + (s["off_ms"] * 1_000_000) // w for s, _, a in parts]).astype(np.int32)
        return {**hdr, "n": int(sum(h["n"] for _, h, _ in parts)), "bar_ms": w / 1e6, "bar0": int(arr["bar"][0])}, arr
