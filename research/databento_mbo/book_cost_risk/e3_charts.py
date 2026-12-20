"""E3 charts (Plotly, standalone HTML, one per file) and the descriptive tables (json)."""
import sys, json
import numpy as np, pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C

C.CHARTS.mkdir(parents=True, exist_ok=True)
F = pd.read_parquet(C.ART / "e3_features.parquet"); M = pd.read_parquet(C.ART / "e3_frame.parquet")
R = json.load(open(C.ART / "e3_results.json"))
V = F[F.status == "ok"]
SL = {"dev": "2020-22", "chk": "2023"}
COL = {"dev": "#1f77b4", "chk": "#d62728"}


def save(fig, name, title):
    fig.update_layout(title=title, template="plotly_white", font=dict(size=12))
    fig.write_html(str(C.CHARTS / name), include_plotlyjs=True, full_html=True)


# 1 validity funnel
reasons = ["ok", "no_valid_quote_before_0925", "no_mid_or_sigma", "no_nasdaq_touch_on_a_side", "nasdaq_mid_gap_gt_100bp", "near_band_empty_or_undefined", "no_previous_session_tape", "no_spread"]
F["fr"] = F.first_reason.replace("", "ok")
fig = go.Figure(); cats, tab = [], {}
for samp in ("primary", "enlarged"):
    for sl in ("dev", "chk"):
        g = F[(F.slice == sl) & ((F["sample"] == "primary") if samp == "primary" else True)]
        cats.append(f"{samp} {SL[sl]} (listed {len(g)})"); tab[cats[-1]] = g.fr.value_counts().to_dict()
for r in reasons:
    fig.add_bar(name=r, x=cats, y=[tab[c].get(r, 0) for c in cats], text=[tab[c].get(r, 0) for c in cats], textposition="inside")
fig.update_layout(barmode="stack", yaxis_title="event-days (n)", xaxis_title="sample and slice; segments = first failing validity reason (n labelled)")
save(fig, "e3_01_validity_funnel.html", "E3: validity of the 09:25 Nasdaq snapshot, event-days by first failing reason")

# 2 outcome distributions
for out, floor, nm, fn in (("P_range5", None, "P_range5: 09:30-09:35 range of the consolidated mid, bp of the 09:30:00 mid", "e3_02a_range5_distribution.html"),
                           ("P_opencost", 50, "P_opencost: mean half-spread 09:30:00-09:31:00, bp", "e3_02b_opencost_distribution.html")):
    fig = go.Figure()
    for sl in ("dev", "chk"):
        d = M[(M.slice == sl) & (M.out_status == "ok")]
        fig.add_trace(go.Box(y=d[out] + 0.01, name=f"{SL[sl]} enlarged (n={len(d)})", boxpoints="all", jitter=0.4, pointpos=0, marker_color=COL[sl], boxmean=False))
        dp = d[d["sample"] == "primary"]
        fig.add_trace(go.Box(y=dp[out] + 0.01, name=f"{SL[sl]} primary (n={len(dp)})", boxpoints="all", jitter=0.4, pointpos=0, marker_color=COL[sl], opacity=0.5))
    fig.add_hline(y=71, line_dash="dash", annotation_text="71 bp round-trip stack of record")
    fig.add_hline(y=50, line_dash="dot", annotation_text="~50 bp median quoted spread")
    fig.update_yaxes(type="log", title="bp (log axis; +0.01 so zeros show)")
    save(fig, fn, "E3 DESCRIPTIVE: " + nm)

# 3 delta R2 intervals
fig = go.Figure(); rows = []
for samp in ("primary", "enlarged"):
    for out in ("P_range5", "P_opencost"):
        r = R[samp][out]
        rows += [(f"{samp} {out} 2020-22 OOF (n={r['dev']['n']})", r["dev"]["d_r2"], r["dev"]["d_r2_ci"], "#1f77b4"),
                 (f"{samp} {out} 2023 test-only CI (n={r['chk']['n']})", r["chk"]["d_r2"], r["chk"]["d_r2_ci_testonly"], "#d62728"),
                 (f"{samp} {out} 2023 refit CI (n={r['chk']['n']})", r["chk"]["d_r2"], r["chk"]["d_r2_ci"], "#ff9896")]
        if "dev_fs" in r: rows.append((f"{samp} {out} 2020-22 first-seen (n={r['dev_fs']['n']})", r["dev_fs"]["d_r2"], r["dev_fs"]["d_r2_ci"], "#2ca02c"))
        if "d_r2" in r["chk_fs"]: rows.append((f"{samp} {out} 2023 first-seen (n={r['chk_fs']['n']})", r["chk_fs"]["d_r2"], r["chk_fs"]["d_r2_ci_testonly"], "#98df8a"))
