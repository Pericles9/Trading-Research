# The morning data step (written before any comparison was read)

**Question.** Can every slow input of the squeeze score be prepared before 09:30 from raw public sources, each dated by when it became public, and does the watchlist survive?

**Built.** `Terminal/replay_terminal/live/morning.py`: SEC submissions, SEC company facts, the vendor's short interest and splits, the SEC's fails files and the stock's own last three sessions -> one file of
`SlowInputs` for the day. `as_of` is the clock: nothing accepted or published after it is used.

**Differs from the research on purpose:** short interest from settlement + 14 days; prior close, volume, highs and lows adjusted for a split that takes effect between that session and today; filings as of 09:25 instead
of the moment the stock was first up 30%.

**Test 1, the code (pass or fail).** All scored stock-days of 2023-24. With `as_of` set to the research's own moment, each of prior close, 3-session volume, short-sale restriction, filings in 24 h, offering, shares
outstanding, fails, doubled in 5 sessions, doubled in 180 days agrees (both unknown, or within 0.1%) on at least 98% of stock-days. Every input under 98% is explained or fixed, and said so.
**Test 2 (a measurement).** `as_of` 09:25, everything from the morning step: stock-days that join, leave, move against the frozen list; the strategy on ticks, rules unchanged, as before (n, mean, 95% interval by ticker,
median, without the best five). Exploration: 2023-24 has been read many times. 2025 is refused by the code that reads the archive.
