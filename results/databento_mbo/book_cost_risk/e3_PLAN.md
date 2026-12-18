# E3 plan: the 09:25 premarket Nasdaq book against the open's range and cost

Written 2026-12-16, before any E3 outcome (P_range5, P_opencost) was computed or read. Pre-registration of record: `config/book_cost_risk.json`, experiment `E3_premarket_book` (not changed). Authority: D43 and `results/databento_mbo/decisions_2026-12-16.md`. Non-directional measurement only: nothing here is a strategy, an entry or exit signal, or a reopening of D24 / D25 / D26. Code: `research/databento_mbo/book_cost_risk/e3_*.py`. Results: `results/databento_mbo/book_cost_risk/e3_*`.

Order of work (fixed now): (1) this plan; (2) FEATURE pass: the 09:25 book and the baseline terms for every event-day, cached per event, outcomes not touched; (3) validity table and the descriptive book tables from features only; (4) OUTCOME pass (second script, separate cache); (5) the two tests and the controls; (6) report. Steps 2-3 look at features and validity only, never at an outcome or at a feature-outcome relationship.

## 1. The two tests (as pre-registered)

| test | outcome | question |
|---|---|---|
| T1 | P_range5 | does the 09:25 Nasdaq book add out-of-sample explanatory power for the open's 5-minute range beyond previous-session dollar volume, premarket traded dollars and the 09:25 premarket spread? |
| T2 | P_opencost | the same for the open's average half-spread over 09:30:00-09:31:00 |

Statistic: out-of-sample change in R-squared (full minus baseline model) and the Spearman rank-correlation increment, fit on 2020-22 with ticker-blocked folds, evaluated on 2023; ticker-clustered bootstrap CI. OLS with the named terms only. Failure: no lift over the baseline, or valid n below 100 event-days. Family size fixed at 14 (E1 6 + E2 6 + E3 2).

## 2. Data, slices, event lists

- Slices: 2020-22 = develop; 2023 = check; first-seen tickers repeated in both. **2024 is not read** (seen slice, D43 D-F), **2025 sealed** (D40): every loader refuses a date after 2023-12-31, including the previous-session lookup.
- **Primary sample (pre-registered): the resting-order study's own event lists**, `results/databento_mbo/resting_orders/artifacts/event_list.json`, `stage2` (300 listed, 299 unique event-days; 2020-22) and `stage3` (120; 2023). Numbers then reconcile with the committed report.
- **Enlarged sample (DEVIATION D-E3-1, declared here before any outcome).** The resting-order lists were not sized for a premarket-only question that is valid on 20-35% of event-days, so the primary sample is expected to give a valid n well under 100 in 2023. To give the test a chance to meet the registered n >= 100 rule, the same pool (`sample_ranked_351c968555`, rule of `resting_orders/events.py`: year <= 2023, raw MBO file present, `over_ticker_cap` False, `heavy_tail` False, ordered by `key`, `rank`) is extended by the next positions in the same order: positions 301-600 of 2020-22 and positions 121-420 of 2023 (the next 300 each; fixed now, not adjusted after seeing n). Everything is computed for both samples with identical code. **The primary sample stays the registered one and the enlarged sample is labelled "enlarged (deviation)" wherever it appears.** The BH inputs are reported for both; the coordinator decides which enters the pooled family.
- First-seen: the `first_seen` flag of the ranked sample (no earlier event of that ticker in the catalog, D38), as the resting-order study used it.
- Repeat tickers: up to 3 events per ticker (ticker cap already applied in the pool); every interval resamples tickers.

## 3. The 09:25:00 snapshot

- Snapshot time u = 09:25:00.000 ET of the event day = 19,500 s after 04:00. It is on the resting-order study's own 10 s snapshot grid (04:05 + k x 10 s), so the book is exactly the study's snapshot: the state of the per-order replay (`resting_orders/replay.py`, `run`, imported unchanged) after every message with `ts_recv <= u`. Consolidated quantities are as of the last valid quote (0 < bid <= ask) and last trade stamped `<= u` (`build.grid_arrays`, imported unchanged: consolidated mid, sigma from the 300 s of 1 s mid changes ending at the second of u (needs >= 60 finite changes), 60 s traded dollars).
- Lag: the studies' decision = u + 0.5 s signal lag (+ 0.5 s order latency). Here the features are as of u, nothing after u enters any feature, and the outcome windows start at 09:30:00, 299.5 s after the decision, so the lag is not binding; it is stated and respected (no message or quote stamped after u is read for a feature). A cut-at-clock test is in the code tests: features recomputed with all data stamped after u removed must be bit-identical.
- Messages that count: Add, Cancel, Modify, Clear change the book; Trade and Fill are informational; Fill-then-Cancel is a fill removal (replay semantics of the resting-order study, unchanged).
- Near band: within 1 sigma-minute of the consolidated mid, i.e. the replay's vol-bands 0 and 1 (`dist/(sigma*sqrt(60)) < 1`), both sides, where sigma is the 09:25 sigma. (The registered text says "near-band"; E2 defines it as within 1 sigma-minute; the resting-order study's bands are 0.5 / 1 / 2 / 4 / 8.) Band columns of the replay used: `usd`, `aged_usd` (resting longer than 60 s, config `aged_threshold_s`), `n` (alive orders).

