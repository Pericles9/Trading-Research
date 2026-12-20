"""The strategy library's own notes, kept in user/strategy_library.json (git-ignored, like every other mark of the user's: annotations, bookmarks, saved runs).

    {"version": 1,
     "strategies": {"<strategy id>": {"status": "", "verdict": "", "tags": [], "notes": "", "entries": [{"id", "t", "text"}], "updated": <epoch s>}},
     "runs":       {"<run hash>":    {"note": "", "star": false, "updated": <epoch s>}}}

Notes are keyed by strategy ID, not by source file: editing a strategy does not lose its notes, and a strategy whose file is gone keeps them (the library lists it as not offered).
Every write is atomic (a temporary file replaced into place, serialised by a lock) and the file it replaces is kept as `strategy_library.json.bak`: these are hand-written notes, the one thing here that cannot be recomputed."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid

from .. import config as C

PATH = C.USER_DIR / "strategy_library.json"
STATUSES = ("idea", "testing", "promising", "parked", "rejected")
MAX_NOTES, MAX_ENTRY, MAX_VERDICT, MAX_RUN_NOTE = 100_000, 20_000, 300, 5_000
MAX_ENTRIES, MAX_TAGS = 500, 20
_SID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_RUN = re.compile(r"^[0-9a-f]{6,32}$")
_lock = threading.Lock()


class LibraryError(ValueError):
    """A note or field the library will not store (too long, unknown status, bad id)."""


def _empty() -> dict:
    return {"version": 1, "strategies": {}, "runs": {}}


def _read() -> dict:
    for p in (PATH, PATH.with_name(PATH.name + ".bak")):                  # a damaged file falls back to the previous version rather than to an empty library
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return {"version": 1, "strategies": dict(d.get("strategies") or {}), "runs": dict(d.get("runs") or {})}
        except (OSError, ValueError):
            continue
    return _empty()


def _write(d: dict) -> None:
    C.USER_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_name(f".{PATH.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    if PATH.is_file():
        try:
            os.replace(PATH, PATH.with_name(PATH.name + ".bak"))
        except OSError:
            pass
    os.replace(tmp, PATH)


def _sid(sid: str) -> str:
    if not _SID.match(sid or ""):
        raise LibraryError("bad strategy id")
    return sid


def blank_strategy() -> dict:
    return {"status": "", "verdict": "", "tags": [], "notes": "", "entries": [], "updated": None}


def load() -> dict:
    with _lock:
        return _read()


def get_strategy(sid: str) -> dict:
    return {**blank_strategy(), **(load()["strategies"].get(_sid(sid)) or {})}


def set_strategy(sid: str, fields: dict) -> dict:
    """Update status / verdict / tags / notes (only the fields given). Returns the strategy's record."""
    _sid(sid)
    out = {}
    if "status" in fields:
        st = str(fields["status"] or "")
        if st and st not in STATUSES:
            raise LibraryError(f"status must be one of {', '.join(STATUSES)} (or empty)")
        out["status"] = st
    if "verdict" in fields:
        v = str(fields["verdict"] or "").strip()
        if len(v) > MAX_VERDICT:
            raise LibraryError(f"the one-line verdict is limited to {MAX_VERDICT} characters")
        out["verdict"] = v
    if "tags" in fields:
        raw = fields["tags"]
        tags = [t.strip() for t in (raw.split(",") if isinstance(raw, str) else raw or [])]
        tags = list(dict.fromkeys(t[:30] for t in tags if t))
        if len(tags) > MAX_TAGS:
            raise LibraryError(f"at most {MAX_TAGS} tags")
        out["tags"] = tags
    if "notes" in fields:
        n = str(fields["notes"] or "")
        if len(n) > MAX_NOTES:
            raise LibraryError(f"notes are limited to {MAX_NOTES} characters")
        out["notes"] = n
    with _lock:
        d = _read()
        rec = {**blank_strategy(), **(d["strategies"].get(sid) or {}), **out, "updated": time.time()}
        d["strategies"][sid] = rec
        _write(d)
        return rec


def add_entry(sid: str, text: str) -> dict:
    _sid(sid)
    text = str(text or "").strip()
    if not text:
        raise LibraryError("an empty note is not added")
    if len(text) > MAX_ENTRY:
        raise LibraryError(f"a log entry is limited to {MAX_ENTRY} characters")
    with _lock:
        d = _read()
        rec = {**blank_strategy(), **(d["strategies"].get(sid) or {})}
        if len(rec["entries"]) >= MAX_ENTRIES:
            raise LibraryError(f"at most {MAX_ENTRIES} log entries per strategy: delete old ones first")
        rec["entries"] = [{"id": uuid.uuid4().hex[:12], "t": time.time(), "text": text}, *rec["entries"]]
        rec["updated"] = time.time()
        d["strategies"][sid] = rec
        _write(d)
        return rec


