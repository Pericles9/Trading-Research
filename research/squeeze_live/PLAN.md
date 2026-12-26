# A live scorer for the squeeze watchlist (written before any replay result was read)

**Question.** Can the frozen all-stars score be computed one minute at a time, from only what is known at that minute, and does it give the frozen list?

**Built.** `Terminal/replay_terminal/live/squeeze_score.py`: raw trades and quotes -> closed one-minute bars -> 25 inputs -> frozen model -> join. Nothing after the
closed minute is held in memory, so it cannot be used. The model is the one frozen on 2020-22 (used for 2023-24), stored as plain arrays.

**Known before the replay, from reading the research code (not from any result)**
1. Short interest was dated by its SETTLEMENT date. It is published about 7 business days later. 89% of the events before 2025 whose short interest is known used a figure settled less than 14 days before.
2. The minute spread gives the last quote of a minute its full life, which can run past the end of the minute. A live scorer has to stop at the minute's end.
3. "Other stocks up 50%", "doubled in the last 5 sessions" and "doubled in the last 180 days" count only stock-days the archive kept. A live scan would see every stock. This cannot be tested from the archive.

**Test 1, the code (pass or fail).** 40 random sessions of 2023-24 (seed 1), every stock-day the research scored on them, replayed from raw ticks. Same slow inputs (shares, short interest, filings,
fails, prior sessions) as the research. Pass = at least 99% of stock-days agree on listed or not listed, AND at least 98% of those listed in both join within one minute of the frozen minute.
Every disagreement is listed. The same scorer also runs on the stored minute bars of all 2023-24 stock-days, with the same line.

**Test 2, only what was public (a measurement, no pass line).** All 2023-24 stock-days: short interest from its settlement date plus 14 days, everything else as in the all-days run. Reported: stock-days that
join, leave and move; then the strategy (rules unchanged) on the new list, on ticks, n, mean, 95% interval by ticker, median, without the best 5, against the frozen list. The model is not refitted and the cut is not moved.
Shown beside it: short interest blanked altogether, to see how much the score leans on it.

**Label.** Test 2 is exploration: 2023-24 has been read many times. 2025 is not read.
