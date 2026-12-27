# Demo rules, DRAFT (not in force until Cooper agrees and the commit is noted below)

Agreed on: ______  Commit: ______

**Before day one:** steps 1 to 7 of `docs/squeeze/Squeeze-Guide.pdf` are done. Steps 2, 5 and 6 (buy signal, order code, evening check) are done on past days and a pretend broker. The morning step still prepares past days only, and nothing is connected to live data or to a broker.

## What is frozen
- Strategy `squeeze_watchlist_breakout` with its default settings and `list = live`: 25% trailing stop, no fixed stop, out at 15:55, $2,000 a trade, entries 09:35 to 15:00. The failed-breakout sale and its buy-backs stay off.
- Score `Terminal/replay_terminal/live/squeeze_model.npz` (sha256 starts 18fb51c1b6c23a79), join cut 0.0081. Fill engine 3.
- Stocks: US common stocks and ADRs only, as in the backtest. No warrants, preferred shares, units, rights or funds, neither traded nor counted in "other stocks up 50%" and "stocks that doubled this week".
- Every signal is taken, also when another stock is held. In the backtest two stocks were bought on the same day once in two years; the account must have room for at least four positions.
- Inputs from the morning step, `live/morning.py`, as of 09:25 New York. Any change to the above starts a new demo from zero.

## Every morning
1. Update the source files, run the morning step for today. It must print today's date.
2. Read its list of missing and stale inputs. An unknown share count is normal (the model was fitted with unknowns). Do not trade a stock with no prior close.
3. No file for today by 09:30, or a source older than its normal publishing rhythm: no trading that day. Write it down.

## Orders
- Entry: market order as soon as the minute closes with a signal. Only when not already holding the stock; after a sale, a fresh signal later the same day counts again, as in the backtest.
- On the fill, place a stop order at the broker for the whole position, 25% under the highest bid since the fill. Raise it once a minute, never lower it. It may be set off by the bid or by the last trade: on the 50 backtest trades this changed 2 (`results/squeeze_live/stop_trigger.txt`).
- Also watch every quote ourselves and sell at the same 25%. Cancel the other order first, so that the position is never sold twice.
- 15:55: cancel the stop, sell at market.
- Rejected exit: send again at once, then every 5 seconds, and raise an alarm after the third.
- Halt: hold, leave the stop in place, sell at the reopen if the stop is through. If the halt runs to the close, sell at the next regular open and record it as an exception.
- No data for 60 seconds outside a halt: no new entries, leave the broker's stop in place, alarm. At 15:55 sell with or without data.
- The buy order carries its own stop at the broker, 25% under the ask, so that the stock is protected from the first share. A broker that cannot do this is not suitable. (Added 2026-12-27.)
- After three rejected sales the stop goes back in, under the market if the price has already fallen through it, and the sale is tried again after 30 seconds; after 5 seconds if that stop is refused too. (Added 2026-12-27.)
- A position for which the broker takes no stop within 45 seconds is sold. (Added 2026-12-27.)
- On any restart: read positions and orders from the broker first; trust the broker over our own record.

## Stop trading and look
- Any position without a stop at the broker for more than 60 seconds, any wrong size, side or stock, any position left overnight without a halt.
- Loss from the highest point of the account above 11,600 bp of one trade's size ($2,320 at $2,000 a trade). In the backtest's own trades, 1 in 20 runs of 30 trades does worse, so this is a reason to look, not proof that the edge is gone.

## Pass mark
A demo cannot show that the strategy makes money. It trades about twice a month. If the edge is exactly as in the backtest, 16% of 10-trade demos still lose; if there is no edge at all, 46% still win. So profit is reported and is **not** a pass line.

At least 60 trading days **and** 10 trades (about 5 months), and all of:
1. **Same list.** Each evening, score the recorded day again from its stored tape. At least 99% of scored stock-days agree on listed or not, and 98% of joins fall at the same minute. (About 2 joins a day, so about 140 joins in 60 days.)
2. **Same trades.** Every trade in the evening replay was taken live and no other was. A miss counts, whatever the cause.
3. **Same prices.** Fill against the simulated fill, both sides added: median not worse than 25 bp, mean not worse than 100 bp. A demo account's fills are themselves simulated, so this tests our timing, not real liquidity.
4. **No stop event** from the first bullet above in the last 30 trading days.

The numbers in 1 to 4 are chosen by judgement, before any demo day exists.

## Known limits
- 2025 has not been read. It can be read once, for the frozen set above, and only when Cooper says so.
- The archive holds only days of big movers. A live scan sees every stock, so the counts "other stocks up 50%" and "stocks that doubled this week" can differ. Counting 5 more stocks up 50% at all times would drop 14 of the 50 backtest trades (`results/squeeze_live/market_counts.txt`), so the counting rule must be written here before the demo starts: ______
- Results rest on few trades: without the best five of 50 the average is +97 bp.
