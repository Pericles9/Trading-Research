"""One small table per event-day: features known at each decision, and results after the spread.   python -m ...features OUT part nparts [limit]"""
import json, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C, mbo_store as M, order_life as OL
from Terminal.replay_terminal.day_store import session_window
from ..crowd_hawkes.core import memory
from ..crowd_hawkes.extract import T0, T1, one

T = int(T1 - T0); HL = np.array([1., 10., 60.]); BETA = np.log(2) / HL
BASE = ["r10", "r30", "r60", "r300", "r900", "vol", "logp", "spread", "from_high", "from_low", "act", "dollars", "sec"]


def sample():
    ev = pd.read_parquet(C.CACHE_DIR / "events_catalog.parquet", columns=["ticker", "event_date_canonical", "in_scope"]); e = ev[ev.in_scope]
    ok = set(zip(e.ticker, e.event_date_canonical.astype(str)))
    p = pd.DataFrame([(t, d, str(M.raw_file(v)), v["records"]) for (t, d), v in M.MboStore().inventory().items() if d[:4] == "2023" and (t, d) in ok], columns=["ticker", "date", "path", "records"])
    a = p[p.date < "2023-07-01"].assign(half="train"); b = p[(p.date >= "2023-07-01") & ~p.ticker.isin(a.ticker)].assign(half="test")
    return pd.concat([a, b]).sort_values("records", ascending=False).reset_index(drop=True)


def day(path, date):
    t0 = session_window(date)[2]; d = OL.build(OL.read_raw(path, recv=True), t0); z = one(path, date, d); t, k = z["t"], z["k"].astype(np.int64)
    bid, ask, hi = (z[c].astype(float) for c in ("bid", "ask", "hi")); m0 = (bid + ask) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        good = (ask > bid) & (bid > 0) & ((ask - bid) / m0 <= .05)
    mid = pd.Series(np.where(good, m0, np.nan)).ffill().to_numpy()
    g = np.arange(300, T - 301, 10); cum = lambda mask: np.r_[0, np.cumsum(mask)]
    n = {j: cum(k == j) for j in range(8)}; cnt = lambda js, w: sum(n[j][np.searchsorted(t, g)] - n[j][np.searchsorted(t, g - w)] for j in js).astype(float)
    act = cnt((0, 1, 2, 3), 300); ok = good[g] & good[g + 1] & (act >= 20)
    if ok.sum() < 5:
        return None
    ratio = lambda a, b: np.divide(a - b, a + b, out=np.zeros_like(a), where=(a + b) > 0)
    st = d["t"] / 1000.0 - T0
    flow = lambda c, w: (lambda q: q[np.searchsorted(st, g, "right")] - q[np.searchsorted(st, g - w, "right")])(np.r_[0.0, np.cumsum(d[c])])
    at = np.clip(np.searchsorted(st, g, "right") - 1, 0, None); last = lambda c: np.nan_to_num(d[c][at].astype(float))
    ret = lambda w: (mid[g] / mid[np.maximum(g - w, 0)] - 1) * 1e4
    r10 = pd.Series(mid).pct_change(10, fill_method=None).to_numpy() * 1e4; vol = pd.Series(r10[::10]).rolling(30, min_periods=5).std().to_numpy()
    f = {f"r{w}": ret(w) for w in (10, 30, 60, 300, 900)}
    f |= {"vol": vol[g // 10], "logp": np.log(mid[g]), "spread": (ask - bid)[g] / m0[g] * 1e4, "from_high": (mid[g] / hi[g] - 1) * 1e4, "from_low": (mid[g] / pd.Series(mid).rolling(600, min_periods=1).min().to_numpy()[g] - 1) * 1e4,
          "act": act, "dollars": np.log1p(flow("prt", 300)), "sec": g.astype(float)}
    for w in (10, 60, 300):
        f[f"net_n{w}"] = ratio(cnt((0, 1), w), cnt((2, 3), w)); f[f"net_usd{w}"] = ratio(flow("fill_a", w), flow("fill_b", w)); f[f"net_add{w}"] = ratio(flow("add_b", w), flow("add_a", w)); f[f"net_pull{w}"] = ratio(flow("pull_a", w), flow("pull_b", w))
    f["hidden"] = flow("hid", 60) / np.maximum(flow("prt", 60), 1); f["hit_share_bid"] = flow("fill_b", 60) / np.maximum(flow("fill_b", 60) + flow("pull_b", 60), 1); f["hit_share_ask"] = flow("fill_a", 60) / np.maximum(flow("fill_a", 60) + flow("pull_a", 60), 1)
    db, da = last("dep_b"), last("dep_a"); f |= {"depth_imb": ratio(db, da), "count_imb": ratio(last("n_b"), last("n_a")), "depth_vs_flow": np.log1p(db + da) - np.log1p(flow("prt", 60))}
    for s, dep in (("b", db), ("a", da)):
        f[f"old_{s}"] = last(f"old_{s}") / np.maximum(dep, 1); f[f"big_{s}"] = last(f"big_{s}") / np.maximum(dep, 1)
    S = memory(t, k, 8, BETA, g.astype(float)); B = S[:, 0:3] + S[:, 3:6]; Q = S[:, 6:9] + S[:, 9:12]
    for j, h in enumerate((1, 10, 60)):
        f[f"hawkes_buy{h}"] = np.log1p(B[:, j] * 60); f[f"hawkes_sell{h}"] = np.log1p(Q[:, j] * 60)
    f["newhigh60"] = cnt((1,), 60); f["newlow60"] = cnt((3,), 60)
    gi = np.flatnonzero(good); e = g + 1
    for h in (60, 300):
        x = gi[np.minimum(np.searchsorted(gi, e + h), gi.size - 1)]
        f[f"y_long_{h}"] = (bid[x] / ask[e] - 1) * 1e4; f[f"y_short_{h}"] = (1 - ask[x] / bid[e]) * 1e4; f[f"y_mid_{h}"] = (m0[x] / m0[e] - 1) * 1e4; f[f"held_{h}"] = (x - e).astype(float)
    return pd.DataFrame({c: np.asarray(v)[ok].astype(np.float32) for c, v in f.items()})


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); part, n = int(sys.argv[2]), int(sys.argv[3]); S = sample(); t = time.time(); bad = []; thin = 0
    if part == 0:
        S.drop(columns="path").to_csv(out / "sample.csv", index=False)
    J = S.iloc[part::n]; J = J.tail(int(sys.argv[4])) if len(sys.argv) > 4 else J
    for r in J.itertuples():
        f = out / f"{r.half}_{r.ticker}_{r.date}.parquet"
        if f.exists():
            continue
        try:
            D = day(r.path, r.date)
            if D is None:
                thin += 1
            else:
                D.to_parquet(f)
        except Exception as e:
            bad.append((r.ticker, r.date, repr(e)))
    print(part, len(J), "days,", thin, "too quiet, failed", len(bad), bad[:3], round(time.time() - t), "s", flush=True)
