import sys, os, json
sys.path.insert(0, os.getcwd())
from Terminal.replay_terminal.agent.service import Service
svc = Service(transport="cli")
out = svc.record_finding(
    title="moon_rx_v verify: the +60% gap-fade short's 2023-24 profit disappears once the archive's whole-day outlier exclusion is undone",
    kind="study",
    looked_at="Adversarial check of moon_rx_gapfade (short any name whose first regular-hours print is >= +60% over the prior close, 09:31-09:45, cover 15:55, no stop) and its 2023-24 engine confirmation run 3d5e75671723. Checked: indicator causality, numbers vs the saved run, ticker-cluster Monte Carlo, ticker leave-out, slippage, SSR state, reverse splits, price level, and whether the event universe was selected with information from later in the day.",
    data="2023-24 confirmation run 3d5e75671723 (632 trades, 632 events, 381 tickers; touch fills, 500/500 ms, retail fees, 2c locate). Plus the 2023-24 common-stock events that in_scope drops (48; 40 with ticks and quotes), replayed by hand on their ticks because the engine refuses out-of-scope events; the hand replay matches the engine on 150 random in-scope trades (correlation 0.995, median gap 1 bp, proxy 28 bp more conservative on the mean).",
    found=("1) Causality of the rule itself is fine: moon_rx_ctx.open_gap uses feed.trades.first over [09:30, now], prior close is the tick-derived T-1 close; the saved summary matches get_run exactly (+299.5 bp, CI -23..+578, +44.5 c/sh, +$37,750, win 65%, max drawdown -$7,717). "
           "2) SURVIVORSHIP BREAKS IT: the event universe (in_scope) excludes days flagged as momentum-vs-trade-count outliers, a whole-day statistic (the day's high and the day's trade count). In 2023-24 that removes 47 common-stock days, the most extreme squeezes. 18 of them (17 tickers) opened >= +60% and would have been shorted: mean -9,780 bp, median -4,936 bp, -$35,209 at $2,000 per trade (APM -19,450 bp, HOLO -27,175, VVOS -25,139, MSGM -19,205, GNLN -10,902). Adding them back: n=650, 387 tickers, mean +20 bp (ticker CI -362..+359), total +$2,542, P(mean>0) 0.54. The discovery years 2020-22 use the same in_scope universe, so the same exclusion sits under the +743 bp discovery figure (not measurable here: no 2020-22 tick folders and no minute bars for out-of-scope events). "
           "3) Concentration: drop top 5 tickers +213 bp, top 10 +138 bp; ticker-cluster Monte Carlo P(mean>0) 0.975 (seed 7, 2000 reps). Slippage +10 bp: total $36,488; +25 bp: $34,596 (breakeven about +300 bp). Median order is 1.24x the displayed touch size (90th pct 7.5x), so touch fills are optimistic. "
           "4) Price level: all profit is in entries >= $5 (n=181, +988 bp, +$35,647); $1-5 +183 bp (n=326); under $1 -394 bp (n=125). At 5c locate, under-$1 names lose -1,284 bp. "
           "5) SSR: 0 entries with the bid below 0.9 x prior close; about 162 trades (26%) probably had SSR carried over from a >=10% fall on T-1 (minute-bar approximation), worth 4% of P&L, so SSR is not what drives it, but those shorts could not have been sold at the bid. "
           "6) Reverse splits: 63 trades within 0-3 days after a reverse split lose -1,766 bp (-$22,232); they drag the result down, they do not drive it. 51 trades with an implausible >=500% open gap lose -1,571 bp. "
           "Verdict: refuted as a strategy on this archive. The in-sample and out-of-sample universes both drop the worst squeeze days using end-of-day information; once they are put back, the confirmation mean is about zero."),
    status="not_supported_here",
    not_tried="The archive's own volume filter (vendor q05 on whole-day volume) also selects with end-of-day information, and its rejected population is on no table, so that bias cannot be measured. Borrow availability for these names. Engine lag/latency sweep results are added as an amendment.",
    evidence=["research/moonshot/moon_rx_v/analyze.py", "research/moonshot/moon_rx_v/excluded_proxy.py", "research/moonshot/moon_rx_v/excluded_proxy.csv",
              "research/moonshot/moon_rx_v/proxy_calib.py", "research/moonshot/moon_rx_v/proxy_calib.csv", "research/moonshot/moon_rx_v/ssr_prior.py",
              "research/moonshot/moon_rx_v/charts/conf_netbp_by_subgroup.html", "run 3d5e75671723", "run b9e64e11b673", "run de433aa4554a", "run f119c6777527"],
    strategies=["moon_rx_gapfade"], tags=["moonshot", "verify", "moon_rx_v", "short", "survivorship"])
print(json.dumps(out, default=str)[:600])
