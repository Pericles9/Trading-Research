"""The cards of a saved backtest run (the /backtest page draws them). Each card is a Plotly figure plus the Chart Contract fields the research-charts standard asks for: the QUESTION it answers and
what it looks like if the hypothesis is WRONG, n per bucket on the figure, and a caption stating the sample, filters and the config hash. Distributions, not only centres; no smoothing; no dual axes
(two units get two panels); log axes for durations; outliers are never removed (the view opens on the 0.5-99.5 percentile window and the caption says how many points lie outside it).

Money is read three ways and never merged (D19: bp AND cents): REALISED net (what the simulated fills paid), GROSS (mid to mid) and the STACK OF RECORD (gross minus the committed round trip).
A random sample is drawn for the point overlays when a run has more than SAMPLE trades; the caption says so and the statistics always use every trade."""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import metrics

GRID, AXIS, BG, TXT = "rgba(128,128,128,0.18)", "rgba(128,128,128,0.45)", "rgba(0,0,0,0)", "#d4d6d8"
WIN, LOSS, NEUT, ACC, AMB = "#3da57f", "#d9645f", "#95999e", "#6aaec6", "#c9a04e"
SAMPLE = 3000


def _layout(fig: go.Figure, title: str, height: int = 520) -> go.Figure:
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, font=dict(family='"Source Sans 3", "Segoe UI", sans-serif', color=TXT, size=12), title=dict(text=title, x=0.01, font=dict(size=14)), height=height,
                      margin=dict(l=70, r=30, t=60, b=60), legend=dict(orientation="h", y=-0.15), hoverlabel=dict(font_size=11))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=AXIS, linecolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=AXIS, linecolor=AXIS)
    fig.update_annotations(font_size=12)
    return fig


def _win(a: np.ndarray, lo: float = 0.5, hi: float = 99.5):
    a = a[np.isfinite(a)]
    if a.size == 0:
        return (0.0, 1.0), 0
    q0, q1 = np.percentile(a, [lo, hi])
    pad = (q1 - q0) * 0.06 or max(abs(q0), 1.0) * 0.05
    r = (float(q0 - pad), float(q1 + pad))
    return r, int(((a < r[0]) | (a > r[1])).sum())


def _sample(df: pd.DataFrame, n: int = SAMPLE) -> tuple[pd.DataFrame, bool]:
    return (df, False) if len(df) <= n else (df.sample(n, random_state=0).sort_index(), True)


def _fnum(v, d=1):
    return "–" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:+.{d}f}"


class Card(dict):
    pass


def _card(cid, title, question, failure, fig, n, notes=()):
    return Card(id=cid, title=title, question=question, failure=failure, n=int(n), notes=list(notes), figure=json.loads(fig.to_json()))


def _caption(cfg: dict, summ: dict, extra: str = "") -> str:
    s, ev = cfg["settings"], summ.get("events", {})
    return (f"run <b>{cfg['run_hash']}</b> · config <b>{cfg['config_hash']}</b> · tier <b>{cfg['tier']}</b> · {html.escape(str(cfg.get('strategy_name') or cfg['strategy']))} (source {cfg['sha']}) · "
            f"params {html.escape(json.dumps(cfg['params']))} · sample: {html.escape(str(cfg['events_desc']))} — {ev.get('n_ok', '?')} of {ev.get('n', '?')} events ran, {summ.get('n_closed', 0)} closed trades "
            f"({summ.get('n_open', 0)} open, not scored) · signal lag {s['signal_lag_ms']:g} ms, order latency {s['order_latency_ms']:g} ms, {s['fill_model']} fills, step {s['step_s']:g} s, {s['session']}, halts {'known to the engine (skip halts on)' if cfg.get('exclude_halts') else 'NOT applied (skip halts off)'} · "
            f"long only, fixed size per trade · realised costs are a lower bound (depth and queue not modelled, D11); the stack of record is {cfg['cost_stack']['round_trip_bp']:.2f} bp / "
            f"{cfg['cost_stack']['round_trip_cents']:.3f} ¢ round trip · 2025 sealed (D40){_reads_note(cfg)}{(' · ' + extra) if extra else ''}")


def _reads_note(cfg: dict) -> str:
    """What the strategy's indicators read besides this name's tape (config.reads): the market panel is selection-conditioned, a model is a walk-forward fit."""
    r = set(cfg.get("reads") or ())
    out = ""
    if "market" in r:
        out += " · reads the market panel (other momentum names of the day, each from when it became knowable): conditional on the archive's selection, size not measurable (A13)"
    if "model" in r:
        out += " · uses a walk-forward model (each event predicted by the fold of its date, trained on earlier dates of other tickers)"
    return out


