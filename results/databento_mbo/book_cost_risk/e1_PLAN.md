# E1 (exit-cost predictability): plan, written 2026-12-16 BEFORE any E1 outcome was computed or read

Authority: `config/book_cost_risk.json` (E1_exit_cost; unchanged), D43, `results/databento_mbo/decisions_2026-12-16.md`.
Measurement only. Nothing here is a strategy, a timing signal or a reopening of D24 / D25 / D26. Long-only context (D5): the "sell" is the exit of a long position; no short side is specified. No trade signing (no CVD / OFI / flow; order sides are the resting order's own side).
Code: `research/databento_mbo/book_cost_risk/e1_*.py`. Results: `results/databento_mbo/book_cost_risk/e1_*`. Nothing is committed.

What was looked at before this plan was written (inputs only, no outcome): the config, the resting-order report and code, the unit of the SIP quote sizes on one 2023 event (shares, ratio to the Nasdaq touch shares about 1.0), cache presence of the event files, and the per-event table shapes. No cost outcome (spread at a fill time, walk shortfall) has been computed for any event.

## 1. Slices and files read
- Develop 2020-22 = resting-order `stage2` list (`results/databento_mbo/resting_orders/artifacts/event_list.json`, sha256 in that file): 299 unique event-days, minus SNDL 2021-11-12 (no cached tables: it failed in that study's DayStore merge) = 298 event-days, 258 tickers.
- Check 2023 = `stage3`: 120 event-days, 112 tickers (12 first-seen).
- First-seen = the list's own `first_seen` flag (no earlier event of the ticker in the catalog, D38). Every number is repeated on first-seen tickers (2020-22 first-seen read out-of-fold, 79 tickers; 2023 first-seen 12 tickers = sign check only, the resting-order report treated it the same way).
- 2024 is NOT read (seen slice, D-F) and 2025 is sealed (D40). The JSON event list is one file that also carries the 2024 list; only the `stage2` and `stage3` keys are used and no 2024 table or MBO file is opened (checked in code: any date >= 2024-01-01 raises).
- Regime labels are not used.

## 2. Decision lattice and timing
- Decision snapshots u = the study's own 10 s grid (seconds after 04:00 ET, 300 + 10 k). Lattice rows: 09:30 <= u and u + 61 s <= 16:00 (u from 19,800 to 43,130 s), so both fill times lie inside the regular session. About 2,334 rows per event-day.
- Terms are as of snapshot u (book messages with ts_recv <= u; quotes and prints stamped <= u). The decision is at t = u + 0.5 s (the study's 0.5 s signal lag), so every term is "as of the decision time minus the lag".
- The hypothetical sell is sent at t and filled at F_h = t + h + 0.5 s order latency = u + h + 1.0 s, h in {10 s, 60 s}. F_h is an integer second after 04:00, so the consolidated state at F_h is read as-of that second (the study's 1 s mid series convention); the Nasdaq book at F_h holds every message with ts_recv <= F_h.
- Reading of the config's `h`: h is the delay between the decision and the fill (how far ahead the book at u has to predict the cost). This reading is stated here because the config does not say whether h is a holding period or a delay; a sell "sent at t and filled at t + h + 0.5 s" is a delay.

## 3. Outcomes (exact)
All three are in bp and are of the hypothetical sell at the fill time F_h. Quotes are the consolidated SIP quotes (last valid quote, 0 < bid <= ask, as-of F_h); mid_F = (bid + ask) / 2.
- `C_half` = (ask - bid) / 2 / mid_F x 1e4 (consolidated quoted half-spread).
- `C_walk5k`, `C_walk20k` = shortfall of selling Q = X / mid_F shares (X = $5,000, $20,000; real-valued share count) down the Nasdaq bid ladder as of F_h, against the consolidated mid: walk the bid price levels from the Nasdaq best bid downward, each level taking min(remaining Q, shares at that level) at that level's price; shortfall = (Q x mid_F - proceeds) / (Q x mid_F) x 1e4. Levels at a price below 50% of mid_F are not walked; if the shares available above that floor are fewer than Q the outcome is blank (the config's "blank when the Nasdaq ladder cannot absorb the size"). The walk is Nasdaq-only and is labelled so everywhere. It can be negative when the Nasdaq bid sits above the consolidated mid (kept; a gate below limits it). Hidden/reserve, fees and queue are not modelled (limitation).
- The ladder is built by a new numba kernel `e1_ladder.py` that applies the verified message semantics of `resting_orders/replay.py` (Add / Cancel / Modify / Clear change the book; Fill and Trade are informational; (ts_recv, sequence) order; a snapshot at q holds messages with ts_recv <= q), because `replay.py` stores band sums at its snapshots but not the price ladder, and F_h is off its grid. `replay.py` and `build.py` are imported unchanged (message reader, tick unit, DayStore quotes, cached S / O tables). Fidelity check, run before any outcome is used: the kernel's Nasdaq best bid, best ask and touch size queried at the lattice times u are compared to the cached `replay.run` snapshot table S (`bid1`, `ask1`, `bq1`, `aq1`) on a sample of events; mismatch rate is reported.

## 4. Gating (Nasdaq mid within 1% of the consolidated mid, valid book)
A lattice row enters a test only if all hold:
- G1 (decision time u; the study's Q3 gate): consolidated mid and sigma finite, both Nasdaq touches present, |Nasdaq mid - consolidated mid| <= 100 bp, and every baseline and candidate term finite.
- G2 (fill time F_h): a valid consolidated quote as-of F_h, both Nasdaq touches present, |Nasdaq mid - consolidated mid| <= 100 bp.
- Walk tests drop the blank outcomes in addition (n reported).
The n removed by each step is reported by slice. G2 is conditioning on a state after the decision; it is applied because the outcome is measured against the consolidated mid at F_h and a Nasdaq book more than 1% from it is not a book the walk is meaningful against. Sensitivity (logged as a secondary, not counted among the 14): C_half with G1 only.

## 5. Terms (all fitted terms linear in the form given; nothing else enters)
Baseline (5 + 2 time terms), as of u:
1. `spread` = consolidated spread, bp (S.spread_bp).
2. `sigmin` = sigma x sqrt(60), bp: the study's estimator (std of 1 s log changes of the consolidated mid over the 300 s ending at the second of u, needs >= 60 finite changes) scaled to a minute. The config says "trailing 1-minute realised mid volatility (the resting-order study's estimator and lag)": the estimator's window is 300 s and its unit is per minute; stated, not changed.
3. `logflow` = ln(max(traded USD in the last 60 s, 100)) (the study's floor).
4. `nas_share` = clip((Nasdaq bid shares at the consolidated best-bid price + Nasdaq ask shares at the consolidated best-ask price) / (consolidated bid size + ask size), 0, 1). DEVIATION from the config's "Nasdaq share of depth within 2%": consolidated depth within 2% is not on disk (SIP quotes carry the top of book only), so the nearest faithful term is the Nasdaq share of the consolidated top-of-book size. Declared and kept as a baseline term; both quote sizes are in shares (checked).
5-6. `tod` = u / 3600 - 5.5 and `tod2` = tod squared (the study's time-of-day terms; hours after 09:30).
Candidate terms (5 columns), as of u, bid side, "near band" = bid orders within 1 sigma-minute of the consolidated mid (the study's vol-distance bands 0 and 1: distance <= 1.0 sigma-minute, including orders priced through the mid):
1. `aged_near` = ln(1 + USD resting in orders older than 60 s since their last add/replace) (the study's aged definition).
2. `young_near` = ln(1 + USD resting in orders 60 s old or younger).
3. `n_near` = ln(1 + number of resting bid orders).
4. `add30` = ln(1 + number of bid entries added in (u - 30, u]) whose price is within the near band of mid(u) (replaces count as adds: the data carry them as cancel + add).
5. `can30` = ln(1 + number of bid entries ended by a cancel (full cancel or cancel after a partial fill, or a modify end) in (u - 30, u]) with the same price rule. Fills are not cancels.
The config lists "bid cancel rate and add rate over the trailing 30 s" as one candidate item: counts over a fixed 30 s window are the rate.
Source: the cached `replay` tables S (band USD, aged USD, counts) and O (entry add/end times, exits). Mechanical ties to the ladder that the walk outcomes use (the same Nasdaq bid book, h + 1 s later): `aged_near`, `young_near`, `n_near` are stocks of that ladder; `add30`, `can30` are the flows that built it. All five are tied in the sense that the book at F_h is the book at u evolved by messages; the stock terms are the direct ladder state.
Positive-control term: `lndepth2` = ln(1 + Nasdaq bid USD within 2% of the consolidated mid) = S.db2 (the "raw total bid depth").

## 6. The statistic and the fit
- OLS, intercept, terms as listed, standardised on the training rows only (no other transform). Primary scale: raw bp outcomes, no winsorising.
- Develop: 5 ticker-blocked folds inside 2020-22 (tickers shuffled with seed 20261216, dealt round-robin: no ticker on both sides of any fold). Out-of-fold predictions of baseline (B) and baseline + candidates (F). 2023: both models fitted on all of 2020-22 and evaluated on 2023.
- dR2 = R2(F) - R2(B) with R2 = 1 - SSE / SST, SST about the evaluation set's own mean (same SST for both, so dR2 = (SSE_B - SSE_F) / SST). dMAE = MAE(B) - MAE(F) in bp (positive = candidate terms help). Reported on 2020-22 out-of-fold (all, first-seen), 2023 (all, first-seen).
- Interval: ticker-cluster bootstrap of the evaluation set (4,000 resamples, seed 20261216) from per-ticker SSE / SAE / sums, 95% percentile; the predictions are held fixed (the interval reflects evaluation sampling, not refitting). One-sided p for BH = (1 + #{bootstrap dR2 <= 0}) / (4,001) on the 2020-22 out-of-fold dR2 (the lift is the hypothesis).
- The 6 declared tests: C_half x {10, 60}, C_walk5k x {10, 60}, C_walk20k x {10, 60}. Nothing else is counted among the 14.
- Failure criterion, as pre-registered: a test FAILS if (A) dR2(2023) < 0.02 and its 95% CI includes 0, or (B) sign or size not repeated on first-seen tickers. Operationalised: B fires if on 2020-22 first-seen (out-of-fold, 79 tickers) dR2 <= 0 or dR2 < half of the 2023 all-ticker dR2 point estimate, or if the 2023 first-seen (12 tickers, sign check only) dR2 has the opposite sign to the 2023 all-ticker dR2. A test that is not failed is reported as "does not fail", never as "works".
- BH: raw p and intervals for my 6 are reported. BH threshold with the pre-registered family size m = 14: p_(k) <= k / 14 x 0.10 on the 2020-22 out-of-fold p. The siblings' 8 tests are unknown to me; the check I report ranks only my 6 and assumes the siblings' 8 p-values are all larger than mine (which gives my tests the smallest ranks, a lower bound on what the pooled BH can reject for them); the coordinator does the pooled BH.

## 7. Controls
- Negative: cross-day derangement placebo of the candidate terms, same ticker, different day, same lattice index (same time of day), inside the slice; baseline terms and outcomes real. Placebo models are fitted the same way (2020-22 placebo terms, 5 ticker-blocked folds; 2023 placebo terms evaluated with the model fitted on the 2020-22 placebo rows). Only tickers with >= 2 event-days in the slice have a partner (counts reported); compared with the real terms on the same rows. Expectation: dR2 about 0 or negative. Because few tickers repeat, a second, secondary placebo pairs each event-day with another ticker's event-day (seeded cyclic derangement, same lattice index), as the resting-order study did; it is an extra control, logged as such.
- Positive: baseline + `lndepth2` predicts C_walk5k and C_walk20k (both h): dR2 > 0 with a 2023 CI excluding zero and a negative coefficient. If not, the measurement is reported as broken.
- Ladder-depth tautology: (i) results restricted to C_half (the outcome not computed from the ladder: tests 1 and 2 of 6); (ii) secondary, not counted: the walk tests refitted with only the flow candidates `add30`, `can30` added (the terms that are not the ladder's stocks). Which terms are mechanically linked is stated in section 5.
- Kernel fidelity check against the cached replay snapshots (section 3).

## 8. Secondary reads (logged as such, none counted among the 14, none changes a verdict)
(a) outcomes winsorised at the 1st / 99th percentile of the 2020-22 outcome distribution (fit and evaluation), same models. (b) C_half with G1 only. (c) dR2 split by session phase and by terciles of `spread` on 2023 (descriptive; thin-spread vs wide-spread rows). Every configuration run is listed in the report.

## 9. Resources
At most 2 worker processes; per-event resumable caches `e1_artifacts/cache/<TICKER>_<DATE>.npz`; numba cache directory under `e1_artifacts/numba_cache`; no Terminal or `_mbo.py` change; no write to D:; no git operation.

## 10. Deviations logged at plan time
P1 `nas_share` uses top-of-book size (section 5.4). P2 the sigma window is 300 s (section 5.2). P3 the walk is of a fixed share count at the consolidated mid, with a 50% price floor (section 3). P4 SNDL 2021-11-12 excluded (no cached tables). P5 h read as a delay (section 2). P6 "near band" fixed as within 1 sigma-minute (the config says "near band" without a width). Further deviations found later are in the report's deviation table.
