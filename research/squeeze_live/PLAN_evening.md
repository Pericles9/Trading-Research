# One runner for the day, and the evening check (written before any run was read)

**Built.** `live/runner.py`: morning file, rows, halts and a broker in; joins, signals and orders out, all written to a journal. The same code runs live, dry and in a replay. `live/evening.py`: replays a recorded day through a fresh
runner with a pretend broker and compares it with the day's journal and with the broker's own statement.

**Test 1, the runner (pass or fail).** The sessions of the 50 reference trades, whole chain from raw ticks, morning inputs, broker's stop asleep. Pass = the same 50 trades, same time and price of buy and sale.

**Test 2, the evening check (pass or fail).** Three of those sessions, chosen by a fixed seed, recorded and checked. An untouched day must give no finding. Then ten errors, planted one at a time in the journal, the statement or the inputs:
a join missing; a join in the wrong minute; a buy missed; a buy without a signal; a wrong size; a buy 30 seconds late; a sale before its time; no stop at the broker for two minutes; sold twice; a price in our journal that is not the broker's.
Pass = each of the ten is found on each of the three days, under its own name.
