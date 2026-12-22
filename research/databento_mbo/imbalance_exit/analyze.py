"""Order imbalance as an exit, step 2: the registered read. Plan: config/imbalance_exit.json.

    python -m research.databento_mbo.imbalance_exit.analyze 2023|2024

Gain = net bp with the rule minus net bp of the same trade without it, over all trades of the set. The same-seconds control prices each touched trade's exit offset on every other trade of the same set and half that
could have been moved by it (the exact average of the 500 random deals the plan describes): `cut` offsets count from the entry and need a trade still open then; `early` and `wait` offsets count from the planned leave.
Edge = gain minus that control. Intervals: whole tickers resampled, the control recomputed in every resample."""
import json
import sys

import numpy as np
import pandas as pd

from .run import CFG, OUT, RULES, C

RES = C.REPO / "results" / "databento_mbo" / "imbalance_exit"
SETS = {"open": ["open"], "leg": ["leg"], "agents": CFG["entries"]["agents"]["strategies"]}
NB = CFG["bootstrap"]


def load(tag):
    d = pd.read_parquet(OUT / f"{tag}_trades.parquet"); p = np.load(OUT / f"{tag}_paths.npy", mmap_mode="r"); M = int(d.m.max()); Q = np.full((len(d), M), np.nan, np.float32); at = d["at"].to_numpy(); m = d.m.to_numpy()
    for i in range(len(d)):
        Q[i, :m[i]] = p[at[i]:at[i] + m[i]]
    d["half"] = np.where(d.date <= CFG["data"]["develop"][1], "H1", "H2") if tag == "2023" else "Y24"
    return d.reset_index(drop=True), Q


def moves(d, rule):
    """(kind, steps) of each trade's move: cut = steps from entry; early = steps before the time exit; wait = steps after the planned leave."""
    w = d[rule + "_why"].to_numpy(); k = d[rule + "_k"].to_numpy(); return w, np.where(w == "cut", k, np.where(w == "early", d.k_time - k, np.where(w == "wait", k - d.k_own, 0))).astype(int)


def donors(d, Q, kind, s):
    """Gain of moving every trade that could have been moved this way by s steps (NaN where it could not)."""
    n = len(d); r = np.arange(n); base = d.base.to_numpy(); kb = d.k_base.to_numpy(); out = np.full(n, np.nan); M = Q.shape[1]
    if kind == "cut":
        k = np.full(n, s); ok = kb > s
    elif kind == "early":
        k = d.k_time.to_numpy() - s; ok = (k >= 1) & (kb > k)
    else:
        k = d.k_own.to_numpy() + s; ok = (d.reason == "signal").to_numpy()
    ok = ok & (k <= M) & (k >= 1); out[ok] = Q[r[ok], k[ok] - 1] - base[ok]; return out


def read(d, Q, rule, seed, sub=None):
    """gain, control, edge with intervals. `sub`: a mask of the trades scored (donors stay the whole set)."""
    tk, T = pd.factorize(d.ticker); g = d[rule].to_numpy(); w, s = moves(d, rule); on = np.ones(len(d), bool) if sub is None else sub; K = {}
    for i in np.flatnonzero((w != "") & on):
        K.setdefault((w[i], s[i]), []).append(i)
    W = np.random.default_rng(seed).multinomial(len(T), np.ones(len(T)) / len(T), NB).astype(float); W = np.vstack([np.ones(len(T)), W])
    A = lambda v: W @ np.bincount(tk, v, len(T)); n = A(on.astype(float)); G = A(np.where(on, g, 0.0)); X = np.zeros(NB + 1); touched = (w != "") & on
    for (kind, st), ix in K.items():
        v = donors(d, Q, kind, st); ok = np.isfinite(v); c = np.zeros(len(d)); c[ix] = 1
        with np.errstate(invalid="ignore", divide="ignore"):
            X += A(c) * np.nan_to_num(A(np.where(ok, v, 0.0)) / A(ok.astype(float)))
    with np.errstate(invalid="ignore", divide="ignore"):
        gain, ctl = G / n, X / n; edge = gain - ctl; nt = A(touched.astype(float)); et = (G - X) / nt; gt = G / nt
    f = lambda b: [float(b[0]), *map(float, np.nanquantile(b[1:], [.025, .975]))]
    z = edge[0] / np.nanstd(edge[1:]) if touched.any() else np.nan; z2 = gain[0] / np.nanstd(gain[1:]) if touched.any() else np.nan
    from math import erfc
    mv = np.where(w[touched] == "wait", s[touched], (d.k_base - d[rule + "_k"]).to_numpy()[touched]) * CFG["engine"]["step_s"]
    return dict(n=int(on.sum()), tickers=int(pd.unique(tk[on]).size), touched=int(touched.sum()), gain=f(gain), control=f(ctl), edge=f(edge), gain_touched=f(gt), edge_touched=f(et), p=max(erfc(abs(z) / 2 ** .5), erfc(abs(z2) / 2 ** .5)),
                moved_s=float(np.median(mv)) if touched.any() else None)


