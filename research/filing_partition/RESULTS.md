# Filing groups against net trade returns, 2020-2022: no group passes (2026-12-12)

**Result: 0 of 24 tests meet the pass line in `PREREG.md`.** 22 of 24 means are negative. As frozen, nothing goes on to 2023 or 2024, and neither year was read.

Net bp per trade, ask in and bid out, after retail fees. Table: `result_2020_2022.csv` (from `analyse.py`). Distributions: `charts/01_net_by_group.html`.

| Group | Same day (n) | T0 close to T+3 (n) | T+1 10:00 to T+3 (n) |
|---|---|---|---|
| All events | -398 (5,096) | -245 (6,402) | -189 (6,153) |
| News filing | -328 (1,063) | -216 (1,364) | -174 (1,774) |
| Earnings 8-K | -176 (360) | **+173 (453)** | +18 (496) |
| No offering in 365 days | -323 (1,420) | -197 (1,825) | -215 (1,753) |
| News, no offering | -332 (328) | -54 (416) | -201 (511) |
| Under 10M shares | -675 (719) | -654 (907) | -381 (866) |
| High turnover | -596 (1,037) | -549 (1,177) | -234 (1,213) |
| Low turnover | -266 (456) | -229 (671) | -364 (536) |
| Short interest 10%+ | -163 (659) | -33 (767) | -140 (746) |

**Closest: earnings, T0 close to T+3.** Mean +173, median -7, n 453 on 365 tickers; 95% interval by week -47 to +383, by ticker -2 to +357; p = 0.51 after correcting for 24 tests. By year -13 (n 179), +111 (n 105), +408 (n 169).
It stays positive without its top 1% of trades (+64) or top 5 tickers (+43). Looked at after the result, not part of the test: without its five best weeks it is -28 bp, and it beats the other events by 446 bp (week interval 194 to 707).

**Differences between groups are larger than any profit** (after the result, uncorrected, T0 close to T+3): small share count is 496 bp worse than the rest (week interval 196 to 779) and high turnover 394 bp worse (80 to 691).

## Checks
- Made-up returns with a planted +300 bp in one group: the analysis found it and passed nothing else except groups that overlap it.
- 60 trades repriced by separate SQL on the quote files, including the 8 best and 4 worst earnings trades: 59 match; the other (SGBX 2020-03-31) differs by 22 bp on a -5,129 bp loss.
- The 11 trades with a late exit quote (halted or dead at the exit time) are priced at the last bid and kept in the averages.

## Limits
- Income and cash data exist for only 329 of the 7,650 events, so profitability was not tested.
- An 8-K can follow its press release by days. "No filing" does not mean "no news", and such events sit in the comparison group.
- Short interest uses an assumed 10-session publication delay. Holds of 2022 events that start in the last days of December end in January 2023.

## Reproduce
`features.py` then `trades.py` then `analyse.py` then `chart.py` (usage in each file). Events list: `../agent_wave1_search/extract.py`.

# Held-out read of the earnings drift trade: positive both years, not confirmed (2026-12-12)

One exception approved by Cooper (D42 A1). Rule and script frozen in `9e78806` before 2023 was priced. Trades: `earnings_drift_trades.csv`. Chart: `charts/02_earnings_drift_by_year.html`.

| Years | n | Mean bp | 95% by week | 95% by ticker | Median | Won |
|---|---|---|---|---|---|---|
| 2020-22 (search) | 453 | +173 | -32 to +383 | -2 to +357 | -7 | 49.9% |
| 2023 | 210 | +135 | -93 to +372 | -56 to +337 | +87 | 54.8% |
| 2024 | 355 | +134 | -70 to +345 | -18 to +298 | +107 | 54.9% |
| **2023-24 pooled** | **565** | **+134** | **-14 to +287** | +13 to +266 | +96 | 54.9% |

**Verdict under the frozen rule: not confirmed.** The mean clears +50 bp, but the weekly interval includes zero. `held_out.py` resamples only weeks that had a trade, so its 2020-22 interval differs slightly from the table above.

