"""Added after both periods were read: today's exit against selling at the next open, sized to risk, with and without the largest winner."""
import numpy as np, pandas as pd
R = "results/squeeze_stars/"; a, b = (pd.read_csv(f"{R}hours_returns_{m}.csv", keep_default_na=False) for m in ("dev", "read")); t = pd.read_csv(R + "hours_ticks.csv", keep_default_na=False); N0, N1 = "today: 25% trail, out 15:55", "25% trail, out next open"; F1 = np.linspace(0, 1, 101); O = []
def dd(Y, f): w = np.c_[np.ones(len(Y)), np.cumprod(np.maximum(1 + f * Y, 1e-9), 1)]; return (1 - w / np.maximum.accumulate(w, 1)).max(1), w[:, -1]
def same(r, yrs):
    Y = r[np.random.default_rng(2).integers(0, len(r), (10000, int(round(len(r) / yrs))))]; lo, hi = 0., 1.
    for _ in range(9): f = (lo + hi) / 2; lo, hi = (f, hi) if np.percentile(dd(Y, f)[0], 95) <= .2 else (lo, f)
    return lo, 100 * (np.median(dd(Y, lo)[1]) - 1), 100 * (dd(Y, lo)[1] < 1).mean()
P = {"2020-22, minute bars": (a[N0], a[N1], 3, None), "2023-24, minute bars": (b[N0], b[N1], 2, None), "2023-24, ticks": (t["today"] / 1e4, t["09:30:05 next day"] / 1e4, 2, None), "2023-24, ticks, without HOLO": (t["today"][t.ticker != "HOLO"] / 1e4, t["09:30:05 next day"][t.ticker != "HOLO"] / 1e4, 2, None)}; F = {}
for nm, (x, y, yrs, _) in P.items():
    for e, r in (("today", x), ("next open", y)):
        r = r.values.astype(float); f, med, lose = same(r, yrs); F.setdefault(e, f); g = np.array([np.log1p(np.maximum(k * r, -.999)).mean() for k in F1]); d10, w10 = dd(r[None], .1); d2, w2 = dd(r[None], F[e])
        O.append(dict(sample=nm, exit=e, n=len(r), mean=100 * r.mean(), sharpe_year=r.mean() / r.std(ddof=1) * (len(r) / yrs) ** .5, f_same_dd=f, median_year=med, losing_years=lose, kelly=F1[g.argmax()], end_at_10=100 * w10[0], fall_at_10=100 * d10[0], f_2020_22=F[e], end_at_that=100 * w2[0], fall_at_that=100 * d2[0]))
O = pd.DataFrame(O); O.to_csv(R + "hours_sizing.csv", index=False); pd.set_option("display.width", 220); print(O.round(2).to_string())
s = O[O["sample"] == "2020-22, minute bars"].assign(name=lambda d: d.exit); s[["name", "f_same_dd"]].to_csv(R + "hours_bets.csv", index=False)
u = t[t.ticker != "HOLO"]; d = (u["09:30:05 next day"] - u.today).values; c = pd.factorize(u.ticker)[0]; g = np.random.default_rng(1); w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; J = [np.concatenate([w[j] for j in g.integers(0, len(w), len(w))]) for _ in range(4000)]; x, y = u["09:30:05 next day"].values, u.today.values; sr = lambda v: v.mean() / v.std(ddof=1)
print("ticks without HOLO: mean change", round(d.mean()), np.percentile([d[k].mean() for k in J], [2.5, 97.5]).round(), "per volatility", round(sr(x) - sr(y), 3), np.percentile([sr(x[k]) - sr(y[k]) for k in J], [2.5, 97.5]).round(3))
