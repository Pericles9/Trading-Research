"""Study collections (/backtest#studies): a line of work written up in order, with its charts, its corrections and the conversation it came from.

A collection is a folder under Terminal/replay_terminal/studies/, tracked in git. Its README.md says how to add a study: one JSON file, no code. Every chart is computed here, on request, from a committed
file named in the study (per-trade results, or a table a research script wrote); no number of a chart is typed into a JSON file. `charts` below lists the kinds. Bets are fractions of the account.

    python -m Terminal.replay_terminal.backtest.studies export-run squeeze <run hash>...   copy a saved run's closed trades into the collection (user/backtests/ is not in git)
    python -m Terminal.replay_terminal.backtest.studies check squeeze                      build every chart and list what is missing

The style is that of backtest/figures.py: the question, what failure looks like, n on the figure, a caption with the source and its hash, outliers kept, no dual axes."""
from __future__ import annotations

import hashlib
import html
import json
import re
import textwrap
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .. import config as C
from .figures import ACC, AMB, _layout

DIR = Path(__file__).resolve().parents[1] / "studies"
PAL = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b")        # categorical, fixed order, for the dark surface; a chart takes at most five series
DASH = ("solid", "dash", "dot", "dashdot", "longdash")               # so a series is never told by its colour alone
ROOTS = ("results/", "Terminal/replay_terminal/studies/")
RUN_COLS = ["ticker", "date", "entry_t", "exit_t", "entry_px", "exit_px", "exit_reason", "hold_s", "gross_bp", "net_bp", "fees_bp", "mfe_bp", "mae_bp", "spans_halt"]
SAFE = re.compile(r"[a-z0-9][a-z0-9_-]{0,80}$")
STATUSES = ("supported", "not_supported_here", "inconclusive", "observation", "superseded", "running")


class StudyError(ValueError):
    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


# ------------------------------------------------------------------------------------------------------------------ the files
def _folder(cid: str) -> Path:
    if not SAFE.match(cid or "") or not (DIR / cid / "collection.json").is_file():
        raise StudyError(f"no study collection {cid!r}", 404)
    return DIR / cid


def _json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StudyError(f"{p.name} could not be read: {e}", 422) from None


def _study_files(cid: str) -> list[Path]:
    return sorted(p for p in _folder(cid).glob("[0-9]*.json"))


def _sid(p: Path) -> str:
    return p.stem


def listing() -> list[dict]:
    return [summary(p.parent.name) for p in sorted(DIR.glob("*/collection.json"))]


def summary(cid: str) -> dict:
    c = _json(_folder(cid) / "collection.json")
    rows = []
    for p in _study_files(cid):
        try:
            s = _json(p)
            rows.append({"id": _sid(p), "title": s["title"], "status": s["status"], "answer": s["answer"], "date": s.get("date", ""), "n_charts": len(s.get("charts", []))})
        except (StudyError, KeyError) as e:                          # one broken study must not hide the others
            rows.append({"id": _sid(p), "title": p.name, "status": "observation", "answer": f"this file could not be read: {e}", "date": "", "n_charts": 0, "error": True})
    return {"id": cid, "title": c["title"], "summary": c["summary"], "limits": c.get("limits", []), "charts": [x["id"] for x in c.get("charts", [])], "studies": rows, "best": c.get("best"),
            "conversation": (_folder(cid) / "conversation.json").is_file()}


def conversation(cid: str) -> dict:
    p = _folder(cid) / "conversation.json"
    if not p.is_file():
        raise StudyError("this collection has no conversation", 404)
    return _json(p)


def conversation_page(cid: str) -> dict:
    """The conversation, with which study each message led to and the corrections made since (kept beside the words, never in them)."""
    d = conversation(cid)
    d["studies"] = [{"id": _sid(p), "title": s["title"], "messages": s.get("messages", [])} for p in _study_files(cid) for s in [_json(p)]]
    d["notes"] = _json(_folder(cid) / "collection.json").get("message_notes", {})
    return d


