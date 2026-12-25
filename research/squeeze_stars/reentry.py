"""PLAN_reentry.md.  reentry.py DIR dev | read"""
import sys, io, json, contextlib, numpy as np, pandas as pd, numba as nb
D, MODE = sys.argv[1:3]; pd.set_option("display.width", 250); np.seterr(all="ignore"); OUT = "results/squeeze_stars/"
src = open("research/squeeze_stars/winners.py", encoding="utf8").read(); ns = {}
with contextlib.redirect_stdout(io.StringIO()): exec(compile(src[:src.index("stars = pd.read_parquet")], "winners head", "exec"), ns)      # the trades and bars of winners.py
T, H, L, F, C0, S, tr, m, n, p = (ns[k] for k in ("T", "H", "L", "F", "C0", "S", "tr", "m", "n", "p")); m = m.astype(np.int64)
lvl = np.array([np.nanmax(H[j, :m[j]]) for j in range(n)]); on = T.on.values.astype(bool); tk = T.ticker.values
nxt = np.full(n, 10 ** 6, np.int64)
for _, g in T.groupby(["i", "on"]): nxt[g.index[:-1]] = g.m.values[1:]
halt = np.zeros((n, 960), bool); P_ = p[p.i.isin(T.i)]; by = {i: g[["a", "z"]].values for i, g in P_.groupby("i")}
for j, i in enumerate(T.i):
    for a, z in by.get(i, ()): halt[j, int(a):int(z) + 1] = True
can = tr & ~halt & (S < 50) & (np.arange(960) >= 335) & (np.arange(960) <= 660)       # minutes at whose close a purchase may be decided
@nb.njit
def leg(j, dec, lv, fail, H, L, F, C, S, tr):      # bought at the first traded price after minute dec: net bp, exit minute, reason (0 none, 1 trail, 2 failed, 3 flat), cost bp
    e = dec + 1
    while e < 715 and not tr[j, e]: e += 1
    if e >= 715: return np.nan, 0, 0, 0.
    ep = F[j, e]; pk = ep; lp = ep; x = e; go = False; xp = np.nan; why = 3
    for y in range(e, 716):
        if not tr[j, y]: continue
        x = y
        if go: xp = F[j, y]; why = 2; break
        s = pk * .75
        if L[j, y] <= s: xp = min(s, F[j, y]); why = 1; break
        pk = max(pk, H[j, y]); lp = C[j, y]
        if fail and lp < lv: go = True
    if not np.isfinite(xp): xp = lp
    s1 = min(S[j, e], 3000.) if np.isfinite(S[j, e]) else 200.; s2 = min(S[j, x], 3000.) if np.isfinite(S[j, x]) else 200.
    net = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - .013) / ep * 1e4; return net, x, why, (xp / ep - 1) * 1e4 - net
@nb.njit
def play(j, m0, lv0, nx, trig, most, wait, can, H, L, F, C, S, tr, out):       # trig 0 old high, 1 new high; out rows: decision minute, level / close, net, cost, exit minute, reason
    lv = lv0; dec = m0; k = 0; hh = np.nanmax(H[j, :m0 + 1])
    while True:
        r, x, w, c = leg(j, dec, lv, True, H, L, F, C, S, tr)
        if w == 0: return k
        out[k, 0] = dec; out[k, 1] = lv / C[j, dec]; out[k, 2] = r; out[k, 3] = c; out[k, 4] = x; out[k, 5] = w; k += 1
        if w != 2 or k > most or k >= len(out): return k
        q = x + wait; got = -1; seen = dec + 1
        while q < min(661, nx):
            while seen < q:
                if tr[j, seen] and H[j, seen] > hh: hh = H[j, seen]
                seen += 1
            ref = hh if trig else lv0
            if can[j, q] and C[j, q] > ref: got = q; break
            q += 1
        if got < 0: return k
        lv = ref; dec = got
@nb.njit
def rand(j, legs, k, nx, can, H, L, F, C, S, tr, seed):       # the same number of purchases at random allowed minutes, same distance to the selling line
    np.random.seed(seed); tot = legs[0, 2]; x = int(legs[0, 4]); w = int(legs[0, 5])
    for a in range(1, k):
        if w != 2: break
        c = np.flatnonzero(can[j, x:min(661, nx)])
        if len(c) == 0: break
        d = x + c[np.random.randint(len(c))]; r, x2, w2, _ = leg(j, d, legs[a, 1] * C[j, d], True, H, L, F, C, S, tr)
        if w2 == 0: break
        tot += r; x = x2; w = w2
    return tot
