"""Screen 3 (discovery 2020-22): context buckets for short-to-15:55 (no stop) and long-30min, gross and net.
A: RTH crossers, entry tau+5. B: premarket crossers, entry at 09:31 / 09:45 / 10:00 (fixed clock)."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim, report, clus
df = load([2020, 2021, 2022])
df["px"] = df.pc
df["shs"] = df.shs_shares_outstanding
df["mcap"] = df.shs * df.pc
df["si"] = df.si_shares_short / df.shs

def buckets(sub, res, cols):
    sub = sub.assign(net=res.net, gross=res.net)  # gross filled below
    for col, bins in cols:
        b = pd.cut(sub[col], bins) if bins is not None else sub[col]
        rows = []
        for k, g in sub.groupby(b, observed=True):
            x = g.net.dropna()
            if len(x) < 30: continue
            lo, hi = clus(x.values, g.loc[x.index, "ticker"].values)
            rows.append((str(k), len(x), g.ticker.nunique(), round(1e4*x.mean()), round(1e4*x.median()), round(1e4*lo), round(1e4*hi), round((x>0).mean(),2)))
        print(f"  by {col}:"); print(pd.DataFrame(rows, columns=["b","n","tick","mean","med","lo","hi","win"]).to_string(index=False))

COLS = [("px", [0, 1, 2, 5, 10, 1000]), ("gap", [-1, 0.05, 0.15, 0.3, 0.6, 50]), ("n_crossed_before", [-1, 0, 2, 5, 10, 20, 500]),
        ("n_prior", [-1, 0, 1, 3, 10, 500]), ("shs", [0, 5e6, 2e7, 1e8, 1e12]), ("mcap", [0, 2e7, 1e8, 5e8, 1e13]),
        ("tau_min", [0, 240, 300, 330, 360, 420, 540, 660, 720]), ("si", [0, 0.02, 0.05, 0.1, 0.2, 10]), ("year", None),
        ("spl_reverse_split_365d", None), ("flg_dilution_form_before_t0", None)]

A = df[df.tau_min >= 330]
B = df[df.tau_min < 330]
for name, sub, kw in [("A short RTH crossers tau+5 -> 15:55", A, dict(side="short", delay=5)),
                      ("A long RTH crossers tau+5 30min", A, dict(side="long", delay=5, hold=30)),
                      ("B short premkt crossers 09:31 -> 15:55", B, dict(side="short", entry_min=np.full(len(B), 331))),
                      ("B short premkt crossers 10:00 -> 15:55", B, dict(side="short", entry_min=np.full(len(B), 360))),
                      ("B long premkt crossers 09:31 30min", B, dict(side="long", entry_min=np.full(len(B), 331), hold=30))]:
    r = sim(sub, **kw)
    r0 = sim(sub, fee_ps=0.0, locate_c=0.0, **kw)  # spread only
    print("\n==", name, report(sub, r, "net"), "| spread-only:", report(sub, r0, "sp-only")["mean_bp"])
    buckets(sub, r, COLS)
