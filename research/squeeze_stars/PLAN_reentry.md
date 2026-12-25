# Sell a failed breakout, buy it back if it breaks out again (written before any outcome was computed)
Exploration. 2023-24 has been read for this strategy and for the failed-breakout exit; the buy-back results are new. 2025 stays sealed.

**Trades.** Those of PLAN_winners.md: 57 signals in 2020-22, 51 in 2023-24, minute bars, same simulator. The off-list breakouts are shown as support only and decide nothing.
**Sell.** A minute closes under the high that was broken: out at the next traded price. The 25% trail (its high restarts at each purchase) and 15:55 stay. A trail or 15:55 exit ends the signal.
**Buy back (9 rules = 3 triggers x at most 1, 3 or any number of times).** Only after a failed-breakout sale, from the close of the minute the sale filled in:
- *old high*: a minute closes back above the high that was originally broken; it is sold again if it closes back under that same high;
- *old high, 5 minutes later*: the same, at least 5 minutes after the sale;
- *new high*: a minute closes above everything traded since the signal; it is sold again if it closes back under that high.

A purchase needs a minute spread under 50 bp, a minute outside a halt, a signal minute no later than 15:00, and no later signal of the strategy that day (that one is its own trade). It fills at the next traded price.
**Score.** Per original signal: the sum of its purchases, each for the same dollars, each paying spread and fees. Mean, worst quarter, mean / standard deviation, long-run growth, and the bet and median year at the same
drawdown (1 year in 20 falls over 20%), as in sizing_checks.py.
**Pick.** Highest mean / standard deviation in 2020-22 among the 9. Frozen and committed before 2023-24 is run.
**Pass on 2023-24.** Mean / standard deviation above BOTH today's 25% trail and the failed-breakout exit without buy-back, each with a 95% interval of the paired difference (resampling tickers) above zero.
**Control that could prove it wrong.** The same signals and the same number of purchases, each at a random allowed minute after the sale, sold on a close the same distance below as in the real purchase. 1,000 draws. If the
real rule is not above 95% of them, the second breakout carries no information about when to buy.
**Also shown.** Every rule in both periods; purchases per signal; what the extra purchases pay in spread and fees; big winners (over +25% today) and bad losers (worse than -10%).
**On ticks.** The pick and the exit without buy-back run in the Terminal on the 2023-24 days, compared per stock-day. There the whole day is played, so a new rested breakout after a sale is also a trade.
