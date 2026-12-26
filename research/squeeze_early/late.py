"""How late are today's entries, and which rule makes them late?  late.py SRC_DIR OUT_DIR mode"""
import sys; sys.path.insert(0, "research/squeeze_early"); from lib import *
D = Data(*sys.argv[1:4]); X = D.X; bk = (X.rest.values == 0) & (D.gain >= .5) & (D.spread < 50) & (D.arm >= CUT); t = trades(D, bk); yrs = 3 if D.mode == "dev" else 2
print(D.mode, {k: round(float(v), 2) for k, v in risk(t, yrs).items()})
pc = D.pc[t.j]; R = np.arange(len(t)); rh = np.where(np.isfinite(D.HI[t.j]), D.HI[t.j], -1); rh[:, :330] = -1; rh = np.maximum.accumulate(rh, 1); C = D.C[t.j]
ds = np.cumsum(np.where(D.tr[t.j], (D.HI[t.j] + D.LO[t.j] + D.LP[t.j]) / 3 * D.VO[t.j], 0), 1); f = lambda a: np.where(a.any(1), a.argmax(1), 9999)
mn = np.arange(960); after = mn >= 334; peak = np.array([np.nanmax(D.HI[j, 330:716]) for j in t.j]); G = pd.DataFrame(dict(cross30=f(rh >= 1.3 * pc[:, None]), usd2m=f(ds >= 2e6), up50=f((C >= 1.5 * pc[:, None]) & after)))
join = pd.Series(D.M[D.arm >= CUT]).groupby(D.J[D.arm >= CUT]).min(); G["listed"] = join.reindex(t.j).values; tt = (D.SP[t.j] < 50) & after; G["tight"] = f(tt & (mn >= G.cross30.values[:, None])); G["entry"] = t.m.values
start = np.maximum(G.cross30, 334); ps = C[R, start]
print("median minute after 04:00:", G.median().to_dict()); print("start = +30% crossing (09:34 at the earliest). minutes start->entry quantiles", np.percentile(t.m - start, [10, 25, 50, 75, 90]))
print("entry over price at start, %: ", np.percentile(100 * (t.ep / ps - 1), [10, 25, 50, 75, 90]).round(0)); print("share of prior close -> day peak already done at entry, %:", np.percentile(100 * (t.ep - pc) / (peak - pc), [10, 25, 50, 75, 90]).round(0)); print("gain at entry %", np.percentile(100 * t.gain, [10, 25, 50, 75, 90]).round(0))
print("peak over entry %", np.percentile(100 * (peak / t.ep - 1), [10, 25, 50, 75, 90]).round(0))
L = G[["cross30", "usd2m", "up50", "listed"]].clip(lower=334).max(axis=1); print("minutes: all level gates met (up 50, $2M, listed) after start, median", np.median(L - start), "| then wait for the tight rested breakout, median", np.median(t.m - L), "; price moved in the wait, median %", np.median(100 * (t.ep / C[R, L.astype(int)] - 1)).round(1))
print("gate that came last among levels:", G[["cross30", "usd2m", "up50", "listed"]].clip(lower=334).idxmax(axis=1).value_counts().to_dict()); r = np.corrcoef(pd.Series(t.net).rank(), pd.Series(t.gain).rank())[0, 1]; print("rank corr result vs gain at entry", round(r, 2), " vs minute", round(np.corrcoef(pd.Series(t.net).rank(), pd.Series(t.m).rank())[0, 1], 2))
print("result by share-of-move is outcome-based, not shown")