for lab, v, c, col in rows:
    fig.add_trace(go.Scatter(x=[v], y=[lab], mode="markers", marker=dict(color=col, size=9), error_x=dict(type="data", symmetric=False, array=[c[1] - v], arrayminus=[v - c[0]], color=col), showlegend=False))
fig.add_vline(x=0, line_color="black"); fig.add_vline(x=0.02, line_dash="dot")
fig.update_layout(height=900, xaxis_title="OOS change in R-squared, full minus baseline (log10(1+bp) scale); dotted = 0.02", margin=dict(l=420))
save(fig, "e3_03_delta_r2_intervals.html", "E3: out-of-sample change in R-squared with ticker-clustered 95% intervals (all cells shown)")

# 4 placebo distributions
for samp in ("primary", "enlarged"):
    fig = make_subplots(rows=2, cols=2, subplot_titles=[f"{o} {SL[s]}" for o in ("P_range5", "P_opencost") for s in ("dev", "chk")])
    for i, o in enumerate(("P_range5", "P_opencost")):
        for j, s in enumerate(("dev", "chk")):
            a = np.load(C.ART / f"e3_placebo_{samp}_{o}_{s}.npy"); real = R[samp][o][s]["d_r2"]
            fig.add_trace(go.Histogram(x=a, nbinsx=40, marker_color="#999", name=f"placebo R={len(a)}", showlegend=(i == 0 and j == 0)), row=i + 1, col=j + 1)
            fig.add_vline(x=real, line_color="red", row=i + 1, col=j + 1, annotation_text=f"real {real:+.3f} (n={R[samp][o][s]['n']})")
    save(fig, f"e3_04_{samp}_placebo.html", f"E3 negative control ({samp}): candidate terms deranged across event-days (different ticker), 500 derangements; red = real")

# 5 descriptive book
def hist(col, fn, title, xt, log=False, data=None, nb=40):
    fig = go.Figure(); d0 = V if data is None else data
    for sl in ("dev", "chk"):
        x = d0[d0.slice == sl][col].astype(float); x = x[np.isfinite(x)]
        if log: x = np.log10(x.clip(lower=1e-9)) if (x > 0).all() else np.log10(1 + x)
        fig.add_trace(go.Histogram(x=x, nbinsx=nb, name=f"{SL[sl]} (n={len(x)})", marker_color=COL[sl], opacity=0.6))
    fig.update_layout(barmode="overlay", xaxis_title=xt, yaxis_title="event-days (n)")
    save(fig, fn, title)
V = V.assign(near_aged_share=V.near_aged_usd / V.near_usd, near_usd_p=V.near_usd + 1, near_n_p=V.near_n + 1)
hist("near_usd_p", "e3_05a_near_band_depth.html", "E3 DESCRIPTIVE: Nasdaq near-band depth at 09:25 (both sides, within 1 sigma-minute), valid event-days, enlarged sample", "log10(1 + USD)", log=True)
hist("near_n_p", "e3_05b_near_band_orders.html", "E3 DESCRIPTIVE: alive orders in the near band at 09:25 (both sides)", "log10(1 + orders)", log=True)
hist("near_aged_share", "e3_05c_aged_share.html", "E3 DESCRIPTIVE: aged (>60 s) share of near-band depth at 09:25", "aged share of USD")
allg = F[np.isfinite(F.gap_bp)]
fig = go.Figure()
for sl in ("dev", "chk"):
    x = allg[allg.slice == sl].gap_bp; x = x.clip(-1000, 1000)
    fig.add_trace(go.Histogram(x=x, nbinsx=80, name=f"{SL[sl]} all event-days with both touches (n={len(x)}; clipped to +-1000 for display only)", marker_color=COL[sl], opacity=0.6))
fig.add_vline(x=100, line_dash="dash"); fig.add_vline(x=-100, line_dash="dash")
fig.update_layout(barmode="overlay", xaxis_title="Nasdaq mid minus consolidated mid at 09:25, bp (dashed = the +-100 bp validity gate)", yaxis_title="event-days (n)")
save(fig, "e3_05d_nasdaq_vs_consolidated_mid.html", "E3 DESCRIPTIVE: Nasdaq mid versus consolidated mid at 09:25")
hist("spread_bp", "e3_05e_spread_0925.html", "E3 DESCRIPTIVE: consolidated quoted spread at 09:25, valid event-days", "log10(spread bp)", log=True)