## 4. Terms (units and lags; all as of 09:25:00 unless stated)

Baseline (3 named terms):
- b1 = log10 previous-session dollar volume. Previous session = the XNYS session before the event date (pinned `exchange_calendars` XNYS, per CLAUDE.md); dollars = sum(price x size) over **all** trades of the ticker stamped 04:00-20:00 ET of that date, from `data/filtered` through the same folder pick and repair-sibling union as the Terminal's `DayStore` (read-only). Tick-derived, D4-clean; no spine column.
- b2 = log10(1 + dollars traded 04:00:00-09:25:00 on the event day) (consolidated trades stamped <= u).
- b3 = log10 of the consolidated quoted spread at 09:25 in bp of the mid (last valid quote as of u; `gsp`).

DEVIATION D-E3-2: the registered baseline lists the spread "(bp)"; it enters here as log10(bp) because the outcomes are modelled in logs (D-E3-3); the rank correlations are unaffected.

Candidate (4 named terms):
- c1 = log10(1 + near-band Nasdaq depth in USD, bid + ask).
- c2 = aged share = near-band USD resting longer than 60 s / near-band USD (young share = 1 - c2; one term, not two). Undefined when near-band depth is zero: the event-day is then invalid for the full model (counted in the validity table).
- c3 = log10(1 + number of alive orders in the near band, bid + ask).
- c4 = log10(1 + |Nasdaq mid - consolidated mid| in bp), Nasdaq mid = (Nasdaq best bid + best ask)/2 from the replay. Absolute value: the term carries no direction.
No trade signing anywhere: sides are the resting order's own side; no flow, CVD or OFI.

## 5. The two outcomes, exactly

Consolidated mid = (bid + ask)/2 of the last valid quote (0 < bid <= ask) as of each second, the studies' convention (`m1`).
- **P_range5** = 10^4 x (max - min) of the 1 s consolidated mid at the seconds 09:30:00, 09:30:01, ..., 09:35:00 (301 points) / mid at 09:30:00. In bp. A tick-resolution variant (every quote update in [09:30:00, 09:35:00] plus the as-of quote at 09:30:00) is computed as a labelled sensitivity.
- **P_opencost** = mean over the seconds 09:30:00 ... 09:30:59 (60 points) of the consolidated half-spread, (ask - bid)/2 / mid x 10^4, in bp (quote as of each second).
Validity of the outcome: a valid consolidated quote as of 09:30:00 and a valid quote at the 09:30:00 second and in at least 50% of the seconds of each window; otherwise the event-day is excluded from that test (counted).

DEVIATION D-E3-3: **modelled scale.** The registered outcomes are in bp; both are multiplicative and heavy-tailed, so the primary OLS target is y = log10(1 + outcome in bp) (monotone transform; rank correlations unchanged), declared here before any outcome was read. The same table also reports the registered scale: OOS R-squared and MAE on the raw bp outcome from the same fits' predictions back-transformed (retransformation bias not corrected; stated), and a direct OLS on raw bp as a secondary fit. The primary interval for BH purposes is the log-scale delta R-squared; the raw-bp results are shown beside it, not substituted.

## 6. Validity rule (applied before any outcome is read; n per slice reported first)

