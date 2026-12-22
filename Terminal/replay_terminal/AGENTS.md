# Replay Terminal: the agent interface

This file is for AI agents (Claude Code, or any agent that can speak MCP, run a shell command or send HTTP) that build and test trading ideas on the Replay Terminal, and for the human who
connects them. The `guide` tool returns this file. The contracts themselves are generated from the code by `indicator_docs` and `strategy_docs`; this file covers only what you need to
start.

**What the harness is for.** You may build anything a live trader could compute from the data we have at that moment of the trading day: a windowed statistic, a scale-space field, a Hawkes
fit, an online learner, a cross-name attention measure, a model trained on other events. The harness does four things around that:
1. **It restricts look-ahead.** Every indicator, strategy and model is tested for it before it is accepted.
2. **It draws charts.**
3. **It runs backtests.**
4. **It runs robustness tests.**

The research program behind this tool is phase-gated and has a human approving authority (Cooper). You can build, test and record. You do not decide what a result means, and you do not
widen what anything is run on. Those calls are the human's.

## 1. Connecting

There is one set of tools (`agent/tools.py`), served three ways. All three use the same code, with the same rules and the same saved outputs.

| Way in | Command / address | Use it when |
|---|---|---|
| **MCP (stdio)** | `python -m Terminal.replay_terminal.agent mcp` | You are an MCP client (Claude Code, Claude Desktop, other agents). The repository's `.mcp.json` registers it for Claude Code as `replay-terminal`. |
| **CLI (JSON)** | `python -m Terminal.replay_terminal.agent call TOOL '{"arg": ...}'` | You can run shell commands. Prints `{"ok": true, "result": ...}` or `{"ok": false, "error": CODE, "detail": ...}` (exit 1). `-` reads the arguments from stdin. |
| **HTTP** | `POST http://127.0.0.1:8765/api/agent/call/TOOL` with the arguments as a JSON body; `GET /api/agent/tools` | The terminal server is running and you want your batches in its queue (the Backtest panel shows them). |

**Running the CLI and MCP.** They need no server and load the data themselves, read-only, from `E:\Trading Research\data`.
- Run them from the repository root with the project's interpreter (`.venv/Scripts/python.exe`), or put the repository root on `PYTHONPATH`.
- The first tool call in a new process takes about 30-45 s, because it loads the event catalog and self-tests every indicator and strategy. Later calls in the same process are fast.

**Claude Code.** `.mcp.json` at the repository root declares the server. Claude Code asks once whether to enable project MCP servers; approve `replay-terminal`. To add it for every project
instead: `claude mcp add replay-terminal -- "E:/Trading Research/.venv/Scripts/python.exe" -m Terminal.replay_terminal.agent mcp` (with `PYTHONPATH=E:/Trading Research`).

**Other MCP clients.** Command `E:/Trading Research/.venv/Scripts/python.exe`, arguments `-m Terminal.replay_terminal.agent mcp`, environment `PYTHONPATH=E:/Trading Research`.
The server speaks protocol versions 2025-06-18, 2025-03-26 and 2024-11-05, and implements tools only (no resources, no prompts).

**Jobs and tasks live in the process that started them.**
- **Over MCP**, a batch, dataset build or fit runs in the MCP server's process. What it saves (runs, datasets, fits) appears in the terminal. Its live progress (`job_status`, `task_status`) is visible only to that process, not in the terminal's Backtest panel.
- **Over HTTP**, batch jobs share the terminal server's queue.
- **From the CLI**, `call start_batch` waits for its job to finish, because the job would otherwise die with the process.

## 2. What you can build, and from what

### Kinds of things

| You write | Where it goes | What checks it | What it becomes |
|---|---|---|---|
| **An indicator** (Python: `compute(feed, grid, p)`) | `indicators/<file>.py` (`write_indicator`) | The synthetic self-test, then a look-ahead check on a real event | An indicator on the terminal's menu, in expressions, probes, strategies, datasets and charts |
| **A composite** (an expression over indicators) | `user/composites.json` (`save_composite`) | The composite checks and the self-test | The same |
| **A dataset** (features + forward labels on many events) | `user/datasets/<name>/` (`build_dataset`) | Features through the causal machinery; 2025 sealed; tiers | Training data for models |
| **A model** (Python: `fit(X, y, info)`) | `models/<id>.py` (`write_model`), fits in `user/models/<id>/` (`fit_model`) | Walk-forward, ticker-blocked folds chosen by the harness; rowwise / determinism checks | The indicator `model_<id>` (self-tested) |
| **A strategy** (Python: `signals(ctx, p) -> Plan`) | `strategies/<id>.py` (`write_strategy`) | Replay equivalence, the crossing-time check, long only | Backtests, sweeps, grids, walk-forward, Monte Carlo |

### Data an indicator can read at time `u` (= the grid time minus the lag)

