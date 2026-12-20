"""Charts of the resting-order study (Plotly, standalone HTML, one per file, shared offline plotly.min.js). Contract (file, question, encoding, n shown, failure look) is in REPORT.md
section 'Chart contract'. python -m research.databento_mbo.resting_orders.charts STAGE
Palette: Okabe-Ito subset, at most four series per chart (blue #0072B2, orange #E69F00, green #009E73, grey #999999); no validator run was available offline (stated in the report).
Outliers are never clipped: per-ticker points are all drawn; zero-rate tickers cannot sit on a log axis and are counted in the caption."""
from __future__ import annotations

import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = "E:/Trading Research/results/databento_mbo/resting_orders"
CFG = "E:/Trading Research/config/resting_orders.json"
BLUE, ORANGE, GREEN, GREY = "#0072B2", "#E69F00", "#009E73", "#999999"
CFG_HASH = hashlib.sha256(open(CFG, "rb").read()).hexdigest()[:10]


def save(fig, stage, name, caption):
    import textwrap
    caption = "<br>".join(textwrap.wrap(caption, 170))
    d = f"{ROOT}/charts/{stage}"; os.makedirs(d, exist_ok=True)
    fig.add_annotation(text=caption, xref="paper", yref="paper", x=0, y=-0.22, showarrow=False, align="left", xanchor="left", yanchor="top", font=dict(size=10, color="#444"))
    fig.update_layout(margin=dict(b=200, l=70, r=30, t=60), template="simple_white", height=560)
    fig.write_html(f"{d}/{name}.html", include_plotlyjs="directory", full_html=True)
    return f"{d}/{name}.html"


def cap(stage, extra=""):
    ev = json.load(open(f"{ROOT}/artifacts/event_list.json"))
    return (f"Sample: {stage} event-days of the frozen list (event_list sha {ev['sha256'][:10]}), Nasdaq MBO book only (7-44% of SIP prints), regular session unless stated; "
            f"10 s snapshots, weights = inverse sampling probability, intervals = ticker-cluster bootstrap (95%). Config {CFG_HASH} (config/resting_orders.json). {extra}")


def _order(bins):
    def key(b):
        s = str(b).replace("[", "").replace("(", "").split(",")[0]
        try: return float(s)
        except ValueError: return 1e18
    return sorted(set(bins), key=key)


def c01(stage):
    t = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/touch_at_fill_hist.csv")
    lab = ["unknown" if v < 0 else (">20" if v >= 21 else str(int(v))) for v in t.iloc[:, 0]]
    fig = go.Figure(go.Bar(x=lab, y=t["n_orders"], marker_color=BLUE, text=[f"n={n:,}" for n in t["n_orders"]], textposition="outside"))
    fig.update_yaxes(type="log", title="orders with a fill (count, log)"); fig.update_xaxes(title="ticks between the order's price and its own side's Nasdaq touch, at its first fill message")
    fig.update_layout(title="01 Positive control: first fills occur at the order's own touch")
    return save(fig, stage, "01_first_fill_at_touch", cap(stage, f"All sessions, orders with at least one fill: n={int(t['n_orders'].sum()):,} orders, {int(t['n_events'].iat[0])} event-days, {int(t['n_tickers'].iat[0])} tickers."))


def _strip_rate(stage, pooled_csv, pt_csv, title, xlab, name, ylab="pull hazard per 10 s (full cancel, no fill, no replace), log"):
    p = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/{pooled_csv}.csv"); pt = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/{pt_csv}.csv")
    order = _order(p["bin"].astype(str)); fig = go.Figure(); zeros = int((pt["rate"] <= 0).sum())
    ptp = pt[pt["rate"] > 0]
    rng = np.random.default_rng(1)
    fig.add_trace(go.Scatter(x=[order.index(b) + rng.uniform(-0.3, 0.3) for b in ptp["bin"].astype(str)], y=ptp["rate"], mode="markers", name="per-ticker hazard",
                             marker=dict(color=GREY, size=4, opacity=0.35), hovertext=ptp["ticker"] + " rows=" + ptp["n_rows"].astype(str), hoverinfo="text"))
    pp = p.set_index(p["bin"].astype(str)).loc[order]
    fig.add_trace(go.Scatter(x=list(range(len(order))), y=pp["rate"], mode="markers+text", name="pooled (weighted) with 95% ticker-cluster CI",
                             marker=dict(color=BLUE, size=10, symbol="diamond"), error_y=dict(type="data", symmetric=False, array=(pp["hi"] - pp["rate"]).fillna(0), arrayminus=(pp["rate"] - pp["lo"]).fillna(0), color=BLUE),
                             text=[f"rows {int(r.n_rows):,}<br>orders {int(r.n_orders):,}<br>tickers {int(r.n_tickers)}" for r in pp.itertuples()], textposition="top center", textfont=dict(size=9)))
    fig.update_xaxes(tickmode="array", tickvals=list(range(len(order))), ticktext=order, title=xlab); fig.update_yaxes(type="log", title=ylab)
    fig.update_layout(title=title)
    return save(fig, stage, name, cap(stage, f"Zero-rate ticker cells ({zeros}) cannot be drawn on a log axis and are omitted from the grey points only."))


