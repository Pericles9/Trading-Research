"""E2 shared code: load the stage-A event caches, build the lattice table (book columns, gate, alarm score), and (stage B only) the outcomes.
Definitions are those of results/databento_mbo/book_cost_risk/e2_PLAN.md. Outcome functions are only called AFTER E2_FROZEN.md exists."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("E:/Trading Research")
sys.path.insert(0, str(Path(__file__).parent))
import e2_build as B   # noqa: E402

RES = ROOT / "results/databento_mbo/book_cost_risk"
ART = RES / "e2_artifacts"
FROZEN_JSON = ART / "e2_frozen.json"
NLAT = B.NLAT
LAT_S = B.RTH_LO_S + 10 * np.arange(NLAT)              # seconds since 04:00 of lattice point k
QDEV_GATE = 100.0
HORIZONS = (10, 60)


def lattice_arrays(z) -> dict:
    """Per-event lattice arrays from a stage-A cache (book columns, gate pieces, trailing vols). No outcome."""
    m1, sp1 = z["m1"], z["sp1"]
    r = np.diff(np.log(m1))                                      # r[j]: change from second j to j+1
    fin = np.isfinite(r)
    r0 = np.where(fin, r, 0.0)
    cs2 = np.concatenate([[0.0], np.cumsum(r0 * r0)])
    cn = np.concatenate([[0], np.cumsum(fin)])
    jj = LAT_S.astype(np.int64)
    lo = jj - 60
    n60 = cn[jj] - cn[lo]
    rv60 = np.where(n60 == 60, np.sqrt(np.maximum(cs2[jj] - cs2[lo], 0.0) / 60.0) * 1e4, np.nan)     # RMS of the 60 changes ending at the second of u, bp per sqrt(s)
    mid_u, bid1, ask1 = z["mid_u"], z["bid1"], z["ask1"]
    with np.errstate(invalid="ignore", divide="ignore"):
        qdev = ((bid1 + ask1) / 2.0 / mid_u - 1.0) * 1e4
        A = z["Dn"] / z["Dp"] - 1.0
        S = z["spr_u"] / z["spr_p"]
    g = dict(
        no_mid_or_sigma=~(np.isfinite(mid_u) & np.isfinite(z["sig_u"])),
        no_touch=~(np.isfinite(bid1) & np.isfinite(ask1)),
        qdev_gt_gate=~(np.abs(qdev) <= QDEV_GATE),
        no_spread=~(np.isfinite(z["spr_u"]) & (z["spr_u"] > 0)),
        no_prev_depth=~(np.isfinite(z["Dp"]) & (z["Dp"] > 0) & np.isfinite(z["Dn"])),
        no_rv60=~np.isfinite(rv60),
    )
    valid = ~np.logical_or.reduce(list(g.values()))
    return dict(A=np.where(valid, A, np.nan), S=np.where(valid & np.isfinite(S) & (z["spr_p"] > 0), S, np.nan), rv60=rv60, sig=z["sig_u"], valid=valid,
                Dn=z["Dn"], Dp=z["Dp"], spr_u=z["spr_u"], gate=g)


def load_slice(which: str, with_gate=True) -> dict:
    """Concatenate the lattice arrays of every cached event-day of 'develop' (2020-22) or 'check' (2023). Returns dict of arrays + event table + gate counts."""
    ev = B.events(which)
    rows, evrows, gate_tot, failed = [], [], {}, []
    for ie, e in enumerate(ev):
        cp = B.cache_path(e["ticker"], e["date"])
        if not cp.is_file():
            failed.append(f'{e["ticker"]}_{e["date"]}')
            continue
        assert B.LO_DATE <= e["date"] <= B.HI_DATE
        z = np.load(cp)
        L = lattice_arrays(z)
        n = NLAT
        for c, v in L["gate"].items():
            gate_tot[c] = gate_tot.get(c, 0) + int(v.sum())
        rows.append((len(evrows), e, L, z))
        evrows.append(dict(ev=f'{e["ticker"]}_{e["date"]}', ticker=e["ticker"], date=e["date"], year=e["year"], first_seen=bool(e["first_seen"])))
    return dict(rows=rows, events=pd.DataFrame(evrows), gate=gate_tot, failed=failed)


def stack(sl: dict, keys=("A", "S", "rv60", "sig", "valid")) -> dict:
    out = {k: np.concatenate([L[k] for _, _, L, _ in sl["rows"]]) for k in keys}
    n = len(sl["rows"])
    out["ev_i"] = np.repeat(np.arange(n), NLAT)
    out["k"] = np.tile(np.arange(NLAT), n)
    return out


# --------------------------------------------------------------------------------- stage B (outcomes) -- only after E2_FROZEN.md exists
def outcomes(z, L, h: int) -> dict:
    """O_minexc, O_rvratio, O_spreadw at horizon h for the lattice of one event-day; reference tau0 = u + 1 s."""
    assert FROZEN_JSON.is_file(), "outcomes may only be computed after the detector is frozen (E2_FROZEN.md)"
    m1, sp1 = z["m1"], z["sp1"]
    jj = LAT_S.astype(np.int64)
    e0 = jj + 1
    n = len(m1)
    ok = e0 + h < n
    ref = np.where(ok, m1[np.minimum(e0, n - 1)], np.nan)
    # min over [tau0, tau0 + h] of the 1 s mid (nan if any second in the window has no quote -> use nanmin over finite seconds, as the resting-order Q3 does)
    from numpy.lib.stride_tricks import sliding_window_view
    W = sliding_window_view(np.concatenate([m1, np.full(h + 1, np.nan)]), h + 1)[e0]            # (NLAT, h + 1), window starts at e0
    with np.errstate(all="ignore"):
        mn = np.nanmin(np.where(np.isfinite(W), W, np.inf), axis=1)
    mn = np.where(np.isfinite(mn) & ok & (ref > 0), mn, np.nan)
    minexc = 1e4 * np.log(mn / ref)
    r = np.diff(np.log(m1))                                                                      # r[j]: second j -> j + 1
    Rw = sliding_window_view(np.concatenate([r, np.full(h, np.nan)]), h)[e0]                    # changes e0 .. e0 + h - 1 : (tau0, tau0 + h]
    fwd = np.where(np.isfinite(Rw).all(axis=1) & ok, np.sqrt((Rw ** 2).mean(axis=1)) * 1e4, np.nan)
    rv60 = L["rv60"]
    rvratio = np.where(rv60 > 0, fwd / np.where(rv60 > 0, rv60, 1.0), np.nan)
    s0 = np.where(ok, sp1[np.minimum(e0, n - 1)], np.nan)
    s1 = np.where(ok, sp1[np.minimum(e0 + h, n - 1)], np.nan)
    spreadw = np.where((s0 > 0) & (s1 > 0), s1 / np.where(s0 > 0, s0, 1.0), np.nan)
    return dict(minexc=minexc, rvratio=rvratio, spreadw=spreadw)