| Source | Reached through | Available at `u` | Caveats |
|---|---|---|---|
| This name's prints and quotes, event day and up to 3 earlier sessions | `feed.trades`, `feed.quotes` (helpers), `feed.lattice`, `stream.scan`, `stream.bars` | Rows stamped ≤ `u` | Earlier sessions need `sessions_back=N` and `session_local=False`. Prints inside a known halt are dropped when the human runs with halts excluded. |
| **The market panel**: every other momentum name with a tape on the same date | `feed.market` (`matrix`, `reduce`, `n_names`, `rank_self`, `names`), `ctx.market` | A name from when its selection was **knowable**: names whose event was 1-3 sessions earlier from 04:00, a name whose event is today from its +30% crossing, a name whose event is later never. Its 1-second bars count from their end. | Selection-conditioned: only names that became events (and cleared the spine's full-day volume floor) have tapes. The size of that bias is not measurable from disk (A13). No print filter, no halt detection for other names. `ret_ref` on post-event days spans sessions (A12). |
| Per-event facts | `feed.context` / `ctx.context` | `prior_close`, `shares_outstanding` (SEC cover page before t0, F1), `ticker`, `date`, `prior_events` (earlier event dates), `first_seen` | **`tau_ms` (the +30% crossing) is the future until it happens.** Use it only at times ≥ it. The self-test moves it and removes it, and rejects any earlier value that changes. |
| A fitted model | `model_<id>` in any expression, `feed.model(id).predict(grid)`, `ctx.model(id)` | The fold whose test period holds that session's date (trained before it, on other tickers) | NaN where no fold may predict (first period, untrained fold) |

**Not wired, and why:**
- **Quarantined bar and quote folders** (`daily/`, `minute/`, `second10/`, `quote_data/`). Their provenance is Inferred (baselines only until reconciliation), and the bar folders hold short, mostly-2025 windows.
- **Fundamentals beyond the share count.** D32: no fundamental column goes against an outcome without the human's partition protocol.
- **`trade_data/`.** Unknown provenance: never.

Ask the human if you need any of them.

**Libraries.** numpy, scipy, numba, scikit-learn, xgboost and pandas. The environment is offline (D14): nothing else can be installed.

## 3. The rules

These are the project's standing rules (`CLAUDE.md`, `docs/Universe-Decisions.md`). The ones marked **enforced** are checked by the tools; you cannot switch them off. The others are yours
to keep.

| Rule | Where it comes from | Enforced? |
|---|---|---|
| **Long only.** There is no short side, no fade variant and no borrow logic. Do not build one by other means. | D5 | Yes: the engine has no short side. |
| **2025 is sealed.** Never read, probe, run, chart, train on or filter into 2025. It is read once, by the human, after the whole book is frozen. | D40 | Yes: every date, list and filter is refused with `sealed`, whatever the terminal's own setting; the market panel and the model folds stop at 2024. |
| **Dev sample first.** All development runs on the dev sample v3 (`{kind: "dev"}`, 50 events, seed 42). A short explicit list (≤ 50 events) is exploration (`adhoc`). | CLAUDE.md two-tier execution | Partly: a full-tier run needs a dev run of the same configuration first. |
| **Full tier when it is needed.** Anything bigger than the dev sample or a short list, and any filter, is full tier: batches, sweeps, grids, datasets and charts alike. The human has switched it on (`RT_AGENT_FULL_TIER=1` in `.mcp.json` and `run_terminal.bat`, 2026-12-07); you decide when a question needs it. Follow the full-tier protocol below. A run also needs a finished dev run of the same configuration and `ack_frozen`. | CLAUDE.md; Cooper, 2026-12-07 | The switch, the dev run and `ack_frozen` are: `full_tier_human_only`, `full_tier_needs_dev_run`, `full_tier_needs_freeze`. The protocol is yours to keep. |
| **No look-ahead.** In an indicator, read data only through the feed helpers, which stop at `g - lag`. In a strategy, only through `ctx.value` / `ctx.ind` / `ctx.regime` / `ctx.model` / `ctx.market`. Never take a whole-day statistic (`x.max()`, `x[-1]`, `np.roll(x, -k)`, sorting). `fwd`, `z` and `rank` are refused outside charts. | CLAUDE.md "lag every feature" | Yes: indicators by the self-test and the real-event check, strategies by replay equivalence, models by walk-forward folds and the rowwise check. |
| **Every feature is lagged.** The default signal lag is 500 ms and the order latency 500 ms. Lowering them below a realistic pipeline is not a finding. | CLAUDE.md, D5 | No. Report any change you make. |
| **Ticker-blocked fits.** A model never trains on a ticker that has an event in the period it predicts. | CLAUDE.md splits | Yes: the harness chooses the training rows. |
| **Cross the spread.** Use the `touch` fill model unless you are measuring sensitivity to it. Costs are a lower bound, because depth and queue are not modelled. | CLAUDE.md, D11 | Default. |
| **Resting orders are judged under `through`.** A strategy with `Plan(limit=...)` or a take-profit reports `limit_fill: through` as its result and `queue` beside it; `touch` is the naive control and is never the result. Report the fill rate (`summary.execution.limit.fill_rate` = (`limit_posted` - `limit_unfilled`) / `limit_posted`, with its n and interval) and run with `fees: retail`. | research/agent_passive_liquidity | No. |
| **If the Terminal cannot do what the research needs, extend the Terminal.** Build the missing capability into the engine, the feed or the tools (on a branch, with tests against a plain-loop reference and the replay-equivalence check), rather than answering the question with a side script that bypasses the harness. The Terminal is a research tool, not a product. | Cooper, 2026-12-09 (SOP) | No. |
| **Costs in bp and cents.** Report net in both. Each trade carries both, and a separate "stack of record" reading. Dataset labels have `fwd_cross_bp` with `fwd_cross_cents`. | D19 | The numbers are always there. |
| **Uncertainty clustered by ticker.** Quote the ticker-clustered interval, never a trade-level one, and report n (trades, events, tickers) with every number. | D38, Evidence Standard | Intervals are clustered. |
| **Newest, not best.** Never report the best of many runs, sweep points or grid cells as the result. Picking the best is selection and its mean is optimistic. Report every configuration you tried; use `walk_forward` for an honest read of choosing. | Methodology | `list_runs` and `library` show newest first. |
| **No trade signing on the consolidated tape.** Do not build buy/sell-classified flow, CVD or OFI from consolidated trades and quotes: the side would be guessed against the NBBO, and that guess is unreliable. **Allowed (Cooper, 2026-12-20): the side an exchange reports itself, read against that same exchange's own book** (here `feed.mbo`'s `fill_b` / `fill_a`, Nasdaq's side against Nasdaq's book). Never mix it with consolidated prints; label it Nasdaq-only. | Standing feedback; Cooper, 2026-12-20 | No. |
| **Sensitivity yes, counterfactual re-selection no.** Asking "how much would the result move if this input were wrong?" is fine. Asking "which events would a different selection rule have picked?" needs discarded data the archive does not have. | CLAUDE.md methodology | No. |
| **The human's files are the human's.** Agents replace only files and composites an agent wrote (`user/agent/authored.json`). | Governance | Yes: `human_file` (the human can allow it with `RT_AGENT_EDIT_HUMAN=1`). |
| **The human decides.** Status, verdict, tags and free notes in the library are the human's. You add dated log entries and run notes. | Program governance | Yes: `record_note` only writes those. |
| **Nothing is closed (Cooper, 2026-12-19).** An earlier "closed" (D24, D25, D26, D43 and the others) means the approach tried did not work on that data, with the evidence on record. A new approach to the same question needs no decision: state in the plan what is different from the earlier attempt, cite the earlier findings (`findings`), pre-register, and run it. A positive backtest is reported with its controls like any other. | `CLAUDE.md` "Findings, not closed doors" | No. |
| **Keep the findings library current.** `findings` before you start, `record_finding` as you learn: after every run, read, check or surprise, not at the end. Plain words; a code goes in parentheses after what it means. | Cooper, 2026-12-19 | No. |
| **Say what you are thinking.** `record_thought` at every turning point: the question, a hunch and why, a surprise, what a result taught you, why you changed your mind or dropped an idea, what is left open. One or two plain sentences with the number that moved you. Your private reasoning is not kept, and the human reads your thinking before your actions. | Cooper, 2026-12-22 | No. |

