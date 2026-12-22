"""moon_md screen chart (DISCOVERY 2020-22 only): distribution of approximate net bp for the short horizons from the minute-bar screen, by horizon, with n. Not engine results."""
import numpy as np, pandas as pd, pathlib, plotly.graph_objects as go
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet"); df["d"] = pd.to_datetime(df.d)
df = df[(df.d >= "2020-01-01") & (df.d <= "2022-12-31")].copy()
ca = pd.read_parquet(D / "ca_flags.parquet").set_index("key").ca_flag
df["ca"] = (df.ticker + ":" + df.d.dt.strftime("%Y-%m-%d")).map(ca).fillna(False).values
sp = df.spread_close_bp.fillna(df.spread_close_bp.median()).clip(lower=5)
e = df["0_p1555"]
rows = [("T0 15:55 to T+1 open", e, df["1_open"], 1), ("T0 15:55 to T+1 close", e, df["1_close"], 1), ("T0 15:55 to T+3 close", e, df["3_close"], 3),
        ("T+1 open to T+1 close", df["1_open"], df["1_close"], 0), ("T+1 open to T+1 close, gap>=15%", df["1_open"].where(df["1_open"] / df["0_close"] >= 1.15), df["1_close"], 0)]
fig = go.Figure()
for lab, a, b, nights in rows:
    for flag in (False, True):
        m = np.isfinite(a) & np.isfinite(b) & (df.ca == flag)
        net = ((1 - b / a) * 1e4 - sp - 0.033 / a * 1e4 - nights * 38.0)[m]
        y = np.sign(net) * np.log10(1 + np.abs(net))
        fig.add_trace(go.Box(y=y, name=f"{lab}<br>{'CA-flagged' if flag else 'unflagged'} n={m.sum()}", boxpoints="outliers", boxmean=True,
                             marker_color="#c0392b" if flag else "#2c3e50"))
fig.update_layout(title="moon_md SCREEN (minute bars, approx. costs, 2020-22): short net bp, signed log10(1+|bp|) axis; mean dashed. Not an engine backtest.",
                  yaxis_title="sign(net) * log10(1 + |net bp|)", height=700, showlegend=False)
fig.write_html(D / "charts" / "moon_md_screen_short_horizons_2020_22.html", include_plotlyjs=True)
print("ok")
