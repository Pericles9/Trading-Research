# When and where Nasdaq order imbalance predicts (2026-12-22)

**In one paragraph.** Order imbalance does predict, clearly and repeatably, from the next second out to about five minutes. After strong buying the price does better than after
strong selling in 777 of 810 combinations of signal, condition and horizon, in both halves of 2023; the same signal taken 30 minutes early passes in 0 of 810. It
is strongest in wide-spread and sub-$1 stocks, in the first half hour, and while a leg is running. It also raises the chance that a leg starts once the price is already 2-5% off its low. It says almost nothing about
how far or how long a leg will run. **No condition made buying on it profitable** after paying the spread (0 of 18,036 passed). Its use is timing for someone who already holds.

- Plan: `config/imbalance_when_where.json` (hash 843ff68b9e44), committed before any outcome was read.
- Code: `research/databento_mbo/imbalance/{extract,analyze,charts,start_check}.py`; run in that order with `python -m`.
- Numbers: `results.json`, `cells.csv` (every condition), `agree.json` and `start_check.json` (**added after the read**). The 18,036 trading cells are rebuilt by `analyze` as `pays.parquet` (not committed).

## 1. What was measured

- 4,254,735 moments on 2,970 event-days of 2023, one every 10 s, 08:00-16:00 ET. January-June: 2,204,343 (657 tickers). July-December: 2,050,392 (731), of which 979,545 on 390 tickers not seen before.
- **Net buying:** dollars of asks lifted minus bids hit, over both, in the last 1, 10 or 60 s.
- **Order flow:** the same balance including orders placed, pulled and moved near the best price, last 10 or 60 s.
- **Resting orders:** dollars resting on the bid minus the ask, now.
- **Strong** means more than 60% to one side. Every day had a +30% move, and only Nasdaq's orders are seen. 2024 and 2025 were not opened.

## 2. Does it predict? (`charts/01_horizons.html`, `charts/02_distribution.html`)

Mid move after strong buying minus after strong selling, bp (100 bp = 1%), January-June / July-December:

| Signal | 1 s | 5 s | 30 s | 60 s | 5 min |
|---|---|---|---|---|---|
| Net buying, last 1 s | 9 / 9 | 22 / 22 | 32 / 33 | 34 / 35 | 38 / 32 |
| Net buying, last 10 s | 3 / 3 | 9 / 9 | 21 / 22 | 26 / 26 | 33 / 30 |
| Net buying, last 60 s | 1 / 1 | 4 / 4 | 15 / 15 | 21 / 20 | 33 / 30 |
| Order flow, last 10 s | 1 / 0 | 2 / 2 | 7 / 7 | 10 / 9 | 15 / 13 |
| Order flow, last 60 s | 1 / 0 | 3 / 2 | 11 / 10 | 17 / 16 | 33 / 31 |
| Resting orders | 3 / 3 | 9 / 9 | 20 / 19 | 24 / 21 | 23 / 22 |

- Every one of these 95% intervals excludes zero in both halves and on the tickers not seen before.
- **How often it is right.** After net buying in the last second, the next second's move is up 63% / 62% of the time when the price moves at all; after net selling, 40% / 39%. It moves in
  only 38% / 37% of those seconds. A minute later it is 54% against 46%.
- The distributions overlap heavily: this is a tilt, not a call.

## 3. When and where (`charts/03_where.html`)

Difference over the next 30 s, bp, January-June / July-December:

| Condition | Net buying 10 s | Order flow 60 s |
|---|---|---|
| Everything | 21 / 22 | 11 / 10 |
| Spread under 25 bp | 6 / 4 | 16 / 14 |
| Spread over 200 bp | 49 / 49 | 7 / 6 |
| Price under $1 | 39 / 37 | 12 / 10 |
| Price over $10 | 13 / 10 | 8 / 5 |
| 09:30-10:00 | 30 / 30 | 24 / 21 |
| 14:00-16:00 | 18 / 19 | 11 / 9 |
| Leg up running | 26 / 27 | 43 / 37 |
| No leg, pause or pullback | 16 / 15 | 7 / 6 |
| Over $50k traded in the last minute | 4 / 5 | 14 / 22 (interval includes 0 in the first half) |