### Full-tier protocol

Use full tier when the dev sample cannot answer the question, for example when 10-20 trades decide the result. Nothing in the tools enforces these steps except where noted.

1. **Write the plan first.** Before the first full-tier run, put it in the library with `record_note`: the hypothesis, the parameters or grid you will try, the criterion, the date slices, and what result would
   count as a failure. Do not change it after seeing results; a change is a new plan, logged as one.
2. **Split by date, and keep the last slice untouched.** Develop on 2020-2022, select on an early part of 2023-2024, and leave a final slice that no run, sweep, grid, dataset, fit or chart reads until everything
   is fixed. Name the exact dates in the plan. Check the library first: a slice an earlier plan has read is no longer fresh. About half of the dev sample's events fall in 2023-2024 and have been seen many times.
3. **Read the final slice once**, with one frozen configuration, and report it whatever it shows.
4. **Freeze before each run.** `ack_frozen: true` is your statement that the configuration is fixed and committed. Commit the strategy, indicator and model files it uses first, by named path (never `git add -A`),
   on a branch other than `master`.
5. **Models.** The folds keep training rows earlier than the period they predict, but choosing a model by its scores on the final slice still spends that slice.
6. **Read it as clustered.** Quote the ticker-clustered interval and the first-seen slice (D38). Thousands of trades in a few names are still a few names.
7. **Cost.** The first run over new events is slow, because days and market panels are read and cached; repeats are fast. Measured on 4 workers: about 0.5 s per event without the market panel (300 events, 158 s), about 4 s per event for a strategy that reads it when every event is on a new date (49 events, 192 s). The caches
   take about 6 MB per event. An interrupted run continues from its finished events. Start with one year, and run one job at a time.

Describe what the results show: shape, location, spread, where groups separate or don't, each with its n. Do not assert a mechanism, a verdict or a next step as settled; offer them as
options for the human.

## 4. Workflow

1. **`guide`** (this file), then **`indicator_docs`** and **`strategy_docs`**: the contracts, the feed and ctx APIs, the settings and their defaults.
2. **`findings`** and **`library`**: what has already been looked at and tried. `findings` is the record of every study and observation, including what has not been tried yet (that list is where new approaches come from); `library` is every strategy with its status and newest run. Do not rebuild something that is there; read its log (`get_strategy`).
3. **`list_indicators`** (with a `query`) and **`list_events`** (`{kind: "dev"}`): the building blocks and the events. If an expression of existing indicators says what you mean, `save_composite` it instead of writing Python.
4. **Build an indicator** if you need a new calculation:
   - `indicator_template` (kind `basic`, `market` or `lattice`), edit `compute`, then `write_indicator`.
   - A failure lists every problem with the time stamp where values differed. Fix the cause and write again.
