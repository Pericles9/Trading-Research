# E2 plan: book thinning as a RISK flag (written 2026-12-16, BEFORE any E2 outcome was computed or read)

Pre-registration of record: `config/book_cost_risk.json`, experiment `E2_thinning_risk` (not changed). This file only makes the definitions exact.
Status at writing: no E2 outcome column has been computed. The resting-order report (`results/databento_mbo/resting_orders/REPORT.md`) was read for its
grid, gating, volatility estimator and lag; none of its Q3 outcome tables is an E2 outcome.

**Scope sentence (D26, D43).** This is risk prediction only. No result is an entry or exit timing signal, no stand-aside rule is specified or backtested,
nothing short is specified or implied (D5), 2024 is not read (seen slice), 2025 is sealed (D40). Nasdaq book only (7-44% of SIP prints). No trade signing:
the near-band depth is by the resting order's own side and the sum is over both sides; no flow, CVD, OFI, `fill_b` / `fill_a`.

## 1. The 6 declared tests
Alarm = the frozen thinning detector (section 3). Event "worst decile of the outcome" per section 4. Statistics per section 6.

| test | outcome | h | worst decile is |
|---|---|---|---|
| T1 | O_minexc | 10 s | lowest decile (most negative minimum, bp) |
| T2 | O_minexc | 60 s | lowest decile |
| T3 | O_rvratio | 10 s | highest decile |
| T4 | O_rvratio | 60 s | highest decile |
| T5 | O_spreadw | 10 s | highest decile |
| T6 | O_spreadw | 60 s | highest decile |

For each test and each slice: (a) AUC lift = AUC(book alarm) - AUC(trailing-volatility-only alarm at the same alarm rate); (b) tail-probability difference
P(worst decile | alarm) - P(worst decile | no alarm). The 6 headline numbers are (a) on 2020-22, repeated unchanged on 2023 and on first-seen tickers. (b) is the
pre-registered companion statistic. A binary alarm's AUC is (TPR + TNR) / 2 = 0.5 * (1 + TPR - FPR).

## 2. Lattice, timing and lag
- Event-days: the resting-order study's own frozen list (`results/databento_mbo/resting_orders/artifacts/event_list.json`), `stage2` (2020-22, 300 listed, 299 unique event-days;
  SNDL 2021-11-12 fails in the DayStore merge and is dropped there) and `stage3` (2023, 120). `stage4` (2024) is never opened; any file read is dated
  2020-01-01 to 2023-12-31 (asserted in code). First-seen = the list's `first_seen` flag (D38).
- Lattice: decision-grid points u_k = 04:00 ET + 19,800 s + 10 k s, k = 0..2339 (09:30:00 to 15:59:50), i.e. the resting-order study's own regular-session snapshots.
- Timing (the resting-order Q3 convention, kept so numbers reconcile): the book state is the replay as of u (messages with `ts_recv <= u`); decision time t = u + 0.5 s
  (signal lag); the outcome reference time is tau0 = u + 1 s (0.5 s signal lag + 0.5 s order latency; the whole second after t). Outcome window = [tau0, tau0 + h].
  Consolidated mid / spread = last valid quote (0 < bid <= ask) as of each whole second (1 s series), exactly as the resting-order `m1`.
- Gate (valid lattice point; overlapping reasons are counted separately): consolidated mid finite and the vol-normalised band scale finite (sigma_bp from the 300 s ending at the second of u, >= 60 finite changes);
  Nasdaq best bid and best ask both exist; |Nasdaq mid / consolidated mid - 1| <= 100 bp; consolidated spread finite and > 0 at u; the near-band depth at u - 5 s finite and > 0
  (otherwise the 5 s relative change is undefined); trailing 1-minute realised volatility finite.
  The n removed is reported by reason and slice.

## 3. Detector (frozen on 2020-22 before any outcome; `E2_FROZEN.md`)
- sigma-minute = sigma_bp(u) * sqrt(60) (the resting-order study's band unit; sigma_bp = std of 1 s log mid changes over the 300 s ending at the second of u).
- Near-band depth D(u) = USD resting on the Nasdaq book, both sides, in orders whose distance from the consolidated mid (own side; priced through the mid counts as <0.5) is
  < 1 sigma-minute: the sum of the replay's `bid_b0_usd + bid_b1_usd + ask_b0_usd + ask_b1_usd` (bands < 0.5 and 0.5-1).
  Each of D(u) and D(u - 5 s) uses the sigma-minute and mid of its own time. (The 10 s snapshots of the committed cache have no u - 5 s point, so the replay is re-run on a 5 s
  grid with the unchanged kernel; the 10 s lattice values are cross-checked against the committed cache.)
- 5 s relative change A(u) = D(u) / D(u - 5 s) - 1. Alarm(u) = A(u) <= -X/100 (X in whole percent), with D(u - 5 s) > 0.
- X = the single whole-percent value whose alarm rate over valid 2020-22 lattice points is closest to 5% (tie: the larger X). Chosen from `D` only. No other detector is tried.
- Same-alarm-rate trailing-volatility-only detector: score = rv60(u) = root-mean-square of the 60 one-second log mid changes ending at the second of u (changes known as of u,
  the resting-order lag); alarm = the top fraction of rv60, where the fraction is the book alarm's own rate IN THE SAME SLICE (so both alarms fire at the same rate on every slice; ties broken
  by sigma_bp). Sensitivity, not one of the 6: the same with the 300 s sigma_bp as the score, and the 2020-22 frozen rv60 threshold applied unchanged (the rates then differ by slice).
