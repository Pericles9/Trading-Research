"""The execution simulator: the market side of a backtest. It takes a Plan (arrays over the decision grid plus exit rules) and plays it against the event's quotes and prints.

What it is, and what it is not (KNOWN_LIMITS.md): fills are at the TOUCH of the last valid quote at the moment an order arrives (decision time + order latency), the spread is always crossed (buy at the
ask, sell at the bid), and nothing about depth, queue position, partial fills or fill probability is modelled (D11: not measured), so every number is a LOWER BOUND on cost. Long only (D5).

Rules, in the order they bite:
  entry    A decision at grid time g is made with information up to g - signal_lag. It is acted on only while flat (the last exit has FILLED), at least `min_gap_s` after it, inside the session window, not while a
           halt that is already known at g is running, and before `flat_at`. The order reaches the market at g + order_latency; it fills at the ask of the last valid quote at that moment (D17: crossed / non-positive
           quotes are not valid, locked ones are) unless that quote is older than `max_stale_ms` (then no trade). An order that arrives inside a halt waits for the reopen and fills at the first quote after it.
  exits    stop / target / trailing / giveback are evaluated on every QUOTE after the fill (so a gap is realised: the exit pays the bid it meets, not the stop level); max hold, flat-at and session end are times;
           the Plan's `exit` signal is read on the decision grid. The earliest trigger wins (ties: stop, trail, giveback, target, signal, max hold, flat-at, session end). The exit order arrives at trigger
           + order_latency and fills at the bid of the last valid quote (or after the reopen if it lands in a halt: halts are a forced hold through the reopen).
  clock    With `clock_ms` (Replay) the market is cut there: nothing after it exists. A trade whose exit has not FILLED by the clock is reported open, marked at the last bid. Everything that is reported closed
           is identical to the full run (the replay-equivalence the self-test checks).
Fill models: `touch` (default), `next_print` (the first print after the order arrives, with the 3% V-spike guard from research/participation_exit_overlay/common.py), `eff_spread` (the midpoint plus / minus half the
trailing effective spread, an unsigned measure)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ..indicators._feed import H, RTH_CLOSE, RTH_OPEN, slot_start
from .strategy import Plan, flat_at_ms

ENGINE_VERSION = "1"
FILL_MODELS = ("touch", "next_print", "eff_spread")
SESSIONS = {"rth": (RTH_OPEN, RTH_CLOSE), "all": (0.0, 16.0 * H), "pre": (0.0, RTH_OPEN), "post": (RTH_CLOSE, 16.0 * H)}
SPIKE = 0.03                                                    # a print more than 3% from both neighbours, which are within 3% of each other, is a V-shaped spike (never filled at)
_PRIO = {"stop": 0, "trail": 1, "giveback": 2, "target": 3, "signal": 4, "max_hold": 5, "flat_at": 6, "session_end": 7}


def cost_stack() -> dict:
    """The cost stack of record (Phase 11 REPORT: RTH, latency 5 min, hold 30 min, n = 10,544), read from config/phase_10e.json and never recomputed. Falls back to the committed numbers."""
    p = Path(__file__).resolve().parents[3] / "config" / "phase_10e.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return {"round_trip_bp": float(d["round_trip_bp"]), "round_trip_cents": float(d["round_trip_cents"]), "source": "config/phase_10e.json"}
    except Exception:                                           # noqa: BLE001  (missing or unreadable: the committed numbers)
        return {"round_trip_bp": 70.98, "round_trip_cents": 2.512, "source": "built-in (Phase 11 REPORT)"}


@dataclass(frozen=True)
class Settings:
    step_s: float = 1.0                 # decision grid (>= 1 s: Feed.lattice's floor)
    signal_lag_ms: float = 500.0        # indicators see data stamped at or before g - this (the pipeline latency, CLAUDE.md "lag every feature")
    order_latency_ms: float = 500.0     # decision to the order reaching the market
    fill_model: str = "touch"
    session: str = "rth"                # rth | all | pre | post: when decisions are acted on (event day only)
    max_stale_ms: float = 60_000.0      # an entry is skipped when the prevailing quote is older than this
    eff_window_s: float = 60.0          # eff_spread model: trailing window of prints
    round_trip_bp: float | None = None  # None: the stack of record
    round_trip_cents: float | None = None

    def problems(self) -> list[str]:
        out = []
        if not (isinstance(self.step_s, (int, float)) and 1.0 <= self.step_s <= 60.0):
            out.append("step_s must be between 1 and 60 seconds")
        for k in ("signal_lag_ms", "order_latency_ms", "max_stale_ms", "eff_window_s"):
            v = getattr(self, k)
            if not (isinstance(v, (int, float)) and np.isfinite(v) and v >= 0):
                out.append(f"{k} must be a number >= 0")
        if self.fill_model not in FILL_MODELS:
            out.append(f"fill_model must be one of {FILL_MODELS}")
        if self.session not in SESSIONS:
            out.append(f"session must be one of {tuple(SESSIONS)}")
        return out

    def resolved(self) -> "Settings":
        st = cost_stack()
        return Settings(**{**asdict(self), "round_trip_bp": self.round_trip_bp if self.round_trip_bp is not None else st["round_trip_bp"],
                           "round_trip_cents": self.round_trip_cents if self.round_trip_cents is not None else st["round_trip_cents"]})

    @staticmethod
    def from_dict(d: dict | None) -> "Settings":
        keys = Settings.__dataclass_fields__.keys()
        s = Settings(**{k: v for k, v in (d or {}).items() if k in keys}).resolved()
        bad = s.problems()
        if bad:
            raise ValueError("; ".join(bad))
        return s


class Market:
    """The event's valid quotes and prints (the part of the tape the simulator plays), and its halts. Built from an UNCUT or clock-cut Feed with no lag: the simulator is the market, not a strategy."""

    def __init__(self, feed, halts):
        q = feed.quotes
        valid = np.asarray(q.col("valid")).astype(bool)
        self.qt = np.asarray(q.t, dtype=np.float64)[valid]
        self.bid, self.ask = (np.asarray(q.col(k), dtype=np.float64)[valid] for k in ("bid", "ask"))
        self.bsz, self.asz = (np.asarray(q.col(k), dtype=np.float64)[valid] for k in ("bsz", "asz"))
        self.tt = np.asarray(feed.trades.t, dtype=np.float64)
        self.tp = np.asarray(feed.trades.col("price"), dtype=np.float64)
        self.feed = feed
        h = np.asarray(halts if halts is not None else [], dtype=np.float64).reshape(-1, 3)
        h = h[np.argsort(h[:, 0], kind="stable")] if len(h) else h
        self.hs, self.he, self.hk = h[:, 0], h[:, 1], h[:, 2]

    # ---------------------------------------------------------------- halts (market truth for fills; `known` for what a decision may use)
    def halt_end_at(self, t: float):
        """End of the halt running at t, or None."""
        if not self.hs.size:
            return None
        k = int(np.searchsorted(self.hs, t, "right")) - 1
        return float(self.he[k]) if k >= 0 and t <= self.he[k] else None

    def known_halted(self, t: float) -> bool:
        """A halt running at t that was already known at t (a halt cannot be avoided before it can be seen)."""
        if not self.hs.size:
            return False
        return bool(np.any((self.hs <= t) & (t <= self.he) & (self.hk <= t)))

    def spans_halt(self, t0: float, t1: float) -> bool:
        return bool(self.hs.size and np.any((self.hs <= t1) & (self.he >= t0)))

    # ---------------------------------------------------------------- fills
    def _prevailing(self, t: float):
        """(quote index, waited for a reopen) for an order arriving at t: the last valid quote at or before t, or the first one after the reopen when t is inside a halt."""
        e = self.halt_end_at(t)
        if e is not None:
            j = int(np.searchsorted(self.qt, e, "right"))
            return (j if j < self.qt.size else None), True
        j = int(np.searchsorted(self.qt, t, "right")) - 1
        return (j if j >= 0 else None), False

    def _print_after(self, t: float):
        p = int(np.searchsorted(self.tt, t, "left"))
        for _ in range(6):
            if p >= self.tt.size:
                return None
            if 0 < p < self.tt.size - 1:
                a, b, c = self.tp[p - 1], self.tp[p], self.tp[p + 1]
                if abs(b / a - 1) > SPIKE and abs(b / c - 1) > SPIKE and abs(a / c - 1) < SPIKE:
                    p += 1
                    continue
            return p
        return None

    def _half_eff(self, t: float, window_s: float) -> float:
        v = self.feed.trades.mean("eff_spread_bps", np.array([t]), window_ms=window_s * 1000.0, weights="size")
        return float(v[0]) / 2.0 if np.isfinite(v[0]) else float("nan")

    def fill(self, t_send: float, side: str, st: Settings, entry: bool):
        """A fill for an order arriving at t_send: dict(price, t, qi, stale_ms, reopen) or None (no quote, a stale quote on entry, or no print)."""
        j, reopen = self._prevailing(t_send)
        if j is None:
            return {"pending": True} if reopen else None            # the reopen is not in the data (yet): in Replay the order simply has not filled
        tq = float(self.qt[j])
        stale = 0.0 if reopen else t_send - tq
        if entry and stale > st.max_stale_ms:
            return None
        t_eff = tq if reopen else t_send
        if st.fill_model == "next_print":
            p = self._print_after(t_eff)
            if p is None:
                return {"pending": True}                              # no print after the order yet
            tf = float(self.tt[p])
            jq = int(np.searchsorted(self.qt, tf, "right")) - 1
            return {"price": float(self.tp[p]), "t": tf, "qi": max(jq, 0), "stale_ms": stale, "reopen": reopen}
        mid = (self.bid[j] + self.ask[j]) / 2.0
        if st.fill_model == "eff_spread":
            h = self._half_eff(t_eff, st.eff_window_s)
            if np.isfinite(h):
                px = mid * (1.0 + h / 1e4) if side == "buy" else mid * (1.0 - h / 1e4)
                return {"price": float(px), "t": t_eff, "qi": j, "stale_ms": stale, "reopen": reopen}
        px = self.ask[j] if side == "buy" else self.bid[j]
        return {"price": float(px), "t": t_eff, "qi": j, "stale_ms": stale, "reopen": reopen}


