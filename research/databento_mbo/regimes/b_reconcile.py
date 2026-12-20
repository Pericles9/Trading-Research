"""b_reconcile.py: reconcile the three POOLED statistics (S4, S5, S6) to the committed level-crossings report before any regime split.
Two paths: the study's own functions (lc_analysis.matched_diff / cl_means) on the joined frame, and the agent-B engine at a single 'all' level.
Writes results/databento_mbo/regimes/artifacts/b_reconciliation.json and prints a table. Exit 1 if a target is missed."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import b_data as D
import b_engine as E
import b_samples as S
import lc_analysis as A

TARGET = {
    "S4": {"S1": dict(est=0.1527, lo=0.074, hi=0.2319, nh=913, ne=18715), "S2": dict(est=0.1276, lo=0.04967, hi=0.2507, nh=914, ne=10016)},
    "S5": {"S1": dict(p=[62.9, 60.5, 52.3, 42.9, 32.8], n=[10703, 45592, 28665, 12676, 10391]), "S2": dict(p=[60.1, 58.2, 49.8, 40.9, 29.5], n=[6193, 28316, 16135, 7268, 6292])},
    "S6": {"S1": dict(empty=33.3, light=29.9, heavy=13.3, n=[8890, 15731, 480]), "S2": dict(empty=32.5, light=29.5, heavy=21.5, n=[4460, 8922, 349])},
    "pos": {"S1": dict(a_occ=0.433, n_occ=31746, a_all=0.640, n_all=50461)},
}
out = {}
ok_all = True


def chk(name, got, want, tol):
    global ok_all
    ok = abs(got - want) <= tol
    ok_all &= ok
    print(f"  {'OK ' if ok else 'MISS'} {name}: got {got:.5f} want {want:.5f} (tol {tol})")
    return ok


def main():
    df = D.get()
    ask = df[df.side == 1]
    for sl in ("S1", "S2"):
        print(f"=== {sl} ===")
        # ---------------- S4
        P = ask[(ask.slice == sl) & ask.prim].copy()
        vals = {"p_stall": (P.cls.values == 3).astype(float)}
        heavy = (P.S_c_05.values > 0) & (P.H1.values >= 1.0)
        empty = P.S_c_05.values <= 0
        r = A.matched_diff(P, heavy, empty, vals)
        t = TARGET["S4"][sl]
        print("S4 study code:", r["p_stall"], r["n_heavy"], r["n_empty"])
        chk("S4 study est", r["p_stall"][0], t["est"], 0.0006)
        chk("S4 study lo", r["p_stall"][1], t["lo"], 0.002)
        chk("S4 study hi", r["p_stall"][2], t["hi"], 0.002)
        chk("S4 n heavy", r["n_heavy"], t["nh"], 0)
        chk("S4 n empty", r["n_empty"], t["ne"], 0)
        s4 = S.Samp(df, "S4", sl)
        Bm = s4.pooled()
        lo, hi = E.pct_ci(Bm)
        print("S4 engine:", float(s4.pooled(s4.W1)[0, 0]), lo, hi)
        chk("S4 engine point == study", float(s4.pooled(s4.W1)[0, 0]), r["p_stall"][0], 1e-9)
        chk("S4 engine lo == study", float(lo[0]), r["p_stall"][1], 1e-9)
        chk("S4 engine hi == study", float(hi[0]), r["p_stall"][2], 1e-9)
        out[f"S4_{sl}"] = dict(study=[float(x) for x in r["p_stall"][:3]], engine=[float(s4.pooled(s4.W1)[0, 0]), float(lo[0]), float(hi[0])], n_heavy=r["n_heavy"], n_empty=r["n_empty"],
                               n_tickers=int(P.ticker.nunique()), n_events=int(P.drop_duplicates(["ticker", "date"]).shape[0]))
        # ---------------- S5 B-path table 1-2u
        pa = ask[(ask.slice == sl) & np.isfinite(ask.path_x_g)].copy()
        pa["pbin"] = pd.cut(pa.path_x_g, [-1e-9, 0.0, 0.1, 0.5, 2.0, np.inf], labels=["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"]).astype(object)
        d = pa[pa.dbin == "1-2u"]
        tb = A.cl_means(d, d.pbin.values.astype(object), {"reach": d.contact.astype(float).values}, ["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"])
        tt = TARGET["S5"][sl]
        for i, r_ in tb.iterrows():
            chk(f"S5 bin {r_['bin']} p", 100 * r_["reach"], tt["p"][i], 0.06)
            chk(f"S5 bin {r_['bin']} n", r_["n"], tt["n"][i], 0)
        # engine on the same bins (levels = bins)
        s5 = S.Samp(df, "S5", sl, "i")
        bins = pd.cut(s5.d.path_x_g, [-1e-9, 0.0, 0.1, 0.5, 2.0, np.inf], labels=False).values.astype(int)
        m, nn = E.arm_means(s5.tc, s5.T, bins, 5, np.ones(len(s5.d), bool), s5.v, s5.W)
        mp, _ = E.arm_means(s5.tc, s5.T, bins, 5, np.ones(len(s5.d), bool), s5.v, s5.W1)
        lo5, hi5 = E.pct_ci(m)
        for i, r_ in tb.iterrows():
            chk(f"S5 engine bin {r_['bin']} point == study", float(mp[0, i]), float(r_["reach"]), 1e-9)
            chk(f"S5 engine bin {r_['bin']} lo == study", float(lo5[i]), float(r_["reach_lo"]), 1e-9)
            chk(f"S5 engine bin {r_['bin']} hi == study", float(hi5[i]), float(r_["reach_hi"]), 1e-9)
        out[f"S5_bpath_{sl}"] = [dict(bin=r_["bin"], p=float(r_["reach"]), lo=float(r_["reach_lo"]), hi=float(r_["reach_hi"]), n=int(r_["n"]), tickers=int(r_["n_tickers"]), events=int(r_["n_events"])) for _, r_ in tb.iterrows()]
        # tercile contrasts (new quantities, pooled)
        for var in ("i", "ii", "iii"):
            sv = S.Samp(df, "S5", sl, var)
            e = sv.pooled()
            l_, h_ = E.pct_ci(e)
            pt = float(sv.pooled(sv.W1)[0, 0])
            out[f"S5_{var}_{sl}"] = dict(est=pt, lo=float(l_[0]), hi=float(h_[0]), n_high=int(sv.hv.sum()), n_low=int(sv.em.sum()), n_rows=int(len(sv.d)), tickers=int(sv.d.ticker.nunique()))
            print(f"  S5 version {var}: {pt:+.4f} [{l_[0]:+.4f}, {h_[0]:+.4f}] n high {int(sv.hv.sum())} low {int(sv.em.sum())}")
        # ---------------- S6 B-post
        hb = P[P.cls == 0].copy()
        g = np.where(hb.S_c_05.values <= 0, "empty", np.where(hb.H1.values >= 1.0, "heavy", "light"))
        t6 = TARGET["S6"][sl]
        for k, nn_ in zip(("empty", "light", "heavy"), t6["n"]):
            m_ = g == k
            chk(f"S6 retest {k}", 100 * hb.retest.values[m_].mean(), t6[k], 0.06)
            chk(f"S6 n {k}", int(m_.sum()), nn_, 0)
        s6 = S.Samp(df, "S6", sl)
        pt6 = float(s6.pooled(s6.W1)[0, 0])
        e6 = s6.pooled()
        l6, h6 = E.pct_ci(e6)
        diff_study = hb.retest.values[g == "heavy"].mean() - hb.retest.values[g == "empty"].mean()
        chk("S6 engine diff == study group means", pt6, diff_study, 1e-9)
        out[f"S6_{sl}"] = dict(empty=float(hb.retest.values[g == "empty"].mean()), light=float(hb.retest.values[g == "light"].mean()), heavy=float(hb.retest.values[g == "heavy"].mean()), diff=pt6, lo=float(l6[0]), hi=float(h6[0]),
                               n=[int((g == k).sum()) for k in ("empty", "light", "heavy")], tickers=int(hb.ticker.nunique()))
        print(f"  S6 diff {pt6:+.4f} [{l6[0]:+.4f}, {h6[0]:+.4f}]")
        # S6 matched sensitivity
        s6m = S.Samp(df, "S6", sl)
        st = (s6m.d.phase_c.astype(str) + "|" + s6m.d.bucket.astype(str) + "|" + s6m.d.dbin.astype(str)).values
        s6m.cell, s6m.C = S._strata(st)
        s6m.matched = True
        pm = float(s6m.pooled(s6m.W1)[0, 0])
        lm, hm = E.pct_ci(s6m.pooled())
        out[f"S6_matched_{sl}"] = dict(est=pm, lo=float(lm[0]), hi=float(hm[0]))
        print(f"  S6 matched (sensitivity) {pm:+.4f} [{lm[0]:+.4f}, {hm[0]:+.4f}]")
        # ---------------- positive control (a)
        if sl == "S1":
            pc = P[P.S_c_05 > 0]
            r1 = spearmanr(pc.S_usd_c, pc.nvol_c60 * pc.P, nan_policy="omit").correlation
            r1b = spearmanr(P.S_usd_c, P.nvol_c60 * P.P, nan_policy="omit").correlation
            tp = TARGET["pos"]["S1"]
            chk("pos (a) occupied", r1, tp["a_occ"], 0.001)
            chk("pos (a) all", r1b, tp["a_all"], 0.001)
            chk("pos n occupied", int(pc.nvol_c60.notna().sum()), tp["n_occ"], 0)
            chk("pos n all", int(P.nvol_c60.notna().sum()), tp["n_all"], 0)
            out["pos_a_S1"] = dict(occ=float(r1), all=float(r1b))
    out["all_ok"] = bool(ok_all)
    (D.ART / "b_reconciliation.json").write_text(json.dumps(out, indent=1))
    print("ALL OK" if ok_all else "RECONCILIATION FAILED")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
