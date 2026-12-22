"""The agent service: every operation an AI agent (Claude Code or any other) may perform on the Replay Terminal's backtester, as plain methods taking and returning JSON-able values.
The MCP server (mcp.py), the CLI (__main__.py) and the HTTP routes (routes.py) are thin transports over the SAME methods (tools.py lists them), so there is one set of rules for every way in.

It runs on the same machinery as the terminal: the strategy registry (backtest/__init__.py, with its load-time self-test), the engine (runner.run_event), the job registry (backtest/jobs.py) and the
saved runs (user/backtests/, which the results page and the strategy library read). A run an agent makes is an ordinary saved run, visible in the terminal.

Rules an agent cannot switch off here (they are checked in this file, whatever the terminal's own settings say):
  * 2025 is sealed (D40). Every date, list and filter is checked with show_sealed = False, even when the terminal shows 2025 to its user.
  * Full-tier runs (more than the dev sample / a short list) need, besides the engine's own gate (a dev run of the same configuration and an explicit freeze), the human switch
    RT_AGENT_FULL_TIER=1 in the environment of the process serving the agent. It is ON in .mcp.json and run_terminal.bat (Cooper, 2026-12-07): the agent judges when a full-tier run is
    necessary, by the protocol in AGENTS.md section 3.
  * A strategy is written to a staging file first, imported and self-tested there (replay equivalence, long only, ...), and only installed into strategies/ when it passes. A file that already
    exists is replaced only with overwrite=true, and the previous version is kept under user/agent/strategy_backups/.
  * The library's status, verdict, tags and notes are the human's. An agent adds dated log entries (prefixed "[agent]") and run notes, nothing else.
  * Long only (D5): the engine has no short side, so there is nothing to refuse.
  * Indicators, composites and models follow the same pattern (build.py): staged, checked (an indicator also on a real event), installed only when they pass; an agent replaces only what an
    agent wrote. Sweeps, grids, datasets and charts obey the same tiers as batches (analysis.py, build.py)."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import math
import os
import re
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..meta import SEALED_FROM

AGENT_TAG = "[agent]"
MAX_SOURCE = 200_000
MAX_WAIT_S = 600.0
_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RUN = re.compile(r"^[0-9a-f]{6,32}$")
RESULTS_URL = os.environ.get("RT_RESULTS_BASE", "http://127.0.0.1:8765")


class ToolError(Exception):
    """A refused or failed request: `code` is a stable short string an agent can branch on, `status` the HTTP status the HTTP transport answers with, `data` any detail worth returning."""

    def __init__(self, code: str, message: str, status: int = 400, data: dict | None = None):
        super().__init__(message)
        self.code, self.status, self.data = code, status, data or {}


# ---------------------------------------------------------------------- small helpers
def clock(ms) -> str | None:
    """ms on the chart axis (0 = 04:00 ET of the event day) -> 'HH:MM:SS.mmm' Eastern."""
    if ms is None or (isinstance(ms, float) and not math.isfinite(ms)):
        return None
    t = float(ms) + 4 * 3600 * 1000.0
    s, msec = divmod(int(round(t)), 1000)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}.{msec:03d}"


def clean(v):
    """JSON-safe: numpy scalars to Python, NaN / inf to None, recursively; long lists are cut (with a note) so a result stays readable in an agent's context."""
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        if len(v) > 60 and all(isinstance(x, (int, float, np.number)) or x is None for x in v):
            return {"omitted": f"{len(v)} numbers (a distribution kept on disk; the results page draws it)"}
        return [clean(x) for x in v]
    if isinstance(v, np.ndarray):
        return clean(v.tolist())
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return f if math.isfinite(f) else None
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        try:
            return clean(v.item())
        except (TypeError, ValueError):
            return str(v)
    try:
        import pandas as pd
        if v is pd.NaT:
            return None
    except ImportError:
        pass
    return v


def _need_date(date) -> str:
    d = str(date or "")
    if not _DATE.match(d):
        raise ToolError("bad_date", f"date must be YYYY-MM-DD (got {date!r})")
    if d >= SEALED_FROM:
        raise ToolError("sealed", f"{d}: 2025 is sealed (D40). Agents never read it; it is read once, by the human, after the whole book is frozen.", 403)
    return d


def _need_id(sid) -> str:
    s = str(sid or "")
    if not _ID.match(s):
        raise ToolError("bad_id", f"strategy id must be lower_snake_case, start with a letter, at most 40 characters (got {sid!r})")
    return s


def _need_run(rh) -> str:
    s = str(rh or "")
    if not _RUN.match(s):
        raise ToolError("bad_run_hash", f"a run hash is 6 to 32 hex characters (got {rh!r})")
    return s


TRADE_KEYS = ("i", "status", "entry_t", "entry_px", "exit_t", "exit_px", "mark_px", "exit_reason", "hold_s", "gross_bp", "net_bp", "net_stack_bp", "net_cents", "net_stack_cents", "pnl_usd",
              "mfe_bp", "mae_bp", "shares", "spans_halt", "crosses_session", "size_vs_ask", "ticker", "date", "first_seen")


