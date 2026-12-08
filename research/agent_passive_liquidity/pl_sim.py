"""Passive long-only liquidity provision: the fill simulator (PREREG.md in this folder is the specification, as amended in its 'Amendments' section).

Every gated decision row is treated as an independent posting. For each row and each entry price rule it finds the fill under three fill models
(TT trade-through, QJ queue, TOUCH naive), and for each fill the markouts and the outcome of every exit rule. Unfilled postings cost nothing.
Decisions read only data stamped at or before g - lag; fills and exits read the tape after the order reaches the market.

Fill evidence (Amendment 1): only EXCHANGE prints (exchange id != 4, the FINRA TRF/ADF) can fill a resting order under TT, because an exchange that
receives a marketable order priced through a better protected quote elsewhere must route to it, while an off-exchange internaliser simply matches the
better price itself. Filled QUANTITY is the volume that printed through our price (never more than our order): a 1-share print fills 1 share.

Outputs per fill (row, entry, model): first fill time, the through-volume within each lifetime (quantity is capped by the analysis), markouts, and for
each exit its taker price / passive volume, so the analysis can blend partial passive exits with a taker remainder.

Usage:  python pl_sim.py RUN_NAME DATASET_DIR [--workers 6] [--lat-ms 500] [--limit N] [--events T:D,...]
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback

import numpy as np
import pandas as pd

sys.path.insert(0, r"E:/Trading Research")

NS = 10**9
H_NS = 3600 * NS
NOTIONAL = 5000.0
ENTRIES = ("imp", "j0", "j1", "j2", "z05", "z1", "z2")
Z = {"z05": 0.5, "z1": 1.0, "z2": 2.0}
LIVES = (15, 60, 300)
MAX_LIFE_S = max(LIVES)
MARK_H = (1, 10, 60, 300, 900)
XT_H = (10, 60, 300, 900)
XP = tuple((m, T, stop) for m in ("1t", "s0") for T in (60, 300) for stop in (0, 1))
FILLS = ("TT", "QJ", "TOUCH")
SIGMA_WIN_S = 300
RATE_WIN_S = 60
ALLOWED_BITS = (14, 37, 41)
TRF_EXCHANGE = 4
FLAT_AT_H = 15 + 50 / 60                          # 15:50 ET
OUT_ROOT = r"C:/Users/cleem/AppData/Local/Temp/claude/4b715f3139c1a2f5/482f3477-893b-45f0-a98f-bd88f0d27b4d/scratchpad/pl/runs"


def gate(d: pd.DataFrame) -> pd.Series:
    """The fixed gate (PREREG 'Gate'), on the dataset's causal features. Halts are checked in the simulator."""
    hour = 4 + d.x5
    return (d.x0 >= 30) & (d.x1 >= 0.1) & (d.x2 >= 5e4) & (d.x3 <= 100) & (d.x4 >= 5000) & (hour >= 9 + 35 / 60) & (hour <= 15.5)


