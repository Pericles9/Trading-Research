"""The findings library: what was looked at, on which data, what was found, and what has not been tried. One JSON file per finding in `Terminal/replay_terminal/findings/`.

This replaces the numbered-decision register for everything new (Cooper, 2026-12-19: nothing is closed; keep every finding and observation in one line of record, and try new approaches freely).
It is TRACKED in git (unlike user/strategy_library.json, which is the user's private, git-ignored notebook) and is one file per finding so two sessions never edit the same file:
a new finding is a new file, an amendment appends to that file's `updates` list. Nothing here deletes a finding; a wrong or old one is amended or marked `superseded`, the history stays.

    {"id": "2026-12-18-short-slug", "date": "2026-12-18", "title": "...", "kind": "study", "status": "not_supported_here",
     "looked_at": "...", "data": "...", "found": "...", "not_tried": "...", "evidence": ["repo/path", "run:<hash>"], "strategies": ["strategy_id"], "tags": [],
     "author": "agent" | "human", "created": <epoch s>, "updated": <epoch s>, "updates": [{"t": <epoch s>, "author": "...", "text": "...", "status": "..."}]}

`status` words: supported; not_supported_here (the tested approach did not show an effect that survives costs and controls on THIS data; it says nothing about other approaches, data or years);
inconclusive; observation (described, not tested); superseded (a later finding replaces it: say which in the update text)."""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import threading
import time

from .. import config as C

DIR = C.APP_DIR / "findings"
STATUSES = ("supported", "not_supported_here", "inconclusive", "observation", "superseded")
KINDS = ("study", "observation", "strategy_run", "panel", "data", "other")
MAX_TITLE, MAX_FIELD, MAX_UPDATE, MAX_LIST, MAX_UPDATES = 160, 8_000, 4_000, 40, 400
_ID = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]{2,70}$")
_SID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_lock = threading.Lock()


class FindingError(ValueError):
    """A finding or amendment the library will not store (bad id, unknown status, too long, empty)."""


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:60].strip("-")
    return s if len(s) >= 3 else "finding"


def _path(fid: str):
    if not _ID.match(fid or ""):
        raise FindingError("a finding id looks like 2026-12-18-short-slug")
    return DIR / f"{fid}.json"


def _text(name: str, v, limit: int = MAX_FIELD) -> str:
    v = "" if v is None else str(v).strip()
    if len(v) > limit:
        raise FindingError(f"{name} is limited to {limit} characters")
    return v


def _items(name: str, v, pattern=None, cap: int = 200) -> list[str]:
    raw = v.split(",") if isinstance(v, str) else (v or [])
    out = list(dict.fromkeys(str(x).strip()[:cap] for x in raw if str(x).strip()))
    if len(out) > MAX_LIST:
        raise FindingError(f"at most {MAX_LIST} {name}")
    if pattern is not None and not all(pattern.match(x) for x in out):
        raise FindingError(f"{name} must be strategy ids (lower_snake_case)")
    return out


def _write(rec: dict, *, new: bool) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    p = _path(rec["id"])
    if new and p.exists():
        raise FindingError(f"finding '{rec['id']}' exists: amend it (give id and a note) instead of writing it again")
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def get(fid: str) -> dict:
    p = _path(fid)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FindingError(f"no finding '{fid}'") from None


def all_findings() -> list[dict]:
    out = []
    for p in sorted(DIR.glob("*.json")) if DIR.is_dir() else []:
        if p.name.startswith("."):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and _ID.match(str(d.get("id", ""))):
                out.append(d)
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda d: (d.get("date", ""), d.get("created", 0)), reverse=True)        # newest first, never best first


def row(d: dict, snippet: int = 280) -> dict:
    f = str(d.get("found", ""))
    return {"id": d["id"], "date": d.get("date"), "title": d.get("title"), "kind": d.get("kind"), "status": d.get("status"), "tags": d.get("tags", []), "strategies": d.get("strategies", []),
            "found": f if len(f) <= snippet else f[:snippet].rstrip() + "…", "n_updates": len(d.get("updates") or []), "updated": d.get("updated"), "author": d.get("author")}


