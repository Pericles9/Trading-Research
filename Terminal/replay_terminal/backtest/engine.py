"""The execution simulator: the market side of a backtest. It takes a Plan (arrays over the decision grid plus exit rules) and plays it against the event's quotes and prints.

What it is, and what it is not (KNOWN_LIMITS.md): fills are at the TOUCH of the last valid quote at the moment an order arrives (decision time + order latency), the spread is always crossed (buy at the
ask, sell at the bid), and nothing about depth, queue position, partial fills or fill probability is modelled (D11: not measured), so every number is a LOWER BOUND on cost. Long by default; Plan.side="short" sells at the bid, covers at the ask, mirrors every exit rule and pays locate / borrow (Settings).

Rules, in the order they bite:
  entry    A decision at grid time g is made with information up to g - signal_lag. It is acted on only while flat (the last exit has FILLED), at least `min_gap_s` after it, inside the session window, not while a
           halt that is already known at g is running, and before `flat_at`. The order reaches the market at g + order_latency; it fills at the ask of the last valid quote at that moment (D17: crossed / non-positive
           quotes are not valid, locked ones are) unless that quote is older than `max_stale_ms` (then no trade). An order that arrives inside a halt waits for the reopen and fills at the first quote after it.
  exits    stop / target / trailing / giveback are evaluated on every QUOTE after the fill (so a gap is realised: the exit pays the bid it meets, not the stop level); max hold, flat-at and session end are times;
           the Plan's `exit` signal is read on the decision grid. The earliest trigger wins (ties: stop, trail, giveback, target, signal, max hold, flat-at, session end). The exit order arrives at trigger
           + order_latency and fills at the bid of the last valid quote (or after the reopen if it lands in a halt: halts are a forced hold through the reopen).
  placeholders  As a halt starts and as a stock reopens the book is empty for an instant and only token quotes far from the market are left (BBBY 2023-02-06 15:37:32: 3.15 / 6.68, 100 shares, between
           a 5.74 bid and a reopening cross at 5.75). Such a quote is not a market: it triggers no exit and fills no order. An order that arrives on one waits for the next real quote and pays that, better or
           worse. It is one when its spread is at least PLACEHOLDER_MIN of the midpoint AND PLACEHOLDER_X times the median of the PLACEHOLDER_N valid quotes before it, so an always-wide stock is left alone.
           The wait is capped: a wide market still there after PLACEHOLDER_WAIT_MS is the market from then on, for orders and for stops. Only quotes up to the moment itself are used.
  clock    With `clock_ms` (Replay) the market is cut there: nothing after it exists. A trade whose exit has not FILLED by the clock is reported open, marked at the last bid. Everything that is reported closed
           is identical to the full run (the replay-equivalence the self-test checks).
Fill models: `touch` (default), `next_print` (the first print after the order arrives, with the 3% V-spike guard from research/participation_exit_overlay/common.py), `eff_spread` (the midpoint plus / minus half the
trailing effective spread, an unsigned measure). These are the MARKETABLE orders (the taker legs).

Resting orders (Plan.limit for the entry, Exits.take_* for a passive take-profit; research/agent_passive_liquidity/PREREG.md Amendment 1 is the specification they were built from). The recorded tape is the
market WITHOUT our order, so a resting order's fill has to be inferred from it. `limit_fill` says how:
  through  (default, conservative) a resting buy at P fills only on prints priced THROUGH it (at or below P - 1/2 tick; a sell at A: at or above A + 1/2 tick), only EXCHANGE prints (an off-exchange / TRF
           print below our better displayed bid is an internaliser matching that price itself, not evidence we were filled; Reg NMS obliges exchanges, not internalisers, to route to us), only prints that
           can be fill evidence (timely live executions, conditions within ISO / odd lot / 41-with-14), whose participant time, where the tape has one, is not before the order went live. The filled
           QUANTITY is the volume of those prints, capped at the order: a 1-share print fills 1 share. Pessimistic about WHICH fills we get (only the ones the price went through).
           A tape without exchange ids (venue unknown) counts every venue and the trade says so (`fill_evidence`).
  queue    (optimistic sensitivity) through, plus prints AT the price on any venue beyond the displayed size that was ahead of us when the price became the best bid (ask); the queue ahead never cancels.
  touch    (naive control) the order fills in full the moment the bid (ask) reaches it or any print trades at it: what a bar or quote backtest assumes. It flatters a resting order badly (the passive study:
           +24 bp a second after a fill against -21 bp under through); use it only to show that.
A resting entry rests from decision + latency for Limit.life_s, or until a halt starts, or until an exit rule fires; the position is what it filled. The exit rules run from its FIRST fill; the take-profit
(if any) is posted when the entry is complete (filled in full, or cancelled) for the whole position. Nothing about our own order moving the market or the queue is modelled.

Fees (`fees`): 'none' (default; every engine number before this option existed) or a per-share schedule (FEES): commission each side, a taker access fee on each taker leg (a marketable order, the taker
part of an exit), a maker rebate on maker legs, the SEC fee on sell value and FINRA TAF per share sold (capped per trade). net_bp / net_cents / pnl_usd are AFTER fees; fees_bp / fees_cents / fees_usd say how
much; gross and the stack-of-record figures do not include them."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ..indicators._feed import DAY_MS, H, RTH_CLOSE, RTH_OPEN, slot_start
from .strategy import Plan, flat_at_ms

ENGINE_VERSION = "3"                                            # part of every config hash. "3" (2026-12-26): the prior close is adjusted for a split that took effect overnight (meta.split_adjusted; 80 event days before 2025), fills unchanged. "2" (2026-12-25): placeholder quotes neither trigger an exit nor fill an order (module docstring); "1" traded on them
PLACEHOLDER_MIN, PLACEHOLDER_X = 0.05, 10.0                     # a placeholder quote's spread: at least this share of the midpoint, and this many times the usual one
PLACEHOLDER_N, PLACEHOLDER_N_MIN = 100, 20                      # "usual" = the median of this many valid quotes before it (needs at least this many)
PLACEHOLDER_WAIT_MS = 1000.0                                    # longest an order waits for a real quote. On 45 days (9.8 million regular-hours quotes) every run outside a pause ended sooner
FILL_MODELS = ("touch", "next_print", "eff_spread")
LIMIT_FILL_MODELS = ("through", "queue", "touch")
FEES = {                                                        # per share, $: commission each side, taker access fee per taker leg, maker rebate per maker leg (a credit), SEC per $ of sell value, TAF per share sold
    "none": dict(comm=0.0, take=0.0, rebate=0.0, sec=0.0, taf=0.0, taf_cap=0.0),
    "retail": dict(comm=0.0035, take=0.0030, rebate=0.0, sec=27.8e-6, taf=0.000166, taf_cap=8.30),
    "retail_high": dict(comm=0.0050, take=0.0030, rebate=0.0, sec=27.8e-6, taf=0.000166, taf_cap=8.30),
}
NEW_SETTINGS_DEFAULTS = {"limit_fill": "through", "fees": "none", "locate_cents": 0.0, "borrow_apr": 0.0, "day_offset": 0, "hold_sessions": 0, "hold_exit": None}
MAX_SESSIONS_AHEAD = 3                                          # the collection window ends at T+3   # settings added after runs were saved: left out of the config hash at their defaults, so old runs keep their names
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
    limit_fill: str = "through"         # resting orders: through | queue | touch (module docstring)
    fees: str = "none"                  # none | retail | retail_high (FEES)
    locate_cents: float = 0.0           # short only: locate fee per share (cents), charged once per trade
    borrow_apr: float = 0.0             # short only: borrow rate per year (1.0 = 100%), charged per calendar day for a position held across a session
    day_offset: int = 0                 # trade the session this many XNYS sessions AFTER the event day (0 = the event day; 1..3 = T+1..T+3), see backtest/moon_md_sessions.py
    hold_sessions: int = 0              # a position may be held overnight into this many later sessions; it is closed at `hold_exit` (or the end of the `session` window) of the last one
    hold_exit: str | None = None        # 'HH:MM' Eastern in the last held session (hold_sessions > 0 only); None = the end of the `session` window

    def problems(self) -> list[str]:
        out = []
        if not (isinstance(self.step_s, (int, float)) and 1.0 <= self.step_s <= 60.0):
            out.append("step_s must be between 1 and 60 seconds")
        for k in ("signal_lag_ms", "order_latency_ms", "max_stale_ms", "eff_window_s", "locate_cents", "borrow_apr"):
            v = getattr(self, k)
            if not (isinstance(v, (int, float)) and np.isfinite(v) and v >= 0):
                out.append(f"{k} must be a number >= 0")
        if self.fill_model not in FILL_MODELS:
            out.append(f"fill_model must be one of {FILL_MODELS}")
        if self.session not in SESSIONS:
            out.append(f"session must be one of {tuple(SESSIONS)}")
        if self.limit_fill not in LIMIT_FILL_MODELS:
            out.append(f"limit_fill must be one of {LIMIT_FILL_MODELS}")
        if self.fees not in FEES:
            out.append(f"fees must be one of {tuple(FEES)}")
        for k in ("day_offset", "hold_sessions"):
            v = getattr(self, k)
            if not (isinstance(v, (int, np.integer)) and not isinstance(v, bool) and 0 <= v <= MAX_SESSIONS_AHEAD):
                out.append(f"{k} must be an integer 0..{MAX_SESSIONS_AHEAD}")
        if isinstance(self.day_offset, (int, np.integer)) and isinstance(self.hold_sessions, (int, np.integer)) and self.day_offset + self.hold_sessions > MAX_SESSIONS_AHEAD:
            out.append(f"day_offset + hold_sessions must be <= {MAX_SESSIONS_AHEAD} (the archive ends at T+3)")
        if self.hold_exit is not None:
            if not self.hold_sessions:
                out.append("hold_exit needs hold_sessions > 0")
            elif flat_at_ms(self.hold_exit) is None:
                out.append(f"hold_exit must be 'HH:MM' or 'HH:MM:SS' Eastern (got {self.hold_exit!r})")
        return out

    def trade_hi(self, hi: float) -> float:
        """The axis time a trade entered on slot 0 is closed by ('session_end'): the entry window's end, or with hold_sessions the hold_exit (or window end) of slot hold_sessions."""
        if not self.hold_sessions:
            return float(hi)
        return float(self.hold_sessions * DAY_MS + (flat_at_ms(self.hold_exit) if self.hold_exit is not None else hi))

    def hash_dict(self) -> dict:
        """The settings as the config hash sees them: a setting added later is left out while it has its default, so a configuration that does not use it keeps its old hash (and its saved run)."""
        d = asdict(self)
        for k, v in NEW_SETTINGS_DEFAULTS.items():
            if d.get(k) == v:
                d.pop(k, None)
        return d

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
        n = self.tt.size
        self.tsz = np.asarray(feed.trades.col("size"), dtype=np.float64) if n else np.zeros(0)
        self.txch, self.tfq, self.tpts = (self._ev(feed, k, d, n) for k, d in (("xch", -1, ), ("fq", 1), ("pts", np.nan)))
        self.tfq = self.tfq.astype(bool)
        self.feed = feed
        h = np.asarray(halts if halts is not None else [], dtype=np.float64).reshape(-1, 3)
        h = h[np.argsort(h[:, 0], kind="stable")] if len(h) else h
        self.hs, self.he, self.hk = h[:, 0], h[:, 1], h[:, 2]
        self._drop_placeholders()
        self.slot_dates: dict[int, str] = {}                        # slot index -> session date (set by moon_md_sessions for overnight holds: borrow is charged per calendar day)

    def _drop_placeholders(self) -> None:
        """Take the placeholder quotes (module docstring) out of the book. `gap_s` / `gap_e`: the times an order finds no real market and waits for the next quote that is left. A run that outlasts
        PLACEHOLDER_WAIT_MS is put back from that moment on: its prevailing quote is stamped there. A halt ends a run (the pause itself does not count as the quote standing)."""
        self.gap_s = self.gap_e = np.zeros(0)
        n = self.qt.size
        if n <= PLACEHOLDER_N_MIN:
            return
        rel = (self.ask - self.bid) / ((self.ask + self.bid) / 2.0)
        wide = rel >= PLACEHOLDER_MIN
        if not wide.any():
            return
        usual = np.full(n, np.nan)
        i = np.flatnonzero(wide)
        if i.size > 2000:
            import pandas as pd
            usual = pd.Series(rel).rolling(PLACEHOLDER_N, min_periods=PLACEHOLDER_N_MIN).median().shift(1).to_numpy()
        else:
            for k in i[i >= PLACEHOLDER_N_MIN]:
                usual[k] = np.median(rel[max(0, k - PLACEHOLDER_N):k])
        ph = wide & (rel >= PLACEHOLDER_X * usual)                  # NaN (too little history): not one
        if not ph.any():
            return
        done = np.searchsorted(self.he, self.qt, "left")            # halts over before each quote: a run does not reach across a halt
        first = np.flatnonzero(ph & np.concatenate([[True], ~ph[:-1] | (done[1:] != done[:-1])]))
        last = np.flatnonzero(ph & np.concatenate([~ph[1:] | (done[1:] != done[:-1]), [True]]))
        keep = ~ph
        qt = self.qt.copy()
        gs, ge = [], []
        for a, b in zip(first, last):
            s, d = float(qt[a]), float(qt[a]) + PLACEHOLDER_WAIT_MS
            end = float(self.qt[b + 1]) if b + 1 < n else np.inf
            stop = min(end, float(self.hs[done[a]])) if done[a] < self.hs.size else end
            gs.append(s)
            if d < stop:                                            # it stood: the quote prevailing at s + wait is stamped there, the later ones stay as they are
                k = int(np.searchsorted(self.qt[a:b + 1], d, "right")) - 1 + a
                keep[k:b + 1] = True
                qt[k] = d
                ge.append(d)
            else:
                ge.append(end)
        self.gap_s, self.gap_e = np.array(gs), np.array(ge)
        self.qt = qt[keep]
        self.bid, self.ask, self.bsz, self.asz = (x[keep] for x in (self.bid, self.ask, self.bsz, self.asz))

    def in_gap(self, t: float) -> bool:
        """Whether an order arriving at t finds only a placeholder quote."""
        k = int(np.searchsorted(self.gap_s, t, "right")) - 1
        return k >= 0 and t < self.gap_e[k]

    @staticmethod
    def _ev(feed, name, default, n):
        """A fill-evidence column of the prints (indicators/_feed.py _fill_evidence), or its neutral default when the source has none (synthetic tapes)."""
        try:
            return np.asarray(feed.trades.col(name), dtype=np.float64)
        except (KeyError, AttributeError):
            return np.full(n, float(default))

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
        """(quote index, waited) for an order arriving at t: the last valid quote at or before t, or the first real one after the reopen when t is inside a halt, or after a placeholder quote."""
        e = self.halt_end_at(t)
        if e is not None:
            j = int(np.searchsorted(self.qt, e, "right"))
            return (j if j < self.qt.size else None), True
        if self.gap_s.size and self.in_gap(t):
            j = int(np.searchsorted(self.qt, t, "right"))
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
        """A fill for an order arriving at t_send: dict(price, t, qi, stale_ms, reopen) or None (no quote, a stale quote on entry, or no print).
        With hold_sessions > 0 an EXIT whose prevailing quote is from an EARLIER session (last night's book at the next morning) waits for the first quote after it arrives instead."""
        j, waited = self._prevailing(t_send)
        if j is None:
            return {"pending": True} if waited else None            # the reopen is not in the data (yet): in Replay the order simply has not filled
        next_day = False
        if not entry and not waited and st.hold_sessions and float(slot_start(self.qt[j])) < float(slot_start(t_send)):
            jn = int(np.searchsorted(self.qt, t_send, "right"))
            if jn >= self.qt.size:
                return {"pending": True}
            j, waited, next_day = jn, True, True                                     # filled at the first fresh quote, like a reopen
        tq = float(self.qt[j])
        reopen = waited and (next_day or self.spans_halt(t_send, tq))                # a wait for a real quote with no halt in it is not a reopen
        stale = 0.0 if waited else t_send - tq
        if entry and stale > st.max_stale_ms:
            return None
        t_eff = tq if waited else t_send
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


    # ---------------------------------------------------------------- resting orders (module docstring, 'Resting orders')
    def quote_known(self, u: float):
        """The last valid quote at or before u: what a decision at u knows (no halt logic: a decision reads the book as it stood)."""
        j = int(np.searchsorted(self.qt, u, "right")) - 1
        return j if j >= 0 else None

    def first_halt_start(self, a: float, b: float):
        if not self.hs.size:
            return None
        m = (self.hs > a) & (self.hs <= b)
        return float(self.hs[m].min()) if m.any() else None

    def resting(self, side: str, price: float, tick: float, t_live: float, t_end: float, model: str) -> dict:
        """Evidence that a resting order (a 'buy' bid or a 'sell' offer at `price`), live over (t_live, t_end], traded: {t: times, v: volume reaching us at each (inf = in full), evidence}.
        Only data in the market exists (a Replay market is cut at the clock), so this never reads past it."""
        buy = side == "buy"
        if t_end <= t_live:
            return {"t": np.zeros(0), "v": np.zeros(0), "evidence": "none"}
        i0, i1 = int(np.searchsorted(self.tt, t_live, "right")), int(np.searchsorted(self.tt, t_end, "right"))
        tt, tp = self.tt[i0:i1], self.tp[i0:i1]
        if model == "touch":
            jq = max(int(np.searchsorted(self.qt, t_live, "right")) - 1, 0)
            jb = int(np.searchsorted(self.qt, t_end, "right"))
            side_px = self.bid[jq:jb] if buy else self.ask[jq:jb]
            hq = np.flatnonzero(side_px <= price + tick / 2 if buy else side_px >= price - tick / 2)
            c = [max(float(self.qt[jq + hq[0]]), t_live)] if hq.size else []
            hp = np.flatnonzero(tp <= price + tick / 2 if buy else tp >= price - tick / 2)
            if hp.size:
                c.append(float(tt[hp[0]]))
            return {"t": np.array([min(c)]), "v": np.array([np.inf]), "evidence": "touch"} if c else {"t": np.zeros(0), "v": np.zeros(0), "evidence": "touch"}
        xch, sz = self.txch[i0:i1], self.tsz[i0:i1]
        pts = self.tpts[i0:i1]
        ok = self.tfq[i0:i1] & ~(np.isfinite(pts) & (pts < t_live))
        thr = ok & (xch != 0) & (tp <= price - tick / 2 if buy else tp >= price + tick / 2)
        v = np.where(thr, sz, 0.0)
        if model == "queue":
            jq = int(np.searchsorted(self.qt, t_live, "right")) - 1
            a, b = max(jq, 0), int(np.searchsorted(self.qt, t_end, "right"))
            side_px, side_sz = (self.bid, self.bsz) if buy else (self.ask, self.asz)
            at = np.flatnonzero(np.abs(side_px[a:b] - price) < tick / 2)
            if at.size:
                ja = a + int(at[0])
                t_join = max(float(self.qt[ja]), t_live)
                sel = ok & (np.abs(tp - price) < tick / 2) & (tt > t_join)
                reach = np.maximum(np.cumsum(np.where(sel, sz, 0.0)) - side_sz[ja], 0.0) * sel
                v = v + np.diff(np.concatenate([[0.0], np.maximum.accumulate(reach)]))
        k = v > 0
        ev = "all_venues" if np.any(xch[thr] < 0) else "exchange"
        return {"t": tt[k], "v": v[k], "evidence": ev}


