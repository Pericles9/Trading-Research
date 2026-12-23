"""Accelerating rise in, imbalance out, step 2: the registered read against random trades. Plan: config/accel_imbalance.json.

    python -m research.databento_mbo.accel_imbalance.analyze 2023|2024

All intervals: whole tickers resampled (the shuffled-exit control is recomputed inside every resample)."""
import json
import sys
from math import erfc

import numpy as np
import pandas as pd

from .run import CFG, KN, ORDERS, OUT, RES, WS

NB = CFG["bootstrap"]


def weights(tk, seed=CFG["seed"], nb=NB):
    c, T = pd.factorize(tk); W = np.random.default_rng(seed).multinomial(len(T), np.ones(len(T)) / len(T), nb).astype(float); return c, len(T), np.vstack([np.ones(len(T)), W])


def ci(b):
    p = erfc(abs(b[0] / np.nanstd(b[1:])) / 2 ** .5); return dict(mean=float(b[0]), lo=float(np.nanquantile(b[1:], .025)), hi=float(np.nanquantile(b[1:], .975)), p=float(p))


def mean(v, c, n, W):
    ok = np.isfinite(v); return (W @ np.bincount(c, np.where(ok, v, 0.0), n)) / (W @ np.bincount(c, ok.astype(float), n))


def shuffled(K, k, c, n, W):
    """Mean net if every trade's leave time were dealt at random among the trades: the exact average over all deals, per resample."""
    A = np.stack([np.bincount(c, K[:, q], n) for q in range(KN)], 1); B = np.zeros((n, KN)); np.add.at(B, (c, k - 1), 1.0); N = W @ np.bincount(c, minlength=n).astype(float)
    return ((W @ A) * (W @ B)).sum(1) / N ** 2


def tests(d, K, D, w=None):
    """entry and exit tests for one window and period, both orders."""
    c, n, W = w or weights(d.ticker); k = d.k.to_numpy(); r = np.arange(len(d)); out = {}
    for o, name in enumerate(ORDERS):
        x = K[r, o, k - 1].astype(float); e = {}
        for q, lab in enumerate(("random_day", "random_near")):
            with np.errstate(all="ignore"):
                m = np.nanmean(D[:, q, :, o], 1) if len(d) else x
            e[lab] = ci(mean(x - m, c, n, W)); e[lab + "_level"] = ci(mean(np.where(np.isfinite(m), m, np.nan), c, n, W)); e[lab + "_n"] = int(np.isfinite(m).sum())
        net = mean(x, c, n, W); s = shuffled(K[:, o].astype(float), k, c, n, W)
        out[name] = dict(n=len(d), tickers=n, net=ci(net), median=float(np.median(x)), win=float((x > 0).mean()), entry=e, exit=ci(net - s), exit_level=ci(s))
    return out


def noise(d, K, D, reps=20):
    """The same tests on trades known to be noise: how often does noise look like a signal (interval wholly above 0)?"""
    w = weights(d.ticker, nb=500); c, n, W = w; hit = {"entry": [], "exit": []}; rng = np.random.default_rng(1)
    for o in range(2):
        for q in range(2):
            for j in range(D.shape[2]):
                x = D[:, q, j, o].astype(float); rest = np.delete(D[:, q, :, o], j, 1)
                with np.errstate(all="ignore"):
                    hit["entry"].append(ci(mean(x - np.nanmean(rest, 1), c, n, W))["lo"] > 0)
        for _ in range(reps):
            k = rng.permutation(d.k.to_numpy()); x = K[np.arange(len(d)), o, k - 1].astype(float); hit["exit"].append(ci(mean(x, c, n, W) - shuffled(K[:, o].astype(float), k, c, n, W))["lo"] > 0)
    return {a: (int(sum(v)), len(v)) for a, v in hit.items()}


