# Passive long-only liquidity provision: results (development set)

Verdict for Cooper to rule on: **no candidate. Under the pre-registered rules the study stops at step 6; nothing goes to 2023 or 2024 (both stay unread by this study).**
Spec: `PREREG.md` (with Amendments 1 and 2). Code: `pl_sim.py` (simulator), `pl_an.py` (fees, outcomes), `pl_report.py` (steps 3-6, controls), `verify_fills.py`.
Run outputs (not committed, scratchpad): `pl/runs/dev2022_v1` (500 ms) and `pl/runs/dev2022_lat100` (100 ms); report text `pl/report_dev2022_v1.txt`.

## Data
`behaviors_dev_2022` events (1,500 sampled 2020-2022, seed 7). 919 events have gated rows; 282,349 postings (each 15 s gated decision is one posting,
under 7 entry prices x 3 fill models); 99.4% at price >= $1. Train 2020-2021: 201,482 postings, 604 events, 449 tickers. Test (2022, tickers unseen in
train): 66,016 postings, 215 events, 173 tickers. 0 simulator errors. Fill rule checked by an independent brute-force re-implementation: 250 of 250 match.

## 1. Premise: what a fill at the bid is worth (TT fills within 60 s, event-weighted, bp vs our price)

| split | entry | fills / events | half-spread | mid +1 s | mid +60 s | mid +300 s | bid +60 s |
|---|---|---|---|---|---|---|---|
| train | join bid (j0) | 120,995 / 586 | 25.5 | -20.7 | -45.8 | -71.7 | -75.8 |
| train | improve (imp) | 133,218 / 592 | 26.3 | -16.6 | -39.1 | -70.8 | -69.1 |
| test | j0 | 38,669 / 211 | 26.6 | -28.0 | -53.3 | -84.8 | -85.1 |
| train, QJ (optimistic) | j0 | 154,695 / 594 | 25.9 | +4.8 | -14.5 | -43.3 | -44.4 |
| train, TOUCH (naive) | j0 | 196,621 / 604 | 27.5 | +23.9 | +16.4 | -16.0 | -13.8 |

Read: the naive fill rule (a fill whenever the bid touches our price) shows the textbook half-spread capture (+24 bp). Requiring evidence that a seller
actually traded through our price turns it into -21 bp one second later: the fills we can prove are the ones where the price was falling through us.
Even the optimistic queue model is about zero at 1 s and negative by 60 s. After the +30% gate the drift is negative (D25), so inventory loses with time.

## 2. Grid: 252 configs (7 entry prices x 3 lifetimes x 12 exits), train, TT, price >= $1
- **F1 fees: 0 of 252 have a positive mean**; 2 have a positive median; best mean -43.3 bp per fill (z2 / 15 s / passive exit at the entry spread, 300 s).
- **No fees (F0): 0 of 252 positive**; best -28.0.
- **Optimistic queue fills + F1: 0 of 252 positive**; best -20.3. QJ + F0 best -4.6 (median +16).
- Chosen by the registered rule (max lower 90% CI bound): z2 / 15 s / xp_s0_300_0.

## 3. Chosen config on test (2022 unseen tickers), TT + F1
Per fill: event mean **-69.1 bp**, median -13.9, CI95 [-96.3, -45.1], 132 events, 110 tickers. Per posting: -0.65 bp (fill rate 0.7%).
Candidate rule (mean > 0, median > 0, per-posting > 0): **FAIL**. Sensitivities (none rescue): F0 -51.1; QJ F1 -31.3; QJ F0 -13.2 (median +14.2);
by year (all tickers) 2020 -50.8, 2021 -36.0, 2022 -70.6. Latency 100 ms instead of 500 ms: test -66.2 (vs -69.1); every config moves by < 3 bp.

## 4. Conditioning (train only)
- Pre-registered xgboost of per-posting net: predicts <= 0 for every train and test posting, so it never posts (the model's answer is "don't").
- Quintile tables: no quintile of 14 features has a positive per-fill mean except price Q5 (>= $52: -0.6 mean, +6.4 median). Medians are positive in
  most cells while means are negative: see the tail below.
- **Amendment 2 (post-hoc, written before its read):** price >= $18.60 and spread >= 5 ticks. Train per fill -11.9 (median +7.0). Test, once:
  **-37.6 bp, median -0.9, CI95 [-81.9, -1.8], 24 events: FAIL.**

## 5. Why it loses: the tail
Chosen config, TT + F1, train: 1,491 fills, median **+12.3 bp**, mean -31.0. The worst 5% of fills average **-555 bp** and are 53% of all losses;
without them the mean is still -3.7. 79 fills lose more than 300 bp. A resting bid earns a little most of the time and is run over by the collapses,
and the price stop (the `_1` exits) makes it worse, because it sells into the same gap.

## 6. Controls
- Positive (ORACLE, look-ahead by construction): TT j0 fills kept only when the bid 300 s later is above our price: +151.6 bp mean, +113.8 median
  (740 events). The pipeline sees an edge when one exists.
- Naive (TOUCH): the same chosen config shows +26.3 bp per fill on train and +24.1 on test under F1, i.e. a naive passive-fill backtest would have
  "passed". The difference from TT is the adverse selection.

## Known limits
The recorded tape is the market without our order. TT is pessimistic about which fills we get (only through-prints); QJ is optimistic (at-price prints on
any venue, no cancellations counted). The truth sits between, and both lose under per-share fees; QJ without fees is about zero at best.
The fee schedule is a retail approximation (maker rebate set to 0).
