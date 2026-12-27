# If the live counts of other stocks differ from the archive's (written before any outcome was read)

**Question.** Two of the 25 inputs count other stocks: how many are up 50% right now, and how many doubled in the last 5 sessions. In the archive they count only stocks it kept; a live scan sees every stock, so live counts will probably be higher. How much would the watchlist and the trades change?
This asks what a wrong input would do. It does not ask which other stocks a live scan would list; the archive cannot answer that.

**Data.** All scored stock-days of 2023-24, stored minute bars, inputs of the morning step (slow_morning.csv), frozen model and cut.

**Variants, all reported.** Up-50% count: x1.5, x2, x3, +5. Doubled-in-5-sessions count: x1.5, x2, x3. Both x1.5, both x2, both x3. Both unknown (blank). Both x0.5.

**Shown for each.** Stock-days listed, new, gone; and the trades: the 145 breakout trades of the saved run without a watchlist (bf0b3dc17699) that a list would have let in (joined by the signal minute), n, tickers, mean, 95% interval by ticker, and how many trades differ from the unchanged list.
This is close to the strategy but not the same run: it is fill engine 2 with the prior close of that run, and it ignores that a trade let in earlier could block a later one. The unchanged list is shown on the same footing.

**No pass line.** It decides how strict the count of other stocks has to be in the live build. The model is not refitted and the cut is not moved.
**Label.** Exploration on read data.