def _vol_to(ev: dict, T: float) -> float:
    """Volume of the evidence at or before T."""
    n = int(np.searchsorted(ev["t"], T, "right"))
    return float(np.sum(ev["v"][:n])) if n else 0.0


def _t_reach(ev: dict, q: float):
    """The time the evidence's cumulative volume first reaches q, or None."""
    if not ev["t"].size:
        return None
    c = np.cumsum(ev["v"])
    k = int(np.searchsorted(c, q - 1e-9, "left"))
    return float(ev["t"][k]) if k < c.size else None


def tick_of(px: float) -> float:
    return 0.01 if px >= 1.0 else 0.0001


def _floor_tick(x: float, tick: float) -> float:
    return round(np.floor(x / tick + 1e-7) * tick, 6)


def _ceil_tick(x: float, tick: float) -> float:
    return round(np.ceil(x / tick - 1e-7) * tick, 6)


def fees_per_share(st: Settings, exit_px: float, shares: int, entry_taker: bool, exit_passive: float) -> float:
    """Fees per share of a round trip under st.fees (FEES): commission both sides, taker / maker on each leg, SEC on the sale, TAF on shares sold (capped per trade)."""
    F = FEES[st.fees]
    if st.fees == "none":
        return 0.0
    taf = min(F["taf"] * shares, F["taf_cap"]) / max(shares, 1)
    fee = 2.0 * F["comm"] + F["sec"] * exit_px + taf
    fee += F["take"] if entry_taker else -F["rebate"]
    fee += F["take"] * (1.0 - exit_passive) - F["rebate"] * exit_passive
    return float(fee)


