# Bid absorption on the Nasdaq book: pre-registered spec (2026-12-20)

**Status: pre-registration. No outcome has been computed for this study.** The machine-readable version is
`config/mbo_absorption.json`; where the two differ, the config wins. Nothing here is a strategy.

## Where this comes from

Cooper asked for an evaluation of a proposal of 11 order-level signals (six entries, five exits, two queue tactics). Four
read-only reviews found:

- Most of it is not new. The resting-order study already measured order lifetimes ("sticky bids") and refuted
  "large orders are pulled as price approaches" ("fake depth"). The level-crossings, regime and cost/risk studies, the
  round-number strategy and the scalp model with book features all found nothing that clears costs.
- The passive-bid study already measured the risk the proposal treats as a side note: a bid joined at the bid loses
  -20.7 bp at +1 s and -45.8 bp at +60 s once a fill needs a print through our price, and 0 of 252 configurations were positive.
- What is new: reading **flow at the touch** (who traded into the bid) against **whether the price held**. Earlier
  studies could not, because the side that traded was barred as "trade signing".

**Ruling, Cooper, 2026-12-20:** the trade-signing ban existed because the side had to be guessed from the NBBO. The side an
exchange reports itself, read against that same exchange's book, is allowed. Here that is `feed.mbo`'s `fill_b`:
Nasdaq's fills of resting bids, against Nasdaq's own bid. It is never mixed with consolidated prints.

