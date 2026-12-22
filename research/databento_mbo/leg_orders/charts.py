"""Leg / pause / resolution study, step 3: the charts (Plotly, standalone HTML, one per file, shared offline plotly.min.js in results/databento_mbo/leg_orders/charts/).

    python -m research.databento_mbo.leg_orders.charts [png-folder]

Chart contract (written before the charts were drawn; the registered numbers had already been read):

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|------|----------|----------|---------|--------------------------|
| 01 | 01_phases.html | Do the orders near the touch behave differently in a leg up, a pause and a pullback? | six panels, one measure each; x = phase, y = one value per event-day, box + points, colour = half-year | event-days under each phase | the three boxes of a panel sit on each other, or the halves disagree |
| 02 | 02_around_the_high.html | What changes around the last high of a leg? | four stacked panels sharing x = seconds from the high; y = one value per event-day and 5 s, median line with the middle half shaded | event-days in the title | flat lines through zero seconds |
| 03 | 03_before_the_break.html | When do pauses that break up and pauses that break down start to look different? | as 02, x = seconds from the break, colour = which way it broke | event-days per colour | the two colours on each other until the break |
| 04 | 04_registered_read.html | Which of the 12 order features go with breaking up, beside the baseline? | y = feature, x = change in the chance of breaking up per 1 s.d. (points) with 95% interval; colour = sample; cross = what shuffled outcomes give | pauses and tickers in the legend | intervals cover zero, or the halves have opposite signs, or the dot sits on its cross |
| 05 | 05_sweeps.html | Do the three that held survive other leg sizes and stall times? | three panels, x = effect with interval, y = definition | pauses per half beside each definition | sign flips or intervals over zero away from the main definition |
| 06 | 06_position.html | How much does the place in the range matter, against the order features? | x = place of the price between the two exits (20 equal steps), y = share that broke up with 95% interval, colour = half; second panel, the same for tenths of net buying at the ask | pauses per point on hover and as bars of counts in a third and fourth panel | flat at the overall rate |
| 07 | 07_money.html | What did buying the pause return after the spread? | cumulative distribution of the return, one line per group | pauses and tickers in the legend | (if a trade existed) most of a line right of zero |

Every caption carries the sample, the filters and the config hash. No smoothing. Points outside the opening view stay in the figure; the caption counts them."""
import hashlib
import json
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analyze import BASE, FEATS, RES, cboot, load, scaler
from .extract import CFG, OUT, C

