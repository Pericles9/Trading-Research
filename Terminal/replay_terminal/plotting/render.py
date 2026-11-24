"""plot() and plot_many(): from a request to standalone chart files.

    from Terminal.replay_terminal.plotting import plot
    plot("regplot", events=[("MLGO", "2024-02-08")], x="hawkes_excitation", y="fwd(price, 60)", session="rth", fits=("ols", "theilsen"))

One chart per file (Plotly, offline: `plotly.min.js` sits next to the charts, no CDN), each with the caption the Evidence Standard asks for: the sample (events, grid step, session,
lag, how many rows were dropped and why), the filters, the config hash, the chart's question and what it would look like if the hypothesis were wrong, and a warning when an expression
uses data from after its own time stamp. `plot_many` renders several and writes an index page. The same request always produces the same file name and the same numbers (seeded)."""
from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import expr as X
from .data import Dataset, Table
from .views import VIEWS, wanted

OUT = Path(__file__).resolve().parents[1] / "user" / "charts"


@dataclass
class Chart:
    path: Path
    view: str
    n: int
    stats: dict
    caption: str
    config_hash: str
    fig: object = None
    notes: list = field(default_factory=list)
    png: Path | None = None
    request: dict = field(default_factory=dict)


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def _resolve_opts(view: str, opts: dict) -> dict:
    spec = VIEWS.get(view)
    if spec is None:
        raise ValueError(f"unknown view '{view}' (have: {', '.join(sorted(VIEWS))})")
    bad = set(opts) - set(spec["defaults"])
    if bad:
        raise ValueError(f"{view}: unknown option(s) {sorted(bad)}; it takes {sorted(spec['defaults'])}")
    o = {**spec["defaults"], **opts}
    for k in ("fits", "vars", "xs", "ys"):
        if isinstance(o.get(k), str):
            o[k] = [s.strip() for s in o[k].split(";") if s.strip()] if k != "fits" else [s.strip() for s in re.split(r"[;,]", o[k]) if s.strip()]
    for k in spec["keys"]:
        if k in ("x", "y") and view not in ("forest",) and not o.get(k) and k in spec["defaults"] and spec["defaults"][k] is None:
            raise ValueError(f"{view} needs {k}=<expression>")
    return o


def config_hash(view: str, opts: dict, events, step_s, session, lag_ms, ranges, until_ms=None, crop=None, regime=None) -> str:
    blob = json.dumps(_clean({"view": view, "opts": opts, "events": [list(e) if not isinstance(e, str) else e for e in events], "step": step_s, "session": session, "lag": lag_ms,
                              "ranges": ranges, "until": until_ms, "crop": crop, "regime": regime}), sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:10]


