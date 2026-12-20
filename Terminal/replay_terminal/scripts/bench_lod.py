"""Acceptance test 4: LOD latency (server side, warm) incl. wire packing. Usage: python -m Terminal.replay_terminal.scripts.bench_lod"""
import time, statistics
import numpy as np
from Terminal.replay_terminal.day_store import DayStore, NS
from Terminal.replay_terminal import lod

def tm(f, reps=15):
    f(); ts = []
    for _ in range(reps):
        t = time.perf_counter(); out = f(); ts.append((time.perf_counter() - t) * 1000)
    return statistics.median(ts), max(ts), out

store = DayStore(use_disk_cache=False)
for tk, date in (("AMC", "2021-06-02"), ("GME", "2021-01-28"), ("ABOS", "2023-05-05")):
    t = time.perf_counter(); d = store.get(tk, date); load_s = time.perf_counter() - t
    t = time.perf_counter(); lod.classify_side(d); side_s = time.perf_counter() - t
    print(f"== {tk} {date}: trades {d.trades.n:,} quotes {d.quotes.n:,}  load {load_s:.2f}s  side-classify (once) {side_s:.2f}s")
    ts = d.trades.cols["ts"]; mid = int(ts[len(ts) // 2])
    views = {"full day": (d.t0400, d.t2000), "1 hour": (mid - 1800 * NS, mid + 1800 * NS), "1 minute": (mid - 30 * NS, mid + 30 * NS),
             "1 second": (mid - NS // 2, mid + NS // 2)}
    for name, (a, b) in views.items():
        med, mx, (h, arr) = tm(lambda: lod.trades_view(d, a, b, nbins=2048))
        pk, pmx, blob = tm(lambda: lod.pack(*lod.trades_view(d, a, b, nbins=2048)))
        mq, _, (hq, _a) = tm(lambda: lod.quotes_view(d, a, b, nbins=2048))
        mb, _, (hb, bb) = tm(lambda: lod.bars_view(d, a, b, 10))
        print(f"  {name:9s} prints in view {h['n_in_view']:>9,} -> {h['mode']:3s} {h['n']:>7,} pts | trades {med:6.1f} ms (max {mx:6.1f}) "
              f"| +pack {pk:6.1f} ms, {len(blob)/1e6:5.2f} MB | quotes {mq:6.1f} ms | bars(10s) {mb:6.1f} ms")
