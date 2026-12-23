"""Accelerating rise in, imbalance out, against random trades. Step 1: play every trade and its random partners through the Terminal's engine. Plan: config/accel_imbalance.json.

    python -m research.databento_mbo.accel_imbalance.run clock            entry times on the development-sample days (times only) -> clock_pool.json
    python -m research.databento_mbo.accel_imbalance.run dev|2023|2024 [workers]

Output (rebuildable): cache/mbo/accel_imbalance/{tag}.npz + {tag}_trades.parquet. `K[trade, order, k]` is the net bp of the real entry if the leave signal came k steps after it (k = 61: never); `D[trade, control, draw, order]`
the net bp of its random partners under the rule's own exit; `DG` the same before the spread, for the plain bid order."""
import json
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor

from research.databento_mbo.imbalance_exit import run as X                 # first: it limits the maths threads before numpy loads

import numpy as np
import pandas as pd

from Terminal.replay_terminal import config as C

CFG = json.loads((C.REPO / "config" / "accel_imbalance.json").read_text(encoding="utf-8"))
OUT = C.CACHE_DIR / "mbo" / "accel_imbalance"
RES = C.REPO / "results" / "databento_mbo" / "accel_imbalance"
WS, ORDERS, ND, KN = CFG["entry"]["windows_s"], ("bid", "rest"), CFG["draws"], 61
POOL = RES / "clock_pool.json"


def strat():
    import importlib
    return importlib.import_module("Terminal.replay_terminal.strategies.agent_accel_imbalance")


def load(tk, date):
    from Terminal.replay_terminal.backtest import jobs as J
    from Terminal.replay_terminal.backtest.ctx import Ctx
    from Terminal.replay_terminal.backtest.engine import Market, Settings
    e = CFG["engine"]; st = Settings.from_dict({k: v for k, v in e.items() if k != "notional"}); src, cx = J._loader(None).source(tk, date, 1)
    return Ctx(src.feed(None, st.signal_lag_ms, None, cx), st.step_s, cx), Market(src.feed(None, 0.0, None, cx), getattr(src, "halts", None)), st


def play(ctx, mk, st, points, ks, order):
    """{(i, k): trade} for entries at `points`, each leaving on a signal ks steps later. Entries closer than 366 s go in separate runs, so none blocks another."""
    from Terminal.replay_terminal.backtest.engine import simulate
    from Terminal.replay_terminal.backtest.strategy import Plan, Size
    S = strat(); ex, size, gap = S.exits(order), Size(notional=CFG["engine"]["notional"]), KN + 13; out, todo = {}, sorted(set(zip(points, ks)))
    while todo:
        enter, leave, rest, nxt, now = np.zeros(ctx.n, bool), np.zeros(ctx.n, bool), [], -1, {}
        for i, k in todo:
            if i < nxt:
                rest.append((i, k)); continue
            enter[i] = True; now[i] = k; nxt = i + gap
            if k < KN:
                leave[i + k] = True
        tr, _ = simulate(Plan(enter=enter, exit=leave, exits=ex, size=size), ctx.g, mk, st, None)
        out.update({(t["i"], now[t["i"]]): t for t in tr if t["status"] == "closed"}); todo = rest
    return out


