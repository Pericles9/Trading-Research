# Resting orders in the Nasdaq MBO book: fate, persistence and information content

Written 2026-12-15. Study of record: `config/resting_orders.json` (pre-specification, written before any outcome column was read). Code: `research/databento_mbo/resting_orders/`.
Outputs: `results/databento_mbo/resting_orders/{artifacts,charts}/`. Copy of this report: `results/reports/databento_mbo_resting_orders_report.md`.

**Read this first (applies to every number below).**
- **Nasdaq's book only.** Nasdaq-routed prints were 7-44% of SIP prints on the pilot days (median about 26%). A resting order here is a resting order on one venue; the other venues' orders are not in the data.
- **Provenance:** the MBO is Confirmed as delivered and only pilot-reconciled (`docs/data/databento_mbo.md`); the Nasdaq round-lot book sits outside the NBBO at 0-25% of checkpoints on some days. Handling: Q1 keeps every order; Q3 drops snapshots where the Nasdaq mid is more than 100 bp from the consolidated mid (counts in section 2).
- **Selection:** every event-day is a spine momentum event (selected on a >= 30% regular-hours move). All results are conditional on that selection (D4 Amendment A13: the rejected population is not on any table).
- **Measurement study, nothing fitted for prediction.** Every interval resamples whole tickers (D38). Q3 uses named-term regressions as partial-effect summaries only. No machine-learned scorer. No trade signing (no flow, CVD or OFI feature anywhere; the side of a resting order is the exchange-reported side of the order itself).
- **Not a strategy result.** Nothing here is a backtest, a net-of-cost return or a verdict on D24/D25.
- 2025 is sealed (D40) and was never read. The 2024 slice was read once (section 4).

## 1. Questions and pre-specified outcomes

(Full text in `config/resting_orders.json`. Scope change from the coordinator on 2026-12-15: another fork owns path dynamics through heavy levels, `research/databento_mbo/level_crossings/`; this study keeps Q1 and Q3 and only the arrival bookkeeping Q1 needs. The original Q2 (price behaviour at a level) is **not** addressed here.)