def study(cid: str, sid: str) -> dict:
    """One study with the question quoted from the conversation (never retyped), and which findings, runs and files are there."""
    from . import findings as FND, store
    p = _folder(cid) / f"{sid}.json"
    if not SAFE.match(sid) or p not in _study_files(cid):
        raise StudyError(f"no study {sid!r}", 404)
    s = _json(p)
    out = {k: s.get(k) for k in ("title", "status", "date", "answer")} | {"id": sid, "collection": cid}
    for k in ("done", "numbers", "corrections", "limits", "messages"):
        out[k] = s.get(k, [])
    quotes = []
    if s.get("messages"):
        msgs = {m["n"]: m for m in conversation(cid)["messages"]}
        quotes = [{"n": n, "text": msgs[n]["text"], "reply_to": _asked_before(msgs.get(n - 1))} for n in s["messages"] if n in msgs and msgs[n]["who"] == "Cooper"]
    out["asked"] = quotes or ([{"n": None, "text": s["question"]}] if s.get("question") else [])
    out["findings"] = []
    for fid in s.get("findings", []):
        try:
            f = FND.get(fid)
            out["findings"].append({"id": fid, "title": f["title"], "status": f["status"]})
        except Exception:                                            # noqa: BLE001 - recorded on another branch, or removed: say so on the page
            out["findings"].append({"id": fid, "title": fid, "status": None, "missing": True})
    meta = _runs(cid)
    out["runs"] = [{"hash": h, "label": lab, "saved": store.exists(h), "committed": h in meta, **{k: meta.get(h, {}).get(k) for k in ("n", "config_hash")}} for h, lab in (s.get("runs") or {}).items()]
    out["files"] = [{"path": f, "missing": not (C.REPO / f).exists()} for f in s.get("files", [])]
    out["charts"] = [x["id"] for x in s.get("charts", [])]
    return out


def _asked_before(m: dict | None) -> str | None:
    """The question a one-click answer ("Try it") replied to: quoted from the end of Claude's message before it."""
    hit = re.search(r"^You can answer [^\n]*?: ([^\n]+\?)\s*$", m["text"], re.M) if m and m["who"] == "Claude" else None
    return hit.group(1) if hit else None


def _runs(cid: str) -> dict:
    p = _folder(cid) / "data" / "runs.json"
    return _json(p) if p.is_file() else {}


# ------------------------------------------------------------------------------------------------------------------ the data behind a chart
@lru_cache(maxsize=64)
def _csv(path: str, mtime: float, size: int) -> tuple[pd.DataFrame, str]:
    b = Path(path).read_bytes()
    return pd.read_csv(path, keep_default_na=False, na_values=[""]), hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()[:12]


def table(rel: str) -> tuple[pd.DataFrame, str]:
    """A committed csv and the hash of its contents. The ticker NA exists, so only an empty cell is missing."""
    rel = str(rel).replace("\\", "/")
    if not rel.startswith(ROOTS) or ".." in rel or not rel.endswith(".csv"):
        raise StudyError(f"{rel}: a chart reads a .csv under {' or '.join(ROOTS)}")
    p = C.REPO / rel
    if not p.is_file():
        raise StudyError(f"missing file: {rel}", 404)
    st = p.stat()
    df, h = _csv(str(p), st.st_mtime, st.st_size)
    return df.copy(), h


def _where(d: pd.DataFrame, where: dict | None) -> pd.DataFrame:
    for k, v in (where or {}).items():
        d = d[d[k].isin(v if isinstance(v, list) else [v])]
    return d


def sources(cid: str, s: dict) -> dict:
    return {**_json(_folder(cid) / "collection.json").get("sources", {}), **s.get("sources", {})}


def trades(src: dict, column: str | None = None) -> tuple[pd.DataFrame, str]:
    """Trades in entry order: ticker, date, r (net return as a fraction). Refuses 2025 (sealed) and anything not a number."""
    d, h = table(src["file"])
    d = _where(d, src.get("where"))
    for key, keep in (("in", True), ("not_in", False)):              # keep, or drop, the trades that another committed file holds
        if key in src:
            o, h2 = table(src[key])
            cols = src.get("match", ["ticker", "date"])
            held = set(zip(*(o[c].astype(str) for c in cols)))
            d = d[[(k in held) == keep for k in zip(*(d[c].astype(str) for c in cols))]]
            h += "+" + h2
    r = pd.to_numeric(d[column or src["ret"]]) / {"fraction": 1.0, "percent": 100.0, "bp": 1e4}[src["unit"]]
    out = pd.DataFrame({"ticker": d[src.get("ticker", "ticker")].astype(str), "date": d[src["date"]].astype(str).str[:10], "r": r.astype(float)})
    out["_o"] = pd.to_numeric(d[src["order"]]) if src.get("order") else 0
    if (out.date >= "2025").any():
        raise StudyError("2025 is sealed: this file holds trades from it", 403)
    if out.r.isna().any():
        raise StudyError(f"{src['file']}: {int(out.r.isna().sum())} trades have no return")
    return out.sort_values(["date", "_o"], kind="stable").drop(columns="_o").reset_index(drop=True), h


