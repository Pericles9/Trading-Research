# Delegated decisions on the Nasdaq-book line (2026-12-16)

**Status: delegated, NOT ratified by Cooper. Not a numbered D-entry** (`docs/Universe-Decisions.md` is untouched; "Next free number: D43" is unchanged).
**Scope sentence: this reopens nothing. D5, D24, D25, D26 and D40 are unchanged; 2025 stays sealed.**

## Delegation
Cooper, 2026-12-16: "comit this, let a swarm decide the decisions, then have another swarm do the studies again but considering different regimes and other conditions. then keep working."
Five independent panel members (fresh agents, read-only, same brief and options, each given a different seat) voted on the decisions below. This note records their votes; it is not a decision of the approving authority. Cooper may ratify, amend or reverse any line.

## What the panel was shown
- `results/databento_mbo/resting_orders/REPORT.md` and `results/databento_mbo/level_crossings/REPORT.md` (commit `b7f687c`).
- The dev-sample round-number strategy (`strategies/agent_mbo_level_run.py`, `indicators/agent_mbo_levels.py`): full rule n=98 trades, 27 tickers, mean net -107 bp, ticker-clustered 95% CI [-136, -83], random-entry control p_ge 0.995 (run `b97543528ebf`); book term off n=105, -103 bp (`29ca285a8dc3`); book term reversed n=10, -36 bp CI [-85, +56] (`c2ef1fe19852`). Pooled event study: Spearman 0.001 / 0.016 between ask-path size and forward 3-minute mid return, n=42,844 rows (n_eff about 2,393).

## Votes (option numbers as put to the panel)
| | Statistician | Microstructure | Engineering | Governance | Ambition | **Outcome** |
|---|---|---|---|---|---|---|
| D-A feed extension for per-order age | 1 | 1 | 1 | 2 | 2 | **1: keep offline (3 of 5)** |
| D-B aged bid-depth effect | 3 | 3 | 3 | 3 | 3 | **3: descriptive control only (5 of 5)** |
| D-C "large orders are pulled on approach" | 1 | 1 | 1 | 1 | 2 | **1: drop (4 of 5)** |
| D-D reach probability drives exit / target design | 1 | 1 | 1 | 1 | 4 | **1: no, not now (4 of 5)** |
| D-E next step for the level line | 1 | 1 | 1 | 3 | 1 | **1: close as a trading line (4 of 5)**, see the carve-out |
| D-F status of 2024 | 1 | 1 | 1 | 1 | 2 | **1: spent for these questions, a seen slice only (4 of 5)** |
| D-G how to record this | n/a | n/a | n/a | 1 | n/a | **1: this note** (one vote; adopted) |

