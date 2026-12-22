"""moon_mbo full-RTH screen on the Nasdaq book itself (DISCOVERY 2023 only).

Decisions every STEP s from max(09:30, tau) to 15:50. Features as in screen_2023.py plus day state (Nasdaq-mid drawdown from the
high so far, run-up from the low so far, time since tau, time of day). Labels are NASDAQ mid / NASDAQ spread (not NBBO): entry at the
book one second after the decision (>= 500 ms latency), exit h seconds later; round trip = signed mid return - mean of the two Nasdaq
spreads. A proxy; candidates go to the engine (NBBO, touch fills, fees)."""
import os
import sys
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
CACHE = os.path.join(WT, "Terminal", "replay_terminal", "cache", "mbo", "feed")
STEP = int(sys.argv[1]) if len(sys.argv) > 1 else 10
NS = 16 * 3600 + 2
RTH0, RTH1 = int(5.5 * 3600), int(11.833 * 3600)   # 09:30, 15:50 in s after 04:00
H = (60, 300, 900, 1800)
ev = pd.read_parquet(os.path.join(ROOT, "tau_2023.parquet"))


def dense(z):
    k = np.clip((z["t"] / 1000).astype(np.int64), 0, NS - 1)
    out = {}
    for c in ("fill_a", "fill_b", "add_a", "add_b", "can_a", "can_b", "msgs"):
        a = np.zeros(NS)
        np.add.at(a, k, z[c])
        out[c] = np.cumsum(a)
    for c in ("bid1", "ask1", "bq1", "aq1", "da1", "db1", "da2", "db2", "da5", "db5"):
        a = np.full(NS, np.nan)
        a[k] = z[c]
        idx = np.where(~np.isnan(a), np.arange(NS), 0)
        np.maximum.accumulate(idx, out=idx)
        f = a[idx]
        f[:k.min()] = np.nan
        out[c] = f
    return out


def lagged(a, k, w):
    return a[np.clip(k - w, 0, None)]


rows = []
for i, r in enumerate(ev.itertuples()):
    p = os.path.join(CACHE, f"{r.ticker}_{r.date}.v4.npz")
    if not os.path.isfile(p):
        continue
    z = np.load(p)
    if len(z["t"]) < 300:
        continue
    d = dense(z)
    tau_s = int(np.ceil(r.tau / 1000))
    start = max(RTH0, tau_s)
    k = np.arange(start + (-start) % STEP, RTH1, STEP)      # decision at second k+0.5 reads rows stamped <= k
    if len(k) < 5:
        continue
    mid = 0.5 * (d["bid1"] + d["ask1"])
    spr = (d["ask1"] / d["bid1"] - 1) * 1e4
    bad = ~(d["ask1"] > d["bid1"])
    mid[bad] = np.nan
    spr[bad] = np.nan
    f = {"ticker": r.ticker, "date": r.date, "k": k, "since_tau": k - tau_s, "tod": k}
    with np.errstate(all="ignore"):
        for w in (10, 30, 60, 300):
            fa, fb = d["fill_a"][k] - lagged(d["fill_a"], k, w), d["fill_b"][k] - lagged(d["fill_b"], k, w)
            f[f"tsi{w}"] = (fa - fb) / (fa + fb)
            f[f"flowz{w}"] = np.log1p((fa + fb) / w) - np.log1p((d["fill_a"][k] + d["fill_b"][k] - lagged(d["fill_a"], k, 1800) - lagged(d["fill_b"], k, 1800)) / 1800)
            ca = d["can_a"][k] - lagged(d["can_a"], k, w) - fa
            cb = d["can_b"][k] - lagged(d["can_b"], k, w) - fb
            aa = d["add_a"][k] - lagged(d["add_a"], k, w)
            ab = d["add_b"][k] - lagged(d["add_b"], k, w)
            f[f"pull_a{w}"] = ca / (aa + 1.0)
            f[f"pull_b{w}"] = cb / (ab + 1.0)
            f[f"netadd{w}"] = ((ab - cb) - (aa - ca)) / (ab + aa + cb + ca + 1.0)
            f[f"ret{w}"] = (mid[k] / lagged(mid, k, w) - 1) * 1e4
            f[f"dask{w}"] = np.log((d["da2"][k] + 1) / (lagged(d["da2"], k, w) + 1))
            f[f"dbid{w}"] = np.log((d["db2"][k] + 1) / (lagged(d["db2"], k, w) + 1))
            f[f"absorb_a{w}"] = np.where(d["ask1"][k] <= lagged(d["ask1"], k, w), fa / (lagged(d["da1"], k, w) + 1.0), 0.0)
            f[f"absorb_b{w}"] = np.where(d["bid1"][k] >= lagged(d["bid1"], k, w), fb / (lagged(d["db1"], k, w) + 1.0), 0.0)
        f["imb1"] = (d["db1"][k] - d["da1"][k]) / (d["db1"][k] + d["da1"][k])
        f["imb2"] = (d["db2"][k] - d["da2"][k]) / (d["db2"][k] + d["da2"][k])
        f["imb5"] = (d["db5"][k] - d["da5"][k]) / (d["db5"][k] + d["da5"][k])
        f["imbq"] = (d["bq1"][k] * d["bid1"][k] - d["aq1"][k] * d["ask1"][k]) / (d["bq1"][k] * d["bid1"][k] + d["aq1"][k] * d["ask1"][k])
        f["spread"] = spr[k]
        f["price"] = mid[k]
        f["depth2"] = np.log1p(d["db2"][k] + d["da2"][k])
        cmx = np.fmax.accumulate(np.where(np.isnan(mid), -np.inf, mid))
        cmn = np.fmin.accumulate(np.where(np.isnan(mid), np.inf, mid))
        f["dd_hod"] = (mid[k] / cmx[k] - 1) * 1e4
        f["ru_lod"] = (mid[k] / cmn[k] - 1) * 1e4
        f["hod_age"] = k - np.maximum.accumulate(np.where(mid >= cmx, np.arange(NS), 0))[k]
        f["dd600"] = (mid[k] / pd.Series(mid).rolling(600, min_periods=1).max().values[k] - 1) * 1e4
        e = k + 1
        for h in H:
            x = np.clip(e + h, 0, NS - 1)
            g = (mid[x] / mid[e] - 1) * 1e4
            c = 0.5 * (spr[e] + spr[x])
            g[e + h >= RTH1 + 600] = np.nan
            f[f"g{h}"] = g
            f[f"c{h}"] = c
        x = np.full_like(e, RTH1 + 300)   # 15:55 close-out
        f["gclose"] = (mid[x] / mid[e] - 1) * 1e4
        f["cclose"] = 0.5 * (spr[e] + spr[x])
    rows.append(pd.DataFrame(f))
    if i % 300 == 0:
        print(i, r.ticker, r.date, flush=True)
out = pd.concat(rows, ignore_index=True)
out.to_parquet(os.path.join(ROOT, f"screen_day_2023_s{STEP}.parquet"))
print(out.shape, out.ticker.nunique(), out.groupby(["ticker", "date"]).ngroups)
