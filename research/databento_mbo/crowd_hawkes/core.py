"""Hawkes fit with fixed half-lives: rate(t) = sum_j a_j S_j(t), S_j = sum over parents of b exp(-b (t - t_parent)); a_j = children per parent. EXPLORATION (config/crowd_hawkes.json)."""
import numba as nb
import numpy as np


@nb.njit(cache=True)
def memory(src_t, src_k, K, beta, q):
    """S[source, beta] just BEFORE each query time (parents strictly earlier). src_t and q ascending."""
    B = beta.size; out = np.zeros((q.size, K * B), np.float32); r = np.zeros((K, B)); last = 0.0; i = 0
    for m in range(q.size):
        while i < src_t.size and src_t[i] < q[m]:
            for b in range(B):
                r[:, b] *= np.exp(-beta[b] * (src_t[i] - last))
                r[src_k[i], b] += beta[b]
            last = src_t[i]; i += 1
        for b in range(B):
            f = np.exp(-beta[b] * (q[m] - last))
            for k in range(K):
                out[m, k * B + b] = r[k, b] * f
    return out


def mass(src_t, src_k, K, beta, T):
    """Integral of each memory term over [0, T]."""
    return np.array([[(-np.expm1(-b * (T - src_t[src_k == k]))).sum() for b in beta] for k in range(K)]).ravel()


def em(X, w, C, it=400):
    """Maximum likelihood, non-negative: X rows are memories at the child events (weight w), C the matching integrals."""
    a = np.full(X.shape[1], w.sum() / C.clip(1e-12).sum() / 2)
    for _ in range(it):
        lam = X @ a
        a = a * ((w / np.maximum(lam, 1e-12)) @ X) / np.maximum(C, 1e-12)
    return a


def simulate(rng, T, mu_fn, mu_max, A, beta):
    """Cluster simulation: A[parent][child][b] = children per parent."""
    out = []
    n = A.shape[0]
    for k in range(n):
        t = rng.uniform(0, T, rng.poisson(mu_max * T)); t = t[rng.uniform(0, mu_max, t.size) < mu_fn(t)]
        gen = [(t, k)]
        while gen:
            t, p = gen.pop(); out.append((t, np.full(t.size, p)))
            for c in range(n):
                for b in range(beta.size):
                    kids = np.repeat(t, rng.poisson(A[p, c, b], t.size)); kids = kids + rng.exponential(1 / beta[b], kids.size); kids = kids[kids < T]
                    if kids.size:
                        gen.append((kids, c))
    t = np.concatenate([x[0] for x in out]); k = np.concatenate([x[1] for x in out]); o = np.argsort(t)
    return t[o], k[o].astype(np.int64)


def em_blocks(X, w, C, blk, L, it=250):
    """As em, plus a free constant background in every (day, time block): w-weighted length L per block. Keeps slow drift out of the crowd terms."""
    n = L.size; a = np.full(X.shape[1], .02); m = .5 * np.bincount(blk, w, n) / np.maximum(L, 1e-12)
    for _ in range(it):
        r = w / np.maximum(X @ a + m[blk], 1e-12)
        a = a * (r @ X) / np.maximum(C, 1e-12); m = m * np.bincount(blk, r, n) / np.maximum(L, 1e-12)
    return a, m
