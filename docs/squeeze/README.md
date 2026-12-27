# Squeeze strategy: index

Start with **[Squeeze-Guide.pdf](Squeeze-Guide.pdf)**: the version going forward, the evidence, what was rejected, the steps before paper trading and the decisions that are Cooper's.
The PDF is printed from `Squeeze-Guide.html`; edit the HTML, then print it again (last command below).

**Version going forward:** `squeeze_watchlist_breakout` with `list = live`, every other setting at its default, fill engine 3. The rules are frozen in [DEMO_RULES.md](../../research/squeeze_live/DEMO_RULES.md) (a draft until Cooper agrees).

## The work, in order
Each line is also a page in the Terminal's Studies tab, with charts: `Terminal/replay_terminal/studies/squeeze/`.

| Study | Outcome | Plan and code | Results |
|---|---|---|---|
| 01 Buying squeezes | rejected | `research/squeeze_long/` | `results/squeeze_long/` |
| 02 Settlement clock, 03 delivery fails | rejected | `research/squeeze_long/` | `results/squeeze_long/` |
| 04 All the ingredients together | rejected as an entry | `research/squeeze_stars/PLAN.md` | `results/squeeze_stars/` |
| 05 Watchlist plus breakout, 06 in the Terminal | **the strategy** | `research/squeeze_stars/PLAN_watchlist.md` | `results/squeeze_stars/watchlist_*`, `terminal_*` |
| 07 Winners and losers, 08 sizing, 09 buying back | rejected | `research/squeeze_stars/PLAN_winners.md`, `PLAN_sizing.md`, `PLAN_reentry.md` | `results/squeeze_stars/` |
| 10 Pre-market, evening, overnight | overnight hold is a lead | `research/squeeze_stars/PLAN_hours.md` | `results/squeeze_stars/hours_*` |
| 11 Fill bug | fixed | | |
| 12 Getting in earlier | rejected | `research/squeeze_early/` | `results/squeeze_early/` |
| 13 Sizing and blended exits | a lead | `research/squeeze_book/` | `results/squeeze_book/` |
| 14 Wider watchlist | rejected | `research/squeeze_wide/` | `results/squeeze_wide/` |
| 15 Quick trades | rejected | `research/squeeze_quick/`, `research/squeeze_rest/` | `results/squeeze_quick/`, `results/squeeze_rest/` |
| 16 Scored live, morning data | works on past days | `research/squeeze_live/PLAN.md`, `PLAN_morning.md` | `results/squeeze_live/` |
| 17 Orders and faults | rules set | `research/squeeze_live/PLAN_orders.md`, `PLAN_stop_trigger.md`, `PLAN_market_counts.md` | `results/squeeze_live/` |
| 19 Live signal, orders, evening check | the backtest's 50 trades again | `research/squeeze_live/PLAN_signal.md`, `PLAN_order_code.md`, `PLAN_evening.md` | `results/squeeze_live/` |
| 18 The version going forward | reference run | this folder | `Terminal/replay_terminal/studies/squeeze/data/` |

The findings, with what was not tried, are in `Terminal/replay_terminal/findings/` (files with "squeeze" in the name).

## The code that would run live
| File | Does | Does not |
|---|---|---|
| `Terminal/replay_terminal/live/squeeze_score.py` | scores each closed minute and says which stocks join the list | connect to data |
| `Terminal/replay_terminal/live/squeeze_signal.py` | gives the buy signals, and says why every other listed stock was passed over | connect to data, send orders |
| `Terminal/replay_terminal/live/orders.py` | buys, keeps the stop at the broker, sells once, recovers after a restart, raises alarms | connect to a broker |
| `Terminal/replay_terminal/live/pretend_broker.py` | a broker for tests that misbehaves on purpose | |
| `Terminal/replay_terminal/live/runner.py` | runs one whole day: score, signal and orders on one stream, all in a journal | connect to anything |
| `Terminal/replay_terminal/live/evening.py` | replays a recorded day and lists every difference | record the day |
| `Terminal/replay_terminal/live/morning.py` | prepares and dates the slow inputs of a past day | prepare today, download anything |
| `Terminal/replay_terminal/live/squeeze_model.npz` | the frozen model and its cut | |
| `Terminal/replay_terminal/strategies/squeeze_watchlist_breakout.py` | the buy and sell rules, for the backtest | run live |

## Repeat the checks
Run from the project folder.

The 50 trades under order faults, and with other kinds of stop:
```powershell
.venv\Scripts\python.exe research\squeeze_live\order_rules.py
```
```powershell
.venv\Scripts\python.exe research\squeeze_live\stop_trigger.py
```
The live buy signal on all 1,218 list days (four parts one after another, about 8 minutes, then the table):
```powershell
0..3 | ForEach-Object { .venv\Scripts\python.exe research\squeeze_live\signal_replay.py run $_ 4 }; .venv\Scripts\python.exe research\squeeze_live\signal_replay.py report 4
```
The whole day (score, signal, orders) on the 49 sessions of the reference trades:
```powershell
.venv\Scripts\python.exe research\squeeze_live\runner_replay.py 0 1
```
1,000 afternoons with faults (any other first number gives new ones):
```powershell
.venv\Scripts\python.exe research\squeeze_live\orders_faults.py 10000 1000
```
The evening check with ten planted errors on one past day (0, 1 or 2):
```powershell
.venv\Scripts\python.exe research\squeeze_live\evening_check.py 0
```
The tests of the live parts:
```powershell
.venv\Scripts\python.exe -m pytest -q Terminal\replay_terminal\tests\test_squeeze_score.py Terminal\replay_terminal\tests\test_morning.py Terminal\replay_terminal\tests\test_squeeze_watchlist.py Terminal\replay_terminal\tests\test_squeeze_signal.py Terminal\replay_terminal\tests\test_squeeze_orders.py Terminal\replay_terminal\tests\test_squeeze_evening.py
```
The morning inputs of one past day:
```powershell
.venv\Scripts\python.exe -m Terminal.replay_terminal.live.morning 2024-04-04 --out day.json
```
Every chart in the Studies tab builds:
```powershell
.venv\Scripts\python.exe -m Terminal.replay_terminal.backtest.studies check squeeze
```
What other counts of the market would change (two parts, then the table):
```powershell
.venv\Scripts\python.exe research\squeeze_live\market_counts.py "E:/Trading Research/data/squeeze_replay" score 0 2
```
```powershell
.venv\Scripts\python.exe research\squeeze_live\market_counts.py "E:/Trading Research/data/squeeze_replay" score 1 2
```
```powershell
.venv\Scripts\python.exe research\squeeze_live\market_counts.py "E:/Trading Research/data/squeeze_replay" report 2
```
Print the guide again:
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --headless --no-pdf-header-footer --print-to-pdf="$PWD\docs\squeeze\Squeeze-Guide.pdf" "$PWD\docs\squeeze\Squeeze-Guide.html"
```

## The replay data
`E:\Trading Research\data\squeeze_replay` holds the prepared arrays that the `research/squeeze_*` scripts take as `DIR` (758 MB, with `SHA256SUMS.txt`). They were copied there on 2026-12-26 from a temporary folder. The main ones: `bars.npz` and `ev2.parquet` (minute bars and stock-days), `stars.parquet` (the 25 inputs), `slow_morning.csv` (morning inputs), `list_*.csv` (each version of the watchlist).
