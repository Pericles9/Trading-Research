# Halts, auctions and extended hours: what was tried (2020-2022, long only)

**Verdict.** One rule (C1) passes every bar in the brief, but it did not survive my attempts to break it. Outside Feb 20 - Jun 30 2020 it rests on about five tickers,
is flat in 2022, and is not an auction effect. I would not trade it. I would give its frozen form one held-out test with low expectations. Everything else failed.

All returns are net basis points: buy at the ask (or the auction price), sell at the bid (or the auction price), minus `tape.fees` (retail, taker on both sides).
"a/b" means mean/median. Day interval = 95% bootstrap resampling whole days. Two-way = days and tickers resampled together.

## Method
- `build_cache.py` turned the raw ticks into per-second quotes and trades for T0..T+3, plus halts (`halts.py`) and auction prints. One edge case (a session with no quotes) was fixed and its shard rebuilt; the final build had 0 errors.
- State at second t uses only records stamped before t. No fill is allowed inside a detected halt or within 1 s of the reopen. Entry quotes are at most 60 s old.
- T0 trades require the +30% regular-hours high to have printed already. 16% of T0 halts came before that and were dropped.
- Auction prints: condition 17 (opening), 8 (closing), 18 (reopening). Codes 17 and 18 are read empirically, not from the vendor dictionary. All C1 entry crosses equal the exchange's official close.

## Ideas tried and results
| # | Idea | n | Net result | Script |
|---|---|---|---|---|
| 1 | Buy 1 s after an up-halt reopens, T0 | 1,327 (471 tickers) | 15 min -441/-687; to the close -1,091/-1,555; next open -1,178/-1,850 | halts_table, an_halts |
| 2 | Same, down-halt, T0 | 793 (331) | 15 min -260/-325; to the close -847/-1,075 | same |
| 3 | Order in the reopening auction itself, T0 up / down | 1,324 / 791 | 15 min -345/-622 and -125/-207 | same |
| 4 | Entry 30, 120 or 300 s after the reopen, T0 up / down | about 1,300 / 790 each | 15 min -453 to -500 / -213 to -244; every horizon negative | same |
| 5 | Second, third, fourth+ halt of the day, T0 | 74-312 per cell | all negative, and worse with each later up-halt | same |
| 6 | Reopen price against the pre-halt price | 2 sides x 6 bins | no usable cell | same |
| 7 | Halts on T+1..T+3 | about 1,440 | medians negative; a few positive means rest on about 26 tickers | same |
| 8 | Pairs of 9 halt features x 11 exits | 14,553 cells | 86 cells above +50 bp with n >= 100; the best ones have mostly negative medians and flip sign by year | halts2 |
| 9 | First cross of +10/20/30/50%, prior-day high, premarket high, opening range (5/15/30 min), T+1..T+3 | 100-13,000 | all negative; tight-spread names about -50 to -100 in the first hour | trig, an_trig |
| 10 | Whole and half dollar crossings | 6,807 / 9,224 | 5 min -134/-116 and -154/-140 | same |
| 11 | T0 crossing +30/50/100/200% | 7,201 down to 187 | to the close -461/-620 and worse | same |
| 12 | After-hours new high of the day, tight spread | 752 | 1 h -17/-110; 20% trailing stop +90/-65 (a few large winners) | same |
| 13 | After-hours drop of 5/10/20%, tight spread | 1,052 / 315 / 52 | 2 h +30/-25, +43/-19, -270/-81 | same |
| 14 | Premarket drop of 20% on T+1..T+3, tight spread | 120 | 2 h +1/+102; too few trades | same |
| 15 | Premarket breakouts on T+1..T+3 | 302-2,926 | -350 to -1,100 by the close | same |
| 16 | Drop of 20% in regular hours, NYSE names | 193 (114 tickers) | 2 h +183/+136, day interval [-19, 366]; 2022 -81 | alt2 |
| 17 | Short-sale restriction on / just ended, buy the open | 3,837 / 1,433 | to the close -38/-167 and -68/-165 | alt2 |
| 18 | Buy the closing auction, sell the next open, 16 features | about 14,600 at $2+ | every feature bucket about zero or negative | auct_table, an_auct |
| 19 | Buy the opening auction T+1..T+3, 13 features | about 18,000 | negative; worst when the auction prints above the premarket quote | an_open |
| 20 | Limit-on-open 2% under the 09:29:30 bid | 373 (271 tickers) | 5 min +122/+82, 1 h +217/+68; 2022 -11 and -121 | loo, loo2 |
| 21 | Every 15-min entry x exit time, same or next session | 14,100 cells | T+1..T+3 all names: 0% of cells positive. T0 NYSE evenings: 18 cells positive in all 3 years, mostly from 2020-21 | snap, scan2 |
| 22 | **C1: NYSE limit-on-close under the 15:49:30 bid** | 380 | **+300/+171; see below** | run_candidate |
| 23 | Same on Nasdaq (reference 15:54:30) | 998 | -125/-143 | verify |

