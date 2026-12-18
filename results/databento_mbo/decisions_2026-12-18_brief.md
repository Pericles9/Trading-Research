# Panel 2 brief: open calls on the Nasdaq-book (MBO) measurement line

You are one of five independent panel members, each given a different seat. READ-ONLY: do not edit, create, commit or delete any file in the repository, and do not run anything that writes to it. You may read files and run read-only commands. Work in E:\Trading Research\.claude\worktrees\mbo-regimes (a git worktree; use absolute paths, do not cd to the main checkout). Do not talk to the other panel members. Your vote is advisory: it carries no authority of the approving authority (Cooper). Cooper delegated these calls to a panel ("have a panel make the calls ... and keep working").

## Standing rules you must respect (CLAUDE.md, docs/Universe-Decisions.md)
Long-only (D5). D24/D25 closed the long thesis; D26 closed within-session timing; nothing here reopens them without a numbered Cooper decision. 2025 is sealed (D40); 2024 is spent for these questions (D43). D43 (2026-12-16) closed the Nasdaq-book level line as a trading line, kept the per-order feed offline, and carved out measurement-only regime and cost/risk studies. No trade signing (no CVD/OFI). Costs: about 71 bp round-trip stack, median spread about 50 bp. Offline environment (D14). Never best-of-many; replication rule = develop 2020-22, check 2023, first-seen sign; BH at q=0.10; ticker-clustered uncertainty.

## What to read (verify my one-line summaries yourself; they are mine, not evidence)
- results/databento_mbo/decisions_2026-12-16.md and the D43 entry in docs/Universe-Decisions.md (what was already decided and why).
- results/databento_mbo/regimes/REPORT.md (+ POOLED_BH.md, and sections you need in REPORT_A.md / REPORT_B.md).
- results/databento_mbo/book_cost_risk/REPORT_E1.md, REPORT_E2.md, REPORT_E3.md, POOLED_BH.md.
- config/regimes.json, config/book_cost_risk.json.

## The calls (put to the panel as options; you may also choose "other" and say what)
**P1. Does E3's enlarged sample stand as the E3 sample in the pooled family?** The registered lists gave 43 valid 2023 event-days (floor 100), so neither registered test could pass; deviation D-E3-1 enlarged the sample (348 valid event-days), and the one cell under the BH rank-1 threshold, enlarged P_range5 (5-minute range), still fails replication on 2023.
 1 No: the registered lists stand; E3 closes with no pre-registered lift demonstrated and the enlarged result is exploratory only.
 2 Yes: the enlarged sample stands as E3's sample (and P_range5 is carried as a failed replication).
 3 Other.
**P2. The open-cost question / a fresh replication of the P_range5 result (risk-side, non-directional).** The pool holds roughly 500 further 2023 and 2,400 further 2020-22 raw-file event-days not read here; features for ~1,000 event-days took ~18 minutes.
 1 Drop the open-cost question for this book (rank-increment about zero in both samples; the 09:25 spread carries the association).
 2 Run one fresh, pre-registered replication on unread 2020-23 event-days (interval calibrated; 2024 and 2025 untouched).
 3 Leave it open, schedule nothing.
 4 Other.
**P3. E2 (thinning / cancel-wave as a risk flag).** T1, T2, T5, T6 fail; T3/T4's lift (+0.028/+0.029) is a comparator artifact (trailing volatility scores below chance on the ratio outcome); the book alarm alone is at chance.
 1 Record E2 as closed and leave the Nasdaq-book risk line there (use E1/E3 for cost-side questions).
 2 Re-state T3/T4 against a comparator not mechanically linked to the outcome (a new, separately logged family, declared before any outcome).
 3 Register the second detector family that was never built (cancel-rate burst), declared before any outcome.
 4 Both 2 and 3.
 5 Other.
**P4. Regime-study follow-ups** (multi-select; options are not exclusive). a) leave the regime line where it is; b) run the all-distance S2 and premarket-inclusive runs for R2, R3, R8, R9 as separately labelled families; c) define a 2023-vs-develop contrast for R5 (year) as a new logged test; d) build more repeat-ticker event-days (needs new MBO builds, i.e. a data purchase and its cost) for a clean same-ticker placebo; e) other.
**P5. The reach gradient's flow-relative dependence** (the one regime-robust pattern: -0.203 pooled develop; -0.170 matched on last-minute traded dollars, 34 of 35 levels; -0.027 in absolute dollars, 8 of 35 levels).
 1 No new test; leave it as a descriptive finding.
 2 A separate, pre-registered, measurement-only controlled test on event-days not read here (no entry rule, no exit rule, no Terminal change; reopens nothing; any trading use still needs its own numbered decision).
 3 Other.
**P6. E1 (exit-cost / half-spread and walk predictability).** Options in REPORT_E1 section 13: 1 leave the near-band age split as a descriptive control; 2 a new, separately pre-registered exit-cost-model family built on raw Nasdaq bid depth within 2% (about 5-10x the lift of the age-split terms) and a consolidated-depth term; 3 a descriptive regime stratification of the same E1 tests using the existing labels (no new data); 4 other. (You may pick 1 and 3.)

## What to return (under 700 words, plain text; no files)
1. A vote table: P1..P6, your option(s), a confidence (high/med/low).
2. For each call, the 2-4 sentence reason from YOUR seat, citing the file/section you checked and any number you verified. If you disagree with something I stated above, say so and give the correct figure and where it lives.
3. Anything the panel should have been asked and was not (at most 3 items), and any risk you see in what the options would commit the project to (compute, data purchase, forking decisions, degrees of freedom).
4. State what you did NOT read.
