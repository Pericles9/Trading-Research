"""Which events a batch backtest runs on, and how it is labelled (the tier).

    dev      every event is in the dev sample v3 (config/dev_sample_v3.json, seed 42, 50 events, never reseeded). The cheap place to catch bugs.
    adhoc    an explicit list of at most 50 events that are not all in the dev sample: exploration, labelled as such, not comparable with a dev or full run.
    full     anything bigger, or any event set defined by a filter. No dev run is required first; `ack_frozen` records that the configuration was fixed beforehand (a confirmation run).

A set is resolved against the catalog's visible events: 2025 is sealed (D40) and a filter never reaches it; naming a 2025 event in a list is refused like on every other route.
The events are the catalog's in-scope rows with trades AND quotes ingested (a strategy trades on quotes). `first_seen` marks an event whose ticker has no earlier in-scope event in the catalog: D38's
"first-seen tickers" read, computed from the whole catalog, not from the chosen set, so it does not depend on what else was selected.

`include_dropped: true` in a list or a filter also admits the common-stock and ADR days that `in_scope` leaves out (in practice the most extreme squeeze days: Data-Rules.md), with the same
trades-and-quotes requirement. Off by default, so every earlier set is unchanged; the result says how many it added (`n_dropped_added`), and each such event carries `dropped: True`."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..meta import SEALED_FROM

DEV_PATH = Path(__file__).resolve().parents[3] / "config" / "dev_sample_v3.json"
MAX_ADHOC = 50
MAX_EVENTS = 20000                              # one job may cover every in-scope pre-2025 event (15,621 on 2026-12-07); 2020-22 alone is 7,604
COMMON = ("common", "common_adr")
SEGMENTS = ("premarket", "rth", "post", "none")


class EventSetError(ValueError):
    pass


class Sealed(EventSetError):
    pass


def dev_sample() -> list[dict]:
    d = json.loads(DEV_PATH.read_text(encoding="utf-8"))
    return [{"ticker": e["ticker"], "date": e["date"]} for e in d["events"]]


def events_hash(events: list[tuple[str, str]]) -> str:
    return hashlib.sha256(json.dumps(sorted(events)).encode()).hexdigest()[:12]


def _first_seen(cat) -> dict:
    d = cat.df[cat.df.in_scope & cat.df.date.notna()].sort_values(["date", "momentum_pct"], ascending=[True, False])
    first = d.drop_duplicates("ticker", keep="first")
    return {(t, dt): True for t, dt in zip(first.ticker, first.date)}


def resolve(spec: dict | None, cat, show_sealed: bool = False) -> dict:
    """{kind, tier, events: [{ticker, date, momentum_pct, segment, first_seen}], n_excluded, excluded: {reason: n}, description, hash}. Raises EventSetError (400) or Sealed (403)."""
    spec = spec or {"kind": "dev"}
    kind = str(spec.get("kind") or "dev")
    df = cat.df
    inside = df.in_scope.astype(bool)
    extra = bool(spec.get("include_dropped")) and kind in ("list", "filter")
    if extra:
        inside = inside | df.instrument_class.isin(COMMON)
    ok = df[inside & df.trades_ingested.fillna(False).astype(bool) & df.quotes_ingested.fillna(False).astype(bool)]
    ok = ok.sort_values(["ticker", "date", "in_scope", "momentum_pct"], ascending=[True, True, False, False]).drop_duplicates(["ticker", "date"], keep="first")
    key = {(t, d): i for i, (t, d) in enumerate(zip(ok.ticker, ok.date))}
    excluded: dict[str, int] = {}
    if kind == "dev":
        want = [(e["ticker"], e["date"]) for e in dev_sample()]
        desc = "dev sample v3 (config/dev_sample_v3.json, seed 42, 50 events)"
    elif kind == "list":
        want = []
        for e in spec.get("events") or []:
            tk, _, d = str(e).partition(":")
            tk, d = tk.strip().upper(), d.strip()
            if not tk or not d:
                raise EventSetError(f"event '{e}' must be TICKER:YYYY-MM-DD")
            want.append((tk, d))
        if not want:
            raise EventSetError("the event list is empty")
        desc = f"explicit list of {len(want)} events"
    elif kind == "filter":
        d = ok[ok.date < SEALED_FROM]
        lo, hi = spec.get("date_from") or None, spec.get("date_to") or None
        if lo:
            d = d[d.date >= str(lo)]
        if hi:
            d = d[d.date <= str(hi)]
        if spec.get("min_momentum") not in (None, ""):
            d = d[d.momentum_pct >= float(spec["min_momentum"])]
        if spec.get("max_momentum") not in (None, ""):
            d = d[d.momentum_pct <= float(spec["max_momentum"])]
        seg = [s for s in (spec.get("segments") or []) if s in SEGMENTS]
        if seg:
            d = d[d.tau_session_segment.fillna("none").isin(seg)]
        if spec.get("coverage") not in (None, "", "any"):
            d = d[d.coverage_class == str(spec["coverage"])]
        if spec.get("exclude_eth_dominant"):
            d = d[~d.flag_eth_dominant_t0.fillna(False).astype(bool)]
        want = list(zip(d.ticker, d.date))
        n = spec.get("sample")
        if n not in (None, "", 0) and int(n) < len(want):
            rng = np.random.default_rng(int(spec.get("seed", 42)))
            want = [want[i] for i in sorted(rng.choice(len(want), size=int(n), replace=False))]
        desc = "filter: " + (", ".join(f"{k}={v}" for k, v in spec.items() if k != "kind" and v not in (None, "", [])) or "all in-scope pre-2025 events")
    else:
        raise EventSetError(f"unknown event set kind '{kind}' (dev | list | filter)")
    want = list(dict.fromkeys(want))
    if len(want) > MAX_EVENTS:
        raise EventSetError(f"{len(want)} events is more than the {MAX_EVENTS} one job may run: narrow the filter or sample")
    for tk, d in want:
        if d >= SEALED_FROM and not show_sealed:
            raise Sealed(f"{tk} {d}: 2025 is sealed (D40); enable show_sealed_2025")
    fs = _first_seen(cat)
    rows = ok.set_index(["ticker", "date"])
    events = []
    for tk, d in want:
        if (tk, d) not in key:
            excluded["not in scope, or trades / quotes not ingested"] = excluded.get("not in scope, or trades / quotes not ingested", 0) + 1
            continue
        r = rows.loc[(tk, d)]
        events.append({"ticker": tk, "date": d, "momentum_pct": float(r.momentum_pct), "segment": (r.tau_session_segment if isinstance(r.tau_session_segment, str) else "none"),
                       "first_seen": bool(fs.get((tk, d), False)), **({} if bool(r.in_scope) else {"dropped": True})})
    if not events:
        raise EventSetError("no event in this set can be run (" + (", ".join(f"{v} {k}" for k, v in excluded.items()) or "empty") + ")")
    dev = {(e["ticker"], e["date"]) for e in dev_sample()}
    names = [(e["ticker"], e["date"]) for e in events]
    if all(n in dev for n in names):
        tier = "dev"
    elif kind == "list" and len(names) <= MAX_ADHOC:
        tier = "adhoc"
    else:
        tier = "full"
    return {"kind": kind, "tier": tier, "events": events, "n_excluded": int(sum(excluded.values())), "excluded": excluded, "description": desc, "hash": events_hash(names),
            **({"n_dropped_added": sum(1 for e in events if e.get("dropped"))} if extra else {})}
