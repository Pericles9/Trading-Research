"""When and where order imbalance predicts, step 2: the registered reads (config/imbalance_when_where.json) from extract.py's rows.
Writes results/databento_mbo/imbalance/{results.json,cells.csv,cells.parquet,pays.parquet}.

    python -m research.databento_mbo.imbalance.analyze"""
import itertools
import json
from concurrent.futures import ThreadPoolExecutor

import numba as nb
import numpy as np
import pandas as pd
from scipy.stats import norm, rankdata

from .extract import CFG, HZ, OUT, C

RES = C.REPO / "results" / "databento_mbo" / "imbalance"
SIG = list(CFG["signals"]); K = CFG["conditions"]; NB = 1000
AX = {"spread": ("spread", K["spread_bp"]), "price": ("mid", K["price"]), "time": ("s", [h * 3600 for h in K["tod_h_after_0400"]]), "phase": ("phase", [0, 1, 2, 3, 4]), "traded": ("usd60", K["fills60_usd"]), "below_high": ("off_high", json.loads(K["from_high_pct"].split(": ")[1]))}
LAB = {"spread": ["under 25 bp", "25-50 bp", "50-100 bp", "100-200 bp", "over 200 bp"], "price": ["under $1", "$1-3", "$3-10", "over $10"], "time": ["08:00-09:30", "09:30-10:00", "10:00-11:30", "11:30-14:00", "14:00-16:00"],
       "phase": ["no leg", "leg up", "pause", "pullback"], "traded": ["under $2k", "$2-10k", "$10-50k", "over $50k"], "below_high": ["within 1%", "1-5%", "5-15%", "over 15%"]}


def side(x):
    """+1 strong buying, -1 strong selling, 0 the middle, 9 undefined."""
    return np.where(np.isnan(x), 9, np.where(x > .6, 1, np.where(x <= -.6, -1, 0))).astype(np.int8)


@nb.njit(nogil=True, cache=True)
def _sums(g, cell, v, T, n):
    c = np.zeros((T, n)); s = np.zeros((T, n))
    for i in range(g.size):
        k = cell[i]
        if k >= 0 and np.isfinite(v[i]):
            c[g[i], k] += 1; s[g[i], k] += v[i]
    return c, s


class Boot:
    """Means per cell with whole tickers resampled: `cell` in 0..n-1 (or -1 = not in any), one ratio of sums per draw."""
    def __init__(self, tick, seed=CFG["seed"]):
        u, self.g = np.unique(tick, return_inverse=True); self.T = len(u); r = np.random.default_rng(seed)
        self.w = np.stack([np.bincount(r.integers(0, self.T, self.T), minlength=self.T) for _ in range(NB)]).astype(np.float32)

    def sums(self, cell, n, v):
        return _sums(self.g, cell.astype(np.int64), v.astype(np.float64), self.T, n)

    def mean(self, cell, n, v):
        c, s = self.sums(cell, n, v)
        with np.errstate(invalid="ignore", divide="ignore"):
            return s.sum(0) / c.sum(0), (self.w @ s) / (self.w @ c), c.sum(0), (c > 0).sum(0)


def bh(p, q):
    p = np.where(np.isfinite(p), p, 1.0); o = np.argsort(p); k = np.flatnonzero(p[o] <= q * (np.arange(p.size) + 1) / p.size); r = np.zeros(p.size, bool)
    if k.size:
        r[o[:k.max() + 1]] = True
    return r


def codes(d):
    c = {a: np.clip(np.digitize(d[col].to_numpy(), e[1:-1], right=a != "time" and a != "phase"), 0, len(e) - 2) for a, (col, e) in AX.items()}
    one = [("all", "all", np.zeros(len(d), int), 1, ["all"])] + [(a, a, c[a], len(LAB[a]), LAB[a]) for a in AX]
    two = [(a, b, c[a] * len(LAB[b]) + c[b], len(LAB[a]) * len(LAB[b]), [f"{x} | {y}" for x in LAB[a] for y in LAB[b]]) for a, b in itertools.combinations(AX, 2)]
    return one, two


def contrast(D, prefix="", out="mid", hz=HZ, sigs=SIG, one_only=False, keep=None, add=None):
    """Read 1: strong buying minus strong selling, per cell, in the discovery half, the replication half and the replication's first-seen tickers."""
    R = {}
    for nm, (d, B, one) in D.items():
        rows = []
        for sg in sigs:
            sd = side(d[prefix + sg].to_numpy()); sd = np.where(keep(d), sd, 9) if keep else sd
            for ax, _, code, n, lab in (one[:1] if one_only else one):
                for h in hz:
                    v = d[f"{out}{h}"].to_numpy().astype(np.float64); v = v + add * (sd == 1) if add else v
                    cell = np.where(np.abs(sd) == 1, code * 2 + (sd == 1), -1); m, b, c, t = B.mean(cell, 2 * n, v); m, c, t = m.reshape(n, 2), c.reshape(n, 2), t.reshape(n, 2); b = b.reshape(NB, n, 2); df = b[:, :, 1] - b[:, :, 0]
                    for k in range(n):
                        rows.append((sg, ax, lab[k], h, m[k, 1] - m[k, 0], np.nanstd(df[:, k]), *np.nanquantile(df[:, k], [.025, .975]), m[k, 1], m[k, 0], c[k].min(), t[k].min()))
        R[nm] = pd.DataFrame(rows, columns=["signal", "axis", "cell", "h", "diff", "se", "lo", "hi", "buy", "sell", "n", "tickers"]).set_index(["signal", "axis", "cell", "h"])
    X = pd.concat(R, axis=1); X.columns = [f"{a}_{b}" for a, b in X.columns]
    big = (X.H1_n >= 300) & (X.H1_tickers >= 30) & (X.H2_n >= 300) & (X.H2_tickers >= 30); X = X[big].copy()
    X["found"] = bh(2 * norm.sf(np.abs(X.H1_diff / X.H1_se)), .05); X["holds"] = X.found & (np.sign(X.H1_diff) == np.sign(X.H2_diff)) & ((X.H2_lo > 0) | (X.H2_hi < 0))
    return X