5. **`probe`** the expressions you want on two or three dev events. You see exactly what a strategy would see: the same grid, the same lag. **`plot`** them across the dev sample:
   - against a forward return (`y: "fwd(mid, 60)"`) with `binned` or `regplot`;
   - against each other with `matrix`;
   - in time with `leadlag` or `rolling`.

   This is the event study: do it before any backtest.
6. **Optionally, a model:**
   - `build_dataset` (features + labels on the dev sample), then `describe_dataset`.
   - `model_template` / `write_model`, then `fit_model`, then `get_model`. Read the per-fold out-of-sample metrics, not just the pooled ones.
   - Use it as `model_<id>`.
7. **`strategy_template`**, edit `signals()`, then **`write_strategy`**.
8. **`run_event`** on one dev event: a sanity check, not evidence. **`event_chart`** draws it for the human.
9. **`start_batch`** on `{kind: "dev"}` with `control_reps: 200` (the random-entry control), then **`job_status`** with `wait_s: 600`. **`get_run`**: summary, splits (year, first-seen, segment), control.
10. **Robustness:**
    - **`robustness`** on the run (resampled by ticker, skipped trades, slippage, leave-out).
    - **`start_sweep`** on the parameter you chose, and on `signal_lag_ms`.
    - **`start_grid`**, then **`grid_status`** and **`walk_forward`**, if you are choosing among settings.
11. **`record_note`** and **`record_finding`**: one log line per thing you tried (what changed, the run hash, what it showed, with n), a note on the run, and a finding (or an amendment to the one you are working on) for anything learned. Do this as you go, not at the end.
    **`record_thought`** all the way through, not only here: why you are trying the next thing, and what the last one taught you.
12. Report to the human every configuration you ran, with run hashes and `results_url`s, and the chart files. Do not report only the last or the best.

**Changing anything changes the run hash.** A strategy's run hash covers its source and the version of every indicator, composite and model id it names, including what those depend on and the fit of a model. So editing an indicator re-runs, rather than re-uses, every strategy that names it.

Name ids literally in strategy code: an id built at run time (`f"rsi_{n}"`) is not seen by that scan.

## 5. Writing an indicator

An indicator file is `Terminal/replay_terminal/indicators/<file>.py`; it may define several indicators. Minimal working example (a cross-name measure):

```python
"""Panel names up 30% and this name's dollar share: one paragraph, the tooltip."""
import numpy as np
from .base import S, Number, Output, indicator


@indicator(id="agent_attention", name="Agent attention", pane="sub", unit="names", category="Agent",
           outputs=(Output("up30", "names up 30%"), Output("share", "dollar share")),
           params=(Number("window_s", "Window (s)", 300, min=10, max=3600),))
def compute(feed, grid, p):
    m = feed.market                                            # the other names, as of g - lag
    w = p["window_s"] * S
    tot = m.reduce("dollar", grid, how="sum", window_ms=w, include_self=True)
    own = feed.trades.sum("dollar", grid, window_ms=w)          # this name, same window
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(tot > 0, own / tot, np.nan)
    return {"up30": m.reduce("ret_ref", grid, how="count", above=0.3), "share": share}
```

- **What `compute` gets and returns.** `compute(feed, grid, p)` gets the feed, the grid of times (ms after 04:00 ET of the event day), and the resolved parameters. It returns one value per grid time (NaN where undefined), or `{output: array}`.
- **The helpers are causal.** Every helper answers from rows stamped at or before `g - lag`. So does the panel.
- **Recursions go on a lattice.** State machines, filters, online learners and Hawkes fits go on `feed.lattice(step)`: compute on `lat.grid`, loop, read back with `lat.at(series, grid)`. That way a value never depends on the zoom. A heavy per-print recursion goes in `feed.trades.scan(key, fn)`. A numba-compiled loop is the fast path.
- **Scale-space and kernel fields** have helpers: `kernel_rate`, `kernel_concentration`, `kernel_rate_quantile` and `kernel_neff`. A 2-D field is drawn with `HeatMap`. `indicator_docs` with `examples: true` shows `scale_rate`, `hawkes_intensity` and others.
- **The checks on `write_indicator`.**
  - **Synthetic.** The self-test runs on three synthetic sessions with halts and a synthetic market panel (names joining before and after its clocks). It checks:
    - look-ahead at 4 clocks × 2 lags;
    - zoom, lag and view;
    - empty days and determinism;
    - halts;
    - the crossing time.
  - **Real event.** It runs on a real event (`verify_event`, default a dev-sample event) at three Replay clocks; the values up to each clock must equal the full day's.
  - Only then is the file installed. Its result shows what the indicator reads (`ticks`, `market`, `model`), how long a full day took, and its values on that day.
- **Set `category="Agent"`** so the human can tell your indicators apart.

## 6. Datasets and models

