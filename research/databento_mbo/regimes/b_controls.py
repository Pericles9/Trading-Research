"""b_controls.py: negative (cross-day derangement placebo, plus the study's own 900 s placebo), positive and null-parameter-sweep controls of agent B.

    python b_controls.py placebo [K]   # K derangements (default 10), B = 200 -> controls_B_placebo_*.csv ; 900 s placebo with B = 1000
    python b_controls.py positive
    python b_controls.py sweep
"""
from __future__ import annotations

import copy
import sys
import time
import warnings

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import b_data as D
import b_engine as E
import b_perm as PM
import b_samples as S
import b_tests as TT

OUT = D.ART
KEYS5 = ("S4", "S5", "S5_matched", "S5_abs", "S6")


# ------------------------------------------------------------------------------------------------ placebo
def donor_index(ps: PM.PermStruct, n_rows: int, rng, mode: str = "same_ticker") -> np.ndarray:
    """Row i of an event-day takes the row at the same normalized rank of a DIFFERENT event-day.
    mode 'same_ticker' (pre-registered): a cyclic derangement of that ticker's event-days over the pooled 2020-23 sample (develop + check rows); -1 where the ticker has one event-day only.
    mode 'cross_ticker' (extra, labelled as such): every event-day takes an event-day of the next ticker of a random order (all tickers have a donor)."""
    donor = -np.ones(n_rows, int)
    if mode == "same_ticker":
        for tk, evs in enumerate(ps.tk_events):
            m = len(evs)
            if m < 2:
                continue
            perm = rng.permutation(m)
            for i in range(m):
                A, B = evs[perm[i]], evs[perm[(i + 1) % m]]
                rows, drows = ps.ev_rows[A], ps.ev_rows[B]
                donor[rows] = drows[np.floor((np.arange(len(rows)) + 0.5) / len(rows) * len(drows)).astype(int)]
    else:
        order = rng.permutation(ps.Tn)
        dtk = np.empty(ps.Tn, int)
        dtk[order] = order[(np.arange(ps.Tn) + 1) % ps.Tn]
        for e, rows in enumerate(ps.ev_rows):
            evs = ps.tk_events[dtk[ps.ev_tk[e]]]
            drows = ps.ev_rows[evs[ps.ev_k[e] % len(evs)]]
            donor[rows] = drows[np.floor((np.arange(len(rows)) + 0.5) / len(rows) * len(drows)).astype(int)]
    return donor


def placebo_samp(samp: S.Samp, samp2: S.Samp, ps: PM.PermStruct, seed: int, mode: str) -> tuple[S.Samp, int]:
    """Placebo develop sample: the arms of each develop row are replaced by those of its donor row (donors drawn from develop + check rows of the same statistic)."""
    n1 = len(samp.d)
    donor = donor_index(ps, n1 + len(samp2.d), np.random.default_rng(seed), mode)[:n1]
    ok = donor >= 0
    dd = np.where(ok, donor, 0)
    out = copy.copy(samp)
    if samp.stat in ("S4", "S6"):
        hv, em = np.r_[samp.hv, samp2.hv], np.r_[samp.em, samp2.em]
        out.hv, out.em = hv[dd] & ok, em[dd] & ok
    else:
        px = np.r_[samp.d.path_x_g.values, samp2.d.path_x_g.values]
        pa = np.r_[samp.d.path_g.values, samp2.d.path_g.values]
        fl = np.r_[samp.d.flow_g.values, samp2.d.flow_g.values]
        hv, em, cell, C = S.s5_arms(px[dd], pa[dd], fl[dd], samp.variant, samp.cuts, samp.tail)
        out.hv, out.em, out.cell, out.C = hv & ok, em & ok, cell, C
    return out, int((~ok).sum())


