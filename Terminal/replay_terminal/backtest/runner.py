"""Run one strategy on one event: build the decision context (the Feed cut at the clock minus the signal lag), ask the strategy for its Plan, and play the Plan against the market (the same source,
cut at the clock, no lag). Replay is "run to the clock": the same function with `clock_ms`, whose closed trades equal the full run's (selftest.py checks it)."""
from __future__ import annotations

import time
from dataclasses import asdict

from .ctx import Ctx
from .engine import ENGINE_VERSION, Market, Settings, simulate


def run_event(src, strat, params: dict | None, settings: Settings | dict | None = None, context: dict | None = None, clock_ms: float | None = None, meta: dict | None = None,
              control: dict | None = None, market_src=None, slot_dates: dict | None = None) -> dict:
    """{trades, diag, n_grid, settings, clock_ms, compute_ms, engine, meta}. `src` is an indicators Source (the event's loaded sessions); `params` are the strategy's raw parameters.
    `control` ({reps, seed}): also run the random-entry control (null.py) on this event; adds `control`: per replicate [n, sum net bp, sum gross bp, sum P&L, sum stack bp].
    `market_src` (moon_md_sessions, overnight holds): the Source the simulator plays when it differs from the decision Source (later sessions the decisions must not see); `slot_dates`: {slot: date}."""
    st = settings if isinstance(settings, Settings) else Settings.from_dict({**strat.settings, **(settings or {})})
    t0 = time.perf_counter()
    p = strat.resolve(params)
    lag = float(st.signal_lag_ms)
    feed = src.feed(None if clock_ms is None else clock_ms - lag, lag, None, context)
    ctx = Ctx(feed, st.step_s, context)
    plan = strat.signals(ctx, p)
    msrc = src if market_src is None else market_src
    market = Market(msrc.feed(clock_ms, 0.0, None, context), getattr(msrc, "halts", None))
    if slot_dates:
        market.slot_dates = dict(slot_dates)
    trades, diag = simulate(plan, ctx.g, market, st, clock_ms)
    out = {"trades": trades, "diag": diag, "n_grid": ctx.n, "settings": asdict(st), "params": p, "clock_ms": clock_ms, "engine": ENGINE_VERSION, "meta": meta or {}}
    if control and control.get("reps") and trades and clock_ms is None:
        from .null import control_sums
        m = meta or {}
        out["control"] = control_sums(plan, ctx.g, market, st, len(trades), int(control["reps"]), int(control.get("seed", 0)), f"{m.get('ticker')} {m.get('date')}")
    out["compute_ms"] = (time.perf_counter() - t0) * 1000.0
    return out