Not tested: holding through the approach to the upper LULD band, and deep resting bids outside regular hours. The opening and closing auction screens were first read on a partial sample, then rerun on all events.

**Idea 20 in detail.** The large dislocations are NYSE opens about 3-4 s after 09:30 in Mar-Jun 2020 (for example MITT 2020-03-26: cross 2.82 against a 3.51 bid).
NYSE, 5-min exit: +272 (n=77) up to Jun 16 2020, +50 [-72, 166] (n=73) afterwards. Nasdaq afterwards: +90 [-12, 196] (n=182). Not a candidate.

**Configurations looked at: about 37,000 cells** (estimated from the scripts: 14,553 halt pairs, 14,100 time pairs, roughly 8,000 in the other tables) from about 25 distinct ideas.
With that many looks, a t-statistic of 3.5 is not strong evidence.

## C1, the frozen rule (`run_candidate.py`)
- Names: event names whose previous official close printed on the NYSE (exchange 10). Entry sessions T0, T+1, T+2. On T0 the high by 15:49:30 must be at least 1.30 x the T-1 official close.
- At 15:49:30 ET (12:49:30 on 13:00 closes) take the bid, at most 60 s old. Send a limit-on-close buy at floor(0.99 x bid, to the cent).
- Filled only if the closing cross is strictly below the limit and at least $1.00; the price is the cross.
- Sell market-on-open next session at the opening cross. If there is none by 10:00, sell at the bid at 10:00:01.
- No other filter. One trade per ticker and date.

`tape.report()` without the 3 split-flagged rows: n=380, 238 tickers, 139 days, mean +300.1, ticker interval [219, 382], median +170.6, win 66.8%, without top 5 tickers +234.6,
without top 1% of trades +275.0, worst 5% -1,442.8. 2020 +326 (n=279), 2021 +331 (n=60), 2022 +77 (n=41, median -21). With the split-flagged rows: n=383, mean +384.

The raw-tick script and the cached pipeline agree on 100% of common entries (383) and 98.4% of exits. The few exit differences are the fallback rule when no opening cross exists.
The cached version has 57 more fills, 47 of them crosses that sit exactly at or above the cent-rounded limit. Sections 1, 2, 4 and 5 use the cached table with the frozen limit (n=388), so counts differ slightly.

## Attempts to break C1
### 1. Clustering by day (verify.txt)
| | n | days | mean/median | day interval | two-way | without top 5 tickers | without top 5 days |
|---|---|---|---|---|---|---|---|
| All | 388 | 142 | +297/+163 | [137, 450] | [103, 483] | +232 | +144 |
| Feb 20 - Jun 30 2020 | 238 | 33 | +345/+231 | [105, 574] | [44, 635] | +255 | +48 |
| Everything else | 150 | 109 | +219/+88 | [75, 372] | [-6, 459] | +75 | +102 |
| Rest of 2020 | 45 | 30 | +198/+27 | [3, 475] | [-59, 618] | +29 | -16 |
| 2021 | 62 | 43 | +338/+157 | [62, 606] | [-56, 722] | +57 | +82 |
| 2022 | 43 | 36 | +69/-14 | [-160, 345] | [-270, 503] | -187 | -166 |

Outside Feb-Jun 2020, GME, AMC, AMTD, BB and AHT supply most of the profit. Without GME, AMC, BB, NOK, EXPR and KOSS: n=126, +130/+25, two-way [-65, 342] (size_chk.txt).

### 2. Auction dislocation, or names that fell and bounced? It is the second.
- The bid-to-mid move from 15:49:30 to 15:59:55 is -271 bp. From that mid to the cross the median is **-4 bp**. Only 33% of crosses print under the 15:59:55 bid.
- Same trades bought at the 15:59:55 ask instead: +253/+147 overall, +159/+32 outside Feb-Jun 2020. The auction adds +51 bp (day interval [36, 72]), roughly the spread saved.
- The "auction printed at least 0.5% under the bid" subset outside Feb-Jun 2020 is only +142/+21, n=17, interval [-158, 406]. The trades that fell before the auction made +229/+88.
- Without using the cross to select trades (any NYSE name at least 1% down by 15:59:55, bought at the ask): +185/+115 overall, but **+71/-5 [-30, 177] outside Feb-Jun 2020** (n=237). So much of the post-2020 result depends on which trades the limit happens to fill.
- In its favour: it beats non-filled NYSE names on the same days by +242 [152, 349] (two-way [109, 395]); outside Feb-Jun 2020 by +302 [155, 472] (two-way [52, 587]).
  Net of the same-day average of all event names: +200 [104, 311], and +262 [143, 389] outside. In Feb-Jun 2020 that average was itself +185, so about half of that period's profit was the rebound.
