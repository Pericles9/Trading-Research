"""moon_md event lists for engine runs. Pre-filters use ENTRY-TIME information only (T+1 opening gap; T0 15:55 gain), with slack below the strategy's own threshold (the strategy re-checks on ticks).
Writes lists for discovery (2020-01-01..2022-12-23, so T+1..T+3 stay in 2022 for nearly all) and confirmation (2023-01-01..2024-12-24, so nothing reaches the sealed 2025), plus a corporate-action flag file."""
import json, numpy as np, pandas as pd, pathlib
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet"); df["d"] = pd.to_datetime(df.d)
L = np.log(1.8); ca = np.zeros(len(df), bool)
for a, b in [("m1_close", "0_open"), ("0_close", "1_open"), ("1_close", "2_open"), ("2_close", "3_open"), ("0_close", "1_close"), ("1_close", "2_close"), ("2_close", "3_close")]:
    ca |= (np.abs(np.log(df[b] / df[a])) >= L).fillna(False).values
df["ca_flag"] = ca
df["key"] = df.ticker + ":" + df.d.dt.strftime("%Y-%m-%d")
df[["key", "ca_flag"]].to_parquet(D / "ca_flags.parquet")
gap1 = df["1_open"] / df["0_close"] - 1
gap2 = df["2_open"] / df["1_close"] - 1
gain = df["0_p1555"] / df["m1_close"] - 1
per = {"disc": ("2020-01-01", "2022-12-23"), "conf": ("2023-01-01", "2024-12-24")}
out = {}
for nm, (a, b) in per.items():
    inp = (df.d >= a) & (df.d <= b)
    for lab, m in (("gap1_10", gap1 >= 0.10), ("gap2_10", gap2 >= 0.10), ("gain_40", gain >= 0.40)):
        ev = df.loc[inp & m.fillna(False), "key"].tolist()
        out[f"{nm}_{lab}"] = ev
        print(nm, lab, len(ev))
json.dump(out, open(D / "event_lists.json", "w"), indent=0)