def main():
    import warnings
    warnings.filterwarnings("ignore"); tag = sys.argv[1]; d = pd.read_parquet(OUT / f"{tag}_trades.parquet"); z = np.load(OUT / f"{tag}.npz"); K, D, G = z["K"], z["D"], z["G"]; mt = json.load(open(OUT / f"{tag}_meta.json"))
    per = np.where(d.date <= CFG["data"]["develop"][1], "H1", "H2") if tag == "2023" else np.full(len(d), "Y24"); out = {"config": "config/accel_imbalance.json", "days": mt["days"], "failed": len(mt["failed"]), "tests": {}, "noise": {}, "gross": {}, "why": {}, "by": {}}
    sets = [(p, per == p) for p in sorted(set(per))]
    if tag == "2024":
        sets.append(("first-seen", ~d.ticker.isin(set(pd.read_parquet(OUT / "2023_trades.parquet", columns=["ticker"]).ticker)).to_numpy()))
    cuts = {"spread": [("under 25 bp", 0, 25), ("25-50 bp", 25, 50), ("50-100 bp", 50, 1e9)], "px": [("under $1", 0, 1), ("$1-3", 1, 3), ("$3-10", 3, 10), ("over $10", 10, 1e9)], "t_dec": [("08:00-09:30", 0, 19.8e6), ("09:30-10:00", 19.8e6, 21.6e6), ("10:00-11:30", 21.6e6, 27e6), ("11:30-15:30", 27e6, 1e12)]}
    for p, on in sets:
        for w in WS:
            m = on & (d.w == w).to_numpy(); e = d[m].reset_index(drop=True); key = f"{w}s {p}"; out["tests"][key] = tests(e, K[m], D[m]); out["noise"][key] = noise(e, K[m], D[m]); c, n, W = weights(e.ticker)
            out["gross"][key] = {"rule": ci(mean(e.bid_gross.to_numpy(), c, n, W)), **{lab: ci(mean(np.nanmean(G[m][:, q], 1), c, n, W)) for q, lab in enumerate(("random_day", "random_near"))}}
            out["why"][key] = {o: e[f"{o}_why"].value_counts(normalize=True).round(3).to_dict() | {"median_held_s": float(e[f"{o}_held"].median())} for o in ORDERS}
            for col, lv in cuts.items():
                for lab, lo, hi in lv:
                    s = ((e[col] >= lo) & (e[col] < hi)).to_numpy()
                    if s.sum() >= 100:
                        out["by"][f"{key} {col} {lab}"] = tests(e[s].reset_index(drop=True), K[m][s], D[m][s])
    if tag == "2023":
        def one(w, o, kind, p):
            t = out["tests"][f"{w}s {p}"][o]; q = [t["entry"]["random_day"], t["entry"]["random_near"]] if kind == "entry" else [t["exit"]]; return all(v["lo"] > 0 for v in q), max(v["p"] for v in q)
        T = [(w, o, k) for w in WS for o in ORDERS for k in ("entry", "exit")]; P = sorted((one(*t, "H1")[1], t) for t in T); ok = [i for i, (p, _) in enumerate(P) if p <= .05 * (i + 1) / 12]; bh = {t for _, t in P[:max(ok) + 1]} if ok else set()
        out["pass"] = {f"{t[0]}s {t[1]} {t[2]}": dict(bh=t in bh, H1=one(*t, "H1")[0], H2=one(*t, "H2")[0]) for t in T}
        for v in out["pass"].values():
            v["passed"] = all(v.values())
    json.dump(out, open(RES / f"results_{tag}.json", "w"), indent=0); F = lambda v: "{:7.1f} [{:6.1f},{:6.1f}]".format(v["mean"], v["lo"], v["hi"])
    for k, t in out["tests"].items():
        for o, v in t.items():
            print(k.ljust(15), o.ljust(4), "n", v["n"], v["tickers"], "NET", F(v["net"]), "med", round(v["median"], 1), "win", round(v["win"], 2), "| vs day", F(v["entry"]["random_day"]), "vs near", F(v["entry"]["random_near"]), "| exit vs shuffled", F(v["exit"]))
        print("    gross", {a: F(b) for a, b in out["gross"][k].items()}, "noise called signal", out["noise"][k]); print("    why", out["why"][k]["bid"], out["why"][k]["rest"])
    print(json.dumps(out.get("pass")))


if __name__ == "__main__":
    main()