class Mkt:
    """One event day's market: valid quotes, qualifying prints, halts, a 1 s mid grid for sigma."""

    def __init__(self, day, halts, date):
        from Terminal.replay_terminal import halts as HLT
        from Terminal.replay_terminal.day_store import session_window
        _, _, self.t4, _ = session_window(date)
        self.rth = (self.t4 + int(5.5 * H_NS), self.t4 + 12 * H_NS)
        self.t_flat = self.t4 + int((FLAT_AT_H - 4) * H_NS)
        q = day.quotes.cols
        ok = (q["bid"] > 0) & (q["ask"] > 0) & (q["ask"] >= q["bid"])
        self.qt, self.qb, self.qa = q["ts"][ok], q["bid"][ok], q["ask"][ok]
        self.qbs, self.qas = q["bsz"][ok].astype(np.float64), q["asz"][ok].astype(np.float64)
        t = day.trades.cols
        hs = [h for h in halts if h.excluded]
        self.hs = np.array([h.start_ns for h in hs], dtype=np.int64)
        self.he = np.array([h.end_ns for h in hs], dtype=np.int64)
        self.hk = np.array([h.known_ns for h in hs], dtype=np.int64)
        good = HLT.timely_trades(t, self.rth) & (t["size"] > 0) & (t["price"] > 0)
        allowed = np.uint64(sum(1 << b for b in ALLOWED_BITS))
        cond = t["cond"]
        good &= (cond & ~allowed) == 0
        b41, b14 = np.uint64(1 << 41), np.uint64(1 << 14)
        good &= ~(((cond & b41) != 0) & ((cond & b14) == 0))          # 41 only together with 14
        for r in day.trades.spill:                                    # codes >= 64: never qualify
            good[r] = False
        for s, e in zip(self.hs, self.he):
            good &= ~((t["ts"] >= s) & (t["ts"] <= e))
        self.pt, self.pp, self.psz, self.ppts = t["ts"][good], t["price"][good], t["size"][good].astype(np.float64), t["pts"][good]
        self.pxch = t["exch"][good] != TRF_EXCHANGE                  # exchange prints: the only TT fill evidence
        self.at, self.ap = t["ts"], t["price"]                       # unfiltered prints, TOUCH control only
        s0 = self.rth[0] - (SIGMA_WIN_S + 60) * NS
        self.sg0 = s0
        secs = s0 + np.arange(0, int((self.rth[1] - s0) / NS) + 1, dtype=np.int64) * NS
        j = np.searchsorted(self.qt, secs, "right") - 1
        mid = np.where(j >= 0, (self.qb[np.maximum(j, 0)] + self.qa[np.maximum(j, 0)]) / 2.0, np.nan)
        lm = np.log(mid)
        dl = np.diff(lm)
        fin = np.isfinite(dl)
        dl = np.where(fin, dl, 0.0)
        self.c1 = np.concatenate([[0.0], np.cumsum(dl)])
        self.c2 = np.concatenate([[0.0], np.cumsum(dl * dl)])
        self.valid_sec = np.concatenate([[0], np.cumsum(fin)])

    # ---- halts
    def in_halt(self, t):
        if not self.hs.size:
            return None
        k = int(np.searchsorted(self.hs, t, "right")) - 1
        return int(self.he[k]) if k >= 0 and t <= self.he[k] else None

    def known_halted(self, t):
        return bool(self.hs.size and np.any((self.hs <= t) & (t <= self.he) & (self.hk <= t)))

    def first_halt_start(self, a, b):
        if not self.hs.size:
            return None
        m = (self.hs > a) & (self.hs <= b)
        return int(self.hs[m].min()) if m.any() else None

    # ---- quotes
    def known_quote(self, u):
        j = int(np.searchsorted(self.qt, u, "right")) - 1
        return j if j >= 0 else None

    def fill_quote(self, t):
        """Quote an order arriving at t trades against: the prevailing one, or the first after the reopen when t is inside a halt."""
        e = self.in_halt(t)
        if e is not None:
            j = int(np.searchsorted(self.qt, e, "right"))
            return (j, int(self.qt[j])) if j < self.qt.size else (None, None)
        j = int(np.searchsorted(self.qt, t, "right")) - 1
        return (j, t) if j >= 0 else (None, None)

    def sigma(self, u):
        """Std of 1 s log-mid changes over (u - 300 s, u], x sqrt(60): a 1-minute move. NaN with < 120 valid seconds."""
        k = int((u - self.sg0) // NS)
        k0 = k - SIGMA_WIN_S
        if k0 < 0 or k >= self.c1.size:
            return float("nan")
        if self.valid_sec[k] - self.valid_sec[k0] < 120:
            return float("nan")
        s1, s2 = self.c1[k] - self.c1[k0], self.c2[k] - self.c2[k0]
        return math.sqrt(max(s2 / SIGMA_WIN_S - (s1 / SIGMA_WIN_S) ** 2, 0.0)) * math.sqrt(60.0)

    def rate(self, u):
        return int(np.searchsorted(self.pt, u, "right") - np.searchsorted(self.pt, u - RATE_WIN_S * NS, "right"))

    # ---- fills
    def _pslice(self, a, b, t_live):
        """Qualifying prints with SIP time in (a, b] whose participant time (when carried) is not before t_live."""
        i0, i1 = int(np.searchsorted(self.pt, a, "right")), int(np.searchsorted(self.pt, b, "right"))
        ok = ~((self.ppts[i0:i1] > 0) & (self.ppts[i0:i1] < t_live))
        return i0, i1, ok

    def _queue(self, side_px, side_sz, price, tick, t_from, t_to, i0, i1, ok):
        """QJ: cumulative at-price volume (any venue) beyond the displayed size at `price` when it first became the touch; per print."""
        jq = int(np.searchsorted(self.qt, t_from, "right")) - 1
        a, b = max(jq, 0), int(np.searchsorted(self.qt, t_to, "right"))
        at = np.flatnonzero(np.abs(side_px[a:b] - price) < tick / 2)
        if not at.size:
            return np.zeros(i1 - i0)
        ja = a + at[0]
        t_join = max(int(self.qt[ja]), t_from)
        sel = ok & (np.abs(self.pp[i0:i1] - price) < tick / 2) & (self.pt[i0:i1] > t_join)
        cv = np.cumsum(np.where(sel, self.psz[i0:i1], 0.0))
        return np.maximum(cv - side_sz[ja], 0.0) * sel                # volume reaching us, at each qualifying at-price print (0 elsewhere)

    def entry_fill(self, P, tick, t_live, model):
        """(first fill time, {L: filled-volume evidence within lifetime L}) for a buy limit at P live from t_live; (None, None) if never filled."""
        if self.in_halt(t_live) is not None:                          # arrives inside a halt: treated as never posted (no auction fills)
            return None, None
        t_end = t_live + MAX_LIFE_S * NS
        hstart = self.first_halt_start(t_live, t_end)
        if hstart is not None:
            t_end = hstart                                            # cancelled at the halt
        if t_end <= t_live:
            return None, None
        ends = {L: min(t_live + L * NS, t_end) for L in LIVES}
        if model == "TOUCH":
            jq = int(np.searchsorted(self.qt, t_live, "right")) - 1
            a, b = max(jq, 0), int(np.searchsorted(self.qt, t_end, "right"))
            hit = np.flatnonzero(self.qb[a:b] <= P + tick / 2)
            tq = max(int(self.qt[a + hit[0]]), t_live) if hit.size else None
            i0, i1 = int(np.searchsorted(self.at, t_live, "right")), int(np.searchsorted(self.at, t_end, "right"))
            hp = np.flatnonzero(self.ap[i0:i1] <= P + tick / 2)
            tp = int(self.at[i0 + hp[0]]) if hp.size else None
            c = [x for x in (tq, tp) if x is not None]
            if not c:
                return None, None
            t1 = min(c)
            return t1, {L: (np.inf if t1 <= ends[L] else 0.0) for L in LIVES}
        i0, i1, ok = self._pslice(t_live, t_end, t_live)
        thr = ok & self.pxch[i0:i1] & (self.pp[i0:i1] <= P - tick / 2)
        v = np.where(thr, self.psz[i0:i1], 0.0)
        if model == "QJ":
            v = v + np.diff(np.concatenate([[0.0], np.maximum.accumulate(self._queue(self.qb, self.qbs, P, tick, t_live, t_end, i0, i1, ok))]))
        k = np.flatnonzero(v > 0)
        if not k.size:
            return None, None
        t1 = int(self.pt[i0 + k[0]])
        cv = np.cumsum(v)
        pts = self.pt[i0:i1]
        vol = {}
        for L in LIVES:
            n = int(np.searchsorted(pts, ends[L], "right"))
            vol[L] = float(cv[n - 1]) if n > 0 else 0.0
        return t1, vol

    def ask_fill(self, A, tick, t_a, t_end, model):
        """A resting sell limit at A over (t_a, t_end]: (first fill time or None, filled-volume evidence)."""
        if t_end <= t_a:
            return None, 0.0
        if model == "TOUCH":
            jq = int(np.searchsorted(self.qt, t_a, "right")) - 1
            b = int(np.searchsorted(self.qt, t_end, "right"))
            hq = np.flatnonzero(self.qa[max(jq, 0):b] >= A - tick / 2)
            tq = max(int(self.qt[max(jq, 0) + hq[0]]), t_a) if hq.size else None
            i0, i1 = int(np.searchsorted(self.at, t_a, "right")), int(np.searchsorted(self.at, t_end, "right"))
            hp = np.flatnonzero(self.ap[i0:i1] >= A - tick / 2)
            tp = int(self.at[i0 + hp[0]]) if hp.size else None
            c = [x for x in (tq, tp) if x is not None]
            return (min(c), np.inf) if c else (None, 0.0)
        i0, i1, ok = self._pslice(t_a, t_end, t_a)
        v = np.where(ok & self.pxch[i0:i1] & (self.pp[i0:i1] >= A + tick / 2), self.psz[i0:i1], 0.0)
        if model == "QJ":
            v = v + np.diff(np.concatenate([[0.0], np.maximum.accumulate(self._queue(self.qa, self.qas, A, tick, t_a, t_end, i0, i1, ok))]))
        k = np.flatnonzero(v > 0)
        return (int(self.pt[i0 + k[0]]), float(v.sum())) if k.size else (None, 0.0)

    def taker_sell(self, t_dec, lat):
        """Sell at the bid an order decided at t_dec meets (t_dec + lat; after the reopen if inside a halt). (price, time) or (nan, nan)."""
        j, tf = self.fill_quote(t_dec + lat)
        return (float(self.qb[j]), tf) if j is not None else (float("nan"), float("nan"))

    def stop_trigger(self, level, t_from, t_to):
        a, b = int(np.searchsorted(self.qt, t_from, "right")), int(np.searchsorted(self.qt, t_to, "right"))
        k = np.flatnonzero(self.qb[a:b] <= level)
        return int(self.qt[a + k[0]]) if k.size else None


def floor_tick(x, tick):
    return round(math.floor(x / tick + 1e-7) * tick, 6)


def entry_price(kind, B, A, tick, sig):
    if kind == "imp":
        return round(B + tick, 6) if (A - B) >= 2 * tick - 1e-9 else B
    if kind == "j0":
        return B
    if kind == "j1":
        return round(B - tick, 6)
    if kind == "j2":
        return round(B - 2 * tick, 6)
    if not np.isfinite(sig):
        return float("nan")
    return min(B, floor_tick(B * (1.0 - Z[kind] * sig), tick))


def exits(m: Mkt, P, tick, s0, t_f, lat, model):
    """Markouts and every exit outcome for a position opened at P at t_f. Passive exits report the through-volume at the ask (va) and the
    taker remainder (rem_px at rem_s), so the analysis blends a partial passive exit with a taker sale of the rest."""
    out = {}
    j, _ = m.fill_quote(t_f)
    out["bid_f"], out["mid_f"] = (float(m.qb[j]), float((m.qb[j] + m.qa[j]) / 2)) if j is not None else (np.nan, np.nan)
    for h in MARK_H:
        j, _ = m.fill_quote(t_f + h * NS)
        out[f"bid_{h}"], out[f"mid_{h}"] = (float(m.qb[j]), float((m.qb[j] + m.qa[j]) / 2)) if j is not None else (np.nan, np.nan)
    for H in XT_H:
        px, tx = m.taker_sell(min(t_f + H * NS, max(m.t_flat, t_f)), lat)
        out[f"xt{H}_px"], out[f"xt{H}_s"] = px, (tx - t_f) / NS
    for mk, T, stop in XP:
        key = f"xp_{mk}_{T}_{stop}"
        A = round(P + (tick if mk == "1t" else max(round(s0 / tick) * tick, tick)), 6)
        out[f"{key}_A"] = A
        t_a = t_f + lat
        j, _ = m.fill_quote(t_a)
        if j is not None and m.qb[j] >= A - tick / 2:                 # marketable when posted: the whole position sells at the bid at once
            out[f"{key}_va"], out[f"{key}_t1"], out[f"{key}_rem_px"], out[f"{key}_rem_s"], out[f"{key}_mkt"] = 0.0, np.nan, float(m.qb[j]), lat / NS, 1
            continue
        t_dec_end = min(t_f + T * NS, max(m.t_flat, t_f))
        if stop:
            ts = m.stop_trigger(P * (1.0 - max(3.0 * s0 / P * 1e4, 100.0) / 1e4), t_f, t_dec_end)
            if ts is not None:
                t_dec_end = ts
        t1, va = m.ask_fill(A, tick, t_a, t_dec_end + lat, model)
        px, tx = m.taker_sell(t_dec_end, lat)
        out[f"{key}_va"], out[f"{key}_t1"], out[f"{key}_rem_px"], out[f"{key}_rem_s"], out[f"{key}_mkt"] = (
            va, (t1 - t_f) / NS if t1 is not None else np.nan, px, (tx - t_f) / NS, 0)
    return out


def run_event(L, tk, date, t_ms, lat_ms):
    day = L.app.store.get(tk, date)
    halts = L.app.halts_for(tk, date) if day.trades.n >= 2 else []
    m = Mkt(day, halts, date)
    lat = int(lat_ms * 1e6)
    rows, fills = [], []
    for r, tm in enumerate(t_ms):
        g = m.t4 + int(round(tm * 1e6))
        u = g - lat                                                   # signal lag = order latency = lat (PREREG 'Clock')
        if m.known_halted(g):
            rows.append({"r": r, "t_ms": tm, "status": "halt"})
            continue
        j = m.known_quote(u)
        if j is None:
            rows.append({"r": r, "t_ms": tm, "status": "noquote"})
            continue
        B, A = float(m.qb[j]), float(m.qa[j])
        tick = 0.01 if B >= 1.0 else 0.0001
        s0 = max(A - B, tick)
        sig = m.sigma(u)
        rows.append({"r": r, "t_ms": tm, "status": "ok", "B": B, "A": A, "tick": tick, "s0": s0, "spread_ticks": round(s0 / tick, 3),
                     "sigma": sig, "rate60": m.rate(u), "q_age_s": (u - int(m.qt[j])) / NS, "bsz": float(m.qbs[j]), "asz": float(m.qas[j])})
        t_live = g + lat
        for kind in ENTRIES:
            P = entry_price(kind, B, A, tick, sig)
            if not (np.isfinite(P) and P > 0):
                continue
            shares = max(100, int(NOTIONAL / P // 100) * 100)
            for model in FILLS:
                tf, vol = m.entry_fill(P, tick, t_live, model)
                if tf is None:
                    continue
                rec = {"r": r, "entry": kind, "fill": model, "P": P, "shares": shares, "delay_s": (tf - t_live) / NS, "tick": tick, "s0": s0}
                for Ls in LIVES:
                    rec[f"v_{Ls}"] = vol[Ls]
                rec.update(exits(m, P, tick, s0, tf, lat, model))
                fills.append(rec)
    return pd.DataFrame(rows), pd.DataFrame(fills)


# ---------------------------------------------------------------- driver
_L = None


def _init():
    global _L
    sys.stdout = sys.stderr
    from Terminal.replay_terminal import indicators as IND
    IND.SELFTEST = False
    from Terminal.replay_terminal.plotting.load import Loader
    _L = Loader()


def _work(args):
    tk, date, t_ms, lat_ms, out = args
    t0 = time.perf_counter()
    try:
        rows, fills = run_event(_L, tk, date, t_ms, lat_ms)
        rows.insert(0, "date", date); rows.insert(0, "ticker", tk)
        fills.insert(0, "date", date); fills.insert(0, "ticker", tk)
        rows.to_parquet(out + "_rows.parquet")
        fills.to_parquet(out + "_fills.parquet")
        return tk, date, None, time.perf_counter() - t0
    except Exception as e:                                            # noqa: BLE001
        return tk, date, f"{type(e).__name__}: {e} | {traceback.format_exc(limit=3)}", time.perf_counter() - t0


def main():
    import argparse
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("dataset")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--lat-ms", type=float, default=500.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--events", default="")
    a = ap.parse_args()
    d = pd.read_parquet(os.path.join(a.dataset, "data.parquet"), columns=["ticker", "date", "t_ms"] + [f"x{i}" for i in range(6)])
    d = d[gate(d)]
    d["date"] = d["date"].astype(str)
    out_dir = os.path.join(OUT_ROOT, a.run)
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"dataset": a.dataset, "lat_ms": a.lat_ms, "entries": ENTRIES, "lives": LIVES, "fills": FILLS, "xt": XT_H, "xp": XP, "mark_h": MARK_H,
               "notional": NOTIONAL, "allowed_bits": ALLOWED_BITS, "trf_exchange_excluded": TRF_EXCHANGE, "created": time.time()},
              open(os.path.join(out_dir, "run.json"), "w"))
    want = set(a.events.split(",")) if a.events else None
    tasks = []
    for (tk, date), g in d.groupby(["ticker", "date"]):
        if want and f"{tk}:{date}" not in want:
            continue
        out = os.path.join(out_dir, f"{tk}_{date}")
        if os.path.exists(out + "_fills.parquet"):
            continue
        tasks.append((tk, date, np.sort(g.t_ms.to_numpy()), a.lat_ms, out))
    if a.limit:
        tasks = tasks[: a.limit]
    print(f"{len(tasks)} events to run, {len(d)} gated rows in the dataset", file=sys.stderr, flush=True)
    errs = []
    t0 = time.time()
    with Pool(a.workers, initializer=_init) as pool:
        for i, (tk, date, err, s) in enumerate(pool.imap_unordered(_work, tasks), 1):
            if err:
                errs.append({"ticker": tk, "date": date, "error": err[:500]})
            if i % 25 == 0 or i == len(tasks):
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(tasks)} done, {len(errs)} errors, {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    json.dump(errs, open(os.path.join(out_dir, "errors.json"), "w"), indent=1)
    print(json.dumps({"n_tasks": len(tasks), "n_errors": len(errs)}))


if __name__ == "__main__":
    main()
