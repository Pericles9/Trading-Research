# The live buy signal (written before any replay result was read)

**Question.** Can the buy rule be decided once a minute from only what has arrived, and does it give the reference run's trades (run 0c18bcf72458, 50 trades on 1,218 list days of 2023-24)?

**Built.** `Terminal/replay_terminal/live/squeeze_signal.py`: raw trades, raw quotes and halt messages in; buy signals out, with the reason every other listed stock was passed over.

**Known before the replay, from reading the backtest's code**
1. The backtest's halts are found from the whole day's tape. It never buys inside a halt, also when nobody could have known yet that the halt had begun. A live system learns of it later.
2. The gain on the day uses the exchange's official close. The score uses the last regular-hours trade of the prior session, and that is what the morning step prepares.

**Test 1, the code (pass or fail).** All 1,218 list days from raw ticks, with the backtest's own prior close, and each halt announced when it starts. The signals go through the backtest's own fill engine and exits.
Pass = the same 50 trades: same stock-day, same decision minute, same entry and exit time and price, and no other trade.

**Test 2, what a live morning would have (a measurement, no pass line).** The same with (a) the morning step's prior close, (b) each halt announced when the tape first shows it, (c) both. Every trade that appears, goes or moves is listed.

**Test 3, the whole chain (pass or fail).** On the sessions of the 50 trades: score and signal together from raw ticks of every stock-day of the session, joins made by the live scorer and not read from the list file. Pass = the same 50 trades.

**Label.** This tests the code, not the edge. No setting is tuned. 2025 is not read.
