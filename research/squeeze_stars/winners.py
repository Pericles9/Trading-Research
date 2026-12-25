"""PLAN_winners.md.  winners.py DIR dev | read"""
import sys, json, numpy as np, pandas as pd
np.seterr(all="ignore"); D, MODE = sys.argv[1:3]; Z = np.load(D + "/bars.npz"); ev = pd.read_parquet(D + "/ev2.parquet"); p = pd.read_parquet(D + "/pauses.parquet"); pd.set_option("display.width", 230); rng = np.random.default_rng(0)
key = {(t, d): i for i, (t, d) in enumerate(zip(ev.ticker, ev.d.dt.strftime("%Y-%m-%d")))}
if MODE == "dev":
    a, b = (pd.read_csv(f"{D}/{f}_dev.csv", keep_default_na=False)[["i", "m", "ticker"]] for f in ("ref", "refall")); h = {(i, m) for i, x, z in zip(p.i, p.a, p.z) for m in range(x, z + 1)}
    T = b.assign(on=[k in set(zip(a.i, a.m)) for k in zip(b.i, b.m)]); T = T[[k not in h for k in zip(T.i, T.m)]]
else:
    b = pd.read_parquet("Terminal/replay_terminal/user/backtests/1daec3fe4163/trades.parquet"); w = pd.read_csv("results/squeeze_stars/terminal_trades.csv", keep_default_na=False); f = lambda t: pd.DataFrame(dict(i=[key[k] for k in zip(t.ticker, t.date)], m=np.floor(t.t_dec / 6e4).astype(int).values - 1, ticker=t.ticker.values))
    a, b = f(w), f(b); T = pd.concat([a.assign(on=True), b.assign(on=False)]).drop_duplicates(["i", "m"])
HI_ = Z["HI"]; has = np.array([np.isfinite(HI_[i, :x]).any() for i, x in zip(T.i, T.m)]); print("dropped, no earlier high that day:", int((~has).sum())); T = T[has]
T = T.sort_values(["i", "m"]).reset_index(drop=True); ix = T.i.values; H, L, F, C0, V, S = (Z[k][ix].astype(float) for k in ("HI", "LO", "FP", "LP", "VO", "SP")); S = pd.DataFrame(S).ffill(axis=1).values; tr = np.isfinite(C0); C = pd.DataFrame(C0).ffill(axis=1).values; V = np.where(tr, V, 0); Hf, Lf = np.where(tr, H, C), np.where(tr, L, C); Of = np.where(tr, F, C)
ema = lambda x, n: pd.DataFrame(x).T.ewm(span=n, adjust=False).mean().T.values; vw = np.cumsum((Hf + Lf + C) / 3 * V, 1); vw = np.nancumsum(np.nan_to_num((Hf + Lf + C) / 3) * V, 1) / np.cumsum(V, 1); e9, e20 = ema(C, 9), ema(C, 20); mac = ema(C, 12) - ema(C, 26); mh = mac - ema(mac, 9)
dc = np.diff(C, axis=1, prepend=np.nan); w = lambda x: pd.DataFrame(x).T.ewm(alpha=1 / 14, adjust=False).mean().T.values; rsi = 100 - 100 / (1 + w(np.maximum(dc, 0)) / w(np.maximum(-dc, 0))); pc = np.roll(C, 1, 1); pc[:, 0] = np.nan; atr = w(np.fmax(Hf - Lf, np.fmax(abs(Hf - pc), abs(Lf - pc))))
n, r, m = len(T), np.arange(len(T)), T.m.values; X = pd.DataFrame(index=T.index); lvl, t0, bl = np.zeros(n), np.zeros(n, int), np.zeros(n)
stars = pd.read_parquet(D + "/stars.parquet", columns=["i", "m", "gain", "nup"]); ks = stars.merge(T[["i", "m"]].reset_index(), on=["i", "m"]).set_index("index"); q = dict(hl=[], pm=[], prev=[], depth=[], bvol=[])
for j in range(n):
    mj = m[j]; lvl[j] = np.nanmax(H[j, :mj]); t0[j] = int(np.flatnonzero(H[j, :mj] == lvl[j])[-1]); s = Lf[j, t0[j] + 1:mj]; bl[j] = np.nanmin(s) if len(s) else Lf[j, mj]; k = len(s) // 2
    q["depth"].append(1 - bl[j] / lvl[j]); q["hl"].append(np.nanmin(s[k:]) / np.nanmin(s[:k]) - 1 if k else np.nan); q["pm"].append(float(t0[j] < 330)); q["bvol"].append(V[j, t0[j] + 1:mj].mean() / V[j, max(0, t0[j] - 20):t0[j] + 1].mean())
    hh, la, c = -1., 0, 0
    for x in range(mj):
        if tr[j, x] and H[j, x] > hh:
            if hh > 0 and x - la >= 20 and C0[j, x] > hh: c += 1
            hh, la = H[j, x], x
    q["prev"].append(c)