def curve(r, bet: float) -> tuple[np.ndarray, np.ndarray]:
    """The account (starting at 100) when a fraction `bet` of it goes into each trade, one trade after another, and its fall from the highest point so far, in %."""
    w = 100 * np.concatenate([[1.0], np.cumprod(1 + bet * np.asarray(r, float))])
    return w, 100 * (w / np.maximum.accumulate(w) - 1)


def growth(r, grid) -> np.ndarray:
    return np.log1p(np.outer(grid, np.asarray(r, float))).mean(1)


# ------------------------------------------------------------------------------------------------------------------ the charts
def _series(cid, s, spec) -> tuple[list[dict], list[str]]:
    """The panels (one per source, so two periods are never one curve) and the series in each."""
    S, notes = sources(cid, s), []
    names = [x["name"] for x in spec["series"]]
    order = list(dict.fromkeys(names))
    if len(order) > len(PAL):
        raise StudyError(f"at most {len(PAL)} series in one chart")
    panels: dict[str, list] = {}
    for x in spec["series"]:
        if x["source"] not in S:
            raise StudyError(f"unknown source {x['source']!r}")
        src = S[x["source"]]
        t, h = trades(src, x.get("column"))
        k = order.index(x["name"])
        panels.setdefault(f"{src['period']}, {src['basis']}", []).append({"name": x["name"], "t": t, "hash": h, "src": src, "color": PAL[k], "dash": DASH[k], "bet": x.get("bet"), "key": x.get("column", x["name"])})
        if src.get("warning"):
            notes.append(src["warning"])
    return [{"title": k, "series": v} for k, v in panels.items()], list(dict.fromkeys(notes))


def _files(panels) -> list[tuple[str, str]]:
    return list(dict.fromkeys((q["src"]["file"], q["hash"]) for p in panels for q in p["series"]))


def _ns(p) -> str:
    n = {len(q["t"]) for q in p["series"]}
    return f"n = {n.pop()}" if len(n) == 1 else "n = " + " / ".join(str(len(q["t"])) for q in p["series"])


def _bets(panels, spec, bet):
    """Each series' bet: its own, one looked up in a committed table (spec.bets), or the one the reader chose."""
    look, h = spec.get("bets"), None
    if look:
        d, h = table(look["file"])
        d = _where(d, look.get("where")).set_index(look["key"])[look["value"]]
    for p in panels:
        for q in p["series"]:
            q["f"] = float(d[q["key"]]) if look else (q["bet"] or bet)
    return [(look["file"], h)] if look else []


