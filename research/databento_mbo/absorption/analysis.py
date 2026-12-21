"""Bid absorption on the Nasdaq book: firing selection, gates, and the pre-registered read (config/mbo_absorption.json, including its amendments_before_any_read).

Input: Terminal datasets (models/_dataset.py) built with dataset_spec(), one row per second from each event's +30% crossing to 2,100 s after it.

    python research/databento_mbo/absorption/analysis.py dev-check DATASET            counts, gates and label coverage only: no outcome statistic
    python research/databento_mbo/absorption/analysis.py read DATASET [LAG_DATASETS]  the registered read; refuses unless config/mbo_absorption.json hashes to CONFIG_SHA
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
POOL = REPO / "results" / "databento_mbo" / "absorption" / "pool.json"
OUT = REPO / "results" / "databento_mbo" / "absorption"
CONFIG_SHA = "21b402fc140c"          # config/mbo_absorption.json with its amendments_before_any_read, committed before the read
IND = "agent_mbo_absorption"
FEATURES = [f"{IND}.{o}" for w in (5, 10, 30) for o in (f"r{w}", f"held{w}", f"broke{w}")] + \
           [f"{IND}.{o}" for o in ("bq_start10", "book_ok", "nq_dev", "since_tau_s", "vol60", "nq_fill_usd", "cons_usd", "live")] + \
           ["spread_bps", "price"]
NAMES = [f.split(".")[-1] for f in FEATURES]
HORIZONS = (5, 30, 60, 300)
PRIMARY_H = 60
MID = {h: f"fwd_mid_bp_{h}" for h in HORIZONS}
CROSS = {h: f"fwd_take_bp_{h}_t10000" for h in HORIZONS}
STACK_BP, STACK_CENTS = 70.98, 2.512
SEED, N_BOOT, N_PERM = 20261220, 10_000, 1_000
SHIFT_S = 900
WINDOW_END_S = 1800
H1_END = "2023-07-01"


def dataset_spec(name: str, lag_ms: float = 500.0) -> dict:
    return {"name": name, "features": FEATURES,
            "labels": [{"kind": "fwd_mid_bp", "horizon_s": h} for h in HORIZONS] +
                      [{"kind": "fwd_take_bp", "horizon_s": h, "take_bp": 10000, "entry_delay_ms": 500} for h in HORIZONS],
            "step_s": 1, "session": "all", "lag_ms": lag_ms, "window": {"anchor": "tau", "start_s": 0, "end_s": 2100},
            "doc": "Bid absorption (config/mbo_absorption.json). fwd_take_bp with an unreachable 10,000 bp take = buy at the ask 500 ms after g, sell at the bid h later."}


DATASET_SPEC = {k: v for k, v in dataset_spec("x").items() if k != "name"}


def config_sha() -> str:
    return hashlib.sha256(CONFIG.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]


def load(name: str) -> pd.DataFrame:
    sys.path.insert(0, str(REPO))
    from Terminal.replay_terminal.models import _dataset as D
    df, _ = D.load(name)
    df = df.rename(columns={f"x{k}": NAMES[k] for k in range(len(NAMES))})
    return df.sort_values(["ticker", "date", "t_ms"], ignore_index=True)


# ------------------------------------------------------------------------------------------------ firings and gates
def firings(df: pd.DataFrame, window: int = 10, ratio: float = 1.0, shift_s: int = 0) -> pd.DataFrame:
    """One row per firing: detection on the row at t_det, outcome (labels, strata) from the row at t_out = t_det + shift_s. Deduplicated per event-day and kind on
    t_det (the next firing >= window s later). shift_s = 0 is the study; shift_s = 900 is the time-shift placebo."""
    det_cols = [f"r{window}", f"held{window}", f"broke{window}", "book_ok", "nq_dev", "since_tau_s"]
    det = df[["ticker", "date", "t_ms"] + det_cols].copy()
    if shift_s:
        det["t_ms"] = det["t_ms"] + shift_s * 1000.0
        lab = df.drop(columns=det_cols)
        m = lab.merge(det, on=["ticker", "date", "t_ms"], how="inner")
        m["t_det"] = m["t_ms"] - shift_s * 1000.0
        in_win = m["since_tau_s"].between(0, 2100 - shift_s)
    else:
        m = df.copy()
        m["t_det"] = m["t_ms"]
        in_win = m["since_tau_s"].between(0, WINDOW_END_S)
    base = (m[f"r{window}"] >= ratio) & in_win
    out = []
    for kind, col in (("absorb", f"held{window}"), ("broken", f"broke{window}")):
        f = m[base & (m[col] == 1)].copy()
        f["kind"] = kind
        keep = np.zeros(len(f), bool)
        td = f["t_det"].to_numpy()
        for _, idx in f.groupby(["ticker", "date"], sort=False).indices.items():
            last = -np.inf
            for j in idx:
                if td[j] >= last + window * 1000.0:
                    keep[j] = True
                    last = td[j]
        out.append(f[keep])
    fi = pd.concat(out, ignore_index=True)
    fi["t_out"] = fi["t_ms"]
    return fi


def dead_times(df: pd.DataFrame) -> dict:
    """Per event-day, the row times inside a halt: `live` blank after the day's book has started."""
    out = {}
    for key, d in df.groupby(["ticker", "date"], sort=False):
        started = d["bq_start10"].notna().cummax().to_numpy() | d["live"].notna().cummax().to_numpy()
        out[key] = np.sort(d["t_ms"].to_numpy()[d["live"].isna().to_numpy() & started])
    return out