g = lambda A: A[r, m]; P = g(C); lr = lambda A, k, fn: np.array([fn(A[j, max(0, m[j] - k):m[j]]) for j in r])
X = X.assign(above_vwap=P / g(vw) - 1, above_level=P / lvl - 1, bar_body=P / g(Of) - 1, close_in_bar=(P - g(Lf)) / (g(Hf) - g(Lf)), vol_surge=g(V) / lr(V, 20, np.mean), base_depth=q["depth"], base_len=m - t0, range10=lr(Hf, 10, np.nanmax) / lr(Lf, 10, np.nanmin) - 1, base_vol=q["bvol"], higher_low=q["hl"], rsi=g(rsi), ema9_20=g(e9) / g(e20) - 1, macd=g(mh) / P, atr_pct=g(atr) / P,
    gain=ks.gain, gain30=P / C[r, np.maximum(m - 30, 0)] - 1, minute=m, price=P, spread=g(S), to_half=(np.ceil(P * 2 + 1e-9) / 2 / P - 1), level_premkt=q["pm"], earlier_breaks=q["prev"], up_halts=ks.nup)
import pickle
src = open("research/squeeze_stars/watchlist.py", encoding="utf8").read(); ns = {}; sys.argv = ["watchlist.py", D, MODE]; import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): exec(compile(src[:src.index("@nb.njit")], "head", "exec"), ns)
X["score"] = pd.Series(ns["arm"], index=pd.MultiIndex.from_arrays([ns["I"], ns["M"]])).reindex(pd.MultiIndex.from_arrays([T.i, T.m])).values
def run(rule="trail", a=.25, trail=.25, pick=None):   # exits; signals on minute closes act at the next traded price
    net, ex, xm = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, int); en = np.zeros(n)
    for j in r:
        e = m[j] + 1
        while e < 715 and not tr[j, e]: e += 1
        if e >= 715: continue
        ep = F[j, e]; pk = ep; xp = np.nan; go = False; half = 0.; lp = ep; x = e; tl = trail; stop = 0.
        if rule == "stop": stop = ep * (1 - a)
        if rule == "baselow": stop = bl[j]
        up70 = False
        for y in range(e, 716):
            if not tr[j, y]: continue
            x = y
            if go: xp = F[j, y]; break
            s = max(stop, pk * (1 - tl) if tl else 0.)
            if rule == "atr": s = max(s, pk - a * atr[j, y - 1])
            if L[j, y] <= s: xp = min(s, F[j, y]); break
            pk = max(pk, H[j, y]); c = lp = C0[j, y]; k = y - e
            if rule == "half" and not half and H[j, y] >= ep * (1 + a): half = max(ep * (1 + a), F[j, y]); 
            if rule == "be" and pk >= ep * (1 + a): stop = max(stop, ep)
            if rule == "level": go = c < lvl[j] and k < a
            elif rule == "vwap": go = c < vw[j, y]
            elif rule == "e9": go = c < e9[j, y]
            elif rule == "e20": go = c < e20[j, y]
            elif rule == "e9_5": go = (y + 1) % 5 == 0 and c < pd.Series(C[j, 4:y + 1:5]).ewm(span=9, adjust=False).mean().iloc[-1]
            elif rule == "macd": go = mh[j, y] < 0
            elif rule == "rsi": up70 |= rsi[j, y] > 70; go = up70 and rsi[j, y] < 70
            elif rule == "time": go = k == a[0] and c < ep * (1 + a[1]) or (k > a[0] and k <= a[0] + 3 and not tr[j, e + a[0]] and c < ep * (1 + a[1]))
        if not np.isfinite(xp): xp = lp
        s1, s2 = (200. if not np.isfinite(v) else min(v, 3000.) for v in (S[j, e], S[j, x])); 
        if half: xp = (half + xp) / 2
        net[j] = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - .013) / ep * 1e4; xm[j] = x; en[j] = e
    return net, en.astype(int), xm
