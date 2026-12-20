# b_panel: cross-name effects and market regime (2020-2022 only)

All prices are quotes: buy at the ask at minute+1 s, sell at the bid, retail fees, entry quote <= 60 s old and a recent print. Unless stated: spread <= 100 bp and >= $100k traded in the prior 30 min.
Cross-session jumps |ln| >= ln 1.8 are excluded (with-flag means are in the s1 output). Intervals: 95%, resampling tickers (tk) and calendar weeks (wk).

## Result
**One candidate, and it is not a cross-name effect: "fresh-shock afternoon".** Names whose event-day dollar volume was at least ~316x their busiest prior session drift up from noon to the close on T+1.

Frozen rule (`run_candidate.py`, tick data only)
1. freshness = log10((T0 RTH $ volume + 1) / (largest RTH $ volume of the three sessions before T0 + 1)); RTH 09:30-16:00 ET. Trade if >= 2.5.
2. On T+1 at 12:00:00 ET require: quote <= 60 s old, spread <= 100 bp, >= $100k traded in the prior 30 min, a print in the prior 3 min. Buy at the ask in force at 12:00:01.
3. Sell at the bid in force at 15:59:00 the same day (later if halted or stale). No stop, no target.

Tick-priced result (`candidate_trades.parquet`, `a_ticks.log`)
| version | n | tickers | days | mean | tk | wk | median | win | ex top 5 tickers | ex top 1% | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **primary, freshness >= 2.5** | 223 | 176 | 201 | **+214** | [74, 367] | [84, 366] | +137 | .58 | +104 | +162 | +130 (61) | +87 (91) | +448 (71) |
| secondary, >= 2 and quiet tape (cnt20 < 8.5) | 217 | 190 | 174 | +207 | [77, 331] | [90, 329] | +97 | .55 | +111 | +161 | +349 (30) | +184 (127) | +183 (60) |
cnt20 = archive events per session over the 20 sessions before T+1 (past only). The secondary is the only place a regime filter helped.

### Attempts to break it
- Dose-response (ticks): >= 1.5 +58 (n 725), 1.75 +72, 2.0 +109 (n 408, tk [23, 214]), 2.25 +166, 2.5 +214, 2.75 +288, 3.0 +249. Minute-grid bands: 2-2.25 was -106 (n 107), 2.25-2.5 +12, so the edge sits above ~2.5. **2020 is negative at thresholds <= 2.0 and flat at 2.25.**
- Entry time (minute grid, >= 2.5): 10:30 +158, 11:00 +195, 11:30 +193, 12:00 +247, 12:30 +161, 13:00 +172, 13:30 +64, 14:00 +5. Noon is the best cell; its neighbours average ~+180.
- Exit time: mean grows through the afternoon (14:00 +55, 15:00 +114, 15:30 +127, 15:45 +179, 15:59 +247); about half comes after 15:30.
- Entry delayed 5 s / 30 s: +212 / +212. 5-minute VWAP in and out with half spreads charged: +195, tk [56, 353].
- Returns clipped at +-2000 bp: +146, tk [38, 258]. Price >= $2: +205. Spread up to 300 bp and $20k volume: +123, tk [8, 245].
- Other freshness definitions (minute grid, >= 2.5): vs T-1 only +138, vs 3-day mean +184, with extended hours +152, vs 3-day max +247 (chosen, so the best of four).
- Tercile splits of the >= 2.5 set on 23 panel features: every one of the 69 cells has a positive mean (`s12.log`).
- Same rule on T+2: +86, tk [-83, 327]; on T+3: -91. On T0 itself the same names lose heavily after the crossing (12:00 to close -738).
- The five largest winners (KALA, GTEC, DUO, SMMT, IPHA) were read on the tape: continuous prints and tight quotes at entry and exit (`hand.log`).
- Shuffling outcomes within setup over 3,670 tail cells: the 99th percentile of the best t is 2.55 vs zero (3.8 vs setup mean). The top-7% freshness cell has 3.05 and 4.33. That covers the one-way scan only, not the later tuning.

