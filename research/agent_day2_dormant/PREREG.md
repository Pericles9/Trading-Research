# Day-2 recovery in previously dormant names: pre-registration

Written 2026-12-11, before any 2023 or 2024 session was read for this rule. Long only (D5). 2025 stays sealed (D40). A backtest here does not reopen D24 / D25; Cooper decides.

**Where it came from.** Two search agents on separate briefs (T+1..T+3; cross-name and regime) reached the same effect on the same 2020-2022 events, after viewing about 14,700 and 91,000 configurations.
That is heavy selection: the in-sample means below are optimistic. The first agent's nested test (choose on two years, read the third) gave +49 to +70 bp with intervals that include zero.

## Frozen rules (code: `run_candidate.py`, `run_fresh_noon.py`; parameters exactly as committed)
Buy at the ask 1 s after the decision, sell at the bid, retail fees. One trade per ticker and date. All inputs known at the decision. T+1 = next XNYS session after T0.
- **C1 (primary).** T0 regular-hours $ volume >= $30M and >= 30x the T-3..T-1 mean; 10:00 mid 0 to 20% below T0's last regular print; median spread 09:31-10:00 < 100 bp; T0 gain <= +100%; quote <= 60 s and last print <= 300 s old.
  Buy 10:00:01, sell 15:58:01 (close - 2 min + 1 s).
- **C2 (secondary).** As C1 with >= 10x, no upper limit on the 10:00 price, and T+1 09:30-10:00 $ volume <= 2.5% of T0's.
- **P3 (secondary).** T0 $ volume >= 316x the busiest of the three prior sessions; buy 12:00:01, sell 15:59; spread <= 100 bp, >= $100k in the prior 30 min.

| 2020-2022 | trades / tickers | mean net bp (ticker 95%) | median |
|---|---|---|---|
| C1 | 475 / 339 | +159 (+83, +237) | +171 |
| C2 | 458 / 314 | +168 (+93, +238) | +196 |
| P3 | 223 / 176 | +214 (+74, +367) | +137 |

## Reads, in order
1. **2023**, every in-scope event with a folder, once. Judged on C1 only:
   PASS = mean >= +50 bp and median > 0 and mean without the top 1% of trades > 0. FAIL = mean <= 0. Anything else = INCONCLUSIVE.
2. **2024**, once, only if 2023 is PASS or INCONCLUSIVE. Same rule, nothing changed.
3. **Confirmed** = C1 on 2023 + 2024 pooled has a ticker-clustered 95% interval above 0 and both years' means > 0.
C2 and P3 are reported beside C1 and cannot rescue it. Both overlap C1 heavily, so agreement between them is weak evidence. Tickers with no 2020-2022 event are reported as their own slice (D38).

**Power, stated now.** C1's trade sd is about 850 bp, so ~150 trades a year give a standard error near 70 bp. If the true edge were zero, 2023 alone would still show a mean >= +50 bp about one time in four. A 2023 PASS is not confirmation.

**Verification.** `verify.py` is a separate implementation written from the rule text. On 2020-2022 it matched 45 of 45 events and 30 of 30 trade prices; it is run again on each new year.