def ci(x, t, reps=3000):
    g_ = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(t))).groupby("t").sum().values; q_ = g_[np.random.default_rng(1).integers(0, len(g_), (reps, len(g_)))].sum(1); return [int(round(v)) for v in np.percentile(q_[:, 0] / q_[:, 1], [2.5, 97.5])]
def auc(x, y): k = np.isfinite(x); x, y = x[k], y[k]; rk = pd.Series(x).rank().values; n1 = y.sum(); return (rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)) if 0 < n1 < len(y) else np.nan
B, en, xm = run(); ok = np.isfinite(B); on = T.on.values & ok; off = ~T.on.values & ok; print(MODE, "small", on.sum(), "mean", round(B[on].mean()), "| off-list", off.sum(), round(B[off].mean()))
# --- winners against losers
FZ = "results/squeeze_stars/frozen_winners.json"; z = json.load(open(FZ)) if MODE == "read" else dict(med={k: float(np.nanmedian(X[k][ok])) for k in X}, side={}); O = []
for k in X:
    v = X[k].values.astype(float); hi = v > z["med"][k]; d = {s: B[g_ & hi].mean() - B[g_ & ~hi].mean() for s, g_ in (("small", on), ("off", off))}
    if MODE == "dev": z["side"][k] = [bool(d["small"] > 0), bool(np.sign(d["small"]) == np.sign(d["off"]))]
    kp = hi if z["side"][k][0] else ~hi; O.append(dict(signal=k, auc_small=auc(v[on], B[on] > 0), auc_wide=auc(v[ok], B[ok] > 0), win_med=np.nanmedian(v[on & (B > 0)]), lose_med=np.nanmedian(v[on & (B <= 0)]), keep="high" if z["side"][k][0] else "low", cand=z["side"][k][1], n_keep=int((on & kp).sum()), keep_mean=B[on & kp].mean(), drop_mean=B[on & ~kp].mean(), off_keep=B[off & kp].mean(), off_drop=B[off & ~kp].mean()))
O = pd.DataFrame(O); print(O.round(3).to_string()); O.to_csv(f"results/squeeze_stars/winners_signals_{MODE}.csv", index=False)
real = (O.auc_wide - .5).abs().max(); sh = [max(abs(auc(X[k].values.astype(float)[ok], y) - .5) for k in X) for y in (rng.permutation(B[ok] > 0) for _ in range(300))]; print("strongest separation, wide set", round(real, 3), "shuffled 95th percentile", round(np.percentile(sh, 95), 3))
# --- shape of the trades and state after entry
hold = xm - en; pk = np.array([np.nanmax(H[j, en[j]:xm[j] + 1]) / F[j, en[j]] - 1 if ok[j] else np.nan for j in r]); lo = np.array([np.nanmin(L[j, en[j]:xm[j] + 1]) / F[j, en[j]] - 1 if ok[j] else np.nan for j in r])
for nm, s in (("big winners (over +25%)", B > 2500), ("small winners", (B > 0) & (B <= 2500)), ("small losers", (B <= 0) & (B > -1000)), ("bad losers (worse than -10%)", B <= -1000)): s = s & on; print(f"{nm}: n {s.sum()} mean {B[s].mean():.0f} total {B[s].sum():.0f} hold {np.median(hold[s]):.0f} min, best point {np.median(pk[s]) * 100:.0f}%, worst point {np.median(lo[s]) * 100:.0f}%, minutes to the best point {np.median([np.nanargmax(H[j, en[j]:xm[j] + 1]) for j in np.flatnonzero(s)]):.0f}")
for w_ in (5, 15, 30):
    y = np.minimum(en + w_, 714); c = C[r, y]; ep = F[r, np.minimum(en, 959)]; live = ok & (xm > y); rest = np.where(live, B - 1e4 * (c / ep - 1), np.nan)
    for nm, s in (("under entry", c < ep), ("under broken high", c < lvl), ("under VWAP", c < vw[r, y]), ("under EMA20", c < e20[r, y]), ("down 5%+", c < .95 * ep)):
        print(f"{w_} min, {nm}: small n {(live & on & s).sum()} from there on {rest[live & on & s].mean():.0f} (others {rest[live & on & ~s].mean():.0f}, n {(live & on & ~s).sum()}) | wide n {(live & s).sum()} {rest[live & s].mean():.0f} (others {rest[live & ~s].mean():.0f})")
