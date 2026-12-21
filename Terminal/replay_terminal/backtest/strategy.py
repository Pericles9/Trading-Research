"""The strategy plug-in contract. A strategy is one `.py` file in `Terminal/replay_terminal/strategies/` (name not starting with `_`); every Strategy object at module level is registered.

    from Terminal.replay_terminal.backtest.strategy import strategy, Plan, Exits, Size, Number, Int, Choice, Toggle

    @strategy(id="burst_long", name="Intensity burst, long", params=(Number("z", "Entry z-score", 1.5), Int("hold_s", "Max hold (s)", 300)))
    def signals(ctx, p):
        z = ctx.value("rz(kalman_intensity, 900)")            # a causal array on the decision grid (functions that read the future are refused)
        return Plan(enter=z > p["z"], exits=Exits(stop_bp=100, trail_bp=80, max_hold_s=p["hold_s"]), size=Size(notional=2000))

`signals(ctx, p)` runs once per event and returns a Plan: arrays over the decision grid (`ctx.g`, one point per `step_s`) saying where to enter (and optionally exit), plus the exit rules
and the size. It never sees prices after the decision time: the arrays come from the same lattice machinery as composite indicators (data stamped at or before g - signal_lag), the
simulator (`engine.simulate`) plays the market (fills at the quote, halts, latency) and the load-time self-test (`selftest.py`) runs the whole strategy on a tape cut at a clock and on
the full tape and requires the same trades: a look-ahead anywhere in the strategy shows up there, however the plug-in is written.

SIDES: `Plan(side="short")` sells at the bid and covers at the ask; every exit rule is mirrored (a stop fires when the ASK rises stop_bp above the entry, a target when it falls,
the trail follows the lowest ask). Short positions pay Settings.locate_cents per share and, when held across a session, Settings.borrow_apr. Resting orders (limit / take_*) are long only.
(Long only was the D5 surface; Cooper voided it 2026-12-21 for the moonshot signal search.)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from ..indicators.base import Choice, Int, Number, Param, Toggle        # noqa: F401  (re-exported: the same parameter types as indicators)

_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_HHMM = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


class StrategyError(Exception):
    """A strategy did something the contract does not allow (wrong array shape, a short position, an unknown option...)."""


@dataclass(frozen=True)
class Exits:
    """When to leave. Every rule that is set can fire; the earliest wins (ties: stop, trail, giveback, target, signal, max hold, flat-at, session end).
    stop_bp / target_bp / trail_bp / giveback are checked on every QUOTE after the fill (tick-accurate; the exit then pays the bid it meets, so a gap is realised, not capped at the stop).
      stop_bp     the bid falls this many bp below the entry price
      target_bp   the bid rises this many bp above the entry price
      trail_bp    the bid falls this many bp below its high since the fill (the entry price counts as a high)
      giveback    0 < x <= 1: once in profit, the bid gives back this share of the open profit's peak (1 = all of it)
      max_hold_s  seconds after the fill
      flat_at     'HH:MM' or 'HH:MM:SS' Eastern: flat by then (no entry is made at or after it)
    The Plan's own `exit` array (a causal signal) is the other exit. With nothing set the position leaves at the end of the session window (`session_end`).
    PASSIVE TAKE-PROFIT (at most one of these): a resting SELL limit, posted when the entry is complete (+ order latency) for the whole position, filled under the `limit_fill` model
    (engine.py, 'Resting orders'). Every other rule above then acts as its stop: when one fires, the limit is cancelled and whatever it has not sold leaves at the bid (a partial passive
    fill is blended with that taker sale). A limit at or below the bid when it arrives sells at the bid at once.
      take_ticks   at the entry price + this many ticks
      take_bp      at the entry price x (1 + bp / 1e4), rounded up to the tick
      take_spread  at the entry price + this multiple of the quoted spread at the entry decision (at least one tick)"""
    stop_bp: float | None = None
    target_bp: float | None = None
    trail_bp: float | None = None
    giveback: float | None = None
    max_hold_s: float | None = None
    flat_at: str | None = None
    take_ticks: float | None = None
    take_bp: float | None = None
    take_spread: float | None = None

    @property
    def take(self):
        """('ticks' | 'bp' | 'spread', value) of the passive take-profit, or None."""
        for k in ("ticks", "bp", "spread"):
            v = getattr(self, f"take_{k}")
            if v is not None:
                return k, float(v)
        return None

    def problems(self) -> list[str]:
        out = []
        for k in ("stop_bp", "target_bp", "trail_bp", "max_hold_s", "take_ticks", "take_bp", "take_spread"):
            v = getattr(self, k)
            if v is not None and not (isinstance(v, (int, float)) and np.isfinite(v) and v > 0):
                out.append(f"exits.{k} must be a positive number (got {v!r})")
        if sum(getattr(self, k) is not None for k in ("take_ticks", "take_bp", "take_spread")) > 1:
            out.append("set at most one of exits.take_ticks / take_bp / take_spread")
        if self.giveback is not None and not (0 < self.giveback <= 1):
            out.append(f"exits.giveback must be in (0, 1] (got {self.giveback!r})")
        if self.flat_at is not None and flat_at_ms(self.flat_at) is None:
            out.append(f"exits.flat_at must be 'HH:MM' or 'HH:MM:SS' Eastern (got {self.flat_at!r})")
        return out


def flat_at_ms(text: str | None):
    """'15:55' -> ms after 04:00 ET of the session (the axis convention), or None when it is not a valid clock time."""
    if text is None:
        return None
    m = _HHMM.match(str(text).strip())
    if not m:
        return None
    hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if not (4 <= hh < 20 and mm < 60 and ss < 60):
        return None
    return float(((hh - 4) * 3600 + mm * 60 + ss) * 1000)


@dataclass(frozen=True)
class Size:
    """A fixed size per trade: a dollar notional (shares = floor(notional / fill price), at least 1) or a share count. Trade-level only: no capital or concurrency model."""
    notional: float | None = 2000.0
    shares: int | None = None

    def problems(self) -> list[str]:
        if self.shares is not None:
            return [] if isinstance(self.shares, (int, np.integer)) and self.shares > 0 else [f"size.shares must be a positive whole number (got {self.shares!r})"]
        if self.notional is None or not (np.isfinite(self.notional) and self.notional > 0):
            return [f"size.notional must be a positive number of dollars (got {self.notional!r})"]
        return []


LIMIT_REFS = ("bid", "ask", "mid")


@dataclass(frozen=True)
class Limit:
    """Enter with a RESTING buy limit instead of crossing the spread (engine.py, 'Resting orders'). The price is set from the quote known at the decision (g - signal lag):
        P = floor_to_tick( ref - ticks x tick - ref x offset_bp / 1e4 ),   tick = $0.01 at or above $1, $0.0001 below
      ref         'bid' (default) | 'ask' | 'mid'
      ticks       ticks BELOW ref; negative means above it (ticks=-1 on the bid improves it by one tick)
      offset_bp   bp below ref: a number, or an array over ctx.g (e.g. 2 * sigma * 1e4 from an indicator); NaN at a point means no order there
      life_s      the order rests this long after it reaches the market, then is cancelled; it is also cancelled when a halt starts (no auction fills)
      inside      True (default): never marketable; a price at or above the ask is pulled to one tick below it. False: a price at or above the ask buys at the ask (a taker fill)
    It fills under Settings.limit_fill ('through' by default: only exchange prints THROUGH the price, and only their volume); a partial fill is a smaller position. While the order
    rests nothing else is entered; an unfilled order frees the strategy when it is cancelled."""
    ref: str = "bid"
    ticks: float = 0.0
    offset_bp: float | np.ndarray | None = None
    life_s: float = 60.0
    inside: bool = True

    def problems(self, n: int) -> list[str]:
        out = []
        if self.ref not in LIMIT_REFS:
            out.append(f"limit.ref must be one of {LIMIT_REFS} (got {self.ref!r})")
        if not (isinstance(self.ticks, (int, float, np.integer, np.floating)) and np.isfinite(self.ticks)):
            out.append(f"limit.ticks must be a number (got {self.ticks!r})")
        if not (isinstance(self.life_s, (int, float)) and np.isfinite(self.life_s) and 0 < self.life_s <= 6 * 3600):
            out.append(f"limit.life_s must be a positive number of seconds (got {self.life_s!r})")
        if self.offset_bp is not None and not isinstance(self.offset_bp, (int, float, np.integer, np.floating)):
            a = np.asarray(self.offset_bp)
            if a.shape != (n,):
                out.append(f"limit.offset_bp has shape {a.shape}; it needs a number or one value per decision point ({n})")
        return out

    def offset_at(self, i: int) -> float:
        if self.offset_bp is None:
            return 0.0
        if isinstance(self.offset_bp, (int, float, np.integer, np.floating)):
            return float(self.offset_bp)
        return float(np.asarray(self.offset_bp, dtype=float)[i])


@dataclass
class Plan:
    """What a strategy asks for. enter / exit are arrays over ctx.g (NaN counts as False).
      enter   edge=True (default): enter at the first point of each run of True, while flat. edge=False: at any True point while flat.
      exit    optional causal signal: leave at the first True point after the fill.
      limit   optional Limit: enter with a resting buy limit instead of buying at the ask.
      min_gap_s   seconds that must pass after the last exit fill (or an unfilled limit's cancel) before the next entry; max_trades  cap per event."""
    enter: np.ndarray
    exits: Exits = field(default_factory=Exits)
    exit: np.ndarray | None = None
    size: Size = field(default_factory=Size)
    edge: bool = True
    min_gap_s: float = 0.0
    max_trades: int | None = None
    limit: Limit | None = None
    side: str = "long"

    def validate(self, n: int) -> "Plan":
        out = []
        if self.limit is not None:
            if not isinstance(self.limit, Limit):
                out.append("Plan.limit must be a Limit object or None")
            else:
                out += self.limit.problems(n)
        for name in ("enter", "exit"):
            a = getattr(self, name)
            if a is None:
                continue
            a = np.asarray(a)
            if a.shape != (n,):
                raise StrategyError(f"Plan.{name} has shape {a.shape}; it needs one value per decision point ({n}): build it from ctx.value / ctx.regime and numpy operations on ctx.g")
            if a.dtype != bool:
                with np.errstate(invalid="ignore"):
                    a = np.where(np.isfinite(a.astype(float)), a.astype(float) != 0, False)
            setattr(self, name, a.astype(bool))
        if self.side not in ("long", "short"):
            out.append(f"Plan.side must be 'long' or 'short' (got {self.side!r})")
        elif self.side == "short" and (self.limit is not None or (isinstance(self.exits, Exits) and self.exits.take is not None)):
            out.append("short plans use marketable orders only: no Plan.limit and no exits.take_* (resting orders are long only)")
        if not isinstance(self.exits, Exits):
            out.append("Plan.exits must be an Exits object")
        else:
            out += self.exits.problems()
        if not isinstance(self.size, Size):
            out.append("Plan.size must be a Size object")
        else:
            out += self.size.problems()
        if not (isinstance(self.min_gap_s, (int, float)) and self.min_gap_s >= 0):
            out.append("Plan.min_gap_s must be >= 0")
        if self.max_trades is not None and not (isinstance(self.max_trades, (int, np.integer)) and self.max_trades > 0):
            out.append("Plan.max_trades must be a positive whole number or None")
        if out:
            raise StrategyError("; ".join(out))
        return self


class Strategy:
    """A registered strategy. `signals(ctx, p) -> Plan`; `params` are Number / Int / Choice / Toggle like an indicator's."""

    def __init__(self, id, name, signals=None, params=(), doc="", category="", anchors=(), settings=None, sessions_back=1):
        self.id, self.name, self.params, self.doc, self.category = id, name, tuple(params), doc, category
        self.sessions_back = int(sessions_back)       # earlier sessions to load for indicators that read across sessions (baselines): 0..3
        self.anchors = tuple(anchors)                 # D5: any session / day anchor a strategy uses is named here, so the report says so
        self.settings = dict(settings or {})          # engine setting overrides this strategy wants by default (step_s, session...)
        self._fn = signals
        self._file = None
        self.version = 0
        self.source_sha = ""

    def __repr__(self):
        return f"<Strategy {self.id} ({self.name})>"

    def signals(self, ctx, p: dict) -> Plan:
        if self._fn is None:
            raise NotImplementedError(f"{self.id}: define signals(ctx, p)")
        plan = self._fn(ctx, p)
        if not isinstance(plan, Plan):
            raise StrategyError(f"{self.id}: signals() must return a Plan (got {type(plan).__name__})")
        return plan.validate(ctx.n)

    def resolve(self, raw: dict | None) -> dict:
        return {q.key: q.coerce((raw or {}).get(q.key)) for q in self.params}

    def problems(self) -> list[str]:
        out = []
        if not isinstance(self.id, str) or not _ID.match(self.id):
            out.append(f"id {self.id!r} must be lower_snake_case, start with a letter, at most 40 characters")
        if not self.name or not isinstance(self.name, str):
            out.append("name is empty")
        keys = [q.key for q in self.params]
        if len(set(keys)) != len(keys):
            out.append("two params share a key")
        for q in self.params:
            out += q.problems() if isinstance(q, Param) else [f"params must be Param objects (got {type(q).__name__})"]
        if self._fn is None:
            out.append("no signals function")
        if not 0 <= self.sessions_back <= 3:
            out.append("sessions_back must be 0..3")
        return out

    def spec(self) -> dict:
        return {"id": self.id, "name": self.name, "doc": self.doc, "category": self.category, "file": self._file, "version": self.version, "sha": self.source_sha,
                "anchors": list(self.anchors), "settings": self.settings, "sessions_back": self.sessions_back, "params": [q.spec() for q in self.params]}


def strategy(**kw):
    """Decorator: turns `def signals(ctx, p)` into a registered Strategy. `doc` defaults to the first paragraph of the function's docstring."""
    def wrap(fn):
        if "doc" not in kw:
            kw["doc"] = " ".join((fn.__doc__ or "").strip().split("\n\n")[0].split())
        return Strategy(signals=fn, **kw)
    return wrap
