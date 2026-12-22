"""2023 discovery: first qualifying entry per event (near high <=300 bp, run-up >= 5000 bp, after tau; optional absorb_b10 >= 0.5), Nasdaq-mid path to 15:55,
short round trip under stops {1000, 2000, 4000, 8000, none}; cost = Nasdaq spread at entry/exit (mean) + 2c locate + ~1.3c fees per share."""
import os, numpy as np, pandas as pd
CACHE = "../../../Terminal/replay_terminal/cache/mbo/feed"
d = pd.read_parquet("screen_day_2023_s10.parquet")
NS = 16 * 3600 + 2
ALL = {}
for ab in (0, 0.5):
    q = d[(d.dd_hod > -300) & (d.ru_lod >= 5000) & ((d.absorb_b10 >= ab) if ab else True)]
    first = q.sort_values("k").groupby(["ticker", "date"]).head(1)
    res = {s: [] for s in (1000, 2000, 4000, 8000, 1e9)}
    tk = []
    for r in first.itertuples():
        z = np.load(os.path.join(CACHE, f"{r.ticker}_{r.date}.v4.npz"))
        k = (z["t"] / 1000).astype(int)
        bid = pd.Series(z["bid1"], index=k).groupby(level=0).last().reindex(range(NS)).ffill().values
        ask = pd.Series(z["ask1"], index=k).groupby(level=0).last().reindex(range(NS)).ffill().values
        e, x = r.k + 1, int(11.917 * 3600)
        if x <= e: continue
        ent = bid[e]
        path = ask[e:x + 1]
        cost = (200 + 130) / ent / 100  # cents/share -> bp-ish: (3.3c / price) in bp
        cost_bp = 3.3 / (ent * 100) * 1e4
        for s in res:
            hit = np.nonzero(path >= ent * (1 + s / 1e4))[0]
            cov = path[hit[0]] if len(hit) else path[-1]
            res[s].append((ent / cov - 1) * 1e4 - cost_bp)
        tk.append(r.ticker)
    tk = np.array(tk); ALL[ab] = res
    print(f"absorb>={ab}: events {len(tk)} tickers {len(set(tk))}")
    rng = np.random.default_rng(0)
    for s, v in res.items():
        v = np.array(v); df = pd.DataFrame({"t": tk, "v": v}).groupby("t").v.agg(["sum", "count"])
        i = rng.integers(0, len(df), (1000, len(df))); b = df["sum"].values[i].sum(1) / df["count"].values[i].sum(1)
        print(f"  stop {s:>10}: mean {v.mean():7.0f}  median {np.median(v):6.0f}  win {np.mean(v>0):.2f}  CI [{np.percentile(b,2.5):.0f},{np.percentile(b,97.5):.0f}]")
import plotly.graph_objects as go
fig = go.Figure()
for ab, res in ALL.items():
    for s, v in res.items():
        lab = f"absorb>={ab} stop {'none' if s > 1e8 else int(s)} (n={len(v)})"
        fig.add_trace(go.Box(y=v, name=lab, boxpoints="outliers"))
fig.update_layout(title="2023 discovery screen: first near-high short per event to 15:55, by stop (Nasdaq bid/ask, 3.3c/share costs), bp per trade",
                  yaxis_title="short round trip, bp")
fig.write_html("charts/moon_mbo_screen_stop_sim_2023.html", include_plotlyjs=True)
