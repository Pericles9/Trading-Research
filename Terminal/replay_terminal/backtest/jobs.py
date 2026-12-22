"""Batch backtests: one strategy, one configuration, many events. Jobs run one at a time in a coordinator thread of the server; the events of a job run in a pool of worker processes (each
holds its own Loader, i.e. its own day cache: the GIL would serialise threads on these loops) or, with workers=0, in this process (tests, low memory).

A job is identified by its run hash (store.py). Asking for a run that is already saved returns it without running. Progress is polled (`Job.public()`); cancel stops handing out events and ends the
job as `cancelled`, with nothing saved (a partial run would read as a complete one). A strategy error on one event is recorded against that event and the job goes on; if EVERY event failed the job is an error.

Workers do not re-run the load-time self-tests (the server did, before accepting the job); they check that the strategy file they load has the source sha the job was hashed with, so a file edited mid-job
fails loudly instead of mixing two versions in one run."""
from __future__ import annotations

import concurrent.futures as cf
import itertools
import os
import threading
import time
import traceback
from dataclasses import asdict

import pandas as pd
from concurrent.futures.process import BrokenProcessPool

from . import events as EV, metrics, store
from . import moon_md_sessions as _MS
from .engine import ENGINE_VERSION, Settings, cost_stack

_L = None                                                          # the worker process's Loader
_L_halts = None                                                    # the skip-halts setting it was built with


class JobError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


def _init_worker() -> None:
    global _L, _L_halts
    if os.environ.get("RT_STDOUT_TO_STDERR") == "1":               # the agent's MCP server speaks its protocol on stdout: a worker it starts inherits that pipe and must print elsewhere
        import sys
        sys.stdout = sys.stderr
    from .. import indicators as IND
    from .. import backtest as B
    IND.SELFTEST = False
    B.SELFTEST = False
    from ..plotting.load import Loader
    _L = Loader()
    _L_halts = None


def _loader(exclude_halts):
    """The worker's Loader, rebuilt when a job asks for the other skip-halts setting (it decides whether the engine knows the halts at all)."""
    global _L, _L_halts
    if exclude_halts is not None and exclude_halts != _L_halts:
        from ..plotting.load import Loader
        _L, _L_halts = Loader(bool(exclude_halts)), exclude_halts
    return _L


def strategy_deps(strat) -> tuple[str, dict]:
    """(hash, {indicator id: version}) of the indicators, composites and models a strategy file names (indicators.deps_hash)."""
    from .. import backtest as B
    from .. import indicators as IND
    try:
        text = (B.DIR / f"{strat._file}.py").read_text(encoding="utf-8") if strat._file else ""
    except OSError:
        text = ""
    return IND.deps_hash(text)


def strategy_reads(deps: dict) -> list[str]:
    """What the named indicators read besides this name's own tape: 'market' (the other names of the day, selection-conditioned: _market.py) and 'model' (walk-forward fits)."""
    from .. import indicators as IND
    out = set()
    for i in deps:
        ind = IND.get(i)
        out |= set(getattr(ind, "reads", None) or ())
    return sorted(out)


def _do(strat, src, context, params, settings: Settings, meta: dict, control: dict | None = None) -> dict:
    from .runner import run_event
    r = run_event(src, strat, params, settings, context=context, clock_ms=None, meta=meta, control=control)
    return {"ok": True, "error": None, "trades": r["trades"], "diag": r["diag"], "n_grid": r["n_grid"], "compute_ms": r["compute_ms"], "control": r.get("control")}


def _fail(e: Exception, ms: float) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    mine = [f for f in tb if "strategies" in f.filename.replace("\\", "/")]
    at = f" (at {mine[-1].filename.replace(chr(92), '/').split('/')[-1]}:{mine[-1].lineno})" if mine else ""
    return {"ok": False, "error": f"{type(e).__name__}: {e}{at}", "trades": [], "diag": {}, "n_grid": 0, "compute_ms": ms, "control": None}


