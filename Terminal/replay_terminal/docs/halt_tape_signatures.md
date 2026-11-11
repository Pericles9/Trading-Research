<!-- Measured by Claude Code in the Replay Terminal work (branch tool/replay-terminal), 2026-11-10, from the tick archive on disk (data/filtered, E:). No network, no vendor
     dictionary: every reading below is an OBSERVATION about this tape, not a vendor definition. Code: Terminal/replay_terminal/halts.py; tests:
     Terminal/replay_terminal/tests/test_halts.py. It reads, never writes, the dataset. It is a tool-side record, not a research phase: it registers no decision number. -->

# What a trading halt leaves on this tape

The vendor tape has **no halt messages** (no Trading Action feed). Phase 12 asked whether halts are identifiable from the archive and found its three routes did not corroborate
(`results/phase_12/REPORT.md`: route 1, silence >= 60 s, gave 1,991 candidates in 56 events; route 2 had no code dictionary; route 3, band arithmetic, touched 13 of 55 events; 9
agreed). The terminal's old rule, "no print for 5 minutes", is route 1 and inherits that: most silences are thin trading. This note is what reading the tape itself shows.

Samples: **A** = 361 sessions (103 chosen because they contain a code-18 print, 258 random); **B** = 543 *held-out* sessions (235 code-18 sessions from a different random draw, 320
random), not looked at while the detector was shaped. Numbers are from `Terminal/replay_terminal/halts.py` as committed. "SIP era" = 2020-2024 sessions (they carry condition codes).

## The signatures

1. **Silence of timely prints.** No execution from any venue between the pause and the reopen. A *late report* can arrive inside the pause: a TRF print of an earlier trade, stamped by
   the SIP minutes after its `participant_timestamp` (WAL 2023-03-15: a 09:32:27 execution reported at 09:37:45, in a pause that began 09:32:44; condition 32). TRF prints also land within
   ~20 ms *before* the cross (GME 2021-02-25). So silence is measured over timely prints (SIP stamp - participant stamp <= 10 s; no 32 / 38; inside regular hours no 12 / 13, which
   are Form T reports), and a print within 1 s of the reopen cannot end it. Without this step 10 of the 296 reopen prints in the first look (3%) followed a "silence" of 0-280 s, because of such prints.
2. **The reopen cross: trade condition 18.** One large print by the listing exchange (id 12 for Nasdaq names, 10 for NYSE names in these samples) with conditions {18, 41}, usually
   {18, 9, 41}, sizes 10^4-10^6. **Sample A: 402 code-18 prints, 399 in regular hours, 401 reopen-anchored halts; every one follows a silence of >= 299.86 s except one of 72 s (WAL
   2023-03-13). Sample B: 619 reopen-anchored halts, shortest 298.89 s, median 301.5 s.** Nothing else in the data behaves like this, so 18 is read as *re-opening trade*. **The repo's
   dictionary (`docs/massive_trade_conditions.json`) does not list 18 and says "do not infer one"; this is an inference, offered with the measurement behind it, and the detector uses it as one
   channel of several (it works without it, below).** A halt that runs into the close ends in the closing cross (conditions 8 + 9 + 41, with an official-close print 15), which has no reopen code.
3. **The quote tape changes state** (SIP era). In the ~15 s before an LULD pause the NBBO sits on the band and quotes carry **indicator 7 or 8**. At the pause: an all-zero quote (bid = ask = 0,
   sizes 0) and, for Nasdaq-listed names, **non-firm quotes with conditions 19 / 20** and locked indicative quotes (bid = ask); NYSE-listed names go completely silent on the quote tape. At
   the reopen a burst of quotes follows within 100 ms. Shares, reopen-anchored halts vs the other silences of >= 299 s (A / B):

   | channel | certain A | certain B | other A | other B |
   |---|---|---|---|---|
   | limit-state indicator on >= 3 quotes in the 30 s before | 88.5% | 80.1% | 0.6% | 0.4% |
   | pause-state condition (19 / 20) on >= 2 quotes inside | 52.6% | 54.4% | 0.9% | 0.7% |
   | an all-zero quote inside | 63.6% | 42.0% | 0.6% | 0.3% |
   | >= 5 locked quotes inside | 38.4% | 39.1% | 0.3% | 0.2% |
   | >= 3 quotes in the first 100 ms after | 87.0% | 83.4% | 10.5% | 9.8% |
   | >= 10 quotes in the first 100 ms after | 70.3% | 60.7% | 1.8% | 1.7% |
   | duration = 300 k + [-0.3, +6] s | 75.6% | 72.7% | 3.7% | 4.7% |

   All of these are **co-occurrence evidence; the numeric meanings are unresolved (D35)**.
