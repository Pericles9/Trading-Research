"""PLAN_sizing.md.  sizing.py [R3.json]"""
import sys, json, numpy as np, pandas as pd
pd.set_option("display.width", 220); P = {m: pd.read_csv(f"results/squeeze_stars/winners_returns_{m}.csv", keep_default_na=False) for m in ("dev", "read")}; EX = [c for c in P["dev"] if c not in ("ticker", "d", "m")]; TODAY = EX[0]; YR = dict(dev=3., read=2.); FG = np.linspace(0, 1, 101)
G = lambda r: np.log1p(np.outer(FG, np.asarray(r))).mean(1)       # growth per trade at each bet fraction
def score(r, yr):
    r = np.asarray(r, float); n = len(r) / yr; g = G(r); k = int(g.argmax()); return dict(mean=100 * r.mean(), sd=100 * r.std(ddof=1), sharpe=r.mean() / r.std(ddof=1) * n ** .5, f=FG[k], growth=100 * np.expm1(g[k] * n), growth_half=100 * np.expm1(np.interp(FG[k] / 2, FG, g) * n), per_yr=n)
def draws(t, reps=2000):
    c = pd.factorize(t.ticker)[0]; w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; rng = np.random.default_rng(1); return [np.concatenate([w[j] for j in rng.integers(0, len(w), len(w))]) for _ in range(reps)]
S = {m: pd.DataFrame([dict(exit=e, **score(P[m][e], YR[m])) for e in EX]).set_index("exit") for m in P}; DR = {m: draws(P[m]) for m in P}
T = S["dev"].add_suffix("_20").join(S["read"].add_suffix("_23")); T = T[[c + s for s in ("_20", "_23") for c in ("mean", "sd", "sharpe", "f", "growth", "growth_half")]]; print(T.round(2).to_string()); T.to_csv("results/squeeze_stars/sizing.csv")
for c in ("sharpe", "growth"): print(f"rank agreement between periods, {c}: {S['dev'][c].corr(S['read'][c], method='spearman'):.2f}")
pick = {c: S["dev"][c].drop(TODAY).idxmax() for c in ("sharpe", "growth")}; print("2020-22 best other exit:", pick, "| today's rank in 2020-22", {c: int(S["dev"][c].rank(ascending=False)[TODAY]) for c in pick})
def diff(m, e):
    a, b = P[m][e].values, P[m][TODAY].values; o = []
    for k in DR[m]: x, y = a[k], b[k]; o.append((x.mean() / x.std() - y.mean() / y.std(), G(x).max() - G(y).max()))
    n = len(a) / YR[m]; o = np.array(o); return np.percentile(o[:, 0] * n ** .5, [2.5, 97.5]).round(2).tolist(), round((o[:, 0] > 0).mean(), 2), np.percentile(100 * o[:, 1] * n, [2.5, 97.5]).round().tolist(), round((o[:, 1] > 0).mean(), 2)
KEY = list(dict.fromkeys([*pick.values(), "close under broken high", "stop 8%", "stop 12%", "half off at +20%"]))
for e in KEY:
    for m in P: d = diff(m, e); print(f"{e} vs today, {m}: volatility view diff {S[m].sharpe[e] - S[m].sharpe[TODAY]:+.2f} {d[0]} better in {d[1]:.0%} | log growth a year diff {100 * (np.log1p(S[m].growth[e] / 100) - np.log1p(S[m].growth[TODAY] / 100)):+.0f} {d[2]} better in {d[3]:.0%}; rank {int(S[m].sharpe.rank(ascending=False)[e])} / {int(S[m].growth.rank(ascending=False)[e])} of {len(EX)}")
print("\nreality checks")
for e in dict.fromkeys([TODAY, *KEY]):
    d, r = P["dev"][e].values, P["read"][e].values; n = len(r) / 2; f = S["dev"].f[e]; gr = lambda x, f_, n_: 100 * np.expm1(np.log1p(f_ * x).mean() * n_)
    al = np.r_[d, r]; tk = pd.concat([P["dev"], P["read"]]); K = draws(tk, 1000); fs = np.array([FG[G(al[k]).argmax()] for k in K]); lose = np.mean([al[k].mean() <= 0 for k in K]); F = FG[G(al).argmax()]; ga = G(al); reg = np.interp(fs, FG, ga); ny = len(al) / 5; neg = np.r_[al, -.6]
    out = f"{e}: both periods f* {F:.2f} (resampled 90% {np.percentile(fs, 5):.2f} to {np.percentile(fs, 95):.2f}); 2020-22 f {f:.2f} on 2023-24 {gr(r, f, n):.0f}%/yr, half {gr(r, f / 2, n):.0f}% | with a -60% trade f* {FG[G(neg).argmax()]:.2f} | edge <= 0 in {lose:.1%}"
    rng = np.random.default_rng(2); Y = al[rng.integers(0, len(al), (20000, int(round(ny))))]
    def dd(f_): w = np.cumprod(1 + f_ * Y, 1); w1 = np.c_[np.ones(len(w)), w]; return (1 - w1 / np.maximum.accumulate(w1, 1)).max(1), w[:, -1]
    lo = [x for x in FG if np.percentile(dd(x)[0], 95) <= .2]; fe = lo[-1]; a, w = dd(fe); out += f" | same risk (1 year in 20 falls over 20%): f {fe:.2f}, median year {100 * (np.median(w) - 1):.1f}%, average {100 * (w.mean() - 1):.1f}%, losing years {np.mean(w < 1):.0%}"; a, w = dd(F); print(out + f" | at f*: typical year's worst fall {100 * np.median(a):.0f}%, 1 in 20 {100 * np.percentile(a, 95):.0f}%")
for m in P: c = P[m].groupby("d").size(); print(m, "days with more than one trade", int((c > 1).sum()), "of", len(c), "most", c.max())
if len(sys.argv) > 1:
    print("\nfixed stops on ticks, 2023-24, one bet per trade")
    for r, n in zip(json.load(open(sys.argv[1])), (0, 5, 8, 12)): t = pd.read_parquet(f"Terminal/replay_terminal/user/backtests/{r['run_hash']}/trades.parquet"); print(f"stop {n}%:", {k: round(float(v), 2) for k, v in score(t.net_bp[t.status == 'closed'] / 1e4, 2.).items()})
z = pd.read_csv("results/squeeze_stars/terminal_size.csv"); z["profit"] = z.dollars * z.net_all / 1e4; print("\naverage dollars made per trade by position size (50 trades, without HOLO, today's exit)"); print(z[["dollars", "net_all", "profit"]].round(0).to_string(index=False))
