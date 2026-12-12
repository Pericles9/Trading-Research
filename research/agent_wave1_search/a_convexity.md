# Angle A: convexity and exits on T0 (hold 10 min to the close, and through it). 2020-2022 only

**Verdict: no candidate. Nothing is frozen for 2023.** One rule passed the brief's in-sample bar and then failed the fully forward test. The right tail exists but could not be harvested with the tape data known at entry.

## Set-up
- Population: 7,650 events; 7,564 usable (tape prior close agrees with the event's stated move to within |ln| 0.3, quotes present); 6,953 have at least one decision row. Entry only after a regular-hours print >= 1.3 x the prior close.
- Grid every 10 s from raw ticks (`build_grid.py`, tape.py print/quote rules). Decide at t, buy the ask at t+1 s, sell the bid 1 s after the exit decision, minus fees(). No entry on a quote > 60 s old. Halts are forced holds. "EOD" = 15:59.
- `x1%` = mean without the top 1% of trades; `x5tk` = without the top 5 tickers; `x5days` = without the best 5 days (harsh by design). CI = 95% interval of the mean, resampling tickers / days / weeks.
- Entry prices are ask, so MFE ("best later print vs entry ask") is before exit spread.

## Look-ahead audit (step 4): my first panel had leaks
Every result marked **[old]** below used the first panel. Those marked **[audited]** used the rebuilt one (`panel2.py`, `reg2.py`, `an2.py`, `m42.py`).

| input | first panel | fix |
|---|---|---|
| halt flag | a gap was called a halt from its first empty bar, although it needs 285 s to be known. 4,289 of 1,593,327 decision rows (1,562 events) were skipped with foresight, and the halt count rose early | a halt counts only after 285 s without prints; an order sent into a halt fills at the first fresh ask after the reopen |
| spread and displayed-size features | read from the quote at t+1 s (the fill quote) | read from the quote 9 s before the decision |
| regime outcomes | a name halted at 15:59 (65 events) was valued at a T+1 price | T0 prices only, and only strictly earlier dates |

Checks on the audited panel (`audit2.log`):
- Replacing everything after the decision bar with another event's data changed no feature in 1,200 random rows. On the old panel, 3 of 1,197 rows vanished.
- Regime, same-day-count and prior-event inputs rebuilt by a plain loop: 0 mismatches in 300 rows.
- The 20 largest winners, re-priced from raw ticks with tape.py, match the panel. Entry asks and exit bids sit beside live prints. None of the 525 trades was sent into a halt.

Remaining caveats: the archive's event list is filtered on full-day volume, which is not knowable at entry (it mainly removes illiquid names). The policy engine (`pol.py`) still skips entries in a gap that later becomes a halt; that favours it, and it still loses everywhere.

## 1. Where the tail is, and what the exits do
**How much is left after a crossing [audited]** (`d12.log`; first minute at or above the level)

| level | n | best later gain: median / 90th pct | P(+50% more) | P(+100% more) | median to 15:59, net bp |
|---|---|---|---|---|---|
| +30% | 6,953 | 6% / 35% | 5.4% | 1.6% | -637 |
| +50% | 2,260 | 9% / 51% | 10.1% | 2.8% | -1,145 |
| +75% | 1,071 | 11% / 58% | 12.6% | 3.5% | -1,516 |
| +100% | 606 | 14% / 65% | 14.4% | 3.8% | -1,916 |

The tail fattens with the level, but the median loss grows faster.

**Same entry (first +30% crossing, n = 6,818), different exits [audited]** (`a12.log`), mean net bp:
5 min -197, 10 min -234, 30 min -321, 60 min -388, 120 min -442, 15:59 -473. Trailing 5% -224, 10% -285, 15% -334, 20% -403, 30% -432; volatility-scaled 3x -371, 6x -394; 1% under VWAP -303; fixed stop 10% -410, 20% -465. All three years are negative for each of these.
A tighter exit only loses less because it holds for less time. No exit turned a losing entry positive, and plain 5-60 min exits cover the same range of losses. **The entry decides the result, not the exit.**
Carrying to the T+1 09:31 bid [audited]: -574 without 53 split-like events. With them the mean is -240 [-477, +92], so a handful of bad ratios moves it by more than 300 bp.

**Path policies [old]** (`p1_8000.csv`, 93 configurations, 0 positive): second and later legs, breakouts after 2-120 min bases with 3-20% pullbacks, trailing / base-low / hard stops, volume-decay exits, re-entry up to 5 times, pyramiding up to 6 units. Best: breakout after a 120-min base with a 15% trail, n 556, -44 [-137, +48], x1% -97; its same-entry 60-min exit made -15.

**Naming the runners in advance [audited]** (`d12.log`): a forward-blocked model ranks later +50% movers with AUC 0.69 (base rate 4.8%). The top-ranked 10% hit 11% of the time but return -933 to 15:59, and -668 with a 20% trail. It finds volatility, and volatility loses.

**Single conditions [audited]** (`a22.csv`, 11,108 cells with n >= 150): of 8,331 same-day cells, 17 have a mean above 0, 5 above +50 bp and 1 a ticker interval above 0. That is far fewer than luck would give around zero. That one cell: quiet names at 10:00 (range so far <= 14%) held to 15:59, n 564, +119 [+1, +262], median -80, x1% +16, x5tk +16. Nearby times and ranges drift between about -100 and +140 bp, none of it reliable.
Relative volume, traded dollar volume, time since the crossing, gap, price, drawdown, VWAP distance and volume decay gave no usable cut-off. **Float turnover was not tested:** the float source is banned (D27) and putting fundamentals against outcomes needs Cooper's approval (D32), so I used tape relative volume instead.

**Through the close [old]** (`b1.py`, `b2.py`): buying at 15:50 and selling T+1 loses 250-320 bp. When 22 or more names a day had been crossing over the past 10 event days, it made +112 at 09:31 and +291 at 12:00 with ticker intervals above 0. But that is 23 days (March-April 2020 and February 2021), and every day-clustered interval includes zero. It is a crash-rebound effect.

## 2. The rule that passed in-sample, and how it broke
Rule: every 10 min, score names that have crossed using 38 tape features, 12 recent-event ("regime") features and 4 prior-event features (ridge + small boosted trees, target clipped to -15%/+30%); buy the first score >= threshold; hold to 15:59.

On the first panel, forward by half-year with 5 averaged ticker splits, threshold 60 gave n 507, 389 tickers, **+92 bp**, ticker [25, 160], day [8, 178], all three years positive, x1% +51, x5tk +46. That met every item of the brief's bar. Without its best 5 days it made only +21.

**Step 2, fully forward** (`wf.py`, `wf2.log`). Trained only on earlier quarters and other tickers. Features, model, target, threshold and exit for each quarter were picked only from the walk-forward trades of earlier quarters (180 configurations). Traded 2021Q1-2022Q4:

| picked by | n / days | mean | median | x1% | x5tk | day-equal | ticker CI | day CI | week CI | 2021 / 2022 |
|---|---|---|---|---|---|---|---|---|---|---|
| past mean | 279 / 136 | **+27** | -39 | -17 | -66 | -44 | [-87, 144] | [-95, 159] | [-89, 136] | 20 / 54 |
| past t-stat | 319 / 149 | +52 | -20 | +9 | -16 | -30 | [-41, 153] | [-84, 179] | [-69, 156] | -5 / 200 |

The rule as first chosen (threshold 60), refitted each quarter 2020Q3-2022Q4: n 525, **+43**, median -15, x1% +7, x5tk +5, x5days -28, ticker [-18, 110], day [-43, 119], week [-34, 119]; years 7 / 43 / 95. By quarter: -104, +79, 0, -86, +496 (n 15), +232 (n 19), +150, -118, +54, +223. Of the 172 walked configurations with n >= 100, 56% have a positive mean and the middle one makes +6 bp.

**Step 1, shift null** (`s40.py`, `s40r.log`). The 12 regime columns are moved together along the event dates, then everything is refitted. One ticker split, exit 15:59. "Rank" counts the real result among all runs, 1 = best.

| training | threshold | real mean | null median [5-95%] | rank, mean | rank, median trade | rank, x1% | rank, day-equal |
|---|---|---|---|---|---|---|---|
| forward, 60 shifts | 50 | 12 | 29 [-14, 78] | 48/61 | 43/61 | 51/61 | 38/61 |
| | 60 | 26 | 38 [-4, 79] | 43/61 | 38/61 | 48/61 | 42/61 |
| | 75 | 41 | 61 [10, 100] | 40/61 | 43/61 | 43/61 | 54/61 |
| | 100 | 25 | 78 [8, 151] | 55/61 | 37/61 | 54/61 | 61/61 |
| also trains on later years, 40 shifts | 50 | 61 | 9 [-21, 50] | 2/41 | 3/41 | 3/41 | 8/41 |
|  | 60 | 87 | 19 [-24, 61] | 1/41 | 6/41 | 3/41 | 3/41 |
|  | 75 | 141 | 33 [-13, 91] | 1/41 | 1/41 | 1/41 | 2/41 |
|  | 100 | 85 | 67 [-20, 140] | 17/41 | 10/41 | 16/41 | 33/41 |

Trained only on the past, correctly dated regime features do **worse** than most misdated ones. They look special only when the model may also train on later years. The four shifts I ran first used that second scheme, so they gave false comfort.

**Step 3, what carries it** (`r3_model.log`, `r3_rules.log`; forward by half-year, threshold 60):
- Tape only +2 (n 302); tape + all 12 regime features +47, day CI [-35, 124].
- Adding one regime feature at a time: the past 3 event days' average crossing-to-close return (`reg_eod3`) is best at +70, day [-24, 170], median -20, x1% +27; the 10-day version +53; the other ten -1 to +38. Dropping any one leaves +7 to +39. No single one clearly carries it.
- Simple rules: "quiet" names (tight spread, small range) alone make -141 to +2. With one or two regime cut-offs, 123 rules, 25% positive. The best: price >= $5, 60-min range <= 10%, spread <= 40 bp, after weak 3-day follow-through and above-median event counts: n 189, 63 days, +234, median +12, day [34, 421], x5days +14. It is the best of 123. Choosing rules on past data only gave **-250 bp** (n 114, day [-459, -25]).
- So a one- or two-variable rule does no better, and the model itself does not hold up.

## 3. Count of configurations
About 12,800 in all: roughly 12,000 screening cells (conditions x entry times x exits) and roughly 860 strategies or model settings (93 path policies, 70 + 225 + 120 + 15 early model settings, 180 walked forward, 26 feature sets, 123 simple rules, 10 runner/pyramid checks). The 100 shift-null refits are extra.

## 4. Size
For the withdrawn rule (n 435 version): median spread about 21 bp, median $2.0M traded in the prior 5 min, median displayed ask 300 shares at a median $17. About $5-20k per trade would have been plausible. Waiting 30 s instead of 1 s changed the mean from 115 to 113 bp, so speed was not the problem.

## 5. Files
`WITHDRAWN_*` is the rule frozen before the audit: it was fitted on the leaky panel, so do not run it on 2023. There is no `run_candidate.py`, because there is no candidate.

## 6. Most promising next idea
Nothing here deserves a 2023 test. The one consistent hint is that losses scale with volatility: quiet, liquid names ($5+, tight spread) that hold their gap come out near zero after costs, and the winners cluster on broad rally days (2020-11-09, 2022-03-16, 2022-11-10). The next question is whether a broad-market input (index futures or an ETF's intraday trend, not in this dataset) separates those days in real time. It needs new data and should be specified before it is looked at.
