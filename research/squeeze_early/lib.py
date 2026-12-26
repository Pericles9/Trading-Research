"""Shared pieces for the earlier-entry study: arrays, state at every eligible minute, the minute-bar simulator (same rules and costs as research/squeeze_stars), risk measures."""
import numpy as np, pandas as pd, numba as nb
np.seterr(all="ignore"); CUT = 0.008102264069020745   # frozen_watchlist.json, top 20%
class Data:
    def __init__(s, D, O, mode):
        s.mode = mode; X = pd.read_parquet(f"{O}/x_{mode}.parquet"); s.ev = pd.read_parquet(D + "/ev2.parquet"); Z = np.load(D + "/bars.npz"); s.I, s.M = X.i.values.astype(np.int64), X.m.values.astype(np.int64); s.X = X
        u = np.unique(s.I); s.pos = np.full(len(s.ev), -1); s.pos[u] = np.arange(len(u)); s.u = u; s.J = s.pos[s.I]
        for k in ("HI", "LO", "FP", "LP", "VO"): setattr(s, k, Z[k][u].astype(np.float64))
        s.SP = pd.DataFrame(Z["SP"][u]).ffill(axis=1).values.astype(np.float64); s.C = pd.DataFrame(s.LP).ffill(axis=1).values; s.pc = s.ev.pc.values[u]; s.tk = s.ev.ticker.values[u]; s.d = s.ev.d.values[u]; s.added = ~s.ev.in_scope.values[u]
        p = pd.read_parquet(D + "/pauses.parquet"); s.halt = np.zeros(s.HI.shape, bool)
        for i, a, z in zip(p.i, p.a, p.z):
            if s.pos[i] >= 0: s.halt[s.pos[i], a:z + 1] = True
        s.tr = np.isfinite(s.LP); s.dh = np.fmax.accumulate(s.HI, 1); s.before = np.concatenate([np.full((len(u), 1), np.nan), s.dh[:, :-1]], 1)     # day high before each minute
        s.spread = s.SP[s.J, s.M]; s.gain = X.gain.values.astype(float); s.arm = X.arm.values; s.score = X.score.values; s.ok = ~s.halt[s.J, s.M] & np.isfinite(s.before[s.J, s.M])
@nb.njit
def sim(HI, LO, FP, LP, SP, J, M, trail, stop):
    n = len(J); net = np.full(n, np.nan); mfe = net.copy(); mae = net.copy(); ent = net.copy(); xm = np.full(n, 716)
    for k in range(n):
        i = J[k]; e = M[k] + 1
        while e < 715 and not np.isfinite(FP[i, e]): e += 1
        if e >= 715: continue
        ep = FP[i, e]; pk = ep; lw = ep; xp = np.nan; x = e; lp = ep; fs = ep * (1 - stop[k]) if stop[k] > 0 else 0.
        for m in range(e, 716):
            if not np.isfinite(LP[i, m]): continue
            x = m; s = max(pk * (1 - trail[k]), fs); lw = min(lw, LO[i, m])
            if LO[i, m] <= s: xp = min(s, FP[i, m]); break
            pk = max(pk, HI[i, m]); lp = LP[i, m]
        if not np.isfinite(xp): xp = lp
        s1, s2 = SP[i, e], SP[i, x]; s1 = 200. if not np.isfinite(s1) else min(s1, 3000.); s2 = 200. if not np.isfinite(s2) else min(s2, 3000.)
        net[k] = (xp * (1 - s2 / 2e4) - ep * (1 + s1 / 2e4) - .013) / ep * 1e4; mfe[k] = pk / ep - 1; mae[k] = lw / ep - 1; ent[k] = ep; xm[k] = x
    return net, mfe, mae, ent, xm
def trades(D, mask, trail=.25, stop=0., first=False):
    """Signals (rows of D where mask) played one at a time per stock-day; first=True keeps only the first of the day."""
    k = np.flatnonzero(mask & D.ok); n = len(k); net, mfe, mae, ent, xm = sim(D.HI, D.LO, D.FP, D.LP, D.SP, D.J[k], D.M[k], np.full(n, trail), np.full(n, stop)); keep, busy = [], {}
    for a in range(n):
        j = D.J[k[a]]
        if np.isfinite(net[a]) and D.M[k[a]] > busy.get(j, -1): keep.append(a); busy[j] = 9999 if first else xm[a]
    a = np.array(keep, int); r = k[a]; j = D.J[r]
    return pd.DataFrame(dict(row=r, j=j, m=D.M[r], ticker=D.tk[j], d=D.d[j], added=D.added[j], net=net[a], mfe=mfe[a], mae=mae[a], ep=ent[a], xm=xm[a], gain=ent[a] / D.pc[j] - 1))
def risk(t, years):
    """Per trade: mean, sd, mean/sd; downside deviation; worst quarter; per year: Sharpe-like ratio (trades grouped by day), total, deepest fall of the summed equal-dollar curve."""
    x = t.net.values / 100; q = np.sort(x); day = t.sort_values(["d", "m"]).groupby("d").net.sum() / 100; eq = np.r_[0, day.cumsum().values]; dd = (np.maximum.accumulate(eq) - eq).max()
    nd = 252 * years; sh = day.sum() / nd / np.sqrt((day ** 2).sum() / nd - (day.sum() / nd) ** 2) * np.sqrt(252)
    return dict(n=len(t), tickers=t.ticker.nunique(), mean=x.mean(), median=np.median(x), win=100 * (x > 0).mean(), sd=x.std(), m_sd=x.mean() / x.std(), m_dsd=x.mean() / np.sqrt((np.minimum(x, 0) ** 2).mean()), worstQ=q[:max(1, len(q) // 4)].mean(), wo5=q[:-5].mean(), sharpe=sh, total=x.sum(), maxdd=dd, tot_dd=x.sum() / dd, gain_in=100 * t.gain.median(), min_in=t.m.median())
