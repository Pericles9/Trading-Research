# Data rules

Facts about this data that will give wrong answers if ignored. Moved out of `CLAUDE.md` on 2026-12-22. Codes in brackets
point to the full history in `docs/Universe-Decisions.md`.

## Which sources to trust
| Source | Use |
|---|---|
| `filtered/`, `momentum_events` | Primary research data (but see "Event-table prices") |
| `daily/`, `minute/`, `second10/`, `quote_data/` | Baselines and reconciliation only, never a headline result |
| `metadata/`, `market-hours/`, `symbol-properties/`, `nautilus_catalog/` | Same: origin inferred or unknown |
| `trade_data/` | Do not touch without explicit instruction |

`src/data/` was recovered from uncommitted files on the old D: drive; the file headers say where each came from.

## Universe
- Membership = inner join to `momentum_events_canonical` where `in_scope = TRUE`. `filtered_trades` and `filtered_quotes`
  contain rows outside it (1,341 orphan-folder events and non-common instruments).
- The event date is `event_date_canonical`. `momentum_events.date` is NULL for every file2 row.
- Common stock only (all share classes and ADRs; vendor types CS and ADRC). The classification of record is
  `results/phase_1b/artifacts/ticker_reference_snapshot.parquet`; do not query the API for it again.
- Outliers are flagged, never deleted. The canonical view applies the default exclusions. Changing what a flag means changes
  the universe, so raise it with Cooper.
- Flag formulas live in `src/data/canonical.py`; read the columns, do not re-derive them. Fifteen older scripts did re-derive
  `flag_bad_denominator` and are left as they are (`results/phase_7/artifacts/d4_retro_sweep.json`).
- Three flags live in phase artifacts instead. Join to them: `flag_has_dup_prints` (phase 6b `event_index_v2`),
  `flag_possible_row_cap` (phase 8 `a101_labels`), `flag_cross_session_extreme`
  (`results/phase_9/artifacts/t1_cross_session_flags.parquet`).
- Dev sample: `config/dev_sample_v3.json` (seed 42, never rebuilt). v1, v2 and the un-suffixed `*_dev` tables are retired.

## Event-table prices [D4]
- Every price and volume column of `momentum_events` (`prev_close`, `open`, `high`, `low`, `close`, `event_open`,
  `event_high`, `event_close`, `event_volume`, and any found later) mixes adjustment bases, by ticker and even by column
  within one row. A row that passes a price check can still be wrong on volume (AMC: price factor 5.24, volume factor 10.06).
  Display only, never an input. The same applies to the `candidate_scan_inputs` files.
- `momentum_pct` is usable for selecting and stratifying events, because it is a ratio within one row. It rests on the
  vendor's regular-hours high, so premarket and after-hours findings are conditional on that selection.
- These columns may be read to audit how the universe was selected. No artifact that later work reads may carry them, or a
  transform of them, and a population built that way must say it is not basis-clean. [D4 A13]
- The table holds only events that passed the volume filter, so what the filter rejected cannot be recovered from disk.

## Returns across sessions [D4 A12]
Tick prices are stored as collected, so a split between two sessions looks like a return. For any cross-session ratio, level
change or return, including one where only the denominator crosses the boundary:
- carry the flag `|log(p_later / p_earlier)| >= ln 1.8` (it marks size only; it does not identify a corporate action);
- report the result with and without the flagged rows, untrimmed first, and show the flagged rows as their own line.

Why: on the close-to-next-close return the median barely moves (-0.0278 to -0.0284), but the mean flips from +3.73% to -1.53%.

## Coverage
- Coverage is per side: `trades_ingested` and `quotes_ingested`. Quote statistics filter on `quotes_ingested = TRUE` and
  report how many events that drops. About 1,540 events have trades only.
- Sessions come from the pinned `exchange_calendars` XNYS calendar. Never use the federal holiday calendar: it corrupted
  collection windows once. `market-hours-database.json` is not validated.
- `flag_window_calendar_bug`: 17 events left. Anything using the days around an event filters on it and reports n dropped.
- `flag_missing_event_day`: 1 event left (SNWV 2022-10-10), out of scope.
- `flag_eth_dominant_t0` marks 736 events with more than half their event-day rows outside regular hours. It is a label, not a
  filter. `t0_eth_row_share` is filled only for those 736 and NULL for every other row.

## Repaired sessions
- Repairs are `*_repair_1c.parquet` files inside the event folders, flagged `repaired_1c` on the canonical view. A full
  re-ingest of `filtered/` must include them.
- Do not query the API again for repaired data. A repair fills only true absence: any (ticker, session, side) that already
  has rows is skipped, never merged or deduplicated.

## Fundamentals [D27-D31, D33]
- Do not compute with the Massive float endpoint.
- A filing is known from its acceptance timestamp, which must be strictly before t0.
- Join on CIK as of t0, never on ticker.
- Share counts are stored as filed, with no split adjustment.
- Origin is recorded per source vintage, not per field.
- t0 comes from three tiers: nanosecond (110 events), minute bar (15,259), first trade (5,582).
