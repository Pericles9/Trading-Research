# NYSE closing-auction purchase, sold at the next open: pre-registration

Written 2026-12-11, before any 2023 or 2024 session was read for this rule. Long only (D5). 2025 sealed (D40; that tape also lacks the codes this needs). Does not reopen D24 / D25; Cooper decides.

**Frozen rule** (code: `run_candidate.py`, as committed). Event names on T0, T+1 and T+2 whose previous official close printed on NYSE; on T0 the regular-hours high by 15:49:30 must already be >= 1.30x the T-1 official close.
At 15:49:30 (12:49:30 on half days) send a limit-on-close buy at 1% under the bid, rounded down to the cent. Filled only if the NYSE closing cross is strictly below the limit and >= $1, at the cross.
Sold in the next NYSE opening cross; none by 10:00 = first valid bid after 10:00:01. Retail fees. One trade per ticker and date. Rows with |ln(exit/entry)| >= ln 1.8 are excluded from the primary figure and listed.

**In sample, 2020-2022** (about 37,000 configurations viewed): n 380, 238 tickers, 139 days, mean +300 bp, median +171; by year +326 / +331 / +77 (2022 median -21).

**Known weaknesses before the read.** 62% of trades fall in Feb-Jun 2020. Outside it: +219, but +75 without the top 5 tickers, and an interval that reaches zero when days and tickers are resampled together.
Choosing the rule on two years and reading the third gave +223, +137 and -58. It is not an auction effect: the same trades bought at the 15:59:55 ask make +253. Nasdaq names lose (-125). The 15:50 cut-off is unverified offline.

**Reads.** 2023 once. If its mean is <= 0: FAIL, stop, 2024 stays unread. Otherwise 2024 once, unchanged.
**Confirmed** only if 2023 + 2024 pooled has mean >= +50 bp, a DAY-resampled 95% interval above 0, median > 0 and a positive mean without the top 5 tickers. Expected 40-60 trades a year, so an edge under about +150 bp cannot be confirmed. The outcome expected from the evidence above is a fail.
