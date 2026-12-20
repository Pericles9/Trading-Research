# E2 FROZEN detector (2020-22)

**Written 2026-12-17 22:03:17, BEFORE any E2 outcome (O_minexc, O_rvratio, O_spreadw, any forward mid or spread window) was computed or read.** X was chosen using only the Nasdaq near-band book
columns (and, for the two comparator thresholds below, the consolidated spread and the trailing 1-minute mid volatility as of u) on the 2020-22 develop slice. No 2023 file had been built or read.
No other detector variant was tried; any variant is a new family, logged separately and not counted among the 14.

## The frozen definition
- Lattice: 09:30:00 to 15:59:50 ET every 10 s (2,340 points per event-day), the resting-order study's regular-session snapshots. Decision time t = u + 0.5 s; outcome reference tau0 = u + 1 s.
- sigma-minute = sigma_bp(u) * sqrt(60); sigma_bp = std of 1 s consolidated-mid log changes over the 300 s ending at the second of u (>= 60 finite changes).
- Near-band depth D(u) = Nasdaq resting USD within 1 sigma-minute of the consolidated mid (own side; through-the-mid orders count), both sides summed = `bid_b0_usd + bid_b1_usd + ask_b0_usd + ask_b1_usd` of the committed replay,
  with the sigma-minute and mid of its own time. Replay re-run on a 5 s grid with the unchanged kernel; the 10 s lattice values equal the committed cache exactly on the two event-days checked (max abs diff 0.0).
- A(u) = D(u) / D(u - 5 s) - 1 (needs D(u - 5 s) > 0). **Alarm(u) = A(u) <= -X%.**

## X
**X = 65%** (alarm rate on valid 2020-22 lattice points: **4.9580%**, n alarm points = 21,410 of 431,827 valid points; closest whole-percent X to 5%).
Alarm rate by X near the target (valid 2020-22 points; book columns only):

| X (%) | alarm rate |
|---|---|
| 47 | 7.8881% |
| 48 | 7.7019% |
| 49 | 7.5120% |
| 50 | 7.1908% |
| 51 | 6.8826% |
| 52 | 6.7319% |
| 53 | 6.5920% |
| 54 | 6.4408% |
| 55 | 6.2967% |
| 56 | 6.1513% |
| 57 | 6.0045% |
| 58 | 5.8702% |
| 59 | 5.7359% |
| 60 | 5.5914% |
| 61 | 5.4455% |
| 62 | 5.3232% |
| 63 | 5.1942% |
| 64 | 5.0729% |
| 65 | 4.9580% |
| 66 | 4.8543% |
| 67 | 4.6435% |
| 68 | 4.5377% |
| 69 | 4.4319% |
| 70 | 4.3290% |
| 71 | 4.2346% |
| 72 | 4.1209% |
| 73 | 4.0273% |
| 74 | 3.9333% |
| 75 | 3.8122% |
| 76 | 3.6913% |
| 77 | 3.6082% |
| 78 | 3.5165% |
| 79 | 3.4329% |
| 80 | 3.3388% |
| 81 | 3.2455% |
| 82 | 3.1672% |
| 83 | 3.0917% |
| 84 | 3.0000% |

Per-event-day alarm rate (10/25/50/75/90th percentile over 298 event-days): 1.716%, 3.197%, 6.135%, 8.012%, 10.651%.

## Slice and gate (2020-22, regular session)
- Event-days built: 298 (258 tickers) of 299 unique listed; failed in the stage-A build and excluded: SNDL_2021-11-12 (ArrowTypeError: Unable to merge: Field size has incompatible types: double vs in).
- Lattice points 697,320; valid after the gate 431,827 (61.9%). Removed by reason (overlapping; a point can fail several): no mid or sigma 173; no Nasdaq touch on a side 0;
  |Nasdaq mid - consolidated mid| > 100 bp 61,795; no spread at u 578; no valid near-band depth at u - 5 s 240,948; no 1-minute realised vol 173.

## Comparator and control thresholds frozen with the detector (no outcome used)
- Same-alarm-rate trailing-volatility-only detector: score = rv60(u) (RMS of the 60 one-second log mid changes ending at the second of u, bp per sqrt(s)); alarm = top fraction of rv60 equal to the book alarm's rate **within the slice being evaluated**
  (primary). Frozen-threshold sensitivity: rv60 >= 33.8017 bp/sqrt(s) (the value giving 4.9580% on 2020-22), applied unchanged.
- Spread-widening alarm (positive control): S(u) = spread(u) / spread(u - 5 s) >= **2.002364**, giving 5.0026% of the 431,552 points with a defined S on 2020-22.
