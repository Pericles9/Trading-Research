# Replay Terminal: the agent interface

This file is for AI agents (Claude Code, or any agent that can speak MCP, run a shell command or send HTTP) that build and backtest strategies on the Replay Terminal, and for the human who
connects them. The `guide` tool returns this file. The strategy contract itself is generated from the code by `strategy_docs`; this file does not repeat it beyond what you need to start.

The research program behind this tool is phase-gated and has a human approving authority (Cooper). You can build, test and record. You do not decide what a result means, and you do not
widen what a strategy is run on. Those calls are the human's.

## 1. Connecting

There is one set of tools (`agent/tools.py`), served three ways. All three use the same code, with the same rules, the same saved runs and the same strategy library.

| Way in | Command / address | Use it when |
|---|---|---|
| **MCP (stdio)** | `python -m Terminal.replay_terminal.agent mcp` | You are an MCP client (Claude Code, Claude Desktop, other agents). The repository's `.mcp.json` registers it for Claude Code as `replay-terminal`. |
| **CLI (JSON)** | `python -m Terminal.replay_terminal.agent call TOOL '{"arg": ...}'` | You can run shell commands. Prints `{"ok": true, "result": ...}` or `{"ok": false, "error": CODE, "detail": ...}` (exit 1). `-` reads the arguments from stdin. |
| **HTTP** | `POST http://127.0.0.1:8765/api/agent/call/TOOL` with the arguments as a JSON body; `GET /api/agent/tools` | The terminal server is running and you want your batches in its queue (the Backtest panel shows them). |

The CLI and MCP need no server. They load the data themselves, read-only, from `E:\Trading Research\data`. Run them from the repository root with the project's interpreter
(`.venv/Scripts/python.exe`), or put the repository root on `PYTHONPATH`. The first tool call in a new process takes about 30-40 s, because it loads the event catalog and self-tests every
indicator and strategy. Later calls in the same process are fast.

**Claude Code.** `.mcp.json` at the repository root declares the server. Claude Code asks once whether to enable project MCP servers; approve `replay-terminal`. To add it for every project
instead: `claude mcp add replay-terminal -- "E:/Trading Research/.venv/Scripts/python.exe" -m Terminal.replay_terminal.agent mcp` (with `PYTHONPATH=E:/Trading Research`).

**Other MCP clients.** Command `E:/Trading Research/.venv/Scripts/python.exe`, arguments `-m Terminal.replay_terminal.agent mcp`, environment `PYTHONPATH=E:/Trading Research`.
The server speaks protocol versions 2025-06-18, 2025-03-26 and 2024-11-05, and implements tools only (no resources, no prompts).

**Jobs live in the process that started them.** A batch started over MCP runs in the MCP server's process. Its saved run appears in the terminal (same `user/backtests/`), but the job's live
progress is only visible to that process (`job_status`), not in the terminal's Backtest panel. Over HTTP, jobs share the terminal server's queue. A CLI `call start_batch` waits for its job
to finish, because the job would otherwise die with the process.

## 2. The rules

These are the project's standing rules (`CLAUDE.md`, `docs/Universe-Decisions.md`). The ones marked **enforced** are checked by the tools; you cannot switch them off. The others are yours
to keep.

