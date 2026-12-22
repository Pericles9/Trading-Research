"""Leg / pause / resolution study, step 2: the registered read (config/leg_orders.json) from extract.py's tables. Writes results/databento_mbo/leg_orders/results.json.

    python -m research.databento_mbo.leg_orders.analyze"""
import json

import numpy as np
import pandas as pd

from .extract import CFG, OUT, C, VARIANTS

RES = C.REPO / "results" / "databento_mbo" / "leg_orders"
FEATS = list(CFG["features"])
BASE = ["pos", "lheight", "ldur", "spread", "lprice", "tod", "tod2", "nprior"]


def load(raw=None):
    p = pd.read_parquet(OUT / "pauses.parquet") if raw is None else raw
    r = lambda a, b: np.where(b > 0, a / np.where(b > 0, b, 1), np.nan)
    f = pd.DataFrame(index=p.index)
    for s, n in (("b", "bid"), ("a", "ask")):
        f[f"{n}_net"] = r(p[f"p_add_{s}"] - p[f"p_pull_{s}"], p[f"p_add_{s}"] + p[f"p_pull_{s}"])
        f[f"{n}_fill_share"] = r(p[f"p_fill_{s}"], p[f"p_fill_{s}"] + p[f"p_pull_{s}"])
        f[f"{n}_old"] = r(p[f"old_{s}"], p[f"dep_{s}"]); f[f"{n}_big"] = r(p[f"big_{s}"], p[f"dep_{s}"])
    f["take_imb"] = r(p.p_fill_a - p.p_fill_b, p.p_fill_a + p.p_fill_b); f["depth_imb"] = r(p.dep_b - p.dep_a, p.dep_b + p.dep_a); f["hidden_share"] = r(p.p_hid, p.p_prt)
    leg = (p.t_high - p.t_low).clip(lower=1); f["cooling"] = np.log((p.p_msgs + 1) / (p.t_known - 1 - p.t_high) / ((p.l_msgs + 1) / leg))
    dn = p.high - CFG["phases"]["fail_retrace"] * p.height; up = p.high + CFG["phases"]["break_ext"] * p.height
    f["pos"] = (p.mid - dn) / (up - dn); f["lheight"] = np.log(p.height / p.low); f["ldur"] = np.log(leg); f["spread"] = (p.ask - p.bid) / ((p.ask + p.bid) / 2)
    f["lprice"] = np.log(p.mid); f["tod"] = p.t_known / 3600; f["tod2"] = (f.tod - 6) ** 2; f["nprior"] = np.log1p(p.k)
    d = pd.concat([p, f[[c for c in f if c not in p]]], axis=1)
    d["gate"] = (d.spread > 0) & (d.spread <= CFG["gates"]["spread_at_decision_max"]) & (d.p_msgs >= CFG["gates"]["min_msgs_pause"])
    d["half"] = np.where(d.date <= CFG["data"]["discovery"][1], "H1", "H2"); d["first"] = (d.half == "H2") & ~d.ticker.isin(set(d.ticker[d.half == "H1"])); d["y"] = (d.exit == "up").astype(float); d["res"] = d.exit.isin(["up", "down"])
    return d


def scaler(h1, cols):
    """Rank-normalise with the discovery half's ranks; a missing value sits at 0 (the middle)."""
    from scipy.stats import norm
    ref = {c: np.sort(h1[c].dropna().to_numpy()) for c in cols}
    def z(d, c):
        x, s = d[c].to_numpy(float), ref[c]; u = (np.searchsorted(s, x, "left") + np.searchsorted(s, x, "right")) / 2
        return np.where(np.isfinite(x), norm.ppf(np.clip((u + .5) / (s.size + 1), 1e-4, 1 - 1e-4)), 0.0)
    return lambda d, cs: np.column_stack([z(d, c) for c in cs])


def fits(d, z, feats=FEATS, y=None):
    """Coefficient of each feature beside the baseline, one at a time (partialled out), standard errors clustered by ticker."""
    X = np.c_[np.ones(len(d)), z(d, BASE)]; F = z(d, feats); Y = d.y.to_numpy() if y is None else y
    Q, _ = np.linalg.qr(X); Fr = F - Q @ (Q.T @ F); Yr = Y - Q @ (Q.T @ Y); g = pd.factorize(d.ticker)[0]; G = g.max() + 1; out = {}
    for j, c in enumerate(feats):
        x = Fr[:, j]; s = x @ x; b = x @ Yr / s; sc = np.bincount(g, x * (Yr - b * x), G); se = np.sqrt(G / (G - 1) * (sc @ sc)) / s
        out[c] = (b, se)
    return pd.DataFrame(out, index=["b", "se"]).T


def bh(p, q=.10):
    o = np.argsort(p); k = np.flatnonzero(p[o] <= q * (np.arange(p.size) + 1) / p.size); r = np.zeros(p.size, bool); r[o[:k.max() + 1] if k.size else []] = True; return r


def passes(a, b):
    from scipy.stats import norm
    pa = 2 * norm.sf(np.abs(a.b / a.se)); return bh(pa) & (np.sign(a.b) == np.sign(b.b)).to_numpy() & (np.abs(b.b / b.se) > 1.96).to_numpy()