4. **Duration.** A pause is five minutes, extended in five-minute steps; news / regulatory halts have no fixed length. Within 25 s of a multiple of 300 s: 79% (A) / 84% (B) of reopen-anchored
   silences. Silences of ~900 s on 12-18 March 2020 match the 15-minute market-wide breakers (a single ticker cannot show that).
5. **Liveness.** A real halt interrupts a market that was trading: >= 5 timely prints in the 5 minutes before. Thin SPAC units with chronically empty NBBO (PCTTU 2024-10-24: 22 empty quotes in
   a day of 46 trades) have everything else and are not halted.

**The 2025 tape is a different feed**: no condition codes, no indicators, exchange id 0 on every print, no participant timestamps (0 of 51 sampled 2025 sessions carry any; 94-100% of 2020-2024
sessions do). Channels 2 and 3's code-based parts and the late-report test are absent there. What survives is the silence, the empty quote, locked quotes, quote collapse (a market quoting ~10
times a second falls silent), the reopen burst and the duration. JTAI 2025-02-19 shows it: two silences of 300.03 s, each with 2-4 empty quotes, 62-66 locked quotes, 192-231 quotes in the first 100 ms.

## The detector (halts.py), in one paragraph

Silences >= 299 s between timely prints, plus any reopen print that follows a silence >= 60 s. Each is scored by independent channels (weights ~ ln of the likelihood ratio, rounded down):
limit-state or pause-state quotes +3, an empty quote +3, >= 5 locked quotes +1.5, quote collapse +2, reopen burst +2.5 (>= 10) or +1 (>= 3), a pause-length duration +1. **certain** = a reopen
cross ends it; **probable** = no cross but score >= 4 (>= 6 anywhere), the stock was trading beforehand, and it began in regular hours; **possible** = a regular-hours silence with nothing else
(thin trading looks the same): reported, never excluded from calculations. The start is the first pause-state quote if there is one, else the last timely print (the true trigger can be up to
~15 s later, inside the limit state); the end is the cross, or the next print. `known` is when the halt is first knowable: its first pause-state quote, otherwise the reopen.

## How well it does (no ground truth exists; these are agreement numbers)

| | sample A (tuned on) | sample B (held out) |
|---|---|---|
| sessions with a candidate | 220 of 361 | 368 of 543 |
| certain (reopen-anchored) | 401 | 619 |
| probable (no cross) | 9 (5 SIP era, 4 in 2025) | 36 (7 SIP era, 29 in 2025) |
| possible (silence only, never excluded) | 1,174 | 2,003 |
| **codeless recall**: the score with every code-based channel removed, >= 4, on the certain halts | 84.5% | **77.1%** |
| other silences that same codeless score flags | 4 of 924 (0.4%) | 5 of 1,636 (0.3%) |

The codeless row is the honest estimate for 2025: **roughly three pauses in four are found without any code, about one other silence in 300 is wrongly flagged.** The pauses the codeless score
misses are mostly thin, high-priced Nasdaq names whose quote tape shows little (KELYB, LBTYB). The 29 probable 2025 halts in B: 27 have an empty quote, 22 have >= 20 locked quotes, 26 are a
5-minute multiple, 24 have a >= 10 quote burst; the weakest (WLDSW 648 s, RADX 299.96 s, scores 4.0-4.5) rest on quote collapse and the burst alone. The 7 probable SIP-era halts in B all carry
limit-state or pause-state quotes (IVP, ZURA, RADX, LAES, EQ, FNGR, DRIO): halts that ended in the close or lost their cross.

## What it does not do

- A news halt that leaves no trace on the quote tape is indistinguishable from a thin name that stopped trading: it stays `possible` (and is not excluded from calculations).
- The start of a halt with no pause-state quote is the last timely print: it can be early by the length of any quiet stretch before the halt.
- LULD vs news / regulatory vs market-wide is a duration reading, not a fact.
- A halt that never reopens inside the data is an open halt to the last tick; a session that simply has no later prints looks the same.
- Codes 18 (trade), 19 / 20 (quote condition) and 7 / 8 (quote indicator) are used as co-occurrence evidence, never as meanings. If Massive's dictionary is ever supplied, the constants
  `REOPEN_CODE`, `PAUSE_QUOTE_CONDS`, `LIMIT_STATE_INDICATORS` in `halts.py` are the only places to change.
