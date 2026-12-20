# e_ml: machine-learning search, 5 minutes to the close, 2020-2022 only

# VERDICT (causal rebuild, v2/): CANDIDATE A IS WITHDRAWN. CANDIDATE B IS A NEAR MISS, NOT A CANDIDATE. No models were refrozen.
The first version used information from after the decision minute. Everything below the line "FIRST VERSION" used that flawed table and must not be quoted.
All numbers: net bp, ask 2 s after the decision, bid 15:59:02, fees. Intervals resample whole tickers / days / weeks. Bars for survival were written in v2/PLAN.md before any v2 result.

## Headline: nested annual test (threshold, members, population and exit chosen from 90 options using only earlier data on other tickers)
| test | n | tickers | mean | ticker CI | day CI | week CI | median | ex top 1% | ex top 5 tickers | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Nested annual (headline)** | 274 | 184 | **+78** | [-30, 181] | [-52, 224] | [-63, 217] | +59 | +58 | +24 | 240, +97 | 34, -58 |
| Nested quarterly | 209 | 152 | +188 | [43, 325] | [33, 367] | [25, 372] | +119 | +141 | +93 | 184, +203 | 25, +76 (median -47) |
| Old fixed rule refitted, annual | 264 | 191 | +111 (was +183) | [6, 223] | [-14, 242] | [-21, 252] | +84 | +86 | +46 | 188, +107 | 76, +123 |
| Old fixed rule refitted, quarterly | 363 | 240 | +190 (was +234) | [87, 287] | [77, 315] | [65, 307] | +119 | +154 | +130 | 190, +208 | 60, -7 |

The headline fails the written bar on all three intervals and on 2022. One quarter carries it: 2021Q1 is 143 of its 274 trades at +217; the other 131 average -75 [-200, 54] (ticker). The quarterly version without 2021Q1 is +123 [-145, 438], n=66.
The menu was itself written after the first version was seen, so even the nested numbers lean optimistic.

## What changed in the trades
- None of the 312 / 359 old trades had its own row, entry or exit changed by the fix. The damage came through the fitted models.
- After the refit, the fixed rule keeps 201 of 312 annual ticker-days (111 dropped, 63 added) and 243 of 359 quarterly (116 dropped, 120 added). Same ticker-day AND minute: 106 and 144. A one-third turnover from small data changes means the picks are unstable.
- All four member models fell together (quarterly, score > 200, mean / median): P_yc +159/+106 -> +83/+40; P_yc@2 +192/+114 -> +98/+39; yc +292/+111 -> +215/+88; yc@2 +312/+127 -> +190/+43. Several fixes were made at once, so the share due to the halt flag alone is not known.
- The old filters hid 4,133 T+1..3 decisions averaging -211 bp, against -129 for all. The T+1..3 decisions in or just before a halt (547 priced) average -366. None of the refitted trades was in or just before a halt.

