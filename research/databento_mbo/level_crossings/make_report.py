"""make_report.py : assemble results/databento_mbo/level_crossings/REPORT.md (+ the copy in results/reports/) from the generated tables and the narrative below.
Tables are pulled from artifacts/tables_<tag>.md / .json so that no number in a table is typed by hand. Narrative numbers were read off those same files."""
import collections
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np

REPO = Path("E:/Trading Research")
A = REPO / "results/databento_mbo/level_crossings/artifacts"
OUTD = REPO / "results/databento_mbo/level_crossings"
CFGH = hashlib.sha1((REPO / "config/level_crossings.json").read_bytes()).hexdigest()[:10]
T = {t: (A / f"tables_{t}.md").read_text(encoding="utf-8") for t in ("s1", "s2", "s3", "s12")}
J = {t: json.loads((A / f"tables_{t}.json").read_text(encoding="utf-8")) for t in ("s1", "s2", "s3", "s12")}
FREEZE = json.loads((A / "freeze_manifest.json").read_text())


def sec(tag, head, level=3):
    s = T[tag]
    i = s.index(head)
    nxt = [x for x in (s.find("\n### ", i + 5), s.find("\n## ", i + 5)) if x > 0]
    return s[i:min(nxt) if nxt else len(s)].strip() + "\n"


def para(tag, start, stop):
    s = T[tag]
    i = s.index(start)
    j = s.index(stop, i)
    return s[i:j].strip() + "\n"


def f3(v):
    return f"{v[0]:+.3f} [{v[1]:+.3f}, {v[2]:+.3f}]"


def f1(v):
    return f"{v[0]:+.1f} [{v[1]:+.1f}, {v[2]:+.1f}]"


# ---------------------------------------------------------------- generated headline table
SL = (("s1", "2020-22 (S1, develop)"), ("s2", "2023 (S2, check)"), ("s3", "2024 (S3, final, read once)"))
head = "| slice | events (ask side) | n heavy / n empty | stall share | reject share | held share | dwell s | cross 60 s bp | cross 300 s bp |\n|---|---|---|---|---|---|---|---|---|\n"
for t, nm in SL:
    m = J[t]["matched"]
    ev = [a for a in J[t]["accounting"] if a["side"] == "ask"][0]["events"]
    head += f"| {nm} | {ev} | {J[t]['matched_n']['heavy']} / {J[t]['matched_n']['empty']} | {f3(m['p_stall'])} | {f3(m['p_reject'])} | {f3(m['p_held'])} | {f1(m['t_res_s'])} | {f1(m['yx60_bp'])} | {f1(m['yx300_bp'])} |\n"
head2 = "| slice | n heavy / n empty (placebo) | stall share | reject share | held share | dwell s | cross 60 s bp | cross 300 s bp |\n|---|---|---|---|---|---|---|---|\n"
for t, nm in SL:
    m = J[t]["placebo"]
    head2 += f"| {nm} | {J[t]['matched_n']['placebo_heavy']} / {J[t]['matched_n']['placebo_empty']} | {f3(m['p_stall'])} | {f3(m['p_reject'])} | {f3(m['p_held'])} | {f1(m['t_res_s'])} | {f1(m['yx60_bp'])} | {f1(m['yx300_bp'])} |\n"
head3 = "| slice | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |\n|---|---|---|---|---|---|\n"
for t, nm in SL:
    m = J[t]["matched_act"]
    head3 += f"| {nm} | {f3(m['p_stall'])} | {f3(m['p_reject'])} | {f3(m['p_held'])} | {f1(m['yx60_bp'])} | {f1(m['yx300_bp'])} |\n"
head4 = "| slice | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |\n|---|---|---|---|---|---|\n"
for t, nm in SL:
    te = J[t].get("ticker_equal", {})
    head4 += f"| {nm} | {te.get('p_stall', '-')} | {te.get('p_reject', '-')} | {te.get('p_held', '-')} | {te.get('yx60_bp', '-')} | {te.get('yx300_bp', '-')} |\n"
# build accounting
log = [json.loads(l) for l in (A / "run_log.jsonl").read_text().splitlines()]
last = {}
for r in log:
    last[(r["slice"], r["ticker"], r["date"])] = r
acct = collections.defaultdict(lambda: [0, 0, 0, []])
for (sl, tk, dt), r in last.items():
    a = acct[sl]
    a[0] += 1
    if r["ok"]:
        a[1] += 1
        a[2] += r["rows"]
    else:
        a[3].append(f"{tk} {dt}")
