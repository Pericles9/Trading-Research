"""Screen 5 (discovery 2020-22): gap>=60% short at 09:31 -> 15:55, by knowable context; and gap 30-60%."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim, report
df = load([2020, 2021, 2022])
# names with tau before 09:30 on that date = hot premarket count (knowable at the open), excluding self
pre = df[df.tau_min < 330].groupby("d").size().rename("n_pre_cross")
df = df.join(pre, on="d"); df["n_pre_cross"] = df.n_pre_cross.fillna(0) - (df.tau_min < 330)
df["pm_vol_share"] = df.vol_pre930 / df.vol_day  # hindsight denominator, diagnostic
for lo_g, hi_g in [(0.6, 100), (0.3, 0.6)]:
    g = df[(df.gap >= lo_g) & (df.gap < hi_g)]
    r = sim(g, "short", entry_min=np.full(len(g), 331)); g = g.assign(net=r.net)
    print(f"\n### gap [{lo_g},{hi_g})", report(g, g[["net"]], "all"))
    for col, bins in [("pc", [0, 1, 2, 5, 10, 1e4]), ("shs_shares_outstanding", [0, 5e6, 2e7, 1e8, 1e12]), ("n_prior", [-1, 0, 2, 10, 500]),
                      ("tau_min", [0, 120, 240, 300, 330]), ("n_pre_cross", [-1, 0, 2, 5, 100]), ("days_since_prior", [0, 3, 30, 365, 1e5]),
                      ("dow", None), ("si", [0, 0.02, 0.05, 0.1, 10])]:
        if col == "dow": g["dow"] = g.d.dt.dayofweek
        if col == "si": g["si"] = g.si_shares_short / g.shs_shares_outstanding
        b = pd.cut(g[col], bins) if bins else g[col]
        for k, gg in g.groupby(b, observed=True):
            rr = report(gg, gg[["net"]], "")
            print(f"  {col:24s} {str(k):22s} n={rr['n']:4d} tick={rr['tick']:4d} mean={rr['mean_bp']:7.0f} med={rr['med_bp']:7.0f} ci=[{rr['lo']},{rr['hi']}] win={rr['win']}")
