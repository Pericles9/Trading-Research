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
