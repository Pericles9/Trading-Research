"""E1 decision-time table, one event-day at a time, cached and resumable (see results/databento_mbo/book_cost_risk/e1_PLAN.md).

    PYTHONPATH=E:/Trading Research python -m research.databento_mbo.book_cost_risk.e1_build [--shard i n] [--only TICKER_DATE ...] [--fidelity]

Reads only 2020-2023 event-days (any date >= 2024-01-01 raises). Cache: results/databento_mbo/book_cost_risk/e1_artifacts/cache/<TICKER>_<DATE>.npz
"""
from __future__ import annotations

import json
import os
import sys
import time
import warnings
from pathlib import Path

ROOT = Path("E:/Trading Research")
OUT = ROOT / "results" / "databento_mbo" / "book_cost_risk" / "e1_artifacts"
os.environ.setdefault("NUMBA_CACHE_DIR", str(OUT / "numba_cache"))
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True
warnings.filterwarnings("ignore")

import numpy as np

from research.databento_mbo.resting_orders import build as BD
from research.databento_mbo.book_cost_risk import e1_ladder as LD

CACHE = OUT / "cache"
LIST = ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"
U_LO, U_HI = 19800.0, 43130.0              # lattice: 09:30 <= u and u + 61 s <= 16:00 (u in seconds after 04:00)
HS = (10, 60)
LAT = 0.5                                  # signal lag, s (decision t = u + 0.5)
ORDER_LAT = 0.5
NEAR = 1.0                                 # near band: within 1 sigma-minute of the consolidated mid
CAN_EXITS = (2, 3, 4)
FIELDS = ["u", "spread", "sigmin", "logflow", "nas_share", "aged_near", "young_near", "n_near", "add30", "can30", "lndepth2", "g1",
          "bid1_k", "ask1_k", "bq1_k", "bid1_s", "ask1_s", "bq1_s"]


def events():
    L = json.load(open(LIST))
    out, seen = [], set()
    for stage, tag in (("stage2", "develop"), ("stage3", "check")):
        for e in L[stage]:
            k = (e["ticker"], e["date"])
            if k in seen:
                continue
            seen.add(k)
            if e["date"] >= "2024-01-01":
                raise PermissionError("2024+ is not read by E1")
            out.append(dict(ticker=e["ticker"], date=e["date"], year=e["year"], first_seen=bool(e["first_seen"]), slice=tag))
    return out


def quotes(ticker, date):
    from Terminal.replay_terminal.day_store import DayStore
    day = _DS().get(ticker, date)
    q = day.quotes.cols
    v = (q["bid"] > 0) & (q["bid"] <= q["ask"])
    return day.t0400, q["ts"][v], q["bid"][v].astype(np.float64), q["ask"][v].astype(np.float64), q["bsz"][v].astype(np.float64), q["asz"][v].astype(np.float64)


_DSI = None


def _DS():
    global _DSI
    if _DSI is None:
        from Terminal.replay_terminal.day_store import DayStore
        _DSI = DayStore(max_days=1, use_disk_cache=False)
    return _DSI


def asof(qts, arrs, t):
    i = np.searchsorted(qts, t, side="right") - 1
    ok = i >= 0
    ic = np.maximum(i, 0)
    return [np.where(ok, a[ic], np.nan) for a in arrs]


def flow_counts(O, u, mid, sigmin):
    """Bid entries added / ended-by-cancel in (u-30, u] priced within NEAR sigma-minutes of mid(u) (price >= mid (1 - NEAR sigmin / 1e4))."""
    side, price, tadd, tend, ex = O["side"].to_numpy(), O["price"].to_numpy(), O["t_add"].to_numpy(), O["t_end"].to_numpy(), O["exit"].to_numpy()
    b = side > 0
    pa, ta = price[b], tadd[b]
    o = np.argsort(ta, kind="stable"); pa, ta = pa[o], ta[o]
    c = b & np.isin(ex, CAN_EXITS) & np.isfinite(tend)
    pc, tc = price[c], tend[c]
    o = np.argsort(tc, kind="stable"); pc, tc = pc[o], tc[o]
    thr = mid * (1.0 - NEAR * sigmin / 1e4)
    add = np.full(len(u), np.nan); can = np.full(len(u), np.nan)
    for i in range(len(u)):
        if not (np.isfinite(thr[i])):
            continue
        lo, hi = np.searchsorted(ta, u[i] - 30.0, side="right"), np.searchsorted(ta, u[i], side="right")
        add[i] = np.count_nonzero(pa[lo:hi] >= thr[i])
        lo, hi = np.searchsorted(tc, u[i] - 30.0, side="right"), np.searchsorted(tc, u[i], side="right")
        can[i] = np.count_nonzero(pc[lo:hi] >= thr[i])
    return add, can


