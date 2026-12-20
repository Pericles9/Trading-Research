"""Cross-slice summary of the Q3 cells (CSV only): rejection counts real vs placebo per stage, and replication of the cells selected on stage 2 by stage 3 (2023) and stage 4 (2024).
python -m research.databento_mbo.resting_orders.q3_summary  -> artifacts/q3_summary.json and prints markdown"""
import json, sys
import numpy as np, pandas as pd
from .report_tables import md

A = "E:/Trading Research/results/databento_mbo/resting_orders/artifacts"
K = ["horizon", "outcome", "side", "band", "feature", "placebo"]
ex = lambda lo, hi: (lo > 0) | (hi < 0)

def load(stage, fs=False):
    return pd.read_csv(f"{A}/q3_{stage}{'_fs' if fs else ''}/cells_RTH.csv")

def main():
    out = {}; rows = []
    S = {"stage2": load("stage2"), "stage3": load("stage3"), "stage4": load("stage4")}
    for fs in (True,):
        for st in ("stage2", "stage3", "stage4"):
            try: S[st + "_fs"] = load(st, True)
            except Exception: pass
    for name, t in S.items():
        for oc in ("y", "mx", "mn"):
            r = t[(~t.placebo) & (t.outcome == oc)]; p = t[(t.placebo) & (t.outcome == oc)]
            rows.append(dict(slice=name, outcome=oc, real_cells_excl0=int(ex(r.lo, r.hi).sum()), placebo_cells_excl0=int(ex(p.lo, p.hi).sum()), cells=int(r.coef.notna().sum()),
                             n_snapshots_median=int(r.n.median()), tickers_median=int(r.tickers.median())))
    T1 = pd.DataFrame(rows); out["rejections"] = T1.to_dict("records")
    rep = []
    base = S["stage2"]
    for other in [k for k in S if k != "stage2"]:
        m = base.merge(S[other], on=K, suffixes=("_2", "_o"))
        for oc in ("y", "mx", "mn"):
            for pl in (False, True):
                g = m[(m.outcome == oc) & (m.placebo == pl)]
                s2 = g[ex(g.lo_2, g.hi_2)]
                if len(s2) == 0: continue
                same = float((np.sign(s2.coef_2) == np.sign(s2.coef_o)).mean())
                ex_o = float((((np.sign(s2.coef_2) > 0) & (s2.lo_o > 0)) | ((np.sign(s2.coef_2) < 0) & (s2.hi_o < 0))).mean())
                cor = float(np.corrcoef(g.coef_2.fillna(0), g.coef_o.fillna(0))[0, 1])
                rep.append(dict(vs=other, outcome=oc, placebo=pl, stage2_cells_excl0=len(s2), same_sign=round(same, 2), other_CI_excl0_same_side=round(ex_o, 2), coef_corr_all_cells=round(cor, 3)))
    T2 = pd.DataFrame(rep); out["replication"] = T2.to_dict("records")
    # the central display cells across slices (y, 60 s)
    cells = []
    for name, t in S.items():
        g = t[(t.horizon == 60) & (t.outcome == "y") & (~t.placebo) & (t.band.isin(["<0.5", "1-2", ">=8"]))]
        for r in g.itertuples():
            cells.append(dict(slice=name, side=r.side, band=r.band, feature=r.feature, coef=round(r.coef, 2), ci=f"{r.lo:.1f} to {r.hi:.1f}", n=int(r.n), tickers=int(r.tickers)))
    T3 = pd.DataFrame(cells); T3.to_csv(f"{A}/q3_key_cells_h60.csv", index=False)
    json.dump(out, open(f"{A}/q3_summary.json", "w"), indent=1)
    print("### Q3 rejections (CI excludes 0)\n\n" + md(T1) + "\n\n### Replication of stage-2-selected cells\n\n" + md(T2) + "\n")

if __name__ == "__main__":
    main()
