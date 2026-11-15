"""The views: each turns a Table into one Plotly figure plus the numbers behind it.

A view is a function `fn(tbl: Table, **opts) -> Result`, registered with `@view(name, question=..., failure=..., defaults={...})`. It never loads data or writes files (render.py does):
that is what makes them modular. To add one, write a function and decorate it; `plot()` and the CLI pick it up by name.

Standing encoding rules (Evidence Standard, .claude/skills/research-charts): n on every chart and per bucket; a distribution behind every aggregate (density + raw points under a
fit, violins under a bin trend); no dual y-axes (two quantities on one time axis are stacked panels sharing x); no smoothing (a fit is a stated model, drawn as one); outliers are
never clipped (the axes open on the 0.5-99.5% window, the rest stay in the figure, and the out-of-view count is in the caption); a colour-blind-safe palette (Okabe-Ito), at most 8 slots."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import expr as X
from . import fits as F
from .data import Table

OKABE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#999999"]          # Okabe-Ito
GRID, AXIS, BG, TXT = "rgba(128,128,128,0.18)", "rgba(128,128,128,0.45)", "rgba(0,0,0,0)", "#d0d4dc"
SPECIAL_COLOR, SPECIAL_FACET = ("time", "event", "phase"), ("phase", "event")

VIEWS: dict = {}
CHOICES = {                                    # option -> what the plot page offers (multi: several at once; suggest: free text with suggestions)
    "fits": {"multi": ["ols", "theilsen", "huber", "poly2", "poly3", "q10", "q50", "q90"]},
    "fit": {"one": ["ols", "theilsen", "huber", "poly2", "poly3"]},
    "method": {"one": ["spearman", "pearson"]},
    "color": {"suggest": ["time", "event", "phase"]},
    "facet": {"suggest": ["phase", "event", "terc:", "quart:"]},
}


@dataclass
class Result:
    fig: go.Figure
    stats: dict = field(default_factory=dict)
    n: int = 0
    notes: list = field(default_factory=list)
    encoding: str = ""
    n_shown: str = ""


def view(name: str, question: str, failure: str, defaults: dict, keys: tuple = ("x", "y"), grid: bool = False):
    """Register a view. `defaults`: its options and their default values (unknown options are rejected). `keys`: the options that hold expressions. `grid`: the view needs
    the regular grid with gaps kept (lead-lag), not just complete rows."""
    def wrap(fn):
        VIEWS[name] = {"fn": fn, "question": question, "failure": failure, "defaults": dict(defaults), "keys": keys, "grid": grid, "doc": (fn.__doc__ or "").strip()}
        return fn
    return wrap


def wanted(name: str, opts: dict) -> list:
    """The expressions a view needs evaluated: its expression-valued options (lists flattened), a colour / facet expression included."""
    out = []
    for k in VIEWS[name]["keys"]:
        v = opts.get(k)
        for e in (v if isinstance(v, (list, tuple)) else [v]):
            if not e:
                continue
            if k == "color" and e in SPECIAL_COLOR:
                continue
            if k == "facet":
                if e in SPECIAL_FACET:
                    continue
                e = e.split(":", 1)[1] if ":" in e else e
            out.append(e)
    return out


# ---------------------------------------------------------------------------------------------------------- shared drawing helpers
def _label(tbl: Table, e: str) -> str:
    k = X.canonical(X.parse(e))
    return tbl.labels.get(k, tbl.labels.get(e, k))


def _col(tbl: Table, e: str) -> np.ndarray:
    return tbl.cols[X.canonical(X.parse(e))]


def _layout(fig: go.Figure, title: str, height: int = 640, width: int | None = None):
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, font=dict(color=TXT, size=12), title=dict(text=title, x=0.01, font=dict(size=15)),
                      height=height, width=width, margin=dict(l=70, r=30, t=70, b=60), legend=dict(orientation="h", y=-0.12), hoverlabel=dict(font_size=11))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=AXIS, linecolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=AXIS, linecolor=AXIS)


def _win(a: np.ndarray, lo: float = 0.5, hi: float = 99.5):
    """Zoom window (lo, hi quantiles, padded 6%) and how many points fall outside it. Nothing is removed from the figure."""
    if a.size == 0:
        return (0.0, 1.0), 0
    q0, q1 = np.percentile(a, [lo, hi])
    pad = (q1 - q0) * 0.06 or max(abs(q0), 1.0) * 0.05
    r = (float(q0 - pad), float(q1 + pad))
    return r, int(((a < r[0]) | (a > r[1])).sum())


def _subsample(x: np.ndarray, y: np.ndarray, rngx, rngy, max_points: int, seed: int = 0) -> np.ndarray:
    """Row indices to draw: every point outside the zoom window (the tails always stay) plus a seeded uniform sample of the rest, up to max_points in all."""
    out = (x < rngx[0]) | (x > rngx[1]) | (y < rngy[0]) | (y > rngy[1])
    tail = np.flatnonzero(out)
    inner = np.flatnonzero(~out)
    room = max(max_points - tail.size, 0)
    if inner.size > room:
        inner = np.sort(np.random.default_rng(seed).choice(inner, room, replace=False))
    return np.concatenate([tail, inner])


def _fmt(v, d: int = 3) -> str:
    if v is None or not np.isfinite(v):
        return "n/a"
    a = abs(v)
    return f"{v:.{d}g}" if (a >= 1e-3 and a < 1e5) or a == 0 else f"{v:.2e}"


def _ax(prefix: str, n: int) -> str:
    """Plotly's name for the n-th (1-based) subplot axis: x, x2, x3, ..."""
    return prefix if n == 1 else f"{prefix}{n}"


