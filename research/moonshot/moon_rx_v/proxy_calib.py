"""moon_rx_v: calibrate excluded_proxy.py's hand replay against the engine on in-scope confirmation trades (run 3d5e75671723), random 150 events."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
sys.argv = [sys.argv[0]]
src = open("research/moonshot/moon_rx_v/excluded_proxy.py").read().split("evs = json.load")[0]
exec(src)
t = pd.read_parquet("research/moonshot/moon_rx_v/trades_3d5e75671723.parquet").sample(150, random_state=1)
rows = []
for tk, d, nb in zip(t.ticker, t.date.astype(str), t.net_bp):
    try:
        r = one(tk, d)
        if r: rows.append({**r, "engine_net_bp": nb})
    except Exception as ex:
        print(tk, d, ex)
x = pd.DataFrame(rows); x.to_csv("research/moonshot/moon_rx_v/proxy_calib.csv", index=False)
print("n", len(x), "proxy mean", x.net_bp.mean(), "engine mean", x.engine_net_bp.mean(), "corr", x[["net_bp", "engine_net_bp"]].corr().iloc[0, 1],
      "median abs diff", (x.net_bp - x.engine_net_bp).abs().median(), "gap>=60 share", (x.gap >= 60).mean())
