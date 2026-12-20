"""Background tasks of an agent session that are not backtest jobs: dataset builds and model fits. Each runs in a thread of the serving process (a dataset build fans out to worker
processes itself); progress is polled with task_status, like a backtest job with job_status. Tasks live in the process that started them; what they write (datasets, fits) outlives it."""
from __future__ import annotations

import itertools
import threading
import time
import traceback


class Task:
    def __init__(self, tid: str, kind: str, label: str):
        self.id, self.kind, self.label = tid, kind, label
        self.status, self.message, self.result = "queued", "", None
        self.n_done = self.n_total = self.n_err = 0
        self.created, self.started, self.finished = time.time(), None, None
        self.cancel = threading.Event()
        self.error_data: dict = {}

    def progress(self, done, total, err=0):
        self.n_done, self.n_total, self.n_err = int(done), int(total), int(err)

    def public(self) -> dict:
        el = (self.finished or time.time()) - self.started if self.started else 0.0
        eta = el / self.n_done * (self.n_total - self.n_done) if self.status == "running" and self.n_done and self.n_total else None
        return {"id": self.id, "kind": self.kind, "label": self.label, "status": self.status, "message": self.message, "n_done": self.n_done, "n_total": self.n_total, "n_err": self.n_err,
                "elapsed_s": el, "eta_s": eta, "result": self.result if self.status == "done" else None, "error": self.error_data or None}


class Tasks:
    def __init__(self):
        self.tasks: dict[str, Task] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._one = threading.Lock()                                  # one task at a time: a dataset build already uses every worker it asked for

    def start(self, kind: str, label: str, fn) -> Task:
        """fn(task) -> result (JSON-able). Raised exceptions end the task as an error with their message."""
        t = Task(f"t{next(self._ids)}", kind, label)
        with self._lock:
            self.tasks[t.id] = t
            while len(self.tasks) > 40:
                old = next((k for k, v in self.tasks.items() if v.status in ("done", "error", "cancelled")), None)
                if old is None:
                    break
                del self.tasks[old]

        def run():
            with self._one:
                if t.cancel.is_set():
                    t.status, t.finished = "cancelled", time.time()
                    return
                t.status, t.started = "running", time.time()
                try:
                    t.result = fn(t)
                    t.status = "cancelled" if t.cancel.is_set() else "done"
                except Exception as e:                                # noqa: BLE001
                    t.status = "cancelled" if t.cancel.is_set() else "error"
                    t.message = f"{type(e).__name__}: {e}" if type(e).__name__ not in ("ModelError", "ToolError") else str(e)
                    t.error_data = getattr(e, "data", {}) or {}
                    if type(e).__name__ not in ("ModelError", "ToolError"):
                        t.error_data = {**t.error_data, "traceback": traceback.format_exc(limit=6)}
                finally:
                    t.finished = time.time()
        threading.Thread(target=run, daemon=True, name=f"agent-{kind}").start()
        return t

    def get(self, tid: str) -> Task | None:
        return self.tasks.get(tid)

    def listing(self) -> list[dict]:
        return [t.public() for t in sorted(self.tasks.values(), key=lambda t: t.created, reverse=True)]
