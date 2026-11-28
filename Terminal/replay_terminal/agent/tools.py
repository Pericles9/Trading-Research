"""The agent tools: name, description (what the agent reads to decide when to call it), JSON Schema of the arguments, and the Service method behind it. The MCP server, the CLI and the HTTP
routes all serve THIS list, and AGENTS.md documents it (a test checks every tool is documented there)."""
from __future__ import annotations

import inspect

from .service import Service, ToolError

S, I, N, B, O, A = ({"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}, {"type": "object"}, {"type": "array"})


def _d(base: dict, doc: str, **kw) -> dict:
    return {**base, "description": doc, **kw}


EVENTS = _d(O, "The event set. {kind: 'dev'} = the dev sample v3 (50 events; where all development runs). {kind: 'list', events: ['TICKER:YYYY-MM-DD', ...]} = an explicit list "
               "(up to 50 not in the dev sample = 'adhoc' tier). {kind: 'filter', date_from, date_to, min_momentum, max_momentum, segments, coverage, exclude_eth_dominant, sample, seed} = "
               "FULL tier (human only). 2025 is always refused (D40).")
PARAMS = _d(O, "The strategy's parameters by key (see list_strategies / get_strategy); missing keys take their defaults.")
SETTINGS = _d(O, "Engine settings overriding the strategy's own: step_s (1-60), signal_lag_ms, order_latency_ms, fill_model (touch | next_print | eff_spread), session (rth | all | pre | post), "
                 "max_stale_ms, eff_window_s. strategy_docs lists them with their defaults.")
STRAT = _d(S, "Strategy id (lower_snake_case).")
RUN = _d(S, "A saved run's hash (from start_batch / job_status / list_runs).")


def _schema(props: dict, required: tuple = ()) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = [
    ("guide", "Read this first. The agent guide (AGENTS.md): what this system is, the standing research rules (long only, 2025 sealed, dev sample first, costs in bp and cents, "
              "ticker-clustered uncertainty), the workflow for building and backtesting a strategy, and every tool.", _schema({})),
    ("strategy_docs", "The strategy contract, generated from the code: how a strategy file is written (signals(ctx, p) -> Plan), the ctx API, Plan / Exits / Size fields, engine settings with "
                      "defaults, fill models, the cost stack of record, and how a trade is simulated. examples=true adds the full source of the template and every shipped strategy.",
     _schema({"examples": _d(B, "Include example source code (long).", default=False)})),
    ("list_strategies", "Every strategy that is offered (id, name, category, parameters with defaults and ranges, engine settings, source sha) and every file that is NOT offered with the reason "
                        "(import error, failed self-test, duplicate id).", _schema({})),
    ("get_strategy", "One strategy: its spec, its full source code, the human's library notes and dated log for it, and its newest saved runs.", _schema({"strategy": STRAT}, ("strategy",))),
    ("list_indicators", "The building blocks for signals: every indicator (id, outputs, parameters, unit, doc), the user's composite indicators, the causal expression functions and builtins a "
                        "strategy may use, and the functions it may not (they read the future). query filters by words.",
     _schema({"query": _d(S, "Words that must all appear (id, name, doc, category)."), "include_params": _d(B, "Include each indicator's parameters.", default=True)})),
    ("list_events", "Resolve an event set without running anything: its tier (dev / adhoc / full), count, tickers, first-seen count, years, and the events (ticker, date, momentum_pct, segment, "
                    "first_seen). Use it to pick events to probe or run.", _schema({"events": EVENTS, "limit": _d(I, "Events to list (0-1000).", default=100)})),
    ("probe", "Evaluate up to 12 expressions on one real event exactly as a strategy would see them (same decision grid, same signal lag, causal), and describe each: n, blanks, quantiles, mean, "
              "a few time-stamped points. Use it to choose thresholds before writing a strategy, and to check an expression parses.",
     _schema({"ticker": S, "date": _d(S, "YYYY-MM-DD (not 2025)."), "exprs": _d(A, "Expressions, e.g. 'rz(trades_per_min, 900)', 'spread_bps', 'price'.", items=S),
              "step_s": _d(N, "Decision grid step, 1-60 s.", default=5), "session": _d(S, "Which part of the day to describe.", enum=["rth", "all", "pre", "post"], default="rth"),
              "points": _d(I, "Time-stamped points to return per expression (0-200).", default=40),
              "sessions_back": _d(I, "Earlier sessions to load for indicators with baselines (0-3).", default=1)}, ("ticker", "date", "exprs"))),
    ("strategy_template", "A working starting file for a new strategy id (category 'Agent'). Edit signals() and pass the whole text to write_strategy.",
     _schema({"strategy": STRAT, "name": _d(S, "Display name.")}, ("strategy",))),
    ("write_strategy", "Install a strategy file as Terminal/replay_terminal/strategies/<strategy>.py. The source is staged, imported and self-tested FIRST (determinism, empty days, replay "
                       "equivalence = no look-ahead, long only); only a passing file is installed, otherwise nothing changes and the problems are returned. Replacing an existing file needs "
                       "overwrite=true (the old one is backed up). Adds an '[agent]' entry to the strategy's library log.",
     _schema({"strategy": STRAT, "source": _d(S, "The complete Python file. It must define exactly one strategy whose id equals `strategy`."),
              "overwrite": _d(B, "Replace an existing file (backed up first).", default=False), "log": _d(S, "One line for the library log: what this version changes and why.")},
             ("strategy", "source"))),
    ("check_strategy", "Re-run an offered strategy's self-test verbosely (passed, problems, trades on the synthetic tape).", _schema({"strategy": STRAT}, ("strategy",))),
    ("run_event", "Run a strategy on ONE real event (full day, or as of a Replay clock). Returns the trades (entry / exit with Eastern times, net bp and cents, gross, stack of record, P&L, "
                  "MFE / MAE, exit reason), what was skipped and why, and a summary. A full-day run is saved (it appears in the terminal) and reused if asked again.",
     _schema({"strategy": STRAT, "ticker": S, "date": _d(S, "YYYY-MM-DD (not 2025)."), "params": PARAMS, "settings": SETTINGS,
              "clock_ms": _d(N, "Replay cut: ms after 04:00 ET of the event day (e.g. 21600000 = 10:00). Omit for the full day. Not saved."),
              "trades_limit": _d(I, "Trades to return (0-500).", default=50)}, ("strategy", "ticker", "date"))),
    ("start_batch", "Run a strategy on an event set (default: the dev sample) as a saved run, in background worker processes. Returns a job; poll job_status. The run hash names the exact "
                    "configuration, so asking again for the same run returns the saved one. control_reps (10-1000) adds the random-entry control (the negative control). FULL tier is refused "
                    "unless the human set RT_AGENT_FULL_TIER=1, and also needs a dev run of the same configuration and ack_frozen=true.",
     _schema({"strategy": STRAT, "params": PARAMS, "settings": SETTINGS, "events": EVENTS, "label": _d(S, "A short label (prefixed '[agent]'); not part of the hash."),
              "control_reps": _d(I, "Random-entry control replicates: 0 = off, 10-1000.", default=0), "workers": _d(I, "Worker processes (0 = in this process; default up to 4)."),
              "ack_frozen": _d(B, "Full tier only: the configuration is frozen and committed.", default=False),
              "wait_s": _d(N, "Wait up to this many seconds (max 600) before returning.", default=0)}, ("strategy",))),
    ("job_status", "A batch job's progress (done / total, trades, errors, ETA); with wait_s, blocks until the job ends or wait_s passes (max 600). A finished job includes its run summary.",
     _schema({"job_id": S, "wait_s": _d(N, "Seconds to wait for the job to end (0-600).", default=0)}, ("job_id",))),
    ("cancel_job", "Cancel a queued or running job. Finished events are kept; starting the same run again continues from them.", _schema({"job_id": S}, ("job_id",))),
    ("list_jobs", "The jobs of this session (or of the terminal server, over HTTP), newest first.", _schema({})),
    ("list_runs", "Saved runs, newest first (never best first): hash, tier, events, n trades, mean net bp and cents, ticker-clustered interval, median, win share, stack of record, P&L, the "
                  "parameters that differ from the defaults, notes.",
     _schema({"strategy": _d(S, "Only this strategy."), "limit": _d(I, "1-200.", default=20), "include_single": _d(B, "Include one-event runs.", default=False)})),
    ("get_run", "One saved run: its configuration, the full summary (distributions of net bp / cents / gross / stack, win rate with its interval, profit factor, by exit reason, drawdown, "
                "splits by year / first-seen / segment each with n, the random-entry control when run), the per-event table and failed events.",
     _schema({"run_hash": RUN, "events_limit": _d(I, "Per-event rows to return (0-1000).", default=60)}, ("run_hash",))),
    ("get_trades", "A saved run's trades, paged and optionally filtered to one ticker / date.",
     _schema({"run_hash": RUN, "offset": _d(I, "", default=0), "limit": _d(I, "1-500.", default=100), "ticker": S, "date": S}, ("run_hash",))),
    ("library", "The strategy library: every strategy with the human's status / verdict / tags, run counts, last tried, and its newest saved run. Check it before starting something: it may "
                "have been tried.", _schema({})),
    ("record_note", "Record what you tried and what you saw: a dated log entry on a strategy (prefixed '[agent]') and/or a note appended to one saved run. Status, verdict, tags and the "
                    "free notes are the human's and cannot be set here.",
     _schema({"strategy": STRAT, "entry": _d(S, "The log line."), "run_hash": RUN, "run_note": _d(S, "A note for that run (appended, never replacing the human's).")}, ("strategy",))),
]

NAMES = [t[0] for t in TOOLS]
_BY = {t[0]: t for t in TOOLS}


def specs() -> list[dict]:
    """[{name, description, inputSchema}] (the MCP tools/list shape)."""
    return [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS]


_PY = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}


def validate(name: str, args) -> dict:
    """Check the arguments against the tool's schema (types, required, enum, unknown keys). Returns them with defaults filled in. Raises ToolError."""
    if name not in _BY:
        raise ToolError("unknown_tool", f"no tool '{name}' (tools: {', '.join(NAMES)})", 404)
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("bad_arguments", "arguments must be an object")
    sc = _BY[name][2]
    props = sc["properties"]
    unknown = sorted(set(args) - set(props))
    if unknown:
        raise ToolError("bad_arguments", f"{name}: unknown argument(s) {unknown}; it takes {sorted(props)}")
    missing = [k for k in sc["required"] if args.get(k) in (None, "")]
    if missing:
        raise ToolError("bad_arguments", f"{name}: missing required argument(s) {missing}")
    out = {}
    for k, p in props.items():
        if k not in args or args[k] is None:
            if "default" in p:
                out[k] = p["default"]
            continue
        v, t = args[k], p.get("type")
        if t and not isinstance(v, _PY[t]) or (t in ("integer", "number") and isinstance(v, bool)):
            if t == "integer" and isinstance(v, float) and v.is_integer():
                v = int(v)
            elif t in ("integer", "number") and isinstance(v, str):
                try:
                    v = int(v) if t == "integer" else float(v)
                except ValueError:
                    raise ToolError("bad_arguments", f"{name}: {k} must be {t}") from None
            else:
                raise ToolError("bad_arguments", f"{name}: {k} must be {t} (got {type(v).__name__})")
        if "enum" in p and v not in p["enum"]:
            raise ToolError("bad_arguments", f"{name}: {k} must be one of {p['enum']}")
        if t == "array" and p.get("items", {}).get("type") == "string" and not all(isinstance(x, str) for x in v):
            raise ToolError("bad_arguments", f"{name}: {k} must be a list of strings")
        out[k] = v
    return out


def call(svc: Service, name: str, args=None) -> dict:
    """Validate and run one tool. Returns the tool's result (a dict). Raises ToolError for a refusal or a bad request; anything else is a bug and propagates."""
    a = validate(name, args)
    fn = getattr(svc, name)
    ok = set(inspect.signature(fn).parameters)
    return fn(**{k: v for k, v in a.items() if k in ok})


def error_view(e: ToolError) -> dict:
    return {"error": e.code, "detail": str(e), **({"data": e.data} if e.data else {})}


__all__ = ["TOOLS", "NAMES", "specs", "validate", "call", "error_view", "Service", "ToolError"]
