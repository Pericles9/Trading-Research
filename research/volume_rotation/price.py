"""Price test for volume rotation. Config: config/volume_rotation_price.json. usage: price.py panel | dev | A | B"""
import sys, json, time, hashlib
import numpy as np, pandas as pd
import run as R
RAW = (R.ROOT / "config/volume_rotation_price.json").read_bytes(); K = json.loads(RAW); H = hashlib.sha256(RAW).hexdigest()[:12]; ART = R.ART
ARMS = list(K["arms"])

def panel():
    import duckdb
    c = duckdb.connect(r"E:\Trading Research\data\duckdb\main.duckdb", read_only=True); P = pd.read_parquet(ART / "names.parquet")
    pc = pd.read_parquet(R.POP).drop_duplicates(["event_date_canonical", "ticker"])[["event_date_canonical", "ticker", "prior_close_exact"]]
    P = P.reset_index(names="row").merge(pc, how="left", on=["event_date_canonical", "ticker"]).sort_values("row")
    k = P[["row", "ticker", "event_date_canonical"]]; c.register("k", k); n = len(P)
    q = c.sql("""select k.row r, minute_index m, tw_mid mid, tw_spread_dollars sp from event_quote_metrics_v1 b join k on b.ticker=k.ticker and b.event_date=k.event_date_canonical::date
                 where offset_ns=0 and tw_mid>0 and tw_spread_dollars>=0 and minute_index between 330 and 719""").df()
    print("duplicate minutes", int(q.duplicated(["r", "m"]).sum()))
    mid = np.full((n, 960), np.nan, np.float32); sp = mid.copy(); mid[q.r, q.m] = q.mid; sp[q.r, q.m] = q.sp
    h = c.sql("""select k.row r, minute_index m, high h from event_minute_bars_v2 b join k on b.ticker=k.ticker and b.event_date_canonical=k.event_date_canonical::date
                 where session_offset=0 and segment='rth'""").df()
    h = h[h.h >= 1.3 * P.prior_close_exact.to_numpy()[h.r]]; qual = np.full(n, 9999); g = h.groupby("r").m.min(); qual[g.index] = g
    np.savez(ART / "price_panel.npz", mid=mid, sp=sp, qual=qual)
    has = np.isfinite(mid).any(1); print("names with quotes by year", pd.Series(has).groupby(P.year.to_numpy()).agg(["mean", "size"]).to_dict("index"), "qualified", float((qual < 9999).mean()))

def build(years, dates=None):
    P = pd.read_parquet(ART / "names.parquet"); D = np.load(ART / "dollars.npy", mmap_mode="r"); Z = np.load(ART / "price_panel.npz"); mid, sp, qual = Z["mid"], Z["sp"], Z["qual"]
    M = R.label(pd.read_parquet(ART / "a1_moments.parquet")); M = M[M.year.isin(years) & (M.seg == "regular") & (M.t <= K["last_decision_minute"]) & ((M.quiet & ~M.halt) | M.steady)]
    if dates is not None: M = M[M.date.isin(dates)]
    G = {d: g.index.to_numpy() for d, g in P[P.year.isin(years)].groupby("event_date_canonical")}; tau = P.tau_min.to_numpy(); out = []
    cs = {}
    for r in M.itertuples():
        if r.date not in cs: ix = G[r.date]; cs = {r.date: (ix, np.concatenate([np.zeros((len(ix), 1)), np.cumsum(np.asarray(D[ix[0]:ix[-1] + 1]), 1)], 1), mid[ix], sp[ix])}
        ix, C, m, s = cs[r.date]; t = r.t; e = t + 1
        pre = (C[:, t - 10] - C[:, t - 40]) / 30; q = (C[:, t] - C[:, t - 10]) / 10
        ok = (tau[ix] < t - 40) & (ix != r.leader) & (qual[ix] < t) & (pre >= K["name_rule"]["min_pre_dollars_per_min"]) & np.isfinite(m[:, e])
        ok &= s[:, e] / m[:, e] * 1e4 <= K["name_rule"]["max_entry_spread_bp"]; w = np.flatnonzero(ok)
        if not len(w): continue
        o = [r.date, r.year, t, r.pool, r.leader, bool(r.quiet), len(w)]; net, gr = [], []
        for hd in K["holds_min"]:
            x = min(e + hd, K["last_exit_minute"]); f = np.isfinite(m[w, x:720]); j = x + f.argmax(1); bad = ~f.any(1)
            g = m[w, j] / m[w, e] - 1; b = (m[w, j] - s[w, j] / 2 - K["fees_dollars_per_share_round_trip"]) / (m[w, e] + s[w, e] / 2) - 1
            g[bad] = np.nan; b[bad] = np.nan; gr.append(g * 1e4); net.append(b * 1e4)
        a, b = pre[w].argmax(), (q[w] / pre[w]).argmax()
        for arr in (net, gr):
            for v in arr: o += [np.nanmean(v) if np.isfinite(v).any() else np.nan, v[a], v[b]]
        o.append(int(sum(np.isnan(v).sum() for v in gr))); out.append(o)
    cols = "date year t pool leader quiet n_names".split() + [f"{k}_{a}_{h}" for k in ("net", "mid") for h in K["holds_min"] for a in ARMS] + ["no_exit_quote"]
    return pd.DataFrame(out, columns=cols), P, len(M), int(M.quiet.sum())