def gates(fi: pd.DataFrame, dead: dict, window: int = 10, last_h: int = 300) -> pd.DataFrame:
    fi = fi.copy()
    fi["g_book"] = fi["book_ok"] == 1
    fi["g_venue"] = fi["nq_dev"].abs() <= 100
    ok = np.ones(len(fi), bool)
    tdet, tout = fi["t_det"].to_numpy(), fi["t_out"].to_numpy()
    for key, idx in fi.groupby(["ticker", "date"], sort=False).indices.items():
        dt = dead.get(key)
        if dt is None or not dt.size:
            continue
        lo = np.searchsorted(dt, tdet[idx] - window * 1000.0, "left")
        hi = np.searchsorted(dt, tout[idx] + last_h * 1000.0, "right")
        ok[idx] = hi <= lo
    fi["g_halt"] = ok
    fi["passes"] = fi["g_book"] & fi["g_venue"] & fi["g_halt"]
    return fi


# ------------------------------------------------------------------------------------------------ statistics
def boot_cluster(sums: np.ndarray, counts: np.ndarray, rng, n: int = N_BOOT) -> tuple[float, float, float]:
    """Mean of a quantity summed per ticker (sums) over its units per ticker (counts), with a ticker-clustered percentile interval."""
    k = len(sums)
    if k == 0 or counts.sum() == 0:
        return np.nan, np.nan, np.nan
    est = sums.sum() / counts.sum()
    w = rng.multinomial(k, np.full(k, 1.0 / k), size=n).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        b = (w @ sums) / (w @ counts)
    lo, hi = np.nanpercentile(b, [2.5, 97.5])
    return float(est), float(lo), float(hi)


def day_contrast(fi: pd.DataFrame, label: str) -> pd.DataFrame:
    """Per event-day with both kinds: mean label after absorption minus after a broken bid."""
    k = fi[fi["passes"] & fi[label].notna()]
    g = k.groupby(["ticker", "date", "kind"])[label].agg(["mean", "size"]).unstack("kind")
    g = g.dropna(subset=[("mean", "absorb"), ("mean", "broken")])
    return pd.DataFrame({"ticker": g.index.get_level_values(0), "date": g.index.get_level_values(1),
                         "contrast": (g[("mean", "absorb")] - g[("mean", "broken")]).to_numpy(),
                         "n_absorb": g[("size", "absorb")].to_numpy(), "n_broken": g[("size", "broken")].to_numpy()}).reset_index(drop=True)


def summarize_days(dc: pd.DataFrame, rng) -> dict:
    if not len(dc):
        return {"n_event_days": 0, "n_tickers": 0, "mean": None, "lo": None, "hi": None}
    t = dc.groupby("ticker")["contrast"].agg(["sum", "size"])
    est, lo, hi = boot_cluster(t["sum"].to_numpy(), t["size"].to_numpy().astype(float), rng)
    return {"n_event_days": int(len(dc)), "n_tickers": int(len(t)), "mean": est, "lo": lo, "hi": hi, "median": float(dc["contrast"].median()),
            "n_absorb_firings": int(dc["n_absorb"].sum()), "n_broken_firings": int(dc["n_broken"].sum())}


def summarize_firings(v: pd.Series, tick: pd.Series, rng, minus: float = 0.0) -> dict:
    ok = v.notna()
    v, tick = v[ok] - minus, tick[ok]
    if not len(v):
        return {"n_firings": 0}
    t = v.groupby(tick).agg(["sum", "size"])
    est, lo, hi = boot_cluster(t["sum"].to_numpy(), t["size"].to_numpy().astype(float), rng)
    return {"n_firings": int(len(v)), "n_tickers": int(len(t)), "mean": est, "lo": lo, "hi": hi, "median": float(v.median())}


