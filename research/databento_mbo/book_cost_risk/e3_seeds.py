"""E3 stability: develop-slice OOS delta R-squared over 40 different fold assignments (same model, same terms; a stability read, not a new configuration)."""
import sys, json
import numpy as np
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C, e3_analysis as A

f = A.frame(); f = f[f.out_status == "ok"]; f = f[np.isfinite(f[A.BASE + A.CAND + ["y_range", "y_cost"]]).all(axis=1)]
out = {}
for samp in ("primary", "enlarged"):
    d = f if samp == "enlarged" else f[f["sample"] == "primary"]
    dv = d[d.slice == "dev"].reset_index(drop=True)
    for o, yc in A.OUTS.items():
        y = dv[yc].to_numpy(); X1, X2 = dv[A.BASE].to_numpy(), dv[A.BASE + A.CAND].to_numpy(); t = dv.ticker.to_numpy()
        v = []
        for s in range(40):
            fold = A.assign_folds(t, np.random.default_rng(1000 + s)); pB, pF, bm = A.oof(X1, X2, y, fold); v.append(A.point_d_r2(y, pB, pF, bm))
        v = np.array(v); out[f"{samp}/{o}"] = dict(n=int(len(y)), median=float(np.median(v)), min=float(v.min()), max=float(v.max()), share_positive=float((v > 0).mean()))
        print(samp, o, out[f"{samp}/{o}"])
json.dump(out, open(C.ART / "e3_fold_seed_stability.json", "w"), indent=1)
