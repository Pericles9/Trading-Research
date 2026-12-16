"""Q3: does the resting size / age structure of the Nasdaq book at distance d (vol-normalised bands) predict the consolidated mid's forward return and
excursion beyond touch imbalance and trailing return? One feature at a time, baselines always in the regression, every cell reported (none selected).

    from research.databento_mbo.resting_orders import data, q3
    D = data.load("stage1"); F = q3.frame(D); T = q3.cells(F)
Timing: features are as of snapshot u (the book through ts_recv <= u). Decision = u + 0.5 s (signal lag), entry anchor = the consolidated mid at u + 1 s
(order latency 0.5 s), outcome = ln(mid(u + 1 + h) / mid(u + 1)) in bp, plus max / min of the mid over [u + 1, u + 1 + h]. Mid is the last valid consolidated quote as of each second.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data as DT, stats as ST

HORIZONS = (10, 60, 300)
BANDS = ("<0.5", "0.5-1", "1-2", "2-4", "4-8", ">=8")
SIDES = ("bid", "ask")
FEATS = ("rel", "aged", "age")
BASE = ["ret60", "imb1", "imbq", "logsig", "logspr", "logflow", "tod", "tod2"]      # tod / tod2 and logflow, event-day fixed effects and a cross-day placebo added 2026-12-15 after the first stage-1 controls (REPORT: Deviations)
QDEV_GATE = 100.0
FLOW_FLOOR = 100.0


def frame(D: dict) -> pd.DataFrame:
    S = D["S"].copy()
    parts = []
    for ev, s in S.groupby("ev", sort=False):
        m1 = D["M1"][ev]; n = len(m1)
        s = s.copy(); u = s["u"].to_numpy(); j = np.floor(u).astype(int)
        e = j + 1
        mid0 = np.where(e < n, m1[np.minimum(e, n - 1)], np.nan)
        for h in HORIZONS:
            y = np.full(len(s), np.nan); mx = np.full(len(s), np.nan); mn = np.full(len(s), np.nan)
            for i in range(len(s)):
                if e[i] + h < n and np.isfinite(mid0[i]) and mid0[i] > 0:
                    w = m1[e[i]: e[i] + h + 1]
                    if np.isfinite(w[-1]):
                        y[i] = 1e4 * np.log(w[-1] / mid0[i])
                    if np.isfinite(w).any():
                        mx[i] = 1e4 * np.log(np.nanmax(w) / mid0[i]); mn[i] = 1e4 * np.log(np.nanmin(w) / mid0[i])
            s[f"y{h}"] = y; s[f"mx{h}"] = mx; s[f"mn{h}"] = mn
            for c in (f"y{h}", f"mx{h}", f"mn{h}"):                                   # secondary placebo: the snapshot SHIFT later, same event day (circular): NOT a null for persistent state
                s[c + "_sh"] = np.roll(s[c].to_numpy(), -DT.SHIFT)
        prev = np.where(j - 60 >= 0, m1[np.maximum(j - 60, 0)], np.nan)
        s["ret60"] = 1e4 * np.log(s["mid"].to_numpy() / prev)
        parts.append(s)
    F = pd.concat(parts, ignore_index=True)
    # primary placebo: each event-day's features paired with ANOTHER event-day's outcomes at the same time of day (seeded derangement over event-days)
    evs = list(F["ev"].unique()); rng = np.random.default_rng(ST.SEED); order = rng.permutation(len(evs))
    partner = {evs[order[i]]: evs[order[(i + 1) % len(evs)]] for i in range(len(evs))}
    byev = {e: g for e, g in F.groupby("ev", sort=False)}
    for h in HORIZONS:
        for c in (f"y{h}", f"mx{h}", f"mn{h}"):
            col = np.full(len(F), np.nan)
            for e, g in byev.items():
                pg = byev[partner[e]]
                if len(pg) == len(g):
                    col[g.index.to_numpy()] = pg[c].to_numpy()
            F[c + "_pl"] = col
    F["imb1"] = (F["db1"] - F["da1"]) / (F["db1"] + F["da1"])
    F["imbq"] = (F["bq1"] - F["aq1"]) / (F["bq1"] + F["aq1"])
    F["logsig"] = np.log(F["sigma_bp"].where(F["sigma_bp"] > 0)); F["logflow"] = np.log(np.maximum(F["flow60"], FLOW_FLOOR)); F["tod"] = F["u"] / 3600.0 - 5.5; F["tod2"] = F["tod"] ** 2; F["logspr"] = np.log(F["spread_bp"].where(F["spread_bp"] > 0))
    F["qdev"] = ((F["bid1"] + F["ask1"]) / 2.0 / F["mid"] - 1.0) * 1e4
    flow = np.maximum(F["flow60"].to_numpy(), FLOW_FLOOR)
    for sd in SIDES:
        for b in range(6):
            usd = F[f"{sd}_b{b}_usd"]
            with np.errstate(invalid="ignore", divide="ignore"):
                F[f"{sd}_b{b}_rel"] = np.log1p(usd / flow)
                F[f"{sd}_b{b}_aged"] = F[f"{sd}_b{b}_aged_usd"] / usd.where(usd > 0)
                F[f"{sd}_b{b}_age"] = np.log1p(F[f"{sd}_b{b}_age_usd"] / usd.where(usd > 0))
    F["valid"] = F[["mid", "sigma_bp", "bid1", "ask1"]].notna().all(axis=1) & (F["qdev"].abs() <= QDEV_GATE) & F[BASE].notna().all(axis=1)
    return F


def gate_report(F: pd.DataFrame, phases=("open", "mid", "late")) -> dict:
    d = F[F["phase"].isin(phases)]
    return dict(n_snapshots=int(len(d)), n_valid=int(d["valid"].sum()), n_no_mid_or_sigma=int((d[["mid", "sigma_bp"]].isna().any(axis=1)).sum()),
                n_no_touch=int(d[["bid1", "ask1"]].isna().any(axis=1).sum()), n_qdev_gt_gate=int((d["qdev"].abs() > QDEV_GATE).sum()),
                n_events=int(d["ev"].nunique()), n_tickers=int(d["ticker"].nunique()))


def _demean(d: pd.DataFrame, cols) -> pd.DataFrame:
    """Event-day fixed effects: subtract the event-day mean (within the rows of this cell) from every column; the regression then needs no constant."""
    g = d.groupby("ev", sort=False)
    out = d.copy()
    for c in cols:
        out[c] = d[c] - g[c].transform("mean")
    return out


def _fit(d: pd.DataFrame, feat: str, ycol: str, pl: bool, base=None) -> dict:
    base = BASE if base is None else base
    d = d[d[feat].notna() & d[ycol].notna()]
    nan = dict(coef=np.nan, lo=np.nan, hi=np.nan, n=int(len(d)), tickers=int(d["ticker"].nunique()), rho=np.nan, rho_lo=np.nan, rho_hi=np.nan)
    if len(d) < 200 or d[feat].std() == 0:
        return nan
    d = _demean(d, base + [feat, ycol])
    f = d[feat].to_numpy(); sd = f.std()
    if not sd > 0:
        return nan
    z = f / sd                                                                       # demeaned, then scaled to 1 SD of the within-event-day feature
    X = np.column_stack([d[c].to_numpy() for c in base] + [z])
    r = ST.ols_boot(X, d[ycol].to_numpy(), d["ticker"].to_numpy(), X.shape[1] - 1, reps=300)
    sp = ST.spearman_boot(f, d[ycol].to_numpy(), d["ticker"].to_numpy(), reps=300)         # rank correlation of the within-event-day deviations (no baselines)
    r.update(rho=sp["rho"], rho_lo=sp["lo"], rho_hi=sp["hi"])
    return r


def cells(F: pd.DataFrame, phases=("open", "mid", "late"), first_seen_only=False, outcomes=("y", "mx", "mn")) -> pd.DataFrame:
    """Every (side, band, feature, horizon, outcome) cell, real pairing and the time-shifted placebo. coef is in bp of outcome per 1 SD of the feature."""
    d = F[F["valid"] & F["phase"].isin(phases)]
    if first_seen_only: d = d[d["first_seen"]]
    rows = []
    for h in HORIZONS:
        for oc in outcomes:
            for sd in SIDES:
                for b in range(6):
                    for ft in FEATS:
                        col = f"{sd}_b{b}_{ft}"
                        for pl in (False, True):
                            y = f"{oc}{h}" + ("_pl" if pl else "")
                            r = _fit(d, col, y, pl)
                            rows.append(dict(horizon=h, outcome=oc, side=sd, band=BANDS[b], feature=ft, placebo=pl, **r))
    return pd.DataFrame(rows)


def controls(F: pd.DataFrame, phases=("open", "mid", "late"), first_seen_only=False) -> pd.DataFrame:
    """Positive control: trailing log sigma predicts |forward return| (volatility clustering), same baselines (without sigma), event-day FE. Placebo pairing alongside."""
    d = F[F["valid"] & F["phase"].isin(phases)]
    if first_seen_only: d = d[d["first_seen"]]
    base = [c for c in BASE if c != "logsig"]
    rows = []
    for h in HORIZONS:
        for suf, lab in (("", "positive: logsig -> |y|"), ("_pl", "negative: logsig -> |y of another event-day, same time of day|"),
                         ("_sh", "secondary (not a null): logsig -> |y 30 min later, same day|")):
            pl = suf != ""
            dd = d.assign(ya=d[f"y{h}{suf}"].abs())
            r = _fit(dd, "logsig", "ya", pl, base=base)
            rows.append(dict(control=lab, horizon=h, **r))
    return pd.DataFrame(rows)


def baseline_models(F: pd.DataFrame, phases=("open", "mid", "late")) -> pd.DataFrame:
    """The baseline-only regression (context): each baseline's coefficient per 1 SD (within event-day), no book features."""
    d = F[F["valid"] & F["phase"].isin(phases)]
    rows = []
    for h in HORIZONS:
        dd = d[d[f"y{h}"].notna()]
        dd = _demean(dd, BASE + [f"y{h}"])
        sdv = {c: dd[c].std() for c in BASE}
        X = np.column_stack([dd[c].to_numpy() / sdv[c] for c in BASE])
        for j, c in enumerate(BASE):
            r = ST.ols_boot(X, dd[f"y{h}"].to_numpy(), dd["ticker"].to_numpy(), j, reps=300)
            rows.append(dict(horizon=h, baseline=c, **r))
    return pd.DataFrame(rows)


def quintiles(F: pd.DataFrame, side: str, band: int, feat: str, h: int, oc: str, phases=("open", "mid", "late"), pl=False, first_seen_only=False) -> pd.DataFrame:
    d = F[F["valid"] & F["phase"].isin(phases)]
    if first_seen_only: d = d[d["first_seen"]]
    col = f"{side}_b{band}_{feat}"; y = f"{oc}{h}" + ("_pl" if pl else "")
    t = ST.bin_means(d[col].to_numpy(), d[y].to_numpy(), d["ticker"].to_numpy())
    t.insert(0, "cell", f"{col}|{y}")
    return t
