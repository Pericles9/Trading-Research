"""moon_md screen 1 (DISCOVERY 2020-2022 ONLY): short-side multi-day returns from the minute-bar table, approximate costs. Hypotheses, not results."""
import numpy as np, pandas as pd, pathlib
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet")
df["d"] = pd.to_datetime(df.d)
df = df[(df.d >= "2020-01-01") & (df.d <= "2022-12-31")].copy()
print("discovery events", len(df), "tickers", df.ticker.nunique())
sp = df.spread_close_bp.fillna(df.spread_close_bp.median()).clip(lower=5)

def boot_ci(x, tick, reps=1000, seed=0):
    x = pd.Series(np.asarray(x, float), index=tick.values).dropna()
    g = x.groupby(level=0)
    s, n = g.sum().values, g.count().values
    rng = np.random.default_rng(seed); k = len(s)
    m = [s[i].sum() / n[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))]
    return np.quantile(m, [0.025, 0.975])

def report(name, gross_bp, mask=None, px=None, nights=0):
    m = np.isfinite(gross_bp) if mask is None else (mask & np.isfinite(gross_bp))
    p = df.loc[m, "0_p1555"] if px is None else px[m]
    cost = sp[m] + 2 * 0.0065 / p * 1e4 + 2.0 / p * 1e2 * 1e2 / 1e4 * 1e2 / 1e2  # spread + fees(~0.65c/sh/side) + locate 2c
    cost = sp[m] + (2 * 0.0065 + 0.02) / p * 1e4 + (1.0 * nights * 1.4 / 365) * 1e4
    net = gross_bp[m] - cost
    lo, hi = boot_ci(net, df.loc[m, "ticker"])
    print(f"{name:55s} n={m.sum():5d} tk={df.loc[m,'ticker'].nunique():4d} gross mean {np.mean(gross_bp[m]):7.0f} med {np.median(gross_bp[m]):6.0f} | net mean {net.mean():7.0f} [{lo:6.0f},{hi:6.0f}] med {net.median():6.0f} win {np.mean(net>0):.2f} p1/p99 {np.percentile(net,1):7.0f}/{np.percentile(net,99):6.0f}")
    return net

e = df["0_p1555"]
R = {}
for lab, x in [("T0 15:55 -> T0 close", df["0_close"]), ("T0 15:55 -> T0 post last", df["0_postlast"]), ("T0 15:55 -> T+1 open", df["1_open"]), ("T0 15:55 -> T+1 10:00", df["1_p1000"]),
               ("T0 15:55 -> T+1 close", df["1_close"]), ("T0 15:55 -> T+2 close", df["2_close"]), ("T0 15:55 -> T+3 close", df["3_close"])]:
    nights = 0 if "T0" in lab.split("->")[1] else int(lab.split("T+")[1][0])
    R[lab] = report("SHORT " + lab, (1 - x / e) * 1e4, nights=nights)
print()
o1 = df["1_open"]
for lab, x, n in [("T+1 open -> T+1 10:00", df["1_p1000"], 0), ("T+1 open -> T+1 close", df["1_close"], 0), ("T+1 open -> T+2 close", df["2_close"], 1), ("T+1 open -> T+3 close", df["3_close"], 2),
                  ("T+1 10:00 -> T+1 close", df["1_close"], 0), ("T+2 open -> T+2 close", df["2_close"], 0), ("T+2 open -> T+3 close", df["3_close"], 1)]:
    ent = df["1_p1000"] if lab.startswith("T+1 10") else (df["2_open"] if lab.startswith("T+2") else o1)
    report("SHORT " + lab, (1 - x / ent) * 1e4, px=ent, nights=n)
print()
# conditioning on T+1 gap
gap = (df["1_open"] / df["0_close"] - 1)
for lo_, hi_ in [(-1, -0.15), (-0.15, -0.05), (-0.05, 0.0), (0.0, 0.05), (0.05, 0.15), (0.15, 10)]:
    m = (gap >= lo_) & (gap < hi_)
    report(f"SHORT T+1 open->T+1 close | gap [{lo_},{hi_})", (1 - df["1_close"] / o1) * 1e4, mask=m.values, px=o1, nights=0)
print()
fade = df["0_close"] / df["0_hiall"]
gain = df["0_close"] / df["m1_close"] - 1
for nm, var, edges in [("T0 close/high", fade, [0, .5, .65, .8, .9, 1.01]), ("T0 close/prev close-1", gain, [-1, 0, .2, .5, 1, 100]), ("T0 15:55 px", e, [0, 1, 2, 5, 10, 1e6]),
                       ("momentum_pct", df.momentum_pct, [0, 40, 60, 100, 200, 1e9])]:
    for a, b in zip(edges[:-1], edges[1:]):
        m = ((var >= a) & (var < b)).values
        report(f"SHORT T0 15:55->T+1 close | {nm} [{a},{b})", (1 - df["1_close"] / e) * 1e4, mask=m, nights=1)
    print()
