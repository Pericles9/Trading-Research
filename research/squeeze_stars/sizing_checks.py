"""Added after seeing that the best bet hits the cap: same-drawdown comparison inside each period, the edge halved, and the fraction without the cap."""
import numpy as np, pandas as pd
P = {m: pd.read_csv(f"results/squeeze_stars/winners_returns_{m}.csv", keep_default_na=False) for m in ("dev", "read")}; P["both"] = pd.concat([P["dev"], P["read"]]); YR = dict(dev=3., read=2., both=5.); FG = np.linspace(0, 1, 101); F3 = np.linspace(0, 3, 301); O = []
for hc in (0, .5):
    for m in P:
        for e in ("today: trail 25%", "close under broken high", "stop 8%", "stop 12%", "half off at +20%"):
            r = P[m][e].values; r = r - hc * r.mean(); n = int(round(len(r) / YR[m])); Y = r[np.random.default_rng(2).integers(0, len(r), (10000, n))]
            def dd(f): w = np.c_[np.ones(len(Y)), np.cumprod(1 + f * Y, 1)]; return (1 - w / np.maximum.accumulate(w, 1)).max(1), w[:, -1]
            lo, hi = 0., 1.
            for _ in range(9): f = (lo + hi) / 2; lo, hi = (f, hi) if np.percentile(dd(f)[0], 95) <= .2 else (lo, f)
            w = dd(lo)[1]; g = np.array([np.log(np.maximum(1 + x * r, 1e-9)).mean() for x in F3]); O.append(dict(edge="half" if hc else "as measured", period=m, exit=e, best_f_uncapped=F3[g.argmax()], f_same_risk=lo, median_year=100 * (np.median(w) - 1), losing_years=100 * (w < 1).mean(), sd_year=100 * lo * r.std() * n ** .5))
O = pd.DataFrame(O); O.to_csv("results/squeeze_stars/sizing_checks.csv", index=False); print(O.round(2).to_string())
