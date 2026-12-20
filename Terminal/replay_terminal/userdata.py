"""The user's own marks: chart annotations and bookmarks, stored as plain JSON under user/ (git-ignored, never the dataset).

annotations.json : {"TICKER|YYYY-MM-DD": [ {id, kind, t_ms, price, text, color, created} ]}   kind: note | hline | vline
bookmarks.json   : [ {id, ticker, date, t_ms, label, note, created} ]

`t_ms` is the chart axis (ms since 04:00 ET of the event day; other sessions of the multi-day axis sit at multiples of 16 h).
Writes are atomic (temp file + replace) and serialised by a lock."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid

from . import config as C

_LOCK = threading.Lock()
ANN_PATH = C.USER_DIR / "annotations.json"
BM_PATH = C.USER_DIR / "bookmarks.json"
KINDS = ("note", "hline", "vline")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_TK = re.compile(r"^[A-Za-z0-9.\-]{1,12}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write(path, data) -> None:
    C.USER_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _num(x, name, lo=-1e12, hi=1e12):
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number")
    if not (lo <= v <= hi) or v != v:
        raise ValueError(f"{name} out of range")
    return v


def _key(ticker: str, date: str) -> str:
    if not _TK.match(ticker or "") or not _DATE.match(date or ""):
        raise ValueError("bad ticker or date")
    return f"{ticker.upper()}|{date}"


# ---------------------------------------------------------------- annotations
def list_annotations(ticker: str, date: str) -> list[dict]:
    with _LOCK:
        return list(_read(ANN_PATH, {}).get(_key(ticker, date), []))


def add_annotation(ticker: str, date: str, body: dict) -> dict:
    kind = body.get("kind")
    if kind not in KINDS:
        raise ValueError("kind must be note, hline or vline")
    a = {"id": uuid.uuid4().hex[:12], "kind": kind, "t_ms": _num(body.get("t_ms"), "t_ms"),
         "price": None if body.get("price") is None else _num(body.get("price"), "price", 0, 1e9),
         "text": str(body.get("text") or "")[:500], "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if kind in ("note", "hline") and a["price"] is None:
        raise ValueError(f"{kind} needs a price")
    c = body.get("color") or "#e0a526"
    a["color"] = c if _COLOR.match(c) else "#e0a526"
    k = _key(ticker, date)
    with _LOCK:
        d = _read(ANN_PATH, {})
        d.setdefault(k, []).append(a)
        _write(ANN_PATH, d)
    return a


def update_annotation(ticker: str, date: str, ann_id: str, body: dict) -> dict | None:
    k = _key(ticker, date)
    with _LOCK:
        d = _read(ANN_PATH, {})
        for a in d.get(k, []):
            if a["id"] == ann_id:
                if "text" in body:
                    a["text"] = str(body["text"] or "")[:500]
                if "color" in body and _COLOR.match(body["color"] or ""):
                    a["color"] = body["color"]
                _write(ANN_PATH, d)
                return a
    return None


def delete_annotation(ticker: str, date: str, ann_id: str) -> bool:
    k = _key(ticker, date)
    with _LOCK:
        d = _read(ANN_PATH, {})
        before = len(d.get(k, []))
        d[k] = [a for a in d.get(k, []) if a["id"] != ann_id]
        if not d[k]:
            d.pop(k, None)
        _write(ANN_PATH, d)
        return len(d.get(k, [])) < before


# ---------------------------------------------------------------- bookmarks
def list_bookmarks() -> list[dict]:
    with _LOCK:
        return list(_read(BM_PATH, []))


def add_bookmark(body: dict) -> dict:
    _key(body.get("ticker"), body.get("date"))
    b = {"id": uuid.uuid4().hex[:12], "ticker": body["ticker"].upper(), "date": body["date"], "t_ms": _num(body.get("t_ms"), "t_ms"),
         "label": str(body.get("label") or "")[:120], "note": str(body.get("note") or "")[:1000], "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with _LOCK:
        d = _read(BM_PATH, [])
        d.append(b)
        _write(BM_PATH, d)
    return b


def update_bookmark(bm_id: str, body: dict) -> dict | None:
    with _LOCK:
        d = _read(BM_PATH, [])
        for b in d:
            if b["id"] == bm_id:
                for f, n in (("label", 120), ("note", 1000)):
                    if f in body:
                        b[f] = str(body[f] or "")[:n]
                _write(BM_PATH, d)
                return b
    return None


def delete_bookmark(bm_id: str) -> bool:
    with _LOCK:
        d = _read(BM_PATH, [])
        n = [b for b in d if b["id"] != bm_id]
        _write(BM_PATH, n)
        return len(n) < len(d)
