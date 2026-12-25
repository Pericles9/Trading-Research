"""Load one ticker-day of ticks into memory: union main + repair parquet, pick one copy, sort, decode.

Why parquet and not DuckDB: `conditions`/`indicators` exist only in the per-event parquet files, and the same
session is stored in up to 5 overlapping event folders (DATA_NOTES s0.2, s0.3). Nothing here writes to the
dataset; processed days are cached under cache/days/ and can be deleted at any time.
"""
from __future__ import annotations

import json
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from . import config as C

ET = ZoneInfo(C.ET_NAME)
NS = 10**9

TRADE_COLS = ["sip_timestamp", "sequence_number", "price", "size", "exchange", "tape", "conditions", "participant_timestamp"]
QUOTE_COLS = ["sip_timestamp", "sequence_number", "bid_price", "ask_price", "bid_size", "ask_size",
              "bid_exchange", "ask_exchange", "conditions", "indicators"]


def session_window(date: str) -> tuple[int, int, int, int]:
    """(day_start_ns, day_end_ns, t0400_ns, t2000_ns) for an ET calendar date."""
    d = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=ET)
    nxt = (d + timedelta(days=1)).replace(tzinfo=ET)
    f = lambda x: int(x.timestamp()) * NS
    return f(d), f(nxt) - 1, f(d.replace(hour=4)), f(d.replace(hour=20))


# ---------------------------------------------------------------- folder index
COVER_DAYS = 6                          # T-3..T+3 XNYS sessions span at most 6 calendar days either side of the event date (a weekend plus one holiday)
class FolderIndex:
    """ticker -> [(event_date, folder_name)] from one listdir of data/filtered (non-directories skipped)."""

    def __init__(self, root=C.FILTERED_DIR):
        self.root = root
        self.by_ticker: dict[str, list[tuple[str, str]]] = {}
        for name in os.listdir(root):
            if not os.path.isdir(os.path.join(root, name)):
                continue
            parts = name.rsplit("_", 2)
            if len(parts) != 3 or len(parts[1]) != 10 or parts[1][4] != "-":   # e.g. "TICK_None_41.00" (NULL-date spine rows)
                continue
            self.by_ticker.setdefault(parts[0], []).append((parts[1], name))
        for v in self.by_ticker.values():
            v.sort()

    def candidates(self, ticker: str, date: str, window_days: int = 12) -> list[str]:
        d0 = datetime.strptime(date, "%Y-%m-%d")
        out = []
        for ed, name in self.by_ticker.get(ticker, []):
            if abs((datetime.strptime(ed, "%Y-%m-%d") - d0).days) <= window_days:
                out.append((ed, name))
        return out

    def pick(self, ticker: str, date: str, side: str = "trades") -> str | None:
        """The event's own folder if `date` is an event date, else the candidate with the largest `side` file.

        Size is a proxy for completeness: overlapping copies of one session are subsets of the fullest one
        (GME 2021-01-28: four identical copies; AMC 2021-06-02: own folder 3.6M rows vs 2.4M / 0.75M flanks)."""
        cands = self.candidates(ticker, date)
        for ed, name in cands:
            if ed == date and os.path.exists(os.path.join(self.root, name, f"{side}.parquet")):
                return name
        d0 = datetime.strptime(date, "%Y-%m-%d")                 # moon_md fix (2026-12-21): a folder holds T-3..T+3 of ITS event, so prefer folders whose event is within COVER_DAYS calendar days;
        near = [(ed, name) for ed, name in cands if abs((datetime.strptime(ed, "%Y-%m-%d") - d0).days) <= COVER_DAYS]   # the largest file 7+ days away cannot hold the date (LVRO 2023-03-21)
        if near:
            cands = near
        best, best_sz = None, -1
        for _, name in cands:
            p = os.path.join(self.root, name, f"{side}.parquet")
            if os.path.exists(p) and os.path.getsize(p) > best_sz:
                best, best_sz = name, os.path.getsize(p)
        return best