def stat(x, d, tk, rng):
    if len(x) < 20: return dict(n=len(x))
    a, b = R.boot(x, d, rng), R.boot(x, tk, rng); c = a if a[1] - a[0] > b[1] - b[0] else b
    return dict(n=len(x), dates=len(set(d)), tickers=len(set(tk)), mean=float(x.mean()), lo=float(c[0]), hi=float(c[1]), median=float(np.median(x)), win=float((x > 0).mean()))

def excess(X, col, m, tk, rng, y=None):
    v = X[col].to_numpy(float) if y is None else y; ok = np.isfinite(v); s = (~X.quiet).to_numpy() & ok
    cell = X.t.astype(str) + X.pool; g = pd.Series(v[s]).groupby(cell[s].to_numpy()).agg(["mean", "size"]); g = g[g["size"] >= 10]["mean"]
    k = m & ok & cell.isin(g.index).to_numpy(); return stat(v[k] - cell[k].map(g).to_numpy(), X.date[k].to_numpy(), tk[k], rng)

def analyse(name, years, dates=None):
    X, P, nm, nq = build(years, dates); rng = np.random.default_rng(K["seed"]); tk = P.ticker.reindex(X.leader).to_numpy(); r = dict(config=H, moments=nm, quiet=nq, usable_quiet=int(X.quiet.sum()), no_exit_quote=int(X.no_exit_quote.sum()))
    print("==", name, r); q = X.quiet.to_numpy()
    for pool in ("fading", "hot"):
        m = q & (X.pool == pool).to_numpy()
        for h in K["holds_min"]:
            for a in ARMS:
                for kind in ("net", "mid"):
                    v = X[f"{kind}_{a}_{h}"].to_numpy(float); k = m & np.isfinite(v); r[f"{pool} {a} {h} {kind}"] = stat(v[k], X.date[k].to_numpy(), tk[k], rng)
                r[f"{pool} {a} {h} excess"] = excess(X, f"mid_{a}_{h}", m, tk, rng)
    c = f"mid_basket_{K['primary_hold']}"; m = q & (X.pool == "fading").to_numpy(); y0 = X[c].to_numpy(float)
    for i in range(5):
        y = np.full(len(X), np.nan)
        for ix in X.groupby(["t", "pool"]).indices.values():
            if len(ix) > 1: s = rng.permutation(ix); y[s] = y0[np.roll(s, 1)]
        r[f"null draw {i}"] = excess(X, c, m, tk, rng, y)
    for add in (20, 50, 100): r[f"plus {add} bp"] = excess(X, c, m, tk, rng, y0 + add * q)
    for y in sorted(X.year.unique()): k = m & (X.year == y).to_numpy() & np.isfinite(X.net_basket_30.to_numpy()); r[f"fading basket 30 net {y}"] = stat(X.net_basket_30.to_numpy()[k], X.date[k].to_numpy(), tk[k], rng)
    (ART / f"price_{name}.json").write_text(json.dumps(r, indent=1, default=float)); X[m].assign(ticker=tk[m]).to_parquet(ART / f"price_moments_{name}.parquet")
    for k, v in r.items():
        if isinstance(v, dict): print(f"{k:32s}", f"n={v['n']:4d} {v['mean']:+7.1f} [{v['lo']:+.1f},{v['hi']:+.1f}] med {v['median']:+.1f} win {v['win']:.2f}" if "mean" in v else v)

if __name__ == "__main__":
    t = time.time(); a = sys.argv[1]
    if a == "panel": panel()
    elif a == "dev": P = pd.read_parquet(ART / "names.parquet"); analyse("dev", [2020, 2021, 2022, 2023, 2024], set(P.event_date_canonical[P.dev_group.notna()]))
    else: analyse(a, K["slices"][a])
    print(f"{time.time()-t:.0f}s")
