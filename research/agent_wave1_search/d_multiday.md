# Angle D: T+1 to T+3, intraday and overnight (2020-2022, long only)

**Result: two overlapping candidates, C1 and C2. Both buy at 10:00 on T+1 and sell two minutes before the same day's close. Nothing that holds overnight, enters on T+2 or T+3, or triggers on a breakout or flush survived costs.**
All nets below: buy at the ask, sell at the bid, minus `fees()`, in bp. Intervals are ticker-clustered 95%.

## The candidates (frozen; `run_candidate.py`, tick-priced)
Idea: a stock that barely traded before T0 explodes, gives some back overnight and at the open, then drifts up through T+1, mostly after 12:00.
T+1 = next XNYS session. Volumes are regular-hours dollar volumes from clean prints.

| Condition (all known at 10:00:00 ET on T+1) | C1 (primary) | C2 (variant) |
|---|---|---|
| T0 dollar volume | >= $30M | >= $30M |
| T0 dollar volume / mean of T-3..T-1 (missing session = 0) | >= 30 | >= 10 |
| T+1 09:30-10:00 dollar volume / T0 dollar volume | - | <= 2.5% |
| 10:00 mid vs T0 last regular print | -20% to 0% | above -20% |
| Median quoted spread, 30 minute-ends 09:31-10:00 | < 100 bp | < 100 bp |
| T0 last print / T-1 last print - 1 | <= +100% | <= +100% |
| Quote <= 60 s old, last print <= 300 s old | yes | yes |

Entry: ask in force at 10:00:01. Exit: bid in force at close - 2 min + 1 s (15:58:01, 12:58:01 on half days); a stale quote (> 60 s) waits for the next one. No stop. One trade per ticker and date.

| `tape.report()` | C1 | C2 |
|---|---|---|
| Trades / tickers / days | 475 / 339 / 343 | 458 / 314 / 346 |
| **Mean net (95% interval)** | **+158.9 (+82.9, +237.2)** | **+168.0 (+93.2, +237.6)** |
| Median / win rate | +171.1 / 56.8% | +196.3 / 59.0% |
| Without top 5 tickers | +115.0 | +131.5 |
| Without top 1% of trades | +122.0 | +139.2 |
| Mean of worst 5% of trades | -1593 | -1554 |
| 2020 (n, mean, median) | 114, +94, +23 | 105, +88, +159 |
| 2021 | 223, +101, +97 | 201, +146, +120 |
| 2022 | 138, +305, +272 | 152, +252, +231 |
| Week-clustered interval | +62, +249 | +86, +258 |

C1 and C2 share most trades (on the minute grid, 295 of 590 combined); they are one effect, not two. Trade files: `cand_C1.csv`, `cand_C2.csv`; every event with its reason: `cand_all.csv`.

## Attempts to break it (`out_c1c.txt`, `out_c1d.txt`, `out_c4.txt`, `out_post.txt`)
The minute quote grid used here matches the tick script trade for trade (472 of 475 matched, correlation 0.9999, mean gap 0.9 bp).
- **Dose response.** Same filters, by T0 volume / prior volume: 0-3x -90, 3-10x -115, 10-30x +11, 30-100x +149, over 100x +154. The effect is the dormancy, not "buy at 10:00".
- **Neighbours.** Changing one parameter at a time, C1 stays positive for every volume floor ($5M-$100M), ratio (10-200), spread cap (40-250 bp) and entry from 09:35 to 13:00. It dies by 14:00 (-9). All 72 cells around C2 are positive.
- **Placebo days.** Same names at 10:00 on T+2: -77 (n=493); T+3: -59 (n=400). The effect is T+1 only.
- **Delay.** Entering 1, 2, 5 or 10 minutes later: +153, +149, +150, +154. Exiting 30 minutes earlier: +110.
- **Extra cost.** 50 bp more per trade: +102 (+22, +186). 100 bp more: +52 (-28, +136).
- **Repeat tickers.** First trade per ticker: +161 (n=343).
- **Stops hurt.** 5% stop: +30; 8%: +88; 12%: +151. Targets and trails did not clearly help.
- **Hold longer.** T+2 open +51, T+2 close +28: the gain is given back overnight.
- **Patient entry.** Buy limit at the 10:00:01 mid for one hour (filled only by an exchange print strictly below), else cross at 11:00: C1 +179.8, C2 +197.8, filled 96-97%. A limit at the bid gives no gain (+148.7, +166.5).
- **Tape check by eye.** The ten largest winners have continuous two-sided quotes and $21M-$456M traded that day (`out_hand.txt`). None is a bad print.

