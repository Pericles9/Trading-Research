# Bid absorption on the Nasdaq book: the registered read (2026-12-20)

**Result as registered: not supported.** When the Nasdaq best bid absorbed a full queue of selling and held, the consolidated mid
60 s later was *lower* than after the same selling broke the bid. The gap is −28.0 bp in H1 and −19.7 bp in H2, measured per
event-day. Both intervals sit below zero; the registered hypothesis was a gap of +10 bp or more.

The trading gate fails by a wide margin. Buying at the ask after an absorption firing and selling 60 s later returns −117 bp (H1)
and −107 bp (H2).

The negative per-event-day contrast comes from event-days with few firings. Weighted by firing instead of by event-day, the
difference is about zero (exploratory, added after the read; section 5).

- Registration: `config/mbo_absorption.json`, hash `21b402fc140c`, including its `amendments_before_any_read`. Prose:
  `research/databento_mbo/absorption/SPEC.md`.
- Code:
  - indicator `Terminal/replay_terminal/indicators/agent_mbo_absorption.py`
  - read and controls `research/databento_mbo/absorption/analysis.py` (`read`)
  - charts `research/databento_mbo/absorption/charts.py`
- Numbers: `results/databento_mbo/absorption/read.json`; exploratory weighting check: `exploratory_weighting.json`.
- Reproduce:

  ```
  analysis.py read mbo_absorption_pool '{"1000":"mbo_absorption_pool_lag1000","2000":"mbo_absorption_pool_lag2000","5000":"mbo_absorption_pool_lag5000"}'
  ```

  Datasets are built from `dataset_spec()` on `pool.json`. Results are deterministic: a second run after a verdict-wording fix gave
  identical numbers.

## 1. What was measured

**Sample.** The 2,045 Nasdaq-book event-days of 2023 bought 2026-12-20. None of them had been read by any earlier study, and none
is in the dev sample.
- The Terminal ran all 2,045: 2,015 have a crossing time, so they have rows, and 2,012 of those have a book.
- H1 is January to June, H2 is July to December.
- "H2 first-seen" is H2 restricted to tickers with no event-day in H1.

**Unit and timing.**
- Rows are every second from the event's +30% crossing to 2,100 s after it.
- Firings are taken in 0–1,800 s after the crossing.
- Signal lag is 500 ms.

**Detector** (10 s window, ratio 1). Nasdaq-reported fills of resting bids over the window are at least the dollars resting at the
Nasdaq best bid when the window opened, with at least 100 shares there. Then:
- **Absorption:** the bid never went below its starting price.
- **Broken:** the bid ended lower.

Firings of one kind do not overlap on an event-day.

**Primary statistic.** Per event-day with both kinds of firing: the mean 60 s consolidated mid markout after absorption minus the
mean after a broken bid. Event-days are weighted equally, and the interval is a 95% bootstrap over tickers.

