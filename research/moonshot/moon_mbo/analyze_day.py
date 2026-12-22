"""Screen readout on screen_day_2023 (2023 discovery). Short net = -g - c - locate (2c/share -> 200/price bp); long net = g - c.
Event-level means first (each event-day one vote), then mean across events; 95% CI by ticker bootstrap (200 reps).
Usage: analyze_day.py PARQUET [spread_cap_bp] [mode]  mode=base|feat"""
import sys
import numpy as np
import pandas as pd

P = sys.argv[1]
CAP = float(sys.argv[2]) if len(sys.argv) > 2 else 1e9
MODE = sys.argv[3] if len(sys.argv) > 3 else "feat"
rng = np.random.default_rng(0)
d = pd.read_parquet(P)
d = d[(d.spread < CAP)]
loc = 200.0 / d.price
for h in ("60", "300", "900", "1800", "close"):
    d[f"S{h}"] = -d[f"g{h}"] - d[f"c{h}"] - loc
    d[f"L{h}"] = d[f"g{h}"] - d[f"c{h}"]
OUT = ["S300", "S900", "S1800", "Sclose", "L300", "L900", "L1800"]


def ev_stat(s, col):
    e = s.groupby(["ticker", "date"])[col].mean().dropna()
    t = e.groupby(level=0).agg(["sum", "count"])
    m = e.mean()
    if len(t) < 5:
        return m, np.nan, np.nan, len(e), len(t)
    idx = rng.integers(0, len(t), (200, len(t)))
    bs = t["sum"].values[idx].sum(1) / t["count"].values[idx].sum(1)
    return m, np.percentile(bs, 2.5), np.percentile(bs, 97.5), len(e), len(t)


def row(s, label):
    r = {"bucket": label, "rows": len(s)}
    for c in OUT:
        m, lo, hi, ne, nt = ev_stat(s, c)
        r[c] = f"{m:7.0f} [{lo:5.0f},{hi:5.0f}]"
    r["ev"], r["tk"] = ne, nt
    return r


pd.set_option("display.width", 300); pd.set_option("display.max_rows", 500); pd.set_option("display.max_colwidth", 30)
res = [row(d, "ALL")]
if MODE == "base":
    for col, bins in (("since_tau", [0, 300, 900, 1800, 3600, 7200, 30000]), ("dd_hod", [-1e9, -3000, -2000, -1000, -500, -200, -50, 1]),
                      ("ru_lod", [0, 2000, 5000, 10000, 20000, 1e9]), ("tod", [19800, 21600, 25200, 28800, 32400, 36000, 39600, 43000]),
                      ("price", [0, 1, 2, 5, 10, 1e9]), ("spread", [0, 20, 40, 80, 150, 1e9]), ("hod_age", [0, 60, 300, 900, 3600, 1e9])):
        for a, b in zip(bins[:-1], bins[1:]):
            s = d[(d[col] >= a) & (d[col] < b)]
            if len(s) > 500:
                res.append(row(s, f"{col} [{a},{b})"))
    print(pd.DataFrame(res).to_string(index=False))
else:
    feats = [c for c in d.columns if c not in ("ticker", "date", "k") and not c[0] in "gcSL" and not c.startswith(("gclose", "cclose"))]
    for f in feats:
        x = d[f]
        ok = np.isfinite(x)
        for tail, q in (("lo5", (0, .05)), ("hi5", (.95, 1))):
            lo, hi = x[ok].quantile(q[0]), x[ok].quantile(q[1])
            s = d[ok & (x >= lo) & (x <= hi)]
            if len(s) > 500:
                res.append(row(s, f"{f} {tail}"))
    r = pd.DataFrame(res)
    r["_s"] = r.Sclose.str.slice(0, 7).astype(float)
    r["_s9"] = r.S900.str.slice(0, 7).astype(float)
    r["_l9"] = r.L900.str.slice(0, 7).astype(float)
    print(r.sort_values("_s9", ascending=False).head(25).drop(columns=["_s", "_s9", "_l9"]).to_string(index=False))
    print()
    print(r.sort_values("_s", ascending=False).head(15).drop(columns=["_s", "_s9", "_l9"]).to_string(index=False))
    print()
    print(r.sort_values("_l9", ascending=False).head(15).drop(columns=["_s", "_s9", "_l9"]).to_string(index=False))