def cboot(d, v, n=1000, seed=CFG["seed"]):
    """95% interval of a mean, whole tickers resampled."""
    g, u = pd.factorize(d.ticker); s = np.bincount(g, v); m = np.bincount(g); r = np.random.default_rng(seed).integers(0, len(u), (n, len(u)))
    return np.quantile(s[r].sum(1) / m[r].sum(1), [.025, .975]).tolist()


def main():
    rng = np.random.default_rng(CFG["seed"]); d = load(); R = {"config": "config/leg_orders.json", "variants": {}}
    for vn in VARIANTS:
        v = d[(d.variant == vn) & d.gate & d.res]; h1, h2 = v[v.half == "H1"], v[v.half == "H2"]; z = scaler(h1, BASE + FEATS); a, b = fits(h1, z), fits(h2, z); ok = passes(a, b); c = fits(h2[h2["first"]], z)
        R["variants"][vn] = {f: dict(h1=a.b[f], h1_se=a.se[f], h2=b.b[f], h2_se=b.se[f], first=c.b[f], first_se=c.se[f], holds=bool(ok[i])) for i, f in enumerate(FEATS)}
        R["variants"][vn]["_n"] = dict(h1=len(h1), h2=len(h2), first=int(h2["first"].sum()), h1_tickers=h1.ticker.nunique(), h2_tickers=h2.ticker.nunique(), up_h1=h1.y.mean(), up_h2=h2.y.mean())
        if vn != "base":
            continue
        # counts, controls, halts, money
        w = d[d.variant == vn]; R["counts"] = {"pauses": len(w), "event_days": int(w.groupby(["ticker", "date"]).ngroups), "tickers": w.ticker.nunique(), "exits_all": w.exit.value_counts().to_dict(), "gate_spread_fail": int((w.spread > .03).sum()), "gate_msgs_fail": int((w.p_msgs < 30).sum()), "gated": int(w.gate.sum()), "exits_gated": w[w.gate].exit.value_counts().to_dict()}
        cnt, sb = [], []
        for _ in range(200):                                                     # outcome shuffled inside each event-day
            s = []
            for h in (h1, h2):
                g = h.groupby(["ticker", "date"]).ngroup().to_numpy(); o0 = np.argsort(g, kind="stable"); o1 = np.lexsort((rng.random(len(h)), g)); y = np.empty(len(h)); y[o0] = h.y.to_numpy()[o1]; s.append(fits(h, z, y=y))
            cnt.append(int(passes(*s).sum())); sb.append([x.b.to_numpy() for x in s])
        R["shuffle"] = {"runs": 200, "mean": float(np.mean(cnt)), "max": int(max(cnt)), "share_any": float(np.mean(np.array(cnt) > 0))}
        # added after the read, because the shuffle was not clean: it keeps differences BETWEEN event-days. Per feature: what the shuffle alone gives, and how often it is as far from
        # its own mean as the real one; the same fit within event-days only; and with the position entered as 20 steps instead of a straight line.
        sb = np.array(sb); R["after"] = {}
        steps = lambda h: np.eye(20)[np.clip((h.pos.to_numpy() * 20).astype(int), 0, 19)][:, 1:]
        def alt(h, kind):
            X = np.c_[np.ones(len(h)), z(h, BASE)]; X = np.c_[X, steps(h)] if kind == "steps" else X; F = z(h, FEATS); Y = h.y.to_numpy()[:, None]; g = pd.factorize(h.ticker)[0]
            if kind == "within":
                e = h.groupby(["ticker", "date"]).ngroup().to_numpy(); n = np.bincount(e); dm = lambda M: M - np.column_stack([np.bincount(e, M[:, j]) / n for j in range(M.shape[1])])[e]; X, F, Y = dm(X[:, 1:]), dm(F), dm(Y)
            pr = lambda M: M - X @ np.linalg.lstsq(X, M, rcond=None)[0]; F, Y = pr(F), pr(Y)[:, 0]; out = []
            for j in range(F.shape[1]):
                x = F[:, j]; q = x @ x; b = x @ Y / q; sc = np.bincount(g, x * (Y - b * x)); out.append((float(b), float(np.sqrt(sc @ sc) / q)))
            return out
        al = {k: [alt(h, k) for h in (h1, h2)] for k in ("steps", "within")}
        for i, f in enumerate(FEATS):
            R["after"][f] = {"shuffle_mean": sb[:, :, i].mean(0).tolist(), "p_vs_shuffle": [float((1 + (np.abs(sb[:, k, i] - sb[:, k, i].mean()) >= abs([a, b][k].b[f] - sb[:, k, i].mean())).sum()) / 201) for k in (0, 1)], **{k: [v[0][i], v[1][i]] for k, v in al.items()}}
        pl = []
        for h in (h1, h2):                                                       # a feature worth 3 points per s.d.: slope b of y on x with x = y*c + noise
            y = h.y.to_numpy(); c0 = .03 / y.var(); q = h.copy(); q["plant"] = c0 * (y - y.mean()) + rng.normal(0, np.sqrt(max(1 - c0 ** 2 * y.var(), .1)), len(y)); pl.append(q)
        zp = scaler(pl[0], BASE + ["plant"]); R["planted"] = [fits(q, zp, ["plant"]).loc["plant"].tolist() for q in pl]
        nh = [h[h.gap < CFG["controls"].get("halt_s", 240)] for h in (h1, h2)]; fh = [fits(h, z) for h in nh]; R["no_halt"] = {"n": [len(x) for x in nh], **{f: [fh[0].b[f], fh[1].b[f], fh[1].se[f]] for f in FEATS}}
        # score fitted on H1 only: baseline alone, and with the 12
        for nm, cols in (("base", BASE), ("base+orders", BASE + FEATS)):
            X1, X2 = (np.c_[np.ones(len(h)), z(h, cols)] for h in (h1, h2)); co = np.linalg.lstsq(X1, h1.y, rcond=None)[0]; s1, s2 = X1 @ co, X2 @ co
            from scipy.stats import rankdata
            auc = lambda s, y: float((rankdata(s)[y == 1].sum() - (y == 1).sum() * ((y == 1).sum() + 1) / 2) / ((y == 1).sum() * (y == 0).sum()))
            qs = pd.qcut(s2, 5, labels=False); R.setdefault("score", {})[nm] = dict(auc_h1=auc(s1, h1.y.to_numpy()), auc_h2=auc(s2, h2.y.to_numpy()), up_by_fifth=[[float(h2.y[qs == k].mean()), int((qs == k).sum())] for k in range(5)])
            g = d[(d.variant == vn) & d.gate & (d.exit != "open") & (d.half == "H2") & (d.buy > 0) & (d.sell > 0)]; s = np.c_[np.ones(len(g)), z(g, cols)] @ co; net = ((g.sell / g.buy - 1) * 1e4).to_numpy(); t = s >= np.quantile(s1, .8)
            R["score"][nm]["money_h2_top_fifth"] = dict(mean_bp=float(net[t].mean()), ci=cboot(g[t], net[t]), median_bp=float(np.median(net[t])), n=int(t.sum()), tickers=int(g[t].ticker.nunique()))
        for hh in ("H1", "H2"):
            g = d[(d.variant == vn) & d.gate & (d.exit != "open") & (d.half == hh) & (d.buy > 0) & (d.sell > 0)]; net = ((g.sell / g.buy - 1) * 1e4).to_numpy(); R[f"money_{hh}_every_pause"] = dict(mean_bp=float(net.mean()), ci=cboot(g, net), median_bp=float(np.median(net)), n=len(g), tickers=int(g.ticker.nunique()), median_spread_bp=float(g.spread.median() * 1e4))
    RES.mkdir(parents=True, exist_ok=True); json.dump(R, open(RES / "results.json", "w"), indent=1, default=float)
    print(json.dumps(R["counts"], default=float)); print({k: R[k] for k in ("shuffle", "planted", "score", "money_H1_every_pause", "money_H2_every_pause")})
    for vn in VARIANTS:
        print("\n", vn, R["variants"][vn]["_n"]); print(pd.DataFrame({f: R["variants"][vn][f] for f in FEATS}).T.astype({"holds": bool}).to_string(float_format=lambda x: f"{x:+.4f}"))
    print("no halt", R["no_halt"])
    print(pd.DataFrame({f: {"sh_h1": v["shuffle_mean"][0], "sh_h2": v["shuffle_mean"][1], "p1": v["p_vs_shuffle"][0], "p2": v["p_vs_shuffle"][1], **{f"{k}{h + 1}": v[k][h][0] for k in ("steps", "within") for h in (0, 1)}, **{f"t_{k}{h + 1}": v[k][h][0] / v[k][h][1] for k in ("steps", "within") for h in (0, 1)}} for f, v in R["after"].items()}).T.to_string(float_format=lambda x: f"{x:+.4f}"))
    # the random list for the Terminal's "Call the pause": gated, resolved, at least 100 messages in the pause and 20 s left to run, one per event-day
    w = d[(d.variant == "base") & d.gate & d.res & (d.p_msgs >= 100) & (d.t_end - d.t_known >= 20)].sample(frac=1, random_state=CFG["seed"]).drop_duplicates(["ticker", "date"]).head(300)
    P = [dict(id=f"{r.ticker}_{r.date}_{int(r.k)}", ticker=r.ticker, date=r.date, t_low=r.t_low * 1000, t_high=r.t_high * 1000, t_known=r.t_known * 1000, high=round(r.high, 5), up_at=round(r.high + .1 * r.height, 5), down_at=round(r.high - .5 * r.height, 5), exit=r.exit, t_end=r.t_end * 1000) for r in w.itertuples()]
    json.dump({"note": "300 random 2023 pauses, one per event-day; seed in config/leg_orders.json", "pauses": P}, open(RES / "pauses.json", "w"), indent=0); print("list", len(P), np.mean([x["exit"] == "up" for x in P]))


if __name__ == "__main__":
    main()