## Weak points, in order of concern
1. **Selection.** About 14,700 configurations were viewed, and this rule was found and shaped on these same years. A nested test (324 cells; choose the best on two years, read the third) gives +67 (2020), +49 (2021), +70 (2022), and each interval includes zero. **Expect +50 to +150, not +160.** Every 2023 and 2024 read should be of the frozen rule.
2. **Uneven in time.** C1 by half-year: 2020H1 +338 (n=31, one trade of +8,689 in CLDX), 2020H2 +3, 2021H1 -3, 2021H2 +191, 2022H1 +461, 2022H2 +103. A full year (July 2020 to June 2021, 186 trades) made nothing.
3. **Two filters were added after seeing results.** Without both the -20% floor and the +100% cap, C1 falls to +83 (+15, +163), n=616, and 2020 turns negative (-91) (`out_c1chk.txt`). Either one alone restores it (+141 without the cap, +160 without the floor).
4. **Fat left tail.** 5% of trades lose about 16% on average, with no stop that helps.
5. **Size.** Median displayed ask about $2,400; median traded value in the prior 5 minutes $294k (C1). About $10k-$25k per trade, worked over several minutes, looks plausible. At min(10% of prior 5-minute volume, $50k) the dollar-weighted net is +140. About 160 trades a year.
6. **Missing sessions.** 136 of 7,650 events have only T0 on tape. Among names passing the volume filter, 3 have no T+1 quotes, 3 no prints before 10:00 and 1 no quote at entry; none could be bought. Delisted or unclassified tickers may be missing from the archive itself.

## Everything else tried (failures)
Screens use the 1-minute quote grid with the same ask/bid/fee pricing.
| Idea | Configurations | Result |
|---|---|---|
| Buy at fixed clock times, all names (`out_s1.txt`) | ~200 | Intraday exits negative at every time on T+1 to T+3: -107 to -273 for all names, -5 to -212 for tight, liquid ones. Some overnight means positive with medians of -150 to -650 |
| 36 features, outer octiles, 7 times, 5 horizons (`s2.csv`) | 12,960 | 110 cells above +50 and positive every year; most have strongly negative medians (a few big winners). Dormancy stood out with positive medians |
| Break of T0 high, prior-day high, all highs (`t1.log`) | 325 in all trigger rows | -97 to -127 to the close. Best: all highs on T+2 held to T+3, +99 (-82, +297), median -201 |
| Opening-range breaks, 5 and 30 minutes | | -76, -65 |
| Flush exhausted (5/10/15% drop, 20-60 min without a new low) | | -96 to -128 to the close. Larger means to T+3 rest on single trades |
| VWAP reclaim; new high after a 60 or 120 min base | | -88; -62, -57 |
| Quiet hold of T0's gains, bought at the T+1 close (`o1.log`) | 102 in all `o1` rows | To T+2 close +41 (-49, +128). **To T+3 close +200 (+35, +409), n=339, median -38, ex top 5 tickers +38: near miss that rests on few trades** |
| Same at the T+2 close | | +19 (-80, +138) |
| First strong session after a down one; strong-day follow-through | | -112 to +166, every interval includes zero |
| 40-70% retracement zone | | -169 to +10 |
| Deep washout (> 50% off T0 high), liquid | | n of 18-56 per cell, all intervals include zero |
| Overnight from T0 close, by dormancy | | Dormant names -382 (n=864); 0-3x names +95 (+17, +171) but only 2020 is positive |
| Overnight from T+1 close, dormant names | | -190 (n=690) |
| Boosted trees, trained on other years (`ml.log`) | 36 | Intraday to close, top 3% of predictions: 2021 +49, 2022 +179, 2020 +44. 60-minute, overnight and multi-day targets fail |
| Trees and ridge on T+1 morning only (`out_c2.txt`) | 27 | Ridge top 10%: 2021 +170, 2022 +108, 2020 +85. Finds the same names; no better than the rule |

Configurations viewed: 12,960 (feature screen) + about 1,200 rule rows + 324 nested cells + about 250 trade-price screens = **about 14,700**.

## Notes for the lead
- Run: `python run_candidate.py EVENTS.parquet OUT_PREFIX`. `tape.py` refuses 2023 and later by design, so you must lift that guard yourself. Roughly 1-2 h per 7,500 events with two workers.
- The tick run here used `pre_events.parquet` (1,964 events): a minute-bar pre-filter with slack (ratio >= 8, volume >= $25M, gain < 110%) to save time. I did not run the script over all 7,650.
- The shared bars and the late-December 2022 tapes contain a few January 2023 sessions. My first-pass screens included them by accident (a small share of T+1..T+3 rows). I then excluded all 2023 sessions and reran; every figure here is from the rerun, and no candidate trade is in 2023. `build_grid.py` and `d0.py` still hold those rows unused.
- 2020H1 relies on CLDX; judge 2023 on the median and the trimmed means as well as the mean.
- Next idea: the patient entry at the mid, and a spread cap of 60 bp (C1 +224.6, n=251; C2 +231.9, n=224). Both were seen on this same data.