# ---------------------------------------------------------------- decoding helpers
def _bitmask(listcol: pa.ChunkedArray | None, n: int) -> tuple[np.ndarray, dict[int, list[int]]]:
    """list<int64> -> uint64 bitmask (bit k set <=> code k present). Codes >= 64 go to a row->codes spill dict."""
    mask = np.zeros(n, dtype=np.uint64)
    spill: dict[int, list[int]] = {}
    if listcol is None or n == 0:
        return mask, spill
    arr = listcol.combine_chunks() if isinstance(listcol, pa.ChunkedArray) else listcol
    if arr.null_count == len(arr) or pa.types.is_null(arr.type):
        return mask, spill
    offs = arr.offsets.to_numpy().astype(np.int64)
    vals = arr.values.to_numpy(zero_copy_only=False).astype(np.int64) if len(arr.values) else np.zeros(0, np.int64)
    if vals.size == 0:
        return mask, spill
    small = (vals >= 0) & (vals < 64)
    bits = np.where(small, np.left_shift(np.uint64(1), np.clip(vals, 0, 63).astype(np.uint64)), np.uint64(0))
    starts = offs[:-1]
    nonempty = offs[1:] > starts
    idx = np.minimum(starts, vals.size - 1)
    red = np.bitwise_or.reduceat(bits, idx)
    mask = np.where(nonempty, red, np.uint64(0)).astype(np.uint64)
    if (~small).any():
        row_of = np.repeat(np.arange(n), np.diff(offs))
        for r, v in zip(row_of[~small], vals[~small]):
            spill.setdefault(int(r), []).append(int(v))
    return mask, spill


def decode_mask(m: int) -> list[int]:
    return [k for k in range(64) if (m >> k) & 1]


@dataclass
class Side:
    cols: dict[str, np.ndarray]
    spill: dict[int, list[int]] = field(default_factory=dict)
    source: str = ""
    n_outside_window: int = 0

    @property
    def n(self) -> int:
        return len(next(iter(self.cols.values()))) if self.cols else 0


def _read_side(folder: str, side: str, want: list[str], lo: int, hi: int) -> tuple[pa.Table | None, list[str]]:
    base = os.path.join(C.FILTERED_DIR, folder)
    tables, used = [], []
    for fn in (f"{side}.parquet", f"{side}_repair_1c.parquet"):
        p = os.path.join(base, fn)
        if not os.path.exists(p):
            continue
        avail = set(pq.ParquetFile(p).schema_arrow.names)
        t = pq.read_table(p, columns=[c for c in want if c in avail])
        if "sip_timestamp" not in t.column_names or t.num_rows == 0:
            continue
        for c in want:                       # tolerate degenerate files with a reduced column set
            if c not in t.column_names:
                t = t.append_column(c, pa.nulls(t.num_rows))
        i = t.schema.get_field_index("participant_timestamp")
        if i >= 0 and pa.types.is_floating(t.schema.field(i).type):     # some files store ns times as double, which will not merge with int64 ones
            t = t.set_column(i, "participant_timestamp", t.column(i).cast(pa.int64(), safe=False))
        tables.append(t.select(want))
        used.append(fn)
    if not tables:
        return None, used
    t = pa.concat_tables(tables, promote_options="permissive") if len(tables) > 1 else tables[0]
    return t, used


def _num(t: pa.Table, name: str, dt) -> np.ndarray:
    """Column -> numpy; absent / all-null (null-typed) columns of degenerate files become zeros."""
    col = t[name]
    if pa.types.is_null(col.type):
        return np.zeros(t.num_rows, dtype=dt)
    return col.fill_null(0).to_numpy(zero_copy_only=False).astype(dt)


