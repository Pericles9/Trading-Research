# Pooled Benjamini-Hochberg over the 14 declared tests (q = 0.10, m = 14)

Computed by `research/databento_mbo/book_cost_risk/pooled_bh.py` from each experiment's own result files. p-values are the 2020-22 out-of-fold bootstrap p-values in the direction each test claims (a gain: R2 increase, AUC lift above 0). **Every p that is small sits at the bootstrap floor (0.00025 or 0.0005), so the ranking among them carries no information; the screen is a floor test, not a measure of strength.**

| rank | exp | test | p | bh_threshold | bh_reject | d23 | lo23 | hi23 | fs_dev | fs_23 | own_fail |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | E1 | C_half_h60 | 0.00024994 | 0.0071429 | True | 0.0006584 | 0.00042447 | 0.00097635 | 0.00017678 | 0.00064215 | True |
| 2 | E1 | C_walk5k_h10 | 0.00024994 | 0.014286 | True | 0.016719 | 0.0085874 | 0.024826 | -0.00058436 | 0.022604 | True |
| 3 | E1 | C_walk5k_h60 | 0.00024994 | 0.021429 | True | 0.011647 | 0.0053528 | 0.018022 | -0.0022149 | 0.015424 | True |
| 4 | E1 | C_walk20k_h10 | 0.00024994 | 0.028571 | True | 0.022704 | 0.014014 | 0.034969 | 0.011778 | 0.019429 | False |
| 5 | E1 | C_walk20k_h60 | 0.00024994 | 0.035714 | True | 0.018633 | 0.01085 | 0.029486 | 0.0081781 | 0.016985 | True |
| 6 | E2 | T3 | 0.00024994 | 0.042857 | True |  |  |  |  |  |  |
| 7 | E2 | T4 | 0.00024994 | 0.05 | True |  |  |  |  |  |  |
| 8 | E1 | C_half_h10 | 0.00049988 | 0.057143 | True | 9.1384e-05 | 5.9765e-05 | 0.00013317 | 1.6676e-05 | 8.172e-05 | True |
| 9 | E3 | P_range5 | 0.29435 | 0.064286 | False | 0.00015294 | -0.15895 | 0.17616 | 0.092348 |  |  |
| 10 | E3 | P_opencost | 0.78161 | 0.071429 | False | 0.012834 | -0.08991 | 0.17171 | -0.072893 |  |  |
| 11 | E2 | T1 | 1 | 0.078571 | False |  |  |  |  |  |  |
| 12 | E2 | T2 | 1 | 0.085714 | False |  |  |  |  |  |  |
| 13 | E2 | T5 | 1 | 0.092857 | False |  |  |  |  |  |  |
| 14 | E2 | T6 | 1 | 0.1 | False |  |  |  |  |  |  |

Rejections at q=0.10: 8 of 14. This is stage (a) of the pre-registered replication rule only; (b) the 2023 interval and (c) the first-seen sign are in the columns and in each report. E2's 2023 numbers are in REPORT_E2 (the family file stores them per test), E3's registered lists give 2023 n=43 (descriptive only).

## Reading, stage by stage (the pre-registered replication rule: BH q < 0.10 on 2020-22; same direction with the ticker-clustered 95% CI excluding zero on 2023; sign holds on first-seen tickers)
Written by the coordinator after all three experiments had reported; none of this changes a pre-registered criterion.

| Experiment | (a) BH on 2020-22 | (b) 2023 CI excludes zero, same direction | (c) first-seen sign holds | The experiment's own pre-registered failure criterion | What the number is worth |
|---|---|---|---|---|---|
| E1 C_half h10, h60 | pass | pass | pass (about zero) | fails | change in R2 0.0001 and 0.0007 on a baseline R2 of 0.78-0.94: nothing |
| E1 C_walk5k h10, h60 | pass | pass | **fails**: 2020-22 first-seen change in R2 is -0.0006 and -0.0022 | fails | 2023 change in R2 0.017 and 0.012 |
| E1 C_walk20k h10 | pass | pass | pass | **does not fail** (thin: first-seen 0.0118 against a 0.01135 bar) | 2023 change in R2 0.023 on baseline MAE 311 bp; outcome is tied to the ladder the candidate terms describe |
| E1 C_walk20k h60 | pass | pass | pass | fails (size clause) | 2023 change in R2 0.019 |
| E2 T3, T4 (volatility ratio, directional reading) | pass | pass (+0.028, +0.029) | pass (+0.027) | not tripped as written | **comparator artifact**: trailing volatility is below chance (AUC 0.47-0.48) because it is the ratio's denominator; the book alarm alone is at chance (0.4955-0.5032); with a 300 s comparator the 2023 lifts are +0.013 and +0.011, with alarm-episode thinning +0.006 and +0.003 |
| E2 T1, T2, T5, T6 | fail (lift is negative: one-sided p = 1) | n/a | n/a | fail | the book alarm is worse than the same-alarm-rate volatility alarm |
| E3 P_range5, P_opencost (registered lists) | fail (p = 0.29, 0.78) | n/a | n/a | fail; 2023 valid n = 43 is below the 100 floor, descriptive only | the enlarged-sample P_range5 result (2020-22 change in R2 +0.115, p = 0.0045) does not replicate on 2023 (+0.050, CI includes zero) and is a deviation (D-E3-1) |

**Count.** 8 of 14 pass stage (a) and 6 of those 8 also pass (b) and (c) taken literally (E1 C_half h10, C_half h60, C_walk20k h10, C_walk20k h60; E2 T3, T4); by the experiments' own failure criteria only E1 C_walk20k h10 and E2 T3/T4 (not tripped) stand. None of the six clears the cost floor (71 bp stack, about 50 bp median spread) as a trading input, and each has a mechanical or comparator explanation that the reports spell out. Nothing here is a timing signal (D26) and nothing reopens D24 / D25.
