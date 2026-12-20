# Volatile-moment scalp model: the model ranks, but its best picks still lose (2026-12-15)

Plan: `PLAN.md` (commit `322023b`, written before any label was read). Script: `devgate.py`. Model `agent_scalp_take`, fit `b15a05df3107` on dataset `scalp_take_2022`
(hash `956513b63a5d`: 1,000 events of 2020-2022, seed 11, 4 failed; 4,661,280 rows; its 38 shared features match `hf_micro_2022` exactly on every row).
Target: the 2-minute, +2% take-profit trade, bought at the ask 500 ms after the decision, take filled only when the bid reaches it, else sold at the 120 s bid. Fees: retail.

**Walk-forward fit (ticker-blocked, 5-day embargo).** 2021 predicted by a fit on 2020 (427,800 rows); 2022 by a fit on 2020-21 (834,376 rows). 2023 and 2024 folds are
trained on 2020-22 only and have no test rows: no label after 2022 was read.

| Test year | OOS rows | Spearman | Pearson | Label mean by prediction quintile, bp (before fees) |
|---|---|---|---|---|
| 2021 | 694,452 | 0.19 | 0.21 | -101 / -56 / -40 / -30 / -29 |
| 2022 | 559,607 | 0.28 | 0.34 | -158 / -71 / -47 / -32 / -21 |

**Dev gate (gated rows: +30% on the day, 09:36-15:45, price >= $1).** Net = label - retail fees; interval = 95% bootstrap over tickers.

| Year | Bucket | Rows | Events / tickers | Predicted | Label (gross of fees) | Fees | **Net** [interval] | +2% hit |
|---|---|---|---|---|---|---|---|---|
| 2021 | all | 474,385 | 226 / 183 | -45 | -55 | 19 | **-74** [-81, -68] | 10% |
| 2021 | top 5% | 23,720 | 154 / 129 | +50 | -46 | 28 | **-75** [-85, -64] | 23% |
| 2021 | top 1% | 4,744 | 105 / 91 | +98 | -45 | 30 | **-74** [-102, -47] | 32% |
| 2021 | top 0.2% | 949 | 49 / 44 | +139 | -21 | 31 | **-52** [-104, +7] | 40% |
| 2021 | predicted net of fees > 0 | 21,431 | 159 / 132 | +49 | -40 | 19 | **-60** [-72, -48] | 24% |
| 2022 | all | 351,570 | 234 / 205 | -62 | -66 | 34 | **-100** [-112, -90] | 8% |
| 2022 | top 5% | 17,579 | 158 / 139 | +3 | -20 | 23 | **-43** [-55, -34] | 11% |
| 2022 | top 1% | 3,516 | 122 / 107 | +23 | -21 | 37 | **-58** [-80, -39] | 27% |
| 2022 | top 0.2% | 704 | 62 / 56 | +50 | 0 | 41 | **-40** [-74, -10] | 35% |
| 2022 | predicted net of fees > 0 | 1,110 | 62 / 57 | +30 | -37 | 13 | **-51** [-94, -8] | 28% |

**The gate fails** (it needed one bucket with its whole interval above 0 in each year; none is above 0 in either). As the plan says, no strategy was run and no 2023 or 2024 read was spent.

Read:
- The model learns something real: rank correlations of 0.19 and 0.28 out of sample, quintiles in order in both years. It is not random entry.
- It is badly over-optimistic at the top: where it predicts +98 bp, the trade made -45.
- Its best moments do hit +2% within two minutes often (35-40% for the top 0.2%). The other 60-65% lose about 110 bp (2022) to 170 bp (2021) on average, so even before fees the best bucket is
  about break-even (-21 and 0 bp). Fees then make it negative. A fee-aware target cannot fix that: the gross is not positive in any bucket.
- The same shape holds for the +1% and +3% takes and the 60 s horizon (columns in `devgate.py`'s output): the take level moves the hit rate, not the mean.
- First-seen tickers are no better (top 1%: -125 bp in 2021, -64 in 2022).

---
# v2: net-of-fees target, 3,000 events, panel features — near break-even, gate still fails
Plan v2 in `PLAN.md` (commit `30f2591`). Model `agent_scalp_net`; dataset `scalp_net_2022` (hash `70076f542ded`, 3,000 events, 14 failed, 4,658,160 rows). Script `devgate2.py`.
The label is already net of retail fees. Second attempt on the same development years.

v1's top 5%, split by price, spread, volatility and time of day, was negative before fees in every slice but one (2021 names over $20: +26 bp net, 842 rows, 24 tickers;
2022: -26), which is why v2 changed the target, the data and the information rather than adding a filter.

