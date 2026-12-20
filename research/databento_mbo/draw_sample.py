"""Step 1 of the Databento MBO work: a ranked, stratified draw of event-days to price and (later) buy.

No network, no tick rows read (2025 included: only parquet footers and the catalog). Config: config/databento_mbo.json.
Output: results/databento_mbo/artifacts/sample_ranked_<confighash>.parquet + _summary.json.
Take the first N rows with `in_prefix` (ordered by `rank`) for any budget-sized N.
"""
import hashlib
import json
import os
import sys

import duckdb
import numpy as np
import pyarrow.parquet as pq

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CFG_PATH = os.path.join(ROOT, "config", "databento_mbo.json")
cfg_raw = open(CFG_PATH, "rb").read()
cfg = json.loads(cfg_raw)
chash = hashlib.sha256(cfg_raw).hexdigest()[:10]
rng = np.random.default_rng(cfg["seed"])

con = duckdb.connect(os.path.join(ROOT, "data", "duckdb", "main.duckdb"), read_only=True)
cat = os.path.join(ROOT, cfg["inputs"]["catalog"]).replace("\\", "/")
ref = os.path.join(ROOT, cfg["inputs"]["reference"]).replace("\\", "/")

ev = con.sql(f"""
  select e.ticker, e.event_date_canonical as date, cast(substr(e.event_date_canonical,1,4) as int) as year,
         e.momentum_pct, e.coverage_class, e.flag_eth_dominant_t0 as eth, r.primary_exchange as px
  from read_parquet('{cat}') e left join read_parquet('{ref}') r using(ticker)
  where e.in_scope and e.trades_ingested and e.quotes_ingested""").df()

first = ev.groupby("ticker")["date"].transform("min")
ev["first_seen"] = ev["date"] == first

# event-day trade count: minute bars where present
mb = con.sql("""select ticker, cast(event_date_canonical as varchar) as date, sum(n_trades) as n_day
                from event_minute_bars_v2 where session_offset = 0 group by 1, 2""").df()
ev = ev.merge(mb, on=["ticker", "date"], how="left")
ev["n_src"] = np.where(ev["n_day"].notna(), "minute_bars", None)

# else the folder's trades.parquet footer (event_day_only folders hold one session); metadata only
fdir = os.path.join(ROOT, "data", "filtered")
folders = {}
for name in os.listdir(fdir):
    p = os.path.join(fdir, name)
    if os.path.isdir(p):
        parts = name.rsplit("_", 2)
        if len(parts) == 3:
            folders.setdefault((parts[0], parts[1]), []).append(name)
need = ev["n_day"].isna()
foot = {}
for i in ev.index[need]:
    c = folders.get((ev.at[i, "ticker"], ev.at[i, "date"]), [])
    best = None
    for name in c:
        f = os.path.join(fdir, name, "trades.parquet")
        if os.path.exists(f):
            n = pq.ParquetFile(f).metadata.num_rows
            best = n if best is None else max(best, n)
    foot[i] = best
for i, n in foot.items():
    if n is not None:
        ev.at[i, "n_day"] = n
        ev.at[i, "n_src"] = "parquet_footer" if ev.at[i, "coverage_class"] == "event_day_only" else "parquet_footer_7sess"
ev = ev[ev["n_day"].notna() & ~ev["n_src"].eq("parquet_footer_7sess")].copy()  # footer on a 7-session folder is not event-day

q = np.quantile(ev["n_day"], [1 / 3, 2 / 3, 0.99])
ev["act"] = np.where(ev["n_day"] <= q[0], "A_low", np.where(ev["n_day"] <= q[1], "B_mid", "C_high"))
ev["heavy_tail"] = ev["n_day"] >= q[2]
ev["mom_b"] = np.where(ev["momentum_pct"] < 50, "30-50", np.where(ev["momentum_pct"] < 100, "50-100", "100+"))
ev["venue"] = np.where(ev["px"] == "XNAS", "XNAS", "other")
ev["stratum"] = ev["year"].astype(str) + "|" + ev["act"] + "|" + ev["mom_b"] + "|" + ev["venue"]

dev = {(e["ticker"], e["date"]) for e in json.load(open(os.path.join(ROOT, "config", "dev_sample_v3.json")))["events"]}
ev["dev_v3"] = [(t, d) in dev for t, d in zip(ev["ticker"], ev["date"])]

key = np.empty(len(ev))
for s, idx in ev.groupby("stratum").indices.items():
    n = len(idx)
    order = rng.permutation(n)                      # random order within stratum
    k = np.empty(n)
    k[order] = np.arange(1, n + 1)
    u = rng.uniform()
    key[idx] = (k - u) / np.sqrt(n)
key = np.where(ev["heavy_tail"], key + 1e6, key)
key = np.where(ev["dev_v3"], -1.0, key)
ev["key"] = key
ev = ev.sort_values("key", kind="stable").reset_index(drop=True)

cnt = ev.groupby("ticker").cumcount() + 1
ev["over_ticker_cap"] = cnt > cfg["ticker_cap"]
ev["in_prefix"] = ~ev["over_ticker_cap"]
ev["rank"] = np.where(ev["in_prefix"], ev["in_prefix"].cumsum(), 0)

out = os.path.join(ROOT, cfg["output_dir"])
os.makedirs(out, exist_ok=True)
path = os.path.join(out, f"sample_ranked_{chash}.parquet")
ev.drop(columns=["px", "n_src"]).assign(n_src=ev["n_src"]).to_parquet(path, index=False)

pre = ev[ev["in_prefix"] & ~ev["heavy_tail"]]
summ = {"config_hash": chash, "n_eligible": int(len(ev)), "n_strata": int(ev["stratum"].nunique()),
        "activity_cuts_trades_per_event_day": {"tercile1": float(q[0]), "tercile2": float(q[1]), "p99_heavy_tail": float(q[2])},
        "n_heavy_tail": int(ev["heavy_tail"].sum()), "n_over_ticker_cap": int(ev["over_ticker_cap"].sum()),
        "n_dev_pinned": int(ev["dev_v3"].sum()),
        "eligible_by_year": {int(k): int(v) for k, v in ev.groupby("year").size().items()},
        "n_src_counts": {str(k): int(v) for k, v in ev["n_src"].value_counts().items()},
        "sum_event_day_trades_all": int(ev["n_day"].sum()),
        "prefix_examples": {}}
for N in (200, 500, 1000, 2000):
    p = pre.head(N)
    summ["prefix_examples"][N] = {"events": int(len(p)), "tickers": int(p["ticker"].nunique()),
                                  "by_year": {int(k): int(v) for k, v in p.groupby("year").size().items()},
                                  "share_xnas": round(float((p["venue"] == "XNAS").mean()), 3),
                                  "first_seen_share": round(float(p["first_seen"].mean()), 3),
                                  "total_event_day_trades": int(p["n_day"].sum()),
                                  "median_event_day_trades": float(p["n_day"].median())}
json.dump(summ, open(os.path.join(out, f"sample_ranked_{chash}_summary.json"), "w"), indent=1)
print(json.dumps(summ, indent=1))
print("wrote", path)
