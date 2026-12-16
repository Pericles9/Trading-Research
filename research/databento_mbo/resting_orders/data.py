"""Load the cached per-event tables of a stage and derive the study's variables (config/resting_orders.json is the definition of record).

    from research.databento_mbo.resting_orders import data
    D = data.load("stage1")          # {'R': rows, 'S': snapshots, 'O': orders, 'M1': {event: mid-per-second array}, 'events': list}

Every derived variable is causal at its snapshot (age, size, distances, queue, flow, sigma are as of u); the window outcome flags of R are the only forward-looking column.
Distances: positive = away from the consolidated mid on the order's own side (bid below / ask above); negative = priced through the mid (Nasdaq book ahead of the NBBO).
"""
from __future__ import annotations

import json
import zlib

import warnings
import numpy as np
warnings.filterwarnings("ignore", category=RuntimeWarning)
import pandas as pd

from . import build, replay as RP

LIST = "E:/Trading Research/results/databento_mbo/resting_orders/artifacts/event_list.json"
STEPS = np.array([0.01, 0.05, 0.10, 0.50, 1.0, 5.0, 10.0, 25.0])
PHASES = (("premarket", 0, 19800), ("open", 19800, 21600), ("mid", 21600, 39600), ("late", 39600, 43200))
SHIFT = 180                                                          # placebo shift in snapshots (1800 s at a 10 s step)
SEC_COLS = ["u", "side", "price", "age", "age0", "size0", "rem_sh", "rem_usd", "dist_bp", "dist_vol", "lvl_n", "lvl_sh", "q_n", "q_sh", "d_touch_ticks", "w", "k",
            "rank_usd", "depth2_usd", "flow60", "sigma_bp", "spread_bp", "mid", "mid30", "snap", "n_cand", "flags"]


def phase_of(u):
    out = np.full(len(u), "after", dtype=object)
    for name, lo, hi in PHASES:
        out[(u >= lo) & (u < hi)] = name
    return out


def ladder_step(mid):
    """Smallest rung of STEPS that is >= 3% of the mid (the parent's agent_mbo_levels v4 rule)."""
    idx = np.searchsorted(STEPS, 0.03 * np.asarray(mid), side="left")
    return STEPS[np.minimum(idx, len(STEPS) - 1)]


def round_flags(price, mid):
    px = np.asarray(price, dtype=np.float64)
    cents = px * 100.0
    on_cent = np.abs(cents - np.round(cents)) < 1e-6
    whole = on_cent & (np.round(cents) % 100 == 0)
    step = ladder_step(mid)
    q = px / step
    ladder = np.abs(q - np.round(q)) < 1e-6
    return whole, ladder


def events_of(stage: str) -> list:
    return json.load(open(LIST))[stage]