def day(job):
    tk, date, clock_only = job
    try:
        from Terminal.replay_terminal.backtest import jobs as J
        S = strat(); ctx, mk, st = load(tk, date); E = {w: S.entries(ctx, w) for w in WS}
        if clock_only:
            return tk, date, None, {str(w): [float(ctx.g[i]) for i in E[w]] for w in WS}, None
        rows, K, D, G = [], [], [], []
        if any(E.values()):
            ok = S.eligible(ctx); sell = S.selling(ctx); pool = json.loads(POOL.read_text())
            def first(i):
                h = np.flatnonzero(sell[i + 1:i + KN]); return int(h[0]) + 1 if h.size else KN
            for w in WS:
                if not E[w]:
                    continue
                rng = np.random.default_rng([CFG["seed"], w, zlib.crc32(f"{tk}{date}".encode())]); P = np.full((len(E[w]), 2, ND), -1)
                for a, i in enumerate(E[w]):
                    t = rng.choice(pool[str(w)], 400) + rng.uniform(-3e5, 3e5, 400); j = np.searchsorted(ctx.g, t); j = j[j < ctx.n]; j = j[ok[j]][:ND]; P[a, 0, :j.size] = j
                    j = np.arange(i + 72, min(i + 792, ctx.n)); j = j[ok[j]]
                    if j.size:
                        P[a, 1] = rng.choice(j, ND)
                pts = [int(x) for x in P[P >= 0]]; kr = {x: first(x) for x in set(pts)}
                R = {o: play(ctx, mk, st, pts, [kr[x] for x in pts], o) for o in ORDERS}
                Q = {o: {} for o in ORDERS}
                for o in ORDERS:
                    for k in range(1, KN + 1):
                        Q[o].update(play(ctx, mk, st, E[w], [k] * len(E[w]), o))
                for a, i in enumerate(E[w]):
                    if any((i, k) not in Q[o] for o in ORDERS for k in range(1, KN + 1)):
                        continue
                    k = first(i); t, r = Q["bid"][i, k], Q["rest"][i, k]; mid = (t["entry_bid"] + t["entry_ask"]) / 2
                    rows.append(dict(ticker=tk, date=date, w=w, i=i, t_dec=t["t_dec"], px=t["entry_px"], spread=(t["entry_ask"] - t["entry_bid"]) / mid * 1e4, k=k, bid=t["net_bp"], bid_gross=t["gross_bp"], bid_why=t["exit_reason"], bid_held=t["hold_s"],
                                     rest=r["net_bp"], rest_gross=r["gross_bp"], rest_why=r["exit_reason"], rest_held=r["hold_s"]))
                    K.append([[Q[o][i, q]["net_bp"] for q in range(1, KN + 1)] for o in ORDERS])
                    f = lambda x, o, c: R[o][x, kr[x]][c] if x >= 0 and (x, kr[x]) in R[o] else np.nan
                    D.append([[[f(int(x), o, "net_bp") for o in ORDERS] for x in P[a, c]] for c in range(2)]); G.append([[f(int(x), "bid", "gross_bp") for x in P[a, c]] for c in range(2)])
        J._loader(None).app._isrc.clear()
        return tk, date, None, rows, (np.array(K, np.float32), np.array(D, np.float32), np.array(G, np.float32)) if rows else None
    except Exception:                                                        # noqa: BLE001  (counted and reported)
        import traceback
        return tk, date, traceback.format_exc(limit=-3), [], None


def main():
    tag = sys.argv[1]; clock = tag == "clock"; jobs = [(*k, clock) for k in X.events("dev" if clock else tag)]; t = time.time(); R, A, bad, pool = [], [], [], {str(w): [] for w in WS}
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 6, initializer=X._init) as ex:
        for n, (tk, dt, err, r, a) in enumerate(ex.map(day, jobs, chunksize=1 if clock else 4), 1):
            if err:
                bad.append((tk, dt, err)); continue
            if clock:
                for w in pool:
                    pool[w] += r[w]
                continue
            R += r
            if a is not None:
                A.append(a)
            if n % 250 == 0:
                print(n, "of", len(jobs), "days,", len(R), "trades,", len(bad), "failed,", round(time.time() - t), "s", flush=True)
    if clock:
        RES.mkdir(parents=True, exist_ok=True); POOL.write_text(json.dumps(pool)); print({w: len(v) for w, v in pool.items()}, "failed", bad[:1], round(time.time() - t), "s"); return
    OUT.mkdir(parents=True, exist_ok=True); d = pd.DataFrame(R); d.to_parquet(OUT / f"{tag}_trades.parquet")
    np.savez(OUT / f"{tag}.npz", K=np.concatenate([a[0] for a in A]), D=np.concatenate([a[1] for a in A]), G=np.concatenate([a[2] for a in A])); json.dump({"days": len(jobs), "failed": bad}, open(OUT / f"{tag}_meta.json", "w"))
    print("days", len(jobs), "trades", d.groupby("w").size().to_dict(), "failed", len(bad), bad[:1], round(time.time() - t), "s", flush=True)


if __name__ == "__main__":
    main()
