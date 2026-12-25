"""Per-second tracks: for every ticker of a day, the last trade price, the cumulative volume, the cumulative DOLLAR volume
(sum of price x size over the prints) and the cumulative number of
prints at the end of each second of 04:00-20:00 ET. Tiny (about 230 kB per busy name), tick-derived, and shipped to the browser so list panels (events,
scanner) can follow the replay clock continuously without a request per frame.

Time is the sip timestamp. Second s covers [t0400 + s, t0400 + s + 1) ns-seconds; the value for s is the last print with
timestamp < the end of that second, forward-filled, NaN before the first print. In Replay a client reads the last COMPLETED
second (clock - 1 s), so no print after the clock can enter; Hindsight reads the second containing the clock.
Cached under cache/tracks/<date>/<ticker>.npz with a source signature (deletable, rebuilt on demand).

PREFIX (v4): the tracks also carry the PRIOR session from its regular close (16:00 ET; 13:00 after an early close, XNYS calendar) to its
20:00 end, at negative seconds: on the chart axis the prior session's 20:00 sits at 0 (sessions are laid end to end), so 16:00 yesterday
is second -14400. That is what the "start at end of yesterday" setting shows. Cumulative columns run continuously from the first prefix
print; `ds0` is the first second of the event day's own prints, so a client with the setting off reads nothing before it and subtracts
the prefix totals (tracks.js does both).
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow.parquet as pq

from . import config as C
from .day_store import NS, FolderIndex, _read_side, session_window

SECONDS = 57_600
NO_DAY = -(10 ** 9)                       # cache sentinel: no prints on the event day itself (only the prior-session prefix)


class TrackBuilder:
    def __init__(self, folders: FolderIndex, cache_dir=None, workers: int = 4):
        self.folders = folders
        self.cache_dir = str(cache_dir or (C.CACHE_DIR / "tracks"))
        self.pool = ThreadPoolExecutor(max_workers=workers)

    @staticmethod
    def _files(folder):
        files = []
        if folder:
            for fn in ("trades.parquet", "trades_repair_1c.parquet"):
                fp = os.path.join(C.FILTERED_DIR, folder, fn)
                if os.path.exists(fp):
                    st = os.stat(fp)
                    files.append([fn, st.st_size, st.st_mtime_ns])
        return files

    def _signature(self, ticker: str, date: str) -> dict:
        from .meta import prior_session, rth_bounds
        folder = self.folders.pick(ticker, date, "trades")
        prior = prior_session(date)
        rb = rth_bounds(prior) if prior else None
        pfolder = self.folders.pick(ticker, prior, "trades") if rb else None
        gone = [d for d, f in ((date, folder), (prior if rb else None, pfolder)) if d and not f and os.path.exists(self._day_file(ticker, d))]
        # v2: + cumulative print count; v3: + cumulative dollar volume; v4: + the prior session from its regular close (negative seconds)
        return {**({"day_cache": gone} if gone else {}), "v": 4, "folder": folder, "files": self._files(folder), "prior": prior if rb else None, "close_ns": rb[1] if rb else None,
                "pfolder": pfolder, "pfiles": self._files(pfolder)}

    @staticmethod
    def _day_file(ticker: str, date: str) -> str:
        """The processed copy of a day (day_store.py): the only prints left when the source folder is gone."""
        return os.path.join(C.DAY_CACHE, date, f"{ticker}_trades.parquet")

    @staticmethod
    def _usable(old: dict, sig: dict) -> bool:
        """Is a cached track still right? Yes when nothing changed, and when all that changed is that a source folder it was built from is no longer there."""
        if old == sig:
            return True
        same = all(old.get(k) == sig.get(k) for k in ("v", "prior", "close_ns"))
        kept = all((old.get(f) == sig[f] and old.get(x) == sig[x]) or (old.get(f) and not sig[f]) for f, x in (("folder", "files"), ("pfolder", "pfiles")))
        return same and kept and bool(old.get("folder"))

    def _path(self, ticker: str, date: str) -> str:
        return os.path.join(self.cache_dir, date, f"{ticker}.npz")

    def get(self, ticker: str, date: str) -> dict | None:
        """{'s0': first second index, 'price': float32[n], 'vol': float32[n], 'dol': float64[n], 'cnt': uint32[n]} or None if the ticker has no trades that day."""
        sig = self._signature(ticker, date)
        p = self._path(ticker, date)
        try:
            z = np.load(p, allow_pickle=False)
            if self._usable(json.loads(str(z["sig"])), sig):
                ds0 = int(z["ds0"])
                return None if int(z["n"]) == 0 else {"s0": int(z["s0"]), "ds0": None if ds0 == NO_DAY else ds0, "price": z["price"], "vol": z["vol"], "dol": z["dol"], "cnt": z["cnt"]}
        except Exception:
            pass
        if not sig["folder"] and not sig["pfolder"] and not sig.get("day_cache"):
            return None
        tr = self._build(ticker, date, sig)
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + ".tmp.npz"
            if tr is None:
                np.savez(tmp, sig=json.dumps(sig), n=0, s0=0, ds0=NO_DAY, price=np.zeros(0, np.float32), vol=np.zeros(0, np.float32), dol=np.zeros(0, np.float64), cnt=np.zeros(0, np.uint32))
            else:
                np.savez(tmp, sig=json.dumps(sig), n=len(tr["price"]), s0=tr["s0"], ds0=NO_DAY if tr["ds0"] is None else tr["ds0"], price=tr["price"], vol=tr["vol"], dol=tr["dol"], cnt=tr["cnt"])
            os.replace(tmp, p)
        except Exception:
            pass                                                   # the cache is an optimisation, never a failure
        return tr

    @classmethod
    def _prints(cls, ticker: str, folder, date: str, lo_ns: int, hi_ns: int, ref_ns: int):
        """(seconds relative to ref_ns, price, size) of the prints of `date` stamped in [lo_ns, hi_ns), in tape order; None if none."""
        if folder:
            day_lo, day_hi, _, _ = session_window(date)
            t, _ = _read_side(folder, "trades", ["sip_timestamp", "sequence_number", "price", "size"], day_lo, day_hi)
        elif os.path.exists(cls._day_file(ticker, date)):
            t = pq.read_table(cls._day_file(ticker, date), columns=["ts", "seq", "price", "size"]).rename_columns(["sip_timestamp", "sequence_number", "price", "size"])
        else:
            return None
        if t is None:
            return None
        ts = t["sip_timestamp"].to_numpy()
        keep = (ts >= lo_ns) & (ts < hi_ns)
        if not keep.any():
            return None
        seq = t["sequence_number"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.int64)[keep]
        px = t["price"].fill_null(np.nan).to_numpy(zero_copy_only=False).astype(np.float64)[keep]
        sz = t["size"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.float64)[keep]
        ts = ts[keep].astype(np.int64)
        o = np.lexsort((seq, ts))
        return (ts[o] - ref_ns) // NS, px[o], sz[o]

    def _build(self, ticker: str, date: str, sig: dict) -> dict | None:
        _, _, t0400, t2000 = session_window(date)
        day = self._prints(ticker, sig["folder"], date, t0400, t2000, t0400)
        pre = None
        if sig["prior"]:
            p2000 = session_window(sig["prior"])[3]
            pre = self._prints(ticker, sig["pfolder"], sig["prior"], sig["close_ns"], p2000, p2000)       # negative seconds: 16:00 yesterday = -14400
        if day is None and pre is None:
            return None
        parts = [x for x in (pre, day) if x is not None]
        sec, px, sz = (np.concatenate([p[i] for p in parts]) for i in range(3))
        ds0 = int(day[0][0]) if day is not None else None
        s0, s1 = int(sec[0]), int(sec[-1])
        idx = np.searchsorted(sec, np.arange(s0, s1 + 1), side="right") - 1          # last print at or before the end of each second
        cum = np.cumsum(sz)
        dol = np.cumsum(np.nan_to_num(px, nan=0.0) * sz)                       # dollars = price x size, float64 (a float32 cumulative loses cents on big days)
        return {"s0": s0, "ds0": ds0, "price": px[idx].astype(np.float32), "vol": cum[idx].astype(np.float32), "dol": dol[idx], "cnt": (idx + 1).astype(np.uint32)}

    def many(self, tickers: list[str], date: str) -> dict[str, dict | None]:
        futs = {tk: self.pool.submit(self.get, tk, date) for tk in tickers}
        return {tk: f.result() for tk, f in futs.items()}