def delete_entry(sid: str, eid: str) -> dict:
    _sid(sid)
    with _lock:
        d = _read()
        rec = {**blank_strategy(), **(d["strategies"].get(sid) or {})}
        n0 = len(rec["entries"])
        rec["entries"] = [e for e in rec["entries"] if e.get("id") != eid]
        if len(rec["entries"]) == n0:
            raise KeyError(eid)
        rec["updated"] = time.time()
        d["strategies"][sid] = rec
        _write(d)
        return rec


def _headline(rs: list[dict]) -> dict | None:
    """The latest run (not the best one: choosing the best of many runs is selection, and its mean is optimistic): the newest dev-tier run with trades, else the newest with trades."""
    main = [r for r in rs if not r.get("single") and r.get("n")]
    dev = [r for r in main if r["tier"] == "dev"]
    r = (dev or main or [None])[0]
    return None if r is None else {k: r.get(k) for k in ("hash", "tier", "n", "n_events", "mean_net_bp", "median_net_bp", "ci_lo", "ci_hi", "ci_clusters", "created", "label")}


def brief(r: dict | None, s=None) -> dict | None:
    """One saved run as the overview shows it: its numbers, what kind of run it was, which parameters differ from the strategy's defaults (`s`, the loaded Strategy, or None), and whether today's file made it."""
    if r is None:
        return None
    defaults = {q.key: q.default for q in s.params} if s else {}
    kind = "control" if r.get("control") else "grid" if r.get("grid") else "sweep" if r.get("sweep") else ""
    return {**{k: r.get(k) for k in ("hash", "tier", "label", "created", "n_events", "n", "n_tickers", "mean_net_bp", "median_net_bp", "ci_lo", "ci_hi", "ci_clusters", "win_share",
                                     "mean_net_cents", "total_pnl_usd", "mean_stack_bp", "control_p_ge", "control_null_mean")},
            "kind": kind, "changed": [[k, v] for k, v in (r.get("params") or {}).items() if k in defaults and v != defaults[k]],
            "current": None if s is None else r.get("sha") == s.source_sha}


def _recent(rs: list[dict], s) -> dict:
    """The newest saved run of a strategy, overall and per tier (single-event chart runs apart): newest, not best, so the table cannot pick a winner out of many tries."""
    main = [r for r in rs if not r.get("single")]
    first = lambda xs: xs[0] if xs else None                                                       # noqa: E731  (store.listing() is newest first)
    return {"any": brief(first(main), s), **{t: brief(first([r for r in main if r["tier"] == t]), s) for t in ("dev", "full", "adhoc")},
            "single": brief(first([r for r in rs if r.get("single")]), s), "last_tried": max((r.get("created") or 0 for r in rs), default=None) or None}


def overview() -> dict:
    """Every strategy (offered, and any whose file is gone but that has runs or notes) with the user's status / verdict / tags, run counts and its newest saved runs per tier.
    Served by /api/backtest/library (the library page) and the agent tool `library` alike."""
    from . import all_strategies, errors, store
    sts, lib, runs = all_strategies(), load(), store.listing()
    by: dict[str, list[dict]] = {}
    for r in runs:
        by.setdefault(r["strategy"], []).append(r)

    def row(sid, name, category, doc, offered, s=None):
        rec = {**blank_strategy(), **(lib["strategies"].get(sid) or {})}
        rs = by.get(sid, [])
        return {"id": sid, "name": name, "category": category, "doc": doc, "offered": offered, "status": rec["status"], "verdict": rec["verdict"], "tags": rec["tags"],
                "has_notes": bool(rec["notes"].strip()), "n_entries": len(rec["entries"]), "updated": rec["updated"], "n_runs": sum(1 for r in rs if not r.get("single")),
                "n_single": sum(1 for r in rs if r.get("single")), "n_starred": sum(1 for r in rs if (lib["runs"].get(r["hash"]) or {}).get("star")), "latest": _headline(rs),
                "recent": _recent(rs, s)}
    items = [row(s.id, s.name, s.category or "Other", s.doc, True, s) for s in sts]
    have = {s.id for s in sts}
    for sid in sorted((set(by) | set(lib["strategies"])) - have):                       # a strategy whose file is gone still has runs and notes
        names = [r.get("strategy_name") for r in by.get(sid, []) if r.get("strategy_name")]
        items.append(row(sid, names[0] if names else sid, "Not offered", "This strategy's file is not loaded now (removed, renamed or failing its self-test); its saved runs and notes are kept.", False))
    return {"strategies": items, "statuses": list(STATUSES), "errors": errors()}


def set_run(rh: str, note: str | None = None, star: bool | None = None) -> dict:
    if not _RUN.match(rh or ""):
        raise LibraryError("bad run hash")
    with _lock:
        d = _read()
        rec = {"note": "", "star": False, **(d["runs"].get(rh) or {})}
        if note is not None:
            note = str(note)
            if len(note) > MAX_RUN_NOTE:
                raise LibraryError(f"a run note is limited to {MAX_RUN_NOTE} characters")
            rec["note"] = note
        if star is not None:
            rec["star"] = bool(star)
        rec["updated"] = time.time()
        if rec["note"] or rec["star"]:
            d["runs"][rh] = rec
        else:
            d["runs"].pop(rh, None)                                 # nothing left to keep
        _write(d)
        return rec
