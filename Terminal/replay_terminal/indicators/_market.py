"""The market panel: the OTHER names with a tape on the same date, as an indicator may read them (`feed.market`).

What is on disk. `data/filtered/` holds the tape of every in-scope momentum event from three sessions before it to three after (T-3 .. T+3). On a date D that gives the
tapes of every name whose event is within three sessions of D. Most of them are in that archive BECAUSE OF something that had not happened yet at a given moment of D:
  * a name whose event is AFTER D (D is its T-1 .. T-3) is there because it WILL spike: it never enters the panel;
  * a name whose event IS D is there because, by the close, it had moved enough (and traded enough) to be selected: it enters the panel at its tau, the first
    tick-derived +30% crossing over its prior close (results/attention_excursion/b1, t2_tau). From that moment a live scanner could have seen it. A name with no
    stored crossing never enters on its event day;
  * a name whose event was BEFORE D (D is its T+1 .. T+3) had already been selected: it is in the panel from 04:00.
That is the causal membership rule: a name is in the panel at u only if its being in the archive was knowable at u. It does NOT undo the archive's own selection: the
spine kept only events that cleared a full-day volume floor (D4 Amendment A13: the rejected population is on no table), so names that crossed +30% at u and then failed
that floor are missing from the panel at u. Cross-name measures here are therefore conditional on that selection; the size of the bias is not measurable from disk.

What a plug-in reads. One-second bars of every panel name's prints on the session (04:00-20:00 ET), built from the ticks (never the spine's OHLC/volume, D4), with no print
filter and no halt handling (the halts of OTHER names are not detected). A bar [s, s + 1 s) is readable from its end s + 1 s: values lag the tape by up to one second.
All prints count (odd lots, closing prints...): the panel is an attention measure, not a price series of record.

Every helper answers as of u = g - lag, and in Replay the panel is physically cut at the clock minus the lag (names that join later and bars that end later are not
in it), exactly like the trades and quotes. The self-test runs every indicator on a synthetic panel with names joining before and after its clocks, so an indicator
that reads `feed.market.names` or a column's future fails LOOK-AHEAD like any other.

Built once per date from the parquet files (a few seconds for ~80 names) and cached under cache/market/ (deletable). Read-only on the dataset."""
from __future__ import annotations

import os
import threading
from collections import OrderedDict

import numpy as np

from ._feed import DAY_MS, H, slot_start

VERSION = 1
BAR_MS = 1000.0
SUMS = ("n", "volume", "dollar")
PRICES = ("first", "last", "high", "low")
DERIVED = ("ret_ref", "ret_open", "age_ms", "since_last_ms", "range_bp")
FIELDS = SUMS + PRICES + DERIVED
FIELD_DOCS = {
    "n": "prints in the window (since 04:00 when no window)",
    "volume": "shares in the window",
    "dollar": "dollars traded in the window (price x size)",
    "first": "the session's first print price (04:00 on)",
    "last": "the last print price as of u",
    "high": "highest print in the window (since 04:00 when no window)",
    "low": "lowest print in the window",
    "ret_ref": "last / ref_close - 1, ref_close = the close before the name's EVENT day (tick-derived B1 prior close). On post-event days this spans sessions (A12: flag it)",
    "ret_open": "last / first - 1 (within the session)",
    "age_ms": "ms since the name joined the panel",
    "since_last_ms": "ms since the name's last print (its last bar's end)",
    "range_bp": "(high - low) / low in bp over the window",
}
CAVEAT = ("Cross-name values are conditional on the archive's selection: only names that became momentum events (and cleared the spine's full-day volume floor) have tapes; "
          "a name joins the panel when its selection became knowable (post-event days from 04:00, its event day from its +30% crossing), never earlier (A13: the rejected population is unmeasurable).")