DIR = RES / "charts"
HASH = hashlib.sha256((C.REPO / "config" / "leg_orders.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
BLUE, ORANGE, GREY = "#2a78d6", "#d95f0e", "#7a7a75"
INK = dict(family="Segoe UI, sans-serif", size=13, color="#0b0b0b")
NAMES = {"bid_net": "bids: placed minus pulled", "ask_net": "asks: placed minus pulled", "take_imb": "net buying (asks lifted minus bids hit)", "bid_fill_share": "bids that left: share hit, not pulled",
         "ask_fill_share": "asks that left: share lifted, not pulled", "bid_old": "bids resting over a minute", "ask_old": "asks resting over a minute", "depth_imb": "more resting on the bid than the ask",
         "bid_big": "largest bid's share", "ask_big": "largest ask's share", "hidden_share": "prints against hidden orders", "cooling": "message rate, pause against leg"}
POOL = "2023 event-days with a bought Nasdaq order file (every one had a +30% day), 08:00-16:00 ET, orders within 1% of the touch"


def finish(fig, name, title, cap, h, pngs):
    words, lines, w = (cap + f" Config leg_orders.json, hash {HASH}.").split(" "), [""], 175
    for x in words:
        if len(lines[-1]) + len(x) > w:
            lines.append("")
        lines[-1] += x + " "
    fig.update_layout(title=dict(text=title, x=0, xref="paper", y=1, yref="container", yanchor="top", pad=dict(t=12), font=dict(size=17)), font=INK, template="plotly_white", height=h, width=1200,
                      margin=dict(l=90, r=30, t=95, b=75 + 16 * len(lines)), legend=dict(orientation="h", y=1.0, yref="container", yanchor="top", x=0, xref="paper"), hoverlabel=dict(font_size=12))
    fig.update_layout(legend=dict(y=1 - 40 / h))
    fig.add_annotation(text="<br>".join(lines), xref="paper", yref="paper", x=0, y=0, yshift=-48, yanchor="top", xanchor="left", align="left", showarrow=False, font=dict(size=11, color="#52514e"))
    DIR.mkdir(parents=True, exist_ok=True); fig.write_html(DIR / f"{name}.html", include_plotlyjs="directory", full_html=True)
    if pngs:
        fig.write_image(f"{pngs}/{name}.png", scale=1)
    print(name)


def phases(pngs):
    g = pd.read_parquet(OUT / "segments.parquet"); g["half"] = np.where(g.date <= CFG["data"]["discovery"][1], "H1", "H2"); g["dur"] = g.s1 - g.s0; lv = ["dep_b", "dep_a", "old_b", "old_a"]; g[lv] = g[lv].mul(g.dur, axis=0)
    fl = [f"{k}_{s}" for s in "ba" for k in ("add", "fill", "move", "pull")]; a = g.groupby(["half", "kind", "ticker", "date"])[fl + lv + ["msgs"]].sum(); n0 = len(a); a = a[a.msgs >= 200].reset_index()
    M = {"Net buying: (asks lifted - bids hit) / both": (a.fill_a - a.fill_b) / (a.fill_a + a.fill_b), "Resting: (bids - asks) / both": (a.dep_b - a.dep_a) / (a.dep_b + a.dep_a),
         "Asks that left: share lifted": a.fill_a / (a.fill_a + a.move_a + a.pull_a), "Bids that left: share hit": a.fill_b / (a.fill_b + a.move_b + a.pull_b),
         "Asks resting over a minute, share": a.old_a / a.dep_a, "Bids resting over a minute, share": a.old_b / a.dep_b}
    cnt = a.groupby(["kind", "half"]).size(); fig = make_subplots(2, 3, subplot_titles=list(M), vertical_spacing=.14, horizontal_spacing=.06)
    lab = {"leg": "leg up", "pause": "pause", "pullback": "pullback"}; txt = {k: f"{v}<br>n {cnt[k, 'H1']:,} / {cnt[k, 'H2']:,}" for k, v in lab.items()}; T = {}
    for i, (m, v) in enumerate(M.items()):
        for h, c in (("H1", BLUE), ("H2", ORANGE)):
            for k in lab:
                T[f"{m} | {k} | {h}"] = [round(float(q), 3) for q in v[(a.half == h) & (a.kind == k)].quantile([.25, .5, .75])]
            q = a.half == h; fig.add_box(x=a.kind[q].map(txt), y=v[q], name={"H1": "Jan-Jun 2023", "H2": "Jul-Dec 2023"}[h], legendgroup=h, showlegend=i == 0, marker=dict(color=c, size=2, opacity=.25), line=dict(width=1.8), offsetgroup=h, boxpoints="all", jitter=.6, pointpos=0, fillcolor="rgba(0,0,0,0)", hoverinfo="skip", row=i // 3 + 1, col=i % 3 + 1)
    fig.update_layout(boxmode="group", boxgap=.25, boxgroupgap=.15); fig.update_xaxes(categoryorder="array", categoryarray=list(txt.values())); fig.update_yaxes(tickformat=".0%")
    finish(fig, "01_phases", "What Nasdaq's displayed orders do in a leg up, a pause and a pullback", f"{POOL}. One point per event-day and phase, all of that day's legs (or pauses, or pullbacks) added together in dollars; {n0 - len(a):,} of {n0:,} day-phases with under 200 order messages left out; n is event-days, first / second half. Phases are the registered definition: a leg is +5% off the 10-minute low, a pause is 60 s without a new high, a pullback gives back half the leg. A leg is defined by rising prices and a pullback by falling ones, so some of the difference in net buying is built in.", 820, pngs)
    return T


def curves(pngs):
    ix = pd.read_parquet(OUT / "curves_index.parquet"); X = np.load(OUT / "curves.npy", mmap_mode="r"); j = {c: i for i, c in enumerate(json.load(open(OUT / "meta.json"))["columns"])}
    d = load(); d = d[(d.variant == "base") & d.gate][["ticker", "date", "k"]].assign(ok=1); m = ix.merge(d, how="left", on=["ticker", "date", "k"]).ok.eq(1).to_numpy(); t = np.arange(-117.5, 60, 5)
    P = {"Net buying: (asks lifted - bids hit) / both": ("fill_a", "fill_b", 1), "Resting: (bids - asks) / both": ("dep_b", "dep_a", 1), "Bids resting over a minute, share": ("old_b", "dep_b", 0), "Asks resting over a minute, share": ("old_a", "dep_a", 0)}

    def days(sel):
        f = np.flatnonzero(sel); q = ix.iloc[f].groupby(["ticker", "date"]).ngroup().to_numpy(); S = np.zeros((q.max() + 1,) + X.shape[1:]); np.add.at(S, q, np.nan_to_num(X[f])); return S, len(f)
    T = {}

    def draw(name, title, sets, cap, xt):
        fig = make_subplots(4, 1, shared_xaxes=True, subplot_titles=list(P), vertical_spacing=.05)
        for lb, col, S, n in sets:
            for i, (nm, (a, b, sg)) in enumerate(P.items()):
                u, w = S[:, j[a]], S[:, j[b]]; den = u + w if sg else w; v = np.where(den > 0, (u - w if sg else u) / np.where(den > 0, den, 1), np.nan); lo, md, hi = np.nanquantile(v, [.25, .5, .75], axis=0); T[f"{name} | {lb} | {nm}"] = [round(float(z), 3) for z in md]
                rgb = "42,120,214" if col == BLUE else "217,95,14"
                fig.add_scatter(x=np.r_[t, t[::-1]], y=np.r_[hi, lo[::-1]], fill="toself", fillcolor=f"rgba({rgb},.15)", line=dict(width=0), hoverinfo="skip", showlegend=False, row=i + 1, col=1)
                fig.add_scatter(x=t, y=md, mode="lines+markers", marker=dict(size=4), line=dict(color=col, width=2), name=f"{lb} (n = {n:,} pauses, {len(S):,} event-days)", legendgroup=lb, showlegend=i == 0, customdata=(~np.isnan(v)).sum(0), hovertemplate="%{x:.0f} s: %{y:.0%}, %{customdata} event-days", row=i + 1, col=1)
        fig.add_vline(x=0, line=dict(color=GREY, width=1, dash="dot")); fig.update_yaxes(tickformat=".0%"); fig.update_xaxes(title_text=xt, row=4, col=1); finish(fig, name, title, cap, 980, pngs)
    band = "Line = the median event-day, shade = the middle half of event-days, one value per event-day and 5 s (that day's pauses added together in dollars; event-days with nothing in a bin are left out of it, count on hover). Gated pauses only (spread 3% or less at decision, 30+ messages). No smoothing."
    draw("02_around_the_high", "Around the last high of a leg", [("all pauses", BLUE, *days(m & (ix.anchor == "high").to_numpy()))], f"{POOL}. {band} The high is only known as the high 60 s later, so this is a picture made with hindsight; buying before a high and selling after it is partly built in.", "seconds from the last high")
    draw("03_before_the_break", "Before a pause breaks up, and before it breaks down", [(lb, c, *days(m & (ix.anchor == "end").to_numpy() & (ix.exit == e).to_numpy())) for lb, c, e in (("broke up", BLUE, "up"), ("broke down", ORANGE, "down"))], f"{POOL}. {band} Lined up on the break, which is a price move: the last seconds before zero contain the move itself.", "seconds from the break")
    return T


def read(pngs):
    R = json.load(open(RES / "results.json")); B = R["variants"]["base"]; n = B["_n"]; order = sorted(FEATS, key=lambda f: B[f]["h1"]); fig = go.Figure()
    S = [("h1", f"Jan-Jun, n {n['h1']:,}, {n['h1_tickers']} tickers", BLUE, "circle", .22), ("h2", f"Jul-Dec, n {n['h2']:,}, {n['h2_tickers']} tickers", ORANGE, "square", 0), ("first", f"Jul-Dec, tickers not seen before, n {n['first']:,}", GREY, "diamond", -.22)]
    for k, lb, c, sy, off in S:
        fig.add_scatter(x=[B[f][k] * 100 for f in order], y=[i + off for i in range(12)], mode="markers", marker=dict(color=c, symbol=sy, size=9), error_x=dict(array=[B[f][k + "_se"] * 196 for f in order], width=0, thickness=1.6), name=lb, hovertemplate="%{x:+.1f} points")
    for z, c, off in ((0, BLUE, .22), (1, ORANGE, 0)):
        fig.add_scatter(x=[R["after"][f]["shuffle_mean"][z] * 100 for f in order], y=[i + off for i in range(12)], mode="markers", marker=dict(color=c, symbol="x-thin", size=9, line=dict(width=2, color=c)), name="shuffled outcomes, " + ("Jan-Jun" if z == 0 else "Jul-Dec"), hovertemplate="%{x:+.1f} points")
    fig.add_vline(x=0, line=dict(color="#0b0b0b", width=1)); fig.update_yaxes(tickvals=list(range(12)), ticktext=[("<b>%s</b>" if B[f]["holds"] else "%s") % NAMES[f] for f in order]); fig.update_xaxes(title_text="change in the chance of breaking up, points per 1 s.d. of the feature")
    finish(fig, "04_registered_read", "Twelve order features one minute into a pause, beside price position and size", f"{POOL}; gated pauses that broke up or down. Bars are 95% intervals with whole tickers as the unit. Bold = held by the registered rule in both halves. Crosses = the average result when each event-day's outcomes are shuffled within that day (200 times): where a dot sits near its cross, the effect is a difference between event-days, not between pauses. The crosses were added after the read.", 760, pngs)
    V = {"base": "main: leg 5%, stall 60 s", "leg3": "leg 3%", "leg8": "leg 8%", "stall30": "stall 30 s", "stall120": "stall 120 s"}; held = [f for f in FEATS if B[f]["holds"]]; fig = make_subplots(1, 3, shared_yaxes=True, subplot_titles=[NAMES[f] for f in held], horizontal_spacing=.03)
    for i, f in enumerate(held):
        for k, lb, c, sy, off in S[:2]:
            fig.add_scatter(x=[R["variants"][v][f][k] * 100 for v in V], y=[z + off - .11 for z in range(5)], mode="markers", marker=dict(color=c, symbol=sy, size=9), error_x=dict(array=[R["variants"][v][f][k + "_se"] * 196 for v in V], width=0, thickness=1.6), name=lb.split(",")[0], legendgroup=k, showlegend=i == 0, row=1, col=i + 1, hovertemplate="%{x:+.1f} points")
        fig.add_vline(x=0, line=dict(color="#0b0b0b", width=1), row=1, col=i + 1)
    fig.update_yaxes(tickvals=list(range(5)), ticktext=[f"{t}<br>n {R['variants'][v]['_n']['h1']:,} / {R['variants'][v]['_n']['h2']:,}" for v, t in V.items()], range=[4.5, -.5]); fig.update_xaxes(title_text="points per 1 s.d.")
    finish(fig, "05_sweeps", "The three that held, under other definitions of a leg and a pause", f"{POOL}; gated pauses that broke up or down; one setting changed at a time. Bars are 95% intervals with whole tickers as the unit; n is pauses, first / second half.", 520, pngs)


def position(pngs):
    d = load(); d = d[(d.variant == "base") & d.gate & d.res]; fig = make_subplots(2, 2, shared_xaxes=True, row_heights=[.75, .25], vertical_spacing=.06, horizontal_spacing=.08, subplot_titles=["Place of the price between the two exits", "Net buying at the ask during the pause", "", ""]); T = {}
    for h, c, nm in (("H1", BLUE, "Jan-Jun 2023"), ("H2", ORANGE, "Jul-Dec 2023")):
        w = d[d.half == h]
        for col, b, x in ((1, np.clip(np.floor(w.pos * 20), 0, 19), lambda k: (k + .5) / 20), (2, np.clip(np.floor((w.take_imb + 1) * 5), 0, 9), lambda k: -1 + (k + .5) / 5)):
            r = []
            for k in range(20 if col == 1 else 10):
                q = w[b == k]
                if len(q) >= 20:
                    r.append((x(k), q.y.mean(), *cboot(q, q.y.to_numpy()), len(q)))
            r = np.array(r); T[f"{'pos' if col == 1 else 'take_imb'} {h}"] = np.round(r, 3).tolist()
            fig.add_scatter(x=r[:, 0], y=r[:, 1], error_y=dict(array=r[:, 3] - r[:, 1], arrayminus=r[:, 1] - r[:, 2], width=0), mode="markers", marker=dict(color=c, size=8), name=f"{nm} (n = {len(w):,}, {w.ticker.nunique()} tickers)", legendgroup=h, showlegend=col == 1, customdata=r[:, 4], hovertemplate="%{y:.0%} of %{customdata:,.0f}", row=1, col=col)
            fig.add_bar(x=r[:, 0], y=r[:, 4], marker_color=c, legendgroup=h, showlegend=False, row=2, col=col, hovertemplate="%{y:,.0f} pauses")
    small = int(sum(z < 20 for h in ("H1", "H2") for z in np.bincount(np.clip(np.floor(d[d.half == h].pos * 20), 0, 19).astype(int), minlength=20)))
    fig.update_yaxes(tickformat=".0%", range=[0, 1], row=1); fig.update_yaxes(title_text="broke up", row=1, col=1); fig.update_yaxes(title_text="pauses", row=2, col=1); fig.update_xaxes(tickformat=".0%", row=2); fig.update_xaxes(title_text="0% = the downside exit, 100% = the upside exit", row=2, col=1); fig.update_xaxes(title_text="-100% = only bids hit, +100% = only asks lifted", row=2, col=2)
    finish(fig, "06_position", "Where the price sits says most of it", f"{POOL}; gated pauses that broke up or down, measured one minute after the high. Bars are 95% intervals with whole tickers as the unit. {small} half-and-step cells with under 20 pauses are not drawn; pauses with no fill of either side have no net buying and are absent on the right. The right panel is raw, not adjusted for the left one.", 680, pngs); return T


def money(pngs):
    d = load(); w = d[(d.variant == "base") & d.gate]; z = scaler(w[(w.half == "H1") & w.res], BASE + FEATS); h1 = w[(w.half == "H1") & w.res]; X = np.c_[np.ones(len(h1)), z(h1, BASE + FEATS)]; co = np.linalg.lstsq(X, h1.y, rcond=None)[0]; cut = np.quantile(X @ co, .8)
    w = w[(w.exit != "open") & (w.buy > 0) & (w.sell > 0)].copy(); w["net"] = (w.sell / w.buy - 1) * 100; h2 = w[w.half == "H2"]; top = h2[np.c_[np.ones(len(h2)), z(h2, BASE + FEATS)] @ co >= cut]; fig = go.Figure(); out = 0
    for nm, g, c, ds in (("every pause, Jan-Jun", w[w.half == "H1"], BLUE, "solid"), ("every pause, Jul-Dec", h2, ORANGE, "solid"), ("Jul-Dec, best fifth by the score fitted on Jan-Jun", top, "#0b0b0b", "dash")):
        v = np.sort(g.net); ci = cboot(g, g.net.to_numpy()); fig.add_scattergl(x=v, y=np.arange(1, len(v) + 1) / len(v), mode="lines", line=dict(color=c, dash=ds, width=2), name=f"{nm}: n {len(v):,}, {g.ticker.nunique()} tickers, mean {v.mean():+.2f}% [{ci[0]:+.2f}, {ci[1]:+.2f}]", hovertemplate="%{y:.0%} at or below %{x:.2f}%"); out += int(((v < -12) | (v > 12)).sum()) if "every" in nm else 0
    fig.add_vline(x=0, line=dict(color=GREY, width=1)); fig.update_xaxes(range=[-12, 12], title_text="return, buying at the Nasdaq ask and selling at the Nasdaq bid, %"); fig.update_yaxes(tickformat=".0%", title_text="share of pauses at or below"); fig.update_layout(legend=dict(orientation="v"))
    finish(fig, "07_money", "Buying the pause and selling when it breaks", f"{POOL}; gated pauses. Bought 1 s after the pause is confirmed, sold 1 s after it breaks or times out; no fees, so real results are worse. Median spread about 0.9%. Intervals on the mean use whole tickers as the unit. {out} pauses lie outside the opening view (double-click to see them).", 640, pngs)


if __name__ == "__main__":
    pngs = sys.argv[1] if len(sys.argv) > 1 else None
    T = {"phases (quartiles over event-days)": phases(pngs), "curves (median event-day per 5 s from -120 s to +60 s)": curves(pngs), "position (x, share up, low, high, n)": position(pngs)}; read(pngs); money(pngs)
    json.dump(T, open(RES / "describe.json", "w"), indent=0)
