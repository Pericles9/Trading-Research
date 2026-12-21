"""Bid absorption entry (long), the rule of config/mbo_absorption.json as a Terminal strategy: buy when Nasdaq's own reported fills of resting bids over the last `window_s`
seconds reach `ratio` times the dollars that sat at the Nasdaq best bid when the window opened, and that bid held; sell `hold_s` later. Firings 0-1800 s after the +30%
crossing; gates as registered (valid Nasdaq book, Nasdaq mid within 1% of consolidated, no halt). Optional regime filters from config/mbo_absorption_regimes.json
(time since the crossing, price, spread), all off by default.

Findings on 2023 (results/databento_mbo/absorption/REPORT.md and regimes/REPORT.md): not supported. The 60 s round trip at the ask/bid is about -110 bp, and no regime
level of 12 clears 0 (best: low spread, about -60 bp). Kept so the rule can be replayed, charted and re-tested, not because it trades. Signed flow is Nasdaq's own
reported side against Nasdaq's own book (Cooper, 2026-12-20); Nasdaq book only, only on days the archive bought."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_mbo_absorption_entry", name="Bid absorption on the Nasdaq book (MBO, agent; not supported on 2023)", category="Agent",
          params=(Choice("window_s", "Absorption window, s (the registered sweep: 5, 10, 30)", "10", ("5", "10", "30")),
                  Number("ratio", "Nasdaq bid fills over the best-bid $ at window start, at least", 1.0, min=0.1, max=20.0),
                  Int("hold_s", "Hold, s (60 = the registered primary horizon)", 60, min=5, max=3600),
                  Number("qdev_max", "Nasdaq mid within this many bp of the consolidated mid", 100.0, min=1.0, max=1000.0),
                  Number("since_min_s", "Regime filter: at least this many s after the +30% crossing (0 = off)", 0.0, min=0.0, max=1800.0),
                  Number("since_max_s", "Window end: at most this many s after the crossing", 1800.0, min=10.0, max=2100.0),
                  Number("price_max", "Regime filter: price at most, $ (0 = off)", 0.0, min=0.0, max=10000.0),
                  Number("spread_max_bp", "Regime filter: spread at most, bp (0 = off)", 0.0, min=0.0, max=10000.0),
                  Int("gap_s", "Seconds between trades", 10, min=0, max=7200),
                  Int("max_trades", "Trades per event", 50, min=1, max=500),
                  Number("notional", "Dollars per trade", 5000.0, min=100.0, max=1e6)),
          settings={"session": "all", "step_s": 1},
          anchors=("the event's +30% crossing (tau): firings only 0-1800 s after it, the registered burst-relative window",))
def signals(ctx, p):
    """Absorption fired (ratio met, Nasdaq best bid held) inside the window after the crossing, with the registered gates; exit on the time stop."""
    w = int(p["window_s"])
    ind = "agent_mbo_absorption"
    since = ctx.value(f"{ind}.since_tau_s")
    fired = (ctx.value(f"{ind}.r{w}") >= p["ratio"]) & (ctx.value(f"{ind}.held{w}") == 1)
    gate = ((ctx.value(f"{ind}.book_ok") == 1)
            & (np.abs(ctx.value(f"{ind}.nq_dev")) <= p["qdev_max"])
            & (since >= p["since_min_s"]) & (since <= p["since_max_s"])
            & ~ctx.halted())
    if p["price_max"] > 0:
        gate &= ctx.value("price") <= p["price_max"]
    if p["spread_max_bp"] > 0:
        gate &= ctx.value("spread_bps") <= p["spread_max_bp"]
    enter = fired & gate
    return Plan(enter=enter, exit=np.zeros_like(enter, dtype=bool),
                exits=Exits(max_hold_s=p["hold_s"]),
                size=Size(notional=p["notional"]), min_gap_s=p["gap_s"], max_trades=p["max_trades"])
