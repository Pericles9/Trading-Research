"""moon_fade_v: plain-loop cross-check of engine fills for 40 random trades of the 2024 open-short confirmation run: entry price = prevailing bid at the fill time,
exit price = prevailing ask at the exit time, and that the trigger (last >= 1.35 x prior close, high since 04:00 >= 2 x) holds on prints stamped at or before
entry_t - order latency - signal lag."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from Terminal.replay_terminal.day_store import DayStore
j = pd.read_parquet(Path(__file__).parent / "out" / "v01_trades_joined.parquet")
st = DayStore(max_days=2); bad = 0
tr = pd.read_parquet(ROOT / "research/moonshot/moon_fade/trades/9ab0448b152e.parquet").sample(40, random_state=1)
pcm = j[j.run == "open24"].set_index(["ticker", "date"]).pc
for r in tr.itertuples():
    d = st.get(r.ticker, r.date); q = d.quotes.cols; t = d.trades.cols
    def prev(ts_ms, col):
        k = np.searchsorted(q["ts"], d.t0400 + int(ts_ms * 1e6), "right") - 1
        return q[col][k]
    eb, xa = prev(r.entry_t, "bid"), prev(r.exit_t, "ask")
    dec = d.t0400 + int((r.entry_t - 1000) * 1e6)            # decision time = fill - latency 500 - lag 500 (upper bound on what it may see)
    m = t["ts"] <= dec; pc = pcm[(r.ticker, r.date)]
    last, hi = t["price"][m][-1], t["price"][m].max()
    ok = abs(eb - r.entry_px) < 1e-6 and abs(xa - r.exit_px) < 1e-6 and last >= 1.35 * pc - 1e-9 and hi >= 2 * pc - 1e-9
    bad += not ok
    if not ok: print("MISMATCH", r.ticker, r.date, r.entry_px, eb, r.exit_px, xa, last / pc, hi / pc)
print("checked", len(tr), "mismatches", bad)