def _finish_trades(t: pa.Table, lo4: int, hi8: int) -> Side:
    ts = t["sip_timestamp"].to_numpy()
    keep = (ts >= lo4) & (ts <= hi8)
    n_out = int((~keep).sum())
    if n_out:
        t = t.filter(pa.array(keep))
    ts = t["sip_timestamp"].to_numpy()
    seq = _num(t, "sequence_number", np.int64)
    order = None
    if ts.size > 1 and (np.diff(ts) < 0).any():
        order = np.lexsort((seq, ts))
    elif ts.size > 1:                         # equal timestamps: stable by sequence number
        eq = np.diff(ts) == 0
        if eq.any() and (np.diff(seq)[eq] < 0).any():
            order = np.lexsort((seq, ts))
    g = lambda name, dt: _num(t, name, dt)
    cols = {"ts": ts.astype(np.int64), "seq": seq, "price": g("price", np.float64), "size": g("size", np.int64),
            "exch": g("exchange", np.int16), "tape": g("tape", np.int8),
            "pts": g("participant_timestamp", np.int64)}           # when the participant executed it (0 = not carried); halts.py: late reports
    cond, spill = _bitmask(t["conditions"], ts.size)
    cols["cond"] = cond
    if order is not None:
        cols = {k: v[order] for k, v in cols.items()}
        if spill:
            inv = np.empty_like(order); inv[order] = np.arange(order.size)
            spill = {int(inv[r]): v for r, v in spill.items()}
    return Side(cols, spill, n_outside_window=n_out)


def _finish_quotes(t: pa.Table, lo4: int, hi8: int) -> Side:
    ts = t["sip_timestamp"].to_numpy()
    keep = (ts >= lo4) & (ts <= hi8)
    n_out = int((~keep).sum())
    if n_out:
        t = t.filter(pa.array(keep))
    ts = t["sip_timestamp"].to_numpy()
    seq = _num(t, "sequence_number", np.int64)
    order = np.lexsort((seq, ts)) if ts.size > 1 and (np.diff(ts) < 0).any() else None
    g = lambda name, dt: _num(t, name, dt)
    cols = {"ts": ts.astype(np.int64), "seq": seq, "bid": g("bid_price", np.float64), "ask": g("ask_price", np.float64),
            "bsz": g("bid_size", np.int64), "asz": g("ask_size", np.int64),
            "bex": g("bid_exchange", np.int16), "aex": g("ask_exchange", np.int16)}
    cols["cond"], _ = _bitmask(t["conditions"], ts.size)
    cols["ind"], _ = _bitmask(t["indicators"], ts.size)
    if order is not None:
        cols = {k: v[order] for k, v in cols.items()}
    return Side(cols, {}, n_outside_window=n_out)


def coverage(n: int, first_ts: int | None, last_ts: int | None, t0400: int, t2000: int) -> dict:
    """Possible vendor row cap: a round row count (multiple of the 50k page, or one short of it), n >= 100k."""
    round_count = n >= 2 * C.ROW_CAP_STEP and (n % C.ROW_CAP_STEP == 0 or (n + 1) % C.ROW_CAP_STEP == 0)
    late_min = None if first_ts is None else round((first_ts - t0400) / NS / 60, 1)
    return {"n": int(n), "possible_row_cap": bool(round_count), "round_count": bool(round_count),
            "first_print_min_after_0400": late_min,
            "last_print_min_before_2000": None if last_ts is None else round((t2000 - last_ts) / NS / 60, 1)}


@dataclass
class Day:
    ticker: str
    date: str
    t0400: int
    t2000: int
    trades: Side
    quotes: Side
    meta: dict