def main():
    tag = sys.argv[1]; d, Q = load(tag); out = {"config": "config/imbalance_exit.json", "meta": {k: (v if k == "days" else len(v)) for k, v in json.load(open(OUT / f"{tag}_meta.json")).items()}, "tests": {}, "controls": {}, "by": {}, "strategies": {}, "level": {}}
    seen = set(pd.read_parquet(OUT / "2023_trades.parquet", columns=["ticker"]).ticker) if tag == "2024" else set(); halves = ["H1", "H2"] if tag == "2023" else ["Y24"]
    cuts = {"spread": [("under 50 bp", 0, 50), ("50-150 bp", 50, 150), ("over 150 bp", 150, 1e9)], "px": [("under $1", 0, 1), ("$1-3", 1, 3), ("$3-10", 3, 10), ("over $10", 10, 1e9)], "t_dec": [("08:00-09:30", 0, 5.5 * 3.6e6), ("09:30-10:00", 5.5 * 3.6e6, 6 * 3.6e6), ("10:00-11:30", 6 * 3.6e6, 7.5 * 3.6e6), ("11:30-15:30", 7.5 * 3.6e6, 1e12)]}
    for st, names in SETS.items():
        for h in halves:
            z = (d.entry.isin(names) & (d.half == h)).to_numpy(); e = d[z].reset_index(drop=True); q = Q[z]
            if not len(e):
                continue
            tk, T = pd.factorize(e.ticker); W = np.random.default_rng(CFG["seed"]).multinomial(len(T), np.ones(len(T)) / len(T), NB).astype(float)
            for r in ("none",) + RULES:
                v = (e.base + (e[r] if r != "none" else 0)).to_numpy(); b = (W @ np.bincount(tk, v)) / (W @ np.bincount(tk)); out["level"][f"{st} {h} {r}"] = dict(mean=float(v.mean()), lo=float(np.quantile(b, .025)), hi=float(np.quantile(b, .975)), median=float(np.median(v)), win=float((v > 0).mean()), n=len(v), tickers=len(T))
            for r in RULES:
                out["tests"][f"{st} {h} {r}"] = read(e, q, r, CFG["seed"])
                for c in ("_shifted", "_flipped"):
                    out["controls"][f"{st} {h} {r}{c}"] = read(e, q, r + c, CFG["seed"])
                for col, lv in cuts.items():
                    for lab, lo, hi in lv:
                        m = ((e[col] >= lo) & (e[col] < hi)).to_numpy()
                        if m.sum() >= 100:
                            out["by"][f"{st} {h} {r} {col} {lab}"] = read(e, q, r, CFG["seed"], m)
                if tag == "2024":
                    m = ~e.ticker.isin(seen).to_numpy()
                    if m.sum() >= 30:
                        out["tests"][f"{st} first-seen {r}"] = read(e, q, r, CFG["seed"], m)
            if st == "agents":
                for a in names:
                    y = (e.entry == a).to_numpy()
                    if y.sum() >= 30:
                        for r in RULES:
                            out["strategies"][f"{a} {h} {r}"] = {**read(e[y].reset_index(drop=True), q[y], r, CFG["seed"]), "level": float(e.base[y].mean())}
    if tag == "2023":
        P = sorted((out["tests"][f"{s} H1 {r}"]["p"], f"{s} {r}") for s in SETS for r in RULES); ok = [i for i, (p, _) in enumerate(P) if p <= .05 * (i + 1) / len(P)]; bh = {k for _, k in P[:max(ok) + 1]} if ok else set()
        pos = lambda t: t["gain"][1] > 0 and t["edge"][1] > 0
        out["pass"] = {f"{s} {r}": dict(bh=f"{s} {r}" in bh, H1=pos(out["tests"][f"{s} H1 {r}"]), H2=pos(out["tests"][f"{s} H2 {r}"])) for s in SETS for r in RULES}
        for v in out["pass"].values():
            v["passed"] = all(v.values())
    RES.mkdir(parents=True, exist_ok=True); json.dump(out, open(RES / f"results_{tag}.json", "w"), indent=0)
    F = lambda v: "{:6.1f} [{:6.1f},{:6.1f}]".format(*v)
    for k, v in out["level"].items():
        print("LEVEL", k.ljust(18), F((v["mean"], v["lo"], v["hi"])), "median", round(v["median"], 1), "win", round(v["win"], 3), "n", v["n"], v["tickers"])
    for part in ("tests", "controls", "strategies"):
        for k, v in out[part].items():
            print(part[:5], k.ljust(34), "gain", F(v["gain"]), "ctl", F(v["control"]), "edge", F(v["edge"]), "| touched", v["touched"], "of", v["n"], "gain", F(v["gain_touched"]), "edge", F(v["edge_touched"]), "moved", v["moved_s"], "s")
    print(json.dumps(out.get("pass"), indent=0))


if __name__ == "__main__":
    main()
