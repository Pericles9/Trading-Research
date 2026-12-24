# Tree model on Nasdaq order data: 1 and 5 minute result after the spread

**Exploration.** Plan committed first (`config/order_tree.json`). Trained on 1,264 event-days (594 tickers, Jan-Jun 2023), read on 536 later days (331 tickers never trained on, Jul-Dec 2023); 357 of 2,157 days were too quiet. Those later days were partly read by earlier studies. 2024 not read. One position at a time, halts held through, no fees, locate or borrow.

**0 of 16 cells pass** (2 holds x long/short x 2 feature sets x 2 rules; needed: above zero after the spread in both halves).

Mean bp per trade after the spread, most confident 1% of forecasts [95% interval, by ticker]:
| | Jan-Jun, out of fold | Jul-Dec, new tickers |
|---|---|---|
| long 60 s, price only | -29 [-45, -18] n 2,557 | -15 [-32, -3] n 1,652 |
| long 60 s, plus orders | -13 [-23, -4] n 2,783 | -7 [-21, 6] n 1,535 |
| short 60 s, price only | -71 [-92, -53] n 3,325 | -18 [-41, -5] n 1,860 |
| short 60 s, plus orders | -61 [-84, -42] n 3,044 | -17 [-40, 6] n 875 |
| long 5 min, price only | -10 [-43, 18] n 1,091 | +3 [-38, 41] n 523 |
| long 5 min, plus orders | -22 [-50, 5] n 1,107 | +42 [10, 79] n 521 |
| short 5 min, price only | -110 [-175, -37] n 886 | +147 [22, 283] n 181 |
| short 5 min, plus orders | -86 [-153, -14] n 882 | +160 [25, 319] n 176 |

The other rule (trade whenever the forecast is above zero) loses on average in all 8 of its cells in both halves.

## Does order data add anything?
Daily rank correlation, orders minus price-only: 60 s +.015 / +.012 (long) and +.014 / +.008 (short), all intervals above 0; 5 min +.003 / +.002 and +.006 / +.000, all intervals include 0. So a little at 60 s, nothing measurable at 5 min. By the plan, a neural version is not worth building. The high rank correlations themselves (.12 to .28) are mostly the model learning which moments have a wide spread.

## The 5 minute short
The typical trade wins in both halves (median +79 / +221 bp, 53% / 61% win), but rare huge losses sink Jan-Jun: 22 of 882 trades moved more than 3,000 bp, and without them the mean is +6 [-47, 66]. Those losses are real and cannot be dropped. Price-only features do as well, so this is not an order-flow effect. Locate, borrow and the short-sale restriction are not charged. An earlier near-high short looked similar in 2023 and failed in 2024.

## Conditions
14 conditions x 4 trades = 56 read (orders model, top 1%). None has its interval above zero in both halves. Three are positive in both: short 5 min with spreads under 50 bp, +70 [-127, 279] (n 147) and +54 [-433, 470] (n 21); long 5 min at 09:30-10:00, +26 [-15, 67] (n 380) and +106 [66, 152] (n 263), where days picked for a 30% rise drift up anyway; long 5 min with spreads under 50 bp, +6 [-14, 30] (n 745) and +38 [7, 71] (n 422).

## Checks
Planted +300 bp edge: found (99.5% of top trades win). Outcomes swapped between days: rank correlation -.000, trades equal to same-day trades (-0.3 [-7, 7]).

## How good would a forecast have to be? (400-day sample, run before this study, not in a plan)
Knowing the next orders exactly and trading the strongest tenth, after the spread (Jan-Jun / Jul-Dec): 10 s buy -62 / -62, short -53 / -61; 60 s +46 / +29, +90 / +59; 5 min +300 / +143, +284 / +197 bp.
