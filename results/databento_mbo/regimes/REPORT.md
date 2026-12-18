# The two Nasdaq-book studies redone across regimes: cross-regime report (2026-12-17)

**Status.** Measurement only. Pre-registered in `config/regimes.json` (commit `e7353ae`) before any regime outcome was read; bounded by D43 (`docs/Universe-Decisions.md`) and `results/databento_mbo/decisions_2026-12-16.md`. Reopens nothing: D5, D24, D25, D26 and D40 are unchanged. 2024 was not read (a seen slice) and 2025 is sealed. Every number is Nasdaq-book only (7-44% of SIP prints, median about 26%), conditional on the archive's momentum-day selection.
**Per-statistic reports (the numbers behind this page):** `REPORT_A.md` (resting orders, S1-S3) and `REPORT_B.md` (level crossings, S4-S6); labels: `LABELS.md`; common rulings: `STAGE2_BRIEF.md`; pooling: `POOLED_BH.md`, `artifacts/pooled_bh_72.csv`.

## What was done
Six headline statistics from the two committed studies were recomputed inside the levels of 12 regime axes (session phase, time since the +30% crossing, price bucket, momentum bucket, year, market attention, venue, spread regime, volatility regime, halt context, first-seen, ETH-dominant). Each statistic x axis is one test of heterogeneity across the axis's levels (ordinal axes: Spearman rank trend; nominal axes: difference between the two extreme levels, chosen on 2020-22 and tested on 2023). The family is fixed at 6 x 12 = 72. Develop is 2020-22, the check is 2023, and every read is repeated on first-seen tickers. Each agent first reproduced its pooled statistics from the committed reports (all reconciled, most to the last digit) before splitting.

| | Statistics | Regime-free value reproduced |
|---|---|---|
| A, resting orders | S1 young-vs-aged pull hazard; S2 approach-minus-flat pull contrast for large orders; S3 bid-side aged near-band depth vs 60 s return | S1 +37.9 pp (2020-22), +33.7 pp (2023); S2 +0.955 standardised (all distances), +0.59 pp within 0.5 sigma-minutes; S3 -4.29 bp per SD winsorized (2020-22), -4.13 (2023) |
| B, level crossings | S4 stall share heavy minus empty; S5 reach probability, ask size in the way high minus low; S6 retest rate after a held break | S4 +0.153 [+0.074, +0.230] (2020-22), +0.128 (2023); S5 -0.203 [-0.235, -0.170]; S6 33.3 / 29.9 / 13.3% empty / light / heavy |