def _first(mask: np.ndarray):
    return int(np.argmax(mask)) if mask.size and mask.any() else None


def _enter(plan: Plan, i: int, gi: float, market: Market, st: Settings, clock_ms, flat_ms, hi) -> dict:
    """The entry order decided at grid point i (time gi). {status: fill | pending | skip, f, t_send, reason, t_free}. status 'pending': the order is still working at the clock (or waiting for data the
    cut market does not have yet), so no later order can come before it. 'skip' with t_free: an unfilled resting order that kept the strategy busy until its cancel."""
    lat = st.order_latency_ms
    t_send = gi + lat
    lim = plan.limit
    if lim is None:
        if clock_ms is not None and t_send > clock_ms:
            return {"status": "pending"}
        f = market.fill(t_send, "sell" if plan.side == "short" else "buy", st, entry=True)
        if f is None or f.get("pending"):
            if f is not None and clock_ms is not None:
                return {"status": "pending"}
            return {"status": "skip", "reason": "no_quote"}
        if clock_ms is not None and f["t"] > clock_ms:
            return {"status": "pending"}
        f["liquidity"] = "taker"
        return {"status": "fill", "f": f, "t_send": t_send}
    u = gi - st.signal_lag_ms
    j = market.quote_known(u)
    if j is None or u - float(market.qt[j]) > st.max_stale_ms:
        return {"status": "skip", "reason": "no_quote"}
    B, A = float(market.bid[j]), float(market.ask[j])
    ref = {"bid": B, "ask": A, "mid": (B + A) / 2.0}[lim.ref]
    tick = tick_of(B)
    off = lim.offset_at(i)
    if not np.isfinite(off):
        return {"status": "skip", "reason": "no_price"}
    P = _floor_tick(ref - lim.ticks * tick - ref * off / 1e4, tick)
    if lim.inside:
        P = min(P, round(A - tick, 6))
    if not P > 0:
        return {"status": "skip", "reason": "no_price"}
    if clock_ms is not None and t_send > clock_ms:
        return {"status": "pending"}
    if market.halt_end_at(t_send) is not None:
        return {"status": "skip", "reason": "halt_at_arrival"}             # arrives inside a halt: never posted (no auction fills)
    t_end = min(t_send + lim.life_s * 1000.0, hi, flat_ms if flat_ms is not None else np.inf)
    hs = market.first_halt_start(t_send, t_end)
    if hs is not None:
        t_end = hs                                                          # cancelled when the halt starts
    info = {"P": P, "tick": tick, "t_live": t_send, "t_end": t_end, "dec_bid": B, "dec_ask": A}
    if not lim.inside:
        jp, _ = market._prevailing(t_send)
        if jp is not None and float(market.ask[jp]) <= P + tick / 2:       # marketable on arrival: a taker buy at the ask
            f = market.fill(t_send, "buy", st, entry=True)
            if f is not None and not f.get("pending") and f["price"] <= P + tick / 2 and (clock_ms is None or f["t"] <= clock_ms):
                f["liquidity"], f["lim"] = "taker", {**info, "ev": None}
                return {"status": "fill", "f": f, "t_send": t_send}
    ev = market.resting("buy", P, tick, t_send, t_end, st.limit_fill)
    if not ev["t"].size:
        if clock_ms is not None and clock_ms < t_end:
            return {"status": "pending"}
        return {"status": "skip", "reason": "limit_unfilled", "t_free": t_end}
    t1 = float(ev["t"][0])
    jq = int(np.searchsorted(market.qt, t1, "right")) - 1
    f = {"price": P, "t": t1, "qi": max(jq, 0), "stale_ms": 0.0, "reopen": False, "liquidity": "maker", "lim": {**info, "ev": ev}}
    return {"status": "fill", "f": f, "t_send": t_send}