| Year | Bucket | Rows | Events / tickers | Predicted | **Net** [ticker interval] | Gross | +2% hit |
|---|---|---|---|---|---|---|---|
| 2021 | all | 507,936 | 704 / 454 | -69 | **-73** [-77, -69] | -53 | 9% |
| 2021 | top 1% | 5,080 | 334 / 235 | +21 | **-20** [-30, -11] | -8 | 24% |
| 2021 | top 0.2% | 1,016 | 159 / 124 | +44 | **-4** [-28, +16] | +8 | 34% |
| 2021 | predicted > 25 | 1,437 | 189 / 140 | +39 | **-11** [-30, +5] | +1 | 31% |
| 2022 | all | 355,721 | 699 / 445 | -90 | **-93** [-99, -86] | -61 | 9% |
| 2022 | top 1% | 3,558 | 245 / 189 | +3 | **-17** [-33, -6] | -5 | 16% |
| 2022 | top 0.2% | 712 | 136 / 116 | +22 | **-7** [-57, +29] | +12 | 38% |
| 2022 | predicted > 25 | 215 | 71 / 63 | +39 | **+19** [-56, +68] | +39 | 55% |

Out-of-sample rank correlation 0.31 (2021, trained on 2020) and 0.47 (2022, trained on 2020-21), against v1's 0.19 and 0.28. **Gate: fails** (no interval above 0),
but the top 0.2% is now within a few bp of break-even after every cost, and the fold with more training years is much stronger. No strategy run; 2023-24 not read.

---
# v3: every 2020-22 event, half-year folds — first positive buckets, gate missed narrowly
Plan v3 in `PLAN.md` (commit `13b95da`). Model `agent_scalp_all`; dataset `scalp_all_2022` (hash `746a24eb7c3d`, 7,604 events, 41 failed, 4,915,950 rows, step 36 s). Script `devgate3.py`.
Out-of-sample rank correlation by half: 0.41 (2020H2), 0.35, 0.33 (2021), 0.47, 0.50 (2022). Net = after spread and retail fees; interval = 95% over tickers.

| Year | Bucket | Rows | Events / tickers | Predicted | **Net** [interval] | Gross | +2% hit |
|---|---|---|---|---|---|---|---|
| 2021 | top 1% | 5,113 | 692 / 370 | +13 | **-13** [-22, -4] | +1 | 34% |
| 2021 | top 0.2% | 1,023 | 328 / 211 | +48 | **+23** [-1, +42] | +38 | 53% |
| 2021 | predicted > 25 | 1,055 | 337 / 216 | +48 | **+23** [+4, +43] | +39 | 53% |
| 2022 | top 1% | 3,594 | 317 / 223 | -1 | **-6** [-12, -1] | +2 | 14% |
| 2022 | top 0.2% | 719 | 185 / 134 | +22 | **+9** [-7, +28] | +24 | 38% |
| 2022 | predicted > 25 | 199 | 96 / 79 | +51 | **+38** [-3, +77] | +55 | 64% |

**Gate: fails narrowly** (predicted > 25 clears 0 in 2021, not in 2022: lower bound -3). Third attempt on these years, bucket one of seven: discount accordingly.
First-seen tickers: predicted > 25 is +32 bp in 2021 (n 140) and -18 in 2022 (n 35). Next (not a held-out read): the strategy in the engine on 2021-22, to see whether
the label's take-profit fills survive `through` fills, latency and one position at a time.

---
# v4: the Nasdaq order book (MBO) adds nothing measurable to the scalp model
Plan v4 in `PLAN.md` (commit `4a3d8aa`). Dataset `scalp_mbo_2022` (hash `60f8569a7392`): the 1,328 MBO event days of 2020-2022 bought by 2026-12-15 ~19:30
(`mbo_events_2020_2022.txt`; the purchase was still running), 8 failed on their own trade tape (not MBO), 2,059,200 rows, step 15 s. Script `devgate4.py`.
Same events, same learner and folds; `agent_scalp_mbo0` = v3's 50 features, `agent_scalp_mbo` = those + 14 Nasdaq-book features (`agent_mbo`). Net after spread and retail fees.

| | Rank correlation 2021 / 2022 | 2021 predicted > 25: net [interval], rows / tickers | 2022 predicted > 25 | 2021 top 0.2% | 2022 top 0.2% |
|---|---|---|---|---|---|
| without the book | 0.31 / 0.38 | -18 [-40, +8], 751 / 98 | +34 [-34, +92], 97 / 39 | -8 [-42, +30] | -21 [-70, +24] |
| with the book | 0.27 / 0.34 | -16 [-36, +5], 754 / 90 | +14 [-89, +83], 85 / 29 | -7 [-35, +24] | -26 [-78, +17] |

Read: adding the book lowers the out-of-sample rank correlation in every half-year fold (e.g. 2022H2 0.47 -> 0.42) and does not improve any top bucket. Rows with a
blank book feature are dropped from the second model (181,122 vs 193,864 in 2021), a small difference in rows, not in events. Both models, trained on 1,328 events, are
weaker than v3 trained on 7,604 (v3: predicted > 25 nets +23 and +38): on this problem the amount of training data matters more than these book features.
Not tried: signed fill flow from the book (exchange-reported side; held back pending Cooper, given the standing note on trade signing), deeper queue dynamics,
and the book as a filter on v3's own picks.

---
# Engine check of v3: stopped, not read
The full-tier batch (criterion in `PLAN.md`) was stopped by Claude Code for low system memory at 2,310 of 5,401 events (1,380 trades). No result was read. The work
stopped on 2026-12-15 at Cooper's request; `README.md` lists everything built and what is open.
