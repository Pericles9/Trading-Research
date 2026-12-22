"""moon_mbo_v: ticker-clustered 95% bootstrap CI of mean net bp for subsets of an ssr_<hash>.csv (written by ssr_borrow.py). Usage: subset_ci.py out/ssr_<hash>.csv"""
import sys
import numpy as np, pandas as pd


def ci(g, reps=2000, seed=0):
    rng = np.random.default_rng(seed)
    by = g.groupby("ticker").net_bp.agg(["sum", "count"])
    s, c = by["sum"].values, by["count"].values
    k = len(s)
    m = [s[i].sum() / c[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))]
    return g.net_bp.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)


if __name__ == "__main__":
    t = pd.read_csv(sys.argv[1])
    anyssr = t.ssr_today.fillna(False).astype(bool) | (t.ssr_carry == 1) | t.ssr_bid.fillna(False).astype(bool)
    for name, g in [("all", t), ("no SSR state (today/carry/bid)", t[~anyssr]), ("no SSR, carry known", t[~anyssr & t.ssr_carry.notna()]),
                    ("SSR carried from T-1", t[t.ssr_carry == 1]), ("SSR triggered earlier today", t[t.ssr_today.fillna(False).astype(bool)]),
                    ("no SSR & shares out >= 10M", t[~anyssr & (t.shs_shares_outstanding >= 10e6)]),
                    ("reverse split within 365d", t[t.spl_reverse_split_365d.fillna(False).astype(bool)]),
                    ("no reverse split within 365d", t[~t.spl_reverse_split_365d.fillna(False).astype(bool)])]:
        m, lo, hi = ci(g)
        print(f"{name}: n={len(g)} tickers={g.ticker.nunique()} mean {m:.0f} bp [{lo:.0f}, {hi:.0f}] total ${g.pnl_usd.sum():,.0f} win {100*(g.net_bp>0).mean():.0f}%")