| Rule | Where it comes from | Enforced? |
|---|---|---|
| **Long only.** There is no short side, no fade variant and no borrow logic. Do not build one by other means. | D5 | Yes: the engine has no short side. |
| **2025 is sealed.** Never read, probe, run or filter into 2025. It is read once, by the human, after the whole book is frozen. | D40 | Yes: every date, list and filter is refused with `sealed`, whatever the terminal's own setting. |
| **Dev sample first.** All development runs on the dev sample v3 (`{kind: "dev"}`, 50 events, seed 42). A short explicit list (≤ 50 events) is exploration (`adhoc`). | CLAUDE.md two-tier execution | Partly: full tier is refused (next row). |
| **Full tier is the human's call.** Anything bigger than the dev sample or a short list, and any filter, is full tier. It needs a finished dev run of the same configuration, a frozen and committed config (`ack_frozen`), and the human's switch `RT_AGENT_FULL_TIER=1` on the process serving you. | CLAUDE.md | Yes: `full_tier_human_only`, `full_tier_needs_dev_run`, `full_tier_needs_freeze`. |
| **No look-ahead.** Read data only through `ctx.value` / `ctx.ind` / `ctx.regime`. Never take a whole-day statistic (`x.max()`, `x[-1]`, `np.roll(x, -k)`, sorting). `fwd`, `z` and `rank` are refused. | CLAUDE.md "lag every feature" | Yes: the replay-equivalence self-test rejects the file (`selftest_failed`). |
| **Every feature is lagged.** The default signal lag is 500 ms and the order latency 500 ms. Lowering them below a realistic pipeline is not a finding. | CLAUDE.md, D5 | No. Report any change you make. |
| **Cross the spread.** Use the `touch` fill model unless you are measuring sensitivity to it. Costs are a lower bound, because depth and queue are not modelled. | CLAUDE.md, D11 | Default. |
| **Costs in bp and cents.** Report net in both. Each trade carries both, and a separate "stack of record" reading. | D19 | The numbers are always there. |
| **Uncertainty clustered by ticker.** Quote the ticker-clustered interval, never a trade-level one, and report n (trades, events, tickers) with every number. | D38, Evidence Standard | Intervals are clustered. |
| **Newest, not best.** Never report the best of many runs as the result. Picking the best is selection and its mean is optimistic. Report every configuration you tried. | Methodology | `list_runs` and `library` show newest first. |
| **No trade signing.** Do not build buy/sell-classified flow, CVD or OFI features. Signing on this tape is unreliable. | Standing feedback | No. |
| **Sensitivity yes, counterfactual re-selection no.** Asking "how much would the result move if this input were wrong?" is fine. Asking "which events would a different selection rule have picked?" needs discarded data the archive does not have. | CLAUDE.md methodology | No. |
| **The human decides.** Status, verdict, tags and free notes in the library are the human's. You add dated log entries and run notes. | Program governance | Yes: `record_note` only writes those. |
| **A backtest here does not reopen D24 / D25.** The long thesis is closed at both ends on the measured record. A positive backtest is something to report, not a reversal. | D24, D25 | No. |

Describe what the results show: shape, location, spread, where groups separate or don't, each with its n. Do not assert a mechanism, a verdict or a next step as settled; offer them as
options for the human.

## 3. Workflow

1. **`guide`** (this file) and **`strategy_docs`**: the contract, the ctx API, the settings and their defaults.
2. **`library`**: what has already been tried. Every strategy, its status, and its newest run. Do not rebuild something that is there; read its log (`get_strategy`).
3. **`list_indicators`** (with a `query`) and **`list_events`** (`{kind: "dev"}`): the building blocks and the events.
4. **`probe`** the expressions you want on two or three dev events. You see exactly what a strategy would see: the same grid, the same lag. Choose thresholds from those distributions,
   not from one chart.
5. **`strategy_template`**, edit `signals()`, then **`write_strategy`**. If it fails, read `data.problems`, fix the cause, and write again. A look-ahead failure names the clock and the
   first trade that differed.
6. **`run_event`** on one dev event to see trades and the skip counts. It is a sanity check, not evidence.
7. **`start_batch`** on `{kind: "dev"}`, with `control_reps: 200` for the random-entry control. Then **`job_status`** with `wait_s: 600` until it is done. As a guide, the shipped
   `intensity_burst` ran the 50-event dev sample with a 50-replicate control in about 15 s on 4 workers, after the process's first-call load. Strategies built on heavier indicators take
   longer.
8. **`get_run`**: the summary, the splits (year, first-seen tickers, segment) and the control. **`get_trades`** for individual trades.
9. **`record_note`**: one log line per thing you tried (what changed, the run hash, what it showed, with n), and a note on the run. A later session, human or agent, reads this to know
   what was done.
10. Report to the human: every configuration you ran (with run hashes), not just the last or the best one. Give the `results_url` of each run, so they can see the figures.

To change a strategy, write it again with `overwrite: true` and a `log` line saying what changed. The old file is backed up and the run hash changes (it covers the source), so earlier
runs stay attached to the version that made them. Their `current` flag goes false.

## 4. Writing a strategy

A strategy is one Python file, `Terminal/replay_terminal/strategies/<id>.py`, defining exactly one strategy whose id is the file name. Minimal working example:

