"""PLAN.md strategies. `score.py DIR dev` uses 2020-22 only and writes frozen.json; `score.py DIR read` applies it to 2023-24."""
import sys, json, time, pickle, os
import numpy as np, pandas as pd, numba as nb
from sklearn.ensemble import HistGradientBoostingClassifier
np.seterr(all="ignore"); D, MODE = sys.argv[1], sys.argv[2]; FZ = "results/squeeze_stars/frozen.json"; t0 = time.time()
ev = pd.read_parquet(D + "/ev2.parquet"); X = pd.read_parquet(D + "/stars.parquet"); yr = ev.d.dt.year.values; keep = (yr <= 2022) if MODE == "dev" else (yr >= 2023) & (yr <= 2024)
if MODE == "read" and not os.path.exists(FZ): sys.exit("nothing frozen")
X = X[keep[X.i.values]].reset_index(drop=True); I, M = X.i.values.astype(np.int64), X.m.values.astype(np.int64); Z = np.load(D + "/bars.npz"); HI, LO, FP, LP = (Z[k] for k in ("HI", "LO", "FP", "LP")); SPf = pd.DataFrame(Z["SP"]).ffill(axis=1).values; tk = ev.ticker.values
@nb.njit
def sim(HI, LO, FP, LP, SPf, I, M, trail):   # same rules as research/squeeze_long/screen.py
    n = len(I); net = np.full(n, np.nan); mfe = net.copy(); ent = net.copy()
    for k in range(n):
        i = I[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        if e >= 715: continue
        ep = FP[i, e]; pk = ep; xp = np.nan; x = e; lp = ep
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            x = m
            if trail > 0 and LO[i, m] <= pk * (1 - trail): xp = min(pk * (1 - trail), FP[i, m]); break
            pk = max(pk, HI[i, m]); lp = LP[i, m]
        if not np.isfinite(xp): xp = lp
        s1, s2 = SPf[i, e], SPf[i, x]; s1 = 200. if not np.isfinite(s1) else min(s1, 3000.); s2 = 200. if not np.isfinite(s2) else min(s2, 3000.)
        net[k] = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - .013) / ep * 1e4; mfe[k] = pk / ep - 1; ent[k] = ep
    return net, mfe, ent
def tr(k):   # trades at rows k
    i, m = I[k], M[k]; t = pd.DataFrame(dict(row=k, i=i, m=m, ticker=tk[i], d=ev.d.values[i], added=~ev.in_scope.values[i]))
    t["net"] = sim(HI, LO, FP, LP, SPf, i, m, .25)[0]; t["t40"] = sim(HI, LO, FP, LP, SPf, i, m, .4)[0]; t["close"], t["mfe"], t["ep"] = sim(HI, LO, FP, LP, SPf, i, m, 0.); t["huge"] = t.mfe >= 1; return t.dropna(subset=["net"])
def ci(x, t, lv=95, reps=2000):
    g = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(t))).groupby("t").sum().values
    if len(g) < 5: return np.nan, np.nan
    q = g[np.random.default_rng(1).integers(0, len(g), (reps, len(g)))].sum(1); return tuple(np.percentile(q[:, 0] / q[:, 1], [(100 - lv) / 2, 50 + lv / 2]))
def line(nm, t):
    s = t.net.sort_values(); lo, hi = ci(t.net, t.ticker, 97.5); return dict(cell=nm, n=len(t), tickers=t.ticker.nunique(), huge=int(t.huge.sum()), huge_pct=100 * t.huge.mean(), mean=s.mean(), lo=lo, hi=hi, median=s.median(), win=(s > 0).mean() * 100, wo_top5=s.iloc[:-5].mean(), no_added=t.net[~t.added].mean(), t40=t.t40.mean(), close=t.close.mean())
U = lambda c, v: np.where(X[c].isna(), np.nan, v)   # unknown stays unknown
G = dict(fuel=[U("so", X.so < 2e7), U("sir", X.sir >= .05), U("ftd", X.ftd >= 4e-4), U("pain", X.pain >= .8), U("ssr", X.ssr > 0)], catalyst=[U("fil", X.fil >= 1), U("dil", X.dil == 0)],
    crowd=[U("turn", X.turn >= 1), U("rvol", X.rvol >= 20), U("usd10", X.usd10 >= 5e6), U("accel", X.accel >= 1)], price=[U("gain", X.gain >= 1), U("dist", X.dist >= -.05), U("vwap", X.vwap >= .05), U("gopen", X.gopen > 0), U("rest", X.rest <= 5)],
    halts=[U("nup", X.nup >= 1), U("reup", X.reup > 0)], book=[U("spread", X.spread < 50), U("tight", X.tight < 1)], market=[U("n50", X.n50 >= 3), U("hot5", X.hot5 >= 3)], setup=[U("price", X.price.between(1, 10)), U("serial", X.serial > 0), (M < 480).astype(float)])