def _equity(cid, s, spec, bet):
    panels, notes = _series(cid, s, spec)
    files = _files(panels) + _bets(panels, spec, bet)
    k, shown, rows = len(panels), set(), []
    fig = make_subplots(rows=2, cols=k, row_heights=[0.68, 0.32], vertical_spacing=0.07, horizontal_spacing=0.08, shared_xaxes=True, subplot_titles=[f"{p['title']} ({_ns(p)})" for p in panels] + [""] * k)
    for c, p in enumerate(panels, 1):
        for q in p["series"]:
            t, f = q["t"], q["f"]
            w, dd = curve(t.r, f)
            x = [t.date.iloc[0]] + list(t.date)
            cd = [["start", "", 0]] + [[a, i, 100 * r] for i, (a, r) in enumerate(zip(t.ticker, t.r), 1)]
            nm = f"{q['name']}" + (f" ({100 * f:.0f}% a trade)" if spec.get("bets") else "")
            ht = f"{html.escape(q['name'])}<br>%{{x|%d %b %Y}}  %{{customdata[0]}}, trade %{{customdata[1]}} of {len(t)}: %{{customdata[2]:+.1f}}%<br>"
            fig.add_trace(go.Scatter(x=x, y=w, customdata=cd, mode="lines+markers", name=nm, legendgroup=q["name"], showlegend=q["name"] not in shown and len(spec["series"]) > k, marker=dict(size=4, color=q["color"]),
                                     line=dict(color=q["color"], width=2, dash=q["dash"], shape="hv"), hovertemplate=ht + "account %{y:.1f}<extra></extra>"), row=1, col=c)
            fig.add_trace(go.Scatter(x=x, y=dd, customdata=cd, mode="lines", legendgroup=q["name"], showlegend=False, line=dict(color=q["color"], width=1.5, dash=q["dash"], shape="hv"),
                                     **({"fill": "tozeroy", "fillcolor": "rgba(51,140,237,0.18)"} if len(p["series"]) == 1 else {}), hovertemplate=ht + "%{y:.1f}% from the peak<extra></extra>"), row=2, col=c)
            shown.add(q["name"])
            rows.append([p["title"], q["name"], len(t), t.ticker.nunique(), f"{100 * f:.0f}%", f"{100 * t.r.mean():+.1f}%", f"{w[-1]:.0f}", f"{dd.min():.0f}%"])
        fig.add_hline(y=100, line=dict(color=AMB, dash="dot", width=1), row=1, col=c)
        fig.update_yaxes(type="log", row=1, col=c, title_text="account, start = 100 (log)" if c == 1 else None, tickformat="~g", nticks=8)
        fig.update_yaxes(row=2, col=c, title_text="% below the peak" if c == 1 else None)
    _layout(fig, spec["title"], 580)
    notes += ["Trades are taken one after another in entry order, each with the same share of the account at that moment. Trades that overlapped on one day are not modelled as held together, and a bigger order would move the price (see the position-size chart)."]
    if k > 1:
        notes.append("Each panel starts again at 100 and has its own scale: the periods are priced differently and are never joined into one curve.")
    return fig, notes, files, sum(len(q["t"]) for p in panels for q in p["series"]), {"columns": ["period", "series", "trades", "tickers", "bet", "average trade", "account ends at", "deepest fall"], "rows": rows}


def _dist(cid, s, spec, bet):
    panels, notes = _series(cid, s, spec)
    rows = []
    fig = make_subplots(rows=1, cols=len(panels), shared_yaxes=True, horizontal_spacing=0.03, subplot_titles=[p["title"] for p in panels])
    for c, p in enumerate(panels, 1):
        for q in p["series"]:
            r = 100 * q["t"].r.to_numpy()
            cat = "<br>".join(textwrap.wrap(q["name"], 15)) + f"<br>n = {len(r)}"
            fig.add_trace(go.Box(x=[cat] * len(r), y=r, boxpoints=False, boxmean=True, line=dict(color="#95999e", width=1.2), fillcolor="rgba(149,153,158,0.12)", showlegend=False, hoverinfo="skip"), row=1, col=c)
            fig.add_trace(go.Box(x=[cat] * len(r), y=r, boxpoints="all", jitter=0.55, pointpos=0, line=dict(color="rgba(0,0,0,0)"), fillcolor="rgba(0,0,0,0)", showlegend=False, hoveron="points", marker=dict(size=7, color=q["color"], opacity=0.75, line=dict(width=1, color="#121415")),
                                 text=[f"{a} {b}" for a, b in zip(q["t"].ticker, q["t"].date)], hovertemplate="%{text}: %{y:+.1f}%<extra></extra>"), row=1, col=c)
            if len(spec["series"]) <= 2:
                last = np.inf
                for j in np.argsort(-r)[: spec.get("label_top", 5)]:
                    if last - r[j] < 0.035 * (r.max() - r.min()):           # its name would print over the one above: hovering still shows it
                        continue
                    last = r[j]
                    fig.add_annotation(x=cat, y=r[j], text=f"{q['t'].ticker[j]} {r[j]:+.0f}%", showarrow=False, xshift=62, font=dict(size=11), row=1, col=c)
            o = np.sort(r)[::-1]
            rows.append([p["title"], q["name"], len(r), f"{r.mean():+.1f}%", f"{np.median(r):+.1f}%", f"{100 * (r > 0).mean():.0f}%", int((r > 25).sum()), f"{o[-1]:+.0f}%", f"{o[0]:+.0f}%", f"{o[5:].mean():+.1f}%" if len(o) > 5 else ""])
    fig.add_hline(y=0, line=dict(color=AMB, dash="dot", width=1))
    fig.update_yaxes(title_text="net return of the trade, %", row=1, col=1)
    fig.update_yaxes(zeroline=False)
    fig.update_xaxes(tickangle=0)
    _layout(fig, spec["title"], 520)
    notes += ["Every trade is drawn, none is cut off. The box holds the middle half, the solid line is the median and the dashed line the average."]
    return fig, notes, _files(panels), sum(r[2] for r in rows), {"columns": ["period", "series", "trades", "average", "median", "winners", "over +25%", "worst", "best", "average without the best 5"], "rows": rows}