### Weak points
- Tuned in sample: threshold, reference window and entry time were picked after looking. Expect less than +214; the >= 2.0 version (+109) is a fairer prior.
- Uneven in time: 2020H1 +18, 2020H2 +177, 2021H1 **-109**, 2021H2 +222, 2022H1 +397, 2022H2 +531. 2022 is about two thirds of the profit.
- Worst 5% of trades average -1,693 bp and the median worst drawdown inside a trade is -395 bp. Nine trades contain a gap of 300 s or more in prints (halt-like); without them (hindsight) the mean is +148, tk [32, 270].
- Size: median $164k traded in the prior 5 min, $1.2M in 30 min, about $2.8k shown at the ask. $5-15k per trade worked over a few minutes is plausible; more is untested. About 75 trades a year.

## Everything else tried
| idea | n | net result |
|---|---|---|
| 33 base setups (T0 crossing, T0 close, T+1..T+3 at six entry times, overnight) | 2,051-4,774 each | all negative, -40 to -432 bp |
| 47 past-only regime features (follow-through after crossings, T0-to-T+1/T+3 returns, event counts, new-high rate, fade, volume; 1-60 sessions), top and bottom fifth, all setups | 3,102 cells | no cell with weekly t > 2 (best 1.6); positive cells are mostly the spring 2020 rebound, 10-19 weeks |
| "Cold regime" then buy T0 close, hold to T+3 | 1,403 | +90, wk [-272, 406]; without Feb-Apr 2020 -84 |
| Trade a setup only while its own recent trades were profitable | 330 rules | best +59, t 1.4 |
| Price, weekday, month, turn of month, crossing time, order of the day, repeat runners, prior event's outcome, gap, volume ratio | 3,029 cells | none above weekly t 2 (the volume ratio led to the candidate). A price effect of +222 vanished once T0's close was replaced by the prior close (look-ahead) |
| Two-way cells (attribute x attribute or regime), chosen on two years, read on the third | 76,603 cells | cells with t > 2 averaged -87 / -64 / -64 in the year left out |
| Known-panel features every 30 min (own and others' returns, ranks, leader state, breadth, time since last crossing) | 4,110 cells | no decile with t > 1.3; most are cost or worse |
| Lead-lag: buy a name after another jumps >= 2%; any name, past-correlated pairs, pairs correlated over the last hour | 420 cells | one cell > 0: +13, n 135, t 0.3. Typical -50 to -140 |
| Rotation when the leader stalls | 1,238-2,623 | -124 to -566 |
| Day's leader near its high / laggard while others run / hot day / cold day / hot regime + leader | 59-2,169 | -498 to +112; the few positive ones have n 69 or 251 and intervals across 0 |
| Walk-forward boosted trees, own features only, hold to close | 2,049 | +16, tk [-13, 47] |
| Same plus panel and regime features | 2,590 | -13, tk [-41, 18]; adding cross-name and regime inputs made it worse |

Configurations looked at: about 91,000 cells (76,603 of them the two-way scan), plus roughly 250 hand-run variants, of which about 120 concern the candidate.

## Files
`run_candidate.py` (rule), `ticks.parquet` (all rows with freshness >= 1.4), `candidate_trades.parquet`, `secondary_trades.parquet`; scans `s2_regime_scan.csv`, `s3_attr_scan.csv`, `s4_selfswitch.csv`, `s5.parquet`, `peers_scan.csv`, `scan_panel.csv`; logs `*.log`; code `lib.py`, `regime.py`, `panel.py`, `peers.py`, `ml.py`, `s*.py`.
To test 2023: `run_candidate.py EVENTS OUT 2` with ticker, date, folder columns (tape.py's year guard must be lifted by the lead). For the secondary rule set KEEP=2 and filter freshness >= 2 and cnt20 < 8.5; cnt20 needs the full event list (env CNT) including the prior 20 sessions.
Caveat: `ticks.parquet` was built from the 1,956 events whose minute-bar freshness is >= 1.3, not all 7,650; the rest were not re-read on ticks.