def search(query: str = "", status: str = "", tag: str = "", limit: int = 50) -> list[dict]:
    words = [w for w in str(query or "").lower().split() if w]
    out = []
    for d in all_findings():
        if status and d.get("status") != status:
            continue
        if tag and tag not in (d.get("tags") or []):
            continue
        hay = " ".join([d["id"], str(d.get("title", "")), str(d.get("looked_at", "")), str(d.get("data", "")), str(d.get("found", "")), str(d.get("not_tried", "")),
                        " ".join(d.get("tags") or []), " ".join(d.get("strategies") or []), " ".join(u.get("text", "") for u in d.get("updates") or [])]).lower()
        if all(w in hay for w in words):
            out.append(d)
    return out[: max(1, min(int(limit or 50), 500))]


def record(*, title: str, looked_at: str, found: str, status: str, kind: str = "study", data: str = "", not_tried: str = "", evidence=None, strategies=None, tags=None,
           author: str = "agent", fid: str | None = None, date: str | None = None) -> dict:
    """Create a finding (a new file). It refuses an id that exists: amend() adds to an existing one."""
    title = _text("title", title, MAX_TITLE)
    if not title or not _text("looked_at", looked_at) or not _text("found", found):
        raise FindingError("a finding needs a title, what was looked at, and what was found")
    if status not in STATUSES:
        raise FindingError(f"status must be one of {', '.join(STATUSES)}")
    if kind not in KINDS:
        raise FindingError(f"kind must be one of {', '.join(KINDS)}")
    day = date or _dt.date.today().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day):
        raise FindingError("date is YYYY-MM-DD")
    fid = fid or f"{day}-{_slug(title)}"
    now = time.time()
    rec = {"id": fid, "date": day, "title": title, "kind": kind, "status": status, "looked_at": _text("looked_at", looked_at), "data": _text("data", data),
           "found": _text("found", found), "not_tried": _text("not_tried", not_tried), "evidence": _items("evidence", evidence, cap=300),
           "strategies": _items("strategies", strategies, _SID), "tags": _items("tags", tags, cap=30), "author": "human" if author == "human" else "agent",
           "created": now, "updated": now, "updates": []}
    with _lock:
        _write(rec, new=True)
    return rec


def amend(fid: str, *, text: str, status: str | None = None, evidence=None, not_tried: str = "", author: str = "agent") -> dict:
    """Add a dated update to a finding: what changed or was learned, optionally a new status, extra evidence paths, and more things not yet tried. History is kept; nothing is rewritten."""
    text = _text("note", text, MAX_UPDATE)
    if not text:
        raise FindingError("an amendment needs a note saying what changed")
    if status is not None and status not in STATUSES:
        raise FindingError(f"status must be one of {', '.join(STATUSES)}")
    with _lock:
        d = get(fid)
        if len(d.get("updates") or []) >= MAX_UPDATES:
            raise FindingError(f"at most {MAX_UPDATES} updates on one finding")
        now = time.time()
        u = {"t": now, "author": "human" if author == "human" else "agent", "text": text}
        if status and status != d.get("status"):
            u["status"] = status
            u["was"] = d.get("status")
            d["status"] = status
        more = _items("evidence", evidence, cap=300)
        if more:
            d["evidence"] = list(dict.fromkeys([*(d.get("evidence") or []), *more]))[:MAX_LIST]
            u["evidence_added"] = more
        nt = _text("not_tried", not_tried)
        if nt:
            d["not_tried"] = (str(d.get("not_tried", "")).rstrip() + "\n" + nt).strip()[:MAX_FIELD]
        d["updates"] = [*(d.get("updates") or []), u]
        d["updated"] = now
        _write(d, new=False)
    return d
