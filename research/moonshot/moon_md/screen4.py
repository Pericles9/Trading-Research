"""moon_md screen 4 (DISCOVERY 2020-2022 ONLY): the gap-up fade on T+1, T+2, T+3 (and T0 itself as a reference), and a T+1 10:00 bounce short."""
import numpy as np, pandas as pd, pathlib
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet"); df["d"] = pd.to_datetime(df.d)
df = df[(df.d >= "2020-01-01") & (df.d <= "2022-12-31")].copy()
L = np.log(1.8); ca = np.zeros(len(df), bool)
for a, b in [("m1_close", "0_open"), ("0_close", "1_open"), ("1_close", "2_open"), ("2_close", "3_open")]:
    ca |= (np.abs(np.log(df[b] / df[a])) >= L).fillna(False).values
df = df[~ca].copy()
sp = df.spread_close_bp.fillna(df.spread_close_bp.median()).clip(lower=5)
def show(lab, ent, ex, m):
    m = m & np.isfinite(ent) & np.isfinite(ex) & (ent >= 1.0)
    net = ((1 - ex / ent) * 1e4 - sp - 0.033 / ent * 1e4)[m]
    yr = df.loc[m].groupby(df.loc[m, "d"].dt.year).apply(lambda x: round(net[x.index].mean())).to_dict()
    print(f"{lab:50s} n={m.sum():5d} tk={df.loc[m,'ticker'].nunique():4d} mean {net.mean():6.0f} med {net.median():6.0f} win {np.mean(net>0):.2f} by-year {yr}")
for o, prev in ((0, "m1"), (1, "0"), (2, "1"), (3, "2")):
    gap = df[f"{o}_open"] / df[f"{prev}_close"] - 1
    for g0 in (0.10, 0.15, 0.25):
        show(f"T+{o} open short, gap>={g0}, ->close", df[f"{o}_open"], df[f"{o}_close"], (gap >= g0).values)
o1 = df["1_open"]
for x in (0.05, 0.10, 0.20):
    m = ((df["1_p1000"] >= o1 * (1 + x)) & (df["1_p1000"] > df["0_close"])).values
    show(f"T+1 10:00 short if up>={x} from open, ->close", df["1_p1000"], df["1_close"], m)