def _box(fig, text: str, x=0.01, y=0.99):
    fig.add_annotation(text=text, xref="paper", yref="paper", x=x, y=y, xanchor="left", yanchor="top", showarrow=False, align="left",
                       bgcolor="rgba(20,22,28,0.82)", bordercolor=AXIS, borderwidth=1, font=dict(size=11, color=TXT))


def _density(fig, x, y, rx, ry, row, col, bins: int = 60):
    """A log-count 2-D histogram of the whole cloud inside the window, as the layer under the raw points."""
    m = (x >= rx[0]) & (x <= rx[1]) & (y >= ry[0]) & (y <= ry[1])
    if m.sum() < 2:
        return
    h, xe, ye = np.histogram2d(x[m], y[m], bins=bins, range=[rx, ry])
    fig.add_trace(go.Heatmap(x=(xe[:-1] + xe[1:]) / 2, y=(ye[:-1] + ye[1:]) / 2, z=np.log10(np.where(h.T > 0, h.T, np.nan)), colorscale="Viridis", showscale=False,
                             hovertemplate="count %{customdata}<extra></extra>", customdata=h.T.astype(int), opacity=0.85, name="density (log10 count)"), row=row, col=col)


def _facets(tbl: Table, spec: str | None):
    """-> list of (label, row mask). None -> one facet with everything."""
    n = len(tbl)
    if not spec:
        return [("all", np.ones(n, bool))]
    if spec == "phase":
        return [(p, tbl.phase == p) for p in ("pre", "rth", "post") if (tbl.phase == p).any()]
    if spec == "event":
        return [(tbl.event_names[i], tbl.event == i) for i in np.unique(tbl.event)]
    kind, _, e = spec.partition(":")
    k = {"terc": 3, "quart": 4}.get(kind)
    if k is None:
        raise ValueError("facet must be 'phase', 'event', 'terc:<expr>' or 'quart:<expr>'")
    v = _col(tbl, e)
    idx, edges = F.quantile_bins(v, k)
    return [(f"{_label(tbl, e)} {['low', 'mid', 'high'][i] if k == 3 else 'Q' + str(i + 1)} [{_fmt(edges[i])}, {_fmt(edges[i + 1])}]", idx == i) for i in range(len(edges) - 1)]


def _group(tbl: Table):
    return tbl.event if tbl.n_events() > 1 else None


def _stat_lines(x, y, group, method: str, boot: bool, seed: int) -> dict:
    f = F.fit(method, x, y)
    s = {"fit": f.summary(), "pearson": F.pearson(x, y), "spearman": F.spearman(x, y), "kendall": F.kendall(x, y, seed=seed)}
    if boot and x.size >= 50:
        s["bootstrap"] = F.bootstrap_slope(x, y, group, "ols" if method == "ols" else method, seed=seed)
    return s


def _text_stats(s: dict, nlabel: str = "n") -> str:
    f = s["fit"]
    ci = f["slope_ci"]
    t = [f"{nlabel} = {f['n']:,}" + (f" &nbsp; n_eff = {f['n_eff']:,.0f}" if f.get("n_eff") else ""),
         f"{f['method']}: slope = {_fmt(f['slope'])} [{_fmt(ci[0])}, {_fmt(ci[1])}]", f"R² = {_fmt(f['r2'])} &nbsp; Spearman ρ = {_fmt(s['spearman'])}"]
    b = s.get("bootstrap")
    if b and np.isfinite(b["lo"]):
        t.append(f"bootstrap ({b['scheme']}): [{_fmt(b['lo'])}, {_fmt(b['hi'])}]")
    return "<br>".join(t)


# ---------------------------------------------------------------------------------------------------------- the regression plot
@view("regplot", "How does y move with x, and how tight is the relationship?",
      "A shapeless cloud: the fitted line is flat inside its band, R² near 0 and the density is round; or the points fan out so the line misses where most of them are.",
      dict(x=None, y=None, color=None, facet=None, fits=("ols",), ci=True, fan=False, boot=True, marginals=True, bins=60, logx=False, logy=False, max_points=15000, seed=0),
      keys=("x", "y", "color", "facet"))
