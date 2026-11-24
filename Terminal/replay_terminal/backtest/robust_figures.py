"""Cards for the robustness tools (robust.py), built like figures.py's: a question, what the picture looks like if the hypothesis is wrong, n on the figure, notes, no dual axes, outliers kept.
Monte Carlo and leave-out cards belong to one run; grid and walk-forward cards to the saved cells of a grid."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .figures import ACC, AMB, AXIS, LOSS, NEUT, WIN, _card, _layout
from .robust import MODE_LABEL


def _lab(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


# ---------------------------------------------------------------------------------------------------------- Monte Carlo
def fan_card(mc: dict):
    f, a = mc["fan"], mc["actual"]
    x, q = np.array(f["x"]), np.array(f["q"])
    fig = go.Figure()
    for (lo, hi, col, nm) in ((0, 4, "rgba(106,174,198,0.14)", "5–95%"), (1, 3, "rgba(106,174,198,0.28)", "25–75%")):
        fig.add_trace(go.Scatter(x=np.r_[x, x[::-1]], y=np.r_[q[hi], q[lo][::-1]], fill="toself", fillcolor=col, line=dict(width=0), name=f"{nm} of {mc['reps']:,} bootstrap paths", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=q[2], mode="lines", line=dict(color=ACC, width=1.5), name="median bootstrap path", hovertemplate="trade %{x}: median $%{y:.0f}<extra></extra>"))
    path = np.array(a["path"])
    fig.add_trace(go.Scatter(x=np.arange(1, path.size + 1), y=path, mode="lines", line=dict(color=AMB, width=2, shape="hv"), name="the actual run", hovertemplate="trade %{x}: $%{y:.0f}<extra>actual</extra>"))
    fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1))
    fig.update_xaxes(title_text=f"trade number (n = {mc['n']:,} closed trades)")
    fig.update_yaxes(title_text="cumulative net P&L ($, fixed size per trade)")
    _layout(fig, f"Equity paths from resampling the trades — {mc['reps']:,} iid bootstrap paths of n = {mc['n']:,}", 500)
    return _card("mc_fan", "Equity fan", "If the same trades had come in another draw, how wide is the range of equity paths — and is the actual one typical?",
                 "A band that straddles zero for most of its length, or an actual path far above the median band (a lucky draw).", fig, mc["n"],
                 ["IID resampling treats trades as independent; trades on one name are not (D38), so this band is narrower than the truth. The ticker-cluster bootstrap is in the next cards."])


def _mode_violins(mc: dict, key: str, unit: str, title: str, actual: float, cid: str, name: str, q: str, fail: str, notes):
    fig = go.Figure()
    sub = False
    for m in ("cluster", "iid", "shuffle", "skip", "slippage"):
        d = mc["modes"].get(m)
        if not d:
            continue
        v = np.asarray(d[key], float)
        if np.ptp(v) == 0 and m == "shuffle" and key == "final":
            continue
        fig.add_trace(go.Violin(y=v, name=f"{MODE_LABEL[m]} (n={v.size:,})", box_visible=True, meanline_visible=True, points=False, spanmode="hard", line=dict(width=1.2), fillcolor="rgba(149,153,158,0.15)",
                                hovertemplate="%{y:.1f}<extra>" + MODE_LABEL[m] + "</extra>"))
    fig.add_hline(y=actual, line=dict(color=AMB, width=2), annotation_text=f"the actual run: {actual:,.0f}", annotation_position="top left")
    if key == "final":
        fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1))
    fig.update_yaxes(title_text=unit)
    fig.update_xaxes(title_text="resampling (n = replicates)")
    _layout(fig, title, 500)
    return _card(cid, name, q, fail, fig, mc["reps"], notes)


def final_card(mc: dict):
    ms = mc["modes"]
    lines = [f"{MODE_LABEL[m]}: P(final P&L < 0) = {ms[m]['p_final_lt0']:.1%}, P(mean net > 0) = {ms[m]['p_mean_gt0']:.1%}, 5–50–95%: " + " / ".join(f"${x:,.0f}" for x in ms[m]["q_final"]) for m in ms if m != "shuffle"]
    return _mode_violins(mc, "final", "final net P&L ($)", f"Final P&L under five resamplings — {mc['reps']:,} replicates each, n = {mc['n']:,} trades", mc["actual"]["final"], "mc_final", "Final P&L distribution",
                         "How often does the same strategy end up negative when the sample is redrawn, trades are missed, or costs run higher?",
                         "Distributions centred on or below zero, or the actual result far in the right tail of the cluster bootstrap (the sample was kind).",
                         lines + [f"Skips remove {mc['skip_frac']:.0%} of trades at random; slippage adds an exponential extra cost of mean {mc['slip_bp']:g} bp of notional per trade. The shuffle keeps the final P&L (only the path moves) and is left out here."])


def dd_card(mc: dict):
    ms = mc["modes"]
    lines = [f"{MODE_LABEL[m]}: median / 90% / 95% / 99% worst drawdown = " + " / ".join(f"${abs(x):,.0f}" for x in ms[m]["q_dd"]) + f"; P(drawdown ≥ ${mc['limit_usd']:,.0f}) = {ms[m]['p_dd_limit']:.1%}" for m in ms]
    return _mode_violins(mc, "maxdd", "maximum drawdown ($, negative)", f"Maximum drawdown under five resamplings — {mc['reps']:,} replicates each", mc["actual"]["maxdd"], "mc_dd", "Drawdown distribution",
                         "How deep can the drawdown get from order luck alone, and how likely is a drawdown past the limit you can bear?",
                         "A drawdown distribution far deeper than the actual run's (the actual path was a gentle one), or a high chance of reaching the limit.",
                         lines + [f"The limit used is ${mc['limit_usd']:,.0f} (10x the median position notional unless you set one). Equity here is fixed-size independent bets: no capital model, so this is a drawdown in dollars, not a ruin probability of an account."])


def leave_out_card(lo: dict):
    fig = make_subplots(rows=1, cols=2, column_widths=[0.55, 0.45], subplot_titles=("mean net bp after dropping the k best", "mean net bp with one ticker left out"), horizontal_spacing=0.09)
    for nm, key, col in (("best events", "drop_events", ACC), ("best tickers", "drop_tickers", AMB)):
        r = lo[key]
        fig.add_trace(go.Scatter(x=[x["k"] for x in r], y=[x["mean_net_bp"] for x in r], mode="lines+markers", line=dict(color=col, width=1.5), name=f"drop the k {nm}", customdata=[[x["n_trades"], x["n_units"]] for x in r],
                                 hovertemplate="k=%{x}: mean %{y:.1f} bp, %{customdata[0]} trades on %{customdata[1]} units<extra>" + nm + "</extra>"), row=1, col=1)
    ys1 = [x["mean_net_bp"] for k in ("drop_events", "drop_tickers") for x in lo[k] if x["mean_net_bp"] is not None]
    if ys1 and min(ys1) < 0 < max(ys1):
        fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1), row=1, col=1)
    lt = sorted(lo["loto"], key=lambda r: r["mean_net_bp"])
    v = np.array([r["mean_net_bp"] for r in lt])
    fig.add_trace(go.Violin(y=v, name=f"left-one-ticker-out (n={v.size})", points="all", jitter=0.4, pointpos=0, box_visible=True, spanmode="hard", marker=dict(size=4, color=ACC, opacity=0.6),
                            line=dict(color=ACC), fillcolor="rgba(149,153,158,0.15)", showlegend=False, customdata=[[r["ticker"], r["n"]] for r in lt], hovertemplate="without %{customdata[0]} (%{customdata[1]} trades): %{y:.1f} bp<extra></extra>"), row=1, col=2)
    fig.add_hline(y=lo["mean_net_bp"], line=dict(color=AMB, width=1.5), row=1, col=2)
    if v.size and min(v.min(), lo["mean_net_bp"]) < 0 < max(v.max(), lo["mean_net_bp"]):
        fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1), row=1, col=2)
    fig.update_xaxes(title_text="k dropped (events or tickers, by P&L)", row=1, col=1)
    fig.update_yaxes(title_text="mean net bp", row=1, col=1)
    fig.update_yaxes(title_text="mean net bp", row=1, col=2)
    _layout(fig, f"Who carries the result — n = {lo['n']:,} closed trades", 480)
    top = sorted(lo["loto"], key=lambda r: r["mean_net_bp"])[:3]
    notes = [f"All trades: {lo['mean_net_bp']:+.1f} bp. Dropping the best 1 / 3 / 5 events leaves " + " / ".join(f"{lo['drop_events'][k]['mean_net_bp']:+.1f}" for k in (1, 3, 5) if k < len(lo["drop_events"])) + " bp.",
             "Dropping the best 1 / 2 / 5 / 10% of TRADES leaves " + " / ".join(f"{x['mean_net_bp']:+.1f}" for x in lo["drop_trades"][1:]) + " bp.",
             ("The tickers whose absence lowers the mean most: " + ", ".join(f"{r['ticker']} ({r['mean_net_bp']:+.1f} bp without it, {r['n']} trades)" for r in top) + ".") if top else "Only one ticker: leaving it out leaves nothing."]
    return _card("leave_out", "Leave-out", "Does the result survive losing its best events, tickers or trades?",
                 "A mean that falls through zero after dropping one to three events, or one ticker whose absence flips the sign.", fig, lo["n"], notes)


def mc_cards(mc: dict, lo: dict) -> list[dict]:
    out = []
    if mc:
        out += [fan_card(mc), final_card(mc), dd_card(mc)]
    if lo:
        out.append(leave_out_card(lo))
    return out


# ---------------------------------------------------------------------------------------------------------- grids
def heatmap_card(gt: dict, nb: list[dict]):
    ax = gt["axes"]
    xa, ya = ax[1], ax[0]
    z = np.array(gt["mean"], float)
    n = np.array(gt["n"])
    rows = {tuple(r["coords"]): r for r in gt["rows"]}
    text = [[(f"{z[i, j]:+.0f}<br>n={n[i, j]}" if np.isfinite(z[i, j]) else (f"–<br>n={n[i, j]}")) for j in range(z.shape[1])] for i in range(z.shape[0])]
    cd = [[[(rows.get((ya["values"][i], xa["values"][j])) or {}).get(k) for k in ("n_tickers", "median_net_bp", "mean_stack_bp", "win_rate", "lo", "hi", "hash")] for j in range(z.shape[1])] for i in range(z.shape[0])]
    lim = float(np.nanmax(np.abs(z))) if np.isfinite(z).any() else 1.0
    fig = go.Figure(go.Heatmap(z=z, x=[_lab(v) for v in xa["values"]], y=[_lab(v) for v in ya["values"]], text=text, texttemplate="%{text}", colorscale=[[0, LOSS], [0.5, "#1c1e21"], [1, WIN]], zmid=0, zmin=-lim, zmax=lim,
                               colorbar=dict(title="mean net bp"), customdata=cd, xgap=2, ygap=2,
                               hovertemplate=f"{ya['key']} %{{y}}, {xa['key']} %{{x}}<br>mean net %{{z:.1f}} bp (95% CI %{{customdata[4]:.0f}} to %{{customdata[5]:.0f}})<br>median %{{customdata[1]:.1f}} bp, stack mean %{{customdata[2]:.1f}} bp<br>"
                                             "win rate %{customdata[3]:.0%}, %{customdata[0]} tickers<br>run %{customdata[6]}<extra></extra>"))
    fig.update_xaxes(title_text=f"{xa['key']}", type="category")
    fig.update_yaxes(title_text=f"{ya['key']}", type="category", autorange=True)
    ncell = int(np.isfinite(z).sum())
    _layout(fig, f"Mean net bp over the parameter grid — {ncell} cells with trades, {int(n.sum()):,} closed trades in all", 160 + 70 * max(4, z.shape[0]))
    best = np.unravel_index(np.nanargmax(z), z.shape) if np.isfinite(z).any() else None
    notes = [f"{ncell} configurations were looked at. The best of {ncell} overstates what the best one would do next: its rank among its neighbours (next card) and out of sample (walk-forward) is the evidence, not its height.",
             "Every cell is a separate saved run on the same events; colour is centred on zero and the cell text carries n. Cells without a closed trade are blank."]
    if best is not None:
        notes.append(f"Best cell: {_lab(ya['values'][best[0]])} / {_lab(xa['values'][best[1]])} at {z[best]:+.1f} bp (n = {n[best]}). Median cell: {np.nanmedian(z):+.1f} bp. Cells above zero: {int((z > 0).sum())} of {ncell}.")
    return _card("grid", "Parameter grid", f"Is the result a broad region of the grid, or one cell? ({ya['key']} x {xa['key']})",
                 "A scatter of positive and negative cells with no region, or a single bright cell surrounded by dark ones.", fig, int(n.sum()), notes)


def neighbour_card(gt: dict, nb: list[dict]):
    ax = gt["axes"]
    pts = [r for r in nb if r["neighbour_mean"] is not None]
    if not pts:
        return None
    z = np.array(gt["n"])
    fig = go.Figure()
    x = np.array([r["neighbour_mean"] for r in pts])
    y = np.array([r["mean"] for r in pts])
    lab = [f"{_lab(ax[0]['values'][r['i']])} / {_lab(ax[1]['values'][r['j']] if len(ax) > 1 else '')}" for r in pts]
    k = int(np.argmax(y))
    txt = [lab[i] if i == k else "" for i in range(len(pts))]
    fig.add_trace(go.Scatter(x=x, y=y, mode="markers+text", text=txt, customdata=[[lab[i], r["n_neighbours"], r["same_sign"], int(z[r["i"], r["j"]])] for i, r in enumerate(pts)], textposition="top center", textfont=dict(size=10),
                             marker=dict(size=9, color=np.where(y >= 0, WIN, LOSS), opacity=0.8), name="cells",
                             hovertemplate="%{customdata[0]}: cell %{y:.1f} bp, neighbours %{x:.1f} bp<br>%{customdata[1]} neighbours, %{customdata[2]} with the cell's sign, n=%{customdata[3]}<extra></extra>"))
    lo, hi = float(min(x.min(), y.min())), float(max(x.max(), y.max()))
    pad = (hi - lo) * 0.1 or 1.0
    fig.add_trace(go.Scatter(x=[lo - pad, hi + pad], y=[lo - pad, hi + pad], mode="lines", line=dict(color=AXIS, dash="dot"), name="cell = its neighbours", hoverinfo="skip"))
    if lo - pad < 0 < hi + pad:
        fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1))
        fig.add_vline(x=0, line=dict(color=AXIS, dash="dot", width=1))
    fig.update_xaxes(range=[lo - pad, hi + pad])
    fig.update_yaxes(range=[lo - pad, hi + pad])
    fig.update_xaxes(title_text="mean net bp of the cell's neighbours (up to 8)")
    fig.update_yaxes(title_text="mean net bp of the cell")
    _layout(fig, f"Cell against its neighbours — {len(pts)} cells with at least one neighbour", 520)
    gap = [r["mean"] - r["neighbour_mean"] for r in pts]
    notes = [f"Best cell {lab[k]}: {pts[k]['mean']:+.1f} bp against {pts[k]['neighbour_mean']:+.1f} bp for its {pts[k]['n_neighbours']} neighbours ({pts[k]['same_sign']} share its sign).",
             f"Across cells the mean gap to the neighbours is {np.mean(gap):+.1f} bp (largest {max(gap):+.1f}); a smooth surface sits on the diagonal."]
    return _card("neighbours", "Plateau or spike", "Does a cell look like its neighbours? A real effect varies smoothly with the parameters; a fitted-to-noise cell does not.",
                 "Points far above the diagonal (cells much better than their neighbours), especially the best cell.", fig, int(z.sum()), notes)


def grid_cards(gt: dict, nb: list[dict]) -> list[dict]:
    out = [heatmap_card(gt, nb)]
    n2 = neighbour_card(gt, nb)
    if n2:
        out.append(n2)
    return out


# ---------------------------------------------------------------------------------------------------------- walk-forward
def wf_timeline_card(wf: dict):
    fs = [f for f in wf["folds"]]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=False, row_heights=[0.45, 0.55], vertical_spacing=0.2,
                        subplot_titles=("the folds: train window, then test window (ticker-blocked)", f"chosen cell: train {wf['criterion'].replace('_', ' ')} (in-sample) against the test mean net bp (out of sample)"))
    for i, f in enumerate(fs):
        lbl = f"fold {i + 1}"
        fig.add_trace(go.Scatter(x=[f["train_from"], f["train_to"]], y=[lbl, lbl], mode="lines", line=dict(color=NEUT, width=8), showlegend=(i == 0), name="train window",
                                 hovertemplate=f"{lbl} train {f['train_from']} to {f['train_to']}: {f['n_train_events']} events, {f['n_train_tickers']} tickers<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=[f["test_from"], f["test_to"]], y=[lbl, lbl], mode="lines", line=dict(color=(AMB if f["chosen"] else AXIS), width=8), showlegend=(i == 0), name="test window",
                                 hovertemplate=f"{lbl} test {f['test_from']} to {f['test_to']}: {f['n_test_events']} events kept, {f['n_test_blocked']} blocked (ticker seen in train) of {f['n_test_events_raw']}"
                                               f"{'; chose ' + str(f['chosen']) if f['chosen'] else '; skipped: ' + str(f['reason'])}<extra></extra>"), row=1, col=1)
    used = [(i, f) for i, f in enumerate(fs) if f["chosen"]]
    if used:
        xs = [f"fold {i + 1}: {f['chosen']}" for i, f in used]
        fig.add_trace(go.Scatter(x=xs, y=[f["train_mean_net_bp"] for _, f in used], mode="markers", marker=dict(size=11, color=NEUT), name="in-sample (train mean net bp)",
                                 customdata=[[f["train_n"]] for _, f in used], hovertemplate="train: %{y:.1f} bp, n=%{customdata[0]}<extra></extra>"), row=2, col=1)
        fig.add_trace(go.Scatter(x=xs, y=[f["test_mean_net_bp"] for _, f in used], mode="markers+text", text=[f"n={f['test_n']}" for _, f in used], textposition="top center", marker=dict(size=11, color=ACC, symbol="diamond"),
                                 name="out of sample (test mean net bp)", customdata=[[f["test_n"], f["test_tickers"]] for _, f in used], hovertemplate="test: %{y:.1f} bp, n=%{customdata[0]} trades, %{customdata[1]} tickers<extra></extra>"), row=2, col=1)
        fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1), row=2, col=1)
    fig.update_yaxes(autorange="reversed", row=1, col=1)
    fig.update_yaxes(title_text="mean net bp", row=2, col=1)
    fig.update_xaxes(title_text="fold: cell chosen on its train window", row=2, col=1)
    _layout(fig, f"Walk-forward, {wf['mode']}: {wf['n_folds_used']} of {len(fs)} folds used, {wf['n_cells']} cells to choose from", 640)
    skipped = [f"fold {i + 1}: {f['reason']}" for i, f in enumerate(fs) if f["reason"]]
    notes = [f"Train {wf['train_months']} months, test {wf['test_months']}, step {wf['step_months']}; the cell with the best {wf['criterion'].replace('_', ' ')} on the train window among those with {wf['min_trades']}+ train trades is chosen, then scored on the test window.",
             "Ticker-blocked (CLAUDE.md: a study that selects is blocked by ticker): a test event whose ticker also appears in the train window is dropped and counted in the tooltip."]
    if skipped:
        notes.append("Skipped: " + "; ".join(skipped))
    return _card("wf_folds", "Walk-forward folds", "Does the cell that looks best on past data keep its edge on the data after it?",
                 "In-sample points far above zero with out-of-sample points at or below zero (the selection found noise), or a different cell chosen almost every fold.", fig, sum(f["test_n"] for _, f in used) if used else 0, notes)


def wf_null_card(wf: dict):
    if "oos" not in wf:
        return None
    nm = np.asarray(wf["null"]["mean_net_bp"], float)
    fig = make_subplots(rows=1, cols=2, column_widths=[0.55, 0.45], subplot_titles=("pooled out-of-sample mean net bp", "every fixed cell over the same test events"), horizontal_spacing=0.1)
    fig.add_trace(go.Histogram(x=nm, nbinsx=max(8, min(40, int(np.sqrt(nm.size) * 2))), marker_color=NEUT, opacity=0.85, name=f"random cell per fold (n = {nm.size:,} draws)", hovertemplate="%{x:.1f} bp: %{y} draws<extra></extra>"), row=1, col=1)
    sel = wf["oos"]["mean_net_bp"]
    fig.add_vline(x=sel, line=dict(color=AMB, width=2.5), row=1, col=1)
    if min(nm.min(), sel) < 0 < max(nm.max(), sel):
        fig.add_vline(x=0, line=dict(color=AXIS, dash="dot", width=1), row=1, col=1)
    fx = wf["fixed"]
    labs = [f"{r['label']} (n={r['n']})" for r in fx]
    fig.add_trace(go.Scatter(y=labs, x=[r.get("mean_net_bp") for r in fx], mode="markers", marker=dict(size=9, color=ACC), name="fixed cell, pooled test", error_x=dict(type="data", symmetric=False,
                             array=[(r["hi"] - r["mean_net_bp"]) if r.get("hi") is not None else 0 for r in fx], arrayminus=[(r["mean_net_bp"] - r["lo"]) if r.get("lo") is not None else 0 for r in fx], color=ACC, thickness=1.4, width=4),
                             hovertemplate="%{y}: %{x:.1f} bp<extra></extra>"), row=1, col=2)
    fig.add_vline(x=sel, line=dict(color=AMB, width=2), row=1, col=2)
    fig.update_xaxes(title_text="mean net bp", row=1, col=1)
    fig.update_xaxes(title_text="mean net bp (95% ticker-clustered interval)", row=1, col=2)
    fig.update_yaxes(title_text="draws", row=1, col=1)
    fig.update_yaxes(autorange="reversed", row=1, col=2)
    _layout(fig, f"Walk-forward choice (amber line) {sel:+.1f} bp, n = {wf['oos']['n']}, against random selection — {wf['n_folds_used']} folds", 520 if len(fx) < 14 else 520 + 14 * (len(fx) - 14))
    ci = (f"95% ticker-clustered CI [{wf['oos']['lo']:+.1f}, {wf['oos']['hi']:+.1f}] over {wf['oos']['n_tickers']} tickers" if wf["oos"].get("lo") is not None else "no interval (one ticker)")
    notes = [f"Out of sample (chosen cells, test windows): {sel:+.1f} bp, n = {wf['oos']['n']} trades on {wf['oos']['n_events']} events; {ci}. In sample (the same cells on their train windows): {wf['is']['mean_net_bp']:+.1f} bp, n = {wf['is']['n']}.",
             f"Random choice of an eligible cell in each fold ({wf['null']['reps']:,} draws): mean {wf['null']['mean']:+.1f} bp, 5–95% {wf['null']['q05']:+.1f} to {wf['null']['q95']:+.1f}. {wf['null']['p_ge']:.3f} of draws (counting the choice as one) were at least as good: "
             "a small value means choosing by past performance beat choosing blindly; it is one comparison on a few folds.",
             "Walk-forward efficiency is reported as the two means, not a ratio: a ratio of a small or negative in-sample mean is not meaningful."]
    return _card("wf_null", "Walk-forward vs random choice", "Does choosing the cell by past performance beat choosing blindly, and beat just holding any one cell?",
                 "The walk-forward line inside the histogram of random choices, and fixed cells doing as well as the chosen ones (the selection added nothing).", fig, wf["oos"]["n"], notes)


def wf_cards(wf: dict) -> list[dict]:
    out = [wf_timeline_card(wf)]
    n2 = wf_null_card(wf)
    if n2:
        out.append(n2)
    return out
