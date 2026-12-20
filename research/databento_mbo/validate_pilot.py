"""Step-3 validation of the MBO pilot: (1) MBO trades vs our SIP prints, (2) book consistency, (3) Nasdaq BBO vs consolidated NBBO.

2020-2024 events: all three. 2025 events: MBO-only structure checks (this reads Databento data, not our 2025 tape).
Output: results/databento_mbo/artifacts/pilot_validation.json
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pc
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(__file__))
import dbn_http as H
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ET = ZoneInfo("America/New_York"); NS = 10**9
FD = os.path.join(ROOT, "data", "filtered")
names = {}
for n in os.listdir(FD):
    p = n.rsplit("_", 2)
    if len(p) == 3 and os.path.isdir(os.path.join(FD, n)):
        names.setdefault((p[0], p[1]), []).append(n)


def win(d, a, b):
    x = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=ET)
    return int(x.replace(hour=a).timestamp()) * NS, int(x.replace(hour=b).timestamp()) * NS


def read_side(ticker, date, side, cols, lo, hi):
    best = None
    for c in names.get((ticker, date), []):
        f = os.path.join(FD, c, f"{side}.parquet")
        if os.path.exists(f) and (best is None or os.path.getsize(f) > os.path.getsize(best)):
            best = f
    if best is None:
        return None
    t = pq.read_table(best, columns=cols).to_pandas()
    t = t[(t.sip_timestamp >= lo) & (t.sip_timestamp <= hi)]
    return t.sort_values("sip_timestamp", kind="stable").reset_index(drop=True)


def book_replay(m, checkpoints):
    """Replay MBO; returns counters and Nasdaq (bid, ask) at each checkpoint ts_event."""
    act, sid, px, sz, oid, ts = (m[c].to_numpy() for c in ("action", "side", "price", "size", "order_id", "ts_event"))
    orders, lv = {}, ({}, {})                 # lv[0]=bids, lv[1]=asks : price -> size
    unk = neg = 0
    out = []
    ci = 0
    for i in range(len(act)):
        while ci < len(checkpoints) and checkpoints[ci] <= ts[i]:
            b = max((p for p, s in lv[0].items() if s > 0), default=np.nan)
            a = min((p for p, s in lv[1].items() if s > 0), default=np.nan)
            out.append((checkpoints[ci], b, a)); ci += 1
        a_ = act[i]
        if a_ == "A":
            k = 0 if sid[i] == "B" else 1
            orders[oid[i]] = [k, px[i], sz[i]]; lv[k][px[i]] = lv[k].get(px[i], 0) + sz[i]
        elif a_ == "C":                      # Fill (F) and Trade (T) are informational in MBO; the size leaves the book via C
            o = orders.get(oid[i])
            if o is None:
                unk += 1; continue
            o[2] -= sz[i]; lv[o[0]][o[1]] -= sz[i]
            if o[2] < 0:
                neg += 1
            if o[2] <= 0:
                del orders[oid[i]]
        elif a_ == "M":
            o = orders.get(oid[i])
            if o is None:
                unk += 1
                k = 0 if sid[i] == "B" else 1
                orders[oid[i]] = [k, px[i], sz[i]]; lv[k][px[i]] = lv[k].get(px[i], 0) + sz[i]; continue
            lv[o[0]][o[1]] -= o[2]; o[1], o[2] = px[i], sz[i]; lv[o[0]][o[1]] = lv[o[0]].get(o[1], 0) + o[2]
        elif a_ == "R":
            orders.clear(); lv[0].clear(); lv[1].clear()
    return {"unknown_order_ids": int(unk), "negative_sizes": int(neg), "open_orders_at_end": len(orders)}, out


res = []
man = [json.loads(l) for l in open(os.path.join(ROOT, "data", "databento_mbo", "manifest.jsonl"))]
for r in man:
    t, d = r["ticker"], r["date"]
    y = int(d[:4])
    m = pc.read_csv(pa.CompressedInputStream(pa.OSFile(os.path.join(ROOT, r["file"])), "zstd")).to_pandas()
    lo4, hi20 = win(d, 4, 20)
    o = {"ticker": t, "date": d, "year": y, "mbo_records": len(m), "actions": m.action.value_counts().to_dict(),
         "mbo_ts_ms_aligned_share": float((m.ts_event % 10**6 == 0).mean()), "mbo_ts_unique_share": float(m.ts_event.nunique() / len(m))}
    mt = m[(m.action == "T") & (m.ts_event >= lo4) & (m.ts_event <= hi20) & (m.price < 9e18)].copy()
    o["mbo_trades_4_20"] = len(mt)
    cps = np.arange(max(lo4, int(m.ts_event.min())), hi20, 60 * NS)
    cps = cps[np.searchsorted(cps, lo4):] if len(cps) else cps
    cnt, bbo = book_replay(m, list(cps))
    o.update(cnt)
    if y <= 2024:
        s = read_side(t, d, "trades", ["sip_timestamp", "price", "size", "exchange"], lo4, hi20)
        mt["k"] = (mt.price / 1e5).round().astype(np.int64)            # price in 1e-4
        mt = mt.sort_values("ts_event")
        s["k"] = (s.price * 1e4).round().astype(np.int64)
        s["size"] = s["size"].astype(np.int64)
        sa = pd.merge_asof(s[["sip_timestamp", "k", "size"]].rename(columns={"size": "sz"}),
                           mt[["ts_event", "k", "size"]].rename(columns={"size": "sz"}), left_on="sip_timestamp", right_on="ts_event",
                           by=["k", "sz"], direction="backward", tolerance=2 * NS)
        hit = sa.ts_event.notna()
        off = (sa.sip_timestamp - sa.ts_event)[hit] / 1e6
        ma = pd.merge_asof(mt[["ts_event", "k", "size"]].rename(columns={"size": "sz"}),
                           s[["sip_timestamp", "k", "size"]].rename(columns={"size": "sz"}).sort_values("sip_timestamp"),
                           left_on="ts_event", right_on="sip_timestamp", by=["k", "sz"], direction="forward", tolerance=2 * NS)
        o.update({"sip_prints_4_20": len(s), "sip_matched_to_mbo_share": float(hit.mean()) if len(s) else None,
                  "mbo_trades_matched_to_sip_share": float(ma.sip_timestamp.notna().mean()) if len(mt) else None,
                  "offset_ms_sip_minus_mbo_q": off.quantile([.05, .5, .95]).round(3).tolist() if len(off) else None})
        q = read_side(t, d, "quotes", ["sip_timestamp", "bid_price", "ask_price"], lo4, hi20)
        if q is not None and len(q) and bbo:
            bb = pd.DataFrame(bbo, columns=["ts", "nb", "na"]).dropna()
            bb["nb"] = bb.nb / 1e9; bb["na"] = bb.na / 1e9
            qq = pd.merge_asof(bb.assign(ts5=bb.ts + 5_000_000), q.rename(columns={"sip_timestamp": "qs"}), left_on="ts5", right_on="qs", direction="backward")
            qq = qq[(qq.bid_price > 0) & (qq.ask_price > 0)]
            tol = 1e-6
            o.update({"bbo_checkpoints": len(qq),
                      "nasdaq_inside_nbbo_share": float(((qq.nb <= qq.bid_price + tol) & (qq.na >= qq.ask_price - tol)).mean()) if len(qq) else None,
                      "nasdaq_bid_equals_nbbo_share": float((abs(qq.nb - qq.bid_price) < tol).mean()) if len(qq) else None,
                      "nasdaq_ask_equals_nbbo_share": float((abs(qq.na - qq.ask_price) < tol).mean()) if len(qq) else None})
    res.append(o)
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items() if k not in ("actions",)}, flush=True)
out = os.path.join(ROOT, "results", "databento_mbo", "artifacts", "pilot_validation.json")
json.dump(res, open(out, "w"), indent=1, default=str)
print("wrote", out)
