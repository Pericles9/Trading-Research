"""Analysis of the level-crossing rows (config/level_crossings.json). Everything is a mean / share with a ticker-clustered bootstrap interval (resampling whole tickers),
repeated on first-seen tickers. Nothing is fitted except the one descriptive logistic of question C (pre-named terms, no selection).

    from lc_analysis import load, prep, tables
    df = prep(load(["S1"], subset="dev"))
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import lc_lib as L

REPO = Path(__file__).resolve().parents[3]
ART = REPO / "results" / "databento_mbo" / "level_crossings" / "artifacts"
CFG = L.CFG
H1_EDGES = [0.0, 0.1, 0.5, 1.0, 2.0, 5.0, np.inf]
H1_LABELS = ["empty", "(0,.1]", "(.1,.5]", "(.5,1]", "(1,2]", "(2,5]", ">5"]
SEED = CFG["uncertainty"]["seed"]
REPS = CFG["uncertainty"]["bootstrap_reps"]
CLS_NAMES = {0: "held", 1: "failed", 2: "reject", 3: "stall"}


# ------------------------------------------------------------------------------------------------ loading and derived columns
def load(slices, subset: str | None = None, ids: list | None = None) -> pd.DataFrame:
    parts = []
    for sl in slices:
        ev = json.loads((ART / f"events_{sl}.json").read_text())
        for e in ev:
            if subset == "dev" and e["src"] != "dev":
                continue
            f = L.OUT / f"{e['ticker']}_{e['date']}_v{L.VERSION}.parquet"
            if not f.exists():
                continue
            d = pd.read_parquet(f)
            if d.empty:
                continue
            d["slice"] = sl
            d["first_seen"] = e["first_seen"]
            d["src"] = e["src"]
            parts.append(d)
    return pd.concat(parts, ignore_index=True)


def _h3(df: pd.DataFrame) -> np.ndarray:
    """Causal expanding percentile of the level's $ among earlier-that-day random-frame occupied levels of the same side (needs >= 50)."""
    out = np.full(len(df), np.nan)
    for (tk, dt, sd), g in df.groupby(["ticker", "date", "side"], sort=False):
        ref = g[(g.kind == "random") & (g.S_g > 0)]
        if len(ref) < 50:
            continue
        o = np.argsort(ref.g.values, kind="stable")
        rg = ref.g.values[o]
        ru = (ref.S_g.values * ref.P.values)[o]
        idx = np.flatnonzero(g.contact.values & (g.S_c_05.values > 0))
        pos = g.index.get_indexer(g.index[idx])
        ts = g.t_c.values[idx] - 500.0
        val = g.S_c_05.values[idx] * g.P.values[idx]
        k = np.searchsorted(rg, ts, side="right")
        for j in range(idx.size):
            if k[j] >= 50:
                out[df.index.get_indexer([g.index[idx[j]]])[0]] = float(np.mean(ru[: k[j]] < val[j]))
    return out