def _without_best(cid, s, spec, bet):
    panels, notes = _series(cid, s, spec)
    fig, rows, j = go.Figure(), [], 0
    for p in panels:
        for q in p["series"]:
            o = 100 * np.sort(q["t"].r.to_numpy())[::-1]
            k = np.arange(0, min(spec.get("max", 15), len(o) - 1) + 1)
            y = [o[i:].mean() for i in k]
            nm = f"{q['name']}, {p['title']} (n = {len(o)})"
            fig.add_trace(go.Scatter(x=k, y=y, mode="lines+markers", name=nm, line=dict(color=PAL[j], width=2, dash=DASH[j]), marker=dict(size=8), hovertemplate=f"{html.escape(nm)}<br>without the best %{{x}}: %{{y:+.1f}}% a trade<extra></extra>"))
            rows.append([p["title"], q["name"], len(o), *(f"{o[i:].mean():+.1f}%" for i in (0, 1, 3, 5, 10) if i < len(o))])
            j += 1
    fig.add_hline(y=0, line=dict(color=AMB, dash="dot", width=1))
    fig.update_xaxes(title_text="how many of the best trades are left out", dtick=1)
    fig.update_yaxes(title_text="average net return of the rest, %")
    _layout(fig, spec["title"], 420)
    return fig, notes, _files(panels), sum(r[2] for r in rows), {"columns": ["period", "series", "trades", "all", "without best 1", "without best 3", "without best 5", "without best 10"], "rows": rows}


def _growth(cid, s, spec, bet):
    panels, notes = _series(cid, s, spec)
    grid = np.linspace(0, 1, 101)
    fig = make_subplots(rows=1, cols=len(panels), horizontal_spacing=0.08, subplot_titles=[f"{p['title']} ({_ns(p)})" for p in panels])
    rows, shown = [], set()
    for c, p in enumerate(panels, 1):
        for q in p["series"]:
            r = q["t"].r.to_numpy()
            per = len(r) / float(q["src"]["years"])
            for half in (False, True):
                g = 100 * np.expm1(growth(r - (r.mean() / 2 if half else 0), grid) * per)
                b = int(g.argmax())
                nm = q["name"] + (", edge cut in half" if half else ", as measured")
                k = 2 * [x["name"] for x in p["series"]].index(q["name"]) + half
                fig.add_trace(go.Scatter(x=100 * grid, y=g, mode="lines", name=nm, legendgroup=nm, showlegend=nm not in shown, line=dict(color=PAL[k], width=2, dash=DASH[k]), hovertemplate=f"{html.escape(nm)}<br>bet %{{x:.0f}}% of the account: %{{y:+.0f}}% a year<extra></extra>"), row=1, col=c)
                fig.add_trace(go.Scatter(x=[100 * grid[b]], y=[g[b]], mode="markers", showlegend=False, marker=dict(size=10, color=PAL[k], line=dict(width=2, color="#121415")), hovertemplate=f"best bet %{{x:.0f}}%: %{{y:+.0f}}% a year<extra></extra>"), row=1, col=c)
                shown.add(nm)
                rows.append([p["title"], nm, len(r), f"{per:.1f}", f"{100 * grid[b]:.0f}%", f"{g[b]:+.0f}%", f"{g[10]:+.0f}%", f"{g[20]:+.0f}%"])
        fig.update_xaxes(title_text="bet, % of the account per trade", row=1, col=c)
        fig.update_yaxes(title_text="long-run growth, % a year" if c == 1 else None, row=1, col=c)
        fig.add_hline(y=0, line=dict(color=AMB, dash="dot", width=1), row=1, col=c)
    _layout(fig, spec["title"], 460)
    notes += ["Growth is the average of log(1 + bet x return), turned into a yearly rate at that period's number of trades a year. No borrowing, so the bet stops at 100%. The dot is the bet that would have grown fastest: it is worked out after the fact, and it comes with very deep falls."]
    return fig, notes, _files(panels), sum(r[2] for r in rows[::2]), {"columns": ["period", "series", "trades", "trades a year", "fastest-growing bet", "growth at it", "at a 10% bet", "at a 20% bet"], "rows": rows}


