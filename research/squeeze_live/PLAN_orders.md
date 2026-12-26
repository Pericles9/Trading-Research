# Order rules under faults (written before any outcome was read)

**Question.** The backtest reacts to every quote and never fails. Which order rules does a demo need so that ordinary faults do not change the result, and what do the faults cost?

**Trades.** The strategy's trades of 2023-24 on the list of the morning step. Same entries, real quotes and halts, fill engine 3, retail fees. Every scenario changes one thing. Difference = mean per trade against the base, bp, with a
95% interval by ticker; also the largest single loss it adds. All scenarios are reported; none is chosen by its result, and the strategy's own rules do not change.

1. Trailing stop checked every 1, 5 and 60 seconds instead of on every quote.
2. Exit order late by 5, 30 and 60 seconds (a rejected order sent again, a slow connection).
3. Data lost for 1, 5 and 15 minutes at a random time while holding (200 draws per trade): (a) nothing at the broker; (b) a stop order resting at the broker, raised once a minute to 25% under the highest bid seen.
4. Resting broker stop alone, raised once a minute, with no other trailing check.
5. Entry as a limit at the ask of the decision plus 1%, cancelled after 5 seconds, instead of a market order.
6. Entry filled only up to the shares shown at the ask, the rest within 5 seconds from later quotes (each quote's shares used once), the unfilled part cancelled.
7. Out at 15:50 or 15:58 instead of 15:55; and how many trades were in a halt at 15:55, or in any halt that ran to the close.
**Label.** Exploration on read data: it sets operating rules, not an edge.
