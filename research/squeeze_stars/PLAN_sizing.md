# Which exit is best once bets are sized to risk? (scoring fixed before any of it was computed; the exits' plain means are already known, so this is exploration)
Same trades and 25 exits as PLAN_winners.md. A bet is a fraction f of the account per trade, no borrowing (f at most 1), compounded trade by trade.
**Volatility view:** mean / standard deviation per trade, times the square root of trades per year. At a fixed account volatility the return is proportional to this.
**Long-run view:** growth g(f) = average log(1 + f r); the best f, g there, and g at half of it. Shown per year.
**Choice:** the best exit of 2020-22 on each view, then its place and its paired difference to today's exit in 2023-24 (95%, resampling tickers). All 25 are shown for both periods, with the rank agreement between periods.
**Reality checks:** f chosen on 2020-22 applied to 2023-24; f chosen on a resample and applied to the full set (the cost of not knowing the edge); drawdowns over a year of resampled trades;
one extra trade that loses 60% added to each period (a halt that reopens far lower); trades that overlap on a day; fixed stops on ticks; the dollar size where the Nasdaq book takes the edge back.