def regplot(tbl: Table, **o) -> Result:
    """Scatter of y against x with a density underlay, raw points (tails always kept), one or more fitted lines with a HAC confidence band, optional conditional-quantile fan,
    marginal histograms, and the statistics in the corner. color: 'time' | 'event' | 'phase' | any expression; facet: 'phase' | 'event' | 'terc:<expr>' | 'quart:<expr>'."""
    xe, ye = o["x"], o["y"]
    X_, Y_ = _col(tbl, xe), _col(tbl, ye)
    facets = _facets(tbl, o["facet"])
    nf = len(facets)
    cols = min(nf, 3)
    rows = int(math.ceil(nf / cols))
    marg = o["marginals"] and nf == 1
    if marg:
        fig = make_subplots(rows=2, cols=2, column_widths=[0.82, 0.18], row_heights=[0.18, 0.82], shared_xaxes=True, shared_yaxes=True, horizontal_spacing=0.01,
                            vertical_spacing=0.01)
        pos = [(2, 1)]
    else:
        fig = make_subplots(rows=rows, cols=cols, subplot_titles=[f[0] for f in facets], horizontal_spacing=0.06, vertical_spacing=0.12)
        pos = [(i // cols + 1, i % cols + 1) for i in range(nf)]
    rx, nx = _win(X_)
    ry, ny = _win(Y_)
    allstats, out_of_view = [], 0
    cvals = None
    if o["color"] == "time":
        cvals = tbl.t_ms / 3.6e6 + 4.0
    elif o["color"] == "event":
        cvals = tbl.event.astype(float)
    elif o["color"] == "phase":
        cvals = np.array([{"pre": 0.0, "rth": 1.0, "post": 2.0}[p] for p in tbl.phase])
    elif o["color"]:
        cvals = _col(tbl, o["color"])
    for fi, ((flab, m), (r, c)) in enumerate(zip(facets, pos)):
        x, y = X_[m], Y_[m]
        if x.size < 3:
            continue
        fx, fy = (_win(x)[0], _win(y)[0]) if nf > 1 else (rx, ry)
        _density(fig, x, y, fx, fy, r, c, o["bins"])
        idx = _subsample(x, y, fx, fy, o["max_points"], o["seed"])
        mk = dict(size=3.5, opacity=0.35 if cvals is None else 0.6)
        if cvals is not None:
            mk.update(color=cvals[m][idx], colorscale="Plasma" if o["color"] in ("time", "event", "phase") else "Cividis", showscale=(fi == 0),
                      colorbar=dict(title=dict(text=o["color"] if o["color"] in SPECIAL_COLOR else _label(tbl, o["color"])), len=0.5))
        else:
            mk.update(color="#e8eaee")
        fig.add_trace(go.Scattergl(x=x[idx], y=y[idx], mode="markers", marker=mk, name="points", showlegend=(fi == 0), hoverinfo="x+y"), row=r, col=c)
        xs = np.linspace(x.min(), x.max(), 200)
        st = []
        for k, meth in enumerate(o["fits"]):
            f = F.fit(meth, x, y)
            lc = OKABE[(k + 1) % 8]
            fig.add_trace(go.Scatter(x=xs, y=f.predict(xs), mode="lines", line=dict(color=lc, width=2.4), name=f"{meth} fit", showlegend=(fi == 0)), row=r, col=c)
            if o["ci"] and k == 0 and f.band(xs) is not None:
                lo, hi = f.band(xs)
                fig.add_trace(go.Scatter(x=np.concatenate([xs, xs[::-1]]), y=np.concatenate([hi, lo[::-1]]), fill="toself", fillcolor="rgba(230,159,0,0.22)",
                                         line=dict(width=0), hoverinfo="skip", name="95% band (HAC)", showlegend=(fi == 0)), row=r, col=c)
        if o["fan"]:
            for q, dash in ((10, "dot"), (50, "dash"), (90, "dot")):
                fq = F.quantile_fit(x, y, q / 100)
                fig.add_trace(go.Scatter(x=xs, y=fq.predict(xs), mode="lines", line=dict(color="#56B4E9", width=1.6, dash=dash), name=f"quantile {q}%", showlegend=(fi == 0)),
                              row=r, col=c)
        s = _stat_lines(x, y, _group(tbl.mask(m)) if nf == 1 else (tbl.event[m] if tbl.n_events() > 1 else None), o["fits"][0], o["boot"], o["seed"])
        s["facet"] = flab
        allstats.append(s)
        if nf == 1:
            _box(fig, _text_stats(s), y=0.80)
        else:
            fig.add_annotation(text=_text_stats(s), xref=f"{_ax('x', fi + 1)} domain", yref=f"{_ax('y', fi + 1)} domain", x=0.01, y=0.99, xanchor="left",
                               yanchor="top", showarrow=False, align="left", bgcolor="rgba(20,22,28,0.82)", bordercolor=AXIS, borderwidth=1, font=dict(size=10, color=TXT))
        fig.update_xaxes(range=list(fx), title_text=_label(tbl, xe) if r == pos[-1][0] or marg else None, row=r, col=c)
        fig.update_yaxes(range=list(fy), title_text=_label(tbl, ye) if c == 1 else None, row=r, col=c)
        out_of_view += int(((x < fx[0]) | (x > fx[1]) | (y < fy[0]) | (y > fy[1])).sum())
    if marg:
        fig.add_trace(go.Histogram(x=X_, xbins=dict(size=(rx[1] - rx[0]) / 70, start=rx[0], end=rx[1]), marker_color="#8896ab", showlegend=False, hovertemplate="n=%{y}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Histogram(y=Y_, ybins=dict(size=(ry[1] - ry[0]) / 70, start=ry[0], end=ry[1]), marker_color="#8896ab", showlegend=False, hovertemplate="n=%{x}<extra></extra>"),
                      row=2, col=2)
        fig.update_xaxes(showticklabels=False, row=1, col=1)
        fig.update_yaxes(showticklabels=False, row=2, col=2)
    if o["logx"]:
        fig.update_xaxes(type="log")
    if o["logy"]:
        fig.update_yaxes(type="log")
    _layout(fig, f"{_label(tbl, ye)}  vs  {_label(tbl, xe)}", height=720 if marg else 420 * rows + 80)
    notes = [f"{out_of_view:,} of {len(tbl):,} points lie outside the zoom window (0.5-99.5% of each axis); every tail point is still in the figure, double-click autoranges to all of them."]
    return Result(fig, {"facets": allstats, "out_of_view": out_of_view}, len(tbl), notes, f"x = {_label(tbl, xe)}, y = {_label(tbl, ye)}; density underlay + points; "
                  f"{', '.join(o['fits'])} fit" + (" with HAC 95% band" if o["ci"] else ""), f"n and n_eff in the stats box{' of each facet' if nf > 1 else ''}")


# ---------------------------------------------------------------------------------------------------------- the binned distributions
@view("binned", "What does the distribution of y look like in each slice of x?",
      "The violins sit on top of each other across the bins: medians do not move with x and the spread is the same.",
      dict(x=None, y=None, bins=10, line=True, points=True, max_points=4000, seed=0), keys=("x", "y"))
def binned(tbl: Table, **o) -> Result:
    """x cut into equal-count bins; the whole distribution of y in each bin as a violin with box and a strip of raw points; n per bin printed above; the OLS line evaluated at each
    bin's median x is drawn through the bins (a stated model, not a smoother)."""
    x, y = _col(tbl, o["x"]), _col(tbl, o["y"])
    idx, edges = F.quantile_bins(x, int(o["bins"]))
    nb = edges.size - 1
    fig = go.Figure()
    ry, _ = _win(y)
    rng = np.random.default_rng(o["seed"])
    meds, ns, xm = [], [], []
    for b in range(nb):
        m = idx == b
        yb = y[m]
        lab = f"{_fmt(edges[b])}…{_fmt(edges[b + 1])}"
        ns.append(int(m.sum()))
        xm.append(float(np.median(x[m])) if m.any() else np.nan)
        meds.append(float(np.median(yb)) if yb.size else np.nan)
        fig.add_trace(go.Violin(y=yb, x=[b] * yb.size, name=lab, line_color=OKABE[b % 8], fillcolor="rgba(0,114,178,0.18)", box_visible=True, meanline_visible=False, points=False,
                                width=0.85, showlegend=False, scalemode="width", spanmode="soft", hoverinfo="y"))
        if o["points"] and yb.size:
            k = min(yb.size, int(o["max_points"]) // nb)
            tail = np.flatnonzero((yb < ry[0]) | (yb > ry[1]))
            pick = np.unique(np.concatenate([tail, rng.choice(yb.size, k, replace=False)]))
            fig.add_trace(go.Scattergl(x=b + rng.uniform(-0.3, 0.3, pick.size), y=yb[pick], mode="markers", marker=dict(size=2.6, color="#e8eaee", opacity=0.3), showlegend=False, hoverinfo="y"))
        fig.add_annotation(x=b, y=1.0, yref="paper", text=f"n={ns[-1]:,}", showarrow=False, yanchor="bottom", font=dict(size=10, color=TXT))
    f = F.ols(x, y)
    if o["line"] and nb >= 2:
        fig.add_trace(go.Scatter(x=list(range(nb)), y=f.predict(np.array(xm)), mode="lines+markers", line=dict(color="#E69F00", width=2.4), marker=dict(size=7),
                                 name="OLS at each bin's median x"))
        fig.add_trace(go.Scatter(x=list(range(nb)), y=meds, mode="markers", marker=dict(size=9, color="#D55E00", symbol="diamond"), name="bin median of y"))
    s = _stat_lines(x, y, _group(tbl), "ols", True, o["seed"])
    s["bin_n"], s["bin_median_y"], s["edges"] = ns, meds, [float(e) for e in edges]
    _box(fig, _text_stats(s), x=0.01, y=0.93)
    fig.update_xaxes(tickmode="array", tickvals=list(range(nb)), ticktext=[f"{_fmt(edges[b])}…{_fmt(edges[b + 1])}" for b in range(nb)], title_text=f"{_label(tbl, o['x'])}  (equal-count bins)",
                     tickangle=-30)
    fig.update_yaxes(range=list(ry), title_text=_label(tbl, o["y"]))
    _layout(fig, f"{_label(tbl, o['y'])} by {_label(tbl, o['x'])}", height=640)
    out = int(((y < ry[0]) | (y > ry[1])).sum())
    return Result(fig, s, len(tbl), [f"{out:,} of {len(tbl):,} y values lie outside the zoom window; they are in the figure."], "x = equal-count bin of the first expression, y = second; violin + box + points per bin",
                  "n per bin above each violin")


# ---------------------------------------------------------------------------------------------------------- residual diagnostics
def _resid(tbl: Table, o):
    x, y = _col(tbl, o["x"]), _col(tbl, o["y"])
    f = F.fit(o["fit"], x, y)
    fitted = f.predict(x)
    return x, y, fitted, y - fitted, f


@view("resid", "Is a straight line the right shape, and is the scatter the same everywhere along it?",
      "Residuals bend (a smile or frown) or fan out with the fitted value: the line is the wrong shape or the variance is not constant.",
      dict(x=None, y=None, fit="ols", bins=60, max_points=15000, seed=0), keys=("x", "y"))
def resid(tbl: Table, **o) -> Result:
    """Residual against fitted value, density under raw points, the zero line, and the median residual in ten equal-count slices of the fitted value (so a bend shows)."""
    x, y, fit, r, f = _resid(tbl, o)
    rx, _ = _win(fit)
    ry, _ = _win(r)
    fig = make_subplots(rows=1, cols=1)
    _density(fig, fit, r, rx, ry, 1, 1, o["bins"])
    idx = _subsample(fit, r, rx, ry, o["max_points"], o["seed"])
    fig.add_trace(go.Scattergl(x=fit[idx], y=r[idx], mode="markers", marker=dict(size=3.5, color="#e8eaee", opacity=0.3), name="residuals"))
    fig.add_hline(y=0, line_color="#E69F00", line_width=1.6)
    bi, ed = F.quantile_bins(fit, 10)
    mx = [float(np.median(fit[bi == b])) for b in range(ed.size - 1)]
    mr = [float(np.median(r[bi == b])) for b in range(ed.size - 1)]
    fig.add_trace(go.Scatter(x=mx, y=mr, mode="markers+lines", line=dict(color="#D55E00", width=1.6), marker=dict(size=8, symbol="diamond"), name="median residual per fitted-value slice"))
    s = {"fit": f.summary(), "resid_std": float(r.std()), "resid_acf1": float(F.acf(r, 1)[1]), "slice_median": mr}
    _box(fig, f"n = {r.size:,} &nbsp; n_eff = {f.n_eff:,.0f}<br>residual sd = {_fmt(r.std())}<br>lag-1 autocorrelation = {_fmt(s['resid_acf1'])}")
    fig.update_xaxes(range=list(rx), title_text=f"fitted {_label(tbl, o['y'])}")
    fig.update_yaxes(range=list(ry), title_text="residual")
    _layout(fig, f"Residuals of {_label(tbl, o['y'])} on {_label(tbl, o['x'])} ({o['fit']})", height=600)
    return Result(fig, s, r.size, [], "x = fitted value, y = residual; density + points + slice medians", "n and n_eff in the box")


@view("qq", "Are the residuals roughly normal, or are the tails heavier?",
      "Points leave the reference line at both ends: tails heavier than normal (the usual case here, so the iid standard errors cannot be trusted).",
      dict(x=None, y=None, fit="ols", max_points=6000, seed=0), keys=("x", "y"))
def qq(tbl: Table, **o) -> Result:
    """Normal Q-Q plot of the standardised residuals of the fit; every point beyond the 1st / 99th percentile is drawn."""
    _, _, _, r, f = _resid(tbl, o)
    z = (r - r.mean()) / (r.std() or 1.0)
    z = np.sort(z)
    from statistics import NormalDist
    nd = NormalDist()
    q = np.array([nd.inv_cdf((i + 0.5) / z.size) for i in range(z.size)])
    keep = np.unique(np.concatenate([np.linspace(0, z.size - 1, min(z.size, int(o["max_points"]))).astype(int), np.arange(min(200, z.size)), np.arange(max(0, z.size - 200), z.size)]))
    fig = go.Figure(go.Scattergl(x=q[keep], y=z[keep], mode="markers", marker=dict(size=4, color="#e8eaee", opacity=0.6), name="standardised residuals"))
    lim = [float(min(q.min(), z.min())), float(max(q.max(), z.max()))]
    fig.add_trace(go.Scatter(x=lim, y=lim, mode="lines", line=dict(color="#E69F00", width=2), name="normal reference"))
    kurt = float(np.mean(z ** 4) - 3.0)
    s = {"n": int(z.size), "excess_kurtosis": kurt, "p01": float(np.quantile(z, 0.01)), "p99": float(np.quantile(z, 0.99))}
    _box(fig, f"n = {z.size:,}<br>excess kurtosis = {_fmt(kurt)}<br>1st / 99th percentile (sd units): {_fmt(s['p01'])} / {_fmt(s['p99'])}")
    fig.update_xaxes(title_text="normal quantile")
    fig.update_yaxes(title_text="residual quantile (sd units)")
    _layout(fig, f"Normal Q-Q of residuals: {_label(tbl, o['y'])} on {_label(tbl, o['x'])}", height=600)
    return Result(fig, s, int(z.size), ["Heavy tails show as the curve leaving the line at both ends."], "x = normal quantile, y = standardised residual quantile", "n in the box")


@view("acf", "How strongly are the residuals correlated in time, and so how much smaller is the effective n?",
      "Bars inside the iid band at every lag: the points are close to independent, and n_eff is close to n.",
      dict(x=None, y=None, fit="ols", max_lag=60, seed=0), keys=("x", "y"))
def acf_view(tbl: Table, **o) -> Result:
    """Residual autocorrelation by lag (in grid steps, labelled in seconds) with the iid band (±1.96/√n) and the n_eff band (±1.96/√n_eff); rows from different events are
    not mixed (the ACF is computed per event and averaged by n)."""
    x, y, _, r, f = _resid(tbl, o)
    L = int(o["max_lag"])
    num = np.zeros(L + 1)
    den = 0
    for e in np.unique(tbl.event):
        re = r[tbl.event == e]
        if re.size > L + 5:
            a = F.acf(re, L)
            num += a * re.size
            den += re.size
    a = num / den if den else np.full(L + 1, np.nan)
    lags = np.arange(L + 1) * tbl.step_s
    n = r.size
    fig = go.Figure(go.Bar(x=lags[1:], y=a[1:], marker_color="#0072B2", name="residual autocorrelation"))
    for nm, nn, col in (("iid band ±1.96/√n", n, "#999999"), ("n_eff band ±1.96/√n_eff", f.n_eff, "#D55E00")):
        w = 1.96 / math.sqrt(max(nn, 2))
        fig.add_hline(y=w, line_dash="dot", line_color=col, annotation_text=nm, annotation_position="top right")
        fig.add_hline(y=-w, line_dash="dot", line_color=col)
    s = {"n": int(n), "n_eff": float(f.n_eff), "acf": [float(v) for v in a[1:]]}
    _box(fig, f"n = {n:,} &nbsp; n_eff = {f.n_eff:,.0f}<br>lag-1 = {_fmt(a[1])}")
    fig.update_xaxes(title_text="lag (seconds)")
    fig.update_yaxes(title_text="autocorrelation of residuals")
    _layout(fig, f"Residual autocorrelation: {_label(tbl, o['y'])} on {_label(tbl, o['x'])}", height=520)
    return Result(fig, s, int(n), [], "x = lag in seconds, y = autocorrelation; bands for iid and for n_eff", "n and n_eff in the box")


# ---------------------------------------------------------------------------------------------------------- lead / lag
@view("leadlag", "Does x move before y, or after it, and by how long?",
      "A single bump at lag 0 and nothing either side (a contemporaneous link), or a flat line inside the band (no link at any lag).",
      dict(x=None, y=None, max_lag_s=300, method="spearman", seed=0), keys=("x", "y"), grid=True)
def leadlag(tbl: Table, **o) -> Result:
    """Correlation of x(t) with y(t + lag) for lags from -max to +max seconds on the regular grid, never pairing across sessions. Positive lag: x comes FIRST. Band: ±1.96/√n_eff
    of x at that lag (serial dependence respected). n per lag in the hover and the corner."""
    x, y = _col(tbl, o["x"]), _col(tbl, o["y"])
    K = int(round(o["max_lag_s"] / tbl.step_s))
    lags, cor, ns = F.lagged_corr(x, y, tbl.t_ms, tbl.step_s * 1000.0, K, session=tbl.event, method=o["method"])
    ne = F.n_eff(x[np.isfinite(x)])
    ok = ns >= 10
    nm = np.where(ok, ns, 0)
    band = 1.96 / np.sqrt(np.maximum(nm * (ne / max(len(x), 1)), 2))
    sec = lags * tbl.step_s
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=np.concatenate([sec, sec[::-1]]), y=np.concatenate([band, -band[::-1]]), fill="toself", fillcolor="rgba(213,94,0,0.16)", line=dict(width=0),
                             hoverinfo="skip", name="±1.96/√n_eff"))
    fig.add_trace(go.Scatter(x=sec, y=cor, mode="lines+markers", line=dict(color="#0072B2", width=2), marker=dict(size=5), customdata=ns, name=f"{o['method']} correlation",
                             hovertemplate="lag %{x:.0f}s  ρ=%{y:.3f}  n=%{customdata:,}<extra></extra>"))
    fig.add_vline(x=0, line_color=AXIS)
    k = int(np.nanargmax(np.abs(cor))) if np.isfinite(cor).any() else 0
    s = {"peak_lag_s": float(sec[k]), "peak_corr": float(cor[k]), "n_at_peak": int(ns[k]), "n_min": int(ns[ok].min()) if ok.any() else 0, "n_max": int(ns.max()), "n_eff_x": ne}
    _box(fig, f"peak ρ = {_fmt(cor[k])} at lag {sec[k]:+.0f} s<br>n per lag: {s['n_min']:,} to {s['n_max']:,} &nbsp; n_eff(x) = {ne:,.0f}<br>positive lag: {_label(tbl, o['x'])} comes first")
    fig.update_xaxes(title_text=f"lag (seconds):  y(t + lag) against x(t)")
    fig.update_yaxes(title_text=f"{o['method']} correlation")
    _layout(fig, f"Lead / lag: {_label(tbl, o['x'])} → {_label(tbl, o['y'])}", height=540)
    return Result(fig, s, int(ns[K]), ["n is the number of complete pairs at lag 0; the grid keeps its gaps, so other lags use slightly different pairs (range in the corner)."],
                  "x = lag (s), y = correlation at that lag; band for serial dependence", "n per lag in hover; range in the corner")


# ---------------------------------------------------------------------------------------------------------- scatter matrix
@view("matrix", "Which of these move together, in what shape, and how many points back each pair?",
      "Round clouds off the diagonal and ρ near zero in every cell: the series are unrelated at this resolution.",
      dict(vars=None, max_points=2500, seed=0, color=None), keys=("vars",))
def matrix(tbl: Table, **o) -> Result:
    """Lower triangle: scatter with an OLS line (density behind when dense). Upper triangle: Spearman ρ and n for the pair, shaded by sign and size. Diagonal: histogram of each
    series. At most 8 series."""
    vs = [X.canonical(X.parse(v)) for v in o["vars"]][:8]
    k = len(vs)
    fig = make_subplots(rows=k, cols=k, horizontal_spacing=0.012, vertical_spacing=0.012, shared_xaxes=False)
    rng = np.random.default_rng(o["seed"])
    stats = {}
    for i, a in enumerate(vs):
        for j, b in enumerate(vs):
            xa, ya = tbl.cols[b], tbl.cols[a]
            if i == j:
                fig.add_trace(go.Histogram(x=xa, marker_color="#8896ab", showlegend=False, nbinsx=50, hovertemplate="n=%{y}<extra></extra>"), row=i + 1, col=j + 1)
            elif i > j:
                rx, ry = _win(xa)[0], _win(ya)[0]
                idx = _subsample(xa, ya, rx, ry, int(o["max_points"]), o["seed"])
                fig.add_trace(go.Scattergl(x=xa[idx], y=ya[idx], mode="markers", marker=dict(size=2.6, color="#e8eaee", opacity=0.3), showlegend=False, hoverinfo="skip"), row=i + 1, col=j + 1)
                f = F.ols(xa, ya, hac=False)
                xs = np.array([xa.min(), xa.max()])
                fig.add_trace(go.Scatter(x=xs, y=f.predict(xs), mode="lines", line=dict(color="#E69F00", width=2), showlegend=False), row=i + 1, col=j + 1)
                fig.update_xaxes(range=list(rx), row=i + 1, col=j + 1)
                fig.update_yaxes(range=list(ry), row=i + 1, col=j + 1)
            else:
                rho = F.spearman(xa, ya)
                stats[f"{a} | {b}"] = {"spearman": rho, "n": int(xa.size)}
                col = f"rgba({'0,114,178' if rho > 0 else '213,94,0'},{min(abs(rho), 1.0) * 0.85:.2f})"
                fig.add_trace(go.Scatter(x=[0.5], y=[0.5], mode="markers", marker=dict(size=120, color=col, symbol="square"), showlegend=False, hoverinfo="skip"), row=i + 1, col=j + 1)
                fig.add_annotation(text=f"ρ = {_fmt(rho, 2)}<br>n = {xa.size:,}", x=0.5, y=0.5, xref=f"{_ax('x', i * k + j + 1)} domain", yref=f"{_ax('y', i * k + j + 1)} domain",
                                   showarrow=False, font=dict(size=12, color="#fff"))
                fig.update_xaxes(visible=False, range=[0, 1], row=i + 1, col=j + 1)
                fig.update_yaxes(visible=False, range=[0, 1], row=i + 1, col=j + 1)
            if i == k - 1:
                fig.update_xaxes(title_text=_label(tbl, b), row=i + 1, col=j + 1)
            if j == 0 and i != j:
                fig.update_yaxes(title_text=_label(tbl, a), row=i + 1, col=j + 1)
    _layout(fig, "Pairwise relationships", height=max(560, 190 * k))
    fig.update_layout(showlegend=False)
    return Result(fig, stats, len(tbl), [f"Scatter panels draw at most {int(o['max_points']):,} points each (all tail points kept)."], "lower: scatter + OLS; upper: Spearman ρ and n; diagonal: histogram",
                  "n in every upper cell")


# ---------------------------------------------------------------------------------------------------------- rolling relationship
@view("rolling", "Is the relationship stable through the day, or does it come and go?",
      "The slope and ρ wander across zero with bands that always include zero: there is no stable relationship, only windows that happened to line up.",
      dict(x=None, y=None, window_s=1800, step_s=300, min_n=60, seed=0), keys=("x", "y"))
def rolling(tbl: Table, **o) -> Result:
    """The OLS slope (with HAC 95% band), the Spearman ρ, and n, each over a trailing window moving along the day: three panels sharing the time axis (never two scales on one axis).
    Windows are inside one event; with several events each is a line."""
    x, y = _col(tbl, o["x"]), _col(tbl, o["y"])
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.4, 0.35, 0.25], vertical_spacing=0.04)
    W, st = o["window_s"] * 1000.0, o["step_s"] * 1000.0
    rows_out = []
    for e in np.unique(tbl.event):
        m = tbl.event == e
        t, xe, ye = tbl.t_ms[m], x[m], y[m]
        ends = np.arange(t.min() + W, t.max() + 1, st)
        sl, lo, hi, rho, nn, tc = [], [], [], [], [], []
        for te in ends:
            w = (t > te - W) & (t <= te)
            n = int(w.sum())
            if n < o["min_n"] or xe[w].std() == 0:
                continue
            f = F.ols(xe[w], ye[w])
            sl.append(f.slope)
            lo.append(f.slope_ci[0])
            hi.append(f.slope_ci[1])
            rho.append(F.spearman(xe[w], ye[w]))
            nn.append(n)
            tc.append(te / 3.6e6 + 4.0)
        if not tc:
            continue
        c = OKABE[int(e) % 8]
        nm = tbl.event_names[int(e)]
        fig.add_trace(go.Scatter(x=np.concatenate([tc, tc[::-1]]), y=np.concatenate([hi, lo[::-1]]), fill="toself", fillcolor="rgba(150,150,150,0.18)", line=dict(width=0), hoverinfo="skip",
                                 showlegend=False), row=1, col=1)
        fig.add_trace(go.Scatter(x=tc, y=sl, mode="lines+markers", line=dict(color=c, width=2), marker=dict(size=4), name=nm, customdata=nn, hovertemplate="%{x:.2f} h  slope %{y:.3g}  n=%{customdata}<extra></extra>"),
                      row=1, col=1)
        fig.add_trace(go.Scatter(x=tc, y=rho, mode="lines+markers", line=dict(color=c, width=2), marker=dict(size=4), showlegend=False, customdata=nn, hovertemplate="%{x:.2f} h  ρ %{y:.3f}  n=%{customdata}<extra></extra>"),
                      row=2, col=1)
        fig.add_trace(go.Bar(x=tc, y=nn, width=o["step_s"] / 3600.0 * 0.8, marker_color=c, opacity=0.55, showlegend=False, hovertemplate="n=%{y}<extra></extra>"), row=3, col=1)
        rows_out.append({"event": nm, "windows": len(tc), "slope": sl, "rho": rho, "n": nn})
    fig.add_hline(y=0, line_color=AXIS, row=1, col=1)
    fig.add_hline(y=0, line_color=AXIS, row=2, col=1)
    fig.update_yaxes(title_text="OLS slope (95% HAC band)", row=1, col=1)
    fig.update_yaxes(title_text="Spearman ρ", row=2, col=1)
    fig.update_yaxes(title_text="n in window", row=3, col=1)
    fig.update_xaxes(title_text="time of day (hours since midnight ET; 04:00 = session start)", row=3, col=1)
    _layout(fig, f"Rolling relationship: {_label(tbl, o['y'])} on {_label(tbl, o['x'])}  ({o['window_s']:g} s window, step {o['step_s']:g} s)", height=760)
    return Result(fig, {"events": rows_out}, len(tbl), ["Overlapping windows are not independent; the band is per window."], "x = time of day; stacked: slope, ρ, n per window", "bottom panel: n per window")


