"""python -m research.databento_mbo.resting_orders.run_q1 STAGE [--first-seen]   -> results/databento_mbo/resting_orders/artifacts/q1_<STAGE>[_fs]/*.csv"""
import argparse, os, time
import pandas as pd
from . import data, q1

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--first-seen", action="store_true"); ap.add_argument("--max-rows", type=int, default=None)
    a = ap.parse_args()
    t = time.time()
    ev = data.events_of(a.stage)
    if a.first_seen: ev = [e for e in ev if e["first_seen"]]
    D = data.load(a.stage, max_rows_per_event=a.max_rows, events=ev)
    print("loaded", {k: len(D[k]) for k in "RSO"}, "events", len(D["events"]), round(time.time() - t, 1), "s", flush=True)
    out = f"E:/Trading Research/results/databento_mbo/resting_orders/artifacts/q1_{a.stage}{'_fs' if a.first_seen else ''}"
    os.makedirs(out, exist_ok=True)
    T = q1.tables(D, tag="RTH"); T.update(q1.tables(D, phases=("premarket",), tag="PRE"))
    T["positive_controls"] = q1.positive_controls(D); T["touch_at_fill_hist"] = q1.touch_hist(D)
    F = q1.fate_at_arrival(D); F.to_csv(f"{out}/fate_at_arrival_orders.csv", index=False); T["fate_summary"] = q1.fate_summary(F) if len(F) else pd.DataFrame()
    for k, v in T.items(): v.to_csv(f"{out}/{k}.csv", index=False)
    print("wrote", len(T), "tables to", out, round(time.time() - t, 1), "s")

if __name__ == "__main__":
    main()
