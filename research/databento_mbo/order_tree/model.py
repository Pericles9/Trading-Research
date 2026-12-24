"""Train and read (config/order_tree.json).

    python -m ...model DATA OUT pack                     one array file per half
    python -m ...model DATA OUT run HORIZON long|short [planted|shuffled]"""
import glob, json, sys
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.stats import rankdata

from Terminal.replay_terminal import config as C
from .features import BASE

CFG = json.loads((C.REPO / "config" / "order_tree.json").read_text()); P = CFG["model"]; SEED = CFG["seed"]
data, out, stage = sys.argv[1:4]


def pack():
    for half in ("train", "test"):
        F = sorted(glob.glob(f"{data}/{half}_*.parquet")); D = []; tk = []
        for i, f in enumerate(F):
            d = pd.read_parquet(f); d["day"] = np.int32(i); D.append(d); tk.append(Path(f).stem.split("_")[1])
        D = pd.concat(D, ignore_index=True); np.save(f"{data}/pack_{half}.npy", D.to_numpy(np.float32)); json.dump({"cols": list(D.columns), "tickers": tk}, open(f"{data}/pack_{half}.json", "w")); print(half, D.shape, len(set(tk)), "tickers")


class Half:
    def __init__(s, h):
        m = json.load(open(f"{data}/pack_{h}.json")); s.cols = m["cols"]; s.A = np.load(f"{data}/pack_{h}.npy", mmap_mode="r"); s.day = s["day"].astype(int); s.tk = pd.factorize(np.array(m["tickers"]))[0][s.day]
    def __getitem__(s, c):
        return np.asarray(s.A[:, s.cols.index(c)])
    def X(s, cols, i=slice(None)):
        return np.asarray(s.A[:, [s.cols.index(c) for c in cols]][i])


def train(X, y, day):
    w = 1 / np.bincount(day)[day]; w *= w.size / w.sum(); q = dict(objective="reg:squarederror", tree_method="hist", max_bin=128, nthread=4, seed=SEED, **{k: P[k] for k in ("max_depth", "eta", "min_child_weight", "subsample", "colsample_bytree")})
    return xgb.train(q, xgb.DMatrix(X, np.clip(y, -P["target_clip_bp"], P["target_clip_bp"]), weight=w), P["rounds"])


def swap_days(y, day, rng):
    """Each day takes another day's outcomes, in order: keeps the shape of a day, breaks the link to its features."""
    g = np.split(np.arange(day.size), np.flatnonzero(np.diff(day)) + 1); p = rng.permutation(len(g)); z = y.copy()
    for a, b in zip(g, p):
        z[a] = y[g[b]][np.linspace(0, g[b].size - 1, a.size).astype(int)]
    return z


def one_at_a_time(i, sec, held, day):
    keep = []; d = -1; free = 0
    for j in i:
        if day[j] != d:
            d, free = day[j], -1
        if sec[j] >= free:
            keep.append(j); free = sec[j] + 1 + held[j]
    return np.array(keep, int)


def ci(v, tk, rng, B=1000):
    v = np.asarray(v, float)
    if v.size < 20 or np.unique(tk).size < 10:
        return {"n": int(v.size)}
    u = np.unique(tk, return_inverse=True)[1]; s, n = np.bincount(u, v), np.bincount(u); p = rng.integers(0, s.size, (B, s.size)); b = s[p].sum(1) / n[p].sum(1); o = np.argsort(-s)[5:]
    return {"mean": round(float(v.mean()), 1), "lo": round(float(np.percentile(b, 2.5)), 1), "hi": round(float(np.percentile(b, 97.5)), 1), "median": round(float(np.median(v)), 1), "win": round(float((v > 0).mean()), 3), "n": int(v.size), "tickers": int(s.size),
            "without_top5_tickers": round(float(s[o].sum() / n[o].sum()), 1), "p5_p95": np.percentile(v, [5, 95]).round(0).tolist()}


def day_ic(p, y, day):
    g = np.split(np.arange(day.size), np.flatnonzero(np.diff(day)) + 1); return np.array([np.corrcoef(rankdata(p[i]), rankdata(y[i]))[0, 1] if i.size >= 50 and np.ptp(p[i]) > 0 else np.nan for i in g])


