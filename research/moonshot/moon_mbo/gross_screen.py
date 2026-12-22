"""2023 discovery: gross Nasdaq-mid forward move (event-weighted) in each feature's 1% / 5% tails vs the cost (Nasdaq spread), at 60 s and 300 s.
Looks for |gross| well above cost: the only way a seconds-to-minutes signal pays here."""
import numpy as np, pandas as pd, sys
d = pd.read_parquet("screen_day_2023_s10.parquet")
cap = float(sys.argv[1]) if len(sys.argv) > 1 else 1e9
d = d[d.spread < cap]
feats = [c for c in d.columns if c not in ("ticker", "date", "k") and not c[0] in "gc"]
res = []
for f in feats:
    x = d[f]; ok = np.isfinite(x)
    for tail, q in (("lo1", (0, .01)), ("lo5", (0, .05)), ("hi5", (.95, 1)), ("hi1", (.99, 1))):
        lo, hi = x[ok].quantile(q[0]), x[ok].quantile(q[1])
        if lo == hi: continue
        s = d[ok & (x >= lo) & (x <= hi)]
        if len(s) < 300: continue
        e = s.groupby(["ticker", "date"])[["g60", "c60", "g300", "c300", "g900", "c900"]].mean()
        res.append(dict(feat=f, tail=tail, rows=len(s), ev=len(e), tk=s.ticker.nunique(), g60=e.g60.mean(), c60=e.c60.mean(), g300=e.g300.mean(),
                        c300=e.c300.mean(), g900=e.g900.mean(), c900=e.c900.mean()))
r = pd.DataFrame(res)
r["edge300"] = r.g300.abs() - r.c300
r["edge60"] = r.g60.abs() - r.c60
pd.set_option("display.width", 250)
print("cap", cap, "rows", len(d))
print(r.sort_values("edge300", ascending=False).head(20).round(0).to_string(index=False))
print(r.sort_values("edge60", ascending=False).head(12).round(0).to_string(index=False))