## The decisions, each with its measured premise
- **D-A keep offline.** The only replicated tradable-looking effect is -2 to -8 bp per SD (winsorized about -4, raw about -7) against a median spread of about 50 bp, a 60 s return SD of about 217 bp and the 71 bp stack (resting_orders §5.4c). A strategy test of a 4-7 bp effect needs on the order of 25,000 independent trades (statistician's estimate; ticker clustering makes it worse). `research/databento_mbo/resting_orders/replay.py` already carries age and band fields and is brute-force tested, so promotion stays cheap if a gross-positive entry ever needs it.
  *Dissent (governance, ambition):* a minimal age-bucketed column set is what the SOP asks for once a test needs it. *If overridden*, the engineering seat's plan: a second stream `feed.mbo_age` (new module `indicators/_mbo_age.py` built on the `replay.py` kernel, its own cache namespace `cache/mbo/feed_age/`, its own VERSION; do NOT bump `_mbo.py` VERSION 4, which would orphan 400+ cached days); tests against a plain-loop reference plus a cut-at-clock look-ahead test; `_selftest` stub; about 1.5-2 dev-days.
- **D-B descriptive control only.** 2020-22 chose the cells; only 2023 and 2024 are replications. 2024 bid <0.5 `aged` on ranks includes zero (-0.33 [-0.75, 0.19]); 4 of 6 near-band cells exclude zero in 2024; the marginal Spearman is about 0 (-0.02 to 0.00). The effect exists only as a partial coefficient and is 8-15% of the spread.
- **D-C drop.** Large orders within 0.5 sigma-minutes are pulled less than other orders in every approach state (about 4-5% vs 22-24%, §5.2); pulls track movement of the mid in either direction; the approach-minus-flat contrast shrinks from +0.95 (2020-22) to +0.62 (2023) to +0.29 [-0.31, 0.81] (2024). *Dissent (ambition):* keep it for premarket, where the tables exist but were never analysed. This is carried into the regime swarm as a declared test (axis R1), not as a design assumption.
- **D-D no, not now.** Reach probability is the best replicated result (monotone in all three slices), but it is partly mechanical and may be an activity proxy: the denominator is last-minute traded dollars, which the same study shows selects quiet tape (§0 item 3), and B-path had no placebo or absolute-dollar control. An exit-only test needs a long entry with positive gross expectancy; none exists (empty-level random-entry cross returns -32 to -58 bp; D24/D25 closed). `ar_path` / `ar_usd` already exist on `feed.mbo`, so no engineering is needed if the precondition is ever met. *Dissent (ambition):* a paired exit-design measurement on random entries needs no positive entry edge. The regime swarm adds the missing controls (absolute dollars, matched traded dollars) to the reach gradient, which is the evidence that would reopen this.
- **D-E close as a trading line, carve-out.** The strategy did worse than 99.5% of random-entry replicates; the book term was irrelevant (-103 bp with it off); heavy-versus-empty direction and cross-returns change sign across slices; the "most stable" stall result is reproduced by the placebo. *Carve-out:* a descriptive, measurement-only regime re-read on 2020-23 is allowed (Cooper has asked for it). It starts no fitting, makes no Terminal change, and reads neither 2024 nor 2025. The recorded condition: any hypothesis that comes out of it needs its own pre-registered, controlled test and, for D24/D25, a numbered Cooper decision. The fade reading of "worse than random" is recorded and not acted on: D5 bans the short side.
- **D-F 2024 spent.** Both studies read 2024 once, drawing it from the same ranked sample (first 120 vs 100 random plus 13 dev), so the same event-days were seen twice; the D-B and D-D hypotheses were partly selected because they replicated there. Checks use 2023 plus first-seen tickers. *Dissent (ambition):* usable for new hypotheses frozen before the read; unadopted.

## Prior looks, on the record
Both studies read 2024 once. The dev sample (50 events) was read by three strategy runs on this line, by an earlier ML scalp line (v1-v4, the Nasdaq book added nothing) and by earlier agent legs. Two outcome-definition fixes were made in the level study before any outcome table; several additions were post-hoc and declared there. The resting-order study replaced its first negative control after it failed and added time-of-day terms, event-day fixed effects and a traded-dollars baseline on its development read, after seeing the real-pairing results; its winsorized and rank checks are post-hoc.

## Retraction Sweep: the withdrawn premise "large resting orders are pulled as price approaches"
Searched `docs/`, `prompts/`, `config/`, `research/alpha-hypotheses/`, `research/brainstorm/`, `Terminal/`.
| File | Where it appears | Status |
|---|---|---|
| `config/resting_orders.json` (scope_note, Q1) | stated as a question to test | **unaffected**: it was a hypothesis, measured and not supported |
| `results/databento_mbo/resting_orders/REPORT.md` and its copy in `results/reports/` | §5.2, the test of it | **unaffected**: this is the evidence that withdraws it |
| any doc, prompt, strategy or indicator | none found citing it as a premise | **nothing to correct** |
The premise was never adopted as a design assumption in a committed file, so the sweep finds nothing to mark withdrawn. Caveat carried forward: Nasdaq-only data cannot see orders that moved venues.

## Pending for Cooper
1. Ratify, amend or reverse the votes above; in particular D-A (the panel split 3-2) and whether a numbered D43 should record this.
2. The ambition seat's three non-level experiments (book-predicted exit cost; cancel-wave or thinning as a risk detector, risk only because D26 closed timing; the 09:25 premarket book vs the open's range and cost) are on the record as options. None is started; each needs a pre-registered plan.
3. `docs/Research-Library-Map.md` still needs the new paths (it carries another session's uncommitted edit, so it was not touched).
