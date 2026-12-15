"""Volatile-moment model scalp (agent): long when model_agent_scalp_all predicts the 2-min +2% take trade nets more than pred_min bp after retail fees; resting +2% take-profit,
2-minute time stop. Plan and results: research/vol_scalp_model/."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="agent_scalp_model", name="Model scalp: 2-min +2% take (agent)", category="Agent",
          params=(Number("pred_min", "Enter when predicted net bp above", 25.0, min=-100.0, max=500.0),
                  Number("take_bp", "Take-profit (bp)", 200.0, min=10.0, max=2000.0),
                  Int("hold_s", "Time stop (s)", 120, min=10, max=1800),
                  Number("notional", "Notional ($)", 2000.0, min=100.0, max=100000.0)),
          settings={"session": "rth", "step_s": 5, "fees": "retail", "limit_fill": "through"})
def signals(ctx, p):
    """Gate as the model was trained (+30% on the day, 09:36-15:45, price >= $1, not halted), then the model's prediction above pred_min."""
    pred = ctx.value("model_agent_scalp_all")
    gate = (ctx.value("agent_rth_state.rth_gap") >= 30) & (ctx.tod >= 5.6) & (ctx.tod <= 11.75) & (ctx.value("price") >= 1.0)
    return Plan(enter=ctx.rth() & ~ctx.halted() & gate & (pred > p["pred_min"]),
                exits=Exits(take_bp=p["take_bp"], max_hold_s=p["hold_s"], flat_at="15:50"),
                size=Size(notional=p["notional"]))
