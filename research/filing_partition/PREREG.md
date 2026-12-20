# Filing groups against net trade returns: rules frozen before any return was read (2026-12-12)

**Question.** Do filings, share counts or short interest, known before the trade, pick out +30% runners that can be bought at a profit? Approved by Cooper as D42.
**Seen before freezing:** group counts and coverage only. No return, high or low after a decision was read. Earlier looks at some of these columns: see D42.

**Events.** In scope, 2020-2022 (7,650), then 2023, then 2024. 2025 sealed. Known limits: the event list was drawn after the fact by a volume filter (D4 A13), and only names that ran +30% are present.

**Three long trades** (`trades.py`): buy the ask 1 s after the decision, sell the bid, retail fees, at least $1M traded by the decision.
1. `same_day`: first T0 minute closing at +30% or more over the prior close, sold 10 min before that day's close.
2. `drift`: 10 min before the T0 close, sold 10 min before the T+3 close.
3. `next_day`: 10:00 on T+1, sold 10 min before the T+3 close.

Day-scale anchors are used because the hypothesis is about days (D5 asks for this to be stated): price moves with company news tend to continue, those without tend to reverse.

**Eight groups**, each with the side I expect to do better (`config/filing_partition.json`). Filings count if accepted at least 5 min before the decision.
1. `news`: an 8-K or 6-K accepted since the T-1 close.
2. `earnings`: an 8-K with item 2.02 in that window.
3. `clean`: no offering document (S-1, S-3, F-1, F-3, 424B, 8-K item 3.02) in 365 days.
4. `news_clean`: both 1 and 3.
5. `small_count`: under 10M shares outstanding.
6. `turnover_high`: shares traded on T0 so far / shares outstanding in about the top fifth. 7. `turnover_low`: about the bottom fifth. No direction is claimed, so both count as tests.
8. `short_interest`: at least 10% of shares, using the latest figure assumed public (10 sessions after settlement).

Unknown values are left out of a group and its complement, never read as "no".

**Pass line on 2020-2022, all required:** mean >= +50 bp; n >= 200 on >= 100 tickers; 95% intervals above 0 by calendar week and by ticker; p < 0.05 after correcting for all 24 tests (largest t over tests, week bootstrap);
positive in 2 of 3 years; positive without the top 1% of trades and without the top 5 tickers; better than the rest of the sample at the same price level and year.

**Held-out years.** Only passing cells go on, unchanged. 2023 is read first: a mean of 0 or less ends it. Otherwise 2024 is read: confirmed if 2023-24 pooled has mean >= +50 bp and a 95% week interval above 0.
**If nothing passes,** the line closes. The complement of each group and near misses are reported, not retuned.

**Not a Terminal strategy yet.** The Terminal is flat by the T0 close and two of these trades hold to T+3. This is an event study; a survivor would be built into the Terminal before anyone relies on it.

## Amendment 1 (2026-12-12): one exception, written before 2023 was read
No cell passed on 2020-2022, so the rules above stop here. Cooper approved one exception ("yes", 2026-12-12): read `earnings` x `drift` only, unchanged, on 2023, and on 2024 only if 2023 is positive.
- Script: `held_out.py`. It prices no other event and no other trade. On 2020-2022 it returns the recorded +172.9 bp, n 453.
- Eligible before pricing: 213 events in 2023, 358 in 2024 (earnings 8-K and $1M traded).
- 2023 mean of 0 or less: ends it, 2024 is not read. Otherwise confirmed only if 2023-24 pooled has mean >= +50 bp and a 95% week interval above 0.
- This is a near miss picked from 24 tests, so a held-out failure is the expected outcome. Nothing is retuned whichever way it goes.

## Amendment 2 (2026-12-13): one read of 2026 from minute bars, written before any 2026 price was fetched
Cooper approved ("yes", 2026-12-13) downloading 2026 minute bars and SEC filings for the earnings events and running the unchanged rule once. Quotes are refused on the current plan, so `forward_2026.py` prices from minute bars.
- **Events:** T0 from 2026-01-05 to 2026-12-08 (T-1 and T+3 both inside 2026). Day's high at least +30% over the prior close, the archive's volume floor and denominator guards, common stock or ADR, 8-K item 2.02 accepted between the T-1 close and 5 min before the decision, at least $1M traded by the decision.
- **Trade:** last price at C0 - 10 min to last price at T+3 close - 10 min, **less a flat 95 bp** for spread and fees. No print in the 5 min before entry: skipped. None in the 5 min before exit: the next print that day, else the last one.
- **Validated first on the 1,018 trades already read,** with bars built from our own tape: correlation 0.997 with the exact result; 2023-24 gives +130 bp against +134 exact.
- **Line:** mean of +50 bp or more on all priced trades clears the free screen, and a paid month for exact quotes and 2015-19 is then worth proposing. Below +50 bp the line closes. If the true edge were zero, 2026 would still clear this 29% of the time, so clearing it is **not** confirmation.
- Reported beside it, deciding nothing: week and ticker intervals, quarters, without the best 5 weeks, without moves beyond 1.8x (D4 A12).
- 2026 is then spent for this rule. Nothing is retuned whichever way it goes.
