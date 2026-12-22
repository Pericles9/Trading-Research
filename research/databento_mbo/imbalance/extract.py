"""When and where order imbalance predicts, step 1: every 2023 order file -> one row per 10 s with signals known then and prices after. Plan: config/imbalance_when_where.json.

    python -m research.databento_mbo.imbalance.extract [workers]

Output (rebuildable): Terminal/replay_terminal/cache/mbo/imbalance/{rows,legs}.parquet"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C, legs as LG, mbo_store as M, order_life as OL
from Terminal.replay_terminal.day_store import session_window

CFG = json.loads((C.REPO / "config" / "imbalance_when_where.json").read_text(encoding="utf-8"))
OUT = C.CACHE_DIR / "mbo" / "imbalance"
HZ = CFG["horizons_s"]
G0 = LG.START_S - 2000; G1 = LG.END_S + 310


def ratio(a, b):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(b > 0, a / b, np.nan)


def day(d):
    """Signals and forward prices from the per-second table. Every signal at second s uses rows stamped <= s; every outcome uses quotes standing at s, s+1 or later."""
    g = np.arange(G0, G1 + 1); sec = np.round(d["t"] / 1000).astype(np.int64); m = (sec >= g[0]) & (sec <= g[-1]); at = sec[m] - g[0]
    cs = {}
    for c in OL.FLOW:
        v = np.zeros(g.size); v[at] = d[c][m]; cs[c] = np.r_[0.0, np.cumsum(v)]
    W = lambda c, w, i: cs[c][i + 1] - cs[c][i + 1 - w]
    last = np.searchsorted(sec, g, side="right") - 1
    H = {c: np.where(last >= 0, d[c][np.clip(last, 0, None)], np.nan) for c in ("bid", "ask", "dep_b", "dep_a")}
    bid, ask = H["bid"], H["ask"]; good = ask > bid; mid = np.where(good, (bid + ask) / 2, np.nan)

    def sig(i):
        o = {}
        for w in (1, 10, 60):
            a, b = W("fill_a", w, i), W("fill_b", w, i); o[f"take{w}"] = ratio(a - b, a + b)
        for w in (10, 60):
            x = [[W(f"{k}_{s}", w, i) for k in ("add", "pull", "move", "fill")] for s in "ba"]
            net = [q[0] - q[1] - q[2] - q[3] for q in x]; o[f"flow{w}"] = ratio(net[0] - net[1], sum(sum(q) for q in x))
        o["depth"] = ratio(H["dep_b"][i] - H["dep_a"][i], H["dep_b"][i] + H["dep_a"][i])
        return o
    s0, s1 = LG.START_S, LG.END_S; gm, lm = LG.grid_mid(d["t"], bid=d["bid"], ask=d["ask"], s0=s0, s1=s1, max_spread=LG.PARAMS["max_spread"]); st, _, _ = LG.run(lm)
    i = np.arange(s0 + 10, s1, CFG["rows"]["every_s"]) - g[0]
    i = i[good[i] & ((ask[i] - bid[i]) <= .05 * mid[i]) & (W("msgs", 10, i) > 0)]
    if not i.size:
        return None, []
    o = sig(i); p = sig(i - 1800); L1 = sig(i - 1); L2 = sig(i - 2)
    o.update({"p_" + k: v for k, v in p.items()}); o.update({"l1_" + k: v for k, v in L1.items()}); o.update({"l2_" + k: v for k, v in L2.items()})
    j = i + g[0] - s0; hi = np.fmax.accumulate(np.where(np.isnan(lm), -np.inf, lm))
    run = pd.Series(lm).rolling(601, min_periods=1).min().to_numpy()
    o.update(s=i + g[0], mid=mid[i], spread=(ask[i] - bid[i]) / mid[i] * 1e4, phase=st[j], usd60=W("fill_a", 60, i) + W("fill_b", 60, i), off_high=(1 - mid[i] / np.maximum(hi[j], mid[i])) * 100, runup=(lm[j] / run[j] - 1) * 100,
             moved=mid[i] != mid[i - 1])
    into = np.flatnonzero((st == 1) & (np.r_[0, st[:-1]] != 1)); nx = np.searchsorted(into, j, side="right"); wait = np.where(nx < into.size, into[np.clip(nx, 0, max(into.size - 1, 0))] - j, 10 ** 6) if into.size else np.full(j.size, 10 ** 6)
    o["leg_in"] = wait
    e = i + 1
    for h in HZ:
        o[f"mid{h}"] = (mid[i + h] / mid[i] - 1) * 1e4
        ok = good[e] & good[e + h]; o[f"enter{h}"] = np.where(ok, (bid[e + h] / ask[e] - 1) * 1e4, np.nan); o[f"hold{h}"] = np.where(ok, (bid[e + h] / bid[e] - 1) * 1e4, np.nan)
    legs = []
    if into.size:
        ends = np.flatnonzero((st != 1) & (np.r_[0, st[:-1]] == 1)); q = sig(into + s0 - g[0])
        for n, a in enumerate(into):
            z = ends[ends > a]; b = z[0] if z.size else st.size; w = lm[a:b]; k = int(np.nanargmax(w))
            legs.append(dict(s=a + s0, frm=int(st[a - 1]) if a else 0, rise=(w[k] / w[0] - 1) * 1e4, secs=k, open=not z.size, spread=(ask[a + s0 - g[0]] / bid[a + s0 - g[0]] - 1) * 1e4, **{c: float(v[n]) for c, v in q.items()}))
    return {k: np.asarray(v, np.float32) for k, v in o.items()}, legs


def one(job):
    tk, date, path = job
    try:
        r, l = day(OL.build(OL.read_raw(path, recv=True), session_window(date)[2]))
        return tk, date, None, r, l
    except Exception as e:
        return tk, date, repr(e), None, []


def main():
    ev = pd.read_parquet(C.CACHE_DIR / "events_catalog.parquet", columns=["ticker", "event_date_canonical", "in_scope"]).rename(columns={"event_date_canonical": "date"})
    ok = set(map(tuple, ev[ev.in_scope].assign(date=ev.date.astype(str))[["ticker", "date"]].values))
    inv = {k: v for k, v in M.MboStore().inventory().items() if k[1][:4] == "2023"}
    jobs = [(t, d, str(M.raw_file(v))) for (t, d), v in sorted(inv.items(), key=lambda kv: -kv[1]["records"]) if (t, d) in ok]
    t = time.time(); R, G, bad = [], [], []
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 10) as ex:
        for tk, dt, err, r, l in ex.map(one, jobs, chunksize=4):
            if err:
                bad.append((tk, dt, err))
            if r:
                f = pd.DataFrame(r); f.insert(0, "date", dt); f.insert(0, "ticker", tk); f["date"] = f.date.astype("category"); f["ticker"] = f.ticker.astype("category"); R.append(f)
            G += [dict(ticker=tk, date=dt, **x) for x in l]
    OUT.mkdir(parents=True, exist_ok=True)
    R = pd.concat([f.assign(ticker=f.ticker.astype(str), date=f.date.astype(str)) for f in R], ignore_index=True); R["ticker"] = R.ticker.astype("category"); R["date"] = R.date.astype("category")
    R.to_parquet(OUT / "rows.parquet", compression="zstd"); pd.DataFrame(G).to_parquet(OUT / "legs.parquet")
    json.dump({"jobs": len(jobs), "failed": bad, "rows": len(R), "legs": len(G)}, open(OUT / "meta.json", "w"))
    print("jobs", len(jobs), "rows", len(R), "legs", len(G), "failed", len(bad), bad[:3], round(time.time() - t), "s", (OUT / "rows.parquet").stat().st_size >> 20, "MB")


if __name__ == "__main__":
    main()