# 6 positive control scatter
fig = go.Figure()
for sl in ("dev", "chk"):
    d = M[(M.slice == sl) & (M.out_status == "ok")]
    fig.add_trace(go.Scatter(x=d.spread_bp, y=d.P_opencost, mode="markers", name=f"{SL[sl]} (n={len(d)})", marker=dict(color=COL[sl], opacity=0.6)))
fig.update_xaxes(type="log", title="consolidated spread at 09:25, bp"); fig.update_yaxes(type="log", title="P_opencost, bp")
fig.add_hline(y=71, line_dash="dash"); fig.add_hline(y=50, line_dash="dot")
save(fig, "e3_06_positive_control_spread_vs_opencost.html", "E3 positive control: the 09:25 spread against the open's half-spread (enlarged sample, all valid event-days)")

# 7 partial effects
fig = make_subplots(rows=1, cols=2, subplot_titles=["P_range5", "P_opencost"], shared_yaxes=True)
for j, o in enumerate(("P_range5", "P_opencost")):
    for samp, col, off in (("primary", "#1f77b4", -0.12), ("enlarged", "#d62728", 0.12)):
        p = R[samp][o]["partial"]; names = list(p)
        pc = lambda v: (10 ** v - 1) * 100
        fig.add_trace(go.Scatter(x=[pc(p[k]["per_sd"]) for k in names], y=[i + off for i in range(len(names))], mode="markers", marker=dict(color=col),
                                 error_x=dict(type="data", symmetric=False, array=[pc(p[k]["ci"][1]) - pc(p[k]["per_sd"]) for k in names], arrayminus=[pc(p[k]["per_sd"]) - pc(p[k]["ci"][0]) for k in names], color=col),
                                 name=f"{samp} 2020-22 (n={R[samp]['n_dev']})", showlegend=(j == 0)), row=1, col=j + 1)
fig.update_yaxes(tickvals=list(range(7)), ticktext=list(R["primary"]["P_range5"]["partial"]))
fig.add_vline(x=0, line_color="black")
fig.update_xaxes(title="percent change in (1 + outcome bp) per +1 SD of the term, full OLS on 2020-22, ticker-clustered 95% CI")
save(fig, "e3_07_partial_effects.html", "E3 DESCRIPTIVE partial effects (not tests): b1 prev $vol, b2 premarket $, b3 spread, c1 depth, c2 aged share, c3 order count, c4 Nasdaq-consolidated gap")

# descriptive table
def q(x): 
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), p05=float(np.percentile(x, 5)), p25=float(np.percentile(x, 25)), median=float(np.median(x)), p75=float(np.percentile(x, 75)), p95=float(np.percentile(x, 95)))
D = {}
for samp in ("primary", "enlarged"):
    for sl in ("dev", "chk"):
        g = V[(V.slice == sl) & ((V["sample"] == "primary") if samp == "primary" else True)]
        ga = g.assign(young_share=1 - g.near_aged_share, aged_usd_k=g.near_aged_usd, abs_gap=g.gap_bp.abs())
        cols = ["near_usd", "near_n", "near_aged_share", "young_share", "depth2_usd", "abs_gap", "gap_bp", "spread_bp", "pm_usd", "prev_usd", "n_alive", "sigma_bp"]
        D[f"{samp}/{SL[sl]}"] = {c: q(ga[c]) for c in cols}
        m = M[(M.slice == sl) & (M.out_status == "ok") & ((M["sample"] == "primary") if samp == "primary" else True)]
        D[f"{samp}/{SL[sl]}"]["P_range5"] = q(m.P_range5); D[f"{samp}/{SL[sl]}"]["P_opencost"] = q(m.P_opencost)
        D[f"{samp}/{SL[sl]}"]["share_P_opencost_gt_50"] = float((m.P_opencost > 50).mean()); D[f"{samp}/{SL[sl]}"]["share_P_opencost_gt_71"] = float((m.P_opencost > 71).mean())
        D[f"{samp}/{SL[sl]}"]["share_P_range5_gt_71"] = float((m.P_range5 > 71).mean())
json.dump(D, open(C.ART / "e3_descriptive.json", "w"), indent=1)
print("charts:", sorted(p.name for p in C.CHARTS.glob("*.html")))
