"""moon_ml (moonshot 2026-12-21) non-ML baseline: follow one-sided consolidated-tape signed flow. Short when the last minute's Lee-Ready dollar imbalance is at
or below -thr, NBBO order-flow imbalance is negative and the mid fell over the minute; long mirrored. Gate: regular session, not halted, price >= $1, up >= 30% on
the day, quoted spread <= max_spread bp. Exit: 5-minute time stop, 1000 bp protective stop, flat by 15:50. Signing is a Lee-Ready guess against the NBBO."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Number, Plan, Size, strategy


@strategy(id="moon_ml_flow_rule", name="moon_ml: signed-flow follow rule (long or short, agent)", category="Agent",
          params=(Choice("side", "Side", "short", [("long", "long"), ("short", "short")]),
                  Number("thr", "|Lee-Ready imbalance| at least", 0.5, min=0.0, max=1.0),
                  Number("max_spread", "Max spread (bp)", 50, min=1, max=1000),
                  Number("hold_s", "Time stop (s)", 300, min=10, max=3600),
                  Number("stop_bp", "Protective stop (bp)", 1000, min=50, max=5000)),
          settings={"session": "rth", "step_s": 20, "fees": "retail", "locate_cents": 2.0})
def signals(ctx, p):
    lr = ctx.value("moon_ml_flow.lr{window_s=60}")
    of = ctx.value("moon_ml_flow.qofi{window_s=60}")
    r = ctx.value("ret(mid, 60)")
    px = ctx.value("price")
    spr = ctx.value("spread_bps")
    gap = ctx.value("agent_rth_state.rth_gap")
    gate = ctx.rth() & ~ctx.halted() & (px >= 1.0) & (gap >= 30.0) & (spr <= p["max_spread"])
    if p["side"] == "long":
        sig = (lr >= p["thr"]) & (of > 0) & (r > 0)
    else:
        sig = (lr <= -p["thr"]) & (of < 0) & (r < 0)
    return Plan(enter=gate & sig, side=p["side"], exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=2000), min_gap_s=60, max_trades=20)
