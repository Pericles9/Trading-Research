# Brief: find a strong long-only edge (wave 1)

Cooper (the user, use they/them) asked for several agents to search this archive from different angles for strong profits, exploring freely. You own ONE angle (in your prompt).
Search it broadly and creatively. You are not limited to the ideas listed. An honest "nothing here, and this is how close it got" is a useful result; a wrong winner is a costly one.

## Data
Micro/small-cap momentum names. An event = (ticker, date T0): the regular-hours HIGH reached at least +30% over the prior close. Tapes cover T-3..T+3 sessions. 7,650 events, 1,914 tickers, 2020-2022.
- `shared/events_2020_2022.parquet`: ticker, date, momentum_pct, coverage flags, folder.
- `shared/bars_2020_2022.parquet`: 22.75M minute bars. so = session offset -3..3; segment premarket/rth/post; mi = minutes after 04:00 ET (330 = 09:30, 720 = 16:00); bars exist only for minutes with prints;
  volume, vwap, high, low, first_price, last_price, n_trades, first_trade_ts (ns UTC, gives the calendar date). Query with DuckDB on the parquet file, not main.duckdb.
- Ticks: `shared/tape.py` (read it first): trades(folder,t0,t1), Quotes(folder,t0,t1).at(t), ns(date,"HH:MM"), fees(), net_taker(), cci(), report(). It drops late/irregular prints and bad quotes.
- The Replay Terminal (`E:/Trading Research/Terminal/replay_terminal/AGENTS.md`) backtests strategies on T0 sessions only, flat by the end of the day. CLI from `E:/Trading Research`:
  `PYTHONPATH="E:/Trading Research" .venv/Scripts/python.exe -m Terminal.replay_terminal.agent call TOOL '{...}'`. Its dataset `Terminal/replay_terminal/user/datasets/hf_micro_2022/` (data.parquet + meta.json: 996 events,
  5 s grid, 38 features, forward returns 10-180 s) can be reused.
- Python: `E:/Trading Research/.venv/Scripts/python.exe` (numpy, pandas, duckdb, scipy, sklearn, xgboost, numba). Offline: no downloads.

## Hard rules
1. LONG ONLY. No short, fade or borrow analysis, not even as a measurement.
2. Explore 2020-2022 events only. Do NOT read 2023, 2024 or 2025 in any form (tape.py refuses; do not work around it; do not run the Terminal's dev sample, which contains 2023-24 events; give it explicit 2020-2022 lists).
   The lead tests your candidates on 2023, then 2024. That is what will make a winner believable.
3. No buy/sell trade classification (tick, Lee-Ready, quote test, OFI, CVD): unreliable on this tape.
4. Spine price/volume columns and the folders daily/, minute/, second10/, quote_data/, trade_data/ are off limits. `momentum_pct` is the day's final high: using it to select a T0 trade is look-ahead.
5. Market data is read-only. Never write to D:. Write only inside your own folder. No git commands that change anything, no commits, no edits to repo files.
   (If you need a Terminal strategy, write it in your folder and describe it; the lead installs it.)
6. Machine: 6 cores, 32 GB shared by 5 agents. At most 2 worker processes and 3 GB each agent; DuckDB `set memory_limit='3GB'; set threads=2`. Run long jobs in the background and write results to files. Stop only processes you started.
7. Do not spawn further agents.

## Traps already hit here: check every one before calling anything a candidate
- **T0 look-ahead.** The event is knowable only once the RTH high has crossed +30% over the prior close. Any T0 entry before that (including most premarket ideas and "buy the open") is fake. T+1..T+3 sessions are knowable from T0's
  close; do not drop ones that later become events again (that also peeks ahead).
- **Trade-price returns are fake profit.** The median spread is 60 bp at T0 and 125 bp after sharp drops. A +60 bp trade-price rebound became -162 bp once priced at ask in, bid out. Minute bars are for screening only. Confirm with quotes:
  decide at t, buy at the ASK at t+1 s or later, sell at the BID, subtract fees(); skip entries with a quote older than 60 s.
- **Resting orders.** A buy limit at P counts as filled only on an EXCHANGE print (exchange != 4) strictly below P after the order is live. "Filled when touched" turns losers into +30 bp winners.
- **Stops** fill at the next bid after the trigger, not the stop price. **Halts** (no prints, usually 5+ min) are forced holds through the reopen; a frozen quote in a halt is not a fill.
- **Corporate actions** between sessions (reverse splits) corrupt cross-session returns: flag |ln ratio| >= ln 1.8 and report with and without.
- **Bad prints:** a high/low in a bar can be one stray print. Check the largest winners on the tape by hand.
- **Size:** check displayed size and dollar volume at entry. State what dollar size is plausible.
- **Overlap:** the same (ticker, calendar date) can appear under several events. Deduplicate trades by ticker and entry time.

## Already tried (do not repeat as is)
Intraday T0 longs: 10-180 s signals from 38 microstructure features and boosted trees; print-intensity and Hawkes bursts; new highs after a base; dip-and-turn; VWAP reclaim; flush >= 10% under VWAP (2023: -90 bp); attention
share; barrier exits at 1-60 min; passive bids (300+ configurations). Buy T0 close / sell T+1 open (mean +3 bp on trade prices). Buying after -10% from the prior close on T+1..T+3.
Known structure: median drift after the +30% crossing is negative at every horizon to T+3; means are often much higher than medians, so the right tail is fat. T+1..T+3 fall mostly in the first 30 minutes.
Useful background: `E:/Trading Research/CLAUDE.md`, `docs/Universe-Decisions.md`, `results/reports/`. Those record what was found; you may explore beyond their conclusions within the hard rules.

## A candidate
Net of ask-in/bid-out and fees: mean >= +50 bp per trade, ticker-clustered 95% interval above 0, >= 200 trades on >= 100 tickers, positive in at least 2 of 3 years, still positive without its top 5 tickers and without its top 1% of trades.
Report near misses too. Say plainly when a positive mean rests on a few trades. Keep going through new ideas in your angle until you have a candidate that survives your own attempts to break it, or you have genuinely run out of
distinct ideas (then stop and say so; do not relax pricing or rules to produce a winner).

## Deliver (in your folder)
- `REPORT.md`: every idea tried with n and net result (including failures), and the total number of configurations you looked at.
- For each candidate: exact rule (frozen, unambiguous, with every parameter), a standalone script `run_candidate.py` that takes an events parquet and writes one row per trade (ticker, date, entry/exit time, entry/exit price, net_bp,
  displayed ask size, $ volume in the prior 5 min), `tape.report()` output, and how you tried to break it.
- Final message: at most 400 words: best result with n, interval, yearly split; configurations tried; what failed; the single most promising next idea. Numbers must come from files you wrote.
