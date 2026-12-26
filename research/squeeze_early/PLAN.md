# Entering the squeeze breakout earlier (written before any outcome of an earlier entry was computed)
Exploration. 2020-24 has been studied for this strategy, so nothing here is a confirmation on fresh data. 2025 stays sealed.

**Problem, measured first (late.py, no variant outcomes).** Start = the +30% crossing, 09:34 at the earliest. Today's entry comes a median 83 minutes later in both periods, 21% (2020-22) and 28% (2023-24) above the price at
the start, with 76% and 66% of the way from prior close to day peak already done. The level rules (up 50%, $2M, on the list) are met after a median 24 and 3 minutes; the wait for a new day high takes the rest (40 and 60 minutes).
**Limit.** The archive only holds stocks that reached +30% in regular hours, so no entry before that crossing can be tested. "Same days, bought earlier" uses the later breakout as hindsight; every variant is therefore run on ALL
watchlist days, including those where the breakout never came.

**Common rules.** On the watchlist, minute spread under 50 bp, 09:35-15:00, not inside a halt, entry at the next traded minute, 25% trail, flat 15:55, one position per stock at a time, minute-bar simulator and costs as before.
**14 triggers.** The rested new day high (today's) with rest 5, 10, 15 instead of 20 min; **near high** - the day high has stood 20+ min and a close crosses to within 2, 5 or 10% of it; **range break** - a close above the high of the last
15, 30 or 60 minutes, the previous such close at least 15, 30, 60 minutes ago; **VWAP reclaim** - a close over VWAP after 10+ minutes under; **half back** - pullback of 8%+ from a high that has stood 20+ min, a close crosses its midpoint;
**regular-hours high** - today's rule with the high counted from 09:30, not 04:00; **on listing** - the first eligible minute at the stricter top-10% and top-5% scores.
**Settings.** Each trigger with up 50% or 30% and list cut top 20% or 10% (56 runs; on-listing keeps its own cut, so its two cut settings coincide). At up 50% / top 20% also: with an 8% fixed stop (14), and as a **scale-in**: half the money
at the early trigger, the other half at today's breakout if it comes (14); a day's result is on the full amount. 84 in all; all reported.
**Risk measures.** Mean / standard deviation per trade (m_sd), mean / downside deviation, yearly Sharpe ratio of daily results, worst quarter of trades, total gain / deepest fall.
**Pick on 2020-22.** Eligible: 40+ trades, and median entry at least 20 minutes sooner after the start than today's. (1) Replacement: the trigger with the best Sharpe averaged over its four settings, then its best setting. (2) Scale-in: the best
Sharpe among the 14. Frozen in results/squeeze_early/frozen.json before 2023-24 is read.
**Pass on 2023-24.** 20+ minutes sooner; m_sd, Sharpe and gain / deepest fall no lower than today's, worst quarter no worse; mean above zero with a 95% interval by ticker; beats buying watchlist stocks at random minutes with the same time-of-day mix in
95% of 1,000 draws. The interval of the difference to today's is reported; with about 50 trades only a large difference could be told apart from luck. A pass is rerun on ticks in the Terminal.
**Explanation, reported either way.** The variant's trades split into days today's rule also trades and days it does not (the false starts), with the price saved on the first and the loss on the second.
