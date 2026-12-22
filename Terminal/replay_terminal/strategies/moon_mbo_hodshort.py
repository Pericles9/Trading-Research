"""moon_mbo: short a momentum name near its high of day after a big run-up, optionally only when Nasdaq sellers are being absorbed by a bid that holds (moonshot, 2026-12-21)."""
from Terminal.replay_terminal.backtest.strategy import Exits, Int, Number, Plan, Size, strategy


@strategy(id="moon_mbo_hodshort", name="moon_mbo near-high short (Nasdaq bid absorption)", category="Agent",
          params=(Number("ru_min", "Min run-up from day low (bp)", 5000, min=0, max=100000),
                  Number("dd_max", "Max drawdown from day high (bp, positive)", 300, min=0, max=5000),
                  Number("absorb_min", "Min Nasdaq bid absorption 10 s (0 = off)", 0.5, min=0, max=100),
                  Number("stop_bp", "Stop: ask above entry (bp)", 2000, min=50, max=20000),
                  Int("max_trades", "Max trades per event", 1, min=1, max=10),
                  Int("max_hold_s", "Max hold (s)", 30000, min=60, max=40000),
                  Number("min_price", "Min consolidated mid ($), 0 = off", 0, min=0, max=1000)),
          settings={"session": "rth", "step_s": 5, "fees": "retail", "locate_cents": 2.0},
          anchors=("day high and low since 04:00 of the event day (dd_hod, ru_lod): the state the screen found; Cooper voided D5 2026-12-21",
                   "flat at 15:55: intraday shorts only, no overnight borrow"))
def signals(ctx, p):
    """Enter short after the +30% crossing when run-up >= ru_min, the mid is within dd_max of the day high, and (if absorb_min > 0) Nasdaq bid absorption >= absorb_min."""
    ru = ctx.value("moon_mbo_state.ru_lod")
    dd = ctx.value("moon_mbo_state.dd_hod")
    tau = ctx.value("moon_mbo_state.since_tau")
    ab = ctx.value("moon_mbo_state.absorb_b10")
    cond = ctx.rth() & ~ctx.halted() & (tau >= 0) & (ru >= p["ru_min"]) & (dd >= -p["dd_max"])
    if p["min_price"] > 0:
        cond = cond & (ctx.value("price") >= p["min_price"])
    if p["absorb_min"] > 0:
        cond = cond & (ab >= p["absorb_min"])
    return Plan(enter=cond, side="short",
                exits=Exits(stop_bp=p["stop_bp"], max_hold_s=p["max_hold_s"], flat_at="15:55"),
                size=Size(notional=2000), min_gap_s=300, max_trades=p["max_trades"])