def load(stage: str, max_rows_per_event: int | None = None, events: list | None = None, with_rows: bool = True) -> dict:
    ev = events if events is not None else events_of(stage)
    seen, uniq = set(), []
    for e in ev:                                                                      # the ranked sample lists LYRA 2022-04-11 twice (dev rows); an event-day is read once
        if (e["ticker"], e["date"]) not in seen:
            seen.add((e["ticker"], e["date"])); uniq.append(e)
    ev = uniq
    Rs, Ss, Os, M1 = [], [], [], {}
    for e in ev:
        if e["date"] >= build.SEALED_FROM:
            raise PermissionError("2025 is sealed (D40)")
        try:
            x = build.event_tables(e["ticker"], e["date"])
        except Exception:
            continue
        key = f'{e["ticker"]}_{e["date"]}'
        R, S, O = x["R"], x["S"], x["O"]
        if not with_rows:
            R = R.iloc[:0]; O = O.iloc[:0]
        if max_rows_per_event and with_rows and len(R) > max_rows_per_event:                         # seeded thinning with weight compensation (documented in the report when used)
            rng = np.random.default_rng(zlib.crc32(key.encode()))
            keep = rng.random(len(R)) < max_rows_per_event / len(R)
            R = R[keep].copy(); R["w"] = R["w"] * len(keep) / keep.sum()
        for T in (R, S, O):
            T["ev"] = key; T["ticker"] = e["ticker"]; T["date"] = e["date"]; T["year"] = e["year"]; T["first_seen"] = e["first_seen"]
        Rs.append(R); Ss.append(S); Os.append(O); M1[key] = x["m1"]
    R = pd.concat(Rs, ignore_index=True); S = pd.concat(Ss, ignore_index=True); O = pd.concat(Os, ignore_index=True)
    S["phase"] = phase_of(S["u"].to_numpy())
    R["flags"] = R["flags"].astype(np.int64)
    if not with_rows:
        return {"R": R, "S": S, "O": O, "M1": M1, "events": ev}
    R["phase"] = phase_of(R["u"].to_numpy())
    # --- derived row variables
    R["whole"], R["ladder"] = round_flags(R["price"], R["mid"])
    flow = R["flow60"].to_numpy()
    R["rel_flow"] = np.where(flow > 0, R["rem_usd"] / np.where(flow > 0, flow, 1.0), np.inf)
    R["rel_depth"] = R["rem_usd"] / R["depth2_usd"].where(R["depth2_usd"] > 0)
    side = R["side"].to_numpy()
    p = R["price"].to_numpy()
    d30 = np.where(side > 0, (R["mid30"] - p) / R["mid30"], (p - R["mid30"]) / R["mid30"]) * 1e4
    R["approach_bp"] = d30 - R["dist_bp"]                                            # > 0: the mid moved toward the order's price over the last 30 s
    R["approach_vol"] = R["approach_bp"] / (R["sigma_bp"] * np.sqrt(30.0))
    # --- placebo distance: the mid and sigma of the snapshot SHIFT later (circular within the event day)
    R["dist_vol_pl"] = np.nan
    R["approach_vol_pl"] = np.nan
    for key, g in R.groupby("ev", sort=False):
        s = S[S["ev"] == key]
        n = len(s)
        j = (g["snap"].to_numpy().astype(int) + SHIFT) % n
        mid_pl = s["mid"].to_numpy()[j]; sig_pl = s["sigma_bp"].to_numpy()[j]; mid30_pl = s["mid30"].to_numpy()[j]
        sd = g["side"].to_numpy(); pp = g["price"].to_numpy()
        d_pl = np.where(sd > 0, (mid_pl - pp) / mid_pl, (pp - mid_pl) / mid_pl) * 1e4
        d30_pl = np.where(sd > 0, (mid30_pl - pp) / mid30_pl, (pp - mid30_pl) / mid30_pl) * 1e4
        R.loc[g.index, "dist_vol_pl"] = d_pl / (sig_pl * np.sqrt(60.0))
        R.loc[g.index, "approach_vol_pl"] = (d30_pl - d_pl) / (sig_pl * np.sqrt(30.0))
    # --- outcomes of the next window
    f = R["flags"].to_numpy()
    R["y_fill"] = ((f & RP.B_FILL) > 0).astype(np.float64)
    R["y_mod"] = ((f & RP.B_MOD) > 0).astype(np.float64)
    R["y_gone"] = ((f & RP.B_GONE) > 0).astype(np.float64)
    R["y_pull"] = (((f & RP.B_CANCEL) > 0) & ((f & RP.B_GONE) > 0) & ((f & RP.B_FILL) == 0) & ((f & RP.B_MOD) == 0)).astype(np.float64)
    R["y_pcan"] = ((f & RP.B_PARTIAL_CANCEL) > 0).astype(np.float64)
    R["large"] = (R["rem_usd"] >= 5000.0) & (R["rel_flow"] >= 0.25)
    for c in R.columns:                                                              # memory: float32 for everything that does not need nanosecond-scale precision
        if R[c].dtype == np.float64 and c not in ("u", "w", "price", "rel_flow", "flow60", "rem_usd"):
            R[c] = R[c].astype(np.float32)
    return {"R": R, "S": S, "O": O, "M1": M1, "events": ev}
