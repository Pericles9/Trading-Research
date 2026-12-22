"""moon_ml (moonshot 2026-12-21): trade the 5-minute mid forecast model_moon_ml_gb_mid only where it clears k times the estimated round-trip cost.
Long: forecast > k x (spread bp + retail fees bp). Short: forecast < -k x (spread bp + retail fees bp + 2c locate in bp). Fees ~ $0.0132/share (132/price bp),
locate 2c (200/price bp). Gate: regular session, not halted, price >= $1, up >= 30% on the day (rth_gap, as the model was trained). Exit: 5-minute time stop
(the model's horizon), a wide 1000 bp protective stop, flat by 15:50."""
import numpy as np

from Terminal.replay_terminal.backtest.strategy import Choice, Exits, Number, Plan, Size, strategy


@strategy(id="moon_ml_gb_trade", name="moon_ml: GB mid forecast vs cost (long or short, agent)", category="Agent",
          params=(Choice("side", "Side", "short", [("long", "long"), ("short", "short")]),
                  Number("k", "Forecast / cost multiple", 3.0, min=0.0, max=20.0),
                  Number("hold_s", "Time stop (s)", 300, min=10, max=3600),
                  Number("stop_bp", "Protective stop (bp)", 1000, min=50, max=5000)),
          settings={"session": "rth", "step_s": 20, "fees": "retail", "locate_cents": 2.0})
def signals(ctx, p):
    pred = ctx.value("model_moon_ml_gb_mid")
    px = ctx.value("price")
    spr = ctx.value("spread_bps")
    gap = ctx.value("agent_rth_state.rth_gap")
    with np.errstate(invalid="ignore", divide="ignore"):
        fee = 132.0 / px
        loc = 200.0 / px
        gate = ctx.rth() & ~ctx.halted() & (px >= 1.0) & (gap >= 30.0)
        if p["side"] == "long":
            sig = pred > p["k"] * (spr + fee)
        else:
            sig = pred < -p["k"] * (spr + fee + loc)
    return Plan(enter=gate & sig, side=p["side"], exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=2000), min_gap_s=60, max_trades=20)
