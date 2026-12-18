# E2: does a thinning Nasdaq book flag larger adverse tails than trailing volatility alone? (risk prediction only)

Written 2026-12-17. Pre-registration of record: `config/book_cost_risk.json`, experiment `E2_thinning_risk` (unchanged). Plan written before any outcome: `results/databento_mbo/book_cost_risk/e2_PLAN.md`. Frozen detector, written before any outcome: `results/databento_mbo/book_cost_risk/E2_FROZEN.md`. Code: `research/databento_mbo/book_cost_risk/e2_*.py`.
Artifacts: `results/databento_mbo/book_cost_risk/e2_artifacts/`; charts: `.../e2_charts/`. Copy of this report: `results/reports/databento_mbo_book_cost_risk_E2_report.md`.

**Read this first (applies to every number below).**
- **Risk prediction only (D26, D43).** Nothing here is an entry or exit timing signal, no stand-aside rule is specified or backtested, nothing short is specified (D5). The outcomes are risk quantities for a long position.
- **Nasdaq's book only** (Nasdaq-routed prints were 7-44% of SIP prints on the pilot days, median about 26%). The consolidated mid and spread come from the SIP. The detector sees one venue.
- **Selection:** every event-day is a spine momentum event (D4 Amendment A13: the rejected population is on no table). All results are conditional on that selection.
- **No trade signing.** The near-band depth is the resting order's own side, both sides summed. No flow, CVD, OFI, `fill_b`/`fill_a`.
- 2024 was not read (seen slice); 2025 is sealed (D40). Every file read is dated 2020-01-07 to 2023-12-28 (asserted in code). Offline (D14).
- **Headline in one paragraph.** Against the pre-registered comparator (a trailing-volatility-only alarm firing at the same rate), the thinning alarm has a *negative* AUC lift for 4 of the 6 tests (O_minexc: about -0.065 to -0.088; O_spreadw: about -0.014 to -0.032) and a *positive* lift of about +0.023 to +0.029 for the two O_rvratio tests.
  The positive lift is produced by the comparator, not by the book: trailing volatility has AUC 0.47-0.48 (below chance) for O_rvratio because it is the denominator of that ratio, while the book alarm alone sits at AUC 0.4955-0.5032 on 2020-22 and 2023 (about chance; the interval of AUC - 0.5 includes zero for T3 on 2020-22, and excludes it on both sides across T3 2023 and T4).
  The book alarm's own tail-probability difference is small (about -2.5 to +1.6 percentage points on 2020-22 and 2023 pooled) and its mean effect on the lowest mid over the next 10 s is -1 to -3 bp, against 50 bp median spread and 71 bp round-trip stack. This is the shape of the evidence; see sections 5 and 7 for what is and is not shown.

