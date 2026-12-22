# Leg up, pause, pullback: what the individual Nasdaq orders do (2026-12-22)

**In one paragraph.** The orders look clearly different in a leg up, a pause and a pullback, and the same way in both halves of 2023. One minute into a
pause, though, they say very little about which way it will break beyond what the price already says. Three of twelve order measures passed the registered rule,
each worth about 1.5 to 2.5 points of chance per standard deviation. The shuffle check was not clean, and only net buying survives it properly. Buying
every pause at the ask and selling when it breaks loses about 1.4% per trade before fees; the best-scoring fifth loses about 1.2%.

- Registration: `config/leg_orders.json` (hash 47e9740444e7), committed before any label, feature or outcome was computed.
- Code: `Terminal/replay_terminal/order_life.py` (orders), `legs.py` (phases), `research/databento_mbo/leg_orders/{extract,analyze,charts}.py`.
- Numbers: `results.json` (the read), `describe.json` (medians behind charts 01-03 and 06).
- Reproduce: `python -m research.databento_mbo.leg_orders.extract`, then `.analyze`, then `.charts`.
- To look at it: Terminal, layout **Order flow**.

## 1. What was measured

- **Days:** every in-scope 2023 event-day with a bought order file. Every one had a +30% day, so everything here is conditional on that. January-June is
  the discovery half, July-December the replication half. 2024 and 2025 were not opened.
- **Phases:** a leg is the price at least 5% above its 10-minute low. A pause is 60 s without a new high, before half the leg is given back. It breaks **up** at
  the high plus a tenth of the leg, **down** when half the leg is given back.
- **Orders:** every displayed order within 1% of the best price. Each departure is split into filled, moved (cancelled and replaced at the same nanosecond) or pulled.
- **Counts:** 33,113 pauses on 2,916 event-days (1,027 tickers). 16,662 broke up, 15,418 down, 786 timed out, 247 were still open at 16:00. Requiring a spread of
  3% or less and at least 30 messages leaves 20,804; 20,538 of those broke up or down and are what was tested.
- **Nasdaq only.** Orders on other exchanges are not seen.

## 2. The picture by phase (`charts/01_phases.html`)

Median event-day, first half / second half of 2023; the leg, pause and pullback columns hold 1,429 / 1,399, 1,454 / 1,437 and 1,334 / 1,265 event-days.

| Measure | Leg up | Pause | Pullback |
|---|---|---|---|
| Net buying (asks lifted minus bids hit, over both) | +55% / +58% | -5% / -5% | -39% / -41% |
| Asks that left the book: share lifted, not cancelled | 50% / 51% | 30% / 30% | 19% / 19% |
| Bids that left the book: share hit, not cancelled | 15% / 15% | 31% / 33% | 43% / 46% |
| Asks that had been there over a minute | 59% / 61% | 53% / 56% | 29% / 30% |
| Bids that had been there over a minute | 27% / 28% | 42% / 45% | 48% / 48% |
| Resting dollars, bids minus asks over both | -5% / -5% | -10% / -11% | +7% / +8% |

Part of this is built in: a leg is defined by rising prices, and rising prices reach older asks and leave older bids behind. The event-days overlap widely.

**Around the high** (`charts/02_around_the_high.html`, 20,804 pauses, 2,461 event-days). Net buying climbs from +40% two minutes before to +85% in the last 5 s, then
is -58% in the next 5 s and back near zero a minute later. Old asks fall from 66% to 20% of the ask side in that minute. The high is only known 60 s later, so this is hindsight.

**Before the break** (`charts/03_before_the_break.html`, 9,895 up, 10,643 down). The median lines for net buying are 20 points apart two minutes before the
break and about 100 points apart 30 s before it; the middle halves of the two groups still overlap at 30 s. The last seconds contain the price move itself.

## 3. The registered read: one minute into the pause (`charts/04_registered_read.html`)

Change in the chance of breaking up per standard deviation, beside price position, leg size and length, spread, price, time of day and earlier pauses.
n = 10,564 (585 tickers) and 9,974 (633); tickers not seen before, 4,150.

| Held in both halves | Jan-Jun | Jul-Dec | New tickers | Shuffled within day | Comparing pauses of the same day only |
|---|---|---|---|---|---|
| Net buying during the pause | +1.9 | +1.4 | +1.0 (interval includes 0) | 0.0 / -0.3 | +2.5 / +1.7 |
| Bids that left: share hit, not cancelled | -2.1 | -2.5 | -2.8 | -1.2 / -1.7 | -1.6 / -1.6 |
| More resting on the bid than the ask | +1.8 | +1.4 | +1.0 (interval includes 0) | +0.5 / +0.7 | +1.7 / +0.9 |

The other nine did not hold: old bids, old asks, the largest order on either side, placed minus pulled on either side, asks lifted rather than pulled, hidden
prints, and the message rate.

**Controls.**
- **The shuffle was not clean.** With outcomes shuffled within each event-day nothing should pass. On average 1.6 of 12 did (at most 6), and 76% of 200 runs had at least one.
  Shuffling within a day keeps differences between days, so part of what passes is "some days break up more often", not "this pause will".
- The last two columns of the table were **added after the read** because of that. Net buying is the one that stands clear of its shuffle in both halves
  (1 in 201 each). The other two are partly differences between days.
- A planted 3-point effect came back as +2.5 and +2.8.
- Other definitions (`charts/05_sweeps.html`): "bids hit" held in all four, the other two in three of four (not with an 8% leg). Leaving out pauses with a halt changed nothing.

**Size of it** (`charts/06_position.html`). The chance of breaking up runs from about 10-16% to 73% with the price's place between the two exits. Ranking
the replication pauses by price and size alone gives .687 (.5 is a coin flip); adding all twelve order measures gives .688.

## 4. Money (`charts/07_money.html`)

Bought at the Nasdaq ask 1 s after the pause is confirmed, sold at the Nasdaq bid 1 s after it ends. No fees.

| Pauses | n | Tickers | Mean per trade | Median |
|---|---|---|---|---|
| Every pause, Jan-Jun | 10,635 | 592 | -1.41% [-1.50, -1.32] | -1.50% |
| Every pause, Jul-Dec | 10,036 | 637 | -1.46% [-1.55, -1.38] | -1.53% |
| Jul-Dec, best fifth, price and size only | 1,895 | 521 | -1.18% [-1.34, -1.05] | 0.00% |
| Jul-Dec, best fifth, with the orders | 1,900 | 518 | -1.21% [-1.35, -1.05] | 0.00% |

The median spread at the decision is about 0.93%. The up exit is a tenth of the leg above the high and the down exit half a leg below it, so this tests these exits, not every way to trade a pause.

## 5. Not tried

- Reading the orders later in the pause, or continuously, instead of once at 60 s.
- Shapes a person sees and twelve averages do not: one order being refilled, bids stepping up, a wall being eaten. "Call the pause" in the Terminal measures that with
  300 random pauses and never shows the answer first. 46.7% of them broke up, so always saying "down" scores 53.3%.
- Other exits, larger legs with their own exits, passive entry at the bid, or orders on other exchanges.
- 2024 (on disk, unread by this study).

Colours are two slots (blue, orange) plus grey; the automated palette check was not run. Halves also differ by marker shape in charts 04 and 05.
