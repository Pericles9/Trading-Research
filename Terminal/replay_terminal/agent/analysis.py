"""Agent tools that TEST and SHOW: parameter sweeps and grids (each point an ordinary saved run), walk-forward selection over a grid, Monte Carlo and leave-out robustness of a run,
research charts over many events (plotting/: regplot, binned, leadlag, forest, ...) and a per-event chart (price, indicators, a run's trades). Mixed into service.Service.

Charts are standalone Plotly HTML files under user/agent/charts/ (plotly.min.js beside them, offline), each with the caption the Evidence Standard asks for (sample, filters, n, config hash).
A research chart may use fwd() (an event study looks forward by design): its caption says so. Sweeps, grids and charts obey the same tiers as batches (dev and short lists; full tier needs the
human's RT_AGENT_FULL_TIER=1)."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re

import numpy as np

from .service import AGENT_TAG, ToolError, _need_date, _need_id, _need_run, clean, clock

_TAG = re.compile(r"<[^>]+>")


def _charts_dir():
    from .. import config as C
    d = C.USER_DIR / "agent" / "charts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _plain(caption: str) -> str:
    return html.unescape(_TAG.sub(" ", caption or "")).replace("  ", " ").strip()


class AnalysisMixin:
    def _full_gate(self, events, what: str):
        es = self._events(events)
        if es["tier"] == "full" and os.environ.get("RT_AGENT_FULL_TIER") != "1":
            raise ToolError("full_tier_human_only", f"This {what} is FULL tier: agents may start it only when the human has set RT_AGENT_FULL_TIER=1 (and the engine's own gate still needs a dev run "
                                                    f"of each configuration and ack_frozen). Use the dev sample.", 403, {"tier": "full", "n_events": len(es["events"])})
        return es

    # ------------------------------------------------------------------ sweeps and grids
    def start_sweep(self, strategy: str, vary: dict, params: dict | None = None, settings: dict | None = None, events: dict | None = None, label: str = "", control_reps: int = 0,
                    workers: int | None = None, ack_frozen: bool = False) -> dict:
        from ..backtest import robust_runs as RR
        from ..backtest.jobs import JobError
        s = self._strategy(strategy)
        self._full_gate(events, "sweep")
        body = {"params": params or {}, "settings": settings or {}, "events": events or {"kind": "dev"}, "vary": vary, "workers": workers, "ack_frozen": ack_frozen,
                "label": f"{AGENT_TAG} {label or ''}".strip(), "control_reps": control_reps}
        try:
            out = RR.start_sweep(self.jobs, s, body)
        except RR.RobustError as e:
            raise ToolError("bad_sweep", str(e), e.status) from None
        except JobError as e:
            raise ToolError(e.code, str(e), e.status) from None
        return clean({**out, "poll": "sweep_status(sweep_id) once the jobs finish (job_status on any of them)"})

    def sweep_status(self, sweep_id: str) -> dict:
        from ..backtest import robust_runs as RR
        out, pending = RR.sweep_result(self.jobs, str(sweep_id or ""))
        if out is None:
            if pending:
                return clean({"id": sweep_id, "n_saved": 0, "pending": len(pending), "jobs": pending})
            raise ToolError("unknown_sweep", f"no saved run in sweep '{sweep_id}'", 404)
        pts = [{**p, "results_url": self.results_url(p["hash"])} for p in out["points"]]
        return clean({"id": out["id"], "key": out["key"], "kind": out["kind"], "values": out["values"], "n_saved": out["n_saved"], "points": pts, "pending": len(pending),
                      "reading": "every point is a separate saved run on the same events; read the whole curve (and each point's n and interval), not its best point"})

    def start_grid(self, strategy: str, axes: list, params: dict | None = None, settings: dict | None = None, events: dict | None = None, label: str = "", workers: int | None = None,
                   ack_frozen: bool = False) -> dict:
        from ..backtest import robust_runs as RR
        from ..backtest.jobs import JobError
        s = self._strategy(strategy)
        self._full_gate(events, "grid")
        body = {"params": params or {}, "settings": settings or {}, "events": events or {"kind": "dev"}, "axes": axes, "workers": workers, "ack_frozen": ack_frozen,
                "label": f"{AGENT_TAG} {label or ''}".strip()}
        try:
            out = RR.start_grid(self.jobs, s, body)
        except RR.RobustError as e:
            raise ToolError("bad_grid", str(e), e.status) from None
        except JobError as e:
            raise ToolError(e.code, str(e), e.status) from None
        return clean({**out, "poll": "grid_status(grid_id); walk_forward(grid_id) once every cell is saved"})

    def grid_status(self, grid_id: str) -> dict:
        from ..backtest import robust_runs as RR
        out, pending = RR.grid_result(self.jobs, str(grid_id or ""))
        if out is None:
            if pending:
                return clean({"id": grid_id, "n_saved": 0, "pending": len(pending)})
            raise ToolError("unknown_grid", f"no saved run in grid '{grid_id}'", 404)
        return clean({k: v for k, v in out.items() if k != "cards"} | {"pending": len(pending),
                     "reading": "table.mean[i][j] is mean net bp per cell with table.n trades; neighbourhood says whether a cell's neighbours agree (a lone peak is a fit to noise)"})

    def walk_forward(self, grid_id: str, train_months: int = 24, test_months: int = 12, step_months: int = 12, mode: str = "anchored", criterion: str = "mean_net_bp",
                     min_trades: int = 20, reps: int = 1000, seed: int = 0) -> dict:
        from ..backtest import robust_runs as RR
        try:
            kw = RR.walkforward_kw({"train_months": train_months, "test_months": test_months, "step_months": step_months, "mode": mode, "criterion": criterion,
                                    "min_trades": min_trades, "reps": reps, "seed": seed})
            out = RR.walkforward_result(str(grid_id or ""), kw)
        except ValueError as e:
            raise ToolError("bad_walkforward", str(e)) from None
        if out is None:
            raise ToolError("unknown_grid", f"no saved run in grid '{grid_id}'", 404)
        wf = out["walkforward"]
        return clean({"walkforward": _strip_lists(wf), "settings": kw,
                      "reading": "on each train window the criterion picks one cell; that cell is read on the next test window, ticker-blocked. oos is the stitched test result: the honest "
                                 "number. A grid on the dev sample has few events per window: exploration only."})

    def robustness(self, run_hash: str, reps: int = 1000, seed: int = 0, skip_frac: float = 0.2, slip_bp: float = 10.0, limit_usd: float | None = None) -> dict:
        from ..backtest import robust_runs as RR, store
        rh = _need_run(run_hash)
        try:
            r = store.load(rh)
        except (KeyError, OSError):
            raise ToolError("unknown_run", f"no saved run '{rh}'", 404) from None
        try:
            kw = RR.robustness_kw({"reps": reps, "seed": seed, "skip_frac": skip_frac, "slip_bp": slip_bp, "limit_usd": limit_usd})
        except ValueError as e:
            raise ToolError("bad_robustness", str(e)) from None
        out = RR.robustness_result(r, rh, kw)
        if "error" in out:
            raise ToolError("too_few_trades", out["error"], 422)
        summ = out.get("summary")
        if summ is None:                                                    # a cached answer from before summaries were kept: recompute its numbers
            from ..backtest import robust
            t = r["trades"]
            closed = t[t["status"] == "closed"]
            summ = RR.summarize(robust.monte_carlo(closed, **kw), robust.leave_out(closed))
        return clean({"run_hash": rh, "settings": kw, "summary": summ, "results_url": self.results_url(rh),
                      "reading": "cluster resampling (whole tickers) is the interval to quote (D38); leave-out says whether a few names or events carry the mean"})

    # ------------------------------------------------------------------ charts
    def plot(self, view: str, events: dict | None = None, x: str | None = None, y: str | None = None, options: dict | None = None, session: str = "rth", step_s: float = 10.0,
             lag_ms: float = 0.0, name: str = "") -> dict:
        """A research chart over many events (plotting/views.py). x / y are expressions (y may use fwd(): an event study looks forward; the caption says so)."""
        from ..plotting import render as R
        from ..plotting.data import Dataset
        from ..plotting.views import VIEWS
        if view not in VIEWS:
            raise ToolError("bad_view", f"view must be one of {sorted(VIEWS)}")
        if session not in ("rth", "all", "pre", "post"):
            raise ToolError("bad_session", "session must be rth, all, pre or post")
        es = self._full_gate(events, "chart")
        if len(es["events"]) > 400:
            raise ToolError("too_many_events", "a chart takes at most 400 events (sample them: {kind: filter, ..., sample: 400})")
        opts = dict(options or {})
        if x is not None:
            opts["x"] = x
        if y is not None:
            opts["y"] = y
        if not 1.0 <= float(step_s) <= 300.0:
            raise ToolError("bad_step", "step_s must be between 1 and 300")
        evs = [(e["ticker"], e["date"]) for e in es["events"]]
        ds = Dataset.from_app(self.A, evs, step_s=float(step_s), lag_ms=float(lag_ms))
        stem = re.sub(r"[^a-z0-9_]+", "_", (name or "").lower()).strip("_")[:60] or None
        try:
            ch = R.plot(view, dataset=ds, session=session, out_dir=_charts_dir(), name=stem, **opts)
        except (ValueError, TypeError, KeyError) as e:
            raise ToolError("plot_failed", f"{type(e).__name__}: {e}", 422) from None
        except Exception as e:                                               # noqa: BLE001  (an expression error from the plotting layer)
            raise ToolError("plot_failed", f"{type(e).__name__}: {e}", 422) from None
        return clean({"file": str(ch.path), "view": view, "question": VIEWS[view]["question"], "looks_like_this_if_wrong": VIEWS[view]["failure"], "n": ch.n, "stats": _strip_lists(ch.stats),
                      "caption": _plain(ch.caption), "config_hash": ch.config_hash, "notes": ch.notes, "events": len(evs), "tier": es["tier"],
                      "reading": "describe what the chart shows (shape, location, spread, where groups separate); the stats are the numbers behind it, each with its n"})

    def plot_views(self) -> dict:
        from ..plotting.views import CHOICES, VIEWS
        return clean({"views": {k: {"question": v["question"], "looks_like_this_if_wrong": v["failure"], "options": v["defaults"], "keys": list(v.get("keys") or ())} for k, v in VIEWS.items()},
                      "choices": CHOICES,
                      "expressions": "x and y are the expression language (list_indicators: functions and builtins); fwd(x, s) is allowed here (an event study), never in a strategy or indicator"})

    def event_chart(self, ticker: str, date: str, exprs: list | None = None, run_hash: str | None = None, session: str = "rth", step_s: float = 5.0, name: str = "") -> dict:
        """One event: price (last print and mid) with a run's entries and exits, and one panel per expression beneath it (shared time axis, no dual axes)."""
        import plotly.graph_objects as go
        from plotly.subplots import make_subplots
        from ..backtest.ctx import Ctx
        from ..backtest.engine import Settings
        from ..backtest.strategy import StrategyError
        from ..indicators._feed import DAY_MS
        tk, d = str(ticker or "").upper(), _need_date(date)
        if self.A.catalog.event(tk, d) is None:
            raise ToolError("unknown_event", f"{tk} {d} is not an event in the catalog", 404)
        exprs = list(exprs or [])
        if len(exprs) > 8:
            raise ToolError("bad_exprs", "at most 8 expressions (one panel each)")
        if session not in ("rth", "all", "pre", "post"):
            raise ToolError("bad_session", "session must be rth, all, pre or post")
        st = float(step_s)
        if not 1.0 <= st <= 60.0:
            raise ToolError("bad_step", "step_s must be between 1 and 60")
        A = self.A
        lag = float(Settings().signal_lag_ms)
        lay = A.multi.layout(tk, d)
        src = A.indicator_source(lay, 0.0, DAY_MS, 3, ())
        context = A.event_context(tk, d)
        ctx = Ctx(src.feed(None, lag, None, context), st, context)
        if not ctx.n:
            raise ToolError("empty_day", f"{tk} {d} has no data", 422)
        h = ctx.g / 3_600_000.0
        m = {"rth": (h >= 5.5) & (h < 12.0), "all": np.ones(ctx.n, bool), "pre": h < 5.5, "post": h >= 12.0}[session]
        g = ctx.g[m]
        import pandas as pd
        t0 = pd.Timestamp(f"{d} 04:00:00")
        at = lambda ms: t0 + pd.to_timedelta(np.asarray(ms, dtype=np.float64), unit="ms")      # axis ms -> Eastern wall-clock times (a real time axis)
        xs = at(g)
        f0 = src.feed(None, 0.0, None, context)
        price, mid = f0.trades.last("price", g), f0.quotes.last("mid", g, where="valid")
        rows = 1 + len(exprs)
        fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[2.2] + [1.0] * len(exprs),
                            subplot_titles=[f"{tk} {d}: last print and mid ($)"] + exprs)
        fig.add_trace(go.Scattergl(x=xs, y=price, name="last print", mode="lines", line={"width": 1.2, "color": "#d0d4da"}), 1, 1)
        fig.add_trace(go.Scattergl(x=xs, y=mid, name="mid", mode="lines", line={"width": 1, "color": "#5b8def", "dash": "dot"}), 1, 1)
        n_tr = 0
        if run_hash:
            from ..backtest import store
            rh = _need_run(run_hash)
            try:
                tr = store.load(rh)["trades"]
            except (KeyError, OSError):
                raise ToolError("unknown_run", f"no saved run '{rh}'", 404) from None
            tr = tr[(tr["ticker"] == tk) & (tr["date"] == d)] if len(tr) else tr
            n_tr = int(len(tr))
            if n_tr:
                win = tr["net_bp"].fillna(0) > 0
                fig.add_trace(go.Scatter(x=at(tr["entry_t"]), y=tr["entry_px"], mode="markers", name=f"entry (n={n_tr})",
                                         marker={"symbol": "triangle-up", "size": 11, "color": "#3fbf7f"}), 1, 1)
                ex = tr[tr["exit_t"].notna()]
                fig.add_trace(go.Scatter(x=at(ex["exit_t"]), y=ex["exit_px"], mode="markers", name="exit (green win / red loss)",
                                         marker={"symbol": "triangle-down", "size": 11, "color": ["#3fbf7f" if w else "#ef5b57" for w in win[tr["exit_t"].notna()]]},
                                         text=[f"{r:.0f} bp, {why}" for r, why in zip(ex["net_bp"], ex["exit_reason"])], hoverinfo="text+x+y"), 1, 1)
        stats = []
        for i, e in enumerate(exprs):
            try:
                v = ctx.value(str(e))[m]
            except StrategyError as ex:
                raise ToolError("bad_expr", f"{e}: {ex}", 422) from None
            fin = np.isfinite(v)
            stats.append({"expr": e, "n": int(v.size), "n_blank": int((~fin).sum())})
            fig.add_trace(go.Scattergl(x=xs, y=v, name=e, mode="lines", line={"width": 1.2}), i + 2, 1)
            fig.update_yaxes(title_text=f"n={int(fin.sum())}", row=i + 2, col=1)
        fig.update_xaxes(tickformat="%H:%M", title_text="Eastern time", row=rows, col=1)
        fig.update_layout(template="plotly_dark", height=380 + 190 * len(exprs), margin={"l": 60, "r": 20, "t": 40, "b": 40}, hovermode="x unified", showlegend=True)
        h_ = hashlib.sha1(json.dumps({"tk": tk, "d": d, "exprs": exprs, "run": run_hash, "s": session, "step": st, "lag": lag}).encode()).hexdigest()[:10]
        stem = re.sub(r"[^a-z0-9_]+", "_", (name or "").lower()).strip("_")[:60] or f"event_{tk}_{d}_{h_}"
        path = _charts_dir() / f"{stem}.html"
        cap = (f"{tk} {d}, session {session}, decision grid {st:g} s ({int(m.sum())} points), indicator values as a strategy sees them (as of each time minus the {lag:g} ms signal lag); "
               f"price and mid are the market (lag 0). Panels share the time axis; no dual axes. {('Trades from run ' + run_hash + f' (n={n_tr}).') if run_hash else ''} config {h_}.")
        from ..plotting.render import _write
        _write(fig, path, html.escape(cap))
        return clean({"file": str(path), "panels": 1 + len(exprs), "n_points": int(m.sum()), "n_trades": n_tr, "values": stats, "caption": cap, "config_hash": h_,
                      "terminal_url": f"{self.results_url('x')[:-len('/backtest#x')]}/#{d}/{tk}"})


def _strip_lists(v, n=40):
    """Long numeric lists (replicates, paths) are left out of what an agent reads."""
    if isinstance(v, dict):
        return {k: _strip_lists(x, n) for k, x in v.items()}
    if isinstance(v, list):
        if len(v) > n and all(isinstance(x, (int, float)) or x is None for x in v):
            return {"omitted": f"{len(v)} numbers"}
        return [_strip_lists(x, n) for x in v]
    return v
