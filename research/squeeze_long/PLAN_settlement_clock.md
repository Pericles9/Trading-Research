# The settlement clock: does forced short covering lift a stock on a predictable day? (written before any outcome was read)

**Mechanism.** A short sale that is never delivered must be closed out by the start of regular hours on the settlement day after the
settlement date (SEC Rule 204). Trades of the event day T0 therefore come due by the open of **T+3** when settlement took two days
(T0 before 2024-05-28), and by the open of **T+2** after it was cut to one day. (Dates derived from the rule text and the settlement cycle; long
sales and market makers have later deadlines.) Forced buying would sit between the prior afternoon and the due open.

**Prediction.** The return from 15:55 of the previous session to the first regular print of the due day is unusually high, more so when shorts
of T0 are underwater, and the excess moves from T+3 to T+2 at 2024-05-28.

**Primary number.** jump = (ON3 - ON2) for T0 before the change minus (ON3 - ON2) after it, in the top third of "pain". ONk = overnight return
into session k. Pass = positive, ticker-clustered 95% interval above zero, and larger than at least 95% of placebo change dates.
**Pain** = share of T0 volume (04:00-15:55) traded in minutes whose average price was below the 15:55 price. Terciles cut on 2020-22.
**Report too:** ONk, first hour (09:30-10:30) and open-to-15:55 for k = 1, 2, 3 in 2020-22 / 2023 to May 2024 / after; seven conditions (pain, turnover, shares
outstanding, short interest, price, T0 gain, return since T0's close), each in thirds, for the due-day overnight.
**Placebos:** every month-start as a fake change date within the pre-change years; the bottom third of pain; all three sessions.
**Costs:** half of T0's median 15:00-15:55 spread at entry, the same again doubled at the open, $0.013/share. T+k spreads are not on the table, so this is an assumption.
**Cross-session rule:** any |log ratio| >= ln 1.8 is flagged; results untrimmed first, then without flagged rows. Events with a damaged window are dropped.
Everything used to select (including the universe's whole-day filter) is known by T0's close, before any entry; that filter's cut line was fitted on all years.
**Label:** exploration on the archive; 2023-24 has been read for other ideas. 2025 is not read.