build = "| slice | events in frozen list | built | rows (sampled levels) | failed to load |\n|---|---|---|---|---|\n"
for sl in ("S1", "S2", "S3"):
    a = acct[sl]
    build += f"| {sl} | {a[0]} | {a[1]} | {a[2]} | {', '.join(a[3]) or 'none'} |\n"
tm = np.median([r["s"] for r in last.values() if r["ok"]])

REPORT = f"""# Price through heavy resting-order levels: Nasdaq MBO level crossings

*Written 2026-12-15 by the level-crossings fork. Config of record `config/level_crossings.json` (sha1 {CFGH}), written before any outcome and revised twice before any outcome table (section 5). Measurement study: it fits nothing on the data it describes, builds no strategy, and does not reopen D24/D25. Long-only context (D5): the bid side is described, never traded. 2025 was never read (D40).*

**Nasdaq's book only.** It carries roughly 26% of consolidated prints (7-44% on the pilot, `docs/data/databento_mbo.md`). Every statement below about "what rests at a level" is about Nasdaq's resting orders, and an "empty" level is empty **on Nasdaq**, not on the market. Price, spread and every outcome are the consolidated tape.

---

## 0. What the measurements show (description; options for Cooper are in section 11)

Samples overlap in time (a contact can be sampled from several designation times), so every `n` below is *samples*, and every table also gives *distinct contacts*, *events* and *tickers*. Intervals are 95% ticker-clustered bootstrap intervals (resampling whole tickers).

1. **Contacts at levels with nothing resting behave like a coin flip, as the design intends.** From the contact mid, the first passage to +0.5 u (through) or -0.5 u (back) is held / rejected at 47.5% / 42.2% (2020-22), 44.5% / 45.1% (2023), 45.3% / 45.9% (2024); 2-3% of contacts do neither in 300 s (tables `H7` rows "empty", `tables_s*.md`; chart `charts/s12/01_class_shares_by_H1.html`).
2. **One measurement is stable in sign and size in all three slices: contacts at levels that are heavy relative to the last minute's traded dollars (H1 >= 1) more often neither break nor reject, and take longer to resolve.** Heavy minus empty, matched within phase x price bucket x design distance: stall share {f3(J['s1']['matched']['p_stall'])} (2020-22), {f3(J['s2']['matched']['p_stall'])} (2023), {f3(J['s3']['matched']['p_stall'])} (2024); dwell +{J['s1']['matched']['t_res_s'][0]:.0f}, +{J['s2']['matched']['t_res_s'][0]:.0f}, +{J['s3']['matched']['t_res_s'][0]:.0f} s (table in 6.3; charts `04_threshold_sweep`, `08_controls_forest`).
3. **That stall difference is not specific to what rests at the level at contact.** Taking each level's resting size from 900 s *earlier* (the placebo) gives the same or a larger difference in every slice (stall {f3(J['s1']['placebo']['p_stall'])}, {f3(J['s2']['placebo']['p_stall'])}, {f3(J['s3']['placebo']['p_stall'])}); the 2 x 2 split (heavy now / heavy then) puts 20-31% stall in eight of the nine non-empty cells across slices (11.7% in one cell of 94 contacts); and with size measured in absolute dollars the stall share is **highest for the smallest resting sizes** (9.8%, 6.3%, 9.2% for 0-1k dollars) and falls as size grows (`H7`). Heaviness measured against traded dollars partly selects quiet minutes (median activity ratio 0.20-0.46 in the non-empty cells against 0.97-0.98 for empty-empty). The definitions without a traded-dollar denominator (`H2`, `H3`, order count) show a smaller or no stall gradient. The permutation null (heaviness shuffled within strata) is rejected, so the stall difference is tied to heaviness *as defined*; the placebo, the absolute-dollar table and the 2 x 2 say it is not tied to the size resting at the level now.
4. **Which way price resolves is not stably related to heaviness.** Heavy minus empty held share {f3(J['s1']['matched']['p_held'])}, {f3(J['s2']['matched']['p_held'])}, {f3(J['s3']['matched']['p_held'])}; reject share {f3(J['s1']['matched']['p_reject'])}, {f3(J['s2']['matched']['p_reject'])}, {f3(J['s3']['matched']['p_reject'])} (signs move across slices; the ticker-equal-weighted version flips sign on held between 2020-22 and 2023). Among resolved contacts the break share sits at 55-60% in every tercile of every pre-named condition over all levels (55-68% within H1 >= 0.5, where each tercile holds 850-1,250 samples) (`tables_s12.md`, C-bins). In the descriptive logistic the H1 term is {J['s1']['logit']['coef'][0]:+.3f} [{J['s1']['logit']['lo'][0]:+.3f}, {J['s1']['logit']['hi'][0]:+.3f}] (2020-22), {J['s2']['logit']['coef'][0]:+.3f} [{J['s2']['logit']['lo'][0]:+.3f}, {J['s2']['logit']['hi'][0]:+.3f}] (2023), {J['s3']['logit']['coef'][0]:+.3f} [{J['s3']['logit']['lo'][0]:+.3f}, {J['s3']['logit']['hi'][0]:+.3f}] (2024).
5. **The resting ask size between the touch and a level predicts whether price gets there.** The more resting ask dollars lie between the touch and the level at designation (relative to the last minute's traded dollars), the lower the chance price reaches the level within 600 s, monotonically, in every slice: at 1-2 u it falls from 63% / 60% / 62% (no resting size in the path) to 33% / 30% / 25% (more than 2 x a minute of tape in the path) (table `B-path`; chart `07_arrival_rate`). This is the one measurement that is both monotone and repeated, and it is partly mechanical (resting size in the path is what has to be traded through).
6. **After a confirmed (held) break, price returns to its contact value less often when the broken level was heavy**: retest within 70 s {J['s1']['H1_table'][4]['retest']} / {J['s1']['H1_table'][5]['retest']} / {J['s1']['H1_table'][6]['retest']} (95% intervals) for H1 in (1,2] / (2,5] / >5 against {J['s1']['H1_table'][0]['retest']} for empty levels (2020-22; the post-break table gives the heavy / light / empty groups for all slices: 13% / 21% / 17% against 33% / 32% / 35%). Follow-through after a held break at 60 s is similar across groups (medians about 0.8-1.1 u).
7. **Resting size at a level persists on the way in and leaves after contact** (chart `06_level_size_trajectory`, pooled 2020-23): for heavy levels 93-97% hold at least half of their contact size at each of 30 s, 10 s and 2 s before contact; after contact the share with the size gone is 24% at +2 s, 29% at +10 s and 43% at +60 s (light levels 32%, 43%, 55%). Whether the exit is by execution or by cancellation is **not stable across slices**: a Nasdaq print at the level's exact price within 10 s of contact occurred at heavy levels in 16% (2020-22), 44% (2023), 24% (2024) of contacts (`B-absorb`).
8. **Forward cross return after contact (buy at the ask 1 s after contact, sell at the bid after h; the quoted spread is crossed both ways, fees and impact are not included).** Empty-level contacts average -37.8 / -37.0 / -31.7 bp at 10 / 60 / 300 s in 2020-22 (the zero point, `D4`). Heavy minus empty: 60 s {f1(J['s1']['matched']['yx60_bp'])}, {f1(J['s2']['matched']['yx60_bp'])}, {f1(J['s3']['matched']['yx60_bp'])}; 300 s {f1(J['s1']['matched']['yx300_bp'])}, {f1(J['s2']['matched']['yx300_bp'])}, {f1(J['s3']['matched']['yx300_bp'])} (signs differ across slices; the placebo gives the same). Absolute heavy-bin means are negative in most bins and slices (`02_cross_return_by_H1`).
9. **Bid-side levels crossed downward** show the same stall pattern (heavy minus empty stall {f3(J['s1']['bid_matched']['p_stall'])}, {f3(J['s2']['bid_matched']['p_stall'])}, {f3(J['s3']['bid_matched']['p_stall'])}); described only.

**Controls verdict, in one line each.** Negative (matched empty levels): used as the reference in every difference. Placebo: reproduces the stall difference, so the effect cannot be attributed to the size resting at contact. Positive (a): resting dollars and Nasdaq print dollars at the exact price correlate (rho 0.43 / 0.36 / 0.41 on occupied levels, 0.64 / 0.60 on all levels in 2020-22 / 2023); (b) time to break lengthens with H1 (rho 0.20 / 0.18 / 0.25 on occupied levels): both pass. Null-parameter sweep: the stall difference has a positive point estimate at every threshold from 0.25 to 8 in all three slices but is not monotone in the threshold; the 60 s cross-return difference falls as the threshold rises in 2020-22 (+8.9 to -56 bp) and 2023 (+13 to -5 bp) and stays positive in 2024 (+37 to +15 bp), with intervals that mostly include zero (`D2` tables). Blindness: the within-strata permutation null is rejected for stall, reject and held in all slices (p <= 0.008), which says heaviness is related to the outcomes, not that the current size is the carrier (the placebo is the test for that, and it does not discriminate).

---

## 1. Questions and pre-specified outcomes

Written into `config/level_crossings.json` before any outcome table (revisions in section 5).

- **A. Which definition of "a heavy level" separates outcomes?** Variants side by side: H1 resting dollars at the exact price over the trailing 60 s traded dollars (primary, threshold 1.0, chosen before outcomes); H1 over the price and its two neighbouring ticks; H2 over the displayed ask dollars within 2% (and 1%); H3 a causal expanding within-name-day percentile of the level's dollars among earlier random-frame occupied levels; H4 order count (1, 2, 3-5, 6+); H5 round price (a multiple of the smallest `indicators/_mbo.py` STEPS rung that is at least 3% of the price); H6 at or above the confirmed running day high. Added after the dev read, declared as post-hoc: H7 resting dollars in absolute terms; activity stratum.
- **B. Anatomy** of approach, contact, resolution and post-break, for ask levels crossed upward (long-relevant) and, for comparison only, bid levels crossed downward.
- **C. What goes with break vs reject?** Pre-named conditions only: H1, order count >= 3, round, at/above day high, approach speed, trade-intensity ratio, bid support, depth beyond, phase, price bucket, design distance; wall age was **not available** (the sibling study's per-order store had no tested release; age is skipped and said so).
- **D. Controls**: matched empty-level arrivals (negative), the same level's heaviness 900 s earlier (placebo), a known-to-hold relation (positive), a threshold sweep (null parameter), heaviness permuted within strata (blindness), and the empty-level forward cross return as the random-entry zero point.
- **Pre-specified primary outcomes:** the four-class resolution mix (BREAK_HELD, BREAK_FAILED, REJECT, STALL), dwell, and the forward cross return at 10 / 60 / 300 s; primary heavy definition H1 >= 1.

## 2. Data and event selection

- **Book:** `Terminal/replay_terminal/mbo_store.py` `MboStore.track` (the verified rebuild: per-(level, side) resting size and order count after every message, plus Nasdaq prints). Nothing in the book semantics was re-derived; new kernels read its event log. The log is in receive order with exchange timestamps, which are not monotone; each event is treated as known at the running maximum of the stamps (never earlier than its own stamp).
- **Tape:** the Terminal's `DayStore` + `make_feed` (consolidated quotes, same print filter as every strategy); price path = consolidated mid of valid quotes; outcomes on the quote bid/ask.
- **Home of the code:** an offline research module (`research/databento_mbo/level_crossings/`), not a Terminal strategy, because this is a measurement of message-resolution book state aligned to the tape, and `feed.mbo` carries only per-second aggregates. It is covered by `test_lc_lib.py` (6 tests against plain-loop references: size lookup, sweeps, flows, first-passage logic on a hand-built tape, ladder equals `_mbo.STEPS`, 2024/2025 guards).
- **Slices (named before any run, `config/level_crossings.json`):** S1 develop = dev-sample events with MBO in 2020-22 (25) + 150 seeded random draws from `sample_ranked_351c968555.parquet` (raw file on disk, in prefix, under the ticker cap, not heavy-tail, not dev); S2 check = 2023 (12 dev + 100 random); S3 final = 2024 (13 dev + 100 random), not read by any run, chart or table until the code and config were frozen (`artifacts/freeze_manifest.json`, hashes recorded, no 2024 row existed at freeze), then read once. 2025 sealed.
- **Prior reads (disclosure):** the scalp-v4 model line used MBO-covered 2020-22 events for forward-label models; `agent_flush_reversal` ran a 2023 selection read at full tier; the sibling resting-orders study declares overlapping slices (2020-22 prefix, a 2023 check, one 2024 read) on a different but overlapping event selection and different outcomes. 2023 and 2024 are therefore not virgin for *forward returns in general*, but no earlier plan read these level-crossing outcomes.

{build}
Build timing: median {tm:.1f} s per event with warm caches (the machine was shared; first loads of a day are slower). The three S1 events that failed to load fail inside the Terminal's own `DayStore` (an Arrow schema merge of trade `size` as double vs int64); they have no consolidated tape for any study and are excluded, not repaired.

**Per-slice sample accounting** (ask and bid, pre-specified exclusions counted; `halt` is zero because no sampled contact fell in a detected halt):

{sec('s1', '## S0. Sample accounting', 2)}
{sec('s2', '## S0. Sample accounting', 2)}
{sec('s3', '## S0. Sample accounting', 2)}

What the exclusions mean: *spread > 1 u* drops contacts where the consolidated spread exceeds one volatility unit (price has not "arrived" in a useful sense); *|qdev| > 100 bp* drops moments when the Nasdaq mid and the consolidated mid disagree by more than 1%; *Nasdaq touch beyond level* drops contacts where Nasdaq's best ask was already above the level at the state time (the level is empty because price passed it on Nasdaq, not because nothing is ahead). The last two are large: they select contacts where the Nasdaq touch is at or below the level and spreads are tight. Read every number as conditional on that.

## 3. Definitions

- **Frame (designation clock):** every 60 s, pre 07:00-09:25 and RTH 09:35-15:30 ET. At designation g the reference is the consolidated mid at g - 0.5 s. Candidate ask levels lie in [m e^(+0.5u), m e^(+3u)] (bid mirrored) and at least one tick beyond the consolidated touch. Per designation: the two largest occupied Nasdaq levels by dollars (at least 3 ticks apart; "peaks") and four uniformly random price-grid points (seeded per name-day; occupied or empty). Peaks oversample heavy levels (flagged); a random-frame-only table is in each tables file.
- **Volatility unit u:** sigma_1s = root mean square of 1-second log changes of the consolidated mid over the 300 s up to g - 0.5 s (needs 120 valid seconds), u = sigma_1s x sqrt(60), floored at 3 ticks / price. Fixed at designation.
- **Contact:** the first 1-second lattice time g + k s (k = 1..600) at which the last valid consolidated best ask >= level (ask side) / best bid <= level (bid side).
- **Resolution (first passage from the contact mid, on the 1 s lattice, up to 300 s):** BREAK = signed log mid >= contact + 0.5 u (up for ask levels); REJECT = <= contact - 0.5 u before any break; STALL = neither. BREAK_HELD if 10 s later the signed log mid is still >= contact + 0.25 u, else BREAK_FAILED. Retest = signed log mid <= contact within 70 s after the hold window.
- **Heaviness, state time = contact - latency (0.5 s primary; 0 and 2 s reported):** H1 as above; all variants in section 1. "Empty" = no resting shares at the exact price at the state time.
- **Forward cross return (ask side only, long-only):** buy at the consolidated best ask at contact + 1.0 s (0.5 s signal lag + 0.5 s order latency, the Terminal defaults), sell at the best bid after h = 10, 60, 300 s. Quoted spread crossed both ways; no fees, no impact, no queue.
- **Primary sample:** contacts surviving the exclusions above. Matched difference: within strata phase x price bucket x design-distance bin (and, in D1c, an activity stratum), averaged with weights = heavy counts, cells with at least 5 of each; bootstrap by ticker.

## 4. Methods per question

A: bin each contact by each heaviness variant and tabulate the four classes, dwell, forward cross returns, held follow-through and retest with ticker-clustered intervals (`run_tables.py`, tables "A" and `H7`). B: event-time paths of the signed log mid at fixed offsets (chart 03), size trajectory at the level (chart 06, `B-absorb`), pulls before arrival (`B` table), post-break (`B-post`), arrival rate and path (`B-arrival`, `B-path`), bid side (`B-bid`). C: binned break share of resolved contacts by tercile of each condition (C-bins, in `tables_s12.md`) and one descriptive logistic (BREAK vs REJECT among resolved, stall excluded; terms pre-named; standardised continuous terms; no selection; ticker-clustered bootstrap, 200 reps). D: the controls listed in section 1.

## 5. Revision log (what changed, when, and why)

1. **Before any outcome table, after one debugging look at one dev event (POLA 2021-01-25):** break/reject thresholds were first defined relative to the *level price*; in wide-spread names half the spread exceeds half a volatility unit, so a level-relative reject fired on the contact quote itself (many contacts resolved as REJECT at time zero). They were redefined as a first-passage race from the contact mid (+/- 0.5 u, hold 0.25 u). No outcome table had been read.
2. **Same look:** a "break" 0.49 ms after contact exposed millisecond NBBO flicker. Contact and every first-passage test were moved to a 1-second lattice anchored at the designation time, for every sample alike.
3. **After the S1 dev read (post-hoc, declared):** the H1 stall gradient looked as if it might come from H1's traded-dollar denominator, so the activity stratum (D1c), absolute-dollar bins (H7), the 2 x 2 (D1d) and the ticker-equal-weighted difference (D1e) were added; the approach-path measure (`path_g`) was added because question B asks for it. These are additions; no parameter or definition already used was changed afterwards.
4. **Before freeze:** chart fixes (MathJax in axis titles, a mis-stacked whisker, chart 06 replaced by categories because a log axis cannot show a size of zero, chart 08 relabelled) and a cost-wording fix (the 71 bp stack of record is *not* inside the cross returns).
5. **Freeze:** `artifacts/freeze_manifest.json` ({FREEZE['frozen_at']}) records the hashes of code, config and event lists; S3 was then built and tabulated once. Nothing was changed after seeing S3.

## 6. Findings by slice

All charts exist for four reads: `charts/s1` (2020-22), `charts/s2` (2023), `charts/s3` (2024, the one read), `charts/s12` (2020-23 pooled). Full tables: `artifacts/tables_s1.md`, `tables_s2.md`, `tables_s3.md`, `tables_s12.md` (with `tables_s*.json`).

### 6.1 Resolution mix and forward cross return by heaviness H1 (ask levels, primary sample; chart `01_class_shares_by_H1`, `02_cross_return_by_H1`, `03_event_time_paths`)

**2020-22**

{sec('s1', '### H1 (resting $ / 60 s traded $), state = contact - 0.5 s' + chr(10))}
**2023**

{sec('s2', '### H1 (resting $ / 60 s traded $), state = contact - 0.5 s' + chr(10))}
**2024 (read once)**

{sec('s3', '### H1 (resting $ / 60 s traded $), state = contact - 0.5 s' + chr(10))}
First-seen tickers only (the D38 repeat), and the latency-0 / latency-2 s, H1 +/- 1 tick, H2, H2b, H3, order-count, round, day-high, phase, price-bucket and random-frame-only versions are in each `tables_s*.md` section "A". In short: with the state taken at contact, at contact - 0.5 s or at contact - 2 s the picture is the same; H2 shows a weaker version of the stall gradient (stall 2.8% to 8.7% across its bins in 2020-22), H3 shows none (stall falls as the percentile rises), order count shows a step from empty to occupied and no gradient across counts, and round / day-high / phase differences are small and not stable across slices.

### 6.2 Absolute dollars and the activity confound (D1c, D1d, H7)

{sec('s1', '### H7')}
{sec('s2', '### H7')}
{sec('s3', '### H7')}

### 6.3 Controls: heavy (H1 >= 1) minus empty, matched within strata

Real heaviness (state at contact - 0.5 s):

{head}
Placebo (heaviness of the same price level 900 s before the state time):

{head2}
With an extra activity stratum (D1c):

{head3}
Ticker-equal-weighted (D1e; tickers with at least 10 heavy and 10 empty contacts, mean of per-ticker differences, bootstrap over tickers):

{head4}
{sec('s1', '### D1d')}
{sec('s2', '### D1d')}
{sec('s3', '### D1d')}
{sec('s1', '### D2')}
{sec('s2', '### D2')}
{sec('s3', '### D2')}
{sec('s1', '### D3')}
{sec('s3', '### D3')}
{sec('s1', '### D4')}
{sec('s2', '### D4')}
{sec('s3', '### D4')}

First-seen tickers (D38 repeat), matched difference, 2020-22 and 2024:

{para('s1', 'First-seen tickers only', '### D1c')}
{para('s3', 'First-seen tickers only', '### D1c')}
### 6.4 Anatomy after contact, path and arrival (charts `03`, `06`, `07`)

{sec('s1', '### B-absorb')}
{sec('s2', '### B-absorb')}
{sec('s3', '### B-absorb')}
{sec('s1', '### B-post')}
{sec('s2', '### B-post')}
{sec('s3', '### B-post')}
{sec('s1', '### B-path')}
{sec('s3', '### B-path')}
{sec('s1', '### B-bid')}
{sec('s3', '### B-bid')}

### 6.5 What goes with break vs reject (descriptive logistic; C-bins in `tables_s12.md`)

{sec('s1', '## C. What goes with')}
{sec('s2', '## C. What goes with')}
{sec('s3', '## C. What goes with')}

## 7. Every configuration tried

- Latency of the book state: 0, 0.5 (primary), 2 s. Heaviness: H1 (primary, thresholds 0.25, 0.5, 1, 2, 4, 8), H1 +/- 1 tick, H2, H2b, H3, order count, round, day high, H7 absolute dollars, H1 within activity terciles. Samples: all frame levels, random frame only, first-seen tickers only, ask side, bid side. Controls: matched (phase x bucket x distance), activity-matched, ticker-equal-weighted, placebo (900 s earlier), the 2 x 2, permutation (500), positive controls (a), (b). Slices: 2020-22, 2023, 2024, pooled 2020-23. Two outcome-definition revisions before any outcome table (section 5). Nothing was selected as best.
- The pooled 2020-23 read (`tables_s12.md`, `charts/s12`) is shown for the charts; the per-slice tables are the evidence.

## 8. Limitations

- **One venue.** Nasdaq is about a quarter of consolidated prints; heaviness elsewhere is invisible, and "empty" is empty on Nasdaq only. Hidden, pegged and reserve orders are invisible. Queue position is unknown. Order age was not available (skipped).
- **Clocks.** The log carries exchange timestamps in receive order; a running maximum is used (conservative). The tape is the SIP clock. Contact and resolution are on a 1-second lattice, so sub-second structure (fast pulls, one-second sweeps) is not measured.
- **Selection on the sample.** Spread <= 1 u, Nasdaq mid within 1% of the consolidated mid, and the Nasdaq touch not beyond the level remove a large share of contacts (S0 tables); results are conditional on tight-spread, Nasdaq-at-touch moments. The archive itself keeps only selected events (D4 A13); this is sensitivity, not counterfactual re-selection.
- **Dependence and weighting.** Samples overlap in time and are dominated by active names; the ticker bootstrap handles dependence between samples of one ticker but the pooled point estimates weight active tickers more (the ticker-equal table is the check). Peaks oversample heavy levels (random-frame-only table provided). Within-strata permutation p-values treat rows as exchangeable; they rank the observed effect against shuffled heaviness and are not a test of independent trades.
- **The heaviness measure is relative to flow.** H1 shares a denominator with the placebo and partly selects quiet minutes (section 0, item 3).
- **Vol unit.** u is a trailing 300 s realised volatility at designation; a regime change inside the 10-minute arrival window is not modelled.
- **Costs.** Forward cross returns include only the quoted spread; fees, impact, depth and queue are absent; the 71 bp / 2.5 cent stack of record is a different, larger reading.
- **Loaded events.** 3 of 175 S1 events could not be loaded by the Terminal's tape reader.
- **Post-hoc additions** (section 5, item 3) were prompted by the S1 dev read; S2 and S3 were read with the same code.

## 9. What this does NOT show

- It does not show that a large resting order *causes* anything; the placebo reproduces the main difference.
- It does not show a directional edge at heavy levels: break vs reject, the held share and the forward cross returns have no stable sign across slices.
- It does not measure iceberg or hidden liquidity, other venues' walls, queue priority, spoofing intent, or age.
- It does not test a trading rule, a stop or a target, and does not simulate fills of resting orders.
- It says nothing about the short side (bid levels are described only) or about 2025.
- It does not show that the stall difference is "liquidity absorbing flow"; absolute resting size shows the opposite gradient.

## 10. Chart contract and index

| # | File (`charts/<tag>/`) | Question | Encoding | n shown | Looks like this if wrong |
|---|---|---|---|---|---|
| 01 | `01_class_shares_by_H1.html` | Does the resolution mix change with heaviness? | stacked class shares by H1 bin, CI whiskers on held and reject | n per bin on the axis | identical stacks |
| 02 | `02_cross_return_by_H1.html` | Does the forward cross return differ by bin? | 3 stacked panels (10, 60, 300 s), box with all outliers, -71 bp line for scale | n per bin | boxes overlap, medians flat |
| 03 | `03_event_time_paths.html` | How does the mid move around contact for empty / light / heavy levels? | median, IQR bars, 5th / 95th markers at sampled offsets, no smoothing | n in legend | paths coincide |
| 04 | `04_threshold_sweep.html` | Does the heavy-minus-empty difference move monotonically with the threshold? | 3 stacked panels over tau | n heavy per tau | flat, or non-monotone noise |
| 05 | `05_permutation_null.html` | Is the observed difference outside shuffled heaviness? | histogram of 500 permutations, observed line | n in caption | observed inside the bulk |
| 06 | `06_level_size_trajectory.html` | Does resting size persist, get pulled or reload around contact? | stacked size categories by offset, light vs heavy | n in panel titles | all categories constant |
| 07 | `07_arrival_rate.html` | Does reach probability depend on heaviness at designation? | P(contact within 600 s) by H1 at designation and design distance, CI | n on hover and in the table | flat |
| 08 | `08_controls_forest.html` | Do real and placebo agree? | forest of matched differences, CI | n in caption | real equals placebo |

Every chart is a standalone Plotly HTML with one shared `plotly.min.js` per folder (offline), carries its sample, filters and config hash in a caption, uses 4 Okabe-Ito colour slots at most per chart (a colour-blind-safe set; the project's palette validator was not run, so the adjacent-pair check is not claimed), shows outliers (chart 02 opens on a zoomed range and states the out-of-view counts in the caption; every point is in the figure), and was re-rendered to PNG with kaleido (`charts/<tag>/png/`) to verify it draws. No chart uses a second y-axis. Chart 06 replaced a log-axis box plot, which cannot show a size of zero (deviation from a distribution-first encoding: stacked categories are the distribution of the size ratio in four bins; recorded here per the skill).

## 11. Implications for a long-only level-based strategy (options, not conclusions)

The stack of record is about 71 bp / 2.5 cents round trip; the forward cross returns above cross the quoted spread only and are already mostly negative.

- **Contact as an entry trigger is not supported by these measurements.** Break vs reject is about even at every heaviness; the forward cross return after contact at heavy levels is not distinguishable from that at empty levels, with unstable sign. If Cooper wants it tested as a Terminal strategy, the harness needs the level columns as indicators first (the Terminal's `feed.mbo` carries only band aggregates), and a backtest would not reopen D24 / D25.
- **Reach probability as a target-selection or fill-probability input.** The path measurement (resting ask size between the touch and a level, relative to recent traded dollars) predicts monotonically, in all three slices, whether price reaches a level in 600 s. An exit side could use it to pick targets that are actually reached or to size a resting sell's chance of filling. That is a statement about exits, which D5 says deserve at least equal budget.
- **Time structure.** Levels heavy relative to flow resolve more slowly (dwell +57 to +76 s over empty). A time stop or a re-evaluation clock keyed to that would be a measurable parameter, though the placebo says the cause may be quiet markets rather than the level.
- **Confirmation rather than contact.** Held breaks of heavy levels are retested less (13-21% against 33-35%), and follow-through after the hold is about 0.8-1.0 u at 60 s. An entry on confirmation (the +0.5 u and 10 s hold) pays the move already made; whether the remainder clears the stack is untested here (the 60 s held follow-through is a median of 62-86 bp from the contact mid, in the 2020-22 table, before the cost of buying later).
- **If the placebo question matters,** the next step could be a design that holds activity fixed more tightly (matching on traded dollars within the minute) or uses an instrument that moves the current resting size without moving history (for example levels whose size changed sharply in the last 30 s).

## 12. Reproduction

```
cd "E:/Trading Research"                                  # venv python: .venv/Scripts/python.exe
.venv/Scripts/python.exe research/databento_mbo/level_crossings/select_events.py       # frozen lists (seeded)
.venv/Scripts/python.exe -m pytest research/databento_mbo/level_crossings/test_lc_lib.py -q
.venv/Scripts/python.exe research/databento_mbo/level_crossings/run_stage.py S1 all 2   # then S2 all 2
.venv/Scripts/python.exe research/databento_mbo/level_crossings/run_tables.py s1 S1     # s2 S2 ; s12 S1,S2
.venv/Scripts/python.exe research/databento_mbo/level_crossings/freeze.py               # hashes; refuses if any 2024 row exists
LC_ALLOW_2024=1 .venv/Scripts/python.exe research/databento_mbo/level_crossings/run_stage.py S3 all 2
LC_ALLOW_2024=1 .venv/Scripts/python.exe research/databento_mbo/level_crossings/run_tables.py s3 S3
.venv/Scripts/python.exe research/databento_mbo/level_crossings/make_report.py
```

Code: `research/databento_mbo/level_crossings/{{lc_lib,lc_analysis,run_stage,run_tables,select_events,freeze,make_report,test_lc_lib}}.py`; patches applied during development are kept as `_patch*.py` / `_look1.py` / `_t1.py` for the record (they are scratch and not part of the reproduction). Config `config/level_crossings.json`. Artifacts `results/databento_mbo/level_crossings/artifacts/` (frozen event lists, per-event row parquet under `event_rows/`, run log, freeze manifest, tables). Charts `results/databento_mbo/level_crossings/charts/`.
"""

(OUTD / "REPORT.md").write_text(REPORT, encoding="utf-8")
(REPO / "results/reports").mkdir(exist_ok=True)
shutil.copyfile(OUTD / "REPORT.md", REPO / "results/reports/databento_mbo_level_crossings_report.md")
print("wrote REPORT.md", len(REPORT))