class DayStore:
    """Process-wide LRU of loaded ticker-days; thread-safe; processed days cached to parquet under cache/days/."""

    def __init__(self, folders: FolderIndex | None = None, max_days: int = 6, use_disk_cache: bool = True, cache_dir=None):
        self.cache_dir = cache_dir or C.DAY_CACHE
        self.folders = folders or FolderIndex()
        self.max_days = max_days
        self.use_disk_cache = use_disk_cache
        self._lru: OrderedDict[tuple[str, str], Day] = OrderedDict()
        self._lock = threading.Lock()
        self._key_locks: dict[tuple[str, str], threading.Lock] = {}

    def get(self, ticker: str, date: str) -> Day:
        key = (ticker, date)
        with self._lock:
            if key in self._lru:
                self._lru.move_to_end(key)
                return self._lru[key]
            kl = self._key_locks.setdefault(key, threading.Lock())
        with kl:                               # one loader per ticker-day; others wait for it
            with self._lock:
                if key in self._lru:
                    return self._lru[key]
            day = self._load(ticker, date)
            with self._lock:
                self._lru[key] = day
                while len(self._lru) > self.max_days:
                    self._lru.popitem(last=False)
            return day

    # -- internals
    # -- disk cache: processed arrays (union, one copy, sorted, decoded). Deletable; invalidated by a source signature.
    def _signature(self, ticker: str, date: str) -> dict:
        sig = {"v": 2}                                            # v2: trades carry `pts` (participant timestamp)
        for side in ("trades", "quotes"):
            folder = self.folders.pick(ticker, date, side)
            files = []
            if folder:
                for fn in (f"{side}.parquet", f"{side}_repair_1c.parquet"):
                    fp = os.path.join(C.FILTERED_DIR, folder, fn)
                    if os.path.exists(fp):
                        st = os.stat(fp)
                        files.append([fn, st.st_size, st.st_mtime_ns])
            sig[side] = {"folder": folder, "files": files}
        return sig

    def _cache_base(self, ticker: str, date: str):
        return os.path.join(self.cache_dir, date, ticker)

    def _try_cache(self, ticker: str, date: str) -> Day | None:
        base = self._cache_base(ticker, date)
        mp = base + "_meta.json"
        if not os.path.exists(mp):
            return None
        try:
            m = json.load(open(mp, encoding="utf-8"))
            sig = self._signature(ticker, date)
            if m["sig"] != sig:
                # The source folder is gone (2020-2022 are no longer in data/filtered): the processed copy is the only one left, so it is served, never rebuilt from nothing.
                if m["sig"].get("v") != sig["v"] or any(m["sig"][x] != sig[x] and sig[x]["folder"] is not None for x in ("trades", "quotes")):
                    return None
                m["meta"]["source_missing"] = True
            if all(m["sides"][x]["empty"] for x in ("trades", "quotes")) and sig["trades"]["folder"] is None and sig["quotes"]["folder"] is None:
                return self._salvage(ticker, date)
            sides = {}
            for side in ("trades", "quotes"):
                fp = f"{base}_{side}.parquet"
                if m["sides"][side]["empty"]:
                    sides[side] = Side({}, {}, source=m["sides"][side]["source"])
                    continue
                t = pq.read_table(fp)
                cols = {n: t[n].to_numpy(zero_copy_only=False) for n in t.column_names}
                spill = {int(k): v for k, v in m["sides"][side].get("spill", {}).items()}
                sides[side] = Side(cols, spill, source=m["sides"][side]["source"], n_outside_window=m["sides"][side]["n_outside"])
            return Day(ticker, date, m["t0400"], m["t2000"], sides["trades"], sides["quotes"], m["meta"])
        except Exception:
            return None

    def _salvage(self, ticker: str, date: str) -> Day | None:
        """A day whose cache header says "empty" only because the source folder had gone when it was last opened (that used to overwrite the header and
        leave the data files): rebuilt from those files, which are not touched. Lost with the header: condition codes >= 64 and the count of prints
        outside 04:00-20:00. None when there are no data files."""
        base = self._cache_base(ticker, date)
        _, _, t0400, t2000 = session_window(date)
        sides, meta = {}, {"ticker": ticker, "date": date, "t0400_ns": t0400, "t2000_ns": t2000, "source_missing": True, "salvaged": True}
        for side in ("trades", "quotes"):
            fp = f"{base}_{side}.parquet"
            if not os.path.exists(fp):
                sides[side], meta[side] = Side({}, {}, source=""), {"source_folder": None, "files": [], "n": 0, "note": "no folder carries this side"}
                continue
            t = pq.read_table(fp)
            s = sides[side] = Side({n: t[n].to_numpy(zero_copy_only=False) for n in t.column_names}, {}, source="cache")
            if side == "trades" and "pts" not in s.cols:              # written before v2
                return None
            first, last = (int(s.cols["ts"][0]), int(s.cols["ts"][-1])) if s.n else (None, None)
            meta[side] = {"source_folder": None, "files": [], "n_outside_0400_2000": 0, **coverage(s.n, first, last, t0400, t2000), "first_ts": first, "last_ts": last}
        return Day(ticker, date, t0400, t2000, sides["trades"], sides["quotes"], meta) if any(x.n for x in sides.values()) else None

    def cached_span(self, ticker: str, date: str) -> tuple[int, int | None, int | None]:
        """(n, first_ts, last_ts) of a processed day's prints, from the cache file's footer: what the chart's session list needs when the source folder is gone."""
        fp = self._cache_base(ticker, date) + "_trades.parquet"
        try:
            f = pq.ParquetFile(fp)
            i = f.schema_arrow.names.index("ts")
            st = [f.metadata.row_group(k).column(i).statistics for k in range(f.metadata.num_row_groups)]
            return (f.metadata.num_rows, int(st[0].min), int(st[-1].max)) if f.metadata.num_rows else (0, None, None)
        except Exception:
            return 0, None, None

    def has_ticks(self, ticker: str, date: str) -> bool:
        """Can this event day be drawn? Its own source folder, or a processed copy in the cache."""
        return any(d == date for d, _ in self.folders.by_ticker.get(ticker, ())) or os.path.exists(self._cache_base(ticker, date) + "_trades.parquet")

    def _write_cache(self, day: Day) -> None:
        try:
            base = self._cache_base(day.ticker, day.date)
            if any(sd.n == 0 and os.path.exists(f"{base}_{side}.parquet") for side, sd in (("trades", day.trades), ("quotes", day.quotes))):
                return                                                # never blank a side that has a processed copy: its source may simply be missing
            if day.trades.n == 0 and day.quotes.n == 0:
                return                                                # nothing worth caching
            os.makedirs(os.path.dirname(base), exist_ok=True)
            m = {"sig": self._signature(day.ticker, day.date), "t0400": day.t0400, "t2000": day.t2000, "meta": day.meta, "sides": {}}
            for side, sd in (("trades", day.trades), ("quotes", day.quotes)):
                m["sides"][side] = {"empty": sd.n == 0, "source": sd.source, "n_outside": sd.n_outside_window,
                                    "spill": {str(k): v for k, v in sd.spill.items()}}
                if sd.n:
                    pq.write_table(pa.table({k: v for k, v in sd.cols.items() if k not in ("side", "qage")}), f"{base}_{side}.parquet", compression="snappy")
            tmp = base + "_meta.json.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(m, f)
            os.replace(tmp, base + "_meta.json")                  # meta last: a partial cache is never trusted
        except Exception:
            pass                                                  # the cache is an optimisation, never a failure

    def _load(self, ticker: str, date: str) -> Day:
        if self.use_disk_cache:
            day = self._try_cache(ticker, date)
            if day is not None:
                day.meta["from_cache"] = True
                return day
        day = self._load_source(ticker, date)
        if self.use_disk_cache:
            self._write_cache(day)
        return day

    def _load_source(self, ticker: str, date: str) -> Day:
        day_lo, day_hi, t0400, t2000 = session_window(date)
        meta: dict = {"ticker": ticker, "date": date, "t0400_ns": t0400, "t2000_ns": t2000}
        sides = {}
        for side, want, fin in (("trades", TRADE_COLS, _finish_trades), ("quotes", QUOTE_COLS, _finish_quotes)):
            folder = self.folders.pick(ticker, date, side)
            if folder is None:
                sides[side] = Side({}, {}, source="")
                meta[side] = {"source_folder": None, "files": [], "n": 0, "note": "no folder carries this side"}
                continue
            t, used = _read_side(folder, side, want, day_lo, day_hi)
            if t is None:
                sides[side] = Side({}, {}, source=folder)
                meta[side] = {"source_folder": folder, "files": used, "n": 0}
                continue
            # keep the whole ET calendar date, then trim to 04:00-20:00 so the count of stray prints is reported
            ts = t["sip_timestamp"].to_numpy()
            inday = (ts >= day_lo) & (ts <= day_hi)
            if not inday.all():
                t = t.filter(pa.array(inday))
            s = fin(t, t0400, t2000)
            s.source = folder
            sides[side] = s
            first = int(s.cols["ts"][0]) if s.n else None
            last = int(s.cols["ts"][-1]) if s.n else None
            meta[side] = {"source_folder": folder, "files": used, "n_outside_0400_2000": s.n_outside_window,
                          **coverage(s.n, first, last, t0400, t2000), "first_ts": first, "last_ts": last}
        return Day(ticker, date, t0400, t2000, sides["trades"], sides["quotes"], meta)
