"""Nasdaq book at the learned top-10% entries (PLAN.md, book layer). Rebuilds each book in memory; writes nothing to the shared cache."""
import sys, os, time, json, pickle
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
from Terminal.replay_terminal import mbo_store as B
ST = None
def one(a):
    global ST; tk, d, m = a
    try:
        if ST is None: ST = B.MboStore()
        r = ST.inventory().get((tk, d))
        if r is None: return (tk, d, m) + (np.nan,) * 5
        x = B.read_mbo_csv(B.raw_file(r)); t0 = B.session_window(d)[2]; e = t0 + (m + 1) * 60 * 10**9; k = x["ts_event"] <= e + 60 * 10**9   # one spare minute: the rebuild empties the book at its last message; every value below is read as of e
        x = {c: v[k] for c, v in x.items()}; tr = B.build_track(x["action"], x["side"], np.where(x["price"] == B.UNDEF_PRICE, 0, x["price"]), x["size"], x["order_id"], x["ts_event"]); px = tr["lvl_px"]
        def depth(t):
            sz, _ = B._snap_nb(tr["ev_t"], tr["ev_key"], tr["ev_sz"], tr["ev_n"], np.int64(t), px.size * 2); b, s = sz[0::2], sz[1::2]
            if not (b > 0).any() or not (s > 0).any(): return np.nan, np.nan
            mid = (px[np.flatnonzero(b >= 100)[-1]] + px[np.flatnonzero(s >= 100)[0]]) / 2 if (b >= 100).any() and (s >= 100).any() else np.nan
            return float(b[(px >= mid * .98) & (px <= mid)].sum()), float(s[(px <= mid * 1.02) & (px >= mid)].sum())
        b1, s1 = depth(e); b0, s0 = depth(e - 300 * 10**9); w = (tr["tr_t"] > e - 300 * 10**9) & (tr["tr_t"] <= e); q, sd = tr["tr_sz"][w].astype(float), tr["tr_side"][w]; den = q[sd != 0].sum()
        return tk, d, m, b1, s1, s0, q[sd > 0].sum() / den if den else np.nan, float(den)
    except Exception as ex: print("failed", tk, d, repr(ex)[:90], flush=True); return (tk, d, m) + (np.nan,) * 5
if __name__ == "__main__":
    T = pd.read_csv("results/squeeze_stars/trades_top10.csv"); n = int(sys.argv[1]) if len(sys.argv) > 1 else len(T); t = time.time(); J = list(zip(T.ticker, T.d.str[:10], T.m.astype(int)))[:n]
    with ProcessPoolExecutor(4) as ex: Z = list(ex.map(one, J, chunksize=2))
    print(len(J), "books in", round(time.time() - t), "s")
    if n < len(T): print(pd.DataFrame(Z).to_string()); sys.exit()
    T[["b1", "s1", "s0", "buy", "nq"]] = [z[3:] for z in Z]; T.to_csv("results/squeeze_stars/book.csv", index=False)
    a = [np.where(T.b1.isna() | T.s1.isna(), np.nan, T.b1 > T.s1), np.where(T.s0.isna() | T.s1.isna(), np.nan, T.s1 < T.s0), np.where(T.buy.isna(), np.nan, T.buy >= .55)]; k = np.sum(np.nan_to_num(np.array(a, float)), 0); T["lit"] = k >= 2; T["known"] = np.isfinite(np.array(a, float)).all(0)
    def ci(x, tk):
        g = pd.DataFrame(dict(x=x, n=1., t=tk)).groupby("t").sum().values
        if len(g) < 5: return "n/a"
        q = g[np.random.default_rng(1).integers(0, len(g), (2000, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round().tolist()
    print("all three known:", int(T.known.sum()), "of", len(T)); O = []
    for y in ("2023", "2024"):
        u = T[T.known & T.d.str.startswith(y)]
        for nm, v in (("lit", u[u.lit]), ("unlit", u[~u.lit])) + tuple((s, u[np.asarray(z)[u.index] == 1]) for s, z in (("(a) more bid", a[0]), ("(b) offers thinning", a[1]), ("(c) buyers lifting", a[2]))): s = v.net.sort_values(); O.append(dict(year=y, cell=nm, n=len(v), huge=int(v.huge.sum()), huge_pct=round(100 * v.huge.mean(), 1), mean=round(s.mean()), ci=ci(v.net.values, v.ticker.values), median=round(s.median()), wo_top5=round(s.iloc[:-5].mean())))
    O = pd.DataFrame(O); O.to_csv("results/squeeze_stars/book_summary.csv", index=False); print(O.to_string())