def _size(cid, s, spec, bet):
    d, h = table(spec["file"])
    n, usd, bp = d["n"], d["dollars"], d["net_all"]
    prof = usd * bp / 1e4
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, subplot_titles=("average dollars made per trade", "average net return per trade, %"))
    lab = [f"${v:,.0f}" for v in usd]
    fig.add_trace(go.Scatter(x=usd, y=prof, mode="lines+markers+text", text=[f"${v:,.0f}" for v in prof], textposition="top center", line=dict(color=PAL[0], width=2), marker=dict(size=9), cliponaxis=False, showlegend=False, customdata=n, hovertemplate="$%{x:,.0f} a trade: $%{y:,.0f} on average (n = %{customdata})<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=usd, y=bp / 100, mode="lines+markers", line=dict(color=PAL[0], width=2), marker=dict(size=9), showlegend=False, customdata=n, hovertemplate="$%{x:,.0f} a trade: %{y:+.1f}% on average (n = %{customdata})<extra></extra>"), row=2, col=1)
    fig.update_xaxes(type="log", tickvals=list(usd), ticktext=lab)
    fig.update_xaxes(title_text=f"position size, log scale (n = {int(n.iloc[0])} trades at every size)", row=2, col=1)
    fig.update_yaxes(title_text="$", rangemode="tozero", range=[0, float(prof.max()) * 1.2], row=1, col=1)
    fig.update_yaxes(title_text="%", rangemode="tozero", row=2, col=1)
    _layout(fig, spec["title"], 520)
    rows = [[a, int(k), f"{b / 100:+.1f}%", f"{m / 100:+.1f}%", f"${p:,.0f}"] for a, k, b, m, p in zip(lab, n, bp, d["median_net"], prof)]
    return fig, [], [(spec["file"], h)], int(n.iloc[0]), {"columns": ["position", "trades", "average trade", "typical trade (median)", "average dollars made"], "rows": rows}


def _intervals(cid, s, spec, bet):
    """Averages with their 95% intervals from a table a research script wrote. parts: [{file, name, where, label, mean, lo, hi, n, rename}]; each part is one colour."""
    files, rows, cats = [], [], []
    fig = go.Figure()
    for k, p in enumerate(spec["parts"]):
        d, h = table(p["file"])
        d = _where(d, p.get("where"))
        if not len(d):
            raise StudyError(f"{p['file']}: no rows for {p.get('where')}")
        files.append((p["file"], h))
        lab = [p.get("rename", {}).get(str(v), str(v)) for v in d[p["label"]]] if p["label"] in d else [p["label"]] * len(d)
        m, lo, hi, n = (pd.to_numeric(d[p.get(c, c)]).to_numpy(float) for c in ("mean", "lo", "hi", "n"))
        cats += lab
        fig.add_trace(go.Scatter(y=lab, x=m / 100, mode="markers", name=p["name"], orientation="h", offsetgroup=p["name"], marker=dict(size=10, color=PAL[k], symbol=("circle", "diamond", "square", "triangle-up", "x")[k]), customdata=np.column_stack([n, lo / 100, hi / 100]),
                                 error_x=dict(type="data", symmetric=False, array=(hi - m) / 100, arrayminus=(m - lo) / 100, color=PAL[k], thickness=2, width=4), hovertemplate="%{y}<br>%{x:+.2f}% [%{customdata[1]:+.2f}, %{customdata[2]:+.2f}], n = %{customdata[0]:,.0f}<extra>" + html.escape(p["name"]) + "</extra>"))
        rows += [[p["name"], a, f"{int(b):,}", f"{x / 100:+.2f}%", f"{y / 100:+.2f}% to {z / 100:+.2f}%"] for a, b, x, y, z in zip(lab, n, m, lo, hi)]
    cats = list(dict.fromkeys(cats))
    fig.update_layout(scattermode="group", scattergap=0.35)
    fig.update_yaxes(categoryorder="array", categoryarray=cats[::-1], automargin=True)
    fig.update_xaxes(title_text=spec.get("x_title", "average net return per trade, %, with its 95% interval"))
    fig.add_vline(x=0, line=dict(color=AMB, dash="dot", width=1))
    _layout(fig, spec["title"], 170 + 30 * len(cats) + 12 * len(spec["parts"]) * len(cats))
    fig.update_layout(legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0), margin=dict(l=70, r=30, t=95, b=60))
    return fig, ["Averages with intervals, because the study saved these tables and not every single trade."], files, int(sum(int(r[2].replace(",", "")) for r in rows)), {"columns": ["group", "case", "n", "average", "95% interval"], "rows": rows}


def _pairs(cid, s, spec, bet):
    """One number per item in two periods, joined by a line. parts: two of {file, name, key, value}."""
    got, files = [], []
    for p in spec["parts"]:
        d, h = table(p["file"])
        files.append((p["file"], h))
        got.append(pd.to_numeric(d.set_index(p["key"])[p["value"]]))
    a, b = got
    b = b.reindex(a.index)
    keep = a.notna() & b.notna()
    a, b = a[keep], b[keep]
    o = a.sort_values().index
    names = [spec.get("rename", {}).get(k, k) for k in o]
    fig = go.Figure()
    xs, ys = [], []
    for nm, k in zip(names, o):
        xs += [a[k], b[k], None]
        ys += [nm, nm, None]
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color="#5a5e64", width=1.5), showlegend=False, hoverinfo="skip"))
    for j, v in enumerate((a, b)):
        fig.add_trace(go.Scatter(x=v[o], y=names, mode="markers", name=spec["parts"][j]["name"], marker=dict(size=10, color=PAL[j], symbol=("circle", "diamond")[j]), hovertemplate="%{y}: %{x:.2f}<extra>" + html.escape(spec["parts"][j]["name"]) + "</extra>"))
    if spec.get("ref") is not None:
        fig.add_vline(x=spec["ref"], line=dict(color=AMB, dash="dot", width=1))
    fig.update_xaxes(title_text=spec["x_title"])
    fig.update_yaxes(automargin=True, categoryorder="array", categoryarray=names)
    _layout(fig, spec["title"], 170 + 22 * len(names))
    fig.update_layout(legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0), margin=dict(l=70, r=30, t=95, b=60))
    rho = a.corr(b, method="spearman")
    return fig, [f"Agreement between the two periods' rankings: {rho:.2f} (1 = same order, 0 = no relation)."], files, len(names), {"columns": [spec.get("item", "item"), *(p["name"] for p in spec["parts"])], "rows": [[nm, f"{a[k]:.2f}", f"{b[k]:.2f}"] for nm, k in zip(names[::-1], o[::-1])]}


