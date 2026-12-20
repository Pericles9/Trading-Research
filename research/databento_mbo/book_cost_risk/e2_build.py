"""E2 stage A: per event-day, the near-band book columns on a 5 s replay grid (so D(u - 5 s) exists) plus the 1 s consolidated mid and spread series.
NO outcome is computed here. Reuses the committed per-order replay kernel (research/databento_mbo/resting_orders/replay.py) and loaders by import, unmodified.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/book_cost_risk/e2_build.py develop    # 2020-22 (stage2 of the resting-order list)
    ... e2_build.py check                                                                                               # 2023 (stage3)
Files read are asserted to be dated 2020-01-01..2023-12-31 (2024 is a seen slice and is not read; 2025 is sealed, D40).
Cache: results/databento_mbo/book_cost_risk/e2_artifacts/e2_book/<TICKER>_<DATE>.v1.npz (resumable).
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path("E:/Trading Research")
sys.path.insert(0, str(ROOT))
from research.databento_mbo.resting_orders import build as RB, replay as RP   # noqa: E402

OUT = ROOT / "results/databento_mbo/book_cost_risk/e2_artifacts/e2_book"
LIST = ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"
VERSION = 1
GRID_STEP = 5
T_HI = 12 * 3600 + 60                     # to 16:01 so that spreads at u + h exist for every lattice point
RTH_LO_S = 19800                          # 09:30 as seconds since 04:00
NLAT = 2340                               # 09:30:00 .. 15:59:50 every 10 s
LO_DATE, HI_DATE = "2020-01-01", "2023-12-31"
COLS = RP.S_COLS
NEAR = [COLS.index(f"{sd}_b{b}_usd") for sd in ("bid", "ask") for b in (0, 1)]
I_MID, I_SIG, I_SPR, I_BID1, I_ASK1 = (COLS.index(c) for c in ("mid", "sigma_bp", "spread_bp", "bid1", "ask1"))


def events(which: str) -> list:
    L = json.load(open(LIST))
    ev = L["stage2"] if which == "develop" else L["stage3"]
    seen, out = set(), []
    for e in ev:
        if (e["ticker"], e["date"]) in seen:
            continue
        seen.add((e["ticker"], e["date"]))
        assert LO_DATE <= e["date"] <= HI_DATE, e
        out.append(e)
    return out


def cache_path(ticker, date) -> Path:
    return OUT / f"{ticker}_{date}.v{VERSION}.npz"


def build_one(ticker: str, date: str) -> dict:
    assert LO_DATE <= date <= HI_DATE, f"{date} outside the allowed read range"
    OUT.mkdir(parents=True, exist_ok=True)
    cp = cache_path(ticker, date)
    if cp.is_file():
        return dict(ev=f"{ticker}_{date}", status="cached")
    t0 = time.time()
    t04, qts, mid, spr, tts, cum = RB.consolidated(ticker, date)
    gu, gmid, gsig, gflow, gsp, gmid30, m1 = RB.grid_arrays(t04, qts, mid, spr, tts, cum, GRID_STEP, t_hi_s=T_HI)
    sec = t04 + np.arange(0, 16 * 3600 + 1, dtype=np.int64) * 10**9
    i = np.searchsorted(qts, sec, side="right") - 1
    sp1 = np.where(i >= 0, spr[np.maximum(i, 0)], np.nan)
    ts, act, side, pidx, size, oid, nidx, tick = RB.messages(ticker, date, t04)
    edges = np.array(RB.cfg()["vol_bands"], dtype=np.float64)
    ng = len(gu)
    S = np.full((ng, RP.NS), np.nan)
    O = np.full((len(act) + 1, RP.NO), np.nan)
    p = dict(min_usd=50.0, cap_bp=500.0, n_top=RB.cfg()["row_sampling_per_side_per_snapshot"]["top_by_dollars"],
             n_rand=RB.cfg()["row_sampling_per_side_per_snapshot"]["random_among_rest_target"], aged_s=float(RB.cfg()["aged_threshold_s"]), seed=20261215)
    nrow, nk = RP.run(ts, act, side, pidx, size, oid, nidx, tick, np.int64(t04), gu, gmid, gsig, gflow, gsp, gmid30,
                      p["min_usd"], p["cap_bp"], int(p["n_top"]), int(p["n_rand"]), p["aged_s"], edges, int(p["seed"]), False, np.zeros((1, RP.NR)), np.zeros(1, np.int64), S, O)
    # lattice point k: u = 19800 + 10 k s since 04:00 -> grid index (u - 300) / 5 = 3900 + 2 k ; u - 5 s is index - 1
    k = np.arange(NLAT)
    gi = 3900 + 2 * k
    assert np.allclose(S[gi, 0], RTH_LO_S + 10 * k) and np.allclose(S[gi - 1, 0], RTH_LO_S + 10 * k - 5)
    Dn = S[gi][:, NEAR].sum(axis=1)
    Dp = S[gi - 1][:, NEAR].sum(axis=1)
    out = dict(Dn=Dn, Dp=Dp, mid_u=S[gi, I_MID], sig_u=S[gi, I_SIG], sig_p=S[gi - 1, I_SIG], spr_u=S[gi, I_SPR], spr_p=S[gi - 1, I_SPR],
               bid1=S[gi, I_BID1], ask1=S[gi, I_ASK1], m1=m1, sp1=sp1,
               meta=np.array([float(t04), float(len(act)), float(nk), time.time() - t0]))
    tmp = OUT / f"{ticker}_{date}.v{VERSION}.{os.getpid()}.tmp.npz"
    np.savez_compressed(tmp, **out)
    os.replace(tmp, cp)
    return dict(ev=f"{ticker}_{date}", status="built", secs=round(time.time() - t0, 1), n_msgs=int(len(act)))


def _work(e):
    try:
        return build_one(e["ticker"], e["date"])
    except Exception as ex:                                   # logged, never silent; the event is reported as failed and excluded
        return dict(ev=f'{e["ticker"]}_{e["date"]}', status="failed", err=f"{type(ex).__name__}: {ex}", tb=traceback.format_exc()[-600:])


def main(which: str, workers: int = 2):
    OUT.mkdir(parents=True, exist_ok=True)
    ev = events(which)
    log = ROOT / f"results/databento_mbo/book_cost_risk/e2_artifacts/e2_build_log_{which}.jsonl"
    t0 = time.time()
    n = 0
    with ProcessPoolExecutor(max_workers=min(workers, 2)) as ex, open(log, "a") as lf:
        for r in ex.map(_work, ev):
            lf.write(json.dumps(r) + "\n"); lf.flush()
            n += 1
            if n % 20 == 0:
                print(f"{n}/{len(ev)} {time.time() - t0:.0f}s last={r}", flush=True)
    print("done", which, len(ev), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2)
