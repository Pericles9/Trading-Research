"""Screen 2 (discovery 2020-22 only): short and long after the crossing with stop/trail/time exits."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim, report
df = load([2020, 2021, 2022])
rows = []
for side in ["short", "long"]:
    for delay in [1, 5, 15, 30]:
        for stop in [None, 0.05, 0.10, 0.20]:
            for hold in [30, None]:
                r = sim(df, side, delay, stop=stop, hold=hold)
                rows.append({**report(df, r, f"{side} d{delay} stop{stop} hold{hold}"), "stops": (r.why == "stop").mean().round(2)})
                print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv("research/moonshot/moon_rx/screen2.csv", index=False)