**Q1. Fate and persistence.** What predicts how long a resting order survives and how it leaves (full cancel with no fill = "pulled"; fill; replace/modify), as a function of age, size (shares, USD, relative to the last minute's traded USD, relative to own-side depth within 2%), distance from the consolidated mid (bp and in units of trailing volatility), distance from the order's own Nasdaq touch, queue position, round-price flag, and phase of the day? Does the pull hazard of LARGE orders rise as price approaches ("pull on approach")?
- Primary: per-10 s pull hazard of an alive order by age bin, relative-size bin, vol-normalised distance bin, round flag, with ticker-clustered 95% intervals and n.
- Pull on approach: large := remaining USD >= 5,000 and remaining USD / traded USD over the last 60 s >= 0.25. Hazard of large vs non-large orders by distance bin and approach state (the mid moved toward the order's price, away from it, or flat over the last 30 s), against a time-shifted placebo (distance and approach taken from the snapshot 1,800 s later).
- Fate at arrival (bookkeeping only): among orders priced more than 25 bp from the mid when added whose price later came within 25 bp, the share still resting at that moment, and how they left in the next 10 / 60 s.

**Q3. Information away from the touch.** Does the resting size / age structure of the Nasdaq book at distance d (vol-normalised bands) predict the consolidated mid's forward return, and its forward max and min excursion, over 10 / 60 / 300 s, beyond touch imbalance and the trailing 60 s return?
- Cells: side (bid, ask) x band (<0.5, 0.5-1, 1-2, 2-4, 4-8, >=8 sigma-minutes) x feature (log1p(USD / traded USD), share of band USD older than 60 s, log1p(USD-weighted mean age)) x horizon (3) x outcome (return, max excursion, min excursion) = 324 cells, each with a real pairing and a placebo pairing. All cells are reported; none is selected.

## 2. Data and event selection

| Item | Value |
|---|---|
| Source | `data/databento_mbo/raw_csv_zst/<TICKER>_<DATE>.mbo.csv.zst` (Databento XNAS.ITCH MBO; event day only, 00:00-20:00 ET) |
| Consolidated quotes / trades | the Terminal's read-only `DayStore` (SIP, `data/filtered`); consolidated mid = last valid quote (0 < bid <= ask) |
| Event list | `artifacts/event_list.json`, sha256 `795237de...033e1b`, frozen before any build. Rule: ranked sample (`sample_ranked_351c968555`), year <= 2024, raw file present, `over_ticker_cap` False, `heavy_tail` False, ordered by key (dev-v3 events first) |
| Stage 1 (code development only) | dev-v3 events of 2020-22 (25 unique event-days); read while building the code and the controls; its numbers are not used below (superseded, see Deviations) |
| Stage 2, develop: 2020-22 | first 300 listed (299 unique event-days; LYRA 2022-04-11 is listed twice in the ranked sample). 298 analysed; SNDL 2021-11-12 failed in the DayStore parquet merge (Arrow type error) and is excluded |
| Stage 3, check: 2023 | first 120 listed, 120 analysed, 112 tickers, 12 first-seen |
| Stage 4, final: 2024 | first 120 listed, 120 analysed, 112 tickers, 10 first-seen. Read once (section 4) |
| First-seen | a ticker with no earlier event in the catalog (D38). Every table is repeated on first-seen tickers only |
| Repeat tickers | up to 3 events per ticker (ticker cap); every interval resamples tickers |

**Q3 snapshot gate (10 s snapshots; the exclusion counts overlap, a snapshot can fail more than one).** Q1 keeps every order; the gate applies to Q3 only.

| slice | session | snapshots | valid for Q3 | no mid or sigma | no touch on a side | abs(Nasdaq mid - consolidated mid) > 100 bp | event-days | tickers |
|---|---|---|---|---|---|---|---|---|
| 2020-22 | regular (09:30-16:00) | 697,320 | 504,305 | 173 | 0 | 61,634 | 298 | 258 |
| 2020-22 | premarket (04:05-09:30) | 581,100 | 115,063 | 157,380 | 204,442 | 149,136 | 298 | 258 |
| 2023 | regular (09:30-16:00) | 280,800 | 168,258 | 0 | 0 | 31,394 | 120 | 112 |
| 2023 | premarket (04:05-09:30) | 234,000 | 49,401 | 9,589 | 39,171 | 81,350 | 120 | 112 |
| 2024 | regular (09:30-16:00) | 280,800 | 166,216 | 0 | 0 | 34,344 | 120 | 112 |
| 2024 | premarket (04:05-09:30) | 234,000 | 46,321 | 6,287 | 2,132 | 98,619 | 120 | 112 |

Prior reads of these files by other plans (declared in the config): the scalp-v4 plan used MBO-covered 2020-22 events for forward-label models with 14 aggregate features; it did not read order age, per-order fate or band structure. No plan read 2023-24 MBO files for outcomes (per the notes available at writing).

## 3. Definitions, timing rules and methods

**Replay.** `research/databento_mbo/resting_orders/replay.py` replays the raw messages in (`ts_recv`, `sequence`) order, as `indicators/_mbo.py` does, with the verified semantics: Add / Cancel / Modify / Clear change the book; Trade and Fill are informational; the size leaves through the Cancel. **How an order leaves:** a Cancel arriving while a Fill is pending on the same order id is a fill-removal; any other Cancel is a pull (a partial cancel is flagged and the order keeps resting); a Modify ends the entry and starts a new one. Replaces arrive as cancel + add (no `M` messages were present on the days checked), so a replaced order's age restarts and the link is lost.

**Snapshots.** Every 10 s from 04:05 to 16:00 ET. A snapshot stamped u holds only messages with `ts_recv <= u`. Regular-session headline = snapshots from 09:30 to 16:00 (phases: open 09:30-10:00, mid 10:00-15:00, late 15:00-16:00); premarket (04:05-09:30) tables are separate files (`PRE_*`, `cells_PRE.csv`).

**Rows (Q1).** One row per sampled alive order per snapshot: alive orders within 500 bp of the consolidated mid and remaining USD >= 50; per side per snapshot the 10 largest by remaining USD (weight 1) plus a random sample of about 10 of the rest (weight = 1 / inclusion probability; seed 20261215). Every Q1 statistic is weighted. For stages 2-4 each event-day's rows were additionally thinned at random to 25,000 (weights compensated) for memory; `n_rows` in the tables counts the thinned rows. **Outcome of a row:** what happened to that order in the next window (u, u + 10 s].

**Variables** (all as of u):
- *age* = seconds since the order's last add or replace (priority age). *Pull* = full cancel, no fill, no replace in the window. *Fill* = any fill message in the window. *Mod* = replace in the window.
- *remaining USD* = remaining shares x price. *rel_flow* = remaining USD / consolidated traded USD over (u - 60 s, u]. *rel_depth* = remaining USD / own-side Nasdaq depth within 2% of the mid (stored, not a headline axis).
- *distance* = (mid - price)/mid for a bid, (price - mid)/mid for an ask, in bp; negative = priced through the consolidated mid. *Vol-normalised distance* = distance / (sigma x sqrt(60)), sigma = standard deviation of 1 s log changes of the consolidated mid over the 300 s ending at the second of u, in bp per sqrt(s), needing >= 60 finite changes. This is "distance in units of the typical 60 s move".
- *own-touch ticks* = ticks between the order's price and its own side's Nasdaq best price. *Queue*: orders ahead and shares ahead at the same level and side (insertion order; a replace goes to the back).
- *Round*: `ladder` = exact multiple of the smallest rung of [0.01, 0.05, 0.10, 0.50, 1, 5, 10, 25] that is >= 3% of the mid (the same ladder as `agent_mbo_levels` v4); `whole` = exact whole dollar.
- *Approach* = (distance 30 s ago - distance now) / (sigma x sqrt(30)): >= +0.5 "approaching", <= -0.5 "receding", else "flat".
- *Placebo distance / approach*: the same order's price against the mid and sigma of the snapshot 1,800 s later (circular within the event-day).

**Q3 timing.** Features as of snapshot u. Decision = u + 0.5 s (signal lag), entry anchor = consolidated mid at u + 1 s (+ 0.5 s order latency). Outcome y_h = 10^4 ln(mid(u+1+h) / mid(u+1)); max / min excursion = 10^4 ln of the max / min of the 1 s mid over [u+1, u+1+h] against mid(u+1). Mid = last valid consolidated quote as of each second. An order cancelled in the same snapshot interval as the price arrival is counted as gone (Q1 fate: an order whose end time is at or before the arrival second is "gone before arrival").

**Q3 features** (per side, per band of vol-normalised distance; band edges 0.5, 1, 2, 4, 8): `rel` = log1p(band USD / max(traded USD 60 s, 100)); `aged` = share of band USD in orders older than 60 s; `age` = log1p(USD-weighted mean age in s). **Baselines in every regression:** trailing 60 s mid return (bp), touch imbalance within 1% of the mid (Nasdaq USD, bid - ask over sum), best-level queue imbalance (shares), log sigma, log spread, log traded USD (60 s), time of day and its square, and **event-day fixed effects** (everything demeaned within the event-day). Valid snapshot = finite mid, sigma, both touches, |Nasdaq mid - consolidated mid| <= 100 bp, all baselines finite. **Statistic:** coefficient on one feature at a time, feature scaled to 1 SD (within event-day), in bp of outcome per SD; ticker-cluster bootstrap (300 resamples); plus the Spearman correlation of the within-event-day deviations (no baselines; not a null under the placebo, see section 6). Fits are exact bootstraps from per-ticker X'X and X'y.

**Controls** (Control Standard):
- *Negative, Q3:* each event-day's features paired with another event-day's outcomes at the same time of day (seeded derangement over the event-days of the slice). Expectation: about 5% of cells exclude zero, coefficients about 0.
- *Negative, Q1:* time-shifted placebo distance and approach (above).
- *Positive, Q3:* trailing log sigma must predict |forward return| (volatility clustering) at this n.
- *Positive, Q1:* the first fill of an order must happen at that order's own touch (book mechanics); the hazard must differ by distance from the touch.
- *Secondary, labelled not-a-null:* features paired with the outcome 1,800 s later on the same event-day. State variables persist for longer than that, so this pairing is not independent; it is reported to show how much of a "relationship" is persistence of state.

## 4. The one-time 2024 read

Order of events: (1) the specification, event list and parameters were written (`config/resting_orders.json`, `artifacts/event_list.json`); (2) code and controls were developed on 25 stage-1 event-days of 2020-22; (3) stage 2 (2020-22) was read; (4) stage 3 (2023) was read once as the check, with the code unchanged; (5) code and config were hashed (`artifacts/freeze_before_2024.json`, 14 files) **before any 2024 outcome was read**; (6) stage 4 (2024) was built and read once, for Q1 and Q3, all and first-seen. After the 2024 read nothing in the analysis changed except: the loader's duplicate-row fix (D6, which only affects stage 2; stages 3 and 4 have no duplicates, so their numbers are unchanged), rendering code, and one post-hoc sensitivity analysis labelled as such (D9). 2025 was never read.

Reading guide for the slices below: **2020-22 is the development slice** (298 event-days, 258 tickers; it also drove the choice of Q3 cells to track), **2023 is the check slice** (120 event-days, 112 tickers), **2024 is the final slice** (120 event-days, 112 tickers). First-seen subsets have 79, 12 and 10 tickers; the 2023 and 2024 first-seen slices are too thin for their intervals to be calibrated (the cross-day placebo flags 10 and 20 of 108 cells there) and are shown as sign checks only.

## 5. Findings

Charts: `results/databento_mbo/resting_orders/charts/<slice>/` (stage2 = 2020-22, stage3 = 2023, stage4 = 2024). Chart numbers are used below. Intervals are 95% ticker-cluster bootstrap intervals; "t" = tickers. Rates are weighted (inverse sampling probability) shares per 10-second window.

### 5.1 Q1: how long orders rest and how they leave

**Age (chart 02, `02_pull_hazard_by_age.html`).** The per-10 s pull hazard falls monotonically with age in every slice: in 2020-22, 34.2% [32.0-36.4] for orders under 10 s old, 15.8% for 10-30 s, 7.5% for 30-120 s, 2.7% for 2-10 min, 0.7% for 10-60 min and 0.24% for orders older than an hour (n rows 496,267 / 520,693 / 1,096,310 / 1,674,176 / 1,517,365 / 670,987; 258 tickers in all but the last bin). 2023 and 2024 are within about 2-4 points of the same values in the young bins and overlap in the old ones; first-seen tickers show the same shape (39.7% to 0.19% in 2020-22). The young bins are the ones most exposed to re-quoting (replaces appear as cancel + add).

**pull hazard per 10 s (%) by age (s)** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [0.0, 10.0) | 34.18 [32.01-36.36] n=494,864/258t | 29.63 [27.46-31.64] n=167,803/112t | 31.93 [29.98-34.18] n=178,480/112t | 39.73 [35.24-44.38] n=140,318/79t | 31.09 [26.07-35.40] n=17,818/12t | 24.89 [22.58-28.84] n=12,263/10t |
| [10.0, 30.0) | 15.77 [14.99-16.49] n=518,919/258t | 15.51 [14.35-16.66] n=191,485/112t | 15.46 [14.41-16.51] n=192,437/112t | 18.45 [17.12-19.73] n=139,780/79t | 15.53 [12.74-17.28] n=19,706/12t | 13.32 [11.72-16.35] n=15,171/10t |
| [30.0, 120.0) | 7.47 [7.16-7.79] n=1,096,310/258t | 7.47 [6.90-8.06] n=425,596/112t | 7.79 [7.30-8.26] n=412,483/112t | 8.70 [8.05-9.41] n=288,637/79t | 7.59 [6.24-9.53] n=44,190/12t | 7.69 [6.70-8.35] n=35,548/10t |
| [120.0, 600.0) | 2.65 [2.51-2.81] n=1,674,176/258t | 2.94 [2.74-3.15] n=665,569/112t | 2.94 [2.68-3.20] n=614,368/112t | 3.09 [2.83-3.39] n=433,967/79t | 3.18 [2.64-3.81] n=68,416/12t | 3.58 [2.38-4.09] n=52,279/10t |
| [600.0, 3600.0) | 0.73 [0.68-0.80] n=1,517,365/258t | 0.84 [0.77-0.94] n=565,949/112t | 0.70 [0.59-0.83] n=535,755/112t | 0.89 [0.75-1.06] n=396,898/79t | 0.75 [0.58-1.12] n=57,325/12t | 1.01 [0.65-1.26] n=45,024/10t |
| [3600.0, inf) | 0.24 [0.20-0.28] n=670,987/257t | 0.31 [0.25-0.40] n=229,277/112t | 0.21 [0.14-0.28] n=255,475/112t | 0.19 [0.14-0.27] n=189,344/77t | 0.28 [0.18-0.57] n=28,502/12t | 0.20 [0.09-0.30] n=28,506/10t |

**Distance from the mid in volatility units (chart 02b).** Pull hazard falls with vol-normalised distance: 25.6% per 10 s for orders within 0.5 sigma-minutes of the consolidated mid, 15.8% for 0.5-1, 8.7% for 1-2, 4.5% for 2-4, 2.3% for 4-8, 1.05% beyond 8 (2020-22). Orders priced through the mid have 4.9% [4.1-6.3] (n 30,960 rows, 239 t). The same curve holds in 2023 and 2024 (table).

**pull hazard by vol-normalised distance** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [-inf, 0.0) | 4.91 [4.11-6.33] n=30,960/239t | 4.45 [3.85-5.29] n=22,495/85t | 5.72 [4.80-6.47] n=17,452/73t | 6.12 [4.79-9.94] n=8,767/74t | 4.04 [3.15-13.09] n=6,796/8t | 5.68 [4.31-21.24] n=3,790/7t |
| [0.0, 0.5) | 25.62 [23.70-27.33] n=317,936/257t | 20.53 [18.15-22.88] n=121,541/111t | 24.03 [21.73-26.32] n=138,035/111t | 30.37 [26.77-34.18] n=87,127/77t | 21.53 [14.34-27.06] n=16,806/12t | 15.45 [9.92-17.53] n=9,915/10t |
| [0.5, 1.0) | 15.84 [14.61-17.09] n=443,243/258t | 13.94 [12.39-15.77] n=177,030/112t | 15.80 [14.19-17.67] n=175,331/112t | 21.82 [19.24-24.78] n=110,067/79t | 13.34 [9.43-17.28] n=18,050/12t | 14.93 [10.72-16.64] n=12,187/10t |
| [1.0, 2.0) | 8.69 [7.93-9.54] n=862,927/258t | 8.65 [7.51-9.89] n=347,679/112t | 8.88 [7.98-9.98] n=336,671/112t | 12.74 [10.76-15.27] n=200,465/79t | 8.62 [6.67-11.43] n=34,050/12t | 8.72 [6.91-13.17] n=24,523/10t |
| [2.0, 4.0) | 4.45 [4.01-4.94] n=1,302,883/258t | 4.86 [4.23-5.62] n=492,846/112t | 4.63 [4.08-5.32] n=476,603/112t | 6.92 [5.75-8.60] n=298,348/79t | 5.19 [3.76-7.33] n=46,365/12t | 5.92 [4.31-8.80] n=36,410/10t |
| [4.0, 8.0) | 2.32 [2.05-2.63] n=1,246,751/257t | 2.54 [2.12-3.07] n=442,062/112t | 2.27 [1.85-2.77] n=421,263/112t | 3.76 [3.08-4.64] n=299,814/79t | 2.46 [1.93-3.27] n=39,853/12t | 4.08 [2.42-5.20] n=35,824/10t |
| [8.0, inf) | 1.05 [0.86-1.30] n=1,236,519/254t | 1.29 [1.07-1.61] n=422,606/110t | 0.99 [0.72-1.38] n=447,990/111t | 1.52 [1.03-2.21] n=381,424/78t | 0.94 [0.77-1.67] n=48,639/12t | 1.60 [1.28-2.53] n=46,357/10t |

**Relative size (chart 02c, 03).** Relative to the last minute's traded USD the hazard falls with size (7.0% below 0.05 x, 4.0%, 2.8%, 2.0%, 1.9% at 4 x and above; 2020-22). In absolute USD it is not monotone: 4.4% below 250 USD, 7.3% for 250-1,000, 6.9% for 1,000-5,000, 6.0% for 5,000-25,000, 3.2% above 25,000. The heat map (chart 03) shows the joint shape: along every size row the hazard falls steeply with distance; down every distance column it falls with relative size, with the largest cell values at small size and small distance (27.0% for relative size < 0.05 within 0.5 sigma-minutes, n 261,618 rows, 255 t).

**pull hazard by remaining USD / traded USD (60 s)** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [0.0, 0.05) | 7.01 [6.33-7.79] n=3,179,145/258t | 7.75 [6.65-9.06] n=1,058,781/112t | 7.50 [6.46-8.70] n=1,072,154/112t | 10.15 [8.53-12.20] n=740,292/78t | 7.18 [5.56-10.95] n=108,487/12t | 8.48 [7.72-11.84] n=53,640/10t |
| [0.05, 0.25) | 3.97 [3.57-4.43] n=1,036,395/258t | 3.48 [3.01-3.99] n=414,117/112t | 3.25 [2.58-3.96] n=399,364/112t | 5.33 [4.21-6.66] n=288,060/79t | 2.86 [1.99-4.47] n=39,526/12t | 5.21 [3.95-7.08] n=39,842/10t |
| [0.25, 1.0) | 2.79 [2.52-3.07] n=550,041/258t | 2.46 [2.13-2.81] n=247,735/112t | 2.16 [1.56-2.81] n=234,936/111t | 3.29 [2.63-3.97] n=166,869/79t | 2.29 [1.71-3.09] n=23,422/12t | 3.33 [2.28-4.53] n=30,009/10t |
| [1.0, 4.0) | 2.04 [1.82-2.29] n=277,657/252t | 1.82 [1.59-2.07] n=127,948/111t | 1.68 [1.21-2.20] n=127,489/109t | 2.23 [1.67-2.86] n=83,992/76t | 1.98 [1.24-2.67] n=14,690/12t | 2.81 [1.74-3.90] n=16,282/10t |
| [4.0, inf) | 1.91 [1.64-2.20] n=929,383/239t | 2.07 [1.67-2.43] n=397,098/107t | 2.50 [1.94-3.05] n=355,055/103t | 2.11 [1.59-2.66] n=309,731/74t | 3.04 [1.77-3.93] n=49,832/11t | 2.81 [1.64-3.89] n=49,018/10t |

**pull hazard by remaining USD** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [0.0, 250.0) | 4.36 [3.82-5.00] n=1,238,295/258t | 5.76 [4.90-6.95] n=820,841/112t | 5.77 [4.84-6.83] n=672,094/112t | 5.10 [3.79-7.47] n=258,996/79t | 5.20 [3.21-7.65] n=51,368/12t | 5.16 [3.28-8.06] n=39,434/10t |
| [250.0, 1000.0) | 7.30 [6.47-8.20] n=1,852,780/258t | 6.86 [5.93-7.75] n=792,596/112t | 7.44 [6.24-8.72] n=702,669/112t | 9.72 [7.63-11.87] n=440,603/79t | 7.05 [5.47-8.94] n=88,811/12t | 7.12 [4.09-8.06] n=58,357/10t |
| [1000.0, 5000.0) | 6.91 [6.04-7.91] n=1,685,320/255t | 7.52 [5.74-9.39] n=432,637/111t | 6.57 [5.19-7.95] n=556,956/111t | 10.29 [8.06-12.88] n=528,761/77t | 6.73 [4.25-10.67] n=60,894/12t | 5.75 [4.30-7.49] n=70,444/10t |
| [5000.0, 25000.0) | 6.01 [5.13-6.91] n=944,705/256t | 5.12 [3.72-7.05] n=161,154/108t | 4.37 [3.64-5.15] n=196,790/111t | 7.42 [5.94-9.26] n=292,480/77t | 5.18 [3.83-10.68] n=22,041/12t | 3.87 [1.29-7.87] n=17,760/10t |
| [25000.0, inf) | 3.17 [2.65-3.70] n=251,521/215t | 2.67 [1.85-3.58] n=38,451/77t | 2.04 [1.60-2.60] n=60,489/83t | 2.49 [2.11-3.05] n=68,104/60t | 2.66 [2.15-3.20] n=12,843/9t | 0.89 [0.66-6.28] n=2,796/8t |

**Own touch, queue, round price, phase, side.**
- *Own touch.* Pull hazard is 19.5% for orders at their own side's Nasdaq touch, 14.7% one tick away, 9.7% 2-4 ticks, 7.0% 5-20 ticks, 5.1% farther (2020-22; n 792,726 / 76,930 / 172,386 / 565,773 / 4,364,806 rows). **Fill** hazard is 12.9% at the touch and 0.9% farther than 20 ticks (table below): fills happen at the touch (positive control, section 6).
- *Queue.* Orders ahead at the same level and side: 6.7% (none), 7.8% (1), 7.1% (2-4), 4.4% (5 or more): not monotone.
- *Round price.* Orders on the round ladder: 2.7% against 7.0% for others (2020-22); whole-dollar orders 1.6% [1.3-2.2] (n 300,214 rows, 231 t) against 6.7% for others. Similar in 2023 and 2024.
- *Phase.* Unadjusted, the first half hour of the session has the highest hazard (10.0% against 6.0% mid-session and 6.3% late; 2020-22); in the joint model below the open adds only 0.2 pp, i.e. the difference is explained by the age and distance mix of orders at the open.
- *Side.* 6.3% for asks, 6.3% for bids.

**pull hazard by phase** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| late | 6.28 [5.63-6.94] n=996,259/257t | 6.33 [5.14-7.54] n=364,869/112t | 5.98 [5.13-6.95] n=377,303/112t | 8.09 [6.80-9.58] n=265,721/78t | 8.37 [3.53-10.67] n=37,847/12t | 6.99 [4.40-8.60] n=27,869/10t |
| mid | 5.98 [5.38-6.62] n=4,597,986/258t | 5.93 [5.05-7.00] n=1,730,608/112t | 5.97 [5.04-7.00] n=1,672,478/112t | 8.36 [6.96-10.00] n=1,226,749/79t | 5.34 [3.74-8.73] n=183,246/12t | 5.32 [3.60-6.16] n=147,599/10t |
| open | 9.99 [9.08-10.99] n=378,376/256t | 11.38 [9.93-13.08] n=150,202/111t | 11.56 [9.30-13.71] n=139,217/111t | 13.34 [11.42-15.43] n=96,474/78t | 11.36 [6.73-17.81] n=14,864/12t | 11.44 [5.60-14.99] n=13,323/10t |

**FILL hazard per 10 s (%) by ticks from own touch** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [-0.5, 0.5) | 12.86 [11.57-14.15] n=792,726/258t | 9.61 [8.16-11.22] n=369,023/112t | 10.56 [9.03-12.22] n=360,159/112t | 11.69 [9.47-14.12] n=243,651/79t | 9.93 [6.58-14.24] n=32,687/12t | 6.35 [3.24-9.17] n=37,958/10t |
| [0.5, 1.5) | 3.28 [2.26-4.96] n=76,930/96t | 2.49 [1.44-4.11] n=25,073/49t | 5.85 [3.71-7.71] n=15,314/42t | 3.61 [2.23-6.02] n=34,589/38t | 3.41 (thin) n=3,605/4t | 2.32 [1.55-3.21] n=2,236/5t |
| [1.5, 4.5) | 1.42 [0.86-2.41] n=172,386/96t | 0.89 [0.43-2.42] n=36,654/46t | 3.45 [2.23-5.70] n=25,720/40t | 1.52 [0.73-3.15] n=71,915/37t | 0.81 (thin) n=4,777/4t | 1.18 [0.69-2.60] n=5,462/5t |
| [4.5, 20.5) | 0.73 [0.40-1.14] n=565,773/94t | 0.57 [0.21-1.44] n=132,852/45t | 1.80 [0.77-3.54] n=119,161/42t | 0.50 [0.23-0.90] n=230,991/37t | 0.05 (thin) n=20,555/4t | 0.37 [0.14-1.42] n=22,541/5t |
| [20.5, inf) | 0.90 [0.77-1.03] n=4,364,806/243t | 0.94 [0.73-1.19] n=1,682,077/110t | 0.83 [0.56-1.18] n=1,668,644/112t | 0.86 [0.49-1.31] n=1,007,798/74t | 1.02 [0.50-1.72] n=174,333/12t | 0.45 [0.16-1.21] n=120,594/10t |

**pull hazard by orders ahead at the level** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| [-0.5, 0.5) | 6.68 [6.20-7.18] n=3,405,392/258t | 5.89 [5.19-6.58] n=1,276,061/112t | 6.13 [5.30-6.99] n=1,343,766/112t | 7.69 [6.70-8.74] n=1,019,106/79t | 5.31 [4.45-6.08] n=128,950/12t | 4.93 [3.92-5.59] n=134,706/10t |
| [0.5, 1.5) | 7.75 [7.07-8.42] n=1,106,504/258t | 7.09 [6.17-8.09] n=458,985/112t | 6.78 [5.65-8.05] n=378,688/112t | 10.02 [8.45-11.92] n=289,405/79t | 6.62 [5.17-8.62] n=45,301/12t | 7.25 [5.08-10.78] n=31,481/10t |
| [1.5, 4.5) | 7.08 [6.20-8.08] n=915,472/255t | 7.17 [5.84-8.64] n=363,632/112t | 6.95 [5.88-8.16] n=312,928/111t | 10.57 [8.13-13.67] n=204,304/78t | 6.85 [4.34-13.10] n=38,833/12t | 7.51 [3.86-10.95] n=19,547/10t |
| [4.5, inf) | 4.42 [3.68-5.33] n=545,253/242t | 5.90 [4.77-8.06] n=147,001/103t | 5.81 [4.27-8.21] n=153,616/97t | 7.29 [4.54-11.36] n=76,129/67t | 6.21 [4.51-17.03] n=22,873/11t | 12.45 [4.10-16.49] n=3,057/8t |

**pull hazard by round (ladder) flag** (rate % [95% ticker-cluster CI], rows / tickers)

| bin | 2020-22 (stage2) | 2023 (stage3) | 2024 (stage4) | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| ladder | 2.67 [2.28-3.12] n=796,147/258t | 3.81 [3.24-4.54] n=349,788/112t | 3.32 [2.66-4.06] n=331,060/112t | 3.02 [2.25-4.11] n=172,913/79t | 3.55 [2.67-4.59] n=34,925/12t | 3.13 [2.31-4.25] n=26,810/10t |
| other | 6.99 [6.36-7.64] n=5,176,474/258t | 6.84 [5.96-7.84] n=1,895,891/112t | 6.82 [5.86-7.89] n=1,857,938/112t | 9.19 [7.81-10.82] n=1,416,031/79t | 6.51 [5.06-9.41] n=201,032/12t | 6.26 [4.82-6.82] n=161,981/10t |

**Joint model (linear probability, weighted, ticker-clustered; terms in percentage points of the 10 s pull probability).** In 2020-22 (n 5,441,219 rows, 258 t): age under 10 s +17.1 [15.5-18.8] pp and age over 10 min about -12 pp against the 10-30 s reference; within 0.5 sigma-minutes of the mid +6.5 [5.4-7.7] pp, beyond 2 sigma-minutes about -1.5 to -2.0 pp against the 1-2 reference; relative size 4 x or more of the last minute -1.6 [-2.2 to -1.0] pp; round-ladder price -1.5 [-1.8 to -1.3] pp; phase and side terms within 0.2 pp. Age and distance carry most of the explained variation; size and round price are smaller adjustments of the same sign as their marginals (selected terms by slice below; full table `artifacts/q1_<slice>/RTH_joint_lpm.csv`).

**joint LPM (pp per 10 s), selected terms (references: age 10-30 s, rel 0.05-0.25, dist 1-2 sigma, touch 0, mid-session, bid, non-round)**

| slice | term | pp | ci | n_rows | tickers |
|---|---|---|---|---|---|
| 2020-22 (stage2) | age_b=[0.0, 10.0) | 17.13 | 15.52 to 18.82 | 5441219 | 258 |
| 2020-22 (stage2) | age_b=[600.0, 3600.0) | -11.92 | -12.56 to -11.18 | 5441219 | 258 |
| 2020-22 (stage2) | rel_b=[4.0, inf) | -1.57 | -2.21 to -1.00 | 5441219 | 258 |
| 2020-22 (stage2) | dv_b=[0.0, 0.5) | 6.48 | 5.37 to 7.65 | 5441219 | 258 |
| 2020-22 (stage2) | dv_b=[8.0, inf) | -1.96 | -2.32 to -1.63 | 5441219 | 258 |
| 2020-22 (stage2) | round_ladder | -1.54 | -1.77 to -1.32 | 5441219 | 258 |
| 2020-22 (stage2) | phase=open | 0.18 | -0.17 to 0.58 | 5441219 | 258 |
| 2023 (stage3) | age_b=[0.0, 10.0) | 13.37 | 12.06 to 14.60 | 2026259 | 112 |
| 2023 (stage3) | age_b=[600.0, 3600.0) | -11.99 | -13.06 to -10.85 | 2026259 | 112 |
| 2023 (stage3) | rel_b=[4.0, inf) | -1.25 | -1.83 to -0.59 | 2026259 | 112 |
| 2023 (stage3) | dv_b=[0.0, 0.5) | 4.8 | 3.07 to 6.33 | 2026259 | 112 |
| 2023 (stage3) | dv_b=[8.0, inf) | -1.9 | -2.40 to -1.37 | 2026259 | 112 |
| 2023 (stage3) | round_ladder | -1.61 | -1.94 to -1.23 | 2026259 | 112 |
| 2023 (stage3) | phase=open | 0.79 | 0.17 to 1.61 | 2026259 | 112 |
| 2024 (stage4) | age_b=[0.0, 10.0) | 15.09 | 13.74 to 16.70 | 2013345 | 112 |
| 2024 (stage4) | age_b=[600.0, 3600.0) | -11.24 | -12.18 to -10.24 | 2013345 | 112 |
| 2024 (stage4) | rel_b=[4.0, inf) | -1.59 | -2.26 to -0.78 | 2013345 | 112 |
| 2024 (stage4) | dv_b=[0.0, 0.5) | 7.1 | 5.24 to 9.19 | 2013345 | 112 |
| 2024 (stage4) | dv_b=[8.0, inf) | -2.01 | -2.50 to -1.46 | 2013345 | 112 |
| 2024 (stage4) | round_ladder | -1.57 | -1.98 to -1.25 | 2013345 | 112 |
| 2024 (stage4) | phase=open | 0.94 | 0.20 to 1.82 | 2013345 | 112 |
| 2020-22 first-seen | age_b=[0.0, 10.0) | 20.07 | 16.19 to 24.24 | 1386012 | 79 |
| 2020-22 first-seen | age_b=[600.0, 3600.0) | -13.76 | -14.88 to -12.58 | 1386012 | 79 |
| 2020-22 first-seen | rel_b=[4.0, inf) | -1.12 | -2.28 to -0.17 | 1386012 | 79 |
| 2020-22 first-seen | dv_b=[0.0, 0.5) | 6.31 | 3.60 to 9.09 | 1386012 | 79 |
| 2020-22 first-seen | dv_b=[8.0, inf) | -3.03 | -4.44 to -1.92 | 1386012 | 79 |
| 2020-22 first-seen | round_ladder | -2.17 | -2.80 to -1.69 | 1386012 | 79 |
| 2020-22 first-seen | phase=open | 0.68 | -0.15 to 1.84 | 1386012 | 79 |
| 2023 first-seen | age_b=[0.0, 10.0) | 14.43 | 11.89 to 16.64 | 210559 | 12 |
| 2023 first-seen | age_b=[600.0, 3600.0) | -11.29 | -13.06 to -9.24 | 210559 | 12 |
| 2023 first-seen | rel_b=[4.0, inf) | -2.31 | -4.07 to -0.37 | 210559 | 12 |
| 2023 first-seen | dv_b=[0.0, 0.5) | 5.05 | 2.05 to 6.86 | 210559 | 12 |
| 2023 first-seen | dv_b=[8.0, inf) | -2.03 | -3.06 to -0.84 | 210559 | 12 |
| 2023 first-seen | round_ladder | -1.63 | -1.85 to -0.98 | 210559 | 12 |
| 2023 first-seen | phase=open | 1.32 | -0.18 to 4.78 | 210559 | 12 |
| 2024 first-seen | age_b=[0.0, 10.0) | 10.84 | 9.17 to 12.58 | 169006 | 10 |
| 2024 first-seen | age_b=[600.0, 3600.0) | -9.37 | -13.32 to -6.23 | 169006 | 10 |
| 2024 first-seen | rel_b=[4.0, inf) | -1.1 | -1.72 to -0.08 | 169006 | 10 |
| 2024 first-seen | dv_b=[0.0, 0.5) | 2.33 | -2.03 to 5.99 | 169006 | 10 |
| 2024 first-seen | dv_b=[8.0, inf) | -1.56 | -3.24 to -0.61 | 169006 | 10 |
| 2024 first-seen | round_ladder | -1.31 | -1.60 to -0.79 | 169006 | 10 |
| 2024 first-seen | phase=open | 2.19 | -1.04 to 3.85 | 169006 | 10 |

### 5.2 Q1: do large orders get pulled on approach?

Large := remaining USD >= 5,000 and >= 0.25 x the last minute's traded USD (n per cell below).

**Chart 04 (`04_pull_on_approach.html`).** Within 0.5 sigma-minutes of the mid, large orders have a *lower* pull hazard than other orders in every approach state (2020-22, pull % per 10 s, rows, t): approaching 5.5 (648 rows, 170 t) vs 24.2 (72,552, 257 t); flat 4.3 (4,875, 212 t) vs 22.5 (175,293, 257 t); **receding 18.7 (536, 159 t) vs 36.5 (64,032, 256 t)**. Among large orders within 1 sigma-minute the hazard is highest when the mid is moving *away* from them (0.5-1 sigma-minutes: 4.7 approaching, 6.7 flat, 11.9 receding; 923 rows, 185 t for receding); at 1-4 sigma-minutes both approaching and receding exceed flat (1-2: 6.3 / 4.1 / 7.4; 2-4: 6.3 / 3.5 / 5.8). With the placebo distance (chart 04, dotted) the curves are much flatter across distance bins.

**Standardised contrasts** (pp per 10 s; large orders only, "approaching" or "receding" minus "flat", standardised over phase and distance bin; the placebo takes distance and approach from the snapshot 1,800 s later). In 2020-22: approaching minus flat +0.95 [0.64-1.28] (n 291,654 rows, 254 t) against +0.14 [-0.06-0.37] on the placebo; receding minus flat +1.58 [1.25-1.91] against +0.25 [0.10-0.40]. The "large minus other" contrast is negative (-0.67 pp) and its placebo is more negative (-3.36 pp), because size itself lowers hazard whatever the distance; it is not a null for that contrast and the interaction rows are the relevant ones. 2023 and 2024 give the same signs; in 2024 "approaching minus flat" includes zero (+0.29 [-0.31-0.81]) while "receding minus flat" does not (+0.86 [0.49-1.28]).

**pull-on-approach contrasts (pp per 10 s)**

| slice | placebo | contrast | pp | ci | n_rows | tickers |
|---|---|---|---|---|---|---|
| 2020-22 (stage2) | False | large minus other | -0.67 | -1.01 to -0.33 | 5410259 | 255 |
| 2020-22 (stage2) | False | LARGE only: approaching minus flat (standardised over phase x dist) | 0.95 | 0.64 to 1.28 | 291654 | 254 |
| 2020-22 (stage2) | False | LARGE only: receding minus flat (standardised over phase x dist) | 1.58 | 1.25 to 1.91 | 284310 | 253 |
| 2020-22 (stage2) | True | large minus other | -3.36 | -3.95 to -2.83 | 4770386 | 254 |
| 2020-22 (stage2) | True | LARGE only: approaching minus flat (standardised over phase x dist) | 0.14 | -0.06 to 0.37 | 240576 | 249 |
| 2020-22 (stage2) | True | LARGE only: receding minus flat (standardised over phase x dist) | 0.25 | 0.10 to 0.40 | 240013 | 248 |
| 2023 (stage3) | False | large minus other | -2.31 | -2.78 to -1.88 | 2003764 | 106 |
| 2023 (stage3) | False | LARGE only: approaching minus flat (standardised over phase x dist) | 0.62 | 0.16 to 1.20 | 70701 | 103 |
| 2023 (stage3) | False | LARGE only: receding minus flat (standardised over phase x dist) | 0.6 | 0.31 to 1.01 | 68753 | 102 |
| 2023 (stage3) | True | large minus other | -4.68 | -5.52 to -3.90 | 1758565 | 103 |
| 2023 (stage3) | True | LARGE only: approaching minus flat (standardised over phase x dist) | -0.11 | -0.54 to 0.37 | 57938 | 100 |
| 2023 (stage3) | True | LARGE only: receding minus flat (standardised over phase x dist) | -0.03 | -0.35 to 0.34 | 57673 | 102 |
| 2024 (stage4) | False | large minus other | -1.64 | -2.17 to -1.19 | 1995893 | 111 |
| 2024 (stage4) | False | LARGE only: approaching minus flat (standardised over phase x dist) | 0.29 | -0.31 to 0.81 | 86427 | 105 |
| 2024 (stage4) | False | LARGE only: receding minus flat (standardised over phase x dist) | 0.86 | 0.49 to 1.28 | 85580 | 106 |
| 2024 (stage4) | True | large minus other | -4.35 | -5.10 to -3.68 | 1784624 | 107 |
| 2024 (stage4) | True | LARGE only: approaching minus flat (standardised over phase x dist) | -0.1 | -0.46 to 0.26 | 72742 | 101 |
| 2024 (stage4) | True | LARGE only: receding minus flat (standardised over phase x dist) | -0.06 | -0.48 to 0.33 | 72601 | 100 |
| 2020-22 first-seen | False | large minus other | -1.05 | -1.95 to -0.34 | 1377245 | 77 |
| 2020-22 first-seen | False | LARGE only: approaching minus flat (standardised over phase x dist) | 1.18 | 0.55 to 1.80 | 93252 | 76 |
| 2020-22 first-seen | False | LARGE only: receding minus flat (standardised over phase x dist) | 1.37 | 0.77 to 2.03 | 90601 | 76 |
| 2020-22 first-seen | True | large minus other | -5.03 | -6.59 to -3.79 | 1187711 | 75 |
| 2020-22 first-seen | True | LARGE only: approaching minus flat (standardised over phase x dist) | -0.17 | -0.45 to 0.09 | 75703 | 72 |
| 2020-22 first-seen | True | LARGE only: receding minus flat (standardised over phase x dist) | 0.08 | -0.23 to 0.39 | 75631 | 72 |
| 2023 first-seen | False | large minus other | -2.74 | -3.89 to -1.89 | 203763 | 12 |
| 2023 first-seen | False | LARGE only: approaching minus flat (standardised over phase x dist) | 1.76 | -0.86 to 3.16 | 10014 | 12 |
| 2023 first-seen | False | LARGE only: receding minus flat (standardised over phase x dist) | 0.55 | -0.61 to 1.00 | 9788 | 11 |
| 2023 first-seen | True | large minus other | -4.63 | -6.84 to -3.35 | 175339 | 11 |
| 2023 first-seen | True | LARGE only: approaching minus flat (standardised over phase x dist) | -0.99 | -2.10 to 0.85 | 7970 | 11 |
| 2023 first-seen | True | LARGE only: receding minus flat (standardised over phase x dist) | -0.24 | -0.96 to 1.74 | 7795 | 11 |
| 2024 first-seen | False | large minus other | -1.62 | -3.18 to 1.34 | 165216 | 10 |
| 2024 first-seen | False | LARGE only: approaching minus flat (standardised over phase x dist) | -0.06 | -2.30 to 0.61 | 13545 | 9 |
| 2024 first-seen | False | LARGE only: receding minus flat (standardised over phase x dist) | 1.19 | 0.21 to 1.89 | 13431 | 10 |
| 2024 first-seen | True | large minus other | -3.61 | -5.53 to 0.36 | 147197 | 10 |
| 2024 first-seen | True | LARGE only: approaching minus flat (standardised over phase x dist) | -0.48 | -2.15 to 0.38 | 11817 | 10 |
| 2024 first-seen | True | LARGE only: receding minus flat (standardised over phase x dist) | 0.19 | -1.72 to 1.10 | 11778 | 10 |

**pull hazard % per 10 s by distance bin, large, approach state (real distance)**

| dist_vol_bin | large | approaching | flat | receding |
|---|---|---|---|---|
| [0.0, 0.5) | False | 24.2 (n=72,552, 257t) | 22.5 (n=175,293, 257t) | 36.5 (n=64,032, 256t) |
| [0.0, 0.5) | True | 5.5 (n=648, 170t) | 4.3 (n=4,875, 212t) | 18.7 (n=536, 159t) |
| [0.5, 1.0) | False | 15.5 (n=104,885, 258t) | 12.9 (n=237,965, 258t) | 23.7 (n=91,575, 256t) |
| [0.5, 1.0) | True | 4.7 (n=1,387, 200t) | 6.7 (n=6,508, 226t) | 11.9 (n=923, 185t) |
| [1.0, 2.0) | False | 8.8 (n=202,279, 258t) | 7.0 (n=453,791, 258t) | 12.3 (n=185,315, 258t) |
| [1.0, 2.0) | True | 6.3 (n=3,669, 229t) | 4.1 (n=15,367, 243t) | 7.4 (n=2,506, 230t) |
| [2.0, 4.0) | False | 4.5 (n=291,773, 258t) | 3.5 (n=676,211, 258t) | 6.2 (n=278,213, 258t) |
| [2.0, 4.0) | True | 6.3 (n=10,178, 238t) | 3.5 (n=39,003, 248t) | 5.8 (n=7,505, 242t) |
| [4.0, 8.0) | False | 2.3 (n=248,946, 257t) | 1.8 (n=654,715, 256t) | 3.4 (n=243,186, 256t) |
| [4.0, 8.0) | True | 2.8 (n=17,130, 236t) | 2.1 (n=67,373, 244t) | 4.0 (n=15,401, 232t) |
| [8.0, inf) | False | 1.2 (n=184,387, 252t) | 0.9 (n=734,028, 253t) | 1.2 (n=172,258, 252t) |
| [8.0, inf) | True | 1.1 (n=21,533, 226t) | 0.7 (n=103,983, 236t) | 1.3 (n=20,330, 225t) |

**pull hazard % per 10 s by distance bin, large, approach state (PLACEBO distance)**

| dist_vol_bin | large | approaching | flat | receding |
|---|---|---|---|---|
| [-inf, 0.0) | False | 9.3 (n=318,090, 258t) | 9.1 (n=683,220, 258t) | 9.7 (n=230,382, 257t) |
| [-inf, 0.0) | True | 4.8 (n=14,246, 231t) | 3.6 (n=33,746, 242t) | 4.2 (n=9,453, 231t) |
| [0.0, 0.5) | False | 8.0 (n=24,378, 252t) | 8.0 (n=59,544, 253t) | 8.5 (n=21,258, 249t) |
| [0.0, 0.5) | True | 1.2 (n=1,134, 187t) | 2.5 (n=2,917, 196t) | 3.9 (n=832, 165t) |
| [0.5, 1.0) | False | 7.5 (n=24,339, 249t) | 7.3 (n=60,433, 254t) | 8.3 (n=21,032, 245t) |
| [0.5, 1.0) | True | 3.7 (n=1,083, 182t) | 3.1 (n=3,049, 194t) | 4.0 (n=842, 171t) |
| [1.0, 2.0) | False | 7.4 (n=49,145, 253t) | 7.1 (n=125,003, 257t) | 8.0 (n=44,018, 252t) |
| [1.0, 2.0) | True | 2.8 (n=2,559, 206t) | 3.1 (n=6,762, 212t) | 3.0 (n=1,991, 201t) |
| [2.0, 4.0) | False | 7.0 (n=101,260, 257t) | 6.8 (n=266,469, 258t) | 7.3 (n=95,803, 256t) |
| [2.0, 4.0) | True | 2.5 (n=5,384, 223t) | 2.7 (n=15,786, 234t) | 2.6 (n=4,479, 217t) |
| [4.0, 8.0) | False | 6.0 (n=180,557, 257t) | 5.8 (n=495,902, 258t) | 6.5 (n=196,027, 258t) |
| [4.0, 8.0) | True | 2.4 (n=10,606, 229t) | 2.5 (n=33,296, 238t) | 2.7 (n=10,604, 233t) |
| [8.0, inf) | False | 4.0 (n=244,231, 257t) | 3.9 (n=897,147, 258t) | 4.4 (n=335,216, 256t) |
| [8.0, inf) | True | 1.4 (n=21,907, 235t) | 1.6 (n=88,101, 243t) | 1.9 (n=28,155, 241t) |

What the picture shows, described not interpreted: large resting orders are not pulled more as price approaches them than when the mid is flat by more than about one percentage point per 10 s, and they are pulled most when the mid moves away. Pull hazard of large orders rises with *movement of the mid in either direction* relative to flat (both contrasts positive), by 0.9 and 1.6 pp, against a baseline of 3-6%.

### 5.3 Q1: fate at arrival (bookkeeping)

Of orders of at least 250 USD priced more than 25 bp from the consolidated mid when added, **whose price was later reached** (the mid came within 25 bp of it), only **4.7% [4.1-5.4]** of non-large and **3.2% [1.9-5.1]** of large orders were still resting at that moment (2020-22: 6,917,796 and 68,980 orders, 258 and 255 t; chart 05). The share rises with size (4.0% under 1,000 USD to 8.8% [6.3-12.8] at 25,000 USD or more) and falls with the distance at add (7.1% at 25-50 bp to 1.8% beyond 500 bp). For orders that were still resting at arrival, 60 s later 37.9% of non-large and 19.7% [17.0-22.6] of large orders had been pulled, and 48.6% / 46.9% filled (324,678 and 2,240 orders). Conditional on the price path (an order whose price was never reached is not in the table), so it is not a forecast.

**fate at arrival (25 bp), by large**

| slice | table | large | pct | ci | n_orders | tickers |
|---|---|---|---|---|---|---|
| 2020-22 (stage2) | present_at_arrival by large | False | 4.7 | 4.1-5.4 | 6917796 | 258 |
| 2020-22 (stage2) | present_at_arrival by large | True | 3.2 | 1.9-5.1 | 68980 | 255 |
| 2020-22 (stage2) | pull60 after arrival by large (present only) | False | 37.9 | 35.4-40.6 | 324678 | 249 |
| 2020-22 (stage2) | pull60 after arrival by large (present only) | True | 19.7 | 17.0-22.6 | 2240 | 200 |
| 2020-22 (stage2) | fill60 after arrival by large (present only) | False | 48.6 | 45.6-51.4 | 324678 | 249 |
| 2020-22 (stage2) | fill60 after arrival by large (present only) | True | 46.9 | 43.3-50.1 | 2240 | 200 |
| 2023 (stage3) | present_at_arrival by large | False | 3.9 | 3.0-4.9 | 1437444 | 112 |
| 2023 (stage3) | present_at_arrival by large | True | 6.3 | 4.5-8.7 | 10734 | 108 |
| 2023 (stage3) | pull60 after arrival by large (present only) | False | 36.5 | 31.2-42.7 | 56620 | 105 |
| 2023 (stage3) | pull60 after arrival by large (present only) | True | 24 | 15.5-34.9 | 679 | 71 |
| 2023 (stage3) | fill60 after arrival by large (present only) | False | 47.6 | 40.7-53.6 | 56620 | 105 |
| 2023 (stage3) | fill60 after arrival by large (present only) | True | 39.8 | 30.9-47.5 | 679 | 71 |
| 2024 (stage4) | present_at_arrival by large | False | 4.2 | 3.1-5.3 | 1804583 | 112 |
| 2024 (stage4) | present_at_arrival by large | True | 3.6 | 2.1-6.1 | 16615 | 112 |
| 2024 (stage4) | pull60 after arrival by large (present only) | False | 40.2 | 34.1-46.8 | 75104 | 108 |
| 2024 (stage4) | pull60 after arrival by large (present only) | True | 19.9 | 15.7-25.3 | 597 | 86 |
| 2024 (stage4) | fill60 after arrival by large (present only) | False | 43.1 | 34.9-51.0 | 75104 | 108 |
| 2024 (stage4) | fill60 after arrival by large (present only) | True | 43.6 | 37.2-49.2 | 597 | 86 |
| 2020-22 first-seen | present_at_arrival by large | False | 4.4 | 3.4-5.6 | 1590542 | 79 |
| 2020-22 first-seen | present_at_arrival by large | True | 2.9 | 2.0-4.3 | 15577 | 77 |
| 2020-22 first-seen | pull60 after arrival by large (present only) | False | 49.9 | 44.5-57.2 | 69251 | 72 |
| 2020-22 first-seen | pull60 after arrival by large (present only) | True | 23.9 | 17.3-30.4 | 444 | 61 |
| 2020-22 first-seen | fill60 after arrival by large (present only) | False | 37.7 | 29.0-44.1 | 69251 | 72 |
| 2020-22 first-seen | fill60 after arrival by large (present only) | True | 46.2 | 41.3-51.2 | 444 | 61 |
| 2023 first-seen | present_at_arrival by large | False | 5.1 | 3.4-6.5 | 207634 | 12 |
| 2023 first-seen | present_at_arrival by large | True | 6.1 | 3.3-9.0 | 2478 | 12 |
| 2023 first-seen | pull60 after arrival by large (present only) | False | 43 | 25.2-59.9 | 10686 | 12 |
| 2023 first-seen | pull60 after arrival by large (present only) | True | 25 | 14.8-31.0 | 152 | 8 |
| 2023 first-seen | fill60 after arrival by large (present only) | False | 36.4 | 19.7-58.5 | 10686 | 12 |
| 2023 first-seen | fill60 after arrival by large (present only) | True | 35.5 | 15.8-44.2 | 152 | 8 |
| 2024 first-seen | present_at_arrival by large | False | 3.8 | 1.7-5.8 | 46317 | 10 |
| 2024 first-seen | present_at_arrival by large | True | 0.7 | 0.2-6.7 | 3509 | 10 |
| 2024 first-seen | pull60 after arrival by large (present only) | False | 43.8 | 23.4-58.5 | 1741 | 9 |
| 2024 first-seen | pull60 after arrival by large (present only) | True | 19.2 | 0.0-30.4 | 26 | 8 |
| 2024 first-seen | fill60 after arrival by large (present only) | False | 29.4 | 8.2-60.5 | 1741 | 9 |
| 2024 first-seen | fill60 after arrival by large (present only) | True | 50 | 18.8-70.4 | 26 | 8 |

### 5.4 Q3: does the structure of the book away from the touch carry information?

**Scale.** In the 2020-22 valid regular-session snapshots (504,305; 298 event-days, 257 t): median consolidated spread 50.3 bp (interquartile 28.3-86.4), median traded USD in the last minute 82,785, median sigma 7.9 bp per sqrt(s), within-event-day SD of the forward return 55 bp (10 s), 217 bp (60 s), 503 bp (300 s) (`artifacts/q3_scale_stage2.json`).



**5.4a Controls and baselines.** The positive control is detected at every horizon and slice; the cross-day negative control is not (table below, chart 08). Baselines alone in the 60 s model (2020-22, bp per SD, within event-day): touch imbalance within 1% +2.8 [1.4, 4.2] (+1.7 [1.3, 2.1] at 10 s); log sigma -2.9 [-4.7, -1.2]; time of day -11.3 [-20.1, -3.4] and its square +10.9 [2.1, 21.7]; trailing 60 s return -3.6 [-9.9, 2.3], best-queue imbalance +0.5 [-0.2, 1.5], log spread +2.4 [-0.6, 4.8] and log traded USD -0.4 [-1.5, 0.8] have intervals that include zero (`artifacts/q3_stage2/baselines_RTH.csv`). The touch-imbalance effect is the same order as the book-structure coefficients below.

**Q3 controls (regular session; baselines without log sigma, event-day fixed effects).**

| slice | control | horizon s | coef (bp |y| per SD log sigma) | n snapshots | tickers |
|---|---|---|---|---|---|
| 2020-22 | positive: logsig -> |y| | 10 | 5.65 [4.95, 6.39] | 504,305 | 257 |
| 2020-22 | negative: logsig -> |y of another event-day, same time of day| | 10 | -0.05 [-0.68, 0.48] | 504,188 | 257 |
| 2020-22 | secondary (not a null): logsig -> |y 30 min later, same day| | 10 | 1.71 [1.15, 2.25] | 485,217 | 256 |
| 2020-22 | positive: logsig -> |y| | 60 | 14.37 [12.78, 16.19] | 504,305 | 257 |
| 2020-22 | negative: logsig -> |y of another event-day, same time of day| | 60 | -0.03 [-2.27, 2.25] | 504,188 | 257 |
| 2020-22 | secondary (not a null): logsig -> |y 30 min later, same day| | 60 | 5.51 [3.77, 7.60] | 485,217 | 256 |
| 2020-22 | positive: logsig -> |y| | 300 | 26.14 [21.81, 30.67] | 504,305 | 257 |
| 2020-22 | negative: logsig -> |y of another event-day, same time of day| | 300 | -1.18 [-5.95, 4.22] | 504,188 | 257 |
| 2020-22 | secondary (not a null): logsig -> |y 30 min later, same day| | 300 | 11.46 [6.83, 17.03] | 485,217 | 256 |
| 2023 | positive: logsig -> |y| | 10 | 5.80 [4.72, 6.81] | 168,258 | 112 |
| 2023 | negative: logsig -> |y of another event-day, same time of day| | 10 | 0.38 [-0.22, 1.09] | 168,258 | 112 |
| 2023 | secondary (not a null): logsig -> |y 30 min later, same day| | 10 | 1.13 [0.49, 1.75] | 166,909 | 112 |
| 2023 | positive: logsig -> |y| | 60 | 14.49 [11.83, 17.24] | 168,258 | 112 |
| 2023 | negative: logsig -> |y of another event-day, same time of day| | 60 | 0.18 [-2.56, 2.83] | 168,258 | 112 |
| 2023 | secondary (not a null): logsig -> |y 30 min later, same day| | 60 | 3.34 [1.62, 5.12] | 166,909 | 112 |
| 2023 | positive: logsig -> |y| | 300 | 23.70 [17.36, 30.99] | 168,258 | 112 |
| 2023 | negative: logsig -> |y of another event-day, same time of day| | 300 | -6.47 [-20.19, 3.65] | 168,258 | 112 |
| 2023 | secondary (not a null): logsig -> |y 30 min later, same day| | 300 | 8.56 [3.88, 13.48] | 166,909 | 112 |
| 2024 | positive: logsig -> |y| | 10 | 7.12 [5.76, 8.50] | 166,216 | 112 |
| 2024 | negative: logsig -> |y of another event-day, same time of day| | 10 | -0.35 [-1.45, 0.69] | 166,216 | 112 |
| 2024 | secondary (not a null): logsig -> |y 30 min later, same day| | 10 | 1.36 [0.60, 2.15] | 165,885 | 112 |
| 2024 | positive: logsig -> |y| | 60 | 17.24 [13.94, 20.71] | 166,216 | 112 |
| 2024 | negative: logsig -> |y of another event-day, same time of day| | 60 | -1.53 [-4.87, 1.21] | 166,216 | 112 |
| 2024 | secondary (not a null): logsig -> |y 30 min later, same day| | 60 | 3.22 [1.36, 5.35] | 165,885 | 112 |
| 2024 | positive: logsig -> |y| | 300 | 29.76 [21.63, 38.43] | 166,216 | 112 |
| 2024 | negative: logsig -> |y of another event-day, same time of day| | 300 | -1.03 [-10.06, 5.40] | 166,216 | 112 |
| 2024 | secondary (not a null): logsig -> |y 30 min later, same day| | 300 | 3.30 [-1.79, 9.16] | 165,885 | 112 |

**5.4b How many cells separate from zero (charts 06, `06_q3_forest_y60.html` and siblings).** Across the 108 return cells per slice, 64 / 51 / 43 exclude zero in 2020-22 / 2023 / 2024 against 7 / 9 / 9 in the cross-day placebo; for max and min excursions the counts are higher (68 / 66 / 49 and 85 / 74 / 63 against 9 / 18 / 4 and 12 / 14 / 12). Of the 64 return cells that excluded zero in 2020-22, **78% keep their sign in 2023 and 56% exclude zero on the same side; 86% keep their sign in 2024 and 50% exclude zero on the same side** (the same statistic on the placebo cells: 71% / 0% and 86% / 14% on 7 cells). The vector of all 108 coefficients correlates 0.94 (2023) and 0.93 (2024) with the 2020-22 vector.

**Q3: cells whose 95% interval excludes 0 (return, max and min excursion; real vs cross-day placebo; 108 cells each)**

| slice | outcome | real_cells_excl0 | placebo_cells_excl0 | cells | n_snapshots_median | tickers_median |
|---|---|---|---|---|---|---|
| stage2 | y | 64 | 7 | 108 | 481614 | 257 |
| stage2 | mx | 68 | 9 | 108 | 481614 | 257 |
| stage2 | mn | 85 | 12 | 108 | 481614 | 257 |
| stage3 | y | 51 | 9 | 108 | 158186 | 112 |
| stage3 | mx | 66 | 18 | 108 | 158186 | 112 |
| stage3 | mn | 74 | 14 | 108 | 158186 | 112 |
| stage4 | y | 43 | 9 | 108 | 156936 | 112 |
| stage4 | mx | 49 | 4 | 108 | 156936 | 112 |
| stage4 | mn | 63 | 12 | 108 | 156936 | 112 |
| stage2_fs | y | 39 | 5 | 108 | 111739 | 78 |
| stage2_fs | mx | 38 | 9 | 108 | 111739 | 78 |
| stage2_fs | mn | 56 | 16 | 108 | 111739 | 78 |
| stage3_fs | y | 26 | 10 | 108 | 15128 | 12 |
| stage3_fs | mx | 17 | 7 | 108 | 15128 | 12 |
| stage3_fs | mn | 26 | 6 | 108 | 15128 | 12 |
| stage4_fs | y | 20 | 20 | 108 | 9810 | 10 |
| stage4_fs | mx | 18 | 15 | 108 | 9810 | 10 |
| stage4_fs | mn | 15 | 13 | 108 | 9810 | 10 |



**Replication of the cells selected on 2020-22** (cells whose 2020-22 interval excludes 0: same sign in the other slice, and other slice's interval excludes 0 on the same side)

| vs | outcome | placebo | stage2_cells_excl0 | same_sign | other_CI_excl0_same_side | coef_corr_all_cells |
|---|---|---|---|---|---|---|
| stage3 | y | False | 64 | 0.78 | 0.56 | 0.942 |
| stage3 | y | True | 7 | 0.71 | 0 | 0.439 |
| stage3 | mx | False | 68 | 0.94 | 0.78 | 0.656 |
| stage3 | mx | True | 9 | 0.67 | 0.11 | 0.777 |
| stage3 | mn | False | 85 | 0.89 | 0.74 | 0.97 |
| stage3 | mn | True | 12 | 0.67 | 0.25 | 0.386 |
| stage4 | y | False | 64 | 0.86 | 0.5 | 0.932 |
| stage4 | y | True | 7 | 0.86 | 0.14 | -0.358 |
| stage4 | mx | False | 68 | 0.85 | 0.5 | 0.434 |
| stage4 | mx | True | 9 | 0.22 | 0.11 | 0.262 |
| stage4 | mn | False | 85 | 0.94 | 0.65 | 0.969 |
| stage4 | mn | True | 12 | 0.75 | 0.33 | 0.622 |
| stage2_fs | y | False | 64 | 0.98 | 0.58 | 0.839 |
| stage2_fs | y | True | 7 | 1 | 0 | -0.16 |
| stage2_fs | mx | False | 68 | 0.96 | 0.53 | 0.538 |
| stage2_fs | mx | True | 9 | 0.89 | 0.11 | 0.56 |
| stage2_fs | mn | False | 85 | 0.96 | 0.65 | 0.964 |
| stage2_fs | mn | True | 12 | 0.92 | 0.17 | 0.741 |
| stage3_fs | y | False | 64 | 0.77 | 0.23 | 0.824 |
| stage3_fs | y | True | 7 | 0.57 | 0 | -0.459 |
| stage3_fs | mx | False | 68 | 0.74 | 0.1 | 0.674 |
| stage3_fs | mx | True | 9 | 0.33 | 0 | -0.586 |
| stage3_fs | mn | False | 85 | 0.8 | 0.29 | 0.888 |
| stage3_fs | mn | True | 12 | 0.58 | 0.08 | 0.552 |
| stage4_fs | y | False | 64 | 0.72 | 0.2 | 0.859 |
| stage4_fs | y | True | 7 | 0.71 | 0.14 | -0.181 |
| stage4_fs | mx | False | 68 | 0.81 | 0.12 | 0.407 |
| stage4_fs | mx | True | 9 | 0.67 | 0.11 | -0.463 |
| stage4_fs | mn | False | 85 | 0.75 | 0.09 | 0.868 |
| stage4_fs | mn | True | 12 | 0.25 | 0 | 0.021 |

**5.4c Where the separation is (60 s return, chart 06 `06_q3_forest_y60.html`; table of key cells below).** Three shapes recur, by slice:
1. *Bid side, aged and age features, near bands.* Coefficients are negative: more of the bid USD within about 1 sigma-minute of the mid being older than 60 s (or a higher USD-weighted age) goes with a lower forward return. 60 s, band < 0.5 sigma-minutes, `aged`: -7.3 [-10.4 to -4.5] bp per SD in 2020-22 (n 282,253 snapshots, 254 t), -4.6 in 2023, -4.5 in 2024; `age`: -8.1, -4.7, -4.4. Same sign at 10 s (-2.4 to -2.8 bp per SD) and 300 s (about -13 bp per SD) in 2020-22, and for the max and min excursions. Beyond 4 sigma-minutes the bid-side age and aged coefficients are within about 1-2 bp of zero at 60 s (-1.2 to +0.8 at 4-8, -0.7 to -2.4 at 8 or more).
2. *Ask side, the same features.* Positive in 2020-22 (+3.7 [1.8-5.5] `aged`, +3.2 [0.6-5.5] `age` at band < 0.5, 60 s), +1.0 (`aged`) and +0.1 (`age`) in 2023 with intervals that include zero, +2.1 and +1.7 in 2024: this one does **not** replicate cleanly (see the robustness paragraph).
3. *Far book (>= 8 sigma-minutes), relative size.* Large negative coefficients on both sides (60 s: -14.0 ask, -20.8 bid in 2020-22; -13.2 and -18.1 in 2023; -15.2 and -17.7 in 2024) that are the same sign on both sides: the far book being large relative to the last minute's traded USD goes with lower forward returns whichever side it is on. That looks like a thin-tape / stale-flow marker (the denominator is traded USD), not a directional book signal.
The relative-size feature has small coefficients elsewhere (|coef| mostly under 2 bp per SD at 60 s).

**Robustness of shape 1 (post-hoc, D9; `artifacts/q3_<slice>/robust_h60.csv`).** The six near-band cells per side (bands < 0.5, 0.5-1, 1-2; features `aged`, `age`; 60 s) re-estimated with the outcome winsorized at its 1st / 99th percentile, and with outcome and feature both replaced by percentile ranks. **Bid side:** all six cells exclude zero on the negative side in every slice under the raw and winsorized outcomes (raw -8.1 to -5.0, -4.7 to -3.0, -4.5 to -1.9 bp per SD in 2020-22 / 2023 / 2024; winsorized -4.7 to -2.9, -4.1 to -2.7, -3.8 to -1.4), and in 6 / 6 / 4 of six under ranks (-1.0 to -0.6, -0.8 to -0.4, -0.7 to -0.3 percentile points of forward-return rank per SD of feature rank). **Ask side:** positive in 2020-22 (raw +1.6 to +4.5, all six exclude zero; winsorized +0.3 to +2.6, five of six), absent in 2023 (raw -2.0 to +1.0, none positive, one negative; winsorized none excludes zero), and mixed in 2024 (raw -0.8 to +2.7, three of six positive; winsorized four of six). The marginal Spearman correlation of these features with the 60 s return (no baselines) is about 0.00 to -0.02: the association is a *partial* one given the baselines and event-day fixed effects, not a marginal rank correlation.

**Post-hoc robustness of the near-band cells (60 s).**

| slice | side | band | feature | variant | coef [CI] | n | tickers |
|---|---|---|---|---|---|---|---|
| 2020-22 | bid | <0.5 | aged | raw | -7.31 [-10.44, -4.52] | 282,253 | 254 |
| 2020-22 | bid | <0.5 | aged | winsorized 1/99 | -4.29 [-5.10, -3.39] | 282,253 | 254 |
| 2020-22 | bid | <0.5 | aged | ranks (y in percentile points, feature rank) | -0.87 [-1.08, -0.62] | 282,253 | 254 |
| 2020-22 | bid | <0.5 | age | raw | -8.09 [-11.86, -5.12] | 282,253 | 254 |
| 2020-22 | bid | <0.5 | age | winsorized 1/99 | -4.72 [-5.66, -3.70] | 282,253 | 254 |
| 2020-22 | bid | <0.5 | age | ranks (y in percentile points, feature rank) | -1.02 [-1.22, -0.81] | 282,253 | 254 |
| 2020-22 | bid | 0.5-1 | aged | raw | -6.75 [-9.68, -4.20] | 326,425 | 255 |
| 2020-22 | bid | 0.5-1 | aged | winsorized 1/99 | -4.12 [-4.99, -3.13] | 326,425 | 255 |
| 2020-22 | bid | 0.5-1 | aged | ranks (y in percentile points, feature rank) | -0.83 [-1.07, -0.57] | 326,425 | 255 |
| 2020-22 | bid | 0.5-1 | age | raw | -6.56 [-10.06, -3.57] | 326,425 | 255 |
| 2020-22 | bid | 0.5-1 | age | winsorized 1/99 | -3.34 [-4.18, -2.33] | 326,425 | 255 |
| 2020-22 | bid | 0.5-1 | age | ranks (y in percentile points, feature rank) | -0.70 [-0.93, -0.42] | 326,425 | 255 |
| 2020-22 | bid | 1-2 | aged | raw | -5.39 [-7.78, -3.15] | 404,840 | 257 |
| 2020-22 | bid | 1-2 | aged | winsorized 1/99 | -3.87 [-4.60, -3.04] | 404,840 | 257 |
| 2020-22 | bid | 1-2 | aged | ranks (y in percentile points, feature rank) | -0.99 [-1.19, -0.78] | 404,840 | 257 |
| 2020-22 | bid | 1-2 | age | raw | -5.03 [-8.16, -2.38] | 404,840 | 257 |
| 2020-22 | bid | 1-2 | age | winsorized 1/99 | -2.85 [-3.63, -2.00] | 404,840 | 257 |
| 2020-22 | bid | 1-2 | age | ranks (y in percentile points, feature rank) | -0.62 [-0.79, -0.42] | 404,840 | 257 |
| 2020-22 | ask | <0.5 | aged | raw | 3.75 [1.76, 5.48] | 279,275 | 255 |
| 2020-22 | ask | <0.5 | aged | winsorized 1/99 | 2.62 [1.72, 3.38] | 279,275 | 255 |
| 2020-22 | ask | <0.5 | aged | ranks (y in percentile points, feature rank) | 0.31 [0.07, 0.52] | 279,275 | 255 |
| 2020-22 | ask | <0.5 | age | raw | 3.23 [0.56, 5.52] | 279,275 | 255 |
| 2020-22 | ask | <0.5 | age | winsorized 1/99 | 2.24 [1.34, 3.09] | 279,275 | 255 |
| 2020-22 | ask | <0.5 | age | ranks (y in percentile points, feature rank) | 0.24 [-0.03, 0.46] | 279,275 | 255 |
| 2020-22 | ask | 0.5-1 | aged | raw | 3.54 [1.43, 5.86] | 321,242 | 254 |
| 2020-22 | ask | 0.5-1 | aged | winsorized 1/99 | 1.59 [0.88, 2.25] | 321,242 | 254 |
| 2020-22 | ask | 0.5-1 | aged | ranks (y in percentile points, feature rank) | 0.10 [-0.13, 0.34] | 321,242 | 254 |
| 2020-22 | ask | 0.5-1 | age | raw | 4.46 [2.07, 7.24] | 321,242 | 254 |
| 2020-22 | ask | 0.5-1 | age | winsorized 1/99 | 1.98 [1.16, 2.83] | 321,242 | 254 |
| 2020-22 | ask | 0.5-1 | age | ranks (y in percentile points, feature rank) | 0.12 [-0.11, 0.36] | 321,242 | 254 |
| 2020-22 | ask | 1-2 | aged | raw | 1.59 [0.01, 3.53] | 399,770 | 256 |
| 2020-22 | ask | 1-2 | aged | winsorized 1/99 | 0.32 [-0.35, 0.87] | 399,770 | 256 |
| 2020-22 | ask | 1-2 | aged | ranks (y in percentile points, feature rank) | 0.05 [-0.13, 0.22] | 399,770 | 256 |
| 2020-22 | ask | 1-2 | age | raw | 3.64 [1.65, 6.37] | 399,770 | 256 |
| 2020-22 | ask | 1-2 | age | winsorized 1/99 | 1.87 [1.08, 2.60] | 399,770 | 256 |
| 2020-22 | ask | 1-2 | age | ranks (y in percentile points, feature rank) | 0.19 [-0.02, 0.41] | 399,770 | 256 |
| 2023 | bid | <0.5 | aged | raw | -4.61 [-6.25, -2.80] | 76,733 | 110 |
| 2023 | bid | <0.5 | aged | winsorized 1/99 | -4.13 [-5.58, -2.54] | 76,733 | 110 |
| 2023 | bid | <0.5 | aged | ranks (y in percentile points, feature rank) | -0.69 [-1.12, -0.22] | 76,733 | 110 |
| 2023 | bid | <0.5 | age | raw | -4.67 [-6.80, -2.32] | 76,733 | 110 |
| 2023 | bid | <0.5 | age | winsorized 1/99 | -3.98 [-5.79, -1.80] | 76,733 | 110 |
| 2023 | bid | <0.5 | age | ranks (y in percentile points, feature rank) | -0.78 [-1.26, -0.25] | 76,733 | 110 |
| 2023 | bid | 0.5-1 | aged | raw | -4.37 [-6.20, -2.66] | 95,900 | 112 |
| 2023 | bid | 0.5-1 | aged | winsorized 1/99 | -3.95 [-5.30, -2.55] | 95,900 | 112 |
| 2023 | bid | 0.5-1 | aged | ranks (y in percentile points, feature rank) | -0.78 [-1.17, -0.40] | 95,900 | 112 |
| 2023 | bid | 0.5-1 | age | raw | -3.41 [-5.03, -1.57] | 95,900 | 112 |
| 2023 | bid | 0.5-1 | age | winsorized 1/99 | -2.92 [-4.19, -1.54] | 95,900 | 112 |
| 2023 | bid | 0.5-1 | age | ranks (y in percentile points, feature rank) | -0.53 [-0.96, -0.15] | 95,900 | 112 |
| 2023 | bid | 1-2 | aged | raw | -3.87 [-5.58, -2.19] | 127,098 | 111 |
| 2023 | bid | 1-2 | aged | winsorized 1/99 | -3.54 [-4.96, -1.98] | 127,098 | 111 |
| 2023 | bid | 1-2 | aged | ranks (y in percentile points, feature rank) | -0.63 [-0.95, -0.23] | 127,098 | 111 |
| 2023 | bid | 1-2 | age | raw | -3.03 [-4.48, -1.45] | 127,098 | 111 |
| 2023 | bid | 1-2 | age | winsorized 1/99 | -2.65 [-3.95, -1.19] | 127,098 | 111 |
| 2023 | bid | 1-2 | age | ranks (y in percentile points, feature rank) | -0.44 [-0.79, -0.04] | 127,098 | 111 |
| 2023 | ask | <0.5 | aged | raw | 0.97 [-1.38, 3.13] | 76,035 | 110 |
| 2023 | ask | <0.5 | aged | winsorized 1/99 | 1.43 [-0.51, 3.35] | 76,035 | 110 |
| 2023 | ask | <0.5 | aged | ranks (y in percentile points, feature rank) | 0.13 [-0.43, 0.70] | 76,035 | 110 |
| 2023 | ask | <0.5 | age | raw | 0.12 [-2.69, 2.37] | 76,035 | 110 |
| 2023 | ask | <0.5 | age | winsorized 1/99 | 0.56 [-1.52, 2.38] | 76,035 | 110 |
| 2023 | ask | <0.5 | age | ranks (y in percentile points, feature rank) | -0.14 [-0.75, 0.39] | 76,035 | 110 |
| 2023 | ask | 0.5-1 | aged | raw | -0.18 [-1.94, 1.60] | 93,677 | 112 |
| 2023 | ask | 0.5-1 | aged | winsorized 1/99 | 0.57 [-0.89, 2.18] | 93,677 | 112 |
| 2023 | ask | 0.5-1 | aged | ranks (y in percentile points, feature rank) | -0.02 [-0.42, 0.42] | 93,677 | 112 |
| 2023 | ask | 0.5-1 | age | raw | 0.28 [-1.98, 2.49] | 93,677 | 112 |
| 2023 | ask | 0.5-1 | age | winsorized 1/99 | 0.88 [-0.86, 2.57] | 93,677 | 112 |
| 2023 | ask | 0.5-1 | age | ranks (y in percentile points, feature rank) | -0.05 [-0.47, 0.43] | 93,677 | 112 |
| 2023 | ask | 1-2 | aged | raw | -1.95 [-3.69, -0.41] | 124,757 | 112 |
| 2023 | ask | 1-2 | aged | winsorized 1/99 | -1.26 [-2.73, 0.07] | 124,757 | 112 |
| 2023 | ask | 1-2 | aged | ranks (y in percentile points, feature rank) | -0.18 [-0.57, 0.17] | 124,757 | 112 |
| 2023 | ask | 1-2 | age | raw | -0.32 [-2.19, 1.40] | 124,757 | 112 |
| 2023 | ask | 1-2 | age | winsorized 1/99 | -0.26 [-1.82, 1.08] | 124,757 | 112 |
| 2023 | ask | 1-2 | age | ranks (y in percentile points, feature rank) | -0.25 [-0.73, 0.14] | 124,757 | 112 |
| 2024 | bid | <0.5 | aged | raw | -4.53 [-6.88, -2.28] | 85,168 | 110 |
| 2024 | bid | <0.5 | aged | winsorized 1/99 | -3.75 [-5.41, -2.01] | 85,168 | 110 |
| 2024 | bid | <0.5 | aged | ranks (y in percentile points, feature rank) | -0.33 [-0.75, 0.19] | 85,168 | 110 |
| 2024 | bid | <0.5 | age | raw | -4.44 [-6.78, -2.44] | 85,168 | 110 |
| 2024 | bid | <0.5 | age | winsorized 1/99 | -3.30 [-5.00, -1.64] | 85,168 | 110 |
| 2024 | bid | <0.5 | age | ranks (y in percentile points, feature rank) | -0.49 [-0.89, -0.11] | 85,168 | 110 |
| 2024 | bid | 0.5-1 | aged | raw | -4.38 [-6.54, -2.57] | 97,047 | 111 |
| 2024 | bid | 0.5-1 | aged | winsorized 1/99 | -3.80 [-5.32, -2.33] | 97,047 | 111 |
| 2024 | bid | 0.5-1 | aged | ranks (y in percentile points, feature rank) | -0.65 [-1.04, -0.23] | 97,047 | 111 |
| 2024 | bid | 0.5-1 | age | raw | -4.40 [-7.29, -2.29] | 97,047 | 111 |
| 2024 | bid | 0.5-1 | age | winsorized 1/99 | -3.23 [-4.81, -1.75] | 97,047 | 111 |
| 2024 | bid | 0.5-1 | age | ranks (y in percentile points, feature rank) | -0.60 [-1.01, -0.22] | 97,047 | 111 |
| 2024 | bid | 1-2 | aged | raw | -3.89 [-5.52, -2.36] | 128,468 | 111 |
| 2024 | bid | 1-2 | aged | winsorized 1/99 | -3.00 [-4.00, -1.83] | 128,468 | 111 |
| 2024 | bid | 1-2 | aged | ranks (y in percentile points, feature rank) | -0.64 [-0.91, -0.32] | 128,468 | 111 |
| 2024 | bid | 1-2 | age | raw | -1.89 [-3.83, -0.35] | 128,468 | 111 |
| 2024 | bid | 1-2 | age | winsorized 1/99 | -1.35 [-2.67, -0.21] | 128,468 | 111 |
| 2024 | bid | 1-2 | age | ranks (y in percentile points, feature rank) | -0.26 [-0.61, 0.07] | 128,468 | 111 |
| 2024 | ask | <0.5 | aged | raw | 2.09 [0.54, 3.77] | 83,924 | 110 |
| 2024 | ask | <0.5 | aged | winsorized 1/99 | 2.74 [1.43, 4.18] | 83,924 | 110 |
| 2024 | ask | <0.5 | aged | ranks (y in percentile points, feature rank) | 0.44 [0.05, 0.83] | 83,924 | 110 |
| 2024 | ask | <0.5 | age | raw | 1.69 [-0.00, 3.50] | 83,924 | 110 |
| 2024 | ask | <0.5 | age | winsorized 1/99 | 1.98 [0.56, 3.60] | 83,924 | 110 |
| 2024 | ask | <0.5 | age | ranks (y in percentile points, feature rank) | 0.35 [-0.07, 0.71] | 83,924 | 110 |
| 2024 | ask | 0.5-1 | aged | raw | 1.84 [0.28, 3.44] | 95,135 | 111 |
| 2024 | ask | 0.5-1 | aged | winsorized 1/99 | 1.72 [0.49, 2.95] | 95,135 | 111 |
| 2024 | ask | 0.5-1 | aged | ranks (y in percentile points, feature rank) | -0.03 [-0.42, 0.30] | 95,135 | 111 |
| 2024 | ask | 0.5-1 | age | raw | 2.68 [0.71, 4.75] | 95,135 | 111 |
| 2024 | ask | 0.5-1 | age | winsorized 1/99 | 1.55 [0.17, 3.02] | 95,135 | 111 |
| 2024 | ask | 0.5-1 | age | ranks (y in percentile points, feature rank) | -0.06 [-0.43, 0.30] | 95,135 | 111 |
| 2024 | ask | 1-2 | aged | raw | -0.79 [-2.32, 0.87] | 127,434 | 111 |
| 2024 | ask | 1-2 | aged | winsorized 1/99 | -0.71 [-1.79, 0.47] | 127,434 | 111 |
| 2024 | ask | 1-2 | aged | ranks (y in percentile points, feature rank) | -0.15 [-0.42, 0.18] | 127,434 | 111 |
| 2024 | ask | 1-2 | age | raw | 1.49 [-0.42, 3.31] | 127,434 | 111 |
| 2024 | ask | 1-2 | age | winsorized 1/99 | 0.65 [-0.62, 1.88] | 127,434 | 111 |
| 2024 | ask | 1-2 | age | ranks (y in percentile points, feature rank) | -0.16 [-0.44, 0.14] | 127,434 | 111 |

**Effect size.** A 1 SD move of the bid-side near-band `aged` share (SD about 0.31 within event-day) goes with about -4 bp (winsorized) to -7 bp (raw) in the 60 s forward return, which has a within-event-day SD of about 217 bp and sits against a median spread of about 50 bp: roughly 8-15% of the spread, 2-3% of one return SD. No cost or fill was modelled here, so no net statement is made.

**First-seen and premarket.** 2020-22 first-seen tickers (79 t): 39 return cells exclude zero (placebo 5); the sign of the 64 stage-2 cells is kept in 98% of cases. 2023 and 2024 first-seen (12 and 10 tickers): sign checks only. Premarket (04:05-09:30; `cells_PRE.csv`, `PRE_*` tables; far fewer valid snapshots because the consolidated mid, sigma and touches are often missing): 42 of 108 return cells exclude zero in 2020-22 (placebo 13), 26 in 2023 (placebo 8), 32 in 2024 (placebo 9); premarket pull hazards have the same age and distance shape (25.1% under 10 s to 0.15% over an hour, 2020-22) and were not analysed further.

**Key cells, 60 s forward return, bp per SD of feature [95% ticker-cluster CI], snapshots / tickers** (all 108 cells per slice: `artifacts/q3_<slice>/cells_RTH.csv`, charts `06_q3_forest_*`).

| cell (side band feature) | 2020-22 | 2023 | 2024 | 2020-22 first-seen | 2023 first-seen | 2024 first-seen |
|---|---|---|---|---|---|---|
| ask 1-2 age | 3.6 [1.7, 6.4] n=399,770/256t | -0.3 [-2.2, 1.4] n=124,757/112t | 1.5 [-0.4, 3.3] n=127,434/111t | 1.0 [-4.3, 5.6] n=93,173/77t | 1.6 [-1.6, 5.0] n=12,389/12t | -0.1 [-6.1, 4.2] n=7,682/10t |
| ask <0.5 age | 3.2 [0.6, 5.5] n=279,275/255t | 0.1 [-2.7, 2.4] n=76,035/110t | 1.7 [-0.0, 3.5] n=83,924/110t | -0.6 [-8.8, 4.4] n=68,340/77t | -2.2 [-7.1, 1.2] n=8,537/12t | 0.9 [-4.3, 9.9] n=4,096/10t |
| ask >=8 age | 5.6 [3.2, 8.3] n=504,182/257t | 4.7 [-0.8, 10.4] n=168,251/112t | -0.3 [-5.4, 4.6] n=166,187/112t | 1.6 [-6.7, 7.2] n=117,636/79t | 2.9 [-4.6, 16.0] n=16,371/12t | -12.3 [-54.7, 10.3] n=10,887/10t |
| bid 1-2 age | -5.0 [-8.2, -2.4] n=404,840/257t | -3.0 [-4.5, -1.4] n=127,098/111t | -1.9 [-3.8, -0.4] n=128,468/111t | -3.2 [-7.0, 2.3] n=95,979/78t | -6.5 [-11.8, -1.0] n=12,202/12t | 0.2 [-2.1, 6.4] n=7,181/10t |
| bid <0.5 age | -8.1 [-11.9, -5.1] n=282,253/254t | -4.7 [-6.8, -2.3] n=76,733/110t | -4.4 [-6.8, -2.4] n=85,168/110t | -7.1 [-12.0, -3.4] n=69,426/76t | -5.1 [-13.0, -1.0] n=8,340/12t | -7.8 [-17.7, 3.5] n=4,271/10t |
| bid >=8 age | -0.7 [-3.5, 2.1] n=504,000/257t | 0.4 [-4.4, 4.9] n=168,243/112t | 0.9 [-3.2, 4.7] n=166,150/112t | -3.0 [-11.6, 5.2] n=117,533/79t | -1.5 [-12.8, 6.1] n=16,364/12t | 0.4 [-4.4, 17.0] n=10,884/10t |
| ask 1-2 aged | 1.6 [0.0, 3.5] n=399,770/256t | -2.0 [-3.7, -0.4] n=124,757/112t | -0.8 [-2.3, 0.9] n=127,434/111t | 0.8 [-1.3, 2.8] n=93,173/77t | -0.7 [-4.3, 2.5] n=12,389/12t | -3.4 [-7.9, 2.7] n=7,682/10t |
| ask <0.5 aged | 3.7 [1.8, 5.5] n=279,275/255t | 1.0 [-1.4, 3.1] n=76,035/110t | 2.1 [0.5, 3.8] n=83,924/110t | 1.3 [-2.7, 4.5] n=68,340/77t | -0.8 [-4.9, 1.9] n=8,537/12t | 1.8 [-3.6, 6.7] n=4,096/10t |
| ask >=8 aged | -0.7 [-2.1, 0.7] n=504,182/257t | -1.2 [-4.5, 1.9] n=168,251/112t | 0.1 [-2.8, 2.8] n=166,187/112t | -0.9 [-3.9, 1.9] n=117,636/79t | 1.6 [-8.7, 8.4] n=16,371/12t | -0.5 [-16.7, 18.4] n=10,887/10t |
| bid 1-2 aged | -5.4 [-7.8, -3.1] n=404,840/257t | -3.9 [-5.6, -2.2] n=127,098/111t | -3.9 [-5.5, -2.4] n=128,468/111t | -4.2 [-8.3, 0.6] n=95,979/78t | -3.6 [-8.2, 4.7] n=12,202/12t | -2.6 [-5.2, 3.5] n=7,181/10t |
| bid <0.5 aged | -7.3 [-10.4, -4.5] n=282,253/254t | -4.6 [-6.2, -2.8] n=76,733/110t | -4.5 [-6.9, -2.3] n=85,168/110t | -7.4 [-14.4, -2.9] n=69,426/76t | -2.2 [-5.4, 0.4] n=8,340/12t | -8.1 [-14.7, -0.5] n=4,271/10t |
| bid >=8 aged | -2.4 [-3.5, -1.2] n=504,000/257t | -1.8 [-3.9, 0.7] n=168,243/112t | -1.2 [-3.0, 1.1] n=166,150/112t | -2.5 [-4.5, -0.5] n=117,533/79t | 1.2 [-2.1, 6.2] n=16,364/12t | -6.0 [-13.8, 1.0] n=10,884/10t |
| ask 1-2 rel | -0.9 [-1.6, -0.3] n=504,305/257t | -2.6 [-4.0, -1.4] n=168,258/112t | -1.0 [-2.0, 0.2] n=166,216/112t | -0.5 [-2.1, 0.9] n=117,652/79t | -3.3 [-7.8, -0.5] n=16,373/12t | -3.0 [-7.7, 0.4] n=10,887/10t |
| ask <0.5 rel | 0.4 [-0.7, 1.2] n=504,305/257t | -1.5 [-4.1, 0.1] n=168,258/112t | -0.9 [-3.2, 0.8] n=166,216/112t | 0.1 [-2.3, 2.3] n=117,652/79t | -3.0 [-5.9, -0.6] n=16,373/12t | 1.0 [-1.7, 4.2] n=10,887/10t |
| ask >=8 rel | -14.0 [-21.0, -7.7] n=504,305/257t | -13.2 [-26.5, -2.4] n=168,258/112t | -15.2 [-28.4, -1.7] n=166,216/112t | -0.4 [-10.9, 17.1] n=117,652/79t | -27.1 [-56.1, -7.7] n=16,373/12t | -61.0 [-197.0, 28.1] n=10,887/10t |
| bid 1-2 rel | -0.4 [-1.3, 0.4] n=504,305/257t | -0.1 [-0.9, 0.9] n=168,258/112t | 0.0 [-0.9, 1.1] n=166,216/112t | -1.9 [-4.3, 0.2] n=117,652/79t | -1.1 [-3.6, 1.5] n=16,373/12t | -0.7 [-2.7, 2.1] n=10,887/10t |
| bid <0.5 rel | 1.9 [1.0, 2.8] n=504,305/257t | -0.9 [-3.2, 1.3] n=168,258/112t | 0.8 [-1.0, 2.4] n=166,216/112t | 2.6 [0.9, 4.4] n=117,652/79t | -3.0 [-5.3, 0.3] n=16,373/12t | 3.6 [-0.4, 11.7] n=10,887/10t |
| bid >=8 rel | -20.8 [-26.8, -15.9] n=504,305/257t | -18.1 [-25.9, -12.2] n=168,258/112t | -17.7 [-25.5, -10.1] n=166,216/112t | -11.4 [-21.0, -1.3] n=117,652/79t | -7.6 [-23.6, 0.2] n=16,373/12t | -60.5 [-98.4, -2.6] n=10,887/10t |

**Quintile displays (chart 07, `07_q3_quintiles_h60.html`).** Pre-specified display cells (1-2 sigma-minutes band, relative size and aged share, each side): the mean 60 s return by feature quintile with n per bin; no event-day demeaning in the display, so its levels differ from the regression coefficients.

## 6. Controls: what they showed

**Q1 positive control (book mechanics).** The first fill of an order happened at the order's own Nasdaq touch for 99.6-99.7% of orders in the 2020-22, 2023 and 2024 slices (98.7-99.5% in the first-seen subsets; n orders with a fill in section 5). Fill hazard falls steeply with ticks from the touch (table in 5.1). The control passes. A first version measured the touch at the start of the 10 s window and gave only about 50% (price walks to the order, and a sweep reaches deeper levels after shallower ones are removed); that was a measurement error of the control, not of the book, and the control was redefined at the fill instant (Deviations, D3).

**Q1 negative control (placebo distance).** The curve of pull hazard against vol-normalised distance (chart 04, real distance) flattens when distance and approach are taken from the snapshot 1,800 s later: for large orders, "approaching minus flat" and "receding minus flat" are 0.14 and 0.25 pp per 10 s on the placebo against 0.95 and 1.58 pp on the real distance (2020-22; all four with n and intervals in 5.2).

**Q3 positive control.** Trailing log sigma predicts |forward return| clearly at every horizon (coefficient intervals exclude zero; table 5.4a), so the design can detect an effect of that kind at this n.

**Q3 negative control (cross-day pairing).** The cross-day placebo is flat for the volatility control (intervals include zero at all horizons) and excludes zero in a minority of the 108 return cells per slice (table 5.4b). For excursion outcomes in the smaller slices the placebo rejection rate is above the nominal 5% (up to 17% of cells in 2023), so excursion intervals are somewhat anti-conservative.

**Not a null: the within-day 30-minute shift.** Pairing features with the outcome 1,800 s later on the same event-day gives a clearly non-zero volatility coefficient (table 5.4a): volatility, size and book age persist for longer than 30 minutes. A first version of this study used that shift as its negative control; it flagged 35 of 108 cells in the placebo and was replaced (Deviations, D2).

**Spearman column.** The Spearman correlation of within-event-day deviations carries no baselines, so it keeps the common time-of-day structure: the cross-day pairing gives rho 0.03-0.05 for the volatility control with an interval excluding 0. It is a robustness read of the coefficient's sign under heavy tails (the 60 s forward return has a within-event-day SD of about 217 bp against a median 60 s move implied by sigma of about 61 bp), not a null-calibrated statistic.

## 7. Every configuration tried

- Q1: one configuration per outcome (pull / fill / mod), one-way tables by 11 axes (age, remaining USD, relative size, vol distance, bp distance, own-touch ticks, orders ahead, round ladder, whole dollar, side, phase), 3 two-way tables, one joint linear-probability model (24 terms), pull-on-approach (6 distance bins x 3 approach states x large / other, real and placebo), fate at arrival (25 bp, USD >= 250). All in `artifacts/q1_<slice>/`. Slices: 2020-22, 2023, 2024, each also first-seen only; RTH and premarket (`PRE_*`) variants.
- Q3: 324 cells x (real, placebo) per slice and phase, plus controls, baselines and quintile displays (`artifacts/q3_<slice>/`, `q3_summary.json`, `q3_key_cells_h60.csv`). No cell was dropped.
- Specification changes made while building (all before the stage-2, stage-3 and stage-4 reads; listed in Deviations): D1-D9.

## 8. Deviations from the pre-specification (and other corrections)

| # | What | When / why | Effect |
|---|---|---|---|
| D1 | Config said stage 1 has 25 events; the list holds 26 rows (25 unique event-days: LYRA 2022-04-11 listed twice) | clerical, found when the list was frozen | none on results |
| D2 | Q3 specification: (a) time-of-day and event-day fixed effects added; (b) the within-day 30-minute shift replaced by the cross-day pairing as the primary negative control; (c) log traded USD added as a baseline | all three on the 25-event stage-1 read, before stages 2-4. (a) and (b): the first shifted placebo flagged 23 of 108 cells (21%), and with the fixed effects 35 of 108, because state persists over 30 minutes; the cross-day pairing flagged 4-5 of 108. (c): `rel` has traded USD in its denominator, so it is mechanically tied to recent activity. **Stage-1 real-pairing results were visible when (c) was chosen**; the argument for it is the denominator, but the order of events is as stated | the Q3 specification of record is the final one; the stage-2/3/4 reads used it unchanged |
| D3 | Q1 positive control moved from "touch at the window start" (about 50% of fill rows) to "touch at the order's first fill message" (99.6%) | stage-1 read; a measurement error in the control | control now at the right instant |
| D4 | Q1 rows thinned to 25,000 per event-day (weights compensated) for stages 2-4 | memory; seeded by a CRC of the event key | `n_rows` counts thinned rows; point estimates unbiased, intervals slightly wider than with every row |
| D5 | Q3 `rel` uses max(traded USD, 100) as denominator | zero-flow minutes | affects only snapshots with almost no tape |
| D6 | The ranked sample lists LYRA 2022-04-11 twice; the first loader read it twice (double weight in stage 1 and stage 2). Loader now drops duplicate (ticker, date) rows; the stage-2 Q1 and Q3 reads were **re-run** (stage 2 first-seen reads were unaffected: LYRA is not first-seen) and the superseded stage-2 outputs, together with the stage-1 development outputs (not re-run), were moved to `artifacts/_superseded_dup_LYRA/` | found at report time, after the 2023 and 2024 reads (which have no duplicates) | stage 2 numbers below are the re-run; `data.py` therefore differs from the pre-2024 freeze hash (`artifacts/freeze_before_2024.json`) by this dedupe only |
| D7 | Fate-at-arrival counts orders >= 250 USD at add, priced > 25 bp from the mid when added | pre-specified in the config only as "large orders"; the all-size table is what is reported, with the large subset beside it | none |
| D8 | Stage 3 (2023) was read once for Q1 and Q3 as the check; stage 4 (2024) once | per the plan | none |
| D9 | Post-hoc sensitivity analysis (winsorized and rank versions of the near-band cells at 60 s) added after the Q3 coefficients and the near-zero marginal Spearman correlations were seen | to test whether the bid-side association is carried by fat tails; labelled post-hoc; not part of the pre-specification | read as a robustness check of the pre-specified cells, not as a new test |

## 9. Limitations

- **One venue.** Nasdaq's book is a minority of the market's resting interest; an order that leaves Nasdaq may have moved, not vanished. "Pulled" means left the Nasdaq book without a Nasdaq fill.
- **Replaces are invisible.** Cancel + add replaces look like a pull followed by a new order, so pull hazards of young orders (about a third of orders under 10 s old are pulled in the next 10 s) partly measure re-quoting, not withdrawal of interest. A pull is not evidence of spoofing or of intent.
- **Timestamps.** The kernel uses `ts_recv`. Snapshots every 10 s; sub-second dynamics are not resolved. Windows are (u, u + 10 s].
- **The selection of the archive** (A13): spine-selected momentum days only; all-day volume floor; the rejected population is not measurable.
- **No hidden or non-displayed orders, no queue priority beyond insertion order, no odd-lot handling beyond the order's own size.**
- **Consolidated price path** is the SIP last valid quote at 1 s; stale or locked quotes in thin names add noise (heavy tails in the forward returns).
- **Q3 is observational, with limited control of confounders.** Baselines and event-day fixed effects remove the controlled ones; unmodelled state (news, halts, other venues) remains. The cross-day placebo rejection rate above 5% for excursions shows the intervals are not perfectly calibrated.
- **Effect sizes are small relative to costs** (section 5.4); the sample is the momentum-event population, not all stocks.
- Premarket tables exist but were not analysed beyond counts; premarket snapshots have far more missing mids and touches (section 2).
- **Chart palette:** Okabe-Ito subset, at most four series per chart; no automated accessibility validator was available offline, so none was run.

## 10. What this study does NOT show

- It does not show that any resting-order property is tradeable, profitable, or reopens D24/D25. No trade, cost or fill was simulated.
- It does not show a mechanism. Why bid-side older depth is followed by lower returns (5.4) is not identified here; several explanations (stale quotes being picked off, re-quoting after moves, composition of who rests where, Nasdaq-specific routing) are consistent with the tables and none is tested.
- It does not measure price behaviour at a level (arrival, contact, break, reject, dwell, absorption): that is the other fork's work.
- It does not show that large resting orders are spoofs, or that they are real intent.
- It does not show effects for other venues' books, for non-momentum names, or for 2025 (sealed).
- The 2020-22 slice is not virgin for MBO (other plans touched it); the 2023 and 2024 slices were first read for outcomes here, once each.

## 11. Implications for a long-only level-based strategy (options for Cooper, not recommendations)

1. **Survival is mostly a function of age and vol-normalised distance; size and round price are smaller adjustments.** A level-based entry or exit that depends on a resting order still being there could weight orders older than a few minutes and farther than about 1-2 sigma-minutes from the mid: under 10 s old 34% are pulled per 10 s, 10-30 s 16%, and within 0.5 sigma-minutes of the mid 26% (2020-22). A target level built from an order younger than a minute is mostly a target on a quote that will be gone (of orders priced > 25 bp away whose price is later reached, only about 4-5% are still resting then).
2. **"Pull on approach" is not a distinguishing feature of large orders in these data**; if a strategy assumed heavy asks vanish as price nears, the measured pattern is different (5.2): large orders near the mid are pulled less than other orders in every approach state and most when the mid moves away. Treat any "wall disappeared" signal as one that also fires when price moves away.
3. **Round-price orders are pulled less often** (2.7% against 7.0% per 10 s unadjusted; -1.5 pp in the joint model that holds age, distance, size and phase fixed; whole-dollar 1.6%): a round-number order is a longer-lived level than a non-round one of the same age and distance.
4. **Near-touch bid-side book age carries a small negative association** with the 10-300 s forward return (5.4c; present in all three slices: all six near-band bid cells exclude zero under raw and winsorized outcomes, and under rank outcomes in 2020-22 and 2023, 4 of 6 in 2024) of about -2 to -8 bp per SD at 60 s, against a median spread of about 50 bp and a 60 s return SD of about 217 bp; the ask-side counterpart did not replicate. As a filter or tie-breaker it is a small shift in a very noisy outcome; as a stand-alone entry it would need an effect roughly an order of magnitude larger. A strategy test would need the Terminal's `feed.mbo` extended with per-order age and band structure (a new causal column set with tests, per the SOP); this study's module is an offline measurement, not that extension.
5. **If the level_crossings fork finds that price behaviour at heavy levels depends on level age or order count,** `replay.py`'s order table (`O`) and snapshot table (`S`) already carry the per-level fields (age, orders ahead, level size, band USD) and may be reused read-only after its test (`tests/test_replay.py`, brute-force loop on a synthetic stream).

## 12. Reproduction

```
set PYTHONPATH=E:/Trading Research        (venv interpreter: E:/Trading Research/.venv/Scripts/python.exe)
python research/databento_mbo/resting_orders/events.py                                   # freeze the event list (already frozen; do not re-run)
python -m research.databento_mbo.resting_orders.run_build stage2|stage3|stage4           # per-event tables -> Terminal/replay_terminal/cache/mbo_orders (resumable, <= 2 workers)
python -m research.databento_mbo.resting_orders.run_q1 stage2 --max-rows 25000 [--first-seen]
python -m research.databento_mbo.resting_orders.run_q3 stage2 [--first-seen]
python -m research.databento_mbo.resting_orders.q1_summary ; python -m research.databento_mbo.resting_orders.q3_summary
python -m research.databento_mbo.resting_orders.charts stage2|stage3|stage4              # -> results/databento_mbo/resting_orders/charts/<stage>/
python -m pytest research/databento_mbo/resting_orders/tests/test_replay.py             # kernel vs plain-Python brute force (3 seeds)
```
Artifacts: `artifacts/q1_<slice>/*.csv` (one table per file), `fate_at_arrival_orders.csv.gz` (one row per order with an arrival, gzip-compressed because it is up to a million rows per slice; reproducible with `run_q1`), `artifacts/q3_<slice>/`, `q1_summary` / `q3_summary` outputs, `event_list.json`, `freeze_before_2024.json`, build logs, `_superseded_dup_LYRA/` (outputs replaced by D6, kept for the record).

Build time: about 1-5 s per event-day; Q1 on stage 2 about 20 minutes, Q3 on stage 2 about 17 minutes (loaded machine). Cache versions: replay VERSION 2. Hashes of code and config before the 2024 read: `artifacts/freeze_before_2024.json`.

**Which of the three homes was used.** An offline research module (`research/databento_mbo/resting_orders/`, own cache `Terminal/replay_terminal/cache/mbo_orders/`), **not** an extension of `feed.mbo` or the Terminal: the study needs per-order state that the per-second aggregate feed does not carry, it is a measurement, and no strategy reads it. The module is importable (`from research.databento_mbo.resting_orders import replay, build`), is tested against a brute-force loop (`tests/test_replay.py`: rows, outcome flags, queue position, level counts, band sums, order table exits; the test also caught a bug in its own reference), and does not modify `indicators/_mbo.py` or its caches. If a strategy later needs these columns causally, extending `feed.mbo` is the SOP route and a Cooper decision.

## 13. Chart contract

All charts are Plotly standalone HTML, one per file, with the shared offline `plotly.min.js` in the same folder, per slice in `charts/stage2` (2020-22), `charts/stage3` (2023), `charts/stage4` (2024). Each carries a caption with sample, filters, intervals and config hash. n per bucket is on the chart (text or hover). No smoothing, no dual axes; log axes for hazards; every per-ticker point is drawn (zero-rate tickers cannot sit on a log axis and are counted in the caption).

| # | File | Question | Encoding | n shown | Looks like this if wrong |
|---|---|---|---|---|---|
| 01 | `01_first_fill_at_touch.html` | Do first fills happen at the order's own touch (positive control)? | bars of orders by ticks from own touch at first fill, log y | n per bar | mass spread across many tick distances |
| 02 / 02b / 02c | `02_pull_hazard_by_age.html`, `02b_pull_hazard_by_dist_vol.html`, `02c_pull_hazard_by_rel_flow.html` | How does the 10 s pull hazard change with age, vol-normalised distance, relative size? | per-ticker strip (grey) plus pooled weighted rate with 95% ticker-cluster CI, log y | rows, orders, tickers per bin | flat across bins; pooled rate far from the strip |
| 03 | `03_pull_hazard_size_by_distance.html` | Does pull hazard depend jointly on relative size and distance? | heatmap, text = rate, rows, tickers | per cell | uniform colour |
| 04 | `04_pull_on_approach.html` | Do large orders get pulled more as price approaches, and does it survive the placebo? | lines with CI, large vs other, real vs placebo distance, facet by approach state | per point in hover | large and other overlap; placebo equals real |
| 05 | `05_fate_at_arrival.html` | Are orders still resting when price arrives? | share present by size bin with CI | orders, tickers per bin | share equal across bins and near 1 |
| 06 | `06_q3_forest_{y,mx,mn}{10,60,300}.html` | Which book features carry partial effects on forward return / max / min excursion beyond baselines? | coefficient with CI per cell, real vs cross-day placebo, facet by feature | n and tickers in hover | real intervals straddle zero like the placebo |
| 07 | `07_q3_quintiles_h60.html` | What is the shape of the mean 60 s return across feature quintiles? | quintile means with CI, real vs placebo | n per bin | flat across quintiles |
| 08 | `08_q3_controls.html` | Do the controls behave? | coefficient with CI per horizon | n in hover | positive control undetected, or negative control detected |

Palette: Okabe-Ito subset (blue #0072B2, orange #E69F00, green #009E73, grey #999999), at most four series per chart; no accessibility validator was available offline, so none was run. Three charts were checked as PNG exports through kaleido during development (02, 03, 04, 06); the rest were not exported.
