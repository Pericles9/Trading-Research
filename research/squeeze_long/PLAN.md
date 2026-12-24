# Buying squeezes with a capped loss: exploration plan (written before any outcome was read)

**Question.** A squeeze is a move that keeps going far past the point where shorts were wrong. Can a long that loses a
small fixed amount when wrong, and trails when right, collect enough of the rare large moves to pay for the failures?

**What is different from earlier work.** Earlier longs were judged at the +30% crossing, mostly by median or by short
fixed holds, on the `in_scope` universe. That universe drops the days whose whole-day momentum was extreme for their trade
count: 47 common-stock days in 2023-24, the largest squeezes. They are put back here from their tick files.

**Label: exploration.** Discovery = 2020-22 (the 41 dropped days have no tapes on this machine, so this period is
biased AGAINST the long) plus nothing else. Check period = 2023-24 with the dropped days added back, reported with and
without them. 2023-24 was read by earlier studies of other ideas, so passing here is not a confirmation. 2025 is not read.

**Entries** (first occurrence per event; regular hours 09:35-15:00; decision at a minute's close, fill at the next traded
minute's first price; price >= $1; at least $2M traded since 04:00; regular-hours high already >= +30% over the prior
close, so the archive's own selection is already known at entry):
- L50, L100, L200: minute close first at or above +50 / +100 / +200% over the prior close
- O30, O50, O100: minute close first at or above +30 / +50 / +100% over the 09:30 open
- NH: minute close makes a new day high after at least 20 minutes without one, already +50% over the prior close
- HU: first minute after a silence of 5-15 minutes in an active tape (8 of the last 10 minutes traded), price before the
  silence higher than 5 minutes earlier (a stand-in for an upward volatility halt)

**Exits:** trail 15 / 25 / 40% off the highest price since entry (initial stop = the same distance), and hold to 15:55.
A breached stop fills at the worse of the stop level and the next traded minute's first price. All flat 15:55.
**Costs:** half the minute's time-weighted spread each side (100 bp each side where missing) + $0.013/share round trip.

**Conditions for every entry (all reported):** minutes since open; price; gain over prior close; gain over open; dollar
volume so far; shares outstanding; turnover (volume so far / shares outstanding); short interest / shares outstanding;
upward halts so far; run-up in the last 10 minutes; spread. Split at the discovery terciles.

**Controls:** random entry minute on the same event after its +30% regular-hours high, same exits; share of profit from the
top 1% / 5 best trades; ticker-clustered intervals.

**A lead** = a condition positive after costs in both periods, with the 2023-24 result still positive without the dropped days.
8 entries x 4 exits = 32 base cells; 11 conditions x 3 bins x 8 entries on one exit (trail 25%) = 264 condition cells.
