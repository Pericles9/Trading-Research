"""Agent A: negative control (cross-day derangement of labels, 5 seeds) and blindness (ticker-block label permutation, K = 100) through the same 36-test pipeline.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/a_run_controls.py [WORKERS=2] [K=100]
Resumable: one csv per task under artifacts/a_controls/. At most 2 workers.
"""
from __future__ import annotations

import multiprocessing as mp
import sys
import time

import numpy as np
import pandas as pd

from research.databento_mbo.regimes import a_lib as LB, a_pipeline as PL

OUT = LB.ART / "a_controls"
_G = {}


def _init():
    D = LB.Data()
    _G["D"] = D
    _G["ctx"] = PL.Ctx(D)


def _task(args):
    kind, seed, B = args
    f = OUT / f"{kind}_{seed}.csv"
    if f.is_file():
        return str(f), 0.0
    t0 = time.time()
    D, ctx = _G["D"], _G["ctx"]
    src = {"derange": PL.derange_src, "derange_any": PL.derange_any_src, "perm": PL.block_perm_src}[kind](D, seed)
    codes = PL.apply_src(D.codes, src)
    if kind == "perm":
        codes["R1_session_phase"] = PL.r1_time_shift(D, D.codes["R1_session_phase"], seed)
    rows = PL.all_tests(ctx, codes, B, want_fs=False)
    df = pd.DataFrame(rows)
    df["control"] = kind; df["seed"] = seed
    df["n_events_dropped_no_partner"] = int((src < 0).sum())
    df.to_csv(f, index=False)
    return str(f), time.time() - t0


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    workers = min(int(sys.argv[1]) if len(sys.argv) > 1 else 2, 2)
    K = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    tasks = [("derange", s, LB.BOOT_B) for s in range(1, 6)] + [("derange_any", s, LB.BOOT_B) for s in range(1, 6)] + [("perm", 1000 + k, 500) for k in range(K)]
    t0 = time.time()
    with mp.Pool(workers, initializer=_init) as pool:
        for i, (f, sec) in enumerate(pool.imap_unordered(_task, tasks, chunksize=1)):
            if i % 10 == 0:
                print(i, f, round(sec, 1), round(time.time() - t0), "s", flush=True)
    print("done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
