"""Perfect-volatility bound (VOLBOUND.md): the passive-liquidity simulator, plus oracle quantities built from FUTURE volatility.

Reuses pl_sim's market model, fill rules and exits unchanged (TT = exchange through-prints with through-volume quantity; QJ optimistic).
Adds, per posting: the future volatility fsig_W over (t_live, t_live + W] and the future mid log-return over the same window (the latter only
for the direction-leak diagnostic); oracle-scaled entries v{k}_{W}; and oracle take-profit exits xp_v{kx}_300_0 sized by fsig_300 at the fill.

Usage:  python vol_bound.py RUN_NAME DATASET_DIR [--workers 6] [--years 2020,2021] [--limit N] [--events T:D,...]
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import pl_sim as S  # noqa: E402

FWIN = (60, 300, 900)
VK = (0.25, 0.5, 1.0, 2.0, 3.0)
VW = (60, 300)
VENTRIES = tuple(f"v{k:g}_{W}" for k in VK for W in VW)
VX = (0.5, 1.0, 2.0)
MODELS = ("TT", "QJ")
LAT_MS = 500.0


def fsig(m: S.Mkt, t: int, W: int):
    """(future 1-minute vol, future mid log-return) over (t, t + W] from the 1 s mid grid; NaNs with < 40% valid seconds or past the grid."""
    k = int((t - m.sg0) // S.NS)
    k1 = k + W
    if k < 0 or k1 >= m.c1.size:
        return float("nan"), float("nan")
    if m.valid_sec[k1] - m.valid_sec[k] < 0.4 * W:
        return float("nan"), float("nan")
    s1, s2 = m.c1[k1] - m.c1[k], m.c2[k1] - m.c2[k]
    return math.sqrt(max(s2 / W - (s1 / W) ** 2, 0.0)) * math.sqrt(60.0), float(s1)


def ceil_tick(x, tick):
    return round(math.ceil(x / tick - 1e-7) * tick, 6)


def vexits(m: S.Mkt, P, tick, t_f, lat, model):
    """Oracle take-profits: sell limit at P (1 + kx fsig_300(t_f)) (>= P + 1 tick), 300 s time stop, no price stop."""
    out = {}
    fs, _ = fsig(m, t_f, 300)
    for kx in VX:
        key = f"xp_v{kx:g}_300_0"
        if not np.isfinite(fs):
            for s in ("A", "va", "t1", "rem_px", "rem_s", "mkt"):
                out[f"{key}_{s}"] = np.nan
            continue
        A = max(round(P + tick, 6), ceil_tick(P * (1.0 + kx * fs), tick))
        out[f"{key}_A"] = A
        t_a = t_f + lat
        j, _ = m.fill_quote(t_a)
        if j is not None and m.qb[j] >= A - tick / 2:
            out[f"{key}_va"], out[f"{key}_t1"], out[f"{key}_rem_px"], out[f"{key}_rem_s"], out[f"{key}_mkt"] = 0.0, np.nan, float(m.qb[j]), lat / S.NS, 1
            continue
        t_dec_end = min(t_f + 300 * S.NS, max(m.t_flat, t_f))
        t1, va = m.ask_fill(A, tick, t_a, t_dec_end + lat, model)
        px, tx = m.taker_sell(t_dec_end, lat)
        out[f"{key}_va"], out[f"{key}_t1"], out[f"{key}_rem_px"], out[f"{key}_rem_s"], out[f"{key}_mkt"] = (
            va, (t1 - t_f) / S.NS if t1 is not None else np.nan, px, (tx - t_f) / S.NS, 0)
    return out


def run_event(L, tk, date, t_ms, lat_ms=LAT_MS):
    day = L.app.store.get(tk, date)
    halts = L.app.halts_for(tk, date) if day.trades.n >= 2 else []
    m = S.Mkt(day, halts, date)
    lat = int(lat_ms * 1e6)
    rows, fills = [], []
    for r, tm in enumerate(t_ms):
        g = m.t4 + int(round(tm * 1e6))
        u = g - lat
        if m.known_halted(g):
            rows.append({"r": r, "t_ms": tm, "status": "halt"})
            continue
        j = m.known_quote(u)
        if j is None:
            rows.append({"r": r, "t_ms": tm, "status": "noquote"})
            continue
        B, A = float(m.qb[j]), float(m.qa[j])
        tick = 0.01 if B >= 1.0 else 0.0001
        s0 = max(A - B, tick)
        sig = m.sigma(u)
        t_live = g + lat
        rec = {"r": r, "t_ms": tm, "status": "ok", "B": B, "A": A, "tick": tick, "s0": s0, "sigma": sig}
        fv = {}
        for W in FWIN:
            fv[W], rec[f"fret_{W}"] = fsig(m, t_live, W)
            rec[f"fsig_{W}"] = fv[W]
        rows.append(rec)
        for kind in S.ENTRIES + VENTRIES:
            if kind in S.ENTRIES:
                P = S.entry_price(kind, B, A, tick, sig)
            else:
                k, W = kind[1:].split("_")
                f = fv[int(W)]
                P = min(B, S.floor_tick(B * (1.0 - float(k) * f), tick)) if np.isfinite(f) else float("nan")
            if not (np.isfinite(P) and P > 0):
                continue
            shares = max(100, int(S.NOTIONAL / P // 100) * 100)
            for model in MODELS:
                tf, vol = m.entry_fill(P, tick, t_live, model)
                if tf is None:
                    continue
                fr = {"r": r, "entry": kind, "fill": model, "P": P, "shares": shares, "delay_s": (tf - t_live) / S.NS, "tick": tick, "s0": s0}
                for Ls in S.LIVES:
                    fr[f"v_{Ls}"] = vol[Ls]
                fr.update(S.exits(m, P, tick, s0, tf, lat, model))
                fr.update(vexits(m, P, tick, tf, lat, model))
                fills.append(fr)
    return pd.DataFrame(rows), pd.DataFrame(fills)


_L = None


def _init():
    global _L
    sys.stdout = sys.stderr
    from Terminal.replay_terminal import indicators as IND
    IND.SELFTEST = False
    from Terminal.replay_terminal.plotting.load import Loader
    _L = Loader()


def _work(args):
    tk, date, t_ms, out = args
    t0 = time.perf_counter()
    try:
        rows, fills = run_event(_L, tk, date, t_ms)
        rows.insert(0, "date", date); rows.insert(0, "ticker", tk)
        fills.insert(0, "date", date); fills.insert(0, "ticker", tk)
        rows.to_parquet(out + "_rows.parquet")
        fills.to_parquet(out + "_fills.parquet")
        return tk, date, None, time.perf_counter() - t0
    except Exception as e:                                            # noqa: BLE001
        return tk, date, f"{type(e).__name__}: {e} | {traceback.format_exc(limit=3)}", time.perf_counter() - t0


def main():
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("dataset")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--years", default="2020,2021")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--events", default="")
    a = ap.parse_args()
    d = pd.read_parquet(os.path.join(a.dataset, "data.parquet"), columns=["ticker", "date", "t_ms"] + [f"x{i}" for i in range(6)])
    d = d[S.gate(d)]
    d["date"] = d["date"].astype(str)
    yrs = set(a.years.split(",")) if a.years else None
    if yrs:
        d = d[d.date.str[:4].isin(yrs)]
    out_dir = os.path.join(S.OUT_ROOT, a.run)
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"dataset": a.dataset, "years": a.years, "lat_ms": LAT_MS, "entries": S.ENTRIES + VENTRIES, "vx": VX, "fwin": FWIN, "models": MODELS,
               "created": time.time()}, open(os.path.join(out_dir, "run.json"), "w"))
    want = set(a.events.split(",")) if a.events else None
    tasks = []
    for (tk, date), g in d.groupby(["ticker", "date"]):
        if want and f"{tk}:{date}" not in want:
            continue
        out = os.path.join(out_dir, f"{tk}_{date}")
        if os.path.exists(out + "_fills.parquet"):
            continue
        tasks.append((tk, date, np.sort(g.t_ms.to_numpy()), out))
    if a.limit:
        tasks = tasks[: a.limit]
    print(f"{len(tasks)} events to run, {len(d)} gated rows", file=sys.stderr, flush=True)
    errs = []
    t0 = time.time()
    with Pool(a.workers, initializer=_init) as pool:
        for i, (tk, date, err, s) in enumerate(pool.imap_unordered(_work, tasks), 1):
            if err:
                errs.append({"ticker": tk, "date": date, "error": err[:500]})
            if i % 25 == 0 or i == len(tasks):
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(tasks)} done, {len(errs)} errors, {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    json.dump(errs, open(os.path.join(out_dir, "errors.json"), "w"), indent=1)
    print(json.dumps({"n_tasks": len(tasks), "n_errors": len(errs)}))


if __name__ == "__main__":
    main()
