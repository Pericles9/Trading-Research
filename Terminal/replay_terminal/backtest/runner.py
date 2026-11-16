"""Run one strategy on one event: build the decision context (the Feed cut at the clock minus the signal lag), ask the strategy for its Plan, and play the Plan against the market (the same source,
cut at the clock, no lag). Replay is "run to the clock": the same function with `clock_ms`, whose closed trades equal the full run's (selftest.py checks it)."""
from __future__ import annotations

import time
from dataclasses import asdict

from .ctx import Ctx
from .engine import ENGINE_VERSION, Market, Settings, simulate


def run_event(src, strat, params: dict | None, settings: Settings | dict | None = None, context: dict | None = None, clock_ms: float | None = None, meta: dict | None = None) -> dict:
    """{trades, diag, n_grid, settings, clock_ms, compute_ms, engine, meta}. `src` is an indicators Source (the event's loaded sessions); `params` are the strategy's raw parameters."""
    st = settings if isinstance(settings, Settings) else Settings.from_dict({**strat.settings, **(settings or {})})
    t0 = time.perf_counter()
    p = strat.resolve(params)
    lag = float(st.signal_lag_ms)
    feed = src.feed(None if clock_ms is None else clock_ms - lag, lag, None, context)
    ctx = Ctx(feed, st.step_s, context)
    plan = strat.signals(ctx, p)
    market = Market(src.feed(clock_ms, 0.0, None, context), getattr(src, "halts", None))
    trades, diag = simulate(plan, ctx.g, market, st, clock_ms)
    return {"trades": trades, "diag": diag, "n_grid": ctx.n, "settings": asdict(st), "params": p, "clock_ms": clock_ms, "engine": ENGINE_VERSION,
            "compute_ms": (time.perf_counter() - t0) * 1000.0, "meta": meta or {}}