## Rulings made before any outcome was pooled
- **Which p to pool.** The pre-registered ticker-cluster bootstrap p on 2020-22. Not-estimable tests (the 6 ETH-dominant rows: that level has 4-5 develop tickers, so one eligible level) keep their slot in the 72 with p = 1. The permutation p is a sensitivity.
- **Halt context** uses the causal label ("no halt known today"), not the literal day-level one (which needs hindsight); the literal one is a sensitivity.
- **Thin levels** (fewer than 20 develop tickers, or a statistic's smaller arm below 20) are sign-check only and are not eligible for a test. First-seen reads under 20 tickers, including every 2023 first-seen read, are sign-check only.
- Momentum bucket, year, venue, first-seen and ETH-dominant describe the event or the day, not a decision-time state; they answer "does the finding differ across kinds of events?" and nothing a trader could condition on.

## Result of the pooled test (72 tests)
- **66 of 72 estimable.** Six are not (ETH-dominant).
- **Primary (bootstrap p):** 8 of 72 pass Benjamini-Hochberg at q = 0.10 (S1 x phase, S1 x price, S3 x volatility, S4 x spread, S5 x volatility, S3 x price, S5 x price, S5 x market attention).
- **Sensitivity (ticker-block permutation p):** 0 of 72 pass, with or without the magnitude companion for S4-S6.
- **Pre-registered replication rule** (BH on 2020-22, and the 2023 value in the same direction with its CI excluding zero, and the first-seen sign holds): **3 of 72**: S1 x session phase, S5 x volatility regime, S5 x price bucket.
- **Calibration.** Under shuffled regime labels the bootstrap p falls below 0.10 in 15.2% (resting orders) and 13.7% (level crossings) of tests, against a nominal 10%; for the nominal axes of the level-crossings tests it is 20.0%. The bootstrap p is anti-conservative here. A rank statistic over 3-5 levels takes only a handful of values, so a p at the floor says the ordering is reproducible, not that the effect is large.
- **Not satisfiable by construction:** year (R5) cannot meet the 2023 check because 2023 is a single level; first-seen (R10a) has no first-seen read.

## What the three rule-passing tests are
- **S1 x session phase.** Young-minus-aged pull contrast by phase is 29.0 (pre), 39.3 (open), 37.4 (mid), 39.1 pp (late): premarket is lower than the rest, not a monotone trend. The rank statistic passes because the ordering is reproducible; its permutation p is 0.80.
- **S5 x volatility regime and S5 x price bucket.** The reach-probability gradient is steeper in higher-volatility and higher-priced levels (rank trend +1.0 and +0.9 in develop; 2023 +1.0 and +0.7). Permutation p: 0.439 and 0.106. They are 3-level rank statistics.
- None of the three is a trading input: each is a statement about how a descriptive contrast differs across regimes, and each sits next to a permutation p that does not support it.

## Questions the panel raised
- **Is "pulled on approach" different premarket?** S2 (approaching minus flat, large orders, within 0.5 sigma-minutes) by phase, 2020-22: pre +0.8 pp [-3.0, 4.5] (1,404 rows, 115 tickers), open +5.2 [-3.2, 14.5], mid +1.7 [-2.2, 5.3], late -5.0 [-8.6, -1.7]; 2023: pre -1.4 [-5.8, 5.6], late -12.0 [-19.6, -5.4]. Premarket is indistinguishable from the pooled regular-session value (+0.59); only late-session separates from zero, negative in both slices. S2's pooled sample is thin (5,523 rows), so it is mostly sign-check.
- **Is the reach gradient an activity proxy?** Pooled develop, ask size in the way (high minus low) on P(reach within 600 s): as published -0.203 [-0.235, -0.170]; matched on last-minute traded dollars -0.170 [-0.203, -0.136] (about 84% survives); in absolute dollars -0.027 [-0.071, +0.015]. 2023: -0.202 / -0.173 / -0.010. Matched, it survives (same sign, CI excludes zero) in 34 of 35 eligible develop levels and 28 of 32 in 2023; in absolute dollars in 8 of 35 and 7 of 32. So the gradient is a statement about ask size relative to flow; it does not identify why, and plain dollar size mostly does not carry it.
- **Does the stall effect differ by venue?** S4 x venue (Nasdaq-primary vs other): extreme-level difference +0.227 in 2020-22 (bootstrap p 0.019, permutation p 0.020), +0.112 [+0.034, +0.253] in 2023, first-seen sign holds. It is the one regime result whose two p-values agree, but at m = 72 it falls just short of the BH step-up (rank 11, p 0.019 against 0.0153).

## Controls
- **Positive.** The pull hazard falls with age in every phase and both slices (about 25-34% for orders under 10 s old to 0.15-0.8% over an hour); in the level-crossings tests, (a) Nasdaq print dollars at a level's exact price in the 60 s after contact rise with the resting dollars there in 37 of 37 develop levels (35 of 35 in 2023), and (b) time to break rises with heaviness in 36 of 37 develop levels (32 of 34 in 2023; the exceptions are the high-spread-regime, $20+ and ETH-dominant levels).
- **Negative.** The same-ticker cross-day derangement the pre-registration specified is nearly empty (328 of 418 resting-order event-days have no same-ticker partner; a donor exists for about 7-10% of level-crossings rows). Both agents added a labelled variant (any event-day of the slice; cross-ticker): real values are far from the placebo (S4 +0.153 vs +0.001; S5 -0.203 vs +0.001). The study's own 900 s placebo still reproduces S4 (+0.208 [+0.127, +0.285]).
- **Null sweep** on the 'heavy' / 'large' threshold: 19 of 55 level-crossings sequences are monotone; resting-order level estimates move by several pp across the sweep, mostly non-monotonically; some ordinal trends flip sign at higher thresholds (R4, R8a).
- **Blindness** (label permutation): above.

## What this does NOT show
- It does not show a regime in which a book-based rule would clear the cost floor (71 bp / 2.5 cents; median spread about 50 bp). Nothing here is expressed in net trading terms and nothing is a timing signal (D26).
- It does not show causes. Regime axes R4, R5, R7, R10a and R10b are hindsight event descriptions.
- It does not rest on complete cells: 38 first-seen levels are under 20 tickers, 2023 first-seen reads are all sign-check only, several 2023 cells are not estimable, and three event-days (SNDL 2021-11-12, AMC 2020-11-09, RWT 2020-04-07) have no tape.
- 2024 was not read, so none of this was confirmed on a final slice; 2025 is sealed.

## Options for Cooper (not verdicts; the agents' fuller lists are in `REPORT_A.md` section 13 and `REPORT_B.md` section 11)
1. Leave the regime line here: the finding is that the six statistics are regime-stable at the level this archive can resolve, apart from the venue-dependence of the stall result and the reach gradient's size-relative-to-flow dependence.
2. The reach gradient's flow-relative dependence is the one regime-robust pattern (34 of 35 levels matched; the levels come from 12 axes cutting the same rows, so this is not 35 independent replications - added 2026-12-18, `decisions_2026-12-18.md`). If any use is wanted, it needs its own pre-registered controlled test; nothing here reopens D24 or D25.
3. Whether to run the report's all-distance S2 and premarket-inclusive runs for R2, R3, R8 and R9 as separately labelled families (resting-order agent's suggestion).
4. R5 (year): leave as not satisfiable by the letter, or define a 2023-vs-develop contrast as a new logged test (level-crossings agent's suggestion).
5. Build more repeat-ticker event-days (needs new MBO builds) if a clean same-ticker placebo is wanted.

## Reproduction
Labels: `research/databento_mbo/regimes/build_labels.py`; tests: `a_run_main.py`, `a_run_controls.py`, `a_finalize.py` and `b_tests.py`, `b_perm.py`, `b_controls.py` (exact commands and runtimes in `REPORT_A.md` section 14 and `REPORT_B.md` section 13); pooling: `python research/databento_mbo/regimes/pooled_bh.py`. All under `.venv/Scripts/python.exe` with `PYTHONPATH=E:/Trading Research`.
