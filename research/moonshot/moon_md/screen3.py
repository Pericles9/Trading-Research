"""moon_md screen 3 (DISCOVERY 2020-2022 ONLY): what conditions the T+1 open short (cover T+1 close), features known at the T+1 open; and T+1 bounce shorts."""
import numpy as np, pandas as pd, pathlib
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet"); df["d"] = pd.to_datetime(df.d)
df = df[(df.d >= "2020-01-01") & (df.d <= "2022-12-31")].copy()
L = np.log(1.8); ca = np.zeros(len(df), bool)
for a, b in [("m1_close", "0_open"), ("0_close", "1_open"), ("1_close", "2_open"), ("2_close", "3_open")]:
    ca |= (np.abs(np.log(df[b] / df[a])) >= L).fillna(False).values
df = df[~ca].copy()
sp = df.spread_close_bp.fillna(df.spread_close_bp.median()).clip(lower=5)
o1 = df["1_open"]
net = (1 - df["1_close"] / o1) * 1e4 - sp - 0.033 / o1 * 1e4
df["net"] = net
feats = {"gap": df["1_open"] / df["0_close"] - 1, "gain": df["0_close"] / df["m1_close"] - 1, "fade": df["0_close"] / df["0_hiall"], "px": o1,
         "logdollar0": np.log10(df["0_dollar"]), "postmove": df["0_postlast"] / df["0_close"] - 1, "pre_rel_vol": df["1_prevol"] / df["0_vol"],
         "open_vs_T0hi": df["1_open"] / df["0_hiall"], "mom": df.momentum_pct, "spread": sp, "pre_vs_prehi": df["1_prelast"] / df["1_prehi"]}
for k, v in feats.items():
    q = pd.qcut(v.rank(method="first"), 5, labels=False)
    s = df.groupby(q)["net"].agg(["count", "mean", "median"]).round(0)
    edges = v.groupby(q).agg(["min", "max"]).round(3)
    print(k, " | ".join(f"[{edges.iloc[i,0]},{edges.iloc[i,1]}] n{int(s.iloc[i,0])} m{s.iloc[i,1]:.0f} md{s.iloc[i,2]:.0f}" for i in range(len(s))))
print()
g = feats["gap"]; ov = feats["open_vs_T0hi"]
for gl in (0.1, 0.15):
    for ol in (0.0, 0.8, 0.9, 1.0):
        m = (g >= gl) & (ov >= ol)
        x = df.loc[m, "net"]
        print(f"gap>={gl} open/T0hi>={ol}: n {m.sum()} mean {x.mean():.0f} med {x.median():.0f} win {np.mean(x>0):.2f}  by year", df[m].groupby(df[m].d.dt.year)["net"].agg(["count", "mean"]).round(0).values.tolist())
