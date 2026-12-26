"""Squeeze watchlist + rested breakout, long (exploration; research/squeeze_stars/PLAN_watchlist.md, nothing retuned). A stock is watched once the frozen all-stars score has put it on the list.
From then on, buy each one-minute close at a new day high after at least 20 minutes without one, up at least 50% on the day, minute spread under 50 bp, 09:35 to 15:00.
25% trailing stop, flat 15:55. Decisions once a minute, at the end of the minute.
Two options, off by default (research/squeeze_stars/PLAN_reentry.md): sell when a minute closes back under the high that was broken, and after such a sale buy back a close at a new day high, at most `rebuys` times."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Number, Plan, Size, Toggle, strategy


def failed_breakouts(ctx, p, enter, may_buy):
    """(enter, exit) with the failed-breakout sale and the buy-backs, played forward one closed minute at a time. A buy-back follows only a failed-breakout sale: the loop follows the trailing and the fixed stop
    on trade prices to know that one of them ended the trade first (the engine itself watches the bid, so in rare cases the two can disagree)."""
    m = 60_000.0
    b = ctx.feed.trades.bars(m)
    j = np.searchsorted(b.t_end, ctx.u, "right") - 1
    top = np.where(b.t_start >= 0, b.high, -np.inf)
    before = np.concatenate([[-np.inf], np.maximum.accumulate(top)[:-1]]) if len(b) else top      # the day high before each bar
    buy, sell = np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    state, level, left, peak, px = "flat", np.nan, 0, np.nan, np.nan                              # flat, long, or sold (a failed breakout that may be bought back)
    for i in range(ctx.n):
        k = j[i]
        fresh = k >= 0 and b.t_start[k] >= 0 and b.t_end[k] > ctx.u[i] - m
        if state == "long" and fresh:
            if not np.isfinite(px):
                px = peak = b.open[k]                                                             # the first minute after the signal
            if b.low[k] <= max(peak * (1.0 - p["trail_pct"] / 100.0), px * (1.0 - p["stop_pct"] / 100.0) if p["stop_pct"] else 0.0):
                state = "flat"
            peak = max(peak, b.high[k])
        if fresh and b.close[k] < level:                                                          # also after the trail: a sale while flat does nothing
            sell[i] = True
            if state == "long":
                state = "sold" if left > 0 else "flat"
                continue
        if state != "long" and enter[i]:
            buy[i], state, level, left, px = True, "long", before[k], p["rebuys"], np.nan
        elif state == "sold" and fresh and may_buy[i] and b.close[k] > before[k]:
            buy[i], state, level, left, px = True, "long", before[k], left - 1, np.nan
    return buy, sell


@strategy(id="squeeze_watchlist_breakout", name="Squeeze watchlist + rested breakout (long)", category="Agent",
          params=(Toggle("watchlist", "Only stocks on the watchlist", True),
                  Choice("list", "Which watchlist", "research", [("research", "as the study scored it, 2020-24"), ("live", "inputs dated as on a live morning, 2023-24")]),
                  Choice("list_top", "Watchlist: top % of stock-days by score", "20", ("20", "40")),
                  Int("rest_min", "The broken high had stood at least (min)", 20, min=1, max=240),
                  Number("gain_pct", "Up at least (%)", 50.0, min=0.0, max=1000.0),
                  Number("max_spread_bp", "Minute spread under (bp)", 50.0, min=1.0, max=2000.0),
                  Number("trail_pct", "Trailing stop (%)", 25.0, min=1.0, max=90.0),
                  Number("stop_pct", "Fixed stop below the entry (%), 0 = none", 0.0, min=0.0, max=90.0),
                  Toggle("fail_exit", "Sell when a minute closes back under the broken high", False),
                  Int("rebuys", "After such a sale, buy a new day high again at most (times)", 0, min=0, max=20),
                  Number("notional", "Dollars per trade", 2000.0, min=100.0, max=1000000.0)),
          settings={"session": "rth", "step_s": 60, "fees": "retail"},
          anchors=("the day high, dollars traded and one-minute bars since 04:00", "the prior regular-hours close (gain on the day)", "09:35, 15:00 and 15:55 as entry window and flat time"))
def signals(ctx, p):
    """Buys a new day high after a rest, in a stock the frozen all-stars score put on the watchlist; 25% trailing stop, flat 15:55."""
    m = 60_000.0
    ok = (ctx.value("spread_tw{window_s=60}") < p["max_spread_bp"]) & (ctx.u >= 335 * m) & (ctx.u <= 661 * m) & ~ctx.halted()
    enter = ((ctx.value("rested_breakout.rest") >= p["rest_min"]) & (ctx.value("rested_breakout.gain") >= p["gain_pct"] / 100.0) & (ctx.value("rested_breakout.rth_high") >= 0.3)
             & (ctx.value("rested_breakout.dollars") >= 2e6) & (ctx.value("rested_breakout.close") >= 1.0) & ok)
    if p["watchlist"]:
        if p["list"] == "live" and p["list_top"] != "20":
            raise ValueError("the live-dated watchlist exists only for the top 20%: set list_top to 20, or list to research")
        enter = enter & (ctx.value("squeeze_watchlist.on{source=%s}" % p["list"] if p["list_top"] == "20" else "squeeze_watchlist.on{top=40}") > 0)
    leave = None
    if p["fail_exit"]:
        enter, leave = failed_breakouts(ctx, p, enter, ok)
    return Plan(enter=enter, exit=leave, exits=Exits(stop_bp=p["stop_pct"] * 100.0 or None, trail_bp=p["trail_pct"] * 100.0, flat_at="15:55"), size=Size(notional=p["notional"]))