def _run_in_worker(task: dict) -> dict:
    t0 = time.perf_counter()
    try:
        from .. import backtest as B
        strat = B.get(task["strategy"])
        if strat is None:
            raise RuntimeError(f"strategy '{task['strategy']}' is not available in the worker")
        if strat.source_sha != task["sha"]:
            raise RuntimeError(f"strategy source changed during the job (job {task['sha']}, file now {strat.source_sha})")
        if task.get("deps_hash") and strategy_deps(strat)[0] != task["deps_hash"]:
            raise RuntimeError("an indicator, composite or model the strategy uses changed during the job (its version no longer matches the job's)")
        st = Settings.from_dict(task["settings"])
        if _MS.uses(st):                                            # a later session / an overnight hold (moon_md_sessions); unused, nothing below changes
            r = _MS.run(_loader(task.get("exclude_halts")).app, strat, task["ticker"], task["date"], task["params"], st, {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
            return {"ok": True, "error": None, "trades": r["trades"], "diag": r["diag"], "n_grid": r["n_grid"], "compute_ms": r["compute_ms"], "control": r.get("control")}
        src, ctx = _loader(task.get("exclude_halts")).source(task["ticker"], task["date"], strat.sessions_back)
        return _do(strat, src, ctx, task["params"], Settings.from_dict(task["settings"]), {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
    except Exception as e:                                          # noqa: BLE001  (a strategy may raise anything; the job goes on)
        return _fail(e, (time.perf_counter() - t0) * 1000.0)


class Job:
    def __init__(self, jid: str, rh: str, config: dict, events: list[dict], strat_id: str, workers: int):
        self.id, self.run_hash, self.config, self.events, self.strat_id, self.workers = jid, rh, config, events, strat_id, workers
        self.status, self.message = "queued", ""
        self.n_done = self.n_err = self.n_trades = 0
        self.created, self.started, self.finished = time.time(), None, None
        self.cancel = threading.Event()
        self.results: list[dict | None] = [None] * len(events)
        self.reused = False
        self.force = False
        self.resumed = 0                                            # events taken from the checkpoints of an earlier interrupted run of this exact configuration

    def public(self) -> dict:
        el = (self.finished or time.time()) - self.started if self.started else 0.0
        eta = None
        if self.status == "running" and self.n_done:
            eta = el / self.n_done * (len(self.events) - self.n_done)
        return {"id": self.id, "run_hash": self.run_hash, "status": self.status, "message": self.message, "n_total": len(self.events), "n_done": self.n_done, "n_err": self.n_err,
                "n_trades": self.n_trades, "elapsed_s": el, "eta_s": eta, "tier": self.config.get("tier"), "strategy": self.config.get("strategy"), "workers": self.workers,
                "reused": self.reused, "resumed": self.resumed, "errors": [{"ticker": e["ticker"], "date": e["date"], "error": r["error"]} for e, r in zip(self.events, self.results) if r and not r["ok"]][:20]}


class Jobs:
    """The job registry of one server. `A` is the server's App (used for in-process runs and its catalog)."""

    def __init__(self, A):
        self.A = A
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()
        self.queue: list[Job] = []
        self._ids = itertools.count(1)
        self._thread: threading.Thread | None = None
        self._pool: cf.ProcessPoolExecutor | None = None
        self._pool_n = 0
        self.wake = threading.Event()

    # ------------------------------------------------------------------ starting
    def start(self, strat, params: dict, settings: Settings, event_spec: dict | None, ack_frozen: bool = False, workers: int | None = None, label: str = "", force: bool = False,
              control_reps: int = 0, sweep: dict | None = None, grid: dict | None = None) -> Job:
        return self.launch(self.prepare(strat, params, settings, event_spec, ack_frozen, workers, label, control_reps, sweep, grid), force)

    def prepare(self, strat, params: dict, settings: Settings, event_spec: dict | None, ack_frozen: bool = False, workers: int | None = None, label: str = "", control_reps: int = 0,
                sweep: dict | None = None, grid: dict | None = None) -> dict:
        """Everything that can refuse a run (sealed dates, an empty or oversized event set, the full-tier gate, a bad control) and the run's name, without queuing anything: {cfg, events, run_hash}.
        A sweep prepares every point first, so it starts all of them or none."""
        show_sealed = bool(self.A.settings.get("show_sealed_2025"))
        try:
            es = EV.resolve(event_spec, self.A.catalog, show_sealed)
        except EV.Sealed as e:
            raise JobError(403, "sealed", str(e))
        except (EV.EventSetError, ValueError, TypeError) as e:
            raise JobError(400, "bad_events", str(e))
        p = strat.resolve(params)
        st = settings.resolved()
        halts = bool(self.A.settings.get("exclude_halts"))                   # the engine knows the halts only when this is on (indicator_source): it changes the trades, so it is part of the configuration
        dh, deps = strategy_deps(strat)                                      # the versions of the indicators / composites / models it names: an edited indicator is a new configuration
        chash = store.config_hash(strat.id, strat.source_sha, p, {**st.hash_dict(), "exclude_halts": halts}, ENGINE_VERSION, dh)
        ctl = {"reps": int(control_reps), "seed": 0} if control_reps and int(control_reps) > 0 else None
        if ctl and not 10 <= ctl["reps"] <= 1000:
            raise JobError(400, "bad_control", "the random-entry control takes between 10 and 1000 replicates")
        rh = store.run_hash(chash, es["hash"], ctl)
        if es["tier"] == "full":
            if not store.has_dev_run(chash):
                raise JobError(409, "full_tier_needs_dev_run", "A full-tier run needs a finished dev-sample run of this exact configuration first (same strategy source, parameters and settings): "
                                                                "all development runs on the dev sample (CLAUDE.md two-tier execution). Run it on the dev sample and review it.")
            if not ack_frozen:
                raise JobError(409, "full_tier_needs_freeze", "A full-tier run needs the configuration frozen (and committed): tick 'config is frozen' to confirm.")
        n_w = self._workers(workers)
        cfg = {"schema": store.SCHEMA, "run_hash": rh, "config_hash": chash, "events_hash": es["hash"], "strategy": strat.id, "strategy_name": strat.name, "sha": strat.source_sha,
               "params": p, "settings": asdict(st), "engine": ENGINE_VERSION, "tier": es["tier"], "events_kind": es["kind"], "events_desc": es["description"], "n_events": len(es["events"]),
               "n_excluded": es["n_excluded"], "excluded": es["excluded"], "events": es["events"], "label": label, "cost_stack": cost_stack(), "ack_frozen": bool(ack_frozen), "workers": n_w, "control": ctl, "sweep": sweep, "grid": grid, "exclude_halts": halts,
               "deps_hash": dh, "deps": deps, "reads": strategy_reads(deps)}
        return {"cfg": cfg, "events": es["events"], "run_hash": rh, "strat_id": strat.id, "workers": n_w}

    def launch(self, pl: dict, force: bool = False) -> Job:
        cfg, rh = pl["cfg"], pl["run_hash"]
        with self.lock:
            for j in self.jobs.values():                           # the same run already queued or running: share it
                if j.run_hash == rh and j.status in ("queued", "running") and not force:
                    return j
            job = Job(f"j{next(self._ids)}", rh, cfg, pl["events"], pl["strat_id"], pl["workers"])
            job.force = bool(force)
            self.jobs[job.id] = job
            while len(self.jobs) > 40:
                old = next((k for k, v in self.jobs.items() if v.status in ("done", "error", "cancelled")), None)
                if old is None:
                    break
                del self.jobs[old]
            if store.exists(rh) and not force:
                job.status, job.reused, job.started, job.finished = "done", True, time.time(), time.time()
                job.n_done = len(job.events)
                job.message = "this exact run was already saved"
                return job
            self.queue.append(job)
        self._ensure_thread()
        self.wake.set()
        return job

    def _workers(self, w) -> int:
        cpu = os.cpu_count() or 2
        dflt = max(1, min(4, cpu - 2))
        try:
            return int(min(max(0, int(dflt if w in (None, "") else w)), 8))
        except (TypeError, ValueError):
            return dflt

    def get(self, jid: str) -> Job | None:
        return self.jobs.get(jid)

    def cancel(self, jid: str) -> Job | None:
        j = self.jobs.get(jid)
        if j and j.status in ("queued", "running"):
            j.cancel.set()
            if j.status == "queued":
                with self.lock:
                    if j in self.queue:
                        self.queue.remove(j)
                j.status, j.finished, j.message = "cancelled", time.time(), "cancelled before it started"
        return j

    def listing(self) -> list[dict]:
        return [j.public() for j in sorted(self.jobs.values(), key=lambda j: j.created, reverse=True)]

    # ------------------------------------------------------------------ one event from the chart
    def single_prepare(self, strat, params: dict, settings: Settings, ticker: str, date: str) -> dict | None:
        """The plan of a one-event run named like any other run (an ad-hoc list of one event), or None when the event is not in the catalog (then the run is shown but cannot be filed as a run)."""
        try:
            pl = self.prepare(strat, params, settings, {"kind": "list", "events": [f"{ticker}:{date}"]}, workers=0, label="chart run")
        except Exception:                                           # noqa: BLE001  (not in the catalog, sealed, ...: no saved run, the chart run itself still works)
            return None
        pl["cfg"]["single"] = True
        return pl

    def single_save(self, pl: dict, res: dict, compute_s: float) -> None:
        """File a one-event run as a normal saved run: it opens on the results page, appears in the strategy library and is never recomputed."""
        now = time.time()
        build_and_save(pl["run_hash"], pl["cfg"], pl["events"], [{"ok": True, "error": None, "trades": res["trades"], "diag": res["diag"], "n_grid": res["n_grid"],
                                                                 "compute_ms": res["compute_ms"], "control": None}], now - compute_s, now)

    # ------------------------------------------------------------------ running
    def _ensure_thread(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True, name="backtest-jobs")
            self._thread.start()

    def _loop(self) -> None:
        while True:
            with self.lock:
                job = self.queue.pop(0) if self.queue else None
            if job is None:
                if not self.wake.wait(timeout=60):
                    if self._pool is not None and not self.queue:        # idle: give the worker memory back
                        self._pool.shutdown(wait=False, cancel_futures=True)
                        self._pool = None
                self.wake.clear()
                continue
            if job.cancel.is_set():
                continue
            try:
                self._run(job)
            except Exception as e:                                  # noqa: BLE001  (a bug in the runner must not kill the queue)
                job.status, job.message, job.finished = "error", f"{type(e).__name__}: {e}", time.time()
                traceback.print_exc()

    def _tasks(self, job: Job) -> list[dict]:
        c = job.config
        return [{"strategy": c["strategy"], "sha": c["sha"], "params": c["params"], "settings": c["settings"], "ticker": e["ticker"], "date": e["date"], "control": c.get("control"), "exclude_halts": c.get("exclude_halts"),
                 "deps_hash": c.get("deps_hash")} for e in job.events]

    def _run_local(self, task: dict) -> dict:
        from . import get
        t0 = time.perf_counter()
        try:
            strat = get(task["strategy"])
            if strat is None or strat.source_sha != task["sha"]:
                raise RuntimeError("strategy changed or was removed during the job")
            from ..indicators._feed import DAY_MS
            A = self.A
            st = Settings.from_dict(task["settings"])
            if _MS.uses(st):
                r = _MS.run(A, strat, task["ticker"], task["date"], task["params"], st, {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
                return {"ok": True, "error": None, "trades": r["trades"], "diag": r["diag"], "n_grid": r["n_grid"], "compute_ms": r["compute_ms"], "control": r.get("control")}
            lay = A.multi.layout(task["ticker"], task["date"])
            src = A.indicator_source(lay, 0.0, DAY_MS, strat.sessions_back, ())
            return _do(strat, src, A.event_context(task["ticker"], task["date"]), task["params"], Settings.from_dict(task["settings"]), {"ticker": task["ticker"], "date": task["date"]}, task.get("control"))
        except Exception as e:                                      # noqa: BLE001
            return _fail(e, (time.perf_counter() - t0) * 1000.0)

    def _get_pool(self, n: int) -> cf.ProcessPoolExecutor:
        if self._pool is not None and self._pool_n != n:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
        if self._pool is None:
            self._pool = cf.ProcessPoolExecutor(max_workers=n, initializer=_init_worker)
            self._pool_n = n
        return self._pool

    def _record(self, job: Job, i: int, res: dict, checkpoint: bool = True) -> None:
        job.results[i] = res
        job.n_done += 1
        job.n_trades += len(res["trades"])
        if not res["ok"]:
            job.n_err += 1
        elif checkpoint:                                            # a finished event is kept at once: a cancel, a crash or a restart no longer loses it
            e = job.events[i]
            store.partial_put(job.run_hash, f"{e['ticker']}|{e['date']}", res)

    def _run(self, job: Job) -> None:
        job.status, job.started = "running", time.time()
        tasks = self._tasks(job)
        if job.force:
            store.partial_clear(job.run_hash)
        else:
            before = store.partial_get(job.run_hash)
            for i, e in enumerate(job.events):
                r = before.get(f"{e['ticker']}|{e['date']}")
                if r is not None:
                    self._record(job, i, r, checkpoint=False)
                    job.resumed += 1
        todo = [i for i in range(len(tasks)) if job.results[i] is None]
        if job.workers <= 0:
            for i in todo:
                if job.cancel.is_set():
                    break
                self._record(job, i, self._run_local(tasks[i]))
        else:
            pool = self._get_pool(job.workers)
            try:
                futs = {pool.submit(_run_in_worker, tasks[i]): i for i in todo}
                pending = set(futs)
                while pending:
                    done, pending = cf.wait(pending, timeout=0.5, return_when=cf.FIRST_COMPLETED)
                    for f in done:
                        try:
                            res = f.result()
                        except BrokenProcessPool:
                            raise
                        except Exception as e:                      # noqa: BLE001
                            res = _fail(e, 0.0)
                        self._record(job, futs[f], res)
                    if job.cancel.is_set():
                        for f in pending:
                            f.cancel()
                        break
            except BrokenProcessPool:
                self._pool = None
                job.status, job.message, job.finished = "error", f"a worker process died (out of memory?): try fewer workers. The {job.n_done} finished events are kept: run it again to continue", time.time()
                return
        if job.cancel.is_set():
            job.status, job.finished, job.message = "cancelled", time.time(), f"cancelled after {job.n_done} of {len(job.events)} events; those events are kept, run the same thing again to continue from them"
            return
        job.finished = time.time()
        if job.n_err == len(job.events):
            job.status, job.message = "error", "every event failed: " + (job.results[0]["error"] or "")
            return
        try:
            self._finish(job)
        except Exception as e:                                      # noqa: BLE001
            traceback.print_exc()
            job.status, job.message = "error", f"could not save the run: {type(e).__name__}: {e}"
            return
        store.partial_clear(job.run_hash)
        job.status = "done"
        job.message = (f"{job.n_trades} trades on {len(job.events) - job.n_err} events" + (f"; {job.n_err} events failed" if job.n_err else "")
                       + (f"; {job.resumed} events came from an earlier interrupted run of this configuration" if job.resumed else ""))

    # ------------------------------------------------------------------ the saved run
    def _finish(self, job: Job) -> None:
        build_and_save(job.run_hash, job.config, job.events, job.results, job.started, job.finished)


def build_and_save(run_hash: str, config: dict, events_in: list[dict], results: list[dict], started: float | None, finished: float | None) -> None:
    """Assemble the saved run (trades, events, summary) from the per-event results and write it to user/backtests/<run_hash>/. Shared by batch jobs and single-event chart runs."""
    rows, ev_rows, diag_tot = [], [], {}
    for e, r in zip(events_in, results):
        nt = r["trades"]
        for t in nt:
            rows.append({**t, "ticker": e["ticker"], "date": e["date"], "year": int(e["date"][:4]), "first_seen": e["first_seen"], "segment": e["segment"], "momentum_pct": e["momentum_pct"]})
        for k, v in (r["diag"] or {}).items():
            diag_tot[k] = diag_tot.get(k, 0) + v
        done = [t for t in nt if t["status"] == "closed"]
        ev_rows.append({**e, "ok": r["ok"], "error": r["error"], "n_trades": len(nt), "n_open": len(nt) - len(done), "n_grid": r["n_grid"], "compute_ms": r["compute_ms"],
                        "pnl_usd": float(sum(t["pnl_usd"] for t in done)) if done else None, "mean_net_bp": float(sum(t["net_bp"] for t in done) / len(done)) if done else None,
                        **{f"diag_{k}": v for k, v in (r["diag"] or {}).items()}})
    trades = pd.DataFrame(rows)
    events = pd.DataFrame(ev_rows)
    closed = trades[trades["status"] == "closed"] if len(trades) else trades
    summ = metrics.summarize(trades, reps=2000) if len(trades) else {"n": 0, "n_closed": 0, "n_open": 0}
    summ["events"] = {"n": len(events), "n_ok": int(events["ok"].sum()), "n_failed": int((~events["ok"]).sum()), "n_with_trades": int((events["n_trades"] > 0).sum()),
                      "n_first_seen": int(events["first_seen"].sum())}
    summ["diag"] = diag_tot
    summ["execution"] = metrics.execution(trades, diag_tot)
    summ["splits"] = {}
    if len(closed):
        summ["splits"] = {"year": metrics.group_stats(closed, "year"), "first_seen": metrics.group_stats(closed, "first_seen"), "segment": metrics.group_stats(closed, "segment")}
    ctl = config.get("control")
    if ctl and len(closed):
        from . import null
        per = [r["control"] for r in results if r and r.get("control")]
        summ["control"] = null.summarize({"n": len(closed), "mean_net_bp": float(closed["net_bp"].mean()), "total_pnl_usd": float(closed["pnl_usd"].sum())}, per, ctl["reps"], ctl["seed"])
    cfg = dict(config)
    cfg["created"] = time.time()
    cfg["elapsed_s"] = (finished or time.time()) - (started or time.time())
    store.save(run_hash, cfg, trades, events, summ)


__all__ = ["Jobs", "Job", "JobError"]
