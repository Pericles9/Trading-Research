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
               "FULL tier (any number of pre-2025 events; follow the full-tier protocol in the guide). A list or filter with include_dropped: true also admits the common-stock days in_scope leaves out (the most extreme squeezes). 2025 is always refused (D40).")
PARAMS = _d(O, "The strategy's parameters by key (see list_strategies / get_strategy); missing keys take their defaults.")
SETTINGS = _d(O, "Engine settings overriding the strategy's own: step_s (1-60), signal_lag_ms, order_latency_ms, fill_model (touch | next_print | eff_spread; marketable orders), session (rth | all | pre | post), "
                 "max_stale_ms, eff_window_s, limit_fill (through | queue | touch; resting orders: Plan.limit, Exits.take_*), fees (none | retail | retail_high). strategy_docs lists them with their defaults.")
STRAT = _d(S, "Strategy id (lower_snake_case).")
RUN = _d(S, "A saved run's hash (from start_batch / job_status / list_runs).")


def _schema(props: dict, required: tuple = ()) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = [
    ("guide", "Read this first. The agent guide (AGENTS.md): what this system is, the standing research rules (2025 sealed, no look-ahead, pay the costs, costs in bp and cents, "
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
                       "equivalence = no look-ahead); only a passing file is installed, otherwise nothing changes and the problems are returned. Replacing an existing file needs "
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
                    "configuration, so asking again for the same run returns the saved one. control_reps (10-1000) adds the random-entry control (the negative control). FULL tier needs "
                    "the human's switch RT_AGENT_FULL_TIER=1 (list_events says whether it is on).",
     _schema({"strategy": STRAT, "params": PARAMS, "settings": SETTINGS, "events": EVENTS, "label": _d(S, "A short label (prefixed '[agent]'); not part of the hash."),
              "control_reps": _d(I, "Random-entry control replicates: 0 = off, 10-1000.", default=0), "workers": _d(I, "Worker processes (0 = in this process; default up to 4)."),
              "ack_frozen": _d(B, "Marks a confirmation run: the configuration was fixed and committed before it.", default=False),
              "wait_s": _d(N, "Wait up to this many seconds (max 600) before returning.", default=0)}, ("strategy",))),
    ("job_status", "A batch job's progress (done / total, trades, errors, ETA); with wait_s, blocks until the job ends or wait_s passes (max 600). A finished job includes its run summary.",
     _schema({"job_id": S, "wait_s": _d(N, "Seconds to wait for the job to end (0-600).", default=0)}, ("job_id",))),
    ("cancel_job", "Cancel a queued or running job. Finished events are kept; starting the same run again continues from them.", _schema({"job_id": S}, ("job_id",))),
    ("list_jobs", "The jobs of this session (or of the terminal server, over HTTP), newest first.", _schema({})),
    ("list_runs", "Saved runs, newest first (never best first): hash, tier, events, n trades, mean net bp and cents, ticker-clustered interval, median, win share, stack of record, P&L, the "
                  "parameters that differ from the defaults, notes.",
     _schema({"strategy": _d(S, "Only this strategy."), "limit": _d(I, "1-200.", default=20), "include_single": _d(B, "Include one-event runs.", default=False)})),
    ("get_run", "One saved run: its configuration, the full summary (distributions of net bp / cents / gross / stack, win rate with its interval, profit factor, by exit reason, drawdown, "
                "splits by year / first-seen / segment each with n, the random-entry control when run, and for resting orders or fees an `execution` block: postings, fill rate with its interval, size filled, take-profit passive share, fees), the per-event table and failed events.",
     _schema({"run_hash": RUN, "events_limit": _d(I, "Per-event rows to return (0-1000).", default=60)}, ("run_hash",))),
    ("get_trades", "A saved run's trades, paged and optionally filtered to one ticker / date.",
     _schema({"run_hash": RUN, "offset": _d(I, "", default=0), "limit": _d(I, "1-500.", default=100), "ticker": S, "date": S}, ("run_hash",))),
    ("library", "The strategy library: every strategy with the human's status / verdict / tags, run counts, last tried, and its newest saved run. Check it before starting something: it may "
                "have been tried.", _schema({})),
    ("record_note", "Record what you tried and what you saw: a dated log entry on a strategy (prefixed '[agent]') and/or a note appended to one saved run. Status, verdict, tags and the "
                    "free notes are the human's and cannot be set here.",
     _schema({"strategy": STRAT, "entry": _d(S, "The log line."), "run_hash": RUN, "run_note": _d(S, "A note for that run (appended, never replacing the human's).")}, ("strategy",))),
    ("record_thought", "Say what you are thinking, in a sentence or two of plain words, at the moment you think it: the question you are asking, a hunch and why you have it, a surprise, what a result "
                       "taught you, why you changed your mind, why you dropped an idea, what you would try next. This is what the human reads first about your work (Backtest page, Agent runs); your "
                       "private reasoning is not kept anywhere else. Call it at every turning point, not for routine steps, and give the number that moved you.",
     _schema({"kind": _d(S, "question | hunch | tried | learned | surprise | changed_mind | dropped | decision | open (a door left open).",
                         enum=["question", "hunch", "tried", "learned", "surprise", "changed_mind", "dropped", "decision", "open"]), "text": _d(S, "The thought, up to 2,000 characters.")}, ("kind", "text"))),
    ("findings", "The findings library: every finding and observation recorded so far (what was looked at, on which data and period, what was found with n, its status, what has NOT been tried, "
                 "the evidence paths). READ IT BEFORE STARTING anything: it may have been looked at, and its 'not tried' lists are where new approaches come from. Nothing in it is closed: "
                 "'not_supported_here' means the tested approach did not work on that data, not that the question is shut. With id, returns one finding in full with its dated updates; otherwise "
                 "a newest-first list, filtered by words (query), status or tag.",
     _schema({"id": _d(S, "One finding's id (YYYY-MM-DD-slug): returns it in full."), "query": _d(S, "Words that must all appear in the finding (title, data, found, not tried, tags, updates)."),
              "status": _d(S, "", enum=["supported", "not_supported_here", "inconclusive", "observation", "superseded"]), "tag": S, "limit": _d(I, "1-500.", default=50)})),
    ("record_finding", "Keep the findings library current: call it as you learn, not at the end (after every run, read, check or surprise). Without id it CREATES a finding (title, looked_at, "
                       "found with n and the interval, status; plus data, not_tried, evidence paths, strategies, tags). With id it AMENDS that finding: note (what changed or was learned) is "
                       "required, status optionally changes, evidence and not_tried are added to; history is kept and nothing is deleted. Plain words; codes (D43, E3, P1) only in parentheses "
                       "after what they mean. Findings are tracked files in Terminal/replay_terminal/findings/: commit the new ones by named path.",
     _schema({"id": _d(S, "Amend this finding (YYYY-MM-DD-slug). Omit to create a new one."), "title": _d(S, "A plain sentence saying what the finding is (create)."),
              "kind": _d(S, "", enum=["study", "observation", "strategy_run", "panel", "data", "other"], default="study"),
              "looked_at": _d(S, "What was looked at and why (create)."), "data": _d(S, "Which data and period, with the counts (create)."),
              "found": _d(S, "What was found, with n and the ticker-clustered interval where there is one (create)."),
              "status": _d(S, "supported | not_supported_here | inconclusive | observation | superseded. Required to create; on an amendment it changes the status.",
                           enum=["supported", "not_supported_here", "inconclusive", "observation", "superseded"]),
              "not_tried": _d(S, "What has not been tried (create), or more to add to that list (amend)."),
              "evidence": _d(A, "Repo paths, run hashes ('run:<hash>'), chart files.", items=S), "strategies": _d(A, "Strategy ids this concerns.", items=S), "tags": _d(A, "Short tags.", items=S),
              "note": _d(S, "Amend only: what changed or was learned.")})),

    # ---------------------------------------------------------------- building indicators and composites
    ("indicator_docs", "The indicator contract, generated from the code: compute(feed, grid, p), every Feed / Stream helper (windows, EMAs, kernels, scans, bars, lattices), the market panel "
                       "(feed.market: the other names of the day, each from when it became knowable), feed.context, feed.model, the self-test, the rules, templates (basic, market, lattice) and "
                       "with examples=true the source of several shipped plug-ins. Read it before write_indicator.",
     _schema({"examples": _d(B, "Include shipped plug-in sources (long).", default=False)})),
    ("indicator_template", "A working starting file for a new indicator: kind 'basic' (a windowed helper), 'market' (a cross-name attention measure from feed.market) or 'lattice' (a recursion / "
                           "state machine / online learner on a fixed lattice).",
     _schema({"indicator": _d(S, "File name and id (lower_snake_case)."), "name": _d(S, "Display name."), "kind": _d(S, "", enum=["basic", "market", "lattice"], default="basic")}, ("indicator",))),
    ("get_indicator", "One indicator: spec, version, what it reads (ticks / market / model), its source (plug-in), definition (composite) or model, and who uses it (composites, strategies).",
     _schema({"indicator": _d(S, "Indicator id.")}, ("indicator",))),
    ("write_indicator", "Install an indicator file as Terminal/replay_terminal/indicators/<indicator>.py (one file may define several indicators). It is staged, imported, self-tested on synthetic "
                        "sessions (look-ahead at several clocks and lags, zoom, lag, view, halts, the event's crossing time, the market panel's membership), then checked for look-ahead on a "
                        "REAL event (values at three Replay clocks must equal the full day's), and installed only if everything passes. Replacing a file needs overwrite=true and must be an "
                        "agent-written file (the human's are not replaced).",
     _schema({"indicator": _d(S, "File name (lower_snake_case); usually the id of its main indicator."), "source": _d(S, "The complete Python file."),
              "overwrite": _d(B, "Replace an agent-written file (backed up first).", default=False), "log": _d(S, "One line: what this version is and why."),
              "verify_event": _d(S, "'TICKER:YYYY-MM-DD' for the real-event check (default: a dev-sample event).")}, ("indicator", "source"))),
    ("check_indicator", "Re-run an offered indicator's self-test and real-event look-ahead check verbosely, with its values on that event.",
     _schema({"indicator": _d(S, "Indicator id."), "verify_event": _d(S, "'TICKER:YYYY-MM-DD' (default: a dev-sample event).")}, ("indicator",))),
    ("save_composite", "Save a composite indicator: an expression over indicators ({id, name, expr, step_s 1-60, pane sub|price, unit, levels, doc}), e.g. 'gt(rz(kalman_intensity, 1800), 1.5) * "
                       "touch_share'. Checked (no fwd/z/rank, known ids, no loops) and self-tested before it is saved to the human's composites; check_only=true tests without saving.",
     _schema({"definition": _d(O, "{id, name, expr, step_s?, pane?, unit?, levels?, doc?}"), "overwrite": _d(B, "Replace an agent-made composite with this id.", default=False),
              "check_only": _d(B, "Only check and self-test.", default=False)}, ("definition",))),

    # ---------------------------------------------------------------- datasets and models
    ("build_dataset", "Build a model dataset in the background (a task: poll task_status): rows every step_s of each event day, FEATURES (expressions, computed causally exactly as a strategy "
                      "sees them) and LABELS that look forward (kinds fwd_mid_bp, fwd_max_bp, fwd_min_bp, fwd_cross_bp (+ cents), fwd_trade_bp, with horizon_s). Default events: the dev sample.",
     _schema({"spec": _d(O, "{name, features: [expr, ...] (1-64), labels: [{kind, horizon_s}, ...], step_s: 1-60 (default 5), session: rth|all|pre|post, lag_ms (default the engine's signal lag), window: {anchor: 'tau', start_s >= 0, end_s} (optional: only rows from the event's +30% crossing + start_s to + end_s), doc}"),
              "events": EVENTS, "workers": _d(I, "Worker processes (0 = in this process; default up to 4)."), "overwrite": _d(B, "Rebuild an existing dataset.", default=False),
              "wait_s": _d(N, "Wait up to this many seconds (max 600).", default=0)}, ("spec",))),
    ("list_datasets", "Every dataset: name, hash, rows, events, tier, features and labels; and the label kinds.", _schema({})),
    ("describe_dataset", "One dataset: its spec and every feature's and label's distribution (n, blanks, quantiles, mean), rows by year, tickers, failed events.",
     _schema({"dataset": _d(S, "Dataset name.")}, ("dataset",))),
    ("model_template", "A working starting model file (a gradient-boosted regressor on one dataset and target).",
     _schema({"model": _d(S, "Model id."), "dataset": _d(S, "Dataset name."), "target": _d(S, "A label column, e.g. fwd_mid_bp_60."), "name": _d(S, "Display name.")}, ("model", "dataset", "target"))),
    ("write_model", "Install a model file as Terminal/replay_terminal/models/<model>.py: one @model fit(X, y, info) returning an object with predict(X) (predict_proba for classification). "
                    "Checked before it is installed; replacing needs overwrite=true on an agent-written file.",
     _schema({"model": _d(S, "Model id = file name."), "source": _d(S, "The complete Python file."), "overwrite": _d(B, "", default=False), "log": _d(S, "One line: what and why.")},
             ("model", "source"))),
    ("fit_model", "Fit a model walk-forward in the background (a task): one fit per test period (year / half / quarter), trained only on rows dated before it minus the embargo, of tickers with "
                  "no event in it; every fold's out-of-sample metrics. The fit becomes the indicator model_<id> (self-tested), usable in probes, strategies (ctx.model) and charts; not as a feature of another dataset.",
     _schema({"model": _d(S, "Model id."), "wait_s": _d(N, "Wait up to this many seconds (max 600).", default=0)}, ("model",))),
    ("get_model", "One model: spec, source, its current fit (folds with train / test sizes, cut dates, out-of-sample metrics by fold and pooled) and its model_<id> indicator.",
     _schema({"model": _d(S, "Model id.")}, ("model",))),
    ("list_models", "Every model file, whether it is fitted, its pooled out-of-sample correlation, and whether the fit is stale (file changed since).", _schema({})),
    ("task_status", "A dataset build's or fit's progress; with wait_s, blocks until it ends (max 600 s). A finished task includes its result.",
     _schema({"task_id": S, "wait_s": _d(N, "", default=0)}, ("task_id",))),
    ("cancel_task", "Cancel a running dataset build or fit (nothing is saved).", _schema({"task_id": S}, ("task_id",))),
    ("list_tasks", "The dataset builds and fits of this session, newest first.", _schema({})),

    # ---------------------------------------------------------------- robustness
    ("start_sweep", "One saved run per value of ONE strategy parameter or engine setting, everything else equal (2-12 values): vary = {kind: param | setting, key, values}. All points start or "
                    "none (each is checked like start_batch). Read the whole curve with sweep_status, never just its best point.",
     _schema({"strategy": STRAT, "vary": _d(O, "{kind: 'param' | 'setting', key, values: [...]}"), "params": PARAMS, "settings": SETTINGS, "events": EVENTS, "label": S,
              "control_reps": _d(I, "", default=0), "workers": I, "ack_frozen": _d(B, "", default=False)}, ("strategy", "vary"))),
    ("sweep_status", "A sweep's saved points (value, run hash, n, mean net bp) and how many are still running.", _schema({"sweep_id": S}, ("sweep_id",))),
    ("start_grid", "One saved run per cell of one or two axes (each 2-8 values of a parameter or setting; at most 64 cells). Then grid_status for the table and neighbourhood, walk_forward for "
                   "an honest out-of-sample read of choosing a cell.",
     _schema({"strategy": STRAT, "axes": _d(A, "[{kind, key, values}, ...] (one or two)", items=O), "params": PARAMS, "settings": SETTINGS, "events": EVENTS, "label": S, "workers": I,
              "ack_frozen": _d(B, "", default=False)}, ("strategy", "axes"))),
    ("grid_status", "A grid's table (mean net bp and n per cell), rows, and the neighbourhood check (does a cell's result survive in its neighbours).", _schema({"grid_id": S}, ("grid_id",))),
    ("walk_forward", "Walk-forward over a grid's saved cells (no re-run): on each train window the criterion picks a cell, which is read on the next test window, ticker-blocked; the stitched "
                     "out-of-sample result and its bootstrap interval.",
     _schema({"grid_id": S, "train_months": _d(I, "", default=24), "test_months": _d(I, "", default=12), "step_months": _d(I, "", default=12),
              "mode": _d(S, "", enum=["anchored", "rolling"], default="anchored"), "criterion": _d(S, "", enum=["mean_net_bp", "median_net_bp", "total_pnl_usd", "t_stat"], default="mean_net_bp"),
              "min_trades": _d(I, "", default=20), "reps": _d(I, "", default=1000), "seed": _d(I, "", default=0)}, ("grid_id",))),
    ("robustness", "Monte Carlo and leave-out for one saved run: trades resampled (iid and by whole ticker), order shuffled, a share of trades skipped, extra slippage; probabilities of a loss "
                   "and of a positive mean, drawdown quantiles; and whether a few tickers, events or trades carry the result.",
     _schema({"run_hash": RUN, "reps": _d(I, "50-5000.", default=1000), "seed": _d(I, "", default=0), "skip_frac": _d(N, "Share of trades missed, 0-0.99.", default=0.2),
              "slip_bp": _d(N, "Mean extra slippage per trade, bp.", default=10), "limit_usd": _d(N, "Drawdown limit for P(hit), dollars.")}, ("run_hash",))),

    # ---------------------------------------------------------------- charts
    ("plot_views", "The research chart views (regplot, binned, resid, qq, acf, leadlag, matrix, rolling, forest, dist): each one's question, what it looks like if the idea is wrong, and its options.",
     _schema({})),
    ("plot", "Draw one research chart over many events as a standalone HTML file (user/agent/charts/), with the caption the Evidence Standard asks for, and return the numbers behind it. x / y "
             "are expressions; y may use fwd(x, s) (an event study looks forward by design, the caption says so). Default events: the dev sample.",
     _schema({"view": S, "events": EVENTS, "x": S, "y": S, "options": _d(O, "The view's other options (plot_views lists them: color, facet, fits, bins, ...)."),
              "session": _d(S, "", enum=["rth", "all", "pre", "post"], default="rth"), "step_s": _d(N, "Grid step, 1-300 s.", default=10), "lag_ms": _d(N, "", default=0),
              "name": _d(S, "File name (default: view and hash).")}, ("view",))),
    ("event_chart", "One event as a standalone HTML chart: last print and mid, a saved run's entries and exits on it, and one panel per expression beneath (shared time axis), with the values a "
                    "strategy sees. For a human to look at what the agent built.",
     _schema({"ticker": S, "date": S, "exprs": _d(A, "Up to 8 expressions, one panel each.", items=S), "run_hash": RUN, "session": _d(S, "", enum=["rth", "all", "pre", "post"], default="rth"),
              "step_s": _d(N, "", default=5), "name": S}, ("ticker", "date"))),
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
