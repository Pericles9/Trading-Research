"""One-off patch (kept as history): processed-day disk cache in day_store.py (cache/days/<date>/<ticker>_*.parquet)."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "day_store.py"
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)


rep("import os\nimport threading\n", "import json\nimport os\nimport threading\n")
rep("    def __init__(self, folders: FolderIndex | None = None, max_days: int = 6, use_disk_cache: bool = True):\n        self.folders = folders or FolderIndex()",
    "    def __init__(self, folders: FolderIndex | None = None, max_days: int = 6, use_disk_cache: bool = True, cache_dir=None):\n        self.cache_dir = cache_dir or C.DAY_CACHE\n        self.folders = folders or FolderIndex()")
rep("    def _load(self, ticker: str, date: str) -> Day:\n",
    '''    # -- disk cache: processed arrays (union, one copy, sorted, decoded). Deletable; invalidated by a source signature.
    def _signature(self, ticker: str, date: str) -> dict:
        sig = {"v": 1}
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
            if m["sig"] != self._signature(ticker, date):
                return None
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

    def _write_cache(self, day: Day) -> None:
        try:
            base = self._cache_base(day.ticker, day.date)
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
''')
p.write_text(s, encoding="utf-8")
print("day_store.py patched")
