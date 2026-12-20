# Price through heavy resting-order levels: Nasdaq MBO level crossings

*Written 2026-12-15 by the level-crossings fork. Config of record `config/level_crossings.json` (sha1 a74292d826), written before any outcome and revised twice before any outcome table (section 5). Measurement study: it fits nothing on the data it describes, builds no strategy, and does not reopen D24/D25. Long-only context (D5): the bid side is described, never traded. 2025 was never read (D40).*

**Nasdaq's book only.** It carries roughly 26% of consolidated prints (7-44% on the pilot, `docs/data/databento_mbo.md`). Every statement below about "what rests at a level" is about Nasdaq's resting orders, and an "empty" level is empty **on Nasdaq**, not on the market. Price, spread and every outcome are the consolidated tape.

---

## 0. What the measurements show (description; options for Cooper are in section 11)

Samples overlap in time (a contact can be sampled from several designation times), so every `n` below is *samples*, and every table also gives *distinct contacts*, *events* and *tickers*. Intervals are 95% ticker-clustered bootstrap intervals (resampling whole tickers).

1. **Contacts at levels with nothing resting behave like a coin flip, as the design intends.** From the contact mid, the first passage to +0.5 u (through) or -0.5 u (back) is held / rejected at 47.5% / 42.2% (2020-22), 44.5% / 45.1% (2023), 45.3% / 45.9% (2024); 2-3% of contacts do neither in 300 s (tables `H7` rows "empty", `tables_s*.md`; chart `charts/s12/01_class_shares_by_H1.html`).
2. **One measurement is stable in sign and size in all three slices: contacts at levels that are heavy relative to the last minute's traded dollars (H1 >= 1) more often neither break nor reject, and take longer to resolve.** Heavy minus empty, matched within phase x price bucket x design distance: stall share +0.153 [+0.074, +0.230] (2020-22), +0.128 [+0.049, +0.251] (2023), +0.169 [+0.072, +0.274] (2024); dwell +71, +57, +76 s (table in 6.3; charts `04_threshold_sweep`, `08_controls_forest`).
3. **That stall difference is not specific to what rests at the level at contact.** Taking each level's resting size from 900 s *earlier* (the placebo) gives the same or a larger difference in every slice (stall +0.208 [+0.127, +0.285], +0.148 [+0.060, +0.279], +0.196 [+0.054, +0.333]); the 2 x 2 split (heavy now / heavy then) puts 20-31% stall in eight of the nine non-empty cells across slices (11.7% in one cell of 94 contacts); and with size measured in absolute dollars the stall share is **highest for the smallest resting sizes** (9.8%, 6.3%, 9.2% for 0-1k dollars) and falls as size grows (`H7`). Heaviness measured against traded dollars partly selects quiet minutes (median activity ratio 0.20-0.46 in the non-empty cells against 0.97-0.98 for empty-empty). The definitions without a traded-dollar denominator (`H2`, `H3`, order count) show a smaller or no stall gradient. The permutation null (heaviness shuffled within strata) is rejected, so the stall difference is tied to heaviness *as defined*; the placebo, the absolute-dollar table and the 2 x 2 say it is not tied to the size resting at the level now.
4. **Which way price resolves is not stably related to heaviness.** Heavy minus empty held share +0.069 [-0.015, +0.142], -0.055 [-0.130, +0.042], -0.108 [-0.203, +0.002]; reject share -0.179 [-0.240, -0.096], -0.088 [-0.171, -0.022], -0.060 [-0.186, +0.077] (signs move across slices; the ticker-equal-weighted version flips sign on held between 2020-22 and 2023). Among resolved contacts the break share sits at 55-60% in every tercile of every pre-named condition over all levels (55-68% within H1 >= 0.5, where each tercile holds 850-1,250 samples) (`tables_s12.md`, C-bins). In the descriptive logistic the H1 term is +0.027 [-0.046, +0.083] (2020-22), +0.019 [-0.090, +0.091] (2023), -0.056 [-0.149, +0.012] (2024).
5. **The resting ask size between the touch and a level predicts whether price gets there.** The more resting ask dollars lie between the touch and the level at designation (relative to the last minute's traded dollars), the lower the chance price reaches the level within 600 s, monotonically, in every slice: at 1-2 u it falls from 63% / 60% / 62% (no resting size in the path) to 33% / 30% / 25% (more than 2 x a minute of tape in the path) (table `B-path`; chart `07_arrival_rate`). This is the one measurement that is both monotone and repeated, and it is partly mechanical (resting size in the path is what has to be traded through).
6. **After a confirmed (held) break, price returns to its contact value less often when the broken level was heavy**: retest within 70 s 10.9% [5.3, 19.4] / 21.3% [2.0, 40.4] / 11.2% [1.6, 26.2] (95% intervals) for H1 in (1,2] / (2,5] / >5 against 33.3% [30.8, 35.9] for empty levels (2020-22; the post-break table gives the heavy / light / empty groups for all slices: 13% / 21% / 17% against 33% / 32% / 35%). Follow-through after a held break at 60 s is similar across groups (medians about 0.8-1.1 u).
7. **Resting size at a level persists on the way in and leaves after contact** (chart `06_level_size_trajectory`, pooled 2020-23): for heavy levels 93-97% hold at least half of their contact size at each of 30 s, 10 s and 2 s before contact; after contact the share with the size gone is 24% at +2 s, 29% at +10 s and 43% at +60 s (light levels 32%, 43%, 55%). Whether the exit is by execution or by cancellation is **not stable across slices**: a Nasdaq print at the level's exact price within 10 s of contact occurred at heavy levels in 16% (2020-22), 44% (2023), 24% (2024) of contacts (`B-absorb`).
8. **Forward cross return after contact (buy at the ask 1 s after contact, sell at the bid after h; the quoted spread is crossed both ways, fees and impact are not included).** Empty-level contacts average -37.8 / -37.0 / -31.7 bp at 10 / 60 / 300 s in 2020-22 (the zero point, `D4`). Heavy minus empty: 60 s -12.3 [-43.2, +15.7], -1.2 [-27.0, +21.3], +25.0 [-31.0, +101.5]; 300 s +52.1 [+6.8, +107.3], +11.5 [-31.6, +58.7], -83.0 [-193.6, +2.8] (signs differ across slices; the placebo gives the same). Absolute heavy-bin means are negative in most bins and slices (`02_cross_return_by_H1`).
9. **Bid-side levels crossed downward** show the same stall pattern (heavy minus empty stall +0.203 [+0.114, +0.291], +0.091 [+0.018, +0.239], +0.308 [+0.190, +0.410]); described only.

**Controls verdict, in one line each.** Negative (matched empty levels): used as the reference in every difference. Placebo: reproduces the stall difference, so the effect cannot be attributed to the size resting at contact. Positive (a): resting dollars and Nasdaq print dollars at the exact price correlate (rho 0.43 / 0.36 / 0.41 on occupied levels, 0.64 / 0.60 on all levels in 2020-22 / 2023); (b) time to break lengthens with H1 (rho 0.20 / 0.18 / 0.25 on occupied levels): both pass. Null-parameter sweep: the stall difference has a positive point estimate at every threshold from 0.25 to 8 in all three slices but is not monotone in the threshold; the 60 s cross-return difference falls as the threshold rises in 2020-22 (+8.9 to -56 bp) and 2023 (+13 to -5 bp) and stays positive in 2024 (+37 to +15 bp), with intervals that mostly include zero (`D2` tables). Blindness: the within-strata permutation null is rejected for stall, reject and held in all slices (p <= 0.008), which says heaviness is related to the outcomes, not that the current size is the carrier (the placebo is the test for that, and it does not discriminate).

---

## 1. Questions and pre-specified outcomes

Written into `config/level_crossings.json` before any outcome table (revisions in section 5).

- **A. Which definition of "a heavy level" separates outcomes?** Variants side by side: H1 resting dollars at the exact price over the trailing 60 s traded dollars (primary, threshold 1.0, chosen before outcomes); H1 over the price and its two neighbouring ticks; H2 over the displayed ask dollars within 2% (and 1%); H3 a causal expanding within-name-day percentile of the level's dollars among earlier random-frame occupied levels; H4 order count (1, 2, 3-5, 6+); H5 round price (a multiple of the smallest `indicators/_mbo.py` STEPS rung that is at least 3% of the price); H6 at or above the confirmed running day high. Added after the dev read, declared as post-hoc: H7 resting dollars in absolute terms; activity stratum.
- **B. Anatomy** of approach, contact, resolution and post-break, for ask levels crossed upward (long-relevant) and, for comparison only, bid levels crossed downward.
- **C. What goes with break vs reject?** Pre-named conditions only: H1, order count >= 3, round, at/above day high, approach speed, trade-intensity ratio, bid support, depth beyond, phase, price bucket, design distance; wall age was **not available** (the sibling study's per-order store had no tested release; age is skipped and said so).
- **D. Controls**: matched empty-level arrivals (negative), the same level's heaviness 900 s earlier (placebo), a known-to-hold relation (positive), a threshold sweep (null parameter), heaviness permuted within strata (blindness), and the empty-level forward cross return as the random-entry zero point.
- **Pre-specified primary outcomes:** the four-class resolution mix (BREAK_HELD, BREAK_FAILED, REJECT, STALL), dwell, and the forward cross return at 10 / 60 / 300 s; primary heavy definition H1 >= 1.

## 2. Data and event selection

- **Book:** `Terminal/replay_terminal/mbo_store.py` `MboStore.track` (the verified rebuild: per-(level, side) resting size and order count after every message, plus Nasdaq prints). Nothing in the book semantics was re-derived; new kernels read its event log. The log is in receive order with exchange timestamps, which are not monotone; each event is treated as known at the running maximum of the stamps (never earlier than its own stamp).
- **Tape:** the Terminal's `DayStore` + `make_feed` (consolidated quotes, same print filter as every strategy); price path = consolidated mid of valid quotes; outcomes on the quote bid/ask.
- **Home of the code:** an offline research module (`research/databento_mbo/level_crossings/`), not a Terminal strategy, because this is a measurement of message-resolution book state aligned to the tape, and `feed.mbo` carries only per-second aggregates. It is covered by `test_lc_lib.py` (6 tests against plain-loop references: size lookup, sweeps, flows, first-passage logic on a hand-built tape, ladder equals `_mbo.STEPS`, 2024/2025 guards).
- **Slices (named before any run, `config/level_crossings.json`):** S1 develop = dev-sample events with MBO in 2020-22 (25) + 150 seeded random draws from `sample_ranked_351c968555.parquet` (raw file on disk, in prefix, under the ticker cap, not heavy-tail, not dev); S2 check = 2023 (12 dev + 100 random); S3 final = 2024 (13 dev + 100 random), not read by any run, chart or table until the code and config were frozen (`artifacts/freeze_manifest.json`, hashes recorded, no 2024 row existed at freeze), then read once. 2025 sealed.
- **Prior reads (disclosure):** the scalp-v4 model line used MBO-covered 2020-22 events for forward-label models; `agent_flush_reversal` ran a 2023 selection read at full tier; the sibling resting-orders study declares overlapping slices (2020-22 prefix, a 2023 check, one 2024 read) on a different but overlapping event selection and different outcomes. 2023 and 2024 are therefore not virgin for *forward returns in general*, but no earlier plan read these level-crossing outcomes.

| slice | events in frozen list | built | rows (sampled levels) | failed to load |
|---|---|---|---|---|
| S1 | 175 | 172 | 629362 | SNDL 2021-11-12, AMC 2020-11-09, RWT 2020-04-07 |
| S2 | 112 | 112 | 390592 | none |
| S3 | 113 | 113 | 398821 | none |

Build timing: median 0.4 s per event with warm caches (the machine was shared; first loads of a day are slower). The three S1 events that failed to load fail inside the Terminal's own `DayStore` (an Arrow schema merge of trade `size` as double vs int64); they have no consolidated tape for any study and are excluded, not repaired.

**Per-slice sample accounting** (ask and bid, pre-specified exclusions counted; `halt` is zero because no sampled contact fell in a detected halt):

## S0. Sample accounting

| slice | side | events | tickers | first-seen events | samples | contacts | distinct contacts | halt | spread>1u | |qdev|>100bp | Nasdaq touch beyond level | primary |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | ask | 172 | 163 | 55 | 307466 | 142990 | 91459 | 0 | 67266 | 7383 | 56782 | 50461 |
| S1 | bid | 172 | 163 | 55 | 321896 | 137382 | 102305 | 0 | 61546 | 6855 | 58059 | 46472 |


Primary ask sample: 50461 samples, 29880 distinct contacts, 161 events, 152 tickers; first-seen 51 events.

## S0. Sample accounting

| slice | side | events | tickers | first-seen events | samples | contacts | distinct contacts | halt | spread>1u | |qdev|>100bp | Nasdaq touch beyond level | primary |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S2 | ask | 112 | 109 | 18 | 191404 | 83786 | 52261 | 0 | 39706 | 7156 | 32241 | 29033 |
| S2 | bid | 112 | 109 | 18 | 199188 | 80350 | 58715 | 0 | 36466 | 6288 | 32181 | 27185 |


Primary ask sample: 29033 samples, 17200 distinct contacts, 104 events, 102 tickers; first-seen 16 events.

## S0. Sample accounting

| slice | side | events | tickers | first-seen events | samples | contacts | distinct contacts | halt | spread>1u | |qdev|>100bp | Nasdaq touch beyond level | primary |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S3 | ask | 113 | 107 | 13 | 195033 | 84857 | 52838 | 0 | 42354 | 6814 | 33605 | 28244 |
| S3 | bid | 113 | 107 | 13 | 203788 | 79854 | 58733 | 0 | 38241 | 6104 | 32783 | 25551 |


Primary ask sample: 28244 samples, 16308 distinct contacts, 106 events, 101 tickers; first-seen 12 events.


What the exclusions mean: *spread > 1 u* drops contacts where the consolidated spread exceeds one volatility unit (price has not "arrived" in a useful sense); *|qdev| > 100 bp* drops moments when the Nasdaq mid and the consolidated mid disagree by more than 1%; *Nasdaq touch beyond level* drops contacts where Nasdaq's best ask was already above the level at the state time (the level is empty because price passed it on Nasdaq, not because nothing is ahead). The last two are large: they select contacts where the Nasdaq touch is at or below the level and spreads are tight. Read every number as conditional on that.

## 3. Definitions

- **Frame (designation clock):** every 60 s, pre 07:00-09:25 and RTH 09:35-15:30 ET. At designation g the reference is the consolidated mid at g - 0.5 s. Candidate ask levels lie in [m e^(+0.5u), m e^(+3u)] (bid mirrored) and at least one tick beyond the consolidated touch. Per designation: the two largest occupied Nasdaq levels by dollars (at least 3 ticks apart; "peaks") and four uniformly random price-grid points (seeded per name-day; occupied or empty). Peaks oversample heavy levels (flagged); a random-frame-only table is in each tables file.
- **Volatility unit u:** sigma_1s = root mean square of 1-second log changes of the consolidated mid over the 300 s up to g - 0.5 s (needs 120 valid seconds), u = sigma_1s x sqrt(60), floored at 3 ticks / price. Fixed at designation.
- **Contact:** the first 1-second lattice time g + k s (k = 1..600) at which the last valid consolidated best ask >= level (ask side) / best bid <= level (bid side).
- **Resolution (first passage from the contact mid, on the 1 s lattice, up to 300 s):** BREAK = signed log mid >= contact + 0.5 u (up for ask levels); REJECT = <= contact - 0.5 u before any break; STALL = neither. BREAK_HELD if 10 s later the signed log mid is still >= contact + 0.25 u, else BREAK_FAILED. Retest = signed log mid <= contact within 70 s after the hold window.
- **Heaviness, state time = contact - latency (0.5 s primary; 0 and 2 s reported):** H1 as above; all variants in section 1. "Empty" = no resting shares at the exact price at the state time.
- **Forward cross return (ask side only, long-only):** buy at the consolidated best ask at contact + 1.0 s (0.5 s signal lag + 0.5 s order latency, the Terminal defaults), sell at the best bid after h = 10, 60, 300 s. Quoted spread crossed both ways; no fees, no impact, no queue.
- **Primary sample:** contacts surviving the exclusions above. Matched difference: within strata phase x price bucket x design-distance bin (and, in D1c, an activity stratum), averaged with weights = heavy counts, cells with at least 5 of each; bootstrap by ticker.

## 4. Methods per question

A: bin each contact by each heaviness variant and tabulate the four classes, dwell, forward cross returns, held follow-through and retest with ticker-clustered intervals (`run_tables.py`, tables "A" and `H7`). B: event-time paths of the signed log mid at fixed offsets (chart 03), size trajectory at the level (chart 06, `B-absorb`), pulls before arrival (`B` table), post-break (`B-post`), arrival rate and path (`B-arrival`, `B-path`), bid side (`B-bid`). C: binned break share of resolved contacts by tercile of each condition (C-bins, in `tables_s12.md`) and one descriptive logistic (BREAK vs REJECT among resolved, stall excluded; terms pre-named; standardised continuous terms; no selection; ticker-clustered bootstrap, 200 reps). D: the controls listed in section 1.

## 5. Revision log (what changed, when, and why)

1. **Before any outcome table, after one debugging look at one dev event (POLA 2021-01-25):** break/reject thresholds were first defined relative to the *level price*; in wide-spread names half the spread exceeds half a volatility unit, so a level-relative reject fired on the contact quote itself (many contacts resolved as REJECT at time zero). They were redefined as a first-passage race from the contact mid (+/- 0.5 u, hold 0.25 u). No outcome table had been read.
2. **Same look:** a "break" 0.49 ms after contact exposed millisecond NBBO flicker. Contact and every first-passage test were moved to a 1-second lattice anchored at the designation time, for every sample alike.
3. **After the S1 dev read (post-hoc, declared):** the H1 stall gradient looked as if it might come from H1's traded-dollar denominator, so the activity stratum (D1c), absolute-dollar bins (H7), the 2 x 2 (D1d) and the ticker-equal-weighted difference (D1e) were added; the approach-path measure (`path_g`) was added because question B asks for it. These are additions; no parameter or definition already used was changed afterwards.
4. **Before freeze:** chart fixes (MathJax in axis titles, a mis-stacked whisker, chart 06 replaced by categories because a log axis cannot show a size of zero, chart 08 relabelled) and a cost-wording fix (the 71 bp stack of record is *not* inside the cross returns).
5. **Freeze:** `artifacts/freeze_manifest.json` (2026-12-15T21:52:58) records the hashes of code, config and event lists; S3 was then built and tabulated once. Nothing was changed after seeing S3.

## 6. Findings by slice

All charts exist for four reads: `charts/s1` (2020-22), `charts/s2` (2023), `charts/s3` (2024, the one read), `charts/s12` (2020-23 pooled). Full tables: `artifacts/tables_s1.md`, `tables_s2.md`, `tables_s3.md`, `tables_s12.md` (with `tables_s*.json`).

### 6.1 Resolution mix and forward cross return by heaviness H1 (ask levels, primary sample; chart `01_class_shares_by_H1`, `02_cross_return_by_H1`, `03_event_time_paths`)

**2020-22**

### H1 (resting $ / 60 s traded $), state = contact - 0.5 s
| H1_bin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 18715 | 16253 | 154 | 146 | 47.5% [45.4, 49.7] | 7.5% [6.5, 8.3] | 42.2% [40.1, 44.4] | 2.8% [1.8, 4.0] | 43 | -37.8 [-43.5, -33.0] | -37.0 [-54.7, -23.4] | -31.7 [-58.0, -9.7] | 1.06 [0.97, 1.16] | 33.3% [30.8, 35.9] |
| (0,.1] | 24691 | 11427 | 153 | 145 | 51.1% [49.1, 53.1] | 6.0% [5.2, 6.7] | 39.5% [37.6, 41.3] | 3.5% [2.5, 4.5] | 51 | -33.4 [-38.2, -28.9] | -30.2 [-42.0, -21.0] | -24.1 [-44.0, -7.7] | 1.01 [0.93, 1.10] | 32.5% [29.7, 35.1] |
| (.1,.5] | 5323 | 1687 | 146 | 137 | 51.1% [47.2, 54.5] | 4.1% [2.9, 5.6] | 35.5% [31.8, 39.5] | 9.3% [6.7, 11.8] | 83 | -38.9 [-46.0, -30.8] | -27.2 [-34.8, -19.7] | -11.3 [-25.9, 6.0] | 1.11 [1.00, 1.25] | 19.4% [16.0, 22.6] |
| (.5,1] | 819 | 233 | 90 | 85 | 48.1% [40.4, 56.4] | 1.8% [0.3, 4.5] | 32.1% [24.7, 39.7] | 17.9% [10.3, 26.8] | 116 | -51.0 [-60.6, -42.3] | -39.8 [-58.3, -17.7] | -15.4 [-46.0, 15.8] | 1.20 [0.97, 1.53] | 20.1% [10.2, 30.7] |
| (1,2] | 308 | 98 | 57 | 56 | 59.7% [47.3, 71.2] | 0.3% [0.0, 1.2] | 24.4% [15.0, 35.9] | 15.6% [6.6, 24.6] | 108 | -57.1 [-75.7, -39.9] | -11.5 [-37.5, 20.3] | 69.1 [4.5, 154.6] | 1.01 [0.80, 1.29] | 10.9% [5.3, 19.4] |
| (2,5] | 230 | 71 | 42 | 40 | 47.0% [32.3, 59.7] | 6.1% [0.6, 16.1] | 19.1% [10.6, 30.4] | 27.8% [12.8, 43.2] | 151 | -62.5 [-76.9, -48.4] | -62.9 [-82.1, -42.5] | -5.7 [-55.4, 63.4] | 0.95 [0.58, 1.35] | 21.3% [2.0, 40.4] |
| >5 | 375 | 111 | 47 | 45 | 50.1% [35.5, 62.6] | 0.0% [0.0, 0.0] | 24.3% [13.4, 37.9] | 25.6% [12.4, 40.8] | 154 | -73.9 [-94.4, -52.8] | -98.4 [-157.6, -54.1] | -20.6 [-84.6, 41.6] | 2.57 [1.18, 5.02] | 11.2% [1.6, 26.2] |

**2023**

### H1 (resting $ / 60 s traded $), state = contact - 0.5 s
| H1_bin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 10016 | 8812 | 100 | 98 | 44.5% [42.0, 47.1] | 8.6% [7.4, 9.7] | 45.1% [42.4, 47.6] | 1.8% [1.1, 2.7] | 39 | -57.7 [-72.5, -45.3] | -53.0 [-69.6, -40.4] | -46.8 [-70.8, -26.3] | 1.04 [0.95, 1.15] | 32.5% [29.2, 35.5] |
| (0,.1] | 14682 | 6953 | 95 | 94 | 49.7% [47.5, 52.2] | 6.1% [5.4, 6.8] | 41.8% [39.4, 44.1] | 2.4% [1.5, 3.4] | 48 | -39.6 [-47.8, -31.8] | -35.4 [-44.0, -27.4] | -28.6 [-47.9, -9.4] | 1.05 [0.96, 1.15] | 30.7% [27.8, 33.5] |
| (.1,.5] | 2920 | 977 | 90 | 89 | 47.9% [43.4, 52.3] | 5.3% [3.2, 7.7] | 39.0% [34.9, 42.9] | 7.8% [5.1, 10.6] | 79 | -46.0 [-59.2, -35.9] | -37.1 [-51.0, -25.8] | -24.1 [-46.3, -3.7] | 0.94 [0.76, 1.13] | 23.9% [18.4, 29.8] |
| (.5,1] | 501 | 133 | 47 | 47 | 45.1% [32.1, 57.6] | 3.2% [0.4, 7.4] | 40.5% [27.8, 53.8] | 11.2% [3.8, 20.4] | 91 | -49.6 [-68.1, -34.7] | -39.6 [-73.6, -4.5] | -44.6 [-81.5, -8.3] | 0.94 [0.42, 1.43] | 27.0% [11.2, 45.0] |
| (1,2] | 259 | 65 | 34 | 34 | 42.1% [28.1, 57.9] | 0.0% [0.0, 0.0] | 30.9% [15.2, 46.5] | 27.0% [10.3, 44.3] | 146 | -59.6 [-81.2, -40.0] | -50.6 [-82.8, -15.9] | 11.9 [-59.0, 104.1] | 1.45 [0.92, 2.10] | 20.2% [2.8, 36.8] |
| (2,5] | 150 | 38 | 25 | 25 | 36.7% [16.9, 57.6] | 0.0% [0.0, 0.0] | 40.0% [18.2, 62.9] | 23.3% [7.9, 42.2] | 150 | -77.6 [-112.6, -53.3] | -65.1 [-98.1, -39.3] | -102.7 [-179.8, -38.7] | 0.95 [0.70, 1.24] | 0.0% [0.0, 0.0] |
| >5 | 505 | 222 | 31 | 31 | 36.6% [27.1, 53.3] | 17.4% [0.0, 22.8] | 37.6% [25.5, 45.6] | 8.3% [1.9, 28.8] | 68 | -88.2 [-130.2, -61.0] | -65.7 [-128.2, -46.1] | -37.8 [-103.1, -11.4] | 1.31 [0.75, 1.57] | 28.6% [8.6, 36.5] |

**2024 (read once)**

### H1 (resting $ / 60 s traded $), state = contact - 0.5 s
| H1_bin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 10202 | 8796 | 100 | 95 | 45.3% [42.7, 48.1] | 6.7% [5.8, 7.6] | 45.9% [43.2, 48.3] | 2.1% [1.3, 3.1] | 43 | -53.4 [-64.2, -44.2] | -50.8 [-78.0, -32.5] | -30.8 [-78.3, 14.6] | 0.96 [0.84, 1.06] | 34.6% [31.1, 38.2] |
| (0,.1] | 13861 | 6231 | 97 | 93 | 47.2% [44.7, 49.8] | 5.6% [4.7, 6.4] | 42.9% [40.1, 45.4] | 4.3% [2.8, 6.3] | 55 | -40.8 [-49.7, -33.7] | -27.8 [-39.9, -16.5] | -6.2 [-35.8, 29.0] | 1.06 [0.94, 1.20] | 33.7% [30.3, 37.2] |
| (.1,.5] | 3141 | 995 | 96 | 92 | 47.4% [40.8, 53.7] | 2.9% [1.7, 4.2] | 39.1% [33.8, 44.9] | 10.7% [6.6, 16.0] | 91 | -50.4 [-67.2, -39.1] | -24.5 [-49.2, 7.8] | -17.8 [-38.1, 7.0] | 3.79 [0.84, 10.41] | 24.6% [19.3, 30.7] |
| (.5,1] | 479 | 134 | 55 | 55 | 33.8% [23.7, 44.0] | 5.4% [0.9, 10.8] | 48.6% [37.2, 60.6] | 12.1% [6.3, 19.9] | 96 | -58.8 [-79.4, -43.6] | -16.3 [-72.1, 76.2] | -22.7 [-75.8, 30.2] | 12.42 [0.67, 36.95] | 27.8% [10.0, 45.8] |
| (1,2] | 222 | 64 | 33 | 33 | 34.2% [23.8, 45.6] | 9.5% [0.0, 19.8] | 32.4% [15.7, 52.0] | 23.9% [10.1, 42.4] | 135 | -60.2 [-81.0, -44.7] | -58.9 [-89.2, -35.3] | -42.3 [-86.4, -9.3] | 0.80 [0.48, 1.12] | 25.0% [11.0, 46.1] |
| (2,5] | 162 | 42 | 25 | 24 | 37.7% [19.5, 59.1] | 4.9% [0.0, 13.4] | 43.8% [24.3, 63.4] | 13.6% [3.6, 30.1] | 102 | -88.7 [-140.8, -45.4] | 30.0 [-109.7, 254.9] | -4.4 [-140.5, 144.4] | 26.63 [0.70, 77.86] | 11.5% [0.0, 33.3] |
| >5 | 177 | 46 | 29 | 28 | 24.9% [10.8, 42.9] | 0.0% [0.0, 0.0] | 52.0% [32.1, 70.0] | 23.2% [7.3, 42.5] | 147 | -99.7 [-158.1, -57.2] | -71.5 [-123.3, 2.6] | -350.3 [-667.6, -85.7] | 1.15 [0.60, 1.60] | 11.4% [0.0, 34.4] |

First-seen tickers only (the D38 repeat), and the latency-0 / latency-2 s, H1 +/- 1 tick, H2, H2b, H3, order-count, round, day-high, phase, price-bucket and random-frame-only versions are in each `tables_s*.md` section "A". In short: with the state taken at contact, at contact - 0.5 s or at contact - 2 s the picture is the same; H2 shows a weaker version of the stall gradient (stall 2.8% to 8.7% across its bins in 2020-22), H3 shows none (stall falls as the percentile rises), order count shows a step from empty to occupied and no gradient across counts, and round / day-high / phase differences are small and not stable across slices.

### 6.2 Absolute dollars and the activity confound (D1c, D1d, H7)

### H7 resting $ at the level in absolute dollars (no traded-$ denominator)
| Sbin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 18715 | 16253 | 154 | 146 | 47.5% [45.4, 49.7] | 7.5% [6.5, 8.3] | 42.2% [40.1, 44.4] | 2.8% [1.8, 4.0] | 43 | -37.8 [-43.5, -33.0] | -37.0 [-54.7, -23.4] | -31.7 [-58.0, -9.7] | 1.06 [0.97, 1.16] | 33.3% [30.8, 35.9] |
| (0,1k] | 5493 | 2543 | 145 | 136 | 53.0% [49.3, 56.5] | 3.9% [2.9, 5.0] | 33.2% [29.6, 36.7] | 9.8% [6.5, 14.1] | 83 | -50.5 [-58.0, -43.2] | -41.1 [-53.6, -30.4] | -32.5 [-57.2, -7.8] | 1.12 [1.02, 1.24] | 21.5% [18.1, 24.8] |
| (1k,5k] | 10663 | 5014 | 150 | 142 | 51.9% [49.3, 54.3] | 5.2% [4.2, 6.2] | 37.5% [35.2, 39.8] | 5.5% [4.1, 6.9] | 61 | -33.9 [-39.9, -27.0] | -28.1 [-37.1, -19.6] | -12.7 [-27.8, 3.4] | 1.08 [0.97, 1.20] | 28.4% [25.2, 31.6] |
| (5k,20k] | 9197 | 3871 | 138 | 131 | 50.8% [48.4, 53.5] | 5.3% [4.1, 6.5] | 39.5% [36.8, 42.4] | 4.4% [2.6, 6.4] | 60 | -33.2 [-39.6, -27.5] | -26.6 [-35.2, -19.3] | -15.3 [-30.8, -2.7] | 1.06 [0.95, 1.18] | 29.7% [25.9, 33.5] |
| (20k,100k] | 5148 | 1828 | 102 | 96 | 49.0% [45.8, 52.2] | 7.3% [5.4, 9.0] | 40.7% [36.8, 44.4] | 3.1% [1.3, 5.6] | 43 | -31.5 [-38.4, -25.0] | -38.8 [-64.1, -21.0] | -42.5 [-85.4, -13.3] | 0.90 [0.79, 1.02] | 37.9% [32.3, 42.9] |
| >100k | 1245 | 371 | 46 | 44 | 46.1% [41.8, 50.8] | 8.1% [4.5, 11.6] | 44.7% [39.5, 49.9] | 1.1% [0.0, 3.9] | 30 | -22.3 [-32.0, -14.1] | -6.5 [-22.4, 9.4] | 15.0 [-22.7, 53.6] | 1.03 [0.72, 1.29] | 39.5% [27.4, 50.9] |

### H7 resting $ at the level in absolute dollars (no traded-$ denominator)
| Sbin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 10016 | 8812 | 100 | 98 | 44.5% [42.0, 47.1] | 8.6% [7.4, 9.7] | 45.1% [42.4, 47.6] | 1.8% [1.1, 2.7] | 39 | -57.7 [-72.5, -45.3] | -53.0 [-69.6, -40.4] | -46.8 [-70.8, -26.3] | 1.04 [0.95, 1.15] | 32.5% [29.2, 35.5] |
| (0,1k] | 4717 | 2306 | 96 | 95 | 51.6% [47.9, 55.3] | 5.6% [4.2, 7.0] | 36.5% [33.7, 39.4] | 6.3% [3.9, 9.1] | 65 | -56.9 [-66.8, -47.5] | -41.4 [-56.0, -28.6] | -18.6 [-46.3, 12.0] | 1.21 [1.07, 1.35] | 23.6% [20.3, 26.9] |
| (1k,5k] | 7453 | 3496 | 91 | 89 | 48.0% [45.7, 50.5] | 6.3% [5.3, 7.5] | 41.9% [39.5, 44.5] | 3.7% [2.1, 5.5] | 57 | -43.2 [-52.0, -35.2] | -41.2 [-50.7, -32.8] | -40.7 [-56.7, -26.2] | 0.99 [0.90, 1.10] | 29.7% [25.6, 34.0] |
| (5k,20k] | 5183 | 2051 | 78 | 78 | 47.6% [44.2, 51.6] | 5.8% [4.6, 7.2] | 43.7% [39.8, 46.7] | 2.9% [1.0, 5.8] | 51 | -32.0 [-40.7, -24.6] | -29.1 [-40.6, -18.6] | -18.2 [-44.0, 7.9] | 0.96 [0.80, 1.14] | 31.7% [27.4, 35.9] |
| (20k,100k] | 1505 | 487 | 58 | 58 | 46.2% [37.6, 52.7] | 7.1% [3.6, 12.5] | 43.1% [36.9, 51.7] | 3.6% [0.6, 6.1] | 50 | -36.1 [-61.9, -19.5] | -33.3 [-62.7, -13.8] | -37.7 [-96.9, 1.4] | 0.97 [0.81, 1.12] | 36.9% [26.8, 51.6] |
| >100k | 159 | 48 | 19 | 19 | 57.9% [36.2, 74.2] | 6.9% [0.6, 17.5] | 33.3% [15.7, 53.3] | 1.9% [0.0, 6.8] | 28 | -11.4 [-38.5, 7.5] | -8.3 [-25.5, 13.2] | -9.6 [-115.2, 54.9] | 0.88 [0.49, 1.32] | 34.8% [14.3, 56.1] |

### H7 resting $ at the level in absolute dollars (no traded-$ denominator)
| Sbin | n samples | n distinct | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | dwell s | cross 10 s bp | cross 60 s bp | cross 300 s bp | held follow-through 60 s (u) | retest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| empty | 10202 | 8796 | 100 | 95 | 45.3% [42.7, 48.1] | 6.7% [5.8, 7.6] | 45.9% [43.2, 48.3] | 2.1% [1.3, 3.1] | 43 | -53.4 [-64.2, -44.2] | -50.8 [-78.0, -32.5] | -30.8 [-78.3, 14.6] | 0.96 [0.84, 1.06] | 34.6% [31.1, 38.2] |
| (0,1k] | 3801 | 1727 | 96 | 92 | 48.2% [44.5, 51.5] | 4.9% [3.5, 6.4] | 37.7% [34.5, 41.3] | 9.2% [6.0, 13.0] | 74 | -71.9 [-86.9, -56.8] | -45.2 [-72.6, -14.8] | 3.2 [-71.4, 121.3] | 1.22 [0.98, 1.48] | 28.8% [24.3, 33.8] |
| (1k,5k] | 6302 | 2820 | 89 | 85 | 47.3% [43.9, 50.6] | 4.8% [3.9, 5.8] | 42.4% [39.3, 45.6] | 5.5% [3.4, 8.2] | 67 | -42.9 [-52.3, -35.4] | -27.4 [-43.2, -9.0] | -22.9 [-41.2, -6.1] | 2.39 [0.82, 5.92] | 31.4% [27.3, 35.5] |
| (5k,20k] | 5030 | 2009 | 81 | 78 | 45.4% [41.3, 49.5] | 5.4% [3.8, 7.1] | 44.4% [41.0, 48.2] | 4.8% [2.5, 8.2] | 61 | -35.2 [-43.6, -28.8] | -23.4 [-37.2, -6.2] | -23.6 [-43.7, -6.5] | 2.36 [0.83, 6.04] | 34.3% [28.9, 39.8] |
| (20k,100k] | 2401 | 811 | 57 | 55 | 43.1% [36.2, 49.3] | 5.6% [3.7, 7.7] | 44.6% [39.6, 50.1] | 6.7% [1.9, 13.6] | 62 | -31.3 [-41.5, -23.2] | -12.5 [-26.8, 2.8] | 3.9 [-37.5, 45.2] | 1.18 [0.90, 1.48] | 31.9% [24.8, 39.7] |
| >100k | 508 | 145 | 24 | 24 | 48.2% [35.1, 59.4] | 5.1% [1.4, 7.6] | 44.7% [36.4, 60.8] | 2.0% [0.0, 3.7] | 30 | -3.9 [-44.4, 23.8] | 2.8 [-41.0, 24.5] | 34.0 [-19.5, 60.6] | 1.53 [1.07, 1.81] | 30.2% [11.5, 38.8] |


### 6.3 Controls: heavy (H1 >= 1) minus empty, matched within strata

Real heaviness (state at contact - 0.5 s):

| slice | events (ask side) | n heavy / n empty | stall share | reject share | held share | dwell s | cross 60 s bp | cross 300 s bp |
|---|---|---|---|---|---|---|---|---|
| 2020-22 (S1, develop) | 172 | 913 / 18715 | +0.153 [+0.074, +0.230] | -0.179 [-0.240, -0.096] | +0.069 [-0.015, +0.142] | +71.3 [+47.3, +89.6] | -12.3 [-43.2, +15.7] | +52.1 [+6.8, +107.3] |
| 2023 (S2, check) | 112 | 914 / 10016 | +0.128 [+0.049, +0.251] | -0.088 [-0.171, -0.022] | -0.055 [-0.130, +0.042] | +56.7 [+26.1, +105.8] | -1.2 [-27.0, +21.3] | +11.5 [-31.6, +58.7] |
| 2024 (S3, final, read once) | 113 | 561 / 10202 | +0.169 [+0.072, +0.274] | -0.060 [-0.186, +0.077] | -0.108 [-0.203, +0.002] | +75.9 [+46.3, +100.0] | +25.0 [-31.0, +101.5] | -83.0 [-193.6, +2.8] |

Placebo (heaviness of the same price level 900 s before the state time):

| slice | n heavy / n empty (placebo) | stall share | reject share | held share | dwell s | cross 60 s bp | cross 300 s bp |
|---|---|---|---|---|---|---|---|
| 2020-22 (S1, develop) | 823 / 30238 | +0.208 [+0.127, +0.285] | -0.206 [-0.268, -0.127] | +0.033 [-0.066, +0.121] | +79.0 [+56.3, +98.9] | -8.0 [-40.0, +15.8] | +66.7 [+22.3, +117.9] |
| 2023 (S2, check) | 596 / 17185 | +0.148 [+0.060, +0.279] | -0.065 [-0.172, +0.047] | -0.113 [-0.220, +0.032] | +63.7 [+30.2, +114.5] | -21.6 [-45.3, +9.1] | -23.7 [-82.0, +32.3] |
| 2024 (S3, final, read once) | 410 / 15933 | +0.196 [+0.054, +0.333] | -0.027 [-0.149, +0.113] | -0.152 [-0.257, -0.019] | +78.0 [+42.4, +109.4] | +6.8 [-40.1, +103.9] | -69.0 [-181.2, +25.6] |

With an extra activity stratum (D1c):

| slice | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |
|---|---|---|---|---|---|
| 2020-22 (S1, develop) | +0.124 [+0.045, +0.195] | -0.184 [-0.244, -0.105] | +0.092 [+0.008, +0.164] | +3.5 [-24.6, +31.0] | +66.3 [+9.3, +127.6] |
| 2023 (S2, check) | +0.129 [+0.048, +0.257] | -0.094 [-0.168, -0.010] | -0.036 [-0.146, +0.045] | -5.8 [-29.8, +14.6] | +7.4 [-36.0, +46.3] |
| 2024 (S3, final, read once) | +0.141 [+0.029, +0.246] | -0.061 [-0.184, +0.079] | -0.090 [-0.211, +0.021] | +23.5 [-29.2, +97.5] | -31.8 [-128.0, +37.7] |

Ticker-equal-weighted (D1e; tickers with at least 10 heavy and 10 empty contacts, mean of per-ticker differences, bootstrap over tickers):

| slice | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |
|---|---|---|---|---|---|
| 2020-22 (S1, develop) | 0.06487 [-0.03082, 0.1614] | -0.153 [-0.2485, -0.0558] | 0.1267 [0.009797, 0.2314] | -3.032 [-30.56, 27.44] | 77.33 [8.724, 158.8] |
| 2023 (S2, check) | 0.1601 [0.06206, 0.2651] | 0.009365 [-0.06836, 0.09644] | -0.1459 [-0.2551, -0.03718] | 14.91 [-8.948, 43.15] | 30.96 [-29.89, 85.85] |
| 2024 (S3, final, read once) | 0.1349 [-0.00492, 0.2824] | -0.06719 [-0.2222, 0.09868] | -0.03304 [-0.1746, 0.1242] | 54.79 [-38.23, 164.3] | -8.573 [-102.6, 71.49] |

### D1d 2 x 2: is the effect carried by what rests there NOW, or by the level having been heavy before? (raw cell means, no matching; ticker-clustered intervals are in D1/D1c)
| cell | n | events | tickers | held | reject | stall | dwell s | cross 60 s bp | cross 300 s bp | median act_rel |
|---|---|---|---|---|---|---|---|---|---|---|
| heavy now, heavy then | 456 | 51 | 49 | 51.5% | 20.6% | 25.7% | 147 | -70.9 | 33.3 | 0.28 |
| heavy now, not heavy then | 136 | 25 | 24 | 45.6% | 25.7% | 27.2% | 153 | -31.7 | 2.8 | 0.37 |
| not heavy now (occupied or empty), heavy then | 367 | 42 | 41 | 50.7% | 18.3% | 30.8% | 154 | -42.5 | 6.2 | 0.46 |
| empty now, empty then | 17950 | 154 | 146 | 47.5% | 42.3% | 2.6% | 42 | -36.0 | -30.9 | 0.97 |

### D1d 2 x 2: is the effect carried by what rests there NOW, or by the level having been heavy before? (raw cell means, no matching; ticker-clustered intervals are in D1/D1c)
| cell | n | events | tickers | held | reject | stall | dwell s | cross 60 s bp | cross 300 s bp | median act_rel |
|---|---|---|---|---|---|---|---|---|---|---|
| heavy now, heavy then | 502 | 38 | 38 | 31.9% | 36.9% | 19.9% | 119 | -78.2 | -63.1 | 0.23 |
| heavy now, not heavy then | 106 | 19 | 19 | 41.5% | 33.0% | 25.5% | 143 | -34.5 | -18.9 | 0.32 |
| not heavy now (occupied or empty), heavy then | 94 | 26 | 26 | 51.1% | 37.2% | 11.7% | 119 | -80.3 | -106.8 | 0.42 |
| empty now, empty then | 9579 | 100 | 98 | 44.1% | 45.5% | 1.7% | 39 | -53.7 | -48.0 | 0.97 |

### D1d 2 x 2: is the effect carried by what rests there NOW, or by the level having been heavy before? (raw cell means, no matching; ticker-clustered intervals are in D1/D1c)
| cell | n | events | tickers | held | reject | stall | dwell s | cross 60 s bp | cross 300 s bp | median act_rel |
|---|---|---|---|---|---|---|---|---|---|---|
| heavy now, heavy then | 293 | 38 | 37 | 24.6% | 48.1% | 24.2% | 142 | -49.5 | -133.0 | 0.20 |
| heavy now, not heavy then | 142 | 22 | 21 | 37.3% | 28.2% | 23.2% | 122 | 10.4 | -17.9 | 0.27 |
| not heavy now (occupied or empty), heavy then | 117 | 23 | 22 | 40.2% | 30.8% | 25.6% | 141 | -2.5 | -29.8 | 0.36 |
| empty now, empty then | 9784 | 100 | 95 | 45.2% | 46.1% | 2.0% | 42 | -50.9 | -31.0 | 0.98 |

### D2 null-parameter sweep: heavy threshold on H1 (heavy = H1 >= tau, vs empty), same strata

| tau | n heavy | d held share | d reject share | d stall share | d cross 60 s bp | d dwell s |
|---|---|---|---|---|---|---|
| 0.25 | 3229 | 0.05914 [0.007778, 0.1008] | -0.1105 [-0.1491, -0.05689] | 0.09447 [0.05813, 0.1293] | 8.912 [-5.738, 29.83] | 50.5 [38.25, 61.07] |
| 0.5 | 1732 | 0.04192 [-0.02466, 0.09865] | -0.134 [-0.1864, -0.07165] | 0.1347 [0.07597, 0.1944] | -3.173 [-20.57, 19.77] | 62.67 [44.61, 77.71] |
| 1.0 | 913 | 0.06905 [-0.02046, 0.1404] | -0.1789 [-0.2422, -0.09329] | 0.1527 [0.07424, 0.2319] | -12.25 [-44.27, 16.54] | 71.31 [46.36, 90.86] |
| 2.0 | 605 | 0.04282 [-0.09998, 0.1384] | -0.1853 [-0.2589, -0.08801] | 0.1779 [0.07403, 0.293] | -34.02 [-75.38, -2.231] | 81.54 [54.09, 105.2] |
| 4.0 | 410 | 0.0283 [-0.1275, 0.1364] | -0.178 [-0.2854, -0.05118] | 0.2028 [0.09871, 0.3327] | -45.76 [-101.7, -4.58] | 86.98 [58.38, 112.1] |
| 8.0 | 272 | 0.1006 [-0.1577, 0.26] | -0.174 [-0.3097, 0.004601] | 0.1342 [0.01604, 0.3103] | -56.06 [-145.7, 4.465] | 73.35 [42.6, 104.4] |

### D2 null-parameter sweep: heavy threshold on H1 (heavy = H1 >= tau, vs empty), same strata

| tau | n heavy | d held share | d reject share | d stall share | d cross 60 s bp | d dwell s |
|---|---|---|---|---|---|---|
| 0.25 | 2226 | -0.005939 [-0.06743, 0.06158] | -0.07783 [-0.1317, -0.01715] | 0.09424 [0.04934, 0.1503] | 13.41 [-1.007, 28.24] | 46.15 [27.4, 68.06] |
| 0.5 | 1415 | -0.03131 [-0.1066, 0.05341] | -0.0718 [-0.144, 0.009121] | 0.1122 [0.05465, 0.2021] | 4.396 [-18.64, 25.27] | 52.79 [30.77, 84.75] |
| 1.0 | 914 | -0.05468 [-0.1285, 0.03733] | -0.08783 [-0.1704, -0.02022] | 0.1276 [0.04967, 0.2507] | -1.231 [-26.47, 21.52] | 56.65 [27.8, 104.1] |
| 2.0 | 655 | -0.06596 [-0.1574, 0.0515] | -0.07232 [-0.1631, 0.005719] | 0.08874 [0.01838, 0.244] | -3.754 [-42.16, 22.71] | 43.33 [15.35, 108.8] |
| 4.0 | 520 | -0.06342 [-0.1561, 0.1012] | -0.08322 [-0.2119, -0.0109] | 0.06549 [0.00357, 0.26] | -4.513 [-59.36, 25.21] | 29.12 [4.179, 115.1] |
| 8.0 | 486 | -0.07776 [-0.1872, 0.09676] | -0.07041 [-0.2051, -0.0022] | 0.05686 [-0.004766, 0.2555] | -4.745 [-67.87, 31.02] | 26.92 [1.625, 125.1] |

### D2 null-parameter sweep: heavy threshold on H1 (heavy = H1 >= tau, vs empty), same strata

| tau | n heavy | d held share | d reject share | d stall share | d cross 60 s bp | d dwell s |
|---|---|---|---|---|---|---|
| 0.25 | 1964 | -0.05311 [-0.1103, 0.006906] | -0.03883 [-0.1054, 0.02951] | 0.1191 [0.07087, 0.1799] | 36.83 [-13.29, 123.7] | 59.06 [40.59, 77.57] |
| 0.5 | 1040 | -0.1118 [-0.1792, -0.04001] | -0.01584 [-0.1039, 0.07753] | 0.1316 [0.06822, 0.2072] | 29.29 [-19.78, 105.2] | 61.48 [41.37, 83.25] |
| 1.0 | 561 | -0.1078 [-0.1996, -0.003115] | -0.06007 [-0.1887, 0.06535] | 0.1693 [0.07922, 0.2789] | 24.97 [-27.88, 96.28] | 75.89 [48.48, 103] |
| 2.0 | 339 | -0.1227 [-0.2643, 0.006086] | -0.005026 [-0.1372, 0.1485] | 0.1559 [0.05281, 0.2824] | 37.1 [-39.7, 150.9] | 74.06 [48.12, 103] |
| 4.0 | 192 | -0.1687 [-0.3357, -0.01549] | -0.04374 [-0.2216, 0.1571] | 0.2589 [0.08839, 0.4743] | 10.36 [-45.04, 73.44] | 107.3 [64.46, 150] |
| 8.0 | 163 | -0.1454 [-0.3362, 0.04148] | -0.03245 [-0.2355, 0.1872] | 0.2251 [0.0476, 0.4544] | 14.58 [-49.4, 94.86] | 98.65 [50.01, 150] |

### D3 blindness: heaviness permuted across samples within strata (500 permutations), heavy (H1 >= 1) minus empty

| outcome | observed diff | permuted mean | permuted sd | two-sided p (permutation, within strata; rows are dependent so read as a ranking of effect vs shuffle) |
|---|---|---|---|---|
| p_held | 0.06905 | -0.0003466 | 0.0184 | 0.002 |
| p_reject | -0.1789 | -3.426e-05 | 0.01846 | 0.002 |
| p_stall | 0.1527 | 0.0004341 | 0.0107 | 0.002 |
| yx60_bp | -12.25 | -0.03323 | 6.651 | 0.046 |

### D3 blindness: heaviness permuted across samples within strata (500 permutations), heavy (H1 >= 1) minus empty

| outcome | observed diff | permuted mean | permuted sd | two-sided p (permutation, within strata; rows are dependent so read as a ranking of effect vs shuffle) |
|---|---|---|---|---|
| p_held | -0.1078 | -0.001235 | 0.02241 | 0.002 |
| p_reject | -0.06007 | 0.0003401 | 0.02233 | 0.008 |
| p_stall | 0.1693 | 0.0003606 | 0.01271 | 0.002 |
| yx60_bp | 24.97 | -0.7378 | 9.495 | 0.018 |

### D4 positive controls

- (a) Spearman between resting $ at the level at the state time and Nasdaq print $ executed at that exact price in the 60 s after contact: occupied levels rho = 0.433 (n = 31746); all levels incl. empty rho = 0.640 (n = 50461). Expected positive.
- (b) Spearman between H1 and the time from contact to break, among breaks: all levels rho = 0.169 (n = 28230); occupied only rho = 0.204 (n = 17942). Expected positive (a heavier level takes longer to go through).

- Random-entry zero point: the forward cross return from a contact at an EMPTY level (n = 18715): mean 10 s -37.8 bp, 60 s -37.0 bp, 300 s -31.7 bp (the quoted spread is crossed both ways; fees and impact are NOT in these figures, and the 71 bp stack of record is a separate, larger reading).

### D4 positive controls

- (a) Spearman between resting $ at the level at the state time and Nasdaq print $ executed at that exact price in the 60 s after contact: occupied levels rho = 0.360 (n = 19017); all levels incl. empty rho = 0.602 (n = 29033). Expected positive.
- (b) Spearman between H1 and the time from contact to break, among breaks: all levels rho = 0.154 (n = 15747); occupied only rho = 0.180 (n = 10429). Expected positive (a heavier level takes longer to go through).

- Random-entry zero point: the forward cross return from a contact at an EMPTY level (n = 10016): mean 10 s -57.7 bp, 60 s -53.0 bp, 300 s -46.8 bp (the quoted spread is crossed both ways; fees and impact are NOT in these figures, and the 71 bp stack of record is a separate, larger reading).

### D4 positive controls

- (a) Spearman between resting $ at the level at the state time and Nasdaq print $ executed at that exact price in the 60 s after contact: occupied levels rho = 0.406 (n = 18042); all levels incl. empty rho = 0.618 (n = 28244). Expected positive.
- (b) Spearman between H1 and the time from contact to break, among breaks: all levels rho = 0.188 (n = 14595); occupied only rho = 0.248 (n = 9295). Expected positive (a heavier level takes longer to go through).

- Random-entry zero point: the forward cross return from a contact at an EMPTY level (n = 10202): mean 10 s -53.4 bp, 60 s -50.8 bp, 300 s -30.8 bp (the quoted spread is crossed both ways; fees and impact are NOT in these figures, and the 71 bp stack of record is a separate, larger reading).


First-seen tickers (D38 repeat), matched difference, 2020-22 and 2024:

First-seen tickers only (n heavy 352, n empty 4168):

| outcome | diff |
|---|---|
| p_held | 0.09029 [-0.1257, 0.3285] |
| p_reject | -0.1306 [-0.2546, 0.07712] |
| p_stall | 0.07176 [-0.1135, 0.2107] |
| p_break | 0.05889 [-0.1566, 0.3076] |
| t_res_s | 53.14 [5.331, 82.67] |
| yx10_bp | 20.7 [-15.91, 43.24] |
| yx60_bp | 50.81 [-22.51, 101.6] |
| yx300_bp | 92.54 [-37.02, 182.8] |

First-seen tickers only (n heavy 116, n empty 1310):

| outcome | diff |
|---|---|
| p_held | -0.05457 [-0.2318, 0.2607] |
| p_reject | -0.02735 [-0.2651, 0.2362] |
| p_stall | 0.06338 [-0.07003, 0.1086] |
| p_break | -0.03603 [-0.301, 0.2256] |
| t_res_s | 65.65 [21.94, 80.36] |
| yx10_bp | 9.147 [-7.396, 37.19] |
| yx60_bp | 143.2 [-3.987, 580.9] |
| yx300_bp | -148.1 [-601.8, 25.73] |

### 6.4 Anatomy after contact, path and arrival (charts `03`, `06`, `07`)

### B-absorb. Does contact execute against the level on Nasdaq, or does the size leave without prints? (occupied ask levels, primary sample; Nasdaq prints at the exact price; 'cut without print' = decrease of the level's size in +/-10 s around contact minus Nasdaq print shares at that price in the same window)
| group | n | tickers | any Nasdaq print at P within 10 s | within 60 s | Nasdaq shares at P in 60 s >= half of resting | size cut to < half by cancels/moves (no print) within +/-10 s |
|---|---|---|---|---|---|---|
| heavy H1>=1 | 913 | 84 | 16.2% | 37.7% | 26.2% | 41.8% |
| light 0<H1<1 | 30833 | 147 | 46.5% | 70.9% | 58.0% | 56.1% |

### B-absorb. Does contact execute against the level on Nasdaq, or does the size leave without prints? (occupied ask levels, primary sample; Nasdaq prints at the exact price; 'cut without print' = decrease of the level's size in +/-10 s around contact minus Nasdaq print shares at that price in the same window)
| group | n | tickers | any Nasdaq print at P within 10 s | within 60 s | Nasdaq shares at P in 60 s >= half of resting | size cut to < half by cancels/moves (no print) within +/-10 s |
|---|---|---|---|---|---|---|
| heavy H1>=1 | 914 | 58 | 43.9% | 60.4% | 46.5% | 25.6% |
| light 0<H1<1 | 18103 | 97 | 46.9% | 70.6% | 58.1% | 54.2% |

### B-absorb. Does contact execute against the level on Nasdaq, or does the size leave without prints? (occupied ask levels, primary sample; Nasdaq prints at the exact price; 'cut without print' = decrease of the level's size in +/-10 s around contact minus Nasdaq print shares at that price in the same window)
| group | n | tickers | any Nasdaq print at P within 10 s | within 60 s | Nasdaq shares at P in 60 s >= half of resting | size cut to < half by cancels/moves (no print) within +/-10 s |
|---|---|---|---|---|---|---|
| heavy H1>=1 | 561 | 50 | 23.5% | 48.1% | 31.6% | 23.2% |
| light 0<H1<1 | 17481 | 100 | 43.8% | 68.0% | 55.9% | 54.0% |

### B-post. After a held break (median [IQR]); follow-through = signed log mid(t_break + h) minus contact, in u
| group | n held breaks | events | tickers | ft10 u | ft60 u | ft300 u | ft60 bp | retest | air pocket (ask $ in (P, P e^u] / 60 s $) | distance to next heavy level, u (n with one) |
|---|---|---|---|---|---|---|---|---|---|---|
| empty | 8890 | 149 | 141 | 0.774 [0.575, 1.13] | 0.83 [0.277, 1.61] | 0.962 [-0.306, 2.53] | 61.6 [16.4, 137] | 33.3% | 0.0135 [0.00117, 0.0414] | 2.24 (317) |
| light | 15731 | 153 | 145 | 0.752 [0.641, 1.05] | 0.881 [0.329, 1.48] | 0.957 [-0.273, 2.27] | 65.3 [20.3, 132] | 29.9% | 0.0302 [0.00719, 0.0877] | 1.97 (1045) |
| heavy | 480 | 59 | 55 | 0.822 [0.657, 1.14] | 0.982 [0.494, 1.63] | 1.48 [0.328, 2.59] | 85.7 [39.1, 198] | 13.3% | 0.0661 [0, 0.452] | 1.29 (208) |

### B-post. After a held break (median [IQR]); follow-through = signed log mid(t_break + h) minus contact, in u
| group | n held breaks | events | tickers | ft10 u | ft60 u | ft300 u | ft60 bp | retest | air pocket (ask $ in (P, P e^u] / 60 s $) | distance to next heavy level, u (n with one) |
|---|---|---|---|---|---|---|---|---|---|---|
| empty | 4460 | 93 | 91 | 0.775 [0.573, 1.14] | 0.857 [0.303, 1.55] | 0.892 [-0.386, 2.31] | 77.3 [19.2, 184] | 32.5% | 0.00935 [0.000561, 0.0301] | 0.21 (222) |
| light | 8922 | 92 | 90 | 0.814 [0.64, 1.15] | 0.829 [0.327, 1.51] | 0.828 [-0.333, 2.33] | 62.3 [18.1, 146] | 29.5% | 0.0226 [0.00401, 0.0778] | 2.00 (350) |
| heavy | 349 | 41 | 41 | 0.828 [0.661, 1.16] | 1.13 [0.653, 1.89] | 1.13 [-0.163, 2.13] | 110 [59.5, 249] | 21.5% | 0.0524 [0.00734, 0.241] | 0.22 (157) |

### B-post. After a held break (median [IQR]); follow-through = signed log mid(t_break + h) minus contact, in u
| group | n held breaks | events | tickers | ft10 u | ft60 u | ft300 u | ft60 bp | retest | air pocket (ask $ in (P, P e^u] / 60 s $) | distance to next heavy level, u (n with one) |
|---|---|---|---|---|---|---|---|---|---|---|
| empty | 4620 | 93 | 89 | 0.742 [0.571, 1.06] | 0.808 [0.259, 1.53] | 0.798 [-0.405, 2.35] | 78 [22.4, 161] | 34.6% | 0.0103 [0.000671, 0.0354] | 2.15 (174) |
| light | 8193 | 97 | 93 | 0.711 [0.634, 1.01] | 0.805 [0.325, 1.44] | 0.699 [-0.33, 2.09] | 63 [19.5, 144] | 32.0% | 0.0259 [0.00484, 0.0892] | 2.27 (515) |
| heavy | 181 | 30 | 30 | 0.814 [0.657, 1.31] | 0.975 [0.653, 1.4] | 0.651 [0.266, 1.65] | 89.8 [43.4, 205] | 17.1% | 0.0212 [0, 0.244] | 0.66 (31) |

### B-path. The resting ask size lying between the touch and the level at designation: does a thin path make the level easier to reach? (all samples, ask side)
| design distance | resting USD between touch and level / 60 s USD | n | events | tickers | P(reach within 600 s) |
|---|---|---|---|---|---|
| 0.5-1u | none | 5529 | 165 | 156 | 75.9% [73.1, 78.5] |
| 0.5-1u | (0,.1] | 23058 | 162 | 153 | 75.0% [73.0, 76.7] |
| 0.5-1u | (.1,.5] | 6972 | 164 | 155 | 62.6% [59.5, 65.8] |
| 0.5-1u | (.5,2] | 2944 | 160 | 151 | 57.2% [52.9, 61.5] |
| 0.5-1u | >2 | 2179 | 143 | 136 | 47.5% [41.6, 53.8] |
| 1-2u | none | 10703 | 161 | 153 | 62.9% [59.7, 65.8] |
| 1-2u | (0,.1] | 45592 | 168 | 159 | 60.5% [58.5, 62.4] |
| 1-2u | (.1,.5] | 28665 | 172 | 163 | 52.3% [49.8, 54.9] |
| 1-2u | (.5,2] | 12676 | 169 | 160 | 42.9% [39.6, 46.6] |
| 1-2u | >2 | 10391 | 166 | 158 | 32.8% [29.1, 36.9] |
| 2-3u | none | 9266 | 151 | 144 | 49.2% [45.2, 52.7] |
| 2-3u | (0,.1] | 34766 | 169 | 160 | 44.7% [42.7, 46.8] |
| 2-3u | (.1,.5] | 42123 | 172 | 163 | 39.8% [37.7, 42.0] |
| 2-3u | (.5,2] | 21991 | 172 | 163 | 31.8% [28.9, 35.1] |
| 2-3u | >2 | 20739 | 170 | 162 | 21.6% [18.7, 24.9] |

### B-path. The resting ask size lying between the touch and the level at designation: does a thin path make the level easier to reach? (all samples, ask side)
| design distance | resting USD between touch and level / 60 s USD | n | events | tickers | P(reach within 600 s) |
|---|---|---|---|---|---|
| 0.5-1u | none | 3833 | 110 | 104 | 73.6% [70.0, 77.0] |
| 0.5-1u | (0,.1] | 13558 | 106 | 100 | 73.8% [70.8, 76.3] |
| 0.5-1u | (.1,.5] | 4449 | 107 | 101 | 59.6% [54.1, 65.4] |
| 0.5-1u | (.5,2] | 2107 | 104 | 99 | 46.3% [38.8, 54.6] |
| 0.5-1u | >2 | 1812 | 96 | 92 | 33.3% [24.0, 44.3] |
| 1-2u | none | 7261 | 107 | 101 | 62.2% [59.2, 65.0] |
| 1-2u | (0,.1] | 27966 | 113 | 107 | 59.3% [56.6, 61.6] |
| 1-2u | (.1,.5] | 16065 | 113 | 107 | 48.5% [44.6, 52.0] |
| 1-2u | (.5,2] | 8446 | 113 | 107 | 37.6% [32.7, 42.6] |
| 1-2u | >2 | 8200 | 112 | 106 | 25.4% [20.8, 31.5] |
| 2-3u | none | 6385 | 96 | 91 | 49.5% [45.7, 53.0] |
| 2-3u | (0,.1] | 23695 | 113 | 107 | 43.0% [40.4, 45.3] |
| 2-3u | (.1,.5] | 23605 | 113 | 107 | 36.6% [33.7, 39.1] |
| 2-3u | (.5,2] | 14208 | 113 | 107 | 27.7% [24.4, 31.2] |
| 2-3u | >2 | 15259 | 112 | 106 | 18.3% [14.9, 22.5] |

### B-bid. Bid-side levels crossed downward (description only; no trade is simulated; follow-through in u of the mid moving away from the level)
| H1 | n | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | held ft60 u |
|---|---|---|---|---|---|---|---|---|
| empty | 24592 | 153 | 145 | 44.0% [42.1, 46.1] | 6.2% [5.4, 7.0] | 47.2% [45.5, 48.9] | 2.6% [2.0, 3.4] | 0.91 [0.85, 0.98] |
| (0,.1] | 16402 | 148 | 140 | 44.9% [43.0, 47.0] | 6.7% [5.8, 7.6] | 45.6% [43.6, 47.5] | 2.8% [2.0, 3.9] | 0.91 [0.85, 0.98] |
| (.1,.5] | 4035 | 140 | 132 | 47.3% [43.8, 50.7] | 3.6% [2.4, 5.0] | 41.9% [37.6, 45.5] | 7.2% [4.6, 10.3] | 1.11 [0.94, 1.40] |
| (.5,1] | 643 | 91 | 86 | 44.2% [36.1, 53.1] | 1.9% [0.0, 5.6] | 39.0% [30.2, 46.7] | 14.9% [8.2, 22.6] | 1.05 [0.83, 1.30] |
| (1,2] | 284 | 46 | 44 | 42.6% [27.2, 61.2] | 0.0% [0.0, 0.0] | 38.4% [25.0, 51.9] | 19.0% [9.4, 28.4] | 1.05 [0.73, 1.32] |
| (2,5] | 164 | 50 | 49 | 43.9% [29.3, 57.3] | 0.0% [0.0, 0.0] | 40.9% [28.5, 55.1] | 15.2% [6.9, 25.7] | 1.13 [0.75, 1.64] |
| >5 | 352 | 46 | 45 | 29.3% [17.1, 43.8] | 4.3% [0.0, 9.9] | 30.1% [17.9, 43.8] | 36.4% [19.2, 52.3] | 1.07 [0.82, 1.27] |


Bid side matched difference heavy (H1 >= 1) minus empty: n heavy 800, n empty 24592: p_held -0.074 [-0.169, 0.0282], p_reject -0.0944 [-0.18, -0.00886], p_stall 0.203 [0.114, 0.291]

### B-bid. Bid-side levels crossed downward (description only; no trade is simulated; follow-through in u of the mid moving away from the level)
| H1 | n | events | tickers | BREAK_HELD | BREAK_FAILED | REJECT | STALL | held ft60 u |
|---|---|---|---|---|---|---|---|---|
| empty | 12605 | 100 | 95 | 39.6% [37.2, 42.3] | 7.2% [6.0, 8.4] | 50.0% [47.3, 52.4] | 3.2% [2.2, 4.6] | 0.92 [0.81, 1.04] |
| (0,.1] | 9563 | 95 | 90 | 43.6% [41.0, 46.6] | 7.0% [5.8, 8.1] | 45.7% [42.7, 48.5] | 3.8% [2.5, 5.4] | 0.95 [0.85, 1.06] |
| (.1,.5] | 2309 | 85 | 81 | 40.5% [36.5, 44.4] | 3.6% [2.2, 5.2] | 44.9% [40.4, 49.3] | 11.0% [7.0, 15.6] | 0.91 [0.75, 1.06] |
| (.5,1] | 569 | 60 | 58 | 36.7% [28.8, 47.0] | 2.1% [0.4, 4.9] | 44.8% [34.5, 53.9] | 16.3% [9.0, 23.5] | 0.85 [0.59, 1.11] |
| (1,2] | 205 | 34 | 34 | 35.6% [20.9, 52.5] | 1.5% [0.0, 4.9] | 32.7% [18.9, 49.6] | 30.2% [10.1, 49.6] | 1.22 [0.66, 1.99] |
| (2,5] | 158 | 30 | 30 | 29.1% [11.6, 53.3] | 0.0% [0.0, 0.0] | 34.2% [17.3, 49.1] | 36.7% [19.4, 58.5] | 1.66 [0.81, 2.17] |
| >5 | 142 | 28 | 28 | 20.4% [7.7, 35.7] | 3.5% [0.0, 7.4] | 33.8% [18.7, 49.5] | 42.3% [19.8, 64.6] | 0.82 [0.51, 1.13] |


Bid side matched difference heavy (H1 >= 1) minus empty: n heavy 505, n empty 12605: p_held -0.095 [-0.217, 0.025], p_reject -0.17 [-0.253, -0.079], p_stall 0.308 [0.19, 0.41]


### 6.5 What goes with break vs reject (descriptive logistic; C-bins in `tables_s12.md`)

## C. What goes with break vs reject? (descriptive logistic, pre-named terms; resolved ask contacts, BREAK (held or failed) = 1, REJECT = 0; stall excluded)

n = 48008 resolved contacts (break share 58.5%), 151 tickers; rows with a missing term dropped (231). Baselines: phase mid, bucket 3-10. Descriptive: no selection of terms, no out-of-sample claim.

| term | coef (per sd for continuous) | 95% ticker-clustered |
|---|---|---|
| log1p_H1 | 0.027 | [-0.046, 0.083] |
| orders>=3 | -0.041 | [-0.125, 0.032] |
| round | 0.181 | [0.011, 0.283] |
| at_or_above_day_high | 0.221 | [0.069, 0.393] |
| approach30_u | -0.050 | [-0.108, 0.009] |
| log_tir | 0.063 | [-0.001, 0.121] |
| log1p_support_x | 0.127 | [0.064, 0.197] |
| log1p_beyond_x | 0.009 | [-0.046, 0.068] |
| d_u | -0.056 | [-0.091, -0.024] |
| phase_open | 0.300 | [0.153, 0.421] |
| phase_pre | -0.132 | [-0.367, 0.041] |
| bucket_lt1 | 0.670 | [0.390, 0.982] |
| bucket_1to3 | 0.088 | [-0.059, 0.280] |
| bucket_10to50 | 0.027 | [-0.138, 0.190] |
| bucket_ge50 | 0.005 | [-0.452, 0.171] |

## C. What goes with break vs reject? (descriptive logistic, pre-named terms; resolved ask contacts, BREAK (held or failed) = 1, REJECT = 0; stall excluded)

n = 27269 resolved contacts (break share 56.3%), 100 tickers; rows with a missing term dropped (811). Baselines: phase mid, bucket 3-10. Descriptive: no selection of terms, no out-of-sample claim.

| term | coef (per sd for continuous) | 95% ticker-clustered |
|---|---|---|
| log1p_H1 | 0.019 | [-0.090, 0.091] |
| orders>=3 | -0.069 | [-0.175, 0.029] |
| round | 0.132 | [-0.058, 0.405] |
| at_or_above_day_high | 0.104 | [-0.067, 0.292] |
| approach30_u | -0.019 | [-0.085, 0.041] |
| log_tir | -0.000 | [-0.053, 0.069] |
| log1p_support_x | 0.108 | [0.022, 0.214] |
| log1p_beyond_x | -0.047 | [-0.140, 0.011] |
| d_u | -0.043 | [-0.089, 0.004] |
| phase_open | 0.190 | [-0.025, 0.432] |
| phase_pre | 0.196 | [0.041, 0.391] |
| bucket_lt1 | 0.417 | [0.159, 0.697] |
| bucket_1to3 | -0.033 | [-0.243, 0.159] |
| bucket_10to50 | -0.057 | [-0.242, 0.115] |
| bucket_ge50 | -0.017 | [-0.202, 0.072] |

## C. What goes with break vs reject? (descriptive logistic, pre-named terms; resolved ask contacts, BREAK (held or failed) = 1, REJECT = 0; stall excluded)

n = 26831 resolved contacts (break share 54.3%), 99 tickers; rows with a missing term dropped (88). Baselines: phase mid, bucket 3-10. Descriptive: no selection of terms, no out-of-sample claim.

| term | coef (per sd for continuous) | 95% ticker-clustered |
|---|---|---|
| log1p_H1 | -0.056 | [-0.149, 0.012] |
| orders>=3 | -0.061 | [-0.190, 0.038] |
| round | -0.081 | [-0.241, 0.112] |
| at_or_above_day_high | 0.083 | [-0.098, 0.258] |
| approach30_u | -0.056 | [-0.127, 0.012] |
| log_tir | 0.027 | [-0.056, 0.087] |
| log1p_support_x | 0.048 | [-0.060, 0.156] |
| log1p_beyond_x | 0.018 | [-0.108, 0.118] |
| d_u | -0.054 | [-0.100, -0.017] |
| phase_open | 0.267 | [0.096, 0.469] |
| phase_pre | 0.196 | [-0.054, 0.467] |
| bucket_lt1 | 0.178 | [-0.241, 0.363] |
| bucket_1to3 | -0.035 | [-0.232, 0.191] |
| bucket_10to50 | 0.003 | [-0.172, 0.197] |
| bucket_ge50 | -0.235 | [-1.359, -0.019] |


## 7. Every configuration tried

- Latency of the book state: 0, 0.5 (primary), 2 s. Heaviness: H1 (primary, thresholds 0.25, 0.5, 1, 2, 4, 8), H1 +/- 1 tick, H2, H2b, H3, order count, round, day high, H7 absolute dollars, H1 within activity terciles. Samples: all frame levels, random frame only, first-seen tickers only, ask side, bid side. Controls: matched (phase x bucket x distance), activity-matched, ticker-equal-weighted, placebo (900 s earlier), the 2 x 2, permutation (500), positive controls (a), (b). Slices: 2020-22, 2023, 2024, pooled 2020-23. Two outcome-definition revisions before any outcome table (section 5). Nothing was selected as best.
- The pooled 2020-23 read (`tables_s12.md`, `charts/s12`) is shown for the charts; the per-slice tables are the evidence.

## 8. Limitations

- **One venue.** Nasdaq is about a quarter of consolidated prints; heaviness elsewhere is invisible, and "empty" is empty on Nasdaq only. Hidden, pegged and reserve orders are invisible. Queue position is unknown. Order age was not available (skipped).
- **Clocks.** The log carries exchange timestamps in receive order; a running maximum is used (conservative). The tape is the SIP clock. Contact and resolution are on a 1-second lattice, so sub-second structure (fast pulls, one-second sweeps) is not measured.
- **Selection on the sample.** Spread <= 1 u, Nasdaq mid within 1% of the consolidated mid, and the Nasdaq touch not beyond the level remove a large share of contacts (S0 tables); results are conditional on tight-spread, Nasdaq-at-touch moments. The archive itself keeps only selected events (D4 A13); this is sensitivity, not counterfactual re-selection.
- **Dependence and weighting.** Samples overlap in time and are dominated by active names; the ticker bootstrap handles dependence between samples of one ticker but the pooled point estimates weight active tickers more (the ticker-equal table is the check). Peaks oversample heavy levels (random-frame-only table provided). Within-strata permutation p-values treat rows as exchangeable; they rank the observed effect against shuffled heaviness and are not a test of independent trades.
- **The heaviness measure is relative to flow.** H1 shares a denominator with the placebo and partly selects quiet minutes (section 0, item 3).
- **Vol unit.** u is a trailing 300 s realised volatility at designation; a regime change inside the 10-minute arrival window is not modelled.
- **Costs.** Forward cross returns include only the quoted spread; fees, impact, depth and queue are absent; the 71 bp / 2.5 cent stack of record is a different, larger reading.
- **Loaded events.** 3 of 175 S1 events could not be loaded by the Terminal's tape reader.
- **Post-hoc additions** (section 5, item 3) were prompted by the S1 dev read; S2 and S3 were read with the same code.

## 9. What this does NOT show

- It does not show that a large resting order *causes* anything; the placebo reproduces the main difference.
- It does not show a directional edge at heavy levels: break vs reject, the held share and the forward cross returns have no stable sign across slices.
- It does not measure iceberg or hidden liquidity, other venues' walls, queue priority, spoofing intent, or age.
- It does not test a trading rule, a stop or a target, and does not simulate fills of resting orders.
- It says nothing about the short side (bid levels are described only) or about 2025.
- It does not show that the stall difference is "liquidity absorbing flow"; absolute resting size shows the opposite gradient.

## 10. Chart contract and index

| # | File (`charts/<tag>/`) | Question | Encoding | n shown | Looks like this if wrong |
|---|---|---|---|---|---|
| 01 | `01_class_shares_by_H1.html` | Does the resolution mix change with heaviness? | stacked class shares by H1 bin, CI whiskers on held and reject | n per bin on the axis | identical stacks |
| 02 | `02_cross_return_by_H1.html` | Does the forward cross return differ by bin? | 3 stacked panels (10, 60, 300 s), box with all outliers, -71 bp line for scale | n per bin | boxes overlap, medians flat |
| 03 | `03_event_time_paths.html` | How does the mid move around contact for empty / light / heavy levels? | median, IQR bars, 5th / 95th markers at sampled offsets, no smoothing | n in legend | paths coincide |
| 04 | `04_threshold_sweep.html` | Does the heavy-minus-empty difference move monotonically with the threshold? | 3 stacked panels over tau | n heavy per tau | flat, or non-monotone noise |
| 05 | `05_permutation_null.html` | Is the observed difference outside shuffled heaviness? | histogram of 500 permutations, observed line | n in caption | observed inside the bulk |
| 06 | `06_level_size_trajectory.html` | Does resting size persist, get pulled or reload around contact? | stacked size categories by offset, light vs heavy | n in panel titles | all categories constant |
| 07 | `07_arrival_rate.html` | Does reach probability depend on heaviness at designation? | P(contact within 600 s) by H1 at designation and design distance, CI | n on hover and in the table | flat |
| 08 | `08_controls_forest.html` | Do real and placebo agree? | forest of matched differences, CI | n in caption | real equals placebo |

Every chart is a standalone Plotly HTML with one shared `plotly.min.js` per folder (offline), carries its sample, filters and config hash in a caption, uses 4 Okabe-Ito colour slots at most per chart (a colour-blind-safe set; the project's palette validator was not run, so the adjacent-pair check is not claimed), shows outliers (chart 02 opens on a zoomed range and states the out-of-view counts in the caption; every point is in the figure), and was re-rendered to PNG with kaleido (`charts/<tag>/png/`) to verify it draws. No chart uses a second y-axis. Chart 06 replaced a log-axis box plot, which cannot show a size of zero (deviation from a distribution-first encoding: stacked categories are the distribution of the size ratio in four bins; recorded here per the skill).

## 11. Implications for a long-only level-based strategy (options, not conclusions)

The stack of record is about 71 bp / 2.5 cents round trip; the forward cross returns above cross the quoted spread only and are already mostly negative.

- **Contact as an entry trigger is not supported by these measurements.** Break vs reject is about even at every heaviness; the forward cross return after contact at heavy levels is not distinguishable from that at empty levels, with unstable sign. If Cooper wants it tested as a Terminal strategy, the harness needs the level columns as indicators first (the Terminal's `feed.mbo` carries only band aggregates), and a backtest would not reopen D24 / D25.
- **Reach probability as a target-selection or fill-probability input.** The path measurement (resting ask size between the touch and a level, relative to recent traded dollars) predicts monotonically, in all three slices, whether price reaches a level in 600 s. An exit side could use it to pick targets that are actually reached or to size a resting sell's chance of filling. That is a statement about exits, which D5 says deserve at least equal budget.
- **Time structure.** Levels heavy relative to flow resolve more slowly (dwell +57 to +76 s over empty). A time stop or a re-evaluation clock keyed to that would be a measurable parameter, though the placebo says the cause may be quiet markets rather than the level.
- **Confirmation rather than contact.** Held breaks of heavy levels are retested less (13-21% against 33-35%), and follow-through after the hold is about 0.8-1.0 u at 60 s. An entry on confirmation (the +0.5 u and 10 s hold) pays the move already made; whether the remainder clears the stack is untested here (the 60 s held follow-through is a median of 62-86 bp from the contact mid, in the 2020-22 table, before the cost of buying later).
- **If the placebo question matters,** the next step could be a design that holds activity fixed more tightly (matching on traded dollars within the minute) or uses an instrument that moves the current resting size without moving history (for example levels whose size changed sharply in the last 30 s).

## 12. Reproduction

```
cd "E:/Trading Research"                                  # venv python: .venv/Scripts/python.exe
.venv/Scripts/python.exe research/databento_mbo/level_crossings/select_events.py       # frozen lists (seeded)
.venv/Scripts/python.exe -m pytest research/databento_mbo/level_crossings/test_lc_lib.py -q
.venv/Scripts/python.exe research/databento_mbo/level_crossings/run_stage.py S1 all 2   # then S2 all 2
.venv/Scripts/python.exe research/databento_mbo/level_crossings/run_tables.py s1 S1     # s2 S2 ; s12 S1,S2
.venv/Scripts/python.exe research/databento_mbo/level_crossings/freeze.py               # hashes; refuses if any 2024 row exists
LC_ALLOW_2024=1 .venv/Scripts/python.exe research/databento_mbo/level_crossings/run_stage.py S3 all 2
LC_ALLOW_2024=1 .venv/Scripts/python.exe research/databento_mbo/level_crossings/run_tables.py s3 S3
.venv/Scripts/python.exe research/databento_mbo/level_crossings/make_report.py
```

Code: `research/databento_mbo/level_crossings/{lc_lib,lc_analysis,run_stage,run_tables,select_events,freeze,make_report,test_lc_lib}.py`; patches applied during development are kept as `_patch*.py` / `_look1.py` / `_t1.py` for the record (they are scratch and not part of the reproduction). Config `config/level_crossings.json`. Artifacts `results/databento_mbo/level_crossings/artifacts/` (frozen event lists, per-event row parquet under `event_rows/`, run log, freeze manifest, tables). Charts `results/databento_mbo/level_crossings/charts/`.
