<!-- fullWidth: false tocVisible: false tableWrap: true -->
# CLAUDE.md — Standing Constraints (Mom_db Research)

## Hard data rules

- NEVER write to D:. Confirmed failing hardware, migrated off 2026-07-12.
- Data root: E:\\Trading Research\\data. DuckDB: E:\\Trading Research\\data\\duckdb\\main.duckdb.
- Env override precedence per src/data/paths.py: MOM_DB_DUCKDB_PATH > MOM_DB_DATABASE_ROOT > default.
- **The D:\\ hardcode list below is GENERATED, not hand-maintained.** Regenerate and verify with\
  `.venv/Scripts/python.exe tools/verify_claude_md_indices.py` (exit 1 on drift). **Run it in T0 of\
  every phase.** Hand-maintained indices in this file have gone stale three times — the decision\
  pointer sat at D14 against a register at D19 (near-collision at D20), the same pointer said D22 was\
  last when D23 had been taken (actual collision, 2026-08-30), and this list carried 11 entries\
  against 24 live hardcodes while omitting a file that WRITES to D: (2026-08-31). A list a human\
  maintains by hand in a repo this size will be stale again. **Any enumerated list in this file is\
  either generated and verified by that script, or it is deleted and replaced by the command that\
  produces it.**
- Live D:\\ hardcodes exist in: data/collection_scripts/collect_massive_data.py, data/collection_scripts/filter_events_power_law.py, data/collection_scripts/inspect_parquet_columns.py, notebooks/Analysis_Rolling_Hawkes.ipynb, notebooks/Power_Law_Audit.ipynb, notebooks/Regime_Analysis.ipynb, notebooks/Signal_Analysis.ipynb, notebooks/Signal_Lab_Report.ipynb, notebooks/VIsualize 5 random (filtered).ipynb, notebooks/regime.ipynb, notebooks/tps_backup_grid.ipynb, notebooks/univariate_kernel_hawkes.ipynb, research/phase_10c/s1_verification_block.py, research/phase_1_context/build_scanner_context.py, research/phase_2_signal_forge/build_signal_forge.py, research/phase_2_signal_forge/build_signal_forge_v2.py, research/phase_3_alpha_hunter/build_alpha_hunter.py, research/phase_4_campaign/build_campaign.py, research/phase_4_campaign/build_campaign_hpc.py, research/phase_7/t1_d4_sweep.py, results/rebuild_stage1/collect_massive_data_v2.py, results/rebuild_stage1/run_validation_sample.py. Never execute those files until a remediation phase clears them.\
  Regenerated 2026-09-10: **22 live hardcodes** (24 → 22 — `research/phase_1c/fetch_pair.py` and\
  `src/data/prepare_database_split.py` dropped: their only D: mention is now inside a docstring,\
  not executable code). Excluded by the generator and correctly so — `src/data/{db,ingest,paths}.py`\
  and `tools/verify_cited_paths.py`, whose only D: mention is a docstring or provenance comment,\
  `tools/verify_claude_md_indices.py` itself (read-only gate), and 31 reports/JSON that quote a\
  path as a record.

## Provenance quarantine

- filtered/ and momentum_events: Confirmed → the primary research surface.
- daily/, minute/, second10/, quote_data/: Inferred → baselines and reconciliation only, never headline results, until Phase 6 reconciliation passes.
- trade_data/: Unknown → do not touch, ever, without explicit instruction.
- metadata/, market-hours/, symbol-properties/, nautilus_catalog/: Inferred/Unknown → same quarantine as above.
- src/data/ files vendored from D:\\Trading Research\\src\\data\\ — uncommitted/untracked working-tree state on that drive (no clean commit hash applies), mtimes 2026-03-14 to 2026-07-13. Provenance in file headers.

## Findings, not closed doors (Cooper, 2026-12-19)

- **The numbered-decision system is retired. Nothing is closed.** No new `D`-numbers are created ("Next free number: D44"\
  below is frozen and stays only so `tools/verify_claude_md_indices.py` keeps passing). Cooper: closing a line because one\
  approach failed is foolish when a new approach could work; keep every finding and observation in one line of record instead.
