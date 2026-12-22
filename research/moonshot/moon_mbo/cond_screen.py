"""2023 discovery: inside a state subset, does any Nasdaq-book feature separate the short's outcome? Top vs bottom quintile of each feature (within subset),
event-weighted S300 / S900 / Sclose (short net of Nasdaq spread and 2c locate; fees not included)."""
import numpy as np, pandas as pd
rng = np.random.default_rng(2)
d = pd.read_parquet("screen_day_2023_s10.parquet")
loc = 200 / d.price
for h in ("300", "900", "close"):
    d["S" + h] = -d["g" + h] - d["c" + h] - loc
subs = {"A_nearhod_ru50": (d.dd_hod > -300) & (d.ru_lod >= 5000), "B_spike_ret300_p95": d.ret300 > d.ret300.quantile(.95)}
mbo = ["tsi10", "tsi30", "tsi60", "tsi300", "flowz10", "flowz60", "pull_a10", "pull_a60", "pull_b10", "pull_b60", "netadd10", "netadd60", "dask10", "dask60",
       "dbid10", "dbid60", "absorb_a10", "absorb_a60", "absorb_b10", "absorb_b60", "imb1", "imb2", "imb5", "imbq", "depth2", "spread"]
def ev(s, c):
    e = s.groupby(["ticker", "date"])[c].mean().dropna(); return e.mean(), len(e)
for name, m in subs.items():
    s0 = d[m]
    print(f"\n### {name}: rows {len(s0)} base S300 {ev(s0,'S300')[0]:.0f} S900 {ev(s0,'S900')[0]:.0f} Sclose {ev(s0,'Sclose')[0]:.0f} ev {ev(s0,'S900')[1]}")
    out = []
    for f in mbo:
        x = s0[f]; ok = np.isfinite(x)
        if ok.sum() < 500: continue
        q20, q80 = x[ok].quantile(.2), x[ok].quantile(.8)
        lo, hi = s0[ok & (x <= q20)], s0[ok & (x >= q80)]
        if q20 == q80: hi = s0[ok & (x > q80)]
        r = {"feat": f}
        for c in ("S300", "S900", "Sclose"):
            r[c + "_lo"], n1 = ev(lo, c); r[c + "_hi"], n2 = ev(hi, c)
        r["ev_lo"], r["ev_hi"] = n1, n2
        r["diff900"] = r["S900_hi"] - r["S900_lo"]
        out.append(r)
    o = pd.DataFrame(out).sort_values("diff900")
    print(o.round(0).to_string(index=False))