def c02(stage):
    return _strip_rate(stage, "RTH_age_s_y_pull", "RTH_per_ticker_age_y_pull", "02 Pull hazard by order age (priority age since last add/replace)", "order age (s)", "02_pull_hazard_by_age")


def c02b(stage):
    return _strip_rate(stage, "RTH_dist_vol_y_pull", "RTH_per_ticker_dist_vol_y_pull", "02b Pull hazard by volatility-normalised distance from the consolidated mid", "distance / (sigma x sqrt(60 s)); negative = priced through the mid", "02b_pull_hazard_by_dist_vol")


def c02c(stage):
    return _strip_rate(stage, "RTH_rem_usd_over_flow60_y_pull", "RTH_per_ticker_rel_flow_y_pull", "02c Pull hazard by remaining &#36; relative to the last minute's traded &#36;", "remaining &#36; / traded &#36; over 60 s", "02c_pull_hazard_by_rel_flow")


def c03(stage):
    t = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/RTH_2way_rel_flow_x_dist_vol.csv")
    t[["a", "b"]] = t["bin"].str.split(" \\| ", expand=True)
    t = t[(t["a"] != "nan") & (t["b"] != "nan")]                                   # rows with an undefined bin (no sigma yet) are not drawn
    A, B = _order(t["a"]), _order(t["b"])
    Z = np.full((len(A), len(B)), np.nan); TX = [[""] * len(B) for _ in A]
    for r in t.itertuples():
        i, j = A.index(r.a), B.index(r.b); Z[i, j] = np.log10(max(r.rate, 1e-5)) if r.rate > 0 else np.nan
        TX[i][j] = f"{100 * r.rate:.1f}%<br>n={int(r.n_rows):,}<br>{int(r.n_tickers)}t" + ("<br>(thin)" if r.n_tickers < 5 else "")
    fig = go.Figure(go.Heatmap(z=Z, x=B, y=A, text=TX, texttemplate="%{text}", textfont=dict(size=8), colorscale="Blues", colorbar=dict(title="log10 hazard")))
    fig.update_xaxes(title="vol-normalised distance bin"); fig.update_yaxes(title="remaining &#36; / traded &#36; (60 s) bin"); fig.update_layout(title="03 Pull hazard per 10 s: relative size x vol-normalised distance")
    return save(fig, stage, "03_pull_hazard_size_by_distance", cap(stage, "Cell text: weighted rate, rows, tickers; (thin) = fewer than 5 tickers, no interval computed."))


def c04(stage):
    t = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/RTH_pull_on_approach.csv")
    d = t[t["large"].isin([True, False, "True", "False"])].copy(); d["large"] = d["large"].astype(str) == "True"
    appr = ["approaching", "flat", "receding"]
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=[f"mid {a} (last 30 s)" for a in appr])
    order = _order(d["dist_vol_bin"].astype(str))
    for c, a in enumerate(appr, 1):
        for (lg, pl), col, dash, nm in (((True, False), BLUE, "solid", "large, real distance"), ((False, False), ORANGE, "solid", "other, real distance"),
                                        ((True, True), BLUE, "dot", "large, placebo distance"), ((False, True), ORANGE, "dot", "other, placebo distance")):
            g = d[(d["approach"] == a) & (d["large"] == lg) & (d["placebo"].astype(str) == str(pl))].copy()
            g = g[g["dist_vol_bin"].astype(str).isin(order)]; g["x"] = g["dist_vol_bin"].astype(str).map(order.index); g = g.sort_values("x")
            fig.add_trace(go.Scatter(x=g["x"], y=g["rate"], mode="lines+markers", line=dict(color=col, dash=dash), name=nm, legendgroup=nm, showlegend=(c == 1),
                                     error_y=dict(type="data", symmetric=False, array=(g["hi"] - g["rate"]).fillna(0), arrayminus=(g["rate"] - g["lo"]).fillna(0), color=col, thickness=1),
                                     text=[f"n={int(n):,}" for n in g["n_rows"]], hovertemplate="%{text}<br>rate %{y:.4f}"), row=1, col=c)
        fig.update_xaxes(tickmode="array", tickvals=list(range(len(order))), ticktext=order, row=1, col=c, title="vol-normalised distance bin")
    fig.update_yaxes(type="log", title="pull hazard per 10 s (log)", row=1, col=1); fig.update_layout(title="04 Pull hazard of large vs other orders by distance and approach state, real vs time-shifted placebo")
    return save(fig, stage, "04_pull_on_approach", cap(stage, "Large = remaining &#36; >= 5,000 and >= 0.25 x last-minute traded &#36;. n per point in hover. Placebo: distance and approach taken from the snapshot 1,800 s later (same event-day)."))


