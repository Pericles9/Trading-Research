"""Bid absorption on the Nasdaq book: firing selection, gates, and the pre-registered statistics (config/mbo_absorption.json).

Input: a Terminal dataset (models/_dataset.py) built with DATASET_SPEC below, one row per second of each event day.

    python research/databento_mbo/absorption/analysis.py dev-check DATASET     counts, gates and label coverage only: no outcome statistic is computed
    python research/databento_mbo/absorption/analysis.py read DATASET           the registered read (refuses unless the config hash matches CONFIG_SHA)

The read mode is not run until the dev check has been reviewed; it is not implemented beyond the functions it will call.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
CONFIG = REPO / "config" / "mbo_absorption.json"
IND = "agent_mbo_absorption"
FEATURES = [f"{IND}.{o}" for w in (5, 10, 30) for o in (f"r{w}", f"held{w}", f"broke{w}")] + \
           [f"{IND}.{o}" for o in ("bq_start10", "book_ok", "nq_dev", "since_tau_s", "vol60", "nq_fill_usd", "cons_usd", "live")] + \
           ["spread_bps", "price"]
HORIZONS = (5, 30, 60, 300)
DATASET_SPEC = {
    "features": FEATURES,
    "labels": [{"kind": "fwd_mid_bp", "horizon_s": h} for h in HORIZONS] +
              [{"kind": "fwd_take_bp", "horizon_s": h, "take_bp": 10000, "entry_delay_ms": 500} for h in HORIZONS],
    "step_s": 1, "session": "all", "lag_ms": 500,
    "doc": "Bid absorption (config/mbo_absorption.json). fwd_take_bp with a 10,000 bp take that is never reached in practice = buy at the ask 500 ms after g, sell at the bid h later.",
}
NAMES = [f.split(".")[-1] for f in FEATURES]


def config_sha() -> str:
    return hashlib.sha256(CONFIG.read_bytes()).hexdigest()[:12]


def load(name: str) -> pd.DataFrame:
    sys.path.insert(0, str(REPO))
    from Terminal.replay_terminal.models import _dataset as D
    df, meta = D.load(name) if hasattr(D, "load") else (pd.read_parquet(D.path(name) / "data.parquet"), None)
    ren = {f"x{k}": NAMES[k] for k in range(len(NAMES))}
    return df.rename(columns=ren)


def firings(df: pd.DataFrame, window: int = 10, ratio: float = 1.0) -> pd.DataFrame:
    """Rows where the absorption or the broken-bid detector fires, before gates, deduplicated per event-day and kind (next firing >= window s later)."""
    base = (df[f"r{window}"] >= ratio) & df["since_tau_s"].between(0, 1800)
    out = []
    for kind, col in (("absorb", f"held{window}"), ("broken", f"broke{window}")):
        f = df[base & (df[col] == 1)].copy()
        f["kind"] = kind
        keep = np.zeros(len(f), bool)
        for _, idx in f.groupby(["ticker", "date"]).indices.items():
            t = f["t_ms"].to_numpy()[idx]
            last = -np.inf
            for j, tj in zip(idx, t):
                if tj >= last + window * 1000.0:
                    keep[j] = True
                    last = tj
        out.append(f[keep])
    return pd.concat(out, ignore_index=True)


def gates(df: pd.DataFrame, fi: pd.DataFrame, window: int = 10, last_h: int = 300) -> pd.DataFrame:
    """Adds one boolean column per gate (True = passes): valid book, Nasdaq mid within 1% (100 bp) of the consolidated mid, and no halt from the window start
    to the last horizon (a blank `live` on a day that has a book = inside a halt)."""
    fi = fi.copy()
    fi["g_book"] = fi["book_ok"] == 1
    fi["g_venue"] = fi["nq_dev"].abs() <= 100
    halt_ok = np.ones(len(fi), bool)
    for (tk, dt), idx in fi.groupby(["ticker", "date"]).indices.items():
        day = df[(df["ticker"] == tk) & (df["date"] == dt)]
        t = day["t_ms"].to_numpy()
        dead = day["live"].isna().to_numpy() & (day["bq_start10"].notna().cummax().to_numpy())
        dt_ = t[dead]
        for j in idx:
            t0 = fi["t_ms"].iat[j]
            halt_ok[j] = not np.any((dt_ >= t0 - window * 1000.0) & (dt_ <= t0 + last_h * 1000.0))
    fi["g_halt"] = halt_ok
    fi["passes"] = fi["g_book"] & fi["g_venue"] & fi["g_halt"]
    return fi


def dev_check(name: str) -> dict:
    df = load(name)
    has_book = df.groupby(["ticker", "date"])["live"].apply(lambda s: s.notna().any())
    rep = {"dataset": name, "config_sha": config_sha(), "event_days": int(len(has_book)), "event_days_with_book": int(has_book.sum()),
           "rows": int(len(df)), "rows_in_window": int(df["since_tau_s"].between(0, 1800).sum()), "cells": {}}
    for w in (5, 10, 30):
        for r in (0.5, 1.0, 2.0):
            fi = gates(df, firings(df, w, r), w)
            c = {}
            for kind in ("absorb", "broken"):
                k = fi[fi["kind"] == kind]
                c[kind] = {"firings": int(len(k)), "removed_book": int((~k["g_book"]).sum()), "removed_venue": int((~k["g_venue"]).sum()),
                           "removed_halt": int((~k["g_halt"]).sum()), "kept": int(k["passes"].sum()),
                           "event_days": int(k[k["passes"]].groupby(["ticker", "date"]).ngroups), "tickers": int(k.loc[k["passes"], "ticker"].nunique())}
            kept = fi[fi["passes"]]
            both = kept.groupby(["ticker", "date"])["kind"].nunique()
            c["paired_event_days"] = int((both == 2).sum())
            c["paired_tickers"] = int(both[both == 2].reset_index()["ticker"].nunique())
            labs = [col for col in fi.columns if col.startswith("fwd_")]
            c["label_blank_share"] = {col: round(float(kept[col].isna().mean()), 4) if len(kept) else None for col in labs}
            rep["cells"][f"w{w}_r{r:g}"] = c
    return rep


if __name__ == "__main__":
    mode, name = sys.argv[1], sys.argv[2]
    if mode == "dev-check":
        print(json.dumps(dev_check(name), indent=1))
    elif mode == "read":
        raise SystemExit("read mode is not implemented until the dev check has been reviewed")
    else:
        raise SystemExit(__doc__)
