"""E3 test: the 09:25 snapshot row of e3_features equals the resting-order study's cached S row (same replay, no look-ahead), and truncation at u changes nothing."""
import json, sys, time
import numpy as np
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C, e3_features as F
from research.databento_mbo.resting_orders import build, replay as RP


def main(n=6):
    L = json.load(open(C.ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"))
    ev = [e for e in L["stage3"] + L["stage2"] if (build.CACHE / f"{e['ticker']}_{e['date']}.v{RP.VERSION}.npz").is_file()]
    print(len(ev), "cached events available")
    done = 0
    for e in ev:
        if done >= n: break
        t0 = time.time()
        o = F.event_features(e["ticker"], e["date"])
        if "S" not in o: print(e["ticker"], e["date"], o["status"], o["reasons"]); continue
        z = np.load(build.CACHE / f"{e['ticker']}_{e['date']}.v{RP.VERSION}.npz", allow_pickle=False)["S"]
        j = int((C.U_OFFSET_S - 300) // 10)
        assert abs(z[j, 0] - C.U_OFFSET_S) < 1e-6, z[j, 0]
        ref = dict(zip(RP.S_COLS, z[j]))
        bad = [k for k in RP.S_COLS if not (np.isnan(ref[k]) and np.isnan(o["S"][k])) and not np.isclose(ref[k], o["S"][k], rtol=1e-9, atol=1e-9)]
        print(e["ticker"], e["date"], "n_alive", ref["n_alive"], "mismatching cols:", bad, f"{time.time()-t0:.1f}s")
        assert not bad
        done += 1
    print("reconcile OK on", done)

if __name__ == "__main__":
    main()
