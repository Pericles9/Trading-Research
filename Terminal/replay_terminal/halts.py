"""Trading-halt detection from the tape alone (the vendor tape carries no halt messages, so a halt is reconstructed from what it leaves behind).

What a halt leaves on a consolidated tape, found by reading ~360 sessions and every reopen print in them (numbers: KNOWN_LIMITS.md, "Halts"):

  1. SILENCE.  No execution from any venue between the pause and the reopen.  A *late report* can still arrive inside the pause (a TRF print of a
     trade executed before it: its participant timestamp is minutes older than its SIP stamp; or condition 32), so silence is measured over TIMELY
     prints only, and prints within a second of the reopen are not allowed to end it (TRF prints stamped at the instant the auction runs).
     A Limit Up-Limit Down pause cannot be shorter than 5 minutes: the shortest silence before any of 399 reopens was 299.86 s.
  2. THE REOPEN CROSS.  The first print after the pause is the primary market's reopening auction: one large print stamped by the listing exchange
     with conditions {18} (+41, usually +9).  399 of 402 such prints in the sample are in regular hours and every one follows a >= 299.8 s silence, so
     code 18 behaves as "re-opening trade".  The vendor dictionary in this repo does not name it (docs/massive_trade_conditions.json is partial):
     this is an empirical reading, corroborated by the silence and the quote channels, not a taken-from-the-glossary fact.  A halt that runs into
     the close ends in the closing cross instead (conditions 8 + 15), which carries no reopen code: those are found by evidence alone.
  3. THE QUOTE TAPE CHANGES STATE.  Limit-up/limit-down is preceded by ~15 s of quotes carrying indicator 7 or 8 (the NBBO on the band; 93% of
     reopen-anchored pauses, 0.75% of other silences).  At the pause the stream either goes empty (NYSE-listed: nothing for the whole pause) or turns
     to non-firm / one-sided quotes (conditions 19, 20, 2) and an all-zero quote (bid = ask = 0, sizes 0); Nasdaq-listed names then print locked
     indicative quotes; at the reopen a burst of quotes follows within 100 ms.  Codes are opaque (D35): they are co-occurrence evidence only.
  4. DURATION.  A pause is 5 minutes and is extended in 5-minute steps: the silences are 300 k + 0..5 s (k = 1, 2, 3...).  Market-wide breakers (15 min)
     and news / regulatory halts have no such length.

The 2025 data carries no condition codes, indicators, exchange ids or participant timestamps at all, so every channel that needs them is simply
absent there and the score rests on silence, empty / locked quotes, quote collapse, the reopen burst and the duration.

Tiers, never one yes/no:
  certain    a reopen cross (code 18) ends a silence of >= 299 s;
  probable   no cross (or none recorded) but the score of the independent channels clears the bar, the stock was trading beforehand, and it is
             regular hours (or the score is overwhelming);
  possible   silence of >= 299 s in regular hours and nothing else: thin trading looks the same.  Reported, never excluded from calculations.

Causality.  `known_ns` is the first moment the halt is knowable from a stream a trader would see: the first pause-state quote when the quote tape
has one, otherwise the reopen itself.  `Halt.visible_at(clock_ns)` gives the part of a halt that exists at a given clock (an unfinished halt runs to the
clock).  `start_ns` is the last timely execution (or the first pause-state quote if there is one): the true trigger can be up to ~15 s later, inside
the limit state.

Display / measurement plumbing: nothing is fitted; every threshold is a named constant below.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

NS = 10**9

# ---------------------------------------------------------------- constants (named, never silently tuned)
LATE_NS = 10 * NS                    # a print stamped by the SIP more than this after the participant says it executed is a late report
REOPEN_CODE = 18                     # trade condition, see the module docstring
NONREGULAR_CODES = (32, 38)          # sold out of sequence / corrected close: never a live execution
EXTENDED_CODES = (12, 13)            # Form T / extended-hours sold out of sequence: normal outside regular hours, a late report of one inside it
STATE_LIMIT_MIN, STATE_PAUSE_COND_MIN = 3, 2   # quotes with a limit-state indicator in the 30 s before / with a pause-state condition inside (chance rate ~0.6-0.9%)
LIMIT_STATE_INDICATORS = (7, 8)
PAUSE_QUOTE_CONDS = (19, 20)         # quote conditions that appear inside Nasdaq-listed pauses and (almost) nowhere else
ONE_SIDED_COND = 2
CLUSTER_NS = 2 * NS                  # reopen prints within this of each other are one reopen (several venues re-open together)
REOPEN_SLACK_NS = NS                 # prints within this of the reopen cannot end the silence before it
MIN_SILENCE_S = 299.0                # shortest silence that can be a 300 s pause (shortest observed before 399 reopens: 299.86 s)
MIN_SILENCE_NS = int(MIN_SILENCE_S * NS)
SHORT_REOPEN_S = 60.0                # a reopen print after a silence shorter than the pause but at least this long is still reported (certain, flagged)
LULD_PAUSE_S = 300.0
DUR_TOL_LO_S, DUR_TOL_HI_S = -0.3, 6.0   # a pause + its auction: silence = 300 k + [-0.3, +6] s
PRE_NS = 30 * NS                     # look-back for the limit-state precursor and the pre-halt quote rate
START_SLACK_NS = NS // 2             # a pause-state quote this long before the last timely print still belongs to it
LIVE_PRINTS_5MIN = 5                 # a probable halt needs this many timely prints in the 5 minutes before the silence
PROBABLE_SCORE, OVERWHELMING_SCORE = 4.0, 6.0
W = {"state": 3.0, "zero": 3.0, "locked": 1.5, "collapse": 2.0, "burst_hi": 2.5, "burst_lo": 1.0, "duration": 1.0}   # ~ ln(likelihood ratio), rounded down


@dataclass(frozen=True)
class Halt:
    start_ns: int                    # the pause begins (first pause-state quote if there is one, else the last timely execution)
    end_ns: int                      # the reopen cross, or the end of the data for an open-ended halt
    known_ns: int                    # the first moment the halt is knowable (see module docstring)
    tier: str                        # "certain" | "probable" | "possible"
    kind: str                        # "luld" | "halt" | "open" (never reopened in the data)
    last_print_ns: int               # last timely execution before the silence
    reopen_ns: int = 0               # the cross print (0 if none recorded)
    score: float = 0.0
    evidence: dict = field(default_factory=dict)

    @property
    def duration_s(self) -> float:
        return (self.end_ns - self.start_ns) / NS

    @property
    def excluded(self) -> bool:
        """Whether calculations drop this interval by default: certain and probable halts yes, bare silences no."""
        return self.tier in ("certain", "probable")

    def visible_at(self, clock_ns: int):
        """(start, end) of this halt as known at `clock_ns` (end = the clock while it is still running), or None if it is not yet knowable."""
        if clock_ns < self.known_ns:
            return None
        return self.start_ns, min(self.end_ns, clock_ns)

    def as_dict(self) -> dict:
        return {"start_ns": self.start_ns, "end_ns": self.end_ns, "known_ns": self.known_ns, "tier": self.tier, "kind": self.kind,
                "duration_s": round(self.duration_s, 3), "last_print_ns": self.last_print_ns, "reopen_ns": self.reopen_ns,
                "score": round(self.score, 2), "evidence": self.evidence}


# ---------------------------------------------------------------- primitives
def _has(mask: np.ndarray, code: int) -> np.ndarray:
    return ((mask >> np.uint64(code)) & np.uint64(1)).astype(bool)


def timely_trades(t: dict, rth: tuple[int, int] | None = None) -> np.ndarray:
    """Boolean per trade: a live execution reported promptly (not a late report, not an out-of-sequence / correction print, and inside regular
    hours not a Form T report of an extended-hours trade)."""
    ts = t["ts"]
    ok = np.ones(ts.size, dtype=bool)
    pts = t.get("pts")
    if pts is not None and pts.size == ok.size:
        ok &= ~((pts > 0) & ((ts - pts) > LATE_NS))
    for c in NONREGULAR_CODES:
        ok &= ~_has(t["cond"], c)
    if rth is not None:
        inside = (ts >= rth[0]) & (ts <= rth[1])
        for c in EXTENDED_CODES:
            ok &= ~(inside & _has(t["cond"], c))
    return ok


def reopen_prints(t: dict) -> np.ndarray:
    """Indices of the first print of each reopen cluster (condition-18 prints within CLUSTER_NS of each other are one reopen)."""
    idx = np.flatnonzero(_has(t["cond"], REOPEN_CODE))
    if idx.size == 0:
        return idx
    return idx[np.concatenate(([True], np.diff(t["ts"][idx]) > CLUSTER_NS))]


def codes_available(t: dict) -> bool:
    """Whether this tape carries trade condition codes at all (the 2025 data does not)."""
    c = t["cond"]
    return bool(c.size) and bool((c != 0).mean() > 0.01)


def quote_evidence(q: dict, a: int, end: int) -> dict:
    """What the quote tape did around a silence that starts at `a` (last timely print) and ends at `end`: counts and the first pause-state stamp."""
    ev = {"nq_pre": 0, "nq_in": 0, "zero": 0, "pause_conds": 0, "one_sided": 0, "limit_state_pre": 0, "locked": 0, "first_pause_ns": 0,
          "burst100": 0}
    ts = q["ts"]
    if ts.size == 0:
        return ev
    i_pre = int(np.searchsorted(ts, a - PRE_NS, "left"))
    i_a = int(np.searchsorted(ts, a - START_SLACK_NS, "left"))
    i_z = int(np.searchsorted(ts, end, "left"))
    ev["nq_pre"] = int(np.searchsorted(ts, a, "right") - i_pre)
    ev["nq_in"] = max(0, i_z - i_a)
    if i_z > i_a:
        sl = slice(i_a, i_z)
        bid, ask, bsz, asz, cond = (q[k][sl] for k in ("bid", "ask", "bsz", "asz", "cond"))
        zero = (bid <= 0) & (ask <= 0) & (bsz == 0) & (asz == 0)
        pc = np.zeros(bid.size, dtype=bool)
        for c in PAUSE_QUOTE_CONDS:
            pc |= _has(cond, c)
        one = _has(cond, ONE_SIDED_COND) & ((bid <= 0) | (ask <= 0))
        ev["zero"], ev["pause_conds"], ev["one_sided"] = int(zero.sum()), int(pc.sum()), int(one.sum())
        ev["locked"] = int(((bid > 0) & (bid == ask)).sum())
        pause = zero | pc
        if pause.any():
            ev["first_pause_ns"] = int(ts[sl][int(np.argmax(pause))])
    j0, j1 = int(np.searchsorted(ts, a - PRE_NS, "left")), int(np.searchsorted(ts, a + NS, "right"))
    if j1 > j0:
        ind = q["ind"][j0:j1]
        ev["limit_state_pre"] = int((_has(ind, LIMIT_STATE_INDICATORS[0]) | _has(ind, LIMIT_STATE_INDICATORS[1])).sum())
    ev["burst100"] = int(np.searchsorted(ts, end + NS // 10, "right") - np.searchsorted(ts, end, "left"))
    return ev


def duration_signature(silence_s: float) -> bool:
    """A silence of 300 k + [-0.3, +6] s for some k >= 1: a pause (and its auction), extended k - 1 times."""
    k = round(silence_s / LULD_PAUSE_S)
    return k >= 1 and DUR_TOL_LO_S <= silence_s - LULD_PAUSE_S * k <= DUR_TOL_HI_S


def score(ev: dict, silence_s: float) -> float:
    """Sum of the independent channels' weights (each ~ ln of its likelihood ratio against ordinary silences; see KNOWN_LIMITS 'Halts')."""
    s = 0.0
    if ev.get("limit_state_pre", 0) >= STATE_LIMIT_MIN or ev.get("pause_conds", 0) >= STATE_PAUSE_COND_MIN:
        s += W["state"]
    if ev.get("zero", 0) > 0:
        s += W["zero"]
    if ev.get("locked", 0) >= 5:
        s += W["locked"]
    exp = ev.get("nq_pre", 0) / (PRE_NS / NS) * silence_s            # quotes expected in the silence at the rate just before it
    if exp >= 50 and ev.get("nq_in", 0) < 0.02 * exp:
        s += W["collapse"]
    b = ev.get("burst100", 0)
    s += W["burst_hi"] if b >= 10 else (W["burst_lo"] if b >= 3 else 0.0)
    if duration_signature(silence_s):
        s += W["duration"]
    return s