## 1. Questions and pre-specified outcomes
Question (verbatim from the pre-registration): does a thinning burst (near-band depth falling quickly) flag larger adverse tails over the next 60 s than trailing volatility alone, at the same alarm rate?
(The pre-registration's detector clause also mentions "or cancel rate far above its own baseline"; the declared detector text is the near-band depth clause only, one definition. No cancel-rate detector was built; see section 9.)

The 6 declared tests = {O_minexc, O_rvratio, O_spreadw} x {10 s, 60 s}. Statistic: AUC lift of the alarm over a same-alarm-rate trailing-volatility-only alarm for the event "the outcome is in its own worst decile"; also the plain tail-probability difference alarm minus no alarm.
Failure criterion (pre-registered): AUC lift below 0.02 on 2023, or no lift on first-seen tickers, or the lift vanishes against the same-alarm-rate trailing-volatility detector. Family: 14 tests, BH q = 0.10 (E1 6 + E2 6 + E3 2; the coordinator pools).

## 2. Data and event selection
| Item | Value |
|---|---|
| Event lists | the resting-order study's frozen list `results/databento_mbo/resting_orders/artifacts/event_list.json` (sha256 `795237de...033e1b`), `stage2` (2020-22) and `stage3` (2023); `stage4` (2024) never opened |
| 2020-22 (develop) | 300 listed, 299 unique event-days; SNDL 2021-11-12 fails in the Terminal DayStore merge (ArrowTypeError, same as the resting-order study); **298 event-days, 258 tickers**; first-seen: 79 event-days / 79 tickers |
| 2023 (check) | **120 event-days, 112 tickers**; first-seen: 12 event-days / 12 tickers (too thin for calibrated intervals; a sign check) |
| Replay | the committed per-order kernel `research/databento_mbo/resting_orders/replay.py` by import, unmodified, re-run on a 5 s grid (the committed cache has 10 s snapshots, so D(u - 5 s) did not exist). On the 2 event-days checked the 10 s lattice values equal the committed cache exactly (max abs difference 0.0). |
| Lattice | 09:30:00 to 15:59:50 ET every 10 s: 2,340 points per event-day |

**Gate (valid lattice point).** Reasons overlap; a point can fail several. The `|Nasdaq mid - consolidated mid| > 100 bp` count reconciles with the resting-order report (2023: 31,394 exact; 2020-22: 61,795 here against 61,634 there, the difference being the 173 no-mid points that fail this test by NaN).

| slice | event-days | lattice points | valid | no mid or sigma | no Nasdaq touch | |Nasdaq mid - consolidated mid| > 100 bp | no spread at u | no valid near-band depth at u - 5 s (D(u-5)=0 or undefined) | no 1-min realised vol |
|---|---|---|---|---|---|---|---|---|---|
| 2020-22 | 298 | 697,320 | 431,827 (61.9%) | 173 | 0 | 61,795 | 578 | 240,948 | 173 |
| 2023 | 120 | 280,800 | 139,449 (49.7%) | 0 | 0 | 31,394 | 2,723 | 128,037 | 0 |

The largest removal is the E2-specific requirement that the near-band depth 5 s earlier be positive and defined (35% of 2020-22 points, 46% of 2023 points): a 5 s relative change is undefined when there is nothing near the mid to fall. Results below describe only the points where the book had near-band depth 5 s earlier and a valid quote state.

## 3. Definitions (exact; full text in `e2_PLAN.md`)
- **Timing.** Book state as of u (messages with `ts_recv <= u`). Decision time t = u + 0.5 s (signal lag). Outcome reference tau0 = u + 1 s (the resting-order Q3 convention: t plus 0.5 s order latency). Outcome window [tau0, tau0 + h]. Consolidated mid and spread: last valid quote (0 < bid <= ask) as of each whole second.
- **sigma-minute** = sigma_bp(u) x sqrt(60); sigma_bp = std of 1 s log mid changes over the 300 s ending at the second of u (the resting-order estimator and lag).
- **Near-band depth D(u)** = Nasdaq resting USD within 1 sigma-minute of the consolidated mid, own side, both sides summed (the replay's `bid_b0_usd + bid_b1_usd + ask_b0_usd + ask_b1_usd`; through-the-mid orders count). D(u - 5 s) uses its own mid and sigma.
- **5 s relative change** A(u) = D(u) / D(u - 5 s) - 1. **Alarm** = A(u) <= -65% (frozen X = 65).
- **O_minexc(h)** = 10^4 ln(min over [tau0, tau0 + h] of mid / mid(tau0)) bp (<= 0; lowest = worst). **O_rvratio(h)** = RMS of the h one-second log mid changes after tau0 divided by rv60(u) (defined only if rv60 > 0; highest = worst).
  rv60(u) = RMS of the 60 one-second log mid changes ending at the second of u. **O_spreadw(h)** = spread(tau0 + h) / spread(tau0) (highest = worst).
- **Worst decile**: the 10% cut of the outcome over valid 2020-22 lattice points pooled, applied unchanged to 2023 and to first-seen: O_minexc10 <= -45.2 bp; O_minexc60 <= -146.3 bp; O_rvratio10 >= 2.044; O_rvratio60 >= 2.376; O_spreadw10 >= 1.809; O_spreadw60 >= 2.013.
  The base rate in each slice is printed in the main table (10.0% on 2020-22 by construction; other slices differ because the 2020-22 cut is applied unchanged: 2023 9.8% to 13.1%, first-seen 6.0% to 10.6%).
- **Same-alarm-rate trailing-volatility-only alarm**: the top fraction of rv60(u) among valid points of the slice being scored, the fraction equal to the book alarm's own rate in that slice (ties by sigma_bp); so the two alarms fire at the same rate on every slice. (Sensitivities in section 6.)
- **AUC of a binary alarm** = 0.5 x (1 + TPR - FPR). **AUC lift** = AUC(book alarm) - AUC(volatility alarm). Intervals: ticker-clustered bootstrap (4,000 resamples, seed 20261216); two-sided p = share of resamples on the other side of zero.
- **Time-shifted placebo**: each name-day's alarm vector circularly shifted by a random whole number of minutes (1-389, seeded) and scored against the unshifted outcomes; **blindness**: each event-day scored with another event-day's alarm at the same clock time (seeded derangement). 50 repetitions each.

## 4. The frozen detector (E2_FROZEN.md, written 2026-12-17 22:03:17 before any outcome)
X = **65%**, the whole-percent value giving the alarm rate closest to 5% on valid 2020-22 points: **4.958%** of 431,827 valid points = 21,410 alarm points on 298 event-days.
Chosen from the near-band depth columns only; no outcome was computed before the file was written, and 2023 stage-A files were built after it. No other detector variant was tried.
Per-event-day alarm rate (10/25/50/75/90th percentile): 1.72%, 3.20%, 6.13%, 8.01%, 10.65%: the alarm is concentrated in some event-days (chart `e2_c06`). Applied unchanged to 2023 the pooled rate is 5.78% (first-seen: 4.16% and 4.53%).

## 5. Findings per test
All intervals are 95% ticker-clustered bootstrap intervals; n counts lattice points (serially dependent: the last column gives n_eff of the alarm group from the ratio of the iid-binomial to the ticker-cluster variance of P(tail | alarm)). Cost floor for reference: **71 bp / 2.5 cents round-trip stack; about 50 bp median quoted spread** (resting-order report 5.4, scale).

**2020-22**

| test | outcome, h | n points | tickers | alarm points (rate) | worst-decile base rate | P(tail alarm) / P(tail no alarm) | tail difference (95% CI) | AUC book / AUC vol | **AUC lift** (95% CI) | book AUC - 0.5 (95% CI) | n_eff of alarm group (ratio to n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | O_minexc 10 s | 431,827 | 258 | 21,410 (4.96%) | 10.0% | 10.6% / 10.0% | +0.60 pp [-0.04, +1.29] | 0.5016 / 0.5677 | -0.0661 [-0.0756, -0.0573] | +0.0016 [-0.0001, +0.0034] | 3,747 (0.18) |
| T2 | O_minexc 60 s | 431,827 | 258 | 21,410 (4.96%) | 10.0% | 9.8% / 10.0% | -0.18 pp [-0.94, +0.59] | 0.4995 / 0.5813 | -0.0818 [-0.0927, -0.0715] | -0.0005 [-0.0024, +0.0016] | 3,129 (0.15) |
| T3 | O_rvratio 10 s | 388,344 | 258 | 20,407 (5.25%) | 10.0% | 10.3% / 10.0% | +0.30 pp [-0.17, +0.80] | 0.5008 / 0.4783 | +0.0225 [+0.0190, +0.0263] | +0.0008 [-0.0005, +0.0022] | 17,081 (0.84) |
| T4 | O_rvratio 60 s | 388,344 | 258 | 20,407 (5.25%) | 10.0% | 9.4% / 10.0% | -0.66 pp [-1.26, -0.06] | 0.4982 / 0.4735 | +0.0247 [+0.0201, +0.0295] | -0.0018 [-0.0035, -0.0002] | 10,288 (0.50) |
| T5 | O_spreadw 10 s | 431,331 | 258 | 21,397 (4.96%) | 10.0% | 8.5% / 10.1% | -1.54 pp [-2.20, -0.87] | 0.4960 / 0.5175 | -0.0215 [-0.0261, -0.0175] | -0.0040 [-0.0057, -0.0023] | 8,105 (0.38) |
| T6 | O_spreadw 60 s | 431,268 | 258 | 21,390 (4.96%) | 10.0% | 8.8% / 10.1% | -1.23 pp [-1.93, -0.54] | 0.4968 / 0.5129 | -0.0161 [-0.0206, -0.0122] | -0.0032 [-0.0051, -0.0014] | 5,646 (0.26) |

**2023**

| test | outcome, h | n points | tickers | alarm points (rate) | worst-decile base rate | P(tail alarm) / P(tail no alarm) | tail difference (95% CI) | AUC book / AUC vol | **AUC lift** (95% CI) | book AUC - 0.5 (95% CI) | n_eff of alarm group (ratio to n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | O_minexc 10 s | 139,449 | 112 | 8,054 (5.78%) | 12.2% | 13.7% / 12.1% | +1.58 pp [+0.43, +2.79] | 0.5040 / 0.5695 | -0.0655 [-0.0779, -0.0530] | +0.0040 [+0.0011, +0.0073] | 2,092 (0.26) |
| T2 | O_minexc 60 s | 139,449 | 112 | 8,054 (5.78%) | 13.1% | 13.0% / 13.1% | -0.17 pp [-1.53, +1.25] | 0.4996 / 0.5778 | -0.0782 [-0.0901, -0.0660] | -0.0004 [-0.0036, +0.0031] | 1,506 (0.19) |
| T3 | O_rvratio 10 s | 120,903 | 112 | 7,630 (6.31%) | 10.2% | 11.1% / 10.1% | +1.00 pp [+0.16, +1.83] | 0.5032 / 0.4749 | +0.0284 [+0.0227, +0.0345] | +0.0032 [+0.0005, +0.0059] | 6,745 (0.88) |
| T4 | O_rvratio 60 s | 120,903 | 112 | 7,630 (6.31%) | 11.0% | 9.6% / 11.1% | -1.48 pp [-2.57, -0.44] | 0.4955 / 0.4662 | +0.0293 [+0.0216, +0.0378] | -0.0045 [-0.0078, -0.0013] | 5,050 (0.66) |
| T5 | O_spreadw 10 s | 139,208 | 112 | 8,045 (5.78%) | 9.8% | 8.7% / 9.9% | -1.16 pp [-2.21, -0.09] | 0.4964 / 0.5207 | -0.0243 [-0.0307, -0.0187] | -0.0036 [-0.0067, -0.0003] | 3,253 (0.40) |
| T6 | O_spreadw 60 s | 138,982 | 112 | 8,028 (5.78%) | 11.8% | 9.4% / 11.9% | -2.51 pp [-3.99, -1.08] | 0.4934 / 0.5071 | -0.0137 [-0.0190, -0.0087] | -0.0066 [-0.0105, -0.0029] | 2,337 (0.29) |

**2020-22 first-seen**

| test | outcome, h | n points | tickers | alarm points (rate) | worst-decile base rate | P(tail alarm) / P(tail no alarm) | tail difference (95% CI) | AUC book / AUC vol | **AUC lift** (95% CI) | book AUC - 0.5 (95% CI) | n_eff of alarm group (ratio to n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | O_minexc 10 s | 102,487 | 79 | 4,262 (4.16%) | 7.1% | 8.6% / 7.0% | +1.64 pp [+0.51, +2.93] | 0.5050 / 0.5790 | -0.0740 [-0.1043, -0.0476] | +0.0050 [+0.0015, +0.0091] | 699 (0.16) |
| T2 | O_minexc 60 s | 102,487 | 79 | 4,262 (4.16%) | 7.2% | 8.6% / 7.1% | +1.54 pp [-0.19, +3.34] | 0.5046 / 0.5928 | -0.0882 [-0.1201, -0.0605] | +0.0046 [-0.0005, +0.0109] | 589 (0.14) |
| T3 | O_rvratio 10 s | 92,519 | 79 | 4,054 (4.38%) | 10.3% | 9.9% / 10.3% | -0.38 pp [-1.41, +0.61] | 0.4991 / 0.4820 | +0.0172 [+0.0102, +0.0255] | -0.0009 [-0.0031, +0.0014] | 3,331 (0.82) |
| T4 | O_rvratio 60 s | 92,519 | 79 | 4,054 (4.38%) | 10.6% | 9.4% / 10.6% | -1.25 pp [-2.68, +0.14] | 0.4972 / 0.4786 | +0.0187 [+0.0096, +0.0290] | -0.0028 [-0.0061, +0.0003] | 1,454 (0.36) |
| T5 | O_spreadw 10 s | 102,390 | 79 | 4,259 (4.16%) | 9.0% | 7.3% / 9.1% | -1.82 pp [-3.04, -0.58] | 0.4956 / 0.5176 | -0.0220 [-0.0317, -0.0138] | -0.0044 [-0.0073, -0.0014] | 1,964 (0.46) |
| T6 | O_spreadw 60 s | 102,370 | 79 | 4,259 (4.16%) | 9.7% | 8.2% / 9.7% | -1.52 pp [-2.97, -0.09] | 0.4965 / 0.5140 | -0.0174 [-0.0248, -0.0109] | -0.0035 [-0.0069, -0.0002] | 1,566 (0.37) |

**2023 first-seen**

| test | outcome, h | n points | tickers | alarm points (rate) | worst-decile base rate | P(tail alarm) / P(tail no alarm) | tail difference (95% CI) | AUC book / AUC vol | **AUC lift** (95% CI) | book AUC - 0.5 (95% CI) | n_eff of alarm group (ratio to n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1 | O_minexc 10 s | 13,813 | 12 | 626 (4.53%) | 11.3% | 17.4% / 11.0% | +6.36 pp [+2.13, +11.14] | 0.5137 / 0.5638 | -0.0501 [-0.0720, -0.0152] | +0.0137 [+0.0037, +0.0298] | 331 (0.53) |
| T2 | O_minexc 60 s | 13,813 | 12 | 626 (4.53%) | 11.5% | 16.0% / 11.3% | +4.66 pp [-1.15, +11.58] | 0.5099 / 0.5763 | -0.0664 [-0.0844, -0.0372] | +0.0099 [-0.0024, +0.0265] | 132 (0.21) |
| T3 | O_rvratio 10 s | 11,629 | 12 | 584 (5.02%) | 10.2% | 12.3% / 10.1% | +2.27 pp [-0.74, +5.40] | 0.5059 / 0.4785 | +0.0274 [+0.0114, +0.0491] | +0.0059 [-0.0019, +0.0138] | 522 (0.89) |
| T4 | O_rvratio 60 s | 11,629 | 12 | 584 (5.02%) | 9.4% | 9.9% / 9.4% | +0.52 pp [-4.80, +5.71] | 0.5015 / 0.4748 | +0.0267 [+0.0055, +0.0538] | +0.0015 [-0.0144, +0.0154] | 240 (0.41) |
| T5 | O_spreadw 10 s | 13,763 | 12 | 626 (4.55%) | 6.0% | 6.9% / 6.0% | +0.91 pp [-3.49, +5.18] | 0.5035 / 0.5355 | -0.0320 [-0.0663, -0.0117] | +0.0035 [-0.0137, +0.0230] | 278 (0.44) |
| T6 | O_spreadw 60 s | 13,704 | 12 | 621 (4.53%) | 7.2% | 8.1% / 7.2% | +0.84 pp [-4.24, +4.50] | 0.5027 / 0.5250 | -0.0223 [-0.0502, -0.0107] | +0.0027 [-0.0126, +0.0155] | 236 (0.38) |

Reading of the table, described not interpreted:
- **O_minexc (T1, T2).** The volatility alarm is a clear predictor of the worst decile (AUC 0.56-0.59 on every slice), the book alarm is at 0.500-0.514. Lift is -0.065 to -0.088 on every slice (intervals exclude zero, all negative). The book alarm's tail-probability difference is +0.6 pp [-0.04, +1.3] (T1, 2020-22), +1.6 pp [+0.4, +2.8] (T1, 2023) and about -0.2 pp for T2 on both slices (intervals include zero); first-seen 2023 (12 tickers) is thin (n_eff about 130-330).
- **O_rvratio (T3, T4).** Lift +0.023 [+0.019, +0.026] and +0.025 [+0.020, +0.029] on 2020-22; +0.028 [+0.023, +0.035] and +0.029 [+0.022, +0.038] on 2023; +0.017 to +0.027 on first-seen. The comparator's AUC is 0.466-0.482 (anti-predictive, because rv60 is the denominator of the outcome); the book alarm's own AUC - 0.5 is +0.0008 [-0.0005, +0.0022] (T3 2020-22), +0.0032 [+0.0005, +0.0059] (T3 2023), -0.0018 [-0.0035, -0.0002] (T4 2020-22), -0.0045 [-0.0078, -0.0013] (T4 2023): of the order of 0.001-0.005 either sign.
- **O_spreadw (T5, T6).** Lift -0.014 to -0.032 on every slice (intervals exclude zero, negative); the book alarm's own AUC is 0.493-0.497 (below chance, intervals exclude 0.5 on 2020-22 and 2023) and its tail difference is -1.2 to -2.5 pp (a thinning alarm is followed by a *lower* chance of a large spread ratio; the alarm and the spread outcome are not independent states: the spread at u already carries the thinning).
- **Serial dependence.** n_eff of the alarm group is 0.14-0.89 of n (ratios in the last column): the minute-scale persistence of alarms and the concentration in some event-days matter. Event-day clustering gives nearly the same intervals as ticker clustering (section 6). Alarm-episode thinning (follow-on alarms within 60 s dropped) keeps every sign (section 6), with a much smaller alarm set and smaller lifts in absolute size.

**BH at the pre-registered family size 14, on 2020-22 (6 raw p-values; the coordinator pools across E1/E2/E3).** The bootstrap p floor is 0.0005. Two readings, both shown:

| rank | test | raw two-sided p (bootstrap floor 0.0005) | BH threshold k*0.10/14 | passes |
|---|---|---|---|---|
| 1 | T1 | 0.0005 | 0.0071 | True |
| 2 | T2 | 0.0005 | 0.0143 | True |
| 3 | T3 | 0.0005 | 0.0214 | True |
| 4 | T4 | 0.0005 | 0.0286 | True |
| 5 | T5 | 0.0005 | 0.0357 | True |
| 6 | T6 | 0.0005 | 0.0429 | True |

Every test has a two-sided raw p of 0.0005 because every lift's interval excludes zero, in either direction, so a two-sided BH reading passes all six, including the four with a *negative* lift. The pre-registered hypothesis is a positive lift, so the directional reading is the faithful one:

| rank | test | raw one-sided p (lift > 0) | BH threshold k*0.10/14 | passes |
|---|---|---|---|---|
| 1 | T3 | 0.00025 | 0.0071 | True |
| 2 | T4 | 0.00025 | 0.0143 | True |
| 3 | T1 | 1.00000 | 0.0214 | False |
| 4 | T2 | 1.00000 | 0.0286 | False |
| 5 | T5 | 1.00000 | 0.0357 | False |
| 6 | T6 | 1.00000 | 0.0429 | False |

**Failure criterion, per test, as pre-registered.**
| test | (i) 2023 lift < 0.02 | (ii) no lift on first-seen | (iii) lift vanishes vs the same-rate volatility alarm | status as literally written |
|---|---|---|---|---|
| T1 O_minexc 10 s | yes (-0.065) | yes (-0.074, -0.050) | yes (negative on every slice) | **fails** |
| T2 O_minexc 60 s | yes (-0.078) | yes (-0.088, -0.066) | yes | **fails** |
| T3 O_rvratio 10 s | no (+0.028) | no (+0.017, +0.027) | no (+0.023, +0.028) | criterion not triggered |
| T4 O_rvratio 60 s | no (+0.029) | no (+0.019, +0.027) | no (+0.025, +0.029) | criterion not triggered |
| T5 O_spreadw 10 s | yes (-0.024) | yes (-0.022, -0.032) | yes | **fails** |
| T6 O_spreadw 60 s | yes (-0.014) | yes (-0.017, -0.022) | yes | **fails** |

For T3 and T4 the criterion is "not triggered" **only as the statistic is written**. The lift there is the comparator's below-chance AUC, not discrimination by the book alarm (book AUC about 0.50); with the 300 s-sigma comparator at the same rate the 2023 lifts are +0.0129 and +0.0114 (below 0.02), and under alarm-episode thinning +0.006 and +0.003 (section 6). Whether this counts as a "replicated" finding under the family rule is a Cooper / coordinator decision; this report does not claim a risk-prediction result from it.

### What the tail difference is worth beside the cost floor (descriptive)
Mean and median of O_minexc (bp) with and without a book alarm (n = lattice points; 3 groups: book alarm / no book alarm / same-rate volatility alarm):

| slice | outcome | n: book alarm / no book alarm / vol alarm | tickers | mean O_minexc bp | median bp | 10th pct bp | mean difference, book alarm minus no alarm (bp, 95% CI) | mean difference, vol alarm minus no book alarm (bp, 95% CI) |
|---|---|---|---|---|---|---|---|---|
| 2020-22 | T1 (h=10 s) | 21,410 / 410,417 / 21,410 | 258 | -15.9 / -14.7 / -61.8 | 0.0 / 0.0 / -11.0 | -48 / -45 / -171 | -1.2 [-2.1, -0.3] | -47.1 [-53.0, -42.1] |
| 2020-22 | T2 (h=60 s) | 21,410 / 410,417 / 21,410 | 258 | -53.4 / -54.1 / -189.6 | -17.2 / -16.2 / -94.6 | -144 / -146 / -475 | +0.7 [-2.0, +3.3] | -135.5 [-155.5, -119.2] |
| 2020-22 first-seen | T1 (h=10 s) | 4,262 / 98,225 / 4,262 | 79 | -13.5 / -11.8 / -59.5 | 0.0 / 0.0 / -1.5 | -38 / -35 / -168 | -1.7 [-3.4, -0.1] | -47.7 [-56.5, -36.9] |
| 2020-22 first-seen | T2 (h=60 s) | 4,262 / 98,225 / 4,262 | 79 | -47.6 / -44.4 / -187.5 | -13.3 / -12.2 / -80.4 | -130 / -115 / -490 | -3.2 [-9.2, +2.9] | -143.1 [-175.9, -108.3] |
| 2023 | T1 (h=10 s) | 8,054 / 131,395 / 8,054 | 112 | -20.5 / -17.2 / -68.0 | 0.0 / 0.0 / -15.5 | -64 / -54 / -196 | -3.3 [-5.2, -1.5] | -50.7 [-55.4, -46.1] |
| 2023 | T2 (h=60 s) | 8,054 / 131,395 / 8,054 | 112 | -64.4 / -64.4 / -206.2 | -22.2 / -15.8 / -115.9 | -179 / -178 / -533 | -0.0 [-5.5, +5.1] | -141.8 [-157.2, -127.1] |
| 2023 first-seen | T1 (h=10 s) | 626 / 13,187 / 626 | 12 | -28.4 / -15.5 / -72.8 | 0.0 / 0.0 / -19.6 | -78 / -49 / -196 | -12.9 [-26.1, -4.4] | -57.3 [-65.5, -46.8] |
| 2023 first-seen | T2 (h=60 s) | 626 / 13,187 / 626 | 12 | -75.0 / -57.8 / -217.6 | -23.0 / -14.7 / -129.0 | -205 / -163 / -482 | -17.2 [-45.3, +3.6] | -159.8 [-205.6, -95.6] |

At the 10 s horizon the book alarm is followed by a lowest mid that is on average 1.2 bp [0.3, 2.1] lower on 2020-22 and 3.3 bp [1.5, 5.2] lower on 2023 than with no alarm (12.9 bp [4.4, 26.1] on 2023 first-seen, 12 tickers, thin); at 60 s the difference is +0.7 bp [-2.0, +3.3] and 0.0 bp [-5.5, +5.1]. Against the 71 bp stack these are 2-5% of the cost floor at 10 s (2-7% of the 50 bp median spread) and indistinguishable from zero at 60 s.
The same-rate volatility alarm is followed by a lowest mid 47-57 bp lower at 10 s and 136-160 bp lower at 60 s than the no-alarm points: the volatility comparison is the one that moves risk by an amount comparable to the cost floor, and that is mechanical (high-volatility points have larger excursions).
For a long-only holder this reads as risk exposure, not as an action: the book alarm shifts the expected adverse excursion by a few bp at 10 s, which is small beside the spread the holder already pays.

## 6. Controls and sensitivities
**Negative control A, the comparator itself:** the same-alarm-rate trailing-volatility alarm is the comparator of the lift (AUC and its interval in the table above, chart `e2_c05`). It is a working positive control for T1/T2 (AUC 0.56-0.59) and an anti-predictor for T3/T4 (0.47-0.48).

**Negative control B (time-shifted placebo) and blindness control, 50 repetitions each** (AUC of the control alarm against the event; expected 0.5; the control alarm rates are 3-4% not 5% because a shifted or borrowed alarm lands on points the gate removed):

| slice | control (50 repetitions) | test | n points | mean alarm rate | AUC of the control alarm: mean [2.5, 97.5 pct of repetitions] | tail difference: mean [2.5, 97.5] |
|---|---|---|---|---|---|---|
| 2020-22 | time-shift placebo | T1 | 431,827 | 3.59% | 0.4993 [0.4982, 0.5002] | -0.38 pp [-0.92, +0.12] |
| 2020-22 | time-shift placebo | T2 | 431,827 | 3.59% | 0.4996 [0.4988, 0.5006] | -0.19 pp [-0.62, +0.32] |
| 2020-22 | time-shift placebo | T3 | 388,344 | 3.69% | 0.5011 [0.5000, 0.5021] | +0.57 pp [-0.00, +1.06] |
| 2020-22 | time-shift placebo | T4 | 388,344 | 3.69% | 0.5027 [0.5016, 0.5037] | +1.36 pp [+0.81, +1.88] |
| 2020-22 | time-shift placebo | T5 | 431,331 | 3.59% | 0.5023 [0.5014, 0.5031] | +1.19 pp [+0.74, +1.62] |
| 2020-22 | time-shift placebo | T6 | 431,268 | 3.59% | 0.5039 [0.5030, 0.5047] | +2.04 pp [+1.56, +2.47] |
| 2020-22 | blind (other event's book, same clock time) | T1 | 431,827 | 3.06% | 0.4998 [0.4983, 0.5012] | -0.12 pp [-1.02, +0.74] |
| 2020-22 | blind (other event's book, same clock time) | T2 | 431,827 | 3.06% | 0.4997 [0.4985, 0.5015] | -0.18 pp [-0.94, +0.91] |
| 2020-22 | blind (other event's book, same clock time) | T3 | 388,344 | 3.05% | 0.5001 [0.4994, 0.5009] | +0.08 pp [-0.33, +0.54] |
| 2020-22 | blind (other event's book, same clock time) | T4 | 388,344 | 3.05% | 0.5002 [0.4993, 0.5011] | +0.11 pp [-0.43, +0.67] |
| 2020-22 | blind (other event's book, same clock time) | T5 | 431,331 | 3.06% | 0.4999 [0.4987, 0.5011] | -0.05 pp [-0.77, +0.68] |
| 2020-22 | blind (other event's book, same clock time) | T6 | 431,268 | 3.06% | 0.5001 [0.4988, 0.5014] | +0.09 pp [-0.73, +0.83] |
| 2023 | time-shift placebo | T1 | 139,449 | 3.60% | 0.5010 [0.4994, 0.5023] | +0.65 pp [-0.38, +1.42] |
| 2023 | time-shift placebo | T2 | 139,449 | 3.60% | 0.5014 [0.4996, 0.5029] | +0.92 pp [-0.24, +1.88] |
| 2023 | time-shift placebo | T3 | 120,903 | 3.74% | 0.5006 [0.4992, 0.5021] | +0.28 pp [-0.39, +1.08] |
| 2023 | time-shift placebo | T4 | 120,903 | 3.74% | 0.5020 [0.5003, 0.5036] | +1.07 pp [+0.16, +1.94] |
| 2023 | time-shift placebo | T5 | 139,208 | 3.60% | 0.5039 [0.5024, 0.5053] | +1.98 pp [+1.24, +2.69] |
| 2023 | time-shift placebo | T6 | 138,982 | 3.60% | 0.5040 [0.5022, 0.5060] | +2.42 pp [+1.31, +3.63] |
| 2023 | blind (other event's book, same clock time) | T1 | 139,449 | 2.89% | 0.5000 [0.4981, 0.5018] | -0.03 pp [-1.39, +1.38] |
| 2023 | blind (other event's book, same clock time) | T2 | 139,449 | 2.89% | 0.5002 [0.4980, 0.5020] | +0.15 pp [-1.66, +1.65] |
| 2023 | blind (other event's book, same clock time) | T3 | 120,903 | 2.90% | 0.5005 [0.4991, 0.5020] | +0.31 pp [-0.59, +1.29] |
| 2023 | blind (other event's book, same clock time) | T4 | 120,903 | 2.90% | 0.5004 [0.4988, 0.5023] | +0.30 pp [-0.91, +1.56] |
| 2023 | blind (other event's book, same clock time) | T5 | 139,208 | 2.89% | 0.5001 [0.4984, 0.5014] | +0.07 pp [-1.05, +0.85] |
| 2023 | blind (other event's book, same clock time) | T6 | 138,982 | 2.89% | 0.5003 [0.4981, 0.5023] | +0.21 pp [-1.44, +1.70] |

The blindness control returns AUC 0.4997-0.5005 on every test and slice (repetition ranges include 0.5), tail differences within +/- 0.3 pp: the alarm's information, to the degree it has any, is specific to the event-day. The time-shift placebo returns AUC 0.499-0.504; its repetition ranges exclude 0.5, all above it by at most 0.004, for T4, T5 and T6: within an event-day, the outcomes (spread outcomes especially) have a slow state (some parts of the day have more spread widening and more alarms) that a minute-scale shift does not remove, so the placebo is not a clean null for those outcomes. The real alarm's AUC for T4-T6 is below chance (0.4955-0.4982), the opposite sign.

**Positive control, spread-widening alarm** (spread at u at least 2.002 x the spread 5 s earlier, 5.00% of points) against O_spreadw. The direction was not asserted ahead; the control is read as "discriminates" when its AUC differs from 0.5 with an interval that excludes 0.5:

| slice | test | n points | tickers | spread-widening alarm points (rate) | P(tail alarm) / P(tail no alarm) | tail difference (95% CI) | AUC (95% CI) | thinning-alarm AUC on the same points |
|---|---|---|---|---|---|---|---|---|
| 2020-22 | T5 | 431,062 | 258 | 21,576 (5.01%) | 7.8% / 10.1% | -2.33 pp [-3.09, -1.58] | 0.4938 [0.4918, 0.4958] | 0.4960 |
| 2020-22 | T6 | 431,000 | 258 | 21,572 (5.01%) | 7.2% / 10.2% | -2.98 pp [-3.76, -2.22] | 0.4921 [0.4901, 0.4942] | 0.4968 |
| 2020-22 first-seen | T5 | 102,336 | 79 | 4,461 (4.36%) | 6.9% / 9.1% | -2.23 pp [-3.58, -0.83] | 0.4943 [0.4908, 0.4979] | 0.4956 |
| 2020-22 first-seen | T6 | 102,317 | 79 | 4,464 (4.36%) | 7.1% / 9.8% | -2.62 pp [-3.98, -1.19] | 0.4937 [0.4900, 0.4973] | 0.4965 |
| 2023 | T5 | 139,098 | 112 | 7,400 (5.32%) | 8.1% / 9.9% | -1.79 pp [-3.24, -0.40] | 0.4949 [0.4907, 0.4989] | 0.4964 |
| 2023 | T6 | 138,876 | 112 | 7,359 (5.30%) | 8.7% / 12.0% | -3.30 pp [-4.96, -1.73] | 0.4920 [0.4880, 0.4959] | 0.4935 |
| 2023 first-seen | T5 | 13,738 | 12 | 497 (3.62%) | 9.1% / 5.9% | +3.16 pp [-1.31, +7.05] | 0.5097 [0.4956, 0.5201] | 0.5037 |
| 2023 first-seen | T6 | 13,681 | 12 | 485 (3.55%) | 10.7% / 7.1% | +3.61 pp [-1.86, +7.29] | 0.5092 [0.4956, 0.5197] | 0.5029 |

It discriminates on 2020-22 and 2023 (AUC 0.492-0.495, intervals exclude 0.5) but in the *reverse* direction (a doubled spread is more often followed by a smaller ratio: mean reversion) and weakly (AUC distance 0.005-0.008 from chance). The measurement is therefore shown to detect a mechanical, same-variable effect only weakly; the strongest demonstrated power of the harness is the volatility alarm for O_minexc (AUC 0.56-0.59). First-seen 2023 (12 tickers) shows the opposite sign with intervals that include 0.5.

**Sensitivities (not among the 6 or the 14; none selects a best cell).**

| slice | test | variant | n points | AUC lift (95% CI) | tail difference (95% CI) |
|---|---|---|---|---|---|
| 2020-22 | T1 | comparator = 300 s sigma_bp, same rate | 431,827 | -0.0617 [-0.0738, -0.0507] |  |
| 2020-22 | T1 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 431,827 | -0.0661 [-0.0756, -0.0573] |  |
| 2020-22 | T1 | clusters = event-days | 431,827 | -0.0661 [-0.0762, -0.0566] | +0.60 pp [-0.01, +1.25] |
| 2020-22 | T1 | alarm episodes only (follow-on alarms within 60 s dropped) | 407,276 | -0.0072 [-0.0089, -0.0055] | +0.72 pp [+0.12, +1.38] |
| 2020-22 | T1 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 431,827 | -0.0649 [-0.0742, -0.0562] | +0.53 pp [-0.14, +1.25] |
| 2020-22 | T2 | comparator = 300 s sigma_bp, same rate | 431,827 | -0.0854 [-0.1003, -0.0717] |  |
| 2020-22 | T2 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 431,827 | -0.0818 [-0.0927, -0.0715] |  |
| 2020-22 | T2 | clusters = event-days | 431,827 | -0.0818 [-0.0931, -0.0709] | -0.18 pp [-0.91, +0.58] |
| 2020-22 | T2 | alarm episodes only (follow-on alarms within 60 s dropped) | 407,276 | -0.0104 [-0.0121, -0.0087] | -0.04 pp [-0.70, +0.63] |
| 2020-22 | T2 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 431,827 | -0.0811 [-0.0918, -0.0712] | -0.23 pp [-0.99, +0.57] |
| 2020-22 | T3 | comparator = 300 s sigma_bp, same rate | 388,344 | +0.0102 [+0.0076, +0.0129] |  |
| 2020-22 | T3 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 388,344 | +0.0225 [+0.0190, +0.0263] |  |
| 2020-22 | T3 | clusters = event-days | 388,344 | +0.0225 [+0.0190, +0.0263] | +0.30 pp [-0.20, +0.80] |
| 2020-22 | T3 | alarm episodes only (follow-on alarms within 60 s dropped) | 363,879 | +0.0044 [+0.0031, +0.0057] | +0.93 pp [+0.34, +1.55] |
| 2020-22 | T3 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 388,344 | +0.0230 [+0.0196, +0.0268] | +0.37 pp [-0.10, +0.86] |
| 2020-22 | T4 | comparator = 300 s sigma_bp, same rate | 388,344 | +0.0088 [+0.0052, +0.0125] |  |
| 2020-22 | T4 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 388,344 | +0.0247 [+0.0201, +0.0295] |  |
| 2020-22 | T4 | clusters = event-days | 388,344 | +0.0247 [+0.0201, +0.0297] | -0.66 pp [-1.27, -0.05] |
| 2020-22 | T4 | alarm episodes only (follow-on alarms within 60 s dropped) | 363,879 | +0.0036 [+0.0021, +0.0051] | -0.03 pp [-0.72, +0.68] |
| 2020-22 | T4 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 388,344 | +0.0252 [+0.0206, +0.0298] | -0.64 pp [-1.24, -0.05] |
| 2020-22 | T5 | comparator = 300 s sigma_bp, same rate | 431,331 | -0.0214 [-0.0267, -0.0166] |  |
| 2020-22 | T5 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 431,331 | -0.0215 [-0.0261, -0.0175] |  |
| 2020-22 | T5 | clusters = event-days | 431,331 | -0.0215 [-0.0260, -0.0175] | -1.54 pp [-2.18, -0.88] |
| 2020-22 | T5 | alarm episodes only (follow-on alarms within 60 s dropped) | 406,814 | -0.0044 [-0.0058, -0.0031] | -1.31 pp [-1.98, -0.64] |
| 2020-22 | T5 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 431,331 | -0.0220 [-0.0267, -0.0177] | -1.57 pp [-2.24, -0.89] |
| 2020-22 | T6 | comparator = 300 s sigma_bp, same rate | 431,268 | -0.0191 [-0.0241, -0.0146] |  |
| 2020-22 | T6 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 431,268 | -0.0161 [-0.0206, -0.0122] |  |
| 2020-22 | T6 | clusters = event-days | 431,268 | -0.0161 [-0.0205, -0.0122] | -1.23 pp [-1.91, -0.56] |
| 2020-22 | T6 | alarm episodes only (follow-on alarms within 60 s dropped) | 406,754 | -0.0034 [-0.0048, -0.0020] | -0.85 pp [-1.53, -0.17] |
| 2020-22 | T6 | ticker-blocked 5 folds: out-of-fold X [63, 64, 66, 66, 65] and out-of-fold decile cut | 431,268 | -0.0163 [-0.0210, -0.0122] | -1.20 pp [-1.90, -0.51] |
| 2023 | T1 | comparator = 300 s sigma_bp, same rate | 139,449 | -0.0607 [-0.0753, -0.0459] |  |
| 2023 | T1 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 139,449 | -0.0893 [-0.1025, -0.0753] |  |
| 2023 | T1 | clusters = event-days | 139,449 | -0.0655 [-0.0770, -0.0533] | +1.58 pp [+0.39, +2.80] |
| 2023 | T1 | alarm episodes only (follow-on alarms within 60 s dropped) | 130,346 | -0.0077 [-0.0106, -0.0048] | +1.27 pp [+0.21, +2.42] |
| 2023 | T2 | comparator = 300 s sigma_bp, same rate | 139,449 | -0.0750 [-0.0894, -0.0605] |  |
| 2023 | T2 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 139,449 | -0.1046 [-0.1175, -0.0912] |  |
| 2023 | T2 | clusters = event-days | 139,449 | -0.0782 [-0.0898, -0.0663] | -0.17 pp [-1.54, +1.28] |
| 2023 | T2 | alarm episodes only (follow-on alarms within 60 s dropped) | 130,346 | -0.0122 [-0.0151, -0.0093] | -0.56 pp [-1.83, +0.78] |
| 2023 | T3 | comparator = 300 s sigma_bp, same rate | 120,903 | +0.0129 [+0.0085, +0.0173] |  |
| 2023 | T3 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 120,903 | +0.0409 [+0.0339, +0.0483] |  |
| 2023 | T3 | clusters = event-days | 120,903 | +0.0284 [+0.0224, +0.0343] | +1.00 pp [+0.16, +1.85] |
| 2023 | T3 | alarm episodes only (follow-on alarms within 60 s dropped) | 111,819 | +0.0062 [+0.0037, +0.0087] | +1.49 pp [+0.48, +2.53] |
| 2023 | T4 | comparator = 300 s sigma_bp, same rate | 120,903 | +0.0114 [+0.0056, +0.0178] |  |
| 2023 | T4 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 120,903 | +0.0454 [+0.0355, +0.0560] |  |
| 2023 | T4 | clusters = event-days | 120,903 | +0.0293 [+0.0217, +0.0376] | -1.48 pp [-2.55, -0.43] |
| 2023 | T4 | alarm episodes only (follow-on alarms within 60 s dropped) | 111,819 | +0.0027 [+0.0003, +0.0049] | -0.94 pp [-2.15, +0.19] |
| 2023 | T5 | comparator = 300 s sigma_bp, same rate | 139,208 | -0.0248 [-0.0318, -0.0182] |  |
| 2023 | T5 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 139,208 | -0.0323 [-0.0397, -0.0257] |  |
| 2023 | T5 | clusters = event-days | 139,208 | -0.0243 [-0.0309, -0.0184] | -1.16 pp [-2.27, -0.02] |
| 2023 | T5 | alarm episodes only (follow-on alarms within 60 s dropped) | 130,162 | -0.0063 [-0.0088, -0.0039] | -1.57 pp [-2.61, -0.52] |
| 2023 | T6 | comparator = 300 s sigma_bp, same rate | 138,982 | -0.0148 [-0.0208, -0.0093] |  |
| 2023 | T6 | comparator = frozen 2020-22 rv60 threshold (rate differs) | 138,982 | -0.0154 [-0.0220, -0.0088] |  |
| 2023 | T6 | clusters = event-days | 138,982 | -0.0137 [-0.0185, -0.0089] | -2.51 pp [-3.92, -1.16] |
| 2023 | T6 | alarm episodes only (follow-on alarms within 60 s dropped) | 130,068 | -0.0068 [-0.0095, -0.0043] | -2.85 pp [-4.30, -1.49] |

- *Comparator = 300 s sigma_bp at the same rate*: lifts keep their sign; T3/T4 shrink to +0.009 to +0.013 (below the 0.02 line), T1/T2/T5/T6 stay negative.
- *Frozen 2020-22 rv60 threshold applied unchanged* (the volatility alarm's rate then differs by slice): same signs.
- *Event-day clusters*: intervals about the same width as ticker clusters.
- *Alarm episodes only*: every sign is kept; lifts shrink in absolute size (alarm set is the first alarm point of each episode and fewer points).
- *Ticker-blocked 5 folds on 2020-22* (out-of-fold X = {63, 64, 66, 66, 65} re-chosen from the other folds' depth columns; out-of-fold decile cuts): lifts -0.065, -0.081, +0.023, +0.025, -0.022, -0.016, the same as the pooled values.

Vol-matched descriptive (tail difference standardised over deciles of rv60, cuts from 2020-22; not one of the 14):

| slice | test | n points | tickers | alarm points | tail difference standardised over deciles of trailing vol (95% CI) |
|---|---|---|---|---|---|
| 2020-22 | T1 | 431,827 | 258 | 21,410 | -0.60 pp [-1.05, -0.11] |
| 2020-22 | T2 | 431,827 | 258 | 21,410 | -1.43 pp [-1.91, -0.92] |
| 2020-22 | T3 | 388,344 | 258 | 20,407 | +0.87 pp [+0.35, +1.40] |
| 2020-22 | T4 | 388,344 | 258 | 20,407 | +0.35 pp [-0.31, +0.91] |
| 2020-22 | T5 | 431,331 | 258 | 21,397 | -2.09 pp [-2.85, -1.40] |
| 2020-22 | T6 | 431,268 | 258 | 21,390 | -1.38 pp [-2.11, -0.67] |
| 2020-22 first-seen | T1 | 102,487 | 79 | 4,262 | -0.25 pp [-1.19, +0.74] |
| 2020-22 first-seen | T2 | 102,487 | 79 | 4,262 | -0.55 pp [-1.93, +0.71] |
| 2020-22 first-seen | T3 | 92,519 | 79 | 4,054 | +0.71 pp [-0.34, +1.71] |
| 2020-22 first-seen | T4 | 92,519 | 79 | 4,054 | +0.54 pp [-0.98, +1.91] |
| 2020-22 first-seen | T5 | 102,390 | 79 | 4,259 | -2.57 pp [-3.93, -1.33] |
| 2020-22 first-seen | T6 | 102,370 | 79 | 4,259 | -2.02 pp [-3.51, -0.69] |
| 2023 | T1 | 139,449 | 112 | 8,054 | -0.19 pp [-0.95, +0.65] |
| 2023 | T2 | 139,449 | 112 | 8,054 | -2.01 pp [-2.91, -1.08] |
| 2023 | T3 | 120,903 | 112 | 7,630 | +1.78 pp [+0.89, +2.64] |
| 2023 | T4 | 120,903 | 112 | 7,630 | +0.17 pp [-1.02, +1.33] |
| 2023 | T5 | 139,208 | 112 | 8,045 | -2.05 pp [-3.09, -0.96] |
| 2023 | T6 | 138,982 | 112 | 8,028 | -2.88 pp [-4.30, -1.51] |
| 2023 first-seen | T1 | 13,813 | 12 | 626 | +1.57 pp [-0.97, +5.32] |
| 2023 first-seen | T2 | 13,813 | 12 | 626 | -0.53 pp [-3.69, +3.43] |
| 2023 first-seen | T3 | 11,629 | 12 | 584 | +3.91 pp [+0.64, +6.73] |
| 2023 first-seen | T4 | 11,629 | 12 | 584 | +2.92 pp [-1.70, +7.14] |
| 2023 first-seen | T5 | 13,763 | 12 | 626 | -1.27 pp [-5.80, +2.71] |
| 2023 first-seen | T6 | 13,704 | 12 | 621 | -0.73 pp [-5.84, +2.65] |

Holding trailing volatility fixed, the thinning alarm's tail difference is within about -2.9 to +1.8 pp on 2020-22 and 2023 pooled: negative for O_minexc 60 s (-1.4 pp [-1.9, -0.9] on 2020-22; -2.0 pp [-2.9, -1.1] on 2023) and O_spreadw at both horizons, positive for O_rvratio 10 s (+0.9 pp, +1.8 pp), and intervals include zero for T1 on 2023 and T4 on both.

## 7. What this does and does not show
- The thinning alarm, defined once as near-band Nasdaq depth down by at least 65% over 5 s and applied at the same rate as a trailing-volatility alarm, does **not** discriminate the worst decile of the lowest mid (T1/T2) better than trailing volatility: the volatility alarm is the stronger predictor on every slice, and the book alarm is at chance (AUC 0.500-0.514).
- For O_rvratio the formal lift is positive and replicates in sign and interval on every slice, but it is carried by the comparator's anti-predictive AUC; the book alarm alone is at chance for this outcome.
- For O_spreadw the lift is negative and the book alarm is slightly below chance (the alarm carries the spread's own thinning state).
- It does **not** show that a thinning book is unimportant for risk in general: it is one definition, one band, one 5 s window, one threshold, on one venue, over regular hours of spine momentum events, on points where near-band depth existed 5 s earlier (the valid points are 62% of 2020-22 and 50% of 2023 lattice points).
- It does **not** establish an entry or exit timing signal, a stand-aside rule, or anything about the short side (D5, D26).

## 8. Every configuration tried
- The detector: one (X = 65%, near band 1 sigma-minute, both sides, 5 s). Tried: the whole-percent grid X = 1..100 **counted for alarm rate on 2020-22 book columns only** (listed in `E2_FROZEN.md`); only X = 65 was evaluated against outcomes.
- Comparators: rv60 same-rate (primary); 300 s sigma_bp same-rate and frozen-rv60-threshold (sensitivities, shown above).
- Out-of-fold X and out-of-fold cuts (5 ticker-blocked folds), event-day clusters, alarm-episode thinning: shown above.
- The positive control's threshold: one (spread ratio >= 2.002).
- No other detector, band, window, threshold, outcome or horizon was evaluated against any outcome.
- Descriptive extras (vol-matched difference, magnitude of O_minexc) are labelled and not part of the 6 or the 14.

## 9. Deviations from the pre-registration (reason, n affected)
1. **O_spreadw anchor.** Pre-registered "spread at t + h relative to the spread at t"; computed as spread(tau0 + h) / spread(tau0) with tau0 = u + 1 s so all three outcomes share one anchor (the resting-order Q3 convention). Affects all T5/T6 points (shifts both ends by 0.5 s relative to t).
2. **Replay grid.** A 5 s replay grid replaces the committed 10 s cache (needed for D(u - 5 s)); the unchanged kernel; reconciles exactly with the committed cache at lattice points.
3. **Gate adds D(u - 5 s) > 0.** Removes 240,948 of 697,320 (2020-22) and 128,037 of 280,800 (2023) lattice points (overlapping counts; section 2); required for the 5 s relative change to exist.
4. **"Trailing 1-minute realised volatility"** = RMS of the 60 one-second log mid changes ending at the second of u (not the resting-order 300 s std). Needs all 60 changes finite; 173 points in 2020-22 lack it. The 300 s estimator is a sensitivity.
5. **"Same alarm rate"** is matched within each slice (including first-seen), using the book alarm's rate there; the frozen-threshold version is a sensitivity.
6. **First-seen slices** use the frozen X and the 2020-22 cuts (first-seen 2023 = 12 tickers: sign check only).
7. **Pre-registered detector clause "or cancel rate far above its own baseline"** was not built: the declared detector (one definition, frozen) is the near-band depth clause; a cancel-rate detector would be a second definition (a new family).
8. **Positive-control direction** was not fixed ahead; read as "discriminates" (reported in section 6), reverse sign found.
9. **Failed event-day:** SNDL 2021-11-12 (Arrow merge error in the Terminal DayStore), excluded in the resting-order study too.
10. **Two-sided versus directional BH**: both are reported (section 5); the plan used the two-sided bootstrap p and the directional reading was added after the results showed lifts of both signs (one-sided p is the pre-registered hypothesis direction).

## 10. Limitations
Nasdaq only; 10 s lattice and one 5 s window; one definition; risk not timing. Serial dependence is strong (n_eff 14-89% of n for the alarm group) and alarms concentrate in some event-days (per-event rate 1.7% at the 10th percentile to 10.7% at the 90th). The first-seen 2023 slice is 12 tickers. Decile cuts come from 2020-22 so 2023 and first-seen base rates differ from 10% (6.0%-13.1%). 2024 is spent and unread; 2025 sealed. O_rvratio has trailing volatility in its denominator, which makes the volatility comparator an anti-predictor by construction and inflates the lift; this is a property of the pre-registered outcome and comparator pair. The O_spreadw outcome shares state with the alarm (both read the book/quote state around u).

## 11. Options for Cooper (not verdicts)
1. Record E2 as closed for T1, T2, T5, T6 (fails all three criteria) and treat T3/T4 as "criterion not triggered, driven by the comparator" in the pooled BH.
2. Re-state T3/T4 against a comparator that is not mechanically linked to the outcome (new family, separately logged): for instance the lift against chance, or O_rvratio with a denominator not equal to the alarm comparator's score.
3. Allow a second, separately registered detector family (cancel-rate burst, the clause that was not built), which would have to be declared before any outcome.
4. Leave the Nasdaq-book risk line here and use the E1 / E3 results for the cost-side questions.

## 12. Reproduction
```
PYTHONPATH=E:/Trading Research E:/Trading Research/.venv/Scripts/python.exe research/databento_mbo/book_cost_risk/e2_build.py develop 2   # stage A 2020-22: 298 built, 1 failed; 596 s on 2 workers
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_freeze.py                      # writes E2_FROZEN.md + e2_artifacts/e2_frozen.json (about 1-2 min); refuses if stage A incomplete
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_build.py check 2                # stage A 2023: 120 built; 163 s; run AFTER the freeze
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py table develop        # decision-time tables with outcomes (outcomes refuse to compute before e2_frozen.json exists)
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py table check
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py run                  # tests, controls, sensitivities: about 25 s -> e2_artifacts/e2_results.json
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_charts.py                       # 23 charts, about 3 s
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_report.py                       # this report
```
Per-event caches are resumable (`e2_artifacts/e2_book/<TICKER>_<DATE>.v1.npz`). Every number in the tables comes from `e2_artifacts/e2_results.json` via `e2_analyze.py` (code path for each metric: `boot_stats`, `cell_counts`, `book_alarm`, `vol_alarm`, `episode_follow`).

## 13. Charts (`results/databento_mbo/book_cost_risk/e2_charts/`, Plotly standalone, one chart per file; n in legends / hover)
- `e2_c01_<outcome>_h<h>_<slice>.html` (12): outcome distributions with and without an alarm (log bins, no smoothing; n and exact-zero shares in the legend).
- `e2_c02_auc_lift.html`: the 6 lifts by slice beside the 0.02 line. `e2_c03_tail_difference.html`. `e2_c04_book_alarm_auc_vs_chance.html`. `e2_c05_auc_book_vs_vol_2023.html`.
- `e2_c06_alarm_rate_by_event_day.html`, `e2_c07_alarm_rate_by_time_of_day.html`: alarm-rate calibration.
- `e2_c08_controls_2020-22.html`, `e2_c08_controls_2023.html`: placebo and blindness control repetitions beside the real alarm. `e2_c09_positive_control_spread_alarm.html`.
- `e2_c10_minexc_mean_difference_vs_cost_floor.html` (beside -71 bp and -50 bp lines), `e2_c11_minexc_p10_by_group.html`.
