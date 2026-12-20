"""POST-HOC sensitivity (added after the Q3 coefficients were seen; Deviation D9): the near-band aged-share and age cells at 60 s re-estimated with (a) the outcome winsorized at its 1st / 99th
percentile, (b) the outcome and the feature replaced by their percentile ranks (pooled over the slice). Same baselines, event-day fixed effects, ticker-cluster bootstrap.
python -m research.databento_mbo.resting_orders.run_robust STAGE -> artifacts/q3_<STAGE>/robust_h60.csv"""
import sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from . import data, q3

def main(stage):
    D = data.load(stage, with_rows=False); F = q3.frame(D)
    d = F[F["valid"] & F["phase"].isin(["open", "mid", "late"])].copy()
    rows = []
    cells = [(sd, b, ft) for sd in ("bid", "ask") for b in (0, 1, 2) for ft in ("aged", "age")]
    for h in (60,):
        y = d[f"y{h}"]; lo, hi = y.quantile([0.01, 0.99])
        d["y_w"] = y.clip(lo, hi); d["y_r"] = y.rank(pct=True) * 100.0
        for sd, b, ft in cells:
            col = f"{sd}_b{b}_{ft}"
            d["f_r"] = d[col].rank(pct=True)
            for lab, yc, fc in (("raw", f"y{h}", col), ("winsorized 1/99", "y_w", col), ("ranks (y in percentile points, feature rank)", "y_r", "f_r")):
                r = q3._fit(d, fc, yc, False)
                rows.append(dict(stage=stage, side=sd, band=q3.BANDS[b], feature=ft, horizon=h, variant=lab, coef=r["coef"], lo=r["lo"], hi=r["hi"], n=r["n"], tickers=r["tickers"]))
    out = pd.DataFrame(rows); out.to_csv(f"E:/Trading Research/results/databento_mbo/resting_orders/artifacts/q3_{stage}/robust_h60.csv", index=False)
    print(out.round(2).to_string(index=False))

if __name__ == "__main__":
    main(sys.argv[1])