## Ablation and shifted-peer test (one model, P_yc, quarterly, best 500 ticker-days; 08_show.py, ablate.csv)
| version | mean | median | mean without 5 best trades |
|---|---|---|---|
| full, seed 1 / seed 2 | +107 / +106 | +83 / +43 | +65 / +66 |
| without all peer and market-state features | +153 | +44 | +70 |
| without current peers / without market state | +124 / +128 | +28 / +112 | +47 / +85 |
| without daily context | +87 | +53 | +53 |
| without quote features | +64 | +13 | +22 |
| without the name's own intraday path | +42 | -29 | 0 |
| peers limited to T+1..3 names | +79 | +13 | +40 |
| peer + market features from 10 earlier days (5 to 70), average | +99 (range +49 to +160) | +24 (-32 to +47) | +52 |
The model does NOT rest on peer or market-state features: removing them does not hurt. The real ones beat 6 of 10 shifts on the mean, 7 of 10 on the trimmed mean, 10 of 10 on the median (but the two seeds' medians differ by 40). What it uses is the
name's own intraday path and its quotes.

## Candidate B, "peer washout", on the causal table (09_rule.py, 10_rule_t.py, rule.log)
n=369, 242 tickers, +141, ticker [39, 246], day [31, 251], week [51, 220], median +115, ex top 1% +113. 2020 192, +140; 2021 124, +264; **2022 53, -148**.
- For: the peer condition is real here. With peers taken from 10 earlier days it loses 10 of 10 times on mean and median (shifted means -147 to +102). With no peer condition: -36. With peers up: -123.
- Against: without its best 5 days +53 [-54, 157] (day); without 2021Q1 +72 [-56, 192] (day). Grid chosen on earlier years only: 2021 n=86, +280; 2022 n=38, -100; together +163, day CI [-33, 371], week CI [-24, 326].
- It works in the 2020-21 small-cap boom and loses in 2022. Not proposed as a candidate.

## Every place where a value depended on a later minute
Fixed in v2:
1. Decisions dropped when a halt had begun or was about to begin (hl[g], hl[g+1]).
2. "halts" and "t_halt" built from the same flag. Now a gap counts only once it has lasted 5 minutes.
3. Entry filter read the quote 2 s after the decision (ask and its age).
4. Price-basis check used momentum_pct, the day's final high, to drop 15 T0 events (peers and pooled training). Replaced by the opening gap, known at 09:30 (266 events with a >= 1.8x gap now leave the T0 set).
5. Yesterday's-events averages counted an event only if it still had priced rows today, so a name that crossed +30% again in today's first minutes disappeared from them. Event counts likewise needed a priced row in a later session. Both now come from an event table.
6. Exit when halted into the close used the last quote BEFORE the halt. Now: next session's first tradable bid, else first after-hours bid (33 of 18,727 T+1..3 ticker-days). Trades with no exit were silently dropped; 3 decisions in the whole table never fill and are counted.
7. The tradable test was one minute early, so a fill could be priced just before a reopen.
8. Rule B compared the ask 2 s later with $5. Now the quote at the decision.
Not removable, tested: archive membership needs T0's full-day volume and high, so peers that are T0 names today were partly chosen with later information. Without them: model +79 instead of +107; rule B +71 to +127 depending on the cut-off.
Harmless, stated: training weights use the session's full row count (training only). "Best K" tables choose their cut-off from the whole test span, so they compare models and are not trading results.
Checks: bars are grouped by SIP time (40,046 of 40,046 minutes match the tape). With every later bar, quote and session deleted, all per-event features of 463 decisions were identical (2 more were 09:29 rows the strategy never trades); with
later rows, events and unknown daily outcomes deleted, all cross-event features of 169 rows were identical (t_trunc.py, t_trunc_panel.py).
A print within the last 3 minutes is still required at the decision. That is known at the time, and it means a halt is never entered more than 3 minutes in.

Shuffled-return control, same setup: `null (shuffled returns, own cost kept) best500 n= 500 tk=332 mean=  -59 tkCI[-201, 112] dayCI[-205, 112] wkCI[-201, 123] med= -173 win=40 ex5tk=-170 ex1%=-166 | 20:144,-103,-170 21:245,-121,-294 22:111,134,-13`

## Configurations added
9 model definitions in two protocols, 16 ablation and shift refits, a 90-option menu, 24 rule-grid cells, 10 rule shifts, about 12 rule variants.

## Next
Nothing from this folder should get a held-out read as a candidate. If any idea is pursued, it is rule B's: buying washed-out runners on days when the whole group is down, first asking what separates 2020-21 from 2022.

---
# FIRST VERSION: LOOK-AHEAD, WITHDRAWN, kept for the record only
# e_ml: machine-learning search, 5 minutes to the close (T0 after the crossing, T+1..T+3), 2020-2022 only

All returns are net basis points: buy at the ask 2 s after the decision minute, sell at the bid (15:59:02 unless stated), retail fees. One trade per ticker and day unless stated.
Intervals resample whole tickers; "day CI" resamples whole days. Sessions dated 2023 or later were dropped, including T+ sessions of late-2022 events.

## Data built
862,918 decision rows, 129 features, 6,866 events (01_quotes.py, 02_features.py, 03_panel.py). 743 T0 rows from 15 events dropped for a price-basis mismatch. Overnight returns across a |ln| >= ln 1.8 gap (77 sessions, mostly reverse
splits) are blank; the raw values are kept in meta.parquet. Average row, any minute: about -100 to -280 bp, so the spread alone loses money.

## CANDIDATE A: T+1..T+3 model, buy intraday, sell at the close
Score = mean of 4 boosted-tree models of the net return to the close (two fitted on all rows, two on T+1..T+3 rows). Buy when score > 200, decisions 09:35 to 15:40. Exact rule and parameters: docstring of run_candidate.py; frozen models
(fitted on ALL of 2020-2022) in models/. Out-of-sample evidence, ticker-blocked:

| test | n | tickers | mean [ticker CI] | day CI | median | win | ex top 5 tickers | ex top 1% trades | by year (n, mean, median) |
|---|---|---|---|---|---|---|---|---|---|
| Annual folds (2020->2021, 2020-21->2022) | 312 | 219 | +183 [70, 294] | [62, 317]* | +115 | 57% | +114 | +141 | 2021: 233, +163, +116; 2022: 79, +244, +104 |
| Quarterly folds 2020Q3-2022Q4 | 359 | 243 | +234 [136, 332] | [131, 345] | +156 | 59% | +179 | +196 | 2020: 97, +227, +86; 2021: 200, +297, +199; 2022: 62, +40, -81 |

*excludes one trade on a day with a large price gap (n=311). Annual folds are the closest match to a 2023 test with the frozen models.
- Monotone in the score (annual folds): >50 +19, >100 +39, >150 +80, >200 +183, >250 +245.
- Nulls: same training on shuffled returns that keep each row's own spread cost. Annual, best 300 sessions: real +178 (median +117); nulls -189 and -186 (medians -212, -198). A third null (quarterly, best 200) had a MEAN of +151 but a
  median of -126 and -8 without its top 1%: one KOSS trade (27 Jan 2021, +28,289 bp) can make a worthless model look good. Trust medians and trimmed means here.
- Repricing from raw quotes with tape.py, done on one member model (P_yc > 200, n=545), not on the 4-model average: +2 s +159, +10 s +157, +60 s +137, +5 min +116. Exit 15:50 instead of 15:59: +133. Worse of quote and last print: +139.
  Six largest winners read on the tape: real, broad moves.
- Exits (quarterly): 60 min +170, 10%/20% trailing +213, 7%/15% trailing +137, next open +275 (2022: -151).
- Size: shown ask median about $3,000, prior 5-min volume median about $0.9M. Plausible $3k-$10k per trade. About 100-230 trades a year, bunched (up to 12 or more a day). Worst 5% of trades average about -1,700 bp.

Weak points
- The >200 threshold, the choice of the 4 members and the T+1..T+3 focus were made after seeing these out-of-sample tables. The result is therefore flattered by an unknown amount.
- 2022 is unstable: +244 in annual folds, +40 with a negative median in quarterly folds, on 79 and 62 trades.
- Concentrated in time: 2021Q1 is 136 of 359 trades. Without the best 10 days the quarterly mean is +93 (day CI [13, 172]); for P_yc alone it is +66 [-10, 134].
- Tickers first seen in the test year: n=119, +70 [-120, 253]. Not significant.
- Price above $15: +60 [-119, 222], no edge. Peers up on the day: -96 (n=70).
- run_candidate.py on 2020-2022 is in-sample. It reproduced the research table on a 703-event subset (all features equal except n_ev60, which needs 60 prior trading days of events; outcomes identical).

## CANDIDATE B: readable rule "peer washout" (run_rule.py)
T+1..T+3, ask <= $5, stock >= 6% below its VWAP, other recent runners down >= 4% on average since 09:30 (8+ names live), >= $100k traded in 5 min, spread <= 120 bp; sell at the close.
n=371, 240 tickers, +172 [74, 264], day CI [67, 289], median +113, ex top 5 tickers +124, ex top 1% +144. 2020: 191, +196; 2021: 127, +265; **2022: 53, -138**.
NOT out of sample: chosen on all three years from 24 grid cells. All 17 one-parameter neighbours are positive (+79 to +232), all negative in 2022 except volume >= $500k (+81, n=26). Without its best 5 days: +82, day CI [-9, 172].

## Everything else
| idea | n | result |
|---|---|---|
| T0 to close, boosted trees, best 360 sessions (two seeds) | 360 | -176 [-348, 10]; -40 [-223, 143] |
| T0 to close, linear | 360 | +60 [-33, 148], ex top 5 -13 |
| T0 to next open, trees | 355 | +105 [-76, 282], median -159, ex top 5 -16 |
| T+1..3 to next open, trees | 266 | 0 [-128, 141] |
| T+1..3 to close, linear, score > 150 | 472 | +20 [-33, 65]: the edge needs interactions |
| T+1..3 trained on raw (barely clipped) return, score > 200 | 590 | +163 [85, 252] |
| T+1..3 trained on return relative to the same minute's other names, score > 250 | 1,104 | +41 [-23, 120] |
| T+1..3 trained on the 10%/20% trailing exit, best 500 | 500 | +96 [24, 172] |
| T+1..3 classify +20% winners, best 500 | 500 | -90 [-273, 97]: it finds volatility, not direction |
| T+1..3 dips below VWAP alone, liquid names | 865 to 3,935 | -55 to -89 |
| T0 by pre-event liquidity, first row to close | 6,627 | -776 (least liquid) to -92; never positive |
| T0 quintile-pair cells, 4 outcomes | ~617,000 cells | best cells no better than +30 bp over the null to the close; one-per-session means near 0. Overnight cells for names with > $33M a day beat the null, but have negative medians |
| T+1..3 quintile-pair cells, 2 outcomes | ~355,000 cells | 1 cell positive every year (+13) |

Count: 10 real model runs, 3 combinations, 4 null runs, 5 score cut-offs each, about 250 hand-set cells and rules, about 970,000 automatic screening cells.
Not finished: pairwise within-day ranking, T0 60-minute and trailing-exit models, T+1..3 120-minute model, leave-one-feature-group-out test (08_ablate.py is ready to run), remaining T+1..3 pair screens.

## Next
Run A frozen on 2023 (needs an events and bars file in the shared/extract.py format, with 60 prior trading days), judged on median and trimmed mean as well as mean. Then the feature-group test, to see whether peer and market state carry it.