class MarketError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------------------- one date, uncut
class PanelData:
    """Every panel name of one session (uncut): per-name facts, and one-second bars concatenated name after name (offsets `off`).
    Times are ms since 04:00 of the session (the axis of that slot minus its offset)."""

    def __init__(self, date, tickers, relation, event_date, join_ms, ref_close, off, end, n, vol, dol, first, last, high, low):
        self.date = date
        self.tickers, self.relation, self.event_date = list(tickers), list(relation), list(event_date)
        self.join_ms = np.asarray(join_ms, dtype=np.float64)
        self.ref_close = np.asarray(ref_close, dtype=np.float64)
        self.off = np.asarray(off, dtype=np.int64)
        self.end = np.asarray(end, dtype=np.float64)
        self.n, self.vol, self.dol = (np.asarray(a, dtype=np.float64) for a in (n, vol, dol))
        self.first, self.last, self.high, self.low = (np.asarray(a, dtype=np.float64) for a in (first, last, high, low))
        self.nbytes = sum(a.nbytes for a in (self.end, self.n, self.vol, self.dol, self.first, self.last, self.high, self.low))

    def __len__(self):
        return len(self.tickers)

    def rows(self, i):
        return slice(int(self.off[i]), int(self.off[i + 1]))

    def save(self, path):
        tmp = f"{path}.{os.getpid()}.tmp.npz"
        np.savez_compressed(tmp, version=VERSION, date=self.date, tickers=np.array(self.tickers, dtype=object), relation=np.array(self.relation, dtype=object),
                            event_date=np.array(self.event_date, dtype=object), join_ms=self.join_ms, ref_close=self.ref_close, off=self.off, end=self.end, n=self.n, vol=self.vol,
                            dol=self.dol, first=self.first, last=self.last, high=self.high, low=self.low)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path):
        z = np.load(path, allow_pickle=True)
        if int(z["version"]) != VERSION:
            raise ValueError("old panel version")
        return cls(str(z["date"]), z["tickers"].tolist(), z["relation"].tolist(), z["event_date"].tolist(), z["join_ms"], z["ref_close"], z["off"], z["end"],
                   z["n"], z["vol"], z["dol"], z["first"], z["last"], z["high"], z["low"])


def bars_from_ticks(ts_ms: np.ndarray, price: np.ndarray, size: np.ndarray):
    """One-second bars of one name's prints (times in ms since 04:00, sorted): (end, n, volume, dollar, first, last, high, low), one row per second that has a print."""
    if not ts_ms.size:
        z = np.zeros(0)
        return z, z, z, z, z, z, z, z
    sec = np.floor(ts_ms / BAR_MS).astype(np.int64)
    starts = np.flatnonzero(np.r_[True, sec[1:] != sec[:-1]])
    ends = np.r_[starts[1:], sec.size] - 1
    size = size.astype(np.float64)
    return ((sec[starts] + 1) * BAR_MS, np.diff(np.r_[starts, sec.size]).astype(np.float64), np.add.reduceat(size, starts), np.add.reduceat(price * size, starts),
            price[starts], price[ends], np.maximum.reduceat(price, starts), np.minimum.reduceat(price, starts))


def assemble(date, names: list[dict]) -> PanelData:
    """names: [{ticker, relation, event_date, join_ms, ref_close, t (ms since 04:00, sorted), price, size}]."""
    cols = {k: [] for k in ("end", "n", "vol", "dol", "first", "last", "high", "low")}
    off = [0]
    for nm in names:
        b = bars_from_ticks(np.asarray(nm["t"], np.float64), np.asarray(nm["price"], np.float64), np.asarray(nm["size"]))
        for k, a in zip(cols, b):
            cols[k].append(a)
        off.append(off[-1] + b[0].size)
    cat = {k: (np.concatenate(v) if v else np.zeros(0)) for k, v in cols.items()}
    return PanelData(date, [n["ticker"] for n in names], [n["relation"] for n in names], [n["event_date"] for n in names], [n["join_ms"] for n in names],
                     [n.get("ref_close", np.nan) for n in names], off, **cat)


