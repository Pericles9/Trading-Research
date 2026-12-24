"""Second round of PLAN.md."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from screen import *
from sklearn.ensemble import HistGradientBoostingRegressor
def frame(i, m, x=None):
    t = pd.DataFrame(dict(i=i, m=m)); t["net"], t["mfe"], t["ep"], t["xm"] = sim(np.asarray(i), np.asarray(m), .25); t = t.dropna(subset=["net"]); e = ev.iloc[t.i.values]
    t["ticker"], t["d"], t["added"] = e.ticker.values, e.d.values, ~e.in_scope.values; t["per"] = np.where(t.d.dt.year <= 2022, "disc", "check"); return t
def seq(t):   # flat before re-entry
    keep = []; busy = {}
    for k, (i, m, x) in enumerate(zip(t.i, t.m, t.xm)):
        if m > busy.get(i, -1): keep.append(k); busy[i] = x
    return t.iloc[keep]
def show(nm, t):
    for per, u in (("2020-22", t[t.per == "disc"]), ("2023-24", t[t.per == "check"]), ("2023-24 no added", t[(t.per == "check") & ~t.added])):
        if len(u) < 5: print(nm, per, len(u)); continue
        lo, hi = ci(u.net, u.ticker); s = u.net.sort_values()
        R.append(dict(cell=nm, per=per, n=len(u), tickers=u.ticker.nunique(), mean=s.mean(), lo=lo, hi=hi, median=s.median(), win=(s > 0).mean(), wo_top5=s.iloc[:-5].mean(), p99=s.quantile(.99)))
R = []; since = np.full(ok.shape, 0, np.int16); dist = C / DH - 1
last = np.full(N, -1); h = np.full(N, -1.0); rest = np.zeros(ok.shape, np.int16); newhi = np.zeros_like(ok)
for m in range(960):
    n_ = TR[:, m] & (HI[:, m] > h); rest[:, m] = np.where(last >= 0, m - last, 0); newhi[:, m] = n_ & (C[:, m] > h) & (last >= 0)
    h = np.where(n_, HI[:, m], h); last = np.where(n_, m, last); since[:, m] = m - last
base = ok & (gain >= .5); tight = SPf < 50
for rs in (10, 20, 40, 60):
    for g, gm in (("any", True), ("tight", tight)):
        i, m = np.nonzero(base & newhi & (rest >= rs) & gm); T1 = seq(frame(i, m)); show(f"NH{rs}_{g}", T1)
        if rs == 20 and g == "tight":
            T1.to_parquet(D + "/nh20_tight.parquet"); es = np.unique(i)
            q = base & tight; i, m = np.nonzero(q); s = np.isin(i, es); p = rng.permutation(s.sum())[:40000]; show("control: random tight minute, same events", frame(i[s][p], m[s][p]))
            i, m = np.nonzero(q); p = rng.permutation(len(i))[:40000]; show("control: random tight minute, all events", frame(i[p], m[p]))
            i, m = np.nonzero(q & ~newhi & (dist > -.03) & (since >= 20)); p = rng.permutation(len(i))[:40000]; show("control: rested, within 3% of high, no break", frame(i[p], m[p]))
pd.set_option("display.width", 220); F = lambda v: f"{v:.2f}" if abs(v) < 1.01 else f"{v:.0f}"
R = pd.DataFrame(R); R.to_csv(D + "/round2.csv", index=False); print(R.to_string(float_format=F))
# model
vw = np.nancumsum(np.where(TR, VO * (HI + LO + LP) / 3, 0), 1) / vol
i, m = np.nonzero(ok & (np.arange(960) % 10 == 5)); t = frame(i, m); X = pd.DataFrame(feats(t.i.values, t.m.values)); X["dist"], X["since"], X["vwap"] = dist[t.i, t.m], since[t.i, t.m], (C / vw - 1)[t.i, t.m]
X = X.replace([np.inf, -np.inf], np.nan).astype(float).values; test = (t.per == "check").values; tr = ~test & ~t.ticker.isin(set(t.ticker[test])).values
y = np.clip(t.net.values, -3000, 10000); mdl = HistGradientBoostingRegressor(max_iter=200, learning_rate=.04, max_leaf_nodes=15, min_samples_leaf=500, random_state=0).fit(X[tr], y[tr])
u = t[test].copy(); u["s"] = mdl.predict(X[test]); u["dec"] = pd.qcut(u.s, 10, labels=False, duplicates="drop"); print("\nmodel train rows", tr.sum(), "tickers", t.ticker[tr].nunique(), "test rows", len(u), "spearman", round(u.s.corr(u.net, method="spearman"), 3))
rr = []
for nm, g in [(f"dec{k}", g) for k, g in u.groupby("dec")] + [("top1%", u[u.s >= u.s.quantile(.99)]), ("score>0", u[u.s > 0])]:
    lo, hi = ci(g.net, g.ticker); rr.append(dict(bin=nm, n=len(g), tickers=g.ticker.nunique(), score=g.s.mean(), mean=g.net.mean(), lo=lo, hi=hi, median=g.net.median(), no_added=g[~g.added].net.mean()))
rr = pd.DataFrame(rr); rr.to_csv(D + "/model.csv", index=False); print(rr.to_string(float_format=F))
# base rate. For a fair game the peak gains a factor x before a fall of f from the peak with chance x^(-1/f): x^-4 at f = 25% (no time limit)
print("\ndriftless chance of doubling before a 25% fall from peak:", 2 ** -4)
for n in ("L50", "L100", "L200", "O50", "NH"):
    i = np.flatnonzero((sig[n] & ok).any(1)); m = (sig[n] & ok)[i].argmax(1); t = frame(i, m)
    # peak before stop, to 15:55
    pk = np.array([np.nanmax(HI[a, b + 1:c + 1]) / e - 1 for a, b, c, e in zip(t.i, t.m, t.xm, t.ep)])
    for per in ("disc", "check"): w = (t.per == per).values; print(n, per, "n", w.sum(), "doubled", (pk[w] >= 1).sum(), f"{(pk[w] >= 1).mean():.3f}", "gained 50%", f"{(pk[w] >= .5).mean():.3f}", "driftless", f"{1.5 ** -4:.3f}")
