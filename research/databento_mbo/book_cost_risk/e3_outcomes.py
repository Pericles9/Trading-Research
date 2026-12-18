"""E3 OUTCOME pass (run after e3_PLAN.md and after validity was fixed from features): P_range5 and P_opencost of each feature-valid event-day.

P_range5  = 1e4 * (max - min) of the 1 s consolidated mid at 09:30:00..09:35:00 (301 points) / mid at 09:30:00
P_opencost = mean over 09:30:00..09:30:59 (60 points) of half-spread / mid * 1e4
Sensitivity: tick-resolution range (every valid quote update in (09:30:00, 09:35:00] + the as-of quote at 09:30:00).
Outcome validity: valid as-of quote at 09:30:00 and >= 50% finite points in each window.
"""
import sys, time
import numpy as np
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C


def outcomes(ticker, date):
    C.guard(date)
    t04, _ = C.session_window(date)
    o0 = t04 + C.OPEN_OFFSET_S * C.NS
    q = C.tape(ticker, date, "quotes", t04, o0 + 300 * C.NS)
    out = dict(ticker=ticker, date=date, n_quotes=int(len(q)))
    if not len(q):
        out["status"] = "no_quotes"; return out
    bid = q["bid_price"].to_numpy(np.float64); ask = q["ask_price"].to_numpy(np.float64)
    ok = (bid > 0) & (bid <= ask)
    qts = q["sip_timestamp"].to_numpy(np.int64)[ok]
    mid = (bid[ok] + ask[ok]) / 2.0
    hs = (ask[ok] - bid[ok]) / 2.0 / mid * 1e4
    if not len(qts):
        out["status"] = "no_valid_quotes"; return out
    sec = o0 + np.arange(0, 301, dtype=np.int64) * C.NS
    m = C.asof(qts, mid, sec); h = C.asof(qts, hs, sec)
    out["mid0930"] = float(m[0])
    out["frac_finite_range"] = float(np.isfinite(m).mean()); out["frac_finite_cost"] = float(np.isfinite(h[:60]).mean())
    if not np.isfinite(m[0]) or out["frac_finite_range"] < 0.5 or out["frac_finite_cost"] < 0.5:
        out["status"] = "outcome_invalid"; return out
    out["P_range5"] = float(1e4 * (np.nanmax(m) - np.nanmin(m)) / m[0])
    out["P_opencost"] = float(np.nanmean(h[:60]))
    sel = (qts > o0) & (qts <= o0 + 300 * C.NS)
    mm = np.concatenate([[m[0]], mid[sel]])
    out["P_range5_tick"] = float(1e4 * (mm.max() - mm.min()) / m[0])
    out["status"] = "ok"
    return out


def work(a):
    t, d = a
    p = C.CACHE_O / f"{t}_{d}.json"
    if p.exists(): return 1
    try:
        o = outcomes(t, d)
    except Exception as e:
        o = dict(ticker=t, date=d, status="error", err=type(e).__name__ + str(e)[:200])
    C.save_json_atomic(p, o); return 1


if __name__ == "__main__":
    import pandas as pd
    C.CACHE_O.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(C.ART / "e3_features.parquet")
    todo = [(r.ticker, r.date) for r in df[df.status == "ok"].itertuples() if not (C.CACHE_O / f"{r.ticker}_{r.date}.json").exists()]
    print(len(todo), "outcome pass", flush=True)
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=2) as ex:
        for i, _ in enumerate(ex.map(work, todo, chunksize=4)):
            if i % 50 == 0: print(i, f"{time.time()-t0:.0f}s", flush=True)
    print("done", time.time() - t0)
