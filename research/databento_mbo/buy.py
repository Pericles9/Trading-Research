"""Buy MBO event-days from Databento XNAS.ITCH into data/databento_mbo/ (E: only).

Guards (money): each event is re-quoted immediately before its purchase; the purchase is skipped if the quote exceeds
--per-event-cap or if the running total (sum of quotes bought so far in this call) would pass --budget. Existing files are
never re-bought. No retries on a failed purchase. Every purchase is appended to manifest.jsonl (never the key).
Raw files are zstd CSV (raw int ns timestamps, fixed-point prices) because the environment has no DBN decoder.
"""
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import base64
from datetime import datetime, timezone

import dbn_http as H

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "databento_mbo")
RAW = os.path.join(OUT, "raw_csv_zst")
MAN = os.path.join(OUT, "manifest.jsonl")
DATASET, SCHEMA = "XNAS.ITCH", "mbo"
MAN_LOCK = threading.Lock()         # parallel downloads append to the one manifest
START_HH, END_HH = 0, 20            # 00:00-20:00 ET: one extra record vs 04:00 (start-of-day reset), needed to rebuild the book


def _kw(ticker, date):
    s, e = H.window_utc(date, START_HH, END_HH)
    return dict(dataset=DATASET, symbols=ticker, schema=SCHEMA, start=s, end=e, stype_in="raw_symbol"), s, e


def path_for(ticker, date):
    return os.path.join(RAW, f"{ticker}_{date}.mbo.csv.zst")


def buy_one(ticker, date, per_event_cap, spent, budget, cfg_hash=None, rank=None):
    dst = path_for(ticker, date)
    if os.path.exists(dst):
        return {"ticker": ticker, "date": date, "status": "exists", "usd": 0.0}
    kw, s, e = _kw(ticker, date)
    usd = H.call("metadata.get_cost", **kw)
    rec = H.call("metadata.get_record_count", **kw)
    if not isinstance(usd, (int, float)) or not isinstance(rec, int):
        return {"ticker": ticker, "date": date, "status": "quote_failed", "detail": str((usd, rec))[:200], "usd": 0.0}
    if usd > per_event_cap:
        return {"ticker": ticker, "date": date, "status": "skipped_over_event_cap", "quote_usd": usd, "records": rec, "usd": 0.0}
    if spent + usd > budget:
        return {"ticker": ticker, "date": date, "status": "skipped_over_budget", "quote_usd": usd, "records": rec, "usd": 0.0}
    os.makedirs(RAW, exist_ok=True)
    auth = base64.b64encode((H._key() + ":").encode()).decode()
    body = urllib.parse.urlencode(dict(kw, encoding="csv", compression="zstd", pretty_px="false", pretty_ts="false",
                                       map_symbols="true")).encode()
    req = urllib.request.Request(f"{H.BASE}/timeseries.get_range", data=body,
                                 headers={"Authorization": f"Basic {auth}", "User-Agent": "research-client"})
    tmp = dst + ".part"
    h = hashlib.sha256()
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=900) as r, open(tmp, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b); h.update(b)
            break
        except urllib.error.HTTPError as ex:
            if os.path.exists(tmp):
                os.remove(tmp)
            if ex.code == 429 and attempt < 5:      # rate limited: refused before any data, so not billed
                time.sleep(2 ** attempt)
                continue
            return {"ticker": ticker, "date": date, "status": "http_error", "detail": f"{ex.code} {ex.read().decode()[:300]}", "usd": 0.0}
    os.replace(tmp, dst)
    row = {"ticker": ticker, "date": date, "status": "bought", "dataset": DATASET, "schema": SCHEMA, "start_utc": s, "end_utc": e,
           "quote_usd": usd, "usd": usd, "records": rec, "file": os.path.relpath(dst, ROOT), "file_bytes": os.path.getsize(dst),
           "sha256": h.hexdigest(), "bought_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "sample_config_hash": cfg_hash, "sample_rank": rank, "encoding": "csv+zstd, raw ns / fixed-point px"}
    with MAN_LOCK, open(MAN, "a", encoding="utf-8") as m:
        m.write(json.dumps(row) + "\n")
    return row


def buy_many(events, per_event_cap, budget, cfg_hash=None, pause=0.2):
    """events: iterable of (ticker, date, rank). Returns list of result rows; stops buying once the budget is reached."""
    spent, out = 0.0, []
    for t, d, rk in events:
        r = buy_one(t, d, per_event_cap, spent, budget, cfg_hash, rk)
        spent += r.get("usd", 0.0)
        out.append(r)
        print(f"{r['status']:<24}{t:<8}{d}  usd={r.get('usd', 0):.5f}  records={r.get('records')}  running={spent:.4f}", flush=True)
        time.sleep(pause)
    return out, spent
