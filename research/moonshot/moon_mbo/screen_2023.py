"""moon_mbo screen (DISCOVERY ONLY, 2023): signed Nasdaq MBO flow / book features vs NBBO forward mid returns.

Labels come from the Terminal dataset mbo_absorption_pool (2,015 2023 events, 1 s rows from tau to tau+35 min, NBBO mid labels and
a long round trip `fwd_take_bp_h_t10000` = buy ask 500 ms after g, sell bid h later). Features are computed here from the cached
per-second Nasdaq rows (cache/mbo/feed/*.v4.npz), causally: a decision at t_ms (= k*1000+500) reads rows stamped <= k*1000.
Screen = hypotheses only; candidates go through the engine.

Output: research/moonshot/moon_mbo/screen_2023.parquet (features + labels, subsampled every 5 s)."""
import os
import sys
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
CACHE = os.path.join(WT, "Terminal", "replay_terminal", "cache", "mbo", "feed")
DS = os.path.join(WT, "Terminal", "replay_terminal", "user", "datasets", "mbo_absorption_pool", "data.parquet")
STEP = int(sys.argv[1]) if len(sys.argv) > 1 else 5
NS = 16 * 3600 + 2

cols = ["ticker", "date", "t_ms", "x12", "x17", "x18", "fwd_mid_bp_5", "fwd_mid_bp_30", "fwd_mid_bp_60", "fwd_mid_bp_300",
        "fwd_take_bp_30_t10000", "fwd_take_bp_60_t10000", "fwd_take_bp_300_t10000"]
lab = pq.read_table(DS, columns=cols).to_pandas()
lab = lab.rename(columns={"x12": "since_tau_s", "x17": "spread_bps", "x18": "price"})
lab = lab[((lab.t_ms - 500) // 1000) % STEP == 0]


def dense(z):
    k = (z["t"] / 1000).astype(np.int64)
    k = np.clip(k, 0, NS - 1)
    out = {}
    for c in ("fill_a", "fill_b", "add_a", "add_b", "can_a", "can_b", "msgs"):
        a = np.zeros(NS)
        np.add.at(a, k, z[c])
        out[c] = np.cumsum(a)                     # cumulative flow through second k
    for c in ("bid1", "ask1", "bq1", "aq1", "da1", "db1", "da2", "db2", "da5", "db5"):
        a = np.full(NS, np.nan)
        a[k] = z[c]
        idx = np.where(~np.isnan(a), np.arange(NS), 0)
        np.maximum.accumulate(idx, out=idx)
        f = a[idx]
        f[:k.min()] = np.nan
        out[c] = f
    # per-second max downward jump of the Nasdaq bid / upward jump of the ask (sweeps), and second-level price change
    return out


def win(c, k, w):
    lo = np.clip(k - w, 0, None)
    return c[k] - c[lo]


rows = []
groups = lab.groupby(["ticker", "date"], sort=False)
for i, ((tk, dt), g) in enumerate(groups):
    p = os.path.join(CACHE, f"{tk}_{dt}.v4.npz")
    if not os.path.isfile(p):
        continue
    z = np.load(p)
    if len(z["t"]) < 100:
        continue
    d = dense(z)
    k = ((g.t_ms.values - 500) // 1000).astype(np.int64)
    k = np.clip(k, 0, NS - 1)
    f = {}
    mid = 0.5 * (d["bid1"] + d["ask1"])
    with np.errstate(all="ignore"):
        for w in (5, 15, 30, 60, 120):
            fa, fb = win(d["fill_a"], k, w), win(d["fill_b"], k, w)
            f[f"tsi{w}"] = (fa - fb) / (fa + fb)                                   # Nasdaq buy-aggressor imbalance (fill_a = resting ask hit)
            f[f"flow{w}"] = np.log1p(fa + fb)
            ca, cb = win(d["can_a"], k, w) - fa, win(d["can_b"], k, w) - fb      # pure cancels (can_* includes size leaving after fills)
            aa, ab = win(d["add_a"], k, w), win(d["add_b"], k, w)
            f[f"pull_a{w}"] = ca / (aa + 1.0)                                     # ask cancel-to-add
            f[f"pull_b{w}"] = cb / (ab + 1.0)
            f[f"netadd{w}"] = ((ab - cb) - (aa - ca)) / (ab + aa + cb + ca + 1.0)  # net liquidity added bid minus ask
            m0 = mid[np.clip(k - w, 0, None)]
            f[f"ret{w}"] = (mid[k] / m0 - 1) * 1e4
            f[f"dask{w}"] = np.log((d["da2"][k] + 1) / (d["da2"][np.clip(k - w, 0, None)] + 1))
            f[f"dbid{w}"] = np.log((d["db2"][k] + 1) / (d["db2"][np.clip(k - w, 0, None)] + 1))
            # distribution at the ask: buyers hit the ask for many $ while the Nasdaq ask did not rise
            a0 = d["ask1"][np.clip(k - w, 0, None)]
            f[f"absorb_a{w}"] = np.where(d["ask1"][k] <= a0, fa / (d["da1"][np.clip(k - w, 0, None)] + 1.0), 0.0)
            b0 = d["bid1"][np.clip(k - w, 0, None)]
            f[f"absorb_b{w}"] = np.where(d["bid1"][k] >= b0, fb / (d["db1"][np.clip(k - w, 0, None)] + 1.0), 0.0)
            f[f"fill_rel{w}"] = (fa + fb) / (win(d["fill_a"], k, 1800) + win(d["fill_b"], k, 1800) + 1.0) * (1800.0 / w)
        f["imb1"] = (d["db1"][k] - d["da1"][k]) / (d["db1"][k] + d["da1"][k])
        f["imb2"] = (d["db2"][k] - d["da2"][k]) / (d["db2"][k] + d["da2"][k])
        f["imb5"] = (d["db5"][k] - d["da5"][k]) / (d["db5"][k] + d["da5"][k])
        f["imbq"] = (d["bq1"][k] * d["bid1"][k] - d["aq1"][k] * d["ask1"][k]) / (d["bq1"][k] * d["bid1"][k] + d["aq1"][k] * d["ask1"][k])
        f["dimb2_30"] = f["imb2"] - (d["db2"][np.clip(k - 30, 0, None)] - d["da2"][np.clip(k - 30, 0, None)]) / (d["db2"][np.clip(k - 30, 0, None)] + d["da2"][np.clip(k - 30, 0, None)])
        f["nq_spread"] = (d["ask1"][k] / d["bid1"][k] - 1) * 1e4
        f["msg_rz"] = np.log1p(win(d["msgs"], k, 10) / 10.0) - np.log1p(win(d["msgs"], k, 1800) / 1800.0)
        # run-up from the 30 min Nasdaq-mid low and drawdown from 30 min high (burst-relative state)
        hi = pd.Series(mid).rolling(600, min_periods=1).max().values
        lo = pd.Series(mid).rolling(600, min_periods=1).min().values
        f["dd600"] = (mid[k] / hi[k] - 1) * 1e4
        f["ru600"] = (mid[k] / lo[k] - 1) * 1e4
    fd = pd.DataFrame(f)
    fd.index = g.index
    rows.append(pd.concat([g, fd], axis=1))
    if i % 200 == 0:
        print(i, tk, dt, flush=True)

out = pd.concat(rows)
out.to_parquet(os.path.join(ROOT, f"screen_2023_s{STEP}.parquet"))
print(out.shape, out.ticker.nunique(), out.groupby(["ticker", "date"]).ngroups)
