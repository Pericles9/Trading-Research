<!-- fullWidth: false tocVisible: true tableWrap: true -->
---
tags:
  - type/register
  - domain/data
  - status/live
created: 2026-07-22
last_reviewed: 2026-07-22
---

# Universe Decisions

> **2026-12-19 (Cooper): this register is now history. No new entries are added, and nothing in it is closed.** Where an entry
> says "closed", "closes" or "declined", read it as "this approach did not work on the data tested, here is the evidence", not as
> a ban; a new approach needs a written statement of what is different, not a numbered decision. New findings and observations go
> in `docs/Findings-Log.md`. The entries below are left as written. (2026-12-22: the standing rules are now the short list in `CLAUDE.md` and `docs/data/Data-Rules.md`. Bans and process in the entries
> below, including long-only, no longer apply.)

Standing, append-only record of Cooper's decisions that fix the analysis universe and the
semantics of spine-level flags — the decisions every downstream phase inherits without
re-litigating. Not a bug tracker (see `docs/Open-Items-Register.md` for that); this file is
for decisions that change what population or which columns future phases are allowed to use
by default.

---

## D1 — Analysis universe

**Date:** 2026-07-22
**Deciding phase gate:** `phase-5-approved`

**Decision:** The analysis universe is `in_scope = TRUE AND source_file = 'file1'`. The
2025/file2 pull (5,188 events) is excluded from all analysis.

**Reasoning on record:** file2 is a separate collection process from file1, is ~100%
not-full-window on both trades and quotes (Phase 5 T2/T4: 5,188/5,188 trades, 5,187/5,188
quotes — Phase 5 Amendment 4 accepted this as structural, not a defect), and carries the
registered 3-column-schema data-quality issue (91.5% of file2 in-scope events have only
`price`/`sip_timestamp`/`size` — no `exchange`, `participant_timestamp`, or `correction`
fields even on the event day; Phase 2 REPORT §2).

**Consequence acknowledged:** the analysis date range ends 2024. Time-based validation
splits cannot test against 2025 — there is no 2025 analysis population to hold out or
validate against under this universe.

**Expected frame:** 15,763 events (15,349 `clean_window=TRUE`, 414 flagged). Verified at
Phase 5a T2 (`results/phase_5a/artifacts/sampling_frame.parquet`).

**How to apply:** every phase from Phase 5a forward filters on `source_file='file1'` in
addition to `in_scope=TRUE` unless a phase prompt explicitly authorizes touching file2 (e.g.,
a future recollection/reconciliation phase). Do not silently widen the universe back to all
20,951 in-scope events.

---

## D2 — `clean_window` semantics

**Date:** 2026-07-22
**Deciding phase gate:** `phase-5-approved`

**Decision:** `clean_window` is an **eligibility flag for window-dependent measurements**,
not a universe filter. It governs whether a specific measurement that needs the full
T-3..T+3 window can be computed for a given event — it does not govern whether the event
belongs in the analysis population.

**Reasoning on record:** events flagged for missing forward sessions (dominant pattern
`0001000` — event day present, all six flanking sessions absent, Phase 5 T2/T4) are
disproportionately consistent with halt/delisting outcomes, not collection loss. Silently
filtering `WHERE clean_window = TRUE` before computing outcome frequencies would drop
exactly the events most likely to represent adverse outcomes, inflating measured results
(survivorship bias) — this is risk register item #8 (`docs/Mom-DB-Strategy-Research-Program.md`
§8: "Delisting/halt handling in T+1 results — Day-2 strategy results inflated by silent
survivor filtering").

