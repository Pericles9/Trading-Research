"""Per-second tracks: for every ticker of a day, the last trade price, the cumulative volume, the cumulative DOLLAR volume
(sum of price x size over the prints) and the cumulative number of
prints at the end of each second of 04:00-20:00 ET. Tiny (about 230 kB per busy name), tick-derived, and shipped to the browser so list panels (events,
scanner) can follow the replay clock continuously without a request per frame.

Time is the sip timestamp. Second s covers [t0400 + s, t0400 + s + 1) ns-seconds; the value for s is the last print with
timestamp < the end of that second, forward-filled, NaN before the first print. In Replay a client reads the last COMPLETED
second (clock - 1 s), so no print after the clock can enter; Hindsight reads the second containing the clock.
Cached under cache/tracks/<date>/<ticker>.npz with a source signature (deletable, rebuilt on demand).
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import config as C
from .day_store import NS, FolderIndex, _read_side, session_window

SECONDS = 57_600


class TrackBuilder:
    def __init__(self, folders: FolderIndex, cache_dir=None, workers: int = 4):
        self.folders = folders
        self.cache_dir = str(cache_dir or (C.CACHE_DIR / "tracks"))
        self.pool = ThreadPoolExecutor(max_workers=workers)

    def _signature(self, ticker: str, date: str) -> dict:
        folder = self.folders.pick(ticker, date, "trades")
        files = []
        if folder:
            for fn in ("trades.parquet", "trades_repair_1c.parquet"):
                fp = os.path.join(C.FILTERED_DIR, folder, fn)
                if os.path.exists(fp):
                    st = os.stat(fp)
                    files.append([fn, st.st_size, st.st_mtime_ns])
        return {"v": 3, "folder": folder, "files": files}          # v2: + cumulative print count; v3: + cumulative dollar volume

    def _path(self, ticker: str, date: str) -> str:
        return os.path.join(self.cache_dir, date, f"{ticker}.npz")

    def get(self, ticker: str, date: str) -> dict | None:
        """{'s0': first second index, 'price': float32[n], 'vol': float32[n], 'dol': float64[n], 'cnt': uint32[n]} or None if the ticker has no trades that day."""
        sig = self._signature(ticker, date)
        if not sig["folder"]:
            return None
        p = self._path(ticker, date)
        try:
            z = np.load(p, allow_pickle=False)
            if json.loads(str(z["sig"])) == sig:
                return None if int(z["n"]) == 0 else {"s0": int(z["s0"]), "price": z["price"], "vol": z["vol"], "dol": z["dol"], "cnt": z["cnt"]}
        except Exception:
            pass
        tr = self._build(ticker, date, sig)
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + ".tmp.npz"
            if tr is None:
                np.savez(tmp, sig=json.dumps(sig), n=0, s0=0, price=np.zeros(0, np.float32), vol=np.zeros(0, np.float32), dol=np.zeros(0, np.float64), cnt=np.zeros(0, np.uint32))
            else:
                np.savez(tmp, sig=json.dumps(sig), n=len(tr["price"]), s0=tr["s0"], price=tr["price"], vol=tr["vol"], dol=tr["dol"], cnt=tr["cnt"])
            os.replace(tmp, p)
        except Exception:
            pass                                                   # the cache is an optimisation, never a failure
        return tr

    def _build(self, ticker: str, date: str, sig: dict) -> dict | None:
        day_lo, day_hi, t0400, t2000 = session_window(date)
        t, _ = _read_side(sig["folder"], "trades", ["sip_timestamp", "sequence_number", "price", "size"], day_lo, day_hi)
        if t is None:
            return None
        ts = t["sip_timestamp"].to_numpy()
        keep = (ts >= t0400) & (ts < t2000)
        if not keep.any():
            return None
        seq = t["sequence_number"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.int64)[keep]
        px = t["price"].fill_null(np.nan).to_numpy(zero_copy_only=False).astype(np.float64)[keep]
        sz = t["size"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.float64)[keep]
        ts = ts[keep].astype(np.int64)
        o = np.lexsort((seq, ts))
        ts, px, sz = ts[o], px[o], sz[o]
        sec = (ts - t0400) // NS
        s0, s1 = int(sec[0]), int(sec[-1])
        idx = np.searchsorted(sec, np.arange(s0, s1 + 1), side="right") - 1          # last print at or before the end of each second
        cum = np.cumsum(sz)
        dol = np.cumsum(np.nan_to_num(px, nan=0.0) * sz)                       # dollars = price x size, float64 (a float32 cumulative loses cents on big days)
        return {"s0": s0, "price": px[idx].astype(np.float32), "vol": cum[idx].astype(np.float32), "dol": dol[idx], "cnt": (idx + 1).astype(np.uint32)}

    def many(self, tickers: list[str], date: str) -> dict[str, dict | None]:
        futs = {tk: self.pool.submit(self.get, tk, date) for tk in tickers}
        return {tk: f.result() for tk, f in futs.items()}