def derange(fi: pd.DataFrame, label: str, rng) -> pd.DataFrame:
    """Shuffle absorb / broken among each event-day's kept firings that have the label (counts per day preserved)."""
    k = fi[fi["passes"] & fi[label].notna()].copy()
    kinds = k["kind"].to_numpy().copy()
    for _, idx in k.groupby(["ticker", "date"], sort=False).indices.items():
        kinds[idx] = rng.permutation(kinds[idx])
    k["kind"] = kinds
    return k


def perm_p(fi: pd.DataFrame, label: str, observed: float, rng, n: int = N_PERM) -> float:
    k = fi[fi["passes"] & fi[label].notna()]
    both = k.groupby(["ticker", "date"])["kind"].transform("nunique") == 2
    k = k[both]
    if not len(k):
        return float("nan")
    y = k[label].to_numpy()
    a = (k["kind"] == "absorb").to_numpy()
    groups = list(k.groupby(["ticker", "date"], sort=False).indices.values())
    hits = 0
    for _ in range(n):
        vals = []
        for idx in groups:
            ai = rng.permutation(a[idx])
            vals.append(y[idx][ai].mean() - y[idx][~ai].mean())
        if abs(np.mean(vals)) >= abs(observed) - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


# ------------------------------------------------------------------------------------------------ dev check (counts only)
def dev_check(name: str) -> dict:
    df = load(name)
    dead = dead_times(df)
    has_book = df.groupby(["ticker", "date"])["live"].apply(lambda s: s.notna().any())
    rep = {"dataset": name, "config_sha": config_sha(), "event_days": int(len(has_book)), "event_days_with_book": int(has_book.sum()),
           "rows": int(len(df)), "rows_in_window": int(df["since_tau_s"].between(0, WINDOW_END_S).sum()), "cells": {}}
    for w in (5, 10, 30):
        for r in (0.5, 1.0, 2.0):
            fi = gates(firings(df, w, r), dead, w)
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
            c["label_blank_share"] = {col: round(float(kept[col].isna().mean()), 4) if len(kept) else None for col in kept.columns if col.startswith("fwd_")}
            rep["cells"][f"w{w}_r{r:g}"] = c
    return rep


# ------------------------------------------------------------------------------------------------ the registered read
def _slices(df: pd.DataFrame) -> dict:
    pool_days = df[["ticker", "date"]].drop_duplicates()
    h1_tickers = set(pool_days.loc[pool_days["date"] < H1_END, "ticker"])
    return {"H1": lambda x: x[x["date"] < H1_END],
            "H2": lambda x: x[x["date"] >= H1_END],
            "H2_first_seen": lambda x: x[(x["date"] >= H1_END) & ~x["ticker"].isin(h1_tickers)]}