def simulate(plan: Plan, g: np.ndarray, market: Market, st: Settings, clock_ms: float | None = None) -> tuple[list[dict], dict]:
    """Play `plan` (arrays over the decision times g) against `market`. Returns (trades, diagnostics); diagnostics count the entries that were skipped and why."""
    lo, hi = SESSIONS[st.session]
    diag = {"candidates": 0, "not_flat": 0, "halt_blocked": 0, "after_flat_at": 0, "no_quote": 0, "outside_window": 0}
    if plan.limit is not None:
        diag.update({"limit_posted": 0, "limit_unfilled": 0, "no_price": 0, "halt_at_arrival": 0})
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
        r = _enter(plan, int(i), gi, market, st, clock_ms, flat_ms, hi)
        if r["status"] == "pending":
            break                                                # the order is not at the market yet, or still working at the clock: no later one can come before it
        if r["status"] == "skip":
            diag[r["reason"]] = diag.get(r["reason"], 0) + 1
            if r["reason"] == "limit_unfilled":
                diag["limit_posted"] += 1
                t_free = r["t_free"]
            continue
        if plan.limit is not None:
            diag["limit_posted"] += 1
        tr = _run_trade(plan, g, int(i), gi, r["t_send"], r["f"], market, st, clock_ms, flat_ms, st.trade_hi(hi))
        trades.append(tr)
        if tr["status"] == "open":
            break
        t_free = tr["exit_t"]
    return trades, diag