def prep(df: pd.DataFrame, h3: bool = True) -> pd.DataFrame:
    df = df.copy()
    c = df.contact.values
    P = df.P.values
    with np.errstate(invalid="ignore", divide="ignore"):
        for tag in ("0", "05", "2"):
            usd = df[f"S_c_{tag}"] * P
            fl = df[f"flow_c_{tag}"]
            df[f"H1_{tag}"] = np.where(df[f"S_c_{tag}"] <= 0, 0.0, np.where(fl > 0, usd / fl, np.inf))
        df["H1"] = df["H1_05"]
        df["S_usd_c"] = df.S_c_05 * P
        df["H1pm"] = np.where(df.S_c_05 + df.S_hi + df.S_lo <= 0, 0.0, np.where(df.flow60 > 0, (df.S_c_05 + df.S_hi + df.S_lo) * P / df.flow60, np.inf))
        df["H2"] = np.where(df.S_usd_c <= 0, 0.0, df.S_usd_c / df.dep2)
        df["H2b"] = np.where(df.S_usd_c <= 0, 0.0, df.S_usd_c / df.dep1)
        df["H1_placebo"] = np.where(df.S_c_placebo <= 0, 0.0, np.where(df.flow60 > 0, df.S_c_placebo * P / df.flow60, np.inf))
        df["support_x"] = np.where(df.flow60 > 0, df.opp1 / df.flow60, np.nan)
        df["beyond_x"] = np.where(df.flow60 > 0, df.beyond / df.flow60, np.nan)
        df["path_x_g"] = np.where(df.flow_g > 0, df.path_g / df.flow_g, np.nan)
        df["H1_g"] = np.where(df.S_g <= 0, 0.0, np.where(df.flow_g > 0, df.S_g * P / df.flow_g, np.inf))
        df["ft_next_heavy_u"] = np.where(np.isfinite(df.next_heavy_px_b), np.abs(np.log(df.next_heavy_px_b / P)) / df.u, np.nan)
        df["air_x"] = np.where(df.air_flow > 0, df.air_beyond / df.air_flow, np.nan)
    df["H1_bin"] = pd.cut(df.H1, H1_EDGES, labels=H1_LABELS[1:], right=True, include_lowest=False).astype(object)
    df.loc[df.H1 == 0, "H1_bin"] = "empty"
    df["dbin"] = pd.cut(df.d_u, [0.0, 1.0, 2.0, 3.01], labels=["0.5-1u", "1-2u", "2-3u"], right=False).astype(object)
    df["act_bin"] = pd.cut(df.act_rel, [-1e-9, 0.5, 1.5, np.inf], labels=["quiet<0.5", "normal", "busy>1.5"]).astype(object)
    df["Sbin"] = pd.cut(df.S_usd_c, [-1e-9, 0, 1e3, 5e3, 2e4, 1e5, np.inf], labels=["empty", "(0,1k]", "(1k,5k]", "(5k,20k]", "(20k,100k]", ">100k"]).astype(object)
    df["Nbin"] = pd.cut(df.N_c, [-1, 0, 1, 2, 5, 1e9], labels=["0", "1", "2", "3-5", "6+"]).astype(object)
    df["key"] = df.ticker + "|" + df.date + "|" + df.side.astype(str) + "|" + df.P.round(4).astype(str) + "|" + df.t_c.astype(str)
    df["distinct"] = c & ~df.duplicated("key")
    # primary mask: the pre-specified exclusions, each counted in `excl_counts`
    ask = df.side.values == 1
    inv = np.where(ask, df.nasdaq_ask > P + df.tick / 2, df.nasdaq_bid < P - df.tick / 2)
    df["x_nocls"] = c & (df.cls == 4)
    df["x_halt"] = c & df.halt_win
    df["x_spread"] = c & ~(df.spread_c_bp <= df.u * 1e4)
    df["x_qdev"] = c & ~(df.qdev_bp.abs() <= 100)
    df["x_inv"] = c & inv.astype(bool)
    df["prim"] = c & ~(df.x_nocls | df.x_halt | df.x_spread | df.x_qdev | df.x_inv)
    if h3:
        df["H3"] = _h3(df)
    return df


def excl_counts(df: pd.DataFrame) -> dict:
    c = df[df.contact]
    out = {"samples": int(len(df)), "contacts": int(len(c)), "contacts_distinct": int(c.drop_duplicates("key").shape[0])}
    for k in ("x_nocls", "x_halt", "x_spread", "x_qdev", "x_inv"):
        out[k] = int(c[k].sum())
    out["prim"] = int(c.prim.sum())
    return out


# ------------------------------------------------------------------------------------------------ clustered bootstrap helpers
def _codes(tickers: pd.Series):
    u, inv = np.unique(tickers.values.astype(str), return_inverse=True)
    return inv, len(u)


