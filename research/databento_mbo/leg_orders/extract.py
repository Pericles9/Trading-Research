"""Leg / pause / resolution study, step 1: one pass over every 2023 order file -> tables of pauses, phase segments and aligned flow curves.

    python -m research.databento_mbo.leg_orders.extract [workers]

Plan: config/leg_orders.json. Labels: Terminal/replay_terminal/legs.py; order tables: Terminal/replay_terminal/order_life.py (the same code the Terminal's
order map draws). Output: Terminal/replay_terminal/cache/mbo/leg_study/ (rebuildable)."""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C, legs as LG, mbo_store as M, order_life as OL
from Terminal.replay_terminal.day_store import session_window

CFG = json.loads((C.REPO / "config" / "leg_orders.json").read_text(encoding="utf-8"))
OUT = C.CACHE_DIR / "mbo" / "leg_study"
VARIANTS = {"base": {}, "leg3": {"leg_pct": .03}, "leg8": {"leg_pct": .08}, "stall30": {"stall_s": 30}, "stall120": {"stall_s": 120}}
FLOW = list(OL.FLOW); DEPTH = ["dep_b", "dep_a", "old_b", "old_a"]
B, NB = 5, 36                                               # aligned curves: 36 bins of 5 s, -120 s to +60 s


def one(job):
    tk, date, path = job
    try:
        d = OL.build(OL.read_raw(path, recv=True), session_window(date)[2])
    except Exception as e:
        return tk, date, repr(e), [], [], []
    s0, s1 = LG.START_S, LG.END_S
    g = np.arange(s0 - 700, s1 + 121); sec = (d["t"] / 1000).astype(np.int64)
    m = (sec >= g[0]) & (sec <= g[-1]); at = sec[m] - g[0]
    F = {}
    for c in FLOW:
        v = np.zeros(g.size); v[at] = d[c][m]; F[c] = np.r_[0.0, np.cumsum(v)]
    last = np.searchsorted(d["t"], g * 1000.0, side="right") - 1
    hold = lambda c: np.where(last >= 0, d[c][np.clip(last, 0, None)], np.nan)
    H = {c: hold(c) for c in DEPTH + ["big_b", "big_a", "bid", "ask", "n_b", "n_a"]}
    D = {c: np.r_[0.0, np.cumsum(np.nan_to_num(H[c]))] for c in DEPTH}
    printed = np.flatnonzero(np.diff(F["prt"]) > 0)
    ix = lambda s: int(s) - g[0]
    S = lambda c, a, b: F[c][ix(b) + 1] - F[c][ix(a) + 1]          # seconds (a, b]
    P, G, A = [], [], []
    for vn, pr in VARIANTS.items():
        q = {**LG.PARAMS, **pr}
        gm, mid = LG.grid_mid(d["t"], d["bid"], d["ask"], s0, s1, q["max_spread"])
        _, seg, pz = LG.run(mid, **pr)
        for k, z in enumerate(pz):
            lo, hi, kn, en = (int(gm[int(x)]) for x in z[:4]); f = kn - 1; ext = LG.EXIT[int(z[4])]
            w = {c: S(c, hi, f) for c in FLOW}; l = {c: S(c, lo, hi) for c in FLOW}; J = ix(f)
            pp = printed[(printed >= ix(lo)) & (printed <= ix(en))]; gap = int(np.diff(np.r_[ix(lo), pp, ix(en)]).max())
            mk = mid[kn - s0]
            r = dict(variant=vn, ticker=tk, date=date, k=k, t_low=lo, t_high=hi, t_known=kn, t_end=en, exit=ext, low=z[5], high=z[6], height=z[7], mid=mk, bid=H["bid"][J], ask=H["ask"][J], gap=gap,
                     buy=H["ask"][ix(kn + 1)], sell=H["bid"][ix(min(en, s1) + 1)], n_b=H["n_b"][J], n_a=H["n_a"][J], **{c: H[c][J] for c in DEPTH + ["big_b", "big_a"]},
                     **{"p_" + c: w[c] for c in FLOW}, **{"l_" + c: l[c] for c in FLOW})
            P.append(r)
            if vn == "base":
                for anchor, c0 in (("high", hi), ("end", en)):
                    if anchor == "end" and ext not in ("up", "down"):
                        continue
                    e = np.clip(ix(c0) + 1 + np.arange(-120, 61, B), 0, g.size)
                    A.append((tk, date, k, anchor, ext, np.array([np.diff(F[c][e]) for c in FLOW] + [np.diff(D[c][e]) / B for c in DEPTH], np.float32)))
        if vn == "base":
            for x in seg:
                a, b = int(gm[int(x[1])]), int(gm[int(x[2])])
                if b > a:
                    G.append(dict(ticker=tk, date=date, kind=LG.NAMES[int(x[0])], s0=a, s1=b, p0=mid[a - s0], p1=mid[b - s0], **{c: S(c, a, b) for c in FLOW},
                                  **{c: (D[c][ix(b) + 1] - D[c][ix(a) + 1]) / (b - a) for c in DEPTH}))
    return tk, date, None, P, G, A


def main():
    ev = pd.read_parquet(C.CACHE_DIR / "events_catalog.parquet", columns=["ticker", "event_date_canonical", "in_scope"]).rename(columns={"event_date_canonical": "date"})
    ok = set(map(tuple, ev[ev.in_scope].assign(date=ev.date.astype(str))[["ticker", "date"]].values))
    inv = {k: v for k, v in M.MboStore().inventory().items() if k[1][:4] == "2023"}
    jobs = [(t, d, str(M.raw_file(v))) for (t, d), v in sorted(inv.items(), key=lambda kv: -kv[1]["records"]) if (t, d) in ok]
    print(f"{len(inv)} files, {len(jobs)} in scope", flush=True)
    t = time.time(); P, G, A, bad = [], [], [], []
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 10) as ex:
        for i, (tk, dt, err, p, g, a) in enumerate(ex.map(one, jobs, chunksize=4)):
            if err:
                bad.append((tk, dt, err))
            P += p; G += g; A += a
            if i % 500 == 499:
                print(i + 1, round(time.time() - t), "s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(P).to_parquet(OUT / "pauses.parquet"); pd.DataFrame(G).to_parquet(OUT / "segments.parquet")
    pd.DataFrame([a[:5] for a in A], columns=["ticker", "date", "k", "anchor", "exit"]).to_parquet(OUT / "curves_index.parquet")
    np.save(OUT / "curves.npy", np.stack([a[5] for a in A]))
    json.dump({"files": len(inv), "in_scope": len(jobs), "failed": bad, "columns": FLOW + DEPTH}, open(OUT / "meta.json", "w"), indent=1)
    print("done", len(P), "pauses", len(G), "segments", len(A), "curves; failed", len(bad), bad[:3], round(time.time() - t), "s")


if __name__ == "__main__":
    main()
