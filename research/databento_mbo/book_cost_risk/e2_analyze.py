"""E2 stage B/C: build the decision-time table (event, lattice time, alarm flags, outcomes), run the 6 pre-registered tests, controls and sensitivities.
Run only after E2_FROZEN.md exists. Definitions: results/databento_mbo/book_cost_risk/e2_PLAN.md.

    build:    e2_analyze.py table develop | table check
    analyse:  e2_analyze.py run            -> e2_artifacts/e2_results.json + e2_*.csv
"""
from __future__ import annotations

import json
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import e2_common as C   # noqa: E402

B = C.B
ART = C.ART
NLAT = C.NLAT
SEED = 20261216
REPS = 4000
TESTS = [("T1", "minexc", 10), ("T2", "minexc", 60), ("T3", "rvratio", 10), ("T4", "rvratio", 60), ("T5", "spreadw", 10), ("T6", "spreadw", 60)]
WORST = {"minexc": "low", "rvratio": "high", "spreadw": "high"}
SLICES = ["2020-22", "2023", "2020-22 first-seen", "2023 first-seen"]
EPISODE_PTS = 6                                                    # 60 s


# ------------------------------------------------------------------------------------------------ table
def build_table(which: str) -> Path:
    ev = B.events(which)
    parts, evrows, gate = [], [], {}
    for e in ev:
        cp = B.cache_path(e["ticker"], e["date"])
        if not cp.is_file():
            continue
        assert B.LO_DATE <= e["date"] <= B.HI_DATE
        z = np.load(cp)
        L = C.lattice_arrays(z)
        for c, v in L["gate"].items():
            gate[c] = gate.get(c, 0) + int(v.sum())
        d = dict(A=L["A"], S=L["S"], rv60=L["rv60"], sig=L["sig"], valid=L["valid"])
        for h in C.HORIZONS:
            o = C.outcomes(z, L, h)
            for nm, v in o.items():
                d[f"{nm}{h}"] = np.where(L["valid"], v, np.nan)
        parts.append(d)
        evrows.append(dict(ev=f'{e["ticker"]}_{e["date"]}', ticker=e["ticker"], date=e["date"], year=e["year"], first_seen=bool(e["first_seen"])))
    tab = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    evdf = pd.DataFrame(evrows)
    evdf["tcode"] = pd.factorize(evdf["ticker"], sort=True)[0]
    out = ART / f"e2_table_{which}.npz"
    np.savez_compressed(out, **tab)
    evdf.to_csv(ART / f"e2_events_{which}.csv", index=False)
    json.dump(dict(gate=gate, n_events=len(evdf), n_tickers=int(evdf.ticker.nunique()), n_lattice=int(len(tab["A"]))), open(ART / f"e2_gate_{which}.json", "w"), indent=1)
    return out


class Tab:
    def __init__(self, which: str):
        z = np.load(ART / f"e2_table_{which}.npz")
        self.d = {k: z[k] for k in z.files}
        self.ev = pd.read_csv(ART / f"e2_events_{which}.csv")
        self.n_ev = len(self.ev)
        self.n = self.n_ev * NLAT
        self.ev_i = np.repeat(np.arange(self.n_ev), NLAT)
        self.k = np.tile(np.arange(NLAT), self.n_ev)
        self.tcode = np.repeat(self.ev["tcode"].to_numpy(), NLAT)
        self.fs = np.repeat(self.ev["first_seen"].to_numpy(bool), NLAT)
        self.valid = self.d["valid"].astype(bool)
        self.gate = json.load(open(ART / f"e2_gate_{which}.json"))


# ------------------------------------------------------------------------------------------------ alarms
def book_alarm(tab: Tab, X: float) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        return tab.valid & (tab.d["A"] <= -X / 100.0 + 1e-12)


def vol_alarm(tab: Tab, mask: np.ndarray, n_alarm: int, primary="rv60") -> np.ndarray:
    """Top n_alarm valid points (within mask) by trailing vol (ties by the other estimator); same alarm rate as the book alarm on that subset."""
    idx = np.flatnonzero(mask & tab.valid)
    a, b = (tab.d["rv60"][idx], tab.d["sig"][idx]) if primary == "rv60" else (tab.d["sig"][idx], tab.d["rv60"][idx])
    order = np.lexsort((b, a))[::-1]
    out = np.zeros(tab.n, bool)
    out[idx[order[:n_alarm]]] = True
    return out