def _take_price(ex, entry_px: float, tick: float, s0: float) -> float:
    kind, v = ex.take
    if kind == "ticks":
        return round(entry_px + v * tick, 6)
    if kind == "bp":
        return max(round(entry_px + tick, 6), _ceil_tick(entry_px * (1.0 + v / 1e4), tick))
    return round(entry_px + max(_ceil_tick(v * s0, tick), tick), 6)


def _run_trade(plan, g, i, gi, t_send, f, mk: Market, st: Settings, clock, flat_ms, hi) -> dict:
    ex, lat = plan.exits, st.order_latency_ms
    entry_px, t_fill, j0 = f["price"], f["t"], f["qi"]
    lim = f.get("lim")
    t_hold = t_fill + ex.max_hold_s * 1000.0 if ex.max_hold_s else np.inf
    t_flat = flat_ms if flat_ms is not None else np.inf
    t_lim = min(t_hold, t_flat, hi)
    cap = t_lim if clock is None else min(t_lim, clock)
    a = int(np.searchsorted(mk.qt, t_fill, "right"))
    b = int(np.searchsorted(mk.qt, cap, "right"))
    short = plan.side == "short"
    qb, qtt = (mk.ask[a:b] if short else mk.bid[a:b]), mk.qt[a:b]     # the side a position is closed at: the bid for a long, the ask for a short
    trig = []                                                    # (T, priority, reason, absolute quote index or None)

    if st.hold_sessions and qtt.size:                            # overnight: price exits are watched only inside the `session` window of each session (no stop fills on a thin night book)
        wlo, whi = SESSIONS[st.session]
        loc = qtt - slot_start(qtt)
        in_win = (loc >= wlo) & (loc < whi)
    else:
        in_win = None

    def quote_trigger(reason, mask):
        if in_win is not None:
            mask = mask & in_win
        k = _first(mask)
        if k is not None:
            trig.append((float(qtt[k]), _PRIO[reason], reason, a + k))
    if qb.size and short:
        if ex.stop_bp:
            quote_trigger("stop", qb >= entry_px * (1.0 + ex.stop_bp / 1e4))
        if ex.target_bp:
            quote_trigger("target", qb <= entry_px * (1.0 - ex.target_bp / 1e4))
        if ex.trail_bp or ex.giveback:
            trough = np.minimum(entry_px, np.minimum.accumulate(qb))
            if ex.trail_bp:
                quote_trigger("trail", qb >= trough * (1.0 + ex.trail_bp / 1e4))
            if ex.giveback:
                quote_trigger("giveback", (trough < entry_px) & (qb >= entry_px - (1.0 - ex.giveback) * (entry_px - trough)))
    elif qb.size:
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
            "entry_stale_ms": f["stale_ms"], "entry_asz": float(mk.bsz[j0] if short else mk.asz[j0]), "fill_model": st.fill_model, "entry_reopen": f["reopen"],
            "side": plan.side}
    req = plan.size.shares if plan.size.shares is not None else max(1, int(plan.size.notional // entry_px))
    shares = int(req)
    first = min(trig) if trig else None
    t_done = t_fill                                              # when the entry order is complete (filled in full or cancelled)
    entry_working = False
    resting_entry = lim is not None and lim.get("ev") is not None
    if lim is not None:
        base.update({"order": "limit", "limit_px": lim["P"], "limit_t_end": lim["t_end"], "limit_fill": st.limit_fill, "entry_liquidity": f.get("liquidity", "maker"),
                     "shares_req": int(req), "fill_evidence": lim["ev"]["evidence"] if resting_entry else "marketable"})
    if resting_entry:
        ev = lim["ev"]
        t_full = _t_reach(ev, req)
        t_done = min(t_full if t_full is not None else np.inf, lim["t_end"])
        q_end = first[0] if (first is not None and first[0] < t_done) else t_done
        if clock is not None and q_end > clock:                  # still working at the clock: the position is what has filled so far
            entry_working, q_end = True, clock
        shares = int(min(req, np.floor(_vol_to(ev, q_end) + 1e-9)))
        shares = max(shares, 1)
        base["fill_frac"] = shares / req
        base["entry_done_t"] = None if entry_working else q_end
    base["shares"] = int(shares)
    take = ex.take
    open_trade, fx, reason, T, passive = False, None, None, None, 0.0
    if entry_working:
        open_trade = True
    elif take is not None and (first is None or first[0] >= t_done):
        tick = tick_of(entry_px)
        s0 = (lim["dec_ask"] - lim["dec_bid"]) if lim is not None else (base["entry_ask"] - base["entry_bid"])
        A = _take_price(ex, entry_px, tick, max(s0, tick))
        t_post = t_done + lat
        base["take_px"] = A
        jp = mk.quote_known(t_post)
        marketable = jp is not None and mk.bid[jp] >= A - tick / 2 and (clock is None or t_post <= clock)
        if marketable:                                           # at or below the bid when it arrives: sells at the bid at once (taker)
            fx = mk.fill(t_post, "sell", st, entry=False)
            if fx is not None and not fx.get("pending"):
                reason, T = "take", t_done
        if fx is None:
            end = (first[0] + lat) if first is not None else (clock if clock is not None else hi)
            evx = mk.resting("sell", A, tick, t_post, end, st.limit_fill)
            t_take = _t_reach(evx, shares)
            if t_take is not None:
                jx = int(np.searchsorted(mk.qt, t_take, "right")) - 1
                fx, reason, T, passive = {"price": A, "t": t_take, "qi": max(jx, 0), "stale_ms": 0.0, "reopen": False}, "take", t_take, 1.0
            elif first is not None:
                passive = min(1.0, _vol_to(evx, first[0] + lat) / shares)
            else:
                open_trade = True
    if fx is None and not open_trade:
        if first is not None:
            T, _, reason, kq = first
            t_x = T + lat
            if clock is not None and t_x > clock:
                open_trade = True
                base["exit_trigger_t"], base["exit_pending"] = T, reason
            else:
                fx = mk.fill(t_x, "buy" if short else "sell", st, entry=False)
                if fx is None or fx.get("pending"):
                    if clock is not None:                        # the reopen (or the next print) is not in the cut market: the exit has not filled
                        open_trade = True
                        base["exit_trigger_t"], base["exit_pending"] = T, reason
                    else:                                        # the data ends inside a halt, or has no print after: leave at the last bid there is
                        jl = int(np.searchsorted(mk.qt, t_x, "right")) - 1
                        fx = {"price": float((mk.ask if short else mk.bid)[max(jl, 0)]), "t": float(mk.qt[max(jl, 0)]), "qi": max(jl, 0), "stale_ms": t_x - float(mk.qt[max(jl, 0)]), "reopen": False}
                        reason = "data_end"
                if not open_trade and clock is not None and fx["t"] > clock:
                    open_trade = True
                    base["exit_trigger_t"], base["exit_pending"] = T, reason
                if not open_trade and passive > 0:               # part of the position already sold at the take-profit; the rest at the bid
                    base["exit_taker_px"] = fx["price"]
                    fx = {**fx, "price": passive * base["take_px"] + (1.0 - passive) * fx["price"]}
        else:
            open_trade = True
    if take is not None:
        base["exit_passive_frac"] = passive if not open_trade else None
    if open_trade:
        jm = int(np.searchsorted(mk.qt, clock if clock is not None else cap, "right")) - 1
        jm = max(jm, j0)
        return _finish(base, None, None, jm, mk, st, shares, a)
    return _finish(base, fx, reason, fx["qi"], mk, st, shares, a, T, passive)


def _finish(base, fx, reason, jx, mk: Market, st: Settings, shares, a, trigger_t=None, passive: float = 0.0) -> dict:
    """Fill in the numbers of a trade. fx None: an open trade, marked at the bid of quote jx."""
    entry_px = base["entry_px"]
    jx = max(jx, 0)
    short = base.get("side") == "short"
    sgn = -1.0 if short else 1.0
    mid_in = (base["entry_bid"] + base["entry_ask"]) / 2.0
    closed = fx is not None
    exit_px = fx["price"] if closed else float((mk.ask if short else mk.bid)[jx])
    mid_out = float((mk.bid[jx] + mk.ask[jx]) / 2.0)
    side_q = mk.ask if short else mk.bid
    bids = side_q[a:jx + 1] if jx >= a else np.zeros(0)
    gross_bp = sgn * (mid_out / mid_in - 1.0) * 1e4
    t_end = fx["t"] if closed else float(mk.qt[jx])
    if short:                                                    # the sale is the entry: SEC fee on the entry value; plus locate and (across a session) borrow
        fee = fees_per_share(st, entry_px, shares, True, 0.0) + st.locate_cents / 100.0
        crosses = bool(slot_start(base["entry_t"]) != slot_start(t_end))
        if crosses and st.borrow_apr:
            d0, d1 = (mk.slot_dates.get(int(round(float(slot_start(x)) / DAY_MS))) for x in (base["entry_t"], t_end))
            if d0 and d1:                                        # calendar days held (a weekend costs three)
                import datetime as _dt
                days = max(1.0, float((_dt.date.fromisoformat(d1) - _dt.date.fromisoformat(d0)).days))
            else:
                days = max(1.0, np.ceil((t_end - base["entry_t"]) / 86_400_000.0))
            fee += st.borrow_apr * entry_px * days / 365.0
    else:
        fee = fees_per_share(st, exit_px, shares, base.get("entry_liquidity", "taker") == "taker", passive if closed else 0.0)
    pnl_ps = sgn * (exit_px - entry_px) - fee                    # per share, after fees
    out = dict(base)
    out.update({
        "status": "closed" if closed else "open", "exit_reason": reason if closed else None,
        "exit_trigger_t": trigger_t if closed else base.get("exit_trigger_t"), "exit_t": fx["t"] if closed else None,
        "exit_px": exit_px if closed else None, "mark_px": None if closed else exit_px,
        "exit_stale_ms": fx["stale_ms"] if closed else None, "exit_reopen": fx["reopen"] if closed else None,
        "hold_s": (t_end - base["entry_t"]) / 1000.0,
        "gross_bp": gross_bp, "net_bp": pnl_ps / entry_px * 1e4, "net_stack_bp": gross_bp - st.round_trip_bp,
        "gross_cents": sgn * (mid_out - mid_in) * 100.0, "net_cents": pnl_ps * 100.0, "net_stack_cents": sgn * (mid_out - mid_in) * 100.0 - st.round_trip_cents,
        "pnl_usd": shares * pnl_ps,
        "fees_bp": fee / entry_px * 1e4, "fees_cents": fee * 100.0, "fees_usd": shares * fee,
        "mfe_bp": _excursion(bids, entry_px, base, short, best=True),
        "mae_bp": _excursion(bids, entry_px, base, short, best=False),
        "spans_halt": mk.spans_halt(base["entry_t"], t_end), "crosses_session": bool(slot_start(base["entry_t"]) != slot_start(t_end)),
        "size_vs_ask": shares / base["entry_asz"] if base["entry_asz"] > 0 else None,
    })
    return out


def _excursion(q: np.ndarray, entry_px: float, base: dict, short: bool, best: bool) -> float:
    """Best (mfe) or worst (mae) open return in bp on the closing side of the book (bids for a long, asks for a short)."""
    if not q.size:
        ref = base["entry_ask"] if short else base["entry_bid"]
        return ((entry_px / ref - 1.0) if short else (ref / entry_px - 1.0)) * 1e4
    if short:
        x = float(q.min()) if best else float(q.max())
        return (1.0 - x / entry_px) * 1e4
    x = float(q.max()) if best else float(q.min())
    return (x / entry_px - 1.0) * 1e4