def _kind(silence_s: float, ev: dict, open_ended: bool) -> str:
    if open_ended:
        return "open"
    return "luld" if duration_signature(silence_s) and silence_s < 7200 else "halt"


# ---------------------------------------------------------------- the detector
def detect(trades: dict, quotes: dict | None, rth: tuple[int, int] | None, end_ns: int | None = None) -> list[Halt]:
    """Halts of one session. `trades`/`quotes` are the arrays of day_store (ts, price, size, exch, cond, pts / ts, bid, ask, bsz, asz, cond, ind);
    `rth` = (open_ns, close_ns) of the regular session; `end_ns` = where an open-ended halt is cut (default: the last tick)."""
    ts = trades.get("ts") if trades else None
    if ts is None or ts.size < 2:
        return []
    cond = trades["cond"]
    live_mask = timely_trades(trades, rth) & ~_has(cond, REOPEN_CODE)
    lts = ts[live_mask]
    if lts.size < 2:
        return []
    q = quotes if quotes and quotes.get("ts") is not None and quotes["ts"].size else {"ts": np.zeros(0, np.int64)}
    last_tick = int(max(ts[-1], q["ts"][-1] if q["ts"].size else 0))
    end_ns = int(end_ns if end_ns is not None else last_tick)
    R_idx = reopen_prints(trades)
    R_ts = ts[R_idx]
    used_R: set[int] = set()
    halts: list[Halt] = []

    def build(a: int, z: int | None, R: int) -> Halt | None:
        """a: last timely print; z: next timely print (None: none before end_ns); R: the cross stamp (0 if none)."""
        end = R if R else (z if z is not None else end_ns)
        if end <= a:
            return None
        silence_s = (end - a) / NS
        ev = quote_evidence(q, a, end)
        in_rth = rth is not None and a >= rth[0] - NS and end <= rth[1] + 2 * NS
        sc = score(ev, silence_s)
        fp = ev["first_pause_ns"]
        start = max(a, fp) if (fp and a - START_SLACK_NS <= fp < end) else a
        known = fp if (fp and fp < end) else end
        if R:
            tier = "certain"
        else:
            live5 = int(np.searchsorted(lts, a, "right") - np.searchsorted(lts, a - 300 * NS, "left"))
            active = live5 >= LIVE_PRINTS_5MIN
            start_in_rth = rth is not None and rth[0] - NS <= a < rth[1]
            tier = "probable" if (active and start_in_rth and ((in_rth and sc >= PROBABLE_SCORE) or sc >= OVERWHELMING_SCORE)) else "possible"
            if tier == "possible" and not in_rth:
                return None                                                 # a quiet stretch outside regular hours with nothing else to say: not a candidate
        ev["live_before"] = bool(R) or tier == "probable"
        return Halt(int(start), int(end), int(known), tier, _kind((end - start) / NS, ev, z is None and not R), int(a), int(R), float(sc), ev)

    # --- silences between timely prints (and the one after the last print)
    gaps = np.flatnonzero(np.diff(lts) >= MIN_SILENCE_NS)
    spans = [(int(lts[g]), int(lts[g + 1])) for g in gaps]
    if end_ns - int(lts[-1]) >= MIN_SILENCE_NS:
        spans.append((int(lts[-1]), None))
    for a, z in spans:
        hi = (z if z is not None else end_ns) + 2 * NS
        k = int(np.searchsorted(R_ts, a + NS, "left"))
        R = 0
        if k < R_ts.size and R_ts[k] <= hi:
            R = int(R_ts[k])
            used_R.add(k)
        h = build(a, z, R)
        if h is not None:
            halts.append(h)
    # --- reopens whose preceding silence is shorter than a pause (late prints are excluded already): report when it is a real silence
    for k, R in enumerate(R_ts):
        if k in used_R:
            continue
        j = int(np.searchsorted(lts, R - REOPEN_SLACK_NS, "right")) - 1
        if j < 0:
            continue
        a = int(lts[j])
        if (R - a) / NS >= SHORT_REOPEN_S:
            h = build(a, None, int(R))
            if h is not None:
                halts.append(h)
    halts.sort(key=lambda h: h.start_ns)
    return halts
