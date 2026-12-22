"""Order imbalance as an exit, step 1: every entry set x rule x control on every event-day, through the Terminal's execution engine. Plan: config/imbalance_exit.json.

    python -m research.databento_mbo.imbalance_exit.run dev|2023|2024 [workers]

Each day is loaded once and the Terminal strategy agent_imbalance_exit's own functions are played on it by backtest/engine.py for each variant, which is what separate batch runs would do, only without
loading the day 13 times (test_run_matches_the_strategy checks one against the other). Output (rebuildable): Terminal/replay_terminal/cache/mbo/imbalance_exit/{tag}_{trades,paths}.parquet|npz
`paths`: the net bp of the same position if its exit order were sent k decision steps after the entry decision, k = 1..; the same-seconds control is priced from it."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")                                       # before numpy: idle maths threads cost each worker about 1 GB

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C

CFG = json.loads((C.REPO / "config" / "imbalance_exit.json").read_text(encoding="utf-8"))
OUT = C.CACHE_DIR / "mbo" / "imbalance_exit"
RULES = ("wait", "early", "cut", "all")
VARIANTS = [("none", 0, False)] + [(r, s, f) for r in RULES for s, f in ((0, False), (1800, False), (0, True))]
NAME = lambda r, s, f: r + ("_shifted" if s else "") + ("_flipped" if f else "")
_L = None


def _init():
    from Terminal.replay_terminal.backtest import jobs as J
    J._init_worker()
    st = J._loader(None).app.store; st.max_days = 2; st._write_cache = lambda day: None           # each day is used once: hold little, write nothing


def path(mk, g, i, m, entry_px, lat):
    """Net bp of selling at the bid met by an order sent k = 1..m steps after decision i; a halt waits for the reopen, as Market.fill does."""
    k = np.arange(i + 1, min(i + m + 1, g.size)); t = g[k] + lat
    j = np.searchsorted(mk.qt, t, "right") - 1
    for a, b in zip(mk.hs, mk.he):
        w = (t >= a) & (t <= b); j[w] = np.searchsorted(mk.qt, b, "right")
    ok = (j >= 0) & (j < mk.qt.size); out = np.full(m, np.nan, np.float32); out[:k.size][ok] = (mk.bid[j[ok]] / entry_px - 1.0) * 1e4
    return out


def day(job):
    tk, date = job
    try:
        import importlib
        from Terminal.replay_terminal.backtest import jobs as J
        from Terminal.replay_terminal.backtest.ctx import Ctx
        from Terminal.replay_terminal.backtest.engine import Market, Settings, simulate
        from Terminal.replay_terminal.backtest.strategy import Plan
        S = importlib.import_module("Terminal.replay_terminal.strategies.agent_imbalance_exit")
        e = CFG["engine"]; st = Settings.from_dict({k: e[k] for k in ("step_s", "signal_lag_ms", "order_latency_ms", "fill_model", "session", "fees")})
        src, cx = J._loader(None).source(tk, date, 1)
        ctx = Ctx(src.feed(None, st.signal_lag_ms, None, cx), st.step_s, cx); mk = Market(src.feed(None, 0.0, None, cx), getattr(src, "halts", None)); lat = st.order_latency_ms
        rows, P = [], []
        for ent in ("open", "leg") + S.AGENTS:
            pl = S.base_plan(ctx, ent); T = {}; L = {}
            if not np.asarray(pl.enter).any():
                continue
            for v in VARIANTS:
                R = S.leaves(ctx, pl, *v); enter, leave = np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
                for (i, _, _, x, _), nx in zip(R, [r[0] for r in R[1:]] + [ctx.n]):
                    enter[i] = True; leave[x:nx] = True
                tr, _ = simulate(Plan(enter=enter, exit=leave, exits=replace(pl.exits, max_hold_s=pl.exits.max_hold_s + S.WAIT_S + 2 * st.step_s), size=pl.size), ctx.g, mk, st, None)
                T[NAME(*v)] = {t["i"]: t for t in tr if t["status"] == "closed"}; L[NAME(*v)] = {r[0]: r for r in R}
            for i, t in T["none"].items():
                if any(i not in T[k] for k in T):
                    continue
                _, tx, own, _, _ = L["none"][i]; mid = (t["entry_bid"] + t["entry_ask"]) / 2
                r = dict(ticker=tk, date=date, entry=ent, i=i, t_dec=t["t_dec"], px=t["entry_px"], spread=(t["entry_ask"] - t["entry_bid"]) / mid * 1e4, base=t["net_bp"], gross=t["gross_bp"], reason=t["exit_reason"], held=t["hold_s"],
                         k_time=tx - i, k_own=own - i, k_base=own - i if t["exit_reason"] == "signal" else int(np.ceil((t["exit_t"] - lat - t["t_dec"]) / (st.step_s * 1000) - 1e-6)))
                for k in T:
                    if k != "none":
                        q, l = T[k][i], L[k][i]; r[k] = q["net_bp"] - t["net_bp"]; r[k + "_k"] = l[3] - i; r[k + "_why"] = l[4] if q["exit_t"] != t["exit_t"] else ""
                rows.append(r); m = int(pl.exits.max_hold_s / st.step_s) + 13; P.append(path(mk, ctx.g, i, m, t["entry_px"], lat))
        J._loader(None).app._isrc.clear()
        return tk, date, None, rows, P
    except Exception as ex:                                                  # noqa: BLE001  (counted and reported)
        import traceback
        return tk, date, traceback.format_exc(limit=-3), [], []


def events(tag):
    from Terminal.replay_terminal import mbo_store as M
    ev = pd.read_parquet(C.CACHE_DIR / "events_catalog.parquet"); ev["date"] = ev.event_date_canonical.astype(str); ev = ev[ev.in_scope & ev.trades_ingested.fillna(False).astype(bool) & ev.quotes_ingested.fillna(False).astype(bool)]
    ok = set(zip(ev.ticker, ev.date)); keys = sorted((k for k in M.MboStore().inventory() if k in ok and k[1] < "2025"), key=lambda k: (k[1], k[0]))
    if tag == "dev":
        from Terminal.replay_terminal.backtest.events import dev_sample
        dv = {(e["ticker"], e["date"]) for e in dev_sample()}; return [k for k in keys if k in dv]
    return [k for k in keys if k[1][:4] == tag]


def main():
    tag = sys.argv[1]; jobs = events(tag); t = time.time(); R, P, bad = [], [], []
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 6, initializer=_init) as ex:
        for n, (tk, dt, err, r, p) in enumerate(ex.map(day, jobs, chunksize=4), 1):
            if err:
                bad.append((tk, dt, err))
            R += r; P += p
            if n % 250 == 0:
                print(n, "of", len(jobs), "days,", len(R), "trades,", len(bad), "failed,", round(time.time() - t), "s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True); d = pd.DataFrame(R); d["at"] = np.cumsum([0] + [len(p) for p in P])[:-1]; d["m"] = [len(p) for p in P]
    d.to_parquet(OUT / f"{tag}_trades.parquet"); np.save(OUT / f"{tag}_paths.npy", np.concatenate(P)); json.dump({"days": len(jobs), "failed": bad}, open(OUT / f"{tag}_meta.json", "w"))
    print("days", len(jobs), "trades", d.groupby("entry").size().to_dict(), "failed", len(bad), bad[:1], round(time.time() - t), "s", flush=True)


if __name__ == "__main__":
    main()
