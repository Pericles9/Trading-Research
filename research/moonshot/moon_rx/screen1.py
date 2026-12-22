"""Screen 1: baseline short/long after the +30% crossing, by context bucket (discovery 2020-22 only)."""
import numpy as np, pandas as pd
df = pd.read_parquet("research/moonshot/moon_rx/screen.parquet")
df = df[df.d < "2023-01-01"].copy()  # DISCOVERY ONLY
df["year"] = df.d.dt.year
# context features (all knowable at tau or before)
df["tod"] = df.tau_min  # minutes from 04:00
df["pre_share"] = df.vol_pre_tau / df.vol_day.where(df.vol_day > 0)  # NOT knowable (day vol) - diagnostic only
df["gap"] = df.open_px / df.pc - 1
df["dow"] = df.d.dt.dayofweek
df["n_same_day"] = df.groupby("d").ticker.transform("count")  # NOT knowable in full; knowable version below
df = df.sort_values(["d", "tau_min"])
df["n_crossed_before"] = df.groupby("d").cumcount()  # names that crossed earlier today (knowable at tau)
df["logpx"] = np.log10(df.pc)
df["mcap"] = df.shs_shares_outstanding * df.pc
df["si_pct"] = df.si_shares_short / df.shs_shares_outstanding

def costs(dl):
    sp = df[f"sp_e{dl}"].fillna(df.sp_tau)
    return sp.clip(upper=2000) / 1e4 + 0.0010  # full spread + ~10bp fees/slippage proxy

def short_net(dl, h):
    return -(np.exp(df[f"r{dl}_{h}"]) - 1) - costs(dl)
def long_net(dl, h):
    return (np.exp(df[f"r{dl}_{h}"]) - 1) - costs(dl)

def clus_ci(x, tick, reps=300, seed=0):
    m = pd.DataFrame({"x": x, "t": tick}).dropna()
    if len(m) < 20: return (np.nan, np.nan)
    g = m.groupby("t").x.agg(["sum", "count"])
    rng = np.random.default_rng(seed); s = g["sum"].values; c = g["count"].values; k = len(g)
    bs = [s[i].sum() / c[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))]
    return np.percentile(bs, [2.5, 97.5])

print("n events discovery", len(df), "tickers", df.ticker.nunique())
print("\n== baseline (all events): mean net bp, short side; rows=delay min, cols=horizon ==")
tab = {}
for dl in [0, 1, 5, 15, 30]:
    tab[dl] = {h: 1e4 * short_net(dl, h).mean() for h in [1, 5, 15, 30, 60, 120, "cl"]}
print(pd.DataFrame(tab).T.round(0))
print("median short"); print(pd.DataFrame({dl:{h:1e4*short_net(dl,h).median() for h in [1,5,15,30,60,120,"cl"]} for dl in [0,1,5,15,30]}).T.round(0))
print("long mean"); print(pd.DataFrame({dl:{h:1e4*long_net(dl,h).mean() for h in [1,5,15,30,60,120,"cl"]} for dl in [0,1,5,15,30]}).T.round(0))
print("median spread at tau bp", df.sp_tau.median())

def bucket_report(col, bins, dl=5, h="cl", side="short"):
    x = short_net(dl, h) if side == "short" else long_net(dl, h)
    b = pd.cut(df[col], bins) if not isinstance(bins, str) else df[col]
    out = []
    for k, idx in df.groupby(b, observed=True).groups.items():
        xx = x.loc[idx]; lo, hi = clus_ci(xx.values, df.loc[idx, "ticker"].values)
        out.append((str(k), xx.notna().sum(), df.loc[idx, "ticker"].nunique(), round(1e4 * xx.mean()), round(1e4 * xx.median()), (np.round(1e4*lo)), (np.round(1e4*hi)), round((xx > 0).mean(), 2)))
    print(f"\n-- {side} d{dl} h{h} by {col}")
    print(pd.DataFrame(out, columns=["bucket", "n", "tick", "mean", "med", "lo", "hi", "win"]).to_string(index=False))

for side in ["short"]:
    for h in [30, "cl"]:
        bucket_report("tod", [0, 330, 360, 420, 540, 660, 720, 960], 5, h, side)
        bucket_report("n_crossed_before", [-1, 0, 2, 5, 10, 20, 200], 5, h, side)
        bucket_report("logpx", [-3, 0, 0.3, 0.7, 1, 3], 5, h, side)
        bucket_report("gap", [-1, 0.05, 0.15, 0.3, 0.6, 50], 5, h, side)
        bucket_report("mcap", [0, 1e7, 3e7, 1e8, 3e8, 1e12], 5, h, side)
        bucket_report("shs_shares_outstanding", [0, 3e6, 1e7, 3e7, 1e8, 1e11], 5, h, side)
        bucket_report("momentum_pct", [0, 40, 60, 100, 200, 1e5], 5, h, side)
        bucket_report("dow", "x", 5, h, side)
        bucket_report("year", "x", 5, h, side)
df.to_parquet("research/moonshot/moon_rx/screen_disc.parquet")
