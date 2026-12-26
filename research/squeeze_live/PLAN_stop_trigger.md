# What sets off the broker's stop: bid or last trade (written before any outcome was read)

**Question.** The backtest sells when the BID is 25% under its highest level. A stop order at a broker is usually set off by the last TRADE, and the earlier fault test (PLAN_orders.md) let the broker's stop fill with no delay. Does either change the result?

**Trades.** The 50 trades of 2023-24 on the morning-step list (results/squeeze_live/trades_morning.csv). Same entries, quotes, halts and fees as PLAN_orders.md. Prints: only those the fill engine accepts as evidence of a real execution.

1. Our own watch on the bid, order 0.5 s later: the base, as in the backtest.
2. Broker stop alone, raised once a minute to 25% under the highest bid, set off by the bid, sold 0, 0.5 and 2 s later.
3. The same stop set off by the last trade, sold 0, 0.5 and 2 s later.
4. The broker's own trailing stop: 25% under the highest TRADE since the fill, set off by a trade, sold 0.5 s later.
5. The draft demo rule: our own watch on the bid AND the stop of 3 at the broker (0.5 s), whichever comes first.

Difference = mean per trade against 1, bp, 95% interval by ticker. All nine rows are reported. The strategy's own rule does not change whatever comes out.
**Label.** Exploration on read data: it sets an operating rule, not an edge.
