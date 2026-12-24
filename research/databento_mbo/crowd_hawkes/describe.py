"""Who triggers whom.   python -m ...describe EVENTS OUT half(fit|test) child(buy|sell)"""
import glob, json, sys
import numpy as np
from .check import jitter
from .core import em_blocks, mass, memory
from .extract import CFG, T0, T1

HL = np.array([.01, .1, 1, 10, 60]); BETA = np.log(2) / HL; T = float(T1 - T0); BL = 600.0; CAP = 700; K = 8
ev, out, half, child = sys.argv[1:5]; kids = (0, 1) if child == "buy" else (2, 3)
rng = np.random.default_rng(CFG["seed"]); nb = int(np.ceil(T / BL))


def design(t, k, i):
    q = t[np.isin(k, kids)]
    if q.size < 50:
        return None
    n = min(q.size, CAP); s = np.sort(rng.choice(q.size, n, replace=False)); qs = q[s]
    return memory(t, k, K, BETA, qs), np.full(n, 1 / n), mass(t, k, K, BETA, T) / q.size, i * nb + (qs // BL).astype(int), np.full(nb, BL / q.size)


def fit(D, m):
    C = sum(x[2] * c for x, c in zip(D, m))
    return em_blocks(X, np.concatenate([x[1] * c for x, c in zip(D, m)]), C, blk, np.concatenate([x[4] * c for x, c in zip(D, m)]) + 1e-15, 120)[0]


files = sorted(glob.glob(f"{ev}/{half}_*.npz")); real, plac = [], []
for f in files:
    z = np.load(f); t, k = z["t"], z["k"].astype(np.int64)
    r = design(t, k, len(real))
    if r is None:
        continue
    real.append(r)
    u = jitter(rng, t, T); o = np.argsort(u); plac.append(design(u[o], k[o], len(plac)))
res = {"days": len(real), "half_lives": HL.tolist(), "sources": CFG["sources"]}
for name, D in (("placebo", plac), ("real", real)):
    X = np.concatenate([x[0] for x in D]); blk = np.concatenate([x[3] for x in D]); n = len(D)
    res[name] = fit(D, np.ones(n)).reshape(K, -1).tolist()
    if name == "real":
        res["boot"] = [fit(D, np.bincount(rng.integers(0, n, n), minlength=n).astype(float)).reshape(K, -1).tolist() for _ in range(16)]
json.dump(res, open(f"{out}/describe_{half}_{child}.json", "w")); print(half, child, "days", n)