def pays(D):
    """Read 2: 'enter' and 'hold' in the strong bins, one-way and two-way cells."""
    R = {}
    for nm in ("H1", "H2", "first"):
        d, B, one, two = D[nm]; rows = []
        vals = {(o, h): d[f"{o}{h}"].to_numpy().astype(np.float64) for o in ("enter", "hold") for h in HZ}
        def run(sg):
            out = []; sd = side(d[sg].to_numpy())
            for a, b, code, n, lab in one + two:
                cell = np.where(np.abs(sd) == 1, code * 2 + (sd == 1), -1)
                for (o, h), v in vals.items():
                    m, bt, c, t = B.mean(cell, 2 * n, v); se = np.nanstd(bt, 0); q = np.nanquantile(bt, [.025, .975], 0)
                    out.append(pd.DataFrame(dict(signal=sg, ax=f"{a} x {b}" if a != b else a, cell=np.repeat(lab, 2), side=np.tile([-1, 1], n), out=o, h=h, mean=m, se=se, lo=q[0], hi=q[1], n=c, tickers=t)))
            return out
        with ThreadPoolExecutor(6) as ex:
            rows = [f for r in ex.map(run, SIG) for f in r]
        R[nm] = pd.concat(rows).set_index(["signal", "ax", "cell", "side", "out", "h"])
    X = pd.concat(R, axis=1); X.columns = [f"{a}_{b}" for a, b in X.columns]
    X = X[(X.H1_n >= 300) & (X.H1_tickers >= 30)].copy(); z = (X.H1_mean / X.H1_se).to_numpy(); o = X.index.get_level_values("out"); s = X.index.get_level_values("side")
    X["kind"] = np.where(o == "enter", "enter", np.where(s == -1, "exit", "wait")); X["found"] = False
    for k, p in (("enter", norm.sf(z)), ("exit", norm.cdf(z)), ("wait", norm.sf(z))):
        w = (X.kind == k).to_numpy(); X.loc[w, "found"] = bh(p[w], .05)
    good = np.where(X.kind == "exit", X.H2_hi < 0, X.H2_lo > 0); X["holds"] = X.found & good & (X.H2_n >= 300) & (X.H2_tickers >= 30)
    return X


def start(D):
    """Read 3a: chance a leg is confirmed within 300 s, strong buying against strong selling, inside 1-point steps of the run-up already made."""
    o = {}
    d0 = D["H1"][0]; q = (d0.phase != 1).to_numpy(); wt = np.bincount(np.clip(np.floor(d0.runup[q].fillna(0)), 0, 4).astype(int), minlength=5) / q.sum()
    for nm in ("H1", "H2", "first"):
        d, B = D[nm][:2]; free = (d.phase != 1).to_numpy(); st = np.clip(np.floor(np.nan_to_num(d.runup.to_numpy())), 0, 4).astype(int); y = (d.leg_in <= 300).to_numpy().astype(float)
        for sg in SIG:
            sd = side(d[sg].to_numpy()); m, b, c, t = B.mean(np.where(free & (np.abs(sd) == 1), st * 2 + (sd == 1), -1), 10, y); f = lambda x: (x.reshape(-1, 5, 2) * wt[None, :, None]).sum(1)
            M = f(m[None])[0]; bb = f(b); df = bb[:, 1] - bb[:, 0]; o.setdefault(sg, {})[nm] = dict(buy=M[1], sell=M[0], diff=M[1] - M[0], lo=np.nanquantile(df, .025), hi=np.nanquantile(df, .975), n=[int(c.reshape(5, 2)[:, k].sum()) for k in (1, 0)], by_step=[[float(x) for x in r] for r in m.reshape(5, 2)])
        o.setdefault("_base", {})[nm] = [float(y[free].mean()), int(free.sum())]
    return o


