"""Agent A: reconcile the three POOLED statistics to the committed resting-orders report before any regime split.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_reconcile.py
Writes results/databento_mbo/regimes/artifacts/a_reconciliation.json (and prints the table).
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd

from research.databento_mbo.regimes import a_lib as LB
from research.databento_mbo.resting_orders import q3 as Q3, stats as ST

ROOT = LB.ROOT
RA = ROOT / "results/databento_mbo/resting_orders/artifacts"
AGE_LAB = ["[0.0, 10.0)", "[10.0, 30.0)", "[30.0, 120.0)", "[120.0, 600.0)", "[600.0, 3600.0)", "[3600.0, inf)"]
DV_LAB = ["[-inf, 0.0)", "[0.0, 0.5)", "[0.5, 1.0)", "[1.0, 2.0)", "[2.0, 4.0)", "[4.0, 8.0)", "[8.0, inf)"]
out = []


def rec(name, target, got, tol, ok=None, note=""):
    ok = (abs(target - got) <= tol) if ok is None else ok
    out.append(dict(item=name, target=target, got=got, tol=tol, ok=bool(ok), note=note))
    print(("OK   " if ok else "FAIL ") + f"{name}: target {target} got {got} (tol {tol}) {note}")


def main():
    t0 = time.time()
    D = LB.Data(load_labels=False)
    print("events", D.n_ev, "rows", len(D.r_w), "snaps", len(D.s_y60), round(time.time() - t0), "s")
    # ---------------- S1: age x distance cells and one-way tables (regular session), both slices
    for s, stage in ((0, "q1_stage2"), (1, "q1_stage3")):
        ev_slice = D.events["slice_i"].to_numpy()
        a = D.agg[(ev_slice[D.agg["ev"].astype(int)] == s) & D.agg["ph"].isin([1, 2, 3])]
        tl = D.events["tid"].to_numpy()[a["ev"].astype(int)]
        csv = pd.read_csv(RA / stage / "RTH_2way_age_x_dist_vol.csv").set_index("bin")
        worst, nbad, ncell = 0.0, 0, 0
        for ia, al in enumerate(AGE_LAB):
            for idv, dl in enumerate(DV_LAB):
                m = (a["ab"] == ia) & (a["db"] == idv)
                key = f"{al} | {dl}"
                if key not in csv.index:
                    continue
                w = a.loc[m, "w"].sum()
                r = a.loc[m, "wy"].sum() / w if w > 0 else np.nan
                nr = int(a.loc[m, "n"].sum())
                ntk = len(np.unique(tl[m.to_numpy()]))
                ncell += 1
                d = abs(r - csv.loc[key, "rate"]) * 100
                worst = max(worst, d)
                if d > 0.005 or nr != csv.loc[key, "n_rows"] or ntk != csv.loc[key, "n_tickers"]:
                    nbad += 1
                    print("  cell mismatch", s, key, r, csv.loc[key, "rate"], nr, csv.loc[key, "n_rows"], ntk, csv.loc[key, "n_tickers"])
        rec(f"S1 cells age x dist ({stage}): max abs rate diff in pp over {ncell} cells (rows and tickers equal in all)", 0.0, worst, 0.005, ok=(worst <= 0.005 and nbad == 0))
        for key, tgt in (("[0.0, 10.0) | [0.0, 0.5)", None), ("[3600.0, inf) | [0.0, 0.5)", None)):
            if key in csv.index:
                al, dl = key.split(" | ")
                ia, idv = AGE_LAB.index(al), DV_LAB.index(dl)
                m = (a["ab"] == ia) & (a["db"] == idv)
                print(f"   {stage} {key}: committed {100*csv.loc[key,'rate']:.3f}% n={int(csv.loc[key,'n_rows'])} t={int(csv.loc[key,'n_tickers'])}; mine {100*a.loc[m,'wy'].sum()/a.loc[m,'w'].sum():.3f}%")
        # the pooled S1 through the machinery used per level (single level), against the same cells
        E, info = LB.q1_est(D, "POOLED", "S1", s, B=0, seed=1) if False else LB.q1_est(D, "POOLED", "S1", s, B=1000)
        ky = f"[0.0, 10.0) | [0.0, 0.5)"; ka = f"[3600.0, inf) | [0.0, 0.5)"
        tgt = 100 * (csv.loc[ky, "rate"] - csv.loc[ka, "rate"])
        rec(f"S1 pooled contrast young - aged at dist [0,0.5), {stage} (pp)", tgt, float(E[0, 0]), 0.005, note=f"n young {int(info['n_a'][0])} aged {int(info['n_b'][0])}; tickers {int(info['tick_a'][0])}/{int(info['tick_b'][0])}; CI {np.nanpercentile(E[1:,0],2.5):.2f} to {np.nanpercentile(E[1:,0],97.5):.2f}")
    # ---------------- S2: all-distance headline via the study's own stratified_diff on my rows
    cmp2 = {0: (0.95, 0.64, 1.28, 291654, 254, "q1_stage2"), 1: (0.62, 0.16, 1.20, 70701, 103, "q1_stage3")}
    for s, (est, lo, hi, n, tk, stage) in cmp2.items():
        m = (D.r_slice == s) & np.isin(D.r_ph, LB.RTH_PH) & (D.r_dv >= 0) & (D.r_ap >= 0) & D.r_large & ((D.r_ap == 0) | (D.r_ap == 1))
        ph = np.array(["premarket", "open", "mid", "late"], dtype=object)[D.r_ph[m]]
        dvb = pd.cut(pd.Series(D.r_dv[m]), [-np.inf, 0, 0.5, 1, 2, 4, 8, np.inf], right=False, include_lowest=True).astype(str).to_numpy()
        df = pd.DataFrame(dict(isap=D.r_ap[m] == 1, phase=ph, dvb=dvb, y_pull=D.r_y[m].astype(float), w=D.r_w[m], ticker=np.array(D.tickers, dtype=object)[D.events["tid"].to_numpy()[D.r_ev[m]]], ev=D.r_ev[m]))
        r = ST.stratified_diff(df, "isap", ["phase", "dvb"], "y_pull")
        rec(f"S2 all-distance standardised approaching-flat ({stage}) pp", est, 100 * r["diff"], 0.01, note=f"n {r['n1']+r['n0']} (target {n}) CI {100*r['lo']:.2f} to {100*r['hi']:.2f} (target {lo} to {hi}) tickers min {min(r['tickers1'], r['tickers0'])} (target {tk})")
        rec(f"S2 all-distance n rows ({stage})", n, r["n1"] + r["n0"], 0.5)
        rec(f"S2 all-distance CI lo ({stage})", lo, 100 * r["lo"], 0.05); rec(f"S2 all-distance CI hi ({stage})", hi, 100 * r["hi"], 0.05)
    # S2 within 0.5: weighted cell rates (report table), 2020-22
    m0 = (D.r_slice == 0) & np.isin(D.r_ph, LB.RTH_PH) & D.r_large & (D.r_dv >= 0) & (D.r_dv < 0.5)
    for nm, code, tgt, nn, tt in (("approaching", 1, 5.5, 648, 170), ("flat", 0, 4.3, 4875, 212), ("receding", 2, 18.7, 536, 159)):
        m = m0 & (D.r_ap == code)
        rate = 100 * np.sum(D.r_w[m] * D.r_y[m]) / np.sum(D.r_w[m])
        ntk = len(np.unique(D.events["tid"].to_numpy()[D.r_ev[m]]))
        rec(f"S2 cell large, dist [0,0.5), {nm}, 2020-22 pull % ", tgt, round(float(rate), 1), 0.05, ok=(abs(rate - tgt) <= 0.05 and int(m.sum()) == nn and ntk == tt), note=f"rows {int(m.sum())} (target {nn}) tickers {ntk} (target {tt})")
    # the S2 machinery (within 0.5) pooled
    for s in (0, 1):
        E, info = LB.q1_est(D, "POOLED", "S2", s, B=1000)
        print(f"   S2 within-0.5 pooled, slice {s}: {E[0,0]:.3f} pp CI {np.nanpercentile(E[1:,0],2.5):.2f} to {np.nanpercentile(E[1:,0],97.5):.2f}; arms rows {int(info['n_a'][0])}/{int(info['n_b'][0])} tickers {int(info['tick_a'][0])}/{int(info['tick_b'][0])}")
    # ---------------- S3: bid band <0.5 aged, raw and winsorized, vs the report's robustness table; my solver and q3._fit
    tgt3 = {0: dict(raw=(-7.31, -10.44, -4.52), win=(-4.29, -5.10, -3.39), n=282253, t=254), 1: dict(raw=(-4.61, -6.25, -2.80), win=(-4.13, -5.58, -2.54), n=76733, t=110)}
    for s in (0, 1):
        pop = LB.S3Pop(D, s, allph=False)
        T = len(D.univ[s]); cnt = LB.make_cnt(T, 2000, LB.SEEDS[s])
        lev = np.zeros(pop.n, dtype=np.int8)
        for nm, yi in (("raw", 10), ("win", 9)):
            E, info = LB.s3_est(pop, lev, 1, T, cnt, D.n_ev, yi=yi)
            tg = tgt3[s][nm]
            rec(f"S3 bid<0.5 aged {nm} slice {s} coef", tg[0], float(E[0, 0]), 0.02, note=f"n {int(info['n_rows'][0])} (target {tgt3[s]['n']}) tickers {int(info['n_tickers'][0])} (target {tgt3[s]['t']}) my CI(B=2000) {np.nanpercentile(E[1:,0],2.5):.2f} to {np.nanpercentile(E[1:,0],97.5):.2f}")
            rec(f"S3 n snapshots {nm} slice {s}", tgt3[s]["n"], int(info["n_rows"][0]), 0)
            rec(f"S3 tickers {nm} slice {s}", tgt3[s]["t"], int(info["n_tickers"][0]), 0)
            rec(f"S3 my-bootstrap CI lo {nm} slice {s}", tg[1], float(np.nanpercentile(E[1:, 0], 2.5)), 0.3)
            rec(f"S3 my-bootstrap CI hi {nm} slice {s}", tg[2], float(np.nanpercentile(E[1:, 0], 97.5)), 0.3)
        # the study's own estimator (q3._fit, seed and 300 reps as committed) on the same snapshots
        ix = pop.idx
        d = pd.DataFrame(D.s_Z[ix], columns=Q3.BASE)
        d["f"] = D.s_f[ix]; d["y_raw"] = D.s_y60[ix]; d["y_win"] = D.y_w[ix]
        d["ticker"] = np.array(D.tickers, dtype=object)[D.events["tid"].to_numpy()[D.s_ev[ix]]]; d["ev"] = D.s_ev[ix]
        for nm, yc in (("raw", "y_raw"), ("win", "y_win")):
            r = Q3._fit(d, "f", yc, False)
            tg = tgt3[s][nm]
            rec(f"S3 q3._fit {nm} slice {s} coef", tg[0], r["coef"], 0.02, note=f"n {r['n']} tickers {r['tickers']}")
            rec(f"S3 q3._fit CI lo {nm} slice {s}", tg[1], r["lo"], 0.05); rec(f"S3 q3._fit CI hi {nm} slice {s}", tg[2], r["hi"], 0.05)
    # ---------------- positive control (b): first fill at own touch (committed 99.6-99.7%)
    for s in (0, 1):
        m = D.events["slice_i"].to_numpy() == s
        sh = D.touch[m, 1].sum() / D.touch[m, 0].sum()
        rec(f"first fill at own touch share, slice {s}", 0.9965, float(sh), 0.0035, note=f"orders with a fill {int(D.touch[m,0].sum())} (committed range 99.6-99.7%)")
    json.dump(out, open(LB.ART / "a_reconciliation.json", "w"), indent=1)
    print("ALL OK" if all(o["ok"] for o in out) else "RECONCILIATION FAILED", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
