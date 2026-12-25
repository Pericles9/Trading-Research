"""Fair random-entry controls for the Terminal's 2023-24 trades (minute bars, same exits and costs).  fair_control.py DIR
A: watchlist stocks already joined, up 50%+, spread under 50 bp, at the same time of day (+-15 min) as each real trade: does waiting for the breakout matter?
B: the SAME stock and day, a random minute 1 to 60 minutes AFTER the signal: is it the moment, or just the stock from then on?
C: the same stock and day, a random minute after it joined the list but BEFORE the signal. Not tradable (it knows a breakout is coming); shown because it is what flatters the built-in control."""
import sys, json, pickle, numpy as np, pandas as pd
D = sys.argv[1]; src = open("research/squeeze_stars/watchlist.py", encoding="utf8").read(); ns = {}; sys.argv = ["watchlist.py", D, "read"]; exec(compile(src[:src.index("bk = (X.rest.values == 0)")], "head", "exec"), ns)
X, I, M, ev, arm, A, tr = (ns[k] for k in ("X", "I", "M", "ev", "arm", "A", "tr")); z = json.load(open("results/squeeze_stars/frozen_watchlist.json")); on = arm >= z["cuts"][str(z["top"])]
p = pd.read_parquet(D + "/pauses.parquet"); hal = np.zeros((len(ev), 960), bool)
for i, a, b in zip(p.i, p.a, p.z): hal[i, a:b] = True      # minutes that end inside a pause are not tradable
free = ~hal[I, M]; T = pd.read_csv("results/squeeze_stars/terminal_trades.csv", keep_default_na=False); key = {(t, d): i for i, (t, d) in enumerate(zip(ev.ticker, ev.d.dt.strftime("%Y-%m-%d")))}; ti = np.array([key[(t, d)] for t, d in zip(T.ticker, T.date)]); tm = T.m.values
pool = {"A": np.flatnonzero(on & free & (X.gain.values >= .5) & (A[4][I, M] < 50)), "S": np.flatnonzero(free)}; allk = np.unique(np.concatenate([pool["A"], pool["S"][np.isin(I[pool["S"]], ti)]])); R = tr(allk); net = pd.Series(R.net.values, index=R.row.values); rng = np.random.default_rng(0)
pa = pool["A"][np.isin(pool["A"], net.index)]; ps = pool["S"][np.isin(pool["S"], net.index) & np.isin(I[pool["S"]], ti)]
C = {"A same time of day, any watchlist stock": [pa[np.abs(M[pa] - m) <= 15] for m in tm], "B same stock, 1-60 min after": [ps[(I[ps] == i) & (M[ps] > m) & (M[ps] <= m + 60)] for i, m in zip(ti, tm)], "C same stock, before (hindsight)": [ps[(I[ps] == i) & (M[ps] < m) & on[ps]] for i, m in zip(ti, tm)]}
print("real trades on the Terminal: n", len(T), "mean", round(T.net_bp.mean()))
for nm, c in C.items():
    k = [j for j in range(len(c)) if len(c[j])]; v = [net.loc[c[j]].values for j in k]
    if nm[0] == "A":   # draw a stock-day first, then a minute, so long tapes do not dominate
        e = [pd.Series(net.loc[c[j]].values).groupby(I[c[j]]).apply(np.array).values for j in k]; q = np.array([np.mean([rng.choice(x[rng.integers(len(x))]) for x in e]) for _ in range(2000)])
    else: q = np.array([np.mean([rng.choice(x) for x in v]) for _ in range(2000)])
    r = T.net_bp.values[k].mean(); print(f"{nm}: trades matched {len(k)} real {r:.0f} control mean {q.mean():.0f} 95% {np.percentile(q, [2.5, 97.5]).round()} share of controls at or above the real {np.mean(q >= r):.3f}")
