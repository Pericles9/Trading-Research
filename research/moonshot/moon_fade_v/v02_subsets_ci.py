"""moon_fade_v: ticker-clustered 95% intervals (2000 bootstrap reps over tickers) of mean net bp on subsets of the moon_fade trades joined in v01."""
from pathlib import Path
import numpy as np, pandas as pd
df = pd.read_parquet(Path(__file__).parent / "out" / "v01_trades_joined.parquet")
df["ssr_rth"] = (df.lo_rth <= 0.9 * df.pc) | df.ssr_carry
df["split_day"] = df.split_age_d <= 3
df["tiny_or_unknown"] = (df.mcap_m < 10) | df.mcap_m.isna()

def ci(g, reps=2000, seed=0):
    if len(g) < 5: return (np.nan, np.nan)
    rng = np.random.default_rng(seed); tk = g.ticker.values; u = np.unique(tk)
    s = g.groupby("ticker").net_bp.agg(["sum", "size"]).loc[u]
    S, N = s["sum"].values, s["size"].values
    idx = rng.integers(0, len(u), (reps, len(u)))
    m = S[idx].sum(1) / N[idx].sum(1)
    return tuple(np.round(np.quantile(m, [.025, .975])))

subs = {"all": lambda d: d, "not SSR (04:00 or carry)": lambda d: d[~d.ssr_any], "SSR (04:00 or carry)": lambda d: d[d.ssr_any],
        "not SSR (RTH or carry)": lambda d: d[~d.ssr_rth], "no split day (post-hoc)": lambda d: d[~d.split_day],
        "mcap>=10M known": lambda d: d[~d.tiny_or_unknown], "mcap>=10M & not SSR": lambda d: d[~d.tiny_or_unknown & ~d.ssr_any]}
for run in ["open23", "open24", "crack23", "crack24"]:
    g0 = df[df.run == run]
    for k, f in subs.items():
        g = f(g0)
        print(f"{run:8s} {k:28s} n={len(g):5d} tk={g.ticker.nunique():4d} mean={g.net_bp.mean():7.0f} CI_tk={ci(g)} pnl={g.pnl_usd.sum():9.0f} win={(g.net_bp>0).mean():.2f}")
