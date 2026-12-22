"""The random-entry control (the negative control of the Control Standard): the same exits, the same costs, the same number of entries per event as the strategy made, but the entry TIMES drawn at random.

For each event the strategy made k trades. A control replicate draws k trades from the event's own decision points: a point is chosen uniformly at random among those in the trading window (settings.session),
the entry is filled and run through the strategy's exits exactly as a real one (halts block it, a stale quote skips it, its stop / target / trail / hold / flat-at / signal exit apply), and it is kept only
if it does not overlap a trade already kept (the real strategy is one position at a time). This repeats until k trades are kept or the points run out. Replicates differ only in the random draw.

What it answers: "do these exits at this cost, on these events, earn what the strategy earned at ANY time of the session?" A strategy whose mean net bp sits inside the spread of the controls has shown no entry
timing. What it does not answer: it ignores which time of day the strategy prefers (a control matched on time of day is a different question) and it is ONE of the four controls the Control Standard asks of a
'real exceeds null' claim (no positive control, no null-parameter sweep, no blindness test here).

Deterministic: replicate r of an event draws from numpy's default_rng([seed, crc32(ticker date), r])."""
from __future__ import annotations

import dataclasses
import zlib

import numpy as np

from .engine import SESSIONS, Market, Settings, _enter, _run_trade
from .strategy import Plan, flat_at_ms


def random_entries(plan: Plan, g: np.ndarray, market: Market, st: Settings, k: int, rng: np.random.Generator) -> list[dict]:
    """Up to k non-overlapping trades from uniformly random decision points (see the module doc). Closed trades only (no Replay clock here)."""
    if k <= 0:
        return []
    lo, hi = SESSIONS[st.session]
    flat_ms = flat_at_ms(plan.exits.flat_at)
    lat, gap_ms = st.order_latency_ms, plan.min_gap_s * 1000.0
    avail = (g >= lo) & (g < hi)
    pts = np.flatnonzero(avail)
    rng.shuffle(pts)                                           # a random order over the points IS a uniform draw without replacement
    kept: list[dict] = []
    spans: list[tuple[float, float]] = []
    tries = 0
    for i in pts:
        if len(kept) >= k or tries >= 8 * k + 60:
            break
        gi = float(g[i])
        if market.known_halted(gi):
            continue
        t_send = gi + lat
        if (flat_ms is not None and t_send >= flat_ms) or t_send >= hi:
            continue
        r = _enter(plan, int(i), gi, market, st, None, flat_ms, hi)  # the strategy's own order type: a resting limit is posted at the random time too
        if r["status"] != "fill":
            if plan.limit is not None and r.get("reason") == "limit_unfilled":
                tries += 1                                     # an unfilled posting is a real outcome of posting at that time, but not a trade
            continue
        f = r["f"]
        if any(a - gap_ms <= f["t"] <= b + gap_ms for a, b in spans):
            tries += 1
            continue
        tr = _run_trade(plan, g, int(i), gi, r["t_send"], f, market, st, None, flat_ms, st.trade_hi(hi))
        tries += 1
        if tr["status"] != "closed":
            continue
        if any(not (tr["exit_t"] + gap_ms < a or tr["entry_t"] - gap_ms > b) for a, b in spans):
            continue                                           # its holding period would overlap one already kept
        kept.append(tr)
        spans.append((tr["entry_t"], tr["exit_t"]))
    return kept


def control_sums(plan: Plan, g: np.ndarray, market: Market, st: Settings, k: int, reps: int, seed: int, key: str) -> list[list[float]]:
    """For each replicate: [n_trades, sum net bp, sum gross bp, sum net P&L $, sum stack-of-record bp] over the k random trades (sums, so events pool into one mean per replicate)."""
    base = zlib.crc32(key.encode())
    plan = dataclasses.replace(plan, max_trades=None)
    out = []
    for r in range(int(reps)):
        tr = random_entries(plan, g, market, st, k, np.random.default_rng([int(seed), base, r]))
        out.append([float(len(tr)), float(sum(t["net_bp"] for t in tr)), float(sum(t["gross_bp"] for t in tr)), float(sum(t["pnl_usd"] for t in tr)), float(sum(t["net_stack_bp"] for t in tr))])
    return out


def summarize(real: dict, per_event: list[list[list[float]]], reps: int, seed: int) -> dict:
    """The control distribution pooled across events: one mean net bp per replicate (sum over events / trades over events), and where the real mean falls in it.
    `per_event` has one entry per event that traded (reps rows of control_sums each); `real` = {n, mean_net_bp, total_pnl_usd, mean_stack_bp}."""
    if not per_event:
        return {}
    a = np.sum(np.asarray(per_event, dtype=float), axis=0)                 # (reps, 5)
    ok = a[:, 0] > 0
    m = a[ok, 1] / a[ok, 0]
    stack = a[ok, 4] / a[ok, 0]
    n_null = a[ok, 0]
    rm = real["mean_net_bp"]
    p_ge = float((1 + (m >= rm).sum()) / (1 + m.size))                    # one-sided: a control as good as the strategy
    sd = float(m.std(ddof=1)) if m.size > 1 else None
    q = np.quantile(m, [0.05, 0.5, 0.95]).tolist()
    return {"reps": int(reps), "seed": int(seed), "n_events": len(per_event), "n_real": int(real["n"]), "real_mean_net_bp": float(rm), "real_total_pnl_usd": real.get("total_pnl_usd"),
            "null_mean_net_bp": m.tolist(), "null_n": n_null.tolist(), "null_pnl_usd": a[ok, 3].tolist(), "null_mean_stack_bp": stack.tolist(), "p_ge": p_ge, "null_mean": float(m.mean()), "null_sd": sd,
            "z": (float((rm - m.mean()) / sd) if sd else None), "q05": q[0], "q50": q[1], "q95": q[2], "n_null_mean": float(n_null.mean()), "n_reps_ok": int(ok.sum())}
