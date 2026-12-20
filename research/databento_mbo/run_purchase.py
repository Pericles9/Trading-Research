"""Batch driver for the Databento MBO purchase (2026-12-15 run). Wraps buy.buy_one; adds stop rules and per-batch verification.

Limits (Cooper): run spend <= RUN_BUDGET, per-event cap PER_EVENT_CAP. Order: ranked file, rank ascending, in_prefix only
(--years instead takes every ranked row of those years, in or out of the prefix).
Stops (no retry): quote_failed / http_error, billed > 1.05 x dry quote, batch cost > 1.5 x batch dry quote, run spend >= RUN_BUDGET,
record-count / non-empty / sha / book-integrity failure on any new file.
Skips (over cap, zero records) are appended to manifest.jsonl as whole lines with status skipped_* (the Terminal reads only status == bought).
The key is only read inside dbn_http; nothing here prints it.
"""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, r"E:\Trading Research\Terminal")
import buy as B          # noqa: E402
import dbn_http as H     # noqa: E402

ROOT = Path(B.ROOT)
RANKED = ROOT / "results" / "databento_mbo" / "artifacts" / "sample_ranked_351c968555.parquet"
STATE = ROOT / "results" / "databento_mbo" / "artifacts" / "run_2026-12-15_state.json"
RUN_BUDGET, PER_EVENT_CAP, BATCH = 60.0, 0.05, 250
PILOT_USD = 0.17675903141500002


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def manifest_rows():
    rows = []
    for ln in open(B.MAN, encoding="utf-8"):
        if ln.strip():
            rows.append(json.loads(ln))
    return rows


def append_row(row):
    line = json.dumps(row) + "\n"
    with open(B.MAN, "a", encoding="utf-8") as m:
        m.write(line)          # one write per line
        m.flush()


def run_spent(rows, t0):
    return sum(r.get("usd", 0.0) for r in rows if r.get("status") == "bought" and r.get("bought_utc", "") >= t0)


def verify(rows_new):
    from replay_terminal import mbo_store as M
    bad, n_int = [], 0
    for r in rows_new:
        f = ROOT / r["file"]
        why = None
        if not f.exists() or f.stat().st_size == 0 or f.stat().st_size != r["file_bytes"]:
            why = "missing/empty/size mismatch"
        elif not r.get("sha256"):
            why = "no sha"
        else:
            d = M.read_mbo_csv(f)
            n = len(d["ts_event"])
            if n != r["records"]:
                why = f"rows {n} != quoted records {r['records']}"
            else:
                px = np.where(d["price"] == M.UNDEF_PRICE, 0, d["price"])
                tr = M.build_track(d["action"], d["side"], px, d["size"], d["order_id"], d["ts_event"])
                n_int += 1
                neg = int((tr["bsz"] < 0).sum() + (tr["asz"] < 0).sum() + (tr["ev_sz"] < 0).sum())
                if int(tr["unknown_ids"]) != 0 or neg != 0:
                    why = f"unknown_ids={int(tr['unknown_ids'])} negative_sizes={neg}"
        if why:
            bad.append((r["ticker"], r["date"], why))
    return bad, n_int