def c05(stage):
    t = pd.read_csv(f"{ROOT}/artifacts/q1_{stage}/fate_summary.csv"); g = t[t["table"] == "present_at_arrival by usd_b"].copy()
    order = _order(g["bin"].astype(str)); g = g.set_index(g["bin"].astype(str)).loc[order]
    fig = go.Figure(go.Scatter(x=list(range(len(order))), y=g["rate"], mode="markers+text", marker=dict(color=BLUE, size=11, symbol="diamond"),
                               error_y=dict(type="data", symmetric=False, array=(g["hi"] - g["rate"]).fillna(0), arrayminus=(g["rate"] - g["lo"]).fillna(0), color=BLUE),
                               text=[f"orders {int(r.n_orders):,}<br>tickers {int(r.n_tickers)}" for r in g.itertuples()], textposition="top center", textfont=dict(size=9)))
    fig.update_xaxes(tickmode="array", tickvals=list(range(len(order))), ticktext=order, title="order &#36; at add (shares x price)"); fig.update_yaxes(title="share still resting when price arrives within 25 bp", range=[0, 1.05])
    fig.update_layout(title="05 Orders priced > 25 bp from the mid when added whose price LATER came within 25 bp: still resting at arrival?")
    return save(fig, stage, "05_fate_at_arrival", cap(stage, "Orders whose price never came within 25 bp are not in the table (no arrival), so this is conditional on the price path (bookkeeping, not a forecast)."))


def c06(stage, h, oc="y"):
    t = pd.read_csv(f"{ROOT}/artifacts/q3_{stage}/cells_RTH.csv"); t = t[(t["horizon"] == h) & (t["outcome"] == oc)]
    feats = ["rel", "aged", "age"]; fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=["log1p(&#36; / traded &#36; 60 s)", "share of &#36; older than 60 s", "log1p(&#36;-weighted mean age)"])
    rows = [(s, b) for s in ("bid", "ask") for b in ("<0.5", "0.5-1", "1-2", "2-4", "4-8", ">=8")]; lab = [f"{s} {b}" for s, b in rows]
    for c, f in enumerate(feats, 1):
        for pl, col, nm in ((False, BLUE, "real pairing"), (True, GREY, "placebo: another event-day, same time of day")):
            g = t[(t["feature"] == f) & (t["placebo"].astype(str) == str(pl))].set_index(["side", "band"]).reindex(rows)
            fig.add_trace(go.Scatter(x=g["coef"], y=lab, mode="markers", marker=dict(color=col, size=7), name=nm, legendgroup=nm, showlegend=(c == 1),
                                     error_x=dict(type="data", symmetric=False, array=(g["hi"] - g["coef"]).fillna(0), arrayminus=(g["coef"] - g["lo"]).fillna(0), color=col, thickness=1),
                                     text=[f"n={0 if np.isnan(n) else int(n):,}, tickers={0 if np.isnan(k) else int(k)}" for n, k in zip(g["n"], g["tickers"])], hovertemplate="%{y}<br>%{x:.2f} bp per SD<br>%{text}"), row=1, col=c)
        fig.add_vline(x=0, line_color="#bbb", row=1, col=c)
    nn = t[~t["placebo"]]["n"].dropna(); fig.update_layout(title=f"06 Q3: partial effect of book features on forward {'return' if oc=='y' else oc} ({h} s), per 1 SD within event-day", height=620)
    fig.update_xaxes(title="bp of outcome per 1 SD of feature")
    return save(fig, stage, f"06_q3_forest_{oc}{h}", cap(stage, f"Cells with n from {int(nn.min()):,} to {int(nn.max()):,} snapshots. Baselines in every model: trailing 60 s return, touch imbalance (1%), best-queue imbalance, log sigma, log spread, log traded &#36;, time of day (+sq), event-day fixed effects. All 108 (side x band x feature) cells shown, none selected."))


