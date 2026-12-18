"""b_perm.py: blindness control (ticker-block label permutation) for agent B.

    python b_perm.py real            # 500 permutations per test on the real develop sample -> artifacts/b_perm_real.csv (p_perm_dev, selection-aware statistic)
    python b_perm.py calib_boot 40   # 40 permuted-label worlds through the full bootstrap test machinery (B=200) -> artifacts/b_calib_boot.csv
    python b_perm.py calib_perm 10   # 10 permuted-label worlds, permutation p (200 perms) for every test -> artifacts/b_calib_perm.csv

Permutation: tickers get a random cyclic derangement (each ticker takes the label profile of the next ticker of a random order); event-day k of a ticker takes the
(k mod m)-th event-day of its donor ticker; a time-varying label sequence is the donor day's sequence resampled onto the receiving day's rows by normalized rank
and circularly shifted by a random offset (this breaks the alignment with time of day); a static (event-level) label is the donor event-day's label.
The label MEMBERSHIP is permuted; outcomes, arms and strata stay with their rows.
"""
from __future__ import annotations

import sys
import time
import warnings

import numpy as np
import pandas as pd

import b_data as D
import b_engine as E
import b_samples as S
import b_tests as TT

KEYS = ("S4", "S5", "S6")
TKEY = {"S4": "t_c", "S5": "g", "S6": "t_c"}


class PermStruct:
    def __init__(self, d: pd.DataFrame, tkey: str):
        d = d.reset_index(drop=True)
        tk_u, tk_i = np.unique(d.ticker.astype(str).values, return_inverse=True)
        self.Tn = len(tk_u)
        ev = (d.ticker.astype(str) + "|" + d.date.astype(str)).values
        order = np.lexsort((d[tkey].values, ev))
        evs = ev[order]
        cuts = np.flatnonzero(np.r_[True, evs[1:] != evs[:-1], True])
        self.ev_rows, self.ev_tk = [], []
        for a, b in zip(cuts[:-1], cuts[1:]):
            rows = order[a:b]
            self.ev_rows.append(rows)
            self.ev_tk.append(tk_i[rows[0]])
        self.ev_tk = np.array(self.ev_tk)
        self.tk_events = [[] for _ in range(self.Tn)]
        self.ev_k = np.zeros(len(self.ev_rows), int)
        for e, tk in enumerate(self.ev_tk):
            self.ev_k[e] = len(self.tk_events[tk])
            self.tk_events[tk].append(e)

    def permute(self, lv: np.ndarray, static: bool, rng: np.random.Generator) -> np.ndarray:
        order = rng.permutation(self.Tn)
        donor = np.empty(self.Tn, int)
        donor[order] = order[(np.arange(self.Tn) + 1) % self.Tn]
        new = np.empty_like(lv)
        for e, rows in enumerate(self.ev_rows):
            dt = donor[self.ev_tk[e]]
            evs = self.tk_events[dt]
            drows = self.ev_rows[evs[self.ev_k[e] % len(evs)]]
            if static:
                new[rows] = lv[drows[0]]
            else:
                nA, nB = len(rows), len(drows)
                idx = (np.floor((np.arange(nA) + 0.5) / nA * nB).astype(int) + int(rng.integers(nB))) % nB
                new[rows] = lv[drows][idx]
        return new


def build(df, reps):
    cuts = S.get_cuts(df)
    sm = {k: S.Samp(df, k, "S1", "i", cuts=cuts, reps=reps) for k in KEYS}
    ps = {k: PermStruct(sm[k].d, TKEY[k]) for k in KEYS}
    return sm, ps


