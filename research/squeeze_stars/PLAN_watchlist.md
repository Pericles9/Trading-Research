# The all-stars score as a watchlist, the rested breakout as the entry (written before any outcome of the combination was read)

**Rule.** A stock joins the watchlist the first minute its learned score reaches the cut, and stays on it for the day. From then on buy every rested
breakout: a close at a new day high after at least 20 minutes without one, up at least 50% on the day, spread under 50 bp, 09:35-15:00, flat before
re-entry. Entry next traded minute, 25% trailing stop, flat 15:55, costs as before. All as in the two earlier studies; nothing is retuned.
**Scores.** 2020-22: out of fold, as in score.py. 2023-24: the frozen model.
**Choice.** Watchlist cut from the top {2, 5, 10, 20, 40}% of 2020-22 events: the best 2020-22 mean with at least 40 trades. Written to
frozen_watchlist.json, then 2023-24 is read. The whole curve is shown for both periods.
**Pass.** 2023-24 mean after costs above zero with a ticker-clustered 95% interval; above the rested breakouts that were NOT on the watchlist; still above
zero without the best 5 trades and without the added extreme days.
**Also shown.** (1) All rested breakouts split into thirds by the score at entry (cuts from 2020-22): this uses every trade, so it is the best test of whether the
score adds anything. (2) The same without the spread rule. (3) Watchlist names bought at a random minute after joining: does the breakout add timing?
(4) A 25% trail against a hold to 15:55.
**Known weakness.** The breakout was picked after seeing 2020-24, and the score's 2023-24 result has been read. Passing would be a lead for new data,
not a confirmation. 2025 is not read.
