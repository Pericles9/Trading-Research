"""Does volume rotate between the day's scanner names? Config: config/volume_rotation.json.
usage: run.py panel | run.py dev | run.py full"""
import sys, json, hashlib, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT.parents[2] if ROOT.parent.name == "worktrees" else ROOT
RAW = (ROOT / "config/volume_rotation.json").read_bytes()
C = json.loads(RAW); HASH = hashlib.sha256(RAW).hexdigest()[:12]
ART = ROOT / "results/volume_rotation/artifacts"
POP = MAIN / "results/attention_excursion/b2/artifacts/t0_population.parquet"
PRE, Q, AFT = C["pre_min"], C["quiet_min"], C["after_min"]


def panel():
    import duckdb
    c = duckdb.connect(r"E:\Trading Research\data\duckdb\main.duckdb", read_only=True)
    p = pd.read_parquet(POP)
    n0 = len(p)
    p = p[(p.year < 2025) & p.tau_available & ~p.early_close_day].copy()
    p = p.sort_values(["event_date_canonical", "ticker"]).drop_duplicates(["event_date_canonical", "ticker"]).reset_index(drop=True)
    p["row"] = np.arange(len(p)); p["d"] = pd.to_datetime(p.event_date_canonical).dt.date
    k = p[["row", "ticker", "d"]]; c.register("k", k)
    r = c.sql("""select k.row as r, b.minute_index as m, sum(b.volume::double*b.vwap) as usd from event_minute_bars_v2 b
      join k on b.ticker=k.ticker and b.event_date_canonical=k.d::date where b.session_offset=0 and b.minute_index between 0 and 959 group by 1,2""").fetchnumpy()
    D = np.zeros((len(p), 960), np.float64); D[r["r"].astype(int), r["m"].astype(int)] = np.nan_to_num(np.asarray(r["usd"], float))
    np.save(ART / "dollars.npy", D)
    p["tau_min"] = np.floor(p.sec_from_0400 / 60).astype(int)
    p[["ticker", "event_date_canonical", "year", "tau_min", "is_first_seen_ticker", "dev_group"]].to_parquet(ART / "names.parquet")
    print("population", n0, "kept", len(p), "dates", p.event_date_canonical.nunique(), "no bars", int((D.sum(1) == 0).sum()))


def moments(P, D):
    """One row per (date, grid minute) with a leader and at least one other live name; causal inputs, windows inside one segment."""
    cs = np.concatenate([np.zeros((len(D), 1)), np.cumsum(D, 1)], 1)
    rate = lambda idx, a, b: (cs[idx, b] - cs[idx, a]) / (b - a)
    rows, prof = [], []
    for date, g in P.groupby("event_date_canonical", sort=True):
        idx = g.index.to_numpy(); tau = g.tau_min.to_numpy(); yr = int(g.year.iloc[0])
        for seg, (s0, s1) in C["segments_minute_index"].items():
            peak = 0.0
            for t in range(s0 + PRE + Q + (-(s0 + PRE + Q)) % C["grid_step_min"], s1 - AFT + 1, C["grid_step_min"]):
                live = idx[tau < t - Q - PRE]
                if len(live) < 2: continue
                pre = rate(live, t - Q - PRE, t - Q); pool = pre.sum()
                heat = pool / peak if peak > 0 else np.nan
                peak = max(peak, pool)
                a = int(pre.argmax()); o = np.delete(np.arange(len(live)), a)
                if pre[a] < C["leader"]["min_dollars_per_min"] or pre[o].sum() < C["others_min_dollars_per_min"]: continue
                qr, w, f = rate(live, t - Q, t), rate(live, t - Q, t + AFT), rate(live, t, t + AFT)
                z = D[live[a], t - Q:t] == 0; run = best = 0
                for v in z: run = run + 1 if v else 0; best = max(best, run)
                wk = (w[o] >= C["wake"]["ratio_min"] * np.maximum(pre[o], 1)) & (w[o] >= C["wake"]["min_dollars_per_min"])
                liq = pre >= 500; zz = np.log((qr[liq] + 50) / (pre[liq] + 50))
                rows.append((date, yr, seg, t, len(live), live[a], pre[a], qr[a], f[a], w[a], pre[o].sum(), w[o].sum(), wk.any(), best, heat,
                             zz.sum(), (zz ** 2).sum(), len(zz)))
                e = min(s1, t + C["profile_after_min"]); lo = t - Q - PRE; b = np.full(20, np.nan)
                ob = D[live[o], lo:e].sum(0); nb = len(ob) // 5; b[:nb] = ob[:nb * 5].reshape(nb, 5).mean(1); prof.append(b)
    M = pd.DataFrame(rows, columns="date year seg t n_live leader a_pre a_q a_after a_w o_pre o_w wake zero_run heat zsum zsq zn".split())
    return M, np.array(prof)