def read(name: str, lag_datasets: dict | None = None) -> dict:
    if config_sha() != CONFIG_SHA:
        raise SystemExit(f"config/mbo_absorption.json hashes to {config_sha()}, not the pinned {CONFIG_SHA}: the read refuses to run on a different registration")
    df = load(name)
    dead = dead_times(df)
    sl = _slices(df)
    rep = {"dataset": name, "config_sha": CONFIG_SHA, "rows": int(len(df)), "event_days": int(df.groupby(["ticker", "date"]).ngroups),
           "event_days_with_book": int(df.groupby(["ticker", "date"])["live"].apply(lambda s: s.notna().any()).sum())}

    fi = gates(firings(df, 10, 1.0), dead, 10)
    # gates
    rep["gates"] = {}
    for s, f in sl.items():
        x = f(fi)
        rep["gates"][s] = {k: {"firings": int((x["kind"] == k).sum()), "removed_book": int((~x.loc[x["kind"] == k, "g_book"]).sum()),
                               "removed_venue": int((~x.loc[x["kind"] == k, "g_venue"]).sum()), "removed_halt": int((~x.loc[x["kind"] == k, "g_halt"]).sum()),
                               "kept": int(x.loc[x["kind"] == k, "passes"].sum())} for k in ("absorb", "broken")}
    # primary and secondary horizons
    rep["contrast"] = {}
    for h in HORIZONS:
        for s, f in sl.items():
            dc = day_contrast(f(fi), MID[h])
            rep["contrast"][f"{s}_h{h}"] = summarize_days(dc, np.random.default_rng([SEED, h, len(s)]))
    # derangement p for the primary
    rep["perm_p"] = {s: perm_p(f(fi), MID[PRIMARY_H], rep["contrast"][f"{s}_h{PRIMARY_H}"]["mean"] or 0.0, np.random.default_rng([SEED, 7, len(s)]))
                     for s, f in sl.items() if s != "H2_first_seen"}
    # time-shift placebo
    pl = gates(firings(df, 10, 1.0, shift_s=SHIFT_S), dead, 10)
    rep["placebo_shift900"] = {s: summarize_days(day_contrast(f(pl), MID[PRIMARY_H]), np.random.default_rng([SEED, 9, len(s)])) for s, f in sl.items()}
    # positive synthetic (planted +30 bp on deranged labels) and oracle
    rep["planted30"], rep["oracle"] = {}, {}
    for s, f in sl.items():
        x = derange(f(fi), MID[PRIMARY_H], np.random.default_rng([SEED, 11, len(s)]))
        x.loc[x["kind"] == "absorb", MID[PRIMARY_H]] += 30.0
        r = summarize_days(day_contrast(x, MID[PRIMARY_H]), np.random.default_rng([SEED, 12, len(s)]))
        r["recovered"] = bool(r["lo"] is not None and r["lo"] <= 30.0 <= r["hi"])
        rep["planted30"][s] = r
        y = f(fi).copy()
        y = y[~((y["kind"] == "absorb") & ~(y[MID[PRIMARY_H]] >= 0))]
        rep["oracle"][s] = summarize_days(day_contrast(y, MID[PRIMARY_H]), np.random.default_rng([SEED, 13, len(s)]))
    # null-parameter sweep
    rep["sweep"] = {}
    for w in (5, 10, 30):
        for r in (0.5, 1.0, 2.0):
            fw = fi if (w, r) == (10, 1.0) else gates(firings(df, w, r), dead, w)
            rep["sweep"][f"w{w}_r{r:g}"] = {s: summarize_days(day_contrast(f(fw), MID[PRIMARY_H]), np.random.default_rng([SEED, w, int(r * 10), len(s)]))
                                            for s, f in sl.items()}
    # unconditional baseline: absorption minus every window row of the same event-day
    rep["vs_unconditional"] = {}
    win = df[df["since_tau_s"].between(0, WINDOW_END_S)]
    base = win.groupby(["ticker", "date"])[MID[PRIMARY_H]].mean().rename("base")
    for s, f in sl.items():
        a = f(fi)
        a = a[a["passes"] & (a["kind"] == "absorb") & a[MID[PRIMARY_H]].notna()]
        g = a.groupby(["ticker", "date"])[MID[PRIMARY_H]].mean().to_frame("abs").join(base, how="inner")
        dc = pd.DataFrame({"ticker": g.index.get_level_values(0), "contrast": (g["abs"] - g["base"]).to_numpy(), "n_absorb": 1, "n_broken": 0})
        rep["vs_unconditional"][s] = summarize_days(dc, np.random.default_rng([SEED, 17, len(s)]))
    # trading gate (both readings, both halves)
    rep["trading"] = {}
    for s, f in sl.items():
        a = f(fi)
        a = a[a["passes"] & (a["kind"] == "absorb")]
        cross = summarize_firings(a[CROSS[PRIMARY_H]], a["ticker"], np.random.default_rng([SEED, 19, len(s)]))
        cross["mean_cents_approx"] = float((a[CROSS[PRIMARY_H]] * a["price"] / 100.0).mean()) if len(a) else None
        midnet = summarize_firings(a[MID[PRIMARY_H]], a["ticker"], np.random.default_rng([SEED, 23, len(s)]), minus=STACK_BP)
        rep["trading"][s] = {"realised_cross_bp": cross, "mid_minus_stack_bp": midnet,
                             "cross_by_horizon": {h: summarize_firings(a[CROSS[h]], a["ticker"], np.random.default_rng([SEED, 29, h, len(s)])) for h in HORIZONS}}
    # strata (descriptive: no p-values)
    rep["strata"] = strata(fi, df)
    # lag sweep
    rep["lag_sweep"] = {}
    for lag, ds in (lag_datasets or {}).items():
        d2 = load(ds)
        f2 = gates(firings(d2, 10, 1.0), dead_times(d2), 10)
        rep["lag_sweep"][str(lag)] = {s: summarize_days(day_contrast(f(f2), MID[PRIMARY_H]), np.random.default_rng([SEED, 31, int(lag), len(s)])) for s, f in sl.items()}
    rep["decision"] = decide(rep)
    return rep


