"""Planted check of the block background: python -m ...check2 BLOCK_SECONDS"""
import sys
import numpy as np
from .check import jitter
from .core import em_blocks, mass, memory, simulate

rng = np.random.default_rng(1); T = 23400.0; hl = np.array([.01, .1, 1, 10, 60]); beta = np.log(2) / hl; BL = float(sys.argv[1])
A = np.zeros((2, 2, 5)); A[0, 0] = [.05, .05, .1, .15, .1]; A[1, 1] = A[0, 0]; A[1, 0, 2] = .05
mu = lambda t: .15 * (1 + .9 * np.sin(2 * np.pi * t / 5000)) + .3 * np.exp(-t / 1200)
def fit(days):
    X, W, C, B, L = [], [], 0, [], []; nb = int(np.ceil(T / BL))
    for i, (t, k) in enumerate(days):
        q = t[k == 0]; w = 1 / q.size
        X.append(memory(t, k, 2, beta, q)); W.append(np.full(q.size, w)); C = C + w * mass(t, k, 2, beta, T); B.append(i * nb + (q // BL).astype(int)); L.append(np.full(nb, w * BL))
    return em_blocks(np.concatenate(X), np.concatenate(W), C, np.concatenate(B), np.concatenate(L))[0]
days = [simulate(rng, T, mu, .7, A, beta) for _ in range(8)]
np.set_printoptions(precision=3, suppress=True)
a = fit(days); pl = []
for t, k in days:
    u = np.concatenate([jitter(rng, t[k == j], T) for j in (0, 1)]); v = np.repeat([0, 1], [(k == 0).sum(), (k == 1).sum()]); o = np.argsort(u); pl.append((u[o], v[o]))
p = fit(pl)
print(f"block {BL:.0f}s  truth own {A[0,0]} cross {A[1,0]}\n  fit own {a[:5]} cross {a[5:]}\n  placebo own {p[:5]} cross {p[5:]}")