KINDS = {"equity": _equity, "distribution": _dist, "without_best": _without_best, "growth": _growth, "size": _size, "intervals": _intervals, "pairs": _pairs}


def chart(cid: str, sid: str, chart_id: str, bet: float | None = None) -> dict:
    """One card: the figure, the numbers behind it as a table, and its caption. `sid` is 'collection' for the collection's own charts."""
    p = _folder(cid) / ("collection.json" if sid == "collection" else f"{sid}.json")
    if sid != "collection" and p not in _study_files(cid):
        raise StudyError(f"no study {sid!r}", 404)
    s = _json(p)
    spec = next((x for x in s.get("charts", []) if x["id"] == chart_id), None)
    if spec is None:
        raise StudyError(f"no chart {chart_id!r}", 404)
    if spec["kind"] not in KINDS:
        raise StudyError(f"unknown kind of chart {spec['kind']!r}; use one of {', '.join(KINDS)}")
    slider = spec["kind"] == "equity" and not spec.get("bets")
    bet = float(spec.get("bet", 0.10) if bet is None else bet)
    if not 0 < bet <= 1:
        raise StudyError("the bet is a share of the account, above 0 and at most 1")
    try:
        fig, notes, files, n, tab = KINDS[spec["kind"]](cid, s, spec, bet)
    except KeyError as e:
        raise StudyError(f"chart {chart_id}: missing field or column {e}", 422) from None
    cap = " · ".join(f"{html.escape(f)} (contents {h})" for f, h in files)
    return {"id": chart_id, "kind": spec["kind"], "title": spec["title"], "question": spec["question"], "failure": spec["failure"], "n": int(n), "notes": spec.get("notes", []) + notes, "table": tab, "figure": json.loads(fig.update_layout(title=None, margin_t=50).to_json()),
            "bet": bet if slider else None, "caption": f"Exploration on years already studied, not a confirmation. Net of spread and fees unless the axis says otherwise. {html.escape(spec.get('filters', ''))} Source: {cap} · 2025 is sealed and not in any file here"}