- Dose response after Jun 16 2020 (brk2.py): cross 2%+ under the reference +264, 1-2% under +224, 0.5-1% under -3, 0-0.5% under +11, above it negative. A within-day shuffle of which names filled gives p = 0.0002.

So there is a relative effect against same-day peers, but the absolute profit a long-only trader keeps is not reliable.

### 3. Execution
- The order goes in 30 s before the NYSE limit-on-close cut-off of 15:50. That cut-off is from memory and was not checked offline; confirm it for each year before testing.
- Floor closed (23 Mar - 25 May 2020): n=112 on 18 days, +471/+349, the strongest stretch. Feb 20 - Mar 20 2020 with the floor open: +250, day interval [-197, 616].
- Both auctions are real. All 383 entry crosses equal the official and the corrected close. All 379 opening crosses were found; 377 equal the official open and 2 have none on tape. Largest reporting lag 1 ms.
- Closing cross value: median $945k, lower quartile $151k, 5th percentile $11k. Opening cross: median $288k.

| Order | Median share of closing / opening cross | Over 10% of the closing / opening cross | Modelled net, all dates | Modelled net, outside Feb-Jun 2020 |
|---|---|---|---|---|
| $10k | 1.1% / 3.5% | 21% / 29% | +238/+111 [52, 419] | +230/+29 [39, 445], without top 5 tickers +24 |
| $25k | 2.6% / 8.7% | 29% / 47% | +187/+65 [-19, 389] | +183/+37 [-29, 412], without top 5 tickers -85 |
| $50k | 5.3% / 17.4% | 36% / 61% | +155/+52 [-83, 397] | +263/+88 [3, 519], without top 5 tickers -57 (n=58) |

The model is an assumption, not a measurement: the sell imbalance is 10% of the cross, our order absorbs it and moves the price linearly back to the 15:49:30 bid, and the exit pays 1% for an order as large as the opening imbalance.
The tape has no imbalance data. A realistic size is $10k or less.

### 4. Nasdaq: no
Reference 15:54:30, limit 1% under: -125/-143, day interval [-200, -50], n=998. Outside Feb-Jun 2020: -200 [-276, -123]. Against same-day non-filled Nasdaq names: -42 [-109, 27].
Feb-Jun 2020 alone was +166 [-3, 323]. A general auction effect should show up here; it does not.

### 5. Nested selection (7 depths x 11 filters, chosen by day-clustered t on two years)
| Held-out year | Chosen | Train mean | Held-out mean/median | Day interval |
|---|---|---|---|---|
| 2020 | 0.75%, no halts that day | +218 | +223/+150 (n=303) | [38, 389] |
| 2021 | 1%, T0 only | +427 | +137/+31 (n=34) | [-139, 528] |
| 2022 | 0.75%, day volume >= $25M | +336 | **-58/-162** (n=35) | [-314, 192] |

Pooled: +189/+119 [32, 331], two-way [-7, 376], without the top 5 days +20. Excluding Feb-Jun 2020: +181/+88 [67, 311], two-way [-19, 389]; 2022 again -58.
The exchange, the 15:49:30 reference and the overnight exit were already chosen on all three years, so this is a lenient test.

## The one rule to test on new data
C1 exactly as frozen above, no filters, at $10k. Expect about 40-60 trades a year. With that count the day interval is roughly +/-180 bp over two years, so a true edge under about +150 bp cannot be confirmed.
Decide before looking: pass only if, for 2023 and 2024 pooled, the mean is at least +50, the day interval is above 0, the median is positive, and the mean without the top 5 tickers is positive.
Also report the same-day excess over non-filled NYSE names. The 2025 tape has no exchange ids or condition codes, so C1 cannot be run there. `tape.py` blocks 2023+, so the lead must lift that guard.

## Next idea
The effect that did hold is relative: NYSE names that fall in the last ten minutes beat their same-day NYSE peers overnight. A wider NYSE universe would show whether it is a general last-ten-minutes reversal; this archive has too few NYSE names to settle it.

## Files
`run_candidate.py`, `candidate_trades.parquet`, `run_candidate.log`; `verify.py`/`verify.txt` (checks 1, 2, 4, 5); `exec_chk.py`/`exec_chk.parquet`, `size_chk.py`/`size_chk.txt` (check 3); `brk.py`, `brk2.py`, `xchk.py`; idea tables as named above.
