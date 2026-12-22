# Mom_db research: standing rules

Work autonomously: decide, do the work, report at the end. Ask only when a rule under "Guards" blocks the work, or when
something would spend money, delete data or go outside this project. Explore freely. Nothing is a closed question: earlier
negative results are evidence about one approach on one dataset, not bans.

## Data
- **Never write to D:** (failing drive). Older scripts and notebooks still have D: paths hardcoded, so search a script for
  `D:` before running it: `git grep -nEi "d:[\\/]" -- <file>`.
- Data root `E:\Trading Research\data`; database `E:\Trading Research\data\duckdb\main.duckdb`. `src/data/paths.py` resolves
  both (`MOM_DB_DUCKDB_PATH` > `MOM_DB_DATABASE_ROOT` > default).
- **Read `docs/data/Data-Rules.md` before querying the data outside the Terminal, or building a universe, cross-session return
  or fundamentals join.** The traps that matter most:
  - Universe = inner join to `momentum_events_canonical` where `in_scope = TRUE`. The tick tables contain rows outside it.
  - Never compute with the price or volume columns of `momentum_events`: their split adjustment is inconsistent.
    `momentum_pct` is the one exception, for selecting and stratifying events. Measure from the tick tables.
  - Raw tick prices are not split-adjusted, so a return across sessions can be a corporate action. Report it with and without
    the flagged extremes.
  - `trade_data/` is off limits. `daily/`, `minute/`, `second10/` and `quote_data/` are for baselines only.
- `filtered_trades` and `filtered_quotes` hold billions of rows: query them with DuckDB SQL, never load them whole into pandas.
- The environment is offline: no package installs or downloads unless Cooper asks. Spending always needs Cooper's yes.

## Guards (they stop us fooling ourselves)
- **2025 is sealed.** It is read once, after the whole book is frozen. 2024 has already been read, so it is not a fresh test.
- **No look-ahead.** Lag every feature by realistic pipeline latency. Split by time, never at random; anything fitted, tuned
  or selected also keeps each ticker on one side of the split.
- **Pay the costs.** Cross the spread (effective, not quoted), and hold through halts to the reopen. Shorts are allowed, and
  also pay locate and borrow (the Terminal's settings default to 0, so set them), respect the short-sale restriction, and are
  checked for the squeeze days the universe filter drops.
- **Cluster uncertainty by ticker**, and give n with every number.
- **Never report the best of many runs as the result.** Say how many were tried.
- **Exploration and confirmation are different things.** Exploration needs no plan or approval: label it exploration. A
  confirmation test has its hypothesis, rule and pass/fail line committed before its outcomes are read, uses a committed
  config, and runs on data the idea has not seen.
- **Match controls to the claim.** Before calling an effect real, run the controls that could prove it wrong (random entry,
  shuffled labels, a planted effect, a parameter sweep). Not every claim needs all of them.
- **No guessing the trade side from the consolidated tape.** An exchange's own reported side against its own book is allowed.
- **The archive kept only selected events.** It can answer "how much would this change if an input were wrong?", not "which
  events would another selection rule have picked?".

## A signal never has to work everywhere (Cooper, 2026-12-22)
The question is when and where it has predictive power. A weak or zero average is not an answer by itself.
- Before reporting "no predictive power", look at the conditions it might depend on (phase of the move, horizon, time of
  day, spread, price, activity, size of the signal, halts). Report where it works, where it does not, how often those
  conditions occur, and whether the edge there clears costs.
- Write the list of conditions down before reading outcomes, and report every one looked at, not only the winners.
- Find the conditions on one period and confirm them on another that was not used to pick them. With enough slices, some
  will look good by luck.
- Conditions must be knowable at decision time.
- Say exactly what was tested. "Did not predict X at time Y" is never written as "has no predictive power".

## How we work
- **The Replay Terminal is where research happens.** Its guide is `Terminal/replay_terminal/AGENTS.md` (the `guide` tool). If
  it cannot do what a study needs, extend it, with tests, rather than working around it in a side script.
- **The findings library is the record.** Read it (`findings`) before starting a study, and add to it (`record_finding`) as
  you learn: what was looked at, on which data, what was found with n and the interval, what was not tried, and the evidence.
  When repeating an earlier question, say what is different this time.
- The dev sample (`config/dev_sample_v3.json`, 50 events, never reseeded) is for catching bugs cheaply. It is too small to
  judge most ideas, so go to a larger sample when the question needs one.
- Show the distribution, not only the average, for any result that matters. Do not hide outliers.
- Research code goes in `research/<topic>/`, reusable code in `src/`. Universe flags are defined once, in
  `src/data/canonical.py`. `archive/`, `hawkes-ofi-impact/` and `scanner-epg-momentum/` are read-only.
- Write to Cooper in plain words. Never use a bare decision number or study code; say what it was.

## Git
- **A session that edits files works in its own worktree.** Run
  `.venv/Scripts/python.exe tools/session_worktree.py new <topic> [--base <ref>]`, then call `EnterWorktree` with the printed
  path. Read-only sessions can stay in the main checkout. Never switch branches, stage or commit there.
- Finish with `tools/session_worktree.py remove <topic>`. **Never delete a worktree folder by hand:** `.venv` and the
  Terminal's `cache/` and `user/` are links to the main checkout's, and a recursive delete can follow them.
- Stage files by name, never `git add -A`, `git add .` or `git commit -a`. Commit at real checkpoints and push the branch.
- `master` changes only by pull request, or by a local `--no-ff` merge when Cooper asks. Never force-push a shared branch or
  skip hooks without being told to.
- The replay-terminal MCP server runs the main checkout's code, not the worktree's.

## Where things are
- Data layout: `docs/data/Schema.md`. Data rules: `docs/data/Data-Rules.md`.
- History, not instructions: `docs/Universe-Decisions.md` (what D1 to D43 mean), `docs/Agent_Prompt_Standard.md`,
  `docs/Claude-Code-Operating-Plan.md`, `docs/Research-Library-Map.md`, `docs/Open-Items-Register.md`,
  `docs/Mom-DB-Strategy-Research-Program.md`, `prompts/`. Any process, approval gate or ban in them no longer applies.
