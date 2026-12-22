"""Pre-build the Nasdaq per-second feed cache (cache/mbo/feed, deletable) for 2024 event days: no outcome is read, only the book rows the engine would build anyway."""
import os, sys, time
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from Terminal.replay_terminal.indicators import _mbo as M
fs = sorted(f for f in os.listdir(M.RAW) if "_2024-" in f)
t0 = time.time()
for i, f in enumerate(fs):
    tk, dt = f.split(".mbo")[0].rsplit("_", 1)
    try:
        M.build_day(tk, dt)
    except Exception as e:
        print("fail", tk, dt, e, flush=True)
    if i % 250 == 0:
        print(i, len(fs), round(time.time() - t0), flush=True)
print("done", round(time.time() - t0))
