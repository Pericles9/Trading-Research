"""Freeze the event lists of config/level_crossings.json (seeded, before any outcome). Writes results/databento_mbo/level_crossings/artifacts/events_{S1,S2,S3}.json."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
cfg = json.loads((REPO / "config" / "level_crossings.json").read_text(encoding="utf-8"))
seed = cfg["slices"]["seed"]
s = pd.read_parquet(REPO / "results/databento_mbo/artifacts/sample_ranked_351c968555.parquet")
raw = REPO / "data/databento_mbo/raw_csv_zst"
s["date"] = s["date"].astype(str).str[:10]
s["have"] = [(raw / f"{t}_{d}.mbo.csv.zst").is_file() for t, d in zip(s.ticker, s.date)]
s["mb"] = [((raw / f"{t}_{d}.mbo.csv.zst").stat().st_size / 1e6) if h else np.nan for t, d, h in zip(s.ticker, s.date, s.have)]
dev = json.loads((REPO / "config/dev_sample_v3.json").read_text(encoding="utf-8"))["events"]
devk = {(e["ticker"], str(e["date"])[:10]) for e in dev}
s["dev"] = [(t, d) in devk for t, d in zip(s.ticker, s.date)]
out = {}
for name, years in (("S1", [2020, 2021, 2022]), ("S2", [2023]), ("S3", [2024])):
    c = cfg["slices"][{"S1": "S1_develop", "S2": "S2_check", "S3": "S3_final"}[name]]
    base = s[s.have & s.year.isin(years)]
    d = base[base.dev].copy()
    pool = base[(~base.dev) & base.in_prefix & (~base.over_ticker_cap) & (~base.heavy_tail)]
    rng = np.random.default_rng([seed, years[0]])
    k = min(c["extra_random"], len(pool))
    x = pool.iloc[np.sort(rng.choice(len(pool), k, replace=False))].copy()
    d["src"] = "dev"
    x["src"] = "random"
    ev = pd.concat([d, x]).drop_duplicates(["ticker", "date"])
    out[name] = [{"ticker": r.ticker, "date": r.date, "year": int(r.year), "src": r.src, "first_seen": bool(r.first_seen), "mb": round(float(r.mb), 1)} for r in ev.itertuples()]
    print(name, len(ev), "dev", int((ev.src == "dev").sum()), "random", int((ev.src == "random").sum()), "first_seen", int(ev.first_seen.sum()), "tickers", ev.ticker.nunique(), "raw MB median/max", round(ev.mb.median(), 1), round(ev.mb.max(), 1))
A = REPO / "results/databento_mbo/level_crossings/artifacts"
A.mkdir(parents=True, exist_ok=True)
for k, v in out.items():
    (A / f"events_{k}.json").write_text(json.dumps(v, indent=1), encoding="utf-8")
