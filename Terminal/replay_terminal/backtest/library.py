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