# ---------------------------------------------------------------------------------------------------------- the view a plug-in reads
class Market:
    """`feed.market`: the panel of every loaded session, cut at the feed's clock, read on a grid of axis times.

      feed.market.matrix(field, grid, window_ms=None, include_self=False)   (len(grid), n_columns) array; NaN where the name had not joined by u or has no print yet
      feed.market.reduce(field, grid, how="sum", window_ms=None, above=None, include_self=False)   one value per grid time across the joined names:
                     how = sum | mean | median | max | min | count | share (count / share: names with the field above `above`)
      feed.market.n_names(grid, include_self=False)   names joined by u
      feed.market.rank_self(field, grid, window_ms=None)   this name's percentile (0..1) among the joined names (itself included), NaN when it is not in the panel
      feed.market.available(grid)   True where u's session has a panel
      feed.market.names   per-column facts of the panel AS CUT (ticker, relation, event_date, join_ms): reading them for a grid time before a name's join is a look-ahead the self-test catches
      FIELDS: n volume dollar first last high low ret_ref ret_open age_ms since_last_ms range_bp (see FIELD_DOCS)

    Columns are the panel's names in a fixed order (join time, then ticker). `include_self` adds the indicator's own name when it is in the panel (on its event day, from its
    own +30% crossing). Every value is as of u = g - lag: a bar counts from its end."""

    def __init__(self, provider, slots, as_of_ms, lag_ms, own_ticker=None):
        self._p, self._slots, self._as_of, self.lag_ms, self._own = provider, [float(s) for s in slots], as_of_ms, float(lag_ms), own_ticker
        self._cache: dict = {}
        self.touched = False
        self.caveat = CAVEAT

    # ---------------------------------------------------------------- the cut panel of one slot
    def _panel(self, slot):
        if slot in self._cache:
            return self._cache[slot]
        self.touched = True
        if self._p is not None and hasattr(self._p, "touched"):
            self._p.touched = True
        pd_ = self._p.panel(slot) if self._p is not None else None
        out = None
        if pd_ is not None:
            cut = None if self._as_of is None else float(self._as_of) - slot             # the clock in this session's own ms since 04:00
            keep = [i for i in range(len(pd_)) if np.isfinite(pd_.join_ms[i]) and (cut is None or pd_.join_ms[i] <= cut)]
            keep.sort(key=lambda i: (pd_.join_ms[i], pd_.tickers[i]))
            cols = []
            for i in keep:
                r = pd_.rows(i)
                e = pd_.end[r]
                k = e.size if cut is None else int(np.searchsorted(e, cut, "right"))
                sl = slice(r.start, r.start + k)
                cols.append({"ticker": pd_.tickers[i], "relation": pd_.relation[i], "event_date": pd_.event_date[i], "join_ms": float(pd_.join_ms[i]), "ref_close": float(pd_.ref_close[i]),
                             "end": pd_.end[sl], "cn": np.r_[0.0, np.cumsum(pd_.n[sl])], "cv": np.r_[0.0, np.cumsum(pd_.vol[sl])], "cd": np.r_[0.0, np.cumsum(pd_.dol[sl])],
                             "first": pd_.first[sl], "last": pd_.last[sl], "high": pd_.high[sl], "low": pd_.low[sl], "is_self": self._own is not None and pd_.tickers[i] == self._own})
            out = cols
        self._cache[slot] = out
        return out

    def _grid_slots(self, grid):
        u = np.asarray(grid, dtype=np.float64) - self.lag_ms
        ss = slot_start(u)
        return u, ss

    @property
    def names(self) -> list[dict]:
        """The columns of every loaded session's panel as cut: [{slot, ticker, relation, event_date, join_ms (ms since that session's 04:00)}]."""
        out = []
        for s in self._slots:
            for c in self._panel(s) or ():
                out.append({"slot": s, "ticker": c["ticker"], "relation": c["relation"], "event_date": c["event_date"], "join_ms": c["join_ms"], "is_self": c["is_self"]})
        return out

    def available(self, grid) -> np.ndarray:
        u, ss = self._grid_slots(grid)
        ok = np.zeros(u.size, dtype=bool)
        for s in set(ss.tolist()):
            if s in self._slots and self._panel(s) is not None:
                ok[ss == s] = True
        return ok

    # ---------------------------------------------------------------- per-column values
    @staticmethod
    def _col_values(c, field, uu, window_ms):
        """One column's value at session-local times uu (already >= join), as of each."""
        e = c["end"]
        hi = np.searchsorted(e, uu, "right")
        out = np.full(uu.size, np.nan)
        if field in ("age_ms",):
            return uu - c["join_ms"]
        has = hi > 0
        if field == "since_last_ms":
            out[has] = uu[has] - e[hi[has] - 1]
            return out
        lo = np.zeros_like(hi) if window_ms is None else np.searchsorted(e, uu - float(window_ms), "right")
        lo = np.minimum(lo, hi)
        if field in SUMS:
            cs = {"n": c["cn"], "volume": c["cv"], "dollar": c["cd"]}[field]
            return cs[hi] - cs[lo]
        if field == "last":
            out[has] = c["last"][hi[has] - 1]
            return out
        if field == "first":
            if c["first"].size:
                out[has] = c["first"][0]
            return out
        if field == "ret_open":
            if c["first"].size:
                out[has] = c["last"][hi[has] - 1] / c["first"][0] - 1.0
            return out
        if field == "ret_ref":
            rc = c["ref_close"]
            if np.isfinite(rc) and rc > 0:
                out[has] = c["last"][hi[has] - 1] / rc - 1.0
            return out
        if field in ("high", "low", "range_bp"):
            hi_v = np.full(uu.size, np.nan)
            lo_v = np.full(uu.size, np.nan)
            nz = np.flatnonzero(hi > lo)
            if nz.size:
                if window_ms is None:                                   # since 04:00: running extremes
                    rh, rl = np.maximum.accumulate(c["high"]), np.minimum.accumulate(c["low"])
                    hi_v[nz], lo_v[nz] = rh[hi[nz] - 1], rl[hi[nz] - 1]
                else:
                    for j in nz:                                        # windowed: a direct reduction (bars per window are few)
                        hi_v[j] = c["high"][lo[j]:hi[j]].max()
                        lo_v[j] = c["low"][lo[j]:hi[j]].min()
            if field == "high":
                return hi_v
            if field == "low":
                return lo_v
            with np.errstate(invalid="ignore", divide="ignore"):
                return (hi_v - lo_v) / lo_v * 1e4
        raise MarketError(f"unknown market field '{field}'; fields: {', '.join(FIELDS)}")

    def matrix(self, field, grid, window_ms=None, include_self=False) -> np.ndarray:
        """(len(grid), n_columns): the field for every panel name at every grid time (NaN before the name joined, and where it has no print yet). The columns are those of the
        sessions the grid falls in, in a fixed order; a grid spanning sessions gets the union (a name's column is NaN outside its own session)."""
        if field not in FIELDS:
            raise MarketError(f"unknown market field '{field}'; fields: {', '.join(FIELDS)}")
        if window_ms is not None and not float(window_ms) > 0:
            raise MarketError("window_ms must be > 0")
        u, ss = self._grid_slots(grid)
        blocks = []
        for s in sorted(set(ss.tolist())):
            if s not in self._slots:
                continue
            cols = [c for c in (self._panel(s) or ()) if include_self or not c["is_self"]]
            if not cols:
                continue
            idx = np.flatnonzero(ss == s)
            uu = u[idx] - s
            m = np.full((u.size, len(cols)), np.nan)
            for j, c in enumerate(cols):
                ok = uu >= c["join_ms"]
                if ok.any():
                    m[idx[ok], j] = self._col_values(c, field, uu[ok], window_ms)
            blocks.append(m)
        if not blocks:
            return np.zeros((u.size, 0))
        return blocks[0] if len(blocks) == 1 else np.concatenate(blocks, axis=1)

    def n_names(self, grid, include_self=False) -> np.ndarray:
        m = self.matrix("age_ms", grid, None, include_self)
        out = np.isfinite(m).sum(axis=1).astype(np.float64)
        out[~self.available(grid)] = np.nan
        return out

    def reduce(self, field, grid, how="sum", window_ms=None, above=None, include_self=False) -> np.ndarray:
        """One value per grid time across the names joined by u. NaN where the session has no panel; 0 for sum / count / share when no name has joined yet."""
        m = self.matrix(field, grid, window_ms, include_self)
        av = self.available(grid)
        fin = np.isfinite(m)
        k = fin.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            if how == "sum":
                out = np.where(fin, m, 0.0).sum(axis=1)
            elif how in ("count", "share"):
                if above is None:
                    raise MarketError(f"how='{how}' needs above= (count the names whose {field} is above it)")
                c = (fin & (np.where(fin, m, -np.inf) > float(above))).sum(axis=1).astype(np.float64)
                out = c if how == "count" else np.where(k > 0, c / np.maximum(k, 1), np.nan)
            elif how in ("mean", "median", "max", "min"):
                out = np.full(m.shape[0], np.nan)
                rows = np.flatnonzero(k > 0)
                if rows.size:
                    fn = {"mean": np.nanmean, "median": np.nanmedian, "max": np.nanmax, "min": np.nanmin}[how]
                    out[rows] = fn(m[rows], axis=1)
            else:
                raise MarketError("how must be sum | mean | median | max | min | count | share")
        out = np.asarray(out, dtype=np.float64)
        out[~av] = np.nan
        return out

    def rank_self(self, field, grid, window_ms=None) -> np.ndarray:
        """This name's percentile among the joined names (0 = lowest, 1 = highest; itself included), NaN where it is not in the panel or alone."""
        u, ss = self._grid_slots(grid)
        out = np.full(u.size, np.nan)
        for s in sorted(set(ss.tolist())):
            cols = self._panel(s) if s in self._slots else None
            if not cols:
                continue
            j_self = next((j for j, c in enumerate(cols) if c["is_self"]), None)
            if j_self is None:
                continue
            idx = np.flatnonzero(ss == s)
            sub = np.asarray(grid, dtype=np.float64)[idx]
            m = self.matrix(field, sub, window_ms, include_self=True)
            order = [j for j, c in enumerate(cols)]                       # matrix columns of one slot are its columns in order
            mv = m[:, :len(order)]
            me = mv[:, j_self]
            fin = np.isfinite(mv)
            k = fin.sum(axis=1)
            below = (fin & (np.where(fin, mv, np.inf) < me[:, None])).sum(axis=1)
            ok = np.isfinite(me) & (k > 1)
            out[idx[ok]] = below[ok] / (k[ok] - 1)
        return out