A = (H, L, F, C0, S, tr); TODAY, FAIL = "25% trail", "sell when it fails"; R = {TODAY: np.array([leg(j, m[j], 0., False, *A)[0] for j in range(n)]), FAIL: np.array([leg(j, m[j], lvl[j], True, *A)[0] for j in range(n)])}
ref = pd.read_csv(f"{OUT}winners_returns_{MODE}.csv"); print(MODE, "same as winners.py:", [float(np.abs(R[a][on] / 1e4 - ref[b].values).max().round(9)) for a, b in ((TODAY, "today: trail 25%"), (FAIL, "close under broken high"))])
ok = np.isfinite(R[TODAY]); small, off = on & ok, ~on & ok; RULES = {f"{a}, {b}": (t, k, w) for a, t, w in (("old high", 0, 0), ("old high +5 min", 0, 5), ("new high", 1, 0)) for b, k in (("once", 1), ("3 times", 3), ("any", 199))}
LG, K, COST = {}, {}, {}
for nm, (t, k, w) in RULES.items():
    r, c, q, lg = np.full(n, np.nan), np.zeros(n), np.zeros(n, int), []
    for j in np.flatnonzero(ok):
        o = np.zeros((200, 6)); z = play(j, m[j], lvl[j], nxt[j], t, k, w, can, *A, o); r[j], c[j], q[j] = o[:z, 2].sum(), o[1:z, 3].sum(), z - 1; lg.append((j, o[:z]))
    R[nm], K[nm], COST[nm], LG[nm] = r, q, c, lg