**Datasets.** `build_dataset({name, features, labels, step_s, session, lag_ms}, events)` writes one row per decision time (every `step_s` from 04:00 of each event day, in the session).
- **`window`** (optional): `{anchor: "tau", start_s, end_s}` keeps only the rows from the event's +30% crossing + `start_s` to + `end_s` (`start_s >= 0`, so the row choice is causal). Values are those of the full-day build; only rows are dropped. Use it when full days at a fine `step_s` would exceed the 5M-row cap.
- **Features** are expressions, computed through the same machinery as composites and strategies: causal, as of the decision time minus `lag_ms`.
- **Labels** look forward from the decision time. They are targets, never features:
  - `fwd_mid_bp`: the mid after the horizon;
  - `fwd_max_bp` and `fwd_min_bp`: the best and worst mid within the horizon;
  - `fwd_cross_bp`: buy at the ask, sell at the bid after the horizon, plus `fwd_cross_cents`;
  - `fwd_trade_bp`: the last print after the horizon.
  
  A horizon that leaves the session is blank.

**Models.** A model file defines one `@model(id, name, dataset, target, folds, embargo_days, task, min_train_rows, ...)` on a `fit(X, y, info)` function. It returns an object with `predict(X)` (`predict_proba` for `task="classification"`). The harness, not your code, chooses the training rows:
- **Folds.** The test periods are calendar years, halves or quarters, ending at 2024.
- **Training rows** for period P are dated before P's first day minus `embargo_days`, of tickers with no in-scope event in P.
- **Too little data.** A period with fewer than `min_train_rows` rows is left untrained, and its events get no prediction.
- **The dev sample is small.** It has about 10 events a year, so dev-sample models are exploration: use `folds="year"` and a small `min_train_rows`.

**Checks on every fold:**
- `predict` is deterministic.
- **Rowwise:** `predict` on the test rows equals `predict` on them in two halves, so a prediction cannot depend on the other rows in the batch.

**Output.** The fit reports each fold's train / test sizes, cut date and out-of-sample metrics:
- n;
- Pearson and Spearman correlation;
- MSE;
- the mean target by prediction quintile (the shape);
- AUC for classification.

The fit also reports pooled metrics and their spread across folds. The current fit becomes the indicator `model_<id>`.

## 7. Writing a strategy

A strategy is one Python file, `Terminal/replay_terminal/strategies/<id>.py`, defining exactly one strategy whose id is the file name.

```python
"""One line on the idea."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_burst", name="Agent burst (long)", category="Agent",
          params=(Number("z", "Entry z above", 2.5, min=0.0, max=10.0), Int("hold_s", "Max hold (s)", 180, min=10, max=3600)),
          settings={"session": "rth", "step_s": 5})
def signals(ctx, p):
    """What it does, in a sentence."""
    z = ctx.value("rz(trades_per_min, 900)")          # causal: data stamped at or before (decision time - signal lag)
    calm = ctx.value("agent_attention.up30") < 30        # an agent indicator, by id
    return Plan(enter=ctx.rth() & ~ctx.halted() & (z > p["z"]) & calm,
                exits=Exits(stop_bp=150, trail_bp=100, max_hold_s=p["hold_s"], flat_at="15:55"),
                size=Size(notional=2000), min_gap_s=60, max_trades=5)
```

- **What `signals` does.** `signals(ctx, p)` runs once per event and returns arrays over the decision grid `ctx.g`. It does not place orders or hold state; the engine plays the Plan against the quotes.
- **Reading values.**
  - `ctx.value(expr)` evaluates any indicator, composite, model or expression.
  - `ctx.model(id)` is `model_<id>`.
  - `ctx.market` is the panel.
  - `ctx.regime(spec)` evaluates a regime.
  - `ctx.rth()` is the regular session and `ctx.halted()` marks known halts.
  - NaN compares False, so a signal is off wherever it could not be judged.
- **Exits** are `stop_bp`, `target_bp`, `trail_bp`, `giveback`, `max_hold_s` and `flat_at`, plus an optional causal `exit` array. Exits are first-class: the program budgets exit research at least equal to entry research.
- **Resting orders.** `Plan(limit=Limit(ref="bid", ticks=0, offset_bp=None, life_s=60))` rests a buy limit instead of buying at the ask (`offset_bp` may be an array, e.g. `2 * ctx.value("agent_mid_vol") * 1e4`); `Exits(take_ticks= | take_bp= | take_spread=)` rests a sell for the whole position once the entry is complete, with every other exit rule acting as its stop. `strategy_docs` has the details; `agent_passive_bid` is a worked example.
- **`ctx.context['tau_ms']`** may be used only at decision times at or after it. The self-test moves the crossing and removes it, and rejects the file if any earlier trade changes.
- **Day anchors.** Any session or day anchor (session open, previous close…) must be named in `anchors=(...)` and justified (D5). Burst-relative anchors are the default.

## 8. Reading the numbers

- **Net bp / net cents**: what the simulated fills paid. The trade buys at the ask and sells at the bid after the order latency, so the spread is crossed both ways. This is the realised
  figure.
- **Gross**: mid to mid, before the spread.
- **Stack of record** (`net_stack_bp` / `net_stack_cents`): gross minus the committed round-trip cost (`config/phase_10e.json`, about 71 bp / 2.5¢). Report it beside net. Do not substitute
  one for the other.
