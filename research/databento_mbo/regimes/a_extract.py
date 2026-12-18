"""Agent A, stage 2: per-event extraction of the resting-order study's rows and snapshots into compact resumable caches (no regime label is touched here).

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_extract.py jobs [WORKERS=2]

Reads only the frozen stage2 (2020-22) and stage3 (2023) event lists of the resting-orders study (stage4 = 2024 is never opened; 2025 is sealed).
Replicates `data.load` row derivations (thinning to 25,000 rows per event-day with the study's CRC32 seed, weights, float32 casts, approach, large, y_pull) and
`q3.frame` (y60, ret60, baselines, bid_b0_aged, valid) so the pooled numbers reconcile to the committed report. The studies' code is imported, never modified.
Per event-day cache: results/databento_mbo/regimes/artifacts/a_cache_v1/<T>_<D>.npz
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("E:/Trading Research")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from research.databento_mbo.resting_orders import build, data as DT, replay as RP, q3 as Q3  # noqa: E402

ART = ROOT / "results" / "databento_mbo" / "regimes" / "artifacts"
CACHE = ART / "a_cache_v1"
LIST = ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"
NPZ = ROOT / "Terminal/replay_terminal/cache/mbo_orders"
MAX_ROWS = 25000
AGE_EDGES = np.array([0, 10, 30, 120, 600, 3600, np.inf])
DV_EDGES = np.array([-np.inf, 0, 0.5, 1, 2, 4, 8, np.inf])
PHASE_CODE = {"premarket": 0, "open": 1, "mid": 2, "late": 3, "after": 4}
VERSION = 1


def events() -> list[dict]:
    el = json.load(open(LIST))
    out, seen = [], set()
    for st, sl in (("stage2", "develop"), ("stage3", "check")):                    # stage4 (2024) is deliberately not read
        for e in el[st]:
            k = (e["ticker"], e["date"])
            if k in seen:
                continue
            if e["date"] >= "2024-01-01":
                raise PermissionError("2024/2025 not read")
            seen.add(k)
            out.append(dict(ticker=e["ticker"], date=e["date"], year=int(e["year"]), first_seen=bool(e["first_seen"]), slice=sl))
    return out


def sha1_12(p) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()[:12]


def _codes(x, edges):
    c = np.searchsorted(edges, x, side="right") - 1
    c = np.where(np.isfinite(x), c, -1)
    return np.clip(c, -1, len(edges) - 2).astype(np.int8)


def extract_event(e: dict, force=False) -> str:
    t, d = e["ticker"], e["date"]
    out = CACHE / f"{t}_{d}.v{VERSION}.npz"
    if out.is_file() and not force:
        return "cached"
    key = f"{t}_{d}"
    x = build.event_tables(t, d)
    R, S, O, m1 = x["R"], x["S"], x["O"], x["m1"]
    # ---------------- rows (replicates data.load)
    if len(R) > MAX_ROWS:
        rng = np.random.default_rng(zlib.crc32(key.encode()))
        keep = rng.random(len(R)) < MAX_ROWS / len(R)
        n0 = len(keep)
        R = R[keep].copy()
        R["w"] = R["w"] * n0 / keep.sum()
    R["flags"] = R["flags"].astype(np.int64)
    ph = DT.phase_of(R["u"].to_numpy())
    flow = R["flow60"].to_numpy()
    rel = np.where(flow > 0, R["rem_usd"].to_numpy() / np.where(flow > 0, flow, 1.0), np.inf)
    side = R["side"].to_numpy(); p = R["price"].to_numpy()
    d30 = np.where(side > 0, (R["mid30"] - p) / R["mid30"], (p - R["mid30"]) / R["mid30"]) * 1e4
    appr_bp = d30 - R["dist_bp"]
    appr_vol = (appr_bp / (R["sigma_bp"] * np.sqrt(30.0))).to_numpy().astype(np.float32)
    f = R["flags"].to_numpy()
    y_pull = (((f & RP.B_CANCEL) > 0) & ((f & RP.B_GONE) > 0) & ((f & RP.B_FILL) == 0) & ((f & RP.B_MOD) == 0)).astype(np.int8)
    large = ((R["rem_usd"].to_numpy() >= 5000.0) & (rel >= 0.25))
    age = R["age"].to_numpy().astype(np.float32)
    dv = R["dist_vol"].to_numpy().astype(np.float32)
    w = R["w"].to_numpy()
    snap = R["snap"].to_numpy().astype(np.int32)
    usd = R["rem_usd"].to_numpy()
    phc = np.array([PHASE_CODE[x_] for x_ in ph], dtype=np.int8)
    ap = np.where(np.isnan(appr_vol), -1, np.where(appr_vol >= 0.5, 1, np.where(appr_vol <= -0.5, 2, 0))).astype(np.int8)   # 0 flat, 1 approaching, 2 receding, -1 NaN
    # aggregate over (phase, age bin, dist bin) of every row: reconciliation + positive control
    ab = _codes(age, AGE_EDGES); db = _codes(dv, DV_EDGES)
    g = pd.DataFrame(dict(ph=phc, ab=ab, db=db, wy=w * y_pull, w=w, one=1)).groupby(["ph", "ab", "db"]).sum().reset_index()
    # kept rows: dist in [0, 0.5) (S1, S2, sweep) or large at dist >= 0 with a defined approach state (all-distance S2 reconciliation)
    sel = (((dv >= 0) & (dv < 0.5)) | (large & (dv >= 0) & (ap >= 0))) & (phc < 4)
    # first fill at own touch (positive control)
    fl = O[O["n_fill_msgs"] > 0]
    touch = np.array([len(fl), int((fl["touch_ticks_at_fill"] == 0).sum())])
    # ---------------- snapshots (replicates q3.frame for h = 60 and the valid gate)
    s = S.copy()
    u = s["u"].to_numpy(); j = np.floor(u).astype(int); en = j + 1; n = len(m1)
    mid0 = np.where(en < n, m1[np.minimum(en, n - 1)], np.nan)
    last = np.where(en + 60 < n, m1[np.minimum(en + 60, n - 1)], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = np.isfinite(mid0) & (mid0 > 0) & np.isfinite(last)
        y60 = np.where(ok, 1e4 * np.log(last / mid0), np.nan)
        prev = np.where(j - 60 >= 0, m1[np.maximum(j - 60, 0)], np.nan)
        ret60 = 1e4 * np.log(s["mid"].to_numpy() / prev)
        s["imb1"] = (s["db1"] - s["da1"]) / (s["db1"] + s["da1"])
        s["imbq"] = (s["bq1"] - s["aq1"]) / (s["bq1"] + s["aq1"])
        s["logsig"] = np.log(s["sigma_bp"].where(s["sigma_bp"] > 0)); s["logflow"] = np.log(np.maximum(s["flow60"], Q3.FLOW_FLOOR))
        s["tod"] = s["u"] / 3600.0 - 5.5; s["tod2"] = s["tod"] ** 2; s["logspr"] = np.log(s["spread_bp"].where(s["spread_bp"] > 0))
        qdev = ((s["bid1"] + s["ask1"]) / 2.0 / s["mid"] - 1.0) * 1e4
        usd0 = s["bid_b0_usd"]
        feat = s["bid_b0_aged_usd"] / usd0.where(usd0 > 0)
    s["ret60"] = ret60
    valid = s[["mid", "sigma_bp", "bid1", "ask1"]].notna().all(axis=1) & (qdev.abs() <= Q3.QDEV_GATE) & s[Q3.BASE].notna().all(axis=1)
    sph = np.array([PHASE_CODE[x_] for x_ in DT.phase_of(u)], dtype=np.int8)
    vs = valid.to_numpy() & (sph < 4)
    Z = np.column_stack([s[c].to_numpy() for c in Q3.BASE])                           # ret60, imb1, imbq, logsig, logspr, logflow, tod, tod2
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / f"{t}_{d}.v{VERSION}.{os.getpid()}.tmp.npz"
    np.savez_compressed(
        tmp, r_snap=snap[sel], r_ph=phc[sel], r_age=age[sel], r_dv=dv[sel], r_y=y_pull[sel], r_w=w[sel], r_ap=ap[sel], r_usd=usd[sel], r_rel=rel[sel], r_large=large[sel],
        agg=g.to_numpy(dtype=np.float64), touch=touch, n_rows_total=np.array([len(R)]),
        s_snap=np.flatnonzero(vs).astype(np.int32), s_ph=sph[vs], s_y60=y60[vs], s_Z=Z[vs], s_f=feat.to_numpy()[vs], n_snap_total=np.array([len(s)]),
        sha1=np.array([sha1_12(NPZ / f"{t}_{d}.v{RP.VERSION}.npz")]))
    os.replace(tmp, out)
    return "built"


def _work(e):
    try:
        t0 = time.time()
        r = extract_event(e)
        return (e["ticker"], e["date"], r, round(time.time() - t0, 1), None)
    except Exception as ex:  # noqa: BLE001
        return (e["ticker"], e["date"], "error", 0.0, "".join(traceback.format_exception_only(type(ex), ex)).strip())


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "jobs"
    workers = min(int(sys.argv[2]) if len(sys.argv) > 2 else 2, 2)
    ev = events()
    if cmd == "one":
        print(extract_event(ev[0], force=True)); return
    print(len(ev), "event-days", flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    log = open(ART / "a_extract_log.jsonl", "a")
    t0 = time.time(); done = 0
    with mp.Pool(workers) as pool:
        for r in pool.imap_unordered(_work, ev, chunksize=1):
            done += 1
            log.write(json.dumps(dict(ticker=r[0], date=r[1], status=r[2], sec=r[3], err=r[4])) + "\n"); log.flush()
            if done % 20 == 0 or r[2] == "error":
                print(done, r, round(time.time() - t0), "s", flush=True)
    print("done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