# ---------------------------------------------------------------------------------------------------------- the real provider (data/filtered)
_NAMES = {"frame": None, "lock": threading.Lock()}
_MEM: OrderedDict = OrderedDict()
_MEM_LOCK = threading.Lock()
_BUILD_LOCKS: dict = {}
MEM_PANELS = 4


def _cache_dir():
    from .. import config as C
    d = C.CACHE_DIR / "market" / f"v{VERSION}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _names_frame(catalog_df=None):
    """In-scope events with their XNYS session index, +30% crossing (ns) and tick-derived prior close: who can be in a panel, and from when."""
    with _NAMES["lock"]:
        if _NAMES["frame"] is not None:
            return _NAMES["frame"]
        import pandas as pd
        from ..meta import _cal
        df = catalog_df
        if df is None:
            from ..meta import Catalog
            df = Catalog().df
        d = df[df.in_scope.astype(bool)][["ticker", "date", "tau_ns", "prior_close_exact"]].dropna(subset=["date"]).copy()
        cal = _cal()
        sess = cal.sessions_in_range(min(d.date), max(d.date))
        idx = {s.strftime("%Y-%m-%d"): i for i, s in enumerate(sess)}
        d["si"] = d.date.map(idx)
        d = d.dropna(subset=["si"])
        d["si"] = d.si.astype(int)
        _NAMES["frame"] = (d, idx, [s.strftime("%Y-%m-%d") for s in sess])
        return _NAMES["frame"]