- Spread-widening alarm (positive control, frozen with the detector from spread columns only): S(u) = spread(u) / spread(u - 5 s); alarm when S(u) >= its 95th percentile on valid 2020-22 points
  (if ties at 1.0 make that rule degenerate, the smallest S with rate <= 5% is used; the actual rate is written in `E2_FROZEN.md`).

## 4. Outcomes (all as of tau0 = u + 1 s, window length h in {10, 60} s, from the 1 s consolidated series)
- O_minexc(h) = 10^4 * ln( min over s in [tau0, tau0 + h] of mid(s) / mid(tau0) ), bp, <= 0 by construction (a risk tail for a long position). Worst = lowest.
- O_rvratio(h) = RMS of the h one-second log mid changes in (tau0, tau0 + h] divided by rv60(u); defined only when rv60(u) > 0 (n undefined is reported). Worst = highest.
- O_spreadw(h) = spread(tau0 + h) / spread(tau0), both as-of last valid quote. Worst = highest. (Deviation from "t + h relative to t": spread at tau0, not at t, so all three outcomes share one anchor.)
- Worst decile: the 10% cut of the outcome over the valid 2020-22 lattice points, pooled over event-days (cut fixed on 2020-22 and applied unchanged to 2023 and to first-seen tickers). "In the worst decile" means
  at or beyond the cut; ties at the cut can make the base rate slightly above 10% and the base rate is reported per slice. Sensitivity: the cut re-computed out-of-fold (5 ticker-blocked folds of 2020-22).

## 5. Controls (all run on flags only after the frozen alarm exists)
1. Negative A: the same-alarm-rate trailing-volatility-only detector (it is the comparator of the AUC lift; also reported by itself).
2. Negative B: time-shifted placebo. Each name-day's alarm vector is circularly shifted by a random whole number of minutes m (1..389; 6 lattice points per minute; seeded per event-day) and scored against the unshifted
   outcomes. 50 repetitions with different seeds; reported as the mean and the 2.5 to 97.5 percentile range of the point estimate. Expectation: lift and tail difference about 0.
3. Blindness: each event-day gets another event-day of the same slice as partner (seeded derangement); the alarm at lattice point k is the partner's alarm at the same clock time k, scored against this event-day's outcomes.
   50 repetitions. Expectation about 0.
4. Positive: the spread-widening alarm against O_spreadw (worst decile) at h = 10 and 60 s: the AUC of that alarm against 0.5 and its tail-probability difference. The direction is not asserted ahead
   (a spike in spread at u could keep widening or mean-revert); the control is read as "discriminates" when its AUC differs from 0.5 with the ticker-clustered interval excluding 0.5, and the sign is reported as found.
   The book alarm's own plain AUC against 0.5 is also given.

## 6. Statistics and uncertainty
- Counts per ticker (2x2: alarm x worst-decile) for each alarm type; ticker-clustered bootstrap (resample tickers with replacement, 4,000 repetitions, seed 20261216), percentile 95% intervals (D38).
  Two-sided raw p from the bootstrap sign share; BH thresholds k * 0.10 / 14 for the 6 sorted raw p (family size 14 fixed in the pre-registration; the coordinator pools BH across E1, E2, E3).
- Serial dependence: (i) ticker clustering is the primary; (ii) n_eff for the alarm group = n_alarm * (iid binomial variance / ticker-cluster bootstrap variance) of P(worst decile | alarm); (iii) sensitivity: event-day-cluster bootstrap and an
  alarm-episode thinning (follow-on alarms within 60 s of the previous alarm dropped), with the number of episodes reported.
- Ticker-blocked folds: nothing is fitted to outcomes except the decile cuts; the out-of-fold decile and the out-of-fold X (re-chosen on the other 4 folds from `D` alone) are the sensitivity for 2020-22.
- Descriptive extras (labelled, not among the 6 or the 14): the book alarm's tail difference within deciles of rv60 (vol-matched, standardised over strata); median and mean of O_minexc with and without an alarm in bp, beside the cost floor.

## 7. Failure criterion (as pre-registered; evaluated per test)
Fails if (i) AUC lift < 0.02 on 2023, or (ii) no lift (point estimate <= 0, or interval including zero with the sign not kept) on first-seen tickers, or (iii) the lift vanishes against the same-alarm-rate trailing-volatility detector (lift <= 0 in any of 2020-22 / 2023).
Replicated (family rule) only if the 2020-22 BH condition holds, the 2023 direction repeats with a ticker-clustered 95% interval excluding zero, and the sign holds on first-seen tickers.

## 8. Resources and resumability
At most 2 worker processes; per event-day cache `results/databento_mbo/book_cost_risk/e2_artifacts/e2_book/<TICKER>_<DATE>.v1.npz` (stage A: book columns + 1 s mid and spread series; no outcome) and a stage-B outcome table built from
those arrays. Stage A for 2020-22 runs first; the detector is frozen from it; only then do stage B and stage A for 2023 proceed.
