"""Description, chosen after the 2023 read: the rule against its random partners BEFORE the spread, by entry spread and time of day (the rule buys at wider spreads than random moments do, so net numbers mix the two).

    python -m research.databento_mbo.accel_imbalance.before_spread"""
import json

import numpy as np
import pandas as pd

from .analyze import CFG, OUT, RES, WS, ci, mean, weights


def main():
    d = pd.read_parquet(OUT / "2023_trades.parquet"); G = np.load(OUT / "2023.npz")["G"]; per = np.where(d.date <= CFG["data"]["develop"][1], "H1", "H2"); out = {}
    groups = [("all", "all", np.ones(len(d), bool))] + [("spread", l, ((d.spread >= a) & (d.spread < b)).to_numpy()) for l, a, b in (("under 25 bp", 0, 25), ("25-50 bp", 25, 50), ("50-100 bp", 50, 1e9))]
    groups += [("time", l, ((d.t_dec >= a) & (d.t_dec < b)).to_numpy()) for l, a, b in (("08:00-09:30", 0, 19.8e6), ("09:30-10:00", 19.8e6, 21.6e6), ("10:00-11:30", 21.6e6, 27e6), ("11:30-15:30", 27e6, 1e12))]
    for w in WS:
        for p in ("H1", "H2"):
            for kind, lab, g in groups:
                m = (d.w == w).to_numpy() & (per == p) & g; e = d[m]; c, n, W = weights(e.ticker); x = e.bid_gross.to_numpy(); r = {"n": int(m.sum()), "rule": ci(mean(x, c, n, W)), "paid": float((e.bid_gross - e.bid).mean())}
                for q, s in enumerate(("random_day", "random_near")):
                    r[s] = ci(mean(x - np.nanmean(G[m][:, q], 1), c, n, W))
                out[f"{w}s {p} {kind} {lab}"] = r
    json.dump(out, open(RES / "before_spread_2023.json", "w"), indent=0); F = lambda v: "{:6.1f} [{:6.1f},{:6.1f}]".format(v["mean"], v["lo"], v["hi"])
    for k, v in out.items():
        print(k.ljust(30), v["n"], "rule", F(v["rule"]), "vs day", F(v["random_day"]), "vs near", F(v["random_near"]), "spread paid", round(v["paid"], 1))


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore"); main()