def members(date: str, catalog_df=None) -> list[dict]:
    """Who is in the panel of `date`, with the time each joins (ms since 04:00 of `date`): names with an event 0..3 sessions before it (post-event: 04:00), or on it (its +30%
    crossing; never without one). Names whose event is after `date` are never members. One row per ticker (its earliest join)."""
    from ..day_store import session_window
    d, idx, _ = _names_frame(catalog_df)
    if date not in idx:
        return []
    di = idx[date]
    t0400 = session_window(date)[2]
    rows = d[(d.si <= di) & (d.si >= di - 3)]
    import pandas as pd
    best: dict = {}
    for r in rows.itertuples(index=False):
        if r.si < di:
            j, rel = 0.0, "post_event"
        else:
            tau = r.tau_ns
            j = np.inf if pd.isna(tau) else (int(tau) - t0400) / 1e6               # no stored +30% crossing: never in the panel on its event day
            rel = "event_day"
        cur = best.get(r.ticker)
        if cur is None or j < cur["join_ms"] or (j == cur["join_ms"] and r.date > cur["event_date"]):
            rc = r.prior_close_exact
            best[r.ticker] = {"ticker": r.ticker, "relation": rel, "event_date": r.date, "join_ms": float(j), "ref_close": np.nan if pd.isna(rc) else float(rc)}
    return sorted(best.values(), key=lambda x: (x["join_ms"], x["ticker"]))


