# All the stars: one strategy for huge squeezes (written before any outcome of these scores was read)

**Idea (Cooper, 2026-12-25).** Huge squeezes need many things at once, so score every ingredient together and trade only when enough line up.
**Huge** = after entry the price at least doubles before 15:55. Earlier base rate at strength entries: 2-7%.

## The stars (a star is lit when the condition holds; signs and cut-offs fixed here, unknown = left out of its group's share)
| Group | Stars |
|---|---|
| Fuel | shares outstanding under 20M (split-adjusted); short interest at least 5% of shares; published delivery fails at least 0.04% of shares; at least 80% of today's volume traded below the current price (shorts underwater); short-sale restriction in force |
| Catalyst | an SEC filing in the 24 h before detection; no share-offering filing in force |
| Crowd | shares traded today at least 1x outstanding; volume at least 20x the average full day of the 3 sessions before; at least $5M in the last 10 minutes; last 10 minutes busier per minute than the 30 before |
| Price | up at least 100%; within 5% of the day high; at least 5% above VWAP; above the 09:30 open; new high in the last 5 minutes after at least 20 without one |
| Halts | at least one upward pause today; the latest pause reopened higher |
| Book | spread under 50 bp; spread tighter than in the 30 minutes before |
| Market | at least 3 other names up 50% right now; at least 3 names doubled in the previous 5 sessions |
| Setup | price $1-10; ran +100% in an event of the last 180 days; before noon |

Approximated: float (shares outstanding instead; the vendor float is barred), news (SEC filings only), book (quoted spread; the real Nasdaq book is only
on disk for 2023-24), short interest (twice monthly). Missing: borrow fee and availability, headlines, social media, options, the broad market index.

## Two strategies, both frozen on 2020-22 and read once on 2023-24
Eligible minutes: 09:35-15:00, regular-hours high already +30%, price >= $1, $2M traded. Enter at the next traded minute, first time per event; exit 25% trail
(primary; 40% and hold-to-close shown), flat 15:55. Costs as in the first study.
1. **Hand count, nothing fitted:** a group is lit when at least half its known stars are. Enter when at least G of 8 are lit; G from {4, 5, 6, 7} = best 2020-22
   mean with at least 100 trades.
2. **Learned:** boosted trees on the raw values of every star, target = huge, events weighted equally, scored out of fold by year within 2020-22 with tickers kept on
   one side. Enter when the score reaches the cut that takes the top {1, 2, 5, 10}% of events; cut = best 2020-22 out-of-fold mean. Refit on 2020-22 without
   tickers of 2023-24, then read.

**Pass (each):** 2023-24 mean after costs above zero with a ticker-clustered 97.5% interval (two strategies read), still above zero without the best 5 trades and
without the added extreme days, and above random eligible minutes of all events.
**Also shown:** the whole curve of doubling rate and return by number of groups lit; each group removed in turn; shuffled-group control (group flags shuffled between
events, to see whether alignment itself matters); every cut tried.
**3. Book layer (exploration, separate):** on 2023 only, the Nasdaq book at the entries of the better strategy; read on 2024.
**Label:** exploration. 2023-24 was read by earlier studies; the extreme days are added for 2023-24 only. 2025 is not read.

## Book layer, fixed after the main read and before any book value was read
Both strategies failed. The layer uses the learned top-10% entries of 2023-24 (n 652), not the "better" strategy's: the hand count's 4,363 entries are too many books to
rebuild, and the top 2% has 59 trades in 2023. Known at the end of the signal minute, Nasdaq only, side as reported by Nasdaq itself:
(a) more shares bid than offered within 2% of the mid; (b) shares offered within 2% fewer than 5 minutes earlier; (c) at least 55% of the last 5 minutes' traded shares bought at the offer.
Lit = at least 2 of 3. Look at 2023, then 2024: lit against unlit, and lit on its own.
