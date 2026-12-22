"""Screen 6 (discovery 2020-22): cross-name regime. For each RTH crosser i, the mean log return of the day's EARLIER crossers j
from their own tau_j+5 to tau_i (knowable at tau_i): 'follow-through' of the day. Does it predict i's short-to-close / long-30 net?"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim, report, LP
df = load([2020, 2021, 2022])
ft = np.full(len(df), np.nan); nft = np.zeros(len(df))
pos = {r: k for k, r in enumerate(df.row.values)}
for d, g in df.groupby("d"):
    rows, taus = g.row.values, g.tau_min.values
    for i in range(len(g)):
        ti = taus[i]
        vals = []
        for j in range(len(g)):
            tj = taus[j] + 5
            if j == i or tj >= ti - 1: continue
            a, b = LP[rows[j], tj], LP[rows[j], ti - 1]
            if a > 0 and b > 0: vals.append(np.log(b / a))
        if vals:
            ft[pos[rows[i]]] = np.mean(vals); nft[pos[rows[i]]] = len(vals)
df["ft"] = ft; df["nft"] = nft
A = df[(df.tau_min >= 335) & (df.tau_min <= 690)]
for side, kw in [("short", dict(delay=5)), ("long", dict(delay=5, hold=30)), ("short30", dict(delay=5, hold=30))]:
    r = sim(A, "short" if side.startswith("short") else "long", **kw)
    g = A.assign(net=r.net)
    print("\n==", side, report(g, g[["net"]], "all"))
    for k, gg in g.groupby(pd.cut(g.ft, [-5, -0.3, -0.15, -0.05, 0.05, 0.15, 5]), observed=True):
        print("  ft", k, report(gg, gg[["net"]], ""))
    for k, gg in g.groupby(pd.cut(g.nft, [-1, 0, 2, 5, 10, 500]), observed=True):
        print("  nft", k, report(gg, gg[["net"]], ""))
