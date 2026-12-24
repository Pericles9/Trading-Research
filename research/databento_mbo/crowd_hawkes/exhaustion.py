"""ADDED AFTER THE READ. Is 'crowd share -> lower in 5 minutes' more than price reversal, activity or time of day?   python -m ...exhaustion EVENTS OUT half"""
import glob, json, sys
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from .predict import ci

ev, out, half = sys.argv[1:4]
D = pd.read_parquet(f"{ev}/rows_{half}.parquet"); files = sorted(glob.glob(f"{ev}/{half}_*.npz")); thr = pd.read_parquet(f"{ev}/rows_fit.parquet", columns=["crowd"]).crowd.quantile([.1, .9]).to_numpy()
back = np.full((len(D), 2), np.nan)
for d, i in D.groupby("day").indices.items():
    z = np.load(files[d]); m = pd.Series((z["bid"].astype(float) + z["ask"]) / 2).ffill().to_numpy(); s = D.sec.to_numpy()[i]
    back[i, 0] = m[s] / m[s - 60] - 1; back[i, 1] = m[s] / m[np.maximum(s - 300, 0)] - 1
D["r60"], D["r300"] = back.T
SETS = {"nothing": [], "past return": ["r60", "r300"], "activity": ["act"], "time of day": ["sec"], "all of these + net buying": ["r60", "r300", "act", "sec", "net10", "net60"]}
def partial(x, y, Z):
    R = lambda v: rankdata(v) - (len(v) + 1) / 2
    x, y = R(x), R(y)
    if Z.shape[1]:
        A = np.column_stack([R(c) for c in Z.T] + [np.square(R(c)) for c in Z.T]); A = np.c_[A / np.maximum(np.abs(A).max(0), 1e-9), np.ones(len(x))]
        x = x - A @ np.linalg.lstsq(A, x, rcond=None)[0]; y = y - A @ np.linalg.lstsq(A, y, rcond=None)[0]
    return np.corrcoef(x, y)[0, 1]
res = {"rank corr with next 5 min, given": {}}
G = [g for _, g in D.dropna(subset=["mid_300", "r60", "r300", "crowd"]).groupby("day") if len(g) >= 100]
for k, c in SETS.items():
    res["rank corr with next 5 min, given"][k] = ci([partial(g.crowd.to_numpy(), g.mid_300.to_numpy(), g[c].to_numpy()) for g in G])
for lag in (900, 1800):
    v = []
    for g in G:
        s = pd.Series(g.crowd.to_numpy(), index=g.sec.to_numpy() + lag); x = s.reindex(g.sec).to_numpy(); ok = np.isfinite(x)
        if ok.sum() >= 100:
            v.append(np.corrcoef(rankdata(x[ok]), rankdata(g.mid_300.to_numpy()[ok]))[0, 1])
    res[f"signal {lag // 60} min old"] = ci(v)
res["past 5-min return alone"] = ci([np.corrcoef(rankdata(g.r300), rankdata(g.mid_300))[0, 1] for g in G])
top = D[D.crowd >= thr[1]]; cl = top.sec + 34200
for n, m in {"all": cl > 0, "0930-1000": cl < 36000, "act60-300": top.act.between(60, 300), "price1-5": top.price.between(1, 5)}.items():
    t = top[m]; v = t.groupby("day").short_300.mean(); res[f"short at crowd peak, {n}"] = {"after spread": ci(v), "median day": float(v.median()), "share of days up": float((v > 0).mean()), "before spread": ci(-t.groupby("day").mid_300.mean()), "any other time, before spread": ci(-D[(D.crowd < thr[1])].groupby("day").mid_300.mean())}
json.dump(res, open(f"{out}/exhaustion_{half}.json", "w"), indent=1); print(half, json.dumps(res, default=lambda x: x, indent=None))