# ---------------------------------------------------------------------------------------------------------- forest of slopes
@view("forest", "Of many candidate series, which relate to the target and how precisely is each measured?",
      "Every interval spans zero: none of them separates from no relationship.",
      dict(x=None, y=None, xs=None, ys=None, standardise=True, boot=True, seed=0), keys=("x", "y", "xs", "ys"))
def forest(tbl: Table, **o) -> Result:
    """One row per candidate: the OLS slope (standardised: both sides in sd units, so rows are comparable) with its HAC 95% interval, and the bootstrap interval beside it; n per row.
    Give `x` and a list `ys` (one cause, many outcomes) or `y` and a list `xs` (many candidates, one outcome)."""
    one_x = o.get("x") is not None and o.get("ys")
    cands = list(o["ys"] if one_x else o["xs"])
    base = _col(tbl, o["x"] if one_x else o["y"])
    rows = []
    for c in cands:
        v = _col(tbl, c)
        xx, yy = (base, v) if one_x else (v, base)
        if o["standardise"]:
            xx, yy = (xx - xx.mean()) / (xx.std() or 1), (yy - yy.mean()) / (yy.std() or 1)
        f = F.ols(xx, yy)
        b = F.bootstrap_slope(xx, yy, _group(tbl), seed=o["seed"]) if o["boot"] else None
        rows.append((_label(tbl, c), f, b, xx.size))
    rows.sort(key=lambda r: r[1].slope)
    fig = go.Figure()
    ys_ = list(range(len(rows)))
    fig.add_trace(go.Scatter(x=[r[1].slope for r in rows], y=[r[0] for r in rows], mode="markers", marker=dict(size=10, color="#0072B2"), name="OLS slope",
                             error_x=dict(type="data", symmetric=False, array=[r[1].slope_ci[1] - r[1].slope for r in rows], arrayminus=[r[1].slope - r[1].slope_ci[0] for r in rows], color="#0072B2"),
                             customdata=[r[3] for r in rows], hovertemplate="%{y}<br>slope %{x:.3g}  n=%{customdata:,}<extra></extra>"))
    if o["boot"]:
        fig.add_trace(go.Scatter(x=[(r[2]["lo"] + r[2]["hi"]) / 2 for r in rows], y=[r[0] for r in rows], mode="markers", marker=dict(size=6, color="#E69F00", symbol="diamond"), name="bootstrap 95%",
                                 error_x=dict(type="data", symmetric=False, array=[(r[2]["hi"] - r[2]["lo"]) / 2 for r in rows], arrayminus=[(r[2]["hi"] - r[2]["lo"]) / 2 for r in rows], color="#E69F00",
                                              thickness=1.2), hoverinfo="skip"))
    fig.add_vline(x=0, line_color=AXIS)
    for i, r in enumerate(rows):
        fig.add_annotation(x=1.0, xref="paper", y=r[0], text=f"n={r[3]:,}", showarrow=False, xanchor="left", font=dict(size=10, color=TXT))
    fig.update_xaxes(title_text="slope" + (" (standardised: sd of outcome per sd of cause)" if o["standardise"] else ""))
    _layout(fig, f"Slopes against {_label(tbl, o['x'] if one_x else o['y'])}", height=max(380, 60 * len(rows) + 160))
    fig.update_layout(margin=dict(r=80))
    return Result(fig, {"rows": [{"name": r[0], "slope": r[1].slope, "ci": list(r[1].slope_ci), "n": r[3], "boot": r[2]} for r in rows]}, len(tbl), [], "x = slope with interval, one row per series", "n at the right of each row")


