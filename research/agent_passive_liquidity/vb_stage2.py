"""VOLBOUND.md Amendment 1, stage 2: how accurate must a volatility forecast be for the stage-1 best policy (v3_300 / 60 s / xt900 / rq5) to stay
positive? Variants: w = 1 (reproduction), the registered depth-only blends, and the noisy oracle that degrades depth and gate together.

Usage: python vb_stage2.py STAGE1_RUN OUT_RUN [--workers 6]
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time
import traceback

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import pl_an as A  # noqa: E402
import pl_sim as S  # noqa: E402

K, LIFE, EXIT, FEE = 3.0, 60, "xt900", "F1"
RHOS = (0.95, 0.9, 0.8, 0.718)
SEEDS = (101, 102, 103)
WS = (0.25, 0.5, 0.75)


def variants(rows: pd.DataFrame) -> dict:
    """{name: (sigma_hat array, gate boolean array)} over `rows` (price >= $1 postings, stage-1 order)."""
    f = rows.fsig_300.to_numpy()
    s = rows.sigma.to_numpy()
    vr = f / s
    ok = np.isfinite(vr)
    # stage 1 used pd.qcut quintiles; reproduce its top-quintile membership exactly
    qc = np.zeros(len(rows), dtype=int)
    qc[ok] = pd.qcut(pd.Series(vr[ok]), 5, labels=False).to_numpy() + 1
    q5 = qc == 5
    out = {"w1": (f, q5)}
    lf = np.log(np.maximum(f, 1e-5))
    ls = np.log(np.maximum(s, 1e-5))
    for w in WS:
        out[f"w{w:g}"] = (np.exp(w * lf + (1 - w) * ls), q5)
    sd = np.nanstd(lf[np.isfinite(f)])
    for rho in RHOS:
        sn = sd * np.sqrt(1 / rho**2 - 1)
        for seed in SEEDS:
            e = np.random.default_rng(seed).normal(0.0, sn, len(rows))
            sh = np.exp(lf + e)
            vh = sh / s
            okh = np.isfinite(vh)
            g = np.zeros(len(rows), dtype=bool)
            g[okh] = vh[okh] > np.quantile(vh[okh], 0.8)
            out[f"n{rho:g}_s{seed}"] = (sh, g)
    return out


def run_event(L, tk, date, items):
    day = L.app.store.get(tk, date)
    halts = L.app.halts_for(tk, date) if day.trades.n >= 2 else []
    m = S.Mkt(day, halts, date)
    lat = int(500 * 1e6)
    fills = []
    for name, r, tm, sh in items:
        g = m.t4 + int(round(tm * 1e6))
        u = g - lat
        if m.known_halted(g):
            continue
        j = m.known_quote(u)
        if j is None:
            continue
        B, Aq = float(m.qb[j]), float(m.qa[j])
        tick = 0.01 if B >= 1.0 else 0.0001
        s0 = max(Aq - B, tick)
        if not np.isfinite(sh):
            continue
        P = min(B, S.floor_tick(B * (1.0 - K * sh), tick))
        if not P > 0:
            continue
        shares = max(100, int(S.NOTIONAL / P // 100) * 100)
        tf, vol = m.entry_fill(P, tick, g + lat, "TT")
        if tf is None:
            continue
        rec = {"r": r, "entry": name, "fill": "TT", "P": P, "shares": shares, "delay_s": (tf - g - lat) / S.NS, "tick": tick, "s0": s0}
        for Ls in S.LIVES:
            rec[f"v_{Ls}"] = vol[Ls]
        rec.update(S.exits(m, P, tick, s0, tf, lat, "TT"))
        fills.append(rec)
    return pd.DataFrame(fills)


_L = None


def _init():
    global _L
    sys.stdout = sys.stderr
    from Terminal.replay_terminal import indicators as IND
    IND.SELFTEST = False
    from Terminal.replay_terminal.plotting.load import Loader
    _L = Loader()


def _work(args):
    tk, date, items, out = args
    try:
        f = run_event(_L, tk, date, items)
        f.insert(0, "date", date); f.insert(0, "ticker", tk)
        f.to_parquet(out)
        return tk, date, None
    except Exception as e:                                            # noqa: BLE001
        return tk, date, f"{type(e).__name__}: {e} | {traceback.format_exc(limit=3)}"


def main():
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("stage1")
    ap.add_argument("run")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    R1 = os.path.join(S.OUT_ROOT, a.stage1)
    rows = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(R1, "*_rows.parquet"))], ignore_index=True)
    rows = rows[(rows.status == "ok") & (rows.B >= 1.0)].reset_index(drop=True)
    V = variants(rows)
    out_dir = os.path.join(S.OUT_ROOT, a.run)
    os.makedirs(out_dir, exist_ok=True)
    lf = np.log(np.maximum(rows.fsig_300.to_numpy(), 1e-5))
    lvr = np.log(rows.fsig_300.to_numpy() / rows.sigma.to_numpy())
    meta = {}
    for n, (sh, g) in V.items():
        okk = np.isfinite(sh) & np.isfinite(lvr) & (sh > 0)
        meta[n] = {"n_gate": int(g.sum()), "corr_log_fsig": float(np.corrcoef(np.log(sh[okk]), lf[okk])[0, 1]),
                   "corr_log_vr": float(np.corrcoef(np.log(sh[okk] / rows.sigma.to_numpy()[okk]), lvr[okk])[0, 1])}
    json.dump(meta, open(os.path.join(out_dir, "variants.json"), "w"), indent=1)
    items = {}
    for n, (sh, g) in V.items():
        for i in np.flatnonzero(g):
            items.setdefault((rows.ticker[i], rows.date[i]), []).append((n, int(rows.r[i]), float(rows.t_ms[i]), float(sh[i])))
    tasks = [(tk, d, it, os.path.join(out_dir, f"{tk}_{d}_fills.parquet")) for (tk, d), it in items.items()]
    print(f"{len(tasks)} events, {sum(len(t[2]) for t in tasks)} postings across {len(V)} variants", file=sys.stderr, flush=True)
    errs = []
    t0 = time.time()
    with Pool(a.workers, initializer=_init) as pool:
        for i, (tk, d, err) in enumerate(pool.imap_unordered(_work, tasks), 1):
            if err:
                errs.append({"ticker": tk, "date": d, "error": err[:500]})
            if i % 100 == 0 or i == len(tasks):
                print(f"{i}/{len(tasks)} done, {len(errs)} errors, {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    json.dump(errs, open(os.path.join(out_dir, "errors.json"), "w"), indent=1)
    # ---- analysis
    fl = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(out_dir, "*_fills.parquet"))], ignore_index=True)
    res = []
    for n in V:
        o = A.outcomes(fl, "TT", LIFE, EXIT, FEE, entries=[n])
        s = A.summarize(o, n_boot=500, q=(5, 95)) if len(o) else {"n_fill": 0}
        d = pd.to_datetime(o.date) if len(o) else None
        yr = {}
        if len(o):
            crash = (d >= "2020-02-01") & (d < "2020-05-01")
            for lab, mk in (("2020x", (d.dt.year == 2020) & ~crash), ("2021", d.dt.year == 2021)):
                z = o[mk]
                yr[lab] = round(z.groupby(z.ticker + z.date).net_bp.mean().mean(), 1) if len(z) else np.nan
        res.append({"variant": n, **meta[n], **{k: s.get(k) for k in ("n_fill", "n_ev", "ev_mean_bp", "ev_med_bp", "ci_lo", "ci_hi", "fill_med_bp")}, **yr})
    t = pd.DataFrame(res)
    pd.set_option("display.width", 250)
    print(t.round(3).to_string(index=False))
    t.to_csv(os.path.join(out_dir, "stage2.csv"), index=False)
    nz = t[t.variant.str.startswith("n")].assign(rho=lambda x: x.variant.str.split("_").str[0].str[1:].astype(float))
    print("\nnoisy oracle, mean over seeds:\n", nz.groupby("rho")[["corr_log_vr", "n_fill", "n_ev", "ev_mean_bp", "ev_med_bp", "ci_lo", "2020x", "2021"]].mean().round(2).to_string())


if __name__ == "__main__":
    main()
