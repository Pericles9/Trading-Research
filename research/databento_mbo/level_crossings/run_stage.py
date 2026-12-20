"""run_stage.py SLICE SUBSET [WORKERS=2]   e.g.  run_stage.py S1 dev 2   |   run_stage.py S1 all 2
Builds the per-event row parquet of every event in the frozen list (resumable: finished events are skipped), logs timings to artifacts/run_log.jsonl.
SLICE S3 (2024, the held-out final slice) refuses unless LC_ALLOW_2024=1."""
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, "E:/Trading Research")
sys.path.insert(0, str(Path(__file__).resolve().parent))
REPO = Path("E:/Trading Research")
A = REPO / "results/databento_mbo/level_crossings/artifacts"

_G = {}


def _init():
    import lc_lib  # noqa: F401
    from Terminal.replay_terminal import indicators as I
    from Terminal.replay_terminal.day_store import DayStore, session_window
    from Terminal.replay_terminal.mbo_store import MboStore
    _G.update(ds=DayStore(max_days=2), ms=MboStore(max_tracks=1), I=I, sw=session_window)


def _work(e):
    import lc_lib as L
    t = time.time()
    try:
        df = L.event_rows(e["ticker"], e["date"], _G["ds"], _G["ms"], _G["I"], _G["sw"])
        return {"ticker": e["ticker"], "date": e["date"], "ok": True, "rows": int(len(df)), "s": round(time.time() - t, 1), "excl": df.attrs.get("excl")}
    except Exception as ex:  # noqa: BLE001
        return {"ticker": e["ticker"], "date": e["date"], "ok": False, "err": repr(ex), "tb": traceback.format_exc()[-600:], "s": round(time.time() - t, 1)}


if __name__ == "__main__":
    sl, sub = sys.argv[1], sys.argv[2]
    nw = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    nw = min(nw, 2)
    if sl == "S3" and os.environ.get("LC_ALLOW_2024") != "1":
        raise SystemExit("S3 is the held-out 2024 slice: LC_ALLOW_2024=1 for the single frozen read")
    ev = json.loads((A / f"events_{sl}.json").read_text())
    if sub == "dev":
        ev = [e for e in ev if e["src"] == "dev"]
    import lc_lib as L
    todo = [e for e in ev if not (L.OUT / f"{e['ticker']}_{e['date']}_v{L.VERSION}.parquet").exists()]
    print(f"{sl} {sub}: {len(ev)} events, {len(todo)} to build, {nw} workers", flush=True)
    ctx = mp.get_context("spawn")
    with ctx.Pool(nw, initializer=_init) as pool, open(A / "run_log.jsonl", "a") as log:
        for r in pool.imap_unordered(_work, todo):
            log.write(json.dumps({"slice": sl, **r}) + "\n")
            log.flush()
            print(r["ticker"], r["date"], r.get("rows", r.get("err")), r["s"], "s", flush=True)