- **Read every old "closed", "closes", "declined", "reopens" or "needs a numbered Cooper decision" in `docs/Universe-Decisions.md`,\
  in this file's index, in a `results/**/decisions_*.md` note or in a report as: "this approach did not work on this data, here is\
  the evidence" - not as a prohibition.** That includes D13, D21-D26, D32 A1, D37 and D43. The entries stay as the history of\
  what was tried; do not edit them to match this paragraph.
- **A new approach to a question that earlier work found nothing on needs no decision.** It needs: (1) a short written statement,\
  in the plan or config committed before any outcome is read, of what is different from the earlier attempt and which earlier\
  findings it cites; (2) the same research-integrity guards as any study (below). Then run it.
- **Where findings and observations go: the Replay Terminal's findings library** (`Terminal/replay_terminal/findings/`, one tracked file per\
  finding; agent tools `findings` to read and `record_finding` to create or amend; the Backtest page's Findings tab). Plain words, dated.\
  Each finding: what was looked at, on which data and period, what was found with n and the interval, a status (supported /\
  not_supported_here / inconclusive / observation / superseded), what has not been tried, and the paths to the evidence. **Read it\
  (`findings`) before starting any study and keep it current as you go (`record_finding` after every run, read, check or surprise),\
  not at the end.** New finding files are committed by named path like any other file. The Terminal is the place for this work: run\
  studies as Terminal strategies, indicators and datasets, and record them there. `docs/Findings-Log.md` is only a pointer.