# ---------------------------------------------------------------------------------------------------------- the cards
def equity_card(closed: pd.DataFrame):
    eq = metrics.equity(closed)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.06, subplot_titles=("cumulative net P&L ($, fixed size per trade)", "drawdown from the running peak ($)"))
    cd = np.column_stack([eq["ticker"], eq["date"], eq["net_bp"].round(1), eq["pnl_usd"].round(2), eq["exit_reason"].astype(str)])
    ht = "trade %{x}  %{customdata[0]} %{customdata[1]}<br>net %{customdata[2]} bp  P&L $%{customdata[3]}  (%{customdata[4]})<extra></extra>"
    fig.add_trace(go.Scattergl(x=eq["n"], y=eq["equity_usd"], mode="lines+markers", line=dict(color=ACC, width=1.5, shape="hv"), marker=dict(size=3, color=np.where(eq["pnl_usd"] >= 0, WIN, LOSS)),
                               customdata=cd, hovertemplate=ht, name="equity", showlegend=False), row=1, col=1)
    fig.add_trace(go.Scattergl(x=eq["n"], y=eq["drawdown_usd"], mode="lines", line=dict(color=LOSS, width=1.2, shape="hv"), fill="tozeroy", fillcolor="rgba(217,100,95,0.18)",
                               customdata=cd, hovertemplate=ht, showlegend=False), row=2, col=1)
    fig.update_xaxes(title_text=f"trade number in time order (n = {len(eq)} closed trades)", row=2, col=1)
    fig.update_yaxes(title_text="$", row=1, col=1)
    fig.update_yaxes(title_text="$", row=2, col=1)
    _layout(fig, f"Trade-sequence equity and drawdown — n = {len(eq)} closed trades, {eq['ticker'].nunique()} tickers", 560)
    return _card("equity", "Equity and drawdown", "Does the strategy make money across the sample, and how deep and how long are the drawdowns?",
                 "A flat or falling line with deep, long drawdowns; or a rise carried by a few steps (see the concentration card).", fig, len(eq),
                 ["Trades are in time order (date, then exit time) with one fixed size each: this is a sequence of independent bets, not a portfolio with capital or concurrency."])


def _violin(fig, y, name, color, row, col, n_note=True):
    d = np.asarray(y, float)
    d = d[np.isfinite(d)]
    s = d if d.size <= SAMPLE else np.random.default_rng(0).choice(d, SAMPLE, replace=False)
    fig.add_trace(go.Violin(y=s, name=f"{name} (n={d.size:,})", box_visible=True, meanline_visible=True, points="all" if s.size <= 1500 else "outliers", jitter=0.4, pointpos=0,
                            marker=dict(size=3, color=color, opacity=0.55), line=dict(color=color), fillcolor="rgba(149,153,158,0.15)", spanmode="hard", hoverinfo="y"), row=row, col=col)
    return d.size > SAMPLE


def dist_card(closed: pd.DataFrame, col: str, unit: str, cid: str, label: str):
    v = closed[col].to_numpy(float)
    v = v[np.isfinite(v)]
    fig = make_subplots(rows=1, cols=2, column_widths=[0.45, 0.55], subplot_titles=(f"every closed trade ({unit})", "empirical CDF"), horizontal_spacing=0.08)
    sub = _violin(fig, v, label, ACC, 1, 1)
    xs = np.sort(v)
    fig.add_trace(go.Scattergl(x=xs, y=np.arange(1, xs.size + 1) / xs.size, mode="lines", line=dict(color=ACC, width=1.6, shape="hv"), hovertemplate=f"%{{x:.1f}} {unit}  share ≤ %{{y:.1%}}<extra></extra>", showlegend=False), row=1, col=2)
    fig.add_vline(x=0, line=dict(color=AMB, dash="dot", width=1), row=1, col=2)
    r, out = _win(v)
    fig.update_yaxes(range=list(r), title_text=unit, row=1, col=1)
    fig.update_xaxes(range=list(r), title_text=unit, row=1, col=2)
    fig.update_yaxes(title_text="share of trades ≤ x", range=[0, 1], row=1, col=2)
    _layout(fig, f"{label}: distribution — n = {v.size:,} closed trades, mean {_fnum(v.mean())}, median {_fnum(np.median(v))} {unit}", 480)
    notes = [f"{out} of {v.size} trades lie outside the opening view ({r[0]:.0f} to {r[1]:.0f} {unit}); they are in the figure: double-click to autorange."] if out else []
    if sub:
        notes.append(f"The violin and its points use a random sample of {SAMPLE} of {v.size} trades (seed 0); the CDF and every statistic use all {v.size}.")
    return _card(cid, f"{label} ({unit})", f"What does one trade's {label.lower()} look like — where is the mass, how heavy are the tails?",
                 "A distribution centred on or left of zero, or a positive mean carried by a thin right tail while the median is negative.", fig, v.size, notes)