def episode_follow(tab: Tab, alarm: np.ndarray) -> np.ndarray:
    a2 = alarm.reshape(tab.n_ev, NLAT)
    prior = np.zeros_like(a2)
    for s in range(1, EPISODE_PTS + 1):
        prior[:, s:] |= a2[:, :-s]
    return (a2 & prior).reshape(-1)                                  # alarm points that follow another alarm within 60 s


# ------------------------------------------------------------------------------------------------ statistics
def cell_counts(cl, T, alarm, tail, mask):
    idx = cl[mask] * 4 + alarm[mask].astype(np.int64) * 2 + tail[mask].astype(np.int64)
    return np.bincount(idx, minlength=T * 4).reshape(T, 4).astype(float)


def _auc(S):
    n00, n01, n10, n11 = (S[..., i] for i in range(4))
    with np.errstate(invalid="ignore", divide="ignore"):
        return 0.5 * (1.0 + n11 / (n01 + n11) - n10 / (n00 + n10))


def _pdiff(S):
    n00, n01, n10, n11 = (S[..., i] for i in range(4))
    with np.errstate(invalid="ignore", divide="ignore"):
        return n11 / (n10 + n11) - n01 / (n00 + n01)


def _pal(S):
    with np.errstate(invalid="ignore", divide="ignore"):
        return S[..., 3] / (S[..., 2] + S[..., 3])


def _ci(x):
    return [float(np.nanpercentile(x, 2.5)), float(np.nanpercentile(x, 97.5))]


def _p2(x):
    x = x[np.isfinite(x)]
    lo, hi = (x <= 0).sum(), (x >= 0).sum()
    return float(min(1.0, 2.0 * (min(lo, hi) + 1) / (len(x) + 1)))


def boot_stats(Cb, Cv, reps=REPS, seed=SEED):
    keep = (Cb.sum(1) > 0)
    Cb, Cv = Cb[keep], Cv[keep]
    T = Cb.shape[0]
    full_b, full_v = Cb.sum(0), Cv.sum(0)
    r = dict(n=int(full_b.sum()), n_clusters=int(T), n_alarm_book=int(full_b[2] + full_b[3]), n_alarm_vol=int(full_v[2] + full_v[3]), n_tail=int(full_b[1] + full_b[3]),
             base_rate=float((full_b[1] + full_b[3]) / full_b.sum()) if full_b.sum() else np.nan,
             rate_book=float((full_b[2] + full_b[3]) / full_b.sum()) if full_b.sum() else np.nan, rate_vol=float((full_v[2] + full_v[3]) / full_v.sum()) if full_v.sum() else np.nan,
             auc_book=float(_auc(full_b)), auc_vol=float(_auc(full_v)), lift=float(_auc(full_b) - _auc(full_v)), auc_book_vs_half=float(_auc(full_b) - 0.5),
             p_alarm=float(_pal(full_b)), p_noalarm=float(full_b[1] / (full_b[0] + full_b[1])) if (full_b[0] + full_b[1]) else np.nan, diff=float(_pdiff(full_b)), diff_vol=float(_pdiff(full_v)))
    if T < 5 or full_b[2] + full_b[3] < 5:
        return r
    rng = np.random.default_rng(seed)
    W = rng.multinomial(T, np.ones(T) / T, size=reps).astype(float)
    Sb, Sv = W @ Cb, W @ Cv
    ab, av = _auc(Sb), _auc(Sv)
    lift = ab - av
    r.update(lift_ci=_ci(lift), lift_p=_p2(lift), lift_p_one=float((np.sum(lift <= 0) + 1) / (len(lift) + 1)), auc_book_ci=_ci(ab), auc_vol_ci=_ci(av), auc_book_vs_half_ci=_ci(ab - 0.5), auc_book_vs_half_p=_p2(ab - 0.5),
             diff_ci=_ci(_pdiff(Sb)), diff_p=_p2(_pdiff(Sb)), diff_vol_ci=_ci(_pdiff(Sv)), p_alarm_ci=_ci(_pal(Sb)))
    pa = r["p_alarm"]
    var = np.nanvar(_pal(Sb))
    r["n_eff_alarm"] = float(pa * (1 - pa) / var) if var > 0 else np.nan
    r["n_eff_ratio"] = r["n_eff_alarm"] / r["n_alarm_book"] if r["n_alarm_book"] else np.nan
    return r