def real_perm(n_perm=500, seed=E.SEED + 101):
    df = D.get()
    sm, ps = build(df, E.REPS)
    rows = []
    for k in KEYS:
        for ax in S.AXES:
            axis_id, kind, base, tv, levels = ax
            L = len(levels)
            samp = sm[k]
            lv = samp.lvl(axis_id)
            dv = TT.dev_test(samp, axis_id, lv=lv)
            spec = dv["spec"]
            if spec is None:
                rows.append(dict(stat=k, axis=axis_id, obs=np.nan, p_perm_dev=np.nan, n_perm_valid=0, n_perm=n_perm))
                continue
            obs = TT.perm_stat(spec, dv["blk"]["pt"])
            obs_m = TT.perm_stat_mag(spec, dv["blk"]["pt"])
            rng = np.random.default_rng(seed + 1000 * KEYS.index(k) + S.AXES.index(ax))
            null = np.empty(n_perm)
            null_m = np.empty(n_perm)
            for j in range(n_perm):
                lvp = ps[k].permute(lv, not tv, rng)
                pt = samp.est(lvp, L, samp.W1)[0]
                null[j] = TT.perm_stat(spec, pt)
                null_m[j] = TT.perm_stat_mag(spec, pt)
            v = null[np.isfinite(null)]
            vm = null_m[np.isfinite(null_m)]
            p = (1 + (v >= obs - 1e-12).sum()) / (1 + len(v))
            pm = (1 + (vm >= obs_m - 1e-12).sum()) / (1 + len(vm))
            rows.append(dict(stat=k, axis=axis_id, obs=obs, p_perm_dev=p, n_perm_valid=len(v), n_perm=n_perm, null_mean=float(v.mean()) if len(v) else np.nan, null_q95=float(np.quantile(v, .95)) if len(v) else np.nan,
                             obs_mag=obs_m, p_perm_mag_dev=pm, null_mag_mean=float(vm.mean()) if len(vm) else np.nan, null_mag_q95=float(np.quantile(vm, .95)) if len(vm) else np.nan))
        print(k, "perm done", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(D.ART / "b_perm_real.csv", index=False)
    print(out.round(4).to_string())


def calib_boot(n_worlds=40, seed=E.SEED + 202):
    df = D.get()
    sm, ps = build(df, 200)
    rows = []
    for w in range(n_worlds):
        rng = np.random.default_rng(seed + w)
        for k in KEYS:
            for ax in S.AXES:
                axis_id, kind, base, tv, levels = ax
                lv = sm[k].lvl(axis_id)
                lvp = ps[k].permute(lv, not tv, rng)
                dv = TT.dev_test(sm[k], axis_id, lv=lvp)
                rows.append(dict(world=w, stat=k, axis=axis_id, kind=kind, est=dv.get("stat", np.nan), p_boot=dv.get("p", np.nan), B=dv.get("B", 0)))
        print("world", w, flush=True)
        pd.DataFrame(rows).to_csv(D.ART / "b_calib_boot.csv", index=False)
    r = pd.DataFrame(rows)
    ok = r.p_boot.notna()
    print("share p_boot < 0.10:", float((r.p_boot[ok] < 0.10).mean()), "n tests", int(ok.sum()))


def calib_perm(n_worlds=10, n_perm=200, seed=E.SEED + 303):
    df = D.get()
    sm, ps = build(df, 200)
    rows = []
    for w in range(n_worlds):
        rng = np.random.default_rng(seed + w)
        for k in KEYS:
            for ax in S.AXES:
                axis_id, kind, base, tv, levels = ax
                L = len(levels)
                lv = sm[k].lvl(axis_id)
                lvw = ps[k].permute(lv, not tv, rng)             # the 'shuffled world'
                dv = TT.dev_test(sm[k], axis_id, lv=lvw)
                spec = dv["spec"]
                if spec is None:
                    continue
                obs = TT.perm_stat(spec, dv["blk"]["pt"])
                obs_m = TT.perm_stat_mag(spec, dv["blk"]["pt"])
                null = np.empty(n_perm)
                null_m = np.empty(n_perm)
                for j in range(n_perm):
                    lvp = ps[k].permute(lvw, not tv, rng)
                    pt = sm[k].est(lvp, L, sm[k].W1)[0]
                    null[j] = TT.perm_stat(spec, pt)
                    null_m[j] = TT.perm_stat_mag(spec, pt)
                v = null[np.isfinite(null)]
                vm = null_m[np.isfinite(null_m)]
                rows.append(dict(world=w, stat=k, axis=axis_id, p_perm=(1 + (v >= obs - 1e-12).sum()) / (1 + len(v)), p_perm_mag=(1 + (vm >= obs_m - 1e-12).sum()) / (1 + len(vm)), p_boot=dv["p"]))
        print("world", w, flush=True)
        pd.DataFrame(rows).to_csv(D.ART / "b_calib_perm.csv", index=False)
    r = pd.DataFrame(rows)
    print("share p_perm < 0.10:", float((r.p_perm < 0.10).mean()), "p_perm_mag:", float((r.p_perm_mag < 0.10).mean()), "n", len(r))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    mode = sys.argv[1]
    t0 = time.time()
    if mode == "real":
        real_perm(int(sys.argv[2]) if len(sys.argv) > 2 else 500)
    elif mode == "calib_boot":
        calib_boot(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    elif mode == "calib_perm":
        calib_perm(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    print("runtime s", round(time.time() - t0))
