"""Added after the read: is the leg-start result only coarse grouping? The same contrast (order flow, last 60 s) inside quarter-point steps of the rise already made, moments with no leg,
pause or pullback running and the rise under 5% (so the 5% line has not been crossed yet). Also what a buyer gets there, and the time-shifted placebo.

    python -m research.databento_mbo.imbalance.start_check"""
import json

import numpy as np
import pandas as pd

from .analyze import CFG, OUT, RES, Boot, side

d = pd.read_parquet(OUT / "rows.parquet", columns=["ticker", "date", "phase", "runup", "leg_in", "flow60", "p_flow60", "enter300", "hold300", "spread"]); d = d[(d.phase == 0) & (d.runup < 5)]
h1 = (d.date.astype(str) <= CFG["data"]["discovery"][1]).to_numpy(); R = {}
for nm, q in (("H1", h1), ("H2", ~h1)):
    x = d[q]; B = Boot(x.ticker.astype(str).to_numpy()); st = np.clip(np.floor(x.runup.to_numpy() * 4), 0, 19).astype(int); y = (x.leg_in <= 300).to_numpy().astype(float)
    for sig in ("flow60", "p_flow60"):
        sd = side(x[sig].to_numpy())
        for lo, hi in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5)):
            z = (st >= lo * 4) & (st < hi * 4) & (np.abs(sd) == 1); w = np.bincount(st[z] - lo * 4, minlength=4) / z.sum(); m, b, c, t = B.mean(np.where(z, (st - lo * 4) * 2 + (sd == 1), -1), 8, y); f = lambda v: (v.reshape(-1, 4, 2) * w[None, :, None]).sum(1); M = f(m[None])[0]; df = np.diff(f(b), axis=1)[:, 0]
            R[f"{nm} {sig} rise {lo}-{hi}%"] = dict(sell=M[0], buy=M[1], diff=M[1] - M[0], lo=np.nanquantile(df, .025), hi=np.nanquantile(df, .975), n_sell=int(c[::2].sum()), n_buy=int(c[1::2].sum()))
    sd = side(x.flow60.to_numpy()); z = np.where((sd == 1) & (x.runup.to_numpy() >= 3), 0, -1)
    for o in ("enter300", "hold300"):
        m, b, c, t = B.mean(z, 1, x[o].to_numpy().astype(float)); R[f"{nm} {o} after strong buying, rise 3-5%"] = dict(mean=m[0], lo=np.quantile(b, .025), hi=np.quantile(b, .975), n=int(c[0]), tickers=int(t[0]))
json.dump(R, open(RES / "start_check.json", "w"), indent=0, default=float)
for k, v in R.items():
    print(k, {a: round(float(b), 3) for a, b in v.items()})