def _caption(tbl: Table, view: str, h: str, res, opts: dict, ranges, spec, until_ms=None) -> str:
    evs = tbl.event_names
    ev = ", ".join(evs[:6]) + (f" and {len(evs) - 6} more" if len(evs) > 6 else "")
    d = tbl.dropped
    parts = [
        f"<b>Sample:</b> {len(evs)} event{'s' if len(evs) != 1 else ''} ({html.escape(ev)}); {tbl.n_grid:,} grid points at {tbl.step_s:g} s; session = {tbl.session}; "
        + (f"time crop {_hm(tbl.meta['crop'][0])} to {_hm(tbl.meta['crop'][1])} ET ({d.get('outside crop', 0):,} rows outside it); " if tbl.meta.get("crop") else "")
        + (f"regime: {html.escape(tbl.meta['regime']['text'])} ({d.get('outside regime', 0):,} rows outside it; in the regime for {_cov(tbl.meta['regime']['events'])}); " if tbl.meta.get("regime") else "") + f"pipeline lag = {tbl.lag_ms:g} ms; "
        f"<b>n = {res.n:,}</b> complete rows (dropped: {d.get('not finite', 0):,} with a blank value, {d.get('outside session', 0):,} outside the session"
        + (f", {d.get('outside range', 0):,} outside the range filter" if ranges else "") + ").",
        f"<b>Filters:</b> halts blanked in the indicators (as on the chart); " + (f"as of the replay clock ({until_ms / 3.6e6 + 4:.2f} h since midnight ET): nothing after it is read; " if until_ms is not None else "") + (f"ranges {html.escape(json.dumps(ranges))}; " if ranges else "no range filters; ") + "points are grid samples, so neighbouring rows are serially dependent (n_eff, where shown, adjusts for it).",
        f"<b>Config hash:</b> {h}",
        f"<b>Question:</b> {html.escape(spec['question'])} &nbsp; <b>Encoding:</b> {html.escape(res.encoding)} &nbsp; <b>n shown:</b> {html.escape(res.n_shown)}",
        f"<b>Looks like this if the hypothesis is wrong:</b> {html.escape(spec['failure'])}",
    ]
    if tbl.hindsight:
        parts.append("<b style='color:#d19715'>Hindsight:</b> " + html.escape(", ".join(tbl.hindsight)) + " uses data from AFTER its own time stamp (an outcome or a whole-sample normalisation). "
                     "The picture describes the day; it is not a signal available at the time.")
    for n_ in res.notes:
        parts.append("<b>Note:</b> " + html.escape(n_))
    return "<br>".join(parts)


def _cov(info: dict) -> str:
    """'23% of the window (4 episodes)' pooled over the events, or per event when there are a few."""
    on, win = sum(v["n_on"] for v in info.values()), sum(v["n_window"] for v in info.values())
    ep = sum(v["episodes"] for v in info.values())
    s = f"{100.0 * on / max(win, 1):.1f}% of the window ({ep} episode{'s' if ep != 1 else ''})"
    if 1 < len(info) <= 4:
        s += ": " + ", ".join(f"{k} {100.0 * v['coverage']:.0f}%" for k, v in info.items())
    return s


def _hm(ms) -> str:
    """HH:MM:SS ET of an axis time (0 = 04:00), or 'open' for no bound."""
    if ms is None:
        return "open"
    s = int(round(ms / 1000.0)) + 4 * 3600
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


_PAGE_STYLE = ("<style>body{background:#111213;color:#d4d6d8;font-family:'Source Sans 3','Segoe UI',system-ui,sans-serif;margin:0;padding:0 16px}"
               ".cap{max-width:1500px;margin:6px auto 30px;font-size:12px;line-height:1.55;color:#b1b3b6;border-top:1px solid #333;padding-top:10px}a{color:#8db4de}</style>")