def main():
    global PER_EVENT_CAP, RUN_BUDGET, BATCH, STATE
    ap = argparse.ArgumentParser()
    ap.add_argument("--quote-only", action="store_true")
    ap.add_argument("--max-batches", type=int, default=1000)
    ap.add_argument("--per-event-cap", type=float, default=PER_EVENT_CAP)
    ap.add_argument("--budget", type=float, default=RUN_BUDGET, help="spend limit for THIS run (counted from the state file's t0)")
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--state", default=str(STATE), help="state file holding this run's t0; a new run uses a new file")
    ap.add_argument("--retry-over-cap", action="store_true", help="treat earlier skipped_over_event_cap rows as unbought (use with a higher --per-event-cap)")
    ap.add_argument("--years", help="comma-separated; buy every ranked-file event of these years, ignoring in_prefix and the ticker cap")
    ap.add_argument("--data-root", help="checkout that holds data/databento_mbo (a git worktree has no data/ of its own)")
    ap.add_argument("--workers", type=int, default=5, help="parallel downloads")
    a = ap.parse_args()
    global ROOT
    if a.data_root:
        B.ROOT = os.path.abspath(a.data_root)
        B.OUT = os.path.join(B.ROOT, "data", "databento_mbo")
        B.RAW = os.path.join(B.OUT, "raw_csv_zst")
        B.MAN = os.path.join(B.OUT, "manifest.jsonl")
        ROOT = Path(B.ROOT)          # manifest "file" paths are relative to it
    PER_EVENT_CAP, RUN_BUDGET, BATCH, STATE = a.per_event_cap, a.budget, a.batch, Path(a.state)

    st = json.load(open(STATE)) if STATE.exists() else {}
    if "t0" not in st:
        st["t0"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        STATE.write_text(json.dumps(st))
    t0 = st["t0"]

    rk = pd.read_parquet(RANKED)
    if a.years:
        rk = rk[rk["year"].isin([int(y) for y in a.years.split(",")])]
    else:
        rk = rk[rk["in_prefix"]]
    rk = rk.sort_values("rank").drop_duplicates(["ticker", "date"])   # the file repeats a few event-days
    for b in range(a.max_batches):
        rows = manifest_rows()
        done = {(r["ticker"], r["date"]) for r in rows if not (a.retry_over_cap and r.get("status") == "skipped_over_event_cap")}
        done |= {(r["ticker"], r["date"]) for r in rows if r.get("status") == "bought"}
        spent = run_spent(rows, t0)
        if spent >= RUN_BUDGET:
            log("STOP: run budget reached", spent); return
        cand = [(r.ticker, r.date, int(r.rank)) for r in rk.itertuples() if (r.ticker, r.date) not in done][:BATCH]
        if not cand:
            log("STOP: no unbought ranked events left"); return
        log(f"batch {b}: ranks {cand[0][2]}..{cand[-1][2]} n={len(cand)} run_spent={spent:.4f}")
        # dry quotes (free)
        quotes = {}
        unresolved = set()
        from concurrent.futures import ThreadPoolExecutor

        def _q(c):
            t, d, rank = c
            kw, s_, e_ = B._kw(t, d)
            return c, H.call("metadata.get_cost", **kw), H.call("metadata.get_record_count", **kw)
        with ThreadPoolExecutor(6) as ex:
            for c, usd, rec in ex.map(_q, cand):
                if not isinstance(usd, (int, float)) or not isinstance(rec, int):
                    # a clean per-event "symbol not resolvable that day" (422 symbology_invalid_request on both quotes) is no data; anything else stops
                    if all(isinstance(x, dict) and x.get("_http_error") == 422 and "symbology_invalid_request" in x.get("_body", "") for x in (usd, rec)):
                        unresolved.add((c[0], c[1])); quotes[(c[0], c[1])] = (0.0, 0, c[2]); continue
                    log("STOP: quote failed", c[0], c[1], str((usd, rec))[:300]); return
                quotes[(c[0], c[1])] = (usd, rec, c[2])
        elig = {k: v for k, v in quotes.items() if v[1] > 0 and v[0] <= PER_EVENT_CAP}
        log(f"  dry quote: all={sum(v[0] for v in quotes.values()):.4f}  eligible(<=cap, rec>0)={sum(v[0] for v in elig.values()):.4f} "
            f"n_elig={len(elig)} n_over_cap={sum(1 for v in quotes.values() if v[0] > PER_EVENT_CAP)} "
            f"n_zero_rec={sum(1 for v in quotes.values() if v[1] == 0)} max_quote={max(v[0] for v in quotes.values()):.4f}")
        if a.quote_only:
            return
        exp_total = sum(v[0] for v in elig.values())
        if spent + exp_total > RUN_BUDGET:
            log(f"  note: batch expected {exp_total:.4f} would pass the run budget; buy_one stops at the budget")
        new_rows, batch_cost = [], 0.0
        stop = {"msg": None}
        import threading
        lk = threading.Lock()
        jobs = []
        for (t, d, rank) in cand:
            usd, rec, _ = quotes[(t, d)]
            if rec == 0 or usd > PER_EVENT_CAP:
                append_row({"ticker": t, "date": d, "status": ("skipped_symbol_unresolved" if (t, d) in unresolved else "skipped_no_data") if rec == 0 else "skipped_over_event_cap",
                            "quote_usd": usd, "records": rec, "usd": 0.0, "sample_rank": rank, "sample_config_hash": "351c968555"})
            else:
                jobs.append((t, d, rank, usd))

        def _buy(j):
            t, d, rank, usd = j
            if stop["msg"]:
                return
            with lk:
                sp = spent + acc['cost']
            r = B.buy_one(t, d, PER_EVENT_CAP, sp, RUN_BUDGET, "351c968555", rank)
            with lk:
                if r["status"] == "bought":
                    nonlocal_add(r)
                    if r["usd"] > usd * 1.05 + 1e-9:
                        stop["msg"] = f"re-quote exceeds dry quote by >5% {t} {d} {usd} {r['usd']}"
                elif r["status"] != "exists":
                    stop["msg"] = f"{r['status']} {t} {d} " + json.dumps({k: v for k, v in r.items() if k != 'usd'})[:400]

        acc = {"cost": 0.0}

        def nonlocal_add(r):
            new_rows.append(r); acc["cost"] += r["usd"]

        # batch_cost is read through acc
        from concurrent.futures import ThreadPoolExecutor as TPE
        with TPE(a.workers) as ex:
            list(ex.map(_buy, jobs))
        batch_cost = acc["cost"]
        if stop["msg"]:
            log("STOP:", stop["msg"]); return
        log(f"  bought {len(new_rows)} cost={batch_cost:.4f} (dry eligible {exp_total:.4f}) run_spent={spent + batch_cost:.4f}")
        if batch_cost > 1.5 * exp_total + 1e-9:
            log("STOP: batch cost > 1.5 x dry quote"); return
        bad, n_int = verify(new_rows)
        log(f"  verified {len(new_rows)} files (row count, size, sha, book integrity on {n_int}); failures={bad}")
        if bad:
            log("STOP: integrity failure"); return


if __name__ == "__main__":
    main()