FG, F3 = np.linspace(0, 1, 101), np.linspace(0, 3, 301); YR = dict(dev=3., read=2.)[MODE]; wq = lambda x: np.sort(x)[:max(1, len(x) // 4)].mean()
def sized(r):
    r = r / 1e4; k = int(round(len(r) / YR)); Y = r[np.random.default_rng(2).integers(0, len(r), (10000, k))]
    def dd(f): w = np.c_[np.ones(len(Y)), np.cumprod(np.maximum(1 + f * Y, 1e-9), 1)]; return (1 - w / np.maximum.accumulate(w, 1)).max(1), w[:, -1]
    lo, hi = 0., 1.
    for _ in range(9): f = (lo + hi) / 2; lo, hi = (f, hi) if np.percentile(dd(f)[0], 95) <= .2 else (lo, f)
    g = np.log(np.maximum(1 + np.outer(FG, r), 1e-9)).mean(1); return lo, 100 * (np.median(dd(lo)[1]) - 1), FG[g.argmax()], 100 * np.expm1(g.max() * len(r) / YR)
def boot(x, y, fn, reps=4000):
    c = pd.factorize(tk[small])[0]; w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; g = np.random.default_rng(1); o = []
    for _ in range(reps): k = np.concatenate([w[j] for j in g.integers(0, len(w), len(w))]); o.append(fn(x[k]) - (fn(y[k]) if y is not None else 0))
    return np.percentile(o, [2.5, 97.5])
sr = lambda x: x.mean() / x.std(ddof=1); big, bad = small & (R[TODAY] > 2500), small & (R[TODAY] <= -1000); O = []
for nm, v in R.items():
    x = v[small]; f, med, fs, gr = sized(x); O.append(dict(rule=nm, mean=x.mean(), median=np.median(x), win=100 * (x > 0).mean(), worst_q=wq(x), worst=x.min(), sd=x.std(ddof=1), ret_vol=sr(x), ret_vol_year=sr(x) * (len(x) / YR) ** .5, kelly=fs, growth_year=gr, f_same_dd=f, median_year=med,
        buybacks=K[nm][small].mean() if nm in K else 0, most=K[nm][small].max() if nm in K else 0, extra_cost=COST[nm][small].mean() if nm in K else 0, big_win=v[big].mean(), cut_half=int((v[big] < R[TODAY][big] / 2).sum()), bad_lose=v[bad].mean(), off_mean=v[off].mean()))
O = pd.DataFrame(O); O.to_csv(f"{OUT}reentry_{MODE}.csv", index=False); print("signals", small.sum(), "tickers", len(set(tk[small])), "big winners", big.sum(), "bad losers", bad.sum(), "| off-list", off.sum()); print(O.round(2).to_string())
FZ = OUT + "frozen_reentry.json"
if MODE == "dev": q = O.iloc[2:]; pick = q.loc[q.ret_vol.idxmax(), "rule"]; json.dump(dict(pick=pick, ret_vol_2020_22=float(q.ret_vol.max())), open(FZ, "w"), indent=1)
else: pick = json.load(open(FZ))["pick"]
print("\npick:", pick); x = R[pick][small]; print("mean interval", {k: boot(R[k][small], None, np.mean).round().tolist() for k in (TODAY, FAIL, pick)})
for b in (TODAY, FAIL): y = R[b][small]; print(f"pick against {b}: return per volatility {sr(x) - sr(y):+.3f} {boot(x, y, sr).round(3).tolist()} | mean {x.mean() - y.mean():+.0f} {boot(x, y, np.mean).round().tolist()}")
lg = [(j, o) for j, o in LG[pick] if small[j]]; dr = np.array([[rand(j, o, len(o), nxt[j], can, *A, 7919 * d + j) for j, o in lg] for d in range(1000)]); s0 = np.array([sr(d) for d in dr])
print(f"random minute instead: mean {dr.mean():.0f} [{np.percentile(dr.mean(1), 2.5):.0f}, {np.percentile(dr.mean(1), 97.5):.0f}], real {x.mean():.0f}, above {100 * (dr.mean(1) < x.mean()).mean():.1f}% of draws | return per volatility {s0.mean():.3f}, real {sr(x):.3f}, above {100 * (s0 < sr(x)).mean():.1f}%")
# The control above only plays signals that did break out again, so it knows a new high is coming. Fair version (added after 2020-22 was seen, before 2023-24): the same purchase counts dealt at random among all failed signals.
fl = [z for z, (j, o) in enumerate(lg) if o[0, 5] == 2]; cnt = np.array([len(lg[z][1]) - 1 for z in fl]); pool = np.concatenate([o[1:, 1] for _, o in lg]); g_ = np.random.default_rng(5); d2 = np.repeat(np.array([o[0, 2] for _, o in lg])[None], 1000, 0)
for d in range(1000):
    for z, k in zip(fl, g_.permutation(cnt)):
        if k: j, o = lg[z]; q = np.zeros((k + 1, 6)); q[0] = o[0]; q[1:, 1] = g_.choice(pool, k); d2[d, z] = rand(j, q, k + 1, nxt[j], can, *A, 104729 * d + j)
s2 = np.array([sr(d) for d in d2]); print(f"fair random control ({len(fl)} failed signals, {int((cnt > 0).sum())} bought back): mean {d2.mean():.0f} [{np.percentile(d2.mean(1), 2.5):.0f}, {np.percentile(d2.mean(1), 97.5):.0f}], real above {100 * (d2.mean(1) < x.mean()).mean():.1f}% of draws | return per volatility {s2.mean():.3f}, real above {100 * (s2 < sr(x)).mean():.1f}%")
b = np.concatenate([o[1:] for _, o in lg]); print(f"the {len(b)} buy-backs themselves: mean {b[:, 2].mean():.0f}, median {np.median(b[:, 2]):.0f}, winners {100 * (b[:, 2] > 0).mean():.0f}%, cost {b[:, 3].mean():.0f} each; best 3 {np.sort(b[:, 2])[-3:].round().tolist()}; total without them {b[:, 2].sum() - np.sort(b[:, 2])[-3:].sum():.0f}")
M = T[["ticker", "m"]].assign(date=ns["ev"].d.dt.strftime("%Y-%m-%d").values[T.i])[["ticker", "date", "m"]]; W = M.assign(**{k: v / 1e4 for k, v in R.items()}, buybacks_pick=K[pick])[small]; W.to_csv(f"{OUT}reentry_returns_{MODE}.csv", index=False)
pd.DataFrame([dict(ticker=tk[j], date=M.date[j], signal_m=m[j], leg=a, decision_m=int(o[a, 0]), exit_m=int(o[a, 4]), exit={1: "trail", 2: "failed", 3: "flat"}[int(o[a, 5])], net=o[a, 2] / 1e4, cost=o[a, 3] / 1e4) for j, o in lg for a in range(len(o))]).to_csv(f"{OUT}reentry_legs_{MODE}.csv", index=False)
print("\nbig winners"); print(W[big[small]][["ticker", "date", TODAY, FAIL, pick, "buybacks_pick"]].round(3).to_string(index=False))