def run_placebo(K=10):
    df = D.get()
    cuts = S.get_cuts(df)
    rows_t, rows_l = [], []
    for key in KEYS5:
        stat, var = TT.STAT_KEYS[key]
        real = S.Samp(df, stat, "S1", var, cuts=cuts, reps=200)
        real2 = S.Samp(df, stat, "S2", var, cuts=cuts, reps=200)
        comb = pd.concat([real.d[["ticker", "date", PM.TKEY[stat]]], real2.d[["ticker", "date", PM.TKEY[stat]]]], ignore_index=True)
        ps = PM.PermStruct(comb, PM.TKEY[stat])
        for mode, k in [(m_, k_) for m_ in ("same_ticker", "cross_ticker") for k_ in range(K)]:
            pl, n_nodonor = placebo_samp(real, real2, ps, E.SEED + 5000 + k, mode)
            pooled = pl.est(np.zeros(len(pl.d), int), 1, pl.W)
            lo, hi = E.pct_ci(pooled)
            rows_t.append(dict(stat=key, mode=mode, draw=k, axis="POOLED", est=float(pl.est(np.zeros(len(pl.d), int), 1, pl.W1)[0, 0]), lo=float(lo[0]), hi=float(hi[0]), n_arm1=int(pl.hv.sum()), n_arm2=int(pl.em.sum()), rows_without_donor=n_nodonor))
            for ax in S.AXES:
                dv = TT.dev_test(pl, ax[0])
                if dv["spec"] is None:
                    continue
                rows_t.append(dict(stat=key, mode=mode, draw=k, axis=ax[0], est=dv["stat"], lo=dv["lo"], hi=dv["hi"], p_boot=dv["p"], diff_ext=dv["diff"], diff_lo=dv["diff_lo"], diff_hi=dv["diff_hi"]))
                if k == 0:
                    blk = dv["blk"]
                    lo_, hi_ = E.pct_ci(blk["Eb"])
                    for i, l in enumerate(ax[4]):
                        m = blk["lv"] == i
                        rows_l.append(dict(stat=key, mode=mode, axis=ax[0], level=l, estimate=float(blk["pt"][i]), ci_lo=float(lo_[i]), ci_hi=float(hi_[i]), n_rows=int(m.sum()), n_arm1=int((pl.hv & m).sum()), n_arm2=int((pl.em & m).sum())))
        print(key, "placebo done", flush=True)
    pd.DataFrame(rows_t).to_csv(OUT / "controls_B_placebo_tests.csv", index=False)
    pd.DataFrame(rows_l).to_csv(OUT / "controls_B_placebo_levels.csv", index=False)
    # ---- the study's own 900 s placebo for S4 and S6 (full B = 1000, same split)
    rows = []
    rl = []
    for key in ("S4", "S6"):
        real = S.Samp(df, key, "S1", "i", cuts=cuts)
        pl = copy.copy(real)
        pl.hv, pl.em = real.hv_placebo900, real.em_placebo900
        pooled = pl.est(np.zeros(len(pl.d), int), 1)
        lo, hi = E.pct_ci(pooled)
        rows.append(dict(stat=key, axis="POOLED", est=float(pl.est(np.zeros(len(pl.d), int), 1, pl.W1)[0, 0]), lo=float(lo[0]), hi=float(hi[0]), n_arm1=int(pl.hv.sum()), n_arm2=int(pl.em.sum())))
        for ax in S.AXES:
            dv = TT.dev_test(pl, ax[0])
            if dv["spec"] is None:
                continue
            rows.append(dict(stat=key, axis=ax[0], est=dv["stat"], lo=dv["lo"], hi=dv["hi"], p_boot=dv["p"], diff_ext=dv["diff"], diff_lo=dv["diff_lo"], diff_hi=dv["diff_hi"]))
            blk = dv["blk"]
            lo_, hi_ = E.pct_ci(blk["Eb"])
            for i, l in enumerate(ax[4]):
                m = blk["lv"] == i
                rl.append(dict(stat=key, axis=ax[0], level=l, estimate=float(blk["pt"][i]), ci_lo=float(lo_[i]), ci_hi=float(hi_[i]), n_rows=int(m.sum()), n_arm1=int((pl.hv & m).sum()), n_arm2=int((pl.em & m).sum())))
    pd.DataFrame(rows).to_csv(OUT / "controls_B_placebo900_tests.csv", index=False)
    pd.DataFrame(rl).to_csv(OUT / "controls_B_placebo900_levels.csv", index=False)


