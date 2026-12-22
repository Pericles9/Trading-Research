"""Chart (2023 discovery screen): per-event mean short round trip to 15:55 (Nasdaq mid/spread, 2c locate, no fees) by run-up-from-low bucket, near the
day high (within 3%), split by Nasdaq bid absorption 10 s (>= 0.5 vs = 0). Box = distribution of per-event means; n events per box in the label."""
import numpy as np, pandas as pd, plotly.graph_objects as go
d = pd.read_parquet("screen_day_2023_s10.parquet")
d = d[d.dd_hod > -300]
d["Sclose"] = -d.gclose - d.cclose - 200 / d.price
d["ru"] = pd.cut(d.ru_lod, [0, 2000, 5000, 10000, 1e9], labels=["<20%", "20-50%", "50-100%", ">100%"])
d["ab"] = np.where(d.absorb_b10 >= .5, "bid absorption >= 0.5", np.where(d.absorb_b10 == 0, "no absorption", "other"))
fig = go.Figure()
for ab in ("no absorption", "bid absorption >= 0.5"):
    s = d[d.ab == ab].groupby(["ticker", "date", "ru"], observed=True).Sclose.mean().reset_index()
    xs = [f"{r} (n={int((s.ru == r).sum())})" for r in s.ru]
    fig.add_trace(go.Box(x=s.ru.astype(str), y=s.Sclose, name=ab, boxpoints="outliers"))
    for r in s.ru.cat.categories:
        print(ab, r, (s.ru == r).sum(), round(s.Sclose[s.ru == r].mean()), round(s.Sclose[s.ru == r].median()))
fig.update_layout(boxmode="group", title="2023 discovery screen: short near the day high, hold to 15:55 (per-event mean, bp; Nasdaq mid/spread, 2c locate, no fees)",
                  yaxis_title="short round trip, bp (per event)", xaxis_title="run-up from day low at entry")
fig.write_html("charts/moon_mbo_screen_hodshort_by_runup.html", include_plotlyjs=True)
