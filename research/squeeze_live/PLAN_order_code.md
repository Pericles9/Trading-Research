# The order code (written before any run of the fault test was read)

**Built.** `Terminal/replay_terminal/live/orders.py`: signals, quotes, halts and the broker's answers in; orders out. `live/pretend_broker.py`: a broker that misbehaves on purpose. Neither connects to anything.

**Rules.** Those of `DEMO_RULES.md`. Three added here, because the draft leaves a gap without them:
1. The buy order carries its own stop at the broker (25% under the ask), so that the stock is protected from the first share even if the connection drops at that moment. A broker that cannot do this is not suitable.
2. After three rejected sales in a row the stop goes back in, and the sale is tried again 30 seconds later.
3. A position that the broker will not accept a stop for within 45 seconds is sold.

**Test 1, same exits (pass or fail).** The 50 reference trades, every quote fed one at a time, with a pretend broker that fills like the backtest and whose own stop is asleep.
Pass = the same exit reason, time and price on all 50.

**Test 2, faults (pass or fail).** At least 4,000 simulated afternoons, each with one fault, two faults at once, or none, at random times: rejected buy, rejected sale, rejected stop, filled in pieces, answers lost, answers twice,
order arrived but the answer did not, connection down, data lost, halt while holding, halt into the close, restart while holding (with and without our own saved record).
Judged on the BROKER's books, not on ours. Pass = none of these ever:
- shares held for more than 60 seconds in a row with neither a stop nor a sale working for all of them;
- more shares bought than ordered, or a buy without a signal;
- shares sold that were not held;
- shares held after 16:00 without a halt running into the close.

**Exempt, and counted apart:** time while the connection to the broker is down. Nothing can be sent then.
**Label.** This tests the code. Faults found and fixed on the way are reported, with the number of runs.
