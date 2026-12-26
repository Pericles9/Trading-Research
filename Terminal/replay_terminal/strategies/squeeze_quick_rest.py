"""Squeeze watchlist, quick trade with both orders resting, long (exploration; research/squeeze_rest/PLAN.md). While a stock is on the frozen watchlist, rest a buy at or some percent under the bid; once
filled, rest a sell a few percent above. A stop and a time limit leave at the bid. Any number of trades a day, one order or position at a time. Run it under limit_fill 'through'."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Limit, Number, Plan, Size, Toggle, strategy

SELL = {"2/4/30": (2, 4, 30), "3/3/30": (3, 3, 30), "3/6/60": (3, 6, 60), "5/10/120": (5, 10, 120)}


def strong(ctx):
    """Last closed minute above the day's volume-weighted average price (from 04:00) and within 10% of the day high."""
    b = ctx.feed.trades.bars(60_000.0)
    if not len(b):
        return np.zeros(ctx.n, bool)
    today = b.t_start >= 0
    v = np.where(today, b.volume, 0.0)
    dollars, shares = np.cumsum((b.high + b.low + b.close) / 3.0 * v), np.cumsum(v)
    high = np.maximum.accumulate(np.where(today, b.high, -np.inf))
    ok = today & (b.close * shares > dollars) & (b.close >= 0.9 * high)
    j = np.searchsorted(b.t_end, ctx.u, "right") - 1
    return (j >= 0) & ok[np.maximum(j, 0)]


@strategy(id="squeeze_quick_rest", name="Squeeze watchlist quick trade, resting orders (long)", category="Agent",
          params=(Choice("list_top", "Watchlist: top % of stock-days by score", "20", ("20", "40", "off")),
                  Choice("buy", "Buy order", "0", [("0", "rest at the bid"), ("1", "1% under the bid"), ("3", "3% under"), ("6", "6% under"), ("market", "buy at the ask")]),
                  Choice("sell", "Target % / stop % / minutes", "3/6/60", tuple(SELL)),
                  Toggle("strong", "Only above VWAP and within 10% of the day high", False),
                  Number("max_spread_bp", "Minute spread under (bp)", 150.0, min=1.0, max=2000.0),
                  Number("notional", "Dollars per trade", 2000.0, min=100.0, max=1000000.0)),
          settings={"session": "rth", "step_s": 60, "fees": "retail", "limit_fill": "through"},
          anchors=("dollars traded and one-minute bars since 04:00", "the prior regular-hours close (gain on the day)", "09:35, 15:00 and 15:55 as entry window and flat time"))
def signals(ctx, p):
    """Rests a buy under a watchlist stock and a sell a few percent above the fill; stop and time limit at the bid; flat 15:55."""
    m = 60_000.0
    enter = ((ctx.value("spread_tw{window_s=60}") < p["max_spread_bp"]) & (ctx.u >= 335 * m) & (ctx.u <= 661 * m) & ~ctx.halted() & (ctx.value("rested_breakout.gain") >= 0.3)
             & (ctx.value("rested_breakout.dollars") >= 2e6) & (ctx.value("rested_breakout.close") >= 1.0))
    if p["list_top"] != "off":
        enter = enter & (ctx.value("squeeze_watchlist.on" if p["list_top"] == "20" else "squeeze_watchlist.on{top=40}") > 0)
    if p["strong"]:
        enter = enter & strong(ctx)
    take, stop, hold = SELL[p["sell"]]
    limit = None if p["buy"] == "market" else Limit(ref="bid", offset_bp=float(p["buy"]) * 100.0 or None, life_s=59.0 if p["buy"] == "0" else 299.0)
    return Plan(enter=enter, exits=Exits(take_bp=take * 100.0, stop_bp=stop * 100.0, max_hold_s=hold * 60.0, flat_at="15:55"), size=Size(notional=p["notional"]), edge=False, limit=limit)
