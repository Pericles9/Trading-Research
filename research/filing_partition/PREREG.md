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