def _write(fig, path: Path, caption: str):
    fig.write_html(str(path), include_plotlyjs="directory", full_html=True, config={"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 2}})
    s = path.read_text(encoding="utf-8")
    s = s.replace("<head>", "<head>" + _PAGE_STYLE, 1).replace("</body>", f"<div class='cap'>{caption}</div></body>", 1)
    path.write_text(s, encoding="utf-8")


def build(view: str, dataset: Dataset, *, session: str = "all", ranges: dict | None = None, labels: dict | None = None, crop: tuple | None = None, regime: dict | None = None, **opts):
    """Everything about one chart except writing it: (resolved options, view spec, Table, Result, config hash, caption html). The terminal's /api/plot and plot() both call this."""
    o = _resolve_opts(view, opts)
    spec = VIEWS[view]
    exprs = list(dict.fromkeys(wanted(view, o)))
    with dataset.lock:
        tbl = dataset.table(*exprs, session=session, ranges=ranges, labels=labels, dropna=not spec["grid"], crop=crop, regime=regime)
    if not len(tbl):
        raise ValueError("no complete rows for this request (the indicators are blank at every grid point of this session; try session='all', check earlier sessions are on the chart, or a different expression)")
    res = spec["fn"](tbl, **o)
    h = config_hash(view, o, dataset.names, dataset.step_s, session, dataset.lag_ms, ranges, dataset.until_ms, crop, tbl.meta.get("regime", {}).get("spec"))
    return o, spec, tbl, res, h, _caption(tbl, view, h, res, o, ranges, spec, dataset.until_ms)


def plot(view: str, events=None, dataset: Dataset | None = None, *, session: str = "all", step_s: float = 10.0, lag_ms: float = 0.0, ranges: dict | None = None,
         out_dir=None, name: str | None = None, png: bool = False, labels: dict | None = None, return_fig: bool = False, write: bool = True, **opts) -> Chart:
    """Render one view. events: [(ticker, date), ...] (loaded from disk) or pass a ready `dataset`. view: see `VIEWS` (regplot, binned, resid, qq, acf, leadlag, matrix, rolling,
    forest, dist). Everything else the view takes goes in **opts (x=, y=, color=, facet=, fits=, ...). ranges={expr: (lo, hi)} filters rows. session = all | pre | rth | post.
    Returns a Chart with the file path, the statistics behind the picture and the caption."""
    if dataset is None:
        if not events:
            raise ValueError("give events=[(ticker, date), ...] or a dataset")
        dataset = Dataset.from_events(events, step_s=step_s, lag_ms=lag_ms)
    o, spec, tbl, res, h, cap = build(view, dataset, session=session, ranges=ranges, labels=labels, **opts)
    step_s, lag_ms = dataset.step_s, dataset.lag_ms
    out = Path(out_dir) if out_dir else OUT
    out.mkdir(parents=True, exist_ok=True)
    stem = name or f"{view}_{h}"
    path = out / f"{stem}.html"
    chart = Chart(path, view, res.n, _clean(res.stats), cap, h, res.fig if return_fig else None, list(res.notes), None, {"view": view, "opts": _clean(o), "session": session, "step_s": step_s,
                                                                                                                 "lag_ms": lag_ms, "ranges": ranges})
    if write:
        _write(res.fig, path, cap)
        if png:
            try:
                p = path.with_suffix(".png")
                res.fig.write_image(str(p), scale=2)
                if p.exists() and p.stat().st_size > 0:
                    chart.png = p
                else:
                    chart.notes.append("png export wrote nothing")
            except Exception as e:                                           # noqa: BLE001  (kaleido needs a Chrome it may not find offline)
                chart.notes.append(f"png export failed: {type(e).__name__}: {e}")
    return chart


def plot_many(requests: list, events=None, dataset: Dataset | None = None, *, out_dir=None, clean: bool = True, **common) -> list:
    """Render several charts from one dataset (loaded once) and write index.html linking them with their questions and n. requests: list of dicts, each {'view': ..., plus
    that view's options and any of plot()'s keywords}; `common` keywords apply to all. clean: delete the .html files already in out_dir first (one generation only)."""
    if dataset is None:
        dataset = Dataset.from_events(events, step_s=common.pop("step_s", 10.0), lag_ms=common.pop("lag_ms", 0.0))
    out = Path(out_dir) if out_dir else OUT
    out.mkdir(parents=True, exist_ok=True)
    if clean:
        for f in out.glob("*.html"):
            f.unlink()
    charts = []
    for r in requests:
        r = dict(r)
        v = r.pop("view")
        charts.append(plot(v, dataset=dataset, out_dir=out, **{**common, **r}))
    rows = "".join(f"<tr><td><a href='{c.path.name}'>{html.escape(c.path.stem)}</a></td><td>{html.escape(VIEWS[c.view]['question'])}</td><td style='text-align:right'>{c.n:,}</td>"
                   f"<td>{c.config_hash}</td></tr>" for c in charts)
    (out / "index.html").write_text(f"<!doctype html><meta charset='utf-8'><title>Charts</title>{_PAGE_STYLE}<h2>Charts</h2><table cellpadding='6'><tr><th align=left>chart</th><th align=left>question</th>"
                                    f"<th>n</th><th>config</th></tr>{rows}</table>", encoding="utf-8")
    return charts
