"""Causal forecast fitted on Jan-Jun, read on Jul-Dec tickers it never saw.

    python -m ...predict EVENTS OUT coef hawkes|hawkes_plain buy|sell     (4 independent jobs)
    python -m ...predict EVENTS OUT rows fit|test                         (2)
    python -m ...predict EVENTS OUT read HORIZON                          (3)"""
import glob, json, sys
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from .core import em, mass, memory
from .extract import CFG, T0, T1

ev, out = sys.argv[1:3]; HL = np.array(CFG["half_lives_s"]); BETA = np.log(2) / HL; T = float(T1 - T0); K = 8; NB = HL.size; HS = CFG["horizons_s"]
rng = np.random.default_rng(CFG["seed"]); PLAIN = np.array([0, 0, 2, 2, 4, 5, 6, 7])
load = lambda h: [(f, np.load(f)) for f in sorted(glob.glob(f"{ev}/{h}_*.npz"))]


def coef(files, kids, remap):
    X, W, C = [], [], 0
    for _, z in files:
        t, k = z["t"], z["k"].astype(np.int64); q = t[np.isin(k, kids)]; k = PLAIN[k] if remap else k
        if q.size < 50:
            continue
        s = np.sort(rng.choice(q.size, min(q.size, 700), replace=False)); X.append(np.c_[memory(t, k, K, BETA, q[s]), np.ones(s.size, np.float32)]); W.append(np.full(s.size, 1 / s.size)); C = C + np.r_[mass(t, k, K, BETA, T), T] / q.size
    return em(np.concatenate(X), np.concatenate(W), C, 250)


def rows(files, co):
    R = []; g = np.arange(300, int(T) - 302, 5)
    for d, (f, z) in enumerate(files):
        t, k = z["t"], z["k"].astype(np.int64); q = g.astype(float); bid, ask, hi = (z[c].astype(float) for c in ("bid", "ask", "hi")); mid = (bid + ask) / 2
        with np.errstate(invalid="ignore"):
            good = (ask > bid) & ((ask - bid) / mid <= .05)
        cb, cs = (np.r_[0, np.cumsum(np.isin(k, a))] for a in ((0, 1), (2, 3))); N = lambda c, a, b: c[np.searchsorted(t, b)] - c[np.searchsorted(t, a)]
        act = N(cb, q - 300, q) + N(cs, q - 300, q); ok = good[g] & good[g + 1] & (act >= 20)
        if ok.sum() < 100:
            continue
        g2, q = g[ok], q[ok]; r = {"day": np.full(q.size, d), "sec": g2, "act": act[ok], "price": mid[g2], "sp": (ask - bid)[g2] / mid[g2] * 1e4, "hi": mid[g2] / hi[g2]}
        S = memory(t, k, K, BETA, q); Sp = memory(t, PLAIN[k], K, BETA, q)
        for h in HS:
            m = np.tile(-np.expm1(-BETA * h) / BETA, K)
            for nm, M in (("hawkes", S), ("hawkes_plain", Sp)):
                (ab, as_) = co[nm]; eb = (M * m) @ ab[:-1] + ab[-1] * h; es = (M * m) @ as_[:-1] + as_[-1] * h; r[f"{nm}_{h}"] = (eb - es) / (eb + es)
                if nm == "hawkes" and h == 60:
                    own = np.zeros(K * NB); own[[j * NB + b for j in (0, 1) for b in (2, 3, 4)]] = 1; r["crowd"] = ((M * m * own) @ ab[:-1]) / eb
            e, x = g2 + 1, g2 + 1 + h; v = good[x]
            r[f"mid_{h}"] = np.where(v, mid[x] / mid[e] - 1, np.nan) * 1e4; r[f"long_{h}"] = np.where(v, bid[x] / ask[e] - 1, np.nan) * 1e4; r[f"short_{h}"] = np.where(v, 1 - ask[x] / bid[e], np.nan) * 1e4
            r[f"flow_{h}"] = N(cb, q, q + h) - N(cs, q, q + h)
        for w in (10, 60):
            b, s = N(cb, q - w, q), N(cs, q - w, q); r[f"net{w}"] = (b - s) / np.maximum(b + s, 1)
        R.append(pd.DataFrame(r))
    return pd.concat(R, ignore_index=True)


