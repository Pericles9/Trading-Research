"""Squeeze watchlist + rested breakout, long (exploration; research/squeeze_stars/PLAN_watchlist.md, nothing retuned). A stock is watched once the frozen all-stars score has put it on the list.
From then on, buy each one-minute close at a new day high after at least 20 minutes without one, up at least 50% on the day, minute spread under 50 bp, 09:35 to 15:00.
25% trailing stop, flat 15:55. Decisions once a minute, at the end of the minute."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, Toggle, strategy


@strategy(id="squeeze_watchlist_breakout", name="Squeeze watchlist + rested breakout (long)", category="Agent",
          params=(Toggle("watchlist", "Only stocks on the watchlist", True),
                  Int("rest_min", "The broken high had stood at least (min)", 20, min=1, max=240),
                  Number("gain_pct", "Up at least (%)", 50.0, min=0.0, max=1000.0),
                  Number("max_spread_bp", "Minute spread under (bp)", 50.0, min=1.0, max=2000.0),
                  Number("trail_pct", "Trailing stop (%)", 25.0, min=1.0, max=90.0),
                  Number("stop_pct", "Fixed stop below the entry (%), 0 = none", 0.0, min=0.0, max=90.0),
                  Number("notional", "Dollars per trade", 2000.0, min=100.0, max=1000000.0)),
          settings={"session": "rth", "step_s": 60, "fees": "retail"},
          anchors=("the day high, dollars traded and one-minute bars since 04:00", "the prior regular-hours close (gain on the day)", "09:35, 15:00 and 15:55 as entry window and flat time"))
def signals(ctx, p):
    """Buys a new day high after a rest, in a stock the frozen all-stars score put on the watchlist; 25% trailing stop, flat 15:55."""
    m = 60_000.0
    enter = ((ctx.value("rested_breakout.rest") >= p["rest_min"]) & (ctx.value("rested_breakout.gain") >= p["gain_pct"] / 100.0) & (ctx.value("rested_breakout.rth_high") >= 0.3)
             & (ctx.value("rested_breakout.dollars") >= 2e6) & (ctx.value("rested_breakout.close") >= 1.0) & (ctx.value("spread_tw{window_s=60}") < p["max_spread_bp"])
             & (ctx.u >= 335 * m) & (ctx.u <= 661 * m) & ~ctx.halted())
    if p["watchlist"]:
        enter = enter & (ctx.value("squeeze_watchlist.on") > 0)
    return Plan(enter=enter, exits=Exits(stop_bp=p["stop_pct"] * 100.0 or None, trail_bp=p["trail_pct"] * 100.0, flat_at="15:55"), size=Size(notional=p["notional"]))