def length(seen):
    g = pd.read_parquet(OUT / "legs.parquet"); g["half"] = np.where(g.date <= CFG["data"]["discovery"][1], "H1", "H2"); g = g[~g.open]; rng = np.random.default_rng(CFG["seed"]); o = {}
    for nm, d in (("H1", g[g.half == "H1"]), ("H2", g[g.half == "H2"]), ("first", g[(g.half == "H2") & ~g.ticker.isin(seen)])):
        o[nm] = {"_legs": len(d), "_tickers": int(d.ticker.nunique()), "_median_rise_bp": float(d.rise.median()), "_median_secs": float(d.secs.median())}
        for sg in ("take10", "take60", "flow10", "flow60", "depth"):
            for y in ("rise", "secs"):
                e = d[["ticker", sg, y]].dropna(); a, b = rankdata(e[sg]), rankdata(e[y]); a, b = a - a.mean(), b - b.mean(); t, u = pd.factorize(e.ticker); S = np.stack([np.bincount(t, x) for x in (a * b, a * a, b * b)], 1)
                w = np.stack([np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)) for _ in range(NB)]) @ S; r = w[:, 0] / np.sqrt(w[:, 1] * w[:, 2]); o[nm][f"{sg}->{y}"] = [float(np.corrcoef(a, b)[0, 1]), *np.quantile(r, [.025, .975]).tolist(), len(e)]
    return o


def main():
    d = pd.read_parquet(OUT / "rows.parquet"); d["date"] = d.date.astype(str); h1 = d.date <= CFG["data"]["discovery"][1]; seen = set(d.ticker[h1].astype(str).unique()); tk = d.ticker.astype(str)
    D = {}
    for nm, q in (("H1", h1), ("H2", ~h1), ("first", ~h1 & ~tk.isin(seen))):
        x = d[q].reset_index(drop=True); D[nm] = (x, Boot(x.ticker.astype(str).to_numpy()), *codes(x))
    D3 = {k: v[:3] for k, v in D.items()}; R = {"config": "config/imbalance_when_where.json", "rows": {k: [len(v[0]), int(v[0].ticker.astype(str).nunique()), int(v[0].groupby(["ticker", "date"], observed=True).ngroups)] for k, v in D.items()}}
    X = contrast(D3); RES.mkdir(parents=True, exist_ok=True); X.reset_index().to_parquet(RES / "cells.parquet"); X.reset_index().to_csv(RES / "cells.csv", index=False, float_format="%.4g")
    R["read1"] = {"cells": len(X), "found": int(X.found.sum()), "holds": int(X.holds.sum())}
    P = contrast(D3, prefix="p_"); R["placebo"] = {"cells": len(P), "found": int(P.found.sum()), "holds": int(P.holds.sum())}; P.reset_index().to_parquet(OUT / "placebo.parquet")
    ov = lambda Y: {f"{s} {h}s": [round(float(v), 3) for v in (r.H1_diff, r.H1_lo, r.H1_hi, r.H2_diff, r.H2_lo, r.H2_hi, r.first_diff, r.first_lo, r.first_hi)] for (s, a, c, h), r in Y.iterrows() if a == "all"}
    R["overall"] = ov(X); R["overall_placebo"] = ov(P)
    for l in ("l1_", "l2_"):
        R["overall_" + l + "late"] = ov(contrast(D3, prefix=l, one_only=True))
    R["overall_no_bounce"] = ov(contrast(D3, one_only=True, keep=lambda x: x.moved.to_numpy() == 0)); R["planted"] = ov(contrast(D3, one_only=True, hz=[60], sigs=["take10"], add=5.0))
    R["hit"] = {}
    for nm in ("H1", "H2"):
        x = D[nm][0]
        for sg in SIG:
            sd = side(x[sg].to_numpy())
            for h in HZ:
                v = x[f"mid{h}"].to_numpy(); R["hit"][f"{nm} {sg} {h}s"] = [round(float(z), 4) for z in ((v[(sd == 1) & (v != 0)] > 0).mean(), (v[(sd == -1) & (v != 0)] > 0).mean(), (v[np.abs(sd) == 1] != 0).mean())]
    Y = pays(D); Y.reset_index().to_parquet(RES / "pays.parquet"); R["read2"] = {k: {"cells": int((Y.kind == k).sum()), "found": int(Y.found[Y.kind == k].sum()), "holds": int(Y.holds[Y.kind == k].sum()), "best_H1": float((Y.H1_mean[Y.kind == k]).max() if k != "exit" else Y.H1_mean[Y.kind == k].min())} for k in ("enter", "exit", "wait")}
    R["start"] = start(D); R["length"] = length(seen); json.dump(R, open(RES / "results.json", "w"), indent=1, default=float)
    for k in ("rows", "read1", "placebo", "read2", "planted"):
        print(k, R[k])
    for k in ("overall", "overall_placebo", "overall_l2_late", "overall_no_bounce"):
        print(k); [print("  ", a, b) for a, b in R[k].items()]
    print("hit"); [print("  ", a, b) for a, b in R["hit"].items()]
    print("start", R["start"]["_base"]); [print("  ", s, {n: [round(v[c], 4) for c in ("buy", "sell", "diff", "lo", "hi")] for n, v in R["start"][s].items()}) for s in SIG]
    print("length"); [print("  ", n, {a: (np.round(b, 3).tolist() if isinstance(b, list) else b) for a, b in v.items()}) for n, v in R["length"].items()]


if __name__ == "__main__":
    main()