- `n` is closed trades. `n_events` and `n_tickers` sit next to it. A run on a handful of tickers is a handful of observations, whatever the trade count.
- `net_bp_ci_by_ticker` is a 95 % bootstrap interval of the mean that resamples whole tickers (D38). A slice with one ticker has no interval.
- `summary.splits` breaks the result down by year, by first-seen tickers and by segment, each with its own n. Read the first-seen slice before trusting a pooled number.
- `summary.control` (when `control_reps` > 0) compares the result with random entry. `p_ge` = (1 + the number of random-entry replicates whose mean is at or above the strategy's) /
  (1 + replicates). Small means random entry rarely did as well; near 1 means the strategy did worse than nearly all of them. It is the negative control only. A "beats random" claim
  also needs a positive control, a null-parameter sweep and a blindness test (Control Standard); build those as runs and sweeps yourself.
- `robustness` modes:
  - `iid` resamples trades.
  - `cluster` resamples whole tickers: quote this one.
  - `shuffle` changes only the order, which tests drawdown.
  - `skip` misses a share of trades.
  - `slippage` adds cost.
  
  The leave-out tables say whether a few tickers, events or trades carry the mean.
- A run's `config.reads` lists what its indicators read besides ticks. `market` means the result is conditional on the archive's selection; say so when you report it.
- `skipped` (`run_event`) counts the candidates that did not become trades, with the reason (not flat, halt blocked, after flat_at, no quote, outside the session window).

## 9. Tool reference

| Tool | What it does | Main arguments |
|---|---|---|
| `guide` | This file. | — |
| `strategy_docs` | The strategy contract, generated from the code (ctx API, Plan / Exits / Size, settings and defaults, fill models, cost stack, how a trade happens). | `examples` |
| `list_strategies` | Offered strategies (spec, parameters, settings, sha), and files not offered, with the reason. | — |
| `get_strategy` | One strategy: spec, full source, the human's library record and log, newest runs. | `strategy` |
| `list_indicators` | Indicators (id, outputs, parameters, unit, doc), composites, causal functions, builtins, refused functions. | `query`, `include_params` |
| `list_events` | Resolves an event set: tier, count, tickers, first-seen, years, the events. Runs nothing. | `events`, `limit` |
| `probe` | Expressions on one real event, as a strategy sees them: n, blanks, quantiles, a few points. | `ticker`, `date`, `exprs`, `step_s`, `session`, `points` |
| `indicator_docs` | The indicator contract from the code: feed, streams and helpers, lattice, market panel, context, models, self-test, rules, templates. | `examples` |
| `indicator_template` | A working starting file: `basic`, `market` or `lattice`. | `indicator`, `name`, `kind` |
| `get_indicator` | One indicator: spec, version, what it reads, source / definition / model, who uses it. | `indicator` |
| `write_indicator` | Stages, self-tests, checks on a real event and installs an indicator file. | `indicator`, `source`, `overwrite`, `log`, `verify_event` |
| `check_indicator` | Re-runs an indicator's self-test and real-event check, with its values. | `indicator`, `verify_event` |
| `save_composite` | Checks, self-tests and saves an expression as an indicator (`check_only` to test). | `definition`, `overwrite`, `check_only` |
| `build_dataset` | A model dataset in the background (a task). | `spec`, `events`, `workers`, `overwrite`, `wait_s` |
| `list_datasets` | Every dataset, and the label kinds. | — |
| `describe_dataset` | One dataset: spec, every column's distribution, rows by year, failed events. | `dataset` |
| `model_template` | A working starting model file. | `model`, `dataset`, `target`, `name` |
| `write_model` | Checks and installs a model file. | `model`, `source`, `overwrite`, `log` |
| `fit_model` | Walk-forward, ticker-blocked fit in the background (a task); makes `model_<id>`. | `model`, `wait_s` |
| `get_model` | One model: spec, source, its fit (folds, out-of-sample metrics), its indicator. | `model` |
| `list_models` | Every model, fitted or not, its pooled out-of-sample correlation, stale fits. | — |
| `task_status` | A dataset build's or fit's progress; waits up to `wait_s`. A finished task includes its result. | `task_id`, `wait_s` |
| `cancel_task` | Cancels a dataset build or fit (nothing is saved). | `task_id` |
| `list_tasks` | This process's dataset builds and fits. | — |
| `strategy_template` | A working starting strategy file for an id. | `strategy`, `name` |
| `write_strategy` | Stages, self-tests and installs a strategy file; returns the problems if it fails. | `strategy`, `source`, `overwrite`, `log` |
| `check_strategy` | Re-runs an offered strategy's self-test. | `strategy` |
| `run_event` | One strategy on one event (full day, saved; or up to a Replay clock, not saved). | `strategy`, `ticker`, `date`, `params`, `settings`, `clock_ms`, `trades_limit` |
| `start_batch` | A saved run on an event set (default: the dev sample) in background workers; returns a job. | `strategy`, `params`, `settings`, `events`, `label`, `control_reps`, `workers`, `ack_frozen`, `wait_s` |
| `job_status` | A job's progress; waits up to `wait_s` (max 600). A finished job includes its run summary. | `job_id`, `wait_s` |
| `cancel_job` | Cancels a job. Finished events are kept, so the same run continues from them. | `job_id` |
| `list_jobs` | This process's jobs (the server's, over HTTP). | — |
| `list_runs` | Saved runs, newest first, with their key numbers. | `strategy`, `limit`, `include_single` |
| `get_run` | One run: configuration, full summary, splits, control, the per-event table, failed events. | `run_hash`, `events_limit` |
| `get_trades` | A run's trades, paged, optionally for one ticker / date. | `run_hash`, `offset`, `limit`, `ticker`, `date` |
| `start_sweep` | One saved run per value of one parameter or setting (2-12). | `strategy`, `vary`, `params`, `settings`, `events`, `label`, `control_reps`, `workers`, `ack_frozen` |
| `sweep_status` | A sweep's saved points and pending jobs. | `sweep_id` |
| `start_grid` | One saved run per cell of one or two axes (≤ 64 cells). | `strategy`, `axes`, `params`, `settings`, `events`, `label`, `workers`, `ack_frozen` |
| `grid_status` | A grid's table, rows and neighbourhood check. | `grid_id` |
| `walk_forward` | Pick a cell on each train window, read it on the next test window (ticker-blocked): the out-of-sample result of choosing. | `grid_id`, `train_months`, `test_months`, `step_months`, `mode`, `criterion`, `min_trades`, `reps`, `seed` |
| `robustness` | Monte Carlo (by trade and by ticker, order, skips, slippage) and leave-out for one run. | `run_hash`, `reps`, `seed`, `skip_frac`, `slip_bp`, `limit_usd` |
| `plot_views` | The research chart views, their questions, failure appearance and options. | — |
| `plot` | One research chart over many events as an HTML file, with its caption and numbers. | `view`, `events`, `x`, `y`, `options`, `session`, `step_s`, `lag_ms`, `name` |
| `event_chart` | One event: price and mid, a run's trades, one panel per expression. | `ticker`, `date`, `exprs`, `run_hash`, `session`, `step_s`, `name` |
| `library` | Every strategy with the human's status / verdict / tags, run counts, last tried, newest run. | — |
| `record_note` | A dated `[agent]` log entry on a strategy, and / or a note appended to a run. | `strategy`, `entry`, `run_hash`, `run_note` |
| `record_thought` | One thought, as you have it: shown first on the Backtest page's **Agent runs** tab, beside the step you were at. Append-only. | `kind` (question, hunch, tried, learned, surprise, changed_mind, dropped, decision, open), `text` |
| `findings` | The findings library: what was looked at, on which data, what was found, what has NOT been tried. One finding in full (`id`) or a newest-first list. Read it before starting. | `id`, `query`, `status`, `tag`, `limit` |
| `record_finding` | Create a finding, or amend one (`id` + `note`): status, evidence and not-tried are added to, history is kept, nothing is deleted. Tracked files in `findings/`; commit new ones by named path. | `id`, `title`, `kind`, `looked_at`, `data`, `found`, `status`, `not_tried`, `evidence`, `strategies`, `tags`, `note` |