# --- exits
E = {"today: trail 25%": {}, "trail 10%": dict(trail=.1), "trail 15%": dict(trail=.15), "trail 20%": dict(trail=.2), "trail 35%": dict(trail=.35), "no trail": dict(trail=0), "stop 5%": dict(rule="stop", a=.05), "stop 8%": dict(rule="stop", a=.08), "stop 12%": dict(rule="stop", a=.12), "close under broken high": dict(rule="level", a=999), "same, first 15 min": dict(rule="level", a=15), "stop at base low": dict(rule="baselow"), "under VWAP": dict(rule="vwap"), "under EMA9": dict(rule="e9"), "under EMA20": dict(rule="e20"), "5-min under EMA9": dict(rule="e9_5"), "3x ATR trail": dict(rule="atr", a=3), "6x ATR trail": dict(rule="atr", a=6), "MACD negative": dict(rule="macd"), "RSI back under 70": dict(rule="rsi"), "not up at 15 min": dict(rule="time", a=(15, 0)), "not up at 30 min": dict(rule="time", a=(30, 0)), "not up 5% at 30": dict(rule="time", a=(30, .05)), "entry stop after +10%": dict(rule="be", a=.1), "half off at +20%": dict(rule="half", a=.2)}
Q = []; wq = lambda x: np.sort(x)[:max(1, len(x) // 4)].mean(); R = {}
for nm, kw in E.items(): v = run(**kw)[0]; R[nm] = v; lo_, hi_ = ci((v - B)[on], T.ticker[on]) if nm[:5] != "today" else (0, 0); Q.append(dict(exit=nm, mean=v[on].mean(), median=np.median(v[on]), win=100 * (v[on] > 0).mean(), worst_quarter=wq(v[on]), over15=int((v[on] < -1500).sum()), best5=np.sort(v[on])[-5:].mean(), wo5=np.sort(v[on])[:-5].mean(), gain=(v - B)[on].mean(), lo=lo_, hi=hi_, off_mean=v[off].mean(), off_worst_q=wq(v[off])))
for nm in ("close under broken high", "stop 8%", "3x ATR trail"): b_ = on & (B > 2500); g_ = on & (B <= -1000); print(f"{nm}: big winners {b_.sum()}, cut to under half {(R[nm][b_] < B[b_] / 2).sum()}, average {B[b_].mean():.0f} -> {R[nm][b_].mean():.0f} | bad losers {g_.sum()}, average {B[g_].mean():.0f} -> {R[nm][g_].mean():.0f}")
pd.DataFrame({k: v[on] / 1e4 for k, v in R.items()}).assign(ticker=T.ticker[on].values, d=ev.d.values[T.i[on]], m=m[on]).to_csv(f"results/squeeze_stars/winners_returns_{MODE}.csv", index=False)
Q = pd.DataFrame(Q); print(Q.round(0).to_string()); Q.to_csv(f"results/squeeze_stars/winners_exits_{MODE}.csv", index=False)
if MODE == "dev":
    q_ = Q.iloc[1:]; z["best_mean"] = q_.loc[q_["mean"].idxmax(), "exit"]; s = q_[q_["mean"] >= Q["mean"][0] - 50]; z["softest"] = s.loc[s.worst_quarter.idxmax(), "exit"] if len(s) else None; json.dump(z, open(FZ, "w"), indent=1); print("picks:", z["best_mean"], "|", z["softest"], "| candidates:", [k for k, v in z["side"].items() if v[1]])
else: print("picks were:", z["best_mean"], "|", z["softest"])