def cl_means(df: pd.DataFrame, bins: np.ndarray, vals: dict[str, np.ndarray], labels: list, reps: int = REPS, seed: int = SEED) -> pd.DataFrame:
    """Per bin: n, n_events, n_tickers, mean (ignoring NaN) and a 95% ticker-clustered bootstrap interval for each value array."""
    tc, T = _codes(df.ticker)
    B = len(labels)
    bi = np.array([labels.index(b) if b in labels else -1 for b in bins]) if bins.dtype == object else bins.astype(int)
    keep = bi >= 0
    rng = np.random.default_rng(seed)
    W = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64) if T > 1 else None
    rows = []
    ev = (df.ticker + "|" + df.date).values
    res = {}
    for name, v in vals.items():
        v = np.asarray(v, float)
        ok = keep & np.isfinite(v)
        S = np.zeros((T, B))
        C = np.zeros((T, B))
        np.add.at(S, (tc[ok], bi[ok]), v[ok])
        np.add.at(C, (tc[ok], bi[ok]), 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            m = S.sum(0) / C.sum(0)
            if W is not None:
                bm = (W @ S) / (W @ C)
                lo, hi = np.nanpercentile(bm, 2.5, axis=0), np.nanpercentile(bm, 97.5, axis=0)
            else:
                lo = hi = np.full(B, np.nan)
        res[name] = (m, lo, hi, C.sum(0))
    for b in range(B):
        sel = bi == b
        r = {"bin": labels[b], "n": int(sel.sum()), "n_events": int(len(set(ev[sel]))), "n_tickers": int(len(set(df.ticker.values[sel])))}
        for name, (m, lo, hi, cn) in res.items():
            r[name] = m[b]
            r[name + "_lo"] = lo[b]
            r[name + "_hi"] = hi[b]
            r[name + "_n"] = int(cn[b])
        rows.append(r)
    return pd.DataFrame(rows)


def outcome_by_bin(d: pd.DataFrame, col: str, labels: list, ask_only: bool = True) -> pd.DataFrame:
    """Class shares, dwell, forward cross returns and post-break follow-through per bin of `col`, on the primary sample."""
    d = d[d.prim & (d.side == 1 if ask_only else True)]
    cls = d.cls.values
    vals = {"p_held": (cls == 0).astype(float), "p_failed": (cls == 1).astype(float), "p_reject": (cls == 2).astype(float), "p_stall": (cls == 3).astype(float),
            "p_break": np.isin(cls, (0, 1)).astype(float), "t_res_s": d.t_res_ms.values / 1000.0,
            "yx10": d.yx10_bp.values, "yx60": d.yx60_bp.values, "yx300": d.yx300_bp.values,
            "ft60_u": np.where(cls == 0, d["ft60_u"].values, np.nan), "ft60_bp": np.where(cls == 0, d.ft60_bp.values, np.nan),
            "retest": np.where(cls == 0, d.retest.values, np.nan)}
    out = cl_means(d, d[col].values.astype(object), vals, labels)
    out.insert(2, "n_distinct", [int(d[d[col] == b].distinct.sum()) for b in labels])
    return out


def fmt_ci(r, name, scale=1.0, nd=3, pct=False):
    m, lo, hi = r[name] * scale, r[name + "_lo"] * scale, r[name + "_hi"] * scale
    if not np.isfinite(m):
        return "-"
    if pct:
        return f"{100 * m:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"
    return f"{m:.{nd}f} [{lo:.{nd}f}, {hi:.{nd}f}]"


# ------------------------------------------------------------------------------------------------ matched difference heavy vs empty
def _strata(d: pd.DataFrame, act: bool = False):
    s = d.phase_c.astype(str) + "|" + d.bucket.astype(str) + "|" + d.dbin.astype(str)
    if act:
        s = s + "|" + d.act_bin.astype(str)
    return s.values


def matched_diff(d: pd.DataFrame, heavy: np.ndarray, empty: np.ndarray, vals: dict[str, np.ndarray], reps: int = REPS, seed: int = SEED, min_cell: int = 5, act: bool = False) -> dict:
    """Within-stratum (phase x price bucket x design-distance bin) difference heavy minus empty, averaged with weights = heavy counts, ticker-clustered bootstrap.
    Returns {name: (diff, lo, hi)} plus counts."""
    st = _strata(d, act)
    tc, T = _codes(d.ticker)
    us = np.unique(st)
    si = np.searchsorted(us, st)
    S_ = len(us)
    rng = np.random.default_rng(seed)
    W = rng.multinomial(T, np.ones(T) / T, size=reps).astype(np.float64)
    res = {}
    for name, v in vals.items():
        v = np.asarray(v, float)
        ok = np.isfinite(v)
        arr = np.zeros((2, T, S_))
        cnt = np.zeros((2, T, S_))
        for g, m in enumerate((heavy, empty)):
            sel = m & ok
            np.add.at(arr[g], (tc[sel], si[sel]), v[sel])
            np.add.at(cnt[g], (tc[sel], si[sel]), 1.0)

        def est(w):
            sh, ch = w @ arr[0], w @ cnt[0]
            se, ce = w @ arr[1], w @ cnt[1]
            good = (ch >= min_cell) & (ce >= min_cell)
            with np.errstate(invalid="ignore", divide="ignore"):
                dlt = sh / ch - se / ce
            wt = np.where(good, ch, 0.0)
            return float((dlt[good] * wt[good]).sum() / wt[good].sum()) if wt.sum() > 0 else np.nan, float(good.sum()), float(sh.sum() / max(ch.sum(), 1)), float(se.sum() / max(ce.sum(), 1))

        obs = est(np.ones(T))
        boot = np.array([est(W[r])[0] for r in range(reps)])
        res[name] = (obs[0], float(np.nanpercentile(boot, 2.5)), float(np.nanpercentile(boot, 97.5)), obs[1])
    res["n_heavy"] = int(heavy.sum())
    res["n_empty"] = int(empty.sum())
    return res


def matched_perm(d: pd.DataFrame, H: np.ndarray, tau: float, valname_vals: np.ndarray, perms: int = 500, seed: int = SEED, min_cell: int = 5, act: bool = False) -> dict:
    """Blindness: permute the heaviness values across samples within strata (the pair (S>0, H) moves together), recompute the heavy(H>=tau) minus empty(H==0) difference."""
    st = _strata(d, act)
    us = np.unique(st)
    si = np.searchsorted(us, st)
    rng = np.random.default_rng(seed + 7)
    v = np.asarray(valname_vals, float)
    ok = np.isfinite(v)

    def diff(Hx):
        heavy = (Hx >= tau) & (Hx > 0)
        empty = Hx == 0
        num = 0.0
        den = 0.0
        for s in range(len(us)):
            m = (si == s) & ok
            h, e = m & heavy, m & empty
            if h.sum() >= min_cell and e.sum() >= min_cell:
                num += h.sum() * (v[h].mean() - v[e].mean())
                den += h.sum()
        return num / den if den > 0 else np.nan

    obs = diff(H)
    groups = [np.flatnonzero(si == s) for s in range(len(us))]
    out = []
    for _ in range(perms):
        Hp = H.copy()
        for g in groups:
            Hp[g] = H[rng.permutation(g)]
        out.append(diff(Hp))
    out = np.array(out)
    return {"obs": obs, "perm_mean": float(np.nanmean(out)), "perm_sd": float(np.nanstd(out)), "p_two_sided": float((1 + np.sum(np.abs(out) >= abs(obs))) / (1 + np.isfinite(out).sum())), "perm": out}


# ------------------------------------------------------------------------------------------------ the tables
def md_table(df: pd.DataFrame, cols: list, header: list | None = None) -> str:
    header = header or cols
    s = "| " + " | ".join(header) + " |\n|" + "|".join(["---"] * len(cols)) + "|\n"
    for _, r in df.iterrows():
        s += "| " + " | ".join(str(r[c]) for c in cols) + " |\n"
    return s


def table_by_bin(d: pd.DataFrame, col: str, labels: list, title_unit: str = "") -> tuple[pd.DataFrame, str]:
    t = outcome_by_bin(d, col, labels)
    t = t[t.n > 0].copy()
    t["held"] = [fmt_ci(r, "p_held", pct=True) for _, r in t.iterrows()]
    t["failed"] = [fmt_ci(r, "p_failed", pct=True) for _, r in t.iterrows()]
    t["reject"] = [fmt_ci(r, "p_reject", pct=True) for _, r in t.iterrows()]
    t["stall"] = [fmt_ci(r, "p_stall", pct=True) for _, r in t.iterrows()]
    t["dwell s (mean)"] = [f"{r['t_res_s']:.0f}" for _, r in t.iterrows()]
    for h in ("10", "60", "300"):
        t[f"cross {h}s bp"] = [fmt_ci(r, f"yx{h}", nd=1) for _, r in t.iterrows()]
    t["held ft60 (u)"] = [fmt_ci(r, "ft60_u", nd=2) for _, r in t.iterrows()]
    t["retest"] = [fmt_ci(r, "retest", pct=True) for _, r in t.iterrows()]
    md = md_table(t, ["bin", "n", "n_distinct", "n_events", "n_tickers", "held", "failed", "reject", "stall", "dwell s (mean)", "cross 10s bp", "cross 60s bp", "cross 300s bp", "held ft60 (u)", "retest"],
                  [col, "n samples", "n distinct", "events", "tickers", "BREAK_HELD", "BREAK_FAILED", "REJECT", "STALL", "dwell s", "cross 10 s bp", "cross 60 s bp", "cross 300 s bp", "held follow-through 60 s (u)", "retest"])
    return t, md