`tools` (CLI) or `GET /api/agent/tools` (HTTP) prints every tool's full JSON Schema. MCP clients get the schemas from `tools/list`.

**Event sets** (`events`):
- `{kind: "dev"}`: the dev sample v3.
- `{kind: "list", events: ["TICKER:YYYY-MM-DD", ...]}`: an explicit list.
- `{kind: "filter", date_from, date_to, min_momentum, max_momentum, segments, coverage, exclude_eth_dominant, sample, seed}`: full tier.

**Settings** (`settings`): `step_s` (1-60), `signal_lag_ms`, `order_latency_ms`, `fill_model` (`touch` | `next_print` | `eff_spread`; marketable orders), `session` (`rth` | `all` | `pre` | `post`),
`max_stale_ms`, `eff_window_s`, `limit_fill` (`through` | `queue` | `touch`; resting orders), `fees` (`none` | `retail` | `retail_high`). Sweeps and grids can vary any of these, or any strategy parameter.

## 10. Errors

A refused call returns `{error: CODE, detail: "...", data?: {...}}`. Over MCP it is a tool result with `isError: true`; over the CLI it exits 1; over HTTP it comes with the status below.

| Code | Status | Meaning |
|---|---|---|
| `sealed` | 403 | A 2025 date, list entry or filter (D40). |
| `full_tier_human_only` | 403 | A full-tier event set without the human's `RT_AGENT_FULL_TIER=1`. |
| `human_file` | 403 | Replacing an indicator, model or composite the human made. |
| `full_tier_needs_dev_run`, `full_tier_needs_freeze` | 409 | The engine's own full-tier gate. |
| `selftest_failed` | 422 | The file or composite failed its checks; `data.problems` says why. Nothing was installed. |
| `real_event_failed` | 422 | `write_indicator`: look-ahead or a crash on the real event; `data.problems`. Nothing was installed. |
| `syntax_error`, `import_error`, `not_one_strategy`, `not_one_model`, `no_indicator`, `id_mismatch`, `bad_model`, `bad_spec`, `bad_definition` | 422 | The file or definition could not be loaded as what it should be. |
| `exists`, `duplicate_id` | 409 | The file / composite / dataset exists (pass `overwrite`), or another file already uses the id. |
| `unknown_strategy`, `strategy_not_offered`, `unknown_indicator`, `unknown_model`, `unknown_dataset`, `unknown_event`, `unknown_run`, `unknown_job`, `unknown_task`, `unknown_sweep`, `unknown_grid`, `unknown_tool` | 404 | Nothing by that name. |
| `strategy_error`, `plot_failed`, `too_few_trades` | 422 | It ran and failed; the detail says where. |
| `bad_arguments`, `bad_params`, `bad_settings`, `bad_events`, `bad_date`, `bad_id`, `bad_sweep`, `bad_grid`, … | 400 | A malformed request; the detail says which argument and why. |

