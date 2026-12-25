# Trading outside regular hours, and holding past 15:55 with a real exit (written before any outcome was computed)
Exploration: 2020-24 has been studied for this strategy; every result below is new. 2025 stays sealed. An event of late December 2024 whose later sessions fall in 2025 is dropped.
**Data.** Minute bars 04:00-20:00 of the event day and the next 3 sessions. Spreads exist for the event day only. Later days are charged the stock's own event-day median spread of the same part of the day (pre-market, regular,
evening), at least 100 bp outside regular hours. Splits taking effect inside the window are undone with the split records; any remaining overnight jump of 1.8 times or more is flagged, and every result is given with and without it.

## A. Longer holds: same entries as today (57 and 51 signals), another way out
No time-out: the end of the data (15:55 on the third session after) only closes what no exit has closed, and how often that happens is reported. **Stops work in regular hours only** unless said (ordinary stop orders sleep
outside them), so an overnight gap is paid at 09:30. A sale outside regular hours needs a trade in that minute. Fourteen exits:
1. 25% trail, out at 19:55 the same day (stop also works in the evening); 2. out at the next 09:30 open; 3. 25% trail; 4. 15% trail; 5. 35% trail; 6. 25% trail that also works pre-market and in the evening;
With the 25% trail as well: 7. no new high for 60 minutes of regular trading; 8. the same, 120 minutes; 9. a 5-minute close under the volume-weighted average price since the event day's 04:00; 10. a 15-minute close under its
20-bar average; 11. volume of the last 30 regular minutes under 10% of the largest 30 minutes so far; 12. six times the 5-minute average range under the high, instead of the trail.
Decided at 15:55 of each day: 13. keep only a trade that is up 10% or more; 14. keep only a stock within 10% of its high since entry.
**Pick:** highest mean / standard deviation in 2020-22. **Pass on 2023-24:** mean / standard deviation above today's exit, 95% interval of the paired difference (resampling tickers) above zero, with and without flagged jumps.
**Control:** the time held is itself a bet on the stock. The pick is compared with holding the same stocks for the same lengths dealt at random among the trades, 1,000 times.

## B. New entries outside regular hours
Same breakout (a minute closes above everything since 04:00 of the event day, that high had stood 20 minutes, up 50% on the close before the event, $2 million traded that day, price $1 or more), spread under 100 bp where known.
- **Evening** of the event day, 16:00-19:30, stocks on the watchlist by 15:00. Clean: the day's high is known by then.
- **Pre-market of the next 3 sessions**, 04:00-09:25, same stocks, $500,000 traded in the last 30 minutes instead of $2 million. Clean: nothing about those days chose the stock.
- **Regular hours of the next 3 sessions**, 09:35-15:00, same.
- **Pre-market of the event day**, 07:00-09:25, no watchlist (the score starts at 09:35). **Not clean, cannot be picked or passed:** a stock is in the archive only if its regular-hours high reached +30%, so mornings that failed at the open
  are missing. How much that flatters it is measured on the next 3 sessions: the same breakout, up 50% on the previous close, split by whether that day itself reached +30% in regular hours.
Each is sold with today's exit (25% trail working in every session, out at 15:55; the evening entries at the next 15:55) and with A's pick. One trade per stock and session part.
**Pass on 2023-24:** at least 20 trades, mean net above zero with its 95% interval, and above a random eligible minute of the same stock and session part in 95% of 1,000 draws. Needs a positive mean in 2020-22 first.

## C. On ticks
A's pick and any passing entry are replayed on 2023-24 trades and quotes, selling at the real bid of that minute, later sessions included, to test the assumed spreads.