Net buying works best where trading costs most: its effect grows with the spread. When over $50k trades on Nasdaq in a minute it nearly disappears. Order flow over a minute is best during a leg and with $2-50k trading.

**All three agreeing** (net buying 10 s, order flow 60 s and resting orders all strong the same way; **added after the read**, about 1 moment in 200):
the next minute's mid moves +53 / +54 bp after buying and -37 / -37 bp after selling; when it moves, it is up 67% / 68% and 36% / 34% of the time (n 5,887 / 5,874 and 4,859 / 5,032).

## 4. Legs (`charts/05_leg_start.html`)

**Start.** The registered read: a leg is confirmed within five minutes 16.6% / 17.1% of the time after strong order flow to the bid over a minute, 12.3% / 12.4% after the opposite.
Nearly all of that comes from moments when the price is already off its low (finer steps, only moments with no leg, pause or pullback running, **added after the read**):

| Already above the 10-minute low by | After strong selling | After strong buying | Difference, 95% interval |
|---|---|---|---|
| 0-1% | 3.5% / 3.0% | 3.1% / 2.8% | none |
| 1-2% | 5.6% / 5.7% | 7.4% / 8.0% | +1.7 [1.0, 2.5] / +2.3 [1.4, 3.1] points |
| 2-3% | 9.5% / 11.6% | 16.1% / 16.8% | +6.6 [5.2, 7.9] / +5.2 [3.5, 6.8] |
| 3-4% | 18% / 19% | 30% / 30% | +11.8 [9.0, 14.6] / +10.9 [7.8, 14.0] |
| 4-5% | 35% / 36% | 51% / 51% | +15.7 [10.2, 21.8] / +15.3 [9.9, 21.0] |

The 30-minute-early placebo gives differences near zero (one of ten just excludes it). A leg is confirmed at +5%, so this is "will it get the rest of the way", not "will a flat stock take off".

**Length.** At the moment a leg is confirmed (23,181 / 22,129 legs), no signal's rank correlation with the rise still to come or the time to the high is beyond 0.07. The median leg has 85 / 77 bp and 14 / 13 s left to its high.

## 5. What it is worth (`charts/04_worth.html`)

- **Opening a trade on it: no.** Buying at the ask and selling at the bid, 0 of 18,036 combinations passed in the first half; the highest average was +15 bp and not distinguishable from zero, and it was
  negative in the second half. The median spread is 90 bp against an effect of 20-50 bp. Buying the 3-5% leg-start setup and holding five minutes averages -175 / -190 bp.
- **Already holding: it has a use.** The spread is paid either way, so only the bid's own move counts. Bid a minute later against the bid now, both one second after the signal:

| Signal | After strong buying | After strong selling |
|---|---|---|
| Net buying, 10 s | +11 / +10 bp | -10 / -13 bp |
| All three agreeing (added after the read) | +32 / +34 bp | -52 / -51 bp |

  In a real exit this means: when it turns to strong selling, waiting costs; when it is strong buying, waiting a minute has paid. The average moment is about -1 / -2 bp. It has not been run inside an actual exit rule.

## 6. Controls

- Signal from 30 minutes earlier, same day: 0 of 810 pass. Differences between days are therefore not what is measured.
- 5 bp planted came back as 5.0. Signals read 1 or 2 s late keep most of the effect at 30 s and beyond, but net buying in the last second loses two thirds of its next-second effect at 2 s late.
- Leaving out moments whose price had just moved does not weaken the net-buying result.
- Two event-days were checked against a plain recount (400 moments, no mismatches), and cutting the data at a clock changed no earlier signal.

## 7. Not tried

An exit rule that uses it on real positions; resting a bid instead of paying the ask; imbalance at the best price only; persistence (how long it has leaned one way); 2024.