def build_one(e):
    tk, dt = e["ticker"], e["date"]
    if dt >= "2024-01-01":
        raise PermissionError("2024+ is not read by E1")
    cp = CACHE / f"{tk}_{dt}.npz"
    if cp.is_file():
        return None
    t0 = time.time()
    x = BD.event_tables(tk, dt)
    S, O = x["S"], x["O"]
    S = S[(S["u"] >= U_LO) & (S["u"] <= U_HI)].reset_index(drop=True)
    t04, qts, bid, ask, bsz, asz = quotes(tk, dt)
    assert int(x["meta"]["t04"]) == int(t04), "t04 mismatch"
    msg = BD.messages(tk, dt, t04)
    u = S["u"].to_numpy()
    assert np.allclose(u, np.round(u))
    ui = np.round(u).astype(np.int64)
    nl = len(u)
    # query times: lattice u, u + h + 1 (fill = decision u + 0.5 + h + 0.5)
    qt = np.concatenate([t04 + ui * 10**9] + [t04 + (ui + h + 1) * 10**9 for h in HS])
    order = np.argsort(qt, kind="stable")
    qts_sorted = qt[order]
    qb, qa, qbs, qas = asof(qts, [bid, ask, bsz, asz], qts_sorted)
    qmid = (qb + qa) / 2.0
    Qs = LD.ladder_queries(msg, qts_sorted, qb, qa, qmid)
    inv = np.empty_like(order); inv[order] = np.arange(len(order))
    Q = Qs[inv]; QB = qb[inv]; QA = qa[inv]; QBS = qbs[inv]; QAS = qas[inv]; QM = qmid[inv]
    sl = [slice(0, nl)] + [slice(nl * (k + 1), nl * (k + 2)) for k in range(len(HS))]
    # ---- terms at u
    mid = S["mid"].to_numpy(); sig = S["sigma_bp"].to_numpy()
    sigmin = sig * np.sqrt(60.0)
    nas_bid_sh, nas_ask_sh = Q[sl[0], 4], Q[sl[0], 5]
    with np.errstate(invalid="ignore", divide="ignore"):
        nas_share = np.clip((np.nan_to_num(nas_bid_sh) + np.nan_to_num(nas_ask_sh)) / (QBS[sl[0]] + QAS[sl[0]]), 0.0, 1.0)
        nas_share = np.where(np.isfinite(nas_bid_sh) & np.isfinite(nas_ask_sh), nas_share, np.nan)
    def band(st):
        return S[f"bid_b0_{st}"].to_numpy() + S[f"bid_b1_{st}"].to_numpy()
    usd, aged, nn = band("usd"), band("aged_usd"), band("n")
    add, can = flow_counts(O, u, mid, sigmin)
    qdev = ((S["bid1"].to_numpy() + S["ask1"].to_numpy()) / 2.0 / mid - 1.0) * 1e4
    spread = S["spread_bp"].to_numpy()
    flow = S["flow60"].to_numpy()
    tod = u / 3600.0 - 5.5
    with np.errstate(invalid="ignore", divide="ignore"):
        cols = dict(u=u, spread=spread, sigmin=sigmin, logflow=np.log(np.maximum(flow, 100.0)), nas_share=nas_share, aged_near=np.log1p(aged),
                    young_near=np.log1p(np.maximum(usd - aged, 0.0)), n_near=np.log1p(nn), add30=np.log1p(add), can30=np.log1p(can),
                    lndepth2=np.log1p(S["db2"].to_numpy()), tod=tod, tod2=tod ** 2, mid=mid)
    base = np.column_stack([cols[k] for k in ("spread", "sigmin", "logflow", "nas_share", "tod", "tod2")])
    cand = np.column_stack([cols[k] for k in ("aged_near", "young_near", "n_near", "add30", "can30", "lndepth2")])
    g1 = np.isfinite(mid) & np.isfinite(sig) & np.isfinite(S["bid1"].to_numpy()) & np.isfinite(S["ask1"].to_numpy()) & (np.abs(qdev) <= 100.0) & np.isfinite(base).all(1) & np.isfinite(cand).all(1)
    cols["g1"] = g1.astype(np.float64); cols["qdev"] = qdev
    # kernel fidelity vs the cached replay snapshot at u
    cols["bid1_k"], cols["ask1_k"], cols["bq1_k"] = Q[sl[0], 0], Q[sl[0], 1], Q[sl[0], 2]
    cols["bid1_s"], cols["ask1_s"], cols["bq1_s"] = S["bid1"].to_numpy(), S["ask1"].to_numpy(), S["bq1"].to_numpy()
    # ---- outcomes at the fill times
    for k, h in enumerate(HS):
        s = sl[k + 1]
        b, a, m = QB[s], QA[s], QM[s]
        nb, na = Q[s, 0], Q[s, 1]
        with np.errstate(invalid="ignore", divide="ignore"):
            cols[f"chalf{h}"] = (a - b) / 2.0 / m * 1e4
            cols[f"qdevF{h}"] = ((nb + na) / 2.0 / m - 1.0) * 1e4
        cols[f"g2_{h}"] = (np.isfinite(m) & np.isfinite(nb) & np.isfinite(na) & (np.abs(cols[f"qdevF{h}"]) <= 100.0)).astype(np.float64)
        cols[f"w5k{h}"] = Q[s, 6]; cols[f"w20k{h}"] = Q[s, 7]
        cols[f"midF{h}"] = m
    np.savez_compressed(CACHE / f"{tk}_{dt}.tmp{os.getpid()}.npz", **cols)
    os.replace(CACHE / f"{tk}_{dt}.tmp{os.getpid()}.npz", cp)
    return dict(ev=f"{tk}_{dt}", n=int(nl), g1=int(g1.sum()), secs=round(time.time() - t0, 1), nmsg=int(len(msg[0])))


def main(argv):
    CACHE.mkdir(parents=True, exist_ok=True)
    ev = events()
    if "--only" in argv:
        keys = set(argv[argv.index("--only") + 1:])
        ev = [e for e in ev if f'{e["ticker"]}_{e["date"]}' in keys]
    if "--shard" in argv:
        i, n = int(argv[argv.index("--shard") + 1]), int(argv[argv.index("--shard") + 2])
        ev = [e for j, e in enumerate(ev) if j % n == i]
    log = OUT / f"e1_build_log_{os.getpid()}.jsonl"
    for e in ev:
        try:
            r = build_one(e)
        except Exception as ex:                                               # a failed event-day is logged and excluded, never silently
            r = dict(ev=f'{e["ticker"]}_{e["date"]}', error=repr(ex)[:300])
        if r:
            with open(log, "a") as f:
                f.write(json.dumps(r) + "\n")
            print(r, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
