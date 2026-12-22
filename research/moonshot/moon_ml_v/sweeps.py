"""moon_ml_v: dev then 2024-confirmation-sample sweeps of signal_lag_ms, order_latency_ms, locate_cents for moon_ml_gb_trade short (verifier)."""
import json, sys, time, os
sys.path.insert(0, os.getcwd())
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")
os.environ.setdefault("RT_INDICATOR_SELFTEST", "0")
os.environ.setdefault("RT_STRATEGY_SELFTEST", "0")
from Terminal.replay_terminal.agent import tools as T
from Terminal.replay_terminal.agent.service import Service

EV = {"kind": "filter", "date_from": "2024-01-01", "date_to": "2024-12-31", "sample": 1000, "seed": 11}
SW = [("signal_lag_ms", [500, 1000, 2000, 5000], 3), ("order_latency_ms", [500, 1500], 3)]
OUT = "research/moonshot/moon_ml_v/sweeps_out.json"
res = {}


def run(key, vals, w, events, tag):
    a = {"strategy": "moon_ml_gb_trade", "params": {"side": "short"}, "vary": {"kind": "setting", "key": key, "values": vals}, "workers": w,
         "label": f"moon_ml_v verify {tag}: {key} sweep"}
    if events:
        a.update(events=events, ack_frozen=True)
    out = T.call(svc, "start_sweep", a)
    print(json.dumps(out, default=str)[:800], flush=True)
    sid = out.get("sweep") or out.get("id")
    while True:
        time.sleep(30)
        st = T.call(svc, "sweep_status", {"sweep_id": sid})
        print(time.strftime("%H:%M:%S"), tag, key, "pending", st.get("pending"), flush=True)
        if not st.get("pending"):
            return st


def main():
  global svc
  svc = Service(transport="cli")
  for key, vals, w in SW:
      res[f"dev_{key}"] = run(key, vals, w, None, "dev")
      json.dump(res, open(OUT, "w"), indent=1, default=str)
      res[f"conf_{key}"] = run(key, vals, w, EV, "2024")
      json.dump(res, open(OUT, "w"), indent=1, default=str)
  print("DONE")


if __name__ == "__main__":
    main()