So this spec tests one thing first: the proposal's **entry 4, a bid absorbing selling**. It is the simplest to define and
has no fitted parameter. The ask-side mirror (exit 1) waits for an entry that makes money before costs (the 2026-12-16
panel's rule). Queue run-out (entry 1 / exit 2) is a later family with its own pre-registration.

## What is different from earlier attempts

The resting-order, level-crossing, regime and cost/risk studies read resting size, order age and imbalance without the
traded side. None of them conditioned on traded flow at the best bid. The full list of findings this cites, with numbers,
is in the config's `what_is_different` block.

## Data

- **Pool:** the 2,045 Nasdaq-book event-days of 2023 bought on 2026-12-20 (698 tickers). They were bought after every
  earlier book study finished, so none of them has been read. They are joined to the canonical universe (`in_scope`),
  and the dev-sample events are taken out.
- **Slices:** H1 = Jan-Jun 2023, H2 = Jul-Dec 2023, and H2 restricted to tickers absent from H1 (the first-seen repeat,
  about 260 tickers). Disclosed: every pool ticker has other event-days that earlier studies bought, and some of them were
  read. None of these event-days was.
- **Not read:** 2024 (already read), 2025 (sealed).
- **2020-22 is missing from disk.** The manifest lists 4,769 bought event-days for 2020-22 and 2025 whose raw files are not
  on E: today; only older cached feed builds remain. Cooper: this laptop holds part of the dataset, and the desktop has the rest. If the files come back, a
  2020-22 replication is a separate read with its own committed draw.
- **Pipeline check first:** the 25 dev-sample events with book files. Their outcomes carry no weight.

## The detector

The clock is `feed.mbo` rows: one per second, causal, with the 500 ms signal lag. Decision times run every second from
the event's crossing time to crossing + 30 min. That anchor is burst-relative, with no day anchor.

**Bid absorption at second t:**

1. Over the 10 s window t-9..t, the dollars of Nasdaq resting bids filled (`fill_b`) are at least the dollars resting at
   the Nasdaq best bid at the start of the window.
2. At least 100 shares sat at the best bid at the start.
3. The best bid never went below its starting price during the window.

In plain words: the whole queue that was there traded, and the bid still held.

**Comparison, "bid broken":** conditions 1 and 2 are the same, but the best bid ended lower. It is the same selling with the
opposite outcome.

Firings of the same kind on the same event-day do not overlap.

**Why these numbers:**

- 10 s is the resting-order study's own unit.
- 1.0 means the whole queue traded.
- 100 shares is one round lot.

None was chosen by looking at outcomes. A 3 × 3 sweep (window 5/10/30 s, ratio 0.5/1/2) is drawn in full, and no cell is
chosen.

**Gates:**

- The Nasdaq book is valid, with both sides present and not crossed.
- The Nasdaq mid is within 1% of the consolidated mid.
- There is no halt, book clear or LULD pause between window start and the last horizon.

The n removed by each gate is reported.

## Outcomes and the primary statistic

**Outcomes:**

- Consolidated mid markouts at +5, +30, **+60** and +300 s from the decision time.
- A marketable round trip: buy at the ask after the 500 ms order latency, sell at the bid at the horizon. It is reported in
  bp and cents, and net of the 71 bp / 2.5 cent stack of record.

**Primary:** within each event-day that has both kinds of firing, the mean 60 s mid markout after absorption minus that
after a broken bid. This is averaged over event-days, with a ticker-clustered bootstrap interval. Pairing within the day
removes the day's drift, which on momentum days is large.

**Strata, descriptive and without p-values:**

- minutes since crossing;
- trailing volatility (the 09:25 range result turned out to be a volatility proxy, so this is shown up front);
- Nasdaq's share of the day's prints;
- price below or above $1 (sub-dollar quotes are in $0.0001, so queues are thin);
- regular versus extended hours;
- spread.

## How it is read

| Result | Rule |
|---|---|
| Measurement supported | In both halves the interval excludes 0 and the contrast is at least +10 bp, and the first-seen repeat has the same sign |
| Not supported | Either half's interval includes 0, or the halves disagree |
| Inconclusive | A hard stop, or a failed negative control |
| **Trading gate** | The absorption round trip net of the stack is above 0, with its lower bound above 0, in both halves. Only then may a stage-2 spec (passive entry under an order-book fill model) be written |

10 bp is a fifth of the median spread; anything smaller cannot matter against 71 bp. Nothing is tuned or promoted after the
read.

## Controls

- **Negative:**
  - The detector is run on the book from 900 s earlier, against the real outcomes.
  - Labels are shuffled within each event-day 1,000 times, and that permutation p is reported beside the interval.
- **Positive:**
  - A planted +30 bp drift on synthetic sessions must be recovered.
  - An oracle version that reads the future on purpose must come out large.
- **Null-parameter sweep:** the 9 cells above, all drawn.
- **Blindness:** this spec and the config are committed before any outcome is computed, and the analysis refuses a
  different config hash.

## Hard stops

- Fewer than 100 tickers with a paired event-day in either half.
- The planted drift is not recovered.
- The gates remove more than half of the firings.
- The indicator fails the Terminal's look-ahead self-test.
- Any outcome is computed before this commit.

## How it is built

It is built inside the Replay Terminal:

- an indicator on `feed.mbo`, which must pass `write_indicator`'s look-ahead self-test;
- a dataset for the outcomes;
- analysis code under `research/databento_mbo/absorption/`.

This stage needs no engine change. Every run is recorded in the findings library as it happens.

## Stage 2, only if the trading gate passes

A new Terminal fill model, `mbo_queue`, is built on a branch and tested against a plain loop over the raw messages:

- Our bid arrives after the order latency at the **back** of the Nasdaq queue.
- It moves up only as orders ahead of it fill or cancel.
- It fills only from Nasdaq fills at its price.

Two rules for reporting:

- **Every signal is counted, filled or not**, with the unfilled signals' markouts reported. A passive bid fills mostly
  when the price is about to fall, so a fills-only result would look too good.
- The SIP `through` model runs beside it as the result of record.

The proposal's two queue tactics are tested only inside this model, each declared before it is read:

- cancel when the line ahead shrinks by cancels;
- pre-post a sell one tick above the ask.

## Not in this spec

- **Exit absorption:** waits for an entry.
- **Queue run-out:** later, written as a first-passage probability rather than a ratio that can divide by zero, and
  scored against queue imbalance and order-flow imbalance as baselines.
- **Same-size splitting and refill after a sweep:** later, if ever. Nasdaq carries no broker IDs, so "same buyer" is a
  guess, and sweeps span venues.
- **Fake depth and sticky bids:** not re-tested; the resting-order study already measured them.
