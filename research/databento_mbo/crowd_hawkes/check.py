"""Planted crowd over a drifting background: does the fit give the known answer back, and does the placebo give none?"""
import sys
import numpy as np
from .core import em, mass, memory, simulate

def jitter(rng, t, T, block=120.0):
    return np.minimum((t // block) * block + rng.uniform(0, block, t.size), T - 1e-6)

def fit(days, beta, T, K=2):
    X, W, C = [], [], 0
    for t, k in days:
        q = t[k == 0]; w = 1 / q.size
        X.append(np.c_[memory(t, k, K, beta, q), np.ones(q.size, np.float32)]); W.append(np.full(q.size, w)); C = C + w * np.r_[mass(t, k, K, beta, T), T]
    return em(np.concatenate(X), np.concatenate(W), C)

if __name__ == "__main__":
    rng = np.random.default_rng(1); T = 23400.0; hl = np.array([.01, .1, 1, 10, 60, 600]); beta = np.log(2) / hl
    A = np.zeros((2, 2, 6)); A[0, 0] = [.05, .05, .1, .15, .1, 0]; A[1, 1] = [.05, .05, .1, .15, .1, 0]; A[1, 0] = [0, 0, .05, 0, 0, 0]
    mu = lambda t: .15 * (1 + .9 * np.sin(2 * np.pi * t / 5000)) + .3 * np.exp(-t / 1200)
    days = [simulate(rng, T, mu, .7, A, beta) for _ in range(12)]
    np.set_printoptions(precision=3, suppress=True)
    a = fit(days, beta, T); print("events", [d[0].size for d in days]); print("truth own", A[0, 0], "cross", A[1, 0]); print("fit   own", a[:6], "cross", a[6:12])
    pl = []
    for t, k in days:
        u = np.concatenate([jitter(rng, t[k == j], T) for j in (0, 1)]); v = np.repeat([0, 1], [(k == 0).sum(), (k == 1).sum()]); o = np.argsort(u); pl.append((u[o], v[o]))
    p = fit(pl, beta, T); print("placebo own", p[:6], "cross", p[6:12])
    print("human-speed own: truth .35 fit %.3f placebo %.3f" % (a[2:5].sum(), p[2:5].sum()))