```python
"""One line on the idea."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_burst", name="Agent burst (long)", category="Agent",
          params=(Number("z", "Entry z above", 2.5, min=0.0, max=10.0), Int("hold_s", "Max hold (s)", 180, min=10, max=3600)),
          settings={"session": "rth", "step_s": 5})
def signals(ctx, p):
    """What it does, in a sentence."""
    z = ctx.value("rz(trades_per_min, 900)")          # causal: data stamped at or before (decision time - signal lag)
    return Plan(enter=ctx.rth() & ~ctx.halted() & (z > p["z"]),
                exits=Exits(stop_bp=150, trail_bp=100, max_hold_s=p["hold_s"], flat_at="15:55"),
                size=Size(notional=2000), min_gap_s=60, max_trades=5)
```

- `signals(ctx, p)` runs once per event and returns arrays over the decision grid `ctx.g`. It does not place orders or hold state; the engine plays the Plan against the quotes.
- `ctx.value(expr)` evaluates an indicator, composite or expression (`list_indicators` lists ids, functions and builtins). `ctx.ind(id, **params)` reads one indicator,
  `ctx.regime(spec)` evaluates a regime, `ctx.rth()` is the regular session and `ctx.halted()` marks known halts. NaN compares False, so a signal is off wherever it could not be judged.
- Exits: `stop_bp`, `target_bp`, `trail_bp`, `giveback`, `max_hold_s` and `flat_at`, plus an optional causal `exit` array. Exits are first-class: the program budgets exit research at least
  equal to entry research.
- `ctx.context` holds per-event facts. `tau_ms` is hindsight and must not drive decisions.
- Any session or day anchor the strategy uses (session open, previous close…) must be named in `anchors=(...)` and justified (D5). Burst-relative anchors are the default.
- Set the category to `"Agent"` so the human can tell your strategies apart. `strategy_template` already does this.

Look-ahead is caught by test, not by review. On `write_strategy` the file is run on a synthetic tape cut at several clocks and on the full tape, at two lags, with and without halts. The trades
that closed before each clock must be identical. Anything that reads the future, however it is written, makes them differ, and the file is not installed.

## 5. Reading the numbers

- **Net bp / net cents**: what the simulated fills paid. The trade buys at the ask and sells at the bid after the order latency, so the spread is crossed both ways. This is the realised
  figure.
- **Gross**: mid to mid, before the spread.
- **Stack of record** (`net_stack_bp` / `net_stack_cents`): gross minus the committed round-trip cost (`config/phase_10e.json`, about 71 bp / 2.5¢). Report it beside net. Do not substitute
  one for the other.
