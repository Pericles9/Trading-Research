"""2023 discovery: near-HOD state x run-up x Nasdaq bid absorption (sells hitting a bid that held, 10 s). Event-level means, ticker CI."""
import numpy as np, pandas as pd, sys
rng = np.random.default_rng(1)
d = pd.read_parquet("screen_day_2023_s10.parquet")
loc = 200 / d.price
for h in ("900", "1800", "close"):
    d["S" + h] = -d["g" + h] - d["c" + h] - loc
def st(s, c):
    e = s.groupby(["ticker", "date"])[c].mean().dropna(); t = e.groupby(level=0).agg(["sum", "count"])
    if len(t) < 5: return f"{e.mean():6.0f} n_ev={len(e)}"
    i = rng.integers(0, len(t), (300, len(t))); b = t["sum"].values[i].sum(1) / t["count"].values[i].sum(1)
    return f"{e.mean():6.0f} [{np.percentile(b,2.5):5.0f},{np.percentile(b,97.5):5.0f}] ev={len(e)} tk={len(t)}"
print("absorb_b10 quantiles near hod:", d.loc[d.dd_hod > -300, "absorb_b10"].quantile([.5, .8, .9, .95, .99]).round(3).to_dict())
for ru in ((0, 5000), (5000, 10000), (10000, 1e9)):
    for dd in (-300, -1000):
        base = d[(d.ru_lod >= ru[0]) & (d.ru_lod < ru[1]) & (d.dd_hod > dd)]
        for lab, s in (("all", base), ("ab10>0.5", base[base.absorb_b10 > .5]), ("ab10>1", base[base.absorb_b10 > 1]), ("ab10=0", base[base.absorb_b10 == 0]),
                       ("tsi30<-0.5", base[base.tsi30 < -.5]), ("ret300>1000", base[base.ret300 > 1000])):
            print(f"ru{ru} dd>{dd} {lab:12s} rows={len(s):7d} S900 {st(s,'S900')} | Sclose {st(s,'Sclose')}")