An event-day is **valid** when all of: the MBO raw file is read without error; a consolidated mid and sigma exist at 09:25 (>= 60 finite 1 s changes in the 300 s before u); both Nasdaq touches exist; |Nasdaq mid - consolidated mid| <= 100 bp (the resting-order study's Q3 gate; the registered "Nasdaq mid within 1% of consolidated"); near-band depth > 0 (so c2 is defined); a previous-session tape with >= 1 trade exists; the consolidated spread at 09:25 is finite. Each exclusion reason is counted (overlapping reasons counted separately and as first failing reason in the order listed). If valid n (event-days after also the outcome rule) is below ~100 in a slice, that slice's result is labelled DESCRIPTIVE ONLY and no test is claimed for it. Per the registered failure criterion, valid n < 100 in the 2023 evaluation is itself a failure.

## 7. Folds, fits, statistic, bootstrap

- Develop (2020-22 valid event-days): tickers assigned to K = 5 folds (greedy balancing of event-day counts after a seeded shuffle of tickers, seed 20261216): ticker-blocked, no ticker on both sides. Each event-day's prediction comes from the OLS fit on the other four folds. OOS R-squared = 1 - SSE / sum((y - ybar_train-fold)^2), pooled over folds. Delta = R2(full) - R2(baseline); rank increment = Spearman(yhat_full, y) - Spearman(yhat_base, y), pooled over the out-of-fold predictions.
- Check (2023): OLS fit on all 2020-22 valid event-days; evaluated on 2023 valid event-days, same statistic (benchmark = the 2020-22 training mean). 2023 is evaluated once per sample definition; the models and terms were fixed above; nothing is tuned on it.
- First-seen: the same statistic computed on the first-seen rows of the same predictions (2020-22: out-of-fold predictions from fits that include other first-seen tickers' rows but never the ticker itself; 2023: the same 2020-22 fit). Thin: reported as sign checks when fewer than ~10 first-seen tickers.
- Bootstrap: B = 2000 ticker-clustered resamples, seed 20261216. 2020-22: tickers resampled within the fixed out-of-fold predictions (fit variability not included; stated). 2023: two intervals, (a) tickers of 2023 resampled with predictions fixed, (b) tickers of both 2020-22 and 2023 resampled with the OLS refit on each resample (wider, headline). The two raw intervals asked for are reported with their one-sided bootstrap p for "delta R-squared <= 0" (resolution 1/(B+1)); BH threshold at the registered family size 14, q = 0.10: k x 0.10 / 14 for rank k (0.00714, 0.01429, ...).
- Replication (family rule): 2023 CI excludes zero in the 2020-22 direction and the sign holds on first-seen tickers.
- Partial effects (descriptive): full-model coefficients on 2020-22 per 1 SD of each term, in percent change of the outcome and in bp at the median outcome, ticker-clustered CI. Not tests.

## 8. Controls

- **Negative (cross-day derangement):** the 4 candidate terms, as one block, are permuted across event-days of the same slice by a seeded derangement in which no event-day receives the block of an event-day of the same ticker (when a ticker has all the slice's rows this is relaxed and counted); the whole procedure (folds, fit, evaluation) is repeated on R = 500 derangements for 2020-22 and for 2023 (2023 candidate block deranged within 2023, 2020-22 within 2020-22). Report the placebo distribution of delta R-squared and where the real value falls (one-sided share of placebos >= real). Expectation: placebo delta slightly <= 0 (overfit penalty).
- **Positive:** the 09:25 premarket spread (b3) predicts P_opencost: Spearman(b3, P_opencost) with ticker-clustered CI on each slice, and the OOS delta R-squared of adding b3 to {b1, b2} for P_opencost. It must be positive with CI above zero; if not, the measurement is flagged as broken and no E3 result is read.
- **Also reported (not a control of the registered kind, labelled so):** the full-model fit on 2023 in-sample is NOT used for any claim.
- Failure criterion applied exactly as registered: no lift over the baseline (2023 delta R-squared CI includes zero, or sign not repeated on first-seen), or valid n < 100.

## 9. Descriptive (labelled DESCRIPTIVE, not tests, not family)

On valid event-days: distributions of near-band depth (USD), near-band order count, aged share, total depth within 2% (Nasdaq), Nasdaq mid versus consolidated mid (bp), consolidated spread at 09:25, premarket traded dollars, previous-session dollar volume; counts of aged and young orders; the two outcomes' distributions with the 71 bp round-trip stack and ~50 bp median spread marked. Distributions, not just centres. n beside every figure.

## 10. Deviations and constraints log (updated in the report)

- D-E3-1 enlarged sample (above). D-E3-2 log spread. D-E3-3 log outcome scale. Further deviations are appended to the report's section on deviations with their reasons and n affected.
- Compute: at most 2 worker processes; per-event resumable caches `results/databento_mbo/book_cost_risk/e3_cache/` (features) and `e3_cache_outcomes/`; the resting-order study's cache directory is not written. No DuckDB materialisation of `filtered_trades`/`filtered_quotes`; each event reads its own `data/filtered` folder only. Nothing is written to D:. Terminal code, `_mbo.py` and committed study code are imported, never modified. Nothing committed.
