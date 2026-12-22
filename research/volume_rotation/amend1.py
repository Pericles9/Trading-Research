"""Amendment 1 (written AFTER the registered run was read, because its null control failed in 2023-24: -0.067 [-0.094,-0.039]).
Change: controls come from the same year, the same exact 5-minute clock slot and the same live-count band (was: 30-minute bin).
Added: smaller injected shares (detection limit), a match that also holds the pool's heat fixed, and an EXPLORATORY day-level pool test.
usage: amend1.py moments | amend1.py A | amend1.py B | amend1.py pool"""
import sys, json, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
import run as R
ART, C = R.ART, R.C

def _year(y):
    P = pd.read_parquet(ART / "names.parquet"); D = np.load(ART / "dollars.npy", mmap_mode="r")
    P = P[P.year == y]; ix = P.index.to_numpy(); sub = np.asarray(D[ix.min():ix.max() + 1]); P = P.set_axis(ix - ix.min())
    M, pr = R.moments(P, sub); M["leader"] += ix.min(); return M, pr

def moments():
    with ProcessPoolExecutor(5) as ex: res = list(ex.map(_year, range(2020, 2025)))
    M = pd.concat([r[0] for r in res], ignore_index=True); M.to_parquet(ART / "a1_moments.parquet"); np.save(ART / "a1_profile.npy", np.concatenate([r[1] for r in res])); print("moments", len(M))

def load(k):
    M = R.label(pd.read_parquet(ART / "a1_moments.parquet")); prof = np.load(ART / "a1_profile.npy")
    s = M.year.isin(C["slices"][k]).to_numpy(); M, prof = M[s].reset_index(drop=True), prof[s]
    M["cell30"] = M.cell; M["cell"] = M.year * 100000 + M.t * 10 + M.band
    return M, prof

def sl(k):
    M, prof = load(k); P = pd.read_parquet(ART / "names.parquet"); rng = np.random.default_rng(C["seed"])
    tick = P.ticker.reindex(M.leader).to_numpy(); first = P.is_first_seen_ticker.reindex(M.leader).to_numpy().astype(bool)
    q = M.quiet & ~M.halt; r = {}; E = lambda m, *a, **kw: R.effect(M, m, tick, rng, *a, **kw)
    r["primary"] = E(q); r["wake"] = E(q, "wake"); r["halt_like"] = E(M.quiet & M.halt); r["first_seen_leader"] = E(q & first)
    for y in sorted(M.year.unique()): r[f"year {y}"] = E(q & (M.year == y))
    for col, vals in [("clock", list(C["regimes"]["clock_bins_minute_index"])), ("pool", ["hot", "fading"]), ("band", [0, 1, 2])]:
        for v in vals: r[f"{col} {v}"] = E(q & (M[col] == v)); r[f"{col} {v} | wake"] = E(q & (M[col] == v), "wake")
    keep = M.cell.copy(); M["cell"] = keep * 10 + M.pool.map({"hot": 1, "fading": 2, "first": 3}); r["heat also matched"] = E(q); M["cell"] = keep
    for i in range(5):   # null on several draws: others borrowed from another date, same year and minute
        yn = np.full(len(M), np.nan); y0 = M.y.to_numpy()
        for ix in M.groupby(["year", "t"]).indices.values():
            if len(ix) > 1: s = rng.permutation(ix); yn[s] = y0[np.roll(s, 1)]
        ok = np.isfinite(yn); r[f"null draw {i}"] = E(q & ok, y=np.where(ok, yn, 0.), ctrl=pd.Series(ok))
    for sh in [.01, .02, .05, .1]:
        add = np.where(M.quiet, sh * np.maximum(M.a_pre - M.a_w, 0), 0); r[f"inject {sh}"] = E(q, y=np.log((M.o_w + add + 50) / (M.o_pre + 50)).to_numpy())
    L = np.log((prof + 50) / (M.o_pre.to_numpy()[:, None] + 50)); pf = []
    for j in range(20):
        f = np.isfinite(L[:, j]); e = R.effect(M, q & f, tick, rng, y=np.where(f, L[:, j], 0.), ctrl=pd.Series(f)); pf.append((5 * j - 40, e))
    r["profile"] = pf
    ratio = (M.a_w / M.a_pre)[q]; r["scale"] = dict(leader_rate_after_over_before_median=float(ratio.median()), others_pre_over_leader_pre_median=float((M.o_pre / M.a_pre)[q].median()))
    (ART / f"a1_summary_{k}.json").write_text(json.dumps(r, indent=1, default=float))
    e = M.cell.map(pd.Series(M.y[M.steady]).groupby(M.cell[M.steady]).mean()); pd.DataFrame(dict(excess=(M.y - e)[q], clock=M.clock[q], date=M.date[q], ticker=tick[q])).to_parquet(ART / f"a1_excess_{k}.parquet")
    print("==", k)
    for n, v in r.items():
        if isinstance(v, dict) and "mean" in v: print(f"{n:28s} n={v['n']:5d} {v['mean']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}] med {v['median']:+.3f} drop {v['dropped']}")
        elif n != "profile": print(n, v)

def pool():
    """EXPLORATORY. Regular-hours dollars per name (from its crossing on; crossed by 11:00) against how many such names the day had.
    slope -1 = a fixed pool being split; 0 = each name brings its own volume. Year means removed."""
    P = pd.read_parquet(ART / "names.parquet"); D = np.load(ART / "dollars.npy", mmap_mode="r"); rng = np.random.default_rng(C["seed"]); out = {}
    P["usd"] = np.asarray(D[:, 420:720]).sum(1); P = P[(P.tau_min < 420) & (P.usd > 0)]
    g = P.assign(l=np.log(P.usd)).groupby("event_date_canonical").agg(year=("year", "first"), n=("l", "size"), per=("l", "mean"), tot=("usd", "sum"), top=("usd", "max")).reset_index()
    def slope(x, y, yr):
        x = x - pd.Series(x).groupby(yr).transform("mean").to_numpy(); y = y - pd.Series(y).groupby(yr).transform("mean").to_numpy(); return (x * y).sum() / (x * x).sum()
    for k, ys in C["slices"].items():
        h = g[g.year.isin(ys)]; x, yr = np.log(h.n.to_numpy(float)), h.year.to_numpy(); o = dict(days=len(h), names=int(h.n.sum()))
        # shuffle: same day sizes, names dealt at random within the year -> what "own volume" looks like for the total
        Z = P[P.year.isin(ys)]; sh = []
        for _ in range(200):
            u = Z.groupby("year").usd.transform(lambda s: rng.permutation(s.to_numpy())); sh.append(slope(x, np.log(u.groupby(Z.event_date_canonical).sum().reindex(h.event_date_canonical).to_numpy()), yr))
        for nm, y in [("per_name", h.per.to_numpy()), ("total", np.log(h.tot.to_numpy())), ("top_name", np.log(h.top.to_numpy()))]:
            bs = [slope(x[i], y[i], yr[i]) for i in rng.integers(0, len(h), (1000, len(h)))]; o[nm] = [slope(x, y, yr), *np.percentile(bs, [2.5, 97.5])]
        o["total_if_own_volume"] = [float(np.mean(sh)), *np.percentile(sh, [2.5, 97.5])]; out[k] = o; print(k, o)
    (ART / "a1_pool.json").write_text(json.dumps(out, indent=1, default=float))

if __name__ == "__main__":
    t = time.time(); a = sys.argv[1]; {"moments": moments, "pool": pool}.get(a, lambda: sl(a))(); print(f"{time.time()-t:.0f}s")
