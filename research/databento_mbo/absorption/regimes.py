"""Bid absorption by regime (config/mbo_absorption_regimes.json, the pre-registration of record).

Firings, gates, labels and slices are the registered read's (analysis.py). Regime states are read on the firing's decision row from the regime dataset (indicator
agent_mbo_absorption_regime) plus the registered dataset's own columns. Tercile cuts come from H1 gated firings of both kinds, without outcomes.

    python research/databento_mbo/absorption/regimes.py coverage   REG_DATASET                       labels and counts only: no outcome
    python research/databento_mbo/absorption/regimes.py read       REG_DATASET REG_LAG2000_DATASET   the registered regime read; refuses on a different config
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analysis as A  # noqa: E402

REPO = A.REPO
CONFIG = REPO / "config" / "mbo_absorption_regimes.json"
CONFIG_SHA = "ebc1a22565bc"
OUT = A.OUT / "regimes"
SEED, N_BOOT, N_SHUFFLE = 20261221, 10_000, 200
RIND = "agent_mbo_absorption_regime"
RNAMES = ["ret300", "dd_high", "usd300", "nq_share300", "n_names"]
Y = A.MID[A.PRIMARY_H]

AXES = {
    "A1_trend": ("ret300", ("falling", "flat", "rising")),
    "A2_off_high": ("dd_high", ("deep below", "pullback", "near high")),
    "A3_activity": ("usd300", ("quiet", "mid", "busy")),
    "A4_volatility": ("vol60", ("low", "mid", "high")),
    "A5_attention": ("n_names", ("low", "mid", "high")),
    "A6_session": (None, ("pre", "open", "regular", "post")),
    "A7_since_crossing": (None, ("0-5 min", "5-15 min", "15-30 min")),
    "A8_price": (None, ("<$1", "$1-5", ">=$5")),
    "A9_spread": ("spread_bps", ("low", "mid", "high")),
    "A10_nasdaq_share": ("nq_share300", ("low", "mid", "high")),
    "A11_prior_halt": (None, ("none so far", "earlier halt")),
    "A12_day_density": ("n_prior", ("few", "mid", "many")),
}
TERCILE_AXES = [a for a, (c, _) in AXES.items() if c is not None]


def config_sha() -> str:
    return hashlib.sha256(CONFIG.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]


def regime_spec(name: str, lag_ms: float = 500.0) -> dict:
    return {"name": name, "features": [f"{RIND}.{o}" for o in RNAMES], "labels": [{"kind": "fwd_mid_bp", "horizon_s": 60}],
            "step_s": 1, "session": "all", "lag_ms": lag_ms, "window": {"anchor": "tau", "start_s": 0, "end_s": 2100},
            "doc": "Regime states for the bid-absorption regime read (config/mbo_absorption_regimes.json); joined to the registered datasets on (ticker, date, t_ms)."}


def load_regime(name: str) -> pd.DataFrame:
    from Terminal.replay_terminal.models import _dataset as D
    df, _ = D.load(name)
    df = df.rename(columns={f"x{k}": RNAMES[k] for k in range(len(RNAMES))})
    return df[["ticker", "date", "t_ms"] + RNAMES]


# ------------------------------------------------------------------------------------------------ firings with regime states
def labelled_firings(main: str, reg: str, shift_s: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = A.load(main)
    dead = A.dead_times(df)
    fi = A.firings(df, 10, 1.0, shift_s=shift_s)
    # A12: firings of either kind (before gates) strictly earlier on the same event-day, counted on the detection time
    fi = fi.sort_values(["ticker", "date", "t_det"], ignore_index=True)
    fi["n_prior"] = fi.groupby(["ticker", "date"])["t_det"].rank(method="min").astype(float) - 1.0
    fi = A.gates(fi, dead, 10)
    # A11: a halt (registered `live` blank after the book started) before the decision row
    prior = np.zeros(len(fi), bool)
    td = fi["t_det"].to_numpy()
    for key, idx in fi.groupby(["ticker", "date"], sort=False).indices.items():
        dt = dead.get(key)
        if dt is not None and dt.size:
            prior[idx] = dt[0] < td[idx]
    fi["prior_halt"] = prior
    r = load_regime(reg)
    fi = fi.merge(r, on=["ticker", "date", "t_ms"], how="left")
    return fi, df


def cuts_from_h1(fi: pd.DataFrame) -> dict:
    h1 = fi[(fi["date"] < A.H1_END) & fi["passes"]]
    return {a: [float(x) for x in np.nanquantile(h1[AXES[a][0]].to_numpy(dtype=float), [1 / 3, 2 / 3])] for a in TERCILE_AXES}


def assign(fi: pd.DataFrame, cuts: dict) -> pd.DataFrame:
    fi = fi.copy()
    for a in TERCILE_AXES:
        col, levels = AXES[a]
        v = fi[col].to_numpy(dtype=float)
        c1, c2 = cuts[a]
        code = np.where(~np.isfinite(v), -1, np.where(v <= c1, 0, np.where(v <= c2, 1, 2)))
        fi[a] = np.array(list(levels) + [None], dtype=object)[np.where(code < 0, 3, code)]
    h = fi["t_out"].to_numpy() / 3.6e6
    fi["A6_session"] = np.select([h < 5.5, h < 6.0, h < 12.0, h < 16.0], ["pre", "open", "regular", "post"], None)
    s = fi["since_tau_s"].to_numpy(dtype=float)
    fi["A7_since_crossing"] = np.select([s <= 300, s <= 900, s <= 1800], ["0-5 min", "5-15 min", "15-30 min"], None)
    pr = fi["price"].to_numpy(dtype=float)
    fi["A8_price"] = np.select([pr < 1, pr < 5, pr >= 5], ["<$1", "$1-5", ">=$5"], None)
    fi["A11_prior_halt"] = np.where(fi["prior_halt"], "earlier halt", "none so far")
    return fi


# ------------------------------------------------------------------------------------------------ statistics
class Boot:
    """One ticker-weight matrix per slice, reused by every statistic of that slice (paired differences use the same draws)."""

    def __init__(self, tickers, seed):
        self.t = np.array(sorted(set(tickers)))
        self.ix = {t: i for i, t in enumerate(self.t)}
        k = len(self.t)
        self.w = np.random.default_rng(seed).multinomial(k, np.full(k, 1.0 / k), size=N_BOOT).astype(np.float32) if k else np.zeros((N_BOOT, 0), np.float32)

    def vec(self, tick, vals):
        out = np.zeros(len(self.t))
        np.add.at(out, [self.ix[t] for t in tick], vals)
        return out

    def ratio(self, num, den):
        with np.errstate(invalid="ignore", divide="ignore"):
            return (self.w @ num) / (self.w @ den)


def _per_day(k: pd.DataFrame, y: str) -> pd.DataFrame:
    g = k.groupby(["ticker", "date", "kind"])[y].agg(["mean", "size"]).unstack("kind")
    if ("mean", "absorb") not in g.columns or ("mean", "broken") not in g.columns:
        return pd.DataFrame(columns=["ticker", "d", "na", "nb"])
    g = g.dropna(subset=[("mean", "absorb"), ("mean", "broken")])
    return pd.DataFrame({"ticker": g.index.get_level_values(0), "d": (g[("mean", "absorb")] - g[("mean", "broken")]).to_numpy(),
                         "na": g[("size", "absorb")].to_numpy(float), "nb": g[("size", "broken")].to_numpy(float)})


def contrast_parts(k: pd.DataFrame, bt: Boot, y: str = Y) -> dict:
    """Numerators and denominators per ticker for C_fe and C_day in one regime level."""
    pdd = _per_day(k, y)
    w = pdd["na"] * pdd["nb"] / (pdd["na"] + pdd["nb"]) if len(pdd) else pdd["na"]
    return {"fe": (bt.vec(pdd["ticker"], w * pdd["d"]), bt.vec(pdd["ticker"], w)),
            "day": (bt.vec(pdd["ticker"], pdd["d"]), bt.vec(pdd["ticker"], np.ones(len(pdd)))),
            "n_days": int(len(pdd)), "n_tickers": int(pdd["ticker"].nunique()) if len(pdd) else 0,
            "n_absorb": int(pdd["na"].sum()) if len(pdd) else 0, "n_broken": int(pdd["nb"].sum()) if len(pdd) else 0}


def est(num, den, bt):
    if den.sum() == 0:
        return {"mean": None, "lo": None, "hi": None}
    b = bt.ratio(num, den)
    lo, hi = np.nanpercentile(b, [2.5, 97.5])
    return {"mean": float(num.sum() / den.sum()), "lo": float(lo), "hi": float(hi)}


def diff_est(p1, p2, bt, which="fe"):
    (n1, d1), (n2, d2) = p1[which], p2[which]
    if d1.sum() == 0 or d2.sum() == 0:
        return {"diff": None, "lo": None, "hi": None}
    b = bt.ratio(n1, d1) - bt.ratio(n2, d2)
    lo, hi = np.nanpercentile(b, [2.5, 97.5])
    return {"diff": float(n1.sum() / d1.sum() - n2.sum() / d2.sum()), "lo": float(lo), "hi": float(hi)}


def firing_mean(a: pd.DataFrame, col: str, bt: Boot, minus: float = 0.0) -> dict:
    a = a[a[col].notna()]
    if not len(a):
        return {"n_firings": 0}
    r = est(bt.vec(a["ticker"], a[col] - minus), bt.vec(a["ticker"], np.ones(len(a))), bt)
    r.update({"n_firings": int(len(a)), "n_tickers": int(a["ticker"].nunique()), "median": float((a[col] - minus).median())})
    return r


def slices(fi: pd.DataFrame) -> dict:
    h1_tickers = set(fi.loc[fi["date"] < A.H1_END, "ticker"])
    return {"H1": fi[fi["date"] < A.H1_END], "H2": fi[fi["date"] >= A.H1_END],
            "H2_first_seen": fi[(fi["date"] >= A.H1_END) & ~fi["ticker"].isin(h1_tickers)]}


def heterogeneity(sl: dict, boots: dict, axes=None, y: str = Y) -> dict:
    """Per axis: C_fe per level per slice; the H1-chosen extreme pair; its H2 and first-seen difference; 'replicates' per the registered rule."""
    out = {}
    for a in axes or AXES:
        levels = AXES[a][1]
        parts = {s: {lv: contrast_parts(x[x[a] == lv], boots[s], y) for lv in levels} for s, x in sl.items()}
        h1 = {lv: est(*parts["H1"][lv]["fe"], boots["H1"])["mean"] for lv in levels}
        best, pair = -1.0, None
        for i, li in enumerate(levels):
            for lj in levels[i + 1:]:
                if h1[li] is not None and h1[lj] is not None and abs(h1[li] - h1[lj]) > best:
                    best, pair = abs(h1[li] - h1[lj]), (li, lj) if h1[li] > h1[lj] else (lj, li)
        r = {"pair_hi_lo": pair}
        if pair:
            for s in sl:
                r[s] = diff_est(parts[s][pair[0]], parts[s][pair[1]], boots[s])
            h2, fs = r["H2"], r["H2_first_seen"]
            fs_t = min(parts["H2_first_seen"][pair[0]]["n_tickers"], parts["H2_first_seen"][pair[1]]["n_tickers"])
            r["replicates"] = bool(h2["diff"] is not None and h2["lo"] > 0 and fs["diff"] is not None and fs["diff"] > 0)
            r["first_seen_tickers_min"] = int(fs_t)
        out[a] = {"levels": parts, "rule": r}
    return out


def level_table(het: dict, boots: dict) -> dict:
    tab = {}
    for a, h in het.items():
        tab[a] = {}
        for s, lv in h["levels"].items():
            tab[a][s] = {}
            for l, p in lv.items():
                tab[a][s][l] = {"C_fe": est(*p["fe"], boots[s]), "C_day": est(*p["day"], boots[s]),
                                **{k: p[k] for k in ("n_days", "n_tickers", "n_absorb", "n_broken")}}
    return tab


# ------------------------------------------------------------------------------------------------ coverage (no outcome)
def coverage(reg: str) -> dict:
    fi, _ = labelled_firings("mbo_absorption_pool", reg)
    cuts = cuts_from_h1(fi)
    fi = assign(fi, cuts)
    k = fi[fi["passes"]]
    rep = {"cuts_from_H1": cuts, "unlabelled_share": {}, "counts": {}}
    for s, x in slices(k).items():
        rep["unlabelled_share"][s] = {a: float(x[a].isna().mean()) for a in AXES}
        rep["counts"][s] = {a: {str(l): {kd: int(((x[a] == l) & (x["kind"] == kd)).sum()) for kd in ("absorb", "broken")} for l in AXES[a][1]} for a in AXES}
    return rep


# ------------------------------------------------------------------------------------------------ the read
def read(reg: str, reg_lag2000: str) -> dict:
    if config_sha() != CONFIG_SHA:
        raise SystemExit(f"config/mbo_absorption_regimes.json hashes to {config_sha()}, not the pinned {CONFIG_SHA}")
    fi, df = labelled_firings("mbo_absorption_pool", reg)
    cuts = cuts_from_h1(fi)
    fi = assign(fi, cuts)
    k = fi[fi["passes"] & fi[Y].notna()]
    sl = slices(k)
    boots = {s: Boot(x["ticker"], [SEED, i]) for i, (s, x) in enumerate(sl.items())}
    rep = {"config_sha": CONFIG_SHA, "cuts_from_H1": cuts, "n_gated_firings": {s: {kd: int((x["kind"] == kd).sum()) for kd in ("absorb", "broken")} for s, x in sl.items()}}
    rep["unlabelled_share"] = {s: {a: float(x[a].isna().mean()) for a in AXES} for s, x in sl.items()}
    dropped = [a for a in AXES if any(rep["unlabelled_share"][s][a] > 0.20 for s in ("H1", "H2"))]
    rep["dropped_axes_coverage"] = dropped
    family = [a for a in AXES if a not in dropped]

    het = heterogeneity(sl, boots, family)
    rep["heterogeneity"] = {a: h["rule"] for a, h in het.items()}
    rep["levels"] = level_table(het, boots)
    rep["n_replicating_axes"] = int(sum(h["rule"].get("replicates", False) for h in het.values()))

    # level-wise absorption support and the trading gate
    rep["support"], rep["trading"] = {}, {}
    for a in family:
        for lv in AXES[a][1]:
            key = f"{a}|{lv}"
            cf = {s: rep["levels"][a][s][lv]["C_fe"] for s in sl}
            rep["support"][key] = bool(all(cf[s]["mean"] is not None and cf[s]["mean"] >= 10 and cf[s]["lo"] > 0 for s in ("H1", "H2"))
                                       and cf["H2_first_seen"]["mean"] is not None and cf["H2_first_seen"]["mean"] > 0)
            t = {}
            for s, x in sl.items():
                ab = fi[fi["passes"] & (fi["kind"] == "absorb") & (fi[a] == lv)]
                ab = slices(ab)[s] if s != "H2_first_seen" else ab[(ab["date"] >= A.H1_END) & ab["ticker"].isin(set(sl["H2_first_seen"]["ticker"]))]
                bt = Boot(ab["ticker"], [SEED, 31, len(s), len(key)])
                c = firing_mean(ab, A.CROSS[A.PRIMARY_H], bt)
                c["mean_cents_approx"] = float((ab[A.CROSS[A.PRIMARY_H]] * ab["price"] / 100).mean()) if len(ab) else None
                t[s] = {"cross": c, "mid_minus_stack": firing_mean(ab, Y, bt, minus=A.STACK_BP),
                        "cross_by_h": {h: firing_mean(ab, A.CROSS[h], bt) for h in A.HORIZONS}}
            ok = lambda r: r.get("mean") is not None and r["mean"] > 0 and r["lo"] > 0  # noqa: E731
            t["passes"] = bool(all(ok(t[s]["cross"]) and ok(t[s]["mid_minus_stack"]) for s in ("H1", "H2"))
                               and (t["H2_first_seen"]["cross"].get("mean") or -1) > 0 and (t["H2_first_seen"]["mid_minus_stack"].get("mean") or -1) > 0)
            rep["trading"][key] = t
    rep["n_support_levels"] = int(sum(rep["support"].values()))
    rep["n_trading_pass_levels"] = int(sum(v["passes"] for v in rep["trading"].values()))

    # other horizons for C_fe (descriptive)
    rep["levels_by_h"] = {}
    for h in (5, 30, 300):
        kh = fi[fi["passes"] & fi[A.MID[h]].notna()]
        slh = slices(kh)
        bh = {s: Boot(x["ticker"], [SEED, h, i]) for i, (s, x) in enumerate(slh.items())}
        rep["levels_by_h"][h] = level_table(heterogeneity(slh, bh, family, A.MID[h]), bh)

    # joint A1 x A2 (descriptive)
    rep["joint_A1_A2"] = {}
    for s, x in sl.items():
        for l1 in AXES["A1_trend"][1]:
            for l2 in AXES["A2_off_high"][1]:
                p = contrast_parts(x[(x["A1_trend"] == l1) & (x["A2_off_high"] == l2)], boots[s])
                ab = x[(x["kind"] == "absorb") & (x["A1_trend"] == l1) & (x["A2_off_high"] == l2)]
                rep["joint_A1_A2"][f"{s}|{l1}|{l2}"] = {"C_fe": est(*p["fe"], boots[s]), "C_day": est(*p["day"], boots[s]),
                                                         **{kk: p[kk] for kk in ("n_days", "n_tickers", "n_absorb", "n_broken")},
                                                         "cross": firing_mean(ab, A.CROSS[A.PRIMARY_H], Boot(ab["ticker"], [SEED, 41, len(s)]))}

    # control: label shuffle
    rng = np.random.default_rng([SEED, 51])
    counts = []
    for _ in range(N_SHUFFLE):
        sh = {}
        for s, x in sl.items():
            if s == "H2_first_seen":
                continue
            y = x.copy()
            for a in family:
                y[a] = rng.permutation(y[a].to_numpy())
            sh[s] = y
        h1_tickers = set(sh["H1"]["ticker"])
        sh["H2_first_seen"] = sh["H2"][~sh["H2"]["ticker"].isin(h1_tickers)]
        hh = heterogeneity(sh, boots, family)
        counts.append(sum(h["rule"].get("replicates", False) for h in hh.values()))
    rep["control_label_shuffle"] = {"runs": N_SHUFFLE, "mean_replicating": float(np.mean(counts)), "p95": float(np.percentile(counts, 95)),
                                    "max": int(max(counts)), "share_runs_with_any": float(np.mean(np.array(counts) > 0)), "counts": [int(c) for c in counts]}
    rep["hard_stop_shuffle"] = bool(np.mean(counts) >= 2)

    # control: time-shift placebo (regime read from the outcome row, as registered)
    pf, _ = labelled_firings("mbo_absorption_pool", reg, shift_s=A.SHIFT_S)
    pf = assign(pf, cuts)
    pk = pf[pf["passes"] & pf[Y].notna()]
    psl = slices(pk)
    pb = {s: Boot(x["ticker"], [SEED, 61, i]) for i, (s, x) in enumerate(psl.items())}
    ph = heterogeneity(psl, pb, family)
    rep["control_placebo900"] = {"n_replicating": int(sum(h["rule"].get("replicates", False) for h in ph.values())),
                                 "rules": {a: h["rule"] for a, h in ph.items()}}

    # control: planted +30 on the 'rising' trend level after deranging kinds within event-day
    planted = {}
    for i, (s, x) in enumerate(sl.items()):
        y = x.copy()
        kinds = y["kind"].to_numpy().copy()
        r2 = np.random.default_rng([SEED, 71, i])
        for _, idx in y.groupby(["ticker", "date"], sort=False).indices.items():
            kinds[idx] = r2.permutation(kinds[idx])
        y["kind"] = kinds
        y.loc[(y["kind"] == "absorb") & (y["A1_trend"] == "rising"), Y] += 30.0
        planted[s] = y
    pt = heterogeneity(planted, boots, ["A1_trend"])
    rule = pt["A1_trend"]["rule"]
    rep["control_planted_rising30"] = {"rule": rule, "levels": level_table(pt, boots)["A1_trend"],
                                       "recovered": bool(rule.get("replicates") and rule["pair_hi_lo"] and rule["pair_hi_lo"][0] == "rising")}

    # control: lag 2 s for A1-A3
    lf, _ = labelled_firings("mbo_absorption_pool_lag2000", reg_lag2000)
    lf = assign(lf, cuts)
    lk = lf[lf["passes"] & lf[Y].notna()]
    lsl = slices(lk)
    lb = {s: Boot(x["ticker"], [SEED, 81, i]) for i, (s, x) in enumerate(lsl.items())}
    lh = heterogeneity(lsl, lb, ["A1_trend", "A2_off_high", "A3_activity"])
    rep["control_lag2000"] = {"rules": {a: h["rule"] for a, h in lh.items()}, "levels": level_table(lh, lb)}

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "regimes.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    fi.drop(columns=[c for c in fi.columns if c.startswith("fwd_") and c not in (Y, A.CROSS[A.PRIMARY_H])]).to_parquet(OUT / "firings_labelled.parquet")
    return rep


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "coverage":
        r = coverage(sys.argv[2])
        print(json.dumps(r, indent=1, default=str))
    elif cmd == "read":
        r = read(sys.argv[2], sys.argv[3])
        print(json.dumps({k: r[k] for k in ("n_replicating_axes", "n_support_levels", "n_trading_pass_levels", "control_label_shuffle", "dropped_axes_coverage")}, indent=1))
