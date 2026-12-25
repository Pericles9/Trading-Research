# Real delivery failures and the overnight before the close-out deadline (written before the files were obtained or read)

**Data.** SEC fails-to-deliver files, 2020-01 to 2024-12: settlement date, CUSIP, symbol, quantity, price. Quantity is the total balance of
undelivered shares on that date, not new failures. The files come out weeks later, so **same-event failures were not known at decision time**:
part A tests the mechanism only. Part B is the only tradeable version.
**A. Mechanism.** S = the settlement date of T0's trades (T+2 before 2024-05-28, T+1 after). New fails = max(0, balance on S - balance on the session
before) / T0 volume. Return = 15:55 on S to the first regular print of the next session. Primary: top third of positive new-fails events minus
events with no new fails. Pass: above zero with a ticker-clustered 95% interval in 2020-22 AND in 2023-24, and larger than the same difference
on the night before S.
**B. Tradeable.** The same return sorted by the latest balance / shares outstanding already published by T0 (assume 30 days after the end of each half-month).
Pass: positive after costs in both periods.
**Placebos:** fail quantities shuffled across events within a month; the night before S; the first hour after the deadline.
**Cautions:** symbol matches checked on the file's price against the tick close; |log ratio| >= ln 1.8 flagged, reported with and without; 2025 is not read.
Both periods' overnight returns were already seen without the fails split, so this is exploration. If A fails, the forced-covering idea is dropped.
