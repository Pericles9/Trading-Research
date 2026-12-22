"""Decile screen of the moon_mbo features (2023 discovery only). Short round trip ~ -fwd_mid - spread_at_t; long = fwd_take (ask->bid, 500 ms delay).
Per feature: mean round trip in the bottom and top decile (and top/bottom 2%), each horizon, on all rows and on spread < cap. Ticker-mean (equal weight
per ticker) beside the row mean, to stop a few names carrying it."""
import sys
import numpy as np
import pandas as pd

P = sys.argv[1]
CAP = float(sys.argv[2]) if len(sys.argv) > 2 else 1e9
d = pd.read_parquet(P)
d = d[(d.spread_bps < CAP) & d.spread_bps.notna()]
for h in (30, 60, 300):
    d[f"S{h}"] = -d[f"fwd_mid_bp_{h}"] - d.spread_bps
    d[f"L{h}"] = d[f"fwd_take_bp_{h}_t10000"]
feats = [c for c in d.columns if c not in ("ticker", "date", "t_ms", "spread_bps", "price", "year") and not c.startswith(("fwd_", "S", "L"))]
print("rows", len(d), "tickers", d.ticker.nunique(), "base:", {c: round(d[c].mean(), 1) for c in ("S30", "S60", "S300", "L30", "L60", "L300")})
res = []
for f in feats:
    x = d[f]
    ok = x.notna() & np.isfinite(x)
    if ok.sum() < 1000 or x[ok].nunique() < 20:
        continue
    for tail, q in (("lo10", (0, .1)), ("hi10", (.9, 1)), ("lo2", (0, .02)), ("hi2", (.98, 1))):
        lo, hi = x[ok].quantile(q[0]), x[ok].quantile(q[1])
        s = d[ok & (x >= lo) & (x <= hi)]
        if len(s) < 200:
            continue
        r = {"feat": f, "tail": tail, "n": len(s), "tick": s.ticker.nunique()}
        for c in ("S60", "S300", "L60", "L300"):
            r[c] = s[c].mean()
            r[c + "_tk"] = s.groupby("ticker")[c].mean().mean()
        res.append(r)
r = pd.DataFrame(res)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
for c in ("S60", "S300", "L60", "L300"):
    print("\n== best by", c)
    print(r.sort_values(c, ascending=False).head(12).round(1).to_string(index=False))
r.to_csv(P.replace(".parquet", f"_deciles_cap{int(min(CAP, 99999))}.csv"), index=False)