def strata(fi: pd.DataFrame, df: pd.DataFrame) -> dict:
    k = fi[fi["passes"] & fi[MID[PRIMARY_H]].notna()].copy()
    sums = df.groupby(["ticker", "date"])[["nq_fill_usd", "cons_usd"]].sum()
    share = (sums["nq_fill_usd"] / sums["cons_usd"].where(sums["cons_usd"] > 0)).rename("nq_share")
    k = k.join(share, on=["ticker", "date"])
    k["half"] = np.where(k["date"] < H1_END, "H1", "H2")
    k["min_since"] = pd.cut(k["since_tau_s"], [-1, 300, 900, 1800], labels=["0-5", "5-15", "15-30"])
    k["vol_t"] = pd.qcut(k["vol60"], 3, labels=["low", "mid", "high"])
    k["nq_t"] = pd.qcut(k["nq_share"], 3, labels=["low", "mid", "high"])
    k["spread_t"] = pd.qcut(k["spread_bps"], 3, labels=["low", "mid", "high"])
    k["sub_dollar"] = np.where(k["price"] < 1.0, "<$1", ">=$1")
    tod = (k["t_out"] / 3.6e6)
    k["session"] = np.where((tod >= 5.5) & (tod < 12.0), "rth", "extended")
    out = {}
    for col in ("min_since", "vol_t", "nq_t", "spread_t", "sub_dollar", "session"):
        rows = []
        for (half, lev), g in k.groupby(["half", col], observed=True):
            a, b = g[g["kind"] == "absorb"], g[g["kind"] == "broken"]
            rows.append({"half": half, "level": str(lev), "n_absorb": int(len(a)), "n_broken": int(len(b)), "tickers": int(g["ticker"].nunique()),
                         "mean_absorb": float(a[MID[PRIMARY_H]].mean()) if len(a) else None, "mean_broken": float(b[MID[PRIMARY_H]].mean()) if len(b) else None,
                         "diff": float(a[MID[PRIMARY_H]].mean() - b[MID[PRIMARY_H]].mean()) if len(a) and len(b) else None})
        out[col] = rows
    return out


def decide(rep: dict) -> dict:
    c = {s: rep["contrast"][f"{s}_h{PRIMARY_H}"] for s in ("H1", "H2", "H2_first_seen")}
    stops = []
    for s in ("H1", "H2"):
        if c[s]["n_tickers"] < 100:
            stops.append(f"{s}: {c[s]['n_tickers']} tickers with a paired event-day, below 100")
        if not rep["planted30"][s]["recovered"]:
            stops.append(f"{s}: planted +30 bp not recovered within its interval")
        g = rep["gates"][s]
        fired = sum(g[k]["firings"] for k in g)
        kept = sum(g[k]["kept"] for k in g)
        if fired and kept < 0.5 * fired:
            stops.append(f"{s}: gates removed more than half of the firings")
    supported = all(c[s]["lo"] is not None and c[s]["lo"] > 0 and c[s]["mean"] >= 10 for s in ("H1", "H2")) and (c["H2_first_seen"]["mean"] or 0) > 0
    disagree = any(c[s]["mean"] is None for s in ("H1", "H2")) or np.sign(c["H1"]["mean"]) != np.sign(c["H2"]["mean"])
    cross_zero = any(c[s]["lo"] is None or c[s]["lo"] <= 0 <= c[s]["hi"] for s in ("H1", "H2"))
    t = rep["trading"]
    gate = all(t[s][m]["n_firings"] and t[s][m]["mean"] > 0 and t[s][m]["lo"] > 0 for s in ("H1", "H2") for m in ("realised_cross_bp", "mid_minus_stack_bp"))
    if stops:
        verdict = "inconclusive (hard stop)"
    elif supported:
        verdict = "measurement supported"
    elif cross_zero or disagree:
        verdict = "measurement not supported"
    elif all(c[s]["hi"] < 0 for s in ("H1", "H2")):
        verdict = ("measurement not supported: the contrast is NEGATIVE in both halves (both intervals below 0), the opposite of the registered direction; "
                   "the registration names no outcome for this case, so it is reported as observed")
    else:
        verdict = "measurement not supported (the interval excludes 0 but the effect is below the +10 bp minimum or the first-seen repeat disagrees)"
    return {"hard_stops": stops, "verdict": verdict, "trading_gate_passes": bool(gate and not stops)}


if __name__ == "__main__":
    mode, name = sys.argv[1], sys.argv[2]
    if mode == "dev-check":
        print(json.dumps(dev_check(name), indent=1))
    elif mode == "read":
        lags = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        rep = read(name, lags)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "read.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
        print(json.dumps(rep["decision"], indent=1))
    else:
        raise SystemExit(__doc__)