- `n` is closed trades. `n_events` and `n_tickers` sit next to it. A run on a handful of tickers is a handful of observations, whatever the trade count.
- `net_bp_ci_by_ticker` is a 95 % bootstrap interval of the mean that resamples whole tickers (D38). A slice with one ticker has no interval.
- `summary.splits` breaks the result down by year, by first-seen tickers and by segment, each with its own n. Read the first-seen slice before trusting a pooled number.
- `summary.control` (when `control_reps` > 0) compares the result with random entry. `p_ge` = (1 + the number of random-entry replicates whose mean is at or above the strategy's) /
  (1 + replicates): small means random entry rarely did as well; near 1 means the strategy did worse than nearly all of them. It is the negative control only: a "beats random" claim also needs a positive control, a null-parameter sweep and a blindness test (Control Standard), which these tools do not run.
- `skipped` (`run_event`) counts the candidates that did not become trades, with the reason (not flat, halt blocked, after flat_at, no quote, outside the session window).

## 6. Tool reference

| Tool | What it does | Main arguments |
|---|---|---|
| `guide` | This file. | — |
| `strategy_docs` | The strategy contract, generated from the code (ctx API, Plan / Exits / Size, settings and defaults, fill models, cost stack, how a trade happens). | `examples` (bool: include the example sources) |
| `list_strategies` | Offered strategies (spec, parameters, settings, sha), and files not offered, with the reason. | — |
| `get_strategy` | One strategy: spec, full source, the human's library record and log, newest runs. | `strategy` |
| `list_indicators` | Indicators (id, outputs, parameters, unit, doc), composites, causal functions, builtins, refused functions. | `query`, `include_params` |
| `list_events` | Resolves an event set: tier, count, tickers, first-seen, years, the events. Runs nothing. | `events`, `limit` |
| `probe` | Expressions on one real event, as a strategy sees them: n, blanks, quantiles, a few points. | `ticker`, `date`, `exprs`, `step_s`, `session`, `points` |
| `strategy_template` | A working starting file for an id. | `strategy`, `name` |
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
| `library` | Every strategy with the human's status / verdict / tags, run counts, last tried, newest run. | — |
| `record_note` | A dated `[agent]` log entry on a strategy, and / or a note appended to a run. | `strategy`, `entry`, `run_hash`, `run_note` |

`tools` (CLI) or `GET /api/agent/tools` (HTTP) prints every tool's full JSON Schema. MCP clients get the schemas from `tools/list`.

**Event sets** (`events`):
- `{kind: "dev"}`: the dev sample v3.
- `{kind: "list", events: ["TICKER:YYYY-MM-DD", ...]}`: an explicit list.
- `{kind: "filter", date_from, date_to, min_momentum, max_momentum, segments, coverage, exclude_eth_dominant, sample, seed}`: full tier.

**Settings** (`settings`): `step_s` (1-60), `signal_lag_ms`, `order_latency_ms`, `fill_model` (`touch` | `next_print` | `eff_spread`), `session` (`rth` | `all` | `pre` | `post`),
`max_stale_ms`, `eff_window_s`.

## 7. Errors

A refused call returns `{error: CODE, detail: "...", data?: {...}}`. Over MCP it is a tool result with `isError: true`; over the CLI it exits 1; over HTTP it comes with the status below.

| Code | Status | Meaning |
|---|---|---|
| `sealed` | 403 | A 2025 date, list entry or filter (D40). |
| `full_tier_human_only` | 403 | A full-tier event set without the human's `RT_AGENT_FULL_TIER=1`. |
| `full_tier_needs_dev_run`, `full_tier_needs_freeze` | 409 | The engine's own full-tier gate. |
| `selftest_failed` | 422 | `write_strategy`: the file failed its checks; `data.problems` says why. Nothing was installed. |
| `syntax_error`, `import_error`, `not_one_strategy`, `id_mismatch` | 422 | `write_strategy`: the file could not be loaded as one strategy with that id. |
| `exists`, `duplicate_id` | 409 | `write_strategy`: the file exists (pass `overwrite`), or another file already uses the id. |
| `unknown_strategy`, `strategy_not_offered`, `unknown_event`, `unknown_run`, `unknown_job`, `unknown_tool` | 404 | Nothing by that name. `strategy_not_offered` carries the registry's reason. |
| `strategy_error` | 422 | The strategy raised while running; the detail gives the file and line. |
| `bad_arguments`, `bad_params`, `bad_settings`, `bad_events`, `bad_date`, `bad_id`, … | 400 | A malformed request; the detail says which argument and why. |

## 8. For the human: controls and what gets written

- **What the tools write:**
  - `Terminal/replay_terminal/strategies/<id>.py` (`write_strategy`);
  - `Terminal/replay_terminal/user/agent/strategy_backups/` (the previous version of any file replaced);
  - `Terminal/replay_terminal/user/backtests/` (saved runs, as the terminal makes them);
  - `Terminal/replay_terminal/user/strategy_library.json` (log entries and run notes only).
  
  Nothing else. Market data is read-only.
- **To remove an agent's strategy**, delete its file in `strategies/`. Its runs and notes stay in the library as "not offered".
- **`RT_AGENT_FULL_TIER=1`** in the environment of the MCP / CLI process (or of the terminal server, for HTTP) lets an agent start full-tier runs. These still need a dev run of the same
  configuration and `ack_frozen: true`. Leave it unset by default.
- **`RT_RESULTS_BASE`** (default `http://127.0.0.1:8765`) is the address used in `results_url`.
- These guardrails are procedural, not a security boundary. A strategy file is Python and runs with your permissions when it is loaded, and an agent with shell access could edit files
  directly. The tools make the right path the easy one and keep a record of what was done.

## 9. Known limits

- Two processes (say, the MCP server and the terminal server) can both write `strategy_library.json`. Each write is atomic, but a log entry written by one at the same instant as a note
  written by the other can be lost. This is rare in practice.
- Sweeps, parameter grids, walk-forward and the Monte Carlo cards are in the terminal (Backtest panel, results page), not in these tools yet. Run one batch per configuration instead, and
  report every one.
- Fills are at the touch with no depth, queue or partial-fill model (D11). Costs are a lower bound.