def label(M):
    M["ratio"] = M.a_q / M.a_pre
    M["y"] = np.log((M.o_w + 50) / (M.o_pre + 50))
    M["halt"] = M.zero_run >= C["halt_like_zero_minutes"]
    M["steady"] = M.ratio.between(*C["steady_ratio"])
    q = (M.ratio <= C["quiet_ratio_max"]).to_numpy(); keep = np.zeros(len(M), bool); last = {}
    for i in np.flatnonzero(q):
        k = (M.date.iat[i], M.leader.iat[i], M.seg.iat[i])
        if M.t.iat[i] - last.get(k, -9999) >= C["quiet_dedupe_min"]: keep[i] = True; last[k] = M.t.iat[i]
    M["quiet"] = keep
    band = np.select([M.n_live <= b[1] for b in C["live_bands"]], range(len(C["live_bands"])))
    M["band"] = band; M["cell"] = M.year * 10000 + (M.t // 30) * 10 + band
    M["clock"] = ""
    for k, (a, b) in C["regimes"]["clock_bins_minute_index"].items(): M.loc[M.t.between(a, b - 1), "clock"] = k
    M["pool"] = np.where(M.heat >= .5, "hot", np.where(M.heat < .5, "fading", "first"))
    return M


def boot(x, cl, rng):
    code, _ = pd.factorize(cl); k = code.max() + 1
    s = np.bincount(code, x, k); n = np.bincount(code, minlength=k); R = C["bootstrap_reps"]
    W = rng.multinomial(k, np.ones(k) / k, R)
    return np.percentile(W @ s / np.maximum(W @ n, 1), [2.5, 97.5])


def effect(M, mask, tick, rng, col="y", y=None, ctrl=None):
    """Quiet minus steady in the same cell. Controls come from the whole match cell unless ctrl narrows them."""
    v = M[col].to_numpy(float) if y is None else y
    st = M.steady & (True if ctrl is None else ctrl)
    g = pd.Series(v[st]).groupby(M.cell[st].to_numpy()).agg(["mean", "size"]); g = g[g["size"] >= C["min_controls_per_cell"]]["mean"]
    m = mask & M.cell.isin(g.index); x = v[m] - M.cell[m].map(g).to_numpy()
    if len(x) < 20: return dict(n=int(len(x)))
    a, b = boot(x, M.date[m].to_numpy(), rng), boot(x, tick[m], rng); ci = a if a[1] - a[0] > b[1] - b[0] else b
    return dict(n=int(len(x)), dates=int(M.date[m].nunique()), tickers=int(len(set(tick[m]))), mean=float(x.mean()), lo=float(ci[0]), hi=float(ci[1]),
                median=float(np.median(x)), raw_quiet=float(v[m].mean()), dropped=int(mask.sum() - m.sum()))


def analyse(dev):
    t0 = time.time(); P = pd.read_parquet(ART / "names.parquet"); D = np.load(ART / "dollars.npy", mmap_mode="r"); D = np.asarray(D)
    if dev:
        dd = P.event_date_canonical[P.dev_group.notna()].unique(); P = P[P.event_date_canonical.isin(dd)]
    M, prof = moments(P, D); M = label(M); rng = np.random.default_rng(C["seed"])
    tick = P.ticker.reindex(M.leader).to_numpy(); first = P.is_first_seen_ticker.reindex(M.leader).to_numpy().astype(bool)
    out = dict(config_hash=HASH, dev=dev, moments=len(M), dates=int(M.date.nunique()), steady=int(M.steady.sum()), slices={})
    sl = {"A": M.year.isin(C["slices"]["A"]), "B": M.year.isin(C["slices"]["B"])}
    if dev: sl = {"all": M.year > 0}
    # null: outcome of others borrowed from another date, same year and minute
    yn = np.full(len(M), np.nan)
    for _, ix in M.groupby(["year", "t"]).indices.items():
        if len(ix) > 1: s = rng.permutation(ix); yn[s] = M.y.to_numpy()[np.roll(s, 1)]
    cz = M.groupby("cell").apply(lambda g: g.zsum.sum() / g.zn.sum(), include_groups=False)
    mu = M.cell.map(cz).to_numpy(); S = M.zsum - M.zn * mu; SQ = M.zsq - 2 * mu * M.zsum + M.zn * mu ** 2
    for k, s in sl.items():
        q = s & M.quiet & ~M.halt; r = {}
        r["primary"] = effect(M, q, tick, rng); r["wake"] = effect(M, q, tick, rng, "wake")
        r["halt_like"] = effect(M, s & M.quiet & M.halt, tick, rng); r["halt_like_wake"] = effect(M, s & M.quiet & M.halt, tick, rng, "wake")
        r["first_seen_leader"] = effect(M, q & first, tick, rng)
        for y in sorted(M.year[s].unique()): r[f"year {y}"] = effect(M, q & (M.year == y), tick, rng)
        for col, vals in [("clock", list(C["regimes"]["clock_bins_minute_index"])), ("pool", ["hot", "fading"]), ("band", [0, 1, 2])]:
            for v in vals:
                h = M[col] == v
                r[f"{col} {v}"] = effect(M, q & h, tick, rng, ctrl=h); r[f"{col} {v} | wake"] = effect(M, q & h, tick, rng, "wake", ctrl=h)
        ok = np.isfinite(yn); r["null_other_date"] = effect(M, q & ok, tick, rng, y=np.where(ok, yn, 0.), ctrl=pd.Series(ok, M.index))
        for share in C["controls"]["injected_shares"]:
            add = np.where(M.quiet, share * np.maximum(M.a_pre - M.a_w, 0), 0)
            r[f"inject {share}"] = effect(M, q, tick, rng, y=np.log((M.o_w + add + 50) / (M.o_pre + 50)).to_numpy())
        # fate of a quiet leader
        back = M.a_after >= C["wake"]["leader_back_ratio"] * M.a_pre
        r["fate"] = dict(n=int(q.sum()), leader_back=float(back[q].mean()), other_wakes=float((M.wake & ~back)[q].mean()), neither=float((~M.wake & ~back)[q].mean()))
        r["corr"] = {}
        for nm, h in [("all", s)] + [(f"{c} {v}", s & (M[c] == v)) for c, vs in [("clock", list(C["regimes"]["clock_bins_minute_index"])), ("pool", ["hot", "fading"])] for v in vs]:
            m = h & (M.zn >= 2); num = (S[m] ** 2 - SQ[m]); pr = M.zn[m] * (M.zn[m] - 1); w = SQ[m].sum() / M.zn[m].sum()
            if m.sum() < 20: continue
            r["corr"][nm] = dict(moments=int(m.sum()), corr=float(num.sum() / pr.sum() / w), corr_equal_moment=float((num / pr).mean() / (SQ[m] / M.zn[m]).mean()))
        # time profile of others, quiet minus steady, 5-minute bins
        L = np.log((prof + 50) / (M.o_pre.to_numpy()[:, None] + 50)); st = (M.steady & s).to_numpy(); pf = []
        for j in range(20):
            f = np.isfinite(L[:, j]); g = pd.Series(L[st & f, j]).groupby(M.cell[st & f].to_numpy()).mean(); x = L[q & f, j] - M.cell[q & f].map(g).to_numpy(); x = x[np.isfinite(x)]
            pf.append((5 * j - PRE - Q, len(x), float(x.mean()) if len(x) else None))
        r["profile"] = pf; out["slices"][k] = r
    nm = "dev" if dev else "full"; (ART / f"summary_{nm}.json").write_text(json.dumps(out, indent=1, default=float))
    if not dev: M.assign(ticker=tick).to_parquet(ART / "moments.parquet")
    print(HASH, "moments", len(M), "dates", out["dates"], "steady", out["steady"], f"{time.time()-t0:.0f}s")
    for k, r in out["slices"].items():
        print("==", k)
        for n, v in r.items():
            if isinstance(v, dict) and "mean" in v: print(f"{n:28s} n={v['n']:5d} d={v['dates']:4d} tk={v['tickers']:4d} {v['mean']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}] med {v['median']:+.3f} raw {v['raw_quiet']:+.3f} drop {v['dropped']}")
            else: print(n, v)


if __name__ == "__main__":
    {"panel": panel, "dev": lambda: analyse(True), "full": lambda: analyse(False)}[sys.argv[1]]()
