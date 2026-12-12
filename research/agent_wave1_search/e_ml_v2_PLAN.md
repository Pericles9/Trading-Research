# Pre-declared before any v2 result was seen (causal rebuild)
- Decisions kept: every grid minute with a quote <= 60 s old and a print in the last 3 minutes, both judged at the minute end. Nothing about later minutes.
- Halt known at g only when the no-print gap has already lasted 5 min. Order arriving in a halt fills at the first valid ask after the reopen; if none by the close, no trade, counted. Exit 15:59:02 bid; if halted then, first tradable bid of the
  next session; if there is no next session, last after-hours bid, counted.
- NESTED SELECTION. Menu: population {T0, T+1..3}; score {yc, yc@2, mean(yc,yc@2) [A]; P_yc, P_yc@2, mean [B]; A+B; P_yc_raw; P_yc_dem; lin_yc}; also score/exit pairs {y60 -> 60 min, yno -> next open}; threshold {50,100,150,200,250}.
  Criterion: mean without the top 1% of trades minus 1.28 x its day-clustered standard error; at least 50 trades; no trading if the best is <= 0. Computed only on walk-forward predictions dated before the test period, on ticker groups other than the tested one.
- HEADLINE = annual nested (2021 chosen on 2020H2, 2022 chosen on 2020H2-2021), the closest to a frozen 2023 read. Quarterly nested reported beside it. Both clustered by ticker, day and week, with median and mean without top 1%.
- SURVIVES only if the annual nested result has: mean >= +50 bp, ticker, day AND week 95% intervals above 0, median > 0, mean without top 1% and without top 5 tickers > 0, both years positive. Otherwise the models are withdrawn, not refrozen.
- Ablations: drop each group; peer/market-state features replaced by those of 10 earlier days (5,10,15,20,25,30,40,50,60,70 trading days), refitted.