def _first(mask: np.ndarray):
    return int(np.argmax(mask)) if mask.size and mask.any() else None


def simulate(plan: Plan, g: np.ndarray, market: Market, st: Settings, clock_ms: float | None = None) -> tuple[list[dict], dict]:
    """Play `plan` (arrays over the decision times g) against `market`. Returns (trades, diagnostics); diagnostics count the entries that were skipped and why."""
    lo, hi = SESSIONS[st.session]
    diag = {"candidates": 0, "not_flat": 0, "halt_blocked": 0, "after_flat_at": 0, "no_quote": 0, "outside_window": 0}
    ex = plan.exits
    flat_ms = flat_at_ms(ex.flat_at)
    lat, gap_ms = st.order_latency_ms, plan.min_gap_s * 1000.0
    enter = np.asarray(plan.enter, dtype=bool)
    cand = enter & ~np.concatenate([[False], enter[:-1]]) if plan.edge else enter
    idx = np.flatnonzero(cand)
    diag["candidates"] = int(idx.size)
    trades: list[dict] = []
    t_free = -np.inf
    for i in idx:
        if plan.max_trades is not None and len(trades) >= plan.max_trades:
            break
        gi = float(g[i])
        if not (lo <= gi < hi):
            diag["outside_window"] += 1
            continue
        if gi < t_free + gap_ms:
            diag["not_flat"] += 1
            continue
        if market.known_halted(gi):
            diag["halt_blocked"] += 1
            continue
        t_send = gi + lat
        if (flat_ms is not None and t_send >= flat_ms) or t_send >= hi:
            diag["after_flat_at"] += 1
            continue
        if clock_ms is not None and t_send > clock_ms:
            break                                                # the order has not reached the market yet; neither has any later one
        f = market.fill(t_send, "buy", st, entry=True)
        if f is None or f.get("pending"):
            if f is not None and clock_ms is not None:
                break                                            # waiting for a reopen / a print the cut market does not have yet; no later order can fill before it
            diag["no_quote"] += 1
            continue
        if clock_ms is not None and f["t"] > clock_ms:
            break
        tr = _run_trade(plan, g, int(i), gi, t_send, f, market, st, clock_ms, flat_ms, hi)
        trades.append(tr)
        if tr["status"] == "open":
            break
        t_free = tr["exit_t"]
    return trades, diag


