"""Passive liquidity: turn the simulator's fills into per-fill and per-posting net results under a fee schedule (PREREG 'Fees', 'Outcome units')."""
from __future__ import annotations

import glob
import os

import numpy as np
import pandas as pd

from pl_sim import ENTRIES, LIVES, OUT_ROOT, XP, XT_H

FEES = {  # per share: commission each side, taker access fee, maker rebate (credit, >= 0), SEC per $ of sell value, TAF per share sold
    "F0": dict(comm=0.0, take=0.0, rebate=0.0, sec=0.0, taf=0.0),
    "F1": dict(comm=0.0035, take=0.0030, rebate=0.0, sec=27.8e-6, taf=0.000166),
    "F2": dict(comm=0.0050, take=0.0030, rebate=0.0, sec=27.8e-6, taf=0.000166),
}
EXITS = [f"xt{H}" for H in XT_H] + [f"xp_{m}_{T}_{s}" for m, T, s in XP]


def load(run: str, dataset: str | None = None):
    R = os.path.join(OUT_ROOT, run)
    rows = pd.concat([pd.read_parquet(f) for f in glob.glob(os.path.join(R, "*_rows.parquet"))], ignore_index=True)
    fl = [pd.read_parquet(f) for f in glob.glob(os.path.join(R, "*_fills.parquet"))]
    fills = pd.concat([f for f in fl if len(f)], ignore_index=True)
    rows["year"] = rows.date.str[:4].astype(int)
    if dataset is not None:
        d = pd.read_parquet(os.path.join(dataset, "data.parquet"))
        d["date"] = d["date"].astype(str)
        rows = rows.merge(d, on=["ticker", "date", "t_ms"], how="left", suffixes=("", "_ds"))
    return rows, fills


def exit_value(f: pd.DataFrame, ex: str, q: np.ndarray):
    """(per-share exit value, passive fraction, hold seconds) for exit `ex` of fills `f` with filled quantity q."""
    if ex.startswith("xt"):
        return f[f"{ex}_px"].to_numpy(), np.zeros(len(f)), f[f"{ex}_s"].to_numpy()
    A, va, rem, mkt = f[f"{ex}_A"].to_numpy(), f[f"{ex}_va"].to_numpy(), f[f"{ex}_rem_px"].to_numpy(), f[f"{ex}_mkt"].to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        frac = np.where(mkt == 1, 0.0, np.clip(np.where(np.isinf(va), 1.0, va / q), 0.0, 1.0))
    val = frac * A + (1 - frac) * rem
    t1, rs = f[f"{ex}_t1"].to_numpy(), f[f"{ex}_rem_s"].to_numpy()
    hold = np.where(frac >= 1, t1, rs)
    return val, frac, hold


def outcomes(fills: pd.DataFrame, model: str, L: int, ex: str, fee: str, entries=ENTRIES) -> pd.DataFrame:
    """One row per filled posting: q, net cents per share, net bp, $ pnl, passive fraction, hold."""
    f = fills[(fills.fill == model) & (fills.entry.isin(entries)) & (fills.delay_s <= L)].copy()
    v = f[f"v_{L}"].to_numpy()
    q = np.where(np.isinf(v), f.shares, np.minimum(f.shares.to_numpy(), v))
    f = f[q > 0].copy()
    q = q[q > 0]
    val, frac, hold = exit_value(f, ex, q)
    F = FEES[fee]
    P = f.P.to_numpy()
    fee_ps = (F["comm"] - F["rebate"]) + F["comm"] + F["taf"] + F["sec"] * val + (1 - frac) * F["take"]
    f["q"] = q
    f["gross_c"] = (val - P) * 100.0
    f["net_c"] = (val - P - fee_ps) * 100.0
    f["net_bp"] = (val / P - 1.0) * 1e4 - fee_ps / P * 1e4
    f["gross_bp"] = (val / P - 1.0) * 1e4
    f["usd"] = q * (val - P - fee_ps)
    f["frac_passive"] = frac
    f["hold_s"] = hold
    return f[np.isfinite(f.net_bp)]


def boot_ci(ev: pd.Series, tick_of: pd.Series, n=1000, seed=0, q=(2.5, 97.5)):
    """Ticker-clustered bootstrap CI of the mean of event-level values (D38)."""
    rng = np.random.default_rng(seed)
    groups = {t: ev[tick_of == t].to_numpy() for t in tick_of.unique()}
    keys = list(groups)
    if len(keys) < 3:
        return (np.nan, np.nan)
    ms = []
    for _ in range(n):
        pick = rng.integers(0, len(keys), len(keys))
        vals = np.concatenate([groups[keys[i]] for i in pick])
        ms.append(vals.mean())
    return tuple(np.percentile(ms, q))


def summarize(o: pd.DataFrame, n_post_by_event: pd.Series | None = None, ci=True, n_boot=1000, q=(2.5, 97.5)) -> dict:
    if not len(o):
        return {"n_fill": 0}
    o = o.assign(ev=o.ticker + ":" + o.date)
    e = o.groupby("ev").agg(bp=("net_bp", "mean"), gbp=("gross_bp", "mean"), usd=("usd", "sum"), tk=("ticker", "first"), n=("net_bp", "size"))
    out = {"n_fill": len(o), "n_ev": len(e), "n_tk": e.tk.nunique(), "ev_mean_bp": e.bp.mean(), "ev_med_bp": e.bp.median(), "ev_gross_bp": e.gbp.mean(),
           "fill_mean_bp": o.net_bp.mean(), "fill_med_bp": o.net_bp.median(), "win": (o.net_bp > 0).mean(), "net_c": o.net_c.mean(),
           "passive_exit": o.frac_passive.mean(), "hold_s_med": o.hold_s.median(), "usd_total": o.usd.sum(), "q_med": o.q.median()}
    if ci:
        lo, hi = boot_ci(e.bp, e.tk, n=n_boot, q=q)
        out.update(ci_lo=lo, ci_hi=hi)
    if n_post_by_event is not None:
        out["n_post"] = int(n_post_by_event.sum())
        out["usd_per_post"] = o.usd.sum() / max(n_post_by_event.sum(), 1)
    return out