# ---------------------------------------------------------------------------------------------------------- distribution
@view("dist", "What does this series look like, and does it differ between sessions?",
      "The three phases lie on top of each other and the distribution is a single narrow bump: nothing to condition on.",
      dict(x=None, bins=80, logx=False), keys=("x",))
def dist(tbl: Table, **o) -> Result:
    """Two panels sharing the x axis (value): histogram by session phase (pre / regular / post) over the whole sample, and the ECDF of each, with n per phase in the legend."""
    v = _col(tbl, o["x"])
    r, nout = _win(v)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.55, 0.45], vertical_spacing=0.05)
    s = {}
    names = {"pre": "pre-market", "rth": "regular", "post": "after-hours"}
    for k, ph in enumerate(("pre", "rth", "post")):
        m = tbl.phase == ph
        if not m.any():
            continue
        a = np.sort(v[m])
        s[ph] = {"n": int(a.size), "q": [float(q) for q in np.quantile(a, [0.05, 0.25, 0.5, 0.75, 0.95])]}
        fig.add_trace(go.Histogram(x=a, xbins=dict(start=r[0], end=r[1], size=(r[1] - r[0]) / o["bins"]), opacity=0.55, marker_color=OKABE[k], name=f"{names[ph]} (n={a.size:,})",
                                   histnorm="probability"), row=1, col=1)
        pick = np.unique(np.concatenate([np.linspace(0, a.size - 1, min(a.size, 3000)).astype(int), [0, a.size - 1]]))
        fig.add_trace(go.Scatter(x=a[pick], y=(pick + 1) / a.size, mode="lines", line=dict(color=OKABE[k], width=2, shape="hv"), name=f"{names[ph]} ECDF", showlegend=False), row=2, col=1)
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(range=list(r), title_text=_label(tbl, o["x"]), type="log" if o["logx"] else "linear", row=2, col=1)
    fig.update_yaxes(title_text="share of rows (per bin)", row=1, col=1)
    fig.update_yaxes(title_text="cumulative share", row=2, col=1)
    _layout(fig, f"Distribution of {_label(tbl, o['x'])}", height=680)
    return Result(fig, s, len(tbl), [f"{nout:,} values lie outside the zoom window; they are in the ECDF."], "top: histogram by phase; bottom: ECDF by phase (shared x)", "n per phase in the legend")
