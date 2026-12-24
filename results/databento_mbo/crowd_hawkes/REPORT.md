# Crowd psychology in the Nasdaq order book: a first Hawkes fit

**Exploration**, not a confirmation. Plan written and committed first (`config/crowd_hawkes.json`). 2023 only: 200 event-days Jan-Jun to fit, 200 Jul-Dec on tickers the fit never saw. 2024 not read. Days too quiet to use were dropped: 170-183 days a half in the fits, 142 and 139 in the price test.

## Cleaning matters
- 2.07M raw fills are 0.81M decisions: 61% of fills are pieces of the same sweep (same side within 5 ms). Left in, they would look like people copying each other.
- Slow changes in activity also look like copying. In a simulated crowd with known answers, the plain fit gave .36 for a 60 s effect that was really .10. A free background per 10 minutes fixed speeds up to 10 s; 60 s is still not trustworthy.

## Who triggers whom (extra orders caused per order, within about 10 s; Jan-Jun / Jul-Dec)
| trigger | causes buys | causes sells |
|---|---|---|
| ordinary buy | .385 / .348 | .010 / .007 |
| buy at a new day high | .370 / .327 | .061 / .018 |
| ordinary sell | .006 / .007 | .339 / .325 |
| sell at a new 10-min low | .011 / .021 | .245 / .207 |
| adding or pulling a quote | .006-.015 | .005-.014 |

- **Same side follows same side: real.** The part at 1 s and faster is about .20 for buys and is zero in the placebo. The 10 s part is not separable from minute-to-minute drift (the placebo gives as much). The data has no account ids, so one trader splitting an order looks the same as others joining in.
- **Fear of missing out: no.** New-high buys bring no more buys than ordinary ones; at 1 s they bring fewer (.077 vs .136, .039 vs .136).
- **Panic stronger than greed: no.** New-low sells bring fewer sells than new-high buys bring buys (.245 vs .370, .207 vs .327).
- **Quotes as social proof: tiny.** About one extra order per 100 quote changes, nearly all within 10 ms, so machines.

## Does it forecast price? (average daily rank correlation, Jul-Dec)
| signal | 10 s | 60 s | 5 min |
|---|---|---|---|
| Hawkes with psychology terms | .056 | .002 | -.046 |
| Hawkes without them | .056 | .000 | -.046 |
| plain net buying, last 10 s | **.068** | **.037** | -.000 |

- Hawkes forecasts the next orders about as well as net buying at 10 s (.167 vs .165) and slightly better at 60 s (.146 vs .128), but forecasts price worse (difference at 10 s -.012 [-.021, -.004]). The psychology terms add nothing.
- Trading it: 900 cells (5 signals, 3 holds, 15 conditions, 4 trades). None was above zero after the spread in Jan-Jun. Top-tenth Hawkes buys held 10 s: +7 bp before the spread, -120 bp after.

## Exhaustion looked real, then was explained away
When most expected buying was reaction to earlier buying, price was lower 5 minutes later in both halves (-.064, -.053; top minus bottom tenth -46 / -76 bp). Checks added after the read: holding the past 1 and 5 minute returns fixed, it is -.012 [-.038, .015] and -.005 [-.034, .022]. It is ordinary price reversal. The past return alone is stronger (-.127, -.087).

One loose lead, found after looking at many cells: shorting that peak with 60-300 aggressive orders in 5 minutes made +18 [-59, 86] and +81 [18, 152] bp after the spread, before fees and locate, median day -5 and +12 (123 and 114 days). Not evidence of an edge.

## Limits
Nasdaq only; halts not modelled; one year; one day per ticker; reactions between different stocks not tested.
