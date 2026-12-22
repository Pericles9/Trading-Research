"""Order imbalance as an exit, step 3: charts.

    python -m research.databento_mbo.imbalance_exit.charts [png-folder]

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01 | 01_gain.html | Does the exit rule beat the same trade without it, and beat leaving at the same seconds without the signal? | rows = rule, x = bp per trade with 95% interval; blue = gain over no rule, grey = same seconds with no signal, orange = the signal's part; one column per entry set, one row per period | trades and touched share on the row labels | orange sits on zero, blue sits on grey |
| 02 | 02_distribution.html | Is the gain broad or a few trades? | cumulative share of touched trades by gain (bp), one line per rule, one panel per entry set | touched n in the legend | lines centred on zero |
| 03 | 03_level.html | Do the trades make money with the rule? | mean net bp per trade with 95% interval, one point per rule, one panel per entry set | n under each panel title | everything left of zero whatever the rule |
| 04 | 04_where.html | Where does the signal's part come from? | rows = condition, x = the signal's part per touched trade with 95% interval, one panel per entry set, colour = period | touched n on hover | intervals across zero everywhere |"""
import hashlib
import json
import sys

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analyze import RES, SETS, load
from .run import C, OUT, RULES

HASH = hashlib.sha256((C.REPO / "config" / "imbalance_exit.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
BLUE, ORANGE, GREY, GREEN = "#2a78d6", "#d95f0e", "#9a9a94", "#3b8f5a"
RN = {"none": "no rule", "wait": "wait while buying is strong", "early": "leave early on strong selling", "cut": "cut when all three sell", "all": "the three together"}
SN = {"open": "Buy the open", "leg": "Buy a confirmed leg up", "agents": "Six existing entries"}
PN = {"H1": "Jan-Jun 2023", "H2": "Jul-Dec 2023", "Y24": "2024"}
POOL = "Event-days with a bought Nasdaq order file (every one had a +30% day), entries 08:00-15:30 ET, bought at the ask and sold at the bid half a second after each decision, no fees. Bars are 95% intervals with whole tickers as the unit. 100 bp = 1%."


def finish(fig, name, title, cap, h, pngs):
    lines = [""]
    for x in (cap + f" Config imbalance_exit.json, hash {HASH}.").split(" "):
        if len(lines[-1]) + len(x) > 175:
            lines.append("")
        lines[-1] += x + " "
    fig.update_layout(title=dict(text=title, x=0, xref="paper", y=1, yref="container", yanchor="top", pad=dict(t=12), font=dict(size=17)), font=dict(family="Segoe UI, sans-serif", size=13, color="#0b0b0b"), template="plotly_white", height=h, width=1200,
                      margin=dict(l=210, r=30, t=110, b=80 + 16 * len(lines)), legend=dict(orientation="h", y=1 - 40 / h, yref="container", yanchor="top", x=0, xref="paper"))
    fig.add_annotation(text="<br>".join(lines), xref="paper", yref="paper", x=0, y=0, yshift=-52, yanchor="top", xanchor="left", xshift=-150, align="left", showarrow=False, font=dict(size=11, color="#52514e"))
    d = RES / "charts"; d.mkdir(parents=True, exist_ok=True); fig.write_html(d / f"{name}.html", include_plotlyjs="directory", full_html=True)
    if pngs:
        fig.write_image(f"{pngs}/{name}.png", scale=1)


def main():
    pngs = sys.argv[1] if len(sys.argv) > 1 else None; R = {}; tags = ["2023"] + (["2024"] if (RES / "results_2024.json").is_file() else [])
    for t in tags:
        r = json.load(open(RES / f"results_{t}.json"))
        for k in ("tests", "level", "by"):
            R.setdefault(k, {}).update(r[k])
    P = ["H1", "H2"] + (["Y24"] if len(tags) > 1 else [])
    fig = make_subplots(len(P), 3, shared_xaxes="columns", shared_yaxes=True, horizontal_spacing=.03, vertical_spacing=.06, subplot_titles=[f"{SN[s]}, {PN[h]} (n {R['level'][f'{s} {h} none']['n']:,})" for h in P for s in SETS])
    for a, h in enumerate(P):
        for b, s in enumerate(SETS):
            for key, c, nm, off in (("gain", BLUE, "gain over no rule", .22), ("control", GREY, "leaving at the same seconds without the signal", 0), ("edge", ORANGE, "the signal's part", -.22)):
                v = [R["tests"][f"{s} {h} {r}"] for r in RULES]; x = [q[key] for q in v]
                fig.add_scatter(x=[q[0] for q in x], y=[i + off for i in range(4)], mode="markers", marker=dict(color=c, size=8), error_x=dict(array=[q[2] - q[0] for q in x], arrayminus=[q[0] - q[1] for q in x], width=0), name=nm, legendgroup=nm, showlegend=a + b == 0,
                                customdata=[[q["touched"], q["n"]] for q in v], hovertemplate="%{x:.1f} bp, touched %{customdata[0]:,} of %{customdata[1]:,}", row=a + 1, col=b + 1)
            fig.add_vline(x=0, line=dict(color=GREY, width=1), row=a + 1, col=b + 1)
    fig.update_yaxes(tickvals=list(range(4)), ticktext=[RN[r] for r in RULES], range=[3.6, -.6]); fig.update_xaxes(title_text="bp per trade", row=len(P))
    finish(fig, "01_gain", "What imbalance adds to the exit, per trade", POOL + " Averages over all trades; a trade the rule did not move counts 0.", 300 + 230 * len(P), pngs)
    D = [load(t)[0] for t in tags]; fig = make_subplots(1, 3, shared_yaxes=True, horizontal_spacing=.03, subplot_titles=[SN[s] for s in SETS]); Q = np.r_[0, .001, .005, np.arange(.01, .995, .01), .995, .999, 1]; out = 0
    for b, (s, names) in enumerate(SETS.items()):
        for r, c in zip(RULES, (BLUE, ORANGE, GREEN, "#0b0b0b")):
            v = np.concatenate([d[r][(d.entry.isin(names) & (d[r + "_why"] != "")).to_numpy()].to_numpy() for d in D])
            fig.add_scatter(x=np.quantile(v, Q), y=Q, mode="lines", line=dict(color=c, width=1.8), name=f"{RN[r]}", legendgroup=r, showlegend=b == 0, hovertemplate="%{x:.0f} bp, %{y:.0%} (n " + f"{len(v):,})", row=1, col=b + 1); out += int((np.abs(v) > 500).sum())
            fig.add_annotation(text=f"{RN[r]}: n {len(v):,}", x=490, y=.03 + .05 * RULES.index(r), xanchor="right", showarrow=False, font=dict(size=11, color=c), row=1, col=b + 1)
        fig.add_vline(x=0, line=dict(color=GREY, width=1), row=1, col=b + 1)
    fig.update_xaxes(range=[-500, 500], title_text="net bp gained by the rule"); fig.update_yaxes(tickformat=".0%"); fig.update_yaxes(title_text="share at or below", col=1)
    finish(fig, "02_distribution", "The trades a rule moved, all periods together", POOL + f" Drawn at quantiles including the smallest and largest; {out:,} trades lie outside the opening view (double-click).", 600, pngs)
    fig = make_subplots(1, 3, shared_yaxes=True, horizontal_spacing=.03, subplot_titles=[SN[s] for s in SETS])
    for b, s in enumerate(SETS):
        for h, c, off in zip(P, (BLUE, ORANGE, "#0b0b0b"), (.2, 0, -.2)):
            v = [R["level"][f"{s} {h} {r}"] for r in RN]; fig.add_scatter(x=[q["mean"] for q in v], y=[i + off for i in range(5)], mode="markers", marker=dict(color=c, size=8), error_x=dict(array=[q["hi"] - q["mean"] for q in v], arrayminus=[q["mean"] - q["lo"] for q in v], width=0),
                            name=PN[h], legendgroup=h, showlegend=b == 0, customdata=[[q["n"], q["median"], q["win"]] for q in v], hovertemplate="mean %{x:.1f}, median %{customdata[1]:.1f}, win %{customdata[2]:.0%}, n %{customdata[0]:,}", row=1, col=b + 1)
        fig.add_vline(x=0, line=dict(color=GREY, width=1), row=1, col=b + 1)
    fig.update_yaxes(tickvals=list(range(5)), ticktext=list(RN.values()), range=[4.6, -.6]); fig.update_xaxes(title_text="mean net bp per trade")
    finish(fig, "03_level", "What the trades earn with and without the rule", POOL + " Medians, win rates and n on hover.", 520, pngs)
    labs = [("spread", x) for x in ("under 50 bp", "50-150 bp", "over 150 bp")] + [("px", x) for x in ("under $1", "$1-3", "$3-10", "over $10")] + [("t_dec", x) for x in ("08:00-09:30", "09:30-10:00", "10:00-11:30", "11:30-15:30")]
    fig = make_subplots(1, 3, shared_yaxes=True, horizontal_spacing=.03, subplot_titles=[SN[s] for s in SETS])
    for b, s in enumerate(SETS):
        for h, c, off in zip(P, (BLUE, ORANGE, "#0b0b0b"), (.22, 0, -.22)):
            v = [(i, R["by"].get(f"{s} {h} all {a} {l}")) for i, (a, l) in enumerate(labs)]; v = [(i, q) for i, q in v if q and q["touched"] >= 30]
            fig.add_scatter(x=[q["edge_touched"][0] for _, q in v], y=[i + off for i, _ in v], mode="markers", marker=dict(color=c, size=7), error_x=dict(array=[q["edge_touched"][2] - q["edge_touched"][0] for _, q in v], arrayminus=[q["edge_touched"][0] - q["edge_touched"][1] for _, q in v], width=0),
                            name=PN[h], legendgroup=h, showlegend=b == 1, customdata=[q["touched"] for _, q in v], hovertemplate="%{x:.1f} bp, n %{customdata:,}", row=1, col=b + 1)
        fig.add_vline(x=0, line=dict(color=GREY, width=1), row=1, col=b + 1)
    fig.update_yaxes(tickvals=list(range(len(labs))), ticktext=[{"spread": "spread ", "px": "price ", "t_dec": ""}[a] + l for a, l in labs], range=[len(labs) - .4, -.6]); fig.update_xaxes(title_text="signal's part, bp per moved trade")
    finish(fig, "04_where", "Where the signal's part comes from, the three rules together", POOL + " Description, not tests. Groups with fewer than 100 trades or 30 moved ones are left out.", 700, pngs)


if __name__ == "__main__":
    main()
