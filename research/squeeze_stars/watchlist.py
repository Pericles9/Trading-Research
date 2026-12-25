"""PLAN_watchlist.md. `watchlist.py DIR dev` = 2020-22 and freeze; `watchlist.py DIR read` = 2023-24."""
import sys, json, os, pickle
import numpy as np, pandas as pd, numba as nb
D, MODE = sys.argv[1], sys.argv[2]; FZ = "results/squeeze_stars/frozen_watchlist.json"
if MODE == "read" and not os.path.exists(FZ): sys.exit("nothing frozen")
src = open("research/squeeze_stars/score.py", encoding="utf8").read(); ns = {}; sys.argv = ["score.py", D, MODE]
exec(compile(src[:src.index("U = lambda c, v")], "head", "exec"), ns); X, I, M, ev, tk, yr = (ns[k] for k in ("X", "I", "M", "ev", "tk", "yr")); A = [ns[k] for k in ("HI", "LO", "FP", "LP", "SPf")]; ci = ns["ci"]
FE = list(X.columns[2:]) + ["m"]; XX = X[FE].values.astype(np.float32); tr = ns["tr"]
if MODE == "dev":   # the same out-of-fold scores as score.py
    f0 = src.index("def fit(mask):"); ns.update(XX=XX); exec(compile(src[f0:src.index('if MODE == "dev":')], "fit", "exec"), ns); s = np.full(len(X), np.nan, np.float32); y = yr[I]
    for Y in (2020, 2021, 2022): te = y == Y; s[te] = ns["fit"](~te & ~np.isin(tk[I], np.unique(tk[I[te]]))).predict_proba(XX[te])[:, 1]
    mx = pd.Series(s).groupby(I).max(); cuts = {p: float(mx.quantile(1 - p / 100)) for p in (2, 5, 10, 20, 40)}; print("top 2% cut", round(cuts[2], 6), "score.py had", round(json.load(open("results/squeeze_stars/frozen.json"))["cuts"]["2"], 6))
else: z = json.load(open(FZ)); cuts = {int(k): v for k, v in z["cuts"].items()}; s = pickle.load(open(D + "/model.pkl", "rb")).predict_proba(XX)[:, 1]
arm = pd.Series(s).groupby(I).cummax().values   # best score so far today, this minute included
@nb.njit
def exitm(HI, LO, FP, LP, I, M, trail):
    out = np.full(len(I), 715)
    for k in range(len(I)):
        i = I[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        pk = FP[i, e] if e < 715 else 0.
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            if LO[i, m] <= pk * (1 - trail): out[k] = m; break
            pk = max(pk, HI[i, m])
    return out
def seq(k):
    x = exitm(*A[:4], I[k], M[k], .25); keep, busy = [], {}
    for a, b, c, q in zip(k, I[k], M[k], x):
        if c > busy.get(b, -1): keep.append(a); busy[b] = q
    return tr(np.array(keep, int)) if keep else None
R = []
def line(nm, t):
    if t is None or len(t) < 10: R.append(dict(cell=nm, n=0 if t is None else len(t))); return
    q = t.net.sort_values(); lo, hi = ci(t.net, t.ticker); R.append(dict(cell=nm, n=len(t), events=t.i.nunique(), tickers=t.ticker.nunique(), huge_pct=100 * t.huge.mean(), mean=q.mean(), lo=lo, hi=hi, median=q.median(), win=100 * (q > 0).mean(), wo_top5=q.iloc[:-5].mean(), no_added=t.net[~t.added].mean(), close=t.close.mean()))
bk = (X.rest.values == 0) & (X.gain.values >= .5); tight = A[4][I, M] < 50; base = seq(np.flatnonzero(bk & tight)); line("all rested breakouts, tight", base)
for p, c in cuts.items(): line(f"watchlist top {p}%, tight", seq(np.flatnonzero(bk & tight & (arm >= c))))
if MODE == "dev":
    o = pd.DataFrame(R); w = o[o.cell.str.startswith("watch") & (o.n >= 40)]; p = int(w.loc[w["mean"].idxmax(), "cell"].split()[2].strip("%,")); th = np.quantile(s[base.row], [1/3, 2/3]).tolist(); json.dump(dict(top=p, cuts=cuts, thirds=th), open(FZ, "w"), indent=1); print("frozen: top", p, "%")
else: p, th = z["top"], z["thirds"]
c = cuts[p]; on = arm[base.row] >= c; W = seq(np.flatnonzero(bk & tight & (arm >= c)))
line(f"off the watchlist (top {p}%)", base[~on]); line(f"watchlist top {p}%, any spread", seq(np.flatnonzero(bk & (arm >= c))))
if MODE == "read": W.to_csv("results/squeeze_stars/watchlist_trades.csv", index=False); [line(f"  watchlist top {p}%, {Y}", W[W.d.dt.year == Y]) for Y in (2023, 2024)]
j = np.flatnonzero((arm >= c) & (X.gain.values >= .5) & tight); rng = np.random.default_rng(0); q = pd.Series(j).groupby(I[j]); line("watchlist, random tight minute after joining", tr(np.sort(np.concatenate([rng.choice(v.values, 5) for _, v in q]))))
b3 = np.digitize(s[base.row], th)
for g, nm in enumerate(("low", "middle", "high")): line(f"score at breakout: {nm} third", base[b3 == g])
g = pd.concat([pd.DataFrame(dict(t=base.ticker[on], a=base.net[on], n=1., b=0., m=0.)), pd.DataFrame(dict(t=base.ticker[~on], a=0., n=0., b=base.net[~on], m=1.))]).groupby("t").sum().values; bs = g[np.random.default_rng(1).integers(0, len(g), (2000, len(g)))].sum(1)
print("on minus off the watchlist:", round(base.net[on].mean() - base.net[~on].mean()), np.nanpercentile(bs[:, 0] / bs[:, 1] - bs[:, 2] / bs[:, 3], [2.5, 97.5]).round(), "| rank correlation of score and result", round(pd.Series(s[base.row]).corr(pd.Series(base.net.values), method="spearman"), 3))
o = pd.DataFrame(R); o.to_csv(f"results/squeeze_stars/watchlist_{MODE}.csv", index=False); pd.set_option("display.width", 230); print(o.to_string(float_format=lambda v: f"{v:.1f}" if abs(v) < 100 else f"{v:.0f}"))
if MODE == "read": print(W.nlargest(6, "net")[["ticker", "d", "m", "ep", "net", "added"]].to_string())