A dataset build or fit that fails ends its task with status `error` and the reason in `message`. For example, `ROWWISE` means the model's predictions depend on the batch.

## 11. For the human: controls and what gets written

- **What the tools write:**
  - `Terminal/replay_terminal/indicators/<file>.py`, `strategies/<id>.py`, `models/<id>.py` (`write_indicator`, `write_strategy`, `write_model`). They are git-tracked folders, so agent files appear as untracked files until you commit or delete them.
  - `Terminal/replay_terminal/user/composites.json` (`save_composite`, beside your own composites).
  - `Terminal/replay_terminal/user/datasets/`, `user/models/` (datasets, fits), `user/backtests/` (saved runs, as the terminal makes them).
  - `Terminal/replay_terminal/user/agent/`:
    - `authored.json`: what an agent wrote;
    - `*_backups/`: the previous version of any file replaced;
    - `charts/`: chart files.
  - `Terminal/replay_terminal/user/strategy_library.json` (log entries and run notes only).
  - `Terminal/replay_terminal/findings/<date>-<slug>.json` (`record_finding`): the findings library, **tracked in git**, one file per finding so sessions never edit the same file. A new finding appears as an untracked file until committed; an amendment changes that file.
    Evidence entries are links: one path per entry (committed, repo-relative), or `run:<hash>` for a saved batch run. `test_fileview.py` fails on anything the Terminal cannot open.
  - `user/agent_runs/` (`agent/runs.py`): what each agent did, step by step, read from its own transcript when the Backtest page's **Agent runs** tab opens; clear `description`s on your commands make it readable. `thoughts.jsonl` in it is what `record_thought` appends to.
  - `Terminal/replay_terminal/agent_accounts/<run id>.json` (`agent/thinking.py` has the format): a run's question, answer, lessons and each agent's line of thought, written up afterwards from the transcripts and labelled so on the page; tracked in git. Write one only for a run whose agents did not record their thoughts, and point every thought at the steps it rests on.
  - `Terminal/replay_terminal/cache/market/` (the panels, deletable).
  
  Market data is read-only.
- **To remove an agent's work:**
  - delete its file in `indicators/`, `strategies/` or `models/`;
  - remove a composite in the terminal's composite menu;
  - delete `user/models/<id>/` to drop a fit and its `model_` indicator.
- **`RT_AGENT_FULL_TIER=1`** in the environment of the MCP / CLI process (or of the terminal server, for HTTP) lets an agent start full-tier runs, sweeps, grids, datasets and charts.
  It is **on** in `.mcp.json` and `run_terminal.bat`; remove the line there and restart to switch it off. From the CLI, set it in the shell. Runs still need a dev run of the same configuration and
  `ack_frozen: true`. The held-back final slice is the agent's discipline: only 2025 is refused by the tools.
- **`RT_AGENT_EDIT_HUMAN=1`** lets an agent replace indicator, model and composite files it did not write. Leave it unset by default.
- **`RT_RESULTS_BASE`** (default `http://127.0.0.1:8765`) is the address used in `results_url`.
- **These guardrails are procedural, not a security boundary.** An indicator, model or strategy file is Python and runs with your permissions when it is loaded, and an agent with shell access could edit files directly. The tools make the right path the easy one and keep a record of what was done.

## 12. Known limits

- **Library write race.** Two processes (say, the MCP server and the terminal server) can both write `strategy_library.json` and `composites.json`. Each write is atomic, but two writes
  at the same instant can lose one. This is rare in practice.
- **Fills.** Marketable fills are at the touch with no depth, queue or partial-fill model (D11); costs are a lower bound. Resting orders (`Plan.limit`, `Exits.take_*`) are inferred from a tape without our order, bracketed by `limit_fill` `through` (conservative) and `queue` (optimistic); see KNOWN_LIMITS.md.
- **The market panel.**
  - Only archived momentum names are in it, so it is selection-conditioned (§2).
  - Its 1-second bars lag the tape by up to a second.
  - It has no halts and no print filter for other names.
  - Building it costs 3-5 s per new date; it is then cached.
- **Strategy dependencies.** A strategy's dependency scan finds indicator ids written literally in its file.
- **Model folds are strict.** On the dev sample, few rows survive the ticker-blocking. On the full universe a fold keeps about a third to a half of the earlier events (2021-2024).
- **No Control Standard battery.** There is no built-in positive control or blindness test. Build them as runs and sweeps.