def run(h, side, mode=""):
    rng = np.random.default_rng(SEED); A, B = Half("train"), Half("test"); ycol = f"y_{side}_{h}"; ya, yb = A[ycol], B[ycol]
    if mode == "planted":
        ya, yb = ya + 300 * (A["net_n60"] > .6), yb + 300 * (B["net_n60"] > .6)
    yt = swap_days(ya, A.day, rng) if mode == "shuffled" else ya
    r = rng.random(ya.size); o = np.lexsort((r, A.day)); start = np.r_[0, np.flatnonzero(np.diff(A.day[o])) + 1]; rank = np.arange(o.size) - np.repeat(start, np.diff(np.r_[start, o.size])); sub = np.sort(o[rank < P["rows_per_train_day"]])
    fold = rng.integers(0, 4, A.tk.max() + 1)[A.tk]; allf = [c for c in A.cols if not c.startswith(("y_", "held")) and c != "day"]; res = {"horizon": h, "side": side, "mode": mode, "rows": [int(ya.size), int(yb.size)], "days": [int(A.day.max() + 1), int(B.day.max() + 1)]}; IC = {}
    for name, cols in (("base", BASE), ("orders", allf)):
        if mode and name == "base":
            continue
        XA = A.X(cols); pa = np.full(ya.size, np.nan, np.float32)
        for f in range(4):
            i = sub[fold[sub] != f]; j = np.flatnonzero(fold == f); pa[j] = train(XA[i], yt[i], A.day[i]).inplace_predict(XA[j])
        m = train(XA[sub], yt[sub], A.day[sub]); del XA; pb = m.inplace_predict(B.X(cols)); cut = float(np.percentile(pa, 99)); R = {}
        gain = m.get_score(importance_type="total_gain"); tot = sum(gain.values()); R["top_features"] = {cols[int(k[1:])]: round(v / tot, 3) for k, v in sorted(gain.items(), key=lambda x: -x[1])[:10]}
        for hn, H, p, y in (("train_oof", A, pa, ya), ("test", B, pb, yb)):
            IC[name, hn] = day_ic(p, y, H.day); v = IC[name, hn]; v = v[np.isfinite(v)]; R[f"rank_{hn}"] = [round(float(x), 4) for x in (v.mean(), *np.percentile(v[rng.integers(0, v.size, (1000, v.size))].mean(1), [2.5, 97.5]))]
            sec, held = H["sec"], H[f"held_{h}"]; cell = pd.factorize(H.day * 100 + (sec // 1800).astype(int))[0]; same = (np.bincount(cell, y) / np.bincount(cell))[cell]
            for rn, c in (("positive", 0.0), ("top1", cut)):
                k = one_at_a_time(np.flatnonzero(p > c), sec, held, H.day); x = {"trades": ci(y[k], H.tk[k], rng), "minus_same_day_halfhour": ci(y[k] - same[k], H.tk[k], rng), "before_spread": ci((H[f"y_mid_{h}"][k] * (1 if side == "long" else -1)), H.tk[k], rng)}
                z = k[np.abs(y[k]) <= 3000]; x["without_beyond_3000bp"] = ci(y[z], H.tk[z], rng); x["dropped"] = int(k.size - z.size)
                if name == "orders" and rn == "top1" and not mode:
                    px, sp, s, fh, ac = np.exp(H["logp"][k]), H["spread"][k], sec[k], H["from_high"][k], H["act"][k]
                    x["conditions"] = {c2: ci(y[k][q], H.tk[k][q], rng) for c2, q in {"price<1": px < 1, "price1-5": (px >= 1) & (px <= 5), "price>5": px > 5, "spread<50": sp < 50, "spread50-200": (sp >= 50) & (sp <= 200), "spread>200": sp > 200, "0930-1000": s < 1800, "1000-1200": (s >= 1800) & (s < 9000),
                                       "1200-1600": s >= 9000, "near_high": fh > -300, "off_high": fh <= -300, "act<60": ac < 60, "act60-300": (ac >= 60) & (ac <= 300), "act>300": ac > 300}.items()}
                R[f"{hn}_{rn}"] = x
        res[name] = R
    if not mode:
        for hn in ("train_oof", "test"):
            v = IC["orders", hn] - IC["base", hn]; v = v[np.isfinite(v)]; res[f"orders_minus_base_rank_{hn}"] = [round(float(x), 4) for x in (v.mean(), *np.percentile(v[rng.integers(0, v.size, (1000, v.size))].mean(1), [2.5, 97.5]))]
    json.dump(res, open(f"{out}/{side}_{h}{'_' + mode if mode else ''}.json", "w"), indent=1); print(side, h, mode, "done", flush=True)


if __name__ == "__main__":
    pack() if stage == "pack" else run(int(sys.argv[4]), sys.argv[5], sys.argv[6] if len(sys.argv) > 6 else "")
