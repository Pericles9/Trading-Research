"""E3 FEATURE pass: the 09:25:00 Nasdaq book and the baseline terms of one event-day. No outcome (09:30 onward) is read here.

    python -m research.databento_mbo.book_cost_risk.e3_features [--workers 2] [--sample primary|enlarged|all]

One JSON per event-day in results/databento_mbo/book_cost_risk/e3_cache/ (resumable; existing files are skipped).
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback

import numpy as np

from . import e3_common as C

sys.path.insert(0, str(C.ROOT))


def event_features(ticker: str, date: str) -> dict:
    from research.databento_mbo.resting_orders import build, replay as RP
    C.guard(date)
    t0 = time.time()
    t04, t20 = C.session_window(date)
    u = t04 + C.U_OFFSET_S * C.NS
    out = dict(ticker=ticker, date=date, status="ok", reasons=[])
    # --- consolidated tape up to u only (nothing stamped after u enters any feature)
    q = C.tape(ticker, date, "quotes", t04, u)
    tr = C.tape(ticker, date, "trades", t04, u)
    out["n_quotes_pre"] = int(len(q)); out["n_trades_pre"] = int(len(tr))
    bid = q["bid_price"].to_numpy(np.float64) if len(q) else np.zeros(0)
    ask = q["ask_price"].to_numpy(np.float64) if len(q) else np.zeros(0)
    ok = (bid > 0) & (bid <= ask)
    qts = q["sip_timestamp"].to_numpy(np.int64)[ok] if len(q) else np.zeros(0, np.int64)
    mid = ((bid[ok] + ask[ok]) / 2.0)
    spr = (ask[ok] - bid[ok]) / mid * 1e4 if ok.any() else np.zeros(0)
    tts = tr["sip_timestamp"].to_numpy(np.int64) if len(tr) else np.zeros(0, np.int64)
    usd = (tr["price"].to_numpy(np.float64) * tr["size"].to_numpy(np.float64)) if len(tr) else np.zeros(0)
    cum = np.cumsum(usd)
    out["pm_usd"] = float(cum[-1]) if len(cum) else 0.0
    if len(qts) == 0:
        out["status"] = "invalid"; out["reasons"].append("no_valid_quote_before_0925")
        out["secs"] = time.time() - t0
        return out
    gu, gmid, gsig, gflow, gsp, gmid30, m1 = build.grid_arrays(t04, qts, mid, spr, tts, cum if len(cum) else np.zeros(1), 10, t_hi_s=C.U_OFFSET_S, first_s=300)
    assert gu[-1] == u, (gu[-1], u)
    j = len(gu) - 1
    out["mid"] = float(gmid[j]); out["sigma_bp"] = float(gsig[j]); out["flow60"] = float(gflow[j]); out["spread_bp"] = float(gsp[j]); out["mid30"] = float(gmid30[j])
    out["last_quote_age_s"] = float((u - qts[qts <= u][-1]) / 1e9)
    # --- previous session (T-1 tape)
    prev, npv, usd_prev, folder_prev, rowcap = C.prev_day_dollars(ticker, date)
    out.update(prev_date=prev, prev_n_trades=int(npv), prev_usd=float(usd_prev), prev_folder=folder_prev, prev_rowcap=bool(rowcap))
    # --- Nasdaq book at u (replay, messages stamped <= u only)
    ts, act, side, pidx, size, oid, nidx, tick = build.messages(ticker, date, t04)
    keep = ts <= u
    ts, act, side, pidx, size, oid = ts[keep], act[keep], side[keep], pidx[keep], size[keep], oid[keep]
    out["n_msgs"] = int(len(ts))
    c = build.cfg()
    edges = np.array(c["vol_bands"], dtype=np.float64)
    S = np.full((1, RP.NS), np.nan)
    O = np.full((len(act) + 1, RP.NO), np.nan)
    p = dict(min_usd=50.0, cap_bp=500.0, n_top=c["row_sampling_per_side_per_snapshot"]["top_by_dollars"],
             n_rand=c["row_sampling_per_side_per_snapshot"]["random_among_rest_target"], aged_s=float(c["aged_threshold_s"]), seed=20261215)
    args = (ts, act, side, pidx, size, oid, nidx, tick, np.int64(t04), gu[-1:], gmid[-1:], gsig[-1:], gflow[-1:], gsp[-1:], gmid30[-1:],
            float(p["min_usd"]), float(p["cap_bp"]), int(p["n_top"]), int(p["n_rand"]), float(p["aged_s"]), edges, int(p["seed"]))
    RP.run(*args, False, np.zeros((1, RP.NR)), np.zeros(1, np.int64), S, O)
    row = dict(zip(RP.S_COLS, [float(x) for x in S[0]]))
    out["S"] = row
    # --- derived
    nb = lambda st: sum(row[f"{sd}_b{b}_{st}"] for sd in ("bid", "ask") for b in C.NEAR_BANDS)
    near_usd, near_aged, near_n = nb("usd"), nb("aged_usd"), nb("n")
    out.update(near_usd=near_usd, near_aged_usd=near_aged, near_n=near_n)
    nm = (row["bid1"] + row["ask1"]) / 2.0 if np.isfinite(row["bid1"]) and np.isfinite(row["ask1"]) else np.nan
    out["nasdaq_mid"] = float(nm)
    out["gap_bp"] = float((nm - out["mid"]) / out["mid"] * 1e4) if np.isfinite(nm) else np.nan
    out["depth2_usd"] = float(row["db2"] + row["da2"]) if np.isfinite(row["db2"]) and np.isfinite(row["da2"]) else np.nan
    # --- validity (features only)
    R = out["reasons"]
    if not (np.isfinite(out["mid"]) and np.isfinite(out["sigma_bp"]) and out["sigma_bp"] > 0): R.append("no_mid_or_sigma")
    if not (np.isfinite(row["bid1"]) and np.isfinite(row["ask1"])): R.append("no_nasdaq_touch_on_a_side")
    if np.isfinite(out["gap_bp"]) and abs(out["gap_bp"]) > 100: R.append("nasdaq_mid_gap_gt_100bp")
    if not (np.isfinite(near_usd) and near_usd > 0): R.append("near_band_empty_or_undefined")
    if out["prev_n_trades"] < 1: R.append("no_previous_session_tape")
    if not np.isfinite(out["spread_bp"]): R.append("no_spread")
    if R: out["status"] = "invalid"
    out["secs"] = time.time() - t0
    return out


def work(args):
    ticker, date = args
    p = C.CACHE_F / f"{ticker}_{date}.json"
    if p.exists():
        return ticker, date, "cached", 0.0
    try:
        o = event_features(ticker, date)
    except Exception as e:                                    # recorded, not hidden: counted in the validity table
        o = dict(ticker=ticker, date=date, status="error", reasons=["error:" + type(e).__name__ + ":" + str(e)[:200]], tb=traceback.format_exc()[-600:])
    C.save_json_atomic(p, o)
    return ticker, date, o["status"], float(o.get("secs", 0.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--sample", default="all")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    C.CACHE_F.mkdir(parents=True, exist_ok=True)
    ev = C.event_lists()
    if a.sample != "all":
        ev = ev[ev["sample"] == a.sample]
    todo = [(r.ticker, r.date) for r in ev.itertuples() if not (C.CACHE_F / f"{r.ticker}_{r.date}.json").exists()]
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(ev)} listed, {len(todo)} to do", flush=True)
    t0 = time.time()
    if a.workers <= 1:
        for i, x in enumerate(todo):
            r = work(x)
            print(i, r, f"{time.time()-t0:.0f}s", flush=True)
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=min(a.workers, 2)) as ex:
            for i, r in enumerate(ex.map(work, todo, chunksize=1)):
                if i % 10 == 0:
                    print(i, r, f"{time.time()-t0:.0f}s", flush=True)
    print("done", time.time() - t0)


if __name__ == "__main__":
    main()