**Standing rule for all future phases:**
1. No query filters on `clean_window = TRUE` without the phase prompt explicitly stating
   which window-dependent measurement requires it and why (e.g., "T+3 markout requires the
   T+3 session to exist").
2. Wherever outcome frequencies are reported (win rate, markout, survival, halt rate, etc.),
   flagged events are counted as outcomes — not dropped, not silently excluded. If a flagged
   event cannot be measured on a given window-dependent statistic, that is itself a data
   point (e.g., "missing T+3 session" is evidence consistent with a halt/delisting outcome,
   not a NULL to discard).

**How to apply:** any phase writing a query that touches `clean_window`, `trades_full_window`,
or `quotes_full_window` must cite this decision and state which measurement the filter
serves. Aggregate/summary statistics computed over `source_file='file1'` (D1) default to the
full 15,763-event frame unless a specific window-dependent step requires narrowing.

---

## D3 — Analysis clock for intraday measurements is the full extended trading day

**Date:** 2026-07-23
**Deciding phase gate:** Phase 6b (pre-approval — recorded at phase start per Cooper's determination
in the phase 6b prompt, not at its approval gate)

**Decision:** The analysis clock for intraday measurements is the full extended trading day —
premarket, regular session, and post-market — per the XNYS schedule with extended-hours bounds,
with every bar tagged by session segment. RTH-only variants may be produced as labeled
comparability views but are never the primary measurement.

**Reasoning on record:** Phase 6 measured RTH only. 736/15,763 events (4.7%) had >50% of their
event-day prints outside the regular session (top of list 95–99%), and the archive's universe was
selected on `momentum_pct = (high − prev_close)/prev_close`, where the high may occur premarket.
Extended hours are structurally important to these names and cannot be excluded. Phase 6's numbers
are not wrong — they are RTH-conditional answers to a question that needed the full day.

**Supersession:** Phase 6 was never approved (no `phase-6-approved` tag was ever created). Its
outputs are retained, relabeled (not deleted) from `results/phase_6/` to `results/phase_6_rth_only/`
(`git mv`, no content changes), with `digest.json` status set to `superseded_rth_only`. The
`event_minute_bars_v1` DuckDB table (RTH-only cache) is retained untouched — a valid RTH-conditional
cache and the source of phase_6b's `rth_legacy` comparability variant.

**Standing rule for all future phases:** Any phase computing intraday minute-level measurements
uses the extended-day clock (`event_minute_bars_v2` or its successor) as the primary population.
An RTH-only cut is permitted only as an explicitly labeled comparability view, never presented as
the headline result. Session-date and segment-boundary computation must be timezone-aware
(`America/New_York`, DST-aware) — casting the UTC `sip_timestamp` to a date (the convention used
through Phase 6) misassigns EST-winter post-market prints after 19:00 ET to the next calendar day
and must not be reused for extended-day work.

**D3 Amendment (Phase 10c, 2026-08-26) — session boundary and auction-print assignment.** Phase
10c needed a more precise session-boundary rule than "cast to an ET date" to correctly attribute
prints near a session close, and settled two standing conventions any future phase doing intraday
segment work should reuse rather than re-derive:

- **Trading day** = `(prior XNYS session close, this session's close]`, with bounds from
  `exchange_calendars`' own `session_close`/`session_open` — no fixed clock constant, so early
  closes and holidays resolve automatically. Within a day: `evening` (prior close → 20:00 ET),
  `premarket` (04:00 → 09:30 ET), `rth` (09:30 ET → this session's close). The 20:00–04:00 span was
  measured empty across the dev sample, not assumed so.
- **Auction-print assignment overrides the timestamp rule.** A print carrying vendor condition
  code 8 (Closing Prints) or 15 (Market Center Official Close) is assigned to the session whose
  close it settles, regardless of its timestamp — otherwise a closing-cross print a few
  microseconds past the close is bucketed into the *next* day's evening segment while its own twin,
  timestamped a moment earlier, stays in that day's `rth`: the tick stream disagreeing with itself
  about which session a print belongs to. Implemented as `assign_segment()` in
  `research/phase_10c/common.py`. **Standing limitation:** empirical plus semantic, not
  independently validated — the code set is confirmed to mean what the vendor dictionary
  (`docs/massive_trade_conditions.json`) says, not confirmed to capture every closing auction in
  the archive or exclude every non-auction print.

Full text and the resolution sequence: `results/phase_10c/REPORT.md` §2-3;
`prompts/phase_10c_amendment_{2,4,5,6}.md`.

---

## D4 — All measured quantities are tick-only; the spine's numeric columns are permanently quarantined

**Date:** 2026-07-24
**Deciding phase gate:** Phase 6c Amendment 8 (pre-approval — recorded at disposition, ahead of
the `phase-6c-approved` tag, per the same pattern as D3)

**Decision:** *All measured quantities in every analysis phase are derived exclusively from
`filtered_trades` / `filtered_quotes`. The `momentum_events` spine provides event identity,
universe membership (`in_scope`, `source_file`, window flags), and stratification metadata only.
Every numeric OHLC and volume column on the spine (`prev_close`, `open`, `high`, `low`, `close`,
`event_open`, `event_high`, `event_close`, `event_volume`, and any later-discovered price/size
column) is permanently quarantined from analysis — diagnostic display only, never combined with
tick data in any computed quantity. Caveat, permanent: `momentum_pct` is itself spine-derived and
remains the universe-selection and stratification variable; it is scale-invariant per row, but
event selection therefore inherits the vendor's RTH-scoped, adjusted-basis high forever. Every
premarket or extended-hours finding is conditional on that selection boundary.*

**Reasoning on record:** Phase 6b discovered defect #4 (spine-tick price disagreement, ratios
2x–539x on 20/56 dev v4 events) and Phase 6c's A6.1 retest, cohort stratification, and residual
classification (T1/T2) narrowed it to 7 residuals against a passing primary cohort (92.0% ≥ 90%
threshold). Amendment 7's diagnostic chart pack (`results/phase_6c/charts/`) tested three
pre-registered predictions against the two remaining `unexplained` residuals (SCLX, VEEE) using
an independent, price-free signal — T+0 tick volume vs. the spine's `event_volume`. The
volume cross-check falsified the thinness mechanism for SCLX/VEEE by direction: their tick volume
*exceeds* spine `event_volume` by 35.1x and 13.8x — a coverage gap can only produce a deficit, not
a surplus. It also showed AMC (a control that *passes* the price-ratio check) has an incoherent
price factor (5.24) vs. volume factor (10.06) — proving the defect is not confined to
price-ratio-failing events and cannot be screened out by any per-event price-agreement test.
Conclusion: the spine's numeric columns cannot be certified even on events that pass price-ratio
checks. Per-ticker factor characterization is not pursued; the dependency on the spine's numeric
columns is severed instead. See `results/phase_6c/artifacts/closure.json` for the full evidence
table (stratified criteria, 7-way classification, 9-row volume cross-check).

**Supersession:** This supersedes the price-only framing of Phase 6b Amendment 5's original
tick-anchor authorization — that amendment addressed price columns only; D4 extends the same
quarantine to every spine numeric column, including `event_volume`, and makes it permanent rather
than provisional pending a mechanism confirmation. The full-population basis audit contemplated
under Amendment 7 disposition (b) is superseded by D4 — a source that is never read requires no
characterization.

**Standing rule for all future phases:** No query computes a measured quantity (a ratio, a level,
a return, a volume share, a spread, anything reported as a finding) from any spine numeric column.
Spine numeric columns may appear in diagnostic output (a chart annotation, a cross-check table)
labeled as such, but never as an input to a computed statistic. `momentum_pct` remains the sole
exception per the caveat above — it selects and stratifies the universe, it does not measure
anything within a phase.

**How to apply:** any phase touching `momentum_events`' price/volume columns cites this decision
and confirms (per Amendment 8's A8.2 sweep requirement) that every reference is diagnostic-display
only, never computation. SCLX and VEEE remain classified `unexplained` in the permanent record —
closed by severance, not by explanation.

### D4 Amendment A9 — scope clarifications from the Phase 7 retroactive sweep

**Date:** 2026-07-24
**Deciding phase gate:** Phase 7 T1 (pre-approval — recorded at disposition, same pattern as D3/D4)

Phase 7 T1's retroactive D4 sweep (`results/phase_7/artifacts/d4_retro_sweep.json`) swept `src/` and
the approved-phase lineage for reads of the spine's 16 non-`momentum_pct` numeric columns and found
26 genuine hits: 18 `universe_selection`-class (all the `flag_bad_denominator` formula and its
re-derivations, one of them live in `src/data/canonical.py`) and 5 `computation`-class (Phase 2's
`momentum_pct_recomputed` junk statistic; Phase 1's `event_volume` reads from pre-ingestion
candidate files). Both triggered the sweep's escalation rows 2/3. Cooper's resolution, **zero code
changes** (full text: `results/phase_7/artifacts/t1_escalation_resolution.json`):

- **A9.1 — `flag_bad_denominator` is inside the `momentum_pct` exception.** D4's sole exception is
  extended to cover `flag_bad_denominator` as currently defined in `src/data/canonical.py`
  (`prev_close < prev_close_floor OR momentum_pct >= mom_sanity_cap`), on the grounds that it is a
  **reliability guard on the exempted column's denominator** — `prev_close` is the denominator of
  `momentum_pct = (high − prev_close)/prev_close`, so a floor check on it is part of guarding the
  exempted selection variable, not an independent measurement. No remediation. A register item is
  opened (`docs/Open-Items-Register.md`) to characterize the false-negative exposure of this guard —
  near-threshold `prev_close` vs. a tick-derived prior-session close — dev-tier or targeted,
  unscheduled.

- **A9.2 — the quarantine reaches pre-ingestion source files, prospectively.** D4's quarantine
  extends to the pre-ingestion `candidate_scan_inputs` parquet files (the spine's own construction
  inputs, same semantic columns at a different physical location) for **all future computation**.
  Phase 1's forensic reads (`research/phase_1/refit_boundary.py`, `research/phase_1/orphan_drift.py`)
  and Phase 2's `momentum_pct_recomputed` statistic (`research/phase_2/t2_quality_screen.py`) are
  **grandfathered as selection-mechanism audits** — register annotations only, no deletions, no
  recomputation.

- **A9.3 — universe-flag formulas are defined once (prospective standard).** Universe-flag formulas
  live once in `src/data/canonical.py`; research scripts read flag columns off the canonical view and
  never re-derive them. Recorded in `CLAUDE.md`. The 15 historical re-derivations enumerated in the
  sweep artifact are left as-is.

**How to apply:** `flag_bad_denominator` reads (via the view or the raw `prev_close`/`momentum_pct`
guard formula) are D4-compliant and need no diagnostic-display justification — they are inside the
exception per A9.1. Every *other* spine numeric column remains fully quarantined per D4 above. New
code derives no universe flag locally (A9.3). The sweep artifact is the enumerated, frozen record of
the pre-A9 state.

---

### D4 Amendment A12 — the quarantine extends to cross-session tick price ratios

**Date:** 2026-08-03
**Deciding phase gate:** Phase 9 approval (`phase-9-approved`)

**The gap A12 closes.** D4 severed the dependency on the spine's numeric columns because their
adjustment basis is inconsistent per ticker and per column. The same inconsistency exists in the
**raw tick archive across a session boundary**: `filtered_trades` prices are stored as collected, so
a corporate action between two sessions changes the basis between them exactly as it does on the
spine. D4 as written is silent on this, because it was framed around *which table* a number comes
from. Phase 8 §18/§19 applied D4's within-day guard correctly and then computed
`t0_close → t1_close` and `t0_close → t3_close` ratios across that boundary anyway — tick-sourced
throughout, and still basis-mismatched.

**Decision:** *A price ratio spanning a session boundary is not certified by being tick-derived. Any
phase computing a cross-session ratio, level change, or return from tick data carries a
magnitude-based cross-session flag and reports the statistic with and without the flagged set. D4
governs the source; A12 governs the boundary.*

**Measured basis (Phase 9 T1/T2, n = 15,763 D1 events).** `flag_cross_session_extreme` =
`|log(p_later_close / p_earlier_close)| ≥ ln 1.8`, magnitude only — the detector encodes no
corporate-action judgment. Flag rates: (T−1,T0) 890/15,729 = 5.66%; (T0,T+1) 251/15,741 = 1.59%;
(T0,T+2) 450/15,744 = 2.86%; (T0,T+3) 623/15,747 = 3.96%. 1,484 events (9.41%) flagged on at least
one pair.

**Why the flag is mandatory rather than advisory.** On the pooled `t0_close → t1_close` statistic the
**median is robust** (−0.02782 → −0.02844) but the **mean simple return flips sign, +3.7308% →
−1.5253%**, and it flips in 10 of the 12 headline cells (every quintile and the 2022–2024 era at
both horizons; the two that do not flip were already negative). A phase reporting a cross-session
mean without the flag reports the wrong sign. This is a boundary problem, not a pricing-path
problem: Phase 9's session closes reproduce Phase 8's ASOF markouts exactly, `max|diff| = 0.000e+00`
over 31,380 pairs.

**What A12 does not claim.** The flag is **not** a corporate-action classifier. Phase 9's
integer-clustering diagnostic found the aggregate within-tolerance share (22.7–24.2% per pair) sits
*at or below* the rate expected by chance (24.7–28.4%), because the 3% bands are not measure-zero
(constant log-width 0.0600 for every `k`) and they touch at `k = 17`, above which membership is
automatic. Against a local background the excess is confined to `k = 2` (298 observed vs 210.07
expected, 1.42×), with `k = 3,4,5` at or below background. The flagged set is a **magnitude**
population that demonstrably contains reverse splits — not a certified corporate-action list. Do not
read it as one, and do not read the raw within-tolerance share without its chance baseline.

**Standing rule for all future phases:** any cross-session tick quantity carries the flag, ships
untrimmed as the primary, and reports the flagged set as its own row (never silently dropped — the
flag-never-delete rule is unchanged). **Denominators count:** a ratio whose *denominator* spans the
boundary is covered even when the numerator does not. Phase 9 T3's `retrace_excursion` denominator
`H − A` spans (T−1,T0) because `A` is a T−1 price and `H` is a T0 price, so the flag applies at every
horizon including same-day `t0_close`, not only at T+1…T+3.

**Home of the flag:** `results/phase_9/artifacts/t1_cross_session_flags.parquet`, per (event,
session-pair) — parallel to `flag_possible_row_cap` (Phase 8) and `flag_has_dup_prints` (6b).
**Not** in `src/data/canonical.py`; promoting it there is a separate Cooper decision, open in
[[Open-Items-Register]].

**How to apply:** any phase computing a quantity across a session boundary cites A12, states which
pairs it spans, and reports the with/without-flag pair. Within-day quantities are unaffected.


### D4 Amendment A13 — reading spine numerics to audit the selection function

**Date:** 2026-08-31 · **Gate:** Cooper's ruling on the amendment proposed when the vintage-churn
test was found to require `event_volume`, which D4 bars. Granted as amended below.

**Why granting this is the conservative option, not the permissive one.** The instinct that a
spine-numeric exemption loosens D4 has it backwards. **The contamination is already in the universe** —
`event_volume` was used to build the population every phase since has run on. D4 quarantined the column
going forward and grandfathered the population it had already shaped. **A13 adds no contamination path;
it makes an existing one auditable.** Refusing it would make the universe-selection function
*permanently unauditable*, because the function is defined on the column — you cannot reproduce or check
a function without reading its inputs. That is worse than what D4 exists to prevent: D4 guards against a
contaminated *measurement*, and refusal would guarantee a contaminated *population* nobody is allowed to
look at.

**Decision.** Spine numeric columns may be **read** for the sole purpose of reproducing, auditing, or
causally re-deriving the **universe-selection function**, whose output is a membership set and never a
measured market quantity.

**(a) Write boundary — a read/write test, not an intent test.** Intent tests are unenforceable at review
time. No committed artifact that a downstream phase reads may carry a spine numeric column, **under any
name, including a transform of one**. The permitted outputs are a **membership boolean**, a **vintage
label**, and the **fitted coefficients of the selection function itself**. Nothing relating a spine
numeric to a market outcome. This is checkable against artifact schemas.

**(b) Inherited contamination, stated wherever the population is used.** A point-in-time refit is
causally valid and **not basis-clean**. It fixes the lookahead and not the adjustment-basis
inconsistency D4 documents. Any population produced under this amendment carries that sentence.

**(c) Basis sensitivity is measured, not asserted.** Any use under this amendment reports membership
churn under a basis perturbation at the scale of the observed per-ticker factor discrepancies, alongside
the churn it was run to measure, **on the same axis**. Where the two are the same order, no conclusion is
drawn about either without the residual spread reported. This converts a disclosure into a measurement,
and this programme's record is that disclosures get read past and measurements do not.

**Why (c) is load-bearing, with the arithmetic.** A per-ticker volume factor is a per-ticker **additive
shift in `log10(event_volume)`**, which moves a point **vertically against the fitted line** — straight
across the membership boundary. D4's own AMC evidence puts the discrepancy at 10.06 / 5.24 = **1.92×**,
i.e. **0.283 decades**. Against a plausible residual spread that is 0.19–0.71 standard deviations, so
**basis churn is plausibly the same order as, or larger than, lookahead churn**. A two-arm test therefore
cannot separate the thing it was designed to measure, and a bare churn number would be uninterpretable.

**Scope.** This amendment authorises no other use of spine numerics. D4 and A9.2 are otherwise unchanged.
It consumes no decision number: it is a D4 amendment, continuing A12. **Next free decision number remains
D24.**

**First use, and it produced a hard stop — see `results/scope_universe_scan/REPORT.md` §14.** The test
A13 was granted for cannot be run: `momentum_events` carries `min_volume_threshold`, the column the
filter writes onto its *own output*, and all 23,268 rows sit above the line with no nulls. The table is
the filter's **survivors only**; the rejected population is on no table in this checkout. A `q=0.05`
quantile line cannot be refit from the ~95% above it. What A13 *did* make possible is recorded in the
same section.

---

## D5 — Strategy surface and horizon class

**Date:** 2026-08-03
**Deciding phase gate:** `phase-7-approved` (documentation redirect, `prompts/redirect_d5.md` — not a phase)

**Selected surface:** intraday post-trigger (§3.3 surface #2), long-only, burst-scale horizons.

**Definitions.**
- *Burst* — a contiguous high-intensity trade-arrival cluster within a T=0 session.
- *Burst-relative anchor* — a measurement origin located at a burst confirmation timestamp, as opposed to session open, session close, previous close, or session high.

**What D5 selects.** §4 (trading intraday during high-participation windows) and §5 (regime detection, direction signal, end-detector) of `docs/Mom-DB-Strategy-Research-Program.md` become the program spine. The operating premise is: a strong bull impulse that flips sharply to a strong bear impulse, traded as a sequence of short-horizon long entries gated on regime, with minimized time exposure — not held to a fixed horizon.

**What D5 demotes.** §3.3's ranking of T+1 (day-2) as surface #1. T+1 is reduced to one optional measurement pass for the "does this archive contain any edge at all" read. It is no longer a program pillar and no longer precedes detector work.

**What D5 kills.** All short-side variants, including T+1 fade. The SSR and borrow-availability modeling requirement in §7.2 is void for as long as D5 stands. Long-only, for execution-logistics and risk-control reasons.

**What D5 does not change.** §7.2 cost model (always cross the spread, effective spread as cost basis, slippage scaled to observed spread and participation, halts modeled as forced holds through the reopen). §7.3 validation discipline (time-based splits, ticker-blocked splits, universe-boundary and cost sensitivity). D1, D2, D4. Flag-never-delete. Two-tier dev/full discipline. The chart contract and the Evidence Standard.

**Recorded consequences.**
- (a) Session-anchored opportunity-decay measurements — Phase 6 RTH-only, and Phase 6b as currently scoped — measure a quantity outside D5's horizon class. They are retained as archive. They are **not** the operative latency budget.
- (b) The latency budget under D5 must be re-derived burst-relative.
- (c) Risk-register items #3 (missing counterfactuals) and #4 (circularity of regime frequency) are upgraded from "must happen before capital" to near-front blockers. Under D5 the false-positive rate of a live screen is a direct PnL term, not a caveat.
- (d) The archive universe (q05 power-law filter applied to completed daily moves) and the intended live universe (real-time ≥30% from previous close, pre- and post-market inclusive) are different populations. This mismatch becomes a first-class open item.

**Left open by D5, to be decided before any detector phase is specified.** Whether the entry signal is *onset prediction* (firing ahead of the cluster) or *fast detection and ride* (confirmation inside the cluster). §4.2 condition 4 bears directly on this. D5 does not decide it.

### D5 Amendment A11 — Phase 6b disposition: archive-only, no new run

**Date:** 2026-08-03
**Deciding phase gate:** Cooper decision at the D5 redirect (`prompts/redirect_d5.md` T6)

**Correction of the T6 premise.** T6 as written states that `prompts/phase_6b.md` and
`config/phase_6b.json` "are currently queued to resume the moment `phase-7-approved` exists, per
Amendment A8.2." That premise is stale. Phase 6b has already run and been approved — tag
`phase-6b-approved` exists, `prompts/phase_6b_amendment_8.md` is committed, and `results/phase_6b/`
is the declared baseline of Phase 8 (`event_minute_bars_v2`, 45,925,350 rows). The live question is
therefore not whether to resume 6b, but what standing its completed output has under D5.

**Decision: archive-only, no new run.**

- **6b's session-anchored extended-day decay output is archive.** It stays committed and citable. It
  is **not** the operative latency budget, exactly as D5 consequence (a) states. Any phase citing a
  6b or Phase 6 decay figure labels it as the session-anchored quantity and does not present it as a
  budget under D5.
- **No re-run, no re-scope, no successor phase is authorized by this amendment.** The burst-relative
  latency budget required by D5 consequence (b) will be derived by a phase specified on its own
  terms.
- **`event_minute_bars_v2` is unaffected as a data artifact.** A11 demotes 6b's *conclusions*, not
  its tables. Phases 8 and 9 both build on `event_minute_bars_v2` and remain valid; the D4 rule that
  every measured quantity is tick-derived is what makes that table load-bearing, and nothing in D5
  touches it.
- **A8.2's terms are not modified.** Its sweep requirement (every spine numeric reference confirmed
  diagnostic-display only) stands unchanged. A11 adds a disposition; it does not amend A8.2.
- **`prompts/phase_6b.md` and `config/phase_6b.json` are left exactly as committed** — the historical
  record of what ran, not a queue entry.

**How to apply:** cite A11 when reusing any `results/phase_6_rth_only/` or `results/phase_6b/` decay
statistic, and state that it is session-anchored and superseded as a budget. Reuse of
`event_minute_bars_v2` itself needs no citation.

---

## D6 — Burst measurement moves from segmentation to intensity profiling

**Date:** 2026-08-04
**Deciding phase gate:** Phase 10 v1 approval gate — failure criterion row 0 fired (segmentation rejected on Cooper's visual review against the tape)
**Supersedes:** the operational reading of D5's burst definition ("a contiguous high-intensity trade-arrival cluster within a T=0 session")
**Affects:** Phases 10, 11, 13, 14, 16, 17

**Decision.** The T=0 session is **not segmented into bursts**. A continuous relative-intensity profile is measured instead. D5's requirement — a burst timescale to anchor every downstream horizon — is satisfied from the *shape* of the intensity profile rather than from burst boundaries. There is no burst count, no burst spacing, and no per-burst move share. Those quantities are **withdrawn as deliverables**.

**Why.** Both Phase 10 arms failed, in opposite directions, from a shared assumption: **that a quiet state exists on T=0 to detect bursts against.** It does not.

- **Evidence 1 — the session is uniformly extreme.** Whole-session T=0 arrival rate against the flanking-day baseline rate, n=96: median **78.5×**, 5th percentile 2.5×. **86% of events exceed Arm B's own 4× on-threshold on a whole-session average basis.** By its own rule the entire session qualifies. There is no within-session baseline to threshold against; the baseline is the T− days.
- **Evidence 2 — Arm A's burst count measured the data, not the market.** Spearman correlation between burst count and T=0 print count: **+0.96**, log-log slope 0.85. Median burst duration falls 11.4 s → 0.6 s across print-count quartiles. Kleinberg's two-state automaton assumes exponential inter-arrival gaps within a state; trade arrivals are heavy-tailed, so the Viterbi path flips state to accommodate gaps the model considers impossible. More prints, more flips. Compounding this, the transition cost scales as `gamma × ln(n)` while transition opportunities scale as `n` — fragmentation wins by construction as sessions get busier.
- **Evidence 3 — Arm B's denominator was unusable.** Flanking-day density: median **2.8 prints/min**, 45% of events below 2/min, 27% below 0.5/min. 73 of 100 analysis-cohort events carry `baseline_partial`. An intraday shape cannot be estimated from that material. The result was a per-minute z-score with **median −1.26 and 25th percentile −17.7** on sessions running 78× hot — an unstable variance denominator on thin names, where an empty T=0 minute scores −18. That flicker is what fragmented a uniformly elevated session into ~25 pieces. Merge-and-dwell then rescued the fragments into approximately-correct blobs, which is why Arm B looked accurate while being imprecise.
- **Evidence 4 — the same misspecification killed the earlier Hawkes work.** A branching ratio pinned at criticality is a documented failure signature, not a finding. Filimonov & Sornette (2015), *Apparent criticality and calibration issues in the Hawkes self-excited point process model*, show that calibration on mixtures of Poisson processes with regime changes yields spurious apparent critical values of n≈1 when the true value is n=0, and that regime shifts systematically bias the branching ratio upward. Constant-baseline Hawkes on a session whose intensity varies by orders of magnitude can only express that variation through self-excitation, so it maxes out self-excitation. The Hawkes project and the burst-detection project are one dead end found twice, not two.

**What the data does support.** Roughly 85% of session prints fall in 15–33% of session clock time. There is real concentration within the session — it is simply not two-state structure, and it is not resolvable by thresholding.

**What replaces the burst timescale.**

| Old deliverable | Replacement |
|---|---|
| Burst count per event | *(withdrawn)* |
| Burst duration, spacing | Decay timescale of the intensity profile |
| Burst-relative concentration curve | Peak-anchored and detection-anchored intensity profile |
| Burst confirmation as anchor | Peak intensity and scanner detection time as anchors |
| Latency budget | **Time from detection to peak intensity** |

**Time from detection to peak intensity is the runway.** It requires no baseline, no threshold, and no calibration. If that distribution is centred at 90 seconds, every downstream phase is a 90-second problem. If peak intensity routinely *precedes* detection, that is a first-order finding about the entire program and the segmentation approach could never have surfaced it cleanly.

**Method constraints carried into Phase 10 v2.**
- **Shape uses no baseline.** Each event's rate curve is normalized by its own peak. This also cancels the price-level print-fragmentation effect on level, which was the artifact behind Evidence 2.
- **The flanking days retain exactly one job: the terminal condition** — has activity returned to normal. That requires a single scalar per ticker, not an intraday shape. 2.8 prints/min is sufficient for a scalar. The saturation objection that killed whole-day baselines for segmentation does not apply, because a smooth decaying curve is read once at its crossing rather than thresholded continuously.
- **Time-of-day matching is abandoned.** Not because of non-stationarity in event timing — a clock-matched denominator does not assume events align — but because the flanking material is too thin to estimate an intraday shape at all. Recorded here so the reasoning is not re-litigated from the wrong premise later.
- **Rate estimation must be adaptive.** Within-session arrival rate spans several orders of magnitude. Fixed-width binning is not acceptable: any bin width adequate at the peak is empty in the tails and vice versa. An adaptive estimator whose resolution follows local density is required.

**Recorded consequences.**
- (a) Phase 10 is re-scoped. `prompts/phase_10.md` is replaced by `prompts/phase_10_v2.md`; the segmentation version is superseded, not amended.
- (b) Phase 10's Arm A and Arm B artifacts are retained as the evidentiary record for this decision and are **not** inputs to any downstream phase.
- (c) Phase 14's regime-label design no longer inherits a burst segmentation. It inherits an intensity profile and its timescales.
- (d) Phase 13's scope is unchanged — inter-trade interval distributions remain its deliverable.
- (e) Any downstream phase that anchored a horizon to "burst confirmation" re-anchors to peak intensity or detection time. Both are pinned in Phase 10 v2.

**Standing lessons.**
- **Parameter stability is not evidence of correctness.** All four pre-registered numeric failure criteria passed. Row 3 — parameter stability — passed comfortably on both arms (median interval Jaccard 0.77 and 0.93). Both arms reliably produced the same wrong answer under perturbation. Stability tests detect noise sensitivity; they cannot detect a wrong model. Future pre-registration must not treat a stability pass as acceptance.
- **Cross-arm agreement was the loudest signal and nothing was watching it.** Median interval Jaccard between arms: **0.31**, with zero events agreeing on burst count. Where two independently-motivated methods are run, their disagreement requires a pre-registered threshold of its own.
- **Row 0 earned its place.** Cooper's visual review against the tape was the only criterion that fired, and it fired correctly. It stays as the top row of every future failure table.

**How to apply:** cite D6 before using any `results/phase_10/` Arm A or Arm B artifact — they are evidence for this decision, not measurement inputs. Any phase inheriting a "burst-relative" anchor from D5 re-anchors to peak intensity or detection time.

---

## D7 — The detection anchor is derived, not sourced

**Date:** 2026-08-04
**Deciding phase gate:** Phase 10 v2 escalation row 9, raised at T0a and resolved by `prompts/phase_10_v2_r1.md`

**What was wrong.** `prompts/phase_10_v2.md` T2b specified the detection timestamp as "taken from the canonical spine." **No such column exists, and never did.** `momentum_events_canonical` carries no timestamp column of any kind; the underlying `momentum_events` spine has `date` and `event_date` as date-only strings and `created_at` as a record-creation field. The prompt asserted a source without verifying it, on the input that produces the phase's headline number. T0a caught it before any measurement ran.

**Decision.** Phase 10 v2's detection anchor is **derived from the tick archive under a pre-registered rule, at a pre-registered set of polling intervals**. It is not sourced from the spine, and it is not the Phase 8 `det_minute` artifact.

**Definition.**
- **Reference price:** tick-derived T−1 regular-hours close. Phase 8 already computes this as `tick_close_t_minus_1_rth`; reuse the definition, recompute the value.
- **Trigger:** the running maximum of T=0 trade price reaching or exceeding `threshold × reference`.
- **Threshold:** 1.30 at the reference point, matching universe construction. Carried as a config parameter with its own sensitivity grid.
- **Detection time:** the first poll boundary at or after the trigger.

**Why the polling interval is mandatory and not a refinement.** Defining detection as the instant of crossing produces a detection time no real scanner could achieve — no polling interval, no feed latency, no bar close. That biases detection-to-peak **upward**: more apparent runway than exists. It is the optimistic direction, on the number every downstream phase is anchored to. Making the interval an explicit parameter is the only way that bias stays visible. **The instantaneous-poll variant is the explicit upper bound on runway and is labeled as such on every chart and in every table where it appears. It is not a candidate operating point.**

**Pinned grids.** Poll intervals: instantaneous, 1 s, 5 s, 15 s, 60 s. Thresholds: 1.25, 1.30, 1.35.

**Never-crosses.** Events in-universe whose tick crossing does not exist are an expected consequence of D4 — the universe was selected on `momentum_pct` computed from quarantined spine numerics, and the anchor is re-derived on tick. They are **flagged, carried, and reported as their own row. Never dropped, never imputed, never resolved by falling back to a spine value.** The count is a headline number.

**Detection segment.** Each event is tagged premarket / regular-hours / after-hours by its detection time, per the pinned XNYS calendar. Segment is a **conditioning variable carried through every Phase 10 v2 timescale table**, not a footnote.

**Stated limitation.** Detection comes from a price threshold; peak comes from arrival intensity; both are computed from the same T=0 tick stream. These are different quantities and the comparison is legitimate, but the two anchors are **not independently sourced**, and every report using them says so.

**Recorded consequences.**
- (a) `prompts/phase_10_v2.md` T2b is replaced by the definition above.
- (b) Escalation row 9 is replaced: a derived anchor undefined for any reason *other than* the pre-registered never-crosses condition is a hard stop; never-crosses events are not an escalation.
- (c) Escalation row 13 is amended to permit **append-only** writes to `docs/Universe-Decisions.md` and `docs/Research-Library-Map.md`. The prior allowlist made it impossible to record a decision where decisions are recorded — a prompt defect that surfaced in Phase 10 v1 and reproduced in v2.
- (d) Every T3/T4/T5 quantity referencing detection is computed **per poll interval**, and the detection-to-peak distribution is a **family indexed by polling interval**, not a single distribution. The spread across that family is a headline number.

**How to apply:** cite D7 wherever a detection time is used in or after Phase 10 v2, and state the poll interval with the number. A detection-anchored figure quoted without its poll interval is incomplete.


## D8 — Sub-burst structure, measured against the event's own envelope

**Date:** 2026-08-04
**Deciding phase gate:** Phase 10 v2 hard stop — pre-registered failure rows 1, 2, 3 and 6 fired
**Supersedes:** `prompts/phase_10_v2.md` and `prompts/phase_10_v2_r1.md`; reverses D6's abandonment of within-session structure while retaining D6's diagnosis
**Affects:** Phases 10, 11, 13, 14, 16, 17

**Decision.** Phase 10 measures sub-burst structure within the T=0 session, using the event's own slowly-varying intensity as the reference level. D6's abandonment of within-session structure is reversed. D6's diagnosis is retained.

**What D6 got right and what it got wrong.** D6 correctly established that no quiet state exists on T=0 — the session runs a median 78× above flanking baseline throughout, so there is nothing to threshold against. That finding stands. D6 then drew the wrong conclusion from it: that within-session structure should be abandoned in favour of one global peak and one decay number. That discarded the structure the trading thesis depends on. An event-level decay figure cannot inform intraday entry or exit; sub-burst structure can.

**The actual defect, common to all four prior attempts.** Every method so far compared a fast-varying arrival rate against a reference level that does not describe the data:

| Attempt | Reference level | Failure |
|---|---|---|
| Arm A (Kleinberg) | session mean rate, constant | rate varies by orders of magnitude within the session; burst count correlated **0.96** with print count |
| Arm B | flanking-day, time-of-day matched | too thin to estimate — median 2.8 prints/min, 73/100 `baseline_partial` |
| Hawkes (prior project) | constant exogenous baseline | branching ratio pinned at criticality, a documented misspecification signature |
| v2 | none — one global peak | discarded within-session structure entirely; decay timescale ill-posed, four rows fired |

**The reference level must track the event.** Sub-bursts are excursions above the event's own envelope, not above a constant. This repairs Arm A's defect at the root: burst count correlated with print count because a fast rate was compared to a fixed level, so more prints produced more crossings. A reference that follows the event removes that mechanism rather than tuning around it.

**Conditional on a scale separation existing.** Envelope-and-excursion is only well-posed if the intensity process has a characteristic clustering scale — a slow band for the envelope, a fast band for the sub-bursts, and a gap between. If the process is self-similar, no principled envelope bandwidth exists and any choice manufactures the sub-bursts it then finds. That is Arm A's failure in new clothing. Phase 10 v3 T1 tests this with the Allan and Fano factors computed directly on the point process — no intensity estimation, no smoothing bandwidth, no threshold — and it is a **hard gate**.

**Recorded consequences.**
- **(a)** v2's one-global-peak framing and its T3c decay timescale are withdrawn.
- **(b)** v2 artifacts are superseded, not deleted, and retained as the evidentiary record. Renamed `*_v3_superseded` with a header pointing here.
- **(c)** These v2 results survive and carry forward: the derived detection anchor (110/110 exact against Phase 8 `det_minute`, reference-price deviation 0.000e+00); detection-to-peak (median ~1,976 s at the 1 s poll, poll-grid ratio 1.010); the ~28% negative share; the segment split (premarket 0% negative, regular-hours 40%); the adaptive nearest-neighbour intensity estimator.
- **(d)** Detection segment becomes a **stratification variable from the start**, not a discovery. Premarket and regular-hours events differ by three orders of magnitude on v2's decay statistic and 40 points on negative share.
- **(e)** If T1's gate fails, D5's premise is wrong — no burst timescale exists to anchor downstream horizons to — and Phases 11, 13, 14, 16 and 17 re-anchor to detection, clock time, or price-path events. That is a first-order program finding, not a phase failure.

**How to apply:** cite D8 before treating any within-session intensity structure as measurable. Any method comparing a fast-varying arrival rate to a constant reference level is closed by this decision, as are two-state segmentation and constant-baseline Hawkes calibration; reopening any requires a numbered decision.


## D9 — Sub-bursts are detected from locally-normalized log inter-trade intervals

**Date:** 2026-08-04
**Deciding phase gate:** Phase 10 v3 rejected on failure row 0 (Cooper's visual review of chart 07 against the tape)
**Supersedes:** `prompts/phase_10_v3.md` (envelope-and-excursion), which superseded v2 and v2_r1
**Affects:** Phases 10, 11, 13, 14, 16, 17

**Decision.** Sub-bursts are identified by thresholding the inter-trade interval, where the threshold is derived per event from the trough of its own locally-normalized log-interval distribution. v3's envelope-and-excursion approach is withdrawn.

**Why.** Every prior attempt required estimating an intensity curve, which required choosing a smoothing scale, which made the answer track the estimator. Arm A's burst count correlated **0.96** with print count for this reason. v2's rows 1 and 6 failed for this reason. v3 carried it in the envelope bandwidth — and although v3's Arm A test passed (Spearman 0.277/0.353), its row 3 failed at a median interval Jaccard of 0.0735 between sub-burst sets computed at the two ends of its own knee interval, which is the same defect surfacing one level up. **Operating on intervals directly removes the mechanism rather than testing for it after the fact.**

**Prior art.** This is standard practice in two mature fields and was not invented here.

- **Neuroscience — spike train burst detection.** The log-interval histogram method (Selinger et al. 2007; Pasquale et al. 2010) locates peaks in the log-transformed interval histogram and sets the threshold at the minimum between the intra-burst peak and subsequent peaks. It carries a **void parameter** measuring peak separation, with a conventional cutoff of 0.7; where no intra-burst peak exists, no bursts are declared. Ko et al. (2012) handle non-stationary rate by normalizing log intervals against a **moving window of roughly 20% of the sequence**, reporting under 0.3% change in detected counts anywhere between 10% and 30%. Kapucu et al. (2012) derive thresholds from the cumulative moving average and skewness of the interval histogram, built for time-varying dynamics.
- **Seismology — earthquake declustering.** Baiesi & Paczuski (2004), extended by Zaliapin & Ben-Zion (2013, 2020), separate clustered from background events using the bimodality of a nearest-neighbour distance whose proximity metric scales with event magnitude — the window widens for larger events by construction.

**The warning that shapes this phase.** Zaliapin & Ben-Zion found the bimodality that separates clustered from background events is often violated in the vicinity of the largest earthquakes, where triggered activity dominates and a simple threshold between modes stops working. **Our entire T=0 session is that vicinity.** The void parameter is therefore a live gate, not a formality, and it is expected to fail on some events. **The share of events where it fails is a headline result, not an inconvenience.**

**Everything in this phase is offline and non-causal.** The threshold, the void gate, and the normalization window all read the completed session. This is correct for label construction and useless for trading. Phase 17's online detector must re-derive every one of these under causality, and this phase's job is to hand it a defensible target, not a tradeable rule.

**Recorded consequences.**
- **(a)** *(corrected against the record — see the editorial note below)* v3 is withdrawn. It **was executed in full** before withdrawal, and its artifacts exist and are retained as evidentiary record alongside v2's.
- **(b)** v2 artifacts remain the superseded evidentiary record per D8(b).
- **(c)** These carry forward unchanged: the frozen cohort (`e1a0ac73a79aa573`); the D7 detection anchor (110/110 exact against Phase 8, reference deviation 0.000e+00); detection-to-peak (median ~1,976 s, poll ratio 1.010); the ~28% negative share; the segment split.
- **(d)** D8's scale-separation gate is withdrawn as a separate task. The void parameter supersedes it: per-event rather than pooled, and computed as part of the method rather than alongside it. *(Note: that gate PASSED when run — see the editorial note.)*
- **(e)** Detection segment remains a stratification variable from the start.

**Editorial note on consequence (a), recorded because a decision record must not contradict the repo.** The D9 text as drafted states "v3 is withdrawn before execution; no v3 artifacts exist." That is not what happened, and it is corrected above rather than transcribed. Phase 10 v3 ran to completion on 2026-08-05:

- its T1 Allan/Fano scale-separation **gate PASSED** on all four segment-by-observable cells (knees 128 s rth / 16 s premarket for the print observable, ΔBIC 45.6–68.7, slope changes 0.61–0.87);
- its failure **row 1 — the Arm A test — PASSED** for the first time in the phase (Spearman 0.2772 / 0.3531, log-log slope 0.2605 / 0.1849, against Arm A's 0.96 and 0.85);
- rows 2, 3 and 4 fired, row 3 most severely;
- **Cooper then rejected it on row 0**, visual review of chart 07 against the tape.

v3's artifacts are committed under `results/phase_10/artifacts/v3_*` with report and digest at `results/phase_10/{REPORT.md, digest.json}` (status `rejected`). Two v3 results are load-bearing for D9's own reasoning and would be lost if the record said v3 never ran: the demonstration that **a characteristic clustering scale does exist** in this data, and the demonstration that **an event-relative reference breaks the print-count dependence** that sank Arm A. D9 supersedes v3's *method*; it does not erase v3's *evidence*.

**How to apply:** cite D9 before any within-session sub-burst work. Intensity estimation, envelope fitting, constant-reference thresholding, two-state segmentation and constant-baseline Hawkes calibration are all closed (D6, D8, D9); reopening any requires a numbered decision. A `no_threshold` event is never given a fallback threshold.


## D10 — Phase 10b scoping and numbering

**Date:** 2026-08-06 · **Deciding phase gate:** Cooper decision at the Phase 10 close-out

**Decision:** The arrival-randomness work is numbered **Phase 10b**, not Phase 11. It is a direct continuation of Phase 10 — same object, better-founded methods — and the numbering says so.

**Consequence:** Operating Plan §6 row 11 (*Spread & impact by participation*) is **preserved unchanged**, along with rows 12–19. The row-*n*-is-`prompts/phase_{n}.md` contract established 2026-08-03 is not broken and no downstream row is renumbered.

**Recorded alongside:** row 11's participation-bucketed effective-spread half does not depend on a burst timescale and is executable independently of Phase 10b's outcome. Only its "burst vs. quiet" half is blocked. This is recorded so the cost-stack measurement is not treated as blocked in full by Phase 10's failure.

**How to apply:** cite D10 when reading the Operating Plan §6 map — row 10b sits between rows 10 and 11 and is not a renumbering of anything. Phase 10 itself is closed at tag `phase-10-approved` as a recorded negative result (no burst timescale established); D10 does not reopen it.


## Related

- [[Open-Items-Register]] — the "2025 inclusion decision" item is closed there, referencing D1;
  defect #4 is closed there, referencing D4.
- `results/phase_5/REPORT.md` — the measurements (file2 flagged share, bitmap patterns) that
  motivated both decisions.
- `docs/Mom-DB-Strategy-Research-Program.md` §8 — risk register item #8, cited by D2.
- `results/phase_6_rth_only/` (formerly `results/phase_6/`) — the superseded RTH-only measurement
  that motivated D3; `results/phase_6b/` — the extended-day redo.
- `results/phase_6c/` — defect #4 diagnosis, cohort stratification, residual classification, and
  the Amendment 7 chart pack that produced D4's falsifying evidence.


---

## D11 — The Allan knee cannot recover a cluster timescale

**Date:** 2026-08-13 · **Gate:** Phase 10b close-out

The piecewise-linear breakpoint on a log-log Allan curve is a **sharp but biased** estimator of
cluster timescale. Across 500 draws per control its 95% interval spans 0-1 rung while the injected
scale falls inside that interval on **0 of 4** controls. Bias is +0.97 to +1.61 rungs on single-scale
controls and -2.91 rungs on the coarse transition of a two-scale control. The bias is a deterministic
consequence of fitting straight lines to a smoothly-curving function - the fitted asymptotes
intersect inside the transition region, pushing a fine transition up and pulling a coarse one down.
It is **not** a fixed offset: it depends on the separation between scales, which is unknowable on
real data. **No burst timescale is established by this program.**

Evidence: `results/phase_10b/amendment_2/artifacts/t2_bias_consistency.json`,
`results/phase_10b/amendment_2/charts/11_knee_sampling_distribution.html`,
`results/phase_10b/REPORT.md`.

## D12 — v3's Allan knee carries a scale-dependent uncertainty

**Date:** 2026-08-13 · **Gate:** Phase 10b close-out

v3's regular-hours knee at 128 s and premarket knee at 16 s are flat->rise transitions, structurally
the same kind of transition that carries the -2.91 rung (factor 7.5, downward) bias on control C4.
Applying single-scale bias instead gives +1.4 rungs (factor 2.6, upward). **The true scale behind
v3's 128 s therefore sits somewhere in roughly 50 s to 1,000 s, and behind 16 s in roughly 6 s to
120 s.** These ranges are too wide to anchor a trading horizon. v3's knee remains valid as evidence
that a transition **exists**; it is not valid as a measurement of **where**.

Verified against artifact: the 128 s and 16 s figures are the POOLED median-curve fits in
`results/phase_10/artifacts/v3_t1_gate.json` (`segment_fits.print_rate.{rth,premarket}.fit.
knee_seconds`), delta-BIC 45.614 / 68.653 / 53.103 / 49.563 across the four configured cells. The
per-event medians in `v3_t1_gate_knees.parquet` are a different object (rth 64 s) and are not what
this decision refers to.

## D13 — D5's premise fails; downstream phases re-anchor

**Date:** 2026-08-13 · **Gate:** Phase 10b close-out

D5 required a burst timescale to anchor every downstream horizon. No such timescale is available at
usable precision. **Phases 13, 14, 16 and 17 re-anchor to detection time, clock time, or price-path
events** rather than to a burst scale. The specific re-anchoring for each phase is scoped when that
phase is drafted; this decision records only that the burst-scale anchor is unavailable. **This is a
first-order program finding, not a sixth failure.**

## D14 — Environment is offline

**Date:** 2026-08-13 · **Gate:** Phase 10b close-out

No package index, no R, no network fetch. Any prompt requiring an external package, a reference
implementation, or a downloaded artifact must state an offline fallback at drafting time.
`reuse-before-build` applies only to what is already installed.

### D14 Amendment A1 — Scoped network exception for Build F1's staging pulls

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight (`prompts/fundamentals_f1.md`)

D14 as written has no carve-out for any network step. Build F1 (fundamental data and float layer)
requires two staging pulls — a Massive vendor bulk pull (F1-T2) and an SEC EDGAR daily-index /
`companyfacts.zip` pull (F1-T3) — and this session confirmed directly that the sandbox has outbound
network reachability (`curl` to `api.massive.com` and `www.sec.gov` both returned live HTTP
responses, not connection failures).

**Decision.** Network access is authorized, narrowly, for exactly these three staging steps:

- F1-T0 (the restatement gate test) — queries Massive's income statement endpoint, unfiltered by
  `filing_date`, for two companies independently, to determine whether vendor financials are
  point-in-time before any bulk pull commits to that assumption. Writes raw responses under
  `data/raw/fundamentals/massive/<fetch_date>/t0_restatement_test/`. **Omitted from this amendment's
  first draft** (2026-09-11) — added here before F1-T0 ran, not after, once the gap was noticed: F1-T0
  hits the same API as F1-T2 and was always going to need the same authorization.
- F1-T2 (Massive bulk pull: financials, ticker reference/events, splits, dividends, short interest /
  volume, and the float endpoint for archival only per D27) — writes immutable raw responses under
  `data/raw/fundamentals/massive/<fetch_date>/` plus a fetch manifest (endpoint, params, timestamp,
  record count, checksum) per source.
- F1-T3 (SEC EDGAR daily index and `companyfacts.zip` pull) — writes immutable raw archives under
  `data/raw/fundamentals/sec/<fetch_date>/`, with a declared User-Agent and the published rate limit
  respected.

**Every step writes once, to an immutable raw archive, and stops.** No task after F1-T0/F1-T2/F1-T3
reaches the network. D14's offline constraint is otherwise unchanged and continues to bind everywhere
else in this programme — this amendment does not reopen network access generally, and it does not
authorize any other phase or task to fetch anything.

**Clarification, 2026-09-12, added before F1-T4 ran, not after** — the same drift class this
amendment's own F1-T0 gap already was: the work order's task numbering split what this decision
called "F1-T3 (SEC EDGAR daily index and `companyfacts.zip` pull)" into two separate numbered
tasks — F1-T3 (the filing index, `sec_filings`/`event_filing_proximity`) and **F1-T4** (shares
outstanding, which is what actually calls `companyfacts`). This decision's authorization was written
against the bundled SEC network step as a whole, before that split existed in the task list, and
covers **both** F1-T3 and F1-T4 under the same immutable-raw-archive, write-once-and-stop terms —
it does not newly authorize F1-T4 by extension, it was already written to include the work this task
does, under a label that no longer matches the current task numbering. `prompts/fundamentals_f1.md`'s
own F1-T4 checklist is not separately gated by anything beyond the Cooper-set thresholds already
recorded in `docs/data/fundamentals_sources.md`.

**Standing rule.** Any future task that wants network access states so explicitly, in the same way,
before it runs — D14 is still the default and this is still the exception.

## D15 — Phase 11 reads the quote/trade coverage columns from the Phase 4/5 materializations

**Date:** 2026-08-15 · **Gate:** Phase 11 Amendment 1, approved by Cooper before T1 ran

`momentum_events_canonical` is a VIEW. Its `quotes_ingested` and `trades_ingested` columns are
computed by `SELECT DISTINCT ticker, event_date, round(momentum_pct,2)` over `filtered_quotes`
(3.8B rows) and `filtered_trades` (4.95B rows) — **at every reference to the view**.

`CLAUDE.md` requires every quote-derived statistic to filter on `quotes_ingested = TRUE`. Phase 11
Stage A budgets **zero** full passes and Stage B budgets **exactly one**. Those three constraints are
mutually unsatisfiable: obeying the standing rule through the view costs a scan every time, and the
conflict binds Stage A as well as Stage B because T2e is a quote-derived statistic. The cost is also
query-shape dependent — Phase 5a's dev-tier ASOF join through the same view returned in 17.1 s while
the Phase 11 T0b audit query was still running at 120 s and was killed — so it never appears in a
runtime estimate until it fires.

**Decision.** For Phase 11, `quotes_ingested` and `trades_ingested` are read from:

- `results/phase_5/artifacts/quotes_bitmaps_all.parquet` (20,951 rows)
- `results/phase_4/artifacts/_actual_quotes_sessions_cache.parquet` (115,904 rows)

Phase 4's three-way disk ↔ DB ↔ spine reconciliation stands as the verification; no new scan is run
to re-verify. Join-key compatibility was checked at T0c: **15,369 of 15,369 detection-universe events
match on (ticker, event_date_canonical, round(momentum_pct,2)), 0 unmatched.**

**Scope.** Phase 11 only. This is a phase scope decision, **not** a change to the canonical view.
`src/` is not touched, per "nothing in `src/` changes mid-phase". The standing rule itself is
unchanged — every quote-derived statistic still filters on `quotes_ingested = TRUE` and still reports
the n excluded. D15 changes only **where that column is read from**. Every artifact and every chart
caption states the coverage source explicitly.

**Open item, not this phase.** The canonical view should compute the coverage columns from a
materialized table rather than a live `DISTINCT`. That is a `src/` change and belongs in a
maintenance phase. Recorded in `docs/Open-Items-Register.md`, including the observation that prior
phases' runtime figures may embed this cost invisibly.

## D16 — Instrument reference convention for all quote-derived work

**Date:** 2026-08-16 · **Gate:** Phase 11 T4, Amendment 2 A2-2

For Phase 11 and all subsequent quote-derived work: the reference midpoint is the **contemporaneous
consolidated best quote at δ = 0 on the `sip_timestamp` basis**, with `sequence_number` as the
secondary ASOF key. **A single basis is used across all segments.**

**Offset — δ = 0, not the +100 µs peak.** Phase 11 T3 measured the peak at 0.0003 above the δ=0
at-or-inside share, while the between-segment peak instability was 7 sweep rungs. Selecting the peak
would fit a signal two orders of magnitude below the measured noise. δ=0 is contemporaneous and
requires no appeal to a fitted value.

**Basis — `sip`, single, whole phase.** Differences are marginal in both directions (sip higher in
RTH, 0.9808 vs 0.9779; participant higher in premarket). Segment is a headline reporting axis, so
switching basis by segment would place a measurement artifact directly on the axis being compared
across. `sip` wins in RTH, the cell escalation row 11 names. The `participant_timestamp` medians ship
as a robustness table (T6e): not primary, not charted, no claim resting on it.

**Tie handling.** `sequence_number` never inverts under the sip sort on any of the 50 dev-primary
events and breaks all 58,465 tied-sip rows uniquely. Use it; never fall back to arbitrary order.

## D17 — Quote-state exclusion rule

**Date:** 2026-08-16 · **Gate:** Phase 11 T4, Amendment 2 A2-3

A quote row is **excluded** if crossed (`bid > ask`), price null or ≤ 0, one side missing, or
`bid_size`/`ask_size` null or zero. **Locked quotes (`bid = ask`) are carried** — a real transient
state with a genuine zero spread, and dropping it biases measured spread upward.

**No event is excluded on quote-quality grounds.** The dirtiest dev event reaches 12.8% unusable
time; excluding events on a quality metric is post-hoc selection. Instead `unusable_time_share` is
carried per event × segment as a covariate in `event_quote_metrics_v1`, and T7g reports the headline
with and without the events above 1% unusable share.

The choice is not load-bearing: Phase 11 T2 measured RTH `state_hard_unusable` at a median of exactly
0.000000 (p95 0.0073), with `one_side_miss` and `null_price` occurring in zero of 150 T=0 cells.

Relative to Phase 11 Stage A's census vocabulary, D17 = `state_hard_unusable` ∪ the zero-size
predicates, **minus** locked. Stage A's `state_degraded` bundled locked together with zero-size;
D17 separates them.

## D18 — Stage B population and the decision cell

**Date:** 2026-08-16 · **Gate:** Phase 11 T4, Amendment 2 A2-4

Stage B computes all **15,369** detection-universe events and reports all three segments. **The
viability decision rests on the RTH cell alone.** Premarket and post are reported and charted; no
kill/clear decision is taken from them.

`quotes_ingested = FALSE` is excluded per D15 and counted as its own row in the filter waterfall.
There is **no staleness-based event exclusion**.

The RTH-only decision cell was already justified on sign in Phase 9. Phase 11 Stage A adds a second,
independent justification: premarket median quoted spread 760.3 bp with 62.3% of trades on quotes
older than 1 s and 30.7% older than 60 s; post 250.6 bp with 75.3% / 44.3%.

## D19 — Spreads and costs are reported in both units, and baselines are not proxies

**Date:** 2026-08-16 · **Gate:** Phase 11 T4, Amendment 2 A2-6

Every spread and cost quantity in this program is reported in **both basis points and cents**.
Neither unit is reported alone. **No baseline-session (T−1, T−3) spread is used as a proxy for
detection-time cost**, in either unit.

Phase 11 T2e measured the RTH median time-weighted quoted spread at 165.0 → 127.6 → 83.9 bp across
T−3 / T−1 / T=0 — a 49% fall — while the same cells in cents go 3.64 → 3.43 → 3.79, a 4% rise.
Backing the implied price out of each bp/cents pair gives ≈ $2.21 at T−3 and ≈ $4.52 at T=0. **The
basis-point compression is the denominator growing**; the absolute spread is flat to slightly wider
on the event day.

Two structural consequences: detection fires after a ~30% move, so the bp spread at detection is
mechanically compressed relative to the baseline session; and a cost estimate built from a
baseline-session spread therefore overstates detection-time cost in bp.

Guarded by Phase 11 escalation row 27.

## D20 — Sub-bursts are assembled under a merge tolerance and a run-length floor

**Date:** 2026-08-26 · **Gate:** Cooper decision at the Phase 10c close-out

**Numbering note, recorded rather than silently corrected.** `prompts/phase_10d_spec.md` §7 drafts
this decision as **D15**, on the stated belief that "D1–D14 are taken". They are not: **D15–D19 were
appended by Phase 11** (D15 coverage-column source, D16 instrument reference convention, D17
quote-state exclusion, D18 Stage B population, D19 spread/cost units). `CLAUDE.md`'s pointer list
also stops at D14 and is stale in the same way. Appending a second D15 would collide with a
committed decision and corrupt the register, and the append-only rule leaves no clean way to
renumber afterwards. **The number is therefore D20; every other word below is the spec's §7 text
verbatim.** Confirm or override the renumber.

**Amends:** D9's assembly rule only. D9's operating variable, its normalization and its
decline-rather-than-invent convention stand, as does 10c's argmax-void threshold selection.

**Decision.** A sub-burst is a maximal run of sub-threshold intervals **under a pre-registered merge
tolerance and a pre-registered minimum run length**, both reported as grids whose reference cell
reproduces the prior rule exactly. Whether a merge may bridge an interval excluded by the data floor
is governed by a pre-registered **separator rule**, reference `hard_break`, with the alternative
reading reported alongside.

**Why.** Two independent mechanisms fragment the object population, and neither depends on the
threshold being wrong. Strict consecutiveness splits one sustained burst whenever a single interval
crosses back over the threshold — or whenever the local window was too thin to normalize against,
which is a data-quality artifact and not market behaviour. And with no run-length floor, every
single-interval run is emitted as a sub-burst; a single-interval object is one gap with no internal
structure and cannot be a burst under any reading. Both deflate duration **by construction**,
independently of threshold location.

**What does not change.** The operating variable. The centered clock-time window at 10c's
specification, `trailing` and `anchored_to_detection` still forbidden. The three kernels.
**argmax-void selection with no cutoff** — `threshold: null` remains deliberate and permanent.
Histogram, bin grid, peak-survival rule. D4. Segment stratification across all four segments.
`insufficient_context` carried, labelled, never given a fallback.

**Recorded alongside.** Every grid is reported in full and never selected after seeing results. **The
phase's deliverable is the attribution** — how much of any duration shift is floor-driven and how
much merge-driven — not a single improved number. **And separately:** 10c cannot decline on void
magnitude, so it produces no bimodality-failure share; D9 holds that share to be a headline result.
10d reports the void distribution and the counterfactual declined share at candidate cutoffs **as
description, applying none.** Whether an applicability gate should exist is left open.

**How to apply:** cite D20 alongside D9 for any sub-burst assembled after 2026-08-26. **A sub-burst
figure quoted without its merge tolerance, its run-length floor and its separator rule is
incomplete**, as a detection-anchored figure quoted without its poll interval is incomplete under D7.

## D21 — Threshold-from-trough is closed; the log-interval representation is not

**Date:** 2026-08-27 · **Gate:** Cooper's visual review against the tape, **10d-R0 fired**

**Closes:** D9's operational instruction — that a sub-burst threshold is derived per event
from a trough of its locally-normalized log-interval distribution — and every version built
on it: v4, 10c, 10d.

**Decision.** No sub-burst boundary is derived by selecting a trough from the
locally-normalized log-interval histogram. This closes first-trough selection, argmax-void
selection, any cutoff on the void parameter, and **any exact-partition replacement**, because
the defect is the premise that a privileged boundary exists rather than the method used to
locate one.

**Why.** On this data the histogram is richly multimodal, not bimodal: **99.8% of frames
carrying a boundary hold three or more surviving peaks** (median 8 peaks, median 7 candidate
troughs), and the two-peak case the void parameter presumes occurs in **4 of 2,308 frames**.
Candidate troughs form a smooth gradient — median location rising **35×** from rank 0
(4.449 ms) to rank 8 (153.887 ms) while void falls smoothly from 0.893 to 0.488, median
winner–runner-up gap **0.0511** — so any selection is a cut on a continuum. The selection is
unstable across frames sharing **87.5%** of their data: the winner relocates by more than
0.5 decades between **27.3%** of adjacent frame pairs and by more than a full decade between
**17.5%**. The rule is systematically biased to the fine end — **26.53%** of candidates reach
100 ms against **6.73%** of winners. And it is partly an artifact of the window: the winner's
absolute location scales across kernels with a log-log slope of about **0.48**, roughly the
square root of window size, so neither a structural interval nor a pure denominator effect.
The window-basis defect (10c) and the assembly defect (10d) were both real and both fixed,
and the method still fails.

**On the scale figures, stated as a matched pair.** v4's pooled median sub-burst duration was
**349 ns** (n = 114,074, v4's 100-event analysis cohort). 10c's pooled median across its three
kernels is **1.294 ms** (n = 170,722, the 56-event dev sample) — a factor of **≈3,707**. 10d's
identity cell at the 8-minute primary kernel is **1.751 ms** (n = 46,709), a factor of ≈5,017
against v4. The close-out draft paired "1.75 ms" with "~3,700"; those are different cells and
the pair is corrected here. **The cohorts also differ**, so every one of these comparisons is
across populations, not like-for-like. Either way the result is four orders of magnitude short
of a tradeable scale and the conclusion is unchanged.

**What is NOT closed.** The locally-normalized log-interval field itself. It is legible and
carries persistent structure that moves through the session. What is closed is collapsing it
to one boundary per event. **D9's representation stands; D9's operational instruction does
not.**

**Consequence.** D5's burst-relative anchor remains unavailable, as D13 already recorded.
**No downstream phase is newly blocked by this decision** — Phases 13, 14, 16 and 17
re-anchored to detection time, clock time, or price-path events under D13, and that
re-anchoring stands.

**Evidence is not retracted by the method being closed**, per the same rule that preserved
v3's scale-separation result under D9. The carried findings are listed in
`results/d9_lineage_closeout/REPORT.md` §3 and remain citable.

**Numbering note.** Recorded as D21 because D20 was appended by Phase 10d on 2026-08-26.
`CLAUDE.md`'s decision pointer list was stale at D14 and is corrected in the same commit as
this decision; the register in this file, not that list, is the authority for the next free
number.

---

## D22 — The scale-space field closes as a detector; the resolution floor survives

**Date:** 2026-08-28 · **Gate:** work-order Task 1 and its pre-registered kill condition,
both met. Cooper's close-out recommendation.

**Closes.** The continuous scale-space field as an **onset detector**. Not the field as a
description, not `s_min`, and nothing in the D9/D21 lineage that D21 did not already close.

**Decision.** No detector, boolean, or entry/exit signal is derived from the sign or
magnitude of `dL/dln s`, or from the sign of the two-channel divergence `D`, on this
cohort. Any future proposal to do so must first clear the two structural facts below,
which are properties of the estimators and not of the run.

**Why — two structural facts, not two disappointing runs.**

1. **`dL/dln s` is bounded below by −1 and therefore saturates.**
   `dL/dln s = E_w[z²] − 1` with `z = (t − tᵢ)/s`, and `E_w[z²] ≥ 0`. So under a *sign*
   condition it fires constantly — measured at **2.8×** the level detector's onset rate,
   ON 34% of the window — and under a *magnitude*
   condition it barely fires at all. A bounded, saturating statistic discriminates poorly
   in either direction.
2. **It is a *centred* concentration statistic, so it cannot lead.** It cannot go negative
   until the burst is centred in the kernel, whereas a level statistic responds as soon as
   burst mass enters the kernel at all — roughly `s` earlier. The lag is derivable in
   advance. Measured: **29.7%** of matched onsets have the field first
   against a **50%** circular-shift chance baseline (binomial p = 3.05e-10, n = 239),
   median lead **-0.214** kernel widths.

**The divergence `D` was the one test left, and it fails on real tape.**
`D = m + lograte/ln10 + γ/ln10` is identically zero under a locally Poisson process at any
rate path, so its sign needs no null — that was the appeal. But **this tape sits
1.29 decades below the Poisson identity at the read scale**, so
`D < 0` is ON **100%** of the time and emits 4 onsets across 75 events. A
permanently-ON boolean is not a detector. Its relative form (`D` below its own trailing
q10, the mirror of the level detector) does emit onsets, and its lead is
**+0.229** kernel widths — **not distinguishable from chance**
(binomial p = **0.349** on n = 41, from
20 of 75 events; Wilcoxon p = 0.444). And it is
**not parameter-free**, which was the property `D` was proposed for. A point estimate is
not a lead.

**What survives, and it is the deliverable.**

- **The resolution floor `s ≥ 2.26/λ`**, from `n_eff = 2√π·s·λ ≥ 8` rearranged. It is the
  **first applicability criterion this programme has had that is derived rather than
  adopted** — no quantile, no multiple, nothing chosen by anyone. Whether it becomes a
  *binding* gate on a given phase remains that phase's decision; what is settled here is
  that it exists, is computable in advance from a print count and a span, and is the
  candidate that 10c open item 4 and 10d §4 left open.
- **Half the cohort is inactive when a ten-second horizon would be trading.** 49 of 100
  events carry ≥25 prints in the 10 s after their own anchor; measurable and tradeable are
  the same ~half (corr(log print count, quote staleness) = −0.697, n = 49).
- **49.3% of committed sub-bursts are exactly two prints** — a single interval — on the
  uncensored cells, corroborated by 10d's own `share_2print` column (0.4934 vs an
  independent 0.4934).
- **The D9 lineage's reported timescales sit ~4.8 orders of magnitude below what the tape
  supports**, with the floor relaxed all the way to three prints.

**A caveat that binds every lead time measured in this line, and was never discharged.**
Both booleans use a **centred** kernel, so both read forward by about `s`. The level
detector firing 3.0 s "before" a synthetic onset is that, not prescience. **Relative
ordering survives** — both cheat equally — **but no absolute timing claim does.** Nothing
in this line is tradeable until the construction is re-derived on a **one-sided kernel**
and the comparison re-run there. That is recorded as the standing precondition on any
future attempt, not as work in progress.

**What is NOT closed.** `s_min` and everything in the list above. The field as a
*description* of a tape — it is legible, and localisation in time was never the problem.
And the open question of whether a continuum earns its keep at all: inside the operational
window the usable scale range is **0.67 decades (2.2 octaves) at the 10 s horizon** and
1.21 decades at 60 s, so three fixed kernels at `s_min`, `2·s_min`, `4·s_min` are the
live alternative. That comparison (work-order Task 3's control arm) is **not run**, and on
these results the fixed-kernel arm is the likely winner rather than a control.

**AMENDED BY D23 (2026-08-30).** The precondition below was discharged and **structural
fact 2 did not survive it** — with a causal kernel the field LEADS by +1.515 kernel widths
on 19/19 contributing events (paired within event against this run: 3/19 → 19/19, Wilcoxon
p = 1.9e-05). Fact 1 (saturation) and everything in "what survives" are untouched. Do not
cite D22's lead result without D23.

**Numbering note.** Recorded as D22; the register in this file is the authority and
`CLAUDE.md`'s pointer list is updated in the same commit. Next free number: **D23**.

---

## D23 — The causal re-derivation reverses D22's lead result; D22's second structural fact does not survive

**Date:** 2026-08-30 · **Gate:** D22's own standing, undischarged precondition, now
discharged. · **Supersedes in part:** D22.

**What D22 recorded as the precondition.** "Both booleans use a **centred** kernel and
read forward by ~`s`. **Relative ordering survives** — both cheat equally — **but no
absolute timing claim does.** Nothing in this line is tradeable until the construction is
re-derived on a **one-sided kernel** and the comparison re-run there."

**The parenthesis is false, and that is this decision.** They do not cheat equally.

**Decision.**

1. **D22's structural fact 2 — "it is a *centred* concentration statistic, so it cannot
   lead" — does not survive the causal re-derivation.** With a causal half-Gaussian the
   field leads the level detector by a median **+1.515 kernel widths (+1.180 s)** on
   **19 of 19** contributing events (sign test p = 3.8e−06; 18/18 with the largest
   contributor dropped), in both segments separately.
2. **The closure of the field as an onset detector is reopened to the extent of fact 2
   only.** It is *not* reopened as "the field is a detector". No detector, boolean, or
   entry/exit signal is authorised on this basis; what is authorised is the fixed-kernel
   control that now decides it (below).
3. **D22's structural fact 1 is untouched and stands in full.** `dw/dln s = w·z²`
   regardless of the support restriction, so `dL/dln s = E_w[z²] − 1 ≥ −1` under the
   causal kernel too. The statistic still saturates and is still ON 23.4% of the window
   against LEVEL's 11.9%. Going causal does not repair it, and a test
   (`test_onesided_is_still_bounded_below_by_minus_one`) exists so this cannot be misread.
4. **Everything in D22's "what survives" list is untouched** — `s_min`, the half-inactive
   cohort at a ten-second horizon, the 49.3% two-print composition, the D9 lineage gap.
5. **The D channel stays dead.** Under the causal kernel as under the centred one, median
   `D` at `s*` is **−1.284 decades** below the Poisson identity, `D < 0` is ON ~100%, and
   the two forms emit **3** and **2** onsets across 78 events. D22 §14.3 is undisturbed.

**Why this is the kernel and not the population — the paired control.** The 19 causal
contributors are a strict subset of the centred 45, so the comparison runs within event:
centred **3/19** lead (median −0.187 s-units), causal **19/19** (median +1.515); paired
difference median **+1.906 s-units**, **18/19 positive, Wilcoxon p = 1.9e−05**. The 19 are
not a special subpopulation — the centred arm's median on them (−0.187) matches its median
on the other 26 (−0.209), **Mann-Whitney p = 0.954**; had these been events where the field
leads under any kernel, the centred arm would already show it on them. Dropping the largest
causal contributor (36% of onsets) leaves causal 18/18 and the paired difference 17/18
positive. Same frozen cohort and hash, same anchors, same ladder, same debounce, same
tolerance rule, same 200-draw circular-shift null, same window. One thing changed. Code
path: `research/scale_field/t1_paired_control.py` → `t1_paired_control.json`.

**The mechanism, which is why D22's assumption failed.** `LEVEL` is a *level* (`λ̂` above a
trailing q90) and under a centred kernel it sees burst mass arrive from the future, so it
rises early. `FIELD` is a *centred concentration* statistic that cannot go negative until
the burst is centred. The centred kernel therefore advances `LEVEL` more than it advances
`FIELD` — the two do not cheat equally — and removing the forward read from both flips the
ordering.

**The derived price, and it is not free.** `n_eff = 2√π·s·λ` becomes `√π·s·λ`, exactly
half, so **`s_min` doubles to `4.514/λ`** and the bottom octave of the usable scale range
is gone. Median `s*` moved 1.567 s → 2.506 s. Against this the causal kernel gains the top
of the axis in any live setting: the centred field needs 4 kernel widths of *future*, so it
is undefined above `W/8` in a window of length `W` and is **not computable until
`T + 4·s*`** — median **6.27 s**, q75 **12.72 s**, against the ten-second horizon at which
D22 measured half this cohort inactive. The causal kernel's latency is zero.

**What now decides it — Task 3, promoted.** Under a causal kernel `dL/dln s` is dominated
by the most recent lags while `λ̂` averages the whole half-kernel, whose centroid sits at
`s·√(2/π) = 0.80·s` in the past. So the field is a *faster* statistic at the same nominal
`s`, and **a shorter level kernel might buy the same lead.** The measured lead (+1.52
kernel widths) is about twice the centroid gap (0.80), so it is not purely that asymmetry
— but it is the same order, and only a fixed-kernel control separates them. D22 declined
Task 3 because "with the onset test negative, the fixed-kernel arm is the likely winner
rather than a control." **The onset test is no longer negative, so that reasoning lapses.**
Task 3 is hereby the decisive test and is unrun.

**Standing limits carried forward.**
- Only **19 of 100** cohort events contribute a matched onset; the two booleans are
  temporally segregated on most events (matched share of LEVEL onsets **20.0%** against a
  circular-shift null of **65.1%**). The null gives 50.0% field-first so the *sign* is not
  a product of that selection, but the base is 19 events and must be reported as such
  wherever this result is cited.
- **No forward-return claim is made or implied.** The brief's line is unchanged: the
  moment this line touches forward returns, the full Agent_Prompt_Standard applies again,
  pre-registered, no exceptions.

**A second forward read was found and fixed in the same run**, and it is recorded because
it would have survived a careless re-run: `knn_rate()` used `lo = i − k//2`, taking k/2
prints from *each* side of `t`, so `λ̂` → `s_min(t)` → the scale `s*` the booleans are read
at depended on prints that had not happened. Swapping only the estimator would have left
the scale selection cheating while the estimator looked clean.

**Evidence.** `results/scale_field/REPORT.md` §15;
`results/scale_field/artifacts/t1_lead_time_onesided.{json,parquet}`;
chart `results/scale_field/charts/cohort/08_onesided_{light,dark}.html`;
`research/scale_field/test_onesided.py` (13 assertions; full suite 59 passing);
Allan hard-stop gate re-run after the estimator change — 2,166/2,166 cells, max relative
difference 0.000e+00.

**Numbering note.** Recorded as D23; the register in this file is the authority and
`CLAUDE.md`'s pointer list is updated in the same commit. Next free number: **D24**.

---

## D24 — Arm 2 is declined and the timing-detector line closes, on a derived cost argument and an observed gradient

**Date:** 2026-09-02 · **Gate:** Cooper's conditional disposition of 2026-08-31, whose free test was run
before the decision was taken and resolved against Arm 2. · **Closes:** the 10-series.

**Decision.** **Phase 10e Arm 2 is not run, and the timing-detector line closes.** Not on budget — on a
cost-scaling argument that is derived rather than asserted, and on a gradient measured inside an artifact
that already existed.

**What was established first, so this is a close on evidence.** Arm 1 measured, on the archive's RTH
events, unconditional minute-resolution entry at 1–5 minute latency and 1–60 minute holds against a
70.98 bp round trip: `p_clear` reaches break-even at **none of 90 cells**, closest gap **−0.210**, both
denominators on the same side. Against a driftless null **matched on the censoring**, `p_clear` sits below
the baseline in **0 of 30 cells** — so the finding is not "the path does not pay" but **"there is no drift
here to pay with."**

**The argument that nearly saved Arm 2, and why it reversed.** Arm 1's finest horizon and latency are both
one minute, while the strategy class holds for seconds and acts in 1–3 seconds; Arm 2's grid is specified
in seconds. So the minute-scale gate tested a different regime, and that **is** a specification defect of
the phase, recorded as one. But the consequence was asserted to run in the strategy's favour, and the
arithmetic says otherwise:

> **Round-trip cost is fixed at 70.98 bp and does not scale with the horizon. Typical price movement
> scales roughly as √H.** So the relative cost drag against the 30-minute named cell is √(30/H): **2.4× at
> 5 minutes, 5.5× at 60 seconds, 7.7× at 30 seconds, 13.4× at 10 seconds.** Shorter horizons are
> structurally *harder* against a fixed cost. The minute-scale null was **generous** to the second-scale
> case, not irrelevant to it.

**The free test that settles it.** Arm 1 already spanned horizons of 1, 5, 15, 30 and 60 minutes. Re-cutting
that committed grid by horizon — latency, segment, denominator and barrier pair all held fixed — measures
the gradient directly, with no new computation and no data pass. Named cell (k=3, m=2), gap to break-even:

| horizon | 60 min | 30 min | 15 min | 5 min | 1 min |
|---|---|---|---|---|---|
| gap to break-even | −0.2255 | −0.2564 | −0.3027 | −0.3890 | **−0.4808** |
| expiry share | 0.0814 | 0.1440 | 0.2425 | 0.4404 | **0.6716** |

**The gap more than doubles as the horizon shortens from 60 minutes to 1, and the gradient runs the same
way in 6 of 6 barrier pairs.** Extrapolating toward 10–300 seconds runs against Arm 2, not for it. The
expiry share rising to 67% at one minute is the same effect from the other side: at short horizons against
a fixed cost, most cells carry no outcome at all.

**Two corrections to the record about what Arm 2 would have been.**

1. **`s_min` is a rate statistic** — `s_min = 2.26/λ̂` is `λ̂` inverted. Arm 1's `s_min` stratification is
   therefore **already a coarse, minute-resolution version of the rate-based selection Arm 2 would
   perform**, and it delivered **+7.8 points against a required +23.8**. A second-scale rate detector would
   have to be roughly **three times as selective** as the minute-scale one. Finer resolution should help;
   three-fold is a large ask.
2. **Arm 2's lookahead is in the rate channel, not in price.** It sees future *arrivals*, not future
   returns. So it would have bounded **this family of rate-based timing detectors**, not what any strategy
   could achieve. The ceiling is narrower than the phase prompt claimed, and the record says so.

**What survives, and it is not nothing.**

- **Conditioning moves `p_clear` monotonically in both stratifiers** — **+8.5 points** across path position
  (0.4268 at 0–14 minutes since the anchor to 0.3417 at 240+) and **+7.8 points** across `s_min` (0.3778 at
  the fastest-resolving tape to 0.3003 at the slowest), with non-overlapping event-clustered CIs at the
  extremes in each.
- **`s_min` relates to forward excursion.** Chart 05's pre-registered failure appearance was a flat line,
  meaning `s_min` is an estimability gate only. **It is not flat.** This is the first time in this
  programme that a timing statistic has been connected to price at all; six versions of Phase 10 did not
  reach it. It does not clear the cost stack, and it is a real relationship.
- Everything D22 and D23 left standing: the resolution floor `s ≥ 2.26/λ` and its causal form `4.51/λ`,
  the saturation bound, the half-inactive cohort at a ten-second horizon.

**What is NOT closed by this.** The **conditional** question at the second scale is untested, and this
decision does not assert it is untestable — it asserts that the evidence available says the extrapolation
runs the wrong way, and that spending a tick pass on 78 events to find +23.8 points where crude
stratification found +7.8, in a regime carrying 13× the cost drag, is not supported. **Reopening requires a
numbered decision**, so that a seventh attempt cannot arrive under a new name.

**What must not happen**, recorded because it is the failure this programme has spent six phases learning
to avoid: re-running Arm 1 with different barriers to find a cell that clears. Ninety cells is already a
wide sweep and the closest gap is 21 points.

**Evidence.** `results/phase_10e/REPORT.md` §§5–17; `t4b_horizon_gradient.json` (the free test);
`t3c_null_baseline.json` (the censoring-matched null); `t4_gate.json`; charts 01–05.

**Numbering note.** Recorded as D24, confirmed free by reading this file — `tools/verify_claude_md_indices.py`
reports register highest D23, next free D24. `CLAUDE.md`'s pointer list is updated in the same commit.
**Next free number: D25.**

---

## D25 — The long thesis is closed at both ends, measured

**Date:** 2026-09-02 · **Gate:** Cooper's disposition following Phase 10e Arm 1, D24, and the costed
re-read of Phase 8 and Phase 9. · **Closes:** the long intraday thesis, and the day-scale alternative D5
demoted to archive.

**Decision.** **The long thesis is closed. Measured at both ends, not paused at either.**

**Intraday, by barriers.** Phase 10e Arm 1: `p_clear` reaches break-even at **none of 90 cells**, closest
gap −0.210, both denominators on the same side. Against a driftless null **matched on the censoring**,
`p_clear` sits below the baseline in **0 of 30 cells** — so the finding is not "the path does not pay" but
**"there is no drift here to pay with."** D24's horizon gradient adds that the gap worsens as the horizon
shortens, in 6 of 6 barrier pairs, and at the flattest observed slope reaches zero only at ~9,440 minutes,
24 full sessions.

**Day-scale, by hold-to-horizon.** The Phase 8 markout grid re-read against Phase 11's 70.98 bp round trip
— a cost that did not exist as a number when either phase ran — clears on a majority of events in **0 of
29 cells**. The **median markout is negative at every latency and horizon** and becomes more negative with
horizon: −46 bp at det+5, −351 at the T=0 close, −642 at T+1, **−886 bp at T+3**. Phase 9's retracement
attaches the path context: the median event gives back 38% (RTH) to 62% (premarket) of its excursion by
the close.

**So the day-scale alternative is the worse end, not a refuge.** Both ends are measured and both fail.

**Why the two statistics disagree in direction, and why that is itself the finding.** Arm 1's `p_clear`
*rises* with horizon while the markout *falls* with horizon. They are different exit rules on the same
paths: a longer hold gives more opportunity to **touch** a distant profit barrier along the way, while the
price **at** the horizon keeps decaying. **The upside excursion is real and the terminal value is not.**
That is `model_selection_session_notes` §8's "the path is the resource", measured rather than asserted for
the first time — and it is also why it rescues nothing, because at all 90 barrier settings the excursion
is neither frequent enough nor large enough to clear 71 bp.

**What this does NOT decide.**

- **Anything conditional.** Every number above is unconditional. Arm 1's own stratifiers moved `p_clear`
  by **+8.5** points (path position) and **+7.8** points (`s_min`) with no detector at all, against a
  required +23.8. D24 declined to spend a tick pass closing that gap, on evidence, and reserved reopening
  to a numbered decision.
- **The sign.** D5's long-only constraint meant direction was never a variable. The same artifacts read
  with the sign reversed have now had their **adverse tail** measured (`t6_adverse_tail.json`,
  REPORT.md §19) and that record exists; **no decision is taken on it here**, and three things not in the
  repo can each close it independently — locate availability, halt risk, and Reg SHO 201.

**Consequence for D5.** D5 selected the intraday horizon class and demoted day-scale work to archive,
both **before the cost stack existed as a number**. Every horizon now measured against that cost fails.
This decision does not reverse D5 — reversing it toward the day scale would move toward the worse end —
but it records that the horizon class was chosen without the binding constraint, and that the constraint
has now been measured on both sides of it. The open item stands for a future decision.

**Consequence for Phase 12.** Halt risk was parked as optional under a long thesis. Under any thesis whose
adverse direction is the unbounded one it is **load-bearing rather than optional**, and the phase is
specified, drafted, and blocked only on its `[Cooper]` LULD band table.

**What must not happen**, recorded because it is the failure this programme has spent six phases learning
to avoid: re-running Arm 1 with different barriers, or extending the horizon grid, to find a cell that
clears. Ninety barrier cells and twenty-nine markout cells are already a wide sweep; the closest either
comes is 21 points and 168 bp respectively.

**Numbering note.** Recorded as D25, confirmed free by reading this file — the verifier reports register
highest D24, next free D25. `CLAUDE.md`'s pointer list is updated in the same commit. **Next free number:
D26.**

---

## D26 — The within-session timing line is closed

**Date:** 2026-09-09 · **Gate:** both channels null under four controls on the identity-collapsed tape.
· **Executes:** D21 §6(c). · **Supersedes** D5, D8 and D21 §6(a)/(b) as live options. · **Retracts:** the
Allan clustering premise; the 30 s crossover; the sub-burst objects as events.
· **Evidence:** `claude/fragmentation_and_the_closure.md`, `claude/scale_field_instrument_gates.md`,
`results/scale_field/artifacts/instrument_gates/`.

**Decision.** The within-session timing line is closed. **No further work on burst objects, sub-burst
decomposition, burst timescales, or rate-shape state descriptors is authorised on this cohort.**

### What was established

1. **The rate channel finds nothing beyond the session envelope.** Under a rate-matched surrogate swept
   over its own bandwidth 1–300 s, the apparent 30 s crossover scaled as ≈2.6h and was reproduced
   indistinguishably by a positive control built to contain envelope structure only — `S30` returned
   89.2 s at `h = 30` against the real tape's 86.9 s.

2. **The interval channel finds nothing above 10 ms.** The cross-channel divergence
   `D = m + lograte/ln10 + γ/ln10`, which is identically zero under a locally Poisson process at any rate
   path, crosses zero at a 10 ms collapse tolerance **simultaneously at 1 s, 8 s and 64 s** (gap +0.008,
   −0.003, −0.005), bracketed below by under-collapse (−0.36 at 1 ms) and above by over-collapse into
   artificial regularity (+0.17 at 100 ms). **That the crossing is scale-invariant is what makes 10 ms a
   measured boundary of the reporting process rather than a chosen parameter.**

3. **The sub-millisecond structure is not events.** Sub-ms runs are sequence-contiguous (0.933; 0.987 at
   τ = 0.1 ms, against **0.000** under a run-structure-preserving permutation), price-monotone (0.868 vs
   0.450), single-venue, and enriched 7–15× in condition code 14, **`Intermarket Sweep`**. They are the
   single-venue legs of intermarket sweeps — one aggressive order walking one book while its other legs
   report as their own runs. **One order, many prints.** The code-14 mapping and the
   sequence-number result are recorded **here**, in this decision, because that is the only tracked
   home available: `.gitignore` excludes `/data/` wholly, so `data/filtered/METADATA.md` and
   `data/Schema.md` are untracked and local-only. They have been mirrored into `METADATA.md` for
   whoever reads the data tree directly, but **this entry is the copy of record.**
   *(The observed multi-venue deficit, 0.561 against a permuted 0.856, is partly definitional — runs are
   defined by sequence contiguity and one venue's fills report together — and is not evidence about
   routing.)*

4. **Consequently the D9 lineage's sub-burst objects were most likely not events.**
   `resolution_floor_finding` §2 held that three prints inside 1.75 ms on a 0.30 prints/s tape was
   astronomically improbable under any stationary null. That is true and irrelevant: it assumed three
   prints were three events, and one trade occurring has probability ≈ 1. **This closes the question that
   finding left explicitly open, and it explains why eight versions of object definition never survived a
   tape review — there was no object.**

5. **The Allan clustering premise is withdrawn.** `A(T)` measures rate variation **or** clustering and was
   never rate-matched. On the 10 ms collapsed tape every rung is reproduced by an `h = 1 s` surrogate at
   or **above** the real value (2.28 vs 1.98 at 4 s; 28.06 vs 24.65 at 64 s; 2,198 vs 2,173 at 2,048 s),
   and `A(15.6 ms)` falls **9.79 → 0.91**. **Strike the premise from every document carrying it** rather
   than annotating it.

6. **The residual deficit is procedure bias, not a sub-Poisson finding**, and it was checked rather than
   assumed. Against 60 replicates per rung, a **known-Poisson base tape pushed through the identical
   procedure** shows a *larger* deficit than the real tape at every rung from 1 s to 32 s (ratio 0.628 at
   4 s against the real tape's 0.873, 5/5 events below the 2.5th percentile) — the mechanism being that
   `λ̂_h` estimated from a finite realisation turns its own sampling noise into real rate variation in the
   surrogate. A second, separate bias holds at and below 31 ms: the 10 ms collapse is a dead time, and
   re-running with the replicates put through the same collapse moves the band from 1.00 to 0.935–0.963.
   **No positive characterisation survives; "no clustering term" stands.**

### Scope — what this does not close

**This closes the *timing* channel only.** Every quantity in this arc derives from *when* prints
occurred. **The price and size channel was never examined**, is not barred by D4 (both are tick-derived),
and is Phase 11's subject. **This decision is not evidence that these events lack tradeable structure** —
it is evidence that their structure, if any, is not in the arrival times.

**A by-product that belongs to the open channel.** The ISO flag is now available per print on this cohort
as a free consequence of the cleanup, and ISO prints are a documented marker of informed trading
(Chakravarty, Jain, Upson & Wood, *Clean Sweep*, JFQA 2012). Two quantities follow from the run structure
already characterised with no new tick work: **book-walk depth per aggressive order** (levels crossed,
from the price-monotone run) and **ISO share of aggressive volume through the event**. Both are
price/size-channel quantities. Phase 11 wants both and is unblocked.

**Relation to the detector reopening of the same date.** `config/scale_field_detector.json` and
`research/scale_field/detector/` (commits `fc0ef2e`, `a24fecd`) implement a ridge detector on this field,
a reopening of D22 taken by Cooper on 2026-09-09. **It does not conflict with this decision and is not
closed by it:** it runs on **synthetic tapes only**, its two free parameters are deliberately unset and
required without defaults so a cohort run cannot happen by accident, and it is scoped to the instrument
lane — a feature table, no forward returns, no tradeability claim. **This decision closes cohort timing
work; it does not close instrument work on synthetic data.** Should that detector ever be pointed at the
cohort, this decision is the gate it has to clear.

### What survives and is carried forward

- **Instrument properties**, all derivation-based and independent of any null: the λ̂-weighted zero-sum
  identity (1e-18 on the exact estimator); the Monte-Carlo sampling-error table for `F`; the blob-width
  calibration (1.987 on Poisson, 2.828 at σ = s, measured 2.838); and the **empty satisfiable band at
  `read_factor = 1`** (`n_eff = 8`, `2·sd = 0.785`, `F ≥ −1`, so detection needs `σ < 0.523·s_min` while a
  width needs `σ ≥ s_min`). Recorded as **instrument properties, not operating choices** — there is no
  operating point left to choose between.
- **The condition-code 14 mapping and the identity-collapse rule**, as data-layer facts.
- **The control standard below.**

### Standing requirement — four controls, not one

Applies to every future claim of the form *"real exceeds null"* in this programme. Four retractions in
this arc, and **every one came from a control rather than from a review**:

| control | asks |
|---|---|
| **Negative** | does the procedure stay quiet on structureless data? |
| **Positive** | does it fire on known structure at the scale of interest? |
| **Null-parameter sweep** | is the boundary the data's, or the null's? |
| **Blindness** | can the procedure still see anything here, or has it gone deaf? |

**The fourth is the one that is normally absent.** A negative and a positive control both return "no
detection" when the method works *and* when it has been tuned into insensitivity; only a positive planted
at the edge of detectability separates those. More generally: **a null that does not contain the
structure you are conditioning on will score that structure as signal.** A control containing too little
is a false-positive machine, one containing too much is a false-negative machine, and the bandwidth is
the dial between them — **audit a control for what it contains, not only for what it randomises, and
sweep the dial rather than picking a value.**

### What would reopen this

A cohort whose print rates support measurement below 10 ms; a different event class; or evidence that the
timing structure is conditional on a price/size state not measured here. **Absent one of those, this is
closed rather than abandoned** — which is the distinction the four prior attempts never earned.

### Retraction sweep — everything that cited the withdrawn premises

**Added 2026-09-10.** D26 retracts three things, and this project has no mechanism that links a premise
back to its citers: the register is append-only and citations run one way. The detector package's
blocker rationale was found to be resting on the withdrawn Allan premise **by accident, while doing
something unrelated.** The sweep below is what should have shipped with the decision. The search is a
grep for the premise's distinctive numbers (`5.99`, `1,245`, `2.4x`, `35x`, `0.557`, `too weak`), so the
cost is minutes.

**Three labels.** `withdrawn` — the claim goes. `corrected` — the claim needs restating, not deleting.
`unaffected` — the document cites the premise **and is still right**, because its conclusion has an
independent derivation. **The third is not a dodge**; without it a future reader cannot tell a sound
conclusion from an unreviewed one.

| file | what it cites | status |
|---|---|---|
| `prompts/scale_field_brief.md` §"The correction that matters most" (L30–36) | *"this tape is nowhere near Poisson … a z-score would be inflated ~2.4× at ms and ~35× at the hour scale. Every threshold would be meaningless."* | **withdrawn.** On the collapsed tape `A(15.6 ms) = 0.91`, so the fine-end inflation is ≈1.0 and the Poisson constant is very nearly right there. The coarse-end departure is real but is the **envelope**, reproduced at or above the real value by an `h = 1` surrogate at every rung. |
| `prompts/scale_field_brief.md` (L38–41) | *"Get the threshold from a matched null instead"* | **withdrawn.** The matched null is the object commit `1a34975` retracted: the crossover tracks the surrogate's own bandwidth at ≈2.6h, and a structureless positive control reproduced the real tape's crossover to within 0.5 s. |
| `config/scale_field.json` → `noise_reference.why` (L137) | the same 5.99 / 1,245 / 2.4× / 35× sentence, **inside a committed config** | **withdrawn as a rationale. NOT edited** — outputs are keyed by config hash (CLAUDE.md, Code & repo layout), so amending the `why` field would silently re-key every artifact this config produced. The correction lives here; the config's rationale field is stale and is to be read against this row. |
| `prompts/phase_10_v3.md` (L73) | *"[the Allan factor] tolerates a slowly-varying underlying rate … Fano … will be inflated by the trend; that inflation is expected and is not itself evidence of clustering"* | **corrected, and this is the root.** v3 was right that trend inflation is not clustering evidence, and right to warn about Fano — but it **exempted Allan**, and that exemption holds only for `T` much smaller than the envelope's variation scale. At `T = 4,096 s` on a 23,400 s session it does not hold at all. The premise was manufactured downstream by reading v3's caveat as applying to Fano alone. |
| `research/scale_field/detector/GOING_LIVE.md`, blocker 1 | the 2.4× / 35× rationale, as justification for rejecting the Poisson `0.87` | **corrected** — `claude/going_live_blockers_answered.md`. That file reaches the right conclusion (no fixed matched-null reference exists) for the wrong reason. **Not edited: another session's uncommitted work.** |
| `claude/field_feature_extraction_methods.md` §4.3 | *"take the constant from the matched null rather than the Poisson `0.87`"* | **corrected.** The direction survives; the justification and the destination do not. **Not edited: another session's uncommitted work.** |
| `prompts/scale_field_brief.md` (L69) and `config/scale_field.json` → `coarse_cap_rule` (L122) | `A = 1,245` cited for the degrees of freedom at the 4,096 s rung | **unaffected.** The argument is that a rung holding ~2 independent windows is unreliable — which is true regardless of *what* `A` measures. The `session_span / 8` cap stands. |
| the goals brief's traps list (§12), *"do not standardise against the analytic Poisson constant … use the `sd(F)` table"* | the same Allan numbers, as the reason | **unaffected — same conclusion, another route.** The `sd(F)` table is the **estimator's sampling error**, a different object from a clustering reference. The instruction was right and remains right; only its stated reason is withdrawn. |
| `research/scale_field/scale_field.py` (L23) `SIGMA_POISSON_DECADES` | the constant's definition | **unaffected.** It is the sd of `log10(Exp)` for **any** rate, correctly documented, and makes no claim about this tape. |
| `results/**` artifacts containing Allan numbers | computed values | **not citers.** Records of runs, correct as records. |

#### The knees are a second citation, and they are resolved by measurement

**Added 2026-09-10, completing the sweep.** D26 struck *"A = 5.99 at 15.6 ms means clustering."* The same
contaminated curve also produced **v3's knees — 128 s regular hours, 16 s premarket** — which are cited
independently of the clustering claim, most prominently as a *prediction* in the build brief: *"the scale
axis should show a change of character near them."*

**The validity ceiling is not a constant of this tape. It is a function of the surrogate bandwidth**, and
reporting it from one bandwidth would be the failure this decision's own control standard names. Swept,
on envelope-only tapes with no clustering at any scale (`A(T)` must be 1 wherever the statistic is valid):

| surrogate bandwidth `h` | ceiling: `T` where envelope-only `A` reaches 1.10 | ceiling / `h` |
|---|---|---|
| 10 s | 5.5 s | 0.55 |
| 30 s | 11.0 s | 0.37 |
| 100 s | 26.6 s | 0.27 |
| 300 s | 57.7 s | 0.19 |

**So the honest statement is not "the ceiling is 9 s" — it is that `A(T)` is valid only for `T` well below
the finest scale on which the rate varies, and on this tape the rate varies at every scale.** There is
therefore **no `T` at which `A(T)` cleanly measures clustering here**, which is the general form of what
D26 established at a single rung.

**Envelope-only `A` at the two knees, by bandwidth:**

| `h` | `A(16 s)` | `A(128 s)` |
|---|---|---|
| 10 s | 2.36 | 44.92 |
| 30 s | 1.22 | 34.68 |
| 100 s | 1.00 | 9.50 |
| 300 s | 0.99 | 1.99 |

| file | what it cites | status |
|---|---|---|
| `prompts/phase_10_v3.md` — the knee derivation | knees read off the Allan curve at 128 s (RTH) and 16 s (premarket) | **128 s withdrawn; 16 s corrected.** At 128 s the envelope alone produces `A` = 2.0–44.9 across *every* bandwidth tested, so that rung cannot carry a clustering reading under any assumption about the envelope. At 16 s the envelope contribution is 1.00 if the rate is smooth below ~100 s and 1.22–2.36 if it varies at 30 s or finer — and this tape's envelope curvature scale is 92–111 s, so the 16 s knee is **contaminated but not destroyed**, and is quotable only with the bandwidth assumption stated. |
| `prompts/scale_field_brief.md` — the knee *prediction* | *"the scale axis should show a change of character near them"* | **withdrawn as a prediction.** A knee that is the envelope entering the statistic is not a property of the arrival process, so there was never a reason for the scale axis to show one. |

**This retires an open loose end rather than leaving it.** Gate F found no change of character at either
knee (`width/s` flat at ≈1.85 through both). That was first flagged as *"Gate F contradicts v3"*, then
withdrawn as a framing error, and has sat unexplained since. **The mechanism is now measured:** the coarse
knee is where envelope curvature enters the Allan statistic, and Gate F measures curvature geometry
directly — so it correctly sees the envelope as envelope and registers no knee. **Two statistics, no
contradiction, one scope violation.** Evidence: `allan_validity_ceiling.json`, `allan_ceiling_sweep.json`.

**Also swept and clean:** `docs/Scale-Field-Arc-Index.md`, `claude/scale_field_reading_grammar.md`,
`docs/Open-Items-Register.md` — no occurrence of the premise (the register's `inflat` hits are duplicate
prints and quote staleness, unrelated).

**Standing requirement going forward: a decision that retracts anything ships this table in the same
commit.**

**Numbering note.** Recorded as D26, confirmed free by reading this file — register highest was D25.
`CLAUDE.md`'s pointer list could **not** be updated in the same commit: that file carries an uncommitted
edit from another session (the 2026-09-08 git-discipline block), and staging it would capture that work
in an unrelated commit, which `CLAUDE.md`'s own explicit-path rule forbids. **The index update is
outstanding and is flagged to Cooper.** **Next free number: D27.**

## D27 — The Massive float endpoint is banned from any computed quantity

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-1

`/stocks/vX/float` is documented "Plan History: Not applicable to this endpoint" — a current snapshot
with no date parameter and no history, marked experimental. Joining it to an event from 2020–2024,
after an unknown number of offerings and reverse splits in between, is a lookahead of the same class
as D4's spine contamination.

**Decision.** The float endpoint may be fetched and stored in the raw archive for orientation only
(F1-T2c). **It may never appear in `event_fundamentals` or any table a downstream phase reads.**
Treated identically to D4's quarantine: a write boundary, not an intent test.

**Standing rule.** Any future fundamentals/float work touching a current-snapshot vendor endpoint with
no history applies the same test before use: does the endpoint carry an as-of date that predates the
event, or does it always describe "now"? If "now," it is archive-only.

## D28 — The as-of anchor for fundamentals is the acceptance timestamp of the latest filing strictly before t0

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-2

Not the event date, not the period end, not `filing_date` — a date, which cannot distinguish a filing
accepted after the close from one accepted pre-open, a distinction that decides correctness for every
pre-market event in this universe. Acceptance timestamps come from the SEC filing index
(`sec_filings.accepted_ns`), never from the vendor.

**Decision.** Every as-of join in F1, and any future fundamentals work, filters strictly on
`accepted_ns < t0_ns`, never `<=`, and never on a bare date field.

**Standing rule.** `t0_ns` itself is defined in D33, below — this decision governs the join condition,
not the anchor's construction.

## D29 — Fundamentals provenance is carried per source vintage, not per field

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-3

All financial line items drawn from one filing share one acceptance timestamp and one accession
number — repeating that provenance once per field, rather than once per group, would multiply the
same fact across a dozen columns for no benefit and create a chance for it to silently disagree with
itself.

**Decision.** `event_fundamentals`'s groups (`flg_`, `shs_`, `fin_`, `si_`, `spl_` — schema in
`prompts/fundamentals_f1.md` §4) each carry exactly one `*_accepted_ns`/`*_asof_ns` and one accession
column for the whole group, never one per field.

**Standing rule.** Any future group added to this table follows the same rule: provenance is declared
at the grain the source actually vintages at, not at the grain of the table's rows.

## D30 — Fundamentals joins resolve on the SEC Central Index Key as of t0, never on ticker

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-4

The universe is **2,930 tickers** across the 20,951 in-scope events. (D1's 2,576 is a different, smaller
frame — 15,763 events — and does not apply here; corrected per Amendment F1-A1 §6, 2026-09-12 — the
original work order mis-cited D1's count against this build's population.) It is a corner of the market
where symbols are recycled after delisting and reverse splits are routine. A ticker-keyed join silently
attaches one company's balance sheet to another company's event.

**Decision.** `ticker_identity` resolves the CIK as of `t0` for every `(ticker, t0)` pair (F1-T1), and
every fundamentals join downstream resolves on CIK, never ticker. Events whose ticker maps to more
than one CIK across the window are flagged `resolved_ambiguous` and carried, not dropped or guessed at.

**Standing rule.** Any future join between this universe and an external company-keyed source resolves
identity first, as its own auditable step, before joining anything else.

## D31 — Share counts are stored as filed; no basis adjustment at write time

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-5

This programme already carries one documented adjustment-basis mismatch (D4: spine numeric columns
carry inconsistent adjustment bases per ticker and per column). It does not need a second, and
`shares_outstanding_observations` is exactly the kind of quantity a well-intentioned adjustment step
would quietly get wrong the same way.

**Decision.** `shs_shares_outstanding` and every raw share-count field are stored exactly as filed.
Split factors are carried as their own series (`spl_` group) so any later conversion is explicit,
auditable, and reversible — never baked into the stored count.

## D32 — No fundamental column is put against any outcome variable under Build F1

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, `prompts/fundamentals_f1.md` DF-6

F1 is a data-layer build: it constructs `event_fundamentals`, produces a coverage report, and stops.
It carries no phase number, tests no hypothesis, and is not the place a regression, split, or
conditional-expectancy claim against a fundamental column gets made.

**Decision.** The first such use requires a written sentence naming the decision the result would
change, and that sentence is Cooper's to write. It is not produced by this build, and no task in
`prompts/fundamentals_f1.md` is authorized to produce it.

**Standing rule.** Same shape as every other "measurement is not permission" boundary in this
programme (D4's write-boundary test, A13(a)) — F1 may build and report; it may not analyze.

### D32 Amendment A1 — the written sentence, signed off

**Date:** 2026-09-13 · **Gate:** post-F1-T6, the proposal "What the preliminary fundamental research
should look like" · **Approved by Cooper:** "i sign off"

D32's gate required exactly one written sentence naming the decision a result would change, before
any fundamental column may be put against any outcome variable. That sentence, as proposed and
signed off:

> **If a partition of the universe on a pre-`t0` observable produces a sub-population whose
> net-expectancy distribution clears the round-trip cost stack — where the full population's does
> not — then D24 and D25's arithmetic reopens on that sub-population, and the universe definition
> changes to that partition. If no partition does, the fundamental layer is documentation and the
> line stays closed.**

Two deliberate properties of this wording, carried over from the proposal that drafted it: it names
**"a pre-`t0` observable"**, not specific columns, so no candidate split is smuggled into the
question in advance; and it ties a positive result to **the universe definition itself changing**,
not merely to "the arithmetic reopens" with no consequence — a result that reopens D24/D25 without
changing what gets traded is the failure mode this amendment exists to foreclose.

**What this unblocks.** A pre-registered partition test (not a regression, not a search across all
`event_fundamentals` columns) comparing net-expectancy distributions across a small number of
declared splits, run against a population-scale outcome variable, with the detection-price-decile
partition run first as a null/competing-explanation control. Full design: the proposal document
this amendment quotes from (not itself a committed artifact — the design becomes a phase prompt,
per `docs/Agent_Prompt_Standard.md`, before execution).

**What this does not do.** It does not authorize the `companyfacts`-based `fin_` element mapping
(F1-T4f, still not built — nothing has changed that conditional). It does not reopen D32's own
build/report boundary for `event_fundamentals` itself, which stays as constructed. It does not
pre-approve any specific split, kill condition, or horizon — those are set in the phase prompt that
executes against this sentence, before that phase's own T0.

## D33 — t0 for Build F1 is a tiered construction; no single anchor covers the universe

**Date:** 2026-09-11 · **Gate:** Build F1 pre-flight, resolved with Cooper before F1-T1

Neither the canonical spine nor any existing detection artifact carries a `t0` covering all ~20,951
in-scope events at any single precision:

- `results/phase_10/artifacts/v2_r13_detection.parquet` carries the nanosecond-precision, D7-derived
  `det_ns_poll1` — "CAUSAL" per `research/phase_10/v4_t5_t6.py:36` — at threshold 1.3 for 114 rows,
  **110** of which have an actual crossing (4 are `never_crosses = TRUE`, meaning the price never
  reaches 1.3× the T-1 RTH close, so there is no crossing timestamp to record). Confirmed, by search,
  to be the only nanosecond-precision detection artifact in the repo; no universe-scale version
  exists anywhere.
- `results/phase_8/artifacts/a102_detection_anchors.parquet` has 15,763 rows total, of which
  **15,369** carry a defined `det_minute` (the other 394 are the same `never_crosses` condition at
  a larger scale) — matching D15's own, independently recorded "detection-universe" population of
  15,369 exactly. `config/phase_11.json`'s `reused_frozen` block already treats this artifact as the
  standing frozen anchor for the most recently completed phase.

Using the nanosecond anchor alone, as its precision would recommend, leaves **20,841 of 20,951 events
(99.5%) with no anchor at all** — a table that would still pass every row-count assertion in
`prompts/fundamentals_f1.md` §5 while carrying no filing-proximity or share-count join for nearly the
whole universe.

**Decision.** F1's `t0_spine` (a new artifact this decision names, not in the original work order)
takes the finest anchor actually available per event, in this order:

1. `det_ns_poll1` from `v2_r13_detection.parquet`, for the 110 events with an actual crossing
   (filtered to `threshold = 1.3`, matching this artifact's own pin in `config/phase_10_v4.json` —
   confirmed before use, not implied by the filename; the file carries three threshold values).
2. Else, `a102_detection_anchors.parquet`'s `det_minute`, resolved back to that bar's `first_trade_ts`
   in `event_minute_bars_v2` (the table `a102_detection.py` itself joined to produce `det_minute`),
   rather than reconstructing wall-clock time from the minute-index grid independently — the source
   table already carries the exact nanosecond timestamp, so re-deriving it through calendar
   arithmetic adds DST/early-close risk for no benefit.
3. Else, the first regular-session (09:30–16:00 ET) trade timestamp of `event_date_canonical` for
   that ticker, read directly from that event's own `data/filtered/{TICKER}_{DATE}_{MOM:.2f}/`
   folder (DuckDB-over-pandas is a rule about the 4.9B-row aggregate tables, not a per-event targeted
   read this small — the same read pattern `research/phase_10/common.py` already established).

Every row carries `t0_source ∈ {nanosecond_poll1, minute_a102, first_trade_fallback, unavailable}`.
**Run and verified** (`results/fundamentals_f1/artifacts/t0_spine.parquet`,
`t0_assemble_summary.json`): `nanosecond_poll1` = 110, `minute_a102` = 15,259, `first_trade_fallback`
= 5,582, `unavailable` = 0. Sum = 20,951, exactly the universe. **F1-T3f's poll-boundary question is
answered only for the `nanosecond_poll1` tier** and is reported as not-measurable-at-that-precision
for the other two tiers — stated plainly in the digest, never silently extrapolated from a coarser
tier.

**Consequence acknowledged.** `t0` under tiers 2 and 3 is coarser than the "moment of detection" D7
defines. This is acceptable for F1's purpose — filing-proximity and share-count timing operate on a
scale of hours to months, not seconds, except at the single edge case F1-T3f asks about, which this
decision scopes to the tier that can actually answer it.

**Standing rule.** Any future work joining fundamentals or any other slow-moving data source to this
universe's `t0` reuses `t0_spine`, keyed by `event_id` — it does not re-derive t0 by picking whichever
anchor artifact happens to be at hand.

**Numbering note.** Recorded as D27 through D33, confirmed free by reading this file — register
highest was D26, next free D27. `CLAUDE.md`'s pointer list is updated in the same commit.
**Next free number: D34.**

---

## D34 — Cooper authorized one-time live research to verify Phase 12's LULD parameters; D14 and row 4 stand unchanged for everything else

**Date:** 2026-09-13 · **Gate:** Cooper's explicit chat authorization, quoted in full below, given
after Phase 12's T0a/T0b ran and T0c reported its 7 remaining unfilled `[Cooper]` slots.

**What was authorized, verbatim:** *"i sign off on everything and authorize you to fill empty slots
with your best intuition. though these are to be flexible. look at the drafts 1 is most likely a much
closer match to the nasdaq's real luld policy, research that and verify."*

**Decision.** For Phase 12's `config/phase_12.json` specifically, and for this instance only, the
agent was authorized to (a) perform live web research (WebSearch/WebFetch — tools available to this
session despite D14 describing the *research pipeline's* environment as offline) to verify the LULD
band parameters against Nasdaq's actual policy, and (b) fill the remaining numeric `[Cooper]`
thresholds with the values the config file itself had already proposed, explicitly marked flexible.

**Why this does not weaken D14 or Escalation row 4.** D14 ("environment is offline") describes what
Phase 12's own committed scripts (`prompts/phase_12.md`'s task list, not yet run past T0c as of this
decision) can do at run time — no network fetch happens inside any committed script, now or after
this decision. Escalation row 4 ("no band parameter used that does not cite a
config key") is unaffected — every parameter still must and does cite a key in `luld_bands`. What
changed is narrower and one-directional: **Cooper personally directed a specific sourcing task in
chat**, which is different in kind from the agent silently inferring a value from memory or from the
data (the thing row 4 and D14 actually exist to prevent). No future phase inherits this authorization
automatically — an agent citing this decision as license to source its own exchange-mechanics data
without a fresh, explicit instruction has misread it.

**What the research found, in brief** (full account with per-fact confidence levels:
`docs/data/luld_plan_reference.md`; the specific corrections: `config/phase_12.json`'s
`_corrections_2026_09_13` block):

1. **A real error was caught and fixed.** The 2026-08-31 draft had the Tier-2 closing-window
   doubling boundary backwards — it read "priced BELOW $3.00 doubles, at or above does not."
   Corroborated across Cboe's technical-spec FAQ and independent NYSE/CTA-Plan/Nasdaq-Trader
   trader-notice sources (Amendment 18, effective 2020-02-24): the boundary is **"reference price at
   or below $3.00 doubles; above $3.00 does not"** — the $3.00 case itself doubles, the opposite of
   the draft. This is exactly the boundary the config's own note already flagged as load-bearing for
   this universe (median event crosses $3.00 mid-event, per Phase 11 A2-6).
2. **A population-relevant gap was found and closed.** This cohort's dev sample includes an event
   (AACG, 2020-02-18) six calendar days before Amendment 18 took effect. Pre-Amendment-18, doubling
   applied in *both* a 9:30–9:45am window (since eliminated for all securities) and the 3:35–4:00pm
   window, for *all* tiers with no Tier-2 price exclusion. `config.luld_bands.pre_amendment_18_regime`
   now carries this branch; no further band/tier/doubling changes were found between 2020-02-24 and
   2024, so the rest of the cohort (`era_2022_2024`) needs no further branching.
3. **Cooper's own hunch about the two draft sources was directionally right and is recorded as
   answered, not just accepted:** draft source 1 (luldplan.com) reproduced the correct band table and
   the correct previous-close-selects-the-bracket rule, but also reproduced the boundary-direction
   error above; draft source 2's content could not be independently re-extracted as text this session
   (PDF extraction failed), so the correction came from a third, converging set of sources rather than
   from directly arbitrating between the two drafts. Recorded honestly rather than claiming source 1
   was confirmed superior on every point.
4. **Two secondary sub-details remain moderate-confidence, flagged rather than resolved**: the
   reference price's exact recalculation cadence, and whether sub-$0.75 doubling is a distinct rule
   or a minimum-price-variation-floor consequence. Neither is load-bearing at this universe's
   observed price range (~$2.21–$4.52).

**Provenance boundary.** `docs/data/luld_plan_reference.md` is a **secondary, compiled** reference —
it cites and quotes primary-adjacent sources (FINRA, Cboe's FAQ, luldplan.com, and a search synthesis
of NYSE/CTA-Plan/Nasdaq-Trader/SEC-DERA notices) but is not a transcription of the LULD Plan's own
legal text or an SRO rule filing, which did not extract as readable text with the tools available
this session. `config/phase_12.json`'s `_STATUS` field is worded accordingly
("VERIFIED WITH NOTED EXCEPTIONS," not "VERIFIED").

**Numbering note.** Recorded as D34, confirmed free by reading this file — register highest was D33,
next free D34. `CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D35.**

---

## D35 — Condition/indicator code dictionary research authorized and attempted; the two codes that matter remain unresolved

**Date:** 2026-09-14 · **Gate:** Cooper's explicit authorization via a structured decision request
("Look up the code dictionary first," in response to a question laying out Phase 12's Stage A gate
result and three options). Same shape as D34, scoped to this instance only.

**What was authorized.** Route 2 of Phase 12 (condition/indicator codes) identifies zero candidate
halts because no code dictionary exists on disk (`config.phase_12.json`'s `dictionary_path = NONE`,
confirming Phase 11 A2-11). Cooper authorized live web research to find and verify a real
dictionary, the same method as D34's LULD research, specifically to see whether it would let route
2 contribute to the Stage A gate.

**What happened — a good-faith attempt that did not resolve the load-bearing codes.** Full account:
`docs/data/condition_indicator_code_reference.md`. Three codes were resolved with high confidence
(trade condition 37 = Odd Lot Trade; 2 = Average Price Trade; 14 = Intermarket Sweep, already
confirmed in this repo via D26, cross-referenced not re-derived). **None of the three bear on halt
identification.** The two codes that actually matter — quote indicator codes 3 and 7, found
exclusive to candidate-gap windows in T2a's census — **could not be resolved.** Roughly a dozen
search/fetch attempts across the vendor's own documentation, an authenticated API endpoint (no key
available), primary regulatory specifications (NYSE, Nasdaq/UTP, CTA — all PDF, none extracted as
readable text in this session, the same failure mode D34 hit for a different set of documents), a
GitHub API-wrapper repository, and a market-microstructure glossary site (403 Forbidden) all failed
to surface the vendor's specific numeric-code mapping. The raw regulatory letter-coded quote
conditions (`R`, `A`, `B`, `H`, `W`, `O`) were found, but the vendor (Polygon/Massive, per its own
documentation) re-numbers these into its own proprietary numeric scheme, which was not independently
recoverable without the authenticated endpoint.

**Consequence.** `config/phase_12.json`'s `dictionary_path` **stays `NONE`.** Route 2 still
identifies nothing; the Stage A gate result (`results/phase_12/artifacts/t3_gate.json` — 9
corroborated events vs. a floor of 50; 90.3% single-route-only share vs. a 60% ceiling) is
**unchanged** by this research. No task was re-run on the strength of a partial dictionary that
doesn't cover the two decision-relevant codes — doing so would have been exactly the kind of
"looks resolved but isn't" result this programme's culture exists to avoid.

**Why this is recorded as a decision despite resolving nothing.** So a future session does not
re-attempt the same dead ends without knowing they were already tried, and so "we looked and
couldn't find it" is distinguished from "we didn't look" in the permanent record — the same reason
`claude/scale_space_lessons.md`'s absence is tracked as an open defect rather than silently
re-searched-for each time it's cited.

**Numbering note.** Recorded as D35, confirmed free by reading this file — register highest was
D34, next free D35. `CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D36.**

---

## D36 — Reg SHO 201 researched and measured as a first step; D5's long-only constraint is unchanged

**Date:** 2026-09-14 · **Gate:** Cooper's explicit authorization via a structured decision request
(same request as D35's — Phase 12's Stage A gate result was presented alongside a separate
short-side question; Cooper selected "Yes, research Reg SHO 201 as a first step").

**Scope, stated first because it is the most important line in this entry.** This decision
authorizes exactly one thing: researching SEC Regulation SHO Rule 201 (the short-sale circuit
breaker) and measuring, per historical event, whether and when it would have triggered. **It does
not authorize, imply, or begin any short-side strategy work.** D5 ("Long-only... Do not specify,
implement, or measure short-side or fade variants. Do not implement SSR or borrow logic") stands
completely unchanged. `docs/Universe-Decisions.md` D25 named three things that could each
independently close the short-side question this programme has left open since D5: locate/borrow
availability, halt/reopen risk, and Reg SHO 201 status. This decision supplies research on the
third; the first remains unavailable in this checkout and the second (Phase 12) is measured for
the long side only and would need separate work to condition on a short entry.

**What was done.** Live web research (WebSearch/WebFetch), same method as D34/D35, sourced
directly from the SEC's own FAQ page on Rule 201
(`docs/data/reg_sho_201_reference.md`). **Rule, verified**: a 10%-or-more intraday decline from the
prior day's regular-hours closing price (measured on traded prices, not the bid/ask) triggers a
short-sale price-test restriction for the remainder of that day and the following full trading
day. Previous close computed from tick data (D4-safe), reusing Phase 12's own construction
(`research/phase_12/t2b_band_arithmetic.py`) rather than rebuilding it.

**What was measured.** Per-event trigger check on the 56-event dev sample
(`research/reg_sho_201/t1_trigger_check.py`, `results/reg_sho_201/REPORT.md`). 3 of 55 events
(5.5%; 1 excluded, no computable previous close) trigger Rule 201 on the event day. The median
event's own day-low never falls below its prior close (median max intraday decline: −1.8%) —
consistent with a momentum-selected cohort chosen for sharp upward moves. **No interpretation of
what this means for tradeability is offered** — Evidence Standard.

**What remains closed.** The short-side question itself. Answering it fully still needs
borrow/locate availability (unavailable) and a short-conditioned halt-risk measurement (not yet
run). This decision closes nothing and opens nothing beyond the fact recorded here; it is a data
point, not a reopening.

**Numbering note.** Recorded as D36, confirmed free by reading this file — register highest was
D35, next free D36. `CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D37.**

---

## D37 — Phase 13 closes as read, uncorrected; its headline numbers carry a known, quantified, one-directional look-ahead bias

**Date:** 2026-09-14 · **Gate:** Cooper's explicit decision via a structured decision request,
presented after Phase 13's T4 (tick-level confirmation) fired a hard stop. Cooper selected "Close
Phase 13 as read, uncorrected" over two other options (fix and rebuild all of T1–T3; or fix and
re-verify only T3b).

**What Phase 13 is.** `phase/13`, executing D32 Amendment A1's gating sentence: a pre-registered,
exploratory partition of the universe on three pre-`t0` fundamental observables
(`flg_dilution_form_before_t0`, share turnover, `spl_reverse_split_365d`) against a newly built
population-scale outcome variable (P0: per-event MFE/MAE in round-trip-cost-multiple units at
5/15/30/60 min), with detection-price decile as a competing-explanation control arm.
**Exploratory, no kill condition** (Cooper's own 2026-09-13 amendment) — no split was ever going
to be declared to "clear" anything. T0–T3 and T5 (charts, Verification Block, digest, REPORT.md)
ran and were reported as complete, gate mode sync-required, pending Cooper's review.
`results/phase_13/REPORT.md`.

**What T4 found.** Cooper triggered T4a, targeting T3b (share turnover) for tick-level
confirmation. On the 50-event dev sample, tick-derived and bar-derived MFE cost-multiple
disagreed **one-directionally** (bar-derived value never smaller) in 36% of events at the 5-min
horizon, 14% at 15/30/60 min. Traced directly
(`research/phase_13/t4b_lookahead_diagnosis.py`) to `t1_build_p0.py`'s window selection:
`minute_index <= t0_minute_index + h` always includes the full final minute bucket, whose
clock-time end lands up to 60 seconds past the intended `t0 + h minutes` mark. Population median
excess is **59.14 seconds** — because per D33, 73% of events construct `t0_ns` as the start of a
minute bucket, so the offset into that final minute is under 1 second for most of the population,
not a random ~30s average. As a share of the labeled horizon: median excess **19.7% at 5 min,
6.6% at 15 min, 3.3% at 30 min, 1.6% at 60 min.** This reaches every headline number already
reported in T1 (P0 itself), T2 (the price-decile control), and T3a/b/c (all three splits) —
**T1's coverage stats are the sole exception** (coverage asks whether a bar exists at all, not
the window's exact length).

**Per `CLAUDE.md`'s Escalation rule, this was a hard stop and was treated as one**: nothing
already committed at T0–T5 was patched or rebuilt to fix it. The diagnosis script and its output
are committed (`results/phase_13/artifacts/t4b_lookahead_diagnosis.json`); `t1_build_p0.py` was
not touched; T4a's own full-population run (which would have needed the fix first, or it would
just produce a second set of numbers needing the same correction) was never executed.

**Cooper's decision, verbatim in effect: close as read, uncorrected.** No fix, no rebuild. The
existing T0–T3/T5 report, charts, and digest stand exactly as committed — per this program's
standing "banner, don't delete" convention, this decision and a closure banner at the top of
`results/phase_13/REPORT.md` record the bias in place rather than rewriting or removing the
original numbers. **Why this is a defensible close, not a shortcut:** Phase 13 carried no kill
condition from the start — no decision or threshold in this programme was ever going to hinge on
these exact numbers being unbiased, only on the general shape of the distributions each split
produced. A bias that is worst (19.7%) at the shortest horizon and shrinks to 1.6% by 60 minutes
is unlikely to reverse the largest population-aggregate separations already reported (T3b's
~3x gap, for instance), though it is not re-verified at corrected precision and should not be
treated as such.

**What this does not do.** It does not certify Phase 13's reported numbers as unbiased — the
opposite; every MFE/MAE figure in that report should be read as biased slightly toward larger
values than the true tick-level number, worst at short horizons. It does not reopen D24/D25 (no
split cleared anything, biased or not). It does not authorize any other phase's outcome-variable
construction to skip a similar window-boundary check — if anything, this is now a named failure
mode (`docs/Research-Library-Map.md`'s Phase 13 entry and this decision) any future phase building
a horizon-windowed outcome variable from `event_minute_bars_v2` should check against directly,
the same way `t1_build_p0.py`'s own README-level comment already flagged the analogous
`FUNDAMENTALS_ROOT` bug class as "caught here before it could repeat."

**Numbering note.** Recorded as D37, confirmed free by reading this file after merging
`origin/master`'s current tip (which carried D34–D36 and the D32 Amendment A1 text/data-root fix
`phase/13` had been cut before) into `phase/13` first — register highest was D36, next free D37.
`CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D38.**

---

## D38 — Measurement studies that fit no parameters may use chronological splits with repeat tickers

> **D38 — Measurement studies that fit no parameters may use chronological splits with repeat tickers.**
> *Date:* 2026-09-23 · *Gate:* attention/excursion design, Cooper-approved.
> **Decision.** For a study that fits, tunes or selects no parameter on the data being split, the
> standing ticker-blocked rule ("no ticker on both sides") is replaced by: chronological slices; repeat
> tickers permitted across slices; every uncertainty estimate clustered by ticker; every read repeated on
> first-seen tickers as a sensitivity.
> **Why.** The ticker-blocked rule exists to stop a fitted model memorising a name. With nothing fitted
> there is nothing to memorise; what remains is non-independence of repeat runs, which clustering
> addresses. Enforcing the rule on this universe removed 83% of the proposed final slice (2,254 of 2,704)
> and 67% of the selection slice (3,610 of 5,409) — these names run repeatedly.
> **Scope.** Any study that fits, tunes, or selects anything — a threshold, a weight, a model — remains
> under the ticker-blocked rule. A study that later begins fitting inherits the rule from that point.

Appended verbatim from `prompts/attention_excursion_b1.md` (Part II, T0c) by Brief 1's T0c, on branch
`explore/attention-excursion-b1`. **Numbering note.** Recorded as D38, confirmed free by reading this
file and the same file on `origin/master`, `origin/explore/fundamental-e1`,
`origin/explore/fundamental-e2` and `origin/claude/attention-and-the-excursion-v3` — register highest
was D37 on every one. `CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D39.**

## D39 — Shape atlas S1 is an exploratory, hindsight-by-design exception to D32

**Date:** 2026-09-27 · **Gate:** shape atlas S1 (`prompts/shape_atlas_s1.md`) §6, flagged before the build ·
**Approved by Cooper:** "Include; log a D39 exception", 2026-09-27.

**Decision.** S1 may describe F1-layer columns per post-τ path type, which is an outcome: shares
outstanding, reverse split in the past 365 days, short interest, turnover (its denominator is F1's
split-corrected share count), and the F1 filing and dilution flags. Each is shown as a full distribution
per type, with n.

**Scope.** S1 only. S1 is exploratory with hindsight used by design (Cooper, 2026-09-27); nothing in it
is a tested result. It is not the partition test D32 Amendment A1 authorises, it does not satisfy A1's
gating sentence, and nothing it shows reopens D24 or D25 or changes the universe definition. Any later
use of a fundamental column against an outcome as evidence still goes through D32 A1.

**Recorded alongside (same approval, no separate number).** S1's §4c across-time stability check fits
clusters on 2020–22 and assigns 2023–24 with tickers on both sides, as the brief is written; it is also
run ticker-blocked (every ticker seen in the fit period removed from the assigned period), and both are
reported side by side. The standing ticker-blocked rule is otherwise unchanged.

**Numbering note.** Recorded as D39, confirmed free by reading this file and the same file on every
`origin/*` branch (highest D38 on `explore/attention-excursion-b1` and `-b2`, D37 elsewhere).
`CLAUDE.md`'s pointer list is updated in the same commit. **Next free number: D40.**

## D40 — 2025 is sealed for the book as a whole

> **D40 — 2025 is sealed for the book as a whole.**
> *Date:* 2026-09-30 · *Gate:* chop regime C1, Cooper-approved.
> **Decision.** The 2025 events (file2, outside D1, about 5,200) are read once, for the book of long-only
> strategies as a whole, after every component (regime filters, entries, exits, sizing) is frozen and
> committed. No component is tested on 2025 on its own. Components are checked on 2023–24, with tickers
> absent from 2020–22 as the primary read and all events beside it, clustered by ticker.
> **Why.** Every D1 year has been read (S2's rolling folds tested 2022, 2023 and 2024). 2025 is the only
> untouched data. Spending it on one component leaves the book with no clean test.
> **Scope.** Anything that fits, tunes or selects, including a threshold set by eye.

Appended verbatim from `prompts/chop_regime_c1.md` §2 by C1's T0, on branch `explore/chop-regime-c1`.
**Numbering note.** Recorded as D40, confirmed free by reading this file and the same file on every
`origin/*` branch (highest D39 on `origin/master`, `origin/explore/shape-atlas-s1` and
`origin/explore/shape-classifier-s2`; lower elsewhere).

## D41 — Chop regime C1's suite is an exploratory, by-eye exception to D32

**Date:** 2026-09-30 · **Gate:** chop regime C1 (`prompts/chop_regime_c1.md`), flagged at T0 before the
config was committed · **Approved by Cooper:** "Log D41 exception (Recommended)", 2026-09-30.

**Decision.** C1's tuning suite may put F1-layer columns beside outcome panels: `turnover_t` and
`turnover_rate` (their denominator is F1's split-corrected share count, re-anchored at τ by S2) as a
by-eye filter condition and in the G2 gallery finder, and the dilution flag as a facet on the outcome
panels. Every such view shows full distributions with n.

**Scope.** C1's suite only. It is exploratory and set by eye; it is not the pre-registered partition test
D32 Amendment A1 authorises, it does not satisfy A1's gating sentence, and nothing it shows reopens D24 or
D25 or changes the universe definition. A committed filter that holds a turnover condition, when C2 checks
it on 2023–24, inherits this question: that check is not an A1 test either unless a brief makes it one.
Any other use of a fundamental column against an outcome as evidence still goes through D32 A1.

**Numbering note.** Recorded as D41, appended in the same commit as D40 (register highest D39 on every
`origin/*` branch before this commit). `CLAUDE.md`'s pointer list is updated in the same commit.
**Next free number: D42.**

## D42 — Filing and share-count groups may be tested once against net trade returns

**Date:** 2026-12-12 · **Gate:** D32 / D32 Amendment A1 · **Approved by Cooper:** "1", 2026-12-12, in answer to a
message offering as option 1 "Share count and filing data (my pick). [...] Your D32 rule requires your approval
before I test it against returns", with the test and pass line to be written before any return is read and 2024 kept
for the final check.

**Decision.** The study in `research/filing_partition/` may put filing, share-count and short-interest groups known
at the decision time against net long-only trade returns: 8 declared groups on 3 declared trades, 2020-2022 first,
then the frozen survivors only on 2023, then 2024.

**Scope.** That study only. It is a pre-registered partition test of the kind D32 Amendment A1 describes. Its result
does not by itself reopen D24 or D25 or change the universe definition; A1's sentence is applied by Cooper after
reading it. No financial-statement field is used (Amendment A1 does not authorise the `companyfacts` mapping). D5
(long only) and D40 (2025 sealed) are unchanged.

**Prior looks, on the record.** Phase 13 already split 2020-2024 on a dilution flag, turnover and reverse splits
against best and worst excursions over 5-60 minutes (D37 caveat), and S2 used turnover and the dilution flag as model
inputs. For those columns 2023-2024 is not untouched. No earlier study used 8-K news or measured net returns by group.

**Numbering note.** Recorded as D42, confirmed free by reading this file on every `origin/*` branch (highest D41).
**Next free number: D43.**

### D42 Amendment A1 — one held-out read of a group that did not pass

**Date:** 2026-12-12 · **Approved by Cooper:** "yes", 2026-12-12, to "Do you approve reading 2023, and then 2024 if
2023 is positive, for the earnings trade only?"

No group passed on 2020-2022, so D42's order stopped. This amendment allows the earnings 8-K group, on the trade held
from near the T0 close to near the T+3 close, to be read unchanged on 2023, then on 2024 only if 2023 is positive. No other
group or trade is read on those years. Pass line: `research/filing_partition/PREREG.md`, Amendment 1.

### D14 Amendment A2 — Scoped network exception: 2026 availability and size check

**Date:** 2026-12-12 · **Approved by Cooper:** "yes, check the 2026 data availability and size", 2026-12-12, to "Do you
approve going online to check that 2026 trade, quote and filing data is available and how big it is, without downloading
the full set yet?"

**Allowed.** Read-only requests to the Massive API (key read from `.secrets/`, never printed) and to SEC EDGAR, for 2026
dates only: whether trades, quotes and 8-K filings are served and with which fields; event counts on a random sample of
2026 sessions; row counts and sizes for a small random sample of events.

**Not allowed.** The full pull, any 2025 date (D40), and any price or return after an event's decision time. Sampled tape is
counted in memory and discarded; only counts, sizes and field names are kept. Downloading 2026 and testing the earnings
rule on it each need a separate approval. D14 is otherwise unchanged. Consumes no decision number; next free stays D43.

**As run (2026-12-13).** Requests went to the Massive API and SEC EDGAR as allowed, and also to Massive's public pricing and
documentation pages, which the list above did not name, to learn which plan serves quotes. No tape was served (HTTP 403).
Result: `research/filing_partition/RESULTS.md`, last section.

### D14 Amendment A3 and D42 Amendment A2 — one read of 2026 for the earnings rule, from minute bars

**Date:** 2026-12-13 · **Approved by Cooper:** "yes", 2026-12-13, to "Do you approve downloading the 2026 minute bars and SEC
filings for the earnings events, and running the unchanged earnings rule on them once?"

**Network (D14).** Massive API and SEC EDGAR, 2026 dates only: daily bars, ticker reference, 8-K filing lists and minute bars for
the earnings events. Raw minute bars are kept in `data/raw/earnings_2026/`. No tick data, no 2025 date (D40).
**Outcome read (D32/D42).** The earnings 8-K group on the T0 close to T+3 close trade, unchanged, once. No other group or trade.
Line: `research/filing_partition/PREREG.md`, Amendment 2. Clearing it reopens nothing by itself. Consumes no decision number.

## D43 — The Nasdaq-book level line closes as a trading line; the per-order feed stays offline

**Date:** 2026-12-16 · **Approved by Cooper:** "i agree with the terminal, record", 2026-12-16, in answer to the delegated
panel's report (`results/databento_mbo/decisions_2026-12-16.md`). Read as agreement with the Terminal-engineering seat's
positions, which are also the panel's outcome on D-A to D-F; the note's carve-out on D-E is part of what was agreed.
Delegation that produced the panel: "let a swarm decide the decisions", 2026-12-16.

**Decision.**
- **D-A** The per-order age and band structure stays offline in `research/databento_mbo/resting_orders/replay.py`; `feed.mbo` is not
  extended for it. If a pre-registered test later needs it, the route is a separate stream (`feed.mbo_age`, own module, own cache
  namespace, own VERSION), never another `_mbo.py` version bump.
- **D-B** The bid-side aged near-band depth association (about -2 to -8 bp per SD) is a descriptive control variable only. It is not
  a filter or a tie-breaker in any strategy.
- **D-C** "Large resting orders are pulled as price approaches" is dropped as a design assumption (resting-order report section 5.2:
  large orders near the mid are pulled less than other orders in every approach state).
- **D-D** Reach probability (ask size in the way of a level) does not drive exit or target design for now: an exit-only test needs a
  long entry with positive gross expectancy, and none exists.
- **D-E** The level-based line closes as a trading line. Carve-out, measurement only: `config/regimes.json` (the two studies redone
  across 12 regime axes, family of 72 tests) and `config/book_cost_risk.json` (three non-directional cost and risk studies). No
  fitting, no strategy, no Terminal change from either.
- **D-F** 2024 is spent for these questions and is a seen slice; it is not read again here. 2025 stays sealed.

**Scope.** This reopens nothing. D5 (long only), D24 and D25 (the long thesis closed at both ends), D26 (the within-session timing
line closed) and D40 (2025 sealed) are unchanged. A hypothesis that comes out of the carve-out studies needs its own pre-registered,
controlled test and, for anything touching D24 or D25, a numbered Cooper decision. The panel's observation that the strategy did worse
than random entry (p_ge 0.995) is recorded and not acted on: D5 bans the short side.

**Measured premises.** Dev-sample round-number strategy: n=98 trades, 27 tickers, mean net -107 bp, ticker-clustered 95% CI
[-136, -83], random-entry control p_ge 0.995; with the book term off n=105, -103 bp. The one effect that replicated in all three
slices is below the cost floor (about 50 bp median spread, 71 bp stack of record). Details, votes and dissent:
`results/databento_mbo/decisions_2026-12-16.md`.

**Prior looks, on the record.** Both MBO studies read 2024 once, from the same ranked sample. The dev sample was read by three
strategy runs on this line, an earlier ML scalp line (the Nasdaq book added nothing) and earlier agent legs.

**Retraction Sweep.** The withdrawn premise (D-C) is cited nowhere as a design assumption outside the studies that tested it; table in
the decision note. Nothing to correct.

**Numbering note.** Recorded as D43, confirmed free by reading this file on every `origin/*` branch (highest D42).
`CLAUDE.md`'s pointer list is updated in the same commit.
**Next free number: D44.**