- **What does NOT change (these are guards against fooling ourselves and standing instructions, not closed doors):** pre-register\
  before reading outcomes; the sealed-2025 rule (read once, after every component is frozen) and "2024 is spent" as a statement\
  of what has been read; ticker-clustered uncertainty and the replication rule; never best-of-many; no trade signing on the consolidated tape (an exchange's own reported side against its own book is allowed, Cooper 2026-12-20); the data\
  quarantine and D4; offline; never write to D:; long-only (D5) stays Cooper's stated surface until Cooper changes it. If a\
  study seems to need one of these lifted, say so in plain words and ask - do not work around it.
- **How to talk about it:** in messages to Cooper, never cite a bare decision number or study code; say what it was (see the\
  memory note on spelling out references).

## Standing methodology

- \- \*\*A signal never has to work everywhere. The question is when and where it has predictive power (Cooper, 2026-12-22).\*\*

    A weak or zero average is not an answer by itself: before reporting "no predictive power", look at the conditions it might

    depend on (phase of the move, horizon, time of day, spread, price, activity, size of the signal, halts) and report where it

    works, where it does not, how often those conditions occur, and whether the edge there clears costs.

    - Write the list of conditions down before reading outcomes, and report every one looked at, not only the winners.

    - Find the conditions on one period and confirm them on another that was not used to pick them. With enough slices, some

      will look good by luck.

    - Conditions must be knowable at decision time.

    - Say exactly what was tested. "Did not predict X at time Y" is never written as "has no predictive power".
- **On an archive that retains only selected records, sensitivity analyses are runnable and\
  counterfactual re-selection analyses are not.** A *sensitivity* question — how much would the\
  answer move if this input were wrong? — needs only what was kept. A *counterfactual* question —\
  which records would a different rule have chosen? — needs what was discarded, and this archive\
  does not have it (Phase 8 A10.2d for `data/filtered/`; A13's first use for the spine). **Apply\
  this test when the method is chosen, not after it fails.** It is one line, and it would have\
  re-aimed the vintage-churn design before it was specified: A13 clause (c) survived because it was\
  a sensitivity, clauses (a) and (b) died because they were counterfactuals. Same shape as `s_min`'s\
  survival — references about *sample size* survive, references about *process shape* do not.\
  Added 2026-08-31.
- Event-study before backtest.
- Effective spread, not quoted. Always cross the spread. Halts = forced hold through the reopen.
- Lag every feature by realistic pipeline latency at decision time.
- Time-based splits only, never random. Ticker-blocked splits — no ticker on both sides — for any\
  study that fits, tunes or selects anything. **Exception (D38):** a measurement study that fits no\
  parameter on the data being split may use chronological slices with repeat tickers, provided every\
  uncertainty estimate is clustered by ticker and every read is repeated on first-seen tickers. A\
  study that later begins fitting inherits the ticker-blocked rule from that point.
- Two-tier execution: ALL development runs on the dev sample (dev_events / filtered_trades_dev /\
  filtered_quotes_dev; 50 events, seed pinned, built in Phase 0b, NEVER rebuilt or reseeded).\
  Full-tier runs only after dev output is reviewed and the config is frozen and committed.
- DuckDB SQL over pandas. Never materialize filtered_trades (4.9B rows) or filtered_quotes (3.8B rows) into a dataframe.

## Code & repo layout

- **Commits stage explicitly named paths. `git add -A`, `git add .` and `git commit -a` are not\
  used.** The paths staged in a commit are that phase's Output Files table and nothing else. Added\
  2026-08-31 after a wildcard stage captured an uncommitted human-authored draft of\
  `docs/Agent_Prompt_Standard.md` and put it in an unrelated commit. In a repo that carries\
  uncommitted human work, a wildcard stage will eventually capture some of it, and the audit trail\
  then says what happened to be dirty rather than what was intended. This mirrors the\
  `write_allowlist` discipline that already bounds which paths a phase may write.
- **Git discipline: work on a phase branch, commit at each real checkpoint, push to `origin`\
  intermittently rather than hoarding local commits.** Never commit or push directly to `master`;\
  merge phase branches to `master` via pull request by default. **Exception (Cooper, 2026-09-28):**\
  when Cooper asks for it in the session, branches may be merged into `master` locally and pushed —\
  as `--no-ff` merge commits only (no direct commits to `master`), each naming the branches it brings\
  in and any conflict it resolved; a change that must reach `master` goes on a branch first. Never\
  force-push a shared branch (`master`, or any `phase/*` already pushed to `origin`) without explicit\
  instruction, and never skip hooks or signing (`--no-verify`, `--no-gpg-sign`) without explicit\
  instruction. Commit messages describe the *why*, tied to the phase's Output Files table — see the\
  explicit-path rule above; run `git status`/`git diff` before every commit to confirm only the\
  intended paths are staged. Push after each phase's commits land, after any hard stop is committed,\
  and at any other natural checkpoint — a local-only history that only reaches `origin` at the very\
  end defeats the audit trail this file already requires everywhere else. Added 2026-09-08.
- **Session isolation: a session that edits or commits works in its own git worktree (Cooper, 2026-12-16).** Sessions share one checkout, and in practice that meant\
  a peer switching the branch under another, committing another session's files inside its own commit, and a large staged set sitting in the one shared index.\
  A session whose task will edit files or commit starts with `.venv/Scripts/python.exe tools/session_worktree.py new <topic> [--base <ref>]` (topic = a short slug of\
  the task; base defaults to `master`, so pass the branch you are continuing), then calls `EnterWorktree` with the printed path. **This paragraph is the project\
  instruction that tool requires.** Read-only sessions (questions, reading results) may stay in the main checkout. Never switch branches in the main checkout, and\
  never stage or commit there while another session may be using it. `tools/session_worktree.py list` shows every worktree and whether it is dirty. To finish:\
  commit explicit paths, push / merge per the rules above, then `tools/session_worktree.py remove <topic>` (refuses uncommitted or unmerged work). **Never delete a\
  worktree directory by hand**: `.venv` and the Terminal's `cache/` and `user/` are junctions to the main checkout's, and a recursive delete can follow them.\
  `.claude/settings.json` hooks print this state at session start and remind on edits or git writes in the main checkout (`CLAUDE_SESSION_GUARD=block` makes that a block;\
  `off` silences it). Known costs: the first numba run of a module in a new worktree recompiles (about 3 minutes for the MBO tests), and the replay-terminal MCP\
  server (`.mcp.json` pins `PYTHONPATH` to the main checkout) runs the main checkout's code, not the worktree's. Tests: `tests/test_session_worktree.py`. Added 2026-12-16.
- **The Replay Terminal is a research tool, not a product: if it cannot do what a study needs, extend it** (engine, feed, tools; on a branch, with\
  tests against a plain-loop reference and the replay-equivalence self-test) and run the study as a Terminal strategy, rather than answering\
  with a side script that bypasses the harness. A port of earlier research code is cross-checked against that code. Cooper, 2026-12-09 (SOP).
- Exploratory code: research/phase\_{x}/. Promoted code only: src/. Nothing in src/ changes mid-phase.
- Deterministic, config-driven runs. Every tunable lives in config/phase\_{x}.json, committed before the\
  run that uses it. Outputs keyed by config hash.
- hawkes-ofi-impact/ and scanner-epg-momentum/ are independent repos: read-only, never modified from here.
- research/ is a live Obsidian vault; archive/ is immutable run output. Do not restructure either.
- Any phase that adds, moves, or removes repo files updates docs/Research-Library-Map.md in the same phase.
- Universe-flag formulas are defined once in `src/data/canonical.py`; research scripts read flag columns\
  off `momentum_events_canonical`, never re-derive them locally (D4 Amendment A9.3, 2026-07-24). The 15\
  pre-A9 historical re-derivations of `flag_bad_denominator` are enumerated in\
  `results/phase_7/artifacts/d4_retro_sweep.json` and left as-is; the rule is prospective.

## Reporting

- Never post a number without n. Never post a metric without the code path that produced it.
- Every claim points to a chart showing the underlying distribution (Evidence Standard).
- Charts: Plotly, standalone HTML, one per file. n per bucket, always. No smoothing unless asked.\
  Log axes where data is multiplicative (here, it usually is). Distributions, not just centers.\
  Outliers shown, never clipped.
- Every phase's `REPORT.md` must exist in both locations: the canonical `results/phase_{x}/REPORT.md`\
  (the original, written as part of that phase's own commits) and a copy at\
  `results/reports/phase_{x}_report.md` (cross-phase browsing folder, flat namespace). Copy, never\
  move — the phase-folder copy stays the source of truth. Added 2026-07-23.

## Escalation

- Hard stop means stop. Do not fix. Do not tune. Do not proceed. Commit state, post the criterion\
  and the observed value, wait for instruction.

**Universe rules (Phase 1b, Cooper-approved):**

- Universe membership = inner join to `momentum_events_canonical` WHERE `in_scope = TRUE`. Never aggregate `filtered_trades`/`filtered_quotes` without this join — the tables physically contain out-of-universe rows (1,341 orphan-folder events and non-common instruments).
- Canonical event date = `event_date_canonical`. Never use raw `momentum_events.date` (structurally NULL for all file2 rows).
- Instrument scope: common stock only (all share classes, ADRs), per vendor reference type CS/ADRC. Preferreds, warrants, rights, units, ETFs/ETNs/funds, and unresolved tickers are out of scope. Classification source of record: `results/phase_1b/artifacts/ticker_reference_snapshot.parquet` — never re-query the API for classification.
- Outliers are flags, never deletions. Default exclusion happens in the canonical view. Changing a flag definition is a Cooper decision.
- Dev sample = v3 (`config/dev_sample_v3.json`, seed 42; eligibility = v2's rule + `coverage_class='full_window' AND quotes_full_window=TRUE`). Re-pinned Phase 3 Amendment 1 — v2's eligibility rule predated `coverage_class` (Phase 2 T8) and never screened T-3..T+3 window completeness (15/50 v2 events were `event_day_only`, including one pre-2025 event). v2 (`config/dev_sample_v2.json`) is retired but remains committed as the historical sample. v1 and the un-suffixed `*_dev` tables remain retired — do not read them. Dev tables are materialized from main tables only.
- Coverage is per-side: `trades_ingested` and `quotes_ingested` on the canonical view. Any quote-derived statistic filters on `quotes_ingested = TRUE` and reports the n excluded by that filter. Trades-only events (\~1,540-folder population, Phase 4 owns the explanation) are in scope for trade-side work only.
- Session calendar: pinned `exchange_calendars` XNYS only. The federal holiday calendar is banned from all market logic — `collect_massive_data.py` used it and corrupted collection windows (see Phase 1b amendment 3). `market-hours-database.json` remains quarantined pending Phase 4 validation.
- `flag_missing_event_day` (Phase 1c): 149/150 healed and cleared (1 residual, SNWV_2022-10-10, a vendor-fetch failure — still out of scope). `flag_window_calendar_bug`: 1,832/1,849 cleared (1,799 repaired + 33 reclassified — Phase 1c's direct set-difference re-derivation found these carried no real damage, a Phase 1b placeholder); 17 residual (the same vendor-fetch failures plus 4 confirmed-empty thin-trading flanking sessions). Both residual populations remain out of scope / flagged; any use of flanking sessions still filters on `flag_window_calendar_bug` per damaged offset and reports the n excluded.
- Repair provenance: sessions healed in Phase 1c exist as `*_repair_1c.parquet` sibling files inside event folders and are flagged `repaired_1c` on the canonical view. Any future full re-ingest of `filtered/` must include repair siblings. Never re-query the API for healed data — the staged artifacts and repair ledger are the record. Heal writes fill genuine absence only. A pre-insertion collision guard skips any (ticker, session, side) that already has rows — heal never merges, dedupes, or supplements existing collection output. Sessions covered by pre-existing rows are flagged covered but not `repaired_1c`.
- **D4 (Phase 6c Amendment 8, 2026-07-24) — spine numeric columns permanently quarantined from computation.** Defect #4: `momentum_events`' numeric columns carry inconsistent adjustment bases, per ticker AND per column within the same row (confirmed via an independent price-free volume cross-check — AMC, a price-ratio-*passing* control, has price factor 5.24 vs. volume factor 10.06). Every numeric OHLC/volume column on the spine (`prev_close`, `open`, `high`, `low`, `close`, `event_open`, `event_high`, `event_close`, `event_volume`, any later-discovered price/size column) is diagnostic-display only — never an input to a computed quantity, in any phase, regardless of whether that event passes a price-ratio check. All measured quantities come from `filtered_trades`/`filtered_quotes` exclusively. Sole exception: `momentum_pct` remains the universe-selection/stratification variable (scale-invariant per row) — but it inherits the vendor's RTH-scoped, adjusted-basis high forever, so every premarket/extended-hours finding is conditional on that selection boundary. This supersedes Amendment 5's price-only tick-anchor authorization — D4 covers every spine numeric column, permanently, not just price. Full text: `docs/Universe-Decisions.md` D4. **D4 Amendment A9 (Phase 7, 2026-07-24):** `flag_bad_denominator` (`prev_close < floor OR momentum_pct >= cap`, `src/data/canonical.py`) is inside D4's `momentum_pct` exception (A9.1, denominator-reliability guard); the quarantine also reaches pre-ingestion `candidate_scan_inputs` files prospectively (A9.2); universe-flag formulas are defined once in `canonical.py` and never re-derived in research scripts (A9.3, also under Code & repo layout).
- **ETH-dominant flag (Phase 7 T2, 2026-07-24) — two additive canonical-view columns.** `momentum_events_canonical` (stage `t8`) carries `flag_eth_dominant_t0` (BOOLEAN, TRUE for the 736 D1 events whose T=0 tick rows are >50% outside the XNYS regular session, `excluded_share > 0.5`; FALSE otherwise) and `t0_eth_row_share` (DOUBLE, that share — **populated only for the 736 flagged events, NULL for every other row**, a deliberate zero-full-table-pass consequence). Both are tick-derived (not spine OHLC/volume) so **not** D4-quarantined. The flag is an annotation, not a universe filter: it does not enter `in_scope`, and no measurement excludes flagged events by default — exclusion is a per-phase Cooper decision. Verification/sensitivity: `results/phase_7/`.
- **D4 Amendment A12 (Phase 9, 2026-08-03) — being tick-derived does not certify a ratio across a session boundary.** Raw tick prices are stored as collected, so a corporate action between two sessions changes the basis between them exactly as it does on the spine. Any phase computing a cross-session ratio, level change, or return **carries a magnitude flag and reports the statistic with and without the flagged set**. Untrimmed stays primary; flagged events are reported as their own row, never dropped. **Denominators count** — a ratio whose *denominator* spans the boundary is covered even when the numerator does not (Phase 9's `retrace_excursion` denominator `H − A` spans (T−1,T0), so the flag applies at every horizon including same-day). Why it is mandatory: on the pooled `t0_close→t1_close` markout the median is robust (−0.0278 → −0.0284) but the **mean simple return flips sign, +3.73% → −1.53%**, in 10 of 12 headline cells. `flag_cross_session_extreme` (= `|log(p_later/p_earlier)| ≥ ln 1.8`, **magnitude only — not a corporate-action classifier**) lives in `results/phase_9/artifacts/t1_cross_session_flags.parquet`, per (event, session-pair), **not** in `canonical.py`. Full text: `docs/Universe-Decisions.md` D4 Amendment A12.
- **D4 Amendment A13 (2026-08-31) — spine numerics may be READ to audit the universe-selection\
  function.** Granted because the contamination is already in the universe: `event_volume` built the\
  population every phase runs on, and refusing would make that function *permanently unauditable*.\
  **(a) Write boundary, not an intent test:** no committed artifact a downstream phase reads may carry\
  a spine numeric column under any name, including a transform of one. Permitted outputs are a\
  membership boolean, a vintage label, and the selection function's own fitted coefficients — nothing\
  relating a spine numeric to a market outcome. **(b)** Any population produced this way is causally\
  valid and **not basis-clean**, and carries that sentence. **(c)** Basis sensitivity is **measured**,\
  on the same axis as whatever churn the run was for, with the residual spread reported first.\
  Consumes no decision number. **First use produced a hard stop:** the spine is the q05 filter's\
  *survivors* (`min_volume_threshold` non-null on all 23,268 rows, all above the line), so the\
  rejected population is on no table and **the lookahead is unmeasurable from disk**. What was\
  recovered: the selection function exactly (R² = 1.0), uncensored residual σ = 1.737 decades, and\
  basis churn of **1.44%** at the AMC 1.92× anchor. Full text: `docs/Universe-Decisions.md` D4\
  Amendment A13; evidence `results/scope_universe_scan/REPORT.md` §14.
- **Three cross-phase flags live in phase artifacts, not on the canonical view** — `flag_has_dup_prints` (6b `event_index_v2`), `flag_possible_row_cap` (Phase 8 `a101_labels`), `flag_cross_session_extreme` (Phase 9 `t1_cross_session_flags`). Each was homed there because "nothing in `src/` changes mid-phase" barred a `src/` write at the time. They are the standing exceptions to A9.3's define-flags-once-in-`canonical.py` rule. Join to the artifact; do not re-derive. Promotion is an open Cooper decision (`docs/Open-Items-Register.md`).

## Strategy surface (D5)

- Selected surface: **intraday post-trigger, long-only, burst-scale horizons.**
- **Long-only.** Do not specify, implement, or measure short-side or fade variants. Do not implement SSR or borrow logic.
- **Measurement anchors are burst-relative by default.** Any session-relative or day-relative anchor — session open, previous close, session high, session close — must be named and justified in the phase prompt *before* it is used. An unjustified day-scale anchor is an escalation, not a style choice.
- **Every feature is computed as of decision time minus realistic pipeline latency.** Lag is baked into research, not added later in production.
- **The end-detector is a first-class deliverable.** Exit research is budgeted at least equally with entry research. Under a long-only strategy on a bull-to-bear flip, exit timing dominates variance and ruin risk.
- The Phase 6 / 6b session-anchored decay figures are archive. They are not the operative latency budget.
- Full text and scope: `docs/Universe-Decisions.md`, D5.

## Pointers

- All phase prompts follow docs/Agent_Prompt_Standard.md (**v1.4, adopted 2026-09-12** — supersedes\
  v1.3; the v1.4 draft sat unapplied since 2026-08-31 until this approval). Defines the Evidence\
  Standard; **The Control Standard** (four controls — negative, positive, null-parameter sweep,\
  blindness — for any "real exceeds null" claim; scope conditions on robustness claims; envelope\
  invariance as a selection criterion); §3 Plan Authorship; §5 Escalation Criteria (two-tier,\
  `HARD STOP`/`LOG`); §9 Approval Gate (`async`/`sync-required`); §10 Chart Contract; §11\
  Verification Block; §12 Digest Contract; §13 Git Discipline; and the standing **Retraction\
  Sweep** rule (a decision that withdraws a premise carries, in the same commit, a table of every\
  citing file marked withdrawn/corrected/unaffected). **Section numbers shifted from v1.3** —\
  historical prompts citing old numbers (e.g. `prompts/universe_scan_scoping.md`'s "§10 and §12")\
  are bannered record of what was live when written, per the standard's own Retraction Sweep rule,\
  and are not corrected retroactively.
- Strategy context: docs/Mom-DB-Strategy-Research-Program.md (v2.0, 2026-08-03 — re-ranked under D5).
- **Standing decisions: `docs/Universe-Decisions.md` is the AUTHORITY. The list below is a\
  convenience index and is not to be used to pick the next free decision number** — read the file.\
  A stale index that specs reason from is worse than no index: this one sat at D14 while the register\
  ran to D19, and a Phase 10d spec drafted its decision as D15 straight into a collision with Phase 11's.\
  **Any phase that appends a decision updates this list in the same commit.** Complete as of 2026-08-27:
  - D1 analysis universe · D2 `clean_window` · D3 analysis clock · **D4 tick-only measurement**\
    (A9 scope, **A12 cross-session ratios need the boundary flag**) · **D5 strategy surface and\
    horizon class** (A11) · D6 burst measurement moves to intensity profiling · D7 detection anchor\
    is derived · D8 sub-burst structure vs. the event's own envelope · **D9 sub-bursts from\
    locally-normalized log inter-trade intervals** · D10 Phase 10b scoping and numbering ·\
    D11 the Allan knee cannot recover a cluster timescale · D12 v3's Allan knee carries\
    scale-dependent uncertainty · **D13 D5's premise fails; downstream phases re-anchor** ·\
    D14 environment is offline · D15 Phase 11 coverage-column source · D16 instrument reference\
    convention · D17 quote-state exclusion · D18 Stage B population and the decision cell ·\
    D19 spreads and costs in both units · D20 sub-bursts assembled under a merge tolerance and a\
    run-length floor · **D21 threshold-from-trough is closed; the log-interval representation is not**\
    (2026-08-27, 10d-R0 fired) · **D22 the scale-space field closes as a detector; the resolution\
    floor `s >= 2.26/lambda` survives and is the first derived-not-adopted applicability criterion**\
    (2026-08-28, **amended by D23**) · **D23 the causal re-derivation reverses D22's lead\
    result; D22's structural fact 2 does not survive a one-sided kernel, fact 1 does**\
    (2026-08-30) · **D24 Arm 2 declined and the timing-detector line closes, on a derived\
    cost-scaling argument (fixed cost against sqrt(H) movement -- 13.4x the drag at 10 s) and\
    an observed horizon gradient running the wrong way in 6 of 6 barrier pairs** (2026-09-02) ·\
    **D25 the long thesis is closed at BOTH ends, measured -- intraday by barriers (0 of 90\
    cells clear, and below a censoring-matched null in 0 of 30) and day-scale by\
    hold-to-horizon markouts (0 of 29 cells, median negative at every horizon, -886 bp at\
    T+3)** (2026-09-02) · **D26 the within-session timing line is closed -- above 10 ms both\
    channels return the session envelope and nothing else under four controls; below 10 ms\
    the structure is order fragmentation on a cohort already unable to measure there; three\
    prior headlines (the 30 s crossover, the Allan clustering premise, v3's 128 s knee)\
    retracted by control, not by review** (2026-09-09/10) · **D27 the Massive float endpoint\
    is banned from any computed quantity** · **D28 fundamentals as-of anchor is a filing's\
    acceptance timestamp strictly before t0** · **D29 fundamentals provenance is carried per\
    source vintage, not per field** · **D30 fundamentals joins resolve on CIK as of t0, never\
    ticker** · **D31 share counts are stored as filed, no basis adjustment at write time** ·\
    **D32 no fundamental column goes against any outcome variable under Build F1** (**A1**: the\
    written gating sentence signed off by Cooper 2026-09-13 -- a pre-`t0` partition clearing the\
    round-trip cost stack reopens D24/D25 and changes the universe definition; no partition\
    clearing it means the fundamental layer is documentation) ·\
    **D33 Build F1's t0 is a tiered construction -- nanosecond anchor for 110 events, minute\
    anchor (resolved via event_minute_bars_v2) for 15,259, first-trade fallback (read from\
    each event's own filtered/ folder) for 5,582, zero unavailable -- since no single anchor\
    covers the \~20,951-event universe** (D27-D33, 2026-09-11, Build F1 pre-flight; tier counts\
    confirmed by the actual F1-PF5 run) · **D34 Cooper authorized one-time live research to\
    verify Phase 12's LULD parameters against Nasdaq's actual policy -- caught and fixed a\
    backwards doubling-boundary direction ($3.00 itself doubles, not excluded) and a\
    pre-Amendment-18 regime gap affecting one dev event; D14 and Escalation row 4 stand\
    unchanged for every other value and every future phase** (2026-09-13,\
    docs/data/luld_plan_reference.md) · **D35 condition/indicator code dictionary research\
    authorized and attempted -- 3 codes resolved (odd lot, average price, ISO already known\
    via D26), but the two codes that actually matter for Phase 12's route 2 (quote indicators\
    3 and 7) could not be resolved after \~12 search/fetch attempts; route 2 still identifies\
    nothing and the Stage A gate result is unchanged** (2026-09-14,\
    docs/data/condition_indicator_code_reference.md) · **D36 Reg SHO 201 (the short-sale\
    circuit breaker) researched and measured as an explicitly authorized first step -- 3 of\
    55 dev events trigger a 10%+ intraday decline from prior close; D5's long-only constraint\
    is unchanged and this closes nothing about the short side** (2026-09-14,\
    docs/data/reg_sho_201_reference.md) · **D37 Phase 13 closes as read, uncorrected -- T4's\
    tick-level confirmation found a real, one-directional look-ahead bias in T1's window\
    selection (median excess 19.7% of horizon at 5min, shrinking to 1.6% at 60min), affecting\
    every headline number in T1/T2/T3; Cooper declined a rebuild, the bias stands as a\
    documented caveat on the existing report** (2026-09-14, results/phase_13/REPORT.md §10) ·\
    **D38 measurement studies that fit no parameters may use chronological splits with repeat\
    tickers -- ticker-clustered uncertainty and a first-seen-ticker sensitivity replace the\
    ticker-blocked rule; any study that fits, tunes or selects stays under it** (2026-09-23,\
    attention/excursion Brief 1 T0c) · **D39 shape atlas S1 is an exploratory, hindsight-by-design\
    exception to D32 -- it may describe F1-layer columns (shares outstanding, reverse split, short\
    interest, turnover, filing/dilution flags) per post-tau path type; not a D32 A1 partition test,\
    reopens nothing; its across-time split is also run ticker-blocked** (2026-09-27, shape atlas S1) ·\
    **D40 2025 is sealed for the book as a whole -- read once, after every component (regime filters,\
    entries, exits, sizing) is frozen; components are checked on 2023-24, first-seen tickers primary**\
    (2026-09-30, chop regime C1) · **D41 chop regime C1's suite is an exploratory, by-eye exception to\
    D32 -- turnover (F1 denominator) as a condition and G2 finder input, the dilution flag as a facet,\
    beside outcome panels; not a D32 A1 partition test, reopens nothing; C2's check inherits the\
    question** (2026-09-30, chop regime C1) · **D42 filing and\
    share-count groups may be tested once against net long-only trade returns -- 8 declared groups on 3\
    declared trades in `research/filing_partition/`, 2020-22 then 2023 then 2024; reopens nothing by itself**\
    (2026-12-12, filing partition) · **D43 the Nasdaq-book level line closes as a trading line and the\
    per-order feed stays offline -- aged bid depth is a descriptive control only, "pulled on approach" is\
    dropped, 2024 is spent; measurement-only regime and cost/risk studies are carved out; reopens nothing**\
    (2026-12-16, MBO studies).
  - **Next free number: D44.**
- Repo map: docs/Research-Library-Map.md. Data layout: docs/data/Schema.md (tracked copy of\
  record; `data/Schema.md` is a local, untracked mirror — `.gitignore` excludes `/data/` wholly,\
  so edit the tracked copy and mirror the change there). Corrected 2026-09-10 — `data/Schema.md`\
  had no version history and no backup until the copy of record moved under `docs/data/`.
- `docs/Claude-Code-Operating-Plan.md` **exists** (added 2026-08-13, commit `edfb1ea`; §6 is the phase\
  map). The note previously here said it had never existed in this checkout — true when written on\
  2026-08-03 per `results/redirect_d5/doc_existence_audit.json`, stale since Phase 10b created it.\
  Corrected 2026-08-27.

## Environment

- **Environment is offline.** No package index, no R, no network fetch. Any prompt requiring an\
  external package, a reference implementation, or a downloaded artifact must state an offline\
  fallback at drafting time. `reuse-before-build` applies only to what is already installed.\
  (Added 2026-08-13, A10b.2 A2-T0c. This is why Phase 10b DX10b.1 escalation row 6 fired: the\
  global envelope test could not be validated against its R reference implementation.)
- **D14 (Phase 10b close-out, 2026-08-13):** the offline constraint above is a standing decision in\
  `docs/Universe-Decisions.md`, not only an environment note.