lit = {k: (np.nanmean(np.vstack(v).astype(np.float32), 0) >= .5) for k, v in G.items()}; L = np.vstack(list(lit.values())).astype(np.int8); cnt = L.sum(0)
first = lambda mask: (lambda k: k[np.unique(I[k], return_index=True)[1]])(np.flatnonzero(mask))
FE = list(X.columns[2:]) + ["m"]; XX = X[FE].values.astype(np.float32); fm = lambda v: f"{v:.2f}" if abs(v) < 10 else f"{v:.0f}"; pd.set_option("display.width", 240)
print(MODE, "rows", len(X), "events", len(np.unique(I)), "| groups lit, share of minutes:", {k: round(float(v.mean()), 2) for k, v in lit.items()})
rng = np.random.default_rng(0); off = np.r_[0, np.flatnonzero(np.diff(I)) + 1, len(I)]; rnd = np.concatenate([rng.integers(off[:-1], off[1:]) for _ in range(5)]); RT = tr(rnd); O = [line("random minute, 5 per event", RT)]
CV = RT.assign(c=cnt[RT.row]); q = CV.groupby("c").agg(n=("net", "size"), huge_pct=("huge", lambda v: 100 * v.mean()), mean=("net", "mean"), median=("net", "median")); print("\nby number of groups lit, random minutes"); print(q.to_string(float_format=fm))
sh = np.array([[CV.huge.values[(np.vstack([r_[rng.permutation(len(CV))] for r_ in L[:, CV.row]]).sum(0)) >= g].mean() * 100 for g in (4, 5, 6)] for _ in range(100)]); print("doubling % at 4+/5+/6+ lit:", [round(100 * CV.huge[CV.c >= g].mean(), 2) for g in (4, 5, 6)], "| groups shuffled, 95% range:", np.percentile(sh, [2.5, 97.5], axis=0).round(2).tolist())
def fit(mask):
    r = np.flatnonzero(mask & (M % 5 == 0)); t = tr(r); w = 1 / t.groupby("i").i.transform("size").values
    return HistGradientBoostingClassifier(max_iter=150, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=300, l2_regularization=5, random_state=0).fit(XX[t.row], t.huge, sample_weight=w / w.mean())
if MODE == "dev":
    for g in (4, 5, 6, 7): 
        k = first(cnt >= g)
        if len(k) > 5: O.append(line(f"hand G={g}", tr(k)))
    s = np.full(len(X), np.nan, np.float32); y = yr[I]
    for Y in (2020, 2021, 2022): te = y == Y; s[te] = fit(~te & ~np.isin(tk[I], np.unique(tk[I[te]]))).predict_proba(XX[te])[:, 1]
    mx = pd.Series(s).groupby(I).max(); cuts = {p: float(mx.quantile(1 - p / 100)) for p in (1, 2, 5, 10)}
    from sklearn.metrics import roc_auc_score; print("out-of-fold AUC for doubling, random minutes", round(roc_auc_score(RT.huge, s[RT.row]), 3), "hand count", round(roc_auc_score(RT.huge, cnt[RT.row]), 3))
    for p, c in cuts.items(): O.append(line(f"learned top {p}%", tr(first(s >= c))))
    o = pd.DataFrame(O); h = o[o.cell.str.startswith("hand") & (o.n >= 100)]; l = o[o.cell.str.startswith("learned")]; g = int(h.loc[h["mean"].idxmax(), "cell"][-1]); p = int(l.loc[l["mean"].idxmax(), "cell"].split()[-1][:-1])
    held = set(tk[(yr >= 2023) & (yr <= 2024)]); mdl = fit(~np.isin(tk[I], list(held))); pickle.dump(mdl, open(D + "/model.pkl", "wb")); json.dump(dict(G=g, top=p, cut=cuts[p], cuts=cuts), open(FZ, "w"), indent=1); print("frozen: G =", g, "| learned top", p, "% cut", round(cuts[p], 4))
else:
    z = json.load(open(FZ)); mdl = pickle.load(open(D + "/model.pkl", "rb")); s = mdl.predict_proba(XX)[:, 1]; from sklearn.metrics import roc_auc_score; print("AUC for doubling, random minutes: learned", round(roc_auc_score(RT.huge, s[RT.row]), 3), "hand", round(roc_auc_score(RT.huge, cnt[RT.row]), 3))
    A = tr(first(cnt >= z["G"])); B = tr(first(s >= z["cut"])); O += [line(f"FROZEN hand G={z['G']}", A), line(f"FROZEN learned top {z['top']}%", B)]
    for Y in (2023, 2024): O += [line(f"  hand {Y}", A[A.d.dt.year == Y]), line(f"  learned {Y}", B[B.d.dt.year == Y])]
    for g in (4, 5, 6, 7):
        k = first(cnt >= g)
        if len(k) > 5: O.append(line(f"(all) hand G={g}", tr(k)))
    for p, c in z["cuts"].items():
        k = first(s >= c)
        if len(k) > 5: O.append(line(f"(all) learned top {p}%", tr(k)))
    tr(first(s >= z["cuts"]["10"])).to_csv("results/squeeze_stars/trades_top10.csv", index=False)
    A.to_csv("results/squeeze_stars/trades_hand.csv", index=False); B.to_csv("results/squeeze_stars/trades_learned.csv", index=False)
    print("top learned trades"); print(B.nlargest(8, "net")[["ticker", "d", "m", "ep", "net", "mfe", "added"]].to_string())
gg = json.load(open(FZ))["G"]
for j, k in enumerate(lit): O.append(line(f"without {k}, {gg - 1}+ of 7", tr(first(np.delete(L, j, 0).sum(0) >= gg - 1))))
o = pd.DataFrame(O); o.to_csv(f"results/squeeze_stars/{MODE}.csv", index=False); print(o.to_string(float_format=fm)); print(round(time.time() - t0), "s")
