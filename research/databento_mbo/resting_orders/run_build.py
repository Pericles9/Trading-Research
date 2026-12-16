"""python -m research.databento_mbo.resting_orders.run_build STAGE [--workers 2]   (STAGE in stage1..stage4). Resumable: cached event-days are skipped. Logs timings."""
import argparse, json, sys, time, traceback
from multiprocessing import Pool

LIST = "E:/Trading Research/results/databento_mbo/resting_orders/artifacts/event_list.json"


def one(e):
    from research.databento_mbo.resting_orders import build
    t = time.time()
    try:
        x = build.event_tables(e["ticker"], e["date"])
        return dict(e, ok=True, secs=round(time.time() - t, 1), rows=len(x["R"]), entries=len(x["O"]), msgs=x["meta"]["n_msgs"])
    except Exception as ex:                                              # an event-day that cannot be built is logged, never silently dropped
        return dict(e, ok=False, err=f"{type(ex).__name__}: {ex}"[:300], secs=round(time.time() - t, 1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    assert a.workers <= 2
    L = json.load(open(LIST))[a.stage]
    if any(e["date"] >= "2025-01-01" for e in L):
        raise SystemExit("2025 is sealed")
    log = open(f"E:/Trading Research/results/databento_mbo/resting_orders/artifacts/build_log_{a.stage}.jsonl", "a")
    with Pool(a.workers) as p:
        for i, r in enumerate(p.imap_unordered(one, L), 1):
            log.write(json.dumps(r) + "\n"); log.flush()
            print(i, len(L), r["ticker"], r["date"], "ok" if r["ok"] else r["err"], r["secs"], flush=True)

if __name__ == "__main__":
    main()
