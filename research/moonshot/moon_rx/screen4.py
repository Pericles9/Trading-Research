"""Screen 4 (discovery 2020-22): gap-at-open short. Entry fixed clock after the open, gap = first RTH print / prior RTH close - 1
(knowable at 09:30). Selection note: the archive keeps names whose RTH high >= +30%; with gap >= 30% that is already met at the open,
so the screen does not lean on the selection's future (it would for gap < 30%)."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "research/moonshot/moon_rx")
from sim import load, sim, report
df = load([2020, 2021, 2022])
df = df[df.gap >= 0.3]
df["gb"] = pd.cut(df.gap, [0.3, 0.45, 0.6, 0.8, 1.0, 1.5, 100])
print("events gap>=30%:", len(df))
rows = []
for em in [331, 335, 345, 360]:
    for hold in [5, 15, 30, 60, 120, None]:
        r = sim(df, "short", entry_min=np.full(len(df), em), hold=hold)
        for k, g in df.groupby("gb", observed=True):
            rr = report(g, r.loc[g.index], f"e{em} h{hold} {k}")
            rows.append({**rr, "em": em, "hold": hold, "gb": str(k)})
t = pd.DataFrame(rows)
t.to_csv("research/moonshot/moon_rx/screen4.csv", index=False)
print(t.pivot_table(index=["gb", "em"], columns="hold", values="mean_bp", dropna=False).round(0).to_string())
print(t[t.hold.isna()][["label", "n", "tick", "mean_bp", "med_bp", "lo", "hi", "win"]].to_string(index=False))
# per-year for gap>=0.6, e331 to close
g = df[df.gap >= 0.6]
r = sim(g, "short", entry_min=np.full(len(g), 331))
for y, gg in g.groupby("year"):
    print(y, report(gg, r.loc[gg.index], "gap60 e331 close"))
for lc in [0, 2, 5, 10]:
    r = sim(g, "short", entry_min=np.full(len(g), 331), locate_c=lc)
    print("locate", lc, report(g, r, "gap60"))
for stop in [0.2, 0.3, 0.5, 1.0]:
    r = sim(g, "short", entry_min=np.full(len(g), 331), stop=stop)
    print("stop", stop, report(g, r, "gap60"), (r.why == "stop").mean().round(3))
for tr in [0.1, 0.2, 0.3]:
    r = sim(g, "short", entry_min=np.full(len(g), 331), trail=tr)
    print("trail", tr, report(g, r, "gap60"))
for tg in [0.1, 0.2, 0.3]:
    r = sim(g, "short", entry_min=np.full(len(g), 331), target=tg)
    print("target", tg, report(g, r, "gap60"))
r = sim(g, "short", entry_min=np.full(len(g), 331))
g = g.assign(net=r.net, mfe=r.mfe, mae=r.mae)
g.to_parquet("research/moonshot/moon_rx/gap60_disc.parquet")
print(g[["net", "mfe", "mae"]].describe(percentiles=[.05, .25, .5, .75, .95]).round(3))
for col, bins in [("pc", [0, 1, 2, 5, 10, 1e4]), ("shs_shares_outstanding", [0, 5e6, 2e7, 1e8, 1e12]), ("n_prior", [-1, 0, 2, 10, 500]), ("tau_min", [0, 120, 240, 300, 330])]:
    for k, gg in g.groupby(pd.cut(g[col], bins), observed=True):
        print(col, k, report(gg, gg[["net"]], ""))