def ci(v, B=1000):
    v = np.asarray(v, float); v = v[np.isfinite(v)]
    return [float(v.mean()), *np.percentile(v[rng.integers(0, v.size, (B, v.size))].mean(1), [2.5, 97.5]).tolist(), int(v.size)] if v.size >= 10 else [None, None, None, int(v.size)]


if __name__ == "__main__":
    stage, arg = sys.argv[3], sys.argv[4:]
    if stage == "coef":
        np.save(f"{ev}/coef_{arg[0]}_{arg[1]}.npy", coef(load("fit"), (0, 1) if arg[1] == "buy" else (2, 3), arg[0] == "hawkes_plain")); sys.exit()
    if stage == "rows":
        co = {nm: tuple(np.load(f"{ev}/coef_{nm}_{c}.npy") for c in ("buy", "sell")) for nm in ("hawkes", "hawkes_plain")}
        D = rows(load(arg[0]), co); D.to_parquet(f"{ev}/rows_{arg[0]}.parquet"); print(arg[0], len(D), D.day.nunique()); sys.exit()
    HS = [int(arg[0])]; R = {h: pd.read_parquet(f"{ev}/rows_{h}.parquet") for h in ("fit", "test")}
    res = {"rank": {}, "cells": [], "days": {h: int(R[h].day.nunique()) for h in R}, "rows": {h: len(R[h]) for h in R}}
    sig = lambda h: {"hawkes": f"hawkes_{h}", "hawkes_plain": f"hawkes_plain_{h}", "net10": "net10", "net60": "net60", "crowd": "crowd"}
    def ic(D, a, b):
        return pd.Series({d: np.corrcoef(rankdata(x[a]), rankdata(x[b]))[0, 1] for d, x in D[["day", a, b]].dropna().groupby("day") if len(x) >= 100 and x[a].nunique() > 1 and x[b].nunique() > 1})
    def conds(D):
        c = {"all": np.ones(len(D), bool)}; s = D.sec + 34200
        c |= {"price<1": D.price < 1, "price1-5": D.price.between(1, 5), "price>5": D.price > 5, "spread<50": D.sp < 50, "spread50-200": D.sp.between(50, 200), "spread>200": D.sp > 200,
              "0930-1000": s < 36000, "1000-1200": s.between(36000, 43199), "1200-1600": s >= 43200, "near_high": D.hi > .97, "off_high": D.hi <= .97, "act<60": D.act < 60, "act60-300": D.act.between(60, 300), "act>300": D.act > 300}
        return c
    for half, D in R.items():
        cs = conds(D); base = {}
        for h in HS:
            I = {}
            for nm, c in sig(h).items():
                I[nm] = ic(D, c, f"mid_{h}"); res["rank"][f"{half}|{h}|{nm}"] = {"mid": ci(I[nm]), "flow": ci(ic(D, c, f"flow_{h}"))}
            for o in ("hawkes_plain", "net10", "net60"):
                res["rank"][f"{half}|{h}|hawkes_minus_{o}"] = ci(I["hawkes"] - I[o])
            for nm, c in sig(h).items():
                lo, hi = np.nanpercentile(R["fit"][c], [10, 90]); top, bot = D[c] >= hi, D[c] <= lo
                for cn, m in cs.items():
                    a, b = D[top & m], D[bot & m]; x = {"half": half, "h": h, "signal": nm, "cond": cn, "share": float(m.mean()), "rows": [len(a), len(b)]}
                    A, B_ = a.groupby("day"), b.groupby("day")
                    x["top_minus_bottom_mid"] = ci(A[f"mid_{h}"].mean() - B_[f"mid_{h}"].mean())
                    x["top_mid"], x["bottom_mid"] = ci(A[f"mid_{h}"].mean()), ci(B_[f"mid_{h}"].mean())
                    x["long_top"], x["short_bottom"], x["short_top"], x["long_bottom"] = ci(A[f"long_{h}"].mean()), ci(B_[f"short_{h}"].mean()), ci(A[f"short_{h}"].mean()), ci(B_[f"long_{h}"].mean())
                    res["cells"].append(x)
            g = D.groupby("day"); res["rank"][f"{half}|{h}|any_time"] = {"mid": ci(g[f"mid_{h}"].mean()), "long": ci(g[f"long_{h}"].mean()), "short": ci(g[f"short_{h}"].mean())}
    json.dump(res, open(f"{out}/predict_{HS[0]}.json", "w"), indent=1); print("rows", res["rows"], "days", res["days"])
