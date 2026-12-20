"""python -m research.databento_mbo.resting_orders.run_q3 STAGE [--first-seen]  -> results/databento_mbo/resting_orders/artifacts/q3_<STAGE>[_fs]/*.csv"""
import argparse, json, os, time
import pandas as pd
from . import data, q3

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--first-seen", action="store_true")
    a = ap.parse_args(); t = time.time()
    ev = data.events_of(a.stage)
    if a.first_seen: ev = [e for e in ev if e["first_seen"]]
    D = data.load(a.stage, events=ev, with_rows=False)
    F = q3.frame(D); print("frame", len(F), "events", F.ev.nunique(), round(time.time() - t, 1), "s", flush=True)
    out = f"E:/Trading Research/results/databento_mbo/resting_orders/artifacts/q3_{a.stage}{'_fs' if a.first_seen else ''}"; os.makedirs(out, exist_ok=True)
    gates = {ph: q3.gate_report(F, phases=(ph,)) for ph in ("premarket", "open", "mid", "late")}; gates["RTH"] = q3.gate_report(F)
    json.dump(gates, open(f"{out}/gate_report.json", "w"), indent=1)
    q3.cells(F).to_csv(f"{out}/cells_RTH.csv", index=False)
    q3.cells(F, phases=("premarket",)).to_csv(f"{out}/cells_PRE.csv", index=False)
    q3.controls(F).to_csv(f"{out}/controls_RTH.csv", index=False)
    q3.baseline_models(F).to_csv(f"{out}/baselines_RTH.csv", index=False)
    qs = []
    for side, band in (("ask", 2), ("bid", 2)):                      # pre-specified display cells: the 1-2 sigma band, relative size and aged share, 60 s
        for ft in ("rel", "aged"):
            for oc in ("y", "mx", "mn"):
                for pl in (False, True):
                    qs.append(q3.quintiles(F, side, band, ft, 60, oc, pl=pl))
    pd.concat(qs).to_csv(f"{out}/quintiles_RTH_h60.csv", index=False)
    print("done", round(time.time() - t, 1), "s")

if __name__ == "__main__":
    main()