# ------------------------------------------------------------------------------------------------ setup helpers
def cuts_from(dev: Tab) -> dict:
    cuts = {}
    for _, nm, h in TESTS:
        o = dev.d[f"{nm}{h}"]
        o = o[dev.valid & np.isfinite(o)]
        cuts[f"{nm}{h}"] = float(np.quantile(o, 0.10 if WORST[nm] == "low" else 0.90))
    return cuts


def tail_of(tab: Tab, nm, h, cut):
    o = tab.d[f"{nm}{h}"]
    with np.errstate(invalid="ignore"):
        return (o <= cut) if WORST[nm] == "low" else (o >= cut)


def slice_masks(tab: Tab, which: str) -> dict:
    if which == "develop":
        return {"2020-22": np.ones(tab.n, bool), "2020-22 first-seen": tab.fs}
    return {"2023": np.ones(tab.n, bool), "2023 first-seen": tab.fs}


def choose_X(A, valid):
    a = A[valid]
    grid = [(X, float((a <= -X / 100.0 + 1e-12).mean())) for X in range(1, 101)]
    return min(grid, key=lambda t: (abs(t[1] - 0.05), -t[0]))[0]


# ------------------------------------------------------------------------------------------------ main run
def run():
    fz = json.load(open(C.FROZEN_JSON))
    X = fz["X"]
    dev, chk = Tab("develop"), Tab("check")
    cuts = cuts_from(dev)
    tabs = {"develop": dev, "check": chk}
    res = dict(X=X, cuts=cuts, rows=[], sens=[], controls=[], positive=[], volmatched=[], magnitude=[], episodes=[], gate={}, alarm_rates=[])
    for which, tab in tabs.items():
        res["gate"][which] = dict(tab.gate, n_valid=int(tab.valid.sum()))
    t0 = time.time()
    VA = {}
    for which, tab in tabs.items():
        alarm = book_alarm(tab, X)
        sm = slice_masks(tab, which)
        # alarm calibration descriptives
        for sname, m in sm.items():
            v = m & tab.valid
            res["alarm_rates"].append(dict(slice=sname, n_valid=int(v.sum()), n_alarm=int((alarm & m).sum()), rate=float((alarm & m).sum() / max(v.sum(), 1)), n_event_days=int(len(set(tab.ev_i[m])))))
        # 1) the 6 tests, 2 comparator scores, 3 alarm variants
        rng_fold = None
        for sname, m in sm.items():
            n_alarm = int((alarm & m).sum())
            va = vol_alarm(tab, m, n_alarm, "rv60")
            VA[(which, sname)] = va
            vs = vol_alarm(tab, m, n_alarm, "sig")
            vf = tab.valid & (tab.d["rv60"] >= fz["rv60_threshold_2020_22"]) & m
            for tid, nm, h in TESTS:
                tail = tail_of(tab, nm, h, cuts[f"{nm}{h}"])
                ok = m & tab.valid & np.isfinite(tab.d[f"{nm}{h}"])
                T = int(tab.tcode.max()) + 1
                Cb = cell_counts(tab.tcode, T, alarm, tail, ok)
                Cv = cell_counts(tab.tcode, T, va, tail, ok)
                r = boot_stats(Cb, Cv)
                res["rows"].append(dict(test=tid, outcome=nm, h=h, slice=sname, **r))
                # sensitivities: sigma-300 comparator, frozen rv60 threshold, event-day clusters, episode thinning
                r2 = boot_stats(Cb, cell_counts(tab.tcode, T, vs, tail, ok))
                res["sens"].append(dict(test=tid, slice=sname, variant="comparator = 300 s sigma_bp, same rate", lift=r2["lift"], lift_ci=r2.get("lift_ci"), auc_vol=r2["auc_vol"], n=r2["n"]))
                r3 = boot_stats(Cb, cell_counts(tab.tcode, T, vf, tail, ok))
                res["sens"].append(dict(test=tid, slice=sname, variant="comparator = frozen 2020-22 rv60 threshold (rate differs)", lift=r3["lift"], lift_ci=r3.get("lift_ci"), auc_vol=r3["auc_vol"], rate_vol=r3["rate_vol"], n=r3["n"]))
                Te = tab.n_ev
                r4 = boot_stats(cell_counts(tab.ev_i, Te, alarm, tail, ok), cell_counts(tab.ev_i, Te, va, tail, ok))
                res["sens"].append(dict(test=tid, slice=sname, variant="clusters = event-days", lift=r4["lift"], lift_ci=r4.get("lift_ci"), diff=r4["diff"], diff_ci=r4.get("diff_ci"), n=r4["n"], n_clusters=r4["n_clusters"]))
                drop = episode_follow(tab, alarm) | episode_follow(tab, va)
                ok2 = ok & ~drop
                r5 = boot_stats(cell_counts(tab.tcode, T, alarm, tail, ok2), cell_counts(tab.tcode, T, va, tail, ok2))
                res["sens"].append(dict(test=tid, slice=sname, variant="alarm episodes only (follow-on alarms within 60 s dropped)", lift=r5["lift"], lift_ci=r5.get("lift_ci"), diff=r5["diff"], diff_ci=r5.get("diff_ci"),
                                        n=r5["n"], n_alarm_episodes_book=r5["n_alarm_book"]))
        # 2) controls: time-shift placebo and blindness, 50 reps each
        a2 = alarm.reshape(tab.n_ev, NLAT)
        for rep in range(50):
            rng = np.random.default_rng(SEED + rep)
            mshift = rng.integers(1, 390, size=tab.n_ev)                                              # whole minutes, 1..389, per name-day
            idx = (np.arange(NLAT)[None, :] + 6 * mshift[:, None]) % NLAT
            pl = a2[np.arange(tab.n_ev)[:, None], idx].reshape(-1)
            perm = rng.permutation(tab.n_ev)
            partner = np.empty(tab.n_ev, int)
            partner[perm] = perm[(np.arange(tab.n_ev) + 1) % tab.n_ev]
            bl = a2[partner].reshape(-1)
            for sname, m in sm.items():
                va = VA[(which, sname)]
                for tid, nm, h in TESTS:
                    tail = tail_of(tab, nm, h, cuts[f"{nm}{h}"])
                    ok = m & tab.valid & np.isfinite(tab.d[f"{nm}{h}"])
                    T = int(tab.tcode.max()) + 1
                    Cv = cell_counts(tab.tcode, T, va, tail, ok).sum(0)
                    for kind, arr in (("time-shift placebo", pl), ("blind (other event's book, same clock time)", bl)):
                        Cb = cell_counts(tab.tcode, T, arr, tail, ok).sum(0)
                        res["controls"].append(dict(slice=sname, test=tid, kind=kind, rep=rep, lift=float(_auc(Cb) - _auc(Cv)), auc=float(_auc(Cb)), diff=float(_pdiff(Cb)),
                                                    rate=float((Cb[2] + Cb[3]) / Cb.sum()), n=int(Cb.sum())))
        print(f"[{which}] tests+controls {time.time() - t0:.0f}s", flush=True)
        # 3) positive control: spread-widening alarm vs O_spreadw
        sa = tab.valid & np.isfinite(tab.d["S"]) & (tab.d["S"] >= fz["spread_tau"])
        for sname, m in sm.items():
            for tid, nm, h in TESTS:
                if nm != "spreadw":
                    continue
                tail = tail_of(tab, nm, h, cuts[f"{nm}{h}"])
                ok = m & tab.valid & np.isfinite(tab.d[f"{nm}{h}"]) & np.isfinite(tab.d["S"])
                T = int(tab.tcode.max()) + 1
                Cs = cell_counts(tab.tcode, T, sa, tail, ok)
                Cb_ = cell_counts(tab.tcode, T, alarm, tail, ok)
                r = boot_stats(Cs, Cb_)                                # "book" slot = spread-widening alarm; "vol" slot = the thinning alarm
                res["positive"].append(dict(test=tid, h=h, slice=sname, n=r["n"], n_clusters=r["n_clusters"], n_alarm=r["n_alarm_book"], rate=r["rate_book"], auc=r["auc_book"], auc_ci=r.get("auc_book_ci"),
                                            auc_p=r.get("auc_book_vs_half_p"), p_alarm=r["p_alarm"], p_noalarm=r["p_noalarm"], diff=r["diff"], diff_ci=r.get("diff_ci"), base_rate=r["base_rate"],
                                            thinning_alarm_auc_same_points=r["auc_vol"], thinning_alarm_auc_ci=r.get("auc_vol_ci")))
        # 4) vol-matched tail difference (standardised over deciles of rv60 cut on 2020-22)
        rvcut = np.quantile(dev.d["rv60"][dev.valid], np.linspace(0, 1, 11)[1:-1])
        strat = np.digitize(tab.d["rv60"], rvcut)
        for sname, m in sm.items():
            for tid, nm, h in TESTS:
                tail = tail_of(tab, nm, h, cuts[f"{nm}{h}"])
                ok = m & tab.valid & np.isfinite(tab.d[f"{nm}{h}"])
                T = int(tab.tcode.max()) + 1
                Cs = np.stack([cell_counts(tab.tcode, T, alarm, tail, ok & (strat == s)) for s in range(10)], axis=1)         # (T, 10, 4)
                keep = Cs.sum((1, 2)) > 0
                Cs = Cs[keep]
                Tn = Cs.shape[0]

                def est(W):
                    S = np.tensordot(W, Cs, axes=(-1, 0))                                                                      # (B, 10, 4)
                    d = _pdiff(S)                                                                                              # (B, 10)
                    w = S[..., 2] + S[..., 3]
                    good = np.isfinite(d) & (w > 0)
                    return np.nansum(np.where(good, d * w, 0.0), axis=-1) / np.maximum(np.where(good, w, 0.0).sum(-1), 1e-12)
                full = float(est(np.ones((1, Tn)))[0])
                rng = np.random.default_rng(SEED)
                Wb = rng.multinomial(Tn, np.ones(Tn) / Tn, size=1000).astype(float)
                bs = est(Wb)
                res["volmatched"].append(dict(test=tid, slice=sname, diff_std=full, ci=_ci(bs), n=int(Cs.sum()), n_alarm=int(Cs[:, :, 2:].sum()), n_clusters=int(Tn)))
        # 5) magnitude of the O_minexc tail with and without an alarm (descriptive, beside the cost floor)
        for sname, m in sm.items():
            va_ = VA[(which, sname)]
            for tid, nm, h in TESTS:
                if nm != "minexc":
                    continue
                o = tab.d[f"minexc{h}"]
                ok = m & tab.valid & np.isfinite(o)
                T = int(tab.tcode.max()) + 1
                row = dict(test=tid, h=h, slice=sname)
                sums = {}
                for g, sel in (("alarm", ok & alarm), ("noalarm", ok & ~alarm), ("volalarm", ok & va_)):
                    x = o[sel]
                    c = np.bincount(tab.tcode[sel], minlength=T).astype(float)
                    s_ = np.bincount(tab.tcode[sel], weights=x, minlength=T)
                    sums[g] = (c, s_)
                    row.update({f"n_{g}": int(sel.sum()), f"mean_{g}": float(x.mean()) if len(x) else np.nan, f"median_{g}": float(np.median(x)) if len(x) else np.nan,
                                f"p10_{g}": float(np.quantile(x, 0.10)) if len(x) else np.nan})
                keep = (sums["alarm"][0] + sums["noalarm"][0]) > 0
                rng = np.random.default_rng(SEED)
                Tn = int(keep.sum())
                Wb = rng.multinomial(Tn, np.ones(Tn) / Tn, size=2000).astype(float)
                ca, sa_ = sums["alarm"][0][keep], sums["alarm"][1][keep]
                cn, sn_ = sums["noalarm"][0][keep], sums["noalarm"][1][keep]
                cv, sv_ = sums["volalarm"][0][keep], sums["volalarm"][1][keep]
                with np.errstate(invalid="ignore", divide="ignore"):
                    d1 = (Wb @ sa_) / (Wb @ ca) - (Wb @ sn_) / (Wb @ cn)
                    d2 = (Wb @ sv_) / (Wb @ cv) - (Wb @ sn_) / (Wb @ cn)
                row.update(mean_diff_alarm_minus_no=row["mean_alarm"] - row["mean_noalarm"], mean_diff_ci=_ci(d1), mean_diff_volalarm_minus_no=row["mean_volalarm"] - row["mean_noalarm"], mean_diff_vol_ci=_ci(d2), n_clusters=Tn)
                res["magnitude"].append(row)
    # 6) ticker-blocked folds inside 2020-22: out-of-fold decile cut and out-of-fold X
    fold_of_ticker = {t: zlib.crc32(t.encode()) % 5 for t in dev.ev["ticker"].unique()}
    fold = np.repeat(np.array([fold_of_ticker[t] for t in dev.ev["ticker"]]), NLAT)
    oof_alarm = np.zeros(dev.n, bool)
    Xs = []
    for f in range(5):
        tr = (fold != f) & dev.valid
        Xf = choose_X(dev.d["A"], tr)
        Xs.append(int(Xf))
        with np.errstate(invalid="ignore"):
            oof_alarm |= (fold == f) & dev.valid & (dev.d["A"] <= -Xf / 100.0 + 1e-12)
    for tid, nm, h in TESTS:
        o = dev.d[f"{nm}{h}"]
        tail = np.zeros(dev.n, bool)
        for f in range(5):
            tr = (fold != f) & dev.valid & np.isfinite(o)
            c = np.quantile(o[tr], 0.10 if WORST[nm] == "low" else 0.90)
            tail |= (fold == f) & ((o <= c) if WORST[nm] == "low" else (o >= c))
        va = np.zeros(dev.n, bool)
        for f in range(5):
            mf = fold == f
            va |= vol_alarm(dev, mf, int((oof_alarm & mf).sum()), "rv60")
        ok = dev.valid & np.isfinite(o)
        T = int(dev.tcode.max()) + 1
        r = boot_stats(cell_counts(dev.tcode, T, oof_alarm, tail, ok), cell_counts(dev.tcode, T, va, tail, ok))
        res["sens"].append(dict(test=tid, slice="2020-22", variant=f"ticker-blocked 5 folds: out-of-fold X {Xs} and out-of-fold decile cut", lift=r["lift"], lift_ci=r.get("lift_ci"), diff=r["diff"], diff_ci=r.get("diff_ci"),
                                n=r["n"], rate_book=r["rate_book"]))
    # BH at family size 14 over the 6 raw 2020-22 p-values (lift)
    rows = [r for r in res["rows"] if r["slice"] == "2020-22"]
    ps = sorted([(r["lift_p"], r["test"]) for r in rows])
    res["bh_2020_22"] = [dict(rank=i + 1, test=t, raw_p=p, bh_threshold_m14=(i + 1) * 0.10 / 14.0, passes_stepup=None) for i, (p, t) in enumerate(ps)]
    last = max([d["rank"] for d in res["bh_2020_22"] if d["raw_p"] <= d["bh_threshold_m14"]] or [0])
    for d in res["bh_2020_22"]:
        d["passes_stepup"] = bool(d["rank"] <= last)
    ps1 = sorted([(r["lift_p_one"], r["test"]) for r in rows])
    res["bh_2020_22_directional"] = [dict(rank=i + 1, test=t, raw_p_one_sided_lift_gt_0=p, bh_threshold_m14=(i + 1) * 0.10 / 14.0) for i, (p, t) in enumerate(ps1)]
    last1 = max([d["rank"] for d in res["bh_2020_22_directional"] if d["raw_p_one_sided_lift_gt_0"] <= d["bh_threshold_m14"]] or [0])
    for d in res["bh_2020_22_directional"]:
        d["passes_stepup"] = bool(d["rank"] <= last1)
    json.dump(res, open(ART / "e2_results.json", "w"), indent=1, default=float)
    print("done", f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    if sys.argv[1] == "table":
        print(build_table(sys.argv[2]))
    elif sys.argv[1] == "run":
        run()