# ------------------------------------------------------------------------------------------------------------------ command line
def export_run(cid: str, rh: str) -> Path:
    """Copy a saved run's closed trades and settings into the collection, so its charts work where the run itself is not saved."""
    from . import store
    run = store.load(rh)
    t = run["trades"]
    t = t[t["status"] == "closed"]
    if (t["date"].astype(str) >= "2025").any():
        raise StudyError("2025 is sealed", 403)
    out = _folder(cid) / "data" / f"run_{rh}.csv"
    out.parent.mkdir(exist_ok=True)
    t[[c for c in RUN_COLS if c in t]].to_csv(out, index=False, lineterminator="\n")
    c, meta = run["config"], _runs(cid)
    meta[rh] = {"label": c.get("label", ""), "strategy": c["strategy"], "config_hash": c["config_hash"], "params": c["params"], "settings": c["settings"], "events": c["events_desc"], "n": int(len(t))}
    (out.parent / "runs.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return out


def _check_best(cid: str, b: dict | None) -> list[str]:
    """The best-so-far mark must be complete and point at a study, a committed run and that run's own strategy."""
    if b is None:
        return []
    bad = [f"best: no {k}" for k in ("title", "study", "run", "strategy", "rules", "why", "sure") if not b.get(k)]
    if bad:
        return bad
    if not (_folder(cid) / f"{b['study']}.json").is_file():
        bad.append(f"best: no such study {b['study']}")
    elif b["run"] not in _json(_folder(cid) / f"{b['study']}.json").get("runs", {}):
        bad.append(f"best: run {b['run']} is not one of the runs of {b['study']}")
    r = _runs(cid).get(b["run"])
    if r is None:
        bad.append(f"best: run {b['run']} has no committed copy (export-run)")
    elif r["strategy"] != b["strategy"]:
        bad.append(f"best: run {b['run']} is of {r['strategy']}, not {b['strategy']}")
    return bad


def check(cid: str) -> list[str]:
    """Everything wrong with a collection: unreadable studies, charts that do not build, files, findings or runs that are missing."""
    bad = []
    for p in [_folder(cid) / "collection.json", *_study_files(cid)]:
        sid = "collection" if p.name == "collection.json" else _sid(p)
        try:
            s = _json(p)
            ids = [x["id"] for x in s.get("charts", [])]
            bad += [f"{sid}: chart id used twice: {i}" for i in set(ids) if ids.count(i) > 1]
            for i in ids:
                try:
                    chart(cid, sid, i)
                except StudyError as e:
                    bad.append(f"{sid}/{i}: {e}")
            if sid == "collection":
                bad += _check_best(cid, s.get("best"))
                continue
            if s.get("status") not in STATUSES:
                bad.append(f"{sid}: status must be one of {', '.join(STATUSES)}")
            d = study(cid, sid)
            bad += [f"{sid}: no such file {f['path']}" for f in d["files"] if f["missing"]] + [f"{sid}: no such finding {f['id']}" for f in d["findings"] if f.get("missing")]
            bad += [f"{sid}: run {r['hash']} has no committed copy (export-run)" for r in d["runs"] if not r["committed"]]
            if not d["asked"]:
                bad.append(f"{sid}: no question (messages, or question)")
        except (StudyError, KeyError) as e:
            bad.append(f"{sid}: {e!r}")
    return bad


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="studies")
    ap.add_argument("what", choices=("export-run", "check"))
    ap.add_argument("collection")
    ap.add_argument("runs", nargs="*")
    a = ap.parse_args(argv)
    if a.what == "export-run":
        for h in a.runs:
            print(export_run(a.collection, h))
        return 0
    bad = check(a.collection)
    print("\n".join(bad) or "every chart builds and nothing is missing")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