# ------------------------------------------------------------------------------------------------ positive controls
def run_positive():
    df = D.get()
    ask = df[(df.side == 1) & df.prim].copy()
    ask["dollars_at_P"] = ask.nvol_c60 * ask.P
    rows = []

    def rho(x, y):
        m = np.isfinite(x) & np.isfinite(y)
        if m.sum() < 30:
            return np.nan, int(m.sum())
        return float(spearmanr(x[m], y[m]).correlation), int(m.sum())

    for sl in ("S1", "S2"):
        a = ask[ask.slice == sl]
        occ = a[a.S_c_05 > 0]
        brk = a[np.isin(a.cls, (0, 1)) & (a.S_c_05 > 0)]
        for ax in list(S.AXES) + [("POOLED", "", "", False, ["all"])]:
            axis_id = ax[0]
            for i, l in enumerate(ax[4]):
                if axis_id == "POOLED":
                    ma, mo, mb = np.ones(len(a), bool), np.ones(len(occ), bool), np.ones(len(brk), bool)
                else:
                    col = S.label_col(axis_id, "S4")
                    ma, mo, mb = (a[col].values == l), (occ[col].values == l), (brk[col].values == l)
                ra, na = rho(a.S_usd_c.values[ma], a.dollars_at_P.values[ma])
                ro, no = rho(occ.S_usd_c.values[mo], occ.dollars_at_P.values[mo])
                rb, nb = rho(np.minimum(brk.H1.values[mb], 1e6), brk.t_res_ms.values[mb])
                rows.append(dict(axis=axis_id, level=l, slice=sl, rho_a_all=ra, n_a_all=na, rho_a_occupied=ro, n_a_occ=no, rho_b_h1_vs_time_to_break=rb, n_b=nb, tickers_a_occ=int(occ.ticker[mo].nunique()),
                                 thin=bool(axis_id != "POOLED" and S.thin_all(axis_id, l))))
    r = pd.DataFrame(rows)
    r.to_csv(OUT / "controls_B_positive.csv", index=False)
    print(r.round(3).to_string())


# ------------------------------------------------------------------------------------------------ null-parameter sweep
def run_sweep():
    df = D.get()
    cuts = S.get_cuts(df)
    rows_t, rows_l = [], []
    specs = []
    for key in ("S4", "S6"):
        for tau in (0.25, 0.5, 1.0, 2.0, 4.0, 8.0):
            specs.append((key, key, "i", dict(tau=tau), tau))
    for key in ("S5", "S5_matched", "S5_abs"):
        for tail in (0.2, 0.25, 1 / 3, 0.4, 0.5):
            stat, var = TT.STAT_KEYS[key]
            specs.append((key, stat, var, dict(tail=tail), tail))
    for key, stat, var, kw, param in specs:
        sm = {sl: S.Samp(df, stat, sl, var, cuts=cuts, reps=200, **kw) for sl in ("S1", "S2")}
        for ax in S.AXES:
            dv = TT.dev_test(sm["S1"], ax[0])
            ck = TT.other_test(sm["S2"], ax[0], dv["spec"]) if dv["spec"] else None
            rec = dict(stat=key, axis=ax[0], param=param, n_arm1=int(sm["S1"].hv.sum()), n_arm2=int(sm["S1"].em.sum()))
            if dv["spec"] is not None:
                rec.update(est=dv["stat"], lo=dv["lo"], hi=dv["hi"], p_boot=dv["p"], diff_ext=dv["diff"], check_est=ck["stat"] if ck else np.nan, check_diff_ext=ck.get("diff", np.nan) if ck else np.nan, levels="|".join(ax[4][i] for i in dv["use"]))
            rows_t.append(rec)
            for sl in ("S1", "S2"):
                blk = dv["blk"] if sl == "S1" else TT.level_block(sm["S2"], ax[0])
                lo_, hi_ = E.pct_ci(blk["Eb"])
                for i, l in enumerate(ax[4]):
                    m = blk["lv"] == i
                    rows_l.append(dict(stat=key, axis=ax[0], param=param, slice=sl, level=l, estimate=float(blk["pt"][i]), ci_lo=float(lo_[i]), ci_hi=float(hi_[i]), n_rows=int(m.sum()), n_arm1=int((sm[sl].hv & m).sum()), n_arm2=int((sm[sl].em & m).sum())))
        print(key, param, "sweep done", flush=True)
    pd.DataFrame(rows_t).to_csv(OUT / "controls_B_sweep_tests.csv", index=False)
    pd.DataFrame(rows_l).to_csv(OUT / "controls_B_sweep_levels.csv", index=False)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    t0 = time.time()
    mode = sys.argv[1]
    if mode == "placebo":
        run_placebo(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    elif mode == "positive":
        run_positive()
    elif mode == "sweep":
        run_sweep()
    print("runtime s", round(time.time() - t0))