def trade_view(t: dict) -> dict:
    """A trade as an agent reads it: the fields that matter, with entry / exit times also as Eastern clock strings."""
    out = {k: t.get(k) for k in TRADE_KEYS if k in t}
    for k in ("entry_t", "exit_t"):
        if out.get(k) is not None:
            out[k + "_et"] = clock(out[k])
    return clean(out)


def summary_view(s: dict) -> dict:
    """The summary without its bulky parts (bootstrap replicates, null distributions)."""
    s = dict(s or {})
    ctl = s.get("control")
    if isinstance(ctl, dict):
        s["control"] = {k: v for k, v in ctl.items() if not k.startswith("null_") or k == "null_mean" or k == "null_sd"}
    return clean(s)


# ---------------------------------------------------------------------- the service
class _Core:
    """One agent session's access to the backtester. `A` (the server's App) and `jobs` (its job registry) are given by the HTTP transport, so agent jobs and the terminal's share one queue;
    the MCP server and the CLI make their own, headless (no server needed), on first use."""

    def __init__(self, A=None, jobs=None, transport: str = "local"):
        self._A, self._jobs, self.transport = A, jobs, transport
        self._lock = threading.RLock()                                   # re-entrant: `jobs` builds `A` while holding it

    # ------------------------------------------------------------------ plumbing
    @property
    def A(self):
        with self._lock:
            if self._A is None:
                from ..plotting.load import Loader
                self._A = Loader().app                               # a headless App: the server's code paths, no server
                self._A.settings["show_sealed_2025"] = False          # an agent's own process never shows 2025 (D40), whatever the terminal's setting
        return self._A

    @property
    def jobs(self):
        with self._lock:
            if self._jobs is None:
                from ..backtest.jobs import Jobs
                self._jobs = Jobs(self.A)
        return self._jobs

    def _strategy(self, sid):
        from .. import backtest as B
        s = B.get(_need_id(sid))
        if s is None:
            msg = next((r["message"] for r in B.status() if r["id"] == sid), "")
            raise ToolError("unknown_strategy" if not msg else "strategy_not_offered",
                            f"strategy '{sid}' is not offered" + (f": {msg.splitlines()[0]}" if msg else " (no file defines it; list_strategies shows what exists)"), 404, {"message": msg})
        return s

    def _settings(self, strat, settings):
        from ..backtest.engine import Settings
        if settings is not None and not isinstance(settings, dict):
            raise ToolError("bad_settings", "settings must be an object")
        try:
            st = Settings.from_dict({**strat.settings, **(settings or {})})
        except (TypeError, ValueError) as e:
            raise ToolError("bad_settings", str(e)) from None
        bad = st.problems() if hasattr(st, "problems") else []
        if bad:
            raise ToolError("bad_settings", "; ".join(bad))
        return st

    def _params(self, strat, params):
        if params is not None and not isinstance(params, dict):
            raise ToolError("bad_params", "params must be an object")
        unknown = sorted(set(params or {}) - {q.key for q in strat.params})
        if unknown:
            raise ToolError("bad_params", f"unknown parameter(s) {unknown}; {strat.id} takes {[q.key for q in strat.params]}")
        try:
            return strat.resolve(params or {})
        except Exception as e:                                       # noqa: BLE001  (a Param's coercion error)
            raise ToolError("bad_params", str(e)) from None

    def _events(self, spec):
        """Resolve an event set with 2025 always sealed; returns the resolved set (tier, events, ...)."""
        from ..backtest import events as EV
        if spec is not None and not isinstance(spec, dict):
            raise ToolError("bad_events", "events must be an object: {kind: dev} | {kind: list, events: [TICKER:YYYY-MM-DD, ...]} | {kind: filter, ...}")
        try:
            return EV.resolve(spec or {"kind": "dev"}, self.A.catalog, False)
        except EV.Sealed as e:
            raise ToolError("sealed", f"{str(e).split(': 2025')[0]}: 2025 is sealed (D40). Agents never read it; it is read once, by the human, after the whole book is frozen.", 403) from None
        except (EV.EventSetError, ValueError, TypeError) as e:
            raise ToolError("bad_events", str(e)) from None

    @staticmethod
    def results_url(rh: str | None) -> str | None:
        return f"{RESULTS_URL}/backtest#{rh}" if rh else None

    # ------------------------------------------------------------------ reading: documentation, strategies, indicators, events
    def guide(self) -> dict:
        p = Path(__file__).resolve().parents[1] / "AGENTS.md"
        return {"markdown": p.read_text(encoding="utf-8") if p.is_file() else "(AGENTS.md is missing)", "path": "Terminal/replay_terminal/AGENTS.md"}

    def strategy_docs(self, examples: bool = False) -> dict:
        from ..backtest import docs
        d = docs.docs()
        if not examples:
            d["examples"] = [{k: v for k, v in e.items() if k != "code"} for e in d["examples"]]
            d["examples_note"] = "pass examples=true for the source code of every example (the template and each shipped strategy)"
        return clean(d)

    def list_strategies(self) -> dict:
        from .. import backtest as B
        sts = B.all_strategies()
        return clean({"strategies": [{**s.spec(), "doc": s.doc} for s in sts],
                      "not_offered": [{"file": r["file"], "id": r["id"], "message": r["message"]} for r in B.status() if not r["ok"]],
                      "note": "Only offered strategies can be run. A strategy is not offered when its file fails to import or its self-test fails; the message says why."})

    def get_strategy(self, strategy: str) -> dict:
        from .. import backtest as B
        from ..backtest import library as LIB, store
        sid = _need_id(strategy)
        s = B.get(sid)
        rec = LIB.get_strategy(sid)
        runs = [r for r in store.listing() if r["strategy"] == sid]
        out = {"id": sid, "offered": s is not None, "spec": s.spec() if s else None, "source": None, "file": None,
               "library": {k: rec.get(k) for k in ("status", "verdict", "tags", "notes")} | {"log": rec.get("entries", [])[:30]},
               "runs": [LIB.brief(r, s) | {"single": bool(r.get("single")), "results_url": self.results_url(r["hash"])} for r in runs[:20]], "n_runs": len(runs)}
        if s is not None:
            f = B.DIR / f"{s._file}.py"
            out["file"] = f"Terminal/replay_terminal/strategies/{f.name}"
            out["source"] = f.read_text(encoding="utf-8") if f.is_file() else None
        else:
            msg = next((r["message"] for r in B.status() if r["id"] == sid), "")
            if not msg and not runs and not rec.get("updated"):
                raise ToolError("unknown_strategy", f"no strategy '{sid}' (no file, no runs, no notes)", 404)
            out["message"] = msg
        return clean(out)

    def list_indicators(self, query: str = "", include_params: bool = True) -> dict:
        from .. import indicators as IND
        from ..indicators import _composite as CP
        from ..plotting import expr as X
        words = [w for w in str(query or "").lower().split() if w]
        rows = []
        for i in IND.all_indicators():
            sp = i.spec()
            hay = " ".join(str(sp.get(k) or "") for k in ("id", "name", "doc", "category", "unit")).lower()
            if words and not all(w in hay for w in words):
                continue
            row = {"id": sp["id"], "name": sp["name"], "category": sp.get("category"), "unit": sp.get("unit"), "doc": (sp.get("doc") or "").strip(),
                   "outputs": [o["key"] for o in sp.get("outputs") or []], "sessions_back": sp.get("sessions_back")}
            if include_params:
                row["params"] = [{k: q.get(k) for k in ("key", "label", "default", "kind", "min", "max", "options") if q.get(k) not in (None, [], "")} for q in sp.get("params") or []]
            rows.append(row)
        comps = [{"id": k, "definition": v} for k, v in CP.read().items()]
        if words:
            comps = [c for c in comps if all(w in (c["id"] + " " + str(c["definition"])).lower() for w in words)]
        return clean({"indicators": rows, "composites": comps,
                      "functions": {k: {"signature": v[0], "doc": v[2]} for k, v in X.FUNC_DOCS.items() if v[1]}, "builtins": list(X.BUILTINS),
                      "refused_in_strategies": sorted(X.HINDSIGHT),
                      "how_to_use": "In a strategy: ctx.value('expr') or ctx.ind(id, output=None, **params). Expressions: id, id.output, id{param=value}, builtins, + - * /, the functions listed; "
                                    "windows in seconds or ticks (500t). Try one on a real event with probe before writing a strategy around it.",
                      "errors": IND.errors()})

    def list_events(self, events: dict | None = None, limit: int = 100) -> dict:
        es = self._events(events)
        ev = es["events"]
        years: dict = {}
        for e in ev:
            years[e["date"][:4]] = years.get(e["date"][:4], 0) + 1
        lim = max(0, min(int(limit or 0), 1000))
        return clean({"kind": es["kind"], "tier": es["tier"], "n": len(ev), "n_tickers": len({e["ticker"] for e in ev}), "n_first_seen": sum(1 for e in ev if e["first_seen"]), "years": years,
                      "description": es["description"], "hash": es["hash"], "n_excluded": es["n_excluded"], "excluded": es["excluded"], "events": ev[:lim],
                      "tiers": "dev = every event is in the dev sample v3 (where all development runs); adhoc = an explicit list of up to 50 others (exploration); full = anything bigger or any filter "
                               "(a run needs a dev run of the same configuration and ack_frozen=true; the human's switch must be on: see full_tier_enabled, and the protocol in the guide)",
                      "full_tier_enabled": os.environ.get("RT_AGENT_FULL_TIER") == "1"})

    def probe(self, ticker: str, date: str, exprs: list, step_s: float = 5.0, session: str = "rth", points: int = 40, sessions_back: int = 1) -> dict:
        """Evaluate expressions on one real event exactly as a strategy would see them (same grid, same signal lag, same causality), and describe them: n, blanks, quantiles, a few points."""
        from ..backtest.ctx import Ctx
        from ..backtest.engine import Settings
        from ..backtest.strategy import StrategyError
        from ..indicators._feed import DAY_MS
        tk, d = str(ticker or "").upper(), _need_date(date)
        if not tk:
            raise ToolError("bad_ticker", "ticker required")
        if not isinstance(exprs, list) or not exprs or len(exprs) > 12:
            raise ToolError("bad_exprs", "exprs must be a list of 1 to 12 expressions")
        try:
            step = float(step_s)
        except (TypeError, ValueError):
            raise ToolError("bad_step", "step_s must be a number") from None
        if not 1.0 <= step <= 60.0:
            raise ToolError("bad_step", "step_s must be between 1 and 60 seconds")
        if session not in ("rth", "all", "pre", "post"):
            raise ToolError("bad_session", "session must be rth, all, pre or post")
        A = self.A
        if A.catalog.event(tk, d) is None:
            raise ToolError("unknown_event", f"{tk} {d} is not an event in the catalog (list_events shows events)", 404)
        lag = float(Settings().signal_lag_ms)
        lay = A.multi.layout(tk, d)
        src = A.indicator_source(lay, 0.0, DAY_MS, max(0, min(int(sessions_back), 3)), ())
        context = A.event_context(tk, d)
        ctx = Ctx(src.feed(None, lag, None, context), step, context)
        if not ctx.n:
            raise ToolError("empty_day", f"{tk} {d} has no data on the decision grid", 422)
        h = ctx.g / 3_600_000.0
        mask = {"rth": (h >= 5.5) & (h < 12.0), "all": np.ones(ctx.n, bool), "pre": h < 5.5, "post": h >= 12.0}[session]
        idx = np.flatnonzero(mask)
        pick = idx[np.unique(np.linspace(0, len(idx) - 1, min(max(int(points), 0), 200, len(idx))).round().astype(int))] if len(idx) and points else np.zeros(0, int)
        out = []
        for e in exprs:
            row = {"expr": str(e)}
            try:
                v = ctx.value(str(e))
            except StrategyError as ex:
                row["error"] = str(ex)
                out.append(row)
                continue
            w = v[mask]
            fin = w[np.isfinite(w)]
            row.update({"n": int(w.size), "n_blank": int(w.size - fin.size)})
            if fin.size:
                q = np.quantile(fin, [0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0])
                row["quantiles"] = dict(zip(("min", "p05", "p25", "p50", "p75", "p95", "max"), (float(x) for x in q)))
                row["mean"] = float(fin.mean())
                row["true_share"] = float((fin != 0).mean()) if set(np.unique(fin)) <= {0.0, 1.0} else None
            row["points"] = [[clock(ctx.g[i]), None if not np.isfinite(v[i]) else float(v[i])] for i in pick]
            out.append(row)
        return clean({"ticker": tk, "date": d, "session": session, "step_s": step, "signal_lag_ms": lag, "n_grid": ctx.n, "n_in_session": int(mask.sum()), "sessions": list(src.dates),
                      "context": {k: v for k, v in context.items() if k != "tau_ms"}, "values": out,
                      "note": "Values are what a strategy sees: each point is computed from data stamped at or before (decision time - signal lag). Blank = NaN (compares False in a strategy)."})

    # ------------------------------------------------------------------ writing strategies
    def strategy_template(self, strategy: str, name: str = "") -> dict:
        from ..backtest.__main__ import FILE
        sid = _need_id(strategy)
        return {"id": sid, "source": FILE.format(id=sid, name=name or sid.replace("_", " ").title()).replace('category="Mine"', 'category="Agent"'),
                "next": "edit signals(), then write_strategy(strategy, source). The file is self-tested before it is installed."}

    def write_strategy(self, strategy: str, source: str, overwrite: bool = False, log: str = "") -> dict:
        """Stage the source, import it, self-test it, and install it as strategies/<id>.py only if it passes. Nothing in strategies/ changes when it fails."""
        from .. import backtest as B
        from .. import config as C
        from ..backtest import library as LIB, selftest
        sid = _need_id(strategy)
        if not isinstance(source, str) or not source.strip():
            raise ToolError("bad_source", "source must be the full text of a Python file")
        if len(source) > MAX_SOURCE:
            raise ToolError("bad_source", f"source is limited to {MAX_SOURCE} characters")
        try:
            ast.parse(source)
        except SyntaxError as e:
            raise ToolError("syntax_error", f"line {e.lineno}: {e.msg}", 422, {"line": e.lineno, "text": (e.text or "").rstrip()}) from None
        target = B.DIR / f"{sid}.py"
        if target.exists() and not overwrite:
            raise ToolError("exists", f"strategies/{sid}.py already exists: pass overwrite=true to replace it (the previous version is backed up), or choose another id", 409)
        other = B.get(sid)
        if other is not None and other._file != sid:
            raise ToolError("duplicate_id", f"id '{sid}' is already defined in strategies/{other._file}.py; choose another id", 409)
        B.DIR.mkdir(parents=True, exist_ok=True)
        stage = B.DIR / f"_agent_stage_{sid}_{os.getpid()}_{threading.get_ident()}.py"   # a leading underscore: the registry never loads it
        modname = f"Terminal.replay_terminal.strategies._agent_stage_{sid}"
        problems: list[str] = []
        info: dict = {}
        try:
            stage.write_text(source, encoding="utf-8")
            try:
                spec = importlib.util.spec_from_file_location(modname, stage)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
            except Exception as e:                                       # noqa: BLE001  (the agent's code may raise anything on import)
                import traceback
                raise ToolError("import_error", f"{type(e).__name__}: {e}", 422, {"traceback": traceback.format_exc(limit=4)}) from None
            found = B._collect(mod)
            if len(found) != 1:
                raise ToolError("not_one_strategy", f"the file must define exactly one strategy (found {len(found)}): decorate one signals(ctx, p) with @strategy(id=\"{sid}\", ...)", 422)
            s = found[0]
            if s.id != sid:
                raise ToolError("id_mismatch", f"the file defines id '{s.id}' but was written as '{sid}': the file name and the id must match", 422)
            s._file, s.version, s.source_sha = sid, 0, hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]
            problems = s.problems()
            if not problems:
                problems, info = selftest.check(s)
        finally:
            sys.modules.pop(modname, None)
            try:
                stage.unlink()
            except OSError:
                pass
        if problems:
            raise ToolError("selftest_failed", "the strategy did not pass its checks; nothing was installed", 422, {"problems": problems})
        backup = None
        if target.exists():
            bdir = C.USER_DIR / "agent" / "strategy_backups"
            bdir.mkdir(parents=True, exist_ok=True)
            backup = bdir / f"{sid}.{time.strftime('%Y%m%d-%H%M%S')}.py"
            backup.write_bytes(target.read_bytes())
        tmp = B.DIR / f"_agent_install_{sid}_{os.getpid()}.tmp"
        tmp.write_text(source, encoding="utf-8")
        os.replace(tmp, target)
        installed = B.get(sid)                                           # the registry loads it (and self-tests it again, as it does every file)
        if installed is None:
            msg = next((r["message"] for r in B.status() if r["id"] == sid or r["file"] == sid), "")
            raise ToolError("not_offered_after_install", f"the file was installed but the registry does not offer it: {msg.splitlines()[0] if msg else 'unknown reason'}", 500, {"message": msg})
        note = f"{AGENT_TAG} {'replaced' if backup else 'wrote'} strategies/{sid}.py (source {installed.source_sha})" + (f": {log.strip()}" if log and log.strip() else "")
        try:
            LIB.add_entry(sid, note[:LIB.MAX_ENTRY])
        except LIB.LibraryError:
            pass
        return clean({"installed": True, "id": sid, "file": f"Terminal/replay_terminal/strategies/{sid}.py", "sha": installed.source_sha, "spec": installed.spec(),
                      "selftest": {"trades_on_synthetic_tape": info.get("trades"), "ms": info.get("ms")},
                      "backup": str(backup.relative_to(C.USER_DIR.parent)) if backup else None, "library_log": note})

    def check_strategy(self, strategy: str) -> dict:
        from ..backtest import selftest
        s = self._strategy(strategy)
        fails, info = selftest.check(s)
        return clean({"id": s.id, "passed": not fails, "problems": fails, "trades_on_synthetic_tape": info.get("trades"), "ms": info.get("ms"),
                      "what_is_checked": "determinism, empty days, replay equivalence (trades on a tape cut at a clock equal the full run's, at two lags, with and without halts), long only"})

    # ------------------------------------------------------------------ running
    def run_event(self, strategy: str, ticker: str, date: str, params: dict | None = None, settings: dict | None = None, clock_ms: float | None = None, trades_limit: int = 50) -> dict:
        from ..backtest import metrics
        from ..backtest.runner import run_event
        from ..indicators._feed import DAY_MS
        s = self._strategy(strategy)
        tk, d = str(ticker or "").upper(), _need_date(date)
        if not tk:
            raise ToolError("bad_ticker", "ticker required")
        st = self._settings(s, settings)
        p = self._params(s, params)
        A = self.A
        if A.catalog.event(tk, d) is None:
            raise ToolError("unknown_event", f"{tk} {d} is not an event in the catalog (list_events shows events)", 404)
        pl = self.jobs.single_prepare(s, p, st, tk, d) if clock_ms is None else None
        from ..backtest import store
        cached = bool(pl is not None and store.exists(pl["run_hash"]))
        if cached:
            sv = store.load(pl["run_hash"])
            trades = [{k: v for k, v in row.items()} for row in sv["trades"].to_dict("records")]
            summ, diag, n_grid, ms = metrics.with_execution(sv["summary"], sv["trades"]), {}, int(sv["events"].iloc[0]["n_grid"]), float(sv["events"].iloc[0]["compute_ms"])
        else:
            from ..backtest import moon_md_sessions as _MS
            try:
                if _MS.uses(st):                                         # a later session / an overnight hold
                    r = _MS.run(A, s, tk, d, p, st, {"ticker": tk, "date": d}, None, None if clock_ms is None else float(clock_ms))
                else:
                    lay = A.multi.layout(tk, d)
                    hi = DAY_MS if clock_ms is None else min(DAY_MS, float(clock_ms))
                    src = A.indicator_source(lay, 0.0, hi, s.sessions_back, ())
                    r = run_event(src, s, p, st, context=A.event_context(tk, d), clock_ms=None if clock_ms is None else float(clock_ms), meta={"ticker": tk, "date": d})
            except Exception as e:                                       # noqa: BLE001  (a strategy may raise anything: say where)
                raise ToolError("strategy_error", _where(e), 422) from None
            trades, diag, n_grid, ms = r["trades"], r["diag"], r["n_grid"], r["compute_ms"]
            tf = metrics.to_frame(trades, {"ticker": tk, "date": d})
            summ = metrics.summarize(tf, reps=500)
            summ["execution"] = metrics.execution(tf, diag)
            if pl is not None:
                try:
                    self.jobs.single_save(pl, r, ms / 1000.0)
                except Exception:                                        # noqa: BLE001  (a run that cannot be filed is still returned)
                    pl = None
        lim = max(0, min(int(trades_limit or 0), 500))
        rh = pl["run_hash"] if pl is not None else None
        return clean({"strategy": s.id, "sha": s.source_sha, "ticker": tk, "date": d, "params": p, "settings": asdict(st.resolved()), "clock_ms": clock_ms, "clock_et": clock(clock_ms),
                      "n_grid": n_grid, "compute_ms": ms, "skipped": diag, "summary": summary_view(summ), "n_trades": len(trades), "trades": [trade_view(t) for t in trades[:lim]],
                      "trades_shown": min(lim, len(trades)), "run_hash": rh, "cached": cached, "results_url": self.results_url(rh),
                      "note": "One event is an anecdote, not evidence: batch-run the dev sample (start_batch) before concluding anything. Net bp crosses the spread; depth and queue are not modelled (D11)."})

    def start_batch(self, strategy: str, params: dict | None = None, settings: dict | None = None, events: dict | None = None, label: str = "", control_reps: int = 0,
                    workers: int | None = None, ack_frozen: bool = False, wait_s: float = 0.0) -> dict:
        from ..backtest.jobs import JobError
        s = self._strategy(strategy)
        st = self._settings(s, settings)
        p = self._params(s, params)
        es = self._events(events)                                       # sealed and malformed sets are refused here, before the engine's own checks
        if es["tier"] == "full" and os.environ.get("RT_AGENT_FULL_TIER") != "1":
            raise ToolError("full_tier_human_only", "This event set is FULL tier. Full-tier runs need a reviewed dev-sample run and a frozen, committed configuration (CLAUDE.md two-tier rule), "
                                                    "and agents may start one only when the human has set RT_AGENT_FULL_TIER=1 for the process serving them. Run the dev sample ({kind: dev}) "
                                                    "and ask the human.", 403, {"tier": "full", "n_events": len(es["events"])})
        try:
            cr = int(control_reps or 0)
        except (TypeError, ValueError):
            raise ToolError("bad_control", "control_reps must be an integer (0 = off, 10..1000)") from None
        lab = f"{AGENT_TAG} {str(label or '').strip()}".strip()[:120]
        try:
            job = self.jobs.start(s, p, st, events or {"kind": "dev"}, bool(ack_frozen), workers, lab, False, cr)
        except JobError as e:
            raise ToolError(e.code, str(e), e.status) from None
        out = self._job_view(job)
        if wait_s and float(wait_s) > 0:
            return self.job_status(job.id, wait_s)
        return out

    def _job_view(self, job) -> dict:
        v = job.public()
        v["results_url"] = self.results_url(v["run_hash"]) if v["status"] == "done" else None
        v["poll"] = "job_status(job_id, wait_s) returns when the job ends or wait_s passes (max 600 s)" if v["status"] in ("queued", "running") else None
        if v["status"] == "done":
            try:
                v["run"] = self.get_run(v["run_hash"], events_limit=0)
            except ToolError:
                pass
        return clean(v)

    def job_status(self, job_id: str, wait_s: float = 0.0) -> dict:
        job = self.jobs.get(str(job_id or ""))
        if job is None:
            raise ToolError("unknown_job", f"no job '{job_id}' in this session (jobs live in the process that started them; saved runs outlive them: list_runs)", 404)
        t_end = time.time() + max(0.0, min(float(wait_s or 0.0), MAX_WAIT_S))
        while job.status in ("queued", "running") and time.time() < t_end:
            time.sleep(0.25)
        return self._job_view(job)

    def cancel_job(self, job_id: str) -> dict:
        job = self.jobs.cancel(str(job_id or ""))
        if job is None:
            raise ToolError("unknown_job", f"no job '{job_id}' in this session", 404)
        return self._job_view(job)

    def list_jobs(self) -> dict:
        return clean({"jobs": self.jobs.listing()})

    # ------------------------------------------------------------------ results
    def list_runs(self, strategy: str | None = None, limit: int = 20, include_single: bool = False) -> dict:
        from ..backtest import library as LIB, store
        rows = store.listing()
        if strategy:
            rows = [r for r in rows if r["strategy"] == strategy]
        if not include_single:
            rows = [r for r in rows if not r.get("single")]
        lim = max(1, min(int(limit or 20), 200))
        notes = LIB.load()["runs"]
        from .. import backtest as B
        loaded = {sid: B.get(sid) for sid in {r["strategy"] for r in rows[:lim]} if sid and _ID.match(sid)}     # so `current` says whether today's file made the run
        out = [{**LIB.brief(r, loaded.get(r["strategy"])), "strategy": r["strategy"], "events_desc": r.get("events_desc"), "single": bool(r.get("single")), "params": r.get("params"),
                "note": (notes.get(r["hash"]) or {}).get("note", ""), "results_url": self.results_url(r["hash"])} for r in rows[:lim]]
        return clean({"n": len(rows), "runs": out, "order": "newest first"})

    def get_run(self, run_hash: str, events_limit: int = 60) -> dict:
        from ..backtest import library as LIB, metrics, store
        rh = _need_run(run_hash)
        try:
            r = store.load(rh)
        except (KeyError, OSError):
            raise ToolError("unknown_run", f"no saved run '{rh}'", 404) from None
        c, ev = r["config"], r["events"]
        keep = ("run_hash", "config_hash", "strategy", "strategy_name", "sha", "params", "settings", "engine", "tier", "events_kind", "events_desc", "n_events", "n_excluded", "label",
                "control", "exclude_halts", "created", "elapsed_s", "single", "cost_stack", "ack_frozen")
        cols = [k for k in ("ticker", "date", "ok", "error", "n_trades", "mean_net_bp", "pnl_usd", "first_seen", "momentum_pct") if k in ev.columns]
        lim = max(0, min(int(events_limit or 0), 1000))
        failed = ev[~ev["ok"].astype(bool)] if "ok" in ev.columns else ev.iloc[0:0]
        return clean({"config": {k: c.get(k) for k in keep if k in c}, "summary": summary_view(metrics.with_execution(r["summary"], r["trades"])), "n_trades": int(len(r["trades"])),
                      "events": ev[cols].to_dict("records")[:lim], "events_shown": min(lim, len(ev)), "failed_events": failed[cols].to_dict("records")[:20],
                      "note": (LIB.load()["runs"].get(rh) or {}).get("note", ""), "results_url": self.results_url(rh),
                      "reading": "n is closed trades; intervals resample by ticker (D38); net bp crosses the spread with no depth or queue model, so costs are a lower bound (D11). "
                                 "summary.splits holds year / first_seen / segment slices, each with its n. Dev-sample runs are exploration, not evidence."})

    def get_trades(self, run_hash: str, offset: int = 0, limit: int = 100, ticker: str | None = None, date: str | None = None) -> dict:
        from ..backtest import store
        rh = _need_run(run_hash)
        try:
            t = store.load(rh)["trades"]
        except (KeyError, OSError):
            raise ToolError("unknown_run", f"no saved run '{rh}'", 404) from None
        if ticker:
            t = t[t["ticker"] == str(ticker).upper()]
        if date:
            t = t[t["date"] == str(date)]
        off, lim = max(0, int(offset or 0)), max(1, min(int(limit or 100), 500))
        return clean({"n": int(len(t)), "offset": off, "trades": [trade_view(x) for x in t.iloc[off:off + lim].to_dict("records")]})

    def library(self) -> dict:
        from ..backtest import library as LIB
        d = LIB.overview()
        rows = [{k: s.get(k) for k in ("id", "name", "category", "offered", "status", "verdict", "tags", "n_runs", "n_single", "n_entries")} | {"newest_run": (s.get("recent") or {}).get("any"),
                "last_tried": (s.get("recent") or {}).get("last_tried")} for s in d["strategies"]]
        return clean({"strategies": rows, "errors": d["errors"],
                      "reading": "newest_run is each strategy's NEWEST saved batch run (any tier), never its best: the rows differ in events and parameters and are a record of what was tried, not a ranking. "
                                 "status / verdict / tags are the human's."})

    def record_note(self, strategy: str, entry: str = "", run_hash: str | None = None, run_note: str = "") -> dict:
        """Add a dated log entry to a strategy in the library, and/or a note on one saved run. Entries are prefixed '[agent]'. Status, verdict, tags and free notes are the human's: not settable here."""
        from ..backtest import library as LIB, store
        sid = _need_id(strategy)
        out: dict = {"strategy": sid}
        if not (entry and str(entry).strip()) and not (run_note and str(run_note).strip()):
            raise ToolError("nothing_to_record", "give entry (a dated log line on the strategy) and/or run_hash + run_note")
        try:
            if entry and str(entry).strip():
                rec = LIB.add_entry(sid, f"{AGENT_TAG} {str(entry).strip()}"[:LIB.MAX_ENTRY])
                out["entry"] = rec["entries"][0]
            if run_note and str(run_note).strip():
                rh = _need_run(run_hash)
                if not store.exists(rh):
                    raise ToolError("unknown_run", f"no saved run '{rh}'", 404)
                old = (LIB.load()["runs"].get(rh) or {}).get("note", "")
                text = f"{AGENT_TAG} {str(run_note).strip()}"
                out["run"] = LIB.set_run(rh, note=(f"{old}\n{text}" if old else text)[:LIB.MAX_RUN_NOTE])      # appended: a human's note on the run is never replaced
                out["run_hash"] = rh
        except LIB.LibraryError as e:
            raise ToolError("library_refused", str(e)) from None
        return clean(out)

    def record_thought(self, kind: str, text: str) -> dict:
        """Say what the agent is thinking, as it works. Append-only; it shows on the Agent runs page beside the step it was said at."""
        from . import thinking
        try:
            d = thinking.record(kind, text)
        except thinking.ThoughtError as e:
            raise ToolError("thought_refused", str(e)) from None
        return clean({"recorded": d["id"], "kind": d["kind"]})

    def findings(self, id: str = "", query: str = "", status: str = "", tag: str = "", limit: int = 50) -> dict:
        """The findings library (tracked files in findings/): one finding in full, or a newest-first list. Nothing in it is closed."""
        from ..backtest import findings as F
        try:
            if id:
                return clean({"finding": F.get(str(id)), "reading": F_READING})
            rows = [F.row(d) for d in F.search(query, status, tag, limit)]
        except F.FindingError as e:
            raise ToolError("findings_refused", str(e)) from None
        return clean({"n": len(rows), "n_total": len(F.all_findings()), "findings": rows, "reading": F_READING})

    def record_finding(self, id: str = "", title: str = "", kind: str = "study", looked_at: str = "", data: str = "", found: str = "", status: str = "", not_tried: str = "",
                       evidence=None, strategies=None, tags=None, note: str = "") -> dict:
        """Create a finding (no id) or amend one (id + note). Findings are plain, tracked, append-only files; the agent cannot delete one."""
        from ..backtest import findings as F
        try:
            if id:
                d = F.amend(str(id), text=note, status=status or None, evidence=evidence, not_tried=not_tried, author="agent")
                return clean({"amended": d["id"], "status": d["status"], "n_updates": len(d["updates"]), "path": f"Terminal/replay_terminal/findings/{d['id']}.json"})
            d = F.record(title=title, looked_at=looked_at, found=found, status=status, kind=kind, data=data, not_tried=not_tried, evidence=evidence, strategies=strategies, tags=tags,
                         author="agent")
        except F.FindingError as e:
            raise ToolError("findings_refused", str(e)) from None
        return clean({"created": d["id"], "status": d["status"], "path": f"Terminal/replay_terminal/findings/{d['id']}.json",
                      "next": "a new tracked file: commit it by named path; amend it with record_finding(id=..., note=...) as more is learned"})


F_READING = ("newest first, never best first. status 'not_supported_here' means the tested approach did not show an effect that survives costs and controls on that data and period; "
             "it says nothing about other approaches, data or years. 'not_tried' is the list of open doors. Nothing here is closed.")


def _where(e: Exception) -> str:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    mine = [f for f in tb if "strategies" in f.filename.replace("\\", "/")]
    at = f" (at {mine[-1].filename.replace(chr(92), '/').split('/')[-1]}:{mine[-1].lineno})" if mine else ""
    return f"{type(e).__name__}: {e}{at}"


from .analysis import AnalysisMixin  # noqa: E402  (the mixins import the helpers above)
from .build import BuildMixin  # noqa: E402


class Service(BuildMixin, AnalysisMixin, _Core):
    """Every agent tool (tools.py lists them): reading and running (this file), building indicators / composites / datasets / models (build.py), sweeps, grids, walk-forward,
    robustness and charts (analysis.py)."""