**Looked at afterwards, same trades only:**
- 7 of 8 quarters have a positive mean; the last, 2024Q4, is -89 (n 99).
- Without the best 5 of 93 weeks: +22 bp. Without the top 5 tickers: +70. Without the top 1% of trades: +68. 53% of weeks are positive.
- Companies that had no such trade in 2020-22: +82, n 376, week interval -86 to +244.
- Entry price $5 or more +122 (n 380), under $5 +160 (n 185). T0 dollar volume $20M or more +179 (n 392), below that +33 (n 173).
- Risk: the worst 5% of trades lose 22% or more; the worst lost 40%.
- 57 trades repriced by separate SQL, including the 15 best and 10 worst: all match. A second run gave identical files.
- All five years together are +152 bp, week interval +28 to +279, n 1,018. That includes the years the rule was picked on, so it is not a clean test.

**Limits.** Market moves over the hold are not removed (no index data on disk). Displayed ask size has a median of about $4,700, so larger orders would pay more than modelled. One late-December 2024 event was dropped before pricing because its exit falls in 2025 (sealed).
2023 and 2024 are now spent for this rule.

# Can the rule be tested on new events? 2026 availability check (2026-12-12/13)
Authorised by D14 Amendment A2. No return was read and no tape was downloaded. Scripts: `count_2026.py` (counts in `count_2026.csv`), `power_next_test.py`.
- **Trades and quotes: refused (HTTP 403) on the current Massive plan** on all 5 dates tried, 2026-01-14 to 2026-12-10. The vendor's documentation lists quotes only from Stocks Advanced up (all history, back to 2003). Whether 2026 tape carries condition codes could not be checked.
- Open on the current plan: daily bars, minute bars, ticker reference, splits. SEC filings with acceptance times: open.
- **Events, from 60 random sessions of 232 (n 1,939 events, 101 earnings events with at least $1M traded on the day):** about 7,200 in the year (s.e. 208), of which about 406 earnings (s.e. 73). The $1M screen uses the full day, not the amount by the decision.
- Size: the 565 trades of 2023-24 take 8.0 GB (mean 14.1 MB). T0 trade counts average 134,050 in the 2026 sample against 97,637 then, so about 8 GB for 2026.
- **Odds that a fresh test clears zero, if the true edge is +134 bp:** 2026 alone 32%. With 2015-19 added, at an assumed 150 trades a year, 71%. Pooling 2026 with 2023-24 gives 70%, but would also pass 17% of the time with no edge at all, because 2023-24 is already known to be positive.

**Minute bars as a free stand-in for quotes** (`minute_bar_check.py`, the 1,018 trades already read, no new event): last-print returns track the exact net result with correlation 0.997. They are too high by 84 bp on average, by year 64 to 96 bp, so a 2026 read from minute bars has to deduct about 95 bp. Stake view, 2023-24: 9 positions open at once at the median, 36 at most; total gain 7.6 stakes in two years; worst run of losses 1.6 stakes.

# 2026, one read from minute bars: the line closes (2026-12-15)
Rules: `PREREG.md` Amendment 2. Script: `forward_2026.py` (events `events_2026.csv`, trades `earnings_2026_trades.csv`, raw bars `data/raw/earnings_2026/`, 16 MB).
- 472 earnings events; 15 thin, 457 priced (442 normal, 13 late exit, 2 stale exit) on 398 tickers.
- **Mean -59 bp after the flat 95 bp, week interval -218 to +93, ticker interval -204 to +94. Median -179 bp, 42% won. Line +50 bp: not cleared.** Before the 95 bp: +36.
- By quarter: -37 (n 123), +193 (n 124), -162 (n 113), -289 (n 97). Without the best 5 weeks -175. Without the top 1% of trades -130. Without moves beyond 1.8x -59 (n 454). The worst 5% lose 21.6% or more.
- Checks: the pricing function reproduces the exact 2023-24 result from our own tape (+130 vs +134, correlation 0.997); 25 random 2026 trades repriced straight from the raw files, 0 mismatches.
- Chart: `charts/02_earnings_drift_by_year.html`, now with 2026.
**The earnings drift line closes.** 2026 is spent for this rule.
