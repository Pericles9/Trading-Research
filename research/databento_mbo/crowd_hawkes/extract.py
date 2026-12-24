"""Order files -> cleaned event streams and a one-second quote grid, one small file per event-day.   python -m research.databento_mbo.crowd_hawkes.extract OUT part nparts"""
import json, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C, mbo_store as M, order_life as OL
from Terminal.replay_terminal.day_store import session_window

CFG = json.loads((C.REPO / "config" / "crowd_hawkes.json").read_text())
T0, T1 = 5.5 * 3600, 12 * 3600                             # 09:30-16:00 in seconds after 04:00


def sample():
    ev = pd.read_parquet(C.CACHE_DIR / "events_catalog.parquet", columns=["ticker", "event_date_canonical", "in_scope"])
    ok = set(zip(ev[ev.in_scope].ticker, ev[ev.in_scope].event_date_canonical.astype(str)))
    inv = M.MboStore().inventory()
    p = pd.DataFrame([(t, d, str(M.raw_file(v)), v["records"]) for (t, d), v in inv.items() if d[:4] == "2023" and (t, d) in ok], columns=["ticker", "date", "path", "records"]).sort_values(["ticker", "date"])
    p = p.sample(frac=1, random_state=CFG["seed"])
    a = p[p.date < "2023-07-01"].drop_duplicates("ticker").head(CFG["n_fit"]).assign(half="fit")
    b = p[(p.date >= "2023-07-01") & ~p.ticker.isin(a.ticker)].drop_duplicates("ticker").head(CFG["n_test"]).assign(half="test")
    return pd.concat([a, b]).sort_values("records", ascending=False).reset_index(drop=True)


def merge(t, gap):
    """Index of the first fill of each burst (gap from the PREVIOUS fill)."""
    return np.flatnonzero(np.r_[True, np.diff(t) > gap]) if t.size else np.zeros(0, int)


def one(path, date, d=None):
    t0 = session_window(date)[2]
    d = d or OL.build(OL.read_raw(path, recv=True), t0)
    s = lambda ns: (ns - t0) / 1e9
    ev = []; raw = 0
    ft = s(d["r_t"]); fk = d["r_k"] == OL.FILLED; side = d["o_ask"][d["r_o"]]; px = d["o_px"][d["r_o"]]
    f = np.flatnonzero(fk); at = ft[f]; ap = px[f]
    # new high of the day / new low of the last 10 minutes, against fills strictly before this order began
    hi_before = np.r_[-np.inf, np.maximum.accumulate(ap)[:-1]] if f.size else ap
    lo = pd.Series(ap, index=pd.to_timedelta(at, unit="s")).rolling("600s", closed="left").min().fillna(np.inf).to_numpy() if f.size else ap
    for sd, base in ((1, 0), (0, 2)):                        # an ask was filled = a buy; a bid was filled = a sell
        j = np.flatnonzero(side[f] == sd); g = merge(at[j], CFG["merge_ms"] / 1e3)
        if not j.size:
            continue
        grp = np.searchsorted(g, np.arange(j.size), side="right") - 1
        hit = (ap[j] > hi_before[j]) if sd == 1 else (ap[j] < lo[j])
        flag = np.bincount(grp, weights=hit) > 0
        ev.append((at[j][g], base + flag.astype(int))); raw += int(((at[j] >= T0) & (at[j] < T1)).sum())
    st = d["t"] / 1000.0
    def touch(t, c):
        i = np.searchsorted(st, t, side="right") - 1
        return np.where(i >= 0, d[c][np.clip(i, 0, None)], np.nan)
    pull = d["r_k"] == OL.PULLED
    for t, sd, p, kb in ((s(d["o_t0"]), d["o_ask"], d["o_px"], 4), (ft[pull], side[pull], px[pull], 6)):
        with np.errstate(invalid="ignore"):
            near = np.where(sd == 0, p >= touch(t, "bid") * .99, p <= touch(t, "ask") * 1.01)
        ev.append((t[near], kb + sd[near].astype(int)))
    t = np.concatenate([e[0] for e in ev]); k = np.concatenate([e[1] for e in ev]); m = (t >= T0) & (t < T1); t, k = t[m], k[m]; o = np.argsort(t, kind="stable")
    g = np.arange(int(T0), int(T1) + 1); i = np.searchsorted(st, g, side="right") - 1
    q = lambda c: np.where(i >= 0, d[c][np.clip(i, 0, None)], np.nan).astype(np.float32)
    fi = np.searchsorted(at, g, side="right"); cm = np.r_[np.nan, np.maximum.accumulate(ap)] if f.size else np.array([np.nan])
    return dict(t=t[o] - T0, k=k[o].astype(np.int8), bid=q("bid"), ask=q("ask"), hi=cm[fi].astype(np.float32), raw=raw)


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); part, n = int(sys.argv[2]), int(sys.argv[3])
    S = sample(); t = time.time(); bad = []
    if part == 0:
        S.drop(columns="path").to_csv(out / "sample.csv", index=False)
    for r in S.iloc[part::n].itertuples():
        f = out / f"{r.half}_{r.ticker}_{r.date}.npz"
        if f.exists():
            continue
        try:
            np.savez_compressed(f, **one(r.path, r.date))
        except Exception as e:
            bad.append((r.ticker, r.date, repr(e)))
    print(part, "done", round(time.time() - t), "s; failed", bad)