def build_panel(date: str, catalog_df=None, folders=None) -> PanelData:
    """Read every member's prints of `date` from its event folder (main + repair parquet) and bin them by second."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    from .. import config as C
    from ..day_store import FolderIndex, session_window
    fi = folders or _folders()
    _, _, t0400, t2000 = session_window(date)
    names = []
    for m in members(date, catalog_df):
        if not np.isfinite(m["join_ms"]):
            continue
        f = fi.pick(m["ticker"], date)
        tabs = []
        if f is not None:
            for fn in ("trades.parquet", "trades_repair_1c.parquet"):
                p = os.path.join(C.FILTERED_DIR, f, fn)
                if not os.path.exists(p):
                    continue
                try:
                    t = pq.read_table(p, columns=["sip_timestamp", "price", "size"], filters=[("sip_timestamp", ">=", t0400), ("sip_timestamp", "<", t2000)])
                except (OSError, ValueError, pa.ArrowInvalid):
                    continue
                if t.num_rows:
                    tabs.append(t)
        if tabs:
            t = pa.concat_tables(tabs, promote_options="permissive") if len(tabs) > 1 else tabs[0]
            ts = t["sip_timestamp"].to_numpy().astype(np.int64)
            px = t["price"].fill_null(np.nan).to_numpy(zero_copy_only=False).astype(np.float64)
            sz = t["size"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.float64)
            o = np.argsort(ts, kind="stable")
            ts, px, sz = ts[o], px[o], sz[o]
            ok = np.isfinite(px) & (px > 0) & (sz > 0)
            names.append({**m, "t": (ts[ok] - t0400) / 1e6, "price": px[ok], "size": sz[ok]})
        else:
            names.append({**m, "t": np.zeros(0), "price": np.zeros(0), "size": np.zeros(0)})
    return assemble(date, names)


_FI = {"fi": None, "lock": threading.Lock()}


def _folders():
    with _FI["lock"]:
        if _FI["fi"] is None:
            from ..day_store import FolderIndex
            _FI["fi"] = FolderIndex()
        return _FI["fi"]


def panel_for_date(date: str, catalog_df=None) -> PanelData | None:
    """The panel of one date: memory, then cache/market/, then built (and cached). None for a date that is not an XNYS session of the catalog."""
    with _MEM_LOCK:
        if date in _MEM:
            _MEM.move_to_end(date)
            return _MEM[date]
        lk = _BUILD_LOCKS.setdefault(date, threading.Lock())
    with lk:
        with _MEM_LOCK:
            if date in _MEM:
                return _MEM[date]
        _, idx, _ = _names_frame(catalog_df)
        if date not in idx:
            return None
        path = _cache_dir() / f"{date}.npz"
        pdata = None
        if path.exists():
            try:
                pdata = PanelData.load(path)
            except Exception:                                           # noqa: BLE001  (a stale or broken cache file is rebuilt)
                pdata = None
        if pdata is None:
            pdata = build_panel(date, catalog_df)
            try:
                pdata.save(path)
            except OSError:
                pass
        with _MEM_LOCK:
            _MEM[date] = pdata
            while len(_MEM) > MEM_PANELS:
                _MEM.popitem(last=False)
        return pdata


class Provider:
    """What a Source carries for `feed.market`: the panel of each loaded session (slot offset -> date), built lazily."""

    def __init__(self, slot_dates: dict, catalog_df=None, own_ticker=None):
        self.slot_dates = {float(k): v for k, v in slot_dates.items()}
        self._df = catalog_df
        self.own_ticker = own_ticker
        self.touched = False

    def panel(self, slot):
        d = self.slot_dates.get(float(slot))
        return None if d is None else panel_for_date(d, self._df)


# ---------------------------------------------------------------------------------------------------------- the self-test's synthetic panel
class SyntheticProvider:
    """Seeded fake panels for the self-test, one per synthetic session: names that join at 04:00, before the self-test's clocks, between them and after them, one that never joins,
    and the indicator's own name joining mid-session. Random-walk prints. Never research data."""

    OWN = "SELF"

    def __init__(self, slots, seed=23, rows=True):
        self.own_ticker = self.OWN
        self.touched = False
        self._p = {}
        joins = (("PA", "post_event", 0.0), ("PB", "post_event", 0.0), ("EA", "event_day", 0.4 * H + 1500.0), ("EB", "event_day", 5.5 * H + 30_000.0),
                 ("EC", "event_day", 6.0 * H + 7777.0), ("ED", "event_day", 9.2 * H), ("EE", "event_day", 13.0 * H), ("EN", "event_day", np.inf), (self.OWN, "event_day", 2.0 * H))
        for s in sorted(float(x) for x in slots):
            k = int(round(s / DAY_MS)) + 3                                   # each session's panel depends on that session only (the VIEW check loads fewer of them)
            rng = np.random.default_rng(seed * 100 + k)
            names = []
            for tk, rel, j in joins:
                n = int(rng.integers(300, 1500)) if rows else 0
                t = np.sort(rng.uniform(0.05 * H, 15.9 * H, n))
                px = rng.uniform(1.0, 9.0) * np.exp(np.cumsum(rng.normal(0, 0.003, n)))
                sz = rng.choice([1.0, 100.0, 200.0, 500.0, 2500.0], n)
                names.append({"ticker": tk, "relation": rel, "event_date": "2000-01-0%d" % (k + 1), "join_ms": j, "ref_close": float(rng.uniform(1.0, 6.0)), "t": t, "price": px, "size": sz})
            self._p[s] = assemble("synthetic", names)

    def panel(self, slot):
        return self._p.get(float(slot))


__all__ = ["Market", "Provider", "SyntheticProvider", "panel_for_date", "members", "FIELDS", "FIELD_DOCS", "CAVEAT", "MarketError"]
