"""Calling pauses by eye: a seeded random list of the leg study's pauses, opened at the moment each became known, and the human's up / down calls scored.

The list never carries how a pause ended; the answer comes back only in reply to a call. One call per pause, kept as made (user/pause_calls.json). A call made
with the clock past the pause's end has already seen the answer: it is stored, marked late, and not scored. The list is random (config/leg_orders.json seed), one
pause per event-day, only pauses that did break up or down and had enough messages to look at."""
from __future__ import annotations

import json
import os
import threading
import time

from . import config as C

LIST = C.REPO / "results" / "databento_mbo" / "leg_orders" / "pauses.json"
HIDDEN = ("exit", "t_end")


def wilson(k: int, n: int, z: float = 1.96):
    if not n:
        return None
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / d
    return [c - h, c + h]


class PauseCalls:
    def __init__(self, list_path=None, calls_path=None):
        self.list_path = list_path or LIST; self.calls_path = calls_path or C.USER_DIR / "pause_calls.json"; self._lock = threading.Lock()

    def _list(self) -> dict:
        return json.loads(self.list_path.read_text(encoding="utf-8")) if self.list_path.is_file() else {"pauses": [], "note": "The leg study has not been run in this checkout."}

    def _calls(self) -> dict:
        return json.loads(self.calls_path.read_text(encoding="utf-8")) if self.calls_path.is_file() else {}

    def listing(self, blocked=lambda d: False) -> dict:
        d, calls = self._list(), self._calls()
        rows = []
        for p in d["pauses"]:
            if blocked(p["date"]):
                continue
            c = calls.get(p["id"])
            rows.append({**{k: v for k, v in p.items() if k not in HIDDEN}, "call": c and {**c, "exit": p["exit"], "t_end": p["t_end"]}})
        return {"pauses": rows, "note": d.get("note", ""), "score": self.score(d, calls)}

    def score(self, d, calls) -> dict:
        ex = {p["id"]: p["exit"] for p in d["pauses"]}
        v = [(c["call"], ex[i]) for i, c in calls.items() if i in ex and not c["late"]]
        n = len(v); k = sum(a == b for a, b in v); up = sum(b == "up" for _, b in v)
        grp = {a: {"n": sum(x == a for x, _ in v), "broke_up": sum(x == a and b == "up" for x, b in v)} for a in ("up", "down")}
        return {"n": n, "right": k, "ci": wilson(k, n), "always_one_way": max(up, n - up) / n if n else None, "by_call": grp, "late": sum(c["late"] for i, c in calls.items() if i in ex)}

    def call(self, pid: str, call: str, clock_ms: float) -> dict:
        if call not in ("up", "down"):
            raise ValueError("call is up or down")
        with self._lock:
            d = self._list(); p = next((x for x in d["pauses"] if x["id"] == pid), None)
            if p is None:
                raise KeyError(pid)
            calls = self._calls()
            if pid not in calls:                                   # the first call stands
                calls[pid] = {"call": call, "clock_ms": float(clock_ms), "late": bool(clock_ms >= p["t_end"]), "at": time.time()}
                self.calls_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.calls_path.with_suffix(".tmp"); tmp.write_text(json.dumps(calls, indent=1), encoding="utf-8"); os.replace(tmp, self.calls_path)
            return {"call": {**calls[pid], "exit": p["exit"], "t_end": p["t_end"]}, "score": self.score(d, calls)}