The signed flow is Nasdaq's own reported side against Nasdaq's own book (Cooper's ruling, 2026-12-20). It is never mixed with
consolidated prints. Nasdaq printed a median of about 26% of consolidated trades on the pilot days.

## 2. Gates (chart `charts/06_gates.html`)

| Slice | Kind | Firings | Failed book gate | Failed venue gate | Failed halt gate | Kept |
|---|---|---|---|---|---|---|
| H1 | absorption | 16,614 | 9 | 1,365 | 398 | 14,897 |
| H1 | broken | 26,609 | 16 | 2,850 | 346 | 23,473 |
| H2 | absorption | 15,540 | 1 | 1,590 | 398 | 13,584 |
| H2 | broken | 24,894 | 6 | 3,081 | 451 | 21,420 |

Gates remove 10–14% of firings. No hard stop fired.

## 3. The registered read

**Primary contrast by slice and horizon** (charts `01_day_contrast_by_slice.html`, `02_contrast_by_horizon.html`). Mean [95% ticker
interval] (median), in bp.

| Slice | Event-days / tickers | 5 s | 30 s | **60 s** | 300 s |
|---|---|---|---|---|---|
| H1 | 800 / 390 | +5.1 [−0.2, +10.2] (+3.2) | −10.3 [−18.7, −1.8] (−6.2) | **−28.0 [−38.8, −17.3] (−18.4)** | −85.6 [−102.0, −68.6] (−59.6) |
| H2 | 749 / 399 | +1.0 [−4.0, +5.8] (+1.4) | −2.9 [−13.0, +7.5] (−1.4) | **−19.7 [−31.3, −8.3] (−8.8)** | −61.0 [−78.5, −43.2] (−47.3) |
| H2 first-seen | 322 / 199 | −4.2 [−12.2, +3.5] (0.0) | −10.1 [−25.6, +5.6] (−6.2) | **−29.1 [−48.1, −11.6] (−15.4)** | −61.4 [−90.8, −32.4] (−40.7) |

- **Within-day permutation p** for the 60 s contrast (1,000 within-event-day derangements): H1 0.002, H2 0.010.
- **Against every window row of the same event-day** (absorption mean minus the day's mean 60 s markout): H1 −59.8 bp
  [−72.5, −46.1], n = 817 days; H2 −61.9 [−74.3, −50.3], n = 767 days.
- **Verdict under the registered rules.** The registration names "supported" (both halves at least +10 bp with intervals above 0)
  and "not supported" (an interval including 0, or the halves disagreeing). Neither case covers what happened: both halves are
  negative with intervals below zero. The study is recorded as **not supported**, with the negative sign reported as observed.

## 4. Controls (chart `04_controls.html`) and robustness

| Control | H1 | H2 | Built to show |
|---|---|---|---|
| Time-shift placebo: detection on the row 900 s earlier | −2.8 [−8.5, +2.7], 770 days | −6.7 [−14.7, +1.2], 708 days | about 0 |
| Labels deranged within each day, +30 bp planted on absorption | +34.4 [+23.9, +45.1] | +22.8 [+5.4, +46.2] | +30 recovered (it was, in all three slices) |
| Oracle: absorption firings whose own 60 s label is ≥ 0 | +227.8 [+207.7, +250.9] | +224.3 [+207.2, +241.7] | large and positive |

- **Null-parameter sweep** (`03_sweep.html`): all 9 window × ratio cells are negative in both halves, with means from −13.8 to
  −28.0 bp. Of the 18 intervals, 17 are below zero; H1 5 s × 1 reaches +2.4.
- **Signal lag** (`read.json` `lag_sweep`): at 0.5 / 1 / 2 / 5 s, H1 reads −28.0 / −29.2 / −30.2 / −33.0 bp and H2 reads
  −19.7 / −20.8 / −21.5 / −23.1 bp, all with intervals below 0.

## 5. Weighting: where the negative contrast comes from (exploratory, added after the read, no p-values)

The descriptive strata pool firings rather than event-days. Pooled that way, absorption minus broken is small and mostly
positive. To see why, the same paired event-days were split by how many firings each day had
(`exploratory_weighting.json`, chart `07_contrast_by_firings_per_day.html`).

| Slice | Event-days weighted equally (registered) | Weighted by firings | Pooled firing-level difference | Few-firing days (median firings) | Many-firing days (median firings) |
|---|---|---|---|---|---|
| H1 | −28.0 | −12.5 | +1.6 | −46.2 (9) | −4.5 (91) |
| H2 | −19.7 | −3.5 | +8.2 | −46.0 (8) | +7.9 (91) |
| H2 first-seen | −29.1 | −11.0 | −0.9 | −55.0 (7) | −1.3 (85) |

**What the table shows:**
- The negative registered contrast is concentrated on event-days with few firings.
- On the busiest third of event-days, the contrast is near zero.
- Firing-weighted, the two kinds of firing are followed by about the same 60 s markout.

What separates few-firing from many-firing days has not been examined: time of day, time since the crossing, and where in the
event's path the firings fall were not compared. The few-firing days' contrast rests on a handful of firings per day, which may
fall at different points of the day's path.

## 6. The trading gate (chart `05_trading.html`)

Absorption firings, 60 s:

| Slice | Firings / tickers | Realised round trip, buy at the ask 500 ms later and sell at the bid, no fees | Mid markout minus the 70.98 bp stack |
|---|---|---|---|
| H1 | 14,897 / 395 | −116.8 [−129.9, −104.3] (median −106.4); about −4.0 cents | −84.9 [−94.2, −75.5] |
| H2 | 13,584 / 409 | −107.4 [−122.4, −93.9] (median −95.2); about −3.8 cents | −78.1 [−89.8, −66.5] |
| H2 first-seen | 5,451 / 203 | −111.1 [−135.1, −91.2] | −90.7 [−107.6, −75.2] |

The realised round trip at 5 / 30 / 60 / 300 s is, for H1, −105 / −111 / −117 / −149 bp, and for H2, −102 / −103 / −107 / −122 bp.
The gate fails, so no stage 2 (the passive-entry fill model) is written.

## 7. Strata (descriptive, firing-weighted, 60 s; `read.json` `strata`)

Absorption minus broken, pooled over firings, in bp:

| Stratum | H1 | H2 |
|---|---|---|
| Minutes since crossing: 0–5 / 5–15 / 15–30 | −6.1 / +7.3 / +0.6 | +5.5 / +6.9 / +12.3 |
| Trailing 60 s volatility: low / mid / high | +9.5 / +0.3 / −8.5 | +9.6 / +7.2 / +7.2 |
| Nasdaq share of the day's prints: low / mid / high | +1.4 / −0.1 / +4.4 | +4.6 / +8.8 / +11.6 |
| Spread: low / mid / high | +10.3 / −6.5 / +2.4 | +12.4 / +3.5 / +8.1 |
| Price: < $1 / ≥ $1 | +28.6 / −5.6 | +23.9 / +2.2 |
| Extended hours / regular hours | +5.5 / −4.6 | +13.0 / −0.1 |

Each cell's firing counts and tickers are in `read.json`. For example, the sub-$1 rows rest on 3,243 / 4,905 (H1) and
4,136 / 6,010 (H2) absorption / broken firings, from 118 and 158 tickers.

## 8. What has not been tried

- What distinguishes few-firing from many-firing event-days (section 5).
- A within-day match on time since the crossing between absorption and broken firings.
- The sub-dollar and extended-hours strata, which show positive firing-weighted differences, as their own registered questions.
- The ask-side mirror (absorption of buying at the ask) as an exit or stand-aside input. Its registration requires an entry with
  positive gross expectancy first, and none exists.
- The 2020-22 event-days, which are on the desktop, not this laptop.
- The queue run-out family.

## 9. Deviations from the registration, all disclosed

- The verdict text in `analysis.py` was reworded after the first run to name the negative-in-both-halves case. A rerun gave
  identical numbers.
- Section 5 and chart 07 were added after the read and are exploratory.
- Chart captions and layout were adjusted after a visual check. No data changed.
