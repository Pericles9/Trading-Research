"""Passive long-only liquidity provision (research/agent_passive_liquidity): REST a buy limit at or below the bid under the common post-+30% gate, instead of crossing the spread, and leave
by a resting take-profit or at the bid after a hold. The entry price rules are the study's: improve the bid by a tick (imp), join it (j0), one or two ticks under it (j1, j2), or a multiple
of the one-minute mid volatility under it (z05, z1, z2; agent_mid_vol). Run it under limit_fill 'through' (the default: the conservative fill) and fees 'retail'; the study's verdict is
in its REPORT.md (no setup positive on 2020-2021 under these fills and fees). Differences from the study's simulator: here postings are sequential (one order or position at a time, as a
strategy trades), and the take-profit is posted once the entry is complete."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Limit, Number, Plan, Size, strategy

ENTRY = {"imp": (-1.0, 0.0), "j0": (0.0, 0.0), "j1": (1.0, 0.0), "j2": (2.0, 0.0), "z05": (0.0, 0.5), "z1": (0.0, 1.0), "z2": (0.0, 2.0)}


@strategy(id="agent_passive_bid", name="Passive bid after the gate (agent)", category="Agent",
          params=(Choice("entry", "Bid price rule", "z2", [("imp", "improve the bid by a tick"), ("j0", "join the bid"), ("j1", "one tick under the bid"), ("j2", "two ticks under the bid"),
                                                           ("z05", "0.5 x 1-min volatility under the bid"), ("z1", "1 x volatility under"), ("z2", "2 x volatility under")]),
                  Int("life_s", "Order life, s", 15, min=5, max=900),
                  Choice("exit", "Exit", "take_spread", [("take_spread", "resting sell at entry + the decision spread"), ("take_1t", "resting sell at entry + 1 tick"),
                                                        ("hold", "sell at the bid after the hold")]),
                  Int("hold_s", "Time stop / hold, s", 300, min=10, max=3600),
                  Number("stop_bp", "Price stop below entry, bp (0 = none)", 0.0, min=0.0, max=5000.0)),
          settings={"session": "rth", "step_s": 15, "limit_fill": "through", "fees": "retail"},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",
                   "the prior session's regular-hours panel $/min (market-wide attention floor)"))
def signals(ctx, p):
    """Rest a bid under the common gate; passive take-profit (or hold) with a time stop and an optional price stop; flat 15:50."""
    notional = 5000.0
    tod = ctx.tod
    window = (tod >= 5.0 + 35.0 / 60.0) & (tod <= 11.5)
    gate = ((ctx.value("agent_rth_state.rth_gap") >= 30)
            & (ctx.value("agent_attention.panel_rel") >= 0.1)
            & (ctx.value("agent_attention.own_dpm") >= 50000)
            & (ctx.value("spread_tw{window_s=60}") <= 100)
            & (ctx.value("touch_depth.ask{log=false}") >= notional)
            & (ctx.value("price") >= 1.0)
            & ~ctx.halted())
    ticks, z = ENTRY[p["entry"]]
    offset = None
    if z > 0:
        offset = z * ctx.value("agent_mid_vol") * 1e4                 # bp below the bid; NaN (no volatility yet) = no order
    stop = p["stop_bp"] if p["stop_bp"] > 0 else None
    take = {"take_spread": dict(take_spread=1.0), "take_1t": dict(take_ticks=1.0), "hold": {}}[p["exit"]]
    exits = Exits(stop_bp=stop, max_hold_s=p["hold_s"], flat_at="15:50", **take)
    return Plan(enter=window & gate, exits=exits, size=Size(notional=notional), edge=False,
                limit=Limit(ref="bid", ticks=ticks, offset_bp=offset, life_s=float(p["life_s"])))
