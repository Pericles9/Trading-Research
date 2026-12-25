"""Attempts to break the watchlist result: nearby settings, random watchlists, extra cost, both periods."""
import sys, json, pickle
import numpy as np, pandas as pd
D = sys.argv[1]; MODE = sys.argv[2]; src = open("research/squeeze_stars/watchlist.py", encoding="utf8").read(); ns = {}; sys.argv = ["watchlist.py", D, MODE]
exec(compile(src[:src.index("bk = (X.rest.values == 0)")], "head", "exec"), ns); g = lambda k: ns[k]; X, I, M, tk, arm, seq, ci, cuts, A, tr, yr = map(g, ("X", "I", "M", "tk", "arm", "seq", "ci", "cuts", "A", "tr", "yr")); z = json.load(open("results/squeeze_stars/frozen_watchlist.json")); c = z["cuts"][str(z["top"])]
sp = A[4][I, M]; C = X.price.values; HI, LP = A[0], A[3]; N = len(HI); last = np.zeros(N, int); hh = np.full(N, -1.); rs = np.zeros((N, 960), np.int16); nh = np.zeros((N, 960), bool); cl = pd.DataFrame(LP).ffill(axis=1).values
for m in range(960): n_ = np.isfinite(LP[:, m]) & (HI[:, m] > hh); rs[:, m] = m - last; nh[:, m] = n_ & (cl[:, m] > hh); hh = np.where(n_, HI[:, m], hh); last = np.where(n_, m, last)
r_, n_ = rs[I, M], nh[I, M]; on = arm >= c; O = []
def add(nm, k):
    t = seq(np.flatnonzero(k))
    if t is not None and len(t) > 9: lo, hi = ci(t.net, t.ticker); O.append(dict(set=nm, n=len(t), mean=round(t.net.mean()), lo=round(lo), hi=round(hi), wo_top5=round(t.net.sort_values().iloc[:-5].mean())))
for r in (5, 10, 15, 20, 30, 40, 60): add(f"rest {r} min", n_ & (r_ >= r) & (X.gain.values >= .5) & (sp < 50) & on)
for q in (25, 35, 50, 65, 80, 120): add(f"spread < {q} bp", n_ & (r_ >= 20) & (X.gain.values >= .5) & (sp < q) & on)
for v in (.3, .5, .75, 1.): add(f"up {v:.0%}+", n_ & (r_ >= 20) & (X.gain.values >= v) & (sp < 50) & on)
print(MODE); print(pd.DataFrame(O).to_string()); pd.DataFrame(O).to_csv(f"results/squeeze_stars/watchlist_neighbours_{MODE}.csv", index=False)
b = seq(np.flatnonzero(n_ & (r_ >= 20) & (X.gain.values >= .5) & (sp < 50))); w = arm[b.row] >= c; rng = np.random.default_rng(0); x = b.net.values; f = np.array([x[rng.permutation(len(x))[:w.sum()]].mean() for _ in range(10000)]); print("random watchlists of the same size: share below the real one", (f < x[w].mean()).mean(), "| shifts bp of extra cost to break even:", round(x[w].mean()))
b[w].assign(per=MODE).to_csv(D + f"/wl_{MODE}.csv", index=False)