def reason_card(closed: pd.DataFrame):
    fig = go.Figure()
    order = closed.groupby("exit_reason")["net_bp"].size().sort_values(ascending=False).index.tolist()
    cats = {k: f"{k} (n={int((closed.exit_reason == k).sum())})" for k in order}
    sub = False
    for k in order:
        d = closed[closed.exit_reason == k]
        d, s_ = _sample(d, max(200, SAMPLE // max(1, len(order))))
        sub |= s_
        fig.add_trace(go.Box(y=d["net_bp"], x=[cats[k]] * len(d), name=cats[k], boxpoints="all", jitter=0.5, pointpos=0, marker=dict(size=3, opacity=0.5), boxmean=True, showlegend=False,
                             hovertemplate="%{y:.1f} bp<extra></extra>"))
    r, out = _win(closed["net_bp"].to_numpy(float))
    fig.update_yaxes(range=list(r), title_text="net bp (realised)")
    fig.update_xaxes(title_text="exit reason (n)")
    _layout(fig, f"Net bp by exit reason — n = {len(closed):,} closed trades", 480)
    notes = [f"{out} points lie outside the opening view; double-click to autorange."] if out else []
    if sub:
        notes.append("Points are a random sample per reason (seed 0); boxes and means are drawn from the sample, the table on the page uses every trade.")
    return _card("reasons", "By exit reason", "Which exits earn and which bleed? Is the edge in the entry or in how the trade is closed?",
                 "Every reason centred below zero, or all of the gain in a reason that fires rarely (n tiny).", fig, len(closed), notes)


def hold_card(closed: pd.DataFrame):
    d, sub = _sample(closed)
    fig = go.Figure()
    for nm, m, c in (("net > 0", d.net_bp > 0, WIN), ("net ≤ 0", d.net_bp <= 0, LOSS)):
        x = d[m]
        fig.add_trace(go.Scattergl(x=np.maximum(x["hold_s"], 1e-3), y=x["net_bp"], mode="markers", marker=dict(size=4, color=c, opacity=0.55), name=f"{nm} (n={int(m.sum())})",
                                   customdata=np.column_stack([x["ticker"], x["date"], x["exit_reason"].astype(str)]), hovertemplate="%{customdata[0]} %{customdata[1]}<br>held %{x:.1f} s  net %{y:.1f} bp  (%{customdata[2]})<extra></extra>"))
    r, out = _win(closed["net_bp"].to_numpy(float))
    fig.update_xaxes(type="log", title_text="holding time (s, log)")
    fig.update_yaxes(range=list(r), title_text="net bp (realised)")
    fig.add_hline(y=0, line=dict(color=AMB, dash="dot", width=1))
    _layout(fig, f"Holding time against net bp — n = {len(closed):,} closed trades", 480)
    notes = [f"{out} points lie outside the opening view; double-click to autorange."] if out else []
    if sub:
        notes.append(f"{SAMPLE} of {len(closed)} trades drawn (random, seed 0).")
    return _card("hold", "Holding time vs net bp", "Does the result depend on how long the trade is held? Do the biggest losses come from the longest holds?",
                 "No structure: a cloud with no slope, centred at zero; or losses piling up at the longest holds (an exit that is not working).", fig, len(closed), notes)


def mfe_card(closed: pd.DataFrame):
    d, sub = _sample(closed)
    fig = go.Figure()
    for nm, m, c in (("net > 0", d.net_bp > 0, WIN), ("net ≤ 0", d.net_bp <= 0, LOSS)):
        x = d[m]
        fig.add_trace(go.Scattergl(x=x["mae_bp"], y=x["mfe_bp"], mode="markers", marker=dict(size=4, color=c, opacity=0.55), name=f"{nm} (n={int(m.sum())})",
                                   customdata=np.column_stack([x["ticker"], x["date"], x["net_bp"].round(1), x["exit_reason"].astype(str)]),
                                   hovertemplate="%{customdata[0]} %{customdata[1]}<br>MAE %{x:.0f}  MFE %{y:.0f} bp  net %{customdata[2]} (%{customdata[3]})<extra></extra>"))
    ry, oy = _win(closed["mfe_bp"].to_numpy(float))
    rx, ox = _win(closed["mae_bp"].to_numpy(float))
    fig.update_xaxes(range=list(rx), title_text="max adverse excursion, bp (worst bid after the fill, from the fill price)")
    fig.update_yaxes(range=list(ry), title_text="max favourable excursion, bp (best bid after the fill)")
    _layout(fig, f"Excursions: what each trade gave back — n = {len(closed):,} closed trades", 480)
    notes = [f"{ox + oy} point-axes lie outside the opening view; double-click to autorange."] if (ox + oy) else []
    if sub:
        notes.append(f"{SAMPLE} of {len(closed)} trades drawn (random, seed 0).")
    return _card("mfe", "MFE vs MAE", "How far did trades run in favour and against before closing? Is the exit leaving the move on the table, or is the stop too tight for the noise?",
                 "Winners and losers indistinguishable in MAE (no stop level separates them), and MFE far above what the trades kept.", fig, len(closed), notes)


def tod_card(closed: pd.DataFrame):
    mins = 4 * 60 + closed["entry_t"].to_numpy(float) / 60000.0
    b = (np.floor(mins / 30.0) * 30).astype(int)
    lab = [f"{x // 60:02d}:{x % 60:02d}" for x in b]
    d = closed.assign(_b=lab).sort_values("_b")
    fig = go.Figure()
    sub = False
    keys = sorted(set(lab))
    for k in keys:
        g = d[d._b == k]
        g, s_ = _sample(g, 300)
        sub |= s_
        fig.add_trace(go.Box(y=g["net_bp"], name=f"{k} (n={int((d._b == k).sum())})", boxpoints="all", jitter=0.5, pointpos=0, boxmean=True, marker=dict(size=3, opacity=0.5), showlegend=False,
                             hovertemplate="%{y:.1f} bp<extra></extra>"))
    r, out = _win(closed["net_bp"].to_numpy(float))
    fig.update_yaxes(range=list(r), title_text="net bp (realised)")
    fig.update_xaxes(title_text="entry time, 30-minute bin (ET) (n)")
    _layout(fig, f"Net bp by time of day of the entry — n = {len(closed):,} closed trades", 480)
    notes = [f"{out} points lie outside the opening view; double-click to autorange."] if out else []
    if sub:
        notes.append("Points are a random sample per bin (seed 0).")
    return _card("tod", "By time of day", "Is the result the same through the session, or does it live in one part of the day?", "Bins that disagree in sign with tiny n each, or one bin carrying all the gain.", fig, len(closed), notes)


def _fp(closed: pd.DataFrame, years: list):
    rows = []
    for y in years:
        for nm, sel in (("all tickers", closed[closed.year == y]), ("first-seen tickers", closed[(closed.year == y) & closed.first_seen])):
            if not len(sel):
                continue
            g = metrics.group_stats(sel.assign(_k=1), "_k", reps=1000)[0]
            rows.append((y, nm, g))
    return rows


def year_card(closed: pd.DataFrame):
    years = sorted(closed.year.unique().tolist())
    rows = _fp(closed, years)
    ev = metrics.event_table(closed)
    ev["year"] = ev["date"].str[:4].astype(int)
    fig = go.Figure()
    ylab = []
    for nm, color, dy in (("all tickers", ACC, 0.0), ("first-seen tickers", AMB, 0.0)):
        rr = [r for r in rows if r[1] == nm]
        if not rr:
            continue
        ys = [f"{r[0]}  (n={r[2]['n']}, {r[2]['n_tickers']} tickers)" for r in rr]
        ylab += ys
        err = [(r[2]["ci_net_bp"]["hi"] - r[2]["mean_net_bp"]) if r[2]["ci_net_bp"] else 0 for r in rr]
        erm = [(r[2]["mean_net_bp"] - r[2]["ci_net_bp"]["lo"]) if r[2]["ci_net_bp"] else 0 for r in rr]
        fig.add_trace(go.Scatter(x=[r[2]["mean_net_bp"] for r in rr], y=[f"{r[0]}" for r in rr], mode="markers+text", name=f"{nm} — mean, 95% ticker-clustered CI",
                                 text=[f"n={r[2]['n']}, {r[2]['n_tickers']} tk" for r in rr], textposition="top right" if color == ACC else "bottom right", textfont=dict(size=10, color=color),
                                 error_x=dict(type="data", symmetric=False, array=err, arrayminus=erm, color=color, thickness=1.6, width=5), marker=dict(size=9, color=color, symbol="diamond" if "first" in nm else "circle"),
                                 offsetgroup=nm, customdata=np.array([[r[2]["n"], r[2]["n_tickers"], r[2]["n_events"], r[2]["median_net_bp"], r[2]["mean_stack_bp"]] for r in rr], dtype=float),
                                 hovertemplate=f"{nm}<br>%{{y}}: mean %{{x:.1f}} bp<br>n=%{{customdata[0]:.0f}} trades, %{{customdata[1]:.0f}} tickers, %{{customdata[2]:.0f}} events<br>median %{{customdata[3]:.1f}} bp  stack of record mean %{{customdata[4]:.1f}} bp<extra></extra>"))
    e2 = ev.copy()
    fig.add_trace(go.Scattergl(x=e2["mean_net_bp"], y=e2["year"].astype(str), mode="markers", marker=dict(size=4, color="rgba(149,153,158,0.45)"), name=f"per-event mean (n={len(e2)} events)",
                               customdata=np.column_stack([e2["ticker"], e2["date"], e2["n"]]), hovertemplate="%{customdata[0]} %{customdata[1]}<br>event mean %{x:.1f} bp over %{customdata[2]} trades<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=AMB, dash="dot", width=1))
    fig.update_xaxes(title_text="mean net bp (realised)")
    fig.update_yaxes(title_text="year of the event", categoryorder="category ascending", type="category")
    _layout(fig, f"Mean net bp by year, all tickers and first-seen tickers — n = {len(closed):,} trades, {closed.ticker.nunique()} tickers", 520)
    notes = ["The interval resamples whole tickers (D38): trades on one name are not independent. A year with one ticker has no interval (shown as a point). 'First-seen' = the ticker's first in-scope event in the catalog, a repeat-ticker check.",
             f"{int(closed['first_seen'].sum())} of {len(closed)} trades are on first-seen tickers."]
    return _card("years", "By year and first-seen tickers", "Does the result hold in every year, and for tickers the strategy has not seen before? Or is it a repeat-ticker or one-year effect?",
                 "Years that disagree in sign; intervals that straddle zero; first-seen tickers sitting left of the all-ticker point.", fig, len(closed), notes)


def cost_card(closed: pd.DataFrame, cs: dict):
    cols = (("gross_bp", "gross (mid to mid)"), ("net_bp", "net realised"), ("net_stack_bp", "net, stack of record"), ("_spread_bp", "spread paid (gross − net)"))
    colc = (("gross_cents", "gross (mid to mid)"), ("net_cents", "net realised"), ("net_stack_cents", "net, stack of record"), ("_spread_c", "spread paid (gross − net)"))
    d = closed.assign(_spread_bp=closed.gross_bp - closed.net_bp, _spread_c=closed.gross_cents - closed.net_cents)
    fig = make_subplots(rows=1, cols=2, subplot_titles=("basis points", "cents per share"), horizontal_spacing=0.09)
    colors = (NEUT, ACC, AMB, LOSS)
    for j, (spec, unit, ln) in enumerate(((cols, "bp", cs["round_trip_bp"]), (colc, "¢", cs["round_trip_cents"]))):
        for (c, nm), color in zip(spec, colors):
            v = d[c].to_numpy(float)
            v = v[np.isfinite(v)]
            s = v if v.size <= 1200 else np.random.default_rng(0).choice(v, 1200, replace=False)
            fig.add_trace(go.Violin(y=s, name=f"{nm} (n={v.size:,})", box_visible=True, meanline_visible=True, points="all" if s.size <= 400 else False, marker=dict(size=3, color=color, opacity=0.5), line=dict(color=color),
                                    fillcolor="rgba(149,153,158,0.12)", spanmode="hard", legendgroup=nm, showlegend=(j == 0), hovertemplate="%{y:.2f}<extra>" + nm + "</extra>"), row=1, col=j + 1)
        fig.add_hline(y=ln, line=dict(color=AMB, dash="dash", width=1), annotation_text=f"stack of record round trip {ln:g} {unit}", annotation_position="top left", row=1, col=j + 1)
        fig.update_yaxes(title_text=unit, row=1, col=j + 1)
    _layout(fig, f"What each trade earned and what it paid — n = {len(closed):,} closed trades", 520)
    sp = float(np.median(d["_spread_bp"]))
    return _card("costs", "Cost: realised vs stack of record", "How much of the gross move does crossing the spread consume — and does the committed cost stack describe what these fills paid?",
                 "Spread paid far above the stack-of-record line (the stack understates cost on these names), or gross ≈ 0 so net is only cost.", fig, len(closed),
                 [f"Median spread paid {sp:.1f} bp against the stack of record {cs['round_trip_bp']:.2f} bp. Depth, queue position and partial fills are not modelled: realised cost is a LOWER bound (D11)."])


def concentration_card(closed: pd.DataFrame):
    ev = metrics.event_table(closed).sort_values("pnl_usd", ascending=False).reset_index(drop=True)
    pos = ev["pnl_usd"].clip(lower=0)
    cum = pos.cumsum() / pos.sum() if pos.sum() > 0 else pos * 0
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.08, subplot_titles=("P&L of each event ($, sorted)", "share of all winning P&L reached by the top k events"))
    cd = np.column_stack([ev["ticker"], ev["date"], ev["n"], ev["mean_net_bp"].round(1)])
    fig.add_trace(go.Bar(x=np.arange(1, len(ev) + 1), y=ev["pnl_usd"], marker_color=np.where(ev["pnl_usd"] >= 0, WIN, LOSS), customdata=cd,
                         hovertemplate="rank %{x}: %{customdata[0]} %{customdata[1]}<br>$%{y:.2f} over %{customdata[2]} trades (mean %{customdata[3]} bp)<extra></extra>", showlegend=False), row=1, col=1)
    fig.add_trace(go.Scatter(x=np.arange(1, len(ev) + 1), y=cum, mode="lines+markers", line=dict(color=ACC, width=1.5, shape="hv"), marker=dict(size=3), customdata=cd,
                             hovertemplate="top %{x} events: %{y:.1%} of winning P&L<extra></extra>", showlegend=False), row=2, col=1)
    fig.update_yaxes(title_text="$", row=1, col=1)
    fig.update_yaxes(title_text="share", tickformat=".0%", range=[0, 1.02], row=2, col=1)
    fig.update_xaxes(title_text=f"event rank by P&L (n = {len(ev)} events with a closed trade)", row=2, col=1)
    _layout(fig, f"Concentration of P&L across events — n = {len(ev)} events, {len(closed):,} closed trades", 560)
    top3 = float(cum.iloc[min(2, len(cum) - 1)]) if len(cum) else 0.0
    return _card("concentration", "Concentration of P&L", "Is the result spread over many events, or carried by a handful?",
                 "A steep cumulative curve (a few events hold most of the winning P&L) and a bar chart with one or two towers.", fig, len(ev),
                 [f"The top 3 events hold {top3:.0%} of all winning P&L." if pos.sum() > 0 else "No event has positive P&L."])


def control_card(summ: dict):
    c = summ.get("control") or {}
    m = np.asarray(c.get("null_mean_net_bp") or [], float)
    if not m.size:
        return None
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.05)
    fig.add_trace(go.Histogram(x=m, nbinsx=max(8, min(40, int(np.sqrt(m.size) * 2))), marker_color=NEUT, opacity=0.85, name=f"random-entry controls (n = {m.size} replicates)", hovertemplate="%{x:.1f} bp: %{y} replicates<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=m, y=np.zeros(m.size), mode="markers", marker=dict(symbol="line-ns-open", size=12, color=NEUT), showlegend=False, hovertemplate="%{x:.1f} bp<extra>control replicate</extra>"), row=2, col=1)
    rm = c["real_mean_net_bp"]
    fig.add_vline(x=rm, line=dict(color=AMB, width=2.5), annotation_text=f"strategy: {rm:+.1f} bp (n = {c['n_real']} trades)", annotation_position="top left", row=1, col=1)
    fig.add_vline(x=rm, line=dict(color=AMB, width=2.5), row=2, col=1)
    fig.add_vline(x=0, line=dict(color=AXIS, dash="dot", width=1), row=1, col=1)
    fig.update_xaxes(title_text="mean net bp over all events (realised, spread crossed)", row=2, col=1)
    fig.update_yaxes(title_text="replicates", row=1, col=1)
    fig.update_yaxes(visible=False, row=2, col=1)
    _layout(fig, f"Random-entry control — {m.size} replicates, mean {c['null_mean']:+.1f} bp (5–95%: {c['q05']:+.1f} to {c['q95']:+.1f})", 480)
    pz = f", z = {c['z']:+.1f}" if c.get("z") is not None else ""
    return _card("control", "Random-entry control", "Do the strategy's entry times earn more than the same exits, at the same cost, entered at random times on the same events?",
                 "The strategy's line sits inside the spread of the controls (a rank near the middle): no entry timing beyond what the exits and the market's drift give.", fig, m.size,
                 [f"{c['p_ge']:.3f} of replicates (counting the strategy as one) are at least as good as the strategy{pz}. Each replicate draws the same number of entries per event as the strategy made ({c['n_real']} in all; "
                  f"{c['n_null_mean']:.0f} per replicate on average, fewer when random points overlap or cannot fill), uniformly over the session's decision points, with the strategy's exits and settings.",
                  "This is the NEGATIVE control only. A 'real exceeds null' claim also needs a positive control (a planted edge the method must find), a null-parameter sweep and a blindness test (Control Standard); none is run here. "
                  "It ignores which time of day the strategy prefers."])


def cards(run: dict) -> list[dict]:
    """All cards of a loaded run (store.load()) with the same caption on each. Empty when there is no closed trade."""
    cfg, summ, trades = run["config"], run["summary"], run["trades"]
    closed = trades[trades["status"] == "closed"] if len(trades) else trades
    if not len(closed):
        return []
    cs = cfg["cost_stack"]
    out = [equity_card(closed), dist_card(closed, "net_bp", "bp", "dist_bp", "Net return"), dist_card(closed, "net_cents", "¢", "dist_cents", "Net return per share"), reason_card(closed), hold_card(closed),
           mfe_card(closed), tod_card(closed), year_card(closed), cost_card(closed, cs), cost_multiple_card(closed, cs), concentration_card(closed)]
    cc = control_card(summ)
    if cc is not None:
        out.insert(1, cc)
    ctl = cfg.get('control')
    cap = _caption(cfg, summ, f"random-entry control: {ctl['reps']} replicates, seed {ctl['seed']}" if ctl else '')
    for c in out:
        c["caption"] = cap
        c["hash"] = cfg["run_hash"]
    return out


def _isnum(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def cost_multiple_card(closed: pd.DataFrame, cs: dict):
    """No re-run needed: a trade's spread paid is gross − net, so a cost multiple m gives net_m = gross − m × spread. The break-even multiple is where the mean net crosses zero."""
    mult = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)
    spread = closed["gross_bp"] - closed["net_bp"]
    rows = []
    for m in mult:
        d = closed.assign(_n=closed["gross_bp"] - m * spread)
        ci = metrics.cluster_bootstrap(d, "_n", "ticker", 1000, 0) if d["ticker"].nunique() >= 2 else None
        rows.append((m, float(d["_n"].mean()), ci, float(d["_n"].median()), float((d["_n"] > 0).mean())))
    fig = make_subplots(rows=1, cols=2, subplot_titles=("mean net bp, 95% ticker-clustered interval", "share of trades with net > 0"), horizontal_spacing=0.1)
    cats = [f"{m:g}× (n={len(closed)})" for m, *_ in rows]
    fig.add_trace(go.Scatter(x=cats, y=[r[1] for r in rows], mode="markers", marker=dict(size=9, color=ACC), name="mean",
                             error_y=dict(type="data", symmetric=False, array=[(r[2]["hi"] - r[1]) if r[2] else 0 for r in rows], arrayminus=[(r[1] - r[2]["lo"]) if r[2] else 0 for r in rows], color=ACC, thickness=1.6, width=5),
                             hovertemplate="spread paid × %{x}<br>mean %{y:.1f} bp<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=cats, y=[r[3] for r in rows], mode="markers", marker=dict(size=8, color=AMB, symbol="diamond"), name="median", hovertemplate="median %{y:.1f} bp<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=cats, y=[r[4] for r in rows], mode="lines+markers", line=dict(color=WIN, width=1.5), marker=dict(size=6), showlegend=False, hovertemplate="%{y:.1%} of trades win<extra></extra>"), row=1, col=2)
    fig.add_hline(y=0, line=dict(color=AXIS, dash="dot", width=1), row=1, col=1)
    fig.update_xaxes(title_text="spread paid, as a multiple of what the fills paid (1× = the simulated fills)")
    fig.update_yaxes(title_text="bp", row=1, col=1)
    fig.update_yaxes(title_text="share", tickformat=".0%", row=1, col=2)
    mg, ms = float(closed["gross_bp"].mean()), float(spread.mean())
    be = mg / ms if ms > 0 else None
    _layout(fig, f"Sensitivity to the cost of crossing the spread — n = {len(closed):,} closed trades", 460)
    return _card("cost_multiple", "Cost multiple", "How far does the result move if the spread cost were different? At what multiple of the realised cost does the mean reach zero?",
                 "The mean crossing zero at a multiple near or below 1×: the result is not robust to the cost estimate (and the realised cost is already a lower bound, D11).", fig, len(closed),
                 [f"Mean gross {mg:+.1f} bp, mean spread paid {ms:.1f} bp" + (f": the mean net is zero at {be:.2f}× the realised spread." if be is not None else "."),
                  "This is a SENSITIVITY on the trades kept: nothing is re-selected, no entry changes (a changed cost would change what a strategy chooses, which this cannot show)."])


def sweep_card(points: list[dict], key: str, kind: str):
    """points: [{value, hash, trades (DataFrame)}], one run per value of `key` (a strategy parameter or an engine setting), every other setting equal. ALL points are drawn; none is picked."""
    pts = sorted(points, key=lambda p: (0, p["value"]) if _isnum(p["value"]) else (1, str(p["value"])))
    labels = [f"{p['value']:g}" if _isnum(p["value"]) else str(p["value"]) for p in pts]
    cats = []
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.58, 0.42], vertical_spacing=0.08, subplot_titles=(f"net bp of every trade, by {key}", "mean net bp, 95% ticker-clustered interval; mean gross for comparison"))
    sub = False
    for p, lab in zip(pts, labels):
        t = p["trades"]
        cl = t[t["status"] == "closed"] if len(t) else t
        cat = f"{lab} (n={len(cl)})"
        cats.append(cat)
        if not len(cl):
            continue
        y = cl["net_bp"].to_numpy(float)
        s = y if y.size <= 1500 else np.random.default_rng(0).choice(y, 1500, replace=False)
        sub |= y.size > 1500
        fig.add_trace(go.Violin(x=[cat] * s.size, y=s, name=cat, box_visible=True, meanline_visible=True, points="all" if s.size <= 400 else False, jitter=0.4, pointpos=0, spanmode="hard",
                                marker=dict(size=3, color=ACC, opacity=0.5), line=dict(color=ACC), fillcolor="rgba(149,153,158,0.15)", showlegend=False, hoverinfo="y"), row=1, col=1)
    xs, ym, lo, hi, yg, ns = [], [], [], [], [], []
    for p, cat in zip(pts, cats):
        t = p["trades"]
        cl = t[t["status"] == "closed"] if len(t) else t
        if not len(cl):
            continue
        ci = metrics.cluster_bootstrap(cl, "net_bp", "ticker", 1000, 0) if cl["ticker"].nunique() >= 2 else None
        m = float(cl["net_bp"].mean())
        xs.append(cat)
        ym.append(m)
        yg.append(float(cl["gross_bp"].mean()))
        ns.append(int(len(cl)))
        hi.append((ci["hi"] - m) if ci else 0.0)
        lo.append((m - ci["lo"]) if ci else 0.0)
    fig.add_trace(go.Scatter(x=xs, y=ym, mode="markers", marker=dict(size=9, color=ACC), name="mean net (realised)", customdata=ns,
                             error_y=dict(type="data", symmetric=False, array=hi, arrayminus=lo, color=ACC, thickness=1.6, width=5), hovertemplate=f"{key} %{{x}}<br>mean net %{{y:.1f}} bp, n=%{{customdata}}<extra></extra>"), row=2, col=1)
    fig.add_trace(go.Scatter(x=xs, y=yg, mode="markers", marker=dict(size=8, color=NEUT, symbol="diamond"), name="mean gross (mid to mid)", hovertemplate="gross %{y:.1f} bp<extra></extra>"), row=2, col=1)
    fig.add_hline(y=0, line=dict(color=AMB, dash="dot", width=1), row=2, col=1)
    fig.update_xaxes(categoryorder="array", categoryarray=cats, title_text=f"{key} (n = closed trades)", row=2, col=1)
    fig.update_xaxes(categoryorder="array", categoryarray=cats, row=1, col=1)
    fig.update_yaxes(title_text="bp", row=1, col=1)
    fig.update_yaxes(title_text="bp", row=2, col=1)
    _layout(fig, f"Sensitivity of the result to {key} — {len(pts)} runs, {sum(ns):,} closed trades in all", 640)
    notes = [f"Every value is drawn and none is chosen. The {key} that looks best on this sample is the one this sample favours: picking it is selection on the sample, not a finding (CLAUDE.md: sensitivity analyses "
             "are runnable, counterfactual re-selection is not).", f"Each point is a separate saved run ({', '.join(p['hash'] for p in pts)}); all other parameters and settings are equal."]
    if sub:
        notes.append("Violins use a random sample of 1500 trades where a run has more (seed 0); means and intervals use every trade.")
    return _card("sweep", f"Sweep: {key}", f"How does the result change as {key} changes, everything else equal?",
                 "A mean that moves with the setting but stays below zero everywhere, or an optimum at one point with neighbours that disagree: a fragile or absent edge.", fig, sum(ns), notes)
