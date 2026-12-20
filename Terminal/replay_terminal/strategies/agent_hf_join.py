"""High-frequency passive long (market-making half, long only): on a 1 s grid, while the quote state holds, rest a short-lived buy limit at (or one tick inside) the bid,
and once filled rest a sell a few ticks up with a short time stop. A short `life_s` reposted every second while the condition holds approximates cancel-on-signal: the order
exists only while the book looks safe (bid queue heavier than the ask queue, spread wide enough in ticks to pay the fees). Run under limit_fill through (result) and queue (beside it),
fees retail; touch is the naive control only. Follows research/agent_passive_liquidity (15 s decisions, fixed lives: no setup positive)."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Int, Limit, Number, Plan, Size, strategy


@strategy(id="agent_hf_join", name="HF passive join under book imbalance (agent)", category="Agent",
          params=(Number("qi_min", "Book imbalance (1 s half-life) at least", 0.3, min=-1.0, max=1.0),
                  Number("min_ticks", "Spread at least (ticks)", 2.0, min=1.0, max=50.0),
                  Number("max_ticks", "Spread at most (ticks)", 20.0, min=1.0, max=200.0),
                  Choice("entry", "Bid price", "j0", [("j0", "join the bid"), ("imp", "improve the bid by a tick")]),
                  Number("life_s", "Order life, s (reposted while the condition holds)", 3.0, min=1.0, max=60.0),
                  Number("take_ticks", "Resting sell at entry + ticks", 1.0, min=1.0, max=50.0),
                  Int("hold_s", "Time stop, s", 30, min=2, max=900),
                  Number("min_price", "Price at least ($)", 2.0, min=1.0, max=1000.0),
                  Number("notional", "Notional ($)", 2000.0, min=100.0, max=100000.0)),
          settings={"session": "rth", "step_s": 1, "limit_fill": "through", "fees": "retail"},
          anchors=("move from the prior close (the archive's +30% selection rule, enforced as already met)",))
def signals(ctx, p):
    """Join the bid for life_s while imbalance >= qi_min and the spread is min..max ticks, after the +30% gate; take-profit take_ticks up, time stop hold_s; flat 15:50."""
    tod = ctx.tod
    window = (tod >= 5.0 + 35.0 / 60.0) & (tod <= 11.75)
    px = ctx.value("mid")
    sp_ticks = ctx.value("spread_bps") * px / 1e4 / 0.01
    qi = ctx.value("book_imbalance{half_life_s=1}")
    gate = ((ctx.value("agent_rth_state.rth_gap") >= 30)
            & (px >= p["min_price"])
            & (sp_ticks >= p["min_ticks"] - 0.01) & (sp_ticks <= p["max_ticks"] + 0.01)
            & (qi >= p["qi_min"])
            & ~ctx.halted())
    ticks = 0.0 if p["entry"] == "j0" else -1.0
    exits = Exits(max_hold_s=p["hold_s"], flat_at="15:50", take_ticks=p["take_ticks"])
    return Plan(enter=window & gate, exits=exits, size=Size(notional=p["notional"]), edge=False,
                limit=Limit(ref="bid", ticks=ticks, life_s=float(p["life_s"])))