def _run_trade(plan, g, i, gi, t_send, f, mk: Market, st: Settings, clock, flat_ms, hi) -> dict:
    ex, lat = plan.exits, st.order_latency_ms
    entry_px, t_fill, j0 = f["price"], f["t"], f["qi"]
    t_hold = t_fill + ex.max_hold_s * 1000.0 if ex.max_hold_s else np.inf
    t_flat = flat_ms if flat_ms is not None else np.inf
    t_lim = min(t_hold, t_flat, hi)
    cap = t_lim if clock is None else min(t_lim, clock)
    a = int(np.searchsorted(mk.qt, t_fill, "right"))
    b = int(np.searchsorted(mk.qt, cap, "right"))
    qb, qtt = mk.bid[a:b], mk.qt[a:b]
    trig = []                                                    # (T, priority, reason, absolute quote index or None)

    def quote_trigger(reason, mask):
        k = _first(mask)
        if k is not None:
            trig.append((float(qtt[k]), _PRIO[reason], reason, a + k))
    if qb.size:
        if ex.stop_bp:
            quote_trigger("stop", qb <= entry_px * (1.0 - ex.stop_bp / 1e4))
        if ex.target_bp:
            quote_trigger("target", qb >= entry_px * (1.0 + ex.target_bp / 1e4))
        if ex.trail_bp or ex.giveback:
            peak = np.maximum(entry_px, np.maximum.accumulate(qb))
            if ex.trail_bp:
                quote_trigger("trail", qb <= peak * (1.0 - ex.trail_bp / 1e4))
            if ex.giveback:
                quote_trigger("giveback", (peak > entry_px) & (qb <= entry_px + (1.0 - ex.giveback) * (peak - entry_px)))
    if plan.exit is not None:
        s = int(np.searchsorted(g, t_fill, "left"))
        k = _first(np.asarray(plan.exit)[s:])
        if k is not None and (clock is None or g[s + k] <= clock):
            trig.append((float(g[s + k]), _PRIO["signal"], "signal", None))
    for T, reason in ((t_hold, "max_hold"), (t_flat, "flat_at"), (float(hi), "session_end")):
        T = max(T, t_fill)                                       # an entry that waited for a reopen past the time is exited at once
        if np.isfinite(T) and (clock is None or T <= clock):
            trig.append((float(T), _PRIO[reason], reason, None))
    base = {"i": i, "t_dec": gi, "t_send": t_send, "entry_t": t_fill, "entry_px": entry_px, "entry_bid": float(mk.bid[j0]), "entry_ask": float(mk.ask[j0]),
            "entry_stale_ms": f["stale_ms"], "entry_asz": float(mk.asz[j0]), "fill_model": st.fill_model, "entry_reopen": f["reopen"]}
    shares = plan.size.shares if plan.size.shares is not None else max(1, int(plan.size.notional // entry_px))
    base["shares"] = int(shares)
    open_trade = False
    if trig:
        T, _, reason, kq = min(trig)
        t_x = T + lat
        if clock is not None and t_x > clock:
            open_trade = True
            base["exit_trigger_t"], base["exit_pending"] = T, reason
        else:
            fx = mk.fill(t_x, "sell", st, entry=False)
            if fx is None or fx.get("pending"):
                if clock is not None:                            # the reopen (or the next print) is not in the cut market: the exit has not filled
                    open_trade = True
                    base["exit_trigger_t"], base["exit_pending"] = T, reason
                else:                                            # the data ends inside a halt, or has no print after: leave at the last bid there is
                    jl = int(np.searchsorted(mk.qt, t_x, "right")) - 1
                    fx = {"price": float(mk.bid[max(jl, 0)]), "t": float(mk.qt[max(jl, 0)]), "qi": max(jl, 0), "stale_ms": t_x - float(mk.qt[max(jl, 0)]), "reopen": False}
                    reason = "data_end"
            if not open_trade and clock is not None and fx["t"] > clock:
                open_trade = True
                base["exit_trigger_t"], base["exit_pending"] = T, reason
    else:
        open_trade = True
    if open_trade:
        jm = int(np.searchsorted(mk.qt, clock if clock is not None else cap, "right")) - 1
        jm = max(jm, j0)
        return _finish(base, None, None, jm, mk, st, shares, a)
    return _finish(base, fx, reason, fx["qi"], mk, st, shares, a, T)


def _finish(base, fx, reason, jx, mk: Market, st: Settings, shares, a, trigger_t=None) -> dict:
    """Fill in the numbers of a trade. fx None: an open trade, marked at the bid of quote jx."""
    entry_px = base["entry_px"]
    jx = max(jx, 0)
    mid_in = (base["entry_bid"] + base["entry_ask"]) / 2.0
    closed = fx is not None
    exit_px = fx["price"] if closed else float(mk.bid[jx])
    mid_out = float((mk.bid[jx] + mk.ask[jx]) / 2.0)
    bids = mk.bid[a:jx + 1] if jx >= a else np.zeros(0)
    gross_bp = (mid_out / mid_in - 1.0) * 1e4
    t_end = fx["t"] if closed else float(mk.qt[jx])
    out = dict(base)
    out.update({
        "status": "closed" if closed else "open", "exit_reason": reason if closed else None,
        "exit_trigger_t": trigger_t if closed else base.get("exit_trigger_t"), "exit_t": fx["t"] if closed else None,
        "exit_px": exit_px if closed else None, "mark_px": None if closed else exit_px,
        "exit_stale_ms": fx["stale_ms"] if closed else None, "exit_reopen": fx["reopen"] if closed else None,
        "hold_s": (t_end - base["entry_t"]) / 1000.0,
        "gross_bp": gross_bp, "net_bp": (exit_px / entry_px - 1.0) * 1e4, "net_stack_bp": gross_bp - st.round_trip_bp,
        "gross_cents": (mid_out - mid_in) * 100.0, "net_cents": (exit_px - entry_px) * 100.0, "net_stack_cents": (mid_out - mid_in) * 100.0 - st.round_trip_cents,
        "pnl_usd": shares * (exit_px - entry_px),
        "mfe_bp": (float(bids.max()) / entry_px - 1.0) * 1e4 if bids.size else (base["entry_bid"] / entry_px - 1.0) * 1e4,
        "mae_bp": (float(bids.min()) / entry_px - 1.0) * 1e4 if bids.size else (base["entry_bid"] / entry_px - 1.0) * 1e4,
        "spans_halt": mk.spans_halt(base["entry_t"], t_end), "crosses_session": bool(slot_start(base["entry_t"]) != slot_start(t_end)),
        "size_vs_ask": shares / base["entry_asz"] if base["entry_asz"] > 0 else None,
    })
    return out
