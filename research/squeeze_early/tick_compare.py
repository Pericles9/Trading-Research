"""Three Terminal runs of 2023-24 (real quotes) side by side: today's rule, rest 15 / up 50, rest 15 / up 30."""
import sys, numpy as np, pandas as pd; sys.path.insert(0, "research/squeeze_early"); from lib import risk
U = "Terminal/replay_terminal/user/backtests/"; R = {}
for nm, h in (("today", "463488c8627e"), ("rest15 up50", "0d9905ed0cd5"), ("rest15 up30", "ddd23e693043")):
    t = pd.read_parquet(U + h + "/trades.parquet"); t = t[t.status == "closed"] if "status" in t else t; t = t.assign(d=pd.to_datetime(t.date), net=t.net_bp, m=t.t_dec / 6e4, gain=0.).dropna(subset=["net"]); R[nm] = t.sort_values(["d", "m"])
print(pd.DataFrame({k: risk(t, 2) for k, t in R.items()}).T.drop(columns="gain_in").round(2).to_string()); b = R["today"].drop_duplicates(["ticker", "date"])
for k in ("rest15 up50", "rest15 up30"):
    t = R[k]; q = t.drop_duplicates(["ticker", "date"]).merge(b, on=["ticker", "date"], suffixes=("", "0"), how="left"); s = q[q.net0.notna()]; o = q[q.net0.isna()]; f = s[s.m < s.m0 - .5]
    print(k, "| shared days", len(s), "of", len(b), "| entered sooner on", len(f), "by median min", np.median(f.m0 - f.m) if len(f) else None, "price saved %", round(100 * np.median(1 - f.entry_px / f.entry_px0), 1) if len(f) else None, "| result there", round(f.net.mean()), "against", round(f.net0.mean()), "| new days", len(o), "results bp", sorted(o.net.round().astype(int).tolist(), reverse=True))
    g = pd.concat([t.groupby("ticker").net.apply(list).rename("a"), R["today"].groupby("ticker").net.apply(list).rename("b")], axis=1); A, B = ([x if isinstance(x, list) else [] for x in g[c]] for c in "ab"); rng = np.random.default_rng(0); z, mm = [], []
    for _ in range(3000): i = rng.integers(0, len(g), len(g)); x, y = np.concatenate([A[j] for j in i]), np.concatenate([B[j] for j in i]); z.append(x.mean() / x.std() - y.mean() / y.std()); mm.append(x.mean())
    print("   mean by-ticker interval", np.percentile(mm, [2.5, 97.5]).round(), "| mean/sd minus today's, interval", np.percentile(z, [2.5, 97.5]).round(3))