def c07(stage):
    q = pd.read_csv(f"{ROOT}/artifacts/q3_{stage}/quintiles_RTH_h60.csv"); q = q[q["cell"].str.endswith("|y60") | q["cell"].str.endswith("|y60_pl")]
    cells = sorted({c.split("|")[0] for c in q["cell"]}); fig = make_subplots(rows=1, cols=len(cells), shared_yaxes=True, subplot_titles=cells)
    for c, cell in enumerate(cells, 1):
        for suf, col, nm in (("|y60", BLUE, "real"), ("|y60_pl", GREY, "placebo (another event-day)")):
            g = q[q["cell"] == cell + suf].sort_values("bin")
            fig.add_trace(go.Scatter(x=g["x_med"], y=g["rate"], mode="lines+markers", line=dict(color=col), name=nm, legendgroup=nm, showlegend=(c == 1),
                                     error_y=dict(type="data", symmetric=False, array=(g["hi"] - g["rate"]).fillna(0), arrayminus=(g["rate"] - g["lo"]).fillna(0), color=col, thickness=1),
                                     text=[f"quintile {int(b)+1}: n={int(n):,}, tickers={int(k)}" for b, n, k in zip(g["bin"], g["n_rows"], g["n_tickers"])], hovertemplate="%{text}<br>feature median %{x:.3f}<br>mean y %{y:.2f} bp"), row=1, col=c)
        fig.add_hline(y=0, line_color="#bbb", row=1, col=c)
    fig.update_yaxes(title="mean 60 s forward return (bp)", row=1, col=1); fig.update_xaxes(title="feature (quintile median)"); fig.update_layout(title="07 Q3: mean forward 60 s return across feature quintiles (1-2 sigma band)")
    return save(fig, stage, "07_q3_quintiles_h60", cap(stage, "Pre-specified display cells only (1-2 sigma band, relative size and aged share, each side); pooled quintile cut points; no event-day demeaning in this display."))


def c08(stage):
    t = pd.read_csv(f"{ROOT}/artifacts/q3_{stage}/controls_RTH.csv"); fig = go.Figure()
    for k, (cname, col) in enumerate((("positive: logsig -> |y|", GREEN), ("negative: logsig -> |y of another event-day, same time of day|", GREY), ("secondary (not a null): logsig -> |y 30 min later, same day|", ORANGE))):
        g = t[t["control"] == cname]
        fig.add_trace(go.Scatter(x=[f"{h} s" for h in g["horizon"]], y=g["coef"], mode="markers", name=cname, marker=dict(color=col, size=10),
                                 error_y=dict(type="data", symmetric=False, array=(g["hi"] - g["coef"]).fillna(0), arrayminus=(g["coef"] - g["lo"]).fillna(0), color=col),
                                 text=[f"n={int(n):,}, tickers={int(k)}" for n, k in zip(g["n"], g["tickers"])], hovertemplate="%{text}<br>%{y:.2f}"))
    fig.update_yaxes(title="bp of |forward return| per 1 SD of log sigma"); fig.update_xaxes(title="horizon"); fig.update_layout(title="08 Q3 controls: volatility clustering is detected; the cross-day pairing is not")
    return save(fig, stage, "08_q3_controls", cap(stage, "Same baselines (without log sigma) and event-day fixed effects as the main cells."))


def main(stage):
    outs = []
    for f in (c01, c02, c02b, c02c, c03, c04, c05, c07, c08):
        try: outs.append(f(stage))
        except Exception as e: print("FAILED", f.__name__, type(e).__name__, e)
    for h in (10, 60, 300):
        for oc in ("y", "mx", "mn"):
            try: outs.append(c06(stage, h, oc))
            except Exception as e: print("FAILED c06", h, oc, e)
    print(len(outs), "charts ->", f"{ROOT}/charts/{stage}")


if __name__ == "__main__":
    main(sys.argv[1])